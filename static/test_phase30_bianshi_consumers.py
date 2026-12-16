"""蓝紫砭石盒实际开出、入库与原生培养消费；全部使用系统临时档。"""
from copy import deepcopy
from functools import partial
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cultivation_adapters import adapters
from gift_catalog import load_catalog
from jingmai_gems import thresholds
from native_cultivation import Cultivation
from native_items import NormalItem
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from static import test_native_gifts as fixtures


class BianshiConsumerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mall_catalog = MallCatalog()
        catalog = load_catalog()
        cls.gift_rules = {key: catalog['items'][key] for key in ('1000724', '1000725')}
        cls.jingmai_adapter = adapters()['jingmai']

    def setUp(self):
        temporary = TemporaryDirectory(prefix='phase30_bianshi_')
        self.addCleanup(temporary.cleanup)
        self.case = fixtures.GiftTests()
        self.case.root = Path(temporary.name)
        self.case.now = [100.]
        self.case.events = []
        self.case.catalog = self.mall_catalog
        self.case.gifts = dict(items=deepcopy(self.gift_rules), unsupported={})
        self.role = dict(fixtures.ROLE, level=150)
        self.enterContext(patch('native_mall.PurchaseStore',
                                partial(PurchaseStore, wall_clock=lambda: 1800000000.)))

    def engine(self, mall):
        return Cultivation(
            mall, self.role, 'phase30-bianshi',
            lambda event, **fields: self.case.events.append((event, fields)),
            adapters={'jingmai': self.jingmai_adapter}, clock=lambda: 1000.)

    def assert_item_success(self, packets):
        self.assertIsNotNone(packets)
        result, = [packet for packet in packets if fixtures.op(packet) == 0x3e81]
        self.assertEqual(struct.unpack_from('>i', result, 13)[0], 0, self.case.events)

    def assert_growth_success(self, packets):
        self.assertIsNotNone(packets)
        result, = [packet for packet in packets if fixtures.op(packet) == 0x45a8]
        self.assertEqual(struct.unpack_from('>i', result, 12)[0], 0, self.case.events)

    def assert_replays(self, mall, cultivation, gift_handler, open_request, import_requests, grow_request):
        before = deepcopy(mall.store.state)
        saved = mall.store.path.read_bytes()
        with patch.object(mall.store, '_commit', side_effect=AssertionError('重放不得再次提交')), \
                patch.object(cultivation, '_charge', side_effect=AssertionError('重放不得再次扣费')), \
                patch.object(self.jingmai_adapter, 'quote', side_effect=AssertionError('重放不得重新报价')), \
                patch('jingmai_gems.import_item_quote', side_effect=AssertionError('重放不得重新导入')), \
                patch.object(gift_handler, 'randbelow', side_effect=AssertionError('重放不得重新抽取')):
            self.assert_item_success(gift_handler.handle_request(0x3e80, open_request))
            for request in import_requests:
                self.assert_item_success(cultivation.handle_request(0x3e80, request))
            self.assert_growth_success(cultivation.handle_request(0x45a7, grow_request))
        self.assertEqual(mall.store.state, before)
        self.assertEqual(mall.store.path.read_bytes(), saved)

    def exercise_consumer(self, source, reward, added_exp, expected_level):
        mall = self.case.attach([
            NormalItem(110101, 5, 1, 0),
            NormalItem(source, 6, 1, 7, flags=1)])
        cultivation = self.engine(mall)
        gift_handler = self.case.handler_for(mall, self.role)
        gift_handler.randbelow = Mock(return_value=0)
        self.assertEqual((self.gift_rules[str(source)]['min_level'],
                          self.gift_rules[str(source)]['batch_max'],
                          self.gift_rules[str(source)]['cooldown_ms']), (1, 1, 200))

        # Seed the target through its real item-use consumer, without writing
        # an invented gem level or experience directly into cultivation.
        target_request = fixtures.request(tick=10, slot=0)
        self.assert_item_success(cultivation.handle_request(0x3e80, target_request))
        target, = mall.store.state.cultivation['jingmai']['gems']
        self.assertEqual((target['group'], target['level'], target['exp']), (10101, 1, 600))
        self.assertFalse(target.get('bound', False))
        target_position = target['position']

        open_request = fixtures.request(tick=20, slot=7)
        self.assert_item_success(gift_handler.handle_request(0x3e80, open_request))
        self.assertGreater(gift_handler.randbelow.call_count, 0)
        self.assertNotIn(source, {item.template_id for item in mall.store.state.items})
        stone, = [item for item in mall.store.state.items if item.template_id == reward]
        self.assertEqual((stone.count, stone.flags), (1, 1))
        source_guid = stone.guid

        import_request = fixtures.request(tick=30, slot=stone.position)
        self.assert_item_success(cultivation.handle_request(0x3e80, import_request))
        self.assertNotIn(source_guid, {item.guid for item in mall.store.state.items})
        feed, = [gem for gem in mall.store.state.cultivation['jingmai']['gems']
                 if gem['position'] != target_position]
        self.assertEqual(feed['exp'], added_exp)
        self.assertTrue(feed['bound'])
        self.assertEqual(len(mall.store.state.cultivation_history), 2)
        wallets = deepcopy(mall.store.state.wallets)

        # Original 45A7: target16, gemCount16, sourceGem16, itemCount16.
        body = struct.pack('>4H', target_position, 1, feed['position'], 0)
        grow_request = struct.pack('>IIQQI', 28 + len(body), 0x45a7, 40, mall.actor, 0x45a7) + body
        with patch.object(self.jingmai_adapter, 'quote', wraps=self.jingmai_adapter.quote) as quote, \
                patch.object(cultivation, '_charge', wraps=cultivation._charge) as charge, \
                patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
            self.assert_growth_success(cultivation.handle_request(0x45a7, grow_request))
            self.assertEqual((quote.call_count, charge.call_count, commit.call_count), (1, 1, 1))
        grown, = mall.store.state.cultivation['jingmai']['gems']
        self.assertEqual((grown['position'], grown['group'], grown['level'], grown['exp']),
                         (target_position, 10101, expected_level, 600 + added_exp))
        self.assertTrue(grown['bound'])
        self.assertLessEqual(thresholds(10101)[expected_level], grown['exp'])
        self.assertLess(grown['exp'], thresholds(10101)[expected_level + 1])
        self.assertEqual(mall.store.state.wallets, wallets)
        self.assertEqual(len(mall.store.state.cultivation_history), 3)
        self.assertEqual(len(mall.store.state.receipts), 1)

        self.assert_replays(mall, cultivation, gift_handler, open_request,
                            (target_request, import_request), grow_request)
        saved = mall.store.path.read_bytes()
        expected = deepcopy(mall.store.state)
        # Cold loading restores the existing empty gem-page selection in memory.
        expected.cultivation['jingmai'].setdefault('selections', [[]])
        with patch('native_purchase_store._replace_purchase_bytes',
                   side_effect=AssertionError('冷加载不得写盘')):
            loaded = self.case.attach()
        self.assertEqual(loaded.store.path.read_bytes(), saved)
        self.assertEqual(loaded.store.state, expected)
        self.assert_replays(loaded, self.engine(loaded), self.case.handler_for(loaded, self.role),
                            open_request, (target_request, import_request), grow_request)

    def test_blue_box_stone_is_consumed_into_saved_growth_and_replays(self):
        self.exercise_consumer(1000724, 110103, 3000, 3)

    def test_purple_box_stone_is_consumed_into_saved_growth_and_replays(self):
        self.exercise_consumer(1000725, 110602, 6000, 5)


if __name__ == '__main__':
    unittest.main()
