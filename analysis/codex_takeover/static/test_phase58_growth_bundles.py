"""92种原成长礼包；石母、精工、帮贡和既有子盒实际消费者。"""
from collections import Counter
from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from gift_catalog import load_catalog
from gift_simple_rules import apply_simple_rules, compile_simple
from money_protocol import build_money_sync
from native_mall_catalog import MallCatalog
from static import test_phase51_gender_gifts as gender_fixture
from static import test_phase56_fixed_bundles as fixed_fixture
from static.test_phase49_original_fixed_bindings import request, result
from static.test_phase57_craft_bundles import totals

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127'


class GrowthBundleTests(unittest.TestCase):
    test_all_92_failed_saves_roll_back_then_same_request_retries = fixed_fixture.FixedBundleTests.test_every_new_source_disk_failure_rolls_back_all_items_wallets_receipt_and_cooldown_then_retries
    test_all_original_level_batch_bag_slot_and_cooldown_boundaries = fixed_fixture.FixedBundleTests.test_new_source_level_batch_bag_slot_boundaries_and_exact_original_cooldown

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads((OUT / 'phase58_growth_bundles_baseline_20261201.json').read_bytes())
        cls.rules = load_catalog()
        cls.mall_catalog = MallCatalog()
        cls.rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def setUp(self):
        temp = TemporaryDirectory(prefix='phase58_growth_bundles_')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.wall = [1796011200.]
        self.mono = [100.]
        self.events = []

    def connect(self, *args, **kwargs):
        mall, gifts, role = gender_fixture.GenderGiftCompletionTests.connect(self, *args, **kwargs)
        gifts.clock = lambda: self.mono[0]
        mall.store.mono_clock = lambda: self.mono[0]
        return mall, gifts, role

    def test_all_92_original_rules_110_native_rows_and_3444_old_hashes(self):
        self.assertEqual(len(self.baseline['original_rows']), 110)
        self.assertEqual(len(self.baseline['candidate_ids']), 92)
        for key, expected in self.baseline['expected_rules'].items():
            actual = self.rules['items'][key]
            self.assertEqual({name: actual[name] for name in expected}, expected, key)
            self.assertEqual(actual['mode'], 'native_simple_rewards')
            self.assertNotIn(key, self.rules['unsupported'])
        for key, expected in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key], sort_keys=True, ensure_ascii=False).encode()).hexdigest(), expected, key)

    def test_every_flag_default_single_and_original_max_batch_items_all_money_metadata_and_cold_replay(self):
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
                        expected_items = Counter()
                        for grant in rule['grants']:
                            expected_items[grant['template_id']] += grant['count'] * count
                        self.assertEqual(totals(mall.store.state), expected_items)
                        self.assertTrue(all((i.flags, i.expire_time, i.expire_duration) == (1, 0, 0) for i in mall.store.state.items))
                        expected = dict(before.wallets)
                        for grant in rule['wallet_grants']:
                            currency = grant['currency']
                            expected[currency] = expected.get(currency, 0) + grant['count'] * count
                            struct.pack_into('>Q', wire, 20 + {'silver': 0, 'bound_silver': 1, 'shenbing_soul': 13}[currency] * 8, expected[currency])
                        self.assertEqual(mall.store.state.wallets, expected)
                        self.assertEqual([p for p in packets if int.from_bytes(p[4:8], 'big') == 0x6CD], [bytes(wire)] if rule['wallet_grants'] else [])
                        for field, value in vars(before).items():
                            if field not in {'items', 'wallets', 'receipts', 'gift_ready_at', 'next_guid'}:
                                self.assertEqual(getattr(mall.store.state, field), value, field)
                        saved = mall.store.path.read_bytes()
                        self.assertEqual(result(gifts.handle_request(0x3E80, raw)), 0)
                        self.assertEqual(mall.store.path.read_bytes(), saved)
                        cold, handler, _ = self.connect(int(key), flags=flags, label=label, count=count)
                        self.assertEqual(cold.store.state, mall.store.state)
                        self.assertEqual(result(handler.handle_request(0x3E80, raw)), 0)
                        self.assertEqual(cold.store.path.read_bytes(), saved)
                        cases += 1
        self.assertEqual(cases, sum(2 * (3 if r['batch_max'] > 1 else 2) for r in self.baseline['expected_rules'].values()))

    def test_aggregate_duplicate_currency_exact_capacity_and_one_over_are_atomic(self):
        cases = 0
        for key, rule in self.baseline['expected_rules'].items():
            amounts = Counter()
            for grant in rule['wallet_grants']:
                amounts[grant['currency']] += grant['count']
            for currency, amount in amounts.items():
                maximum = self.baseline['level150_currency_capacities'][currency]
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
                        cases += 1
        self.assertEqual(cases, 2 * sum(len({g['currency'] for g in r['wallet_grants']}) for r in self.baseline['expected_rules'].values()))

    def test_strict_scripts_all_110_source_reward_lifetimes_and_unknown_guards(self):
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


