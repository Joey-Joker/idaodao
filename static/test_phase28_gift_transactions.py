"""阶段28：三种溟泉石母的真实临时档事务、重放和失败回滚。"""
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from native_items import NormalItem
import offline_gift_probability as probability
from static import test_native_gifts as fixtures


SOURCES = {19231: (19301, '65003'), 19232: (19302, '65004'), 19724: (19303, '65005')}


def stock(state):
    result = Counter()
    for item in state.items:
        result[item.template_id] += item.count
    return result


class Phase28GiftTransactions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.GiftTests.setUpClass()

    def setUp(self):
        self.base = fixtures.GiftTests()
        self.base.setUp()
        self.addCleanup(self.base.tearDown)
        self.root = self.base.root

    def source(self, source, label, *, count=3, full_room=None):
        target, key = SOURCES[source]
        rule = self.base.gifts['items'][str(source)]
        self.assertEqual((rule['mode'], rule['progress_key'], rule['batch_max'],
                          rule['min_level'], rule['binding']),
                         (probability.MODE, key, 1, 120, 0))
        self.assertEqual(probability.COUNTER_KEYS[source], key)
        self.assertIn(source, probability.ENABLED)
        self.assertEqual(rule['grants'], [])
        self.assertEqual(rule['wallet_grants'], [])
        self.assertEqual({choice['rare'] for choice in rule['progressive_choices']}, {False, True})
        self.base.root = self.root / f'{source}_{label}'
        self.base.root.mkdir()
        initial = [NormalItem(source, 5, count, 7, flags=0)]
        if full_room is not None:
            policy = self.base.catalog.policies[target]
            self.assertEqual(policy.kind, 'normal')
            initial.append(NormalItem(target, 6, policy.stack_limit - full_room, 0, flags=0))
            initial.extend(NormalItem(2002018, 1000 + slot, 9999, slot, flags=1)
                           for slot in range(32) if slot not in (0, 7))
        mall = self.base.attach(initial)
        proposed = deepcopy(mall.store.state)
        proposed.gift_pity = {other_key: [3 + index, 2 + index]
                              for index, (_, other_key) in enumerate(SOURCES.values())}
        mall.store._commit(proposed)
        mall._restore()
        handler = self.base.handler_for(mall, dict(fixtures.ROLE, level=120))
        return mall, handler, rule

    def reload(self, role):
        mall = self.base.attach()
        return mall, self.base.handler_for(mall, role)

    def snapshot(self, mall):
        store = mall.store
        files = {str(path.relative_to(store.path.parent)): path.read_bytes()
                 for path in store.path.parent.rglob('*') if path.is_file()}
        return deepcopy(store.state), deepcopy(mall.items.bag.items), store.persisted_sha256, files

    def assert_cold(self, cold, live):
        self.assertEqual({item.guid: item for item in cold.store.state.items},
                         {item.guid: item for item in live.store.state.items})
        self.assertEqual(cold.store.state.wallets, live.store.state.wallets)
        self.assertEqual(cold.store.state.gift_pity, live.store.state.gift_pity)
        self.assertEqual(cold.store.state.receipts, live.store.state.receipts)
        self.assertEqual(cold.store.persisted_sha256, live.store.persisted_sha256)
        self.assertEqual(cold.store.path.read_bytes(), live.store.path.read_bytes())

    def assert_transaction(self, mall, before, source, raw, handler, *, rare):
        target, key = SOURCES[source]
        state = mall.store.state
        expected = stock(before)
        expected[source] -= 1
        expected[target] += 5 if rare else 1
        self.assertEqual(stock(state), +expected)
        self.assertEqual(state.wallets, before.wallets)
        progress = deepcopy(before.gift_pity)
        misses, hits = progress[key]
        progress[key] = [0, min(65535, hits + 1)] if rare else [misses + 1, hits]
        self.assertEqual(state.gift_pity, progress)
        token = handler._request_token(raw)
        self.assertEqual(set(state.receipts) - set(before.receipts), {token})
        for old_token, receipt in before.receipts.items():
            self.assertEqual(state.receipts[old_token], receipt)
        line, = mall.store._receipt_lines(state.receipts[token])
        self.assertEqual((line['product_id'], line['template_id'], line['pack_count'],
                          line['quantity'], line['flags']),
                         (f'use.{source}.0.0', target, 5 if rare else 1, 1, 0))
        self.assertTrue(all(item.flags == 0 for item in state.items if item.template_id == target))
        saved = json.loads(mall.store.path.read_bytes())
        self.assertEqual(saved['gift_pity'], progress)
        self.assertEqual(saved['receipts'], state.receipts)
        return token

    def test_one_or_five_rewards_counter_and_receipt_commit_together_for_each_source(self):
        for source in SOURCES:
            for rare in (False, True):
                with self.subTest(source=source, rare=rare):
                    mall, handler, _ = self.source(source, f'commit_{rare}')
                    before = deepcopy(mall.store.state)
                    raw = fixtures.request(tick=source, batch=1)
                    handler.randbelow = Mock(side_effect=lambda bound: 0 if rare else bound - 1)
                    with patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                        packets = handler.handle_request(0x3e80, raw)
                    self.assertEqual(fixtures.error(packets), 0)
                    commit.assert_called_once()
                    self.assertEqual(handler.randbelow.call_count, 2)
                    self.assert_transaction(mall, before, source, raw, handler, rare=rare)
                    draft = commit.call_args.args[0]
                    self.assertEqual(draft.gift_pity, mall.store.state.gift_pity)
                    self.assertEqual(draft.receipts, mall.store.state.receipts)
                    self.assertEqual(stock(draft), stock(mall.store.state))
                    cold, _ = self.reload(handler.role)
                    self.assert_cold(cold, mall)

    def test_hot_and_same_nonce_cold_replays_neither_draw_nor_commit_after_last_source(self):
        for source in SOURCES:
            with self.subTest(source=source):
                mall, handler, _ = self.source(source, 'replay', count=1)
                before = deepcopy(mall.store.state)
                raw = fixtures.request(tick=source + 1, batch=1)
                handler.randbelow = lambda bound: 0
                self.assertEqual(fixtures.error(handler.handle_request(0x3e80, raw)), 0)
                token = self.assert_transaction(mall, before, source, raw, handler, rare=True)
                self.assertEqual(stock(mall.store.state)[source], 0)
                receipt = deepcopy(mall.store.state.receipts[token])
                nonce = handler.nonce
                for cold in (False, True):
                    if cold:
                        mall, handler = self.reload(handler.role)
                    self.assertEqual(handler.nonce, nonce)
                    baseline = self.snapshot(mall)
                    with patch.object(handler, 'randbelow', side_effect=AssertionError('replay drew')) as rng, \
                         patch.object(mall.store, '_commit', side_effect=AssertionError('replay wrote')) as commit, \
                         patch.object(mall.store, '_deliver', side_effect=AssertionError('replay delivered')) as delivery:
                        for entry in ('handle_request', 'replay_request'):
                            with self.subTest(source=source, cold=cold, entry=entry):
                                packets = (handler.handle_request(0x3e80, raw) if entry == 'handle_request'
                                           else handler.replay_request(raw))
                                self.assertIsNotNone(packets)
                                self.assertEqual(fixtures.error(packets), 0)
                                self.assertTrue(all(packet in packets for packet in mall.snapshot_packets()))
                                self.assertEqual(self.snapshot(mall), baseline)
                                self.assertEqual(mall.store.state.receipts[token], receipt)
                    rng.assert_not_called()
                    commit.assert_not_called()
                    delivery.assert_not_called()

    def test_full_bag_discards_partial_five_reward_and_all_progress_for_each_source(self):
        for source in SOURCES:
            for rare in (False, True):
                with self.subTest(source=source, rare=rare):
                    room = 2 if rare else 0
                    mall, handler, _ = self.source(source, f'full_{rare}', full_room=room)
                    self.assertEqual((mall.store.state.bag_slots, len(mall.store.state.items)), (32, 32))
                    before = self.snapshot(mall)
                    raw = fixtures.request(tick=source + 2, batch=1)
                    handler.randbelow = Mock(side_effect=lambda bound: 0 if rare else bound - 1)
                    with patch.object(mall.store, '_deliver', wraps=mall.store._deliver) as delivery, \
                         patch.object(mall.store, '_commit', side_effect=AssertionError('full bag committed')) as commit:
                        packets = handler.handle_request(0x3e80, raw)
                    self.assertEqual([fixtures.op(packet) for packet in packets], [0x3e81])
                    self.assertEqual(fixtures.error(packets), -120008)
                    self.assertEqual(self.snapshot(mall), before)
                    delivery.assert_called_once()
                    commit.assert_not_called()
                    self.assertEqual(handler.randbelow.call_count, 2)
                    target, key = SOURCES[source]
                    draft = delivery.call_args.args[0]
                    self.assertEqual(stock(draft)[target], stock(before[0])[target] + room)
                    self.assertNotEqual(draft.gift_pity[key], before[0].gift_pity[key])
                    self.assertNotIn(handler._request_token(raw), mall.store.state.receipts)
                    self.assertTrue(any(event == 'gift_use_rejected' and fields['reason'] == 'Bag is full'
                                        for event, fields in self.base.events))
                    cold, _ = self.reload(handler.role)
                    self.assert_cold(cold, mall)

    def test_replace_failure_rolls_back_source_rewards_counters_and_receipt_then_same_request_retries(self):
        for source in SOURCES:
            for rare in (False, True):
                with self.subTest(source=source, rare=rare):
                    mall, handler, _ = self.source(source, f'io_{rare}')
                    baseline = self.snapshot(mall)
                    raw = fixtures.request(tick=source + 3, batch=1)
                    handler.randbelow = Mock(side_effect=lambda bound: 0 if rare else bound - 1)
                    with patch('native_inventory_store.atomic_replace',
                               side_effect=OSError('phase28 temporary save replacement failure')) as write, \
                         patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
                        packets = handler.handle_request(0x3e80, raw)
                    self.assertEqual([fixtures.op(packet) for packet in packets], [0x3e81])
                    self.assertEqual(fixtures.error(packets), -120008)
                    write.assert_called_once()
                    commit.assert_called_once()
                    self.assertEqual(handler.randbelow.call_count, 2)
                    self.assertEqual(self.snapshot(mall), baseline)
                    draft = commit.call_args.args[0]
                    target, key = SOURCES[source]
                    self.assertEqual(stock(draft)[source], stock(baseline[0])[source] - 1)
                    self.assertEqual(stock(draft)[target], 5 if rare else 1)
                    self.assertNotEqual(draft.gift_pity[key], baseline[0].gift_pity[key])
                    self.assertIn(handler._request_token(raw), draft.receipts)
                    cold, _ = self.reload(handler.role)
                    self.assert_cold(cold, mall)
                    self.assertEqual(fixtures.error(handler.handle_request(0x3e80, raw)), 0)
                    self.assert_transaction(mall, baseline[0], source, raw, handler, rare=rare)
                    cold, _ = self.reload(handler.role)
                    self.assert_cold(cold, mall)

    def test_three_source_counters_stay_independent_and_survive_cold_load(self):
        mall, handler, _ = self.source(19231, 'independent')
        proposed = deepcopy(mall.store.state)
        for offset, source in enumerate((19232, 19724), start=1):
            proposed.items.append(NormalItem(source, 5 + offset, 3, 7 + offset, flags=0))
        proposed.next_guid = max(proposed.next_guid, 8)
        proposed.gift_pity = {'65003': [1, 2], '65004': [7, 3], '65005': [19, 4]}
        mall.store._commit(proposed)
        mall._restore()
        for offset, source in enumerate(SOURCES):
            with self.subTest(source=source):
                rare = source != 19231
                before = deepcopy(mall.store.state)
                raw = fixtures.request(tick=source + 4, slot=7 + offset, batch=1)
                handler.randbelow = Mock(side_effect=lambda bound: 0 if rare else bound - 1)
                self.assertEqual(fixtures.error(handler.handle_request(0x3e80, raw)), 0)
                self.assert_transaction(mall, before, source, raw, handler, rare=rare)
                self.assertEqual(handler.randbelow.call_count, 1 if source == 19724 else 2)
        self.assertEqual(mall.store.state.gift_pity,
                         {'65003': [2, 2], '65004': [0, 4], '65005': [0, 5]})
        cold, _ = self.reload(handler.role)
        self.assert_cold(cold, mall)


if __name__ == '__main__':
    inputs = ('native_gifts.py', 'native_purchase_store.py', 'gift_catalog.py',
              'offline_gift_probability.py', 'gift_offline_stone_rules.py')
    before = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in inputs}
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Phase28GiftTransactions)
    result = unittest.TextTestRunner(verbosity=2, stream=sys.stdout).run(suite)
    after = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in inputs}
    print('PHASE28_RESULT=' + json.dumps(dict(tests_run=result.testsRun, failures=len(result.failures),
        errors=len(result.errors), skipped=len(result.skipped), input_sha256_before=before,
        input_sha256_after=after, inputs_unchanged=before == after), ensure_ascii=False))
    sys.exit(0 if result.wasSuccessful() and before == after else 1)
