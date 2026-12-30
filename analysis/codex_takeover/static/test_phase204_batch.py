"""69种心像整族来源、原ID、升级、重复、原成就与事务验证。"""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import json,struct,unittest
from unittest.mock import patch

from gift_catalog import load_catalog
from native_items import NormalItem,build_used
from native_purchase_store import PurchaseError,MAX_RECEIPTS
from achievement_state import ensure
from achievement_catalog import catalog as achievements
from achievement_progress import Conditions,completed,totals
from skill_protocol import response
import native_island_effigy as original
from static import test_phase188_batch as prior
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
from static.test_career_session_integration import partner_request

ROOT=Path(__file__).resolve().parents[1]
STAGE=ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase204_effigy_batch_20261205'
read=lambda p:json.loads(Path(p).read_bytes())
canonical=lambda v:json.dumps(json.loads(json.dumps(v)),ensure_ascii=False,sort_keys=True)


def expected_sync(owned):
    return response(0x7d70,struct.pack('>i',len(owned))+b''.join(struct.pack('>ii',int(k),q)
        for k,q in sorted(owned.items(),key=lambda x:int(x[0])))+b'\0'*8)


class BatchRules(unittest.TestCase):
    def test_all69_original233_and_6977_prior_catalog_unchanged(self):
        b=read(STAGE/'baseline.json');data=original.resources();catalog=load_catalog()
        self.assertEqual((len(catalog['items']),len(catalog['unsupported'])),(7046,902))
        self.assertEqual(catalog['unsupported'],b['before_pending'])
        self.assertEqual(set(catalog['items'])-b['before_rule_hashes'].keys(),set(b['sources']))
        self.assertEqual({key:catalog['items'][key]for key in b['sources']},b['expected_rules'])
        for key,h in b['before_rule_hashes'].items():self.assertEqual(sha256(canonical(catalog['items'][key]).encode()).hexdigest(),h,key)
        self.assertEqual(data,read(STAGE/'resource.json'))
        self.assertEqual(len(data['items']),69)
        raw=(ROOT/'static/mall/general_item_resources_20261112/ItemTable_Retail_plain.bin').read_bytes()
        counts={};mismatches=[]
        for key,e in data['items'].items():
            frozen=b['entries'][key];rule=catalog['items'][key]
            for field in ('item','policy','warehouse_id','effigy_kind','effigy_index'):
                self.assertEqual(e[field],frozen[field],(key,field))
            rec=frozen['original_record']
            self.assertEqual(sha256(raw[rec['offset']:rec['offset']+rec['size']]).hexdigest(),rec['sha256'])
            self.assertEqual(len(e['original_item233']),233)
            self.assertEqual(rule['script'],e['item']['other_effect'])
            self.assertEqual((rule['binding'],rule['cooldown_ms'],rule['min_level'],rule['max_level']),(2,0,0,0))
            self.assertEqual(rule['effigy']['index'],e['effigy_index'])
            self.assertEqual(rule['effigy']['warehouse'],e['warehouse_id'])
            group=(bool(e['warehouse_id']),e['effigy_kind']);counts[group]=counts.get(group,0)+1
            if e['warehouse_id'] and e['warehouse_id']!=e['effigy_index']:mismatches.append(int(key))
        self.assertEqual(counts,{(True,0):23,(False,0):23,(False,3):23})
        self.assertEqual(sorted(mismatches),[10530012,10530013,10530015])
        self.assertEqual(len(data['requirements']),82)
        self.assertEqual(b['approval']['answer'],'采用本地规则，整批接入69种')
        self.assertFalse(b['approval']['original_server_write_equivalence'])
        print('PHASE204_ORIGINAL69_PRIOR6977_PENDING902_ORIGINAL_ID_MISMATCH3')

    def test_resource_original_policy_script_and_achievement_drift_rejected(self):
        data=deepcopy(original.resources());saved=Path.read_bytes
        original.resources.cache_clear()
        with patch.object(Path,'read_bytes',lambda p:b'{}'if p==original.SOURCE else saved(p)):
            with self.assertRaisesRegex(ValueError,'resources changed'):original.resources()
        original.resources.cache_clear()
        for field,sub in (('item','other_effect'),('item','condition'),('policy','binding')):
            changed=deepcopy(data);changed['items']['10530002'][field][sub]='changed'
            with patch.object(original,'resources',return_value=changed):
                with self.assertRaises(ValueError):original.apply_rules(dict(items={},unsupported={}))
        for field,sub in (('requirements','eAchvReqType'),('definitions','dwAchvPoint')):
            changed=deepcopy(data);key=next(iter(changed[field]));changed[field][key][sub]+=1
            with patch.object(original,'resources',return_value=changed):
                with self.assertRaisesRegex(ValueError,'achievement definitions changed'):
                    original.apply_rules(dict(items={},unsupported={}))
        print('PHASE204_RESOURCE_HASH_AND_FIVE_CONTRACT_GUARDS')


