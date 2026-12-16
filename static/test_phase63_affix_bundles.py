"""六种铸神令混合礼包与原洗练确认消费者；只使用系统Temp角色。"""
from collections import Counter
from dataclasses import asdict, replace
import native_affix_refine as refine
from native_shenbing_catalog import REQUEST_MIDS
from fashion_dye_protocol import decode_dye
from fashion_dye_catalog import basic_cost, material_counts
import pet_lifetime
from static import test_phase61_pet_life_bundles as pet_fixture
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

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


class AffixBundleTests(unittest.TestCase):
    test_both_failed_saves_roll_back_then_retry = fixed_fixture.FixedBundleTests.test_every_new_source_disk_failure_rolls_back_all_items_wallets_receipt_and_cooldown_then_retries
    test_original_level_batch_slots_and_exact_cooldowns = fixed_fixture.FixedBundleTests.test_new_source_level_batch_bag_slot_boundaries_and_exact_original_cooldown
    test_all_wallet_exact_capacity_and_one_over = fixed_fixture.FixedBundleTests.test_all_new_wallet_exact_capacity_and_overflow_cases_are_atomic
    test_strict_scripts_every_source_reward_lifetime_and_unrelated_guards = growth_fixture.GrowthBundleTests.test_strict_scripts_all_110_source_reward_lifetimes_and_unknown_guards

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads((OUT / 'phase63_affix_bundles_baseline_20261201.json').read_bytes())
        cls.rules = load_catalog()
        cls.mall_catalog = MallCatalog()
        cls.rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def setUp(self):
        temp = TemporaryDirectory(prefix='phase63_affix_bundles_')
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

    def test_six_rules_19_original_rows_and_all_3576_previous_rules(self):
        self.assertEqual(len(self.baseline['original_rows']), 19)
        self.assertEqual(len(self.baseline['candidate_ids']), 6)
        for key, expected in self.baseline['expected_rules'].items():
            rule = self.rules['items'][key]
            self.assertEqual({name: rule[name] for name in expected if name != 'wallets'}, {name: value for name, value in expected.items() if name != 'wallets'}, key)
            self.assertEqual(rule['mode'], 'native_simple_rewards')
            self.assertNotIn(key, self.rules['unsupported'])
        for key, expected in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key], sort_keys=True, ensure_ascii=False).encode()).hexdigest(), expected, key)

    def test_all_24_flag_default_single_cases_exact_items_wallets_wire_and_cold_replay(self):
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
        self.assertEqual(cases,24)


