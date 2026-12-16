from copy import deepcopy
from functools import cache
from hashlib import sha256
from pathlib import Path
from threading import RLock
from types import SimpleNamespace
import json,struct,unittest
from unittest.mock import Mock,call,patch

from achievement_events import record_changes
from gift_catalog import load_catalog
from gift_cached_random_rules import compile_cached,draw_cached
from native_mall_catalog import MallCatalog
from native_social import _family_contribution
from native_item_lifetime import rules as lifetimes
from gm_core import execute
import family_protocol
from static import test_phase114_batch as common
from static import test_phase116_batch as sessions
from static import test_phase58_growth_bundles as fixtures
from static import test_phase85_growth_reward_bundles as materials
from static import test_phase140_batch as shenbing_tests
from static import test_phase67_retired_appraisal_bundles as retired
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
KEY='00000000000f0123'
read=lambda p:json.loads(Path(p).read_bytes())

@cache
def resources():return read(OUT/'phase146_batch_baseline_20261203.json'),load_catalog(),MallCatalog()

def expected(m,g,rule,item,raw,grants,wallets,key):
    want=common.expected_gift(m,g,rule,item,raw,1,grants,wallets)
    if 'family_contribution'in rule:
        want.social['item_contributions'][key]=want.social['item_contributions'].get(key,0)+rule['family_contribution']
        record_changes(m.store.state,want,m.store)
    return want

