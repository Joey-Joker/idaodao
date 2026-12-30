from copy import deepcopy
from functools import cache
from hashlib import sha256
from pathlib import Path
import json,struct,unittest
from unittest.mock import patch
from fashion_protocol import build_set_wire
from gift_catalog import load_catalog
from gm_core import execute
from native_item_lifetime import initial_fields,rules as lifetimes
from native_items import EquipmentItem,build_used
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from role_fashion_projection import project_role_fashion
from select_gift_catalog import compile_select
from timed_fashion_catalog import aliases
import gift_timed_fashion_aliases as original
from static import test_phase114_batch as common
from static import test_phase124_batch as timed
from static import test_phase141_batch as previous
from static import test_phase54_mixed_gender_gift as mixed
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
read=lambda p:json.loads(Path(p).read_bytes())
@cache
def resources():return read(OUT/'phase142_batch_baseline_20261203.json'),load_catalog(),MallCatalog()

class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    connect=common.BatchRules.connect
    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()

    def test_exact_five_sources16_options31_original_records_all4500_prior_rules(self):
        b=self.baseline;self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(4505,1980))
        self.assertEqual(set(self.rules['items'])-set(b['existing_rule_sha256']),set(b['expected_rules']))
        self.assertEqual(set(self.rules['unsupported']),set(b['prior_unsupported_ids'])-set(b['expected_rules']))
        for k,v in b['expected_rules'].items():self.assertEqual(self.rules['items'][k],v,k)
        for k,h in b['existing_rule_sha256'].items():self.assertEqual(sha256(json.dumps(self.rules['items'][k],ensure_ascii=False,sort_keys=True).encode()).hexdigest(),h,k)
        self.assertEqual((len(b['expected_aliases']),len(b['original_rows'])),(16,31))
        self.assertEqual(aliases(),b['existing_aliases']|b['expected_aliases']);self.assertEqual(lifetimes(),b['existing_lifetimes']|b['new_lifetimes'])
        raws={p:(ROOT/p).read_bytes()for p in{v['source']for v in b['original_rows'].values()}}
        for k,v in b['original_rows'].items():
            p=v['policy'];self.assertEqual(len(v['row']),233);self.assertEqual(sha256(raws[v['source']][p['source_offset']:p['source_offset']+p['source_size']]).hexdigest(),v['slice_sha256'],k)
        for k in ('17007','17008','17009','17010','17011','2491132','2491134','2491142','2491143','2491157','1001692','1001631','2410175','2410191'):self.assertIn(k,self.rules['unsupported'])

    def test_every_option_both_flags_default_single_fullstate_atomic_retry_wire_hot_cold(self):
        cases=0
        for tid in self.baseline['candidate_ids']:
            rule=self.rules['items'][str(tid)]
            for choice in rule['choices']:
                for flags in(0,1):
                    for batch in(0,1):
                        label=f'choice-{tid}-{choice["index"]}-{flags}-{batch}';m,g,_=self.connect(tid,label=label,flags=flags,level=1);m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes();raw=request(slot=7,actor=m.actor,batch=batch,indices=(choice['index'],));want=common.expected_gift(m,g,rule,before.items[0],raw,1,choice['grants'],[])
                        with patch.object(g,'randbelow',side_effect=AssertionError('self choice drew')):
                            with patch('native_purchase_store.os.replace',side_effect=OSError('phase142 gift save'))as failed:self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                            self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));packets=g.handle_request(0x3e80,raw);self.assertEqual(result(packets),0,self.events[-3:])
                        self.assertEqual(m.store.state,want);item,=want.items;self.assertIsInstance(item,EquipmentItem);self.assertEqual((item.flags,item.expire_time,item.expire_duration),(1,0,self.baseline['new_lifetimes'][str(item.template_id)]['expire_duration']));self.assertIn(build_used(tid,1,int(bool(flags)or rule['binding']in(1,2))),packets)
                        saved=m.store.path.read_bytes();self.assertEqual(result(g.handle_request(0x3e80,raw)),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(want,saved));cold,h,_=self.connect(tid,label=label,flags=flags,level=1);self.assertEqual(cold.store.state,want);self.assertEqual(result(h.handle_request(0x3e80,raw)),0);self.assertEqual((cold.store.state,cold.store.path.read_bytes()),(want,saved));cases+=1
        self.assertEqual(cases,64)

    def test_original_level_bag_batch_selection_counts_and_exact_cooldown(self):
        for tid in self.baseline['candidate_ids']:
            rule=self.rules['items'][str(tid)]
            invalid=[dict(indices=(),amounts=()),dict(indices=(len(rule['choices']),)),dict(indices=(0,0),amounts=(1,0)),dict(indices=(0,1),amounts=(1,1)),dict(indices=(0,1),amounts=(0,0)),dict(reward=1),dict(batch=rule['batch_max']+1),dict(action=7)]
            for index,kw in enumerate(invalid):
                m,g,_=self.connect(tid,count=2,label=f'reject-{tid}-{index}');m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes();self.assertLess(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,**kw))),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            m,g,_=self.connect(tid,level=0,label=f'level-{tid}');m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes();self.assertLess(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor))),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            for count in(1,2):
                m,g,_=self.connect(tid,count=count,free=[],label=f'bag-{tid}-{count}');m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes();code=result(g.handle_request(0x3e80,request(slot=7,actor=m.actor)))
                if count==1:self.assertEqual(code,0)
                else:self.assertLess(code,0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            m,g,_=self.connect(tid,count=2,label=f'cd-{tid}');start=self.mono[0];self.assertEqual(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor))),0);before,saved=deepcopy(m.store.state),m.store.path.read_bytes();raw=request(tick=2,slot=7,actor=m.actor,indices=(1,));self.mono[0]=start+rule['cooldown_ms']/1000-.00001;self.assertLess(result(g.handle_request(0x3e80,raw)),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));self.mono[0]=start+rule['cooldown_ms']/1000;self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
            m,g,_=self.connect(tid,count=2,label=f'mixed-batch-{tid}');self.assertGreaterEqual(rule['batch_max'],2);self.assertEqual(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,batch=2,indices=(0,1),amounts=(1,1)))),0)
            self.assertEqual(sorted(i.template_id for i in m.store.state.items),sorted(c['grants'][0]['template_id']for c in rule['choices'][:2]));self.assertTrue(all(i.flags==1 for i in m.store.state.items))

    def test_strict_original_scripts_policies_lifetimes_and_scoped_binding_mapping(self):
        source=original.choice_resources();res=source['resources'];items=self.mall_catalog.items;timed_ids=tuple(map(int,source['pairs']))
        for k,row in source['source_rows'].items():
            self.assertEqual(compile_select(row,items,res,timed_rewards=timed_ids),self.baseline['expected_rules'][k])
            for changes in(dict(condition='return UnknownCondition()'),dict(other_effect=row['other_effect']+'UnknownCall()'),dict(other_batch_effect='UnknownCall()'),dict(skill=999),dict(cost_item=1),dict(choose_num=2)):
                with self.assertRaises(ValueError):compile_select(dict(row,**changes),items,res,timed_rewards=timed_ids)
            for f in ('expire_type','expire_duration','expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes','count_limit_id'):
                changed=deepcopy(res);changed['item_policies'][k][f]=1
                with self.assertRaises(ValueError):compile_select(row,items,changed,timed_rewards=timed_ids)
            for choice in self.baseline['expected_rules'][k]['choices']:
                key=str(choice['grants'][0]['template_id']);changed=deepcopy(res);changed['item_policies'][key]['expire_duration']+=1
                with self.assertRaises(ValueError):compile_select(row,items,changed,timed_rewards=timed_ids)
        for k,pair in source['pairs'].items():
            row=pair['original']['row'];base=pair['canonical']['row'];self.assertFalse({f for f in row if row[f]!=base[f]}-{'dwStringID','szName','szExplain','enumExpireType','nExpireDuration','enumBinding'})
            self.assertEqual(res['item_policies'][k]['binding'],row['enumBinding']);self.assertFalse(any(pair['fashion'][f]for f in('spell_id','equip_cmd','unequip_cmd','persist_behavior')))
        saved=Path.read_bytes;original.choice_resources.cache_clear()
        with patch.object(Path,'read_bytes',lambda p:b'{}'if p==original.CHOICE_SOURCE else saved(p)):
            with self.assertRaisesRegex(ValueError,'Original timed choice fashion resources changed'):original.choice_resources()
        original.choice_resources.cache_clear();self.assertEqual(original.choice_resources(),source)

