"""瑞雪典藏原始奖池、非循环保底及临时档开盒回归。"""
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
import json
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gift_catalog import load_catalog
import gift_pity_rules as pity
from native_gifts import Gifts
from native_items import NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
from static.test_native_gifts import ACTOR, ROLE, error, op, request


ROOT = Path(__file__).resolve().parents[1]
GIFT = 2491676
VOUCHER = 18010010
DROPS = tuple(range(11396, 11412))
PITY = {
    11398: (5, 0), 11399: (10, 0), 11400: (25, 0),
    11401: (50, 0), 11402: (75, 0), 11403: (100, 0),
    11406: (105, 0), 11407: (110, 0), 11408: (125, 0),
    11409: (150, 0), 11410: (175, 0), 11411: (200, 0),
}
BATCH_REWARDS = Counter({
    VOUCHER: 999, 1801578: 1001, 2491496: 60,
    2491675: 60, 2491494: 40, 2491433: 10,
})


class SnowCollectorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mall_catalog = MallCatalog()
        cls.catalog = load_catalog()
        cls.rule = cls.catalog['items'].get(str(GIFT))
        cls.audit = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='phase28-snow-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.now = [100.]
        self.events = []

    def attach(self, source_count=None):
        effect = SimpleNamespace(powers={0: (100, 280), 1: (100, 500)},
                                 ready_at={}, clock=lambda: self.now[0])
        initial = [] if source_count is None else [NormalItem(GIFT, 5, source_count, 7, flags=1)]
        bag = SimpleNamespace(items={(i.container, i.position): i for i in initial},
                              effect_handler=effect)
        items = SimpleNamespace(actor=ACTOR, save_path=self.root / f'{ACTOR}.json', bag=bag,
                                transfers=SimpleNamespace(stack_limits={}))
        emit = lambda event, **fields: self.events.append((event, fields))
        mall = Mall(items, 'phase28-snow', emit, catalog=self.mall_catalog)
        handler = Gifts(mall, dict(ROLE, model='00000000'), 'phase28-snow', emit,
                        catalog=self.catalog, clock=lambda: self.now[0], randbelow=lambda size: 0)
        return mall, handler

    @staticmethod
    def stock(state):
        result = Counter()
        for item in state.items:
            result[item.template_id] += item.count
        return result

    def assert_progress_packet(self, packets, progress):
        wire = next(packet[12:] for packet in packets if op(packet) == pity.SNAPSHOT)
        self.assertEqual(struct.unpack_from('>ii', wire), (1, len(progress)))
        self.assertEqual(list(struct.iter_unpack('>HHH', wire[8:])),
                         sorted((int(key), *record) for key, record in progress.items()))

    def test_catalog_original_16_choices_and_exact_noncycle_thresholds(self):
        self.assertIsNone(self.catalog['unsupported'].get(str(GIFT)))
        self.assertIsNotNone(self.rule)
        self.assertEqual((self.rule['mode'], self.rule['batch_max']), (pity.MODE, 999))
        self.assertEqual(self.rule['pity_rules'], PITY)
        self.assertEqual({str(drop): pity.LIMITS[str(drop)] for drop in PITY},
                         {str(drop): limit for drop, (limit, _) in PITY.items()})
        self.assertEqual(self.rule['script'],
                         'AddGoods(18010010,1*GetItemBatchUseCount(),true);'
                         'for i=1,GetItemBatchUseCount() do ItemGiftDropReward(1161) end')
        self.assertEqual(self.rule['grants'],
                         [dict(template_id=VOUCHER, count=1, bound=True, binding=2)])
        self.assertEqual(self.rule.get('wallet_grants', []), [])
        pool, = self.rule['weighted_draws']
        self.assertEqual((pool['control_id'], pool['total_weight']), (1161, 35470))
        self.assertEqual(tuple(choice['drop_id'] for choice in pool['choices']), DROPS)
        self.assertEqual([choice['weight'] for choice in pool['choices']],
                         [5500, 8000, 3000, 1000, 150, 50, 30, 5] * 2)
        original = {drop['id']: drop for drop in self.audit['drops']}
        for choice in pool['choices']:
            drop = original[choice['drop_id']]
            reward = self.audit['rewards'][str(drop['reward_id'])]
            self.assertEqual((choice['reward_id'], choice['weight']), (drop['reward_id'], drop['prob']))
            self.assertEqual((drop['type'], drop['guarantee_num'], drop['guarantee_cycle']),
                             (1, *PITY[drop['id']]) if drop['id'] in PITY else (0, 0, 0))
            self.assertEqual([(g['template_id'], g['count'], g['bound']) for g in choice['grants']],
                             list(zip(reward['item_ids'], reward['item_counts'],
                                      map(bool, reward['item_bind']), strict=True)))
            self.assertEqual(choice['wallets'], [])

    def test_all_original_weight_interval_boundaries(self):
        pool, = self.rule['weighted_draws']
        offset = 0
        for choice in pool['choices']:
            for ticket in (offset, offset + choice['weight'] - 1):
                with self.subTest(drop=choice['drop_id'], ticket=ticket):
                    progress = {}
                    grants, outcomes, wallets = pity.draw(self.rule, 1, progress, lambda size: ticket)
                    self.assertEqual(outcomes, [dict(control_id=1161, drop_id=choice['drop_id'],
                                                    reward_id=choice['reward_id'], guaranteed=False)])
                    self.assertEqual(grants, [(self.rule['grants'][0], 1),
                                              *((grant, 1) for grant in choice['grants'])])
                    self.assertEqual(wallets, [])
                    pity.validate(progress)
            offset += choice['weight']
        self.assertEqual(offset, 35470)

    def test_all_twelve_guarantees_once_at_original_thresholds(self):
        progress = {}
        _, outcomes, _ = pity.draw(self.rule, 200, progress, lambda size: 0)
        self.assertEqual([(number, outcome['drop_id']) for number, outcome in enumerate(outcomes, 1)
                          if outcome['guaranteed']],
                         [(limit, drop) for drop, (limit, _) in PITY.items()])
        self.assertEqual(progress, {str(drop): [0, 1] for drop in PITY})
        pity.validate(progress)
        _, later, _ = pity.draw(self.rule, 200, progress, lambda size: 0)
        self.assertTrue(all(outcome['drop_id'] == 11396 and not outcome['guaranteed'] for outcome in later))
        self.assertEqual(progress, {str(drop): [0, 1] for drop in PITY})

    def test_early_random_hit_suppresses_its_noncycle_guarantee(self):
        progress = {}
        _, first, _ = pity.draw(self.rule, 1, progress, lambda size: 13500)
        self.assertEqual((first[0]['drop_id'], first[0]['guaranteed']), (11398, False))
        _, later, _ = pity.draw(self.rule, 9, progress, lambda size: 0)
        self.assertNotIn(11398, [outcome['drop_id'] for outcome in later])
        self.assertEqual(progress['11398'], [0, 1])
        self.assertEqual((later[-1]['drop_id'], later[-1]['guaranteed']), (11399, True))
        pity.validate(progress)

    def test_999_batch_aggregates_and_preserves_fixed_bound_items(self):
        progress = {}
        planned, outcomes, wallets = pity.draw(self.rule, 999, progress, lambda size: 0)
        totals = Counter()
        for grant, multiplier in planned:
            totals[grant['template_id']] += grant['count'] * multiplier
            self.assertIs(grant['bound'], True)
        self.assertEqual(totals, BATCH_REWARDS)
        self.assertEqual(len(planned), 14)
        self.assertEqual((len(outcomes), sum(o['guaranteed'] for o in outcomes)), (999, 12))
        self.assertEqual(wallets, [])
        self.assertEqual(progress, {str(drop): [0, 1] for drop in PITY})
        pity.validate(progress)

    def test_temp_999_open_receipt_replay_and_cold_read(self):
        mall, handler = self.attach(1000)
        mall.persist()
        wallets = dict(mall.store.state.wallets)
        raw = request(tick=28001, batch=999)
        packets = handler.handle_request(0x3e80, raw)
        self.assertEqual(error(packets), 0)
        self.assertEqual(self.stock(mall.store.state), BATCH_REWARDS + Counter({GIFT: 1}))
        self.assertTrue(all(item.flags & 1 for item in mall.store.state.items))
        self.assertEqual(mall.store.state.wallets, wallets)
        self.assertEqual(mall.store.state.gift_pity, {str(drop): [0, 1] for drop in PITY})
        self.assert_progress_packet(packets, mall.store.state.gift_pity)
        receipt, = mall.store.state.receipts.values()
        self.assertEqual(len(receipt['lines']), 14)
        saved = mall.store.path.read_bytes()
        saved_doc = json.loads(saved)
        self.assertEqual(saved_doc['gift_pity'], mall.store.state.gift_pity)
        handler.randbelow = lambda size: self.fail('回执重放不得再次抽奖')
        self.assertEqual(error(handler.handle_request(0x3e80, raw)), 0)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        cold, replay = self.attach()
        self.assertEqual(self.stock(cold.store.state), BATCH_REWARDS + Counter({GIFT: 1}))
        self.assertEqual(cold.store.state.gift_pity, mall.store.state.gift_pity)
        self.assertEqual(cold.store.state.receipts, mall.store.state.receipts)
        self.assertEqual(cold.store.state.wallets, wallets)
        replay.randbelow = lambda size: self.fail('冷读后的原回执不得再次抽奖')
        packets = replay.handle_request(0x3e80, raw)
        self.assertEqual(error(packets), 0)
        self.assert_progress_packet(packets, cold.store.state.gift_pity)
        self.assertEqual(cold.store.path.read_bytes(), saved)
        self.assertEqual(sum(event == 'gift_opened' for event, _ in self.events), 1)

    def test_temp_four_misses_cold_fifth_guarantee(self):
        mall, handler = self.attach(6)
        mall.persist()
        self.assertEqual(error(handler.handle_request(0x3e80, request(tick=28002, batch=4))), 0)
        self.assertEqual(mall.store.state.gift_pity, {str(drop): [4, 0] for drop in PITY})
        cold, handler = self.attach()
        self.assertEqual(cold.store.state.gift_pity, {str(drop): [4, 0] for drop in PITY})
        self.now[0] += 1
        handler.randbelow = lambda size: self.fail('第5盒保底不应调用随机数')
        raw = request(tick=28003)
        packets = handler.handle_request(0x3e80, raw)
        self.assertEqual(error(packets), 0)
        expected = {str(drop): [5, 0] for drop in PITY} | {'11398': [0, 1]}
        self.assertEqual(cold.store.state.gift_pity, expected)
        self.assertEqual(self.stock(cold.store.state), Counter({GIFT: 1, VOUCHER: 5, 1801578: 7}))
        self.assert_progress_packet(packets, expected)
        saved = cold.store.path.read_bytes()
        self.assertEqual(error(handler.handle_request(0x3e80, raw)), 0)
        self.assertEqual(cold.store.path.read_bytes(), saved)
        reloaded, _ = self.attach()
        self.assertEqual(reloaded.store.state.gift_pity, expected)
        self.assertEqual(reloaded.store.state.receipts, cold.store.state.receipts)
        self.assertEqual(self.stock(reloaded.store.state), self.stock(cold.store.state))
        pity.validate(reloaded.store.state.gift_pity)

    def test_temp_batch_over_original_limit_rejects_before_random(self):
        mall, handler = self.attach(1000)
        mall.persist()
        saved = mall.store.path.read_bytes()
        handler.randbelow = lambda size: self.fail('超出原批量上限不得抽奖')
        self.assertLess(error(handler.handle_request(0x3e80, request(tick=28004, batch=1000))), 0)
        self.assertEqual(mall.store.path.read_bytes(), saved)


if __name__ == '__main__':
    unittest.main()
