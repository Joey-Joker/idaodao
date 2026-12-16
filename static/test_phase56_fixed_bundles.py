"""22种固定礼包与原200级银两上限；全部角色保存在系统Temp。"""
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
from gift_simple_rules import compile_simple,apply_simple_rules,unbound_silver_limits
from native_items import NormalItem
from native_mall_catalog import MallCatalog
from native_purchase_store import MAX_MONEY
from money_protocol import build_money_sync
from static import test_phase51_gender_gifts as gender_fixture
from static.test_phase49_original_fixed_bindings import request,result

ROOT=Path(__file__).resolve().parents[1]
MONEY={0:('silver',0),1:('bound_silver',1),2:('bound_points',2),13:('shenbing_soul',13)}


class FixedBundleTests(unittest.TestCase):
    connect=gender_fixture.GenderGiftCompletionTests.connect

    @classmethod
    def setUpClass(cls):
        cls.baseline=json.loads((ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase56_fixed_bundles_baseline_20261130.json').read_bytes())
        cls.rules=load_catalog();cls.mall_catalog=MallCatalog()
        cls.rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.policies=json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
        cls.limits=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']

    def setUp(self):
        temp=TemporaryDirectory(prefix='phase56_fixed_bundles_');self.addCleanup(temp.cleanup)
        self.root=Path(temp.name);self.mono=[100.];self.wall=[1796011200.];self.events=[]

    def test_22_rules_match_41_original_rows_and_all_3416_previous_rule_hashes(self):
        self.assertEqual(len(self.baseline['original_rows']),41)
        for key,expected in self.baseline['expected_rules'].items():
            rule=self.rules['items'][key]
            for name in ('script','grants','batch_max','min_level','max_level','binding','cooldown_ms'):
                self.assertEqual(rule[name],expected[name],(key,name))
            self.assertEqual(rule['mode'],'native_simple_rewards')
            self.assertEqual(rule['wallet_grants'],[dict(currency=MONEY[r['money_type']][0],count=r['count']) for r in expected['wallets']])
        for key,value in self.baseline['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),value,key)
        self.assertEqual(tuple(self.baseline['silver_limits']),unbound_silver_limits())

    def test_all_92_flag_default_single_and_original_max_batch_cases_exact_items_money_metadata_and_cold_replay(self):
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
        self.assertEqual(cases,92)

    def test_every_new_source_disk_failure_rolls_back_all_items_wallets_receipt_and_cooldown_then_retries(self):
        for box in self.baseline['candidate_ids']:
            mall,gifts,_=self.connect(box,label=str(box));mall.persist()
            before=deepcopy(mall.store.state);saved=mall.store.path.read_bytes();raw=request()
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase56 isolated write failure')):
                self.assertLess(result(packets:=gifts.handle_request(0x3E80,raw)),0)
                self.assertEqual([int.from_bytes(p[4:8],'big') for p in packets],[0x3E81])
            self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
            self.assertEqual(result(gifts.handle_request(0x3E80,raw)),0,self.events[-1:])
            saved=mall.store.path.read_bytes();self.assertEqual(result(gifts.handle_request(0x3E80,raw)),0)
            self.assertEqual(mall.store.path.read_bytes(),saved)

    def test_all_new_wallet_exact_capacity_and_overflow_cases_are_atomic(self):
        cases=0
        for key,rule in self.baseline['expected_rules'].items():
            amounts=Counter()
            for reward in rule['wallets']:amounts[MONEY[reward['money_type']][0]]+=reward['count']
            for currency,credit in amounts.items():
                maximum={'silver':self.baseline['silver_limits'][149],'bound_silver':500000000000,'bound_points':MAX_MONEY,'shenbing_soul':10000000}[currency]
                for delta in (0,1):
                    mall,gifts,_=self.connect(int(key),label=f'{key}-{currency}-{delta}')
                    state=deepcopy(mall.store.state);state.wallets[currency]=maximum-credit+delta;mall.store._commit(state);mall._restore()
                    before=deepcopy(mall.store.state);saved=mall.store.path.read_bytes();err=result(gifts.handle_request(0x3E80,request()))
                    if delta:
                        self.assertLess(err,0);self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
                    else:self.assertEqual(err,0);self.assertEqual(mall.store.state.wallets[currency],maximum)
                    cases+=1
        self.assertEqual(cases,2*sum(len({r['money_type'] for r in rule['wallets']}) for rule in self.baseline['expected_rules'].values()))

    def test_all_200_levels_two_legacy_sources_at_cap_and_one_over_reject_without_consumption(self):
        cases=0
        for box in (2491027,2491028):
            credit=sum(g['count'] for g in self.rules['items'][str(box)]['wallet_grants'] if g['currency']=='silver')
            for level,maximum in enumerate(self.baseline['silver_limits'],1):
                for delta in (0,1):
                    with self.subTest(box=box,level=level,delta=delta):
                        mall,gifts,_=self.connect(box,label=f'{box}-{level}-{delta}',level=level)
                        state=deepcopy(mall.store.state);state.wallets['silver']=maximum-credit+delta;mall.store._commit(state);mall._restore()
                        saved=mall.store.path.read_bytes();before=deepcopy(mall.store.state);raw=request();err=result(gifts.handle_request(0x3E80,raw))
                        if delta:
                            self.assertLess(err,0);self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
                        else:
                            self.assertEqual(err,0,self.events[-1:]);self.assertEqual(mall.store.state.wallets['silver'],maximum)
                            saved=mall.store.path.read_bytes();self.assertEqual(result(gifts.handle_request(0x3E80,raw)),0);self.assertEqual(mall.store.path.read_bytes(),saved)
                        cases+=1
        self.assertEqual(cases,800)

    def test_new_source_level_batch_bag_slot_boundaries_and_exact_original_cooldown(self):
        for box in self.baseline['candidate_ids']:
            rule=self.rules['items'][str(box)]
            for label,level,batch in [('level',rule['min_level']-1,1),('batch',150,rule['batch_max']+1)]:
                mall,gifts,_=self.connect(box,label=f'{box}-{label}',level=level);mall.persist()
                before=deepcopy(mall.store.state);saved=mall.store.path.read_bytes()
                self.assertLess(result(gifts.handle_request(0x3E80,request(batch=batch))),0)
                self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
            slots=sum((g['count']+self.mall_catalog.policies[g['template_id']].stack_limit-1)//self.mall_catalog.policies[g['template_id']].stack_limit for g in rule['grants'])
            for free_count in sorted({max(0,slots-2),slots-1}):
                mall,gifts,_=self.connect(box,label=f'bag-{box}-{free_count}',free=[i for i in range(32) if i!=7][:free_count]);mall.persist()
                before=deepcopy(mall.store.state);saved=mall.store.path.read_bytes();err=result(gifts.handle_request(0x3E80,request()))
                if free_count+1>=slots:self.assertEqual(err,0,self.events[-1:])
                else:
                    self.assertLess(err,0);self.assertEqual(mall.store.state,before);self.assertEqual(mall.store.path.read_bytes(),saved)
            self.mono[0]=100.;mall,gifts,_=self.connect(box,label=f'cd-{box}')
            state=deepcopy(mall.store.state);guid=mall.store.allocate_guid(state,{i.guid for i in state.items})
            state.items.append(NormalItem(box,guid,1,8,flags=1));mall.store._commit(state);mall._restore()
            self.assertEqual(result(gifts.handle_request(0x3E80,request())),0)
            cooldown=rule['cooldown_ms']/1000
            if cooldown:
                self.mono[0]=100.+cooldown-.001;saved=mall.store.path.read_bytes()
                self.assertLess(result(gifts.handle_request(0x3E80,request(tick=2,slot=8))),0);self.assertEqual(mall.store.path.read_bytes(),saved)
            self.mono[0]=100.+cooldown;self.assertEqual(result(gifts.handle_request(0x3E80,request(tick=2,slot=8))),0)

    def test_strict_scripts_original_lifetime_filters_money_table_and_unrelated_pending_stay_guarded(self):
        row=self.rows['17181'];bindings={int(k):v['binding'] for k,v in self.policies.items()}
        for change in [dict(other_effect=row['other_effect']+'evil()'),dict(condition='return IsVIP()'),dict(cost_item=1),dict(other_batch_effect='evil()')]:
            with self.assertRaises(ValueError):compile_simple(dict(row,**change),self.mall_catalog.items,bindings,money_limits=self.limits)
        path=ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json';read=Path.read_bytes
        for key in ('17181','450013001'):
            changed=deepcopy(self.policies);changed[key]['expire_type']=1;raw=json.dumps(changed).encode()
            doc=deepcopy(self.rules);del doc['items']['17181']
            with patch.object(Path,'read_bytes',lambda p:raw if p==path else read(p)):apply_simple_rules(doc)
            self.assertNotIn('17181',doc['items'])
        for key in ('182447','2100208','2400150','2490114','2490548'):
            self.assertIn(key,self.rules['unsupported'])
        path=ROOT/'static/mall/original_resource_audit_20261111.json';changed=json.loads(read(path));changed['money_limits'].pop()
        unbound_silver_limits.cache_clear()
        try:
            with patch.object(Path,'read_bytes',lambda p:json.dumps(changed).encode() if p==path else read(p)),self.assertRaisesRegex(ValueError,'unbound_silver_limits'):
                unbound_silver_limits()
        finally:unbound_silver_limits.cache_clear()


class FixedBundleSessionTests(unittest.TestCase):
    def test_all_22_bundles_use_every_direct_reward_then_restore_complete_cold_state(self):
        from gm_core import execute
        from static.test_phase54_mixed_gender_gift import MixedGenderConsumers
        from static.test_native_select_gifts import request as use_request
        fixture=MixedGenderConsumers();fixture.setUp();self.addCleanup(fixture.doCleanups)
        session,mall=fixture.enter();base=deepcopy(mall.store.state)
        for key in ('silver','bound_silver','bound_points','shenbing_soul','langwen_smelt_points','xiuwei'):base.wallets[key]=0
        baseline=json.loads((ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase56_fixed_bundles_baseline_20261130.json').read_bytes())
        seen=set()
        for box in baseline['candidate_ids']:
            with self.subTest(box=box):
                mall.store._commit(deepcopy(base));mall._restore()
                execute(mall,dict(action='grant',template_id=box,count=1,bound=1),f'{560000+box:032x}')
                fixture.mono[0]+=1;fixture.use(session,mall,box)
                for grant in baseline['expected_rules'][str(box)]['grants']:
                    tid=grant['template_id'];rule=session.gifts.catalog['items'][str(tid)]
                    item=next(i for i in mall.store.state.items if i.template_id==tid);before=sum(i.count for i in mall.store.state.items if i.template_id==tid)
                    fixture.tick+=1;fixture.mono[0]+=1
                    if rule.get('mode')=='native_select':
                        self.assertEqual(rule['choose_num'],1)
                        indices=(rule['choices'][0]['index'],);amounts=(1,)
                    else:indices=amounts=()
                    raw=use_request(tick=fixture.tick,slot=item.position,actor=fixture.actor,indices=indices,amounts=amounts)
                    packets=session.handle_request(0x3E80,raw);self.assertEqual(result(packets),0,fixture.case.events[-2:])
                    self.assertEqual(sum(i.count for i in mall.store.state.items if i.template_id==tid),before-1);seen.add(tid)
                saved=deepcopy(mall.store.state);saved.items.sort(key=lambda item:item.position)
                session.close();session,mall=fixture.enter()
                self.assertEqual(mall.store.state,saved)
        self.assertEqual(seen,set(baseline['direct_reward_ids']));session.close()


if __name__=='__main__':unittest.main()
