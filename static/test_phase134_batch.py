from collections import Counter
from copy import deepcopy
from fractions import Fraction
from functools import cache
from hashlib import sha256
from pathlib import Path
import json,re,struct,unittest
from unittest.mock import Mock,call,patch

from gift_catalog import load_catalog,reward_grants
from gift_literal_random_rules import compile_literal_random,DEFINITIONS
from gift_weighted_rules import draw_weighted
from native_item_lifetime import rules as lifetimes
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer
from gm_core import execute
from static import test_phase114_batch as common
from static import test_phase131_batch as prior
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
from static.test_phase57_craft_bundles import totals,CraftBundleSessionTests

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
read=lambda p:json.loads(Path(p).read_bytes())

@cache
def resources():return read(OUT/'phase134_batch_baseline_20261203.json'),load_catalog(),MallCatalog()

class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    connect=common.BatchRules.connect
    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()

    def test_13_original_rules93_records4395_prior_rules_and_nine_deferred(self):
        b=self.baseline
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(4408,2074))
        self.assertEqual((len(b['original_rows']),len(b['original_pools'])),(93,3))
        self.assertEqual(set(self.rules['items'])-set(b['existing_rule_sha256']),set(b['expected_rules']))
        self.assertEqual(set(self.rules['unsupported']),set(b['prior_unsupported_ids'])-set(b['expected_rules']))
        for k,v in b['expected_rules'].items():self.assertEqual(self.rules['items'][k],v,k)
        for k,v in b['existing_rule_sha256'].items():self.assertEqual(sha256(json.dumps(self.rules['items'][k],ensure_ascii=False,sort_keys=True).encode()).hexdigest(),v,k)
        binaries={path:(ROOT/path).read_bytes()for path in{v['source']for v in b['original_rows'].values()}}
        for k,v in b['original_rows'].items():
            self.assertEqual(len(v['row']),233)
            data=binaries[v['source']];p=v['policy']
            self.assertEqual(sha256(data[p['source_offset']:p['source_offset']+p['source_size']]).hexdigest(),v['slice_sha256'],k)
        self.assertEqual(lifetimes(),b['existing_lifetimes'])
        self.assertEqual(len(b['deferred_nine_tianji']),9)
        self.assertTrue(set(b['deferred_nine_tianji'])<=self.rules['unsupported'].keys())

    def test_every_literal_draw_and_exact_joint_cached_probabilities(self):
        for k,v in self.baseline['probe_candidates'].items():
            script=self.baseline['original_rows'][k]['row']['OtherEffect']
            size=int(re.search(r'LuaRandomInt\((\d+)\)',script)[1])
            conditions=[(op,int(value))for op,value in re.findall(r'(?:if|elseif) a(<=|>=)(\d+) then',script)]
            counts=Counter()
            for value in range(size):
                index=next((i for i,(op,bound)in enumerate(conditions)if(value<=bound if op=='<='else value>=bound)),len(conditions))
                counts[index]+=1
            self.assertEqual(dict(counts),{int(i):n for i,n in v['branch_counts'].items()},k)
            expected=Counter()
            for i,r in enumerate(v['branch_rules']):
                if 'cached_pools'in r:
                    pool,=r['cached_pools'];group,=pool['groups'];choices=group['choices'];total=group['total_weight']
                else:choices=[dict(weight=1,grants=r['grants'])];total=1
                for choice in choices:expected[json.dumps(choice['grants'],sort_keys=True)]+=Fraction(counts[i]*choice['weight'],size*total)
            draw,=self.rules['items'][k]['weighted_draws'];actual=Counter()
            for choice in draw['choices']:actual[json.dumps(choice['grants'],sort_keys=True)]+=Fraction(choice['weight'],draw['total_weight'])
            self.assertEqual(actual,expected,k);self.assertEqual(sum(actual.values()),1)
        for k,first in(('1001041',901),('1001043',851),('1001046',601)):
            self.assertEqual(self.baseline['probe_candidates'][k]['branch_counts']['0'],first)

    def test_every_weight_interval_both_ends_and_every_reward_both_flags(self):
        cases=0
        for tid in self.baseline['candidate_ids']:
            r=self.rules['items'][str(tid)];draw,=r['weighted_draws']
            for index in range(len(draw['choices'])):
                for edge in(False,True):
                    grants,_,tickets,sizes,outcomes=prior.planned(r,index=index,edge=edge);rng=Mock(side_effect=tickets)
                    self.assertEqual(draw_weighted(r,1,{},rng),(grants,outcomes));self.assertEqual(rng.call_args_list,[call(n)for n in sizes])
                for flags in(0,1):
                    m,g,_=self.connect(tid,flags=flags,label=f'all-{tid}-{index}-{flags}');raw=request(slot=7,actor=m.actor,indices=(),amounts=())
                    grants,wallets,tickets,sizes,_=prior.planned(r,index=index);want=prior.expected(m,g,r,m.store.state.items[0],raw,1,grants,wallets);g.randbelow=Mock(side_effect=tickets)
                    self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:]);self.assertEqual(m.store.state,want);self.assertEqual(g.randbelow.call_args_list,[call(n)for n in sizes]);cases+=1
        self.assertGreater(cases,750)

    def test_all13_default_single_both_flags_full_state_rollback_hot_and_cold(self):
        for tid in self.baseline['candidate_ids']:
            r=self.rules['items'][str(tid)]
            for flags in(0,1):
                for batch in(0,1):
                    label=f'atomic-{tid}-{flags}-{batch}';m,g,_=self.connect(tid,flags=flags,label=label);m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    raw=request(slot=7,actor=m.actor,batch=batch,indices=(),amounts=())
                    index=len(r['weighted_draws'][0]['choices'])-1;grants,wallets,tickets,sizes,_=prior.planned(r,index=index);want=prior.expected(m,g,r,before.items[0],raw,1,grants,wallets)
                    g.randbelow=Mock(side_effect=tickets)
                    with patch('native_purchase_store.os.replace',side_effect=OSError('phase134 grouped save'))as failed:self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                    self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));g.randbelow=Mock(side_effect=tickets)
                    self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:]);self.assertEqual(m.store.state,want);saved=m.store.path.read_bytes()
                    with patch.object(g,'randbelow',side_effect=AssertionError('hot replay redrew')):self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
                    self.assertEqual((m.store.state,m.store.path.read_bytes()),(want,saved));cold,h,_=self.connect(tid,flags=flags,label=label);want.items.sort(key=lambda i:i.position)
                    self.assertEqual(cold.store.state,want)
                    with patch.object(h,'randbelow',side_effect=AssertionError('cold replay redrew')):self.assertEqual(result(h.handle_request(0x3e80,raw)),0)
                    self.assertEqual((cold.store.state,cold.store.path.read_bytes()),(want,saved))

    def test_original_level_batch_cooldown_and_full_bag_atomic_boundaries(self):
        for tid in self.baseline['candidate_ids']:
            r=self.rules['items'][str(tid)]
            for label,level,batch in(('level',r['min_level']-1,1),('batch',150,2)):
                m,g,_=self.connect(tid,label=f'{label}-{tid}',level=level);m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch.object(g,'randbelow',side_effect=AssertionError('invalid drew')):self.assertLess(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,batch=batch,indices=(),amounts=()))),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            self.mono[0]=100.;m,g,_=self.connect(tid,count=2,label=f'cd-{tid}');_,_,tickets,_,_=prior.planned(r);g.randbelow=Mock(side_effect=tickets)
            self.assertEqual(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0)
            raw=request(tick=2,slot=7,actor=m.actor,indices=(),amounts=());cd=r['cooldown_ms']/1000
            if cd:
                self.mono[0]=100.+cd-.001;before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch.object(g,'randbelow',side_effect=AssertionError('cooldown drew')):self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            self.mono[0]=100.+cd;g.randbelow=Mock(side_effect=tickets);self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
            for count in(1,2):
                m,g,_=self.connect(tid,count=count,label=f'bag-{tid}-{count}',free=[]);m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes();g.randbelow=Mock(side_effect=tickets)
                code=result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=())))
                if count==1:self.assertEqual(code,0)
                else:self.assertLess(code,0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))

    def test_complete_script_source_reward_policies_and_unknowns_are_guarded(self):
        b=self.baseline;pol={k:v['policy']for k,v in b['original_rows'].items()};pools={int(k):v for k,v in b['original_pools'].items()}
        audit=dict(item_policies=pol,npc_drop_client=dict(matches=[]),money_limits=read(ROOT/'static/mall/original_resource_audit_20261111.json')['money_limits'])
        rows=read(ROOT/'static/gifts/item_gift_rows.json')['items']
        for tid in b['candidate_ids']:
            row=rows[str(tid)]
            def compile_rule(row=row,local=audit,local_pools=pools):return compile_literal_random(row,self.mall_catalog.items,local,decoded_pools=local_pools)
            self.assertEqual(compile_rule(),self.rules['items'][str(tid)])
            for change in(dict(condition='return UnknownCondition()'),dict(other_effect=row['other_effect']+'UnknownCall()'),dict(cost_item=1),dict(other_batch_effect='UnknownCall()'),dict(skill=999),dict(batch_max=2)):
                with self.assertRaises(ValueError):compile_rule(dict(row,**change))
            for key in(str(tid),str(reward_grants(self.rules['items'][str(tid)])[0]['template_id'])):
                for field,value in(('expire_type',1),('count_limit_id',999)):
                    bad=deepcopy(audit);bad['item_policies'][key][field]=value
                    with self.assertRaises(ValueError):compile_rule(local=bad)
        for pool in pools.values():
            bad=deepcopy(pools);bad[pool['m_nId']]['is_limitplay']=4
            source='1001042'if pool['m_nId']==9518 else'1001041'
            with self.assertRaises(ValueError):compile_literal_random(rows[source],self.mall_catalog.items,audit,decoded_pools=bad)
        self.assertNotIn(1410001,DEFINITIONS);self.assertNotIn(2491225,DEFINITIONS)

