from copy import copy,deepcopy
from dataclasses import asdict
from functools import cache
from hashlib import sha256
from pathlib import Path
import json,struct,unittest
from unittest.mock import Mock,call,patch

from gift_catalog import load_catalog,reward_grants
from gift_cached_random_rules import compile_level_cached,draw_cached,LIFETIME
from gift_decoded_cached_rules import compile_pool
from gm_core import execute
from jingmai_protocol import build_xiuwei_sync
from native_item_lifetime import rules as lifetimes,initial_fields
from native_mall_catalog import MallCatalog
from timed_fashion_catalog import aliases
from native_equipment_catalog import EquipmentCatalog
from role_fashion_projection import project_role_fashion
from fashion_protocol import build_set_wire
from static import test_phase114_batch as common
from static import test_phase116_batch as sessions
from static import test_phase124_batch as timed
from static import test_phase58_growth_bundles as fixture
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1]; OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
read=lambda p:json.loads(Path(p).read_bytes())
canonical=lambda v:json.dumps(v,sort_keys=True,ensure_ascii=False)
@cache
def resources():return read(OUT/'phase144_batch_baseline_20261203.json'),load_catalog(),MallCatalog()

def variants(rule):return rule.get('level_variants',[dict(min_level=rule['min_level'],max_level=200,rule=rule)])
def effective(rule,level):return next(v['rule']for v in variants(rule)if v['min_level']<=level<=v['max_level'])

