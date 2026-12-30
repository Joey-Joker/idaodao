"""六种原材料礼包：实际开盒、制作扣料、事务及完整临时角色冷登录。"""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from gift_catalog import load_catalog
from gift_simple_rules import apply_simple_rules, compile_simple
from native_mall_catalog import MallCatalog
from money_protocol import build_money_sync
from static.test_phase49_original_fixed_bindings import request, result
from static import test_phase51_gender_gifts as gender_fixture
from static import test_phase56_fixed_bundles as fixed_fixture

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127'


def totals(state):
    return Counter({i.template_id: sum(getattr(j, 'count', 1) for j in state.items if j.template_id == i.template_id) for i in state.items})


class CraftBundleTests(unittest.TestCase):
    connect = gender_fixture.GenderGiftCompletionTests.connect
    test_each_failed_save_rolls_back_then_same_request_retries = fixed_fixture.FixedBundleTests.test_every_new_source_disk_failure_rolls_back_all_items_wallets_receipt_and_cooldown_then_retries
    test_original_level_batch_bag_slots_and_exact_cooldown = fixed_fixture.FixedBundleTests.test_new_source_level_batch_bag_slot_boundaries_and_exact_original_cooldown

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads((OUT / 'phase57_craft_bundles_baseline_20261201.json').read_bytes())
        cls.rules = load_catalog()
        cls.mall_catalog = MallCatalog()
        cls.rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def setUp(self):
        temp = TemporaryDirectory(prefix='phase57_craft_bundles_')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.wall = [1796011200.]
        self.mono = [100.]
        self.events = []

    def test_six_original_rules_fourteen_rows_and_all_3438_prior_hashes(self):
        self.assertEqual(len(self.baseline['original_rows']), 14)
        for key, expected in self.baseline['expected_rules'].items():
            actual = self.rules['items'][key]
            self.assertEqual({name: actual[name] for name in expected}, expected, key)
            self.assertEqual(actual['mode'], 'native_simple_rewards')
            self.assertNotIn(key, self.rules['unsupported'])
        for key, expected in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key], sort_keys=True, ensure_ascii=False).encode()).hexdigest(), expected, key)

    def test_every_source_flag_default_single_and_max_batch_exact_items_money_wire_and_cold_replay(self):
        cases = 0
        for key, rule in self.baseline['expected_rules'].items():
            for flags in (0, 1):
                for batch in ([0, 1, rule['batch_max']] if rule['batch_max'] > 1 else [0, 1]):
                    with self.subTest(box=key, flags=flags, batch=batch):
                        count = batch or 1
                        label = f'{key}-{flags}-{batch}'
                        mall, gifts, _ = self.connect(int(key), flags=flags, label=label, count=count)
                        mall.money_template = build_money_sync(mall.actor, range(1000, 1038), negative=range(38),
                            weekly=[(i, i+1, i+2, i+3, i+4, i+5) for i in range(38)],
                            accumulated=[(i, i+6, 0, i+7, 0) for i in range(38)])
                        before = deepcopy(mall.store.state)
                        wire = bytearray(mall.money())
                        raw = request(batch=batch)
                        self.assertEqual(result(packets := gifts.handle_request(0x3E80, raw)), 0, self.events[-1:])
                        self.assertEqual(totals(mall.store.state), Counter({g['template_id']: g['count'] * count for g in rule['grants']}))
                        self.assertTrue(all((i.flags, i.expire_time, i.expire_duration) == (1, 0, 0) for i in mall.store.state.items))
                        expected = dict(before.wallets)
                        for grant in rule['wallet_grants']:
                            currency = grant['currency']
                            expected[currency] = expected.get(currency, 0) + grant['count'] * count
                            struct.pack_into('>Q', wire, 20 + {'silver': 0, 'bound_silver': 1}[currency] * 8, expected[currency])
                        self.assertEqual(mall.store.state.wallets, expected)
                        self.assertEqual([p for p in packets if int.from_bytes(p[4:8], 'big') == 0x6CD], [bytes(wire)] if rule['wallet_grants'] else [])
                        saved = mall.store.path.read_bytes()
                        self.assertEqual(result(gifts.handle_request(0x3E80, raw)), 0)
                        self.assertEqual(mall.store.path.read_bytes(), saved)
                        cold, handler, _ = self.connect(int(key), flags=flags, label=label, count=count)
                        self.assertEqual(cold.store.state, mall.store.state)
                        self.assertEqual(result(handler.handle_request(0x3E80, raw)), 0)
                        self.assertEqual(cold.store.path.read_bytes(), saved)
                        cases += 1
        self.assertEqual(cases, sum(2 * (3 if r['batch_max'] > 1 else 2) for r in self.baseline['expected_rules'].values()))

    def test_all_new_wallet_exact_cap_and_one_over_are_atomic(self):
        for key, rule in self.baseline['expected_rules'].items():
            for grant in rule['wallet_grants']:
                currency, amount = grant['currency'], grant['count']
                maximum = self.limits[149]['bag_max' if currency == 'silver' else 'bag_max_bound']
                for extra in (0, 1):
                    with self.subTest(box=key, currency=currency, extra=extra):
                        mall, gifts, _ = self.connect(int(key), label=f'{key}-{currency}-{extra}')
                        state = deepcopy(mall.store.state)
                        state.wallets[currency] = maximum - amount + extra
                        mall.store._commit(state)
                        mall._restore()
                        before = deepcopy(mall.store.state)
                        saved = mall.store.path.read_bytes()
                        error = result(gifts.handle_request(0x3E80, request()))
                        if extra:
                            self.assertLess(error, 0)
                            self.assertEqual(mall.store.state, before)
                            self.assertEqual(mall.store.path.read_bytes(), saved)
                        else:
                            self.assertEqual(error, 0)
                            self.assertEqual(mall.store.state.wallets[currency], maximum)

    def test_strict_scripts_all_source_and_reward_lifetimes_and_unrelated_guards(self):
        bindings = {int(key): value['binding'] for key, value in self.policies.items()}
        for box in self.baseline['candidate_ids']:
            row = self.rows[str(box)]
            for change in (dict(other_effect=row['other_effect'] + 'UnknownCall()'), dict(condition='return IsVIP()'), dict(cost_item=1), dict(other_batch_effect='UnknownCall()')):
                with self.subTest(box=box, change=change), self.assertRaises(ValueError):
                    compile_simple(dict(row, **change), self.mall_catalog.items, bindings, money_limits=self.limits)
        path = ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json'
        read = Path.read_bytes
        for key in self.baseline['original_rows']:
            source = key if int(key) in self.baseline['candidate_ids'] else next(
                box for box, row in self.baseline['expected_rules'].items() if int(key) in {g['template_id'] for g in row['grants']})
            changed = deepcopy(self.policies)
            changed[key]['expire_type'] = 1
            raw = json.dumps(changed).encode()
            document = deepcopy(self.rules)
            del document['items'][source]
            with patch.object(Path, 'read_bytes', lambda p: raw if p == path else read(p)):
                apply_simple_rules(document)
            self.assertNotIn(source, document['items'], (key, source))
        for key in ('182447', '2100208', '2400150', '2490114', '2490548'):
            self.assertIn(key, self.rules['unsupported'])


