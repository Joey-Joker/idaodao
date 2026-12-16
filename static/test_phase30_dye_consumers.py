"""2490098开箱到真实染色扣料、颜色保存及冷读；仅系统临时档。"""
from collections import Counter
from copy import deepcopy
from functools import partial
import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fashion_dye_catalog import basic_cost, material_counts
from fashion_dye_protocol import build_dye_result, decode_dye
from fashion_protocol import build_set_wire, decode_set_wire
from gift_catalog import load_catalog
from native_fashion import CATALOG as FASHION_CATALOG, Fashion
from native_gifts import Gifts
from native_items import NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from role_fashion_projection import project_role_fashion
from static import test_native_gifts as fixture


ACTOR, SOURCE = fixture.ACTOR, 2490098
ROLE = dict(fixture.ROLE, level=1, model=bytes(264).hex())
# 池9782总权重400，区间端点均用0起点随机数验证。
REWARDS = ((0, 80, 2490091, 1), (81, 280, 2490091, 3),
           (281, 324, 2490091, 5), (325, 384, 2490092, 1),
           (385, 394, 2490094, 1), (395, 399, 2490093, 1))


def basic_wire(bits, hue=0., saturation=0., luminance=0., specular=0.):
    return struct.pack('>BB4fQi', 1, bits, hue, saturation, luminance, specular, 0, 0)


CONSUMERS = {
    # 未选通道取原表350的默认值：饱和度0.7、亮度0.5、高光0.25。
    2490091: (350, 5, basic_wire(1, hue=.3), basic_wire(1, .3, .7, .5, .25)),
    # 原表386默认亮度和高光均为1。
    2490092: (386, 1, basic_wire(2, saturation=1.2), basic_wire(2, 0., 1.2, 1., 1.)),
    2490093: (386, 1, struct.pack('>Bi', 2, 7) + bytes(33), struct.pack('>Bi', 2, 7) + bytes(33)),
    2490094: (386, 1, struct.pack('>Bi', 2, 5) + bytes(33), struct.pack('>Bi', 2, 5) + bytes(33)),
}


def dye_request(fashion, wire, callback=701):
    body = struct.pack('>BiiiBB', 5, 1, fashion, 0, 0, 1) + wire + struct.pack('>i', callback)
    return struct.pack('>IIIIQI', 28 + len(body), 0x48a, 0, callback, ACTOR, 0x48a) + body


def stock(mall):
    return stock_from_items(mall.store.state.items)


class DyeConsumersTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()
        cls.gift_catalog = load_catalog()
        cls.fashion_catalog = json.loads(FASHION_CATALOG.read_bytes())

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.temp_root = Path(self.tmp.name)
        self.now = [100.]
        self.wall = time.time()
        self.events = []
        rule = self.gift_catalog['items'].get(str(SOURCE))
        self.assertIsNotNone(rule, f'{SOURCE}真实目录尚未接通：{self.gift_catalog["unsupported"].get(str(SOURCE))}')
        self.assertEqual((rule['min_level'], rule['max_level'], rule['batch_max'], rule['cooldown_ms']),
                         (1, 0, 1, 50))

    def emit(self, event, **fields):
        self.events.append((event, fields))

    def connect(self, initial=()):
        effect = SimpleNamespace(powers={0: (100, 280), 1: (100, 500)}, ready_at={},
                                 clock=lambda: self.now[0])
        items = SimpleNamespace(actor=ACTOR, save_path=self.root / 'role.json', equipment=(),
                                bag=SimpleNamespace(items={(i.container, i.position): i for i in initial},
                                                    effect_handler=effect),
                                transfers=SimpleNamespace(stack_limits={}))
        with patch('native_mall.PurchaseStore',
                   new=partial(PurchaseStore, wall_clock=lambda: self.wall)):
            self.mall = Mall(items, 'phase30-dyes', self.emit, catalog=self.catalog, role=ROLE,
                             wallets=dict(points=0, bound_points=0, score=0))
        self.gifts = Gifts(self.mall, ROLE, 'phase30-dyes', self.emit,
                           catalog=self.gift_catalog, clock=lambda: self.now[0])
        self.fashion = Fashion(self.mall, ROLE, self.emit, catalog=self.fashion_catalog)

    def start(self, label, material, count, *, owned=True):
        self.root = self.temp_root / label
        self.root.mkdir()
        self.now[0] = 100.
        self.box_requests = []
        self.connect([NormalItem(SOURCE, 5, count, 7, flags=1)])
        fashion, _, _, _ = CONSUMERS[material]
        proposed = deepcopy(self.mall.store.state)
        # 已拥有外装是染色前置夹具，开箱不会授予外装所有权。
        proposed.fashion_owned = {fashion: 0} if owned else {}
        ids = [0] * 35
        ids[0] = fashion if owned else 0
        proposed.fashion_sets = {1: build_set_wire(ids).hex()}
        proposed.fashion_active = 1
        self.mall.store._commit(proposed)
        self.mall._restore()

    def snapshot(self):
        return (deepcopy(self.mall.store.state), deepcopy(self.mall.items.bag.items),
                self.mall.store.path.read_bytes(), self.mall.store.persisted_sha256)

    def open_one(self, ticket):
        if self.box_requests:
            self.now[0] += .05
            self.wall += .05
        source = next(item for item in self.mall.store.state.items if item.template_id == SOURCE)
        raw = fixture.request(tick=100 + len(self.box_requests), slot=source.position, actor=ACTOR)
        before = deepcopy(self.mall.store.state)
        self.gifts.randbelow = Mock(return_value=ticket)
        packets = self.gifts.handle_request(0x3e80, raw)
        self.assertEqual(fixture.error(packets), 0)
        self.gifts.randbelow.assert_called_once_with(400)
        _, _, material, count = next(row for row in REWARDS if row[0] <= ticket <= row[1])
        expected = stock(self.mall)
        wanted = stock_from_items(before.items)
        wanted[SOURCE, 1] -= 1
        wanted[material, 1] += count
        self.assertEqual(expected, +wanted)
        self.assertEqual(self.mall.store.state.wallets, before.wallets)
        self.assertEqual(self.mall.store.state.fashion_owned, before.fashion_owned)
        self.assertEqual(self.mall.store.state.fashion_dyes, before.fashion_dyes)
        self.assertEqual(self.mall.store.state.gift_ready_at[SOURCE], self.now[0] + .05)
        token = self.gifts._request_token(raw)
        self.assertEqual(set(self.mall.store.state.receipts) - set(before.receipts), {token})
        self.box_requests.append(raw)
        return raw

    def open_enough(self, material):
        ticket, _, _, _ = next(row for row in REWARDS if row[2] == material
                              and row[3] >= CONSUMERS[material][1])
        self.start(str(material), material, 1)
        self.open_one(ticket)

    def assert_dye_success(self, material, *, raw=None, expected_wire=None, costs=None):
        fashion, needed, wire, normalized = CONSUMERS[material]
        raw = dye_request(fashion, wire) if raw is None else raw
        normalized = normalized if expected_wire is None else expected_wire
        costs = {material: needed} if costs is None else costs
        before = deepcopy(self.mall.store.state)
        decoded = decode_dye(wire if expected_wire is None else expected_wire)
        self.assertEqual(material_counts(basic_cost(fashion, 0, decoded, save=True)), costs)
        packets = self.fashion.handle_request(0x48a, raw)
        self.assertEqual([packet for packet in packets if fixture.op(packet) == 0x48b],
                         [build_dye_result(701)])
        wanted = stock_from_items(before.items)
        for item, count in costs.items():
            wanted[item, 1] -= count
        self.assertEqual(stock(self.mall), +wanted)
        self.assertEqual(self.mall.store.state.wallets, before.wallets)
        self.assertEqual(self.mall.store.state.receipts, before.receipts)
        self.assertEqual(self.events[-1], ('fashion_dye_committed', dict(
            ids=[fashion], type=normalized[0], costs=costs, saved=True, restore=False)))
        self.assert_color(fashion, normalized, raw)
        self.assertEqual([packet for packet in packets if fixture.op(packet) == 0x48c],
                         [self.fashion.initial()])
        return raw

    def assert_color(self, fashion, expected, raw):
        record = self.mall.store.state.fashion_dyes[fashion]
        self.assertEqual(record['flag'], 1)
        self.assertEqual(bytes.fromhex(record['current']), expected)
        self.assertEqual(record['saved'], [expected.hex(), *([None] * 15)])
        self.assertEqual(record['history'], {hashlib.sha256(raw).hexdigest(): 701})
        outfit = decode_set_wire(bytes.fromhex(self.mall.store.state.fashion_sets[1]))
        self.assertEqual(outfit['fashion_ids'][0], fashion)
        self.assertEqual(outfit['dye'][0], 1)
        self.assertEqual(project_role_fashion(self.mall.store.state)['equip_dyes'], [(16, 1, expected)])

    def assert_dye_failure(self, raw, reason):
        before = self.snapshot()
        self.assertEqual(self.fashion.handle_request(0x48a, raw), [build_dye_result(701, error=-120008)])
        self.assertEqual(self.events[-1][0], 'fashion_dye_rejected')
        self.assertEqual(self.events[-1][1]['reason'], reason)
        self.assertEqual(self.snapshot(), before)

    def test_all_six_original_weight_branches_feed_real_dyes_and_persist_colors(self):
        for first, last, material, count in REWARDS:
            with self.subTest(ticket_range=(first, last), material=material, count=count):
                fashion, needed, _, expected = CONSUMERS[material]
                opens = max(2, (needed + count - 1) // count)
                self.start(str(first), material, opens)
                self.open_one(first)
                for _ in range(opens - 1):
                    self.open_one(last)
                self.assertEqual(stock(self.mall), Counter({(material, 1): opens * count}))
                raw = self.assert_dye_success(material)
                self.assertEqual(stock(self.mall), +Counter({(material, 1): opens * count - needed}))
                saved = self.mall.store.path.read_bytes()
                expected_state = deepcopy(self.mall.store.state)
                expected_state.items.sort(key=lambda item: (item.container, item.position))
                self.connect()
                self.assertEqual(self.mall.store.state, expected_state)
                self.assert_color(fashion, expected, raw)
                self.assertEqual(self.mall.store.path.read_bytes(), saved)

    def test_opened_fengcai_and_yaoguang_pay_only_selected_basic_channels(self):
        self.start('two_channels', 2490091, 2)
        self.open_one(281)
        self.open_one(325)
        wire = basic_wire(3, .3, .65, .5, .25)
        raw = dye_request(350, wire)
        self.assert_dye_success(2490091, raw=raw, expected_wire=wire, costs={2490091: 5, 2490092: 1})
        self.assertEqual(stock(self.mall), Counter())

    def test_insufficient_opened_fengcai_cannot_color_then_more_boxes_pay_real_cost(self):
        self.start('insufficient', 2490091, 5)
        self.open_one(0)
        raw = dye_request(350, CONSUMERS[2490091][2])
        self.assert_dye_failure(raw, 'fashion_dye_material_insufficient')
        self.assertEqual(stock(self.mall)[2490091, 1], 1)
        for _ in range(4):
            self.open_one(0)
        self.assert_dye_success(2490091, raw=raw)
        self.assertEqual(stock(self.mall), Counter())

    def test_blue_does_not_pay_red_and_unowned_fashion_still_rejects(self):
        self.start('wrong_color', 2490094, 1)
        self.open_one(385)
        self.assert_dye_failure(dye_request(386, CONSUMERS[2490093][2]),
                                'fashion_dye_material_insufficient')
        self.start('not_owned', 2490094, 1, owned=False)
        self.open_one(385)
        self.assert_dye_failure(dye_request(386, CONSUMERS[2490094][2]), 'fashion_not_owned')
        self.assertEqual(stock(self.mall), Counter({(2490094, 1): 1}))

    def test_each_dye_write_failure_retains_opened_material_and_color_then_retry_commits(self):
        for material in CONSUMERS:
            with self.subTest(material=material):
                self.open_enough(material)
                fashion, _, wire, expected = CONSUMERS[material]
                raw = dye_request(fashion, wire)
                with patch('native_inventory_store.atomic_replace', side_effect=OSError('phase30 dye disk failure')):
                    self.assert_dye_failure(raw, 'phase30 dye disk failure')
                self.assert_dye_success(material, raw=raw)
                self.connect()
                self.assert_color(fashion, expected, raw)

    def test_hot_cold_box_and_dye_replay_never_replenish_or_recharge_spent_material(self):
        for material in CONSUMERS:
            with self.subTest(material=material):
                self.open_enough(material)
                raw = self.assert_dye_success(material)
                self.assertEqual(stock(self.mall), Counter())
                for cold in (False, True):
                    if cold:
                        self.connect()
                    before = self.snapshot()
                    with patch.object(self.gifts, 'randbelow', side_effect=AssertionError('gift replay randomized')), \
                            patch.object(self.mall.store, '_commit', side_effect=AssertionError('replay committed')), \
                            patch('native_fashion_dye.basic_cost', side_effect=AssertionError('paid dye replay requoted')):
                        for box in self.box_requests:
                            self.assertEqual(fixture.error(self.gifts.handle_request(0x3e80, box)), 0)
                            self.assertEqual(self.snapshot(), before)
                        packets = self.fashion.handle_request(0x48a, raw)
                        self.assertEqual([packet for packet in packets if fixture.op(packet) == 0x48b],
                                         [build_dye_result(701)])
                        self.assertEqual(self.snapshot(), before)


def stock_from_items(items):
    result = Counter()
    for item in items:
        result[item.template_id, item.flags] += item.count if isinstance(item, NormalItem) else 1
    return result


if __name__ == '__main__':
    unittest.main(verbosity=2)