class GrowthBundleSessionTests(unittest.TestCase):
    def enter(self, fixture):
        session, mall = fixture.enter()
        session.cultivation.clock = lambda: fixture.wall[0]
        return session, mall

    def packet(self, fixture, mid, body):
        fixture.tick += 1
        return struct.pack('>IIIIQI', 28 + len(body), mid, 0, fixture.tick, fixture.actor, mid) + body

    def make_fixture(self, *, family=False):
        from gm_core import execute
        from native_longzhu import normalize
        from static.test_phase54_mixed_gender_gift import MixedGenderConsumers
        fixture = MixedGenderConsumers()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        session, mall = self.enter(fixture)
        if family:
            session.social.join_alliance(fixture.actor, 5)
            execute(mall, dict(action='grant', template_id=2002063, count=1, bound=1), '58' * 16)
            state = deepcopy(mall.store.state)
            state.wallets['bound_silver'] = 150000
            mall.store._commit(state)
            session.social.create_family(fixture.actor, dict(name='礼包用途验收', word='', logo=1, npc=0), request_key='58' * 32)
            mall._restore()
        execute(mall, dict(action='grant', template_id=131203, count=1, bound=1), '59' * 16)
        fixture.use(session, mall, 131203)
        base = deepcopy(mall.store.state)
        base.wallets.update(silver=1000000000, bound_silver=0, xiuwei=0, shenbing_soul=0)
        base.cultivation['longzhu'] = normalize(base.cultivation['longzhu'], fixture.role['career'])
        mall.store._commit(base)
        mall._restore()
        session.close()
        session, mall = self.enter(fixture)
        return fixture, session, mall, deepcopy(mall.store.state)

    def test_all_92_sources_use_all_18_reward_consumers_and_restore_complete_cold_state(self):
        from gm_core import execute
        import jingmai_gems as gems
        import native_equipment_growth as growth
        from native_social import _family_contribution
        from static.test_native_select_gifts import request as use_request
        baseline = json.loads((OUT / 'phase58_growth_bundles_baseline_20261201.json').read_bytes())
        fixture, session, mall, base = self.make_fixture(family=True)
        seen = set()
        for box in baseline['candidate_ids']:
            with self.subTest(box=box):
                mall.store._commit(deepcopy(base))
                mall._restore()
                execute(mall, dict(action='grant', template_id=box, count=1, bound=1), f'{580000 + box:032x}')
                fixture.mono[0] += 1
                fixture.use(session, mall, box)
                for grant in baseline['expected_rules'][str(box)]['grants']:
                    tid = grant['template_id']
                    before = deepcopy(mall.store.state)
                    item = next(i for i in before.items if i.template_id == tid)
                    fixture.mono[0] += 1
                    if str(tid) in baseline['original_growth_materials']:
                        row = baseline['original_growth_materials'][str(tid)]
                        slot = row['nPosArray'][0]
                        role = dict(fixture.role, inventory=[asdict(i) for i in before.items])
                        command = dict(action='jinggong', slot=slot, material_container=2, material_position=item.position, count=1)
                        expected = growth.quote(role, before.cultivation['longzhu'], command, fixture.wall[0])
                        raw = self.packet(fixture, 0x4330, struct.pack('>HBHH', slot, 2, item.position, 1))
                        replies = session.handle_request(0x4330, raw)
                        self.assertEqual(struct.unpack_from('>i', next(p for p in replies if int.from_bytes(p[4:8], 'big') == 0x4331), 12)[0], 0, fixture.case.events[-2:])
                        self.assertEqual(mall.store.state.cultivation['longzhu'], expected['progress'])
                        cost = expected['costs']['silver_total']
                        bound = before.wallets['bound_silver']
                        self.assertEqual(mall.store.state.wallets['bound_silver'], max(0, bound - cost))
                        self.assertEqual(mall.store.state.wallets['silver'], before.wallets['silver'] - max(0, cost - bound))
                    elif tid in (140102, 140103):
                        target = before.cultivation['jingmai']['gems'][0]
                        command = dict(action='gem_upgrade', position=target['position'], gems=[], items=[dict(slot=item.position, count=1)])
                        expected = gems.upgrade_quote(dict(fixture.role, inventory=[asdict(i) for i in before.items]), before.cultivation['jingmai'], command, fixture.wall[0])
                        raw = self.packet(fixture, 0x45A7, struct.pack('>5H', target['position'], 0, 1, item.position, 1))
                        replies = session.handle_request(0x45A7, raw)
                        self.assertEqual(struct.unpack_from('>i', next(p for p in replies if int.from_bytes(p[4:8], 'big') == 0x45A8), 12)[0], 0, fixture.case.events[-2:])
                        self.assertEqual(mall.store.state.cultivation['jingmai'], expected['progress'])
                        self.assertEqual(mall.store.state.cultivation['jingmai']['gems'][0]['exp'], target['exp'] + baseline['original_gems'][str(tid)]['expected']['exp'])
                    else:
                        raw = use_request(tick=fixture.tick + 1, slot=item.position, actor=fixture.actor, indices=(), amounts=())
                        fixture.tick += 1
                        self.assertEqual(result(session.handle_request(0x3E80, raw)), 0, fixture.case.events[-2:])
                        if tid == 3000008:
                            family = session.social.family_for(fixture.actor)
                            key = f'{family["id"]:016x}'
                            self.assertEqual(_family_contribution(mall.store.state.social, key), _family_contribution(before.social, key) + 50)
                    self.assertEqual(totals(mall.store.state)[tid], totals(before)[tid] - 1)
                    seen.add(tid)
                complete = deepcopy(mall.store.state)
                complete.items.sort(key=lambda i: i.position)
                complete.gift_ready_at = {tid: deadline for tid, deadline in complete.gift_ready_at.items()
                                          if deadline > fixture.mono[0]}
                session.close()
                session, mall = self.enter(fixture)
                self.assertEqual(mall.store.state, complete)
        self.assertEqual(seen, set(baseline['direct_reward_ids']))
        session.close()

    def test_both_gift_mothers_convert_to_bound_gem_bag_then_feed_and_cold_replay_state(self):
        from gm_core import execute
        import jingmai_gems as gems
        fixture, session, mall, base = self.make_fixture()
        for box, mother in ((1001034, 140102), (1001296, 140103)):
            for flags in (0, 1):
                with self.subTest(box=box, flags=flags):
                    mall.store._commit(deepcopy(base))
                    mall._restore()
                    execute(mall, dict(action='grant', template_id=box, count=1, bound=flags), f'{box * 10 + flags:032x}')
                    fixture.mono[0] += 1
                    fixture.use(session, mall, box)
                    old = deepcopy(mall.store.state)
                    fixture.mono[0] += 1
                    fixture.use(session, mall, mother)
                    target = old.cultivation['jingmai']['gems'][0]
                    donor, = [g for g in mall.store.state.cultivation['jingmai']['gems'] if g['position'] != target['position']]
                    self.assertTrue(donor['bound'])
                    self.assertEqual(totals(mall.store.state)[mother], totals(old)[mother] - 1)
                    before = deepcopy(mall.store.state)
                    command = dict(action='gem_upgrade', position=target['position'], gems=[donor['position']], items=[])
                    expected = gems.upgrade_quote(fixture.role, before.cultivation['jingmai'], command, fixture.wall[0])
                    raw = self.packet(fixture, 0x45A7, struct.pack('>4H', target['position'], 1, donor['position'], 0))
                    packets = session.handle_request(0x45A7, raw)
                    self.assertEqual(struct.unpack_from('>i', next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x45A8), 12)[0], 0)
                    self.assertEqual(mall.store.state.cultivation['jingmai'], expected['progress'])
                    saved = mall.store.path.read_bytes()
                    session.handle_request(0x45A7, raw)
                    self.assertEqual(mall.store.path.read_bytes(), saved)
                    complete = deepcopy(mall.store.state)
                    complete.items.sort(key=lambda i: i.position)
                    complete.gift_ready_at = {tid: deadline for tid, deadline in complete.gift_ready_at.items()
                                              if deadline > fixture.mono[0]}
                    session.close()
                    session, mall = self.enter(fixture)
                    self.assertEqual(mall.store.state, complete)
        session.close()


if __name__ == '__main__':
    unittest.main()
