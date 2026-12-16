"""八种成长奖励礼包：原奖励、指定材料栈、精工/琢磨与冷登录。"""
from collections import Counter
from copy import deepcopy
from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

from gift_catalog import load_catalog
from gift_simple_rules import apply_simple_rules, compile_simple
from native_items import NormalItem, build_used
from native_mall_catalog import MallCatalog
from static import test_phase58_growth_bundles as shared
from static import test_phase63_affix_bundles as sessions
from static import test_phase66_lianwu_bundles as rules
from static.test_phase49_original_fixed_bindings import request, result

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127'
BASELINE = OUT / 'phase85_growth_reward_bundles_baseline_20261201.json'
MATERIALS = {10701019, 10701025, 10701026}


class GrowthRewardRules(unittest.TestCase):
    setUp = rules.LianwuBundleTests.setUp
    connect = rules.LianwuBundleTests.connect
    test_failed_source_saves_rollback_and_same_request_retries = rules.LianwuBundleTests.test_both_failed_saves_roll_back_then_retry
    test_original_level_batch_slots_and_exact_cooldowns = rules.LianwuBundleTests.test_original_level_batch_slots_and_exact_cooldowns

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules, cls.mall_catalog = load_catalog(), MallCatalog()
        cls.rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def test_eight_original_rules_and_every_existing_rule_preserved(self):
        for key, expected in self.baseline['expected_rules'].items():
            self.assertEqual(self.rules['items'][key], expected)
            self.assertNotIn(key, self.rules['unsupported'])
        self.assertEqual(set(self.rules['items']) - set(self.baseline['existing_rule_sha256']), set(self.baseline['expected_rules']))
        self.assertEqual(set(self.rules['unsupported']), set(self.baseline['prior_unsupported_ids']) - set(self.baseline['expected_rules']))
        for key, value in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key], sort_keys=True, ensure_ascii=False).encode()).hexdigest(), value, key)

    def test_both_source_flags_default_and_single_exact_rewards_money_wire_and_cold(self):
        from money_protocol import build_money_sync
        slots = {'bound_silver': 1, 'shenbing_soul': 13}
        for key, rule in self.baseline['expected_rules'].items():
            for flags in (0, 1):
                for batch in (0, 1):
                    with self.subTest(box=key, flags=flags, batch=batch):
                        label = f'{key}-{flags}-{batch}'
                        mall, gifts, _ = self.connect(int(key), flags=flags, label=label)
                        mall.money_template = build_money_sync(mall.actor, range(1000, 1038))
                        before = deepcopy(mall.store.state)
                        wire = bytearray(mall.money())
                        raw = request(batch=batch)
                        replies = gifts.handle_request(0x3E80, raw)
                        self.assertEqual(result(replies), 0, self.events[-1:])
                        self.assertEqual(Counter({i.template_id: sum(j.count for j in mall.store.state.items if i.template_id == j.template_id) for i in mall.store.state.items}), Counter({g['template_id']: g['count'] for g in rule['grants']}))
                        self.assertTrue(all((i.flags, i.expire_time, i.expire_duration) == (1, 0, 0) for i in mall.store.state.items))
                        expected = dict(before.wallets)
                        for grant in rule['wallet_grants']:
                            currency = grant['currency']
                            expected[currency] = expected.get(currency, 0) + grant['count']
                            struct.pack_into('>Q', wire, 20 + slots[currency] * 8, expected[currency])
                        self.assertEqual(mall.store.state.wallets, expected)
                        self.assertIn(bytes(wire), replies)
                        self.assertIn(build_used(int(key), 1, 1), replies)
                        saved = mall.store.path.read_bytes()
                        self.assertEqual(result(gifts.handle_request(0x3E80, raw)), 0)
                        self.assertEqual(mall.store.path.read_bytes(), saved)
                        cold, _, _ = self.connect(int(key), flags=flags, label=label)
                        self.assertEqual(cold.store.state, mall.store.state)

    def test_aggregate_duplicate_wallet_rewards_exact_caps_and_one_over(self):
        for key, rule in self.baseline['expected_rules'].items():
            amounts = Counter()
            for grant in rule['wallet_grants']:
                amounts[grant['currency']] += grant['count']
            for capacity in rule['wallet_capacity_checks']:
                currency, maximum = capacity['currency'], capacity['maximum']
                for extra in (0, 1):
                    with self.subTest(box=key, currency=currency, extra=extra):
                        mall, gifts, _ = self.connect(int(key), label=f'cap-{key}-{currency}-{extra}')
                        state = deepcopy(mall.store.state)
                        state.wallets[currency] = maximum - amounts[currency] + extra
                        mall.store._commit(state); mall._restore()
                        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                        code = result(gifts.handle_request(0x3E80, request()))
                        if extra:
                            self.assertLess(code, 0)
                            self.assertEqual(mall.store.state, before)
                            self.assertEqual(mall.store.path.read_bytes(), saved)
                        else:
                            self.assertEqual(code, 0)
                            self.assertEqual(mall.store.state.wallets[currency], maximum)

    def test_strict_script_and_source_material_lifetime_guards(self):
        bindings = {int(k): v['binding'] for k, v in self.policies.items()}
        for box in self.baseline['candidate_ids']:
            row = self.rows[str(box)]
            for change in (dict(other_effect=row['other_effect'] + 'UnknownCall()'), dict(condition='return IsVIP()')):
                with self.assertRaises(ValueError):
                    compile_simple(dict(row, **change), self.mall_catalog.items, bindings, money_limits=self.limits)
        path = ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json'
        read = Path.read_bytes
        for tid in [*self.baseline['candidate_ids'], *sorted(MATERIALS)]:
            changed = deepcopy(self.policies)
            changed[str(tid)]['expire_type'] = 1
            raw = json.dumps(changed).encode()
            document = deepcopy(self.rules)
            for key in self.baseline['expected_rules']:
                del document['items'][key]
            with patch.object(Path, 'read_bytes', lambda p: raw if p == path else read(p)):
                apply_simple_rules(document)
            for key, rule in self.baseline['expected_rules'].items():
                affected = tid == int(key) or tid in {g['template_id'] for g in rule['grants']}
                self.assertEqual(key in document['items'], not affected, (tid, key))