class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    test_all73_original_levels_batch_capacity_and_exact_cooldowns=common.BatchRules.test_all34_level_batch_capacity_and_exact_original_cooldowns
    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()

    def connect(self,*args,**kwargs):
        m,g,r=common.BatchRules.connect(self,*args,**kwargs)
        g.family_item_context=SimpleNamespace(social=SimpleNamespace(mall=m,lock=RLock(),family_for=Mock(return_value=dict(id=int(KEY,16)))))
        return m,g,r

    def test_73_exact_pending_repairs88_original_records4513_unchanged_and_no_new_consumers(self):
        b=self.baseline
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(4586,1901))
        self.assertEqual(len(b['candidate_ids']),73);self.assertEqual(b['additional_consumer_ids'],[])
        self.assertEqual(set(self.rules['items'])-b['existing_rule_sha256'].keys(),set(b['expected_rules']))
        self.assertEqual(set(self.rules['unsupported']),set(b['prior_unsupported_ids'])-set(b['expected_rules']))
        for k,v in b['expected_rules'].items():self.assertEqual(self.rules['items'][k],v,k)
        for k,h in b['existing_rule_sha256'].items():self.assertEqual(sha256(json.dumps(self.rules['items'][k],ensure_ascii=False,sort_keys=True).encode()).hexdigest(),h,k)
        self.assertEqual(len(b['original_rows']),88);self.assertEqual(len(b['original_pools']),25)
        binaries={p:(ROOT/p).read_bytes()for p in{v['source']for v in b['original_rows'].values()}}
        for k,v in b['original_rows'].items():
            p=v['policy'];self.assertEqual(len(v['row']),233)
            self.assertEqual(sha256(binaries[v['source']][p['source_offset']:p['source_offset']+p['source_size']]).hexdigest(),v['slice_sha256'],k)
        self.assertEqual(lifetimes(),b['existing_lifetimes'])
        rows=read(ROOT/'static/gifts/item_gift_rows.json')['items'];pol=read(ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json');limits=read(ROOT/'static/mall/original_resource_audit_20261111.json')['money_limits']
        audit=dict(item_policies=pol,npc_drop_client=dict(matches=[]),money_limits=limits);pools={int(k):v for k,v in b['original_pools'].items()}
        for tid in b['candidate_ids']:
            row=rows[str(tid)]
            for change in(dict(condition='return UnknownCondition()'),dict(other_effect=row['other_effect']+'UnknownCall()'),dict(cost_item=1),dict(other_batch_effect='UnknownCall()'),dict(skill=999)):
                with self.assertRaises(ValueError):compile_cached(dict(row,**change),self.mall_catalog.items,audit,decoded_pools=pools)
        for tid in (1001387,1001421,1001435):self.assertIn(str(tid),self.rules['unsupported'])

    def test_all73_six_choices_both_weight_edges_and_four_probability_boundaries(self):
        checks=0
        for tid in self.baseline['candidate_ids']:
            r=self.rules['items'][str(tid)]
            for ci in range(6):
                for edge in(False,True):
                    grants,wallets,tickets,sizes,outcomes=common.plan(r,selected=(0,0),index=ci,edge=edge);rng=Mock(side_effect=tickets)
                    self.assertEqual(draw_cached(r,rng,include_wallets=True),([(g,1)for g in grants],outcomes,wallets[len(r.get('wallet_grants',[])):]))
                    self.assertEqual(rng.call_args_list,[call(n)for n in sizes]);checks+=1
            group=r['cached_pools'][0]['groups'][0];n,d=group['probability']['numerator'],group['probability']['denominator']
            for hit,ticket in((True,0),(True,n-1),(False,n),(False,d-1)):
                grants,wallets,tickets,sizes,outcomes=common.plan(r,selected=(0,0),hit=hit);tickets[0]=ticket;rng=Mock(side_effect=tickets)
                self.assertEqual(draw_cached(r,rng,include_wallets=True),([(g,1)for g in grants],outcomes,wallets[len(r.get('wallet_grants',[])):]))
                self.assertEqual(rng.call_args_list,[call(x)for x in sizes]);checks+=1
        self.assertEqual(checks,1168)

    def test_all292_flag_default_single_atomic_full_state_retry_and_hot_cold_receipts(self):
        count=0
        for tid in self.baseline['candidate_ids']:
            r=self.rules['items'][str(tid)]
            for flags in(0,1):
                for batch in(0,1):
                    label=f'atomic-{tid}-{flags}-{batch}';m,g,_=self.connect(tid,flags=flags,label=label);m.persist()
                    before,saved=deepcopy(m.store.state),m.store.path.read_bytes();raw=request(slot=7,batch=batch,actor=m.actor,indices=(),amounts=())
                    grants,wallets,tickets,sizes,_=common.plan(r);want=expected(m,g,r,before.items[0],raw,grants,wallets,KEY)
                    with patch.object(g,'randbelow',Mock(side_effect=tickets)),patch('native_purchase_store.os.replace',side_effect=OSError('phase146 gift save'))as failed:self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                    self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                    rng=Mock(side_effect=tickets)
                    with patch.object(g,'randbelow',rng):packets=g.handle_request(0x3e80,raw)
                    self.assertEqual(result(packets),0,self.events[-2:]);self.assertEqual(m.store.state,want)
                    self.assertEqual(rng.call_args_list,[call(n)for n in sizes]);self.assertIn(family_protocol.build_self_contribution(r['family_contribution'],notify=True),packets)
                    saved=m.store.path.read_bytes()
                    with patch.object(g,'randbelow',side_effect=AssertionError('hot replay drew')):self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
                    self.assertEqual((m.store.state,m.store.path.read_bytes()),(want,saved))
                    cold,h,_=self.connect(tid,flags=flags,label=label);want.items.sort(key=lambda i:i.position);self.assertEqual(cold.store.state,want)
                    with patch.object(h,'randbelow',side_effect=AssertionError('cold replay drew')):self.assertEqual(result(h.handle_request(0x3e80,raw)),0)
                    self.assertEqual((cold.store.state,cold.store.path.read_bytes()),(want,saved));count+=1
        self.assertEqual(count,292)

    def test_all1022_actual_gift_branch_hit_miss_states_both_flags(self):
        checks=0
        for tid in self.baseline['candidate_ids']:
            r=self.rules['items'][str(tid)]
            for flags in(0,1):
                for index in range(7):
                    m,g,_=self.connect(tid,flags=flags,label=f'branch-{tid}-{flags}-{index}');raw=request(slot=7,actor=m.actor,indices=(),amounts=())
                    grants,wallets,tickets,sizes,_=common.plan(r,selected=(0,0),index=index%6,hit=index<6)
                    want=expected(m,g,r,m.store.state.items[0],raw,grants,wallets,KEY);rng=Mock(side_effect=tickets)
                    with patch.object(g,'randbelow',rng):self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-2:])
                    self.assertEqual(m.store.state,want);self.assertEqual(rng.call_args_list,[call(n)for n in sizes]);checks+=1
        self.assertEqual(checks,1022)

    def test_all73_total_guild_and_soul_exact_caps_overflow_missing_family_and_context(self):
        from actor_activity_state import day_start
        for tid in self.baseline['candidate_ids']:
            r=self.rules['items'][str(tid)];points=r['family_contribution'];soul=r['wallet_grants'][0]['count'];maximum=r['wallet_capacity_checks'][0]['maximum']
            for field in('contribution','soul'):
                for over in(0,1):
                    m,g,_=self.connect(tid,label=f'cap-{tid}-{field}-{over}');draft=deepcopy(m.store.state)
                    if field=='contribution':
                        draft.social['salary_day']=day_start(self.wall[0])
                        draft.social['salary_contributions'][KEY]=17;draft.social['item_contributions'][KEY]=2**31-1-17-points+over
                    else:draft.wallets['shenbing_soul']=maximum-soul+over
                    m.store._commit(draft);m._restore();saved=m.store.path.read_bytes();_,_,tickets,_,_=common.plan(r)
                    with patch.object(g,'randbelow',Mock(side_effect=tickets)):code=result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=())))
                    if over:self.assertLess(code,0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(draft,saved))
                    elif field=='contribution':self.assertEqual((code,_family_contribution(m.store.state.social,KEY)),(0,2**31-1))
                    else:self.assertEqual((code,m.store.state.wallets['shenbing_soul']),(0,maximum))
            for mode in('no_family','no_context'):
                m,g,_=self.connect(tid,label=f'{mode}-{tid}');m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                if mode=='no_family':g.family_item_context.social.family_for.return_value=None
                else:g.family_item_context=None
                _,_,tickets,_,_=common.plan(r)
                with patch.object(g,'randbelow',Mock(side_effect=tickets)):self.assertLess(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))

    def test_concurrent_same_receipt_credits_once_and_changed_membership_uses_commit_guild(self):
        tid=1001338;r=self.rules['items'][str(tid)]
        for same in(True,False):
            m,g,_=self.connect(tid,label=f'race-{same}');m.persist();raw=request(slot=7,actor=m.actor,indices=(),amounts=());nested=raw if same else request(tick=2,slot=7,actor=m.actor,indices=(),amounts=());once=[False];_,_,tickets,_,_=common.plan(r)
            def draw(size):
                if not once[0]:
                    once[0]=True
                    with patch.object(g,'randbelow',Mock(side_effect=tickets)):self.assertEqual(result(g.handle_request(0x3e80,nested)),0)
                return 0
            with patch.object(g,'randbelow',side_effect=draw):code=result(g.handle_request(0x3e80,raw))
            self.assertEqual(code,0 if same else -120008);self.assertEqual(m.store.state.social['item_contributions'],{KEY:r['family_contribution']})
            self.assertEqual(m.store.state.wallets['shenbing_soul'],r['wallet_grants'][0]['count'])
        m,g,_=self.connect(tid,label='membership-changed');new=0xf0124
        def switch(size):g.family_item_context.social.family_for.return_value=dict(id=new);return 0
        with patch.object(g,'randbelow',side_effect=switch):self.assertEqual(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0)
        self.assertEqual(m.store.state.social['item_contributions'],{f'{new:016x}':r['family_contribution']})

