"""金/紫材真实神兵消费；蓝材零成本边界；只用系统TemporaryDirectory。"""
from collections import Counter
from copy import deepcopy
from functools import partial
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gift_catalog import load_catalog
from native_gifts import Gifts
from native_items import NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from native_shenbing import Shenbing
from native_shenbing_catalog import ShenbingCatalog
from shenbing_protocol import build_activate_response
from static import test_native_gifts as gift_wire
from static import test_phase31_shenbing_consumers as base
from static import test_phase32_shenbing_consumers as replay_fixture


POOLS = {1001450: (9951, 6, 3), 2490395: (9886, 780, 15),
         2490560: (9901, 1689, 15), 2490396: (9887, 6750, 15),
         2490561: (9902, 6750, 15), 2490554: (9900, 8439, 30)}
GOLD = ((0, 1081301), (2, 1081302), (4, 1081303))
PURPLE = {2490395: {6: ((0, 1080601), (100, 1080602), (200, 1080603)),
                    8: ((600, 1080801), (625, 1080802), (650, 1080803)),
                    11: ((750, 1081101), (760, 1081102), (770, 1081103))},
          2490560: {6: ((0, 1080601), (160, 1080602), (320, 1080603)),
                    8: ((960, 1080801), (1045, 1080802), (1130, 1080803)),
                    11: ((1470, 1081101), (1543, 1081102), (1616, 1081103))}}
# 仅为临时角色提供足额资金，材料和成长状态必须由真实请求取得。
WALLETS = dict(base.WALLETS, silver=10000000)


