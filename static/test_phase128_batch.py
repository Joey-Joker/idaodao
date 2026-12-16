from copy import deepcopy
from dataclasses import replace
from functools import cache
from hashlib import sha256
from pathlib import Path
import json,struct,unittest
from unittest.mock import Mock,call,patch
from gift_catalog import load_catalog,reward_grants
from gift_cached_random_rules import compile_cached,draw_cached
from gift_simple_rules import compile_simple
from native_mall_catalog import MallCatalog
from native_equipment_catalog import EquipmentCatalog
from native_item_lifetime import rules as lifetime_rules,initial_fields
from native_purchase_store import PurchaseStore
from fashion_protocol import build_set_wire
from role_fashion_projection import project_role_fashion
from static import test_phase114_batch as common
from static import test_phase116_batch as sessions
from static import test_phase119_batch as branches
from static import test_phase124_batch as timed
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
read=lambda p:json.loads(Path(p).read_bytes())
@cache
def resources():return read(OUT/'phase128_batch_baseline_20261203.json'),load_catalog(),MallCatalog()

class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    test_all35_both_flags_full_state_atomic_retry_hot_cold_and_reward_clocks=timed.BatchRules.test_all31_both_flags_full_state_failed_save_retry_hot_cold_and_use_clocks
    def test_all35_levels_batch_bag_capacity_and_exact_cooldown(self):
        original=common.NormalItem;get_sources={int(key)for key,value in self.baseline['new_lifetimes'].items()if value['expire_type']==2}
        def acquired(*args,**kwargs):
            item=original(*args,**kwargs)
            return replace(item,expire_time=initial_fields(item.template_id,self.wall[0])[0])if item.template_id in get_sources else item
        with patch.object(common,'NormalItem',side_effect=acquired):common.BatchRules.test_all34_level_batch_capacity_and_exact_original_cooldowns(self)
    test_all_cached_choices_both_flags_and_every_wallet_capacity=branches.BatchRules.test_all_original_branches_both_flags_and_each_wallet_capacity
    @classmethod
    def setUpClass(cls):
        b,cls.rules,cls.mall_catalog=resources();cls.baseline=dict(b,cached_source_ids=b['candidate_ids'])
    def connect(self,tid,*args,**kwargs):
        m,g,r=common.BatchRules.connect(self,tid,*args,**kwargs)
        if str(tid)in self.baseline['new_lifetimes']and self.baseline['new_lifetimes'][str(tid)]['expire_type']==2:
            m.store.state.items=[replace(item,expire_time=initial_fields(tid,self.wall[0])[0])if item.template_id==tid and not(item.expire_time or item.expire_duration)else item for item in m.store.state.items];m._restore()
        return m,g,r
    def test_exact35_definitions144_records4190_old_rules_and_backlog(self):
        b=self.baseline
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(4225,2243))
        self.assertEqual((len(b['expected_rules']),len(b['original_rows']),len(b['original_pools'])),(35,144,11))
        self.assertEqual(set(self.rules['items'])-set(b['existing_rule_sha256']),set(b['expected_rules']))
        self.assertEqual(set(self.rules['unsupported']),set(b['prior_unsupported_ids'])-set(b['expected_rules']))
        for key,row in b['expected_rules'].items():self.assertEqual(self.rules['items'][key],row,key)
        for key,value in b['existing_rule_sha256'].items():self.assertEqual(sha256(json.dumps(self.rules['items'][key],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),value,key)
        for key,value in b['original_rows'].items():
            self.assertEqual(len(value['row']),233);self.assertFalse(value['policy']['count_limit_id'])
            if key in b['expected_rules']:self.assertFalse(any(value['row']['nGCDGroupIDArray'])or any(value['row']['fGCDLengthArray']))
        for key in read(OUT/'phase128_consumer_profile_20261203.json')['blocked_parents']:self.assertIn(key,self.rules['unsupported'])
    def test_exact47_new_clocks37_original_equipment_and_old_catalogs_preserved(self):
        b=self.baseline;life=lifetime_rules();eq=EquipmentCatalog();gear=eq._items|eq._legacy_items
        self.assertEqual((len(b['new_lifetimes']),len(b['original_equipment_ids'])),(47,37))
        for key,value in b['existing_lifetimes'].items():self.assertEqual(life[key],value,key)
        for key,value in b['new_lifetimes'].items():
            self.assertEqual(life[key],value,key)
            self.assertEqual(initial_fields(int(key),1700000000),(1700000000+value['expire_duration'],0)if value['expire_type']==2 else(0,value['expire_duration']))
        self.assertEqual(set(gear)-set(b['existing_equipment_sha256']),set(map(str,b['original_equipment_ids'])))
        for key,value in b['existing_equipment_sha256'].items():self.assertEqual(sha256(json.dumps(gear[key],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),value,key)
        for key,row in b['original_equipment'].items():
            self.assertEqual(eq.row(int(key)),row,key);raw=b['original_rows'][key]['row']
            self.assertEqual((row['positions'],row['binding'],row['avatars']),(raw['szPositionArray'],raw['enumBinding'],{'avatar_'+v:raw['szAvatar3D_'+v]for v in('b','c','d','z')}))
            for sex in(1,2,3):
                for container in(1,8):
                    for slot in row['positions']:eq.require_eligible(int(key),slot,level=150,career=5,sex=sex,container=container)
            with self.assertRaises(ValueError):eq.require_eligible(int(key),0,level=150,career=5,sex=1,container=1)
    def test_all146_weight_interval_ends_rounds_and_probability_boundaries(self):
        checks=0
        for rule in self.baseline['expected_rules'].values():
            for pi,pool in enumerate(rule.get('cached_pools',[])):
                for gi,group in enumerate(pool['groups']):
                    for ci in range(len(group['choices'])):
                        for edge in(False,True):
                            grants,wallets,tickets,sizes,outcomes=common.plan(rule,selected=(pi,gi),index=ci,edge=edge);rng=Mock(side_effect=tickets)
                            self.assertEqual(draw_cached(rule,rng,include_wallets=True),([(g,1)for g in grants],outcomes,wallets));self.assertEqual(rng.call_args_list,[call(n)for n in sizes]);checks+=1
                    n,d=group['probability']['numerator'],group['probability']['denominator']
                    if 0<n<d:
                        for hit,ticket in((True,0),(True,n-1),(False,n),(False,d-1)):
                            grants,wallets,tickets,sizes,outcomes=common.plan(rule,selected=(pi,gi),hit=hit);tickets[next(i for i,size in enumerate(sizes)if size==d)]=ticket;rng=Mock(side_effect=tickets)
                            self.assertEqual(draw_cached(rule,rng,include_wallets=True),([(g,1)for g in grants],outcomes,wallets));self.assertEqual(rng.call_args_list,[call(v)for v in sizes])
        self.assertEqual(checks,146)
    def test_all35_wallet_or_material_full38_wire_metadata_both_flags(self):
        from money_protocol import build_money_sync
        kinds={'bound_silver':1,'bound_points':2,'shenbing_soul':13}
        for tid in self.baseline['candidate_ids']:
            rule=self.rules['items'][str(tid)]
            for flags in(0,1):
                m,g,_=self.connect(tid,flags=flags,label=f'wire-{tid}-{flags}');m.money_template=build_money_sync(m.actor,range(1000,1038),negative=range(38),weekly=[(i,i+1,i+2,i+3,i+4,i+5)for i in range(38)],accumulated=[(i,i+6,0,i+7,0)for i in range(38)])
                wire=bytearray(m.money());_,wallets,tickets,_,_=common.plan(rule)
                for wallet in wallets:struct.pack_into('>Q',wire,20+kinds[wallet['currency']]*8,m.store.state.wallets.get(wallet['currency'],0)+sum(w['count']for w in wallets if w['currency']==wallet['currency']))
                g.randbelow=Mock(side_effect=tickets);replies=g.handle_request(0x3e80,request(slot=7,batch=flags,actor=m.actor,indices=(),amounts=()));self.assertEqual(result(replies),0,self.events[-3:])
                if wallets:self.assertIn(bytes(wire),replies)
                else:self.assertEqual(m.money(),bytes(wire));self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x6cd for p in replies))
    def test_all14_get_sources_deadline_last_second_cold_no_reset_and_atomic_rejection(self):
        for key,life in self.baseline['new_lifetimes'].items():
            if life['expire_type']!=2:continue
            tid=int(key)
            for flags in(0,1):
                label=f'get-deadline-{tid}-{flags}';m,g,_=self.connect(tid,flags=flags,count=2,label=label);m.persist();source=m.store.state.items[0];end=source.expire_time
                self.assertEqual(end,int(self.wall[0])+life['expire_duration']);self.wall[0]=end-1;raw=request(slot=7,actor=m.actor,indices=(),amounts=());_,_,tickets,_,_=common.plan(self.rules['items'][key]);g.randbelow=Mock(side_effect=tickets)
                self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:]);remaining=next(i for i in m.store.state.items if i.guid==source.guid);self.assertEqual((remaining.count,remaining.expire_time),(1,end))
                cold,h,_=self.connect(tid,flags=flags,count=2,label=label);self.assertIn(remaining,cold.store.state.items);before,saved=deepcopy(cold.store.state),cold.store.path.read_bytes();self.wall[0]=end;self.mono[0]+=1
                with patch.object(h,'randbelow',side_effect=AssertionError('expired or receipt request drew')):
                    self.assertEqual(result(h.handle_request(0x3e80,raw)),0)
                    self.assertLess(result(h.handle_request(0x3e80,request(tick=2,slot=remaining.position,actor=cold.actor,indices=(),amounts=()))),0)
                self.assertEqual((cold.store.state,cold.store.path.read_bytes()),(before,saved));self.assertEqual(self.events[-1][1]['reason'],'item_expired')
    def test_unknown_scripts_conditions_costs_lifetimes_and_resource_hashes_rejected(self):
        import serialized_appearance_catalog as serialized
        import native_item_lifetime as lifetime
        b=resources()[0];rows=read(ROOT/'static/gifts/item_gift_rows.json')['items'];pol={k:v['policy']for k,v in b['original_rows'].items()};bindings={int(k):v['binding']for k,v in pol.items()};limits=read(ROOT/'static/mall/original_resource_audit_20261111.json')['money_limits'];audit=dict(item_policies=pol,npc_drop_client=dict(matches=[]),money_limits=limits);pools={int(k):v for k,v in b['original_pools'].items()};restored={key:{f:value[f]or 0 for f in('expire_type','expire_duration','expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes')}for key,value in lifetime_rules().items()}
        for tid in b['candidate_ids']:
            row=rows[str(tid)]
            for change in(dict(condition='return UnknownCondition()'),dict(other_effect=row['other_effect']+'UnknownCall()'),dict(cost_item=1)):
                with self.assertRaises(ValueError):
                    if tid in b['cached_source_ids']:compile_cached(dict(row,**change),self.mall_catalog.items,audit,decoded_pools=pools,restored_lifetimes=restored)
                    else:compile_simple(dict(row,**change),self.mall_catalog.items,bindings,money_limits=limits)
        for tid in b['cached_source_ids']:
            targets={str(tid),*[str(g['template_id'])for g in reward_grants(b['expected_rules'][str(tid)])]}&b['new_lifetimes'].keys()
            for key in targets:
                for field,value in(('expire_duration',1),('expire_type2',3),('expire_duration2',1),('expire_cron_bytes',1),('count_limit_id',1)):
                    changed=deepcopy(audit);changed['item_policies'][key][field]=value
                    with self.assertRaisesRegex(ValueError,'cached_reward_lifetime_or_limit'):compile_cached(rows[str(tid)],self.mall_catalog.items,changed,decoded_pools=pools,restored_lifetimes=restored)
        original_read=Path.read_bytes
        for source in(serialized.CONTINUED_GIFT_PERMANENT_SOURCE,serialized.CONTINUED_GIFT_TIMED_SOURCE):
            with patch.object(Path,'read_bytes',lambda p:b'{}'if p==source else original_read(p)):
                with self.assertRaisesRegex(ValueError,'Serialized appearance resource changed'):EquipmentCatalog()
        lifetime.rules.cache_clear()
        with patch.object(Path,'read_bytes',lambda p:b'{}'if p==lifetime.BATCH_GIFT_SOURCE else original_read(p)):
            with self.assertRaisesRegex(ValueError,'Original batch gift lifetime resources changed'):lifetime.rules()
        lifetime.rules.cache_clear();self.assertEqual(lifetime.rules(),self.baseline['existing_lifetimes']|self.baseline['new_lifetimes'])

