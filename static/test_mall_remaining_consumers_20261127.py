"""原20条用途缺口的条件能力矩阵；只使用临时角色档，--report 输出 JSON。"""
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from native_mall_catalog import (MallCatalog, SHIP_SAIL_PAINT_UNAVAILABLE,
                                 GENDER_CHANGE_SESSION_UNAVAILABLE)
import native_ship_refit as refit
from static import test_native_mall as mall_fixtures
from static import test_ship_paint_supported_operation_20261127 as paint_fixtures
from static.mall.test_mall_gender_change_supported_session_20261127 import SupportedGenderSessionFixture

BASELINE = ROOT / 'static/mall/purchase_audit_six_agents_store255_final_20261126.json'
PAINT_PRODUCTS = (3500, 3501)
GENDER_PRODUCTS = (2796, 2797)
RESTORED = {8309, 9733, 10631, 9684, 9804, 9807, 11609, 11608, 10508, 10506, 9388}
PENDING = {
    502: 'house_build_item_consumer_pending',
    501: 'house_build_item_consumer_pending',
    500: 'house_build_item_consumer_pending',
    499: 'house_build_item_consumer_pending',
    11491: 'draw_ticket_activity_unavailable',
}
OBSERVATIONS = {}


class RemainingConsumerCapabilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()
        baseline = json.loads(BASELINE.read_bytes())
        reasons = set(PENDING.values()) | {'ship_sail_dyeing_pending', 'gender_change_runtime_unavailable'}
        cls.original = {row['id']: row for row in baseline['product_details']
                        if row.get('reason') in reasons or row['id'] in RESTORED}

    def setUp(self):
        self.assertEqual(set(self.original), set(PENDING) | set(PAINT_PRODUCTS) | set(GENDER_PRODUCTS) | RESTORED)
        self.assertEqual(len(self.original), 20)
        paint_fixtures.SupportedShipPaintTests.setUp(self)
        self.store.state.wallets['bound_points'] += self.original[9733]['unit_price']
        self.mall.role = self.coordinator.role
        self.events = []
        self.mall.emit = lambda event, **fields: self.events.append((event, fields))
        self.assertTrue(self.store.path.is_relative_to(Path(self.temp.name)))

    prepare_owned_ship = paint_fixtures.SupportedShipPaintTests.prepare_owned_ship
    error = mall_fixtures.MallTests.error

    def row(self, product):
        original = self.original[product]
        return (product, 1, original['unit_price'], original['currency'])

    def saved(self):
        return (deepcopy(self.store.state), self.store.path.read_bytes(),
                dict(self.mall.items.bag.items))

    def matrix(self, context, *, eligible):
        observed = {}
        for tick, product in enumerate(sorted(self.original), 100):
            if product in GENDER_PRODUCTS:
                continue
            with self.subTest(context=context, product=product):
                self.assertEqual(refit.paint_purchase_available(self.store.state), eligible)
                row = self.row(product)
                saved = self.saved()
                with patch.object(self.catalog, 'quote', wraps=self.catalog.quote) as quote:
                    replies = self.mall.handle_request(0x3a6b, mall_fixtures.request(
                        [row], tick=tick, actor=self.mall.actor))
                quote.assert_called_once()
                arguments = quote.call_args.kwargs
                self.assertEqual(arguments['level'], 160)
                self.assertEqual(arguments['ship_paint_available'],
                                 eligible and product in PAINT_PRODUCTS)
                event, purchase = self.events[-1]
                self.assertEqual(event, 'mall_purchase')
                reason = (PENDING[product] if product in PENDING
                          else None if eligible or product in RESTORED else SHIP_SAIL_PAINT_UNAVAILABLE)
                self.assertEqual(purchase['reason'], reason)
                self.assertEqual(self.error(replies), 0 if reason is None else -68520)
                self.assertEqual(purchase['new_commit'], reason is None)
                if reason is not None:
                    self.assertEqual(self.saved(), saved)
                elif product in RESTORED:
                    currency = ('points','bound_points')[row[3]]
                    wallets = dict(saved[0].wallets)
                    wallets[currency] -= row[2]
                    self.assertEqual(self.store.state.wallets, wallets)
                    for item in self.catalog.products[product]['items']:
                        old, new = (sum(i.count for i in state.items if i.template_id == item['template_id'])
                                    for state in (saved[0], self.store.state))
                        self.assertEqual(new - old, item['count'])
                else:
                    currency = 'points' if product == 3500 else 'bound_points'
                    wallets = dict(saved[0].wallets)
                    wallets[currency] -= 500
                    self.assertEqual(self.store.state.wallets, wallets)
                    paints = [item for item in self.store.state.items
                              if item.template_id == refit.PAINT_ITEM]
                    self.assertEqual(sum(item.count for item in paints),
                                     sum(item.count for item in saved[0].items
                                         if item.template_id == refit.PAINT_ITEM) + 1)
                    self.assertEqual(sum(item.count for item in paints
                                         if item.flags == product - 3500), 1)
                    self.assertEqual(self.store.state.ships, saved[0].ships)
                    self.assertEqual(self.store.state.ship_parts, saved[0].ship_parts)
                observed[product] = dict(quote_supported=reason is None, reason=purchase['reason'],
                                         ship_paint_available=arguments['ship_paint_available'],
                                         gender_change_available=arguments['gender_change_available'],
                                         observation_source='ship_paint_fixture_' + context)
        fixture = SupportedGenderSessionFixture(self)
        if eligible:
            fixture.eligible()
        else:
            self.assertIsNone(fixture.terrain.player_sample(*fixture.scope()))
        source = fixture.source()
        source['gender_change_issue'] = fixture.session.gender_change_issue()
        OBSERVATIONS['gender_session_source_' + context] = source
        for tick, product in enumerate(GENDER_PRODUCTS, 300):
            with self.subTest(context=context, product=product):
                saved = fixture.saved()
                with patch.object(fixture.mall.catalog, 'quote', wraps=fixture.mall.catalog.quote) as quote:
                    if eligible:
                        fixture.buy(product, tick=tick)
                    else:
                        replies = fixture.session.handle_request(0x3a6b, mall_fixtures.request(
                            [fixture.row(product)], tick=tick, actor=fixture.actor))
                        self.assertEqual(fixture.purchase_error(replies), -68520)
                        self.assertEqual(fixture.saved(), saved)
                quote.assert_called_once()
                arguments = quote.call_args.kwargs
                self.assertIs(arguments['gender_change_available'], eligible)
                self.assertFalse(arguments['ship_paint_available'])
                reason = None if eligible else GENDER_CHANGE_SESSION_UNAVAILABLE
                self.assertEqual(fixture.purchase_event()['reason'], reason)
                self.assertIs(fixture.purchase_event()['new_commit'], eligible)
                observed[product] = dict(quote_supported=eligible, reason=reason,
                    ship_paint_available=False, gender_change_available=arguments['gender_change_available'],
                    observation_source='gender_session_source_' + context)
        OBSERVATIONS[context] = observed
        return observed

    def test_real_eligible_sources_enable_paint_and_gender_products(self):
        self.prepare_owned_ship()
        receipts = deepcopy(self.store.state.receipts)
        result = self.matrix('eligible_target', eligible=True)
        self.assertEqual({product for product, row in result.items() if row['quote_supported']},
                         set(PAINT_PRODUCTS) | set(GENDER_PRODUCTS) | RESTORED)
        self.assertEqual(self.store.state.wallets, dict(points=58260, bound_points=11440, score=0))
        self.assertEqual(len(self.store.state.receipts), len(receipts) + len(RESTORED) + 2)
        self.assertEqual({key: self.store.state.receipts[key] for key in receipts}, receipts)

    def test_missing_target_or_native_session_only_allows_restored_products(self):
        self.mall.persist()
        result = self.matrix('no_target', eligible=False)
        self.assertEqual({p for p,r in result.items() if r['quote_supported']}, RESTORED)
        self.assertEqual(self.store.state.wallets, dict(points=58760, bound_points=11940, score=0))

    def test_legal_paint_line_cannot_make_any_other_pending_cart_commit(self):
        self.prepare_owned_ship()
        saved = self.saved()
        rejected = []
        for index, (product, reason) in enumerate(sorted(PENDING.items())):
            with self.subTest(product=product):
                paint = PAINT_PRODUCTS[index % 2]
                with patch.object(self.catalog, 'quote', wraps=self.catalog.quote) as quote:
                    replies = self.mall.handle_request(0x3a6b, mall_fixtures.request(
                        [self.row(paint), self.row(product)], tick=200 + index, actor=self.mall.actor))
                self.assertEqual(quote.call_count, 2)
                self.assertTrue(quote.call_args_list[0].kwargs['ship_paint_available'])
                self.assertFalse(quote.call_args_list[1].kwargs['ship_paint_available'])
                self.assertEqual(self.error(replies), -68520)
                self.assertEqual(self.events[-1][1]['reason'], reason)
                self.assertFalse(self.events[-1][1]['new_commit'])
                self.assertEqual(self.saved(), saved)
                rejected.append(product)
        OBSERVATIONS['pending_mixed_carts_atomic'] = rejected


