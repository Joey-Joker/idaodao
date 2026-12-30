from collections import Counter
from copy import deepcopy
from dataclasses import replace
from functools import cache
from hashlib import sha256
from pathlib import Path
import json, struct, unittest
from unittest.mock import Mock, call, patch

from gift_catalog import load_catalog, reward_grants
from gift_cached_random_rules import compile_cached, compile_level_cached, draw_cached
from gift_simple_rules import compile_xiuwei, XIUWEI_LIMIT_SOURCE
from gm_core import execute
from jingmai_protocol import build_xiuwei_sync
from native_item_lifetime import initial_fields, rules as lifetimes
from native_mall_catalog import MallCatalog
from static import test_phase114_batch as common
from static import test_phase131_batch as sessions
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
read=lambda p:json.loads(Path(p).read_bytes())

@cache
def resources():return read(OUT/'phase133_batch_baseline_20261203.json'),load_catalog(),MallCatalog()

def effective(rule,level):
    return next(v['rule']for v in rule['level_variants']if v['min_level']<=level<=v['max_level'])if 'level_variants'in rule else rule

def variants(rule):return rule.get('level_variants',[dict(min_level=1,max_level=255,rule=rule)])

class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp

    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()

    def connect(self,tid,*args,**kwargs):
        m,g,r=common.BatchRules.connect(self,tid,*args,**kwargs)
        if str(tid)in self.baseline['new_lifetimes']:
            m.store.state.items=[replace(i,expire_time=initial_fields(tid,self.wall[0])[0])if i.template_id==tid and not(i.expire_time or i.expire_duration)else i for i in m.store.state.items];m._restore()
        return m,g,r

    def test_original26_rules106_records41_pools_and4369_old_rules_preserved(self):
        b=self.baseline
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(4395,2087))
        self.assertEqual((len(b['original_rows']),len(b['original_pools'])),(106,41))
        self.assertEqual(set(self.rules['items'])-set(b['existing_rule_sha256']),set(b['expected_rules']))
        self.assertEqual(set(self.rules['unsupported']),set(b['prior_unsupported_ids'])-set(map(str,b['parent_ids'])))
        for k,v in b['expected_rules'].items():self.assertEqual(self.rules['items'][k],v,k)
        for k,v in b['existing_rule_sha256'].items():self.assertEqual(sha256(json.dumps(self.rules['items'][k],ensure_ascii=False,sort_keys=True).encode()).hexdigest(),v,k)
        self.assertEqual(lifetimes(),b['existing_lifetimes']|b['new_lifetimes'])
        for k,r in self.rules['items'].items():
            if 'level_variants'in r:
                self.assertEqual(reward_grants(r),[g for v in r['level_variants']for g in reward_grants(v['rule'])],k)
        self.assertTrue({2500007,2500018}<={g['template_id']for g in reward_grants(self.rules['items']['2500002'])})

    def test_all_parent_level_interval_ends_flags_atomic_retry_hot_and_cold(self):
        cases=0
        for tid in self.baseline['parent_ids']:
            root=self.rules['items'][str(tid)]
            for vi,v in enumerate(variants(root)):
                lo=max(v['min_level'],root['min_level']);hi=v['max_level']if 'level_variants'in root else 200
                for level in sorted({lo,hi}):
                    if lo>hi:continue
                    for flags in(0,1):
                        with self.subTest(tid=tid,level=level,flags=flags):
                            label=f'boundary-{tid}-{vi}-{level}-{flags}';m,g,_=self.connect(tid,level=level,flags=flags,label=label);m.persist()
                            r=effective(root,level);grants,wallets,tickets,sizes,_=common.plan(r)
                            raw=request(slot=7,actor=m.actor,indices=(),amounts=());before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                            want=common.expected_gift(m,g,r,before.items[0],raw,1,grants,wallets)
                            if level==lo:
                                g.randbelow=Mock(side_effect=tickets)
                                with patch('native_purchase_store.os.replace',side_effect=OSError('phase133 boundary'))as failed:self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                                self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                            g.randbelow=Mock(side_effect=tickets);self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:]);self.assertEqual(m.store.state,want);self.assertEqual(g.randbelow.call_args_list,[call(n)for n in sizes])
                            saved=m.store.path.read_bytes()
                            with patch.object(g,'randbelow',side_effect=AssertionError('hot replay drew')):self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
                            self.assertEqual((m.store.state,m.store.path.read_bytes()),(want,saved))
                            cold,h,_=self.connect(tid,level=level,flags=flags,label=label);want.items.sort(key=lambda i:i.position)
                            self.assertEqual(cold.store.state,want)
                            with patch.object(h,'randbelow',side_effect=AssertionError('cold replay drew')):self.assertEqual(result(h.handle_request(0x3e80,raw)),0)
                            self.assertEqual((cold.store.state,cold.store.path.read_bytes()),(want,saved));cases+=1
        self.assertGreater(cases,180)

    def test_every_original_cached_choice_weight_edges_and_probability_boundary(self):
        seen=set();cases=0
        for tid in self.baseline['parent_ids']:
            for v in variants(self.rules['items'][str(tid)]):
                r=v['rule']
                for pi,pool in enumerate(r.get('cached_pools',[])):
                    seen.add(pool['pool_id'])
                    for gi,group in enumerate(pool['groups']):
                        for ci in range(len(group['choices'])):
                            for edge in(False,True):
                                grants,wallets,tickets,sizes,outcomes=common.plan(r,selected=(pi,gi),index=ci,edge=edge);rng=Mock(side_effect=tickets)
                                self.assertEqual(draw_cached(r,rng,include_wallets=True),([(g,1)for g in grants],outcomes,wallets));self.assertEqual(rng.call_args_list,[call(n)for n in sizes]);cases+=1
                        if 0<group['probability']['numerator']<group['probability']['denominator']:
                            grants,wallets,tickets,sizes,outcomes=common.plan(r,selected=(pi,gi),hit=False);rng=Mock(side_effect=tickets)
                            self.assertEqual(draw_cached(r,rng,include_wallets=True),([(g,1)for g in grants],outcomes,wallets));self.assertEqual(rng.call_args_list,[call(n)for n in sizes])
        self.assertEqual(seen,set(map(int,self.baseline['original_pools'])));self.assertGreater(cases,100)

    def test_all14_pills_default_three_maximum_batches_flags_replay_and_cold(self):
        for tid in self.baseline['consumer_ids']:
            r=self.rules['items'][str(tid)]
            for flags in(0,1):
                for batch in(0,3,r['batch_max']):
                    with self.subTest(tid=tid,flags=flags,batch=batch):
                        count=batch or 1;label=f'pill-{tid}-{flags}-{batch}';m,g,_=self.connect(tid,flags=flags,count=count,label=label);m.persist()
                        raw=request(slot=7,actor=m.actor,batch=batch,indices=(),amounts=());want=common.expected_gift(m,g,r,m.store.state.items[0],raw,count,[],r['wallet_grants']);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                        if batch==3:
                            with patch('native_purchase_store.os.replace',side_effect=OSError('phase133 pill'))as failed:self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                            self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                        packets=g.handle_request(0x3e80,raw);self.assertEqual(result(packets),0);self.assertEqual(m.store.state,want);self.assertIn(build_xiuwei_sync(want.wallets['xiuwei']),packets)
                        saved=m.store.path.read_bytes();self.assertEqual(result(g.handle_request(0x3e80,raw)),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(want,saved))
                        cold,h,_=self.connect(tid,flags=flags,count=count,label=label);self.assertEqual(cold.store.state,want);self.assertEqual(result(h.handle_request(0x3e80,raw)),0);self.assertEqual((cold.store.state,cold.store.path.read_bytes()),(want,saved))

    def test_all26_original_level_batch_and_exact_cooldown_gates(self):
        for tid in self.baseline['candidate_ids']:
            root=self.rules['items'][str(tid)];r=effective(root,150)
            for name,level,batch in(('level',root['min_level']-1,1),('batch',150,r.get('batch_max',1)+1)):
                m,g,_=self.connect(tid,label=f'gate-{tid}-{name}',level=level,count=batch);m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch.object(g,'randbelow',side_effect=AssertionError('invalid request drew')):self.assertLess(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,batch=batch,indices=(),amounts=()))),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            self.mono[0]=100.;m,g,_=self.connect(tid,label=f'cooldown-{tid}',count=2);grants,wallets,tickets,_,_=common.plan(r);g.randbelow=Mock(side_effect=tickets)
            self.assertEqual(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0)
            raw=request(tick=2,slot=7,actor=m.actor,indices=(),amounts=());cd=r['cooldown_ms']/1000;self.assertGreater(cd,0)
            self.mono[0]=100.+cd-.001;before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            with patch.object(g,'randbelow',side_effect=AssertionError('cooldown drew')):self.assertLess(result(g.handle_request(0x3e80,raw)),0)
            self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));self.mono[0]=100.+cd;g.randbelow=Mock(side_effect=tickets)
            self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:])

    def test_pill_caps_passive_bonus_full_bag_and_cached_silver_capacity(self):
        for tid in self.baseline['consumer_ids']:
            r=self.rules['items'][str(tid)];cap=r['wallet_capacity_checks'][0]['maximum']
            for effect in(0,25):
                credit=r['wallet_grants'][0]['count']*3*(100+effect)//100
                for over in(0,1):
                    m,g,_=self.connect(tid,count=3,label=f'cap-{tid}-{effect}-{over}',free=[]);state=deepcopy(m.store.state);state.wallets['xiuwei']=cap-credit+over;m.store._commit(state);m._restore();saved=m.store.path.read_bytes()
                    with patch('pet_passive.max_effect',return_value=effect):packets=g.handle_request(0x3e80,request(slot=7,actor=m.actor,batch=3,indices=(),amounts=()))
                    if over:self.assertLess(result(packets),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(state,saved))
                    else:self.assertEqual((result(packets),m.store.state.wallets['xiuwei']),(0,cap))
        r=self.rules['items']['1000726'];choices=[((pi,gi),ci)for pi,p in enumerate(r['cached_pools'])for gi,g in enumerate(p['groups'])for ci in range(len(g['choices']))]
        selected,index=max(choices,key=lambda c:sum(w['count']for w in common.plan(r,selected=c[0],index=c[1])[1]));grants,wallets,tickets,_,_=common.plan(r,selected=selected,index=index)
        credit=sum(w['count']for w in wallets if w['currency']=='bound_silver');cap=next(c['maximum']for c in r['wallet_capacity_checks']if c['currency']=='bound_silver');self.assertGreater(credit,0)
        for over in(0,1):
            m,g,_=self.connect(1000726,label=f'silver-cap-{over}');state=deepcopy(m.store.state);state.wallets['bound_silver']=cap-credit+over;m.store._commit(state);m._restore();saved=m.store.path.read_bytes();g.randbelow=Mock(side_effect=tickets)
            code=result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=())))
            if over:self.assertLess(code,0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(state,saved))
            else:self.assertEqual((code,m.store.state.wallets['bound_silver']),(0,cap))

    def test_all12_acquisition_clocks_exact_expiry_and_bag_capacity(self):
        for tid in self.baseline['parent_ids']:
            root=self.rules['items'][str(tid)];r=effective(root,150);duration=self.baseline['new_lifetimes'][str(tid)]['expire_duration']
            for delta in(-1,0):
                m,g,_=self.connect(tid,label=f'expiry-{tid}-{delta}');item=m.store.state.items[0];self.assertEqual((item.expire_time,item.expire_duration),(int(self.wall[0])+duration,0));self.wall[0]=item.expire_time+delta;m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes();_,_,tickets,_,_=common.plan(r);g.randbelow=Mock(side_effect=tickets)
                code=result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=())))
                if delta==0:self.assertLess(code,0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));g.randbelow.assert_not_called()
                else:self.assertEqual(code,0)
            grants,_,tickets,_,_=common.plan(r);totals=Counter()
            for g in grants:totals[g['template_id']]+=g['count']
            slots=sum((n+max(1,self.mall_catalog.policies[t].stack_limit)-1)//max(1,self.mall_catalog.policies[t].stack_limit)for t,n in totals.items())
            if slots>1:
                for extra in(-1,0):
                    m,g,_=self.connect(tid,label=f'slots-{tid}-{extra}',free=[p for p in range(32)if p!=7][:slots-1+extra]);m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes();g.randbelow=Mock(side_effect=tickets)
                    code=result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=())))
                    if extra:self.assertLess(code,0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                    else:self.assertEqual(code,0)

    def test_exact_scripts_conditions_costs_and_lifetimes_are_guarded(self):
        b=self.baseline;rows=read(ROOT/'static/gifts/item_gift_rows.json')['items'];pol=read(ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json');bindings={int(k):v['binding']for k,v in pol.items()};limits=read(XIUWEI_LIMIT_SOURCE)['tables']['xiuwei_limits'];audit=read(ROOT/'static/mall/original_resource_audit_20261111.json');audit['item_policies']=pol;pools={int(k):v for k,v in b['original_pools'].items()};restored={k:{f:v[f]or 0 for f in('expire_type','expire_duration','expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes')}for k,v in lifetimes().items()}
        for tid in b['candidate_ids']:
            row=rows[str(tid)]
            def compile_rule(row,local=audit):
                if tid in b['consumer_ids']:return compile_xiuwei(row,self.mall_catalog.items,bindings,limits)
                fn=compile_cached if tid==1000726 else compile_level_cached
                return fn(row,self.mall_catalog.items,local,decoded_pools=pools,restored_lifetimes=restored)
            self.assertEqual(compile_rule(row),self.rules['items'][str(tid)])
            for change in(dict(condition='return UnknownCondition()'),dict(other_effect=row['other_effect']+'UnknownCall()'),dict(cost_item=1),dict(other_batch_effect='UnknownCall()')):
                with self.assertRaises(ValueError):compile_rule(dict(row,**change))
            if tid in b['parent_ids']:
                changed=deepcopy(audit);changed['item_policies'][str(tid)]['expire_duration']+=1
                with self.assertRaises(ValueError):compile_rule(row,changed)

class BatchSessions(unittest.TestCase):
    make_fixture=sessions.BatchSessions.make_fixture
    enter=sessions.BatchSessions.enter
    packet=sessions.BatchSessions.packet
    cold=sessions.BatchSessions.cold
    advance=sessions.BatchSessions.advance
    unchanged=sessions.BatchSessions.unchanged
    replay=sessions.BatchSessions.replay

    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()

    def gift(self,f,s,m,tid,*,count=1,selected=None,index=0,failure=False):
        item=next(i for i in m.store.state.items if i.template_id==tid);r=effective(self.rules['items'][str(tid)],f.role['level']);self.advance(f);f.tick+=1
        raw=request(tick=f.tick,slot=item.position,batch=count,actor=f.actor,indices=(),amounts=());grants,wallets,tickets,sizes,_=common.plan(r);before,saved=deepcopy(m.store.state),m.store.path.read_bytes();want=common.expected_gift(m,s.gifts,r,item,raw,count,grants,wallets)
        if selected is not None:
            grants,wallets,tickets,sizes,_=common.plan(r,selected=selected,index=index);want=common.expected_gift(m,s.gifts,r,item,raw,count,grants,wallets)
        if failure:
            with patch.object(s.gifts,'randbelow',Mock(side_effect=tickets)):
                with patch('native_purchase_store.os.replace',side_effect=OSError('phase133 session'))as failed:self.assertLess(result(s.handle_request(0x3e80,raw)),0)
            self.assertTrue(failed.called);self.unchanged(m,before,saved)
        rng=Mock(side_effect=tickets)
        with patch.object(s.gifts,'randbelow',rng):packets=s.handle_request(0x3e80,raw)
        self.assertEqual(result(packets),0,f.case.events[-3:]);self.assertEqual(m.store.state,want);self.assertEqual(rng.call_args_list,[call(n)for n in sizes])
        if any(w['currency']=='xiuwei'for w in wallets):self.assertIn(build_xiuwei_sync(want.wallets['xiuwei']),packets)
        saved=m.store.path.read_bytes()
        with patch.object(s.gifts,'randbelow',side_effect=AssertionError('session replay drew')):self.assertEqual(result(s.handle_request(0x3e80,raw)),0)
        self.unchanged(m,want,saved);return s.gifts.nonce,raw

    def test_actual_all14_parent_pill_jingmai_spending_routes_both_flags_and_cold(self):
        targets={}
        for tid in self.baseline['parent_ids']:
            for v in variants(self.rules['items'][str(tid)]):
                level=max(41,v['min_level'],v['rule']['min_level'])
                if level>min(v['max_level'],200):continue
                r=v['rule']
                for pi,p in enumerate(r.get('cached_pools',[])):
                    for gi,g in enumerate(p['groups']):
                        for ci,c in enumerate(g['choices']):
                            for grant in c['grants']:
                                if grant['template_id']in self.baseline['consumer_ids']:targets.setdefault(grant['template_id'],(tid,level,(pi,gi),ci))
        self.assertEqual(set(targets),set(self.baseline['consumer_ids']))
        for flags in(0,1):
            f,s,m,base=self.make_fixture()
            try:
                for pill,(tid,level,selected,index)in targets.items():
                    s.close();f.role['level']=level;m.store._commit(deepcopy(base));s,m=self.enter(f);f.tick+=1;execute(m,dict(action='grant',template_id=tid,count=1,bound=flags),f'{1330000000+f.tick:032x}');source=next(i for i in m.store.state.items if i.template_id==tid);self.assertEqual(source.expire_time,int(f.wall[0])+self.baseline['new_lifetimes'][str(tid)]['expire_duration'])
                    history=[self.gift(f,s,m,tid,selected=selected,index=index,failure=True)];item=next(i for i in m.store.state.items if i.template_id==pill);count=item.count;self.assertEqual((item.expire_time,item.expire_duration),(0,0));balance=m.store.state.wallets['xiuwei'];history.append(self.gift(f,s,m,pill,count=count,failure=True));self.assertEqual(m.store.state.wallets['xiuwei'],balance+self.rules['items'][str(pill)]['wallet_grants'][0]['count']*count)
                    raw=self.packet(f,0x458c,struct.pack('>BBBBH',0,3,0,0,0));before=deepcopy(m.store.state);packets=s.handle_request(0x458c,raw);response=next(p for p in packets if int.from_bytes(p[4:8],'big')==0x458d);self.assertEqual(struct.unpack_from('>i',response,12)[0],0);self.assertEqual(m.store.state.wallets['xiuwei'],before.wallets['xiuwei']-1);self.assertEqual(m.store.state.cultivation['jingmai']['nodes'],[dict(channel=3,position=0,level=1)]);want,saved=deepcopy(m.store.state),m.store.path.read_bytes();s.handle_request(0x458c,raw);self.unchanged(m,want,saved)
                    s,m=self.cold(f,s,m);self.replay(s,m,history);self.assertEqual(m.store.state.wallets['xiuwei'],want.wallets['xiuwei']);self.assertEqual(m.store.state.cultivation['jingmai'],want.cultivation['jingmai'])
            finally:s.close()

if __name__=='__main__':unittest.main()