class AffixBundleSessions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads((OUT / 'phase63_affix_bundles_baseline_20261201.json').read_bytes())

    enter = pet_fixture.PetLifeBundleSessions.enter
    packet = pet_fixture.PetLifeBundleSessions.packet
    outfit = pet_fixture.PetLifeBundleSessions.outfit
    open_source = pet_fixture.PetLifeBundleSessions.open_source
    dye_request = pet_fixture.PetLifeBundleSessions.dye_request
    dye_error = pet_fixture.PetLifeBundleSessions.dye_error
    life_request = pet_fixture.PetLifeBundleSessions.life_request
    life_error = pet_fixture.PetLifeBundleSessions.life_error

    def make_fixture(self):
        from gm_core import execute
        case = pet_fixture.PetLifeBundleSessions()
        case.setUpClass()
        self.addCleanup(case.doCleanups)
        fixture, session, mall, _ = case.make_fixture()
        execute(mall, dict(action='grant', template_id=500010020, count=1, bound=0), '63' * 16)
        self.assertEqual(totals(mall.store.state)[150241], 0)
        self.assertEqual(totals(mall.store.state)[500010020], 1)
        session.close()
        session, mall = self.enter(fixture)
        return fixture, session, mall, deepcopy(mall.store.state)

    def ack(self, replies, mid):
        ack, = [p for p in replies if int.from_bytes(p[4:8], 'big') == mid]
        self.assertTrue(all(int.from_bytes(p[:4], 'big') == len(p) for p in replies))
        return ack

    def error(self, replies, mid):
        return struct.unpack_from('>i', self.ack(replies, mid), 12)[0]

    def cold(self, fixture, session, mall):
        expected = deepcopy(mall.store.state)
        expected.items.sort(key=lambda i: i.position)
        expected.gift_ready_at = {tid: end for tid, end in expected.gift_ready_at.items() if end > fixture.mono[0]}
        old_nonce = session.cultivation.nonce
        session.close()
        session, mall = self.enter(fixture)
        self.assertNotEqual(session.cultivation.nonce, old_nonce)
        self.assertEqual(mall.store.state, expected)
        return session, mall

    def assert_plan(self, session, mall, before, command, raw, plan):
        cultivation = deepcopy(before.cultivation)
        cultivation['affix'] = plan['progress']
        self.assertEqual(mall.store.state.cultivation, cultivation)
        self.assertEqual(mall.store.state.items, plan['affix_change']['items'])
        self.assertEqual(mall.store.state.next_guid, plan['affix_change']['next_guid'])
        history = deepcopy(before.cultivation_history)
        token = 'cv_' + sha256(session.cultivation.nonce.encode() + bytes([0]) + b'affix' + bytes([0]) + raw).hexdigest()
        history[token] = dict(system='affix', command=command, response=[plan['response'].hex()])
        self.assertEqual(mall.store.state.cultivation_history, history)
        for name, value in vars(before).items():
            if name not in {'cultivation', 'cultivation_history', 'items', 'next_guid'}:
                self.assertEqual(getattr(mall.store.state, name), value, name)

    def affix_plan(self, fixture, before, command):
        role = dict(fixture.role, inventory=[asdict(i) for i in before.items],
            next_guid=before.next_guid, bag_slots=before.bag_slots, affix_seed=b'phase63-original-weights-ticket-zero')
        rng = Mock()
        rng.randrange.return_value = 0
        with patch('native_affix_refine.random.Random', return_value=rng):
            plan = refine.quote(role, before.cultivation['affix'], command)
        return plan, rng.randrange.call_args_list

    def draw(self, fixture, session, mall):
        before = deepcopy(mall.store.state)
        card, = [i for i in before.items if i.template_id == 500010020]
        command = dict(action='refine', bag=2, position=card.position)
        raw = self.packet(fixture, 0x4342, struct.pack('>BH', 2, card.position))
        plan, draws = self.affix_plan(fixture, before, command)
        rng = Mock()
        rng.randrange.return_value = 0
        with patch('native_affix_refine.random.Random', return_value=rng):
            replies = session.handle_request(0x4342, raw)
        self.assertEqual(self.ack(replies, 0x4343), plan['response'])
        self.assertEqual(rng.randrange.call_args_list, draws)
        self.assertEqual(len(draws), 3)
        self.assertEqual(draws[0].args, (100,))
        self.assertEqual(plan['affix_material_cost'], [dict(template_id=150241, count=1)])
        self.assert_plan(session, mall, before, command, raw, plan)
        pending, = [i for i in mall.store.state.items if i.subtype == 15]
        self.assertEqual((pending.guid, pending.position, pending.count, pending.flags), (card.guid, card.position, 1, 1))
        self.assertEqual(pending.affix_card, dict(reward_tid=self.baseline['original_affix_zero_ticket_target'], cost_tid=150241))
        self.assertEqual(mall.store.state.cultivation['affix']['luck']['1:2'], 1)
        self.assertEqual(totals(mall.store.state)[150241], totals(before)[150241] - 1)
        saved = mall.store.path.read_bytes()
        with patch('native_affix_refine.random.Random', side_effect=AssertionError('洗练重放不得重抽')):
            self.assertEqual(self.ack(session.handle_request(0x4342, raw), 0x4343), plan['response'])
        self.assertEqual(mall.store.path.read_bytes(), saved)
        return pending, raw

    def confirm(self, fixture, session, mall, pending, *, keep=False, raw=None):
        before = deepcopy(mall.store.state)
        command = dict(action='confirm_refine', bag=2, position=pending.position, replace=not keep)
        if raw is None:
            raw = self.packet(fixture, 0x4344, struct.pack('>BHB', 2, pending.position, int(not keep)))
        plan, draws = self.affix_plan(fixture, before, command)
        self.assertEqual(draws, [])
        with patch('native_affix_refine.random.Random', side_effect=AssertionError('确认不得重抽')):
            self.assertEqual(self.ack(session.handle_request(0x4344, raw), 0x4345), plan['response'])
        self.assert_plan(session, mall, before, command, raw, plan)
        card, = [i for i in mall.store.state.items if i.guid == pending.guid]
        self.assertEqual(card, replace(pending, template_id=pending.template_id if keep else pending.affix_card['reward_tid'], subtype=0, affix_card=None))
        saved = mall.store.path.read_bytes()
        replies = session.handle_request(0x4344, raw)
        self.assertFalse(any(int.from_bytes(p[4:8], 'big') in (0x4343, 0x4345) for p in replies))
        self.assertEqual(mall.store.path.read_bytes(), saved)
        return raw

    def test_all_six_sources_both_bindings_use_all_13_rewards_restore_pending_confirm_and_complete_cold_state(self):
        import jingmai_gems as gems
        import native_equipment_growth as growth
        from native_social import _family_contribution
        fixture, session, mall, base = self.make_fixture()
        seen, cases = set(), 0
        for box in self.baseline['candidate_ids']:
            for flags in (0, 1):
                with self.subTest(box=box, flags=flags):
                    self.open_source(fixture, session, mall, base, box, flags)
                    session, mall = self.cold(fixture, session, mall)
                    for grant in self.baseline['expected_rules'][str(box)]['grants']:
                        tid, consumed = grant['template_id'], 1
                        before = deepcopy(mall.store.state)
                        item = next(i for i in before.items if i.template_id == tid)
                        fixture.mono[0] += 1
                        if tid == 150241:
                            primary = deepcopy(session.profile['primary_cache'])
                            pending, draw_raw = self.draw(fixture, session, mall)
                            session, mall = self.cold(fixture, session, mall)
                            self.assertEqual(self.ack(session.cultivation.initial(), 0x4343)[20:28], pending.guid.to_bytes(8, 'big'))
                            confirm_raw = self.confirm(fixture, session, mall, pending)
                            self.assertEqual(session.profile['primary_cache'], primary)
                            mid, raw = 0x4344, confirm_raw
                        elif str(tid) in self.baseline['original_growth_materials']:
                            slot = self.baseline['original_growth_materials'][str(tid)]['nPosArray'][0]
                            command = dict(action='jinggong', slot=slot, material_container=2, material_position=item.position, count=1)
                            plan = growth.quote(dict(fixture.role, inventory=[asdict(i) for i in before.items]), before.cultivation['longzhu'], command, fixture.wall[0])
                            mid, raw = 0x4330, self.packet(fixture, 0x4330, struct.pack('>HBHH', slot, 2, item.position, 1))
                            self.assertEqual(self.error(session.handle_request(mid, raw), 0x4331), 0)
                            self.assertEqual(mall.store.state.cultivation['longzhu'], plan['progress'])
                        elif tid in (1082001, 1082002):
                            command = self.baseline['original_shenbing_plans'][str(tid)]['request']
                            plan = session.shenbing.catalog.quote(fixture.role, before.shenbing, command, fixture.wall[0])
                            consumed = 10 if tid == 1082001 else 1
                            self.assertEqual(plan['materials'], [dict(template_id=tid, count=consumed)])
                            mid = REQUEST_MIDS[command['action']]
                            raw = self.packet(fixture, mid, struct.pack('>i', command['value']))
                            self.assertEqual(self.error(session.handle_request(mid, raw), mid + 1), 0)
                            self.assertEqual(mall.store.state.shenbing, plan['target'])
                            wallets = dict(before.wallets)
                            bound = min(wallets['bound_silver'], plan['costs']['silver_total'])
                            wallets['bound_silver'] -= bound
                            wallets['silver'] -= plan['costs']['silver_total'] - bound
                            wallets['shenbing_soul'] -= plan['costs']['shenbing_soul']
                            self.assertEqual(mall.store.state.wallets, wallets)
                        elif tid == 140103:
                            target = before.cultivation['jingmai']['gems'][0]
                            command = dict(action='gem_upgrade', position=target['position'], gems=[], items=[dict(slot=item.position, count=1)])
                            plan = gems.upgrade_quote(dict(fixture.role, inventory=[asdict(i) for i in before.items]), before.cultivation['jingmai'], command, fixture.wall[0])
                            mid, raw = 0x45A7, self.packet(fixture, 0x45A7, struct.pack('>5H', target['position'], 0, 1, item.position, 1))
                            self.assertEqual(self.error(session.handle_request(mid, raw), 0x45A8), 0)
                            self.assertEqual(mall.store.state.cultivation['jingmai'], plan['progress'])
                        elif tid == 30105003:
                            pet, = before.identity['activities']['pets']['owned'].values()
                            mid, raw = 0x48DB, self.life_request(fixture, pet['rid'])
                            self.assertEqual(self.life_error(session.handle_request(mid, raw)), 0)
                            self.assertEqual(mall.store.state.identity['activities']['pets']['owned'][str(pet['rid'])], dict(pet, birth_time=pet['birth_time'] + 2592000))
                            self.assertEqual(mall.store.state.wallets, before.wallets)
                        elif tid == 2490091:
                            row = self.baseline['original_dye_consumers'][str(tid)]
                            consumed = row['count']
                            self.assertEqual(material_counts(basic_cost(row['fashion_id'], 0, decode_dye(bytes.fromhex(row['wire'])), save=True)), {tid: consumed})
                            mid, raw = 0x48A, self.dye_request(fixture, row)
                            self.assertEqual(self.dye_error(session.handle_request(mid, raw)), 0)
                            self.assertEqual(mall.store.state.fashion_dyes[row['fashion_id']]['current'], row['normalized'])
                        else:
                            mid, raw = 0x3E80, fixture.use(session, mall, tid)
                            if tid in (150020, 2500055):
                                self.assertEqual(mall.store.state.wallets['xiuwei'], before.wallets['xiuwei'] + {150020: 100000, 2500055: 500000}[tid])
                            elif tid == 3000008:
                                family = session.social.family_for(fixture.actor)
                                key = f'{family["id"]:016x}'
                                self.assertEqual(_family_contribution(mall.store.state.social, key), _family_contribution(before.social, key) + 50)
                        self.assertEqual(totals(mall.store.state)[tid], totals(before)[tid] - consumed)
                        saved, state = mall.store.path.read_bytes(), deepcopy(mall.store.state)
                        with patch('native_affix_refine.random.Random', side_effect=AssertionError('旧请求不得重抽')):
                            session.handle_request(mid, raw)
                        self.assertEqual(mall.store.state, state)
                        self.assertEqual(mall.store.path.read_bytes(), saved)
                        seen.add(tid)
                    session, mall = self.cold(fixture, session, mall)
                    self.assertFalse(any(i.subtype == 15 for i in mall.store.state.items))
                    self.assertEqual(totals(mall.store.state)[self.baseline['original_affix_zero_ticket_target']], 1)
                    cases += 1
        self.assertEqual(cases, 12)
        self.assertEqual(seen, set(self.baseline['direct_reward_ids']))
        session.close()

    def test_all_six_sources_missing_material_card_level_bad_bag_and_failed_refine_are_atomic(self):
        fixture, session, mall, base = self.make_fixture()
        for box in self.baseline['candidate_ids']:
            self.open_source(fixture, session, mall, base, box, 1)
            opened = deepcopy(mall.store.state)
            card, = [i for i in opened.items if i.template_id == 500010020]
            for failure in ('material', 'card', 'level', 'bag', 'save'):
                with self.subTest(box=box, failure=failure):
                    state = deepcopy(opened)
                    if failure in ('material', 'card'):
                        state.items = [i for i in state.items if i.template_id != (150241 if failure == 'material' else 500010020)]
                    mall.store._commit(state)
                    mall._restore()
                    before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                    raw = self.packet(fixture, 0x4342, struct.pack('>BH', 1 if failure == 'bag' else 2, card.position))
                    with patch.dict(session.cultivation.role, level=1 if failure == 'level' else 160):
                        if failure == 'save':
                            with patch('native_purchase_store.os.replace', side_effect=OSError('phase63 isolated refine write failure')):
                                self.assertLess(self.error(session.handle_request(0x4342, raw), 0x4343), 0)
                        else:
                            self.assertLess(self.error(session.handle_request(0x4342, raw), 0x4343), 0)
                    self.assertEqual(mall.store.state, before)
                    self.assertEqual(mall.store.path.read_bytes(), saved)
        session.close()

    def test_all_six_sources_failed_confirm_preserves_pending_then_same_request_retries_once(self):
        fixture, session, mall, base = self.make_fixture()
        for box in self.baseline['candidate_ids']:
            self.open_source(fixture, session, mall, base, box, 1)
            pending, _ = self.draw(fixture, session, mall)
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            raw = self.packet(fixture, 0x4344, struct.pack('>BHB', 2, pending.position, 1))
            with patch('native_purchase_store.os.replace', side_effect=OSError('phase63 isolated confirm write failure')):
                self.assertLess(self.error(session.handle_request(0x4344, raw), 0x4345), 0)
            self.assertEqual(mall.store.state, before)
            self.assertEqual(mall.store.path.read_bytes(), saved)
            self.confirm(fixture, session, mall, pending, raw=raw)
        session.close()
