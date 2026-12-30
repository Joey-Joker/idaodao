from collections import Counter
from copy import copy, deepcopy
from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

from gift_catalog import load_catalog
from achievement_state import ensure
from gm_core import execute
from money_protocol import build_money_sync
from native_gifts import Gifts
from native_items import build_used
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer
import native_xinfa
import xinfa_catalog as catalog
import xinfa_protocol as protocol
from xinfa_skills import equipped_skills
from xinfa_tengxin import POLICY, POLICY_NOTICE, TOWN_POLICY, TOWN_NOTICE
from xinfa_tengxin_intro import quest_states
from static import test_phase87_essence_bundles as fixed
from static import test_phase95_family_title_bundles as family
from static.test_phase47_town_tengxin import full_book, attr_group
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
from static.mall.emulate_empty_actor import CPU

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase108_xinfa_bundles_baseline_20261202.json'
FREE, TOGETHER = 20271062, 20271063


class XinfaBundleRules(unittest.TestCase):
    setUp = fixed.EssenceBundleRules.setUp
    connect = fixed.EssenceBundleRules.connect
    test_source_save_failure_and_same_bytes_retry = fixed.EssenceBundleRules.test_every_source_save_failure_and_same_request_retry
    test_original_bound_silver_exact_cap_and_one_over = fixed.EssenceBundleRules.test_every_wallet_exact_cap_and_one_over
    test_strict_scripts_and_all_five_source_reward_lifetimes = fixed.EssenceBundleRules.test_strict_scripts_and_every_source_reward_lifetime

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())
        cls.rules, cls.mall_catalog = load_catalog(), MallCatalog()
        cls.rows = json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def test_two_original_rules_all3824_previous_rules_and_seven_item_records(self):
        self.assertEqual((len(self.rules['items']), len(self.rules['unsupported'])), (3826, 2627))
        expected = self.baseline['expected_rules']
        self.assertEqual(set(self.rules['items'])-set(self.baseline['existing_rule_sha256']), set(expected))
        self.assertEqual(set(self.rules['unsupported']), set(self.baseline['prior_unsupported_ids'])-set(expected))
        for key, value in expected.items():
            self.assertEqual(self.rules['items'][key], value)
        for key, value in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key], sort_keys=True, ensure_ascii=False).encode()).hexdigest(), value, key)
        self.assertEqual(len(self.baseline['original_rows']), 7)
        self.assertTrue(all(len(v['row']) == 233 for v in self.baseline['original_rows'].values()))
        for tid, fragment in ((151102, 151103), (151202, 151203)):
            row = self.baseline['scroll_rows'][str(tid)]
            self.assertEqual((int(row['m_nFragmentItemID']), int(row['m_nFragmentExchangeNum'])), (fragment, 100))

    def test_both_parent_flags_default_single_exact_items_two_wallets_full38_wire_hot_cold(self):
        for key, rule in self.baseline['expected_rules'].items():
            for flags in (0, 1):
                for batch in (0, 1):
                    with self.subTest(box=key, flags=flags, batch=batch):
                        mall, gifts, _ = self.connect(int(key), flags=flags, label=f'{key}-{flags}-{batch}')
                        mall.money_template = build_money_sync(mall.actor, range(1000, 1038), negative=range(38),
                            weekly=[(i, i+1, i+2, i+3, i+4, i+5) for i in range(38)])
                        before = deepcopy(mall.store.state)
                        wire = bytearray(mall.money())
                        raw = request(batch=batch, slot=7, actor=mall.actor, indices=(), amounts=())
                        replies = gifts.handle_request(0x3E80, raw)
                        self.assertEqual(result(replies), 0, self.events[-2:])
                        self.assertEqual(fixed.totals(mall.store.state.items), Counter({g['template_id']:g['count'] for g in rule['grants']}))
                        self.assertTrue(all((i.flags, i.expire_time, i.expire_duration) == (1, 0, 0) for i in mall.store.state.items))
                        wallets = dict(before.wallets)
                        for grant in rule['wallet_grants']:
                            currency = grant['currency']
                            wallets[currency] = wallets.get(currency, 0)+grant['count']
                            struct.pack_into('>Q', wire, 20+8*{'silver':0, 'bound_silver':1}[currency], wallets[currency])
                        self.assertEqual(mall.store.state.wallets, wallets)
                        self.assertIn(bytes(wire), replies)
                        self.assertIn(build_used(int(key), 1, 1), replies)
                        expected_progress = deepcopy(before)
                        if int(key) == TOGETHER:
                            counters = ensure(expected_progress)['counters']
                            counters['3'] = counters.get('3', 0)+8000000
                        self.assertEqual(mall.store.state.achievements, expected_progress.achievements)
                        for field, value in vars(before).items():
                            if field not in {'items', 'wallets', 'receipts', 'gift_ready_at', 'next_guid', 'achievements'}:
                                self.assertEqual(getattr(mall.store.state, field), value, field)
                        after, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                        self.assertEqual(result(gifts.handle_request(0x3E80, raw)), 0)
                        self.assertEqual(mall.store.state, after)
                        self.assertEqual(mall.store.path.read_bytes(), saved)
                        cold, handler, _ = self.connect(int(key), flags=flags, label=f'{key}-{flags}-{batch}')
                        after.items.sort(key=lambda i:i.position)
                        self.assertEqual(cold.store.state, after)
                        self.assertEqual(result(handler.handle_request(0x3E80, raw)), 0)
                        self.assertEqual(cold.store.path.read_bytes(), saved)

    def test_level_one_batch_bag_thresholds_and_original200ms(self):
        for box in self.baseline['candidate_ids']:
            rule = self.rules['items'][str(box)]
            for label, level, batch in (('level', 0, 1), ('batch', 150, 2)):
                mall, gifts, _ = self.connect(box, label=f'{box}-{label}', level=level)
                mall.persist()
                before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                self.assertLess(result(gifts.handle_request(0x3E80, request(batch=batch, slot=7, actor=mall.actor, indices=(), amounts=()))), 0)
                self.assertEqual(mall.store.state, before)
                self.assertEqual(mall.store.path.read_bytes(), saved)
            slots = len(rule['grants'])
            for free in (slots-1, slots):
                mall, gifts, _ = self.connect(box, level=1, label=f'{box}-bag-{free}', free=[i for i in range(32) if i != 7][:free])
                draft = deepcopy(mall.store.state)
                draft.items = [replace(i, count=2) if i.template_id == box else i for i in draft.items]
                mall.store._commit(draft)
                mall._restore()
                before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                raw = request(slot=7, actor=mall.actor, indices=(), amounts=())
                code = result(gifts.handle_request(0x3E80, raw))
                if free == slots:
                    self.assertEqual(code, 0, self.events[-2:])
                    self.assertEqual(fixed.totals(mall.store.state.items)[box], 1)
                else:
                    self.assertLess(code, 0)
                    self.assertEqual(mall.store.state, before)
                    self.assertEqual(mall.store.path.read_bytes(), saved)
            self.mono[0] = 100.
            mall, gifts, _ = self.connect(box, level=1, label=f'{box}-cooldown')
            draft = deepcopy(mall.store.state)
            draft.items = [replace(i, count=2) if i.template_id == box else i for i in draft.items]
            mall.store._commit(draft)
            mall._restore()
            self.assertEqual(result(gifts.handle_request(0x3E80, request(slot=7, actor=mall.actor, indices=(), amounts=()))), 0)
            raw = request(tick=2, slot=7, actor=mall.actor, indices=(), amounts=())
            self.mono[0] = 100.199
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            self.assertLess(result(gifts.handle_request(0x3E80, raw)), 0)
            self.assertEqual(mall.store.state, before)
            self.assertEqual(mall.store.path.read_bytes(), saved)
            self.mono[0] = 100.2
            self.assertEqual(result(gifts.handle_request(0x3E80, raw)), 0)


