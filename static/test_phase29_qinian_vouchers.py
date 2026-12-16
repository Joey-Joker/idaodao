"""祈年四凭证：真实临时档兑换、冷热重放与完整失败回滚。"""
from copy import deepcopy
import json
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from native_items import NormalItem
from native_purchase_store import MAX_MONEY, PurchaseStore
from static import test_native_gifts as wire


VOUCHERS = {2491498: (588, 999), 2491499: (1176, 99),
            2491500: (2352, 99), 2491501: (5292, 99)}


class QinianVoucherTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        wire.GiftTests.setUpClass()
        cls.rules = wire.GiftTests.gifts
        cls.rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']

    def setUp(self):
        self.base = wire.GiftTests()
        self.base.setUp()
        self.addCleanup(self.base.tearDown)
        self.root = self.base.root
        self.wall_origin = 1795857600 - self.base.now[0]

    def attach(self, initial=None):
        def store(*args, **kwargs):
            return PurchaseStore(*args, wall_clock=lambda: self.wall_origin + self.base.now[0], **kwargs)
        with patch('native_mall.PurchaseStore', side_effect=store):
            mall = self.base.attach(initial)
        return mall, self.base.handler_for(mall)

    def open(self, source, label, count):
        self.base.root = self.root / f'{source}_{label}'
        self.base.root.mkdir()
        mall, handler = self.attach([NormalItem(source, 5, count, 7, flags=1)])
        mall.persist()
        return mall, handler

    def snapshot(self, mall):
        store = mall.store
        files = {str(path.relative_to(store.path.parent)): path.read_bytes()
                 for path in store.path.parent.rglob('*') if path.is_file()}
        effect = mall.items.bag.effect_handler
        return (deepcopy(store.state), deepcopy(mall.items.bag.items),
                deepcopy(effect.powers), deepcopy(effect.ready_at),
                store.persisted_sha256, files)

    def assert_cold(self, mall):
        cold, handler = self.attach()
        self.assertEqual(cold.store.state, mall.store.state)
        self.assertEqual(cold.store.persisted_sha256, mall.store.persisted_sha256)
        self.assertEqual(cold.store.path.read_bytes(), mall.store.path.read_bytes())
        self.assertEqual(cold.items.bag.items, mall.items.bag.items)
        return cold, handler

    def assert_exchange(self, mall, handler, before, source, batch, raw, packets):
        amount, _ = VOUCHERS[source]
        state = mall.store.state
        self.assertEqual(wire.error(packets), 0)
        self.assertEqual(state.wallets, dict(before.wallets,
                         bound_points=before.wallets['bound_points'] + amount * batch))
        self.assertEqual(sum(i.count for i in before.items if i.template_id == source) -
                         sum(i.count for i in state.items if i.template_id == source), batch)
        self.assertEqual([i for i in state.items if i.template_id != source],
                         [i for i in before.items if i.template_id != source])
        token = handler._request_token(raw)
        receipt = state.receipts[token]
        self.assertEqual(state.receipts, dict(before.receipts, **{token: receipt}))
        line, = mall.store._receipt_lines(receipt)
        self.assertEqual((line['product_id'], line['template_id'], line['pack_count'],
                          line['quantity'], line['flags'], line['currency'], line['unit_price']),
                         (f'use.{source}.1.0', source, 1, batch, 1, 'points', 0))
        used, = [p for p in packets if wire.op(p) == 0x3e84]
        self.assertEqual(struct.unpack_from('>iiB', used, 12), (source, batch, 1))
        money, = [p for p in packets if wire.op(p) == 0x6cd]
        self.assertEqual(struct.unpack_from('>Q', money, 20 + 2 * 8)[0],
                         state.wallets['bound_points'])
        self.assertEqual(state.gift_pity, before.gift_pity)
        self.assertEqual(state.treasure_gift_draws, before.treasure_gift_draws)

    def test_four_vouchers_registered_with_exact_original_contracts(self):
        for source, (amount, limit) in VOUCHERS.items():
            with self.subTest(source=source):
                rule = self.rules['items'][str(source)]
                row = self.rows[str(source)]
                self.assertNotIn(str(source), self.rules['unsupported'])
                self.assertEqual((rule['id'], rule['mode'], rule['binding'],
                                  rule['min_level'], rule['max_level'],
                                  rule['batch_max'], rule['cooldown_ms']),
                                 (source, 'native_simple_rewards', 2, 1, 0, limit, 500))
                self.assertEqual(rule['script'], row['other_effect'])
                self.assertEqual(rule['script'],
                                 f'LuaAddActorMoney(2,{amount}*GetItemBatchUseCount(),true)')
                self.assertEqual((row['batch_max'], row['cooldown']), (limit, 500))
                self.assertEqual(rule['grants'], [])
                self.assertEqual(rule['wallet_grants'], [dict(currency='bound_points', count=amount)])

    def test_maximum_batch_exact_credit_consumption_and_cold_load(self):
        for source, (_, limit) in VOUCHERS.items():
            with self.subTest(source=source):
                mall, handler = self.open(source, 'maximum', limit)
                before = deepcopy(mall.store.state)
                raw = wire.request(tick=29100, batch=limit)
                with patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                    packets = handler.handle_request(0x3e80, raw)
                commit.assert_called_once()
                self.assert_exchange(mall, handler, before, source, limit, raw, packets)
                self.assertFalse(any(i.template_id == source for i in mall.store.state.items))
                self.assertEqual(mall.store.state.gift_ready_at[source], self.base.now[0] + .5)
                self.assert_cold(mall)

    def test_default_single_use_and_exact_500ms_cooldown_boundary(self):
        for source in VOUCHERS:
            with self.subTest(source=source):
                self.base.now[0] = 100.
                mall, handler = self.open(source, 'cooldown', 3)
                before = deepcopy(mall.store.state)
                raw = wire.request(tick=29101)
                packets = handler.handle_request(0x3e80, raw)
                self.assert_exchange(mall, handler, before, source, 1, raw, packets)
                self.assertEqual(mall.store.state.gift_ready_at[source], 100.5)
                self.base.now[0] = 100.499
                baseline = self.snapshot(mall)
                self.assertLess(wire.error(handler.handle_request(0x3e80, wire.request(tick=29102))), 0)
                self.assertEqual(self.snapshot(mall), baseline)
                self.assertEqual(self.base.events[-1][1]['reason'], 'item_cooldown')
                self.base.now[0] = 100.5
                before = deepcopy(mall.store.state)
                raw = wire.request(tick=29103, batch=1)
                packets = handler.handle_request(0x3e80, raw)
                self.assert_exchange(mall, handler, before, source, 1, raw, packets)

    def test_batch_above_each_original_limit_keeps_entire_save(self):
        for source, (_, limit) in VOUCHERS.items():
            with self.subTest(source=source):
                mall, handler = self.open(source, 'above_limit', limit + 1)
                baseline = self.snapshot(mall)
                packets = handler.handle_request(0x3e80, wire.request(tick=29104, batch=limit + 1))
                self.assertLess(wire.error(packets), 0)
                self.assertEqual(self.base.events[-1][1]['reason'], 'selection_batch_out_of_bounds')
                self.assertEqual(self.snapshot(mall), baseline)
                self.assert_cold(mall)

    def test_hot_and_cold_receipt_replay_never_credits_or_commits_twice(self):
        for source in VOUCHERS:
            with self.subTest(source=source):
                mall, handler = self.open(source, 'replay', 2)
                raw = wire.request(tick=29105, batch=1)
                self.assertEqual(wire.error(handler.handle_request(0x3e80, raw)), 0)
                nonce = handler.nonce
                for cold in (False, True):
                    with self.subTest(cold=cold):
                        if cold:
                            mall, handler = self.assert_cold(mall)
                        self.assertEqual(handler.nonce, nonce)
                        baseline = self.snapshot(mall)
                        with patch.object(mall.store, '_commit', side_effect=AssertionError('replay committed')):
                            self.assertEqual(wire.error(handler.handle_request(0x3e80, raw)), 0)
                        self.assertEqual(self.snapshot(mall), baseline)
                self.base.now[0] += .5
                before = deepcopy(mall.store.state)
                next_raw = wire.request(tick=29106, batch=1)
                packets = handler.handle_request(0x3e80, next_raw)
                self.assert_exchange(mall, handler, before, source, 1, next_raw, packets)
                self.assertFalse(any(i.template_id == source for i in mall.store.state.items))

    def test_maximum_batches_can_reach_exact_wallet_maximum(self):
        for source, (amount, limit) in VOUCHERS.items():
            with self.subTest(source=source):
                mall, handler = self.open(source, 'exact_wallet_cap', limit)
                proposed = deepcopy(mall.store.state)
                proposed.wallets['bound_points'] = MAX_MONEY - amount * limit
                mall.store._commit(proposed)
                mall._restore()
                before = deepcopy(mall.store.state)
                raw = wire.request(tick=29107, batch=limit)
                packets = handler.handle_request(0x3e80, raw)
                self.assert_exchange(mall, handler, before, source, limit, raw, packets)
                self.assertEqual(mall.store.state.wallets['bound_points'], MAX_MONEY)
                self.assert_cold(mall)

    def test_wallet_overflow_by_one_rolls_back_every_field_and_file(self):
        for source, (amount, limit) in VOUCHERS.items():
            with self.subTest(source=source):
                mall, handler = self.open(source, 'overflow', limit)
                proposed = deepcopy(mall.store.state)
                proposed.wallets['bound_points'] = MAX_MONEY - amount * limit + 1
                mall.store._commit(proposed)
                mall._restore()
                baseline = self.snapshot(mall)
                with patch.object(mall.store, '_commit', side_effect=AssertionError('overflow committed')):
                    packets = handler.handle_request(0x3e80, wire.request(tick=29108, batch=limit))
                self.assertLess(wire.error(packets), 0)
                self.assertEqual([wire.op(p) for p in packets], [0x3e81])
                self.assertEqual(self.base.events[-1][1]['reason'], 'reward_balance_overflow')
                self.assertEqual(self.snapshot(mall), baseline)
                self.assert_cold(mall)

    def test_disk_failure_rolls_back_every_field_file_and_allows_identical_retry(self):
        for source, (_, limit) in VOUCHERS.items():
            with self.subTest(source=source):
                mall, handler = self.open(source, 'write_failure', limit)
                baseline = self.snapshot(mall)
                raw = wire.request(tick=29109, batch=limit)
                with patch('native_purchase_store.os.replace', side_effect=OSError('qinian voucher write fault')) as replace:
                    packets = handler.handle_request(0x3e80, raw)
                replace.assert_called_once()
                self.assertLess(wire.error(packets), 0)
                self.assertEqual([wire.op(p) for p in packets], [0x3e81])
                self.assertEqual(self.snapshot(mall), baseline)
                self.assert_cold(mall)
                before = deepcopy(mall.store.state)
                packets = handler.handle_request(0x3e80, raw)
                self.assert_exchange(mall, handler, before, source, limit, raw, packets)
                self.assert_cold(mall)


if __name__ == '__main__':
    unittest.main()