class BatchSessions(unittest.TestCase):
    enter=previous.BatchSessions.enter
    packet=previous.BatchSessions.packet
    cold=previous.BatchSessions.cold
    unchanged=previous.BatchSessions.unchanged
    replay=previous.BatchSessions.replay
    ack=timed.BatchSessions.ack
    collect=timed.BatchSessions.collect
    @classmethod
    def setUpClass(cls):
        b,cls.rules,cls.mall_catalog=resources();cls.baseline=dict(b,original_aliases=b['expected_aliases'])

    def test_all16_actual_selected_rewards_both_flags_collection_presets_cold_and_expiry(self):
        f=mixed.MixedGenderConsumers();f.setUp();self.addCleanup(f.doCleanups);f.role['level']=150;s,m=self.enter(f);base=deepcopy(m.store.state);base.items=[];base.equipped=[];seen=set();self.consumer_cases=[]
        try:
            for flags in(0,1):
                for tid in self.baseline['candidate_ids']:
                    rule=self.rules['items'][str(tid)]
                    for choice in rule['choices']:
                        m.store._commit(deepcopy(base));m._restore();s.fashion.completed.clear();s.fashion.expiry_seen.clear();f.tick+=1;execute(m,dict(action='grant',template_id=tid,count=1,bound=flags),f'{142000000000+f.tick:032x}');source=next(i for i in m.store.state.items if i.template_id==tid);f.tick+=1;raw=request(tick=f.tick,slot=source.position,actor=f.actor,indices=(choice['index'],));want=common.expected_gift(m,s.gifts,rule,source,raw,1,choice['grants'],[])
                        self.assertEqual(result(s.handle_request(0x3e80,raw)),0,f.case.events[-3:]);self.assertEqual(m.store.state,want);item,=m.store.state.items;f.wall[0]+=10;f.mono[0]+=10
                        self.assertEqual((item.flags,item.expire_time,item.expire_duration),(1,0,self.baseline['new_lifetimes'][str(item.template_id)]['expire_duration']))
                        _,_,alias,end=self.collect(f,s,m,item,legacy=bool(flags),failure=True);ids=[0]*35;slot=alias['positions'][0];ids[slot-16]=alias['fashion_id'];wire=build_set_wire(ids)
                        self.assertEqual(self.ack(s.handle_request(0x48a,self.packet(f,0x48a,bytes([2,1])+wire+bytes(4)))),0,f.case.events[-3:]);self.assertEqual(self.ack(s.handle_request(0x48a,self.packet(f,0x48a,struct.pack('>BBi',3,1,0)))),0,f.case.events[-3:])
                        owned=deepcopy(m.store.state.fashion_owned);loaded=PurchaseStore(m.store.path,m.actor,self.mall_catalog.policies,wall_clock=lambda:f.wall[0],mono_clock=lambda:f.mono[0]);self.assertEqual((loaded.state.fashion_owned,loaded.state.fashion_sets[1],loaded.state.fashion_active),(owned,wire.hex(),1))
                        for when in(f.wall[0],end-1,end):self.assertEqual(project_role_fashion(loaded.state,now=when)['equipment'][slot],alias['canonical_template']if when<end else 0)
                        with patch.object(m.store,'wall_clock',return_value=end):self.assertTrue(s.fashion.expire())
                        self.assertEqual((m.store.state.fashion_owned,m.store.state.fashion_sets[1]),(owned,wire.hex()))
                        if choice is rule['choices'][-1]and tid==self.baseline['candidate_ids'][-1]:
                            history=[(s.gifts.nonce,raw)];s,m=self.cold(f,s,m);self.assertEqual(m.store.state.fashion_owned,owned);self.replay(s,m,history);self.assertEqual(project_role_fashion(m.store.state,now=f.wall[0])['equipment'][slot],alias['canonical_template'])
                        seen.add((item.template_id,flags));self.consumer_cases.append(dict(source=tid,index=choice['index'],source_flags=flags,actual_source_flags=source.flags,reward=item.template_id,reward_flags=item.flags,fashion=alias['fashion_id'],canonical=alias['canonical_template'],duration=alias['duration'],kind=alias['kind'],native_collection=True,legacy=bool(flags),preset_and_expiry=True))
        finally:s.close()
        self.assertEqual(len(seen),32);self.assertEqual(len(self.consumer_cases),32)

    def test_native_collection_owned_and_signed31_deadline_boundaries_are_atomic(self):
        f=mixed.MixedGenderConsumers();f.setUp();self.addCleanup(f.doCleanups);s,m=self.enter(f);base=deepcopy(m.store.state);base.items=[];base.equipped=[];anchor=f.wall[0];seen=set();plans=[]
        try:
            for key,alias in self.baseline['expected_aliases'].items():
                kind=(alias['kind'],alias['duration'])
                if kind in seen:continue
                seen.add(kind);tid=int(key)
                for label,wall,owned,ok in [('permanent',anchor,0,False),('active',anchor,int(anchor)+10,False),('expired',anchor,int(anchor)-1,True),('deadline-max',2**31-1-alias['duration'],None,True),('deadline-over',2**31-alias['duration'],None,False)]:
                    plans.append((wall,key,alias,label,owned,ok))
            for wall,key,alias,label,owned,ok in sorted(plans,key=lambda p:p[0]):
                tid=int(key);f.wall[0]=wall;m.store._commit(deepcopy(base));m._restore();s.fashion.completed.clear();f.tick+=1;execute(m,dict(action='grant',template_id=tid,count=1,bound=1),f'{142900000000+f.tick:032x}');item,=m.store.state.items
                if owned is not None:
                    draft=deepcopy(m.store.state);draft.fashion_owned[alias['fashion_id']]=owned;m.store._commit(draft);m._restore()
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes();raw=self.packet(f,0x48a,struct.pack('>BBHi',1,2,item.position,123));code=self.ack(s.handle_request(0x48a,raw))
                if ok:self.assertEqual(code,0,(key,label,f.case.events[-3:]));self.assertEqual(m.store.state.fashion_owned[alias['fashion_id']],int(wall)+alias['duration'])
                else:self.assertLess(code,0,(key,label));self.unchanged(m,before,saved)
        finally:s.close()
        self.assertEqual(len(seen),5)

if __name__=='__main__':unittest.main()