class BatchSessions(unittest.TestCase):
    make_fixture=prior.BatchSessions.make_fixture
    enter=prior.BatchSessions.enter
    packet=prior.BatchSessions.packet
    cold=prior.BatchSessions.cold
    advance=prior.BatchSessions.advance
    unchanged=prior.BatchSessions.unchanged
    replay=prior.BatchSessions.replay
    craft_request=CraftBundleSessionTests.craft_request
    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()

    def grant(self,f,m,tid,count=1,flags=1):
        f.tick+=1;execute(m,dict(action='grant',template_id=tid,count=count,bound=flags),f'{13400000000000+f.tick:032x}')

    def gift(self,f,s,m,tid,index,flags):
        self.grant(f,m,tid,flags=flags);self.advance(f);f.tick+=1;item=next(i for i in m.store.state.items if i.template_id==tid)
        raw=request(tick=f.tick,slot=item.position,actor=f.actor,indices=(),amounts=());r=self.rules['items'][str(tid)];grants,wallets,tickets,sizes,_=prior.planned(r,index=index)
        before,saved=deepcopy(m.store.state),m.store.path.read_bytes();want=prior.expected(m,s.gifts,r,item,raw,1,grants,wallets)
        with patch.object(s.gifts,'randbelow',Mock(side_effect=tickets)):
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase134 session save'))as failed:self.assertLess(result(s.handle_request(0x3e80,raw)),0)
        self.assertTrue(failed.called);self.unchanged(m,before,saved)
        with patch.object(s.gifts,'randbelow',Mock(side_effect=tickets))as rng:self.assertEqual(result(s.handle_request(0x3e80,raw)),0,f.case.events[-3:])
        self.assertEqual(m.store.state,want);self.assertEqual(rng.call_args_list,[call(n)for n in sizes]);saved=m.store.path.read_bytes()
        with patch.object(s.gifts,'randbelow',side_effect=AssertionError('session replay redrew')):self.assertEqual(result(s.handle_request(0x3e80,raw)),0)
        self.unchanged(m,want,saved);return(s.gifts.nonce,raw)

    def test_all_eight_boxes_each_literal_branch_imports_real_jingmai_gems_and_cold(self):
        f,s,m,base=self.make_fixture();seen=set()
        try:
            for flags in(0,1):
                for tid in range(1001041,1001049):
                    offset=0
                    for branch in self.baseline['probe_candidates'][str(tid)]['branch_rules']:
                        s.close();m.store._commit(deepcopy(base));s,m=self.enter(f);history=[self.gift(f,s,m,tid,offset,flags)]
                        grant=self.rules['items'][str(tid)]['weighted_draws'][0]['choices'][offset]['grants'][0];item=next(i for i in m.store.state.items if i.template_id==grant['template_id']);before=deepcopy(m.store.state)
                        self.advance(f);f.tick+=1;raw=request(tick=f.tick,slot=item.position,actor=f.actor,indices=(),amounts=())
                        self.assertEqual(result(s.handle_request(0x3e80,raw)),0,f.case.events[-3:]);self.assertNotIn(item.guid,{i.guid for i in m.store.state.items})
                        self.assertEqual(len(m.store.state.cultivation['jingmai']['gems']),len(before.cultivation['jingmai']['gems'])+1)
                        want,saved=deepcopy(m.store.state),m.store.path.read_bytes();self.assertEqual(result(s.handle_request(0x3e80,raw)),0);self.unchanged(m,want,saved)
                        s,m=self.cold(f,s,m);self.replay(s,m,history);self.assertEqual(m.store.state.cultivation,want.cultivation);seen.add((tid,offset,flags))
                        offset+=len(branch['cached_pools'][0]['groups'][0]['choices'])if'cached_pools'in branch else 1
            self.assertEqual(len(seen),36)
        finally:s.close()

    def test_all_nine_shenbing_materials_pay_original_chapter_activation_and_cold(self):
        from native_shenbing_catalog import ShenbingCatalog,REQUEST_MIDS
        from static.test_native_shenbing import req
        catalog=ShenbingCatalog();f,s,m,base=self.make_fixture();seen=set();base.wallets['shenbing_soul']=10000
        try:
            for flags in(0,1):
                for tid in(1083942,1083943,1083944):
                    for index,choice in enumerate(self.rules['items'][str(tid)]['weighted_draws'][0]['choices']):
                        material=choice['grants'][0]['template_id'];s.close();m.store._commit(deepcopy(base));s,m=self.enter(f)
                        row=next(v for(k,level),v in catalog.child_levels.items()if level==1 and any(t==material and n>0 for t,n in zip(v['dwCostItemIdArray'],v['m_nCostItemNumArray'])))
                        zid=row['m_nZhiliaoId'];sid=catalog.parents[zid]
                        command=dict(action='activate_shenbing',value=sid);activation=catalog.quote(f.role,m.store.state.shenbing,command,f.wall[0])
                        for cost in activation['materials']:self.grant(f,m,cost['template_id'],cost['count'])
                        f.tick+=1;mid=REQUEST_MIDS[command['action']];packets=s.handle_request(mid,req(mid,command['value'],tick=f.tick,actor=f.actor));self.assertEqual(struct.unpack_from('>i',next(p for p in packets if int.from_bytes(p[4:8],'big')==mid+1),12)[0],0,f.case.events[-3:])
                        self.assertEqual(m.store.state.shenbing,activation['target'])
                        history=[self.gift(f,s,m,tid,index,flags)];command=dict(action='activate_zhiliao',value=zid);plan=catalog.quote(f.role,m.store.state.shenbing,command,f.wall[0])
                        for g in plan['materials']:
                            short=g['count']-totals(m.store.state)[g['template_id']]
                            if short>0:self.grant(f,m,g['template_id'],short)
                        before=deepcopy(m.store.state);f.tick+=1;mid=REQUEST_MIDS[command['action']];raw=req(mid,zid,tick=f.tick,actor=f.actor);packets=s.handle_request(mid,raw)
                        self.assertEqual(struct.unpack_from('>i',next(p for p in packets if int.from_bytes(p[4:8],'big')==mid+1),12)[0],0,f.case.events[-3:]);self.assertEqual(m.store.state.shenbing,plan['target'])
                        expected=totals(before);expected.subtract({g['template_id']:g['count']for g in plan['materials']});self.assertEqual(totals(m.store.state),+expected);self.assertEqual(totals(m.store.state)[material],0)
                        want,saved=deepcopy(m.store.state),m.store.path.read_bytes();s.handle_request(mid,raw);self.unchanged(m,want,saved);s,m=self.cold(f,s,m);self.replay(s,m,history);self.assertEqual(m.store.state.shenbing,want.shenbing);seen.add((material,flags))
            self.assertEqual(len(seen),18)
        finally:s.close()

    def test_all_six_quote_materials_craft_actual_original_products_and_cold(self):
        from identity_craft_catalog import catalog
        craft=catalog();f,s,m,base=self.make_fixture();seen=set()
        try:
            for flags in(0,1):
                for index,choice in enumerate(self.rules['items']['450013002']['weighted_draws'][0]['choices']):
                    material=choice['grants'][0]['template_id'];s.close();m.store._commit(deepcopy(base));s,m=self.enter(f);history=[self.gift(f,s,m,450013002,index,flags)]
                    rid=min(k for k in craft.supported_recipe_ids()if any(g['template_id']==material for g in craft.material_requirements(k)));materials=craft.material_requirements(rid)
                    for g in materials:
                        short=g['amount']-totals(m.store.state)[g['template_id']]
                        if short>0:self.grant(f,m,g['template_id'],short)
                    before=deepcopy(m.store.state);raw=self.craft_request(f,m,rid,materials,bound=1)
                    with patch.object(s.identity.rng,'randrange',return_value=0):packets=s.handle_request(0x45cf,raw)
                    self.assertEqual(struct.unpack_from('>i',next(p for p in packets if int.from_bytes(p[4:8],'big')==0x45d0),16)[0],0,f.case.events[-3:])
                    expected=totals(before);expected.subtract({g['template_id']:g['amount']for g in materials});product=craft.products(rid)[0];expected[product['template_id']]+=product['amount'];self.assertEqual(totals(m.store.state),+expected)
                    self.assertEqual(totals(m.store.state)[material],0);self.assertEqual(m.store.state.identity['craft']['completed'][str(rid)],1)
                    want,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    with patch.object(s.identity.rng,'randrange',side_effect=AssertionError('craft replay redrew')):s.handle_request(0x45cf,raw)
                    self.unchanged(m,want,saved);s,m=self.cold(f,s,m);self.replay(s,m,history);self.assertEqual(m.store.state.identity['craft'],want.identity['craft']);seen.add((material,flags))
            self.assertEqual(len(seen),12)
        finally:s.close()

    def test_both_snowcake_headdresses_collect_wear_original_slots_and_cold(self):
        from fashion_protocol import build_set_wire
        from role_fashion_projection import project_role_fashion
        fashion=read(ROOT/'static/mall/fashion_resources/fashion_catalog.json');f,s,m,base=self.make_fixture();seen=set()
        try:
            for flags in(0,1):
                for index,choice in enumerate(self.rules['items']['1801727']['weighted_draws'][0]['choices']):
                    tid=choice['grants'][0]['template_id'];fid,=fashion['by_item'][str(tid)];s.close();m.store._commit(deepcopy(base));s,m=self.enter(f);history=[self.gift(f,s,m,1801727,index,flags)];item=next(i for i in m.store.state.items if i.template_id==tid)
                    raw=self.packet(f,0x48a,struct.pack('>BBHi',1,2,item.position,123));packets=s.handle_request(0x48a,raw)
                    self.assertEqual(struct.unpack_from('>i',next(p for p in packets if int.from_bytes(p[4:8],'big')==0x48b),12)[0],0,f.case.events[-3:]);self.assertNotIn(item.guid,{i.guid for i in m.store.state.items});self.assertEqual(m.store.state.fashion_owned[fid],0)
                    ids=[0]*35;ids[10]=fid
                    for body in(b'\2\1'+build_set_wire(ids)+bytes(4),b'\3\1'+bytes(4)):
                        packets=s.handle_request(0x48a,self.packet(f,0x48a,body));self.assertEqual(struct.unpack_from('>i',next(p for p in packets if int.from_bytes(p[4:8],'big')==0x48b),12)[0],0)
                    self.assertEqual(project_role_fashion(m.store.state,now=f.wall[0])['equipment'][26],tid);s,m=self.cold(f,s,m);self.replay(s,m,history);self.assertEqual(m.store.state.fashion_owned[fid],0);self.assertEqual(project_role_fashion(m.store.state,now=f.wall[0])['equipment'][26],tid);seen.add((tid,flags))
            self.assertEqual(len(seen),4)
        finally:s.close()

if __name__=='__main__':unittest.main()
