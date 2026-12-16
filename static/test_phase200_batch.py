"""45种原脚印整批验证；所有角色文件由外层runner约束到Temp。"""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import json,struct,unittest
from types import SimpleNamespace
from unittest.mock import Mock,patch

from gift_catalog import load_catalog
from native_item_lifetime import initial_fields
from native_items import NormalItem,build_used
from native_mall_catalog import MallCatalog
import native_footprints as footprints
from static import test_phase114_batch as common
from static import test_phase188_batch as previous
from static import test_phase199_batch as parent_oracle
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase200_footprint_batch_20261205'
read=lambda p:json.loads(Path(p).read_bytes())
canonical=lambda v:json.dumps(json.loads(json.dumps(v)),ensure_ascii=False,sort_keys=True)


class BatchRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.baseline=read(OUT/'baseline.json');cls.rules=load_catalog();cls.mall_catalog=MallCatalog()

    def test_exact45_new_6873_old_rules_complete_original_records_and_duration_contracts(self):
        b=self.baseline;ids=set(b['sources'])
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(6918,902))
        self.assertEqual(set(self.rules['items'])-b['before_rule_hashes'].keys(),ids)
        self.assertEqual(self.rules['unsupported'],b['before_pending'])
        self.assertEqual({k:self.rules['items'][k]for k in ids},b['expected_rules'])
        for key,h in b['before_rule_hashes'].items():self.assertEqual(sha256(canonical(self.rules['items'][key]).encode()).hexdigest(),h,key)
        data=footprints.extra_resources();self.assertEqual(data,read(OUT/'resource.json'))
        raw=(ROOT/'static/mall/general_item_resources_20261112/ItemTable_Retail_plain.bin').read_bytes()
        for key,e in b['source_rows'].items():
            record=e['original_record'];self.assertEqual(len(record['row']),233)
            self.assertEqual(sha256(raw[record['offset']:record['offset']+record['size']]).hexdigest(),record['sha256'])
            self.assertEqual(self.rules['items'][key]['footprint_duration'],e['seconds'])
            self.assertLess(e['seconds']*1000,2**32)
            self.assertEqual(self.rules['items'][key]['binding'],e['policy']['binding'])
        self.assertNotIn('1801671',data['sources']);self.assertNotIn('1801671',self.rules['items'])
        self.assertEqual(data['sources']['10120001']['expected_rule']['binding'],2)
        self.assertEqual(data['sources']['10120001']['expected_rule']['cooldown_ms'],0)
        self.assertEqual(len(data['sources']['10120001']['condition_branches']),3)
        self.assertIn(401324,footprints.SUPPORTED_BUFFS)
        print('PHASE200_NEW',len(ids),'PRIOR_RULES',6873,'ORIGINAL233',len(b['source_rows']),'U32_EXCLUDED_60D',1)

    def test_all_source_policy_projection_guards_resource_hash_and_60day_remain_rejected(self):
        data=footprints.extra_resources()
        for key in self.baseline['sources']:
            for field in ('row','policy','expected_rule'):
                bad=deepcopy(data)
                if field=='row':bad['sources'][key][field]['other_effect']='unexpected()'
                elif field=='policy':bad['sources'][key][field]['binding']+=1
                else:bad['sources'][key][field]['footprint_duration']+=1
                with patch.object(footprints,'extra_resources',return_value=bad):
                    with self.assertRaisesRegex(ValueError,'changed'):footprints.apply_gift_rules(dict(items={},unsupported={}))
        family=read(OUT.parent/'phase200_footprint_family_readiness_20261205.json');entry=family['per_source']['1801671']
        bad=deepcopy(data);bad['sources']['1801671']=dict(row=entry['row'],policy=entry['policy'])
        with patch.object(footprints,'extra_resources',return_value=bad):
            with self.assertRaisesRegex(ValueError,'not representable'):footprints.apply_gift_rules(dict(items={},unsupported={}))
        footprints.extra_resources.cache_clear();original=Path.read_bytes
        with patch.object(Path,'read_bytes',lambda p:b'{}'if p==footprints.EXTRA_SOURCE else original(p)):
            with self.assertRaisesRegex(ValueError,'resources changed'):footprints.extra_resources()
        footprints.extra_resources.cache_clear();self.assertEqual(footprints.extra_resources(),data)
        print('PHASE200_SOURCE_POLICY_GUARDS',45*3,'RESOURCE_HASH_AND_60DAY',2)


