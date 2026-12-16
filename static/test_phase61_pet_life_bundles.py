"""两种宠物续命混合礼包及原消费者；只使用系统Temp角色。"""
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
from money_protocol import build_money_sync
from native_mall_catalog import MallCatalog
from native_shenbing_catalog import ShenbingCatalog, REQUEST_MIDS
from dataclasses import asdict, replace
from fashion_dye_catalog import basic_cost, material_counts
from fashion_dye_protocol import decode_dye
from fashion_protocol import build_set_wire, decode_set_wire
from role_fashion_projection import project_role_fashion
from role_appearance_protocol import encode_avatar, decode_avatar
from static import test_phase51_gender_gifts as gender_fixture
from static import test_phase56_fixed_bundles as fixed_fixture
from static import test_phase58_growth_bundles as growth_fixture
from static import test_phase60_mixed_dye_bundles as mixed_fixture
import pet_lifetime
from static.test_phase49_original_fixed_bindings import request, result
from static.test_phase57_craft_bundles import totals

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127'
MONEY = fixed_fixture.MONEY


class PetLifeBundleTests(unittest.TestCase):
    test_both_failed_saves_roll_back_then_retry = fixed_fixture.FixedBundleTests.test_every_new_source_disk_failure_rolls_back_all_items_wallets_receipt_and_cooldown_then_retries
    test_original_level_batch_slots_and_exact_cooldowns = fixed_fixture.FixedBundleTests.test_new_source_level_batch_bag_slot_boundaries_and_exact_original_cooldown
    test_all_wallet_exact_capacity_and_one_over = fixed_fixture.FixedBundleTests.test_all_new_wallet_exact_capacity_and_overflow_cases_are_atomic
    test_strict_scripts_every_source_reward_lifetime_and_unrelated_guards = growth_fixture.GrowthBundleTests.test_strict_scripts_all_110_source_reward_lifetimes_and_unknown_guards

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads((OUT / 'phase61_pet_life_bundles_baseline_20261201.json').read_bytes())
        cls.rules = load_catalog()
        cls.mall_catalog = MallCatalog()
        cls.rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def setUp(self):
        temp = TemporaryDirectory(prefix='phase61_pet_life_bundles_')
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

    def test_two_rules_12_original_rows_and_all_3562_previous_rules(self):
        self.assertEqual(len(self.baseline['original_rows']), 12)
        self.assertEqual(len(self.baseline['candidate_ids']), 2)
        for key, expected in self.baseline['expected_rules'].items():
            rule = self.rules['items'][key]
            self.assertEqual({name: rule[name] for name in expected if name != 'wallets'}, {name: value for name, value in expected.items() if name != 'wallets'}, key)
            self.assertEqual(rule['mode'], 'native_simple_rewards')
            self.assertNotIn(key, self.rules['unsupported'])
        for key, expected in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key], sort_keys=True, ensure_ascii=False).encode()).hexdigest(), expected, key)

    def test_all_eight_flag_default_single_cases_exact_items_wallets_wire_and_cold_replay(self):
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
        self.assertEqual(cases,8)


