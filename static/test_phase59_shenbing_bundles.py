"""13种神兵礼包与原材料消费者；只使用系统Temp角色。"""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
import math
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from gift_catalog import load_catalog
from money_protocol import build_money_sync
from native_mall_catalog import MallCatalog
from native_shenbing_catalog import ShenbingCatalog, REQUEST_MIDS
from shenbing_state import decode_progress
from static import test_phase51_gender_gifts as gender_fixture
from static import test_phase56_fixed_bundles as fixed_fixture
from static import test_phase58_growth_bundles as growth_fixture
from static.test_phase49_original_fixed_bindings import request, result
from static.test_phase57_craft_bundles import totals

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127'
MONEY = fixed_fixture.MONEY


class ShenbingBundleTests(unittest.TestCase):
    test_all_13_failed_saves_roll_back_then_retry = fixed_fixture.FixedBundleTests.test_every_new_source_disk_failure_rolls_back_all_items_wallets_receipt_and_cooldown_then_retries
    test_original_level_batch_slots_and_exact_cooldowns = fixed_fixture.FixedBundleTests.test_new_source_level_batch_bag_slot_boundaries_and_exact_original_cooldown
    test_all_wallet_exact_capacity_and_one_over = fixed_fixture.FixedBundleTests.test_all_new_wallet_exact_capacity_and_overflow_cases_are_atomic
    test_strict_scripts_every_source_reward_lifetime_and_unrelated_guards = growth_fixture.GrowthBundleTests.test_strict_scripts_all_110_source_reward_lifetimes_and_unknown_guards

    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads((OUT / 'phase59_shenbing_bundles_baseline_20261201.json').read_bytes())
        cls.rules = load_catalog()
        cls.mall_catalog = MallCatalog()
        cls.rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def setUp(self):
        temp = TemporaryDirectory(prefix='phase59_shenbing_bundles_')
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

    def test_13_rules_38_original_rows_and_all_3536_previous_rules(self):
        self.assertEqual(len(self.baseline['original_rows']), 38)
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


