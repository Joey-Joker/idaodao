from collections import Counter
from copy import deepcopy
from dataclasses import replace
from functools import cache
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
import json,unittest
from unittest.mock import Mock,call,patch
from gift_catalog import load_catalog,reward_grants
from gift_cached_random_rules import compile_cached,draw_cached
from gift_decoded_cached_rules import compile_pool
from gift_partition_rules import compile_original,resources as partition_resources
from native_item_lifetime import initial_fields,rules as lifetimes
from native_items import NormalItem
from native_mall_catalog import MallCatalog
from native_social import _family_contribution
import yulingong_gear as gear
from static import test_phase114_batch as common
from static import test_phase146_batch as previous
from static import test_phase116_batch as sessions
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
read=lambda p:json.loads(Path(p).read_bytes())
@cache
def resources():return read(OUT/'phase147_batch_baseline_20261203.json'),load_catalog(),MallCatalog()

class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    test_related_same_receipt_concurrency_and_commit_guild=previous.BatchRules.test_concurrent_same_receipt_credits_once_and_changed_membership_uses_commit_guild
    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()
    def connect(self,tid,*args,legacy=False,**kwargs):
        existed=(self.root/(kwargs.get('label','role')+'.json')).exists()
        m,g,r=previous.BatchRules.connect(self,tid,*args,**kwargs)
        if tid in self.baseline['family_source_ids'] and not existed and not legacy:
            deadline,duration=initial_fields(tid,self.wall[0]);m.store.state.items=[replace(i,expire_time=deadline,expire_duration=duration)if i.template_id==tid else i for i in m.store.state.items];m._restore()
        return m,g,r
    def test_52_exact_backlog_repairs_4586_prior_rules_original_records_and_lifetimes(self):
        b=self.baseline;self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(4638,1849));self.assertEqual(len(b['candidate_ids']),52);self.assertEqual(b['additional_consumer_ids'],[])
        self.assertEqual(set(self.rules['items'])-b['existing_rule_sha256'].keys(),set(b['expected_rules']));self.assertEqual(set(self.rules['unsupported']),set(b['prior_unsupported_ids'])-set(b['expected_rules']))
        for k,v in b['expected_rules'].items():self.assertEqual(self.rules['items'][k],v,k)
        for k,h in b['existing_rule_sha256'].items():self.assertEqual(sha256(json.dumps(self.rules['items'][k],ensure_ascii=False,sort_keys=True).encode()).hexdigest(),h,k)
        self.assertEqual(lifetimes(),b['existing_lifetimes']|b['new_lifetimes']);self.assertEqual((len(b['original_rows']),len(b['equipment_slices'])),(61,353))
        binaries={p:(ROOT/p).read_bytes()for p in{v['source']for v in [*b['original_rows'].values(),*b['equipment_slices'].values()]}}
        for k,v in (b['original_rows']|b['equipment_slices']).items():
            p=v['policy'];self.assertEqual(sha256(binaries[v['source']][p['source_offset']:p['source_offset']+p['source_size']]).hexdigest(),v['slice_sha256'],k)
        self.assertEqual({k:v['rows']for k,v in b['partition_provenance'].items()},{'YLG':1255,'BarnGuard':34});self.assertTrue(all(v['eof']for v in b['partition_provenance'].values()))
    def test_all_unknown_source_pool_controls_and_unresolved_cohorts_stay_guarded(self):
        b=self.baseline;pol=read(ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json');audit=dict(item_policies=pol,npc_drop_client=dict(matches=[]),money_limits=read(ROOT/'static/mall/original_resource_audit_20261111.json')['money_limits']);doc=partition_resources()
        for k,e in doc['items'].items():
            pool=doc['pools'][str(e['pool_id'])]
            for change in(dict(condition='return UnknownCondition()'),dict(other_effect=e['row']['other_effect']+'UnknownCall()'),dict(skill=999),dict(cost_item=1),dict(other_batch_effect='UnknownCall()')):
                with self.assertRaisesRegex(ValueError,'definition changed'):compile_original(dict(e['row'],**change),self.mall_catalog.items,audit,pool,lifetimes())
            for field,value in(('is_limitplay',4),('m_fDispatchParam2',.5)):
                mutated=deepcopy(pool);mutated[field]=value
                with self.assertRaises(ValueError):compile_original(e['row'],self.mall_catalog.items,audit,mutated,lifetimes())
                with self.assertRaises(ValueError):compile_pool(mutated,self.mall_catalog.items,pol,item_template=int(k))
        for k in ('1001616','1001387','1001692','19000','19701','19723','1001903','20271060'):
            if k in b['prior_unsupported_ids']:self.assertIn(k,self.rules['unsupported'])
    def test_all_original_weight_interval_and_probability_endpoints(self):
        checks=0
        for tid in self.baseline['candidate_ids']:
            r=self.rules['items'][str(tid)]
            for pi,p in enumerate(r['cached_pools']):
                for gi,g in enumerate(p['groups']):
                    for ci in range(len(g['choices'])):
                        for edge in(False,True):
                            grants,wallets,tickets,sizes,outcomes=common.plan(r,selected=(pi,gi),index=ci,edge=edge);rng=Mock(side_effect=tickets)
                            self.assertEqual(draw_cached(r,rng,include_wallets=True),([(x,1)for x in grants],outcomes,wallets[len(r.get('wallet_grants',[])):]))
                            self.assertEqual(rng.call_args_list,[call(n)for n in sizes]);checks+=1
                    n,d=g['probability']['numerator'],g['probability']['denominator']
                    if 0<n<d:
                        for hit,ticket in((True,0),(True,n-1),(False,n),(False,d-1)):
                            grants,wallets,tickets,sizes,outcomes=common.plan(r,selected=(pi,gi),hit=hit);tickets[0]=ticket;rng=Mock(side_effect=tickets)
                            self.assertEqual(draw_cached(r,rng,include_wallets=True),([(x,1)for x in grants],outcomes,wallets[len(r.get('wallet_grants',[])):]))
                            self.assertEqual(rng.call_args_list,[call(n)for n in sizes]);checks+=1
        self.assertGreater(checks,950)
    def test_all_source_branches_both_flags_complete_state(self):
        count=0
        for tid in self.baseline['candidate_ids']:
            r=self.rules['items'][str(tid)];group=r['cached_pools'][0]['groups'][0];choices=len(group['choices']);miss=group['probability']['numerator']<group['probability']['denominator']
            for flags in(0,1):
                for ci in range(choices+int(miss)):
                    m,g,_=self.connect(tid,flags=flags,label=f'branch-{tid}-{flags}-{ci}');raw=request(slot=7,actor=m.actor,indices=(),amounts=());grants,wallets,tickets,sizes,_=common.plan(r,selected=(0,0),index=ci%choices,hit=ci<choices)
                    want=previous.expected(m,g,r,m.store.state.items[0],raw,grants,wallets,previous.KEY);rng=Mock(side_effect=tickets)
                    with patch.object(g,'randbelow',rng):self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-2:])
                    self.assertEqual(m.store.state,want);self.assertEqual(rng.call_args_list,[call(n)for n in sizes]);count+=1
        self.assertGreater(count,950)
    def test_all208_flag_default_single_full_state_save_retry_and_hot_cold(self):
        count=0
        for tid in self.baseline['candidate_ids']:
            r=self.rules['items'][str(tid)]
            for flags in(0,1):
                for batch in(0,1):
                    label=f'atomic-{tid}-{flags}-{batch}';m,g,_=self.connect(tid,flags=flags,label=label);m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes();raw=request(slot=7,batch=batch,actor=m.actor,indices=(),amounts=());grants,wallets,tickets,sizes,_=common.plan(r);want=previous.expected(m,g,r,before.items[0],raw,grants,wallets,previous.KEY)
                    with patch.object(g,'randbelow',Mock(side_effect=tickets)),patch('native_purchase_store.os.replace',side_effect=OSError('phase147 atomic'))as failed:self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                    self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));rng=Mock(side_effect=tickets)
                    with patch.object(g,'randbelow',rng):self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-2:])
                    self.assertEqual(m.store.state,want);self.assertEqual(rng.call_args_list,[call(n)for n in sizes]);saved=m.store.path.read_bytes()
                    with patch.object(g,'randbelow',side_effect=AssertionError('hot replay drew')):self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
                    self.assertEqual((m.store.state,m.store.path.read_bytes()),(want,saved));cold,h,_=self.connect(tid,flags=flags,label=label);want.items.sort(key=lambda i:i.position);self.assertEqual(cold.store.state,want)
                    with patch.object(h,'randbelow',side_effect=AssertionError('cold replay drew')):self.assertEqual(result(h.handle_request(0x3e80,raw)),0)
                    self.assertEqual((cold.store.state,cold.store.path.read_bytes()),(want,saved));count+=1
        self.assertEqual(count,208)
    def test_all52_levels_batch_bag_capacity_and_exact_original_cooldown(self):
        for tid in self.baseline['candidate_ids']:
            r=self.rules['items'][str(tid)]
            for label,level,batch in(('level',r['min_level']-1,1),('batch',150,2)):
                m,g,_=self.connect(tid,label=f'{label}-{tid}',level=level);m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch.object(g,'randbelow',side_effect=AssertionError('invalid source drew')):self.assertLess(result(g.handle_request(0x3e80,request(batch=batch,slot=7,actor=m.actor,indices=(),amounts=()))),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            self.mono[0]=100.;m,g,_=self.connect(tid,label=f'cooldown-{tid}');state=deepcopy(m.store.state);state.items.append(replace(state.items[0],guid=m.store.allocate_guid(state,{i.guid for i in state.items}),position=8));m.store._commit(state);m._restore();_,_,tickets,_,_=common.plan(r)
            with patch.object(g,'randbelow',Mock(side_effect=tickets)):self.assertEqual(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0)
            raw=request(tick=2,slot=8,actor=m.actor,indices=(),amounts=());cd=r['cooldown_ms']/1000
            if cd:
                self.mono[0]=100.+cd-.001;before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch.object(g,'randbelow',side_effect=AssertionError('cooldown drew')):self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            self.mono[0]=100.+cd
            with patch.object(g,'randbelow',Mock(side_effect=tickets)):self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
            m,g,_=self.connect(tid,label=f'full-{tid}',count=2,free=[]);m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            with patch.object(g,'randbelow',Mock(side_effect=tickets)):self.assertLess(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0)
            self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
    def test_family_total_contribution_and_soul_caps_missing_guild_and_context(self):
        self.baseline=dict(self.baseline,candidate_ids=self.baseline['family_source_ids'])
        previous.BatchRules.test_all73_total_guild_and_soul_exact_caps_overflow_missing_family_and_context(self)
    def test_all12_original_get_birth_deadline_legacy_and_cold_receipt_after_expiry(self):
        for tid in self.baseline['family_source_ids']:
            r=self.rules['items'][str(tid)]
            for mode in('before','exact','legacy'):
                self.wall[0]=1796011200.;label=f'expire-{tid}-{mode}';m,g,_=self.connect(tid,label=label,legacy=mode=='legacy');item=m.store.state.items[0];self.assertEqual(initial_fields(tid,self.wall[0]),(1796184000,0));m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes();self.wall[0]=1796184000-(mode=='before');_,_,tickets,_,_=common.plan(r);raw=request(slot=7,actor=m.actor,indices=(),amounts=())
                with patch.object(g,'randbelow',Mock(side_effect=tickets)):code=result(g.handle_request(0x3e80,raw))
                if mode=='before':
                    self.assertEqual(code,0);self.wall[0]+=2;cold,h,_=self.connect(tid,label=label);state,saved=deepcopy(cold.store.state),cold.store.path.read_bytes()
                    with patch.object(h,'randbelow',side_effect=AssertionError('expired receipt drew')):self.assertEqual(result(h.handle_request(0x3e80,raw)),0)
                    self.assertEqual((cold.store.state,cold.store.path.read_bytes()),(state,saved))
                else:self.assertLess(code,0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))