class XinfaBundleSessions(unittest.TestCase):
    enter = family.FamilyTitleSessions.enter
    make_fixture = family.FamilyTitleSessions.make_fixture
    cold = family.FamilyTitleSessions.cold
    packet = family.FamilyTitleSessions.packet
    unchanged = family.FamilyTitleSessions.unchanged

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(BASELINE.read_bytes())

    def prepare(self):
        fixture, session, mall, _ = self.make_fixture(family=False)
        draft = deepcopy(mall.store.state)
        # 满穴位旧心法和已完成61951是消费前置，不是礼包奖励。
        draft.cultivation['xinfa'].update(bag={'2':full_book(501), '3':full_book(516)},
            tengxin_intro=dict(since=int(fixture.wall[0])-100, bits=1, committed=True))
        mall.store._commit(draft)
        mall._restore()
        self.assertFalse(set(fixed.totals(draft.items)) & {151103, 151203, 151301, 151102, 151202})
        return fixture, session, mall

    def open(self, fixture, session, mall, box, flags, count):
        before = deepcopy(mall.store.state)
        execute(mall, dict(action='grant', template_id=box, count=count, bound=flags), f'{box*100+flags*10+count:032x}')
        requests = []
        for _ in range(count):
            fixture.mono[0] += 1
            requests.append(fixture.use(session, mall, box))
        rule = self.baseline['expected_rules'][str(box)]
        self.assertEqual(fixed.totals(mall.store.state.items), fixed.totals(before.items)+Counter({g['template_id']:count*g['count'] for g in rule['grants']}))
        wallets = dict(before.wallets)
        for grant in rule['wallet_grants']:
            wallets[grant['currency']] += count*grant['count']
        self.assertEqual(mall.store.state.wallets, wallets)
        self.assertTrue(all((i.flags, i.expire_time, i.expire_duration) == (1, 0, 0)
            for i in mall.store.state.items if i.template_id in self.baseline['direct_reward_ids']))
        return session.gifts.nonce, requests

    def reject(self, fixture, session, mall, mid, body):
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        raw = self.packet(fixture, mid, body)
        replies = session.handle_request(mid, raw)
        reply, = [p for p in replies if int.from_bytes(p[4:8], 'big') == mid+1]
        self.assertLess(struct.unpack_from('>i', reply, 12)[0], 0)
        self.unchanged(mall, before, saved)
        return raw

    def send(self, fixture, session, mall, mid, body, *, failure=True):
        raw = self.packet(fixture, mid, body)
        command = session.cultivation.adapters['xinfa'].decode_request(raw, fixture.actor)
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        role = dict(session.cultivation.role, quest_states=quest_states(before.cultivation['xinfa']),
            lingshi_seed=sha256(session.cultivation.nonce.encode()+raw).digest())
        plan = native_xinfa.quote(role, deepcopy(before.cultivation['xinfa']), command, fixture.wall[0])
        expected = deepcopy(before)
        expected.cultivation['xinfa'] = plan['progress']
        for row in plan.get('materials', []):
            remaining = row['count']
            for item in sorted([i for i in expected.items if i.template_id == row['template_id']], key=lambda i:(not bool(i.flags&1), i.position)):
                take = min(remaining, item.count)
                expected.items.remove(item)
                if item.count > take:
                    expected.items.append(replace(item, count=item.count-take))
                remaining -= take
                if not remaining:
                    break
            self.assertEqual(remaining, 0)
        for row in plan.get('grants', []):
            mall.store._deliver(expected, Offer('cultivation.'+str(row['template_id']), row['template_id'], 1, 'points', 0, row['flags']), row['count'])
        for currency, amount in plan.get('costs', {}).items():
            self.assertEqual(currency, 'silver')
            expected.wallets[currency] -= amount
            counters = ensure(expected)['counters']
            counters['256'] = counters.get('256', 0)+amount
        _, expected.powers = session.prepare_identity_profile(expected)
        response = plan['response']
        responses = [response] if isinstance(response, bytes) else response
        token = 'cv_'+sha256(session.cultivation.nonce.encode()+b'\0xinfa\0'+raw).hexdigest()
        expected.cultivation_history[token] = dict(system='xinfa', command=command, response=[p.hex() for p in responses])
        if failure:
            with patch('native_inventory_store.atomic_replace', side_effect=OSError('phase108 temporary save')) as failed:
                replies = session.handle_request(mid, raw)
            self.assertTrue(failed.called)
            reply, = [p for p in replies if int.from_bytes(p[4:8], 'big') == mid+1]
            self.assertLess(struct.unpack_from('>i', reply, 12)[0], 0)
            self.unchanged(mall, before, saved)
        replies = session.handle_request(mid, raw)
        for response in responses:
            self.assertIn(response, replies)
        self.assertEqual(mall.store.state, expected)
        if mid == 0x457e:
            self.assertEqual(CPU(body).run(0x38f3320), (0, len(body)))
            self.assertEqual(CPU(responses[0][12:]).run(0x38ff400), (0, len(responses[0])-12))
        if mid == 0x456c:
            notice = TOWN_NOTICE if command['item_id'] == 151202 else POLICY_NOTICE
            self.assertTrue(any(notice.encode() in p for p in replies))
        after, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        session.handle_request(mid, raw)
        self.unchanged(mall, after, saved)
        return session.cultivation.nonce, mid, raw

    def recover(self, session, mall, sources, history):
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        for nonce, requests in sources:
            original = Gifts(mall, session.gifts.role, nonce, session.gifts.emit, catalog=session.gifts.catalog)
            for raw in requests:
                self.assertIsNone(session.gifts.replay_request(raw))
                self.assertEqual(result(original.handle_request(0x3E80, raw)), 0)
                self.unchanged(mall, before, saved)
        with patch('xinfa_tengxin.Draw.word', side_effect=AssertionError('旧回执不得重新抽取')):
            for nonce, mid, raw in history:
                original = copy(session.cultivation)
                original.nonce = nonce
                replies = original.handle_request(mid, raw)
                self.assertTrue(any(int.from_bytes(p[4:8], 'big') == mid+1 for p in replies))
                self.unchanged(mall, before, saved)

    def test_actual_free_gifts_both_flags90_reject100_combine_roll_equip_io_and_cold(self):
        for flags in (0, 1):
            with self.subTest(flags=flags):
                fixture, session, mall = self.prepare()
                sources = [self.open(fixture, session, mall, FREE, flags, 9)]
                self.reject(fixture, session, mall, 0x457e, struct.pack('>ii', 151102, 1))
                sources.append(self.open(fixture, session, mall, FREE, flags, 1))
                session, mall = self.cold(fixture, session, mall)
                history = [self.send(fixture, session, mall, 0x457e, struct.pack('>ii', 151102, 1))]
                self.assertEqual((fixed.totals(mall.store.state.items)[151103], fixed.totals(mall.store.state.items)[151102]), (0, 1))
                history.append(self.send(fixture, session, mall, 0x456c, struct.pack('>Hii', 2, 151102, 1)))
                row = mall.store.state.cultivation['xinfa']['new_bag']['0']
                self.assertEqual((row['source_id'], row['local_roll_policy']), (501, POLICY))
                history.append(self.send(fixture, session, mall, 0x45af, struct.pack('>HBB', 0, 0, 1)))
                self.assertEqual(fixed.totals(mall.store.state.items)[151102], 0)
                self.assertEqual(mall.store.state.cultivation['xinfa']['milestones']['1']['total_count'], 1)
                self.assertEqual(mall.store.state.wallets['bound_silver'], 10000000)
                session, mall = self.cold(fixture, session, mall)
                self.assertTrue(set(equipped_skills(mall.store.state.cultivation['xinfa'])) <= set(session.profile['skills']))
                self.recover(session, mall, sources, history)
                session.close()

    def test_actual_combined_gifts_both_flags_fragments_two_types_choices_research_and_cold(self):
        for flags in (0, 1):
            with self.subTest(flags=flags):
                fixture, session, mall = self.prepare()
                sources = [self.open(fixture, session, mall, TOGETHER, flags, 6)]
                self.reject(fixture, session, mall, 0x457e, struct.pack('>ii', 151202, 1))
                sources.append(self.open(fixture, session, mall, TOGETHER, flags, 1))
                session, mall = self.cold(fixture, session, mall)
                history = [self.send(fixture, session, mall, 0x457e, struct.pack('>ii', 151102, 2)),
                    self.send(fixture, session, mall, 0x457e, struct.pack('>ii', 151202, 1))]
                self.assertEqual({t:fixed.totals(mall.store.state.items)[t] for t in (151103, 151203, 151102, 151202, 151301)},
                    {151103:10, 151203:5, 151102:2, 151202:1, 151301:105})
                history.append(self.send(fixture, session, mall, 0x456c, struct.pack('>Hii', 2, 151102, 2)))
                history.append(self.send(fixture, session, mall, 0x456c, struct.pack('>Hii', 3, 151202, 1)))
                row = mall.store.state.cultivation['xinfa']['new_bag']['2']
                self.assertEqual((row['cw_ids'], row['nx_attrs'], row['locked'], row['local_roll_policy']), ([0], [0], 1, TOWN_POLICY))
                self.assertEqual(len(set(row['nx_candidates'][0])), 5)
                history.append(self.send(fixture, session, mall, 0x457a, struct.pack('>HBH', 2, 0, 3)))
                group = attr_group(row, row['nx_candidates'][0][0])
                history.append(self.send(fixture, session, mall, 0x4576, struct.pack('>iBi', 2, 1, group)))
                history.append(self.send(fixture, session, mall, 0x45af, struct.pack('>HBB', 0, 0, 1)))
                row = mall.store.state.cultivation['xinfa']['new_bag']['0']
                _, costs, materials, _ = catalog.yanxi_quote(row, 0)
                self.assertEqual((costs, materials), (dict(silver=180000), [dict(template_id=151301, count=12)]))
                history.append(self.send(fixture, session, mall, 0x4572, struct.pack('>iB', 0, 0)))
                self.reject(fixture, session, mall, 0x4572, struct.pack('>iB', 0, 0))
                self.assertEqual(fixed.totals(mall.store.state.items)[151301], 93)
                self.assertFalse(set(fixed.totals(mall.store.state.items)) & {151102, 151202})
                self.assertEqual((mall.store.state.wallets['silver'], mall.store.state.wallets['bound_silver']), (1055820000, 560000000))
                session, mall = self.cold(fixture, session, mall)
                state = mall.store.state.cultivation['xinfa']
                self.assertEqual((state['milestones']['1']['total_count'], state['milestones']['2']['total_count']), (2, 1))
                self.assertEqual(state['new_bag']['0']['bitmap'][0], 1)
                self.recover(session, mall, sources, history)
                session.close()

    def test_actual_rewards_keep_original_level_quest_book_material_and_money_guards(self):
        fixture, session, mall = self.prepare()
        self.open(fixture, session, mall, TOGETHER, 1, 7)
        self.send(fixture, session, mall, 0x457e, struct.pack('>ii', 151102, 1))
        base = deepcopy(mall.store.state)
        for missing in ('level', 'quest', 'book'):
            draft = deepcopy(base)
            session.cultivation.role = dict(session.cultivation.role, level=149 if missing == 'level' else 160)
            if missing == 'quest':
                draft.cultivation['xinfa']['tengxin_intro']['committed'] = False
            elif missing == 'book':
                draft.cultivation['xinfa']['bag']['2']['cycle'] = 0
            mall.store._commit(draft)
            mall._restore()
            self.reject(fixture, session, mall, 0x456c, struct.pack('>Hii', 2, 151102, 1))
        mall.store._commit(base)
        mall._restore()
        self.send(fixture, session, mall, 0x456c, struct.pack('>Hii', 2, 151102, 1))
        base = deepcopy(mall.store.state)
        for missing in ('material', 'silver'):
            draft = deepcopy(base)
            if missing == 'material':
                draft.items = [replace(i, count=11) if i.template_id == 151301 else i for i in draft.items]
            else:
                draft.wallets['silver'] = 179999
            mall.store._commit(draft)
            mall._restore()
            self.reject(fixture, session, mall, 0x4572, struct.pack('>iB', 0, 0))
        session.close()
