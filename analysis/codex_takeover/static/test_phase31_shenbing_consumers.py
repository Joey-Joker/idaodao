"""两种新礼包到真实神兵请求；蓝色零成本行不冒充扣料consumer。"""
from collections import Counter
from copy import deepcopy
from functools import partial
from pathlib import Path
import struct
import sys
import tempfile
import time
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
from shenbing_protocol import build_activate_response, build_zhiliao_levelup_response
from static import test_native_gifts as fixture
from types import SimpleNamespace


ACTOR = fixture.ACTOR
ROLE = dict(fixture.ROLE, level=140)
WALLETS = dict(points=123, bound_points=234, score=345, silver=100000,
               bound_silver=300000, shenbing_soul=100)
BONUS_NUMERATOR, BONUS_DENOMINATOR = 13421773, 134217728
BLUE_MATERIALS = tuple(1080000 + weapon * 100 + chapter
                       for weapon in range(1, 6) for chapter in range(1, 4))


def stock(state):
    result = Counter()
    for item in state.items:
        result[item.template_id, item.flags] += item.count
    return result


def shenbing_request(mid, value, tick):
    return struct.pack('>IIIIQIi', 32, mid, 0, tick, ACTOR, mid, value)


class ShenbingConsumersTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()
        cls.gift_catalog = load_catalog()
        cls.shenbing_catalog = ShenbingCatalog()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.temp_root = Path(self.tmp.name)
        self.now = [100.]
        self.wall = time.time()
        self.events = []

    def emit(self, event, **fields):
        self.events.append((event, fields))

    def connect(self, initial=()):
        effect = SimpleNamespace(powers={0: (100, 280), 1: (100, 500)},
                                 ready_at={}, clock=lambda: self.now[0])
        items = SimpleNamespace(actor=ACTOR, save_path=self.root / 'role.json',
                                bag=SimpleNamespace(
                                    items={(i.container, i.position): i for i in initial},
                                    effect_handler=effect),
                                transfers=SimpleNamespace(stack_limits={}))
        with patch('native_mall.PurchaseStore',
                   new=partial(PurchaseStore, wall_clock=lambda: self.wall)):
            self.mall = Mall(items, 'phase31-shenbing', self.emit, catalog=self.catalog,
                             role=ROLE, wallets=WALLETS)
        self.gifts = Gifts(self.mall, ROLE, 'phase31-shenbing', self.emit,
                           catalog=self.gift_catalog, clock=lambda: self.now[0])
        self.shenbing = Shenbing(self.mall, ROLE, 'phase31-shenbing', self.emit,
                                 catalog=self.shenbing_catalog, wall_clock=lambda: self.wall)

    def start(self, label, source, count=1):
        self.root = self.temp_root / label
        self.root.mkdir()
        self.source = source
        self.tick = 100
        rule = self.gift_catalog['items'][str(source)]
        self.assertEqual((rule['mode'], rule['min_level'], rule['max_level'],
                          rule['batch_max'], rule['cooldown_ms']),
                         ('native_cached_random', 1, 0, 1, 200))
        self.assertEqual([p['pool_id'] for p in rule['cached_pools']],
                         [30074 if source == 1001234 else 9883])
        self.connect([NormalItem(source, 5, count, 7, flags=1)])
        self.mall.persist()

    def snapshot(self):
        return (deepcopy(self.mall.store.state), deepcopy(self.mall.items.bag.items),
                self.mall.store.path.read_bytes(), self.mall.store.persisted_sha256)

    def open_box(self, ticket, material, *, bonus=False):
        self.tick += 1
        self.now[0] += .201
        self.wall += .201
        source = next(i for i in self.mall.store.state.items if i.template_id == self.source)
        raw = fixture.request(tick=self.tick, slot=source.position, actor=ACTOR)
        before = deepcopy(self.mall.store.state)
        draws = [ticket]
        calls = [call(15 if self.source == 1001234 else 7530)]
        if self.source == 2490380:
            draws.append(0 if bonus else BONUS_NUMERATOR)
            calls.append(call(BONUS_DENOMINATOR))
            if bonus:
                draws.append(0)
                calls.append(call(1))
        else:
            self.assertFalse(bonus)
        self.gifts.randbelow = Mock(side_effect=draws)
        self.assertEqual(fixture.error(self.gifts.handle_request(0x3e80, raw)), 0)
        self.assertEqual(self.gifts.randbelow.call_args_list, calls)
        wanted = stock(before)
        wanted[self.source, 1] -= 1
        wanted[material, 1] += 1
        if bonus:
            wanted[1082001, 1] += 50
        self.assertEqual(stock(self.mall.store.state), +wanted)
        self.assertEqual(self.mall.store.state.wallets, before.wallets)
        self.assertEqual(self.mall.store.state.shenbing, before.shenbing)
        self.assertEqual(set(self.mall.store.state.receipts) - set(before.receipts),
                         {self.gifts._request_token(raw)})
        return raw

    def activate(self, weapon, tick):
        raw = shenbing_request(0x76c1, weapon, tick)
        packets = self.shenbing.handle_request(0x76c1, raw)
        self.assertEqual(packets[-1], build_activate_response(weapon, error=0))
        self.assertEqual(self.mall.store.state.shenbing['rows'][weapon],
                         dict(level=0, zhuhun=0, zhiliao={}))

    def assert_missing_material(self, raw):
        before = self.snapshot()
        packets = self.shenbing.handle_request(0x76c7, raw)
        chapter = struct.unpack_from('>i', raw, 28)[0]
        self.assertEqual(packets[0], build_zhiliao_levelup_response(chapter, 0, 0, error=-1))
        self.assertEqual(self.events[-1], ('shenbing_rejected', dict(
            actor=ACTOR, command=dict(action='levelup_zhiliao', value=chapter),
            reason='Insufficient exchange items')))
        self.assertEqual(self.snapshot(), before)

    def upgrade(self, raw, materials, silver, souls):
        chapter = struct.unpack_from('>i', raw, 28)[0]
        before = deepcopy(self.mall.store.state)
        plan = self.shenbing_catalog.quote(ROLE, before.shenbing,
                                          dict(action='levelup_zhiliao', value=chapter), self.wall)
        self.assertEqual(plan['materials'], [dict(template_id=t, count=n)
                                            for t, n in sorted(materials.items())])
        self.assertEqual(plan['costs'], dict(silver_total=silver, shenbing_soul=souls))
        packets = self.shenbing.handle_request(0x76c7, raw)
        self.assertEqual(packets[-1], build_zhiliao_levelup_response(chapter, 1, 0, error=0))
        self.assertEqual([p for p in packets if fixture.op(p) == 0x76c9],
                         [self.shenbing.initial()])
        wanted = stock(before)
        for material, count in materials.items():
            wanted[material, 1] -= count
        self.assertEqual(stock(self.mall.store.state), +wanted)
        wallets = dict(before.wallets)
        bound = min(wallets['bound_silver'], silver)
        wallets['bound_silver'] -= bound
        wallets['silver'] -= silver - bound
        wallets['shenbing_soul'] -= souls
        self.assertEqual(self.mall.store.state.wallets, wallets)
        self.assertEqual(self.mall.store.state.shenbing, plan['target'])
        self.assertEqual(self.mall.store.state.receipts, before.receipts)
        self.assertEqual(len(self.mall.store.state.shenbing_history), len(before.shenbing_history) + 1)
        return packets[-1]

    def test_blue_rewards_persist_but_zero_cost_references_are_not_material_consumers(self):
        # 当前神兵主表/注解表对这15种蓝色质料均无正数成本，不能补造扣料。
        for table in (self.shenbing_catalog.levels, self.shenbing_catalog.child_levels):
            for row in table.values():
                self.assertFalse(any(t in BLUE_MATERIALS and n > 0 for t, n in
                                     zip(row['dwCostItemIdArray'], row['m_nCostItemNumArray'])))
        for source, ticket, material, chapter in ((1001234, 0, 1080101, 101),
                                                 (2490380, 6749, 1080503, 503)):
            with self.subTest(source=source, material=material):
                self.start(str(source), source)
                self.open_box(ticket, material)
                self.activate(chapter // 100, 1)
                plan = self.shenbing_catalog.quote(ROLE, self.mall.store.state.shenbing,
                           dict(action='levelup_zhiliao', value=chapter), self.wall)
                self.assertEqual(plan['materials'], [dict(template_id=1082001, count=10)])
                self.assert_missing_material(shenbing_request(0x76c7, chapter, 2))
                before = self.snapshot()
                self.connect()
                self.assertEqual(self.snapshot(), before)
                self.assertEqual(stock(self.mall.store.state), Counter({(material, 1): 1}))

    def test_rare_materials_activate_weapon_then_bonus_pays_real_chapter_growth(self):
        self.start('rare', 2490380, 4)
        # 池9883最后三个原权重10的分支；前三盒独立组不命中，第四盒命中。
        for ticket, material in ((7500, 1081101), (7510, 1081102), (7520, 1081103)):
            self.open_box(ticket, material)
        before = dict(self.mall.store.state.wallets)
        self.activate(11, 1)
        self.assertEqual(stock(self.mall.store.state), Counter({(2490380, 1): 1}))
        self.assertEqual(self.mall.store.state.wallets, before)
        raw = shenbing_request(0x76c7, 1101, 2)
        self.assert_missing_material(raw)
        self.open_box(7500, 1081101, bonus=True)
        self.upgrade(raw, {1081101: 1, 1082001: 20}, 200000, 0)
        self.assertEqual(stock(self.mall.store.state), Counter({(1082001, 1): 30}))
        before = self.snapshot()
        self.connect()
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.mall.store.state.shenbing['rows'][11]['zhiliao'],
                         {1101: dict(level=1, timestamp=0)})

    def test_yuancai_bonus_is_consumed_saved_and_not_replenished_by_hot_cold_replay(self):
        self.start('yuancai', 2490380)
        self.activate(1, 1)
        raw = shenbing_request(0x76c7, 101, 2)
        self.assert_missing_material(raw)
        box = self.open_box(0, 1080101, bonus=True)
        ack = self.upgrade(raw, {1082001: 10}, 50000, 5)
        self.assertEqual(stock(self.mall.store.state),
                         Counter({(1080101, 1): 1, (1082001, 1): 40}))
        before = self.snapshot()
        for cold in (False, True):
            with self.subTest(cold=cold):
                if cold:
                    self.connect()
                self.assertEqual(self.snapshot(), before)
                self.gifts.randbelow = Mock(side_effect=AssertionError('gift replay rerolled'))
                with patch.object(self.mall.store, '_commit',
                                  side_effect=AssertionError('paid replay wrote save')), \
                        patch.object(self.shenbing_catalog, 'quote',
                                     side_effect=AssertionError('paid Shenbing replay requoted')):
                    self.assertEqual(fixture.error(self.gifts.handle_request(0x3e80, box)), 0)
                    self.assertEqual(self.shenbing.handle_request(0x76c7, raw)[-1], ack)
                self.gifts.randbelow.assert_not_called()
                self.assertEqual(self.snapshot(), before)


if __name__ == '__main__':
    unittest.main(verbosity=2)
