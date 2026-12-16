"""四种炼武残页混合礼包与原兑换消费者；只使用系统Temp角色。"""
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


class LianwuBundleTests(unittest.TestCase):
    test_both_failed_saves_roll_back_then_retry = fixed_fixture.FixedBundleTests.test_every_new_source_disk_failure_rolls_back_all_items_wallets_receipt_and_cooldown_then_retries
    test_original_level_batch_slots_and_exact_cooldowns = fixed_fixture.FixedBundleTests.test_new_source_level_batch_bag_slot_boundaries_and_exact_original_cooldown
    test_all_wallet_exact_capacity_and_one_over = fixed_fixture.FixedBundleTests.test_all_new_wallet_exact_capacity_and_overflow_cases_are_atomic
    test_strict_scripts_every_source_reward_lifetime_and_unrelated_guards = growth_fixture.GrowthBundleTests.test_strict_scripts_all_110_source_reward_lifetimes_and_unknown_guards

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads((OUT / 'phase66_lianwu_bundles_baseline_20261201.json').read_bytes())
        cls.rules = load_catalog()
        cls.mall_catalog = MallCatalog()
        cls.rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def setUp(self):
        temp = TemporaryDirectory(prefix='phase66_lianwu_bundles_')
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

    def test_four_rules_seven_original_rows_and_all_3596_previous_rules(self):
        self.assertEqual(len(self.baseline['original_rows']), 7)
        self.assertEqual(len(self.baseline['candidate_ids']), 4)
        for key, expected in self.baseline['expected_rules'].items():
            rule = self.rules['items'][key]
            self.assertEqual({name: rule[name] for name in expected if name != 'wallets'}, {name: value for name, value in expected.items() if name != 'wallets'}, key)
            self.assertEqual(rule['mode'], 'native_simple_rewards')
            self.assertNotIn(key, self.rules['unsupported'])
        for key, expected in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key], sort_keys=True, ensure_ascii=False).encode()).hexdigest(), expected, key)

    def test_all_16_flag_default_single_cases_exact_items_wallets_wire_and_cold_replay(self):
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
        self.assertEqual(cases,16)