class MaterialConsumersTests(unittest.TestCase):
    setUp = base.ShenbingConsumersTests.setUp
    emit = base.ShenbingConsumersTests.emit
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

    def connect(self, initial=()):
        effect = SimpleNamespace(powers={0: (100, 280), 1: (100, 500)},
                                 ready_at={}, clock=lambda: self.now[0])
        items = SimpleNamespace(actor=base.ACTOR, save_path=self.root / 'role.json',
                                bag=SimpleNamespace(
                                    items={(i.container, i.position): i for i in initial},
                                    effect_handler=effect),
                                transfers=SimpleNamespace(stack_limits={}))
        with patch('native_mall.PurchaseStore',
                   new=partial(PurchaseStore, wall_clock=lambda: self.wall)):
            self.mall = Mall(items, 'phase34-materials', self.emit, catalog=self.catalog,
                             role=base.ROLE, wallets=WALLETS)
        self.gifts = Gifts(self.mall, base.ROLE, 'phase34-materials', self.emit,
                           catalog=self.gift_catalog, clock=lambda: self.now[0])
        self.shenbing = Shenbing(self.mall, base.ROLE, 'phase34-materials', self.emit,
                                 catalog=self.shenbing_catalog, wall_clock=lambda: self.wall)

    def start(self, label, source, count, yuan_boxes):
        self.root = self.temp_root / label
        self.root.mkdir()
        self.tick = 100
        initial = []
        for index, (tid, amount) in enumerate(((source, count), (2490554, yuan_boxes))):
            rule = self.gift_catalog['items'][str(tid)]
            self.assertEqual((rule['mode'], rule['min_level'], rule['max_level'],
                              rule['batch_max'], rule['cooldown_ms'], rule['binding']),
                             ('native_cached_random', 1, 0, 1, 200, 2))
            pool, = rule['cached_pools']
            pool_id, weight, size = POOLS[tid]
            self.assertEqual((pool['pool_id'], pool['groups'][0]['total_weight'],
                              len(pool['groups'][0]['choices'])), (pool_id, weight, size))
            self.assertEqual(len(pool['groups']), 2 if tid == 2490554 else 1)
            initial.append(NormalItem(tid, 10 + index, amount, 7 + index, flags=1))
        self.connect(initial)
        self.mall.persist()

    def open_box(self, source_id, ticket, material):
        self.tick += 1
        self.now[0] += .201
        self.wall += .201
        item = next(i for i in self.mall.store.state.items if i.template_id == source_id)
        raw = gift_wire.request(tick=self.tick, slot=item.position, actor=base.ACTOR)
        before = deepcopy(self.mall.store.state)
        draws = [ticket]
        calls = [call(POOLS[source_id][1])]
        if source_id == 2490554:
            draws.extend((base.BONUS_NUMERATOR - 1, 0))
            calls.extend((call(base.BONUS_DENOMINATOR), call(1)))
        self.gifts.randbelow = Mock(side_effect=draws)
        self.assertEqual(gift_wire.error(self.gifts.handle_request(0x3e80, raw)), 0)
        self.assertEqual(self.gifts.randbelow.call_args_list, calls)
        wanted = base.stock(before)
        wanted[source_id, 1] -= 1
        wanted[material, 1] += 1
        if source_id == 2490554:
            wanted[1082001, 1] += 50
        self.assertEqual(base.stock(self.mall.store.state), +wanted)
        for field in ('wallets', 'shenbing', 'shenbing_history', 'gift_pity'):
            self.assertEqual(getattr(self.mall.store.state, field), getattr(before, field))
        self.assertEqual(set(self.mall.store.state.receipts) - set(before.receipts),
                         {self.gifts._request_token(raw)})
        return raw

    def activate_triplet(self, source, weapon, branches):
        boxes = [self.open_box(source, ticket, material) for ticket, material in branches[:2]]
        activate = base.shenbing_request(0x76c1, weapon, 1)
        before = self.snapshot()
        packets = self.shenbing.handle_request(0x76c1, activate)
        self.assertEqual(packets[0], build_activate_response(weapon, error=-1))
        self.assertEqual(self.events[-1][1]['reason'], 'Insufficient exchange items')
        self.assertEqual(self.snapshot(), before)
        boxes.append(self.open_box(source, *branches[2]))
        plan = self.shenbing_catalog.quote(base.ROLE, self.mall.store.state.shenbing,
                                          dict(action='activate_shenbing', value=weapon), self.wall)
        self.assertEqual(plan['materials'], [dict(template_id=m, count=1) for _, m in branches])
        self.assertEqual(plan['costs'], dict(silver_total=0, shenbing_soul=0))
        before = deepcopy(self.mall.store.state)
        self.activate(weapon, 1)
        wanted = base.stock(before)
        for _, material in branches:
            wanted[material, 1] -= 1
        self.assertEqual(base.stock(self.mall.store.state), +wanted)
        self.assertEqual(self.mall.store.state.wallets, before.wallets)
        return boxes, activate

    def test_gold_triplet_pays_real_peacock_two_material_hundred_yuan_cost(self):
        for index, (ticket, material) in enumerate(GOLD):
            chapter = 1301 + index
            with self.subTest(chapter=chapter):
                self.start(str(chapter), 1001450, 5, 2)
                boxes, activate = self.activate_triplet(1001450, 13, GOLD)
                boxes.append(self.open_box(1001450, ticket, material))
                boxes.extend(self.open_box(2490554, 0, 1080101) for _ in range(2))
                upgrade = base.shenbing_request(0x76c7, chapter, 2)
                # 资金与缘材都足额，但只有一个金材；原表要求两个。
                self.assert_missing_material(upgrade)
                boxes.append(self.open_box(1001450, ticket + 1, material))
                ack = self.upgrade(upgrade, {material: 2, 1082001: 100}, 10000000, 0)
                self.assertEqual(base.stock(self.mall.store.state), Counter({(1080101, 1): 2}))
                self.assertEqual((self.mall.store.state.wallets['silver'],
                                  self.mall.store.state.wallets['bound_silver']), (300000, 0))
                self.assert_hot_cold_replays(boxes, [
                    (0x76c1, activate, build_activate_response(13, error=0)),
                    (0x76c7, upgrade, ack)])

    def test_two_purple_boxes_feed_three_real_shenbing_families(self):
        for source, families in PURPLE.items():
            for weapon, branches in families.items():
                chapter = weapon * 100 + 1
                with self.subTest(source=source, weapon=weapon):
                    self.start(f'{source}-{weapon}', source, 4, 1)
                    boxes, activate = self.activate_triplet(source, weapon, branches)
                    boxes.append(self.open_box(source, *branches[0]))
                    upgrade = base.shenbing_request(0x76c7, chapter, 2)
                    self.assert_missing_material(upgrade)
                    boxes.append(self.open_box(2490554, 0, 1080101))
                    ack = self.upgrade(upgrade, {branches[0][1]: 1, 1082001: 20}, 200000, 0)
                    self.assertEqual(base.stock(self.mall.store.state),
                                     Counter({(1080101, 1): 1, (1082001, 1): 30}))
                    self.assert_hot_cold_replays(boxes, [
                        (0x76c1, activate, build_activate_response(weapon, error=0)),
                        (0x76c7, upgrade, ack)])

    def test_blue_boxes_preserve_materials_while_real_upgrade_only_charges_yuancai(self):
        for source in (2490396, 2490561):
            for ticket, material, weapon, chapter in ((0, 1080101, 1, 101),
                                                      (6749, 1080503, 5, 503)):
                with self.subTest(source=source, material=material):
                    self.start(f'{source}-{chapter}', source, 1, 1)
                    box = self.open_box(source, ticket, material)
                    self.activate(weapon, 1)
                    row = self.shenbing_catalog.child_levels[chapter, 1]
                    costs = dict(zip(row['dwCostItemIdArray'], row['m_nCostItemNumArray']))
                    self.assertEqual(costs[material], 0)
                    upgrade = base.shenbing_request(0x76c7, chapter, 2)
                    self.assert_missing_material(upgrade)
                    bonus = self.open_box(2490554, 0, 1080101)
                    held = base.stock(self.mall.store.state)[material, 1]
                    ack = self.upgrade(upgrade, {1082001: 10}, 50000, 5)
                    self.assertEqual(base.stock(self.mall.store.state)[material, 1], held)
                    self.assertEqual(base.stock(self.mall.store.state)[1082001, 1], 40)
                    self.assert_hot_cold_replays([box, bonus], [
                        (0x76c1, base.shenbing_request(0x76c1, weapon, 1),
                         build_activate_response(weapon, error=0)), (0x76c7, upgrade, ack)])


if __name__ == '__main__':
    unittest.main(verbosity=2)
