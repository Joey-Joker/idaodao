"""已支持船帆配色的真实交易与重载；角色写入仅在临时目录。"""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from native_mall import Mall
from native_mall_catalog import CURRENCIES, MallCatalog
from native_purchase_store import Offer, PurchaseStore
import native_inventory_store
import native_ship_owner as owner
import native_ship_parts as parts
import native_ship_refit as refit
from static.test_native_gifts import request as use_request

ACTOR = 281475032260659


def request(mid, body, tick=1):
    return struct.pack('>IIIIQI', 28 + len(body), mid, 0, tick, ACTOR, mid) + body


class SupportedShipPaintTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        effect = SimpleNamespace(powers={0: (280, 280), 1: (500, 500)}, ready_at={}, clock=lambda: 100.)
        items = SimpleNamespace(actor=ACTOR, save_path=Path(self.temp.name) / 'role.json',
                                bag=SimpleNamespace(items={}, effect_handler=effect),
                                transfers=SimpleNamespace(stack_limits={}))
        self.mall = Mall(items, 'supported-sail-20261127', lambda *args, **kwargs: None,
                         catalog=self.catalog, wallets=dict(points=100000, bound_points=100000, score=0))
        self.store = self.mall.store
        self.store.wall_clock = lambda: 1795700000
        self.coordinator = SimpleNamespace(active=(None, None, self.mall), scene_ready=True,
            instances=SimpleNamespace(context=dict(phase='active', map_id=500001, plane_id=500001)),
            travel=SimpleNamespace(location=dict(map_id=500001)), role=dict(level=160))

    def prepare_owned_ship(self, hull=9000106):
        # 既有船体和配件是本用例的前置资产；不宣称验证了这些资产的正常获取来源。
        draft = deepcopy(self.store.state)
        for tid in (hull, 9100201):
            self.store._deliver(draft, Offer(f'preowned.{tid}', tid, 1, 'points', 0), 1)
        self.store._commit(draft)
        self.mall._restore()
        part = next(item for item in self.store.state.items if item.template_id == 9100201)
        packets = parts.handle(self.coordinator, use_request(tick=10, slot=part.position, actor=ACTOR))
        self.assertEqual(struct.unpack_from('>BiIi', packets[-1], 12), (3, 0, 9100201, 0))
        item = next(item for item in self.store.state.items if item.template_id == hull)
        name = '验帆'.encode('utf8') + bytes(1)
        packets = owner.handle(self.coordinator, owner.REGISTER,
                               request(owner.REGISTER, struct.pack('>II', item.position, len(name)) + name))
        reply = next(packet for packet in packets if int.from_bytes(packet[4:8], 'big') == owner.REGISTER_RSP)
        result, ship, _ = struct.unpack_from('>iQI', reply, 12)
        self.assertEqual(result, 0)
        return ship

    def purchase_paint(self, product, quantity, token):
        # 验证正式 PurchaseStore 事务层；共享 MallCatalog 的能力参数由主智能体接入。
        row = self.catalog.products[product]
        self.assertEqual(row['items'], [dict(template_id=refit.PAINT_ITEM, count=1)])
        self.assertEqual((row['effective_base_price'], row['use_discount']), (500, 0))
        offer = Offer(f'c{product}.0', refit.PAINT_ITEM, 1, CURRENCIES[row['currency_id']],
                      row['effective_base_price'], row['bound'])
        self.assertTrue(self.store.purchase(offer, quantity, token))
        self.mall._restore()
        return offer

    def paint(self, ship, dye=20102, tick=30, position=0):
        body = struct.pack('>QiIii', ship, 1, position, parts.SAIL_SLOT, dye)
        packets = refit.refit(self.coordinator, request(refit.REFIT_REQ, body, tick))
        reply = next(packet for packet in packets if int.from_bytes(packet[4:8], 'big') == refit.REFIT_RSP)
        return struct.unpack_from('>iQi', reply, 12)[0], packets

    def test_paid_color_commits_both_wallets_materials_and_ship_then_cold_reloads(self):
        ship = self.prepare_owned_ship()
        self.assertTrue(refit.paint_purchase_available(self.store.state))
        first = self.purchase_paint(3500, 7, 'supported.paint.3500')
        self.purchase_paint(3501, 8, 'supported.paint.3501')
        self.assertEqual(self.store.state.wallets['points'], 96500)
        self.assertEqual(self.store.state.wallets['bound_points'], 96000)
        paid_wallets = dict(self.store.state.wallets)
        before_retry = self.store.path.read_bytes()
        self.assertFalse(self.store.purchase(first, 7, 'supported.paint.3500'))
        self.assertEqual(self.store.path.read_bytes(), before_retry)
        self.assertEqual(sum(item.count for item in self.store.state.items
                             if item.template_id == refit.PAINT_ITEM), 15)
        self.assertEqual(self.paint(ship)[0], 0)
        self.assertFalse(any(item.template_id == refit.PAINT_ITEM for item in self.store.state.items))
        part, = self.store.state.ship_parts
        self.assertEqual(part.ship_part, dict(ship=ship, dyes=[20102]))
        self.assertEqual(self.store.state.ships[f'{ship:016x}']['sail'], dict(guid=part.guid, dye=20102))
        saved = self.store.path.read_bytes()
        self.assertEqual(self.paint(ship)[0], 0)
        self.assertEqual(self.store.path.read_bytes(), saved)
        cold = PurchaseStore(self.store.path, ACTOR, self.catalog.policies)
        self.assertEqual(cold.state.ship_parts, self.store.state.ship_parts)
        self.assertEqual(cold.state.ships, self.store.state.ships)
        self.assertEqual(cold.state.wallets, self.store.state.wallets)
        self.mall.store = self.store = cold
        self.store.wall_clock = lambda: 1795700000
        self.mall._restore()
        packets = owner.handle(self.coordinator, owner.QUERY, request(owner.QUERY, struct.pack('>Q', ship)))
        reply, = packets
        self.assertEqual(struct.unpack_from('>i', reply, 12)[0], 0)
        returned_ship, _, name_bytes = struct.unpack_from('>QII', reply, 16)
        self.assertEqual(returned_ship, ship)
        slots_start = 16 + 16 + name_bytes + 16
        slots = [owner.SHIP_SLOT.unpack_from(reply, slots_start + i * owner.SHIP_SLOT.size)
                 for i in range(owner.MAX_SLOTS)]
        self.assertEqual(next(row for row in slots if row[0] == parts.SAIL_SLOT),
                         (parts.SAIL_SLOT, 0, 201, part.guid, 20102))
        # 原配色恢复、再次装回已解锁配色都不需要再次买漆或扣漆。
        self.assertEqual(self.paint(ship, dye=4, tick=31, position=parts.CAPACITY)[0], 0)
        self.assertEqual(self.paint(ship, tick=32)[0], 0)
        self.assertEqual(self.store.state.ship_parts[0].ship_part, dict(ship=ship, dyes=[20102]))
        self.assertEqual(self.store.state.wallets, paid_wallets)

    def test_failed_save_preserves_paid_paint_and_allows_same_request_retry(self):
        ship = self.prepare_owned_ship()
        self.purchase_paint(3500, 15, 'supported.paint.rollback')
        saved, state = self.store.path.read_bytes(), deepcopy(self.store.state)
        with patch.object(native_inventory_store, 'atomic_replace', side_effect=OSError('paint save interrupted')):
            self.assertEqual(self.paint(ship)[0], refit.REFIT_UNAVAILABLE)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.store.state, state)
        self.assertEqual(self.paint(ship)[0], 0)
        self.assertFalse(any(item.template_id == refit.PAINT_ITEM for item in self.store.state.items))

    def test_insufficient_paint_is_rejected_without_changing_saved_ship(self):
        ship = self.prepare_owned_ship()
        self.purchase_paint(3501, 14, 'supported.paint.insufficient')
        saved, state = self.store.path.read_bytes(), deepcopy(self.store.state)
        self.assertEqual(self.paint(ship)[0], refit.REFIT_UNAVAILABLE)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.store.state, state)

    def test_locked_hull_is_rejected_independently_of_supported_open_hulls(self):
        self.assertFalse(refit.paint_purchase_available(self.store.state))
        ship = self.prepare_owned_ship(9000108)
        self.assertFalse(refit.paint_purchase_available(self.store.state))
        saved, state = self.store.path.read_bytes(), deepcopy(self.store.state)
        self.assertEqual(self.paint(ship)[0], refit.REFIT_UNAVAILABLE)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.store.state, state)

    def test_purchase_capability_requires_an_eligible_part_and_a_paid_locked_color(self):
        self.prepare_owned_ship()
        state = deepcopy(self.store.state)
        part, = state.ship_parts
        state.ship_parts = []
        self.assertFalse(refit.paint_purchase_available(state))
        state.ship_parts = [part]
        self.assertTrue(refit.paint_purchase_available(state))
        state.ship_parts = [replace(part, template_id=9100205)]
        self.assertTrue(refit.paint_purchase_available(state))
        state.ship_parts = [replace(part, template_id=9100207)]
        self.assertFalse(refit.paint_purchase_available(state))
        state.ship_parts = [part]
        sails, colors = parts.sail_catalog()
        sail = sails[parts.parts()[part.template_id]['part']]
        part.ship_part['dyes'] = [dye for dye in sail['dyes'] if colors[dye]['cost_item'] == refit.PAINT_ITEM]
        self.assertFalse(refit.paint_purchase_available(state))


if __name__ == '__main__':
    unittest.main()
