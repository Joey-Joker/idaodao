"""七源中的六种直接质料盒到原表神兵消费；事务仅系统临时档。"""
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
from static import test_native_gifts as gift_wire
from static import test_phase31_shenbing_consumers as base
from static import test_phase32_shenbing_consumers as replay_fixture
from static import test_phase33_shenbing_consumers as consumer_fixture


# pool, total weight, minimum level, cooldown, exact original script.
CONTRACTS = {
    88302: (217, 3, 30, 0, 'LuaActorUseRandomBox(217)'),
    1801057: (9953, 3, 1, 200, 'LuaActorUseRandomBox(9953);'),
    1801058: (9954, 3, 1, 200, 'LuaActorUseRandomBox(9954);'),
    2460008: (9952, 30, 1, 200, 'LuaActorUseRandomBox(9952)'),
    2490542: (9895, 30, 1, 200, 'LuaActorUseRandomBox(9895)'),
    2490667: (9919, 1425, 1, 200, 'LuaActorUseRandomBox(9919)'),
}
CHOICES = {
    88302: tuple((1080800 + i, 1) for i in (1, 2, 3)),
    1801057: tuple((1081000 + i, 1) for i in (1, 2, 3)),
    1801058: tuple((1081200 + i, 1) for i in (1, 2, 3)),
    2460008: tuple((1081200 + i, 10) for i in (1, 2, 3)),
    2490542: tuple((1081100 + i, 10) for i in (1, 2, 3)),
    2490667: tuple((1080000 + weapon * 100 + i, weight)
                   for weapon, weight in ((6, 100), (7, 100), (8, 100),
                                          (9, 100), (11, 50), (12, 25))
                   for i in (1, 2, 3)),
}


