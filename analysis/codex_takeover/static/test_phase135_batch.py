from copy import deepcopy
from functools import cache
from hashlib import sha256
from pathlib import Path
import json,struct,unittest
from unittest.mock import Mock,call,patch

from gift_catalog import load_catalog,reward_grants
from gift_cached_random_rules import compile_cached,draw_cached
from gift_simple_rules import compile_simple
from native_item_lifetime import rules as lifetimes,initial_fields
from timed_fashion_catalog import aliases
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from fashion_protocol import build_set_wire
from role_fashion_projection import project_role_fashion
import native_recovery_medicine as medicine
from static import test_phase114_batch as common
from static import test_phase130_batch as prior
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
read=lambda p:json.loads(Path(p).read_bytes())

@cache
def resources():return read(OUT/'phase135_batch_baseline_20261203.json'),load_catalog(),MallCatalog(),read(OUT/'phase135_test_plan_20261203.json')

class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    connect=common.BatchRules.connect
    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog,cls.plan=resources()

    def test_53_exact_rules233_original_rows36_pools_and4408_prior_hashes(self):
        b=self.baseline
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(4461,2021))
        self.assertEqual((len(b['candidate_ids']),len(b['original_rows']),len(b['original_pools'])),(53,233,36))
        self.assertEqual(set(self.rules['items'])-set(b['existing_rule_sha256']),set(b['expected_rules']))
        self.assertEqual(set(self.rules['unsupported']),set(b['prior_unsupported_ids'])-set(b['expected_rules']))
        for k,v in b['expected_rules'].items():self.assertEqual(self.rules['items'][k],v,k);self.assertEqual(v['script'],b['original_rows'][k]['row']['OtherEffect'])
        for k,h in b['existing_rule_sha256'].items():self.assertEqual(sha256(json.dumps(self.rules['items'][k],ensure_ascii=False,sort_keys=True).encode()).hexdigest(),h,k)
        binaries={p:(ROOT/p).read_bytes()for p in{v['source']for v in b['original_rows'].values()}}
        for k,v in b['original_rows'].items():
            p=v['policy'];self.assertEqual(len(v['row']),233);self.assertFalse(p['count_limit_id'])
            self.assertEqual(sha256(binaries[v['source']][p['source_offset']:p['source_offset']+p['source_size']]).hexdigest(),v['slice_sha256'],k)
        pools={str(r['m_nId']):r for r in read(ROOT/'static/gifts/npc401_resources_20261112/NpcDropTableClient_Retail_rows.json')}
        for k,v in b['original_pools'].items():self.assertEqual(pools[k],v)

    def test_all_cached_weight_ends_probability_edges_and_repeated_draws(self):
        checked=0
        for tid in self.baseline['cached_source_ids']:
            r=self.rules['items'][str(tid)]
            for pi,pool in enumerate(r['cached_pools']):
                for gi,g in enumerate(pool['groups']):
                    for ci in range(len(g['choices'])):
                        for edge in(False,True):
                            grants,wallets,tickets,sizes,outcomes=common.plan(r,selected=(pi,gi),index=ci,edge=edge);rng=Mock(side_effect=tickets)
                            self.assertEqual(draw_cached(r,rng,include_wallets=True),([(v,1)for v in grants],outcomes,wallets[len(r['wallet_grants']):]))
                            self.assertEqual(rng.call_args_list,[call(n)for n in sizes]);checked+=1
                    n,d=g['probability']['numerator'],g['probability']['denominator']
                    if 0<n<d:
                        for hit in(False,True):
                            grants,wallets,tickets,sizes,outcomes=common.plan(r,selected=(pi,gi),hit=hit);rng=Mock(side_effect=tickets)
                            self.assertEqual(draw_cached(r,rng,include_wallets=True),([(v,1)for v in grants],outcomes,wallets[len(r['wallet_grants']):]))
                            self.assertEqual(rng.call_args_list,[call(n)for n in sizes])
        self.assertGreater(checked,100)
        for key,count in(('2490187',4),('2490188',2),('2490189',4),('2490191',3)):
            self.assertEqual(len(self.rules['items'][key]['cached_pools']),count)

    def test_every_source_every_branch_both_flags_commits_exact_state_and_binding(self):
        cases=0
        for tid in self.baseline['candidate_ids']:
            r=self.rules['items'][str(tid)];variants=[(None,0)]
            for pi,pool in enumerate(r.get('cached_pools',[])):
                for gi,g in enumerate(pool['groups']):variants.extend(((pi,gi),ci)for ci in range(len(g['choices'])))
            for selected,index in variants:
                for flags in(0,1):
                    m,g,_=self.connect(tid,flags=flags,label=f'branch-{tid}-{selected}-{index}-{flags}');raw=request(slot=7,actor=m.actor,indices=(),amounts=())
                    grants,wallets,tickets,sizes,_=common.plan(r,selected=selected,index=index);want=common.expected_gift(m,g,r,m.store.state.items[0],raw,1,grants,wallets);g.randbelow=Mock(side_effect=tickets)
                    self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:]);self.assertEqual(m.store.state,want);self.assertEqual(g.randbelow.call_args_list,[call(n)for n in sizes]);cases+=1
                    for item in m.store.state.items:self.assertEqual((item.expire_time,item.expire_duration),initial_fields(item.template_id,self.wall[0]))
        self.assertEqual(cases,self.plan['all_scenario_count']*2)

    def test_all53_both_flags_default_single_full_state_rollback_retry_hot_cold(self):
        for tid in self.baseline['candidate_ids']:
            r=self.rules['items'][str(tid)]
            for flags in(0,1):
                for batch in(0,1):
                    label=f'atomic-{tid}-{flags}-{batch}';m,g,_=self.connect(tid,flags=flags,label=label);m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes();raw=request(slot=7,batch=batch,actor=m.actor,indices=(),amounts=())
                    grants,wallets,tickets,sizes,_=common.plan(r);want=common.expected_gift(m,g,r,before.items[0],raw,1,grants,wallets);g.randbelow=Mock(side_effect=tickets)
                    with patch('native_purchase_store.os.replace',side_effect=OSError('phase135 batch save'))as failed:self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                    self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));g.randbelow=Mock(side_effect=tickets)
                    self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:]);self.assertEqual(m.store.state,want);saved=m.store.path.read_bytes()
                    with patch.object(g,'randbelow',side_effect=AssertionError('hot replay drew')):self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
                    self.assertEqual((m.store.state,m.store.path.read_bytes()),(want,saved));cold,h,_=self.connect(tid,flags=flags,label=label);want.items.sort(key=lambda i:i.position);self.assertEqual(cold.store.state,want)
                    with patch.object(h,'randbelow',side_effect=AssertionError('cold replay drew')):self.assertEqual(result(h.handle_request(0x3e80,raw)),0)
                    self.assertEqual((cold.store.state,cold.store.path.read_bytes()),(want,saved))

    def test_all53_original_level_batch_full_bag_and_exact_cooldown_gates(self):
        for tid in self.baseline['candidate_ids']:
            r=self.rules['items'][str(tid)]
            for label,level,batch in [('batch',150,2)]+([('level',r['min_level']-1,1)]if r['min_level']>1 else[]):
                m,g,_=self.connect(tid,label=f'{label}-{tid}',level=level);m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch.object(g,'randbelow',side_effect=AssertionError('invalid request drew')):self.assertLess(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,batch=batch,indices=(),amounts=()))),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            self.mono[0]=100.;m,g,_=self.connect(tid,count=2,label=f'cooldown-{tid}');_,_,tickets,_,_=common.plan(r);g.randbelow=Mock(side_effect=tickets);self.assertEqual(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0)
            raw=request(tick=2,slot=7,actor=m.actor,indices=(),amounts=());cd=r['cooldown_ms']/1000
            if cd:
                self.mono[0]=100.+cd-.001;before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch.object(g,'randbelow',side_effect=AssertionError('cooldown drew')):self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            self.mono[0]=100.+cd;g.randbelow=Mock(side_effect=tickets);self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
            m,g,_=self.connect(tid,count=2,label=f'full-bag-{tid}',free=[]);m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes();g.randbelow=Mock(side_effect=tickets)
            self.assertLess(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))

    def test_each_wallet_capacity_boundary_preserves_whole_source_transaction(self):
        from native_purchase_store import MAX_MONEY
        checked=0
        for tid in self.baseline['candidate_ids']:
            r=self.rules['items'][str(tid)];_,wallets,tickets,_,_=common.plan(r)
            for w in wallets:
                maximum=next((v['maximum']for v in r.get('wallet_capacity_checks',[])if v['currency']==w['currency']),MAX_MONEY)
                for over in(0,1):
                    m,g,_=self.connect(tid,label=f'wallet-{tid}-{w["currency"]}-{over}');draft=deepcopy(m.store.state);draft.wallets[w['currency']]=maximum-w['count']+over;m.store._commit(draft);m._restore();before,saved=deepcopy(m.store.state),m.store.path.read_bytes();g.randbelow=Mock(side_effect=tickets)
                    code=result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=())))
                    if over:self.assertLess(code,0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                    else:self.assertEqual(code,0);self.assertEqual(m.store.state.wallets[w['currency']],maximum)
                    checked+=1
        self.assertGreater(checked,10)

    def test_complete_original_scripts_policies_and_unknown_effects_stay_strict(self):
        b=self.baseline;rows=read(ROOT/'static/gifts/item_gift_rows.json')['items'];pol={k:v['policy']for k,v in b['original_rows'].items()};bindings={int(k):v['binding']for k,v in pol.items()};pools={int(k):v for k,v in b['original_pools'].items()};limits=read(ROOT/'static/mall/original_resource_audit_20261111.json')['money_limits'];restored={k:{f:v[f]or 0 for f in('expire_type','expire_duration','expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes')}for k,v in lifetimes().items()}
        for key,want in b['expected_rules'].items():
            row=rows[key]
            if want['mode']=='native_cached_random':
                audit=dict(item_policies=pol,npc_drop_client=dict(matches=[]),money_limits=limits)
                def compile_rule(value):return compile_cached(value,self.mall_catalog.items,audit,decoded_pools=pools,restored_lifetimes=restored)
            else:
                def compile_rule(value):return compile_simple(value,self.mall_catalog.items,bindings,money_limits=limits)
            self.assertEqual(compile_rule(row),want)
            for change in(dict(condition='return UnrecoveredCondition()'),dict(other_effect=row['other_effect']+'UnrecoveredCall()'),dict(cost_item=1),dict(skill=999),dict(other_batch_effect='Unknown()')):
                with self.assertRaises(ValueError):compile_rule(dict(row,**change))

    def test_13_aliases_match228_functional_fields_keep_original_binding_properties_and_lifetimes(self):
        b=self.baseline;current=aliases();allowed={'dwStringID','szName','szExplain','enumExpireType','nExpireDuration'}
        self.assertEqual(set(current)-set(b['existing_aliases']),set(b['new_aliases']))
        for k,v in b['existing_aliases'].items():self.assertEqual(current[k],v)
        self.assertEqual(lifetimes(),b['existing_lifetimes']|b['new_lifetimes'])
        for key,v in b['new_aliases'].items():
            row,canonical=v['row'],v['canonical_row'];self.assertFalse({f for f in row if row[f]!=canonical[f]}-allowed)
            self.assertEqual(current[key],self.plan['aliases'][key]);self.assertEqual((row['enumExpireType'],canonical['enumExpireType']),(3,0))
            for f in('enumBinding','Property1','Property2','Property3','szPositionArray','enumSexDemandArray','szMartialArtDemandArray'):self.assertEqual(row[f],canonical[f])
            self.assertEqual(initial_fields(int(key),1796011200),(0,row['nExpireDuration']))
        self.assertEqual({v['expire_duration']for v in b['new_lifetimes'].values()},{604800,2592000})

class BatchSessions(unittest.TestCase):
    make_fixture=prior.BatchSessions.make_fixture
    enter=prior.BatchSessions.enter
    packet=prior.BatchSessions.packet
    cold=prior.BatchSessions.cold
    advance=prior.BatchSessions.advance
    unchanged=prior.BatchSessions.unchanged
    replay=prior.BatchSessions.replay
    source=prior.BatchSessions.source
    gift=prior.BatchSessions.gift
    ack=prior.BatchSessions.ack
    collect=prior.BatchSessions.collect
    @classmethod
    def setUpClass(cls):
        b,cls.rules,cls.mall_catalog,cls.plan=resources();cls.baseline=dict(b,original_aliases=cls.plan['aliases'])

    def test_all13_actual_timed_rewards_collect_both_paths_presets_rollback_cold_and_exact_expiry(self):
        required=set(self.baseline['new_aliases'])
        for flags in(0,1):
            f,s,m,base=self.make_fixture();seen=set();last=[]
            try:
                for case in self.plan['cases']:
                    if not(set(case['targets'])&required-seen):continue
                    m.store._commit(deepcopy(base));m._restore();s.fashion.completed.clear();s.fashion.expiry_seen.clear()
                    selected=tuple(case['selected'])if case['selected']is not None else None;last=[self.source(f,s,m,case['parent'],flags,selected=selected,index=case['index'])];ids=[0]*35;ends={}
                    for index,item in enumerate([i for i in m.store.state.items if str(i.template_id)in required-seen]):
                        _,_,alias,end=self.collect(f,s,m,item,legacy=bool(flags),failure=index==0);seen.add(str(item.template_id));slot=alias['positions'][0];ids[slot-16]=alias['fashion_id'];ends[slot]=(alias,end)
                    wire=build_set_wire(ids);self.assertEqual(self.ack(s.handle_request(0x48a,self.packet(f,0x48a,bytes([2,1])+wire+bytes(4)))),0);self.assertEqual(self.ack(s.handle_request(0x48a,self.packet(f,0x48a,struct.pack('>BBi',3,1,0)))),0)
                    owned=deepcopy(m.store.state.fashion_owned);loaded=PurchaseStore(m.store.path,m.actor,self.mall_catalog.policies,wall_clock=lambda:f.wall[0],mono_clock=lambda:f.mono[0]);self.assertEqual(loaded.state.fashion_owned,owned);self.assertEqual(loaded.state.fashion_sets,m.store.state.fashion_sets)
                    for slot,(alias,end)in ends.items():
                        self.assertEqual(project_role_fashion(loaded.state,now=end-1)['equipment'][slot],alias['canonical_template']);self.assertEqual(project_role_fashion(loaded.state,now=end)['equipment'][slot],0)
                self.assertEqual(seen,required);s,m=self.cold(f,s,m);self.replay(s,m,last);self.assertEqual(m.store.state.fashion_owned,owned)
                self.advance(f,max(end for _,end in ends.values())-f.wall[0]);s.close();s,m=self.enter(f);self.replay(s,m,last);self.assertEqual(m.store.state.fashion_owned,owned)
                for slot in ends:self.assertEqual(project_role_fashion(m.store.state,now=f.wall[0])['equipment'][slot],0)
            finally:s.close()

    def test_all_seven_existing_medicines_from_actual_parents_recover_consume_and_cold(self):
        required=set(self.baseline['existing_recovery_medicine_consumers'])
        for flags in(0,1):
            f,s,m,base=self.make_fixture();seen=set();last=[]
            try:
                for case in self.plan['cases']:
                    if not(set(case['targets'])&required-seen):continue
                    m.store._commit(deepcopy(base));m._restore();selected=tuple(case['selected'])if case['selected']is not None else None;last=[self.source(f,s,m,case['parent'],flags,selected=selected,index=case['index'])]
                    for key in sorted(set(case['targets'])&required-seen,key=int):
                        tid=int(key);item=next(i for i in m.store.state.items if i.template_id==tid);immediate=tid in medicine.IMMEDIATE;power=medicine.IMMEDIATE[tid][0]if immediate else medicine.MEDICINES[tid][0]
                        self.advance(f,max([0.,*(end-f.mono[0]+.001 for end in m.store.state.ready_at.values())]));draft=deepcopy(m.store.state);maximum=draft.powers[power][1];draft.powers[power]=(1,maximum);m.store._commit(draft);m._restore()
                        before=deepcopy(m.store.state);count=sum(i.count for i in before.items if i.template_id==tid);amount=medicine.IMMEDIATE[tid][1]if immediate else maximum//2
                        if power==0:amount=m.items.bag.effect_handler.received_heal(amount)
                        f.tick+=1;raw=request(tick=f.tick,slot=item.position,actor=f.actor,indices=(),amounts=());self.assertEqual(result(s.handle_request(0x3e80,raw)),0,f.case.events[-3:]);self.assertEqual(m.store.state.powers[power],(min(maximum,1+amount),maximum));self.assertEqual(sum(i.count for i in m.store.state.items if i.template_id==tid),count-1);self.assertEqual(m.store.state.wallets,before.wallets)
                        after,saved=deepcopy(m.store.state),m.store.path.read_bytes();self.assertEqual(result(s.handle_request(0x3e80,raw)),0);self.unchanged(m,after,saved)
                        loaded=PurchaseStore(m.store.path,m.actor,self.mall_catalog.policies,wall_clock=lambda:f.wall[0],mono_clock=lambda:f.mono[0]);self.assertEqual(loaded.state.powers,m.store.state.powers);self.assertEqual(loaded.state.medicine_recoveries,m.store.state.medicine_recoveries)
                        if not immediate:
                            self.assertEqual(m.store.state.medicine_recoveries[tid],round(f.wall[0]*1000)+medicine.TICK_MS);self.advance(f,medicine.TICK_MS/1000);self.assertTrue(medicine.poll(s));self.assertNotIn(tid,m.store.state.medicine_recoveries);self.assertEqual(m.store.state.powers[power],(min(maximum,1+2*amount),maximum))
                        seen.add(key)
                self.assertEqual(seen,required);powers=deepcopy(m.store.state.powers);s,m=self.cold(f,s,m);self.replay(s,m,last);self.assertEqual(m.store.state.powers,powers)
            finally:s.close()

    def test_both_complete_parent_chains_both_flags_open_actual_prior_rewards(self):
        for flags in(0,1):
            f,s,m,base=self.make_fixture()
            try:
                for chain in(range(1000662,1000668),range(2490187,2490192)):
                    m.store._commit(deepcopy(base));m._restore();history=[self.source(f,s,m,chain[0],flags)]
                    for tid in list(chain)[1:]:
                        self.assertTrue(any(i.template_id==tid for i in m.store.state.items));history.append(self.gift(f,s,m,tid))
                    loaded=PurchaseStore(m.store.path,m.actor,self.mall_catalog.policies,wall_clock=lambda:f.wall[0],mono_clock=lambda:f.mono[0]);self.assertEqual(loaded.state.receipts,m.store.state.receipts)
                s,m=self.cold(f,s,m);self.replay(s,m,history)
            finally:s.close()
