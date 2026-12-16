"""十二种师妹精要来源及原修炼突破消费者；只使用系统Temp角色。"""
from collections import Counter
from dataclasses import replace
import child_protocol as child_wire
from child_skill_progression import rules as child_rules
from static import test_phase54_mixed_gender_gift as mixed_fixture
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from gift_catalog import load_catalog
from money_protocol import build_money_sync
from native_mall_catalog import MallCatalog
from static import test_phase51_gender_gifts as gender_fixture
from static import test_phase56_fixed_bundles as fixed_fixture
from static import test_phase58_growth_bundles as growth_fixture
from static.test_phase49_original_fixed_bindings import request, result
from static.test_phase57_craft_bundles import totals

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127'
MONEY = fixed_fixture.MONEY


class ChildEssenceBundleTests(unittest.TestCase):
    test_both_failed_saves_roll_back_then_retry = fixed_fixture.FixedBundleTests.test_every_new_source_disk_failure_rolls_back_all_items_wallets_receipt_and_cooldown_then_retries
    test_original_level_batch_slots_and_exact_cooldowns = fixed_fixture.FixedBundleTests.test_new_source_level_batch_bag_slot_boundaries_and_exact_original_cooldown
    test_all_wallet_exact_capacity_and_one_over = fixed_fixture.FixedBundleTests.test_all_new_wallet_exact_capacity_and_overflow_cases_are_atomic
    test_strict_scripts_every_source_reward_lifetime_and_unrelated_guards = growth_fixture.GrowthBundleTests.test_strict_scripts_all_110_source_reward_lifetimes_and_unknown_guards

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads((OUT / 'phase62_child_essence_bundles_baseline_20261201.json').read_bytes())
        cls.rules = load_catalog()
        cls.mall_catalog = MallCatalog()
        cls.rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def setUp(self):
        temp = TemporaryDirectory(prefix='phase62_child_essence_bundles_')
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

    def test_12_rules_16_original_rows_and_all_3564_previous_rules(self):
        self.assertEqual(len(self.baseline['original_rows']), 16)
        self.assertEqual(len(self.baseline['candidate_ids']), 12)
        for key, expected in self.baseline['expected_rules'].items():
            rule = self.rules['items'][key]
            self.assertEqual({name: rule[name] for name in expected if name != 'wallets'}, {name: value for name, value in expected.items() if name != 'wallets'}, key)
            self.assertEqual(rule['mode'], 'native_simple_rewards')
            self.assertNotIn(key, self.rules['unsupported'])
        for key, expected in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key], sort_keys=True, ensure_ascii=False).encode()).hexdigest(), expected, key)

    def test_all_64_flag_default_single_max_batch_cases_exact_items_wallets_wire_and_cold_replay(self):
        cases=0
        for key,rule in self.baseline['expected_rules'].items():
            for flags in (0,1):
                for batch in ([0,1,rule['batch_max']] if rule['batch_max']>1 else [0,1]):
                    with self.subTest(box=key,flags=flags,batch=batch):
                        quantity=batch or 1;label=f'{key}-{flags}-{batch}'
                        mall,gifts,_=self.connect(int(key),flags=flags,label=label,count=quantity)
                        mall.money_template=build_money_sync(mall.actor,range(1000,1038),negative=range(38),
                            weekly=[(i,i+1,i+2,i+3,i+4,i+5) for i in range(38)],accumulated=[(i,i+6,0,i+7,0) for i in range(38)])
                        before=deepcopy(mall.store.state);wire=bytearray(mall.money());raw=request(batch=batch)
                        self.assertEqual(result(packets:=gifts.handle_request(0x3E80,raw)),0,self.events[-1:])
                        self.assertEqual(Counter({i.template_id:sum(j.count for j in mall.store.state.items if j.template_id==i.template_id) for i in mall.store.state.items}),
                            Counter({g['template_id']:g['count']*quantity for g in rule['grants']}))
                        for grant in rule['grants']:
                            bound=grant['bound']
                            if bound is None:bound=bool(flags) or rule['binding'] in (1,2)
                            for item in [i for i in mall.store.state.items if i.template_id==grant['template_id']]:
                                self.assertEqual((item.flags,item.expire_time,item.expire_duration),(int(bool(bound) or grant['binding']==2),0,0))
                        expected=dict(before.wallets)
                        for reward in rule['wallets']:
                            key_money,slot=MONEY[reward['money_type']];expected[key_money]=expected.get(key_money,0)+reward['count']*quantity
                            struct.pack_into('>Q',wire,20+slot*8,expected[key_money])
                        self.assertEqual(mall.store.state.wallets,expected)
                        money=[p for p in packets if int.from_bytes(p[4:8],'big')==0x6CD]
                        if rule['wallets']:self.assertEqual(money,[bytes(wire)])
                        else:self.assertEqual(money,[])
                        achievements=deepcopy(before.achievements)
                        silver=sum(r['count'] for r in rule['wallets'] if r['money_type']==0)*quantity
                        if silver:
                            from achievement_state import initial
                            if not achievements:achievements=initial()
                            achievements['counters']['3']=achievements['counters'].get('3',0)+silver
                        self.assertEqual(mall.store.state.achievements,achievements)
                        for name,value in vars(before).items():
                            if name not in {'wallets','items','receipts','gift_ready_at','next_guid','achievements'}:
                                self.assertEqual(getattr(mall.store.state,name),value,name)
                        saved=mall.store.path.read_bytes();self.assertEqual(result(gifts.handle_request(0x3E80,raw)),0)
                        self.assertEqual(mall.store.path.read_bytes(),saved)
                        cold,handler,_=self.connect(int(key),flags=flags,label=label,count=quantity)
                        self.assertEqual(cold.store.state,mall.store.state)
                        self.assertEqual(result(handler.handle_request(0x3E80,raw)),0);self.assertEqual(cold.store.path.read_bytes(),saved);cases+=1
        self.assertEqual(cases,64)