class BatchSessions(unittest.TestCase):
    fixture=previous.BatchSessions.fixture
    cold=previous.BatchSessions.cold

    @classmethod
    def setUpClass(cls):
        cls.baseline=BatchRules.baseline;cls.rules=BatchRules.rules;cls.mall_catalog=BatchRules.mall_catalog

    def seed(self,f,s,m,base,tid,flags=0,count=1,deadline=None):
        f.mono[0]+=3;f.tick+=1;draft=deepcopy(base)
        end,duration=initial_fields(tid,f.wall[0]);item=NormalItem(tid,5,count,7,flags=flags,expire_time=end if deadline is None else deadline,expire_duration=duration)
        draft.items=[item];m.store._commit(draft);m._restore();return item

    def same(self,m,before,saved):
        self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))

    def used(self,f,s,m,rule,raw,item):
        wanted=common.expected_gift(m,s.gifts,rule,item,raw,1,[],[])
        wanted.footprints={rule['footprint']:int(f.wall[0])+rule['footprint_duration']}
        packets=s.handle_request(0x3e80,raw);self.assertEqual(result(packets),0,f.case.events[-3:])
        self.assertEqual(m.store.state,wanted)
        self.assertIn(build_used(item.template_id,1,int(bool(item.flags)or rule['binding']in(1,2))),packets)
        adds=[p for p in packets if int.from_bytes(p[4:8],'big')==0x161 and struct.unpack_from('>I',p,24)[0]==rule['footprint']]
        self.assertTrue(adds)
        buff,source,serial,forever,milliseconds,layers,parameters=struct.unpack_from('>IQIBIHB',adds[-1],24)
        self.assertEqual((buff,source,forever,milliseconds,layers,parameters),(rule['footprint'],f.actor,0,rule['footprint_duration']*1000,1,0))
        return packets

    def test_all45_two_flags_default_single_atomic_hot_and_segmented_cold(self):
        f,s,m=self.fixture(level=200);base=deepcopy(m.store.state);base.items=[];base.equipped=[];cases=0;segments=0
        try:
            for key in self.baseline['sources']:
                rule=self.rules['items'][key]
                for flags in (0,1):
                    for batch in (0,1):
                        item=self.seed(f,s,m,base,int(key),flags)
                        s.gifts.timed_appearance.sync()
                        raw=request(tick=f.tick,actor=f.actor,batch=batch,indices=(),amounts=())
                        before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                        with patch('native_purchase_store.os.replace',side_effect=OSError('phase200 save'))as failed:
                            self.assertEqual(result(s.handle_request(0x3e80,raw)),-120008)
                        self.assertTrue(failed.called);self.same(m,before,saved)
                        self.used(f,s,m,rule,raw,item);after,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                        self.assertEqual(result(s.handle_request(0x3e80,raw)),0);self.same(m,after,saved);cases+=1
                        if cases%20==0:
                            nonce=s.gifts.nonce;s,m=self.cold(f,s);segments+=1;self.assertEqual(m.store.state,after)
                            current=s.gifts.nonce;s.gifts.nonce=nonce;self.assertEqual(result(s.handle_request(0x3e80,raw)),0);s.gifts.nonce=current
                            self.same(m,after,saved)
            self.assertEqual((cases,segments),(180,9));print('PHASE200_ATOMIC_NATIVE_USE',cases,'COLD_SEGMENTS',segments)
        finally:s.close()

    def test_all_exact_blockers_saved_and_entry_skill_guards_expired_allowed_custom_notice_order(self):
        f,s,m=self.fixture(level=200);base=deepcopy(m.store.state);base.items=[];base.equipped=[];cases=0
        try:
            for key in self.baseline['sources']:
                rule=self.rules['items'][key]
                notices=rule.get('footprint_notice_by_buff',[[buff,footprints.BLOCKED]for buff in rule['footprint_blockers']])
                for buff,notice in notices:
                    for external in (False,True):
                        self.seed(f,s,m,base,int(key));draft=deepcopy(m.store.state)
                        if external:
                            from native_timed_appearance import TimedAppearance
                            from native_purchase_store import PurchaseError
                            entry=SimpleNamespace(state=object(),actor=f.actor,clock=lambda:f.mono[0],
                                _buff=lambda state,actor,kind,now:object()if kind==buff else None)
                            context=SimpleNamespace(scene_ready=True,active=[SimpleNamespace(entry_skills=entry),None,m])
                            before=deepcopy(draft)
                            with self.assertRaises(PurchaseError)as rejected:TimedAppearance(context).apply(draft,rule)
                            self.assertEqual(str(rejected.exception),notice);self.assertEqual(draft,before);cases+=1
                            continue
                        if not external:draft.footprints={buff:int(f.wall[0])+1};m.store._commit(draft);m._restore()
                        before,saved=deepcopy(m.store.state),m.store.path.read_bytes();entry=s.active[0].entry_skills
                        packets=s.handle_request(0x3e80,request(tick=f.tick,actor=f.actor,indices=(),amounts=()))
                        self.assertEqual(result(packets),-120008,(key,buff,external));self.same(m,before,saved)
                        from native_system_chat import build_system_chat
                        self.assertIn(build_system_chat(notice,server_time=int(f.wall[0])),packets);cases+=1
                item=self.seed(f,s,m,base,int(key));draft=deepcopy(m.store.state);draft.footprints={rule['footprint']:int(f.wall[0])};m.store._commit(draft);m._restore()
                packets=s.handle_request(0x3e80,request(tick=f.tick,actor=f.actor,indices=(),amounts=()));self.assertEqual(result(packets),0)
            rule=self.rules['items']['10120001'];self.seed(f,s,m,base,10120001);draft=deepcopy(m.store.state)
            draft.footprints={300024:int(f.wall[0])+1,300048:int(f.wall[0])+1};m.store._commit(draft);m._restore()
            from native_system_chat import build_system_chat
            packets=s.handle_request(0x3e80,request(tick=f.tick,actor=f.actor,indices=(),amounts=()))
            self.assertEqual(result(packets),-120008);self.assertIn(build_system_chat(rule['footprint_notice_by_buff'][0][1],server_time=int(f.wall[0])),packets)
            print('PHASE200_EXACT_BLOCKER_GUARDS',cases,'EXPIRED_ALLOW',45,'CUSTOM_ORDER',1)
        finally:s.close()

    def test_request_gates_full_bag_exact_expiry_cooldown_and_all_effect_expiry_packets(self):
        f,s,m=self.fixture(level=200);base=deepcopy(m.store.state);base.items=[];base.equipped=[];gates=0;cooldowns=0
        try:
            for key in self.baseline['sources']:
                tid=int(key);rule=self.rules['items'][key]
                for changes in(dict(action=7),dict(batch=2),dict(indices=(0,),amounts=(1,))):
                    self.seed(f,s,m,base,tid);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    raw=request(**(dict(tick=f.tick,actor=f.actor,indices=(),amounts=())|changes))
                    self.assertLess(result(s.handle_request(0x3e80,raw)),0);self.same(m,before,saved);gates+=1
                self.seed(f,s,m,base,tid,deadline=int(f.wall[0]));before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                self.assertLess(result(s.gifts.handle_request(0x3e80,request(tick=f.tick,actor=f.actor,indices=(),amounts=()))),0);self.same(m,before,saved);gates+=1
                if rule['min_level']>1:
                    self.seed(f,s,m,base,tid);s.role['level']=rule['min_level']-1;before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    self.assertLess(result(s.handle_request(0x3e80,request(tick=f.tick,actor=f.actor,indices=(),amounts=()))),0);self.same(m,before,saved);s.role['level']=200;gates+=1
                self.seed(f,s,m,base,tid);draft=deepcopy(m.store.state)
                draft.items.extend(NormalItem(2002018,100+p,1,p)for p in range(draft.bag_slots)if p!=7);m.store._commit(draft);m._restore()
                s.gifts.timed_appearance.sync()
                self.assertEqual(result(s.handle_request(0x3e80,request(tick=f.tick,actor=f.actor,indices=(),amounts=()))),0);self.assertEqual(len(m.store.state.items),draft.bag_slots-1)
                appearance=s.gifts.timed_appearance;end=m.store.state.footprints[rule['footprint']];now=f.wall[0]
                f.wall[0]=end-1;self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x162 for p in appearance.sync()))
                f.wall[0]=end;self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x162 for p in appearance.sync()));f.wall[0]=now
                if rule['cooldown_ms']:
                    self.seed(f,s,m,base,tid,count=2);self.assertEqual(result(s.handle_request(0x3e80,request(tick=f.tick,actor=f.actor,indices=(),amounts=()))),0)
                    draft=deepcopy(m.store.state);draft.footprints={};m.store._commit(draft);m._restore();s.gifts.timed_appearance.sync();f.tick+=1
                    raw=request(tick=f.tick,actor=f.actor,indices=(),amounts=());before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    f.mono[0]+=rule['cooldown_ms']/1000-.00001;self.assertLess(result(s.handle_request(0x3e80,raw)),0);self.same(m,before,saved)
                    f.mono[0]+=.00002;self.assertEqual(result(s.handle_request(0x3e80,raw)),0);cooldowns+=1
            print('PHASE200_REQUEST_GATES',gates,'FULL_BAG_STATE_USES',45,'COOLDOWNS',cooldowns,'EXACT_EFFECT_EXPIRIES',90)
        finally:s.close()

    def test_actual_parent2490373_to_three_day_red_leaf_failure_retry_and_cold(self):
        f,s,m=self.fixture(level=200);base=deepcopy(m.store.state);base.items=[];base.equipped=[]
        stage=OUT.parent/'phase199_inventory_batch_20261205';data=read(stage/'oracle.json');sample=next(v for v in read(stage/'baseline.json')['scenarios']if v['source']==2490373)
        selected=next((pid,pi,gi,ii)for pid,pi,gi,pool,parcel,group,nodes in parent_oracle.raw_groups(data,sample)for ii,node in enumerate(nodes)if node['m_nItemId']==20171011)
        try:
            for flags in(0,1):
                self.seed(f,s,m,base,2490373,flags);pid,pi,gi,ii=selected;grants,wallets,tickets,_,_,_=parent_oracle.raw_plan(data,sample,(pid,pi,gi),ii)
                s.gifts.randbelow=Mock(side_effect=tickets);self.assertEqual(result(s.handle_request(0x3e80,request(tick=f.tick,actor=f.actor,indices=(),amounts=()))),0)
                item=next(i for i in m.store.state.items if i.template_id==20171011);self.assertEqual(item.flags,0)
                f.tick+=1;f.mono[0]+=3;raw=request(tick=f.tick,slot=item.position,actor=f.actor,indices=(),amounts=());before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch('native_purchase_store.os.replace',side_effect=OSError('phase200 red leaf child'))as failed:self.assertLess(result(s.handle_request(0x3e80,raw)),0)
                self.assertTrue(failed.called);self.same(m,before,saved);self.assertEqual(result(s.handle_request(0x3e80,raw)),0)
                self.assertEqual(m.store.state.footprints,{400117:int(f.wall[0])+259200});after,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                nonce=s.gifts.nonce;s,m=self.cold(f,s);self.assertEqual(m.store.state,after)
                current=s.gifts.nonce;s.gifts.nonce=nonce;self.assertEqual(result(s.handle_request(0x3e80,raw)),0);s.gifts.nonce=current;self.same(m,after,saved)
            print('PHASE200_ACTUAL_PARENT_TO_CHILD',2,'EXPLICIT_NONBINDING',2,'CHILD_COLD',2)
        finally:s.close()

    def test_all15_existing_footprint_items_keep_default_block_notice_and_actual_use(self):
        f,s,m=self.fixture(level=200);base=deepcopy(m.store.state);base.items=[];base.equipped=[];cases=0
        old=read(OUT/'catalog_before.json')['items']
        try:
            for tid in{**footprints.BUFFS,**footprints.WEEK_BUFFS}:
                key=str(tid);rule=old[key];item=self.seed(f,s,m,base,tid);self.used(f,s,m,rule,request(tick=f.tick,actor=f.actor,indices=(),amounts=()),item)
                self.seed(f,s,m,base,tid);draft=deepcopy(m.store.state);draft.footprints={rule['footprint']:int(f.wall[0])+1};m.store._commit(draft);m._restore()
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes();packets=s.handle_request(0x3e80,request(tick=f.tick,actor=f.actor,indices=(),amounts=()))
                from native_system_chat import build_system_chat
                self.assertEqual(result(packets),-120008);self.assertIn(build_system_chat(footprints.BLOCKED,server_time=int(f.wall[0])),packets);self.same(m,before,saved);cases+=1
            self.assertEqual(cases,15);print('PHASE200_LEGACY_FOOTPRINTS_ACTUAL_USE_AND_REJECTION',cases)
        finally:s.close()