class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    connect=common.BatchRules.connect
    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()

    def test_exact_three_additions98_original_records4507_unchanged_and_backlog(self):
        b=self.baseline; self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(4510,1976))
        self.assertEqual(set(self.rules['items'])-b['existing_rule_sha256'].keys(),set(b['expected_rules']))
        self.assertEqual(set(self.rules['unsupported']),set(b['prior_unsupported_ids'])-set(map(str,b['candidate_ids'])))
        self.assertNotIn('2500006',b['prior_unsupported_ids'])
        for k,v in b['expected_rules'].items():self.assertEqual(self.rules['items'][k],v,k)
        for k,h in b['existing_rule_sha256'].items():self.assertEqual(sha256(canonical(self.rules['items'][k]).encode()).hexdigest(),h,k)
        self.assertEqual(len(b['original_rows']),98)
        raw={v['source']:(ROOT/v['source']).read_bytes()for v in b['original_rows'].values()}
        for k,v in b['original_rows'].items():
            p=v['policy'];self.assertEqual(len(v['row']),233);self.assertEqual(sha256(raw[v['source']][p['source_offset']:p['source_offset']+p['source_size']]).hexdigest(),v['slice_sha256'],k)
        self.assertEqual(len(b['original_pools']),8)
        self.assertEqual(self.rules['items']['1000753'],b['child_rule'])
        for key in('1001232','2410303','1001692','1001631','17007','2410175','2491132'):self.assertIn(key,self.rules['unsupported'])

    def test_exact_original_scripts_nine_branches_and_unknown_controls_still_rejected(self):
        b=self.baseline;rows=read(ROOT/'static/gifts/item_gift_rows.json')['items'];pol={k:v['policy']for k,v in b['original_rows'].items()}
        audit=dict(item_policies=pol,npc_drop_client=dict(matches=[]));pools={int(k):v for k,v in b['original_pools'].items()}
        restored={k:{f:v[f]or 0 for f in LIFETIME[:-1]}for k,v in lifetimes().items()}
        for tid in b['candidate_ids']:
            row=rows[str(tid)];r=compile_level_cached(row,self.mall_catalog.items,audit,decoded_pools=pools,restored_lifetimes=restored)
            self.assertEqual(r,self.rules['items'][str(tid)])
            for change in(dict(other_effect=row['other_effect']+'UnknownCall()'),dict(condition='return UnknownCondition()'),dict(batch_max=2),dict(skill=999),dict(cost_item=1)):
                with self.assertRaises(ValueError):compile_level_cached(dict(row,**change),self.mall_catalog.items,audit,decoded_pools=pools,restored_lifetimes=restored)
        for pool in pools.values():
            bad=deepcopy(pool);bad['is_limitplay']=4
            with self.assertRaises(ValueError):compile_pool(bad,self.mall_catalog.items,pol)

    def test_all195_choices_both_weight_edges_exact_draws_and_binding(self):
        count=0
        for tid in self.baseline['candidate_ids']:
            for v in variants(self.rules['items'][str(tid)]):
                r=v['rule']
                for pi,p in enumerate(r['cached_pools']):
                    for gi,g in enumerate(p['groups']):
                        for ci in range(len(g['choices'])):
                            for edge in(False,True):
                                grants,wallets,tickets,sizes,outcomes=common.plan(r,selected=(pi,gi),index=ci,edge=edge);rng=Mock(side_effect=tickets)
                                self.assertEqual(draw_cached(r,rng,include_wallets=True),([(g,1)for g in grants],outcomes,wallets))
                                self.assertEqual(rng.call_args_list,[call(n)for n in sizes]);count+=1
        self.assertEqual(count,392)

    def test_all_nine_level_interval_ends_and_every_choice_both_flags_full_state(self):
        cases=0
        for tid in self.baseline['candidate_ids']:
            root=self.rules['items'][str(tid)]
            for vi,v in enumerate(variants(root)):
                r=v['rule']
                selections=[((pi,gi),ci)for pi,p in enumerate(r['cached_pools'])for gi,g in enumerate(p['groups'])for ci in range(len(g['choices']))]
                for flags in(0,1):
                    for level in(v['min_level'],v['max_level']):
                        m,g,_=self.connect(tid,level=level,flags=flags,count=2,label=f'choices-{tid}-{vi}-{flags}-{level}');base=deepcopy(m.store.state)
                        for selected,ci in(selections if level==v['min_level'] else selections[:1]):
                            m.store._commit(deepcopy(base));m._restore();self.mono[0]+=1
                            raw=request(tick=cases+1,slot=7,actor=m.actor,indices=(),amounts=());grants,wallets,tickets,sizes,_=common.plan(r,selected=selected,index=ci)
                            want=common.expected_gift(m,g,r,m.store.state.items[0],raw,1,grants,wallets);g.randbelow=Mock(side_effect=tickets)
                            self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:]);self.assertEqual(m.store.state,want)
                            self.assertEqual(g.randbelow.call_args_list,[call(n)for n in sizes])
                            for item in m.store.state.items:self.assertEqual((item.expire_time,item.expire_duration),initial_fields(item.template_id,self.wall[0]))
                            cases+=1
        self.assertEqual(cases,410)

    def test_each_level_variant_both_flags_atomic_retry_hot_cold_and_default_batch(self):
        for tid in self.baseline['candidate_ids']+[2500006]:
            root=self.rules['items'][str(tid)]
            for vi,v in enumerate(variants(root)):
                r=v['rule'];level=max(41,v['min_level'])if tid==2500006 else v['min_level']
                for flags in(0,1):
                    label=f'atomic-{tid}-{vi}-{flags}';m,g,_=self.connect(tid,level=level,flags=flags,count=2,label=label);m.persist()
                    before,saved=deepcopy(m.store.state),m.store.path.read_bytes();raw=request(slot=7,batch=flags,actor=m.actor,indices=(),amounts=())
                    grants,wallets,tickets,_,_=common.plan(r);want=common.expected_gift(m,g,r,before.items[0],raw,1,grants,wallets);g.randbelow=Mock(side_effect=tickets)
                    with patch('native_purchase_store.os.replace',side_effect=OSError('phase144 unified save'))as failed:self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                    self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));g.randbelow=Mock(side_effect=tickets)
                    self.assertEqual(result(g.handle_request(0x3e80,raw)),0);self.assertEqual(m.store.state,want);saved=m.store.path.read_bytes()
                    with patch.object(g,'randbelow',side_effect=AssertionError('hot replay drew')):self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
                    self.assertEqual((m.store.state,m.store.path.read_bytes()),(want,saved));cold,h,_=self.connect(tid,level=level,flags=flags,label=label);want.items.sort(key=lambda i:i.position)
                    self.assertEqual(cold.store.state,want)
                    with patch.object(h,'randbelow',side_effect=AssertionError('cold replay drew')):self.assertEqual(result(h.handle_request(0x3e80,raw)),0)
                    self.assertEqual((cold.store.state,cold.store.path.read_bytes()),(want,saved))

    def test_original_batch_min_level_capacity_full_bag_and_exact_cooldown(self):
        for tid in self.baseline['candidate_ids']+[2500006]:
            r=effective(self.rules['items'][str(tid)],71);m,g,_=self.connect(tid,count=1000,level=71,label=f'gates-{tid}');m.persist()
            before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            with patch.object(g,'randbelow',side_effect=AssertionError('invalid batch drew')):self.assertLess(result(g.handle_request(0x3e80,request(slot=7,batch=r['batch_max']+1,actor=m.actor,indices=(),amounts=()))),0)
            self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));grants,wallets,tickets,_,_=common.plan(r);g.randbelow=Mock(side_effect=tickets)
            self.assertEqual(result(g.handle_request(0x3e80,request(tick=2,slot=7,actor=m.actor,indices=(),amounts=()))),0)
            end=self.mono[0]+r['cooldown_ms']/1000;raw=request(tick=3,slot=7,actor=m.actor,indices=(),amounts=());before,saved=deepcopy(m.store.state),m.store.path.read_bytes();self.mono[0]=end-.0001
            with patch.object(g,'randbelow',side_effect=AssertionError('cooldown drew')):self.assertLess(result(g.handle_request(0x3e80,raw)),0)
            self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));self.mono[0]=end;g.randbelow=Mock(side_effect=tickets);self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
            if tid!=2500006:
                m,g,_=self.connect(tid,count=2,free=[],level=71,label=f'bag-{tid}');m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes();g.randbelow=Mock(side_effect=tickets)
                self.assertLess(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
        r=self.rules['items']['2500006'];cap=r['wallet_capacity_checks'][0]['maximum']
        for level,batch,over,success in[(40,1,0,False),(41,1,0,True),(71,999,0,True),(71,999,1,False)]:
            m,g,_=self.connect(2500006,level=level,count=1000,free=[],label=f'pill-{level}-{batch}-{over}');m.store.state.wallets['xiuwei']=cap-40000*batch+over;m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            replies=g.handle_request(0x3e80,request(slot=7,batch=batch,actor=m.actor,indices=(),amounts=()))
            if success:self.assertEqual(result(replies),0);self.assertEqual(m.store.state.wallets['xiuwei'],cap);self.assertIn(build_xiuwei_sync(cap),replies)
            else:self.assertLess(result(replies),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))