class BatchSessions(unittest.TestCase):
    enter=sessions.BatchSessions.enter
    packet=sessions.BatchSessions.packet
    cold=sessions.BatchSessions.cold
    advance=sessions.BatchSessions.advance
    unchanged=sessions.BatchSessions.unchanged
    replay=sessions.BatchSessions.replay
    material=materials.GrowthRewardSessions.material
    shenbing=shenbing_tests.BatchSessions.shenbing
    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()
    def make_fixture(self,*,family=True):return fixtures.GrowthBundleSessionTests.make_fixture(self,family=family)
    def grant(self,f,m,tid,count=1,flags=1):
        f.tick+=1;execute(m,dict(action='grant',template_id=tid,count=count,bound=flags),f'{14600000000000+f.tick:032x}')
    def stock(self,m,tid):return sum(i.count for i in m.store.state.items if i.template_id==tid)

    def gift(self,f,s,m,tid,*,index=0,failure=False):
        r=self.rules['items'][str(tid)];item=next(i for i in m.store.state.items if i.template_id==tid);self.advance(f);f.tick+=1
        raw=request(tick=f.tick,slot=item.position,actor=f.actor,indices=(),amounts=());grants,wallets,tickets,sizes,_=common.plan(r,selected=(0,0)if r.get('cached_pools')else None,index=index)
        family=s.social.family_for(f.actor);key=f"{family['id']:016x}";before,saved=deepcopy(m.store.state),m.store.path.read_bytes();want=expected(m,s.gifts,r,item,raw,grants,wallets,key)
        if failure:
            with patch.object(s.gifts,'randbelow',Mock(side_effect=tickets)),patch('native_purchase_store.os.replace',side_effect=OSError('phase146 actual gift'))as failed:self.assertLess(result(s.handle_request(0x3e80,raw)),0)
            self.assertTrue(failed.called);self.unchanged(m,before,saved)
        rng=Mock(side_effect=tickets)
        with patch.object(s.gifts,'randbelow',rng):packets=s.handle_request(0x3e80,raw)
        self.assertEqual(result(packets),0,f.case.events[-3:]);self.assertEqual(m.store.state,want);self.assertEqual(rng.call_args_list,[call(n)for n in sizes])
        if 'family_contribution'in r:self.assertIn(family_protocol.build_self_contribution(_family_contribution(want.social,key),notify=True),packets)
        saved=m.store.path.read_bytes()
        with patch.object(s.gifts,'randbelow',side_effect=AssertionError('actual replay drew')):self.assertEqual(result(s.handle_request(0x3e80,raw)),0)
        self.unchanged(m,want,saved);return s.gifts.nonce,raw

    def compensation(self,f,s,m,*,failure=False):
        import meridian_item_compensation as compensation
        import family_drunk_mail_protocol as wire
        count=self.stock(m,1083911);self.assertGreater(count,0)
        s.handle_request(wire.LIST_REQ,retired.RetiredAppraisalSessions.mail_request(self,f,wire.LIST_REQ));self.assertEqual(self.stock(m,1083911),0)
        row,=[r for r in compensation.incoming(m.store.state.meridian_compensation_mail,f.actor)if r['item']==1083911]
        self.assertEqual((row['mail_template'],row['money_attachments']),(10007,((1,count*10000),)))
        raw=retired.RetiredAppraisalSessions.mail_request(self,f,wire.CLAIM_REQ,row,wire.CLAIM_MONEY);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
        if failure:
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase146 compensation'))as failed:self.assertNotIn(wire.claim_result(row['id']),s.handle_request(wire.CLAIM_REQ,raw))
            self.assertTrue(failed.called);self.unchanged(m,before,saved)
        self.assertIn(wire.claim_result(row['id']),s.handle_request(wire.CLAIM_REQ,raw));self.assertEqual(m.store.state.wallets['bound_silver'],before.wallets['bound_silver']+count*10000)
        before,saved=deepcopy(m.store.state),m.store.path.read_bytes();s.handle_request(wire.CLAIM_REQ,raw);self.unchanged(m,before,saved)
        return count,raw

    def test_all73_actual_career_sources_both_flags_guild_projection_mail_and_cold(self):
        self.consumer_cases=[]
        for flags in(0,1):
            f,s,m,base=self.make_fixture()
            try:
                history=[];family=deepcopy(s.social.family_for(f.actor));key=f"{family['id']:016x}";total=_family_contribution(base.social,key)
                for index,tid in enumerate(self.baseline['candidate_ids']):
                    self.grant(f,m,tid,flags=flags);history.append(self.gift(f,s,m,tid,index=index%6,failure=index==0));total+=self.rules['items'][str(tid)]['family_contribution']
                    self.assertEqual(_family_contribution(m.store.state.social,key),total)
                    self.consumer_cases.append(dict(source=tid,flags=flags,guild=key,contribution=self.rules['items'][str(tid)]['family_contribution'],random_choice=index%6,career_session=True))
                projected=deepcopy(family);next(row for row in projected['members']if row['id']==f.actor)['contribution']=total;self.assertEqual(s.social.family_for(f.actor),projected)
                self.assertEqual(s.handle_request(family_protocol.SELF_CONT_REQ,self.packet(f,family_protocol.SELF_CONT_REQ,bytes(1))),[family_protocol.build_self_contribution(total)])
                count,claim=self.compensation(f,s,m,failure=True);want=deepcopy(m.store.state);s,m=self.cold(f,s,m);self.replay(s,m,history)
                self.assertEqual(m.store.state.social,want.social);self.assertEqual(m.store.state.wallets,want.wallets)
                import family_drunk_mail_protocol as wire
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes();s.handle_request(wire.CLAIM_REQ,claim);self.unchanged(m,before,saved)
                self.consumer_cases.append(dict(flags=flags,retired_item=1083911,compensated=count,bound_silver=count*10000,cold_replay_sources=len(history)))
            finally:s.close()
        self.assertEqual(len(self.consumer_cases),148)

    def test_actual_six_wrappers_to_original_shenbing_two_growth_materials_and_soul_use(self):
        from native_shenbing_catalog import ShenbingCatalog
        catalog=ShenbingCatalog();self.consumer_cases=[]
        for flags in(0,1):
            f,s,m,base=self.make_fixture();base.wallets['shenbing_soul']=10000
            try:
                for index in range(6):
                    m.store._commit(deepcopy(base));m._restore();tid=1001338 if index<3 else 1001590
                    self.grant(f,m,tid,flags=flags);history=[self.gift(f,s,m,tid,index=index,failure=index==0)]
                    wrapper=self.rules['items'][str(tid)]['cached_pools'][0]['groups'][0]['choices'][index]['grants'][0]['template_id'];history.append(self.gift(f,s,m,wrapper))
                    target=self.rules['items'][str(wrapper)]['grants'][0]['template_id'];self.assertEqual(self.stock(m,target),1)
                    matches=[r for r in catalog.child_levels.values()if r['m_nZhiliaoLevel']==1 and target in r['dwCostItemIdArray']]
                    row,=matches;chapter=row['m_nZhiliaoId'];actions=[self.shenbing(f,s,m,catalog,dict(action='activate_shenbing',value=catalog.parents[chapter]))]
                    actions.append(self.shenbing(f,s,m,catalog,dict(action='activate_zhiliao',value=chapter),failure=index==0));self.assertEqual(self.stock(m,target),0)
                    material=10701023 if index<3 else 10701026;start=self.stock(m,material)
                    for action in('jinggong','zhuomo'):
                        item=next(i for i in m.store.state.items if i.template_id==material);self.advance(f);self.material(f,s,m,item,action,1,failure=index in(0,3))
                    self.assertEqual(self.stock(m,material),start-2)
                    if self.stock(m,1083911):self.compensation(f,s,m,failure=index==3)
                    want=deepcopy(m.store.state);s,m=self.cold(f,s,m);self.replay(s,m,history);self.assertEqual(m.store.state.shenbing,want.shenbing);self.assertEqual(m.store.state.wallets,want.wallets)
                    self.consumer_cases.append(dict(source=tid,flags=flags,wrapper=wrapper,material=target,chapter=chapter,actions=actions,growth_material=material,jinggong_used=1,zhuomo_used=1,cold=True))
            finally:s.close()
        self.assertEqual(len(self.consumer_cases),12)

    def test_all73_actual_no_guild_retains_entire_gift_and_all_rewards(self):
        f,s,m,base=self.make_fixture(family=False)
        try:
            for tid in self.baseline['candidate_ids']:
                m.store._commit(deepcopy(base));m._restore();self.grant(f,m,tid);item=next(i for i in m.store.state.items if i.template_id==tid);self.advance(f);f.tick+=1
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes();_,_,tickets,_,_=common.plan(self.rules['items'][str(tid)])
                with patch.object(s.gifts,'randbelow',Mock(side_effect=tickets)):self.assertLess(result(s.handle_request(0x3e80,request(tick=f.tick,slot=item.position,actor=f.actor,indices=(),amounts=()))),0)
                self.unchanged(m,before,saved)
        finally:s.close()

if __name__=='__main__':unittest.main()
