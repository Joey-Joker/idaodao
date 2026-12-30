"""13种混合成长和染色礼包及真实消费者；只使用系统Temp角色。"""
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
from static.test_phase49_original_fixed_bindings import request, result
from static.test_phase57_craft_bundles import totals

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127'
MONEY = fixed_fixture.MONEY


class MixedDyeBundleTests(unittest.TestCase):
    test_all_13_failed_saves_roll_back_then_retry = fixed_fixture.FixedBundleTests.test_every_new_source_disk_failure_rolls_back_all_items_wallets_receipt_and_cooldown_then_retries
    test_original_level_batch_slots_and_exact_cooldowns = fixed_fixture.FixedBundleTests.test_new_source_level_batch_bag_slot_boundaries_and_exact_original_cooldown
    test_all_wallet_exact_capacity_and_one_over = fixed_fixture.FixedBundleTests.test_all_new_wallet_exact_capacity_and_overflow_cases_are_atomic
    test_strict_scripts_every_source_reward_lifetime_and_unrelated_guards = growth_fixture.GrowthBundleTests.test_strict_scripts_all_110_source_reward_lifetimes_and_unknown_guards

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads((OUT / 'phase60_mixed_dye_bundles_baseline_20261201.json').read_bytes())
        cls.rules = load_catalog()
        cls.mall_catalog = MallCatalog()
        cls.rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def setUp(self):
        temp = TemporaryDirectory(prefix='phase60_mixed_dye_bundles_')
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

    def test_13_rules_23_original_rows_and_all_3549_previous_rules(self):
        self.assertEqual(len(self.baseline['original_rows']), 23)
        self.assertEqual(len(self.baseline['candidate_ids']), 13)
        for key, expected in self.baseline['expected_rules'].items():
            rule = self.rules['items'][key]
            self.assertEqual({name: rule[name] for name in expected if name != 'wallets'}, {name: value for name, value in expected.items() if name != 'wallets'}, key)
            self.assertEqual(rule['mode'], 'native_simple_rewards')
            self.assertNotIn(key, self.rules['unsupported'])
        for key, expected in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key], sort_keys=True, ensure_ascii=False).encode()).hexdigest(), expected, key)

    def test_all_52_flag_default_single_cases_exact_items_wallets_wire_and_cold_replay(self):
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
        self.assertEqual(cases,52)