class BatchSessions(unittest.TestCase):
    enter=sessions.BatchSessions.enter
    packet=sessions.BatchSessions.packet
    cold=sessions.BatchSessions.cold
    advance=sessions.BatchSessions.advance
    unchanged=sessions.BatchSessions.unchanged
    replay=sessions.BatchSessions.replay
    make_fixture=previous.BatchSessions.make_fixture
    grant=previous.BatchSessions.grant
    stock=previous.BatchSessions.stock
    material=previous.BatchSessions.material
    shenbing=previous.BatchSessions.shenbing
    compensation=previous.BatchSessions.compensation
    test_related_existing_wrappers_to_real_shenbing_consumers=previous.BatchSessions.test_actual_six_wrappers_to_original_shenbing_two_growth_materials_and_soul_use
    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()
    def gift(self,f,s,m,tid,*,index=0,failure=False):
        r=self.rules['items'][str(tid)];item=next(i for i in m.store.state.items if i.template_id==tid);self.advance(f);f.tick+=1;raw=request(tick=f.tick,slot=item.position,actor=f.actor,indices=(),amounts=());grants,wallets,tickets,sizes,_=common.plan(r,selected=(0,0),index=index);family=s.social.family_for(f.actor);key=f"{family['id']:016x}"if family else previous.KEY;before,saved=deepcopy(m.store.state),m.store.path.read_bytes();want=previous.expected(m,s.gifts,r,item,raw,grants,wallets,key)
        if failure:
            with patch.object(s.gifts,'randbelow',Mock(side_effect=tickets)),patch('native_purchase_store.os.replace',side_effect=OSError('phase147 career gift'))as failed:self.assertLess(result(s.handle_request(0x3e80,raw)),0)
            self.assertTrue(failed.called);self.unchanged(m,before,saved)
        rng=Mock(side_effect=tickets)
        with patch.object(s.gifts,'randbelow',rng):self.assertEqual(result(s.handle_request(0x3e80,raw)),0,f.case.events[-3:])
        self.assertEqual(m.store.state,want);self.assertEqual(rng.call_args_list,[call(n)for n in sizes]);saved=m.store.path.read_bytes()
        with patch.object(s.gifts,'randbelow',side_effect=AssertionError('career replay drew')):self.assertEqual(result(s.handle_request(0x3e80,raw)),0)
        self.unchanged(m,want,saved);return s.gifts.nonce,raw
    def gm(self,f,s,m,command,*,failure=False):
        f.tick+=1;token=f'{147000000000000+f.tick:032x}';before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
        if failure:
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase147 yulingong consumer'))as failed:
                with self.assertRaises(OSError):getattr(s.yulingong,'gm_gear'if command['action']=='yulingong_gear'else'gm_plans')(command,token)
            self.assertTrue(failed.called);self.unchanged(m,before,saved)
        method=getattr(s.yulingong,'gm_gear'if command['action']=='yulingong_gear'else'gm_plans');outcome,packets=method(command,token);after,saved=deepcopy(m.store.state),m.store.path.read_bytes();self.assertEqual(method(command,token)[0],outcome);self.unchanged(m,after,saved);return outcome
    def test_all12_actual_family_sources_both_flags_growth27_mail_and_cold(self):
        self.consumer_cases=[]
        for flags in(0,1):
            f,s,m,base=self.make_fixture(family=True)
            try:
                family=s.social.family_for(f.actor);key=f"{family['id']:016x}";total=_family_contribution(base.social,key);history=[]
                for index,tid in enumerate(self.baseline['family_source_ids']):
                    self.grant(f,m,tid,flags=flags);source=next(i for i in m.store.state.items if i.template_id==tid);self.assertEqual((source.expire_time,source.expire_duration),initial_fields(tid,f.wall[0]));history.append(self.gift(f,s,m,tid,index=index%6,failure=index==0));total+=self.rules['items'][str(tid)]['family_contribution'];self.assertEqual(_family_contribution(m.store.state.social,key),total);self.consumer_cases.append(dict(source=tid,flags=flags,family_contribution=self.rules['items'][str(tid)]['family_contribution'],career_session=True,get_duration=172800))
                material=10701027;start=self.stock(m,material)
                for action in('jinggong','zhuomo'):self.advance(f);self.material(f,s,m,next(i for i in m.store.state.items if i.template_id==material),action,1,failure=True)
                self.assertEqual(self.stock(m,material),start-2);count,claim=self.compensation(f,s,m,failure=True);want=deepcopy(m.store.state);s,m=self.cold(f,s,m);self.replay(s,m,history);self.assertEqual(m.store.state.social,want.social);self.assertEqual(m.store.state.wallets,want.wallets);self.consumer_cases.append(dict(flags=flags,material=material,jinggong_used=1,zhuomo_used=1,compensation=1083911,compensated=count,bound_silver=count*10000,cold=True))
            finally:s.close()
        self.assertEqual(len(self.consumer_cases),26)
    def test_all12_no_guild_actual_sources_retain_entire_gift(self):
        self.baseline=dict(self.baseline,candidate_ids=self.baseline['family_source_ids']);previous.BatchSessions.test_all73_actual_no_guild_retains_entire_gift_and_all_rewards(self)
    def test_all_six_ordinary_sources_both_flags_real_growth_and_cold(self):
        self.consumer_cases=[]
        for flags in(0,1):
            f,s,m,base=self.make_fixture(family=False)
            try:
                history=[]
                for index,tid in enumerate(self.baseline['ordinary_source_ids']):
                    self.grant(f,m,tid,flags=flags);history.append(self.gift(f,s,m,tid,failure=index==0));material=self.rules['items'][str(tid)]['cached_pools'][0]['groups'][0]['choices'][0]['grants'][0]['template_id'];start=self.stock(m,material)
                    for action in('jinggong','zhuomo'):self.advance(f);self.material(f,s,m,next(i for i in m.store.state.items if i.template_id==material),action,1,failure=index==0)
                    self.assertEqual(self.stock(m,material),start-2);self.consumer_cases.append(dict(source=tid,flags=flags,material=material,jinggong_used=1,zhuomo_used=1,career_session=True))
                want=deepcopy(m.store.state);s,m=self.cold(f,s,m);self.replay(s,m,history);self.assertEqual(m.store.state.cultivation,want.cultivation)
            finally:s.close()
        self.assertEqual(len(self.consumer_cases),12)
    @patch.dict('native_welfare.Welfare.__init__.__kwdefaults__',clock=lambda:1796011200.)
    def test_all353_equipment_from_actual_boxes_real_card_decompose_or_yufu_fusion(self):
        self.consumer_cases=[];seen=set();catalog=gear.catalog();f,s,m,base=self.make_fixture(family=False)
        try:
            for tid in self.baseline['special_source_ids']:
                choices=self.rules['items'][str(tid)]['cached_pools'][0]['groups'][0]['choices']
                for index,choice in enumerate(choices):
                    target=choice['grants'][0]['template_id'];flags_set=(0,1)if index==0 else((index%2,)if target not in seen else())
                    for flags in flags_set:
                        m.store._commit(deepcopy(base));m._restore();self.grant(f,m,tid,flags=flags);self.gift(f,s,m,tid,index=index,failure=index==0 and flags==0);item=next(i for i in m.store.state.items if i.template_id==target);self.assertEqual((item.container,item.flags),(2,int(choice['grants'][0]['bound']or choice['grants'][0]['binding']==2)))
                        if str(target)in catalog['cards']:
                            outcome=self.gm(f,s,m,dict(action='yulingong_gear',operation='decompose',item_guid=str(item.guid),bag_pos=item.position),failure=index==0);self.assertEqual(self.stock(m,target),0);self.assertGreater(self.stock(m,19000),0);action='decompose'
                        else:
                            for _ in range(3):self.grant(f,m,tid,flags=flags);self.gift(f,s,m,tid,index=index)
                            inputs=[i for i in m.store.state.items if i.template_id==target];self.assertEqual(len(inputs),4);ids={i.guid for i in inputs};outcome=self.gm(f,s,m,dict(action='yulingong_gear',operation='fuse',items=[dict(item_guid=str(i.guid),bag_pos=i.position)for i in inputs]),failure=index==0);self.assertFalse(ids&{i.guid for i in m.store.state.items});self.assertEqual(set(outcome['outcome']['removed_guids']),set(map(str,ids)));action='fuse'
                        self.consumer_cases.append(dict(source=tid,choice=index,flags=flags,reward=target,consumer=action,career_session=True,local_yulingong_inventory=True));seen.add(target)
            self.assertEqual(seen,set(map(int,self.baseline['equipment_slices'])));want=deepcopy(m.store.state);s,m=self.cold(f,s,m);self.assertEqual(m.store.state.travel,want.travel);self.assertEqual(m.store.state.wallets,want.wallets)
        finally:s.close()

if __name__=='__main__':unittest.main()
