"""末三神兵福袋的新质料进入真实激活/注解事务；仅系统临时档。"""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, call

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gift_catalog import load_catalog
from native_items import NormalItem
from native_mall_catalog import MallCatalog
from native_shenbing_catalog import ShenbingCatalog
from shenbing_protocol import build_activate_response
from static import test_native_gifts as gift_wire
from static import test_phase31_shenbing_consumers as base
from static import test_phase32_shenbing_consumers as replay_fixture


POOLS = {2490712: (9925, 5808, 36), 2490868: (9963, 375, 36),
         2490871: (9968, 585, 21), 2490554: (9900, 8439, 30)}
EXTRA_CHANCE = dict(numerator=5368709, denominator=268435456)
EXTRA_CHOICES = ((0, 1081501), (2, 1081502), (4, 1081503),
                 (6, 1081601), (8, 1081602), (10, 1081603))
MUYE_CHOICES = {2490712: ((5637, 1081001), (5694, 1081002), (5751, 1081003)),
                2490868: ((360, 1081001), (365, 1081002), (370, 1081003))}


class ShenbingConsumersTests(unittest.TestCase):
    # 复用方法，不继承旧TestCase或将其绑定到本模块，避免额外收集。
    setUp = base.ShenbingConsumersTests.setUp
    emit = base.ShenbingConsumersTests.emit
    connect = base.ShenbingConsumersTests.connect
    snapshot = base.ShenbingConsumersTests.snapshot
    activate = base.ShenbingConsumersTests.activate
    assert_missing_material = base.ShenbingConsumersTests.assert_missing_material
    upgrade = base.ShenbingConsumersTests.upgrade
    assert_hot_cold_replays = replay_fixture.ShenbingConsumersTests.assert_hot_cold_replays

    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()
        cls.gift_catalog = load_catalog()
        cls.shenbing_catalog = ShenbingCatalog()

    def start(self, label, source):
        self.root = self.temp_root / label
        self.root.mkdir()
        self.tick = 100
        initial = []
        for index, (tid, count) in enumerate(((source, 4), (2490554, 1))):
            rule = self.gift_catalog['items'][str(tid)]
            self.assertEqual((rule['mode'], rule['min_level'], rule['max_level'],
                              rule['batch_max'], rule['cooldown_ms'], rule['binding']),
                             ('native_cached_random', 1, 0, 1, 200, 2))
            pool, = rule['cached_pools']
            pool_id, weight, size = POOLS[tid]
            main = pool['groups'][0]
            self.assertEqual((pool['pool_id'], main['total_weight'], len(main['choices'])),
                             (pool_id, weight, size))
            self.assertEqual(main['probability'], dict(numerator=1, denominator=1))
            self.assertEqual(len(pool['groups']), 2 if tid in (2490871, 2490554) else 1)
            if tid == 2490871:
                extra = pool['groups'][1]
                self.assertEqual(extra['probability'], EXTRA_CHANCE)
                self.assertEqual((extra['rounds'], extra['total_weight']), (1, 12))
                self.assertEqual([(c['weight'], c['grants']) for c in extra['choices']],
                                 [(2, [dict(template_id=m, count=1, bound=True, binding=0)])
                                  for _, m in EXTRA_CHOICES])
            initial.append(NormalItem(tid, 10 + index, count, 7 + index, flags=1))
        self.connect(initial)
        self.mall.persist()

    def open_box(self, source_id, ticket, material, *, extra=None, bonus=False):
        self.tick += 1
        self.now[0] += .201
        self.wall += .201
        item = next(i for i in self.mall.store.state.items if i.template_id == source_id)
        raw = gift_wire.request(tick=self.tick, slot=item.position, actor=base.ACTOR)
        before = deepcopy(self.mall.store.state)
        draws = [ticket]
        calls = [call(POOLS[source_id][1])]
        if source_id == 2490871:
            self.assertFalse(bonus)
            draws.append(EXTRA_CHANCE['numerator'] - 1 if extra else EXTRA_CHANCE['numerator'])
            calls.append(call(EXTRA_CHANCE['denominator']))
            if extra:
                draws.append(extra[0])
                calls.append(call(12))
        elif source_id == 2490554:
            self.assertIsNone(extra)
            draws.append(base.BONUS_NUMERATOR - 1 if bonus else base.BONUS_NUMERATOR)
            calls.append(call(base.BONUS_DENOMINATOR))
            if bonus:
                draws.append(0)
                calls.append(call(1))
        else:
            self.assertIsNone(extra)
            self.assertFalse(bonus)
        self.gifts.randbelow = Mock(side_effect=draws)
        self.assertEqual(gift_wire.error(self.gifts.handle_request(0x3e80, raw)), 0)
        self.assertEqual(self.gifts.randbelow.call_args_list, calls)
        wanted = base.stock(before)
        wanted[source_id, 1] -= 1
        wanted[material, 1] += 1
        if extra:
            wanted[extra[1], 1] += 1
        if bonus:
            wanted[1082001, 1] += 50
        self.assertEqual(base.stock(self.mall.store.state), +wanted)
        for field in ('wallets', 'shenbing', 'shenbing_history', 'gift_pity'):
            self.assertEqual(getattr(self.mall.store.state, field), getattr(before, field))
        self.assertEqual(set(self.mall.store.state.receipts) - set(before.receipts),
                         {self.gifts._request_token(raw)})
        return raw

    def activate_and_grow(self, source, weapon, chapter, branches):
        self.start(f'{source}-{chapter}', source)

        def open_material(ticket, material):
            if source == 2490871:
                return self.open_box(source, 0, 1080601, extra=(ticket, material))
            return self.open_box(source, ticket, material)

        boxes = [open_material(ticket, material) for ticket, material in branches[:2]]
        activate = base.shenbing_request(0x76c1, weapon, 1)
        before = self.snapshot()
        packets = self.shenbing.handle_request(0x76c1, activate)
        self.assertEqual(packets[0], build_activate_response(weapon, error=-1))
        self.assertEqual(self.events[-1][1]['reason'], 'Insufficient exchange items')
        self.assertEqual(self.snapshot(), before)
        boxes.append(open_material(*branches[2]))
        plan = self.shenbing_catalog.quote(base.ROLE, self.mall.store.state.shenbing,
                                          dict(action='activate_shenbing', value=weapon), self.wall)
        self.assertEqual(plan['source'], dict(table='ShenbingLevelPttTable', row_id=weapon * 100))
        self.assertEqual(plan['materials'], [dict(template_id=m, count=1) for _, m in branches])
        self.assertEqual(plan['costs'], dict(silver_total=0, shenbing_soul=0))
        before = deepcopy(self.mall.store.state)
        self.activate(weapon, 1)
        wanted = base.stock(before)
        for _, material in branches:
            wanted[material, 1] -= 1
        self.assertEqual(base.stock(self.mall.store.state), +wanted)
        self.assertEqual(self.mall.store.state.wallets, before.wallets)
        # 质料前缀不等于神兵ID：150x属神兵16，160x属神兵17。
        ticket, material = next(pair for pair in branches if pair[1] == 1080000 + chapter)
        self.assertEqual(self.shenbing_catalog.parents[chapter], weapon)
        boxes.append(open_material(ticket, material))
        upgrade = base.shenbing_request(0x76c7, chapter, 2)
        # 对应质料已有1个但缘材不足；失败必须回滚此前暂扣质料及钱包。
        self.assert_missing_material(upgrade)
        boxes.append(self.open_box(2490554, 0, 1080101, bonus=True))
        ack = self.upgrade(upgrade, {material: 1, 1082001: 20}, 200000, 0)
        wanted = Counter({(1080101, 1): 1, (1082001, 1): 30})
        if source == 2490871:
            wanted[1080601, 1] = 4
        self.assertEqual(base.stock(self.mall.store.state), wanted)
        self.assertEqual(self.mall.store.state.shenbing['rows'][weapon]['zhiliao'],
                         {chapter: dict(level=1, timestamp=0)})
        self.assert_hot_cold_replays(boxes, [
            (0x76c1, activate, build_activate_response(weapon, error=0)), (0x76c7, upgrade, ack)])

    def test_extra_baixiaosheng_triplet_activates_weapon16_and_grows_each_chapter(self):
        for chapter in (1501, 1502, 1503):
            with self.subTest(chapter=chapter):
                self.activate_and_grow(2490871, 16, chapter, EXTRA_CHOICES[:3])

    def test_extra_qianrenqianmian_triplet_activates_weapon17_and_grows_each_chapter(self):
        for chapter in (1601, 1602, 1603):
            with self.subTest(chapter=chapter):
                self.activate_and_grow(2490871, 17, chapter, EXTRA_CHOICES[3:])

    def test_both_single_group_pools_supply_muye_triplet_for_each_chapter(self):
        for source, branches in MUYE_CHOICES.items():
            for chapter in (1001, 1002, 1003):
                with self.subTest(source=source, chapter=chapter):
                    self.activate_and_grow(source, 10, chapter, branches)


if __name__ == '__main__':
    unittest.main(verbosity=2)