class LianwuBundleSessions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads((OUT / 'phase66_lianwu_bundles_baseline_20261201.json').read_bytes())

    from static import test_phase64_purple_xinfa_bundles as purple_fixture
    enter = growth_fixture.GrowthBundleSessionTests.enter
    packet = growth_fixture.GrowthBundleSessionTests.packet
    ack = purple_fixture.PurpleXinfaBundleSessions.ack
    error = purple_fixture.PurpleXinfaBundleSessions.error
    cold = purple_fixture.PurpleXinfaBundleSessions.cold
    open_source = purple_fixture.PurpleXinfaBundleSessions.open_source
    exchange_request = purple_fixture.PurpleXinfaBundleSessions.exchange_request

    def make_fixture(self):
        from gm_core import execute
        fixture, session, mall, _ = growth_fixture.GrowthBundleSessionTests.make_fixture(self)
        for book in [*[r['template_id'] for r in self.baseline['original_books'].values()], 6313]:
            execute(mall, dict(action='grant', template_id=book, count=1, bound=1), f'{660000 + book:032x}')
            fixture.mono[0] += 1
            fixture.use(session, mall, book)
        self.assertEqual({r['id'] for r in mall.store.state.cultivation['xinfa']['bag'].values()}, {510, 516, 517, 518, 519, 520})
        self.assertFalse(any(i.template_id in (150020, 150261, 10701019) for i in mall.store.state.items))
        session, mall = self.cold(fixture, session, mall)
        return fixture, session, mall, deepcopy(mall.store.state)

    def heart_position(self, mall, heart):
        position, = [int(p) for p, row in mall.store.state.cultivation['xinfa']['bag'].items() if row['id'] == heart]
        return position

    def test_four_sources_both_bindings_both_cycles_all_five_hearts_and_three_consumers(self):
        import native_equipment_growth as growth
        fixture, session, mall, base = self.make_fixture()
        seen, covered, cases = set(), set(), 0
        for cycle in (0, 1):
            for number, box in enumerate(self.baseline['candidate_ids']):
                for flags in (0, 1):
                    heart = 516 + (number * 2 + flags) % 5
                    with self.subTest(cycle=cycle, box=box, flags=flags, heart=heart):
                        start = deepcopy(base)
                        # cycle1为明确已有突破进度夹具；本测试不执行突破。
                        for row in start.cultivation['xinfa']['bag'].values():
                            if row['id'] in range(516, 521):
                                row['cycle'] = cycle
                        self.open_source(fixture, session, mall, start, box, flags)
                        session, mall = self.cold(fixture, session, mall)
                        for grant in self.baseline['expected_rules'][str(box)]['grants']:
                            tid = grant['template_id']
                            before = deepcopy(mall.store.state)
                            item = next(i for i in before.items if i.template_id == tid)
                            self.assertEqual(item.flags, 1)
                            fixture.mono[0] += 1
                            if tid == 150261:
                                position = self.heart_position(mall, heart)
                                self.exchange(fixture, session, mall, position=position)
                                target = mall.store.state.cultivation['xinfa']['bag'][str(position)]
                                self.assertEqual((target['cycle'], target['peiyang_value']), (cycle, 1))
                                covered.add((cycle, heart))
                            else:
                                if tid == 10701019:
                                    slot = self.baseline['original_growth_materials'][str(tid)]['nPosArray'][0]
                                    command = dict(action='jinggong', slot=slot, material_container=2, material_position=item.position, count=1)
                                    plan = growth.quote(dict(fixture.role, inventory=[asdict(i) for i in before.items]), before.cultivation['longzhu'], command, fixture.wall[0])
                                    mid = 0x4330
                                    raw = self.packet(fixture, mid, struct.pack('>HBHH', slot, 2, item.position, 1))
                                    self.assertEqual(self.error(session.handle_request(mid, raw), 0x4331), 0)
                                    self.assertEqual(mall.store.state.cultivation['longzhu'], plan['progress'])
                                    cost = plan['costs']['silver_total']
                                    self.assertEqual(mall.store.state.wallets['bound_silver'], max(0, before.wallets['bound_silver'] - cost))
                                    self.assertEqual(mall.store.state.wallets['silver'], before.wallets['silver'] - max(0, cost - before.wallets['bound_silver']))
                                else:
                                    self.assertEqual(tid, 150020)
                                    mid, raw = 0x3E80, fixture.use(session, mall, tid)
                                    self.assertEqual(mall.store.state.wallets['xiuwei'], before.wallets['xiuwei'] + 100000)
                                saved, state = mall.store.path.read_bytes(), deepcopy(mall.store.state)
                                session.handle_request(mid, raw)
                                self.assertEqual(mall.store.state, state)
                                self.assertEqual(mall.store.path.read_bytes(), saved)
                            self.assertEqual(totals(mall.store.state)[tid], totals(before)[tid] - 1)
                            seen.add(tid)
                        session, mall = self.cold(fixture, session, mall)
                        cases += 1
        self.assertEqual(cases, 16)
        self.assertEqual(seen, set(self.baseline['direct_reward_ids']))
        self.assertEqual(covered, {(cycle, heart) for cycle in (0, 1) for heart in range(516, 521)})
        session.close()

    def test_all_four_sources_wrong_owned_heart_unowned_item_slot_count_duplicate_special_reject(self):
        fixture, session, mall, base = self.make_fixture()
        for box in self.baseline['candidate_ids']:
            self.open_source(fixture, session, mall, base, box, 1)
            session, mall = self.cold(fixture, session, mall)
            position = self.heart_position(mall, 516)
            page = next(i for i in mall.store.state.items if i.template_id == 150261)
            wrong = next(i for i in mall.store.state.items if i.template_id == 10701019)
            cases = [dict(position=self.heart_position(mall, 510)), dict(position=99), dict(item_id=150245),
                dict(items=[(wrong.position, 1)]), dict(items=[]), dict(items=[(764, 1)]),
                dict(items=[(page.position, 0)]), dict(items=[(page.position, page.count + 1)]),
                dict(items=[(page.position, 1)] * 2), dict(sheet_id=150261),
                dict(sheets=[(page.position, 1)]), dict(materials=[(page.position, 1)])]
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            for changes in cases:
                with self.subTest(box=box, changes=changes):
                    raw = self.exchange_request(fixture, **(dict(item_id=150261, position=position, items=[(page.position, 1)]) | changes))
                    self.assertLess(self.error(session.handle_request(0x459f, raw), 0x45a0), 0)
                    self.assertEqual(mall.store.state, before)
                    self.assertEqual(mall.store.path.read_bytes(), saved)
        session.close()

    def test_all_four_sources_exchange_failed_save_same_bytes_retry_once_and_cold(self):
        fixture, session, mall, base = self.make_fixture()
        for number, box in enumerate(self.baseline['candidate_ids']):
            self.open_source(fixture, session, mall, base, box, 1)
            session, mall = self.cold(fixture, session, mall)
            position = self.heart_position(mall, 516 + number)
            page = next(i for i in mall.store.state.items if i.template_id == 150261)
            raw = self.exchange_request(fixture, item_id=150261, position=position, items=[(page.position, 1)])
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            with patch('native_purchase_store.os.replace', side_effect=OSError('phase66 isolated exchange write failure')):
                replies = session.handle_request(0x459f, raw)
            self.assertLess(self.error(replies, 0x45a0), 0)
            self.assertFalse(any(int.from_bytes(p[4:8], 'big') == 0x459a for p in replies))
            self.assertEqual(mall.store.state, before)
            self.assertEqual(mall.store.path.read_bytes(), saved)
            self.exchange(fixture, session, mall, position=position, raw=raw)
            session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_all_five_hearts_both_cycles_exact_one_point_cap_and_one_over(self):
        fixture, session, mall, base = self.make_fixture()
        cases = 0
        for heart in range(516, 521):
            for cycle in (0, 1):
                for extra in (0, 1):
                    with self.subTest(heart=heart, cycle=cycle, extra=extra):
                        self.open_source(fixture, session, mall, base, 1400098, 1)
                        position = self.heart_position(mall, heart)
                        page = next(i for i in mall.store.state.items if i.template_id == 150261)
                        state = deepcopy(mall.store.state)
                        state.cultivation['xinfa']['bag'][str(position)].update(cycle=cycle, peiyang_value=2**31 - 2 + extra)
                        mall.store._commit(state)
                        mall._restore()
                        session, mall = self.cold(fixture, session, mall)
                        if extra:
                            raw = self.exchange_request(fixture, item_id=150261, position=position, items=[(page.position, 1)])
                            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                            self.assertLess(self.error(session.handle_request(0x459f, raw), 0x45a0), 0)
                            self.assertEqual(mall.store.state, before)
                            self.assertEqual(mall.store.path.read_bytes(), saved)
                        else:
                            self.exchange(fixture, session, mall, position=position)
                            self.assertEqual(mall.store.state.cultivation['xinfa']['bag'][str(position)]['peiyang_value'], 2**31 - 1)
                        cases += 1
        self.assertEqual(cases, 20)
        session.close()

    def test_three_actual_gifts_two_then_one_paper_are_two_then_three_potential(self):
        from gm_core import execute
        fixture, session, mall, _ = self.make_fixture()
        for number in range(3):
            execute(mall, dict(action='grant', template_id=1400098, count=1, bound=number % 2), f'{66000000 + number:032x}')
            fixture.mono[0] += 1 + self.baseline['expected_rules']['1400098']['cooldown_ms'] / 1000
            fixture.use(session, mall, 1400098)
        self.assertEqual(totals(mall.store.state)[150261], 3)
        session, mall = self.cold(fixture, session, mall)
        page, = [i for i in mall.store.state.items if i.template_id == 150261]
        position = self.heart_position(mall, 518)
        self.exchange(fixture, session, mall, position=position, selections=[(page.position, 2)])
        remainder, = [i for i in mall.store.state.items if i.template_id == 150261]
        self.assertEqual(remainder, replace(page, count=1))
        self.assertEqual(mall.store.state.cultivation['xinfa']['bag'][str(position)]['peiyang_value'], 2)
        session, mall = self.cold(fixture, session, mall)
        self.exchange(fixture, session, mall, position=position)
        self.assertEqual(totals(mall.store.state)[150261], 0)
        self.assertEqual(mall.store.state.cultivation['xinfa']['bag'][str(position)]['peiyang_value'], 3)
        session, mall = self.cold(fixture, session, mall)
        session.close()


    def exchange(self, fixture, session, mall, *, item_id=150261, position=0, selections=None, raw=None):
        from xinfa_protocol import decode_request, exchange_response, bag_update
        before = deepcopy(mall.store.state)
        if raw is None:
            if selections is None:
                page = next(i for i in before.items if i.template_id == item_id)
                selections = [(page.position, 1)]
            raw = self.exchange_request(fixture, position=position, item_id=item_id, items=selections)
        command = decode_request(0x459f, raw, fixture.actor)
        expected = deepcopy(before)
        total = 0
        for selected in command['items']:
            item, = [i for i in expected.items if i.container == 2 and i.position == selected['position']]
            self.assertEqual(item.template_id, item_id)
            expected.items.remove(item)
            total += selected['count']
            if item.count > selected['count']:
                expected.items.append(replace(item, count=item.count - selected['count']))
        target = expected.cultivation['xinfa']['bag'][str(command['position'])]
        target['peiyang_value'] = target.get('peiyang_value', 0) + total
        response = exchange_response(command['position'], total)
        token = 'cv_' + sha256(session.cultivation.nonce.encode() + bytes([0]) + b'xinfa' + bytes([0]) + raw).hexdigest()
        expected.cultivation_history[token] = dict(system='xinfa', command=command, response=[response.hex()])
        primary = deepcopy(session.profile['primary_cache'])
        replies = session.handle_request(0x459f, raw)
        self.assertEqual(self.ack(replies, 0x45a0), response, fixture.case.events[-2:])
        self.assertIn(bag_update(command['position'], target, 0), replies)
        self.assertEqual(mall.store.state, expected)
        self.assertEqual(session.profile['primary_cache'], primary)
        self.assertEqual(totals(mall.store.state)[item_id], totals(before)[item_id] - total)
        saved = mall.store.path.read_bytes()
        self.assertEqual(self.ack(session.handle_request(0x459f, raw), 0x45a0), response)
        self.assertEqual(mall.store.state, expected)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        return raw


if __name__ == '__main__':
    unittest.main()
