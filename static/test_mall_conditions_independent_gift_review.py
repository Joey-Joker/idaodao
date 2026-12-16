"""礼包协作智能体独立审阅：购买条件接线、真实下架与四盟令21天GET时效。"""
from copy import deepcopy
import hashlib
from itertools import product
import json
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import Mock, call, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'static'))
sys.path.insert(0, str(ROOT / 'static/mall'))

from decode_common_reward_ptt_20261112 import Reader
from mall_purchase_conditions import decode_condition, evaluate_condition
from native_item_lifetime import activate, initial_fields
from native_mall_catalog import ALLIANCE_TIMED_TOKENS, CatalogError, MallCatalog
from native_purchase_store import PurchaseStore
from static import test_native_mall as fixtures

OLD_LEVEL = re.compile(r'\s*return\s+CheckActorMinLevel\(\s*([1-9]\d*)\s*\)\s*;?\s*')
REVIEW_INPUTS = ('mall_purchase_conditions.py', 'native_mall_catalog.py', 'native_mall.py',
                 'native_purchase_store.py', 'native_item_lifetime.py', 'mall_protocol.py',
                 'static/mall/catalog.json', 'static/mall/item_lifetimes.json')


class IndependentGiftPurchaseReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.hashes = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in REVIEW_INPUTS}
        cls.catalog = MallCatalog()

    @classmethod
    def tearDownClass(cls):
        after = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in REVIEW_INPUTS}
        if after != cls.hashes:
            raise AssertionError('被审阅输入在测试期间变化，应重读变更后再审阅')
        print('INDEPENDENT_REVIEW_INPUTS ' + json.dumps(cls.hashes, sort_keys=True))

    setUp = fixtures.MallTests.setUp
    tearDown = fixtures.MallTests.tearDown
    attach = fixtures.MallTests.attach
    error = fixtures.MallTests.error

    def test_legacy_return_level_grammar_and_real_catalog_boundaries(self):
        conditions = {p['buy_condition'] for p in self.catalog.products.values()
                      if OLD_LEVEL.fullmatch(p['buy_condition'])}
        actual_count = len(conditions)
        for level, gap, inner, semicolon in product((1, 41, 70, 146), (' ', '\t', '\r\n'), ('', ' ', '\t'), ('', ';')):
            conditions.add(f' \nreturn{gap}CheckActorMinLevel({inner}{level}{inner}) {semicolon}\t\r\n')
        for condition in conditions:
            with self.subTest(condition=condition):
                threshold = int(OLD_LEVEL.fullmatch(condition)[1])
                self.assertEqual(decode_condition(condition), dict(kind='minimum_level', minimum_level=threshold))
                self.assertEqual(evaluate_condition(condition, level=threshold - 1), 'actor_level_too_low')
                self.assertIsNone(evaluate_condition(condition, level=threshold))
        print(f'LEGACY_GRAMMAR_REVIEW real_unique={actual_count} total_unique={len(conditions)}')

    def test_fullmatch_rejects_appended_or_prepended_lua_for_every_supported_script(self):
        conditions = {p['buy_condition'] for p in self.catalog.products.values()
                      if p['buy_condition'] and decode_condition(p['buy_condition']) is not None}
        context = dict(native_vip_0=True, seal_after_10_30=True, last_alliance_rank=4, last_merit=120000)
        for condition in conditions:
            for changed in (condition + ' or true', condition + '; return true',
                            condition + '\nreturn false', condition + '\x00',
                            condition + '\n-- extra', 'return true; ' + condition):
                with self.subTest(script=changed):
                    self.assertIsNone(decode_condition(changed))
                    self.assertEqual(evaluate_condition(changed, level=200, context=context),
                                     'scripted_or_unknown_condition')
        print(f'FULLMATCH_REVIEW scripts={len(conditions)} mutations={6 * len(conditions)}')

    def test_lua_short_circuit_queries_only_reached_server_state(self):
        vip = self.catalog.products[11581]['buy_condition']
        seal = self.catalog.products[1976]['buy_condition']
        cases = (
            (vip, object(), {'native_vip_0': False}, 'native_vip_0_not_active', ['native_vip_0']),
            (vip, object(), {'native_vip_0': None}, 'native_vip_0_required', ['native_vip_0']),
            (seal, object(), {'seal_after_10_30': False}, 'seal_condition_not_met', ['seal_after_10_30']),
            (self.catalog.products[10665]['buy_condition'], 145, {}, 'actor_level_too_low', []),
            (self.catalog.products[10665]['buy_condition'], 146, {'last_alliance_rank': 7}, 'last_alliance_rank_mismatch', ['last_alliance_rank']),
            (self.catalog.products[10665]['buy_condition'], 146, {'last_alliance_rank': 3}, 'last_alliance_rank_mismatch', ['last_alliance_rank']),
            (self.catalog.products[10665]['buy_condition'], 146, {'last_alliance_rank': 4, 'last_merit': 120000}, None, ['last_alliance_rank', 'last_merit']),
        )
        for condition, level, values, expected, queried in cases:
            with self.subTest(expected=expected):
                context = Mock()
                context.get.side_effect = values.__getitem__
                self.assertEqual(evaluate_condition(condition, level=level, context=context), expected)
                self.assertEqual(context.mock_calls, [call.get(key) for key in queried])

    def test_all_149_real_delisted_rows_still_reject_with_satisfied_conditions(self):
        baseline = json.loads((ROOT / 'static/mall/purchase_audit_six_agents_store255_final_20261126.json').read_bytes())
        targets = [r for r in baseline['product_details'] if r.get('reason') == 'scripted_or_unknown_condition']
        self.assertEqual(len(targets), 149)
        for target in targets:
            with self.subTest(commodity=target['id']):
                p = self.catalog.products[target['id']]
                rule = decode_condition(p['buy_condition'])
                context = dict(native_vip_0=True, seal_after_10_30=True, last_merit=120000,
                               last_alliance_rank=4 if rule.get('minimum_rank_exclusive') == 3 else 2)
                level = 104 if rule['kind'] == 'seal_and_maximum_level' else 200
                self.assertIsNone(evaluate_condition(p['buy_condition'], level=level, context=context))
                self.assertEqual(p['off_sell'], 1)
                with self.assertRaisesRegex(CatalogError, '^off_sell$'):
                    self.catalog.quote(dict(commodity_id=p['id'], count=1, price=target['unit_price'],
                                            price_type=target['currency']), level=level, purchase_context=context)
        expected = baseline['source_hashes'][str(Path('static/mall/catalog.json'))]
        self.assertEqual(self.hashes['static/mall/catalog.json'], expected)

    def test_six_real_alliance_orders_cannot_debit_or_deliver_while_delisted(self):
        for commodity in (10662, 10663, 10664, 10665, 10690, 10691):
            with self.subTest(commodity=commodity):
                self.path = Path(self.tmp.name) / f'delisted-{commodity}.json'
                mall = self.attach()
                mall.role = dict(level=146)
                mall.purchase_context = dict(last_alliance_rank=4 if commodity == 10665 else 2, last_merit=120000)
                mall.store.wall_clock = lambda: 1795708800
                mall.persist()
                saved, state = mall.store.path.read_bytes(), deepcopy(mall.store.state)
                p = self.catalog.products[commodity]
                price = p['discount'] if p['use_discount'] else p['price']
                result = mall.handle_request(0x3a6b, fixtures.request([(commodity, 1, price, p['currency_id'])]))
                self.assertLess(self.error(result), 0)
                self.assertEqual(self.events[-1][1]['reason'], 'off_sell')
                self.assertEqual(mall.store.state, state)
                self.assertEqual(mall.store.path.read_bytes(), saved)

    def test_two_token_lifetimes_decode_from_their_original_233_field_records(self):
        source = ROOT / 'static/mall/general_item_resources_20261112'
        raw = (source / 'ItemTable_Retail_plain.bin').read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), '00e5b022ad2592af2662991328883bd8fd2f9388c78d532d4ac9d3383dadee5a')
        policies = json.loads((source / 'normal_item_policy_rows.json').read_bytes())
        fields = json.loads((ROOT / 'static/equipment/timed_weapon_resources_20261112/item233_candidate_fields.json').read_bytes())
        for template in (3333043, 3333044):
            with self.subTest(template=template):
                policy = policies[str(template)]
                offset = policy['source_offset']
                reader = Reader(raw[offset:offset + policy['source_size']])
                self.assertEqual(reader.number('<H'), len(fields))
                row = {}
                for field in fields:
                    name, kind = field['name'], field['kind']
                    if name in ('ExpireCronArray', 'ExpireCron2Array'):
                        value = [reader.field('qstring') for _ in range(reader.number('<I'))]
                    elif kind == 'f32':
                        value = reader.number('<f')
                    elif kind == 'fvector':
                        value = [reader.number('<f') for _ in range(reader.number('<I'))]
                    else:
                        value = reader.field(kind)
                    row[name] = value
                self.assertEqual(reader.pos, len(reader.data))
                self.assertEqual((row['dwStringID'], row['enumExpireType'], row['nExpireDuration']), (template, 2, 21 * 86400))
                self.assertEqual((row['enumExpireType2'], row['nExpireDuration2'], row['ExpireCronArray'], row['ExpireCron2Array']), (0, 0, [], []))
                self.assertEqual(initial_fields(template, 1795708800), (1795708800 + 21 * 86400, 0))
                print(f'TOKEN_ORIGINAL_REVIEW template={template} offset={offset} size={reader.pos} expire_type=2 seconds={row["nExpireDuration"]}')

    def test_new_purchase_preserves_old_get_deadline_and_paid_retry_does_not_restart_it(self):
        stamp = 1795708800
        for commodity, template in ((10690, 3333043), (10691, 3333044)):
            with self.subTest(template=template):
                self.path = Path(self.tmp.name) / f'lifetime-{template}.json'
                mall = self.attach()
                mall.role = dict(level=146)
                mall.store.wall_clock = lambda: stamp
                p = self.catalog.products[commodity]
                first_packet = fixtures.request([(commodity, 1, p['price'], p['currency_id'])], tick=810)
                with patch.dict(self.catalog.products, {commodity: dict(p, off_sell=0)}):
                    self.assertEqual(self.error(mall.handle_request(0x3a6b, first_packet)), 0)
                    first = next(i for i in mall.store.state.items if i.template_id == template)
                    self.assertEqual((first.expire_time, first.expire_duration), (stamp + 1814400, 0))
                    mall.store.wall_clock = lambda: stamp + 123
                    next_packet = fixtures.request([(commodity, 1, p['price'], p['currency_id'])], tick=811)
                    self.assertEqual(self.error(mall.handle_request(0x3a6b, next_packet)), 0)
                tokens = sorted((i for i in mall.store.state.items if i.template_id == template), key=lambda i: i.expire_time)
                self.assertEqual([(i.count, i.expire_time, i.expire_duration) for i in tokens],
                                 [(1, stamp + 1814400, 0), (1, stamp + 123 + 1814400, 0)])
                self.assertEqual(tokens[0], first)
                saved = mall.store.path.read_bytes()
                mall.store.wall_clock = lambda: stamp + 86400
                self.assertEqual(self.error(mall.handle_request(0x3a6b, first_packet)), 0)
                self.assertEqual(mall.store.path.read_bytes(), saved)
                reloaded = PurchaseStore(mall.store.path, mall.actor, mall.store.policies, wall_clock=mall.store.wall_clock)
                self.assertEqual(sorted((i for i in reloaded.state.items if i.template_id == template), key=lambda i: i.expire_time), tokens)
                self.assertEqual(activate(first, first.expire_time - 1), first)
                with self.assertRaisesRegex(ValueError, '^item_expired$'):
                    activate(first, first.expire_time)
                self.assertEqual(self.catalog.products[commodity]['off_sell'], 1)

    def test_token_exception_does_not_enable_other_timed_templates_or_buy_exec(self):
        self.assertEqual(ALLIANCE_TIMED_TOKENS, frozenset((3333043, 3333044)))
        from timed_fashion_catalog import enabled_ids
        enabled = enabled_ids()
        candidate = next(int(k) for k in self.catalog.timed_items if int(k) not in ALLIANCE_TIMED_TOKENS
                         and int(k) not in enabled and int(k) in self.catalog.policies)
        base = self.catalog.products[80]
        row = dict(commodity_id=80, count=1, price=base['price'], price_type=base['currency_id'])
        with patch.dict(self.catalog.products, {80: dict(base, items=[dict(template_id=candidate, count=1)])}):
            with self.assertRaisesRegex(CatalogError, '^item_lifetime_not_recovered$'):
                self.catalog.quote(row, level=200)
        with patch.dict(self.catalog.products, {80: dict(base, buy_exec='return true')}):
            with self.assertRaisesRegex(CatalogError, '^scripted_or_unknown_condition$'):
                self.catalog.quote(row, level=200)


if __name__ == '__main__':
    from static.test_mall_gift_receipt_freshness_20261126 import temp_writes_only
    sys.addaudithook(temp_writes_only)
    unittest.main(verbosity=2)
