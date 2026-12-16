"""商城附赠周年福袋：原入口、六权重区间及点券到账完整链路。"""
from collections import Counter
import copy
import hashlib
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from gift_catalog import load_catalog
from mall_promotions import reward_item_roots
from native_bag_expansion import BagExpansion
from native_items import NormalItem
import test_simple_gift_rewards as simple
from test_native_mall import request as buy_request

ROOT = Path(__file__).resolve().parents[1]
SOURCE = 2491283
FIXED = 2491278
POINTS = {2491284:188, 2491285:288, 2491286:588, 2491287:666, 2491288:888, 2491289:999}
FIRST_PURCHASE = 9554042
TWELVE_SLOT_BAG = 9554007
RETIRED_SLOT_VOUCHER = 9554015


def code(packets):
    return int.from_bytes(packets[-1][13:17], 'big', signed=True)


def totals(state):
    out = Counter()
    for item in state.items:
        out[item.template_id, item.flags] += getattr(item, 'count', 1)
    return out


class BonusGiftTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        simple.SimpleRewardsTests.setUpClass()
        cls.catalog = simple.SimpleRewardsTests.catalog
        cls.gifts = simple.SimpleRewardsTests.gifts

    setUp = simple.SimpleRewardsTests.setUp
    attach = simple.SimpleRewardsTests.attach

    def use(self, mall, handler, tid, batch=1, tick=1):
        item = next(item for item in mall.store.state.items if item.template_id == tid)
        packet = simple.request(batch, tick, item.position)
        return handler.handle_request(0x3e80, packet), packet

    def test_root_set_equals_complete_original_primary_and_bonus_arrays(self):
        source = ROOT/'static/mall/sale_resources/CommodityTable_rows_20261112.json'
        proof = json.loads((source.parent/'commodity_decoding_verification_20261112.json').read_bytes())
        raw = source.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), proof['decoded_rows_sha256'])
        expected = set()
        for row in json.loads(raw):
            expected.update(map(str, row['itemIdArray']))
            expected.update(str(row[field]) for field in ('bonusItemId', 'firstBuybonusItemId') if row[field])
        self.assertEqual(reward_item_roots(ROOT/'static/mall'), expected)
        self.assertIn(str(SOURCE), expected)
        self.assertEqual(self.gifts['items'][str(SOURCE)]['mode'], 'native_weighted_normal')
        for tid in POINTS:
            self.assertEqual(self.gifts['items'][str(tid)]['wallet_grants'],
                             [dict(currency='bound_points', count=POINTS[tid])])
        self.assertEqual(self.gifts['items'][str(FIRST_PURCHASE)]['mode'], 'native_cached_random')

    def test_legacy_first_purchase_gift_grants_both_original_items_and_bag_installs(self):
        mall, handler = self.attach(FIRST_PURCHASE, 1)
        wallets = dict(mall.store.state.wallets)
        responses, raw = self.use(mall, handler, FIRST_PURCHASE)
        self.assertEqual(code(responses), 0)
        rewards = Counter({(TWELVE_SLOT_BAG, 1): 1, (RETIRED_SLOT_VOUCHER, 1): 1})
        self.assertEqual(totals(mall.store.state), rewards)
        self.assertEqual(mall.store.state.wallets, wallets)
        loaded, handler = self.attach(FIRST_PURCHASE, 1)
        self.assertEqual(code(handler.handle_request(0x3e80, raw)), 0)
        self.assertEqual(totals(loaded.store.state), rewards)

        bag = next(i for i in loaded.store.state.items if i.template_id == TWELVE_SLOT_BAG)
        install = BagExpansion(loaded, handler.role, 'test', lambda *a, **k: None)
        starting_slots = loaded.store.state.bag_slots
        self.assertEqual(code(install.handle_request(0x3e80, simple.request(tick=2, slot=bag.position))), 0)
        reopened, handler = self.attach(FIRST_PURCHASE, 1)
        self.assertEqual(reopened.store.state.bag_slots, starting_slots + 12)
        self.assertEqual([i.guid for i in reopened.store.state.installed_bags], [bag.guid])
        voucher = next(i for i in reopened.store.state.items if i.template_id == RETIRED_SLOT_VOUCHER)
        self.assertIsNone(handler.handle_request(0x3e80, simple.request(tick=3, slot=voucher.position)))
        self.assertEqual(totals(reopened.store.state), Counter({(RETIRED_SLOT_VOUCHER, 1): 1}))
        self.assertEqual(reopened.store.state.wallets, wallets)

    def test_legacy_first_purchase_gift_rejects_batch_full_bag_and_failed_save(self):
        mall, handler = self.attach(FIRST_PURCHASE, 1)
        mall.items.bag.items.update({(2, pos): NormalItem(2002018, 100 + pos, 9999, pos)
                                    for pos in range(mall.store.state.bag_slots) if pos != 7})
        mall.persist()
        before = copy.deepcopy(mall.store.state)
        saved = mall.store.path.read_bytes()
        for batch in (2, 1):
            self.assertLess(code(self.use(mall, handler, FIRST_PURCHASE, batch=batch)[0]), 0)
            self.assertEqual(mall.store.state, before)
            self.assertEqual(mall.store.path.read_bytes(), saved)

        proposed = copy.deepcopy(before)
        proposed.items = [item for item in proposed.items if item.position != 0]
        mall.store._commit(proposed)
        mall._restore()
        saved = mall.store.path.read_bytes()
        with patch('native_purchase_store.os.replace', side_effect=OSError('disk failure')):
            io_failed, _ = self.use(mall, handler, FIRST_PURCHASE)
            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
        self.assertEqual(mall.store.state, proposed)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        self.assertEqual(code(self.use(mall, handler, FIRST_PURCHASE)[0]), 0)

    def test_retired_first_purchase_trigger_cannot_charge_or_award_box(self):
        mall, _ = self.attach(2220250, 1)
        before = copy.deepcopy(mall.store.state)
        responses = mall.handle_request(0x3a6b, buy_request([(3, 1, 1, 0)]))
        result = next(packet for packet in responses if int.from_bytes(packet[4:8], 'big') == 0x3a6c)
        self.assertLess(int.from_bytes(result[12:16], 'big', signed=True), 0)
        self.assertEqual(mall.store.state, before)

    def test_both_original_purchases_bonus_batch_and_cashout(self):
        for product, price, count, tickets in [(10651,28800,3,[0,35,99]), (10652,16800,2,[5,85])]:
            with self.subTest(product=product):
                mall, handler = self.attach(2220250, 1, name=f'buy-{product}')
                wallets = dict(mall.store.state.wallets)
                packets = mall.handle_request(0x3a6b, buy_request([(product,1,price,0)]))
                result = next(packet for packet in packets if int.from_bytes(packet[4:8],'big') == 0x3a6c)
                self.assertEqual(int.from_bytes(result[12:16],'big',signed=True), 0)
                self.assertEqual(totals(mall.store.state)[SOURCE,1], count)
                paid_wallets = dict(mall.store.state.wallets)
                self.assertEqual(paid_wallets['points'], wallets['points']-price)
                values = iter(tickets); handler.randbelow = lambda total: next(values)
                packets, raw = self.use(mall, handler, SOURCE, count)
                self.assertEqual(code(packets), 0)
                self.assertEqual(totals(mall.store.state)[SOURCE,1], 0)
                self.assertEqual(totals(mall.store.state)[FIXED,1], count)
                draw = self.gifts['items'][str(SOURCE)]['weighted_draws'][0]
                expected = Counter()
                for ticket in tickets:
                    boundary = 0
                    for choice in draw['choices']:
                        boundary += choice['weight']
                        if ticket < boundary:
                            expected[choice['grants'][0]['template_id']] += 1
                            break
                self.assertEqual({tid:totals(mall.store.state)[tid,1] for tid in expected}, dict(expected))
                self.assertEqual(mall.store.state.wallets, paid_wallets)
                saved = mall.store.path.read_bytes()
                handler.randbelow = lambda total: self.fail('committed retry must not draw again')
                self.assertEqual(code(handler.handle_request(0x3e80, raw)), 0)
                self.assertEqual(mall.store.path.read_bytes(), saved)
                gained = 0
                for index, tid in enumerate(expected, 10):
                    packets, token_request = self.use(mall, handler, tid, tick=index)
                    self.assertEqual(code(packets), 0)
                    gained += POINTS[tid]
                    self.assertEqual(mall.store.state.wallets, dict(paid_wallets,bound_points=paid_wallets['bound_points']+gained))
                    self.assertIn(mall.money(), packets)
                    saved = mall.store.path.read_bytes()
                    self.assertEqual(code(handler.handle_request(0x3e80, token_request)), 0)
                    self.assertEqual(mall.store.path.read_bytes(), saved)
                loaded, _ = self.attach(2220250, 1, name=f'buy-{product}')
                self.assertEqual(totals(loaded.store.state), totals(mall.store.state))
                self.assertEqual(loaded.store.state.wallets, mall.store.state.wallets)

    def test_six_outcomes_both_weight_endpoints_binding_and_money_use(self):
        draw = self.gifts['items'][str(SOURCE)]['weighted_draws'][0]
        start = 0
        for choice in draw['choices']:
            tid = choice['grants'][0]['template_id']
            for ticket in sorted({start, start+choice['weight']-1}):
                for binding in (0,1):
                    with self.subTest(outcome=tid, ticket=ticket, source_binding=binding):
                        mall, handler = self.attach(SOURCE, 1, name=f'{tid}-{ticket}-{binding}', flags=binding)
                        wallets = dict(mall.store.state.wallets); calls = []
                        def choose(total):
                            calls.append(total)
                            return ticket
                        handler.randbelow = choose
                        packets, _ = self.use(mall, handler, SOURCE)
                        self.assertEqual(code(packets), 0)
                        self.assertEqual(calls, [100])
                        self.assertEqual(totals(mall.store.state), Counter({(FIXED,1):1,(tid,1):1}))
                        self.assertEqual(mall.store.state.wallets, wallets)
                        packets, raw = self.use(mall, handler, tid, tick=2)
                        self.assertEqual(code(packets), 0)
                        self.assertEqual(totals(mall.store.state), Counter({(FIXED,1):1}))
                        self.assertEqual(mall.store.state.wallets, dict(wallets,bound_points=wallets['bound_points']+POINTS[tid]))
                        saved = mall.store.path.read_bytes()
                        self.assertEqual(code(handler.handle_request(0x3e80,raw)), 0)
                        self.assertEqual(mall.store.path.read_bytes(), saved)
            start += choice['weight']
        self.assertEqual(start, 100)

    def test_original_batch99_and_cashout_single_use_limit(self):
        mall, handler = self.attach(SOURCE, 99)
        handler.randbelow = lambda total: total-1
        packets, _ = self.use(mall, handler, SOURCE, 99)
        self.assertEqual(code(packets), 0)
        self.assertEqual(totals(mall.store.state), Counter({(FIXED,1):99,(2491289,1):99}))
        before = copy.deepcopy(mall.store.state); saved = mall.store.path.read_bytes()
        packets, _ = self.use(mall, handler, 2491289, 2, tick=2)
        self.assertLess(code(packets), 0)
        self.assertEqual(mall.store.state, before)
        self.assertEqual(mall.store.path.read_bytes(), saved)

    def test_cooldown_replay_and_disk_failure_do_not_consume_or_reward(self):
        mall, handler = self.attach(SOURCE, 3)
        handler.randbelow = lambda total: 0
        packets, raw = self.use(mall, handler, SOURCE)
        self.assertEqual(code(packets), 0)
        before = copy.deepcopy(mall.store.state); saved = mall.store.path.read_bytes()
        self.assertEqual(code(handler.handle_request(0x3e80,raw)), 0)
        packets, _ = self.use(mall, handler, SOURCE, tick=2)
        self.assertLess(code(packets), 0)
        self.assertEqual(mall.store.state, before)
        self.now += .201
        with patch('native_purchase_store.os.replace', side_effect=OSError('fixture disk full')):
            io_failed, _ = self.use(mall, handler, SOURCE, tick=3)
            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
        self.assertEqual(mall.store.state, before)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        packets, _ = self.use(mall, handler, SOURCE, tick=3)
        self.assertEqual(code(packets), 0)
        self.assertEqual(totals(mall.store.state)[SOURCE,1], 1)

    def test_capacity_and_wallet_overflow_fail_without_partial_effects(self):
        mall, handler = self.attach(SOURCE, 2)
        handler.randbelow = lambda total: 0
        state = copy.deepcopy(mall.store.state)
        state.items = [NormalItem(SOURCE, 5, 2, 7, flags=1)]+[
            NormalItem(2220250, 100+pos, 9999, pos) for pos in range(state.bag_slots) if pos!=7]
        mall.store._commit(state); mall._restore(); saved = mall.store.path.read_bytes()
        packets, _ = self.use(mall, handler, SOURCE)
        self.assertLess(code(packets), 0)
        self.assertEqual(mall.store.state, state)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        mall, handler = self.attach(2491289, 1, name='money-overflow')
        state = copy.deepcopy(mall.store.state); state.wallets['bound_points'] = 2**63-1-998
        mall.store._commit(state); mall._restore(); saved = mall.store.path.read_bytes()
        packets, _ = self.use(mall, handler, 2491289)
        self.assertLess(code(packets), 0)
        self.assertEqual(mall.store.state, state)
        self.assertEqual(mall.store.path.read_bytes(), saved)

    def test_complete104_snapshot_purchase_open_and_cashout_keep_other_progress(self):
        fixture = Path(__file__).parent/'items/reported_discard_input_20261111.json'
        (self.root/'complete.mall.json').write_bytes(fixture.read_bytes())
        mall, handler = self.attach(2220250, 1, name='complete')
        packets = mall.handle_request(0x3a6b, buy_request([(10652,1,16800,0)]))
        result = next(packet for packet in packets if int.from_bytes(packet[4:8],'big')==0x3a6c)
        self.assertEqual(int.from_bytes(result[12:16],'big',signed=True), 0)
        self.assertEqual(mall.store.state.bag_slots, 104)
        before = copy.deepcopy(mall.store.state)
        handler.randbelow = lambda total: 0
        packets, _ = self.use(mall, handler, SOURCE)
        self.assertEqual(code(packets), 0)
        packets, _ = self.use(mall, handler, 2491284, tick=2)
        self.assertEqual(code(packets), 0)
        after = copy.deepcopy(mall.store.state)
        self.assertEqual(after.wallets, dict(before.wallets,bound_points=before.wallets['bound_points']+188))
        for field in ('items','wallets','receipts','next_guid','gift_ready_at'):
            setattr(after, field, getattr(before, field))
        self.assertEqual(after, before)


if __name__ == '__main__':
    unittest.main()