class PetLifeBundleSessions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads((OUT / 'phase61_pet_life_bundles_baseline_20261201.json').read_bytes())

    enter = mixed_fixture.MixedDyeBundleSessions.enter
    packet = mixed_fixture.MixedDyeBundleSessions.packet
    outfit = mixed_fixture.MixedDyeBundleSessions.outfit
    open_source = mixed_fixture.MixedDyeBundleSessions.open_source
    dye_request = mixed_fixture.MixedDyeBundleSessions.dye_request
    dye_error = mixed_fixture.MixedDyeBundleSessions.dye_error

    def make_fixture(self):
        from gm_core import execute
        case = mixed_fixture.MixedDyeBundleSessions()
        case.setUpClass()
        self.addCleanup(case.doCleanups)
        fixture, session, mall, _ = case.make_fixture()
        execute(mall, dict(action='grant', template_id=30101161, count=1, bound=1), '61' * 16)
        fixture.mono[0] += 1
        fixture.use(session, mall, 30101161)
        state = deepcopy(mall.store.state)
        pet, = state.identity['activities']['pets']['owned'].values()
        self.assertEqual(pet['type_id'], 30101161)
        self.assertFalse(pet['status_mask'] & pet_lifetime.CARRY_MASK)
        seconds = self.baseline['original_pet_items']['11']['type_param']
        pet['birth_time'] = int(fixture.wall[0]) - seconds - 1
        pet['frozen_time'] = int(fixture.wall[0])
        mall.store._commit(state)
        mall._restore()
        session.close()
        session, mall = self.enter(fixture)
        return fixture, session, mall, deepcopy(mall.store.state)

    def life_request(self, fixture, rid):
        return self.packet(fixture, 0x48DB, struct.pack('>BQi', 11, rid, 30105003))

    def life_error(self, packets):
        packet, = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x48DC and p[16] == 11]
        return struct.unpack_from('>i', packet, 12)[0]

    def assert_color(self, mall, row, colors, history):
        fid = row['fashion_id']
        self.assertEqual(mall.store.state.fashion_dyes[fid], dict(flag=1, current=row['normalized'],
            saved=[*colors, *([None] * (16 - len(colors)))], history=history))
        outfit = decode_set_wire(bytes.fromhex(mall.store.state.fashion_sets[1]))
        self.assertEqual((outfit['fashion_ids'][0], outfit['dye'][0]), (fid, len(colors)))
        projection = project_role_fashion(mall.store.state)
        self.assertEqual(projection['equip_dyes'], [(16, 1, bytes.fromhex(row['normalized']))])
        avatar = encode_avatar(projection['equipment'], dyes=projection['equip_dyes'])
        self.assertEqual(decode_avatar(avatar)['dyes'], projection['equip_dyes'])

    def test_both_sources_both_bindings_use_all_ten_rewards_extend_owned_pet_save_colors_and_cold_replay(self):
        import native_equipment_growth as growth
        from native_social import _family_contribution
        from static.test_native_select_gifts import request as use_request
        fixture, session, mall, base = self.make_fixture()
        seen, cases = set(), 0
        seconds = self.baseline['original_pet_items']['11']['type_param']
        for box in self.baseline['candidate_ids']:
            for flags in (0, 1):
                with self.subTest(box=box, flags=flags):
                    self.open_source(fixture, session, mall, base, box, flags)
                    colors, history, dyes = [], {}, []
                    for grant in self.baseline['expected_rules'][str(box)]['grants']:
                        tid, consumed = grant['template_id'], 1
                        before = deepcopy(mall.store.state)
                        item = next(i for i in before.items if i.template_id == tid)
                        fixture.mono[0] += 1
                        if str(tid) in self.baseline['original_growth_materials']:
                            row = self.baseline['original_growth_materials'][str(tid)]
                            slot = row['nPosArray'][0]
                            command = dict(action='jinggong', slot=slot, material_container=2, material_position=item.position, count=1)
                            expected = growth.quote(dict(fixture.role, inventory=[asdict(i) for i in before.items]), before.cultivation['longzhu'], command, fixture.wall[0])
                            mid = 0x4330
                            raw = self.packet(fixture, mid, struct.pack('>HBHH', slot, 2, item.position, 1))
                            replies = session.handle_request(mid, raw)
                            self.assertEqual(struct.unpack_from('>i', next(p for p in replies if int.from_bytes(p[4:8], 'big') == 0x4331), 12)[0], 0)
                            self.assertEqual(mall.store.state.cultivation['longzhu'], expected['progress'])
                        elif tid == 1082002:
                            command = self.baseline['original_shenbing_plans'][str(tid)]['request']
                            expected = session.shenbing.catalog.quote(fixture.role, before.shenbing, command, fixture.wall[0])
                            self.assertEqual(expected['materials'], [dict(template_id=tid, count=1)])
                            mid = REQUEST_MIDS[command['action']]
                            raw = self.packet(fixture, mid, struct.pack('>i', command['value']))
                            replies = session.handle_request(mid, raw)
                            self.assertEqual(struct.unpack_from('>i', next(p for p in replies if int.from_bytes(p[4:8], 'big') == mid + 1), 12)[0], 0)
                            self.assertEqual(mall.store.state.shenbing, expected['target'])
                        elif tid == 30105003:
                            pet, = before.identity['activities']['pets']['owned'].values()
                            mid, raw = 0x48DB, self.life_request(fixture, pet['rid'])
                            self.assertEqual(self.life_error(session.handle_request(mid, raw)), 0, fixture.case.events[-2:])
                            actual = mall.store.state.identity['activities']['pets']['owned'][str(pet['rid'])]
                            self.assertEqual(actual, dict(pet, birth_time=pet['birth_time'] + seconds))
                            self.assertEqual(pet_lifetime.elapsed(actual, int(fixture.wall[0])), 1)
                            self.assertEqual(mall.store.state.wallets, before.wallets)
                        elif str(tid) in self.baseline['original_dye_consumers']:
                            row = self.baseline['original_dye_consumers'][str(tid)]
                            self.assertEqual(material_counts(basic_cost(row['fashion_id'], 0, decode_dye(bytes.fromhex(row['wire'])), save=True)), {tid: row['count']})
                            mid, consumed = 0x48A, row['count']
                            raw = self.dye_request(fixture, row)
                            self.assertEqual(self.dye_error(session.handle_request(mid, raw)), 0)
                            colors.append(row['normalized'])
                            history[sha256(raw).hexdigest()] = int.from_bytes(raw[-4:], 'big')
                            self.assert_color(mall, row, colors, history)
                            dyes.append(raw)
                            final_dye = row
                        else:
                            fixture.tick += 1
                            mid = 0x3E80
                            if tid == 1801191:
                                child = session.gifts.catalog['items'][str(tid)]
                                indices, amounts = (child['choices'][0]['index'],), (1,)
                            else:
                                indices, amounts = (), ()
                            raw = use_request(tick=fixture.tick, slot=item.position, actor=fixture.actor, indices=indices, amounts=amounts)
                            self.assertEqual(result(session.handle_request(mid, raw)), 0, fixture.case.events[-2:])
                            if tid in (150020, 2500055):
                                self.assertEqual(mall.store.state.wallets['xiuwei'], before.wallets['xiuwei'] + {150020: 100000, 2500055: 500000}[tid])
                            elif tid == 3000008:
                                family = session.social.family_for(fixture.actor)
                                key = f'{family["id"]:016x}'
                                self.assertEqual(_family_contribution(mall.store.state.social, key), _family_contribution(before.social, key) + 50)
                        self.assertEqual(totals(mall.store.state)[tid], totals(before)[tid] - consumed)
                        saved = mall.store.path.read_bytes()
                        session.handle_request(mid, raw)
                        self.assertEqual(mall.store.path.read_bytes(), saved)
                        seen.add(tid)
                    complete = deepcopy(mall.store.state)
                    complete.items.sort(key=lambda i: i.position)
                    complete.gift_ready_at = {tid: deadline for tid, deadline in complete.gift_ready_at.items() if deadline > fixture.mono[0]}
                    session.close()
                    session, mall = self.enter(fixture)
                    self.assertEqual(mall.store.state, complete)
                    self.assert_color(mall, final_dye, colors, history)
                    for raw in dyes:
                        saved = mall.store.path.read_bytes()
                        self.assertEqual(self.dye_error(session.handle_request(0x48A, raw)), 0)
                        self.assertEqual(mall.store.path.read_bytes(), saved)
                    cases += 1
        self.assertEqual(cases, 4)
        self.assertEqual(seen, set(self.baseline['direct_reward_ids']))
        session.close()

    def test_both_life_sources_young_dead_unowned_missing_exact_age_and_save_failure_are_atomic(self):
        import identity_hunting_pet_catalog as catalog
        fixture, session, mall, base = self.make_fixture()
        seconds = self.baseline['original_pet_items']['11']['type_param']
        for box in self.baseline['candidate_ids']:
            self.open_source(fixture, session, mall, base, box, 1)
            opened = deepcopy(mall.store.state)
            pet, = opened.identity['activities']['pets']['owned'].values()
            rid, now = pet['rid'], int(fixture.wall[0])
            for failure in ('young', 'dead', 'unowned', 'missing'):
                with self.subTest(box=box, failure=failure):
                    changed = deepcopy(opened)
                    target = changed.identity['activities']['pets']['owned'][str(rid)]
                    if failure == 'young':
                        target['birth_time'] = now - seconds + 1
                    elif failure == 'dead':
                        target['birth_time'] = now - int(catalog.row(target['type_id'])['original']['iLifeTime'])
                    elif failure == 'missing':
                        changed.items = [i for i in changed.items if i.template_id != 30105003]
                    mall.store._commit(changed)
                    mall._restore()
                    before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                    raw = self.life_request(fixture, rid + 1 if failure == 'unowned' else rid)
                    self.assertLess(self.life_error(session.handle_request(0x48DB, raw)), 0)
                    self.assertEqual(mall.store.state, before)
                    self.assertEqual(mall.store.path.read_bytes(), saved)
            exact = deepcopy(opened)
            exact.identity['activities']['pets']['owned'][str(rid)]['birth_time'] = now - seconds
            mall.store._commit(exact)
            mall._restore()
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            raw = self.life_request(fixture, rid)
            with patch('native_purchase_store.os.replace', side_effect=OSError('phase61 isolated life write failure')):
                self.assertLess(self.life_error(session.handle_request(0x48DB, raw)), 0)
            self.assertEqual(mall.store.state, before)
            self.assertEqual(mall.store.path.read_bytes(), saved)
            self.assertEqual(self.life_error(session.handle_request(0x48DB, raw)), 0)
            self.assertEqual(totals(mall.store.state)[30105003], totals(before)[30105003] - 1)
            self.assertEqual(pet_lifetime.elapsed(mall.store.state.identity['activities']['pets']['owned'][str(rid)], now), 0)
            saved = mall.store.path.read_bytes()
            session.handle_request(0x48DB, raw)
            self.assertEqual(mall.store.path.read_bytes(), saved)
        session.close()

    def test_two_real_sources_supply_all_six_original_langwen_child_choices_and_cold_state(self):
        from gm_core import execute
        from static.test_native_select_gifts import request as use_request
        fixture, session, mall, base = self.make_fixture()
        execute(mall, dict(action='grant', template_id=1001836, count=2, bound=1), '62' * 16)
        for _ in range(2):
            fixture.mono[0] += 1
            fixture.use(session, mall, 1001836)
        self.assertEqual(totals(mall.store.state)[1801191], 10)
        child = session.gifts.catalog['items']['1801191']
        self.assertEqual(len(child['choices']), 6)
        for choice in child['choices']:
            before = deepcopy(mall.store.state)
            item = next(i for i in before.items if i.template_id == 1801191)
            fixture.tick += 1
            fixture.mono[0] += 1
            raw = use_request(tick=fixture.tick, slot=item.position, actor=fixture.actor, indices=(choice['index'],), amounts=(1,))
            self.assertEqual(result(session.handle_request(0x3E80, raw)), 0)
            expected = totals(before)
            expected[1801191] -= 1
            expected.update({g['template_id']: g['count'] for g in choice['grants']})
            self.assertEqual(+totals(mall.store.state), +expected)
            for grant in choice['grants']:
                self.assertTrue(all(i.flags == 1 for i in mall.store.state.items if i.template_id == grant['template_id']))
            saved = mall.store.path.read_bytes()
            session.handle_request(0x3E80, raw)
            self.assertEqual(mall.store.path.read_bytes(), saved)
        self.assertEqual(totals(mall.store.state)[1801191], 4)
        complete = deepcopy(mall.store.state)
        complete.items.sort(key=lambda i: i.position)
        complete.gift_ready_at = {tid: deadline for tid, deadline in complete.gift_ready_at.items() if deadline > fixture.mono[0]}
        session.close()
        session, mall = self.enter(fixture)
        self.assertEqual(mall.store.state, complete)
        session.close()


