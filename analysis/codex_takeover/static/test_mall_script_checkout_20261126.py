"""原脚本购买条件的商城事务回归；仅使用临时角色档。"""
import copy
import hashlib
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from native_mall_catalog import CatalogError, MallCatalog
from native_purchase_store import PurchaseStore
import test_native_mall as fixtures

ROOT = Path(__file__).resolve().parents[1]


class ScriptCheckoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()

    setUp = fixtures.MallTests.setUp
    tearDown = fixtures.MallTests.tearDown
    attach = fixtures.MallTests.attach
    error = fixtures.MallTests.error

    def test_original_146_level_scripts_keep_level_boundary_and_delisting(self):
        for commodity, price, currency in ((10690, 3980, 1), (10691, 5980, 0)):
            row = dict(commodity_id=commodity, count=1, price=price, price_type=currency)
            with self.subTest(commodity=commodity):
                with self.assertRaisesRegex(CatalogError, '^actor_level_too_low$'):
                    self.catalog.quote(row, level=145)
                with self.assertRaisesRegex(CatalogError, '^off_sell$'):
                    self.catalog.quote(row, level=146)

    def test_open_fixture_debits_delivers_reloads_and_replays_after_eligibility_changes(self):
        mall = self.attach()
        mall.role = dict(level=146)
        packet = fixtures.request([(80, 1, 4800, 0)], tick=700)
        product = dict(self.catalog.products[80],
                       buy_condition=self.catalog.products[10690]['buy_condition'])
        with patch.dict(self.catalog.products, {80: product}):
            self.assertEqual(self.error(mall.handle_request(0x3a6b, packet)), 0)
        saved = mall.store.path.read_bytes()
        self.assertEqual(mall.store.state.wallets['points'], 995200)
        self.assertEqual({i.template_id: i.count for i in mall.store.state.items},
                         {2220250: 4, 9554009: 1})
        loaded = PurchaseStore(mall.store.path, mall.actor, mall.store.policies)
        self.assertEqual(loaded.state.wallets, mall.store.state.wallets)
        self.assertEqual(sorted(loaded.state.items, key=lambda item: item.guid),
                         sorted(mall.store.state.items, key=lambda item: item.guid))
        mall.role['level'] = 145
        with patch.dict(self.catalog.products, {80: product}):
            self.assertEqual(self.error(mall.handle_request(0x3a6b, packet)), 0)
            self.assertEqual(mall.store.path.read_bytes(), saved)
            self.assertLess(self.error(mall.handle_request(0x3a6b, fixtures.request(
                [(80, 1, 4800, 0)], tick=701))), 0)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        self.assertEqual(self.events[-1][1]['reason'], 'actor_level_too_low')

    def test_later_script_failure_rejects_entire_cart_without_state_or_file_changes(self):
        mall = self.attach()
        mall.role = dict(level=145)
        mall.persist()
        before = copy.deepcopy(mall.store.state)
        saved = mall.store.path.read_bytes()
        replies = mall.handle_request(0x3a6b, fixtures.request(
            [(80, 1, 4800, 0), (10690, 1, 3980, 1)], tick=710))
        self.assertLess(self.error(replies), 0)
        self.assertEqual(self.events[-1][1]['reason'], 'actor_level_too_low')
        self.assertEqual(mall.store.state, before)
        self.assertEqual(mall.store.path.read_bytes(), saved)

    def test_checkout_uses_native_vip_context_instead_of_assuming_high_level_is_eligible(self):
        mall = self.attach()
        mall.role = dict(level=200)
        product = dict(self.catalog.products[80],
                       buy_condition=self.catalog.products[11581]['buy_condition'])
        packet = fixtures.request([(80, 1, 4800, 0)], tick=720)
        with patch.dict(self.catalog.products, {80: product}):
            for state, reason in ((None, 'native_vip_0_required'),
                                  ({'native_vip_0': False}, 'native_vip_0_not_active')):
                mall.purchase_context = state
                self.assertLess(self.error(mall.handle_request(0x3a6b, packet)), 0)
                self.assertEqual(self.events[-1][1]['reason'], reason)
                self.assertFalse(mall.store.path.exists())
            mall.purchase_context = {'native_vip_0': True}
            self.assertEqual(self.error(mall.handle_request(0x3a6b, packet)), 0)
        self.assertEqual(mall.store.state.wallets['points'], 995200)

    def test_six_original_alliance_listings_deliver_21_day_tokens_without_reset_on_reload(self):
        stamp = 1795708800
        prices = {10662: 1980, 10663: 2980, 10664: 2980, 10665: 2980, 10690: 3980, 10691: 5980}
        for commodity in (10662, 10663, 10664, 10665, 10690, 10691):
            with self.subTest(commodity=commodity):
                self.path = Path(self.tmp.name) / f'alliance-{commodity}.json'
                mall = self.attach()
                mall.role = dict(level=146)
                mall.purchase_context = dict(last_alliance_rank=4 if commodity == 10665 else 2,
                                             last_merit=120000)
                mall.store.wall_clock = lambda: stamp
                product = self.catalog.products[commodity]
                template = product['items'][0]['template_id']
                lifetime = self.catalog.timed_items[str(template)]
                self.assertEqual(lifetime, dict(expire_type=2, expire_duration=1814400,
                    expire_type2=0, expire_duration2=0, expire_cron_bytes=0, expire_cron2_bytes=0))
                price = prices[commodity]
                packet = fixtures.request([(commodity, 1, price, product['currency_id'])], tick=730)
                with patch.dict(self.catalog.products, {commodity: dict(product, off_sell=0)}):
                    self.assertEqual(self.error(mall.handle_request(0x3a6b, packet)), 0)
                token = next(item for item in mall.store.state.items if item.template_id == template)
                self.assertEqual((token.count, token.flags, token.expire_time, token.expire_duration),
                                 (1, product['bound'], stamp + 1814400, 0))
                currency = ('points', 'bound_points')[product['currency_id']]
                self.assertEqual(mall.store.state.wallets[currency], 1000000 - price)
                self.assertEqual(sum(item.count for item in mall.store.state.items
                                     if item.template_id == 1000929), 1)
                saved = mall.store.path.read_bytes()
                loaded = PurchaseStore(mall.store.path, mall.actor, mall.store.policies,
                                       wall_clock=lambda: stamp + 86400)
                restored = next(item for item in loaded.state.items if item.template_id == template)
                self.assertEqual(restored, token)
                mall.store.wall_clock = lambda: stamp + 86400
                self.assertEqual(self.error(mall.handle_request(0x3a6b, packet)), 0)
                self.assertEqual(mall.store.path.read_bytes(), saved)
                self.assertEqual(self.catalog.products[commodity]['off_sell'], 1)

    def test_unknown_and_execution_scripts_do_not_become_empty_conditions(self):
        row = dict(commodity_id=10690, count=1, price=3980, price_type=1)
        base = self.catalog.products[10690]
        for change in (dict(buy_condition='return CheckActorMinLevel(146) or true'),
                       dict(buy_condition='', buy_exec='GiveItem(3333043)')):
            with self.subTest(change=change), patch.dict(self.catalog.products,
                    {10690: dict(base, off_sell=0, **change)}):
                with self.assertRaisesRegex(CatalogError, '^scripted_or_unknown_condition$'):
                    self.catalog.quote(row, level=200)

    def test_baseline_149_all_receive_specific_results_and_original_catalog_is_unchanged(self):
        path = ROOT / 'static/mall/catalog.json'
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        baseline = json.loads((ROOT / 'static/mall/purchase_audit_six_agents_store255_final_20261126.json').read_bytes())
        rows = [r for r in baseline['product_details'] if r.get('reason') == 'scripted_or_unknown_condition']
        self.assertEqual(len(rows), 149)
        for row in rows:
            with self.subTest(commodity=row['id']):
                with self.assertRaises(CatalogError) as result:
                    self.catalog.quote(dict(commodity_id=row['id'], count=1,
                        price=row['unit_price'], price_type=row['currency']), level=200)
                self.assertNotEqual(str(result.exception), 'scripted_or_unknown_condition')
                self.assertEqual(self.catalog.products[row['id']]['off_sell'], 1)
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)


if __name__ == '__main__':
    unittest.main()