class ShenbingBundleSessions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads((OUT / 'phase59_shenbing_bundles_baseline_20261201.json').read_bytes())
        cls.catalog = ShenbingCatalog()

    def enter(self, fixture):
        session, mall = fixture.enter()
        session.shenbing.wall_clock = lambda: fixture.wall[0]
        return session, mall

    def make_fixture(self):
        from static.test_phase54_mixed_gender_gift import MixedGenderConsumers
        fixture = MixedGenderConsumers()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        session, mall = self.enter(fixture)
        state = deepcopy(mall.store.state)
        state.wallets.update(silver=1000000000, bound_silver=0, shenbing_soul=10000)
        mall.store._commit(state)
        mall._restore()
        session.close()
        session, mall = self.enter(fixture)
        return fixture, session, mall, deepcopy(mall.store.state)

    def source_plans(self, box):
        seen, plans = set(), []
        for grant in self.baseline['expected_rules'][str(box)]['grants']:
            if grant['template_id'] == 18041116:
                continue
            record = self.baseline['original_shenbing_plans'][str(grant['template_id'])]
            key = tuple(record['request'].values())
            if key not in seen:
                plans.append(record)
                seen.add(key)
        return plans

    def prepare_source(self, fixture, session, mall, base, box, flags, count):
        from gm_core import execute
        state = deepcopy(base)
        for record in self.source_plans(box):
            for sid, row in decode_progress(record['progress'])['rows'].items():
                state.shenbing['rows'][sid] = row
        mall.store._commit(state)
        mall._restore()
        session.close()
        session, mall = self.enter(fixture)
        execute(mall, dict(action='grant', template_id=box, count=count, bound=flags), f'{box * 10 + flags:032x}')
        for _ in range(count):
            fixture.mono[0] += 1 + self.baseline['expected_rules'][str(box)]['cooldown_ms'] / 1000
            fixture.use(session, mall, box)
        return session, mall

    def packet(self, fixture, command):
        from static.test_native_shenbing import req
        fixture.tick += 1
        mid = REQUEST_MIDS[command['action']]
        return mid, req(mid, command['value'], tick=fixture.tick, actor=fixture.actor)

    def ack(self, packets, mid):
        return next(p for p in packets if int.from_bytes(p[4:8], 'big') == mid + 1)

    def test_every_source_both_bindings_uses_all_24_materials_and_all_three_child_choices_then_cold_loads(self):
        from static.test_native_select_gifts import request as select_request
        fixture, session, mall, base = self.make_fixture()
        seen, choices, cases = set(), set(), 0
        for box in self.baseline['candidate_ids']:
            rule = self.baseline['expected_rules'][str(box)]
            needed = Counter()
            for record in self.source_plans(box):
                needed.update({g['template_id']: g['count'] for g in record['plan']['materials']})
            supplies = {g['template_id']: g['count'] for g in rule['grants']}
            self.assertLessEqual(set(needed), set(supplies))
            quantity = max(math.ceil(count / supplies[tid]) for tid, count in needed.items())
            for flags in (0, 1):
                with self.subTest(box=box, flags=flags, source_quantity=quantity):
                    session, mall = self.prepare_source(fixture, session, mall, base, box, flags, quantity)
                    for record in self.source_plans(box):
                        before = deepcopy(mall.store.state)
                        expected = self.catalog.quote(fixture.role, before.shenbing, record['request'], fixture.wall[0])
                        self.assertEqual(expected['materials'], record['plan']['materials'])
                        self.assertEqual(expected['costs'], record['plan']['costs'])
                        mid, raw = self.packet(fixture, record['request'])
                        replies = session.handle_request(mid, raw)
                        self.assertEqual(struct.unpack_from('>i', self.ack(replies, mid), 12)[0], 0, fixture.case.events[-2:])
                        self.assertEqual(mall.store.state.shenbing, expected['target'])
                        remaining = totals(before)
                        for material in expected['materials']:
                            remaining[material['template_id']] -= material['count']
                            seen.add(material['template_id'])
                        self.assertEqual(+totals(mall.store.state), +remaining)
                        self.assertTrue(all(i.flags == 1 for i in mall.store.state.items if i.template_id in supplies))
                        costs, wallet = expected['costs'], dict(before.wallets)
                        bound_cost = min(wallet['bound_silver'], costs['silver_total'])
                        wallet['bound_silver'] -= bound_cost
                        wallet['silver'] -= costs['silver_total'] - bound_cost
                        wallet['shenbing_soul'] -= costs['shenbing_soul']
                        self.assertEqual(mall.store.state.wallets, wallet)
                        for name, value in vars(before).items():
                            if name not in {'items', 'wallets', 'shenbing', 'shenbing_history', 'powers'}:
                                if name == 'achievements' and costs['silver_total'] > bound_cost:
                                    value = deepcopy(value)
                                    value['counters']['256'] = value['counters'].get('256', 0) + costs['silver_total'] - bound_cost
                                self.assertEqual(getattr(mall.store.state, name), value, name)
                        saved = mall.store.path.read_bytes()
                        self.assertEqual(struct.unpack_from('>i', self.ack(session.handle_request(mid, raw), mid), 12)[0], 0)
                        self.assertEqual(mall.store.path.read_bytes(), saved)
                    if 18041116 in supplies:
                        child = session.gifts.catalog['items']['18041116']
                        for choice in child['choices']:
                            before = deepcopy(mall.store.state)
                            item = next(i for i in before.items if i.template_id == 18041116)
                            fixture.tick += 1
                            fixture.mono[0] += 1
                            raw = select_request(tick=fixture.tick, slot=item.position, actor=fixture.actor,
                                                 indices=(choice['index'],), amounts=(1,))
                            self.assertEqual(result(session.handle_request(0x3E80, raw)), 0, fixture.case.events[-2:])
                            expected_items = totals(before)
                            expected_items[18041116] -= 1
                            expected_items.update({g['template_id']: g['count'] for g in choice['grants']})
                            self.assertEqual(+totals(mall.store.state), +expected_items)
                            choices.add(choice['index'])
                        seen.add(18041116)
                    complete = deepcopy(mall.store.state)
                    complete.items.sort(key=lambda i: i.position)
                    complete.gift_ready_at = {tid: deadline for tid, deadline in complete.gift_ready_at.items() if deadline > fixture.mono[0]}
                    session.close()
                    session, mall = self.enter(fixture)
                    self.assertEqual(mall.store.state, complete)
                    cases += 1
        self.assertEqual(cases, 26)
        self.assertEqual(seen, set(self.baseline['direct_reward_ids']))
        self.assertEqual(choices, {0, 1, 2})
        session.close()

    def test_gift_material_money_soul_parent_and_chapter_guards_save_failure_and_same_request_retry(self):
        from dataclasses import replace
        fixture, session, mall, base = self.make_fixture()
        session, mall = self.prepare_source(fixture, session, mall, base, 3000342, 1, 10)
        opened = deepcopy(mall.store.state)
        command = self.baseline['original_shenbing_plans']['1082001']['request']
        for failure in ('material', 'silver', 'soul', 'parent'):
            with self.subTest(failure=failure):
                changed = deepcopy(opened)
                if failure == 'material':
                    changed.items = [replace(i, count=9) if i.template_id == 1082001 else i for i in changed.items]
                elif failure == 'silver':
                    changed.wallets.update(silver=0, bound_silver=0)
                elif failure == 'soul':
                    changed.wallets['shenbing_soul'] = 4
                else:
                    changed.shenbing['rows'].clear()
                mall.store._commit(changed)
                mall._restore()
                before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                mid, raw = self.packet(fixture, command)
                self.assertLess(struct.unpack_from('>i', self.ack(session.handle_request(mid, raw), mid), 12)[0], 0)
                self.assertEqual(mall.store.state, before)
                self.assertEqual(mall.store.path.read_bytes(), saved)
        session, mall = self.prepare_source(fixture, session, mall, base, 20261029, 1, 10)
        opened = deepcopy(mall.store.state)
        command = self.baseline['original_shenbing_plans']['1082003']['request']
        changed = deepcopy(opened)
        changed.shenbing['rows'][13]['zhiliao'].clear()
        mall.store._commit(changed)
        mall._restore()
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        mid, raw = self.packet(fixture, command)
        self.assertLess(struct.unpack_from('>i', self.ack(session.handle_request(mid, raw), mid), 12)[0], 0)
        self.assertEqual(mall.store.state, before)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        mall.store._commit(opened)
        mall._restore()
        before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
        with patch('native_purchase_store.os.replace', side_effect=OSError('phase59 isolated save failure')):
            with self.assertRaises(OSError):
                session.handle_request(mid, raw)
        self.assertEqual(mall.store.state, before)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        self.assertEqual(struct.unpack_from('>i', self.ack(session.handle_request(mid, raw), mid), 12)[0], 0, fixture.case.events[-2:])
        self.assertEqual(mall.store.state.shenbing['rows'][13]['level'], 4)
        self.assertEqual(totals(mall.store.state)[1082003], 0)
        saved = mall.store.path.read_bytes()
        session.handle_request(mid, raw)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        session.close()