class GrowthRewardSessions(unittest.TestCase):
    enter = shared.GrowthBundleSessionTests.enter
    make_fixture = shared.GrowthBundleSessionTests.make_fixture
    packet = shared.GrowthBundleSessionTests.packet
    cold = sessions.AffixBundleSessions.cold

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())

    def material(self, fixture, session, mall, item, action, count, *, failure=False):
        import native_equipment_growth as growth
        from achievement_events import record, record_changes
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        command = dict(action=action, slot=0, material_container=2, material_position=item.position, count=count)
        plan = growth.quote(dict(fixture.role, inventory=[asdict(i) for i in before.items]), before.cultivation['longzhu'], command, fixture.wall[0])
        self.assertEqual(plan['growth_result']['used'], count)
        mid = 0x4330 if action == 'jinggong' else 0x4336
        raw = self.packet(fixture, mid, struct.pack('>HBHH', 0, 2, item.position, count))
        expected = deepcopy(before)
        expected.cultivation['longzhu'] = plan['progress']
        expected.items.remove(item)
        if item.count > count:
            expected.items.append(replace(item, count=item.count-count))
        cost = plan['costs']['silver_total']
        bound = min(cost, before.wallets['bound_silver'])
        expected.wallets['bound_silver'] -= bound
        expected.wallets['silver'] -= cost-bound
        if action == 'jinggong':
            record(expected, 155)
        record_changes(before, expected, mall.store)
        profile, expected.powers = session.prepare_identity_profile(expected)
        token = 'cv_' + sha256(session.cultivation.nonce.encode() + bytes([0]) + b'longzhu' + bytes([0]) + raw).hexdigest()
        expected.cultivation_history[token] = dict(system='longzhu', command=command, response=[plan['response'].hex()])
        if failure:
            with patch('native_purchase_store.os.replace', side_effect=OSError('phase85 growth save')) as failed:
                replies = session.handle_request(mid, raw)
            self.assertTrue(failed.called)
            self.assertNotIn(plan['response'], replies)
            self.assertEqual(mall.store.state, before)
            self.assertEqual(mall.store.path.read_bytes(), saved)
        self.assertIn(plan['response'], session.handle_request(mid, raw), fixture.case.events[-2:])
        self.assertEqual(mall.store.state, expected)
        self.assertEqual(session.profile, profile)
        saved = mall.store.path.read_bytes()
        self.assertIn(plan['response'], session.handle_request(mid, raw))
        self.assertEqual(mall.store.state, expected)
        self.assertEqual(mall.store.path.read_bytes(), saved)

    def open_source(self, fixture, session, mall, base, box, flags):
        from gm_core import execute
        mall.store._commit(deepcopy(base)); mall._restore()
        execute(mall, dict(action='grant', template_id=box, count=1, bound=flags), f'{box*10+flags:032x}')
        fixture.mono[0] += 1
        fixture.use(session, mall, box)
        material = next(g['template_id'] for g in self.baseline['expected_rules'][str(box)]['grants'] if g['template_id'] in MATERIALS)
        item, = [i for i in mall.store.state.items if i.template_id == material]
        self.assertEqual(item.flags, 1)
        return item

    def test_sixteen_actual_gifts_both_growth_actions_full_state_replay_and_cold(self):
        fixture, session, mall, base = self.make_fixture()
        for box in self.baseline['candidate_ids']:
            for flags in (0, 1):
                with self.subTest(box=box, flags=flags):
                    original = self.open_source(fixture, session, mall, base, box, flags)
                    session, mall = self.cold(fixture, session, mall)
                    for action in ('jinggong', 'zhuomo'):
                        item = next(i for i in mall.store.state.items if i.guid == original.guid)
                        self.material(fixture, session, mall, item, action, 2)
                    remaining = next(i for i in mall.store.state.items if i.guid == original.guid)
                    self.assertEqual(remaining.count, original.count-4)
                    session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_all_source_material_growth_save_failure_and_same_byte_retry(self):
        fixture, session, mall, base = self.make_fixture()
        for box in self.baseline['candidate_ids']:
            with self.subTest(box=box):
                original = self.open_source(fixture, session, mall, base, box, 1)
                for action in ('jinggong', 'zhuomo'):
                    item = next(i for i in mall.store.state.items if i.guid == original.guid)
                    self.material(fixture, session, mall, item, action, 1, failure=True)
                session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_three_real_materials_nonfirst_guid_full_bag_invalid_requests_and_silver_split(self):
        fixture, session, mall, base = self.make_fixture()
        for box in (2490193, 3000177, 1001542):
            with self.subTest(box=box):
                item = self.open_source(fixture, session, mall, base, box, 1)
                state = deepcopy(mall.store.state)
                state.items.remove(item)
                used = {i.position for i in state.items}
                slot = next(p for p in range(32) if p not in used and p != item.position)
                guid = mall.store.allocate_guid(state, {i.guid for i in state.items} | {item.guid})
                first, second = replace(item, count=1), replace(item, guid=guid, count=item.count-1, position=slot)
                state.items.extend((first, second))
                for position in range(32):
                    if position not in {i.position for i in state.items}:
                        guid = mall.store.allocate_guid(state, {i.guid for i in state.items})
                        state.items.append(NormalItem(2002018, guid, 9999, position))
                state.wallets['bound_silver'] = 1
                mall.store._commit(state); mall._restore()
                session, mall = self.cold(fixture, session, mall)
                before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                for container, count in ((9, 1), (2, second.count+1)):
                    raw = self.packet(fixture, 0x4330, struct.pack('>HBHH', 0, container, second.position, count))
                    replies = session.handle_request(0x4330, raw)
                    ack = next(p for p in replies if int.from_bytes(p[4:8], 'big') == 0x4331)
                    self.assertLess(struct.unpack_from('>i', ack, 12)[0], 0)
                    self.assertEqual(mall.store.state, before)
                    self.assertEqual(mall.store.path.read_bytes(), saved)
                self.material(fixture, session, mall, second, 'jinggong', 2)
                self.assertIn(first, mall.store.state.items)
                self.assertEqual(mall.store.state.wallets['bound_silver'], 0)
                self.assertLess(mall.store.state.wallets['silver'], before.wallets['silver'])
                session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_tingxia_actual_reward_learning_replay_then_new_open_rejects_after_cold(self):
        from gm_core import execute
        from literal_skill_books import unlocked
        from static.test_native_select_gifts import request as use
        fixture, session, mall, base = self.make_fixture()
        execute(mall, dict(action='grant', template_id=2020124, count=2, bound=1), '85'*16)
        fixture.mono[0] += 1
        opened = fixture.use(session, mall, 2020124)
        fixture.use(session, mall, 2020125)
        self.assertIn(20201443, unlocked(mall.store.state.skill_books))
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        self.assertEqual(result(session.handle_request(0x3E80, opened)), 0)
        self.assertEqual(mall.store.state, before)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        for cold in (False, True):
            if cold:
                session, mall = self.cold(fixture, session, mall)
            item = next(i for i in mall.store.state.items if i.template_id == 2020124)
            fixture.tick += 1
            fixture.mono[0] += 1
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            raw = use(tick=fixture.tick, slot=item.position, actor=fixture.actor, indices=(), amounts=())
            self.assertLess(result(session.handle_request(0x3E80, raw)), 0)
            self.assertEqual(mall.store.state, before)
            self.assertEqual(mall.store.path.read_bytes(), saved)
        session.close()
