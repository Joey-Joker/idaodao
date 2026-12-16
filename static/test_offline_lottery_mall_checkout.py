"""本地奇珍/绘彩抽奖券的原商城结账契约；全部角色档在系统临时目录。"""
from copy import deepcopy
from datetime import datetime
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mall_period_policy import LOCAL_TIME, period_suffix
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from static import test_native_mall as fixture


# 商品、抽奖券、单价、货币、绑定、限购周期、限购数、是否包含1001913。
LISTINGS = (
    (9804, 3000392, 600, 1, 1, 2, 10, False),
    (9807, 3000392, 600, 0, 1, 3, 5000, True),
    (10508, 3000511, 980, 0, 0, 2, 15, False),
    (10506, 3000511, 1280, 0, 0, 2, 600, True),
)


class OfflineLotteryMallCheckoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()
        cls.now = datetime(2026, 11, 28, 12, tzinfo=LOCAL_TIME).timestamp()

    attach = fixture.MallTests.attach
    error = fixture.MallTests.error
    tearDown = fixture.MallTests.tearDown

    def setUp(self):
        fixture.MallTests.setUp(self)
        self.mall = self.attach(wallets=dict(points=10000000, bound_points=10000000, score=0))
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

    def test_original_prices_binding_limits_sale_fields_and_bundle_quotes(self):
        for product, ticket, price, currency, bound, period, limit, bonus in LISTINGS:
            with self.subTest(product=product):
                row = self.catalog.products[product]
                items = [dict(template_id=ticket, count=1)]
                if bonus:
                    items.append(dict(template_id=1001913, count=1))
                self.assertEqual(row['items'], items)
                self.assertEqual(tuple(row[key] for key in (
                    'price', 'effective_base_price', 'currency_id', 'bound',
                    'personal_limit_period', 'personal_limit_count', 'is_free',
                    'use_discount', 'discount', 'off_sell', 'sell_duration',
                    'sell_time_type', 'server_limit_count', 'combine_limit',
                    'buy_from_daojucheng', 'accumulate_limit', 'buy_condition', 'buy_exec')),
                    (price, price, currency, bound, period, limit,
                     0, 0, 0, 0, 0, 0, 0, 0, 0, 0, '', ''))
                self.assertNotIn(product, self.catalog.sale_windows)
                self.assertNotIn(product, self.catalog.draw_ticket_windows)
                self.assertNotIn(product, self.catalog.tianji_windows)
                self.assertNotIn(product, self.catalog.promotions)
                for now in (self.now, self.now + 8 * 86400):
                    offers = self.catalog.quote(
                        dict(zip(('commodity_id', 'count', 'price', 'price_type'),
                                 self.line(product, 2))),
                        now=now, level=150, role_model='00000001', completed_achievements={})
                    self.assertEqual(len(offers), len(items))
                    for index, ((offer, quantity), item) in enumerate(zip(offers, items, strict=True)):
                        self.assertEqual(
                            (offer.template_id, offer.pack_count, quantity, offer.currency,
                             offer.unit_price, offer.flags, offer.purchase_limit, offer.product_id),
                            (item['template_id'], 1, 2, 'points' if currency == 0 else 'bound_points',
                             price if index == 0 else 0, bound, limit if index == 0 else None,
                             f'c{product}.{index}' + period_suffix(period, now)))

    def test_mixed_purchase_preserves_both_bonus_bindings_and_hot_cold_replay(self):
        lottery = deepcopy(self.mall.store.state.fitting_lottery)
        pity = deepcopy(self.mall.store.state.gift_pity)
        order = fixture.request([self.line(product, count) for product, count in
                                 ((9804, 2), (9807, 3), (10508, 4), (10506, 5))], tick=100)
        self.assertEqual(self.error(self.mall.handle_request(0x3a6b, order)), 0)
        self.assertTrue(self.events[-1][1]['new_commit'])
        self.assertEqual(self.mall.store.state.wallets,
                         dict(points=9987880, bound_points=9998800, score=0))
        self.assertCountEqual(
            [(item.template_id, item.count, item.flags) for item in self.mall.store.state.items
             if item.template_id in (3000392, 3000511, 1001913)],
            [(3000392, 5, 1), (3000511, 9, 0), (1001913, 3, 1), (1001913, 5, 0)])
        self.assertEqual(self.mall.personal_counts(), {9804: 2, 9807: 3, 10508: 4, 10506: 5})
        self.assertEqual(self.mall.store.state.fitting_lottery, lottery)
        self.assertEqual(self.mall.store.state.gift_pity, pity)
        state, saved = deepcopy(self.mall.store.state), self.mall.store.path.read_bytes()
        with patch.object(self.catalog, 'quote', side_effect=AssertionError('paid replay requoted')), \
                patch.object(self.mall.store, 'purchase_cart', side_effect=AssertionError('paid replay recommitted')):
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
            self.assertEqual(self.error(cold.handle_request(0x3a6b, order)), 0)
        self.assertFalse(self.events[-1][1]['new_commit'])
        self.assertEqual(cold.store.state, state)
        self.assertEqual(cold.store.path.read_bytes(), saved)
        self.assertEqual(PurchaseStore(cold.store.path, fixture.ACTOR, self.catalog.policies).state, state)

    def test_wrong_price_currency_or_batch_total_cannot_buy_any_ticket(self):
        tick = 200
        for product, _, price, currency, *_ in LISTINGS:
            for line in ((product, 1, price - 1, currency),
                         (product, 1, price, 1 - currency),
                         (product, 2, price, currency)):
                with self.subTest(line=line):
                    tick += 1
                    self.assert_rejected_unchanged([line], tick, -68520, 'price_mismatch')

    def test_insufficient_balance_does_not_deliver_ticket_or_bundle_bonus(self):
        for tick, (product, _, price, currency, *_) in enumerate(LISTINGS, 300):
            with self.subTest(product=product):
                self.mall.store.state.wallets = dict(points=10000000, bound_points=10000000, score=0)
                self.mall.store.state.wallets['points' if currency == 0 else 'bound_points'] = price - 1
                self.mall.persist()
                self.assert_rejected_unchanged([self.line(product)], tick, -68530, 'Insufficient balance')

    def test_original_limit_boundaries_reject_new_buys_but_replay_paid_buys(self):
        orders = []
        for tick, (product, _, _, _, _, _, limit, _) in enumerate(LISTINGS, 400):
            with self.subTest(product=product):
                order = fixture.request([self.line(product, limit)], tick=tick)
                self.assertEqual(self.error(self.mall.handle_request(0x3a6b, order)), 0)
                self.assertEqual(self.mall.personal_counts()[product], limit)
                self.assert_rejected_unchanged([self.line(product)], tick + 10,
                                               -68524, 'Purchase limit exceeded')
                orders.append(order)
        self.assertCountEqual(
            [(item.template_id, item.count, item.flags) for item in self.mall.store.state.items
             if item.template_id in (3000392, 3000511, 1001913)],
            [(3000392, 5010, 1), (3000511, 615, 0), (1001913, 5000, 1), (1001913, 600, 0)])
        state, saved = deepcopy(self.mall.store.state), self.mall.store.path.read_bytes()
        with patch.object(self.catalog, 'quote', side_effect=AssertionError('limit replay requoted')):
            for order in orders:
                self.assertEqual(self.error(self.mall.handle_request(0x3a6b, order)), 0)
                self.assertFalse(self.events[-1][1]['new_commit'])
        self.assertEqual(self.mall.store.state, state)
        self.assertEqual(self.mall.store.path.read_bytes(), saved)

    def test_duplicate_cart_lines_cannot_bypass_any_original_limit(self):
        with patch.object(self.mall.store, 'purchase_cart', wraps=self.mall.store.purchase_cart) as commit:
            for tick, (product, _, _, _, _, _, limit, _) in enumerate(LISTINGS, 500):
                with self.subTest(product=product):
                    self.assert_rejected_unchanged(
                        [self.line(product, limit), self.line(product)], tick,
                        -68524, 'Purchase limit exceeded')
            commit.assert_not_called()

    def test_original_daily_and_weekly_counts_reset_independently(self):
        order = fixture.request([self.line(product, 2) for product, *_ in LISTINGS], tick=600)
        self.assertEqual(self.error(self.mall.handle_request(0x3a6b, order)), 0)
        cold = self.attach()
        cold.store.wall_clock = lambda: datetime(2026, 11, 29, 0, tzinfo=LOCAL_TIME).timestamp()
        self.assertEqual(cold.personal_counts(), {9804: 2, 9807: 0, 10508: 2, 10506: 2})
        state, saved = deepcopy(cold.store.state), cold.store.path.read_bytes()
        with patch.object(self.catalog, 'quote', side_effect=AssertionError('cross-day replay requoted')):
            self.assertEqual(self.error(cold.handle_request(0x3a6b, order)), 0)
        self.assertFalse(self.events[-1][1]['new_commit'])
        self.assertEqual(cold.store.state, state)
        self.assertEqual(cold.store.path.read_bytes(), saved)
        cold.store.wall_clock = lambda: datetime(2026, 11, 30, 0, tzinfo=LOCAL_TIME).timestamp()
        self.assertEqual(cold.personal_counts(), {9804: 0, 9807: 0, 10508: 0, 10506: 0})
        self.assertEqual(self.error(cold.handle_request(
            0x3a6b, fixture.request([self.line(product) for product, *_ in LISTINGS], tick=601))), 0)
        self.assertEqual(cold.personal_counts(), {9804: 1, 9807: 1, 10508: 1, 10506: 1})

    def test_other_pending_and_target_gates_still_reject_mixed_ticket_carts(self):
        cases = (
            (499, 'house_build_item_consumer_pending'),
            (500, 'house_build_item_consumer_pending'),
            (501, 'house_build_item_consumer_pending'),
            (502, 'house_build_item_consumer_pending'),
            (16, 'family_and_alliance_rally_pending'),
            (130, 'family_and_alliance_rally_pending'),
            (1324, 'family_and_alliance_rally_pending'),
            (1325, 'family_and_alliance_rally_pending'),
            (2796, 'gender_change_session_unavailable'),
            (2797, 'gender_change_session_unavailable'),
            (3500, 'ship_sail_paint_target_unavailable'),
            (3501, 'ship_sail_paint_target_unavailable'),
        )
        tick = 700
        with patch.object(self.mall.store, 'purchase_cart', wraps=self.mall.store.purchase_cart) as commit:
            for product, reason in cases:
                for rows in ([self.line(product)],
                             [self.line(9807), self.line(product), self.line(10506)],
                             [self.line(10506), self.line(product), self.line(9807)]):
                    with self.subTest(product=product, cart=rows):
                        tick += 1
                        self.assert_rejected_unchanged(rows, tick, -68520, reason)
            commit.assert_not_called()


if __name__ == '__main__':
    unittest.main(verbosity=2)