class BatchSessions(unittest.TestCase):
    fixture=prior.BatchSessions.fixture
    cold=prior.BatchSessions.cold

    @classmethod
    def setUpClass(cls):
        cls.b=read(STAGE/'baseline.json');cls.entries=cls.b['entries']
        cls.rules=load_catalog()['items']

    def seed(self,f,m,base,key,flags=0,count=1):
        f.mono[0]+=1;f.tick+=1;draft=deepcopy(base)
        draft.items=[NormalItem(int(key),5,count,7,flags=flags)]
        m.store._commit(draft);m._restore()
        return request(tick=f.tick,actor=f.actor,indices=(),amounts=())

    def unchanged(self,m,before,saved):
        self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))

    def check_conditions(self,state,role):
        conditions=Conditions(state,role);facts=state.effigy.get('unlocked',[]);owned=state.effigy.get('owned',{})
        for key,req in original.resources()['requirements'].items():
            q,i=req['iAchvReqParam1'],req['iAchvReqParam2']
            if req['eAchvReqType']==355:
                want=max(state.achievements.get('counters',{}).get(key,0),sum(q==pq and (not i or i==pi)for pq,pi in facts))
                self.assertEqual(conditions.value(req)or 0,want,key)
            else:
                want=sum((q==-2 or q==pq)and (not i or str(i)==pi)for pi,pq in owned.items())
                self.assertEqual(conditions.value(req),want,key)

    def test_all69_four_source_variants_atomic_failure_retry_hot_and_cold_replay(self):
        f,s,m=self.fixture();base=deepcopy(m.store.state);base.items=[];base.equipped=[]
        cases=colds=0
        try:
            for key,e in self.entries.items():
                for flags in (0,1):
                    for batch in (0,1):
                        self.seed(f,m,base,key,flags,count=2)
                        raw=request(tick=f.tick,actor=f.actor,batch=batch,indices=(),amounts=())
                        before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                        real_replace=__import__('os').replace
                        def fail_role(src,dst):
                            if Path(dst)==m.store.path:raise OSError('phase204 role save')
                            return real_replace(src,dst)
                        with patch('native_purchase_store.os.replace',side_effect=fail_role)as failed:
                            packets=s.handle_request(0x3e80,raw)
                        self.assertLess(result(packets),0);self.assertTrue(failed.called)
                        self.unchanged(m,before,saved)
                        self.assertFalse(any(int.from_bytes(p[4:8],'big')in(0x7d70,0x72c0,0x72c1,0x3e84)for p in packets))
                        packets=s.handle_request(0x3e80,raw);self.assertEqual(result(packets),0,(key,f.case.events[-3:]))
                        state=m.store.state;quality=e['effigy_kind'];index=e['effigy_index'];warehouse=e['warehouse_id']
                        self.assertEqual(state.effigy,dict(owned={str(index):quality},unlocked=[[quality,index]]))
                        self.assertEqual(state.furniture,({warehouse:1}if warehouse else{}))
                        self.assertEqual(state.items,[replace(before.items[0],count=1)])
                        self.assertEqual(state.wallets,before.wallets)
                        self.assertIn(build_used(int(key),1,1),packets)
                        self.assertIn(expected_sync({str(index):quality}),packets)
                        if warehouse:
                            expected=response(0x72c0,struct.pack('>BIHBII',0,1,warehouse,0,1,0))
                            self.assertIn(expected,packets)
                        self.check_conditions(state,s.role)
                        for name,value in vars(before).items():
                            if name not in {'items','receipts','effigy','furniture','achievements'}:
                                self.assertEqual(getattr(state,name),value,(key,name))
                        before,saved=deepcopy(state),m.store.path.read_bytes();nonce=s.gifts.nonce
                        self.assertEqual(result(s.handle_request(0x3e80,raw)),0);self.unchanged(m,before,saved)
                        cases+=1
                if cases%48==0 or cases==276:
                    business=deepcopy((m.store.state.effigy,m.store.state.furniture,m.store.state.achievements,m.store.state.receipts))
                    with patch.object(original,'snapshot',wraps=original.snapshot)as wire:
                        s,m=self.cold(f,s)
                    self.assertTrue(wire.called)
                    self.assertEqual((m.store.state.effigy,m.store.state.furniture,m.store.state.achievements,m.store.state.receipts),business)
                    before,saved=deepcopy(m.store.state),m.store.path.read_bytes();current=s.gifts.nonce;s.gifts.nonce=nonce
                    self.assertEqual(result(s.handle_request(0x3e80,raw)),0);s.gifts.nonce=current
                    self.unchanged(m,before,saved);colds+=1
            self.assertEqual((cases,colds),(276,6))
        finally:s.close()
        print('PHASE204_REAL_SOURCE276_FAILURE276_HOT276_COLD6_ORIGINAL_WAREHOUSE_WIRE')

    def test_all23_quality_orders_duplicates_zero_quantity_membership_and_original_warehouse_ids(self):
        f,s,m=self.fixture();base=deepcopy(m.store.state);base.items=[];base.equipped=[]
        groups={}
        for key,e in self.entries.items():groups.setdefault(e['effigy_index'],{})['warehouse'if e['warehouse_id']else str(e['effigy_kind'])]=key
        cases=rejects=0
        try:
            for index,g in groups.items():
                for order in (('0','3','warehouse'),('3','0','warehouse'),('warehouse','0','3')):
                    draft=deepcopy(base)
                    for label in order:
                        key=g[label];e=self.entries[key];prior_quality=draft.effigy.get('owned',{}).get(str(index),-1)
                        raw=self.seed(f,m,draft,key);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                        packets=s.handle_request(0x3e80,raw)
                        success=e['warehouse_id']not in draft.furniture if e['warehouse_id']else prior_quality<e['effigy_kind']
                        if success:
                            self.assertEqual(result(packets),0,(index,order,label,f.case.events[-3:]))
                            self.assertGreaterEqual(m.store.state.effigy['owned'][str(index)],prior_quality)
                            self.check_conditions(m.store.state,s.role);cases+=1
                        else:
                            self.assertLess(result(packets),0);self.unchanged(m,before,saved);rejects+=1
                        draft=deepcopy(m.store.state)
                    self.assertEqual(draft.effigy['owned'],{str(index):3})
                    self.assertEqual(draft.effigy['unlocked'],[[0,index],[3,index]])
                    warehouse=self.entries[g['warehouse']]['warehouse_id'];self.assertEqual(draft.furniture,{warehouse:1})
                    # 原条件按成员存在性判断：库存耗尽依然不能重复解锁。
                    draft.furniture[warehouse]=0;raw=self.seed(f,m,draft,g['warehouse'])
                    before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    packets=s.handle_request(0x3e80,raw);self.assertLess(result(packets),0);self.unchanged(m,before,saved)
                    rejects+=1
            self.assertEqual((len(groups),cases,rejects),(23,161,115))
        finally:s.close()
        print('PHASE204_QUALITY_ORDERS69_SUCCESS161_REJECT115_NO_DOWNGRADE_ZERO_MEMBER')

    def test_all69_original_request_gates_no_consumption_and_success_on_full_bag(self):
        f,s,m=self.fixture();base=deepcopy(m.store.state);base.items=[];base.equipped=[];rejected=0
        try:
            for key in self.entries:
                self.seed(f,m,base,key);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                for opts in (dict(batch=2),dict(action=7),dict(action=8),dict(reward=1),dict(indices=(0,),amounts=(1,))):
                    f.tick+=1;raw=request(tick=f.tick,actor=f.actor,**(dict(indices=(),amounts=())|opts))
                    packets=s.gifts.handle_request(0x3e80,raw)
                    self.assertLess(result(packets),0);self.unchanged(m,before,saved);rejected+=1
            key='10530002';self.seed(f,m,base,key);draft=deepcopy(m.store.state)
            from native_purchase_store import allocation_slots
            slots=allocation_slots(draft.items[0],draft.bag_slots)
            draft.items=[NormalItem(int(key),1000+p,2,p)for p in slots];m.store._commit(draft);m._restore()
            f.tick+=1;packets=s.handle_request(0x3e80,request(tick=f.tick,slot=slots[0],actor=f.actor,indices=(),amounts=()))
            self.assertEqual(result(packets),0);self.assertEqual(len(m.store.state.items),len(slots))
            self.assertEqual(m.store.state.furniture,{1:1})
            self.assertEqual(rejected,345)
        finally:s.close()
        print('PHASE204_REQUEST_GATES345_FULL_BAG_NO_ITEM_SLOT_NEEDED')

    def test_old_schema_migration_legacy_counters_and_invalid_progress_atomic_validation(self):
        f,s,m=self.fixture();base=deepcopy(m.store.state)
        try:
            raw=json.loads(m.store.path.read_bytes());raw['version']=279;raw.pop('effigy',None)
            before=m.store._decode(raw);self.assertEqual(before.effigy,{})
            ensure(before)['counters'].update({'7847':7,'7848':1});original.unlock(before,self.rules['10530002']['effigy'])
            self.assertEqual(before.achievements['counters']['7847'],7)
            self.assertEqual(before.achievements['counters']['7848'],1)
            m.store._commit(before);self.assertEqual(json.loads(m.store.path.read_bytes())['version'],280)
            s,m=self.cold(f,s);self.assertEqual(m.store.state.effigy,before.effigy)
            self.assertEqual(m.store.state.achievements['counters']['7847'],7)
            doc=json.loads(m.store.path.read_bytes());doc['version']=279
            with self.assertRaises(PurchaseError):m.store._decode(doc)
            saved=m.store.path.read_bytes();prior_state=deepcopy(m.store.state)
            bad=[[],{'owned':{},'unlocked':[],'visitor':1},{'owned':{'1':False},'unlocked':[[0,1]]},
                 {'owned':{'0':0},'unlocked':[[0,0]]},{'owned':{'1':4},'unlocked':[[4,1]]},
                 {'owned':{'1':3},'unlocked':[[0,1]]},{'owned':{'1':0},'unlocked':[[0,1],[0,1]]},
                 {'owned':{'1':0},'unlocked':[[0,1],[3,1]]},{'owned':{'1':3},'unlocked':[[3,1],[0,1]]}]
            for value in bad:
                draft=deepcopy(m.store.state);draft.effigy=value
                with self.assertRaises(PurchaseError):m.store._commit(draft)
                self.unchanged(m,prior_state,saved)
            self.assertEqual(base.effigy,{})
        finally:s.close()
        print('PHASE204_SCHEMA279_TO280_LEGACY_COUNTERS_PRESERVED_INVALID9_REJECTED')

    def test_all82_achievement_conditions_exact_quality_or_completion_and_reward_replay(self):
        f,s,m=self.fixture();base=deepcopy(m.store.state);base.items=[];base.equipped=[]
        try:
            draft=deepcopy(base)
            for key,e in self.entries.items():
                if not e['warehouse_id']:
                    original.unlock(draft,self.rules[key]['effigy'])
            self.check_conditions(draft,s.role)
            self.assertEqual(len(draft.effigy['owned']),23)
            self.assertEqual(len(draft.effigy['unlocked']),46)
            self.assertEqual(draft.achievements['counters']['7847'],23)
            m.store._commit(draft);m._restore()
            ids=[aid for aid,row in achievements()['definitions'].items()
                 if any(str(rid)in original.resources()['requirements']for rid,target in row['terms'])]
            conditions=Conditions(m.store.state,s.role)
            ready={int(aid)for aid in ids if conditions.eligible(achievements()['definitions'][aid],int(f.wall[0]))}
            self.assertTrue({997,1004}<=ready)
            added=set();before_points=totals(base)
            for aid in sorted(ready):
                f.tick+=1;raw=partner_request(0x1d6d,f.actor,struct.pack('>I',aid))
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes();real_replace=__import__('os').replace
                def fail_role(src,dst):
                    if Path(dst)==m.store.path:raise OSError('phase204 achievement save')
                    return real_replace(src,dst)
                with patch('native_purchase_store.os.replace',side_effect=fail_role):rejected=s.handle_request(0x1d6d,raw)
                ack=next(p for p in rejected if int.from_bytes(p[4:8],'big')==0x1d6e)
                self.assertLess(struct.unpack_from('>i',ack,16)[0],0);self.unchanged(m,before,saved)
                packets=s.handle_request(0x1d6d,raw)
                ack=next(p for p in packets if int.from_bytes(p[4:8],'big')==0x1d6e)
                self.assertEqual(struct.unpack_from('>Ii',ack,12),(aid,0))
                self.assertIn(aid,completed(m.store.state));added.add(aid)
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                s.handle_request(0x1d6d,raw);self.unchanged(m,before,saved)
            expected_points=tuple(before_points[n]+sum(achievements()['definitions'][str(aid)][field]for aid in added)
                                  for n,field in enumerate(('dwAchvPoint','iAchvScore')))
            self.assertEqual(totals(m.store.state),expected_points)
            business=deepcopy((m.store.state.effigy,m.store.state.achievements,m.store.state.wallets))
            s,m=self.cold(f,s)
            self.assertEqual((m.store.state.effigy,m.store.state.achievements,m.store.state.wallets),business)
            for aid in ready:
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                s.handle_request(0x1d6d,partner_request(0x1d6d,f.actor,struct.pack('>I',aid)))
                self.unchanged(m,before,saved)
            # 355的物件解锁条件独立于356当前收藏；保留原OR而非要求两边同时满足。
            only_counter=deepcopy(base);ensure(only_counter)['counters']['7847']=1
            self.assertTrue(Conditions(only_counter,s.role).eligible(achievements()['definitions']['997'],int(f.wall[0])))
            only_high=deepcopy(base);original.unlock(only_high,self.rules['10530060']['effigy'])
            self.assertNotIn('7847',only_high.achievements['counters'])
            self.assertTrue(Conditions(only_high,s.role).eligible(achievements()['definitions']['997'],int(f.wall[0])))
            self.assertTrue(Conditions(only_high,s.role).eligible(achievements()['definitions']['1004'],int(f.wall[0])))
        finally:s.close()
        print('PHASE204_REQUIREMENTS82_FIRST_FACT46_ACHIEVEMENT_CLAIMS',len(ready),'FAIL_RETRY_HOT_COLD_OR')

    def test_full_native_7d70_24_slots_and_cold_initial_exact_wire(self):
        f,s,m=self.fixture()
        try:
            draft=deepcopy(m.store.state)
            draft.effigy=dict(owned={str(i):i%4 for i in range(1,25)},unlocked=sorted([[i%4,i]for i in range(1,25)]))
            m.store._commit(draft);m._restore();wire=original.snapshot(m.store.state)
            self.assertEqual(wire,expected_sync(draft.effigy['owned']))
            self.assertEqual(len(wire)-12,12+24*8)
            with patch.object(original,'snapshot',wraps=original.snapshot)as observed:s,m=self.cold(f,s)
            self.assertTrue(observed.called)
            self.assertEqual(original.snapshot(m.store.state),wire)
            self.assertEqual(original.snapshot(deepcopy(type(m.store.state)([],{}, {},{},{}))),expected_sync({}))
        finally:s.close()
        print('PHASE204_7D70_EMPTY_AND_MAX24_COLD_INITIAL_NATIVE_LAYOUT')