class BatchSessions(unittest.TestCase):
    make_fixture=sessions.BatchSessions.make_fixture
    enter=sessions.BatchSessions.enter
    packet=sessions.BatchSessions.packet
    cold=sessions.BatchSessions.cold
    advance=sessions.BatchSessions.advance
    unchanged=sessions.BatchSessions.unchanged
    replay=sessions.BatchSessions.replay
    source=sessions.BatchSessions.source
    gift=sessions.BatchSessions.gift
    move=sessions.BatchSessions.move
    ack=timed.BatchSessions.ack
    collect=timed.BatchSessions.collect
    gem=common.BatchSessions.gem
    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()
    def test_actual37_original_outfits_all_slots_both_containers_atomic_cold_and_expiry(self):
        self.move_raw=sessions.BatchSessions.move_raw.__get__(self)
        plan=read(OUT/'phase128_test_plan_20261203.json')['cases'];required=set(map(str,self.baseline['original_equipment_ids']))
        for flags in(0,1):
            f,s,m,base=self.make_fixture();initial_wall=f.wall[0];seen=set();covered=set()
            try:
                for case in plan:
                    m.store._commit(deepcopy(base));m._restore();selected=tuple(case['selected'])if case['selected']is not None else None
                    history=[self.source(f,s,m,case['parent'],flags,selected=selected,index=case['index'])];actual=[i for i in m.store.state.items if str(i.template_id)in required]
                    for item in actual:
                        row=self.baseline['original_equipment'][str(item.template_id)];self.assertEqual((item.expire_time,item.expire_duration),initial_fields(item.template_id,f.wall[0]));first_end=0
                        for slot in row['positions']:
                            for container in(1,8):
                                worn,_=self.move(f,s,m,item,(container,slot));expected_end=int(f.wall[0])+row['expire_duration']if row['expire_type']==3 and not first_end else first_end
                                if row['expire_type']==3:first_end=expected_end;self.assertEqual((worn.expire_time,worn.expire_duration),(first_end,0))
                                else:self.assertEqual((worn.expire_time,worn.expire_duration),(0,0))
                                if container==1:
                                    free=next(n for n in range(32)if n not in{i.position for i in m.store.state.items});item,_=self.move(f,s,m,worn,(2,free));self.advance(f,10)
                                else:item=worn
                        seen.add(str(item.template_id));covered.add((row['expire_type'],row['expire_duration']))
                    loaded=PurchaseStore(m.store.path,m.actor,self.mall_catalog.policies,wall_clock=lambda:f.wall[0],mono_clock=lambda:f.mono[0]);self.assertEqual(sorted(loaded.state.equipped,key=lambda i:i.guid),sorted(m.store.state.equipped,key=lambda i:i.guid))
                    for end in sorted({i.expire_time for i in m.store.state.equipped if i.expire_time}):
                        self.advance(f,end-f.wall[0]-1);self.assertEqual(s.cultivation.expire_items(),[]);self.advance(f,1);expired={i.guid for i in m.store.state.equipped if i.expire_time==end};self.assertTrue(s.cultivation.expire_items());self.assertFalse(expired&{i.guid for i in(*m.store.state.items,*m.store.state.equipped)})
                self.assertEqual(seen,required);self.assertEqual(covered,{(0,0),(3,604800),(3,2592000)})
                loaded=PurchaseStore(m.store.path,m.actor,self.mall_catalog.policies,wall_clock=lambda:f.wall[0],mono_clock=lambda:f.mono[0]);expected=deepcopy(m.store.state)
                expected.items.sort(key=lambda i:i.position);expected.equipped.sort(key=lambda i:i.position)
                expected.gift_ready_at={tid:f.mono[0]+ms/1000 for tid,end in expected.gift_ready_at.items()if(ms:=round((end-f.mono[0])*1000))>0};expected.ready_at={tid:end for tid,end in expected.ready_at.items()if end>f.mono[0]}
                self.assertEqual(loaded.state,expected)
                s.close();f,s,m,base=self.make_fixture();initial_wall=f.wall[0]
                cold_types=set()
                for case in plan:
                    selected=tuple(case['selected'])if case['selected']is not None else None;grants=common.plan(self.rules['items'][str(case['parent'])],selected=selected,index=case['index'])[0]
                    types={(row['expire_type'],row['expire_duration'])for grant in grants if(key:=str(grant['template_id']))in required for row in(self.baseline['original_equipment'][key],)}
                    if not types-cold_types:continue
                    m.store._commit(deepcopy(base));m._restore();f.wall[0]=initial_wall
                    history=[self.source(f,s,m,case['parent'],flags,selected=selected,index=case['index'])]
                    for item in [i for i in m.store.state.items if str(i.template_id)in required]:
                        row=self.baseline['original_equipment'][str(item.template_id)];kind=(row['expire_type'],row['expire_duration'])
                        if kind in cold_types:continue
                        worn,_=self.move(f,s,m,item,(1,row['positions'][0]));cold_types.add(kind)
                    s,m=self.cold(f,s,m);self.replay(s,m,history)
                self.assertEqual(cold_types,{(0,0),(3,604800),(3,2592000)})
            finally:s.close()
    def test_actual_eight_existing_timed_collections_presets_projection_atomic_cold_expiry(self):
        plan=read(OUT/'phase128_test_plan_20261203.json')['cases'];required=set(self.baseline['original_aliases'])
        for flags in(0,1):
            f,s,m,base=self.make_fixture();seen=set();last=[]
            try:
                for case in plan:
                    selected=tuple(case['selected'])if case['selected']is not None else None;grants=common.plan(self.rules['items'][str(case['parent'])],selected=selected,index=case['index'])[0]
                    if not({str(g['template_id'])for g in grants}&required)-seen:continue
                    m.store._commit(deepcopy(base));m._restore();s.fashion.completed.clear();s.fashion.expiry_seen.clear();last=[self.source(f,s,m,case['parent'],flags,selected=selected,index=case['index'])];ids=[0]*35;ends={}
                    for index,item in enumerate([i for i in m.store.state.items if str(i.template_id)in required]):
                        _,_,alias,end=self.collect(f,s,m,item,legacy=bool((index+flags)%2),failure=index==0);seen.add(str(item.template_id));slot=alias['positions'][0];ids[slot-16]=alias['fashion_id'];ends[slot]=(alias,end)
                    wire=build_set_wire(ids);s.fashion.commit(sets={1:wire.hex()},active=1);owned=deepcopy(m.store.state.fashion_owned)
                    loaded=PurchaseStore(m.store.path,m.actor,self.mall_catalog.policies,wall_clock=lambda:f.wall[0],mono_clock=lambda:f.mono[0]);self.assertEqual(loaded.state.fashion_owned,owned)
                    for slot,(alias,end)in ends.items():
                        self.assertEqual(project_role_fashion(loaded.state,now=end-1)['equipment'][slot],alias['canonical_template']);self.assertEqual(project_role_fashion(loaded.state,now=end)['equipment'][slot],0)
                self.assertEqual(seen,required);s,m=self.cold(f,s,m);self.replay(s,m,last);self.assertEqual(m.store.state.fashion_owned,owned)
                self.advance(f,max(end for _,end in ends.values())-f.wall[0]);s.close();s,m=self.enter(f);self.replay(s,m,last);self.assertEqual(m.store.state.fashion_owned,owned)
                for slot in ends:self.assertEqual(project_role_fashion(m.store.state,now=f.wall[0])['equipment'][slot],0)
            finally:s.close()
    def test_actual_alliance_children_keep_original_three_day_clocks_consume_and_cold(self):
        self.cv=common.BatchSessions.cv.__get__(self)
        for flags in(0,1):
            f,s,m,base=self.make_fixture();seen=set();history=[]
            try:
                for parent in(2500068,2500069,2500070):
                    rule=self.rules['items'][str(parent)]
                    for pi,pool in enumerate(rule['cached_pools']):
                        for gi,group in enumerate(pool['groups']):
                            for index,choice in enumerate(group['choices']):
                                children={g['template_id']for g in choice['grants']}&{1000674,1000675}
                                if not children:continue
                                m.store._commit(deepcopy(base));m._restore();history=[self.source(f,s,m,parent,flags,selected=(pi,gi),index=index)]
                                for tid in children:
                                    item=next(i for i in m.store.state.items if i.template_id==tid);self.assertEqual((item.expire_time,item.expire_duration),(int(f.wall[0])+259200,0));history.append(self.gift(f,s,m,tid,failure=True));self.assertFalse(any(i.guid==item.guid for i in m.store.state.items));seen.add(tid)
                self.assertEqual(seen,{1000674,1000675});s,m=self.cold(f,s,m);self.replay(s,m,history)
                m.store._commit(deepcopy(base));m._restore();history=[self.source(f,s,m,2500070,flags,selected=(0,1),index=2)];item=next(i for i in m.store.state.items if i.template_id==121203);self.gem(f,s,m,item,failure=True);s,m=self.cold(f,s,m);self.replay(s,m,history)
            finally:s.close()
