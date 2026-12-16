"""两源原奖砭石进入原生喂养成长；事务仅使用系统临时档。"""
from copy import deepcopy
from functools import partial
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, call, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'static')]

from cultivation_adapters import adapters
from gift_catalog import load_catalog
from jingmai_gems import row_for, thresholds
from native_cultivation import Cultivation
from native_items import NormalItem
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from static import test_native_gifts as wire
from static import test_phase30_bianshi_consumers as gem_fixture
from static import test_phase36_stonemother_consumers as mother_fixture


SOURCES = {
    1000723: dict(pool=9516, min_level=1, binding=2, exp=1500, grown_level=2,
                  rewards=(110102, 110202, 110302, 110402, 110502,
                           120102, 120202, 120302, 120402, 120502,
                           130102, 130202, 130302, 130402, 130502)),
    1000812: dict(pool=9342, min_level=10, binding=0, exp=6000, grown_level=5,
                  rewards=(110602, 110702, 110802, 110902,
                           120602, 120702, 120802, 120902, 121002,
                           130602, 130702, 130802, 130902, 131002, 131102, 131202)),
}


class BianshiGrowthTests(unittest.TestCase):
    # 借用断言/请求夹具，不导入或继承旧TestCase，避免重复采集。
    assert_item_success = gem_fixture.BianshiConsumerTests.assert_item_success
    assert_growth_success = gem_fixture.BianshiConsumerTests.assert_growth_success
    assert_replays = gem_fixture.BianshiConsumerTests.assert_replays
    snapshot = mother_fixture.StoneMotherConsumersTests.snapshot
    assert_rejected = mother_fixture.StoneMotherConsumersTests.assert_rejected
    hot_cold_replays = mother_fixture.StoneMotherConsumersTests.hot_cold_replays

    @classmethod
    def setUpClass(cls):
        cls.mall_catalog = MallCatalog()
        catalog = load_catalog()
        cls.gift_rules = {str(source): catalog['items'][str(source)] for source in SOURCES}
        cls.jingmai_adapter = adapters()['jingmai']

    def setUp(self):
        temporary = TemporaryDirectory(prefix='phase37_bianshi_growth_')
        self.addCleanup(temporary.cleanup)
        self.temp_root = Path(temporary.name)
        self.case = wire.GiftTests()
        self.case.now = [100.]
        self.case.events = []
        self.case.catalog = self.mall_catalog
        self.case.gifts = dict(items=deepcopy(self.gift_rules), unsupported={})
        self.enterContext(patch('native_mall.PurchaseStore',
                                partial(PurchaseStore, wall_clock=lambda: 1800000000.)))

    def engine(self, mall):
        return Cultivation(
            mall, self.role, 'phase37-bianshi-growth',
            lambda event, **fields: self.case.events.append((event, fields)),
            adapters={'jingmai': self.jingmai_adapter}, clock=lambda: 1000.)

    def prepare_feed(self, label, source, index, group, ability, *, level=150):
        spec = SOURCES[source]
        reward = spec['rewards'][index]
        self.case.root = self.temp_root / label
        self.case.root.mkdir()
        self.role = dict(wire.ROLE, level=level)
        # 拥有源盒和普通目标的临时夹具，不构造商城或父礼包获取路径。
        mall = self.case.attach([NormalItem(110101, 5, 1, 0),
                                 NormalItem(source, 6, 1, 7, flags=1 if spec['binding'] == 2 else 0)])
        mall.persist()
        cultivation = self.engine(mall)
        gifts = self.case.handler_for(mall, self.role)
        rule = self.gift_rules[str(source)]
        self.assertEqual((rule['mode'], rule['min_level'], rule['max_level'],
                          rule['batch_max'], rule['cooldown_ms'], rule['binding'], rule['script']),
                         ('native_cached_random', spec['min_level'], 0, 1, 200, spec['binding'],
                          f"LuaActorUseRandomBox({spec['pool']})"))
        pool, = rule['cached_pools']
        choices, = pool['groups']
        total = len(spec['rewards'])
        self.assertEqual((pool['pool_id'], choices['rounds'], choices['total_weight'],
                          choices['probability']),
                         (spec['pool'], 1, total, dict(numerator=1, denominator=1)))
        self.assertEqual(choices['choices'], [
            dict(index=n, weight=1, grants=[dict(template_id=template, count=1,
                                                bound=True, binding=0)])
            for n, template in enumerate(spec['rewards'])])

        target_request = wire.request(tick=10, slot=0)
        self.assert_item_success(cultivation.handle_request(0x3e80, target_request))
        target, = mall.store.state.cultivation['jingmai']['gems']
        self.assertEqual((target['group'], target['level'], target['exp']), (10101, 1, 600))
        self.assertFalse(target.get('bound', False))
        target_position = target['position']

        before = deepcopy(mall.store.state)
        gifts.randbelow = Mock(return_value=index)
        opened = wire.request(tick=20, slot=7)
        self.assert_item_success(gifts.handle_request(0x3e80, opened))
        self.assertEqual(gifts.randbelow.call_args_list, [call(total)])
        stone, = mall.store.state.items
        self.assertEqual((stone.template_id, stone.count, stone.flags), (reward, 1, 1))
        for field in ('wallets', 'cultivation', 'cultivation_history', 'gift_pity'):
            self.assertEqual(getattr(mall.store.state, field), getattr(before, field))
        self.assertEqual(set(mall.store.state.receipts) - set(before.receipts),
                         {gifts._request_token(opened)})

        converted = wire.request(tick=30, slot=stone.position)
        self.assert_item_success(cultivation.handle_request(0x3e80, converted))
        self.assertEqual(mall.store.state.items, [])
        feed, = [g for g in mall.store.state.cultivation['jingmai']['gems']
                 if g['position'] != target_position]
        self.assertEqual((feed['group'], feed['level'], feed['exp'], feed['bound']),
                         (group, 1, spec['exp'], True))
        row = row_for(feed)
        self.assertEqual((int(row['m_nBackItemId']), int(row['m_nAbilityType']),
                          int(row['m_nLevelCond'])), (reward, ability, 1))
        self.assertTrue(all(pair == [0, 0] for pair in feed['attachments']))
        grown = mother_fixture.feed_request(target_position, gems=(feed['position'],))
        return mall, cultivation, gifts, opened, (target_request, converted), grown, target_position, feed['position']

    def grow(self, source, mall, cultivation, raw, target_position):
        before = deepcopy(mall.store.state)
        with patch.object(self.jingmai_adapter, 'quote', wraps=self.jingmai_adapter.quote) as quote, \
                patch.object(cultivation, '_charge', wraps=cultivation._charge) as charge, \
                patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
            self.assert_growth_success(cultivation.handle_request(0x45a7, raw))
            self.assertEqual((quote.call_count, charge.call_count, commit.call_count), (1, 1, 1))
        spec = SOURCES[source]
        target, = mall.store.state.cultivation['jingmai']['gems']
        self.assertEqual((target['position'], target['group'], target['level'], target['exp']),
                         (target_position, 10101, spec['grown_level'], 600 + spec['exp']))
        self.assertTrue(target['bound'])
        self.assertEqual(mall.store.state.items, [])
        self.assertEqual(mall.items.bag.items, {})
        for field in ('wallets', 'receipts', 'gift_pity'):
            self.assertEqual(getattr(mall.store.state, field), getattr(before, field))
        self.assertEqual(len(mall.store.state.cultivation_history), len(before.cultivation_history) + 1)
        self.assertLessEqual(thresholds(10101)[spec['grown_level']], target['exp'])
        self.assertLess(target['exp'], thresholds(10101)[spec['grown_level'] + 1])

    def test_both_boxes_reward_gems_feed_exact_exp_and_hot_cold_replay(self):
        for source, index, group, ability in ((1000723, 0, 10201, 0),
                                               (1000812, 15, 33501, 2)):
            with self.subTest(source=source):
                mall, cv, gifts, opened, imports, raw, target, _ = self.prepare_feed(
                    f'growth-{source}', source, index, group, ability)
                self.grow(source, mall, cv, raw, target)
                self.hot_cold_replays(mall, cv, gifts, opened, imports, raw)

    def test_missing_duplicate_and_failed_save_preserve_material_then_same_request_succeeds(self):
        for source, index, group in ((1000723, 7, 20801), (1000812, 8, 22901)):
            with self.subTest(source=source):
                mall, cv, gifts, opened, imports, raw, target, feed = self.prepare_feed(
                    f'rollback-{source}', source, index, group, 1)
                self.assert_rejected(mall, cv, 0x45a7,
                                     mother_fixture.feed_request(target, gems=(65535,), tick=35),
                                     '培养材料不存在或正在镶嵌')
                self.assert_rejected(mall, cv, 0x45a7,
                                     mother_fixture.feed_request(target, gems=(target,), tick=36),
                                     '不能将目标或同一砭石作为重复材料')
                before = self.snapshot(mall)
                duplicate = mother_fixture.feed_request(target, gems=(feed, feed), tick=37)
                self.assertEqual(cv.handle_request(0x45a7, duplicate), [])
                self.assertEqual(self.case.events[-1][1]['error'], 'ACUPOINT duplicate/empty feed')
                self.assertEqual(self.snapshot(mall), before)
                with patch('native_purchase_store._replace_purchase_bytes',
                           side_effect=OSError('phase37 disk full')):
                    self.assert_rejected(mall, cv, 0x45a7, raw, 'phase37 disk full')
                self.grow(source, mall, cv, raw, target)
                self.assert_replays(mall, cv, gifts, opened, imports, raw)

    def test_role_cap_and_original_table_maximum_reject_without_losing_reward(self):
        for source, index, group, ability, level in ((1000723, 14, 31401, 2, 20),
                                                     (1000812, 0, 11701, 0, 50)):
            with self.subTest(source=source, boundary='role-cap'):
                mall, cv, _, _, _, raw, target, _ = self.prepare_feed(
                    f'role-cap-{source}', source, index, group, ability, level=level)
                cap = level // 10
                self.assertEqual(thresholds(10101)[cap], 1500 if source == 1000723 else 6000)
                self.assert_rejected(mall, cv, 0x45a7, raw,
                                     '所选材料超过当前等级上限，请减少数量以免浪费')
                # 只改变临时角色的等级输入；失败身份没有变成成功回执。
                self.role = dict(self.role, level=level + 10)
                self.grow(source, mall, self.engine(mall), raw, target)
        with self.subTest(boundary='original-table-max20'):
            mall, cv, _, _, _, raw, target, _ = self.prepare_feed(
                'table-cap', 1000812, 0, 11701, 0, level=250)
            bounds = thresholds(10101)
            self.assertEqual((max(bounds), bounds[20]), (20, 126200))
            proposed = deepcopy(mall.store.state)
            # 合法最高级存档边界预置，不声称本测试逐级培养到了20级。
            next(g for g in proposed.cultivation['jingmai']['gems']
                 if g['position'] == target).update(level=20, exp=bounds[20])
            mall.store._commit(proposed)
            mall._restore()
            self.assert_rejected(mall, cv, 0x45a7, raw, '砭石已达到当前角色等级允许的上限')


if __name__ == '__main__':
    unittest.main(verbosity=2)
