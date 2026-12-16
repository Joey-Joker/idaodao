"""原固定售卖期、预告、过期重放与购物车原子性；仅临时档。"""
import copy
from datetime import datetime
from pathlib import Path
import unittest
from unittest.mock import patch

from mall_period_policy import LOCAL_TIME
from mall_sale_time import load_sale_windows, sale_reason
from native_mall_catalog import MallCatalog, CatalogError
import test_native_mall as fixtures


class SaleTimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()

    setUp = fixtures.MallTests.setUp
    tearDown = fixtures.MallTests.tearDown
    attach = fixtures.MallTests.attach
    error = fixtures.MallTests.error

    def test_every_original_window_hours_and_date_boundaries(self):
        fixed = relative = preview = 0
        today = datetime(2026, 11, 12, tzinfo=LOCAL_TIME).timestamp()
        for window in self.catalog.sale_windows.values():
            if window['time_type']:
                relative += 1
                self.assertEqual(sale_reason(window, today), 'relative_sale_clock_not_recovered')
                continue
            fixed += 1
            start = datetime.strptime(window['start'], '%Y-%m-%d %H:%M:%S').replace(tzinfo=LOCAL_TIME).timestamp()
            self.assertEqual(window['opens_at'], start)
            self.assertEqual(window['closes_at']-start, window['duration_hours']*3600)
            self.assertEqual(sale_reason(window, start-1), 'sale_not_started')
            self.assertIsNone(sale_reason(window, start))
            self.assertIsNone(sale_reason(window, window['closes_at']-1))
            self.assertEqual(sale_reason(window, window['closes_at']), 'sale_ended')
            self.assertEqual(sale_reason(window, today), 'sale_ended')
            if window['preview_hours']:
                preview += 1
                self.assertEqual(sale_reason(window, start-window['preview_hours']*3600+1), 'sale_not_started')
        self.assertEqual((fixed, relative), (4795, 2))
        self.assertEqual(preview, 0)
        window = dict(self.catalog.sale_windows[11559], preview_hours=24)
        self.assertEqual(sale_reason(window, window['opens_at']-1), 'sale_not_started')

    def test_historical_purchase_reload_and_retry_after_end(self):
        mall = self.attach()
        window = self.catalog.sale_windows[11559]
        mall.store.wall_clock = lambda: window['opens_at']
        packet = fixtures.request([(11559, 1, 600, 0)])
        self.assertEqual(self.error(mall.handle_request(0x3a6b, packet)), 0)
        state = copy.deepcopy(mall.store.state)
        saved = mall.store.path.read_bytes()
        self.assertEqual(state.wallets['points'], 999400)
        self.assertEqual(sum(item.count for item in state.items if item.template_id == 2491741), 1)
        mall.store.wall_clock = lambda: window['closes_at']
        self.assertEqual(self.error(mall.handle_request(0x3a6b, packet)), 0)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        mall.nonce = 'new-order-after-end'
        self.assertLess(self.error(mall.handle_request(0x3a6b, packet)), 0)
        self.assertEqual(mall.store.state, state)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        loaded = self.attach('reloaded')
        self.assertEqual(loaded.store.state.wallets, state.wallets)
        self.assertEqual(sorted(loaded.store.state.items, key=lambda item: item.guid),
                         sorted(state.items, key=lambda item: item.guid))

    def test_closed_or_future_row_rejects_entire_cart_without_charge(self):
        mall = self.attach()
        window = self.catalog.sale_windows[11559]
        before = copy.deepcopy(mall.store.state)
        packet = fixtures.request([(80, 1, 4800, 0), (11559, 1, 600, 0)])
        for stamp, reason in [(window['opens_at']-1, 'sale_not_started'), (window['closes_at'], 'sale_ended')]:
            mall.store.wall_clock = lambda: stamp
            self.assertLess(self.error(mall.handle_request(0x3a6b, packet)), 0)
            self.assertEqual(self.events[-1][1]['reason'], reason)
            self.assertEqual(mall.store.state, before)
            self.assertFalse(mall.store.path.exists())

    def test_off_sell_and_relative_do_not_open_with_arbitrary_clock(self):
        for tid in (11520, 11524):
            product = self.catalog.products[tid]
            row = dict(commodity_id=tid, count=1, price=product['price'], price_type=product['currency_id'])
            with self.assertRaisesRegex(CatalogError, '^off_sell$'):
                self.catalog.quote(row, now=0, level=200)
            with patch.dict(self.catalog.products, {tid: dict(product, off_sell=0)}):
                with self.assertRaisesRegex(CatalogError, '^relative_sale_clock_not_recovered$'):
                    self.catalog.quote(row, now=0, level=200)

    def test_active_window_preserves_price_and_limit_rules(self):
        mall = self.attach()
        mall.store.wall_clock = lambda: self.catalog.sale_windows[11559]['opens_at']+1
        state = copy.deepcopy(mall.store.state)
        for row in [(11559, 1, 1, 0), (11559, 1, 600, 1), (11559, 201, 120600, 0)]:
            self.assertLess(self.error(mall.handle_request(0x3a6b, fixtures.request([row]))), 0)
            self.assertEqual(mall.store.state, state)
            self.assertFalse(mall.store.path.exists())

    def test_catalog_identity_is_required_for_supplement(self):
        root = Path(__file__).resolve().parent/'mall'
        with self.assertRaisesRegex(ValueError, 'do not match'):
            load_sale_windows(root, b'{}', self.catalog.products)

    def test_tianji_four_season_products_have_own_window_and_no_expired_charge(self):
        from native_system_chat import SYSTEM_NOTICE
        mall=self.attach();mall.role={'level':70}
        start=datetime(2024,12,11,8,tzinfo=LOCAL_TIME).timestamp()
        end=datetime(2025,5,19,tzinfo=LOCAL_TIME).timestamp()
        tiers=((10960,1,600,1),(10961,1,900,0),(10962,1,1280,0),(9998,1,2980,0))
        before=copy.deepcopy(mall.store.state)
        self.assertEqual(set(self.catalog.tianji_windows),{row[0] for row in tiers})
        for cid,count,price,currency in tiers:
            request=dict(commodity_id=cid,count=count,price=price,price_type=currency)
            for stamp,level,reason in ((start-1,70,'sale_not_started'),(start,69,'actor_level_too_low'),
                (end-1,70,'item_consumer_not_recovered'),(end,70,'sale_ended')):
                with self.subTest(product=cid,time=stamp,level=level), self.assertRaisesRegex(CatalogError,'^'+reason+'$'):
                    self.catalog.quote(request,now=stamp,level=level)
            mall.store.wall_clock=lambda:end
            replies=mall.handle_request(0x3a6b,fixtures.request([(80,1,4800,0),(cid,count,price,currency)]))
            self.assertLess(self.error(replies),0)
            notice=next(packet for packet in replies if int.from_bytes(packet[4:8],'big')==SYSTEM_NOTICE)
            self.assertIn('该商品售卖期已结束。'.encode(),notice)
            self.assertEqual(self.events[-1][1]['reason'],'sale_ended')
            self.assertEqual(mall.store.state,before)
            self.assertFalse(mall.store.path.exists())


if __name__ == '__main__':
    unittest.main()