class MaterialConsumersTests(unittest.TestCase):
    # 只借用方法，不继承或导入旧TestCase，避免重复收集。
    setUp = base.ShenbingConsumersTests.setUp
    emit = base.ShenbingConsumersTests.emit
    connect = base.ShenbingConsumersTests.connect
    snapshot = base.ShenbingConsumersTests.snapshot
    activate = base.ShenbingConsumersTests.activate
    assert_missing_material = base.ShenbingConsumersTests.assert_missing_material
    upgrade = base.ShenbingConsumersTests.upgrade
    assert_hot_cold_replays = replay_fixture.ShenbingConsumersTests.assert_hot_cold_replays
    activate_and_grow = consumer_fixture.ShenbingConsumersTests.activate_and_grow

    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()
        cls.gift_catalog = load_catalog()
        cls.shenbing_catalog = ShenbingCatalog()

    def start(self, label, source):
        self.root = self.temp_root / label
        self.root.mkdir()
        self.tick = 100
        rule = self.gift_catalog['items'][str(source)]
        pool_id, weight, minimum, cooldown, script = CONTRACTS[source]
        self.assertEqual((rule['mode'], rule['min_level'], rule['max_level'],
                          rule['batch_max'], rule['cooldown_ms'], rule['binding'],
                          rule['script'], rule['grants'], rule['wallet_grants']),
                         ('native_cached_random', minimum, 0, 1, cooldown, 2,
                          script, [], []))
        pool, = rule['cached_pools']
        group, = pool['groups']
        self.assertEqual((pool['pool_id'], group['total_weight'], group['rounds'],
                          group['probability']),
                         (pool_id, weight, 1, dict(numerator=1, denominator=1)))
        self.assertEqual([(choice['weight'], choice['grants']) for choice in group['choices']],
                         [(w, [dict(template_id=m, count=1, bound=True, binding=0)])
                          for m, w in CHOICES[source]])
        donor, = self.gift_catalog['items']['2490554']['cached_pools']
        self.assertEqual((donor['pool_id'], len(donor['groups']),
                          donor['groups'][0]['total_weight']), (9900, 2, 8439))
        self.assertEqual(donor['groups'][1]['probability'], dict(
            numerator=base.BONUS_NUMERATOR, denominator=base.BONUS_DENOMINATOR))
        self.assertEqual(donor['groups'][1]['choices'][0]['grants'],
                         [dict(template_id=1082001, count=50, bound=True, binding=0)])
        self.connect([NormalItem(source, 10, 4, 7, flags=1),
                      NormalItem(2490554, 11, 1, 8, flags=1)])
        self.mall.persist()

    def open_box(self, source_id, ticket, material, *, bonus=False):
        self.tick += 1
        self.now[0] += .201
        self.wall += .201
        item = next(i for i in self.mall.store.state.items if i.template_id == source_id)
        raw = gift_wire.request(tick=self.tick, slot=item.position, actor=base.ACTOR)
        before = deepcopy(self.mall.store.state)
        draws = [ticket]
        calls = [call(8439 if source_id == 2490554 else CONTRACTS[source_id][1])]
        if source_id == 2490554:
            self.assertTrue(bonus)
            draws.extend((base.BONUS_NUMERATOR - 1, 0))
            calls.extend((call(base.BONUS_DENOMINATOR), call(1)))
        else:
            self.assertFalse(bonus)
        self.gifts.randbelow = Mock(side_effect=draws)
        self.assertEqual(gift_wire.error(self.gifts.handle_request(0x3e80, raw)), 0)
        self.assertEqual(self.gifts.randbelow.call_args_list, calls)
        wanted = base.stock(before)
        wanted[source_id, 1] -= 1
        wanted[material, 1] += 1
        if bonus:
            wanted[1082001, 1] += 50
        self.assertEqual(base.stock(self.mall.store.state), +wanted)
        for field in ('wallets', 'shenbing', 'shenbing_history', 'gift_pity'):
            self.assertEqual(getattr(self.mall.store.state, field), getattr(before, field))
        self.assertEqual(set(self.mall.store.state.receipts) - set(before.receipts),
                         {self.gifts._request_token(raw)})
        return raw

    def branches(self, source, weapon):
        ticket = 0
        result = []
        for material, weight in CHOICES[source]:
            if material // 100 == (1080000 + weapon * 100) // 100:
                result.append((ticket, material))
            ticket += weight
        self.assertEqual(len(result), 3)
        return tuple(result)

    def test_pool217_is_weapon8_shenshu_and_pays_original_chapter_cost(self):
        self.assertEqual(self.shenbing_catalog.shenbing[8]['m_szShenBingName'], '神术')
        self.activate_and_grow(88302, 8, 801, self.branches(88302, 8))

    def test_muye_pool9953_triplet_activates_and_pays_each_original_chapter(self):
        for chapter in (1001, 1002, 1003):
            with self.subTest(chapter=chapter):
                self.activate_and_grow(1801057, 10, chapter, self.branches(1801057, 10))

    def test_black_blade_and_rose_boxes_pay_real_representative_consumers(self):
        for source, weapon, chapter in ((1801058, 12, 1201),
                                        (2460008, 12, 1203),
                                        (2490542, 11, 1102)):
            with self.subTest(source=source, chapter=chapter):
                self.activate_and_grow(source, weapon, chapter, self.branches(source, weapon))

    def test_pool9919_actual_purple_branches_exclude_muye_and_feed_consumers(self):
        # 完整原池没有木叶；不得为满足预期而补造1081001/2/3奖励。
        rule = self.gift_catalog['items']['2490667']
        pool, = rule['cached_pools']
        group, = pool['groups']
        self.assertTrue({1081001, 1081002, 1081003}.isdisjoint(
            grant['template_id'] for choice in group['choices'] for grant in choice['grants']))
        for weapon, chapter in ((6, 601), (9, 903), (11, 1103), (12, 1202)):
            with self.subTest(weapon=weapon, chapter=chapter):
                self.activate_and_grow(2490667, weapon, chapter, self.branches(2490667, weapon))


if __name__ == '__main__':
    unittest.main(verbosity=2)
