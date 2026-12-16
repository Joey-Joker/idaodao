"""两源劫火石母进入原生经脉培养；所有事务仅系统TemporaryDirectory。"""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from functools import partial
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, call, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'static')]

from cultivation_adapters import adapters
from gift_catalog import load_catalog
from jingmai_gems import import_item_quote, item_catalog, thresholds
from native_cultivation import Cultivation
from native_items import NormalItem
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from static import test_native_gifts as wire
from static import test_phase30_bianshi_consumers as gem_fixture


SOURCES = {1001049: (9722, 4013), 1001050: (9723, 4048)}
MOTHER = 140102


def stock(state):
    result = Counter()
    for item in state.items:
        result[item.template_id, item.flags] += item.count
    return result


def feed_request(position, *, gems=(), items=(), tick=40):
    body = struct.pack('>HH', position, len(gems))
    body += b''.join(struct.pack('>H', p) for p in gems)
    body += struct.pack('>H', len(items))
    body += b''.join(struct.pack('>HH', slot, count) for slot, count in items)
    return struct.pack('>IIQQI', 28 + len(body), 0x45a7, tick, wire.ACTOR, 0x45a7) + body


class StoneMotherConsumersTests(unittest.TestCase):
    # 只借用普通断言方法，不继承/导入旧TestCase，避免重复采集。
    assert_item_success = gem_fixture.BianshiConsumerTests.assert_item_success
    assert_growth_success = gem_fixture.BianshiConsumerTests.assert_growth_success
    assert_replays = gem_fixture.BianshiConsumerTests.assert_replays

    @classmethod
    def setUpClass(cls):
        cls.mall_catalog = MallCatalog()
        catalog = load_catalog()
        cls.gift_rules = {str(t): catalog['items'][str(t)] for t in SOURCES}
        cls.jingmai_adapter = adapters()['jingmai']

    def setUp(self):
        temporary = TemporaryDirectory(prefix='phase36_stonemother_')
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
        return Cultivation(mall, self.role, 'phase36-stonemother',
                           lambda event, **fields: self.case.events.append((event, fields)),
                           adapters={'jingmai': self.jingmai_adapter}, clock=lambda: 1000.)

    def attach(self, label, source, *, level=150, count=1, initial=None):
        self.case.root = self.temp_root / label
        self.case.root.mkdir()
        self.role = dict(wire.ROLE, level=level)
        initial = [NormalItem(110101, 5, 1, 0)] if initial is None else initial
        mall = self.case.attach([*initial, NormalItem(source, 6, count, 7, flags=1)])
        mall.persist()
        rule = self.gift_rules[str(source)]
        pool_id, total = SOURCES[source]
        self.assertEqual((rule['mode'], rule['min_level'], rule['max_level'],
                          rule['batch_max'], rule['cooldown_ms'], rule['binding'], rule['script']),
                         ('native_cached_random', 1, 0, 1, 200, 2,
                          f'LuaActorUseRandomBox({pool_id})'))
        pool, = rule['cached_pools']
        group, = pool['groups']
        self.assertEqual((pool['pool_id'], len(group['choices']), group['total_weight'],
                          group['rounds'], group['probability']),
                         (pool_id, 52, total, 1, dict(numerator=1, denominator=1)))
        self.assertEqual(group['choices'][-1], dict(index=51, weight=1200, grants=[
            dict(template_id=MOTHER, count=1, bound=True, binding=0)]))
        self.assertEqual((item_catalog()[str(MOTHER)]['ext_param_type'],
                          item_catalog()[str(MOTHER)]['type_param'],
                          item_catalog()[str(MOTHER)]['stack_limit']), (13, 65002, 9999))
        self.assertEqual(thresholds(65002), {0: 0, 1: 10000})
        return mall, self.engine(mall), self.case.handler_for(mall, self.role)

    def snapshot(self, mall):
        return (deepcopy(mall.store.state), deepcopy(mall.items.bag.items),
                mall.store.path.read_bytes(), mall.store.persisted_sha256)

    def import_target(self, mall, cultivation):
        raw = wire.request(tick=10, slot=0)
        self.assert_item_success(cultivation.handle_request(0x3e80, raw))
        target, = mall.store.state.cultivation['jingmai']['gems']
        self.assertEqual((target['group'], target['level'], target['exp']), (10101, 1, 600))
        self.assertFalse(target.get('bound', False))
        return raw, target['position']

    def open_mother(self, mall, gifts, source):
        box, = [i for i in mall.store.state.items if i.template_id == source]
        raw = wire.request(tick=20, slot=box.position)
        before = deepcopy(mall.store.state)
        gifts.randbelow = Mock(return_value=SOURCES[source][1] - 1)
        self.assert_item_success(gifts.handle_request(0x3e80, raw))
        self.assertEqual(gifts.randbelow.call_args_list, [call(SOURCES[source][1])])
        wanted = stock(before)
        wanted[source, 1] -= 1
        wanted[MOTHER, 1] += 1
        self.assertEqual(stock(mall.store.state), +wanted)
        for field in ('wallets', 'cultivation', 'cultivation_history', 'gift_pity'):
            self.assertEqual(getattr(mall.store.state, field), getattr(before, field))
        self.assertEqual(set(mall.store.state.receipts) - set(before.receipts),
                         {gifts._request_token(raw)})
        mother, = [i for i in mall.store.state.items if i.template_id == MOTHER]
        self.assertEqual((mother.count, mother.flags), (1, 1))
        return raw, mother

    def assert_rejected(self, mall, cultivation, mid, raw, reason):
        before = self.snapshot(mall)
        result_mid, offset = (0x3e81, 13) if mid == 0x3e80 else (0x45a8, 12)
        packets = cultivation.handle_request(mid, raw)
        result, = [p for p in packets if wire.op(p) == result_mid]
        self.assertEqual(struct.unpack_from('>i', result, offset)[0], -120008)
        self.assertEqual(self.case.events[-1][1]['error'], reason)
        self.assertEqual(self.snapshot(mall), before)

    def grow(self, mall, cultivation, raw, target):
        before = deepcopy(mall.store.state)
        with patch.object(self.jingmai_adapter, 'quote', wraps=self.jingmai_adapter.quote) as quote, \
                patch.object(cultivation, '_charge', wraps=cultivation._charge) as charge, \
                patch.object(mall.store, '_commit', wraps=mall.store._commit) as commit:
            self.assert_growth_success(cultivation.handle_request(0x45a7, raw))
            self.assertEqual((quote.call_count, charge.call_count, commit.call_count), (1, 1, 1))
        grown, = [g for g in mall.store.state.cultivation['jingmai']['gems']
                  if g['position'] == target]
        self.assertEqual((grown['group'], grown['level'], grown['exp']), (10101, 7, 10600))
        self.assertTrue(grown['bound'])
        self.assertEqual(mall.store.state.wallets, before.wallets)
        self.assertEqual(mall.store.state.receipts, before.receipts)
        self.assertEqual(mall.store.state.gift_pity, before.gift_pity)
        self.assertEqual(len(mall.store.state.cultivation_history),
                         len(before.cultivation_history) + 1)

    def hot_cold_replays(self, mall, cultivation, gifts, opened, imports, grown):
        self.assert_replays(mall, cultivation, gifts, opened, imports, grown)
        before = self.snapshot(mall)
        expected = deepcopy(mall.store.state)
        expected.cultivation['jingmai'].setdefault('selections', [[]])
        with patch('native_purchase_store._replace_purchase_bytes',
                   side_effect=AssertionError('cold load must not write')):
            loaded = self.case.attach()
        self.assertEqual(loaded.store.state, expected)
        self.assertEqual(loaded.store.path.read_bytes(), before[2])
        self.assertEqual(loaded.store.persisted_sha256, before[3])
        self.assert_replays(loaded, self.engine(loaded), self.case.handler_for(loaded, self.role),
                            opened, imports, grown)

    def test_both_sources_direct_feed_rolls_back_then_consumes_and_hot_cold_replays(self):
        for source in SOURCES:
            with self.subTest(source=source):
                mall, cultivation, gifts = self.attach(f'direct-{source}', source)
                imported, target = self.import_target(mall, cultivation)
                opened, mother = self.open_mother(mall, gifts, source)
                too_many = feed_request(target, items=((mother.position, 2),), tick=39)
                self.assert_rejected(mall, cultivation, 0x45a7, too_many, '培养材料数量或绑定标记不符')
                grown = feed_request(target, items=((mother.position, 1),))
                with patch('native_purchase_store._replace_purchase_bytes',
                           side_effect=OSError('phase36 disk full')):
                    self.assert_rejected(mall, cultivation, 0x45a7, grown, 'phase36 disk full')
                self.grow(mall, cultivation, grown, target)
                self.assertEqual(mall.store.state.items, [])
                self.hot_cold_replays(mall, cultivation, gifts, opened, (imported,), grown)

    def test_both_sources_imported_mother_is_consumed_as_gem_and_hot_cold_replays(self):
        for source in SOURCES:
            with self.subTest(source=source):
                mall, cultivation, gifts = self.attach(f'imported-{source}', source)
                imported, target = self.import_target(mall, cultivation)
                opened, mother = self.open_mother(mall, gifts, source)
                converted = wire.request(tick=30, slot=mother.position)
                self.assert_item_success(cultivation.handle_request(0x3e80, converted))
                feed, = [g for g in mall.store.state.cultivation['jingmai']['gems']
                         if g['position'] != target]
                self.assertEqual((feed['group'], feed['level'], feed['exp'], feed['bound']),
                                 (65002, 1, 10000, True))
                self.assertEqual(mall.store.state.items, [])
                grown = feed_request(target, gems=(feed['position'],))
                self.grow(mall, cultivation, grown, target)
                self.assertEqual(len(mall.store.state.cultivation['jingmai']['gems']), 1)
                self.hot_cold_replays(mall, cultivation, gifts, opened,
                                      (imported, converted), grown)

    def test_native_gem_capacity350_and_original_inventory_stack9999_remain_enforced(self):
        with self.subTest(boundary='gem_bag_350'):
            mall, cultivation, gifts = self.attach('full-gem-bag', 1001049)
            self.import_target(mall, cultivation)
            proposed = deepcopy(mall.store.state)
            # 容量预置只用原import quote生成349个未培养目标，不冒称349笔导入事务。
            progress = proposed.cultivation['jingmai']
            for _ in range(349):
                progress = import_item_quote(self.role, progress, 110101)['progress']
            proposed.cultivation['jingmai'] = progress
            mall.store._commit(proposed)
            mall._restore()
            self.assertEqual(len(progress['gems']), 350)
            _, mother = self.open_mother(mall, gifts, 1001049)
            self.assert_rejected(mall, cultivation, 0x3e80,
                                 wire.request(tick=30, slot=mother.position), '砭石背包已满')
            self.grow(mall, cultivation, feed_request(0, items=((mother.position, 1),)), 0)
            self.assertEqual(mall.store.state.items, [])
            self.assertEqual(len(mall.store.state.cultivation['jingmai']['gems']), 350)
        with self.subTest(boundary='inventory_stack_9999'):
            # 原上限容量预置；仅此边界用已满石母堆叠，不用作培养成功的材料来源。
            initial = [NormalItem(2002018, 100 + p, 9999, p, flags=1)
                       for p in range(32) if p not in (0, 7)]
            initial.append(NormalItem(MOTHER, 5, 9999, 0, flags=1))
            mall, _, gifts = self.attach('full-inventory', 1001050, count=2, initial=initial)
            raw = wire.request(tick=20, slot=7)
            gifts.randbelow = Mock(return_value=4047)
            before = self.snapshot(mall)
            self.assertLess(wire.error(gifts.handle_request(0x3e80, raw)), 0)
            self.assertEqual(gifts.randbelow.call_args_list, [call(4048)])
            self.assertEqual(self.snapshot(mall), before)
            proposed = deepcopy(mall.store.state)
            proposed.items = [replace(i, count=1) if i.template_id == 1001050 else i
                              for i in proposed.items]
            mall.store._commit(proposed)
            mall._restore()
            self.case.now[0] += .201
            self.assert_item_success(gifts.handle_request(0x3e80, wire.request(tick=21, slot=7)))
            mothers = [i for i in mall.store.state.items if i.template_id == MOTHER]
            self.assertEqual(sorted((i.count, i.flags) for i in mothers), [(1, 1), (9999, 1)])
            self.assertEqual(len(mall.store.state.items), 32)

    def test_role_cap_and_original_table_maximum_reject_without_material_or_state_loss(self):
        with self.subTest(boundary='role_level_70_then_80'):
            mall, cultivation, gifts = self.attach('role-cap', 1001049, level=70)
            self.import_target(mall, cultivation)
            _, mother = self.open_mother(mall, gifts, 1001049)
            self.assertEqual(thresholds(10101)[7], 10500)
            raw = feed_request(0, items=((mother.position, 1),))
            self.assert_rejected(mall, cultivation, 0x45a7, raw,
                                 '所选材料超过当前等级上限，请减少数量以免浪费')
            # 仅切换临时角色输入；原角色等级/插槽规则没有修改。
            self.role = dict(self.role, level=80)
            self.grow(mall, self.engine(mall), raw, 0)
            self.assertEqual(mall.store.state.items, [])
        with self.subTest(boundary='original_table_max20'):
            mall, cultivation, gifts = self.attach('table-cap', 1001050, level=250)
            self.import_target(mall, cultivation)
            bounds = thresholds(10101)
            self.assertEqual((max(bounds), bounds[20]), (20, 126200))
            proposed = deepcopy(mall.store.state)
            # 原表最高级合法边界预置，不声称本测试用石母逐级升到了20级。
            proposed.cultivation['jingmai']['gems'][0].update(level=20, exp=bounds[20])
            mall.store._commit(proposed)
            mall._restore()
            _, mother = self.open_mother(mall, gifts, 1001050)
            self.assert_rejected(mall, cultivation, 0x45a7,
                                 feed_request(0, items=((mother.position, 1),)),
                                 '砭石已达到当前角色等级允许的上限')


if __name__ == '__main__':
    unittest.main(verbosity=2)
