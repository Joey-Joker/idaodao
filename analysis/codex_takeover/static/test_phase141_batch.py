from copy import deepcopy
from dataclasses import replace
from functools import cache
from hashlib import sha256
from pathlib import Path
import json,struct,unittest
from unittest.mock import patch
from gift_catalog import load_catalog
from gift_equipment_rules import compile_basic_equipment,LIFETIME
from gm_core import execute
from native_equipment_catalog import EquipmentCatalog
from native_growth_profile import compose_profile
from native_items import EquipmentItem
from native_mall_catalog import MallCatalog
from static import test_phase114_batch as common
from static import test_phase140_batch as prior
from static import test_phase54_mixed_gender_gift as mixed
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
read=lambda p:json.loads(Path(p).read_bytes());normalized=lambda v:json.loads(json.dumps(v,ensure_ascii=False))
@cache
def resources():return read(OUT/'phase141_batch_adopted_baseline_20261203.json'),load_catalog(),MallCatalog(),EquipmentCatalog()

class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    connect=common.BatchRules.connect
    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog,cls.equipment=resources()

    def test_exact20_additions100_records_all4480_old_rules_and_equipment(self):
        b=self.baseline;self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(4500,1985))
        self.assertEqual(set(self.rules['items'])-set(b['existing_rule_sha256']),set(b['expected_rules']))
        self.assertEqual(set(self.rules['unsupported']),set(b['prior_unsupported_ids'])-set(b['expected_rules']))
        for k,v in b['expected_rules'].items():self.assertEqual(normalized(self.rules['items'][k]),v,k)
        for k,h in b['existing_rule_sha256'].items():self.assertEqual(sha256(json.dumps(self.rules['items'][k],ensure_ascii=False,sort_keys=True).encode()).hexdigest(),h,k)
        gear=self.equipment._items|self.equipment._legacy_items
        self.assertEqual(set(gear),set(b['existing_equipment_sha256']))
        for k,h in b['existing_equipment_sha256'].items():self.assertEqual(sha256(json.dumps(gear[k],ensure_ascii=False,sort_keys=True).encode()).hexdigest(),h,k)
        self.assertEqual((len(b['original_rows']),len(b['original_equipment'])),(100,75));raws={p:(ROOT/p).read_bytes()for p in{v['source']for v in b['original_rows'].values()}}
        for k,v in b['original_rows'].items():
            p=v['policy'];self.assertEqual(len(v['row']),233);self.assertEqual(sha256(raws[v['source']][p['source_offset']:p['source_offset']+p['source_size']]).hexdigest(),v['slice_sha256'],k)
        for k in('17007','17008','17009','17010','17011','1001692','1001631','2410175','2410191'):self.assertIn(k,self.rules['unsupported'])

    def test_all20_both_flags_default_single_atomic_retry_hot_and_cold(self):
        cases=0
        for tid in self.baseline['candidate_ids']:
            r=self.rules['items'][str(tid)];grants=r['career_grants'][5]if tid<17012 else r['grants']
            for flags in(0,1):
                for batch in(0,1):
                    label=f'atomic-{tid}-{flags}-{batch}';m,g,_=self.connect(tid,label=label,flags=flags,level=1);m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes();raw=request(slot=7,actor=m.actor,batch=batch,indices=(),amounts=());want=common.expected_gift(m,g,r,before.items[0],raw,1,grants,[])
                    with patch.object(g,'randbelow',side_effect=AssertionError('fixed equipment drew')):
                        with patch('native_purchase_store.os.replace',side_effect=OSError('phase141 source save'))as failed:self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                        self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:])
                    self.assertEqual(m.store.state,want);self.assertEqual(len(want.items),1);self.assertIsInstance(want.items[0],EquipmentItem);self.assertEqual((want.items[0].flags,want.items[0].expire_time,want.items[0].expire_duration),(1,0,0));saved=m.store.path.read_bytes()
                    self.assertEqual(result(g.handle_request(0x3e80,raw)),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(want,saved));cold,h,_=self.connect(tid,label=label,flags=flags,level=1);self.assertEqual(cold.store.state,want);self.assertEqual(result(h.handle_request(0x3e80,raw)),0);self.assertEqual((cold.store.state,cold.store.path.read_bytes()),(want,saved));cases+=1
        self.assertEqual(cases,80)

    def test_all20_source_level_batch_zero_cooldown_and_full_bag_boundaries(self):
        for tid in self.baseline['candidate_ids']:
            r=self.rules['items'][str(tid)];self.assertEqual((r['min_level'],r['cooldown_ms'],r['required_free_slots']),(1,0,0))
            for label,level,batch in(('level',0,1),('batch',150,2)):
                m,g,_=self.connect(tid,level=level,label=f'{label}-{tid}',count=2);m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes();self.assertLess(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,batch=batch,indices=(),amounts=()))),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            m,g,_=self.connect(tid,count=2,label=f'zero-cd-{tid}');self.assertEqual(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0);self.assertEqual(result(g.handle_request(0x3e80,request(tick=2,slot=7,actor=m.actor,indices=(),amounts=()))),0);self.assertEqual(m.store.state.gift_ready_at,{})
            for count in(1,2):
                m,g,_=self.connect(tid,count=count,free=[],label=f'bag-{tid}-{count}');m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes();code=result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=())))
                if count==1:self.assertEqual(code,0)
                else:self.assertLess(code,0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
        for tid in self.baseline['career_source_ids']:
            for career in(11,12,13):
                m,g,role=self.connect(tid,label=f'no-branch-{tid}-{career}');role['career']=career;m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes();self.assertLess(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))

    def test_every_original_script_cost_skill_binding_and100_lifetimes_guarded(self):
        b=self.baseline;pol={k:v['policy']for k,v in b['original_rows'].items()};rows=read(ROOT/'static/gifts/item_gift_rows.json')['items']
        for tid in b['candidate_ids']:
            row=rows[str(tid)];self.assertEqual(normalized(compile_basic_equipment(row,self.mall_catalog.items,pol)),b['expected_rules'][str(tid)])
            for change in(dict(condition='return UnknownCondition()'),dict(other_effect=row['other_effect']+'UnknownCall()'),dict(other_effect=row['other_effect'].replace('40290','40280')),dict(cost_item=1),dict(other_batch_effect='UnknownCall()'),dict(skill=999),dict(batch_max=2)):
                with self.assertRaises(ValueError):compile_basic_equipment(dict(row,**change),self.mall_catalog.items,pol)
            bad=deepcopy(pol);bad[str(tid)]['binding']=0
            with self.assertRaises(ValueError):compile_basic_equipment(row,self.mall_catalog.items,bad)
            required={str(tid),*(str(v['equipment'])for v in b['equipment_branches'][str(tid)])}
            for key in required:
                for field in LIFETIME:
                    bad=deepcopy(pol);bad[key][field]=1
                    with self.assertRaises(ValueError):compile_basic_equipment(row,self.mall_catalog.items,bad)

    def test_all75_original_equipment_level_body_career_and_pvp_domain_gates(self):
        for k,row in self.baseline['original_equipment'].items():
            self.assertEqual(self.equipment.row(int(k)),row,k);slot=row['allowed_slots'][0];career=row['equip_careers'][0];career=5 if career==-1 else career
            for sex in(1,2,3):
                if sex in row['sex_demand']:self.equipment.require_eligible(int(k),slot,level=70,career=career,sex=sex,container=8)
                else:
                    with self.assertRaises(ValueError):self.equipment.require_eligible(int(k),slot,level=70,career=career,sex=sex,container=8)
            for changes in(dict(level=69),dict(container=1),dict(slot=16)):
                args=dict(slot=slot,level=70,career=career,sex=row['sex_demand'][0],container=8);args.update(changes)
                with self.assertRaises(ValueError):self.equipment.require_eligible(int(k),**args)
            if row['equip_careers']!=[-1]:
                with self.assertRaises(ValueError):self.equipment.require_eligible(int(k),slot,level=70,career=(career+1)%11,sex=row['sex_demand'][0],container=8)