class ChildEssenceBundleSessions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads((OUT / 'phase62_child_essence_bundles_baseline_20261201.json').read_bytes())

    packet = growth_fixture.GrowthBundleSessionTests.packet

    def make_fixture(self):
        import child_adoption
        import child_care
        fixture = mixed_fixture.MixedGenderConsumers()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        session, mall = fixture.enter()
        state = deepcopy(mall.store.state)
        self.assertFalse({i.template_id for i in state.items} & set(self.baseline['direct_reward_ids']))
        owner = child_adoption.new_child(dict(name='礼包精要验收', nickname='师兄', trend=3, powers=[6, 9]),
            slot=1, rid=0x100000020062, now=int(fixture.wall[0]), career=5)
        state.children['children'] = [owner]
        child_care.settle(state.children, int(fixture.wall[0]))
        ranks, _ = child_rules()
        skills = (20101, 30101, 30220)
        collection = sum(row[6] for row in ranks.values()
            if any(row[1] == ranks[skill][1] and row[0] <= skill for skill in skills))
        state.children['skills'].update(entries=[[skill, 0, 0] for skill in skills], collect_value=collection)
        state.wallets.update(silver=1000000, bound_silver=0, xiuwei=0)
        mall.store._commit(state)
        mall._restore()
        session.close()
        session, mall = fixture.enter()
        return fixture, session, mall, deepcopy(mall.store.state)

    def open_source(self, fixture, session, mall, base, box, flags):
        from gm_core import execute
        mall.store._commit(deepcopy(base))
        mall._restore()
        execute(mall, dict(action='grant', template_id=box, count=1, bound=flags), f'{box * 10 + flags:032x}')
        fixture.mono[0] += 1 + self.baseline['expected_rules'][str(box)]['cooldown_ms'] / 1000
        return fixture.use(session, mall, box)

    def skill_request(self, fixture, tid):
        if tid == 1083004:
            mid, skill, body = child_wire.SKILL_BREAK_REQ, 30220, struct.pack('>i', 30220)
        else:
            skill = {1083001: 20101, 1083002: 30101}[tid]
            mid, body = child_wire.SKILL_UPGRADE_REQ, struct.pack('>ii', skill, 1)
        return mid, skill, self.packet(fixture, mid, body)

    def skill_error(self, replies, mid):
        rsp = child_wire.SKILL_BREAK_RSP if mid == child_wire.SKILL_BREAK_REQ else child_wire.SKILL_UPGRADE_RSP
        ack, = [p for p in replies if int.from_bytes(p[4:8], 'big') == rsp]
        self.assertTrue(all(int.from_bytes(p[:4], 'big') == len(p) for p in replies))
        return struct.unpack_from('>i', ack, 12)[0]

    def assert_paid(self, mall, before, tid, skill):
        ranks, _ = child_rules()
        cost = 0 if tid == 1083004 else ranks[skill][3]
        self.assertEqual(mall.store.state.wallets, dict(before.wallets, silver=before.wallets['silver'] - cost))
        children = deepcopy(before.children)
        entry, = [e for e in children['skills']['entries'] if e[0] == skill]
        entry[2 if tid == 1083004 else 1] = 1
        self.assertEqual(mall.store.state.children, children)
        items, remainder = [], []
        left = 1
        for item in before.items:
            if item.template_id == tid and left:
                left = 0
                if item.count > 1:
                    remainder.append(replace(item, count=item.count - 1))
            else:
                items.append(item)
        self.assertEqual(left, 0)
        items.extend(remainder)
        self.assertEqual(mall.store.state.items, items)
        for name, value in vars(before).items():
            if name not in {'items', 'wallets', 'children', 'receipts'}:
                if name == 'achievements' and cost:
                    value = deepcopy(value)
                    value['counters']['256'] = value['counters'].get('256', 0) + cost
                self.assertEqual(getattr(mall.store.state, name), value, name)
        self.assertEqual(len(mall.store.state.receipts), len(before.receipts) + 1)
        self.assertTrue(all(mall.store.state.receipts[key] == value for key, value in before.receipts.items()))

    def test_all_12_sources_both_bindings_consume_all_four_rewards_and_preserve_complete_cold_state(self):
        fixture, session, mall, base = self.make_fixture()
        seen, cases = set(), 0
        for box in self.baseline['candidate_ids']:
            for flags in (0, 1):
                with self.subTest(box=box, flags=flags):
                    opening = self.open_source(fixture, session, mall, base, box, flags)
                    opened, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                    self.assertEqual(result(session.handle_request(0x3E80, opening)), 0)
                    self.assertEqual(mall.store.state, opened)
                    self.assertEqual(mall.store.path.read_bytes(), saved)
                    nonce = session.gifts.nonce
                    actions = []
                    for grant in self.baseline['expected_rules'][str(box)]['grants']:
                        tid = grant['template_id']
                        before = deepcopy(mall.store.state)
                        if tid == 150020:
                            fixture.mono[0] += 1
                            raw = fixture.use(session, mall, tid)
                            mid = 0x3E80
                            self.assertEqual(mall.store.state.wallets, dict(before.wallets, xiuwei=before.wallets['xiuwei'] + 100000))
                        else:
                            mid, skill, raw = self.skill_request(fixture, tid)
                            with patch('native_children.randbelow', return_value=0) as roll:
                                self.assertEqual(self.skill_error(session.handle_request(mid, raw), mid), 0, fixture.case.events[-2:])
                            if tid == 1083004:
                                roll.assert_not_called()
                            else:
                                roll.assert_called_once_with(10000)
                            self.assert_paid(mall, before, tid, skill)
                        self.assertEqual(totals(mall.store.state)[tid], totals(before)[tid] - 1)
                        saved, complete = mall.store.path.read_bytes(), deepcopy(mall.store.state)
                        with patch('native_children.randbelow', side_effect=AssertionError('同请求不得再次抽取')):
                            replies = session.handle_request(mid, raw)
                        self.assertEqual(result(replies) if mid == 0x3E80 else self.skill_error(replies, mid), 0)
                        self.assertEqual(mall.store.state, complete)
                        self.assertEqual(mall.store.path.read_bytes(), saved)
                        if mid != 0x3E80:
                            actions.append((mid, raw))
                        seen.add(tid)
                    complete = deepcopy(mall.store.state)
                    complete.items.sort(key=lambda i: i.position)
                    complete.gift_ready_at = {tid: end for tid, end in complete.gift_ready_at.items() if end > fixture.mono[0]}
                    session.close()
                    session, mall = fixture.enter()
                    self.assertNotEqual(session.gifts.nonce, nonce)
                    self.assertEqual(mall.store.state, complete)
                    saved = mall.store.path.read_bytes()
                    for mid, raw in actions:
                        with patch('native_children.randbelow', side_effect=AssertionError('冷重放不得再次抽取')):
                            replies = session.handle_request(mid, raw)
                        self.assertEqual(result(replies) if mid == 0x3E80 else self.skill_error(replies, mid), 0)
                        self.assertEqual(mall.store.state, complete)
                        self.assertEqual(mall.store.path.read_bytes(), saved)
                    cases += 1
        self.assertEqual(cases, 24)
        self.assertEqual(seen, set(self.baseline['direct_reward_ids']))
        session.close()

    def test_all_three_essences_missing_skill_material_silver_gate_and_save_failure_retry_are_atomic(self):
        fixture, session, mall, base = self.make_fixture()
        for box, tid in ((1001373, 1083001), (1002166, 1083002), (20271052, 1083004)):
            self.open_source(fixture, session, mall, base, box, 1)
            opened = deepcopy(mall.store.state)
            for failure in ('missing_skill', 'missing_material', 'gate' if tid == 1083004 else 'silver', 'save'):
                with self.subTest(tid=tid, failure=failure):
                    mid, skill, raw = self.skill_request(fixture, tid)
                    state = deepcopy(opened)
                    if failure == 'missing_skill':
                        state.children['skills']['entries'] = [e for e in state.children['skills']['entries'] if e[0] != skill]
                    elif failure == 'missing_material':
                        state.items = [i for i in state.items if i.template_id != tid]
                    elif failure == 'silver':
                        state.wallets['silver'] = child_rules()[0][skill][3] - 1
                    elif failure == 'gate':
                        next(e for e in state.children['skills']['entries'] if e[0] == skill)[2] = 1
                    mall.store._commit(state)
                    mall._restore()
                    before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                    if failure == 'save':
                        with patch('native_purchase_store.os.replace', side_effect=OSError('phase62 isolated child save failure')):
                            self.assertLess(self.skill_error(session.handle_request(mid, raw), mid), 0)
                    else:
                        self.assertLess(self.skill_error(session.handle_request(mid, raw), mid), 0)
                    self.assertEqual(mall.store.state, before)
                    self.assertEqual(mall.store.path.read_bytes(), saved)
                    mall.store._commit(deepcopy(opened))
                    mall._restore()
                    retry_before = deepcopy(mall.store.state)
                    with patch('native_children.randbelow', return_value=0):
                        self.assertEqual(self.skill_error(session.handle_request(mid, raw), mid), 0)
                    self.assert_paid(mall, retry_before, tid, skill)
                    saved = mall.store.path.read_bytes()
                    with patch('native_children.randbelow', side_effect=AssertionError('重试仅可扣一次')):
                        self.assertEqual(self.skill_error(session.handle_request(mid, raw), mid), 0)
                    self.assertEqual(mall.store.path.read_bytes(), saved)
        session.close()
