"""商城当前结账守卫、混合订单及重放；全部角色档位于系统临时目录。"""
import copy
from datetime import datetime
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mall_period_policy import LOCAL_TIME
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore, VERSION
from static import test_native_mall as fixture


class CheckoutFollowupTests(unittest.TestCase):
    setUp = fixture.MallTests.setUp
    tearDown = fixture.MallTests.tearDown
    attach = fixture.MallTests.attach
    error = fixture.MallTests.error

    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()
        cls.now = datetime(2026, 11, 25, 12, tzinfo=LOCAL_TIME).timestamp()

    def line(self, product):
        row = self.catalog.products[product]
        price = 0 if row['is_free'] else row['discount'] if row['use_discount'] else row['price']
        return (product, 1, price, row['currency_id'])

    def test_pending_paid_goods_reject_both_mixed_cart_orders_without_changes(self):
        cases = (
            (11491, 'draw_ticket_activity_unavailable'),
            (499, 'house_build_item_consumer_pending'),
            (500, 'house_build_item_consumer_pending'),
            (501, 'house_build_item_consumer_pending'),
            (502, 'house_build_item_consumer_pending'),
            (2796, 'gender_change_session_unavailable'),
            (2797, 'gender_change_session_unavailable'),
            (3500, 'ship_sail_paint_target_unavailable'),
            (3501, 'ship_sail_paint_target_unavailable'),
            (16, 'family_and_alliance_rally_pending'),
            (130, 'family_and_alliance_rally_pending'),
            (1324, 'family_and_alliance_rally_pending'),
            (1325, 'family_and_alliance_rally_pending'),
        )
        mall = self.attach()
        mall.store.wall_clock = lambda: self.now
        mall.persist()
        mall.role = {'level': 150, 'model': '00000001'}
        before = copy.deepcopy(mall.store.state)
        saved = mall.store.path.read_bytes()
        bag = dict(self.items.bag.items)
        with patch.object(mall.store, 'purchase_cart', wraps=mall.store.purchase_cart) as commit:
            for tick, (product, reason) in enumerate(cases, 100):
                for reverse in (False, True):
                    with self.subTest(product=product, pending_first=reverse):
                        rows = [self.line(1361), self.line(product)]
                        if reverse:
                            rows.reverse()
                        result = mall.handle_request(0x3a6b, fixture.request(rows, tick=tick))
                        self.assertEqual(self.error(result), -68520)
                        self.assertEqual(self.events[-1][1]['reason'], reason)
                        self.assertFalse(self.events[-1][1]['new_commit'])
                        self.assertEqual(mall.store.state, before)
                        self.assertEqual(self.items.bag.items, bag)
                        self.assertEqual(mall.store.path.read_bytes(), saved)
            commit.assert_not_called()

    def test_recovered_listings_are_not_blocked_by_old_pending_guards(self):
        products = (
            451, 428, 1390, 1391, 452, 429, 1388, 1389, 453, 430, 1358, 1359,
            1361, 1362, 256, 299, 370, 371, 8309, 9733,
            9684, 10631, 9388, 10508, 10506, 11608, 11609, 9804, 9807,
            *range(2000, 2016),
            3523, 3524, 3522, 3518, 3519, 3516, 3517, 3520, 3521,
        )
        for product in products:
            with self.subTest(product=product):
                tid, count, price, currency = self.line(product)
                offers = self.catalog.quote(
                    dict(commodity_id=tid, count=count, price=price, price_type=currency),
                    now=self.now, level=150, role_model='00000001', completed_achievements={})
                self.assertTrue(offers)

    def test_mixed_supported_cart_commits_once_and_replays_after_cold_load(self):
        mall = self.attach()
        mall.store.wall_clock = lambda: self.now
        order = fixture.request([self.line(p) for p in (451, 428, 1361, 256)], tick=201)
        self.assertEqual(self.error(mall.handle_request(0x3a6b, order)), 0)
        self.assertTrue(self.events[-1][1]['new_commit'])
        self.assertEqual(mall.store.state.wallets['points'], 990100)
        self.assertEqual(mall.store.state.wallets['bound_points'], 997000)
        saved = mall.store.path.read_bytes()
        expected = copy.deepcopy(mall.store.state)
        expected.items.sort(key=lambda item: (item.container, item.position))
        cold = self.attach()
        cold.store.wall_clock = lambda: self.now + 86400
        with patch.object(self.catalog, 'quote', side_effect=AssertionError('paid replay must not requote')):
            self.assertEqual(self.error(cold.handle_request(0x3a6b, order)), 0)
        self.assertFalse(self.events[-1][1]['new_commit'])
        self.assertEqual(cold.store.state, expected)
        self.assertEqual(cold.store.path.read_bytes(), saved)
        self.assertEqual(PurchaseStore(cold.store.path, fixture.ACTOR, cold.store.policies).state, expected)

    def test_mixed_currency_insufficient_balance_rolls_back_whole_cart(self):
        mall = self.attach(wallets={'points': 10000, 'bound_points': 2999, 'score': 0})
        mall.store.wall_clock = lambda: self.now
        mall.persist()
        before = copy.deepcopy(mall.store.state)
        saved = mall.store.path.read_bytes()
        order = fixture.request([self.line(1361), self.line(428)], tick=301)
        self.assertEqual(self.error(mall.handle_request(0x3a6b, order)), -68530)
        self.assertEqual(mall.store.state, before)
        self.assertEqual(mall.store.path.read_bytes(), saved)

    def test_mixed_cart_failed_replace_keeps_wallets_bag_and_receipts(self):
        mall = self.attach()
        mall.store.wall_clock = lambda: self.now
        mall.persist()
        before = copy.deepcopy(mall.store.state)
        saved = mall.store.path.read_bytes()
        bag = dict(self.items.bag.items)
        order = fixture.request([self.line(1361), self.line(428)], tick=401)
        with patch('native_purchase_store.os.replace', side_effect=OSError('checkout followup disk failure')):
            with self.assertRaisesRegex(OSError, 'checkout followup disk failure'):
                mall.handle_request(0x3a6b, order)
        self.assertEqual(mall.store.state, before)
        self.assertEqual(self.items.bag.items, bag)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        self.assertEqual(PurchaseStore(mall.store.path, fixture.ACTOR, mall.store.policies).state, before)

    def test_free_welcome_claim_is_zero_cost_and_retains_daily_limit(self):
        mall = self.attach()
        mall.store.wall_clock = lambda: self.now
        wallets = dict(mall.store.state.wallets)
        order = fixture.request([self.line(3499)], tick=501)
        self.assertEqual(self.error(mall.handle_request(0x3a6b, order)), 0)
        saved = mall.store.path.read_bytes()
        self.assertEqual(self.error(mall.handle_request(0x3a6b, order)), 0)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        self.assertEqual(self.error(mall.handle_request(0x3a6b, fixture.request([self.line(3499)], tick=502))), -68524)
        self.assertEqual(mall.store.state.wallets, wallets)
        self.assertEqual(sum(i.count for i in mall.store.state.items if i.template_id == 2491234), 1)
        self.assertEqual(mall.store.path.read_bytes(), saved)


if __name__ == '__main__':
    print('Checkout followup store VERSION=' + str(VERSION), flush=True)
    unittest.main()
