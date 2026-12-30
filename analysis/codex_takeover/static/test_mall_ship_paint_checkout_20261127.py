"""桐油彩漆原商城购买到改色的事务集成；所有角色写入均在临时目录。"""

from copy import deepcopy
import hashlib
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from native_mall_catalog import CatalogError, MallCatalog, SHIP_SAIL_PAINT_UNAVAILABLE
from native_purchase_store import PurchaseStore
import native_ship_refit as refit
from static import test_native_mall as mall_fixtures
from static import test_ship_paint_supported_operation_20261127 as paint_fixtures


class ShipPaintCheckoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()
        cls.catalog_path = ROOT / 'static/mall/catalog.json'
        cls.catalog_digest = hashlib.sha256(cls.catalog_path.read_bytes()).hexdigest()

    def setUp(self):
        paint_fixtures.SupportedShipPaintTests.setUp(self)
        self.events = []
        self.mall.emit = lambda event, **values: self.events.append((event, values))

    def tearDown(self):
        self.assertEqual(hashlib.sha256(self.catalog_path.read_bytes()).hexdigest(), self.catalog_digest)

    prepare_owned_ship = paint_fixtures.SupportedShipPaintTests.prepare_owned_ship
    paint = paint_fixtures.SupportedShipPaintTests.paint
    error = mall_fixtures.MallTests.error

    def checkout(self, commodity, *, quantity=15, tick=100):
        currency = 0 if commodity == 3500 else 1
        packet = mall_fixtures.request([(commodity, quantity, 500 * quantity, currency)], tick=tick)
        self.assertEqual(self.error(self.mall.handle_request(0x3a6b, packet)), 0)
        return packet

    def cold_reload(self):
        cold = PurchaseStore(self.store.path, self.mall.actor, self.catalog.policies)
        self.assertEqual(cold.state, self.store.state)
        self.mall.store = self.store = cold
        self.store.wall_clock = lambda: 1795700000
        self.mall._restore()

    def assert_purchase_rejected_unchanged(self, rows, tick):
        saved = self.store.path.read_bytes()
        state = deepcopy(self.store.state)
        bag = dict(self.mall.items.bag.items)
        replies = self.mall.handle_request(0x3a6b, mall_fixtures.request(rows, tick=tick))
        self.assertEqual(self.error(replies), -68520)
        self.assertEqual(self.events[-1][1]['reason'], SHIP_SAIL_PAINT_UNAVAILABLE)
        self.assertEqual(self.store.state, state)
        self.assertEqual(self.mall.items.bag.items, bag)
        self.assertEqual(self.store.path.read_bytes(), saved)

    def check_original_listing_paints_and_replays(self, commodity, currency, binding):
        row = self.catalog.products[commodity]
        self.assertEqual(row['items'], [dict(template_id=9100501, count=1)])
        self.assertEqual((row['price'], row['effective_base_price'], row['currency_id'],
                          row['bound'], row['off_sell'], row['use_discount']),
                         (500, 500, currency, binding, 0, 0))
        ship = self.prepare_owned_ship()
        self.assertTrue(refit.paint_purchase_available(self.store.state))
        # quote 的缺省能力必须拒绝，即使调用方知道角色有合法目标。
        with self.assertRaisesRegex(CatalogError, '^' + SHIP_SAIL_PAINT_UNAVAILABLE + '$'):
            self.catalog.quote(dict(commodity_id=commodity, count=15, price=7500, price_type=currency))
        packet = self.checkout(commodity)
        expected_wallets = dict(points=100000, bound_points=100000, score=0)
        expected_wallets['points' if currency == 0 else 'bound_points'] -= 7500
        self.assertEqual(self.store.state.wallets, expected_wallets)
        paint_items = [item for item in self.store.state.items if item.template_id == refit.PAINT_ITEM]
        self.assertEqual(sum(item.count for item in paint_items), 15)
        self.assertTrue(all(item.flags == binding for item in paint_items))
        purchased = self.store.path.read_bytes()
        self.assertEqual(self.error(self.mall.handle_request(0x3a6b, packet)), 0)
        self.assertEqual(self.store.path.read_bytes(), purchased)
        self.cold_reload()
        self.assertEqual(sum(item.count for item in self.store.state.items
                             if item.template_id == refit.PAINT_ITEM), 15)
        self.assertEqual(self.paint(ship, tick=200)[0], 0)
        self.assertFalse(any(item.template_id == refit.PAINT_ITEM for item in self.store.state.items))
        part, = self.store.state.ship_parts
        self.assertEqual(part.ship_part, dict(ship=ship, dyes=[20102]))
        self.assertEqual(self.store.state.ships[f'{ship:016x}']['sail'], dict(guid=part.guid, dye=20102))
        self.assertEqual(self.store.state.wallets, expected_wallets)
        saved = self.store.path.read_bytes()
        self.cold_reload()
        self.assertEqual(self.paint(ship, tick=200)[0], 0)
        self.assertEqual(self.error(self.mall.handle_request(0x3a6b, packet)), 0)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.store.state.wallets, expected_wallets)
        self.assertFalse(any(item.template_id == refit.PAINT_ITEM for item in self.store.state.items))
        # 尚有三种付费配色没有解锁，不能因库存用尽错误阻断下一单。
        self.assertTrue(refit.paint_purchase_available(self.store.state))

    def test_3500_points_checkout_paints_15_then_cold_reloads_and_replays(self):
        self.check_original_listing_paints_and_replays(3500, 0, 0)

    def test_3501_bound_points_checkout_paints_15_then_cold_reloads_and_replays(self):
        self.check_original_listing_paints_and_replays(3501, 1, 1)

    def test_all_paid_colors_consumed_rejects_new_orders_but_replays_paid_orders(self):
        ship = self.prepare_owned_ship()
        packets = []
        for index, (commodity, dye) in enumerate(((3500, 20102), (3501, 20103),
                                                (3500, 20104), (3501, 20105))):
            with self.subTest(commodity=commodity, dye=dye):
                self.assertTrue(refit.paint_purchase_available(self.store.state))
                packets.append(self.checkout(commodity, tick=300 + index))
                self.assertEqual(sum(item.count for item in self.store.state.items
                                     if item.template_id == refit.PAINT_ITEM), 15)
                self.assertEqual(self.paint(ship, dye=dye, tick=400 + index)[0], 0)
                self.assertFalse(any(item.template_id == refit.PAINT_ITEM for item in self.store.state.items))
        self.assertEqual(self.store.state.wallets, dict(points=85000, bound_points=85000, score=0))
        self.assertEqual(self.store.state.ship_parts[0].ship_part['dyes'], [20102, 20103, 20104, 20105])
        self.assertFalse(refit.paint_purchase_available(self.store.state))
        for tick, commodity in enumerate((3500, 3501), 500):
            self.assert_purchase_rejected_unchanged([(commodity, 15, 7500, commodity - 3500)], tick)
        saved = self.store.path.read_bytes()
        state = deepcopy(self.store.state)
        for packet in packets:
            self.assertEqual(self.error(self.mall.handle_request(0x3a6b, packet)), 0)
        self.assertEqual(self.store.state, state)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.cold_reload()
        self.assertFalse(refit.paint_purchase_available(self.store.state))
        for packet in packets:
            self.assertEqual(self.error(self.mall.handle_request(0x3a6b, packet)), 0)
        self.assert_purchase_rejected_unchanged([(3501, 15, 7500, 1)], 510)
        self.assertEqual(self.store.state, state)
        self.assertEqual(self.store.path.read_bytes(), saved)

    def test_no_target_rejects_both_currencies_and_mixed_cart_without_charge(self):
        self.mall.persist()
        self.assertFalse(refit.paint_purchase_available(self.store.state))
        for tick, rows in enumerate(([(3500, 15, 7500, 0)], [(3501, 15, 7500, 1)],
                                    [(80, 1, 4800, 0), (3500, 15, 7500, 0)]), 600):
            with self.subTest(rows=rows):
                self.assert_purchase_rejected_unchanged(rows, tick)

    def test_locked_hull_rejects_both_currencies_without_charge(self):
        self.prepare_owned_ship(9000108)
        self.assertFalse(refit.paint_purchase_available(self.store.state))
        for tick, commodity in enumerate((3500, 3501), 700):
            with self.subTest(commodity=commodity):
                self.assert_purchase_rejected_unchanged([(commodity, 15, 7500, commodity - 3500)], tick)

    def test_valid_target_does_not_bypass_original_price_or_currency(self):
        self.prepare_owned_ship()
        self.assertTrue(refit.paint_purchase_available(self.store.state))
        state, saved = deepcopy(self.store.state), self.store.path.read_bytes()
        for tick, row in enumerate(((3500, 15, 500, 0), (3500, 15, 7500, 1),
                                    (3501, 15, 500, 1), (3501, 15, 7500, 0)), 800):
            with self.subTest(row=row):
                self.assertEqual(self.error(self.mall.handle_request(0x3a6b,
                    mall_fixtures.request([row], tick=tick))), -68520)
                self.assertNotEqual(self.events[-1][1]['reason'], SHIP_SAIL_PAINT_UNAVAILABLE)
                self.assertEqual(self.store.state, state)
                self.assertEqual(self.store.path.read_bytes(), saved)


if __name__ == '__main__':
    unittest.main(verbosity=2)
