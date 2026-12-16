"""三种紫色残页混合礼包与原兑换消费者；只使用系统Temp角色。"""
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


class PurpleXinfaBundleTests(unittest.TestCase):
    test_both_failed_saves_roll_back_then_retry = fixed_fixture.FixedBundleTests.test_every_new_source_disk_failure_rolls_back_all_items_wallets_receipt_and_cooldown_then_retries
    test_original_level_batch_slots_and_exact_cooldowns = fixed_fixture.FixedBundleTests.test_new_source_level_batch_bag_slot_boundaries_and_exact_original_cooldown
    test_all_wallet_exact_capacity_and_one_over = fixed_fixture.FixedBundleTests.test_all_new_wallet_exact_capacity_and_overflow_cases_are_atomic
    test_strict_scripts_every_source_reward_lifetime_and_unrelated_guards = growth_fixture.GrowthBundleTests.test_strict_scripts_all_110_source_reward_lifetimes_and_unknown_guards

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads((OUT / 'phase64_purple_xinfa_bundles_baseline_20261201.json').read_bytes())
        cls.rules = load_catalog()
        cls.mall_catalog = MallCatalog()
        cls.rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def setUp(self):
        temp = TemporaryDirectory(prefix='phase64_purple_xinfa_bundles_')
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

    def test_three_rules_nine_original_rows_and_all_3582_previous_rules(self):
        self.assertEqual(len(self.baseline['original_rows']), 9)
        self.assertEqual(len(self.baseline['candidate_ids']), 3)
        for key, expected in self.baseline['expected_rules'].items():
            rule = self.rules['items'][key]
            self.assertEqual({name: rule[name] for name in expected if name != 'wallets'}, {name: value for name, value in expected.items() if name != 'wallets'}, key)
            self.assertEqual(rule['mode'], 'native_simple_rewards')
            self.assertNotIn(key, self.rules['unsupported'])
        for key, expected in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key], sort_keys=True, ensure_ascii=False).encode()).hexdigest(), expected, key)

    def test_all_12_flag_default_single_cases_exact_items_wallets_wire_and_cold_replay(self):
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
        self.assertEqual(cases,12)