class MixedDyeBundleSessions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads((OUT / 'phase60_mixed_dye_bundles_baseline_20261201.json').read_bytes())

    packet = growth_fixture.GrowthBundleSessionTests.packet

    def enter(self, fixture):
        session, mall = fixture.enter()
        session.cultivation.clock = session.shenbing.wall_clock = lambda: fixture.wall[0]
        session.gifts.randbelow = lambda upper: 0
        return session, mall

    def outfit(self, fixture, session, fid):
        from static.test_native_fashion_advance import wardrobe_request
        ids = [0] * 35
        ids[0] = fid
        for action, body in ((2, bytes([1]) + build_set_wire(ids) + struct.pack('>i', 601)),
                             (3, struct.pack('>Bi', 1, 602))):
            fixture.tick += 1
            replies = session.handle_request(0x48A, wardrobe_request(fixture.actor, action, body, fixture.tick))
            ack = next(p for p in replies if int.from_bytes(p[4:8], 'big') == 0x48B and p[16] == action)
            self.assertEqual(struct.unpack_from('>i', ack, 12)[0], 0, fixture.case.events[-2:])

    def make_fixture(self):
        from gm_core import execute
        from static.test_native_fashion_advance import collect
        fixture, session, mall, _ = growth_fixture.GrowthBundleSessionTests.make_fixture(self, family=True)
        self.assertEqual(int.from_bytes(bytes.fromhex(fixture.role['model'])[:4], 'big'), 0)
        for row in self.baseline['original_dye_consumers'].values():
            tid = row['fashion']['item_id']
            execute(mall, dict(action='grant', template_id=tid, count=1, bound=1), f'{60000000 + tid:032x}')
            item = next(i for i in mall.store.state.items if i.template_id == tid)
            fixture.tick += 1
            self.assertEqual(collect(session.handle_request, fixture.actor, item, fixture.tick)[0], 0)
            self.assertEqual(mall.store.state.fashion_owned[row['fashion_id']], 0)
        state = deepcopy(mall.store.state)
        state.wallets['shenbing_soul'] = 10000
        mall.store._commit(state)
        mall._restore()
        raw = self.packet(fixture, 0x76C1, struct.pack('>i', 1))
        replies = session.handle_request(0x76C1, raw)
        self.assertEqual(struct.unpack_from('>i', next(p for p in replies if int.from_bytes(p[4:8], 'big') == 0x76C2), 12)[0], 0)
        self.assertEqual(mall.store.state.shenbing['rows'][1]['level'], 0)
        self.outfit(fixture, session, 350)
        session.close()
        session, mall = self.enter(fixture)
        return fixture, session, mall, deepcopy(mall.store.state)

    def open_source(self, fixture, session, mall, base, box, flags):
        from gm_core import execute
        mall.store._commit(deepcopy(base))
        mall._restore()
        dye = next((g['template_id'] for g in self.baseline['expected_rules'][str(box)]['grants']
                    if str(g['template_id']) in self.baseline['original_dye_consumers']), None)
        if dye is not None:
            self.outfit(fixture, session, self.baseline['original_dye_consumers'][str(dye)]['fashion_id'])
        execute(mall, dict(action='grant', template_id=box, count=1, bound=flags), f'{box * 10 + flags:032x}')
        fixture.mono[0] += 1 + self.baseline['expected_rules'][str(box)]['cooldown_ms'] / 1000
        fixture.use(session, mall, box)

    def dye_request(self, fixture, row, *, wire=None):
        callback = fixture.tick + 1
        body = struct.pack('>BiiiBB', 5, 1, row['fashion_id'], 0, 0, 1)
        body += bytes.fromhex(row['wire']) if wire is None else wire
        return self.packet(fixture, 0x48A, body + struct.pack('>i', callback))

    def dye_error(self, packets):
        ack, = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x48B and p[16] == 5]
        return struct.unpack_from('>i', ack, 12)[0]

    def assert_color(self, mall, row, raw):
        fid, normalized = row['fashion_id'], row['normalized']
        self.assertEqual(mall.store.state.fashion_dyes[fid], dict(flag=1, current=normalized,
            saved=[normalized, *([None] * 15)], history={sha256(raw).hexdigest(): int.from_bytes(raw[-4:], 'big')}))
        outfit = decode_set_wire(bytes.fromhex(mall.store.state.fashion_sets[1]))
        self.assertEqual((outfit['fashion_ids'][0], outfit['dye'][0]), (fid, 1))
        projection = project_role_fashion(mall.store.state)
        self.assertEqual(projection['equip_dyes'], [(16, 1, bytes.fromhex(normalized))])
        avatar = encode_avatar(projection['equipment'], dyes=projection['equip_dyes'])
        self.assertEqual(decode_avatar(avatar)['dyes'], projection['equip_dyes'])

    def test_all_13_sources_both_flags_use_every_direct_reward_save_worn_colors_and_restore_complete_cold_state(self):
        import jingmai_gems as gems
        import native_equipment_growth as growth
        from native_social import _family_contribution
        from static.test_native_select_gifts import request as use_request
        fixture, session, mall, base = self.make_fixture()
        seen, cases = set(), 0
        for box in self.baseline['candidate_ids']:
            for flags in (0, 1):
                with self.subTest(box=box, flags=flags):
                    self.open_source(fixture, session, mall, base, box, flags)
                    dyes = []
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
                            mid, reply_mid = 0x4330, 0x4331
                            raw = self.packet(fixture, mid, struct.pack('>HBHH', slot, 2, item.position, 1))
                            replies = session.handle_request(mid, raw)
                            self.assertEqual(struct.unpack_from('>i', next(p for p in replies if int.from_bytes(p[4:8], 'big') == reply_mid), 12)[0], 0)
                            self.assertEqual(mall.store.state.cultivation['longzhu'], expected['progress'])
                            cost, bound = expected['costs']['silver_total'], before.wallets['bound_silver']
                            wallet = dict(before.wallets, bound_silver=max(0, bound - cost), silver=before.wallets['silver'] - max(0, cost - bound))
                            self.assertEqual(mall.store.state.wallets, wallet)
                        elif tid == 1082002:
                            command = self.baseline['original_shenbing_plans'][str(tid)]['request']
                            expected = session.shenbing.catalog.quote(fixture.role, before.shenbing, command, fixture.wall[0])
                            self.assertEqual(expected['materials'], [dict(template_id=tid, count=1)])
                            mid = REQUEST_MIDS[command['action']]
                            raw = self.packet(fixture, mid, struct.pack('>i', command['value']))
                            replies = session.handle_request(mid, raw)
                            self.assertEqual(struct.unpack_from('>i', next(p for p in replies if int.from_bytes(p[4:8], 'big') == mid + 1), 12)[0], 0)
                            self.assertEqual(mall.store.state.shenbing, expected['target'])
                            self.assertEqual(mall.store.state.wallets, before.wallets)
                        elif tid == 140102:
                            target = before.cultivation['jingmai']['gems'][0]
                            command = dict(action='gem_upgrade', position=target['position'], gems=[], items=[dict(slot=item.position, count=1)])
                            expected = gems.upgrade_quote(dict(fixture.role, inventory=[asdict(i) for i in before.items]), before.cultivation['jingmai'], command, fixture.wall[0])
                            mid = 0x45A7
                            raw = self.packet(fixture, mid, struct.pack('>5H', target['position'], 0, 1, item.position, 1))
                            replies = session.handle_request(mid, raw)
                            self.assertEqual(struct.unpack_from('>i', next(p for p in replies if int.from_bytes(p[4:8], 'big') == 0x45A8), 12)[0], 0)
                            self.assertEqual(mall.store.state.cultivation['jingmai'], expected['progress'])
                            self.assertEqual(mall.store.state.cultivation['jingmai']['gems'][0]['exp'], target['exp'] + self.baseline['original_gems'][str(tid)]['expected']['exp'])
                        elif str(tid) in self.baseline['original_dye_consumers']:
                            row = self.baseline['original_dye_consumers'][str(tid)]
                            self.assertEqual(material_counts(basic_cost(row['fashion_id'], 0, decode_dye(bytes.fromhex(row['wire'])), save=True)), {tid: row['count']})
                            mid, consumed = 0x48A, row['count']
                            raw = self.dye_request(fixture, row)
                            self.assertEqual(self.dye_error(session.handle_request(mid, raw)), 0, fixture.case.events[-2:])
                            self.assertEqual(mall.store.state.wallets, before.wallets)
                            self.assertEqual(mall.store.state.receipts, before.receipts)
                            self.assert_color(mall, row, raw)
                            dyes.append((row, raw))
                        else:
                            fixture.tick += 1
                            mid = 0x3E80
                            raw = use_request(tick=fixture.tick, slot=item.position, actor=fixture.actor, indices=(), amounts=())
                            self.assertEqual(result(session.handle_request(mid, raw)), 0, fixture.case.events[-2:])
                            if tid == 150020:
                                self.assertEqual(mall.store.state.wallets['xiuwei'], before.wallets['xiuwei'] + 100000)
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
                    for row, raw in dyes:
                        self.assert_color(mall, row, raw)
                        saved = mall.store.path.read_bytes()
                        self.assertEqual(self.dye_error(session.handle_request(0x48A, raw)), 0)
                        self.assertEqual(mall.store.path.read_bytes(), saved)
                    cases += 1
        self.assertEqual(cases, 26)
        self.assertEqual(seen, set(self.baseline['direct_reward_ids']))
        session.close()

    def test_both_gift_dyes_shortage_unowned_invalid_color_and_failed_save_keep_complete_state_then_retry(self):
        fixture, session, mall, base = self.make_fixture()
        for box, tid in ((1001447, 2490091), (2400192, 2490092)):
            with self.subTest(box=box, tid=tid):
                row = self.baseline['original_dye_consumers'][str(tid)]
                self.open_source(fixture, session, mall, base, box, 1)
                opened = deepcopy(mall.store.state)
                for failure in ('shortage', 'unowned', 'color'):
                    state = deepcopy(opened)
                    if failure == 'shortage':
                        state.items = [replace(i, count=row['count'] - 1) if i.template_id == tid else i for i in state.items
                                       if i.template_id != tid or row['count'] > 1]
                    elif failure == 'unowned':
                        del state.fashion_owned[row['fashion_id']]
                        state.fashion_sets = {1: build_set_wire([0] * 35).hex()}
                    mall.store._commit(state)
                    mall._restore()
                    before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                    wire = bytes.fromhex(row['wire'])
                    if failure == 'color':
                        wire = struct.pack('>BB4fQi', 1, 1 if tid == 2490091 else 2,
                                           2. if tid == 2490091 else 0., 5., 0., 0., 0, 0)
                    raw = self.dye_request(fixture, row, wire=wire)
                    self.assertLess(self.dye_error(session.handle_request(0x48A, raw)), 0)
                    self.assertEqual(mall.store.state, before)
                    self.assertEqual(mall.store.path.read_bytes(), saved)
                mall.store._commit(deepcopy(opened))
                mall._restore()
                before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                raw = self.dye_request(fixture, row)
                with patch('native_purchase_store.os.replace', side_effect=OSError('phase60 isolated dye save failure')):
                    self.assertLess(self.dye_error(session.handle_request(0x48A, raw)), 0)
                self.assertEqual(mall.store.state, before)
                self.assertEqual(mall.store.path.read_bytes(), saved)
                self.assertEqual(self.dye_error(session.handle_request(0x48A, raw)), 0)
                self.assertEqual(totals(mall.store.state)[tid], totals(opened)[tid] - row['count'])
                self.assert_color(mall, row, raw)
        session.close()


