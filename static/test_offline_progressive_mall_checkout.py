"""三款本地递增概率礼包的商城边界；只使用系统临时角色档。"""
from copy import deepcopy
from datetime import datetime
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mall_period_policy import LOCAL_TIME, product_identity
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from static import test_native_mall as fixture


# 商品、源道具、原价、折后单价、货币、原限购周期、原限购数。
LISTINGS = (
    (9684, 2491252, 1280, 660, 1, 2, 100),
    (10631, 2491253, 4600, 980, 0, 2, 100),
    (9388, 1801419, 1200, 600, 0, 4, 400),
)


class OfflineProgressiveMallCheckoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()
        cls.now = datetime(2026, 11, 28, 12, tzinfo=LOCAL_TIME).timestamp()

    attach = fixture.MallTests.attach
    error = fixture.MallTests.error
    tearDown = fixture.MallTests.tearDown

    def setUp(self):
        fixture.MallTests.setUp(self)
        self.mall = self.attach(wallets=dict(points=1000000, bound_points=1000000, score=0))
        self.mall.role = dict(level=150, model='00000001')
        self.mall.store.wall_clock = lambda: self.now
        self.mall.persist()

    def line(self, product, count=1):
        row = self.catalog.products[product]
        price = 0 if row['is_free'] else row['discount'] if row['use_discount'] else row['price']
        return (product, count, price * count, row['currency_id'])

    def assert_rejected_unchanged(self, rows, tick, error, reason):
        state = deepcopy(self.mall.store.state)
        saved = self.mall.store.path.read_bytes()
        bag = dict(self.mall.items.bag.items)
        replies = self.mall.handle_request(0x3a6b, fixture.request(rows, tick=tick))
        self.assertEqual(self.error(replies), error)
        self.assertEqual(self.events[-1][1]['reason'], reason)
        self.assertFalse(self.events[-1][1]['new_commit'])
        self.assertEqual(self.mall.store.state, state)
        self.assertEqual(self.mall.items.bag.items, bag)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)

    def test_three_new_quotes_keep_original_price_currency_binding_and_limits(self):
        for product, source, base, price, currency, period, limit in LISTINGS:
            with self.subTest(product=product):
                row = self.catalog.products[product]
                self.assertEqual(row['items'], [dict(template_id=source, count=1)])
                self.assertEqual(
                    tuple(row[key] for key in ('price', 'discount', 'use_discount',
                                               'currency_id', 'bound', 'personal_limit_period',
                                               'personal_limit_count', 'off_sell',
                                               'buy_condition', 'buy_exec')),
                    (base, price, 1, currency, 1, period, limit, 0, '', ''))
                offers = self.catalog.quote(
                    dict(zip(('commodity_id', 'count', 'price', 'price_type'),
                             self.line(product, 2))),
                    now=self.now, level=150, role_model='00000001',
                    completed_achievements={})
                (offer, quantity), = offers
                self.assertEqual((offer.template_id, offer.pack_count, quantity,
                                  offer.currency, offer.unit_price, offer.flags,
                                  offer.purchase_limit, offer.product_id),
                                 (source, 1, 2, 'points' if currency == 0 else 'bound_points',
                                  price, 1, limit, product_identity(row, self.now)))

    def test_new_purchases_and_hot_cold_exact_replay_charge_and_deliver_once(self):
        pity = deepcopy(self.mall.store.state.gift_pity)
        orders = []
        for tick, (product, count) in enumerate(((9684, 2), (10631, 3), (9388, 4)), 100):
            order = fixture.request([self.line(product, count)], tick=tick)
            self.assertEqual(self.error(self.mall.handle_request(0x3a6b, order)), 0)
            self.assertTrue(self.events[-1][1]['new_commit'])
            orders.append(order)
        expected_wallets = dict(points=994660, bound_points=998680, score=0)
        self.assertEqual(self.mall.store.state.wallets, expected_wallets)
        self.assertCountEqual(
            [(item.template_id, item.count, item.flags) for item in self.mall.store.state.items
             if item.template_id in (2491252, 2491253, 1801419)],
            [(2491252, 2, 1), (2491253, 3, 1), (1801419, 4, 1)])
        self.assertEqual(self.mall.personal_counts(), {9684: 2, 10631: 3, 9388: 4})
        self.assertEqual(self.mall.store.state.gift_pity, pity)
        saved = self.mall.store.path.read_bytes()
        state = deepcopy(self.mall.store.state)
        with patch.object(self.catalog, 'quote', side_effect=AssertionError('paid replay requoted')), \
                patch.object(self.mall.store, 'purchase_cart', side_effect=AssertionError('paid replay recommitted')):
            for order in orders:
                self.assertEqual(self.error(self.mall.handle_request(0x3a6b, order)), 0)
                self.assertFalse(self.events[-1][1]['new_commit'])
        self.assertEqual(self.mall.store.state, state)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)
        cold = self.attach()
        cold.store.wall_clock = lambda: self.now
        state.items.sort(key=lambda item: (item.container, item.position))
        self.assertEqual(cold.store.state, state)
        with patch.object(self.catalog, 'quote', side_effect=AssertionError('cold replay requoted')), \
                patch.object(cold.store, 'purchase_cart', side_effect=AssertionError('cold replay recommitted')):
            for order in orders:
                self.assertEqual(self.error(cold.handle_request(0x3a6b, order)), 0)
                self.assertFalse(self.events[-1][1]['new_commit'])
        self.assertEqual(cold.store.state, state)
        self.assertEqual(cold.store.path.read_bytes(), saved)
        self.assertEqual(PurchaseStore(cold.store.path, fixture.ACTOR, self.catalog.policies).state, state)

    def test_new_quotes_do_not_accept_forged_prices_or_other_currency(self):
        tick = 200
        for product, _, _, price, currency, _, _ in LISTINGS:
            for row in ((product, 2, price, currency),
                        (product, 1, price - 1, currency),
                        (product, 1, price, 1 - currency)):
                with self.subTest(row=row):
                    tick += 1
                    self.assert_rejected_unchanged([row], tick, -68520, 'price_mismatch')

    def test_each_original_currency_balance_is_required_without_partial_delivery(self):
        for tick, (product, _, _, price, currency, _, _) in enumerate(LISTINGS, 300):
            with self.subTest(product=product):
                self.mall.store.state.wallets = dict(points=1000000, bound_points=1000000, score=0)
                self.mall.store.state.wallets['points' if currency == 0 else 'bound_points'] = price - 1
                self.mall.persist()
                self.assert_rejected_unchanged([self.line(product)], tick, -68530, 'Insufficient balance')

    def test_original_limit_boundary_and_paid_replay_remain_distinct(self):
        orders = []
        for tick, (product, source, _, _, _, _, limit) in enumerate(LISTINGS, 400):
            with self.subTest(product=product):
                order = fixture.request([self.line(product, limit)], tick=tick)
                self.assertEqual(self.error(self.mall.handle_request(0x3a6b, order)), 0)
                self.assertEqual(self.mall.personal_counts()[product], limit)
                self.assertEqual(sum(item.count for item in self.mall.store.state.items
                                     if item.template_id == source), limit)
                self.assert_rejected_unchanged([self.line(product)], tick + 10,
                                               -68524, 'Purchase limit exceeded')
                orders.append(order)
        saved = self.mall.store.path.read_bytes()
        state = deepcopy(self.mall.store.state)
        with patch.object(self.catalog, 'quote', side_effect=AssertionError('limit replay requoted')):
            for order in orders:
                self.assertEqual(self.error(self.mall.handle_request(0x3a6b, order)), 0)
                self.assertFalse(self.events[-1][1]['new_commit'])
        self.assertEqual(self.mall.store.state, state)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)

    def test_duplicate_cart_rows_cannot_bypass_original_personal_limit(self):
        with patch.object(self.mall.store, 'purchase_cart', wraps=self.mall.store.purchase_cart) as commit:
            for tick, (product, _, _, _, _, _, limit) in enumerate(LISTINGS, 500):
                with self.subTest(product=product):
                    self.assert_rejected_unchanged(
                        [self.line(product, limit), self.line(product)], tick,
                        -68524, 'Purchase limit exceeded')
            commit.assert_not_called()

    def test_weekly_counters_reset_but_zanhua_lifetime_counter_does_not(self):
        for tick, (product, _, _, _, _, _, limit) in enumerate(LISTINGS, 600):
            self.assertEqual(self.error(self.mall.handle_request(
                0x3a6b, fixture.request([self.line(product, limit)], tick=tick))), 0)
        monday = datetime(2026, 11, 30, 0, tzinfo=LOCAL_TIME).timestamp()
        cold = self.attach()
        cold.store.wall_clock = lambda: monday
        self.mall = cold
        self.assertEqual(cold.personal_counts(), {9684: 0, 10631: 0, 9388: 400})
        self.assert_rejected_unchanged([self.line(9388)], 610, -68524, 'Purchase limit exceeded')
        for tick, product in enumerate((9684, 10631), 611):
            self.assertEqual(self.error(cold.handle_request(
                0x3a6b, fixture.request([self.line(product)], tick=tick))), 0)
        self.assertEqual(cold.personal_counts(), {9684: 1, 10631: 1, 9388: 400})

    def test_other_pending_domains_still_reject_single_and_mixed_carts_atomically(self):
        cases = (
            (499, 'house_build_item_consumer_pending'),
            (500, 'house_build_item_consumer_pending'),
            (501, 'house_build_item_consumer_pending'),
            (502, 'house_build_item_consumer_pending'),
        )
        tick = 700
        with patch.object(self.mall.store, 'purchase_cart', wraps=self.mall.store.purchase_cart) as commit:
            for product, reason in cases:
                carts = ([self.line(product)],
                         [self.line(9684), self.line(product)],
                         [self.line(product), self.line(10631), self.line(9388)])
                for rows in carts:
                    with self.subTest(product=product, cart=rows):
                        tick += 1
                        self.assert_rejected_unchanged(rows, tick, -68520, reason)
            commit.assert_not_called()


if __name__ == '__main__':
    unittest.main(verbosity=2)