def capability_report():
    legal, absent = OBSERVATIONS['eligible_target'], OBSERVATIONS['no_target']
    rows = [dict(product_id=product,
                 capability=('implemented' if absent[product]['quote_supported']
                             else 'implemented_requires_eligible_target' if legal[product]['quote_supported']
                             else 'implementation_pending'),
                 with_eligible_target=legal[product], without_target=absent[product])
            for product in sorted(legal)]
    sources = [BASELINE, Path(__file__), ROOT / 'native_mall.py', ROOT / 'native_mall_catalog.py',
               ROOT / 'native_ship_refit.py', Path(paint_fixtures.__file__),
               ROOT / 'static/mall/test_mall_gender_change_supported_session_20261127.py',
               ROOT / 'gender_session_rules.py', ROOT / 'career_session.py', ROOT / 'npc_terrain.py']
    return dict(schema='mall-remaining-consumers-capability-matrix-v2', original_records=len(rows),
                conditionally_supported=[row['product_id'] for row in rows
                                         if row['capability'] == 'implemented_requires_eligible_target'],
                implementation_pending=len([row for row in rows if row['capability'] == 'implementation_pending']),
                pending_reasons=dict(Counter(row['with_eligible_target']['reason'] for row in rows
                                             if row['capability'] == 'implementation_pending')),
                matrix=rows, mixed_cart_rejections=OBSERVATIONS['pending_mixed_carts_atomic'],
                observation_sources={
                    'ship_paint_fixture_eligible_target': dict(fixture=str(Path(paint_fixtures.__file__).resolve()),
                        preowned_hull=9000106, preowned_sail=9100201, real_warehouse_register_handlers=True,
                        acquisition_verified=False, gender_permission_supplied=False),
                    'ship_paint_fixture_no_target': dict(fixture=str(Path(paint_fixtures.__file__).resolve()),
                        owned_ship_target=False, gender_permission_supplied=False),
                    **{key: value for key, value in OBSERVATIONS.items() if key.startswith('gender_session_source_')}},
                fixture_scope='Per-row sources merged: real ship target fixture for paints/pending16; real career1 login/D47 and accepted Terrain sample for gender products. No qualification callback is replaced.',
                quote_scope='Original catalog, real Mall -> quote -> PurchaseStore; quote wraps observe arguments without changing decisions.',
                qizhen_count_created=False, qizhen_draw_enabled=False,
                full_directory_audit_run=False,
                sources=[dict(path=str(path), sha256=hashlib.sha256(path.read_bytes()).hexdigest())
                         for path in sources])


if __name__ == '__main__':
    started = time.perf_counter()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(RemainingConsumerCapabilityTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if result.wasSuccessful() and '--report' in sys.argv:
        report = capability_report()
        report['verification'] = dict(tests_run=result.testsRun, failures=0, errors=0,
                                      seconds=round(time.perf_counter() - started, 3))
        print(json.dumps(report, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result.wasSuccessful() else 1)