class BatchSessions(unittest.TestCase):
    enter=sessions.BatchSessions.enter
    packet=sessions.BatchSessions.packet
    cold=sessions.BatchSessions.cold
    advance=sessions.BatchSessions.advance
    unchanged=sessions.BatchSessions.unchanged
    replay=sessions.BatchSessions.replay
    cv=common.BatchSessions.cv
    material=sessions.BatchSessions.material
    move=sessions.BatchSessions.move
    move_raw=sessions.BatchSessions.move_raw
    collect=timed.BatchSessions.collect
    ack=timed.BatchSessions.ack
    @classmethod
    def setUpClass(cls):
        b,cls.rules,cls.mall_catalog=resources();cls.baseline=dict(b,original_aliases=aliases())
    def make_fixture(self):return fixture.GrowthBundleSessionTests.make_fixture(self)

    def gift(self,f,s,m,tid,*,selected=None,index=0,count=1,failure=False):
        root=self.rules['items'][str(tid)];r=effective(root,f.role['level'])
        item=next(i for i in m.store.state.items if i.template_id==tid);self.advance(f);f.tick+=1
        raw=request(tick=f.tick,slot=item.position,batch=count,actor=f.actor,indices=(),amounts=());grants,wallets,tickets,sizes,_=common.plan(r,selected=selected,index=index)
        before,saved=deepcopy(m.store.state),m.store.path.read_bytes();want=common.expected_gift(m,s.gifts,r,item,raw,count,grants,wallets)
        if failure:
            with patch.object(s.gifts,'randbelow',Mock(side_effect=tickets)),patch('native_purchase_store.os.replace',side_effect=OSError('phase144 session gift'))as failed:self.assertLess(result(s.handle_request(0x3e80,raw)),0)
            self.assertTrue(failed.called);self.unchanged(m,before,saved)
        rng=Mock(side_effect=tickets)
        with patch.object(s.gifts,'randbelow',rng):self.assertEqual(result(s.handle_request(0x3e80,raw)),0,f.case.events[-3:])
        self.assertEqual(m.store.state,want);self.assertEqual(rng.call_args_list,[call(n)for n in sizes]);saved=m.store.path.read_bytes()
        with patch.object(s.gifts,'randbelow',side_effect=AssertionError('session gift replay drew')):self.assertEqual(result(s.handle_request(0x3e80,raw)),0)
        self.unchanged(m,want,saved);return s.gifts.nonce,raw

    def grant(self,f,m,tid,flags):
        f.tick+=1;execute(m,dict(action='grant',template_id=tid,count=1,bound=flags),f'{1440000000+f.tick:032x}')

    def consume_book(self,f,s,m,item,*,failure=False):
        from xinfa_items import quote_learn_item
        before,saved=deepcopy(m.store.state),m.store.path.read_bytes();want=quote_learn_item(f.role,before.cultivation['xinfa'],item.template_id)['progress'];f.tick+=1
        raw=request(tick=f.tick,slot=item.position,actor=f.actor,indices=(),amounts=())
        if failure:
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase144 xinfa'))as failed:self.assertLess(result(s.handle_request(0x3e80,raw)),0)
            self.assertTrue(failed.called);self.unchanged(m,before,saved)
        self.assertEqual(result(s.handle_request(0x3e80,raw)),0,f.case.events[-3:]);self.assertEqual(m.store.state.cultivation['xinfa'],want)
        self.assertEqual(sum(i.count for i in m.store.state.items if i.template_id==item.template_id),item.count-1)
        self.assertEqual(m.store.state.wallets,before.wallets);after,saved=deepcopy(m.store.state),m.store.path.read_bytes();s.handle_request(0x3e80,raw);self.unchanged(m,after,saved)
        return s.cultivation.nonce,0x3e80,raw

    def test_actual_all62_gems21_books_both_flags_original_import_learn_and_cold(self):
        import jingmai_gems as gems
        wanted={int(k)for k,v in self.baseline['consumer_evidence'].items()if v['kind']in('jingmai_gem','xinfa')};plans={}
        for v in variants(self.rules['items']['1000752']):
            for pi,p in enumerate(v['rule']['cached_pools']):
                for gi,g in enumerate(p['groups']):
                    for ci,ch in enumerate(g['choices']):
                        for grant in ch['grants']:
                            tid=grant['template_id']
                            if tid in wanted:plans[tid]=(150 if tid<10000 else v['min_level'],(pi,gi),ci)
        self.assertEqual(set(plans),wanted);self.consumer_cases=[]
        for flags in(0,1):
            f,s,m,base=self.make_fixture()
            try:
                active=None
                for tid,(level,selected,index)in sorted(plans.items(),key=lambda p:(p[1][0],p[0])):
                    if active!=level:
                        s.close();f.role['level']=level;m.store._commit(deepcopy(base));s,m=self.enter(f);active=level;levelbase=deepcopy(m.store.state)
                    else:m.store._commit(deepcopy(levelbase));m._restore()
                    self.grant(f,m,1000752,flags);history=[self.gift(f,s,m,1000752,selected=selected,index=index)]
                    item=next(i for i in m.store.state.items if i.template_id==tid)
                    self.assertEqual(item.flags,1)
                    if self.baseline['consumer_evidence'][str(tid)]['kind']=='jingmai_gem':
                        f.tick+=1;raw=request(tick=f.tick,slot=item.position,actor=f.actor,indices=(),amounts=());role=dict(f.role,inventory=[asdict(i)for i in m.store.state.items]);p=gems.import_item_quote(role,m.store.state.cultivation['jingmai'],tid,flags=item.flags,guid=item.guid)
                        cmd=dict(action='import_gem',template_id=tid,guid=item.guid,callback=99);receipt=self.cv(f,s,m,0x3e80,raw,cmd,p,item=item,failure=tid==min(wanted))
                        added=next(g for g in m.store.state.cultivation['jingmai']['gems']if g['position']==p['source']['bag_position']);self.assertTrue(added['bound'])
                    else:receipt=self.consume_book(f,s,m,item,failure=tid==min(t for t in wanted if t<10000))
                    if tid in(min(wanted),max(wanted),min(t for t in wanted if t>10000)):
                        want=deepcopy(m.store.state);s,m=self.cold(f,s,m);self.replay(s,m,history);self.assertEqual(m.store.state.cultivation,want.cultivation)
                        old=copy(s.cultivation);old.nonce=receipt[0];before,saved=deepcopy(m.store.state),m.store.path.read_bytes();old.handle_request(receipt[1],receipt[2]);self.unchanged(m,before,saved)
                    self.consumer_cases.append(dict(source=1000752,reward=tid,flags=flags,level=level,consumer=self.baseline['consumer_evidence'][str(tid)]['kind']))
            finally:s.close()

    def test_actual_five_level_pills_two_growth_materials_mount_child_outfits_and_expiry(self):
        from native_equipment_growth import resources as growth_resources
        self.consumer_cases=[];seen=set()
        for flags in(0,1):
            f,s,m,base=self.make_fixture()
            try:
                for v in variants(self.rules['items']['1000751']):
                    s.close();f.role['level']=v['min_level'];m.store._commit(deepcopy(base));s,m=self.enter(f);self.grant(f,m,1000751,flags);history=[self.gift(f,s,m,1000751,failure=True)]
                    rewards=[g['template_id']for g in reward_grants(v['rule'])];pill=next(t for t in rewards if 2500000<t<2500100)
                    if f.role['level']<41:s.close();f.role['level']=41;s,m=self.enter(f)
                    balance=m.store.state.wallets['xiuwei'];item=next(i for i in m.store.state.items if i.template_id==pill);count=item.count;history.append(self.gift(f,s,m,pill,count=count,failure=True));self.assertEqual(m.store.state.wallets['xiuwei'],balance+count*self.rules['items'][str(pill)]['wallet_grants'][0]['count'])
                    raw=self.packet(f,0x458c,struct.pack('>BBBBH',0,3,0,0,0));before=deepcopy(m.store.state);packets=s.handle_request(0x458c,raw);ack=next(p for p in packets if int.from_bytes(p[4:8],'big')==0x458d);self.assertEqual(struct.unpack_from('>i',ack,12)[0],0);self.assertEqual(m.store.state.wallets['xiuwei'],before.wallets['xiuwei']-1)
                    for tid in(10701017,10701018):
                        if tid not in rewards or tid in seen and flags==0:continue
                        for action in('jinggong','zhuomo'):self.material(f,s,m,next(i for i in m.store.state.items if i.template_id==tid),action)
                        seen.add(tid)
                    mount=next(i for i in m.store.state.items if i.template_id==4013107);self.assertEqual((mount.expire_time,mount.expire_duration),(0,2592000));_,_,alias,end=self.collect(f,s,m,mount,failure=True)
                    ids=[0]*35;ids[alias['positions'][0]-16]=alias['fashion_id'];wire=build_set_wire(ids)
                    self.assertEqual(self.ack(s.handle_request(0x48a,self.packet(f,0x48a,bytes([2,1])+wire+bytes(4)))),0);self.assertEqual(self.ack(s.handle_request(0x48a,self.packet(f,0x48a,struct.pack('>BBi',3,1,0)))),0)
                    self.assertEqual(project_role_fashion(m.store.state,now=end-1)['equipment'][29],alias['canonical_template']);self.assertEqual(project_role_fashion(m.store.state,now=end)['equipment'][29],0)
                    s,m=self.cold(f,s,m);self.replay(s,m,history);seen.add(pill);self.consumer_cases.append(dict(source=1000751,level=v['min_level'],pill=pill,flags=flags,mount_duration=2592000))
                s.close();f.role['level']=71;m.store._commit(deepcopy(base));s,m=self.enter(f);self.grant(f,m,1000752,flags);history=[self.gift(f,s,m,1000752),self.gift(f,s,m,1000753,failure=True)];deadline=int(f.wall[0])+2592000
                outfits=[i for i in m.store.state.items if i.template_id in(6003961,6004961,6005961,6008961)]
                self.assertEqual(len(outfits),4)
                for item in outfits:
                    self.assertEqual((item.expire_time,item.expire_duration),(0,2592000));slot=EquipmentCatalog().row(item.template_id)['positions'][0];worn,_=self.move(f,s,m,item,(1,slot));self.assertEqual((worn.expire_time,worn.expire_duration),(int(f.wall[0])+2592000,0));seen.add(item.template_id)
                last=max(i.expire_time for i in m.store.state.equipped if i.template_id in(6003961,6004961,6005961,6008961));s,m=self.cold(f,s,m);self.replay(s,m,history);self.advance(f,last-f.wall[0]);self.assertTrue(s.cultivation.expire_items());self.assertFalse(any(i.template_id in(6003961,6004961,6005961,6008961)for i in(*m.store.state.items,*m.store.state.equipped)))
                self.consumer_cases.append(dict(source=1000752,child=1000753,outfits=4,flags=flags,expiry_verified=True))
            finally:s.close()
        self.assertTrue({2500018,2500005,2500006,2500007,2500008,10701017,10701018,6003961,6004961,6005961,6008961}<=seen)