class BatchSessions(unittest.TestCase):
    enter=prior.BatchSessions.enter
    packet=prior.BatchSessions.packet
    cold=prior.BatchSessions.cold
    unchanged=prior.BatchSessions.unchanged
    replay=prior.BatchSessions.replay
    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog,cls.equipment=resources()

    def test_all20_actual_gift_equipment_both_flags_native_wear_unwear_profiles_and_cold(self):
        seen=set();self.consumer_cases=[]
        career=5;f=mixed.MixedGenderConsumers();f.setUp();self.addCleanup(f.doCleanups);f.role['level']=70;s,m=self.enter(f);base=deepcopy(m.store.state);base.items=[];base.equipped=[];sex=1
        try:
            sources=self.baseline['fixed_source_ids']
            for flags in(0,1):
                for index,tid in enumerate(sources):
                    m.store._commit(deepcopy(base));m._restore();f.tick+=1;execute(m,dict(action='grant',template_id=tid,count=1,bound=flags),f'{14100000000000+f.tick:032x}');source=next(i for i in m.store.state.items if i.template_id==tid);r=self.rules['items'][str(tid)];grants=r['grants'];f.tick+=1;raw=request(tick=f.tick,slot=source.position,actor=f.actor,indices=(),amounts=());want=common.expected_gift(m,s.gifts,r,source,raw,1,grants,[])
                    self.assertEqual(result(s.handle_request(0x3e80,raw)),0,f.case.events[-3:]);self.assertEqual(m.store.state,want);history=[(s.gifts.nonce,raw)];item=next(i for i in m.store.state.items if i.template_id==grants[0]['template_id']);self.assertIsInstance(item,EquipmentItem);self.assertEqual(item.flags,1);row=self.equipment.row(item.template_id);slot=row['allowed_slots'][0];before,saved=deepcopy(m.store.state),m.store.path.read_bytes();wear=self.packet(f,0x3e80,struct.pack('>BBHBHHi',1,2,item.position,8,slot,0,0))
                    if index==0:
                        with patch('native_purchase_store.os.replace',side_effect=OSError('phase141 wear save'))as failed:
                            with self.assertRaises(OSError):s.handle_request(0x3e80,wear)
                        self.assertTrue(failed.called);self.unchanged(m,before,saved)
                    self.assertEqual(result(s.handle_request(0x3e80,wear)),0,f.case.events[-3:]);self.assertNotIn(item.guid,{i.guid for i in m.store.state.items});self.assertIn(replace(item,container=8,position=slot),m.store.state.equipped);expected=compose_profile(s.base_profile,m.store.state)
                    for key in('primary','fight','powers','_ratings'):self.assertEqual(s.profile[key],expected[key],(career,tid,key))
                    want,saved=deepcopy(m.store.state),m.store.path.read_bytes();self.assertEqual(result(s.handle_request(0x3e80,wear)),0);self.unchanged(m,want,saved)
                    if index==len(sources)-1:
                        profile=deepcopy(s.profile);s,m=self.cold(f,s,m);self.replay(s,m,history);self.assertEqual(m.store.state.equipped,want.equipped)
                        for key in('primary','fight','powers','_ratings'):self.assertEqual(s.profile[key],profile[key])
                    unwear=self.packet(f,0x3e80,struct.pack('>BBHBHHi',1,8,slot,2,item.position,0,0));self.assertEqual(result(s.handle_request(0x3e80,unwear)),0,f.case.events[-3:]);self.assertIn(item,m.store.state.items);self.assertFalse(m.store.state.equipped);expected=compose_profile(s.base_profile,m.store.state)
                    for key in('primary','fight','powers','_ratings'):self.assertEqual(s.profile[key],expected[key])
                    seen.add((item.template_id,flags));self.consumer_cases.append(dict(source=tid,source_flags=flags,actual_source_flags=source.flags,career=career,sex=sex,equipment=item.template_id,equipment_flags=item.flags,container=8,slot=slot,native_wear_unwear=True))
        finally:s.close()
        self.assertEqual(len(seen),40);self.assertEqual(len(self.consumer_cases),40)

if __name__=='__main__':unittest.main()