class CraftBundleSessionTests(unittest.TestCase):
    def open_fixture(self):
        from static.test_phase54_mixed_gender_gift import MixedGenderConsumers
        fixture = MixedGenderConsumers()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        session, mall = fixture.enter()
        return fixture, session, mall

    def craft_request(self, fixture, mall, rid, materials, *, bound=1):
        fixture.tick += 1
        body = struct.pack('>ii', rid, len(materials)) + b''.join(
            struct.pack('>iii', 1, next(i.position for i in mall.store.state.items if i.template_id == m['template_id']), m['amount']) for m in materials)
        body += struct.pack('>ii', 0, bound)
        return struct.pack('>IIIIQI', 28 + len(body), 0x45CF, 0, fixture.tick, fixture.actor, 0x45CF) + body

    def test_all_six_sources_craft_with_actual_materials_use_remaining_direct_rewards_and_cold_full_state(self):
        from gm_core import execute
        from identity_craft_catalog import catalog
        from static.test_native_select_gifts import request as use_request
        fixture, session, mall = self.open_fixture()
        baseline = json.loads((OUT / 'phase57_craft_bundles_baseline_20261201.json').read_bytes())
        base = deepcopy(mall.store.state)
        base.wallets.update(silver=100000000, bound_silver=0, xiuwei=0, bound_points=0)
        craft = catalog()
        seen = set()
        for box in baseline['candidate_ids']:
            with self.subTest(box=box):
                mall.store._commit(deepcopy(base))
                mall._restore()
                execute(mall, dict(action='grant', template_id=box, count=1, bound=1), f'{570000 + box:032x}')
                fixture.mono[0] += 1
                fixture.use(session, mall, box)
                consumer = baseline['consumer_recipes'][str(box)]
                rid = consumer['recipe']['recipe_id']
                wanted = {m['template_id'] for m in consumer['materials']}
                for grant in baseline['expected_rules'][str(box)]['grants']:
                    if grant['template_id'] not in wanted:
                        before = totals(mall.store.state)
                        fixture.mono[0] += 1
                        rule = session.gifts.catalog['items'][str(grant['template_id'])]
                        if rule.get('mode') == 'native_select':
                            item = next(i for i in mall.store.state.items if i.template_id == grant['template_id'])
                            fixture.tick += 1
                            selected = use_request(tick=fixture.tick, slot=item.position, actor=fixture.actor,
                                indices=(rule['choices'][0]['index'],), amounts=(1,))
                            self.assertEqual(result(session.handle_request(0x3E80, selected)), 0, fixture.case.events[-2:])
                        else:
                            fixture.use(session, mall, grant['template_id'])
                        self.assertEqual(totals(mall.store.state)[grant['template_id']], before[grant['template_id']] - 1)
                for material in consumer['materials']:
                    short = material['amount'] - totals(mall.store.state)[material['template_id']]
                    if short > 0:
                        execute(mall, dict(action='grant', template_id=material['template_id'], count=short, bound=1), f'{rid * 1000000000 + material["template_id"]:032x}')
                state = deepcopy(mall.store.state)
                if consumer['recipe']['raw']['bNeedLearn'] == 'TRUE':
                    self.assertIn(rid, state.identity['craft']['skills'][str(consumer['recipe']['skill_type'])]['recipes'])
                mall.store._commit(state)
                mall._restore()
                raw = self.craft_request(fixture, mall, rid, consumer['materials'])
                before = deepcopy(mall.store.state)
                with patch.object(session.identity.rng, 'randrange', return_value=0) as draw:
                    replies = session.handle_request(0x45CF, raw)
                ack = next(p for p in replies if int.from_bytes(p[4:8], 'big') == 0x45D0)
                self.assertEqual(struct.unpack_from('>i', ack, 16)[0], 0, fixture.case.events[-2:])
                draw.assert_called_once_with(sum(p['weight'] for p in consumer['products']))
                product = consumer['products'][0]
                expected = totals(before)
                expected.subtract({m['template_id']: m['amount'] for m in consumer['materials']})
                expected[product['template_id']] += product['amount']
                self.assertEqual(totals(mall.store.state), +expected)
                self.assertTrue(all(i.flags == 1 for i in mall.store.state.items if i.template_id == product['template_id']))
                cost = int(consumer['recipe']['raw']['nMoneyCost'])
                self.assertEqual(mall.store.state.wallets['silver'], before.wallets['silver'] - cost)
                self.assertEqual(mall.store.state.identity['craft']['completed'][str(rid)], 1)
                saved = mall.store.path.read_bytes()
                with patch.object(session.identity.rng, 'randrange', side_effect=AssertionError('committed recipe redraw')):
                    session.handle_request(0x45CF, raw)
                self.assertEqual(mall.store.path.read_bytes(), saved)
                complete = deepcopy(mall.store.state)
                complete.items.sort(key=lambda i: i.position)
                session.close()
                session, mall = fixture.enter()
                self.assertEqual(mall.store.state, complete)
                seen.add(box)
        self.assertEqual(seen, set(baseline['candidate_ids']))
        session.close()

    def test_gift_materials_original_eighteen_products_and_bound_missing_save_failure_guards(self):
        from gm_core import execute
        from identity_craft_catalog import catalog
        fixture, session, mall = self.open_fixture()
        execute(mall, dict(action='grant', template_id=1002165, count=1, bound=1), '57' * 16)
        fixture.use(session, mall, 1002165)
        state = deepcopy(mall.store.state)
        state.wallets['silver'] = 100000000
        mall.store._commit(state)
        mall._restore()
        base = deepcopy(mall.store.state)
        craft = catalog()
        materials = craft.material_requirements(30001)
        products = craft.products(30001)
        self.assertEqual(len(products), 18)
        self.assertEqual(sum(p['weight'] for p in products), 6000)
        ticket = 0
        for product in products:
            with self.subTest(product=product['template_id']):
                mall.store._commit(deepcopy(base))
                mall._restore()
                raw = self.craft_request(fixture, mall, 30001, materials)
                with patch.object(session.identity.rng, 'randrange', return_value=ticket) as draw:
                    replies = session.handle_request(0x45CF, raw)
                self.assertEqual(struct.unpack_from('>i', next(p for p in replies if int.from_bytes(p[4:8], 'big') == 0x45D0), 16)[0], 0, fixture.case.events[-2:])
                draw.assert_called_once_with(6000)
                expected = totals(base)
                expected.subtract({m['template_id']: m['amount'] for m in materials})
                expected[product['template_id']] += product['amount']
                self.assertEqual(totals(mall.store.state), +expected)
                self.assertTrue(all(i.flags == 1 for i in mall.store.state.items if i.template_id == product['template_id']))
                self.assertEqual(mall.store.state.wallets['silver'], base.wallets['silver'] - int(craft.raw_recipe(30001)['nMoneyCost']))
                ticket += product['weight']
        for kind in ('bound', 'missing', 'save'):
            with self.subTest(failure=kind):
                state = deepcopy(base)
                if kind == 'missing':
                    state.items = [i for i in state.items if i.template_id != materials[0]['template_id']]
                mall.store._commit(state)
                mall._restore()
                if kind == 'missing':
                    # Keep the original referenced slot while removing its inventory instance.
                    slot = next(i.position for i in base.items if i.template_id == materials[0]['template_id'])
                    fixture.tick += 1
                    body = struct.pack('>ii', 30001, 2) + struct.pack('>iii', 1, slot, 5) + struct.pack('>iii', 1, next(i.position for i in state.items if i.template_id == materials[1]['template_id']), 5) + struct.pack('>ii', 0, 1)
                    raw = struct.pack('>IIIIQI', 28 + len(body), 0x45CF, 0, fixture.tick, fixture.actor, 0x45CF) + body
                else:
                    raw = self.craft_request(fixture, mall, 30001, materials, bound=0 if kind == 'bound' else 1)
                before = deepcopy(mall.store.state)
                saved = mall.store.path.read_bytes()
                with patch.object(session.identity.rng, 'randrange', return_value=0):
                    if kind == 'save':
                        with patch('native_purchase_store.os.replace', side_effect=OSError('phase57 isolated craft disk failure')):
                            with self.assertRaises(OSError):
                                session.handle_request(0x45CF, raw)
                    else:
                        replies = session.handle_request(0x45CF, raw)
                        self.assertLess(struct.unpack_from('>i', next(p for p in replies if int.from_bytes(p[4:8], 'big') == 0x45D0), 16)[0], 0)
                self.assertEqual(mall.store.state, before)
                self.assertEqual(mall.store.path.read_bytes(), saved)
                if kind == 'save':
                    with patch.object(session.identity.rng, 'randrange', return_value=0):
                        replies = session.handle_request(0x45CF, raw)
                    self.assertEqual(struct.unpack_from('>i', next(p for p in replies if int.from_bytes(p[4:8], 'big') == 0x45D0), 16)[0], 0)
        session.close()


if __name__ == '__main__':
    unittest.main()