class PurpleXinfaBundleSessions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads((OUT / 'phase64_purple_xinfa_bundles_baseline_20261201.json').read_bytes())

    from static import test_phase63_affix_bundles as affix_fixture
    enter = growth_fixture.GrowthBundleSessionTests.enter
    packet = growth_fixture.GrowthBundleSessionTests.packet
    ack = affix_fixture.AffixBundleSessions.ack
    error = affix_fixture.AffixBundleSessions.error
    cold = affix_fixture.AffixBundleSessions.cold
    assert_plan = affix_fixture.AffixBundleSessions.assert_plan
    affix_plan = affix_fixture.AffixBundleSessions.affix_plan
    draw = affix_fixture.AffixBundleSessions.draw
    confirm = affix_fixture.AffixBundleSessions.confirm

    def make_fixture(self):
        from gm_core import execute
        fixture, session, mall, _ = growth_fixture.GrowthBundleSessionTests.make_fixture(self, family=True)
        execute(mall, dict(action='grant', template_id=500010020, count=1, bound=0), '64' * 16)
        execute(mall, dict(action='grant', template_id=6313, count=1, bound=1), '65' * 16)
        fixture.mono[0] += 1
        fixture.use(session, mall, 6313)
        self.assertEqual(mall.store.state.cultivation['xinfa']['bag']['0'], dict(id=510, exp=0, level=0, cycle=0, primary=[0]*8))
        self.assertFalse(any(i.template_id in (6313, 150245) for i in mall.store.state.items))
        session, mall = self.cold(fixture, session, mall)
        return fixture, session, mall, deepcopy(mall.store.state)

    def open_source(self, fixture, session, mall, base, box, flags):
        from gm_core import execute
        mall.store._commit(deepcopy(base))
        mall._restore()
        execute(mall, dict(action='grant', template_id=box, count=1, bound=flags), f'{box * 100 + flags:032x}')
        fixture.mono[0] += 1 + self.baseline['expected_rules'][str(box)]['cooldown_ms'] / 1000
        fixture.use(session, mall, box)

    def exchange_request(self, fixture, *, position=0, item_id=150245, items, sheet_id=0, sheets=(), materials=()):
        def array(rows):
            return struct.pack('>i', len(rows)) + b''.join(struct.pack('>H', n) for _, n in rows) + b''.join(struct.pack('>i', p) for p, _ in rows)
        body = struct.pack('>Hi', position, item_id) + array(items) + struct.pack('>i', sheet_id) + array(sheets) + array(materials)
        return self.packet(fixture, 0x459f, body)

    def exchange(self, fixture, session, mall, *, position=0, selections=None, raw=None):
        from xinfa_protocol import decode_request, exchange_response, bag_update
        before = deepcopy(mall.store.state)
        if raw is None:
            if selections is None:
                page = next(i for i in before.items if i.template_id == 150245)
                selections = [(page.position, 1)]
            raw = self.exchange_request(fixture, position=position, items=selections)
        command = decode_request(0x459f, raw, fixture.actor)
        expected = deepcopy(before)
        total = 0
        for selected in command['items']:
            item, = [i for i in expected.items if i.container == 2 and i.position == selected['position']]
            self.assertEqual(item.template_id, 150245)
            expected.items.remove(item)
            total += selected['count']
            if item.count > selected['count']:
                expected.items.append(replace(item, count=item.count - selected['count']))
        target = expected.cultivation['xinfa']['bag'][str(command['position'])]
        target['peiyang_value'] = target.get('peiyang_value', 0) + total * 10
        response = exchange_response(command['position'], total * 10)
        token = 'cv_' + sha256(session.cultivation.nonce.encode() + bytes([0]) + b'xinfa' + bytes([0]) + raw).hexdigest()
        expected.cultivation_history[token] = dict(system='xinfa', command=command, response=[response.hex()])
        primary = deepcopy(session.profile['primary_cache'])
        replies = session.handle_request(0x459f, raw)
        self.assertEqual(self.ack(replies, 0x45a0), response, fixture.case.events[-2:])
        self.assertIn(bag_update(command['position'], target, 0), replies)
        self.assertEqual(mall.store.state, expected)
        self.assertEqual(session.profile['primary_cache'], primary)
        self.assertEqual(totals(mall.store.state)[150245], totals(before)[150245] - total)
        saved = mall.store.path.read_bytes()
        self.assertEqual(self.ack(session.handle_request(0x459f, raw), 0x45a0), response)
        self.assertEqual(mall.store.state, expected)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        return raw

    def test_three_sources_both_bindings_all_six_consumers_exchange_and_complete_cold_state(self):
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
                        tid = grant['template_id']
                        before = deepcopy(mall.store.state)
                        item = next(i for i in before.items if i.template_id == tid)
                        self.assertEqual(item.flags, 1)
                        fixture.mono[0] += 1
                        if tid == 150245:
                            self.exchange(fixture, session, mall)
                            self.assertEqual(mall.store.state.cultivation['xinfa']['bag']['0']['peiyang_value'], 10)
                        elif tid == 150241:
                            pending, _ = self.draw(fixture, session, mall)
                            session, mall = self.cold(fixture, session, mall)
                            self.confirm(fixture, session, mall, pending)
                        elif tid == 10701023:
                            slot = self.baseline['original_growth_materials'][str(tid)]['nPosArray'][0]
                            command = dict(action='jinggong', slot=slot, material_container=2, material_position=item.position, count=1)
                            plan = growth.quote(dict(fixture.role, inventory=[asdict(i) for i in before.items]), before.cultivation['longzhu'], command, fixture.wall[0])
                            raw = self.packet(fixture, 0x4330, struct.pack('>HBHH', slot, 2, item.position, 1))
                            self.assertEqual(self.error(session.handle_request(0x4330, raw), 0x4331), 0)
                            self.assertEqual(mall.store.state.cultivation['longzhu'], plan['progress'])
                            cost = plan['costs']['silver_total']
                            self.assertEqual(mall.store.state.wallets['bound_silver'], max(0, before.wallets['bound_silver'] - cost))
                            self.assertEqual(mall.store.state.wallets['silver'], before.wallets['silver'] - max(0, cost - before.wallets['bound_silver']))
                        else:
                            raw = fixture.use(session, mall, tid)
                            if tid in (150020, 2500055):
                                self.assertEqual(mall.store.state.wallets['xiuwei'], before.wallets['xiuwei'] + {150020: 100000, 2500055: 500000}[tid])
                            elif tid == 3000008:
                                family = session.social.family_for(fixture.actor)
                                key = f'{family["id"]:016x}'
                                self.assertEqual(_family_contribution(mall.store.state.social, key), _family_contribution(before.social, key) + 50)
                        self.assertEqual(totals(mall.store.state)[tid], totals(before)[tid] - 1)
                        seen.add(tid)
                    session, mall = self.cold(fixture, session, mall)
                    cases += 1
        self.assertEqual(cases, 6)
        self.assertEqual(seen, set(self.baseline['direct_reward_ids']))
        session.close()

    def test_all_12_original_hearts_actual_books_before_and_existing_after_breakthrough(self):
        from gm_core import execute
        fixture, session, mall, _ = self.make_fixture()
        for sid, book in self.baseline['original_books'].items():
            if sid == '510':
                continue
            tid = book['template_id']
            execute(mall, dict(action='grant', template_id=tid, count=1, bound=1), f'{640000 + tid:032x}')
            fixture.mono[0] += 1
            fixture.use(session, mall, tid)
        self.assertEqual({r['id'] for r in mall.store.state.cultivation['xinfa']['bag'].values()}, set(map(int, self.baseline['original_books'])))
        for number in range(3):
            execute(mall, dict(action='grant', template_id=1001223, count=1, bound=number % 2), f'{64000000 + number:032x}')
            fixture.mono[0] += 1 + self.baseline['expected_rules']['1001223']['cooldown_ms'] / 1000
            fixture.use(session, mall, 1001223)
        self.assertEqual(totals(mall.store.state)[150245], 30)
        session, mall = self.cold(fixture, session, mall)
        for position in range(12):
            self.exchange(fixture, session, mall, position=position)
        self.assertTrue(all(r['cycle'] == 0 and r['peiyang_value'] == 10 for r in mall.store.state.cultivation['xinfa']['bag'].values()))
        session, mall = self.cold(fixture, session, mall)
        # 已有突破进度夹具；本测试不声称执行了突破。
        state = deepcopy(mall.store.state)
        for row in state.cultivation['xinfa']['bag'].values():
            row['cycle'] = 1
        mall.store._commit(state)
        mall._restore()
        session, mall = self.cold(fixture, session, mall)
        for position in range(12):
            self.exchange(fixture, session, mall, position=position)
        self.assertEqual(totals(mall.store.state)[150245], 6)
        self.assertTrue(all(r['cycle'] == 1 and r['peiyang_value'] == 20 for r in mall.store.state.cultivation['xinfa']['bag'].values()))
        session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_each_source_invalid_targets_slots_counts_duplicates_and_special_arrays_are_atomic(self):
        fixture, session, mall, base = self.make_fixture()
        for box in self.baseline['candidate_ids']:
            self.open_source(fixture, session, mall, base, box, 1)
            session, mall = self.cold(fixture, session, mall)
            page = next(i for i in mall.store.state.items if i.template_id == 150245)
            cases = [dict(position=99), dict(item_id=150241), dict(items=[]),
                *[dict(items=[(p, 1)]) for p in (-1, 764, 763)],
                *[dict(items=[(page.position, n)]) for n in (0, page.count + 1, 65535)],
                dict(items=[(page.position, 1)] * 2), dict(sheet_id=150245),
                dict(sheets=[(page.position, 1)]), dict(materials=[(page.position, 1)])]
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            for changes in cases:
                with self.subTest(box=box, changes=changes):
                    raw = self.exchange_request(fixture, **(dict(items=[(page.position, 1)]) | changes))
                    self.assertLess(self.error(session.handle_request(0x459f, raw), 0x45a0), 0)
                    self.assertEqual(mall.store.state, before)
                    self.assertEqual(mall.store.path.read_bytes(), saved)
            raw = self.exchange_request(fixture, items=[(page.position, 1)])
            for malformed in (raw[:-1], raw + b'\0', raw[:16] + (fixture.actor + 1).to_bytes(8, 'big') + raw[24:]):
                self.assertEqual(session.handle_request(0x459f, malformed), [])
                self.assertEqual(mall.store.state, before)
                self.assertEqual(mall.store.path.read_bytes(), saved)
        session.close()

    def test_actual_owned_heart_outside_original_twelve_rejects_without_consuming(self):
        from gm_core import execute
        from xinfa_items import book_rules
        fixture, session, mall, base = self.make_fixture()
        self.open_source(fixture, session, mall, base, 1001223, 1)
        tid, rule = next((tid, rule) for tid, rule in book_rules().items() if str(rule['xinfa_id']) not in self.baseline['original_books'])
        execute(mall, dict(action='grant', template_id=tid, count=1, bound=1), '66' * 16)
        fixture.mono[0] += 1
        fixture.use(session, mall, tid)
        session, mall = self.cold(fixture, session, mall)
        target, = [int(p) for p, r in mall.store.state.cultivation['xinfa']['bag'].items() if r['id'] == rule['xinfa_id']]
        page = next(i for i in mall.store.state.items if i.template_id == 150245)
        raw = self.exchange_request(fixture, position=target, items=[(page.position, 1)])
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        self.assertLess(self.error(session.handle_request(0x459f, raw), 0x45a0), 0)
        self.assertEqual(mall.store.state, before)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        session.close()

    def test_each_source_write_failure_preserves_all_then_same_bytes_retry_once_and_cold(self):
        fixture, session, mall, base = self.make_fixture()
        for box in self.baseline['candidate_ids']:
            self.open_source(fixture, session, mall, base, box, 1)
            session, mall = self.cold(fixture, session, mall)
            page = next(i for i in mall.store.state.items if i.template_id == 150245)
            raw = self.exchange_request(fixture, items=[(page.position, 1)])
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            with patch('native_purchase_store.os.replace', side_effect=OSError('phase64 isolated exchange write failure')):
                replies = session.handle_request(0x459f, raw)
            self.assertLess(self.error(replies, 0x45a0), 0)
            self.assertFalse(any(int.from_bytes(p[4:8], 'big') == 0x459a for p in replies))
            self.assertEqual(mall.store.state, before)
            self.assertEqual(mall.store.path.read_bytes(), saved)
            self.exchange(fixture, session, mall, raw=raw)
            session, mall = self.cold(fixture, session, mall)
        session.close()

    def test_exact_potential_cap_and_one_over_each_source_preserve_original_fields(self):
        fixture, session, mall, base = self.make_fixture()
        for box in self.baseline['candidate_ids']:
            for extra in (0, 1):
                with self.subTest(box=box, extra=extra):
                    self.open_source(fixture, session, mall, base, box, 1)
                    state = deepcopy(mall.store.state)
                    state.cultivation['xinfa']['bag']['0']['peiyang_value'] = 2**31 - 1 - 10 + extra
                    mall.store._commit(state)
                    mall._restore()
                    session, mall = self.cold(fixture, session, mall)
                    if extra:
                        page = next(i for i in mall.store.state.items if i.template_id == 150245)
                        raw = self.exchange_request(fixture, items=[(page.position, 1)])
                        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                        self.assertLess(self.error(session.handle_request(0x459f, raw), 0x45a0), 0)
                        self.assertEqual(mall.store.state, before)
                        self.assertEqual(mall.store.path.read_bytes(), saved)
                    else:
                        self.exchange(fixture, session, mall)
                        self.assertEqual(mall.store.state.cultivation['xinfa']['bag']['0']['peiyang_value'], 2**31 - 1)
        session.close()

    def test_exact_two_selected_guids_array_order_mixed_binding_and_unselected_stack(self):
        fixture, session, mall, base = self.make_fixture()
        self.open_source(fixture, session, mall, base, 1001223, 0)
        state = deepcopy(mall.store.state)
        page = next(i for i in state.items if i.template_id == 150245)
        # 拆分已开盒的10张纸作为选槽夹具，不增加奖励总量。
        state.items.remove(page)
        free = [p for p in range(state.bag_slots) if p not in {i.position for i in state.items}]
        split = [replace(page, guid=state.next_guid + n, position=free[n], count=c, flags=n % 2) for n, c in enumerate((3, 4, 3))]
        state.next_guid += 3
        state.items.extend(split)
        mall.store._commit(state)
        mall._restore()
        session, mall = self.cold(fixture, session, mall)
        self.exchange(fixture, session, mall, selections=[(split[1].position, 2), (split[0].position, 1)])
        self.assertIn(split[2], mall.store.state.items)
        self.assertEqual(totals(mall.store.state)[150245], 7)
        session, mall = self.cold(fixture, session, mall)
        session.close()


if __name__ == '__main__':
    unittest.main()

