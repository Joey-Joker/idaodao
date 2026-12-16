"""原称号小时期限、获得时间协议、源GET/DATE与在线生命周期整批验证。"""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import json,struct,sys,unittest
from unittest.mock import Mock,patch

import title_item_catalog as original
import wardrobe_title as titles
from achievement_state import ensure
from gift_catalog import load_catalog
from native_item_lifetime import initial_fields,activate,rules as lifetimes
from native_items import NormalItem,build_used
from skill_protocol import response
from static import test_phase188_batch as prior
from static import test_phase114_batch as common
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
from static.test_career_session_integration import partner_request

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase194_title_lifetime_batch_20261205'
BOUND=ROOT/'static/dungeons/reference_mechanics/azhu_integration_20261125'
sys.path.insert(0,str(BOUND))
from static.dungeons.reference_mechanics.azhu_integration_20261125 import test_fashion_expiry_boundary as boundary
ACTOR=prior.ACTOR
read=lambda p:json.loads(p.read_bytes())
canonical=lambda v:json.dumps(v,ensure_ascii=False,sort_keys=True)


def decode_initial(packet):
    assert int.from_bytes(packet[4:8],'big')==0xc1f
    slots=list(struct.unpack_from('>8H',packet,12));length=struct.unpack_from('>I',packet,28)[0]
    assert length==1 and packet[32]==0
    bits=packet[33:173];owned={tid for tid in range(1120)if bits[tid//8]&(1<<(tid%8))}
    stamps=list(struct.unpack_from('>1120I',packet,173));assert struct.unpack_from('>I',packet,4653)[0]==0 and len(packet)==4657
    return slots,owned,stamps


class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    mall=prior.BatchRules.mall
    unchanged=prior.BatchRules.unchanged

    @classmethod
    def setUpClass(cls):
        from native_mall_catalog import MallCatalog
        cls.baseline=read(OUT/'baseline.json');cls.rules=load_catalog();cls.mall_catalog=MallCatalog()
        cls.entries={str(k):original.resources()['items'][str(k)]for k in cls.baseline['title_source_ids']}

    def seed(self,m,base,tid,flags=0,count=1):
        expiry,duration=initial_fields(tid,self.wall[0]);draft=deepcopy(base)
        item=NormalItem(tid,5,count,7,flags=flags,expire_time=expiry,expire_duration=duration)
        draft.items=[item];m.store._commit(draft);m._restore();return item

    def test_all13_complete_sources_title_hours_and_all6794_prior_rules_unchanged(self):
        b=self.baseline;expected=read(OUT/'expected_rules.json');data=original.resources()
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(6810,965));self.assertEqual(len(data['items']),394)
        self.assertEqual(set(self.rules['items'])-b['before_rule_hashes'].keys(),set(map(str,b['source_ids'])))
        self.assertEqual(self.rules['unsupported'],read(OUT/'catalog_before.json')['unsupported'])
        for k,h in b['before_rule_hashes'].items():self.assertEqual(sha256(canonical(json.loads(json.dumps(self.rules['items'][k]))).encode()).hexdigest(),h,k)
        self.assertEqual({k:data['items'][k]for k in b['previous_title_entries']},b['previous_title_entries'])
        self.assertEqual({k:data['titles'][k]for k in b['previous_title_definitions']},b['previous_title_definitions'])
        self.assertEqual(lifetimes(),b['prior_lifetimes']|data['lifetimes'])
        records=read(OUT/'original_records.json');raw=(ROOT/'static/mall/general_item_resources_20261112/ItemTable_Retail_plain.bin').read_bytes()
        for k,e in self.entries.items():
            v=records[k];self.assertEqual(len(v['row']),233);self.assertEqual(sha256(raw[v['offset']:v['offset']+v['size']]).hexdigest(),v['sha256'])
            self.assertEqual(self.rules['items'][k],expected[k]);self.assertEqual(e['item']['other_effect'].rstrip(';'),f"LuaActorGetTitle({e['title_id']})")
            self.assertFalse(any(e['title'][f]for f in('nExpireDateArray','nSpell_id','nWear_buff_id','nBehaviorId','bVariable','bResetTimingOnReobtain','enNoticeChannel','szNoticeStr','strLoginImg')))
            if e['title']['nExpireTime']:self.assertEqual(data['title_lifetimes'][str(e['title_id'])],e['title']['nExpireTime']*3600)
        self.assertEqual((len(data['title_lifetimes']),len(data['lifetimes']),len(self.entries)),(11,10,13));print('PHASE194_SOURCES',13,'TIMED_TITLES',11)

    def test_resource_item_policy_and_lifetime_metadata_drift_guards(self):
        source=read(original.SOURCE);saved=Path.read_bytes;original.resources.cache_clear()
        with patch.object(Path,'read_bytes',lambda p:b'{}'if p==original.SOURCE else saved(p)):
            with self.assertRaisesRegex(ValueError,'resources changed'):original.resources()
        original.resources.cache_clear()
        for field in('item','policy'):
            changed=deepcopy(source);entry=changed['items']['88094'];key='other_effect'if field=='item'else'binding'
            entry[field][key]='changed'if field=='item'else entry[field][key]+1
            with patch.object(original,'resources',return_value=changed):
                with self.assertRaisesRegex(ValueError,'item or policy changed'):original.apply_rules(dict(items={},unsupported={}))
        self.assertEqual(original.resources(),source)

    def test_all13_flags_default_single_atomic_retry_exact_get_time_hot_cold(self):
        m,g,role=self.mall();base=deepcopy(m.store.state);cases=0
        for k,e in self.entries.items():
            for flags in(0,1):
                for batch in(0,1):
                    self.mono[0]+=1;item=self.seed(m,base,int(k),flags,count=min(2,self.mall_catalog.policies[int(k)].stack_limit))
                    raw=request(tick=194000+cases,actor=ACTOR,batch=batch,indices=(),amounts=());rule=self.rules['items'][k]
                    expected=common.expected_gift(m,g,rule,item,raw,1,[],[]);ensure(expected)['titles'][str(e['title_id'])]=int(self.wall[0])
                    before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    with patch('native_purchase_store.os.replace',side_effect=OSError('phase194 acquire'))as failed:
                        packets=g.handle_request(0x3e80,raw);self.assertLess(result(packets),0,k)
                    self.assertTrue(failed.called);self.unchanged(m,before,saved);self.assertFalse(any(int.from_bytes(p[4:8],'big')in(0xc1d,0xc1f)for p in packets))
                    packets=g.handle_request(0x3e80,raw);self.assertEqual(result(packets),0,(k,self.events[-3:]));self.assertEqual(m.store.state,expected)
                    stamp=int(self.wall[0])if e['title']['nExpireTime']else 0
                    self.assertIn(response(0xc1d,struct.pack('>HI',e['title_id'],stamp)),packets)
                    slots,owned,stamps=decode_initial(next(p for p in packets if int.from_bytes(p[4:8],'big')==0xc1f))
                    self.assertEqual(slots,[0]*8);self.assertIn(e['title_id'],owned);self.assertEqual(stamps[e['title_id']],stamp)
                    self.assertIn(build_used(int(k),1,int(bool(flags)or rule['binding']in(1,2))),packets)
                    saved=m.store.path.read_bytes();replayed=g.handle_request(0x3e80,raw);self.assertEqual(result(replayed),0);self.unchanged(m,expected,saved)
                    self.assertFalse(any(int.from_bytes(p[4:8],'big')==0xc1d for p in replayed))
                    cold,h,_=self.mall();self.assertEqual(cold.store.state,expected);self.assertEqual(result(h.handle_request(0x3e80,raw)),0);self.unchanged(cold,expected,saved)
                    m,g=cold,h;cases+=1
        self.assertEqual(cases,52);print('PHASE194_ATOMIC_HOT_COLD',cases)

    def test_all11_exact_title_expiry_active_duplicate_expired_reacquire_atomic_and_no_auto_rewear(self):
        m,g,role=self.mall();base=deepcopy(m.store.state);start=self.wall[0];cases=0;reacquired=0
        for k,e in self.entries.items():
            seconds=e['title']['nExpireTime']*3600
            if not seconds:continue
            tid=e['title_id'];origin=int(start);deadline=origin+seconds
            for edge in(-1,0,1):
                self.wall[0]=deadline+edge;self.mono[0]+=1;draft=deepcopy(base);ensure(draft)['titles'][str(tid)]=origin;draft.achievements['selected_titles'][3]=tid
                item=self.seed(m,draft,int(k));before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                self.assertEqual(tid in titles.owned(before,now=self.wall[0]),edge<0);self.assertEqual(titles.selected(before,now=self.wall[0])[3],tid if edge<0 else 0)
                slots,owned,stamps=decode_initial(titles.initial(before,now=self.wall[0])[0]);self.assertEqual(tid in owned,edge<0);self.assertEqual(stamps[tid],origin if edge<0 else 0)
                raw=request(tick=195000+cases,actor=ACTOR,indices=(),amounts=())
                if edge<0:
                    self.assertLess(result(g.handle_request(0x3e80,raw)),0);self.unchanged(m,before,saved)
                else:
                    with patch('native_purchase_store.os.replace',side_effect=OSError('phase194 reacquire'))as failed:self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                    self.assertTrue(failed.called);self.unchanged(m,before,saved);self.assertEqual(result(g.handle_request(0x3e80,raw)),0,(k,self.events[-3:]))
                    self.assertEqual(m.store.state.achievements['titles'][str(tid)],int(self.wall[0]));self.assertEqual(m.store.state.achievements['selected_titles'][3],0)
                    self.assertEqual(titles.selected(m.store.state,now=self.wall[0]),[0]*8);self.assertEqual(titles.expired(m.store.state,self.wall[0]+seconds),{(tid,int(self.wall[0]))});reacquired+=1
                cases+=1
        self.wall[0]=start;self.assertEqual((cases,reacquired),(33,22));print('PHASE194_TITLE_BOUNDARIES',cases,'REACQUISITIONS',reacquired)

    def test_all13_native_select_every_slot_duplicate_rejection_save_failure_and_clear(self):
        m,g,role=self.mall();base=deepcopy(m.store.state);cases=0
        for k,e in self.entries.items():
            draft=deepcopy(base);ensure(draft)['titles'][str(e['title_id'])]=int(self.wall[0]);m.store._commit(draft);m._restore()
            for slot in range(8):
                selected=[0]*8;selected[slot]=e['title_id'];raw=partner_request(0xc1e,ACTOR,struct.pack('>8H',*selected))
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch('native_purchase_store.os.replace',side_effect=OSError('phase194 select'))as failed:self.assertEqual(titles.handle_select(m,raw,lambda *a,**kw:None),[])
                self.assertTrue(failed.called);self.unchanged(m,before,saved)
                self.assertEqual(titles.handle_select(m,raw,lambda *a,**kw:None),[response(0xc21,bytes(1)+struct.pack('>8H',*selected))])
                self.assertEqual(titles.selected(m.store.state,now=self.wall[0]),selected);saved=m.store.path.read_bytes();titles.handle_select(m,raw,lambda *a,**kw:None);self.assertEqual(m.store.path.read_bytes(),saved);cases+=1
            before,saved=deepcopy(m.store.state),m.store.path.read_bytes();bad=[e['title_id']]*2+[0]*6
            self.assertEqual(titles.handle_select(m,partner_request(0xc1e,ACTOR,struct.pack('>8H',*bad)),lambda *a,**kw:None),[]);self.unchanged(m,before,saved)
            clear=partner_request(0xc1e,ACTOR,bytes(16));self.assertTrue(titles.handle_select(m,clear,lambda *a,**kw:None));self.assertEqual(titles.selected(m.store.state,now=self.wall[0]),[0]*8)
        self.assertEqual(cases,104);print('PHASE194_NATIVE_SELECTION_SLOTS',cases)

    def test_all_source_get_date_missing_birth_explicit_deadline_gates_and_exact_cooldowns(self):
        m,g,role=self.mall();base=deepcopy(m.store.state);start=self.wall[0];boundaries=0;gates=0;cooldowns=0
        for k,e in self.entries.items():
            rule=self.rules['items'][k];tid=int(k);p=e['policy'];self.wall[0]=start
            if p['expire_type']==2:
                self.assertEqual(initial_fields(tid,start),(int(start)+p['expire_duration'],0));blank=NormalItem(tid,5,1,7)
                with self.assertRaisesRegex(ValueError,'legacy_get_birth_time_missing'):activate(blank,start)
                draft=deepcopy(base);draft.items=[blank];m.store._commit(draft);m._restore();before,saved=deepcopy(m.store.state),m.store.path.read_bytes();self.mono[0]+=1
                self.assertLess(result(g.handle_request(0x3e80,request(tick=196000+boundaries,actor=ACTOR,indices=(),amounts=()))),0);self.unchanged(m,before,saved);boundaries+=1
            elif p['expire_type']==1:self.assertEqual(initial_fields(tid,start),(0,0));self.assertEqual(activate(NormalItem(tid,5,1,7),start),NormalItem(tid,5,1,7))
            for edge in(-1,0,1):
                self.mono[0]+=1;self.wall[0]=start+3+edge;draft=deepcopy(base);draft.items=[NormalItem(tid,5,1,7,expire_time=int(start)+3)]
                m.store._commit(draft);m._restore();before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                packets=g.handle_request(0x3e80,request(tick=196100+boundaries,actor=ACTOR,indices=(),amounts=()))
                if edge<0:self.assertEqual(result(packets),0,(k,self.events[-3:]))
                else:self.assertLess(result(packets),0);self.unchanged(m,before,saved)
                boundaries+=1
            self.wall[0]=start;self.mono[0]+=1;self.seed(m,base,tid);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            for kw in(dict(batch=2),dict(action=7),dict(reward=1),dict(indices=(0,),amounts=(1,))):
                packets=g.handle_request(0x3e80,request(tick=197000+gates,actor=ACTOR,**(dict(indices=(),amounts=())|kw)))
                if packets is not None:self.assertLess(result(packets),0)
                self.unchanged(m,before,saved);gates+=1
            if rule['min_level']>1:
                role['level']=rule['min_level']-1;self.assertLess(result(g.handle_request(0x3e80,request(tick=197100+gates,actor=ACTOR,indices=(),amounts=()))),0);self.unchanged(m,before,saved);role['level']=200;gates+=1
            self.mono[0]+=1;item=self.seed(m,base,tid);self.assertEqual(result(g.handle_request(0x3e80,request(tick=198000+cooldowns,actor=ACTOR,indices=(),amounts=()))),0)
            if rule['cooldown_ms']:
                draft=deepcopy(m.store.state);draft.achievements['titles'].pop(str(e['title_id']));draft.items=[replace(item,guid=51)]
                m.store._commit(draft);m._restore();before,saved=deepcopy(m.store.state),m.store.path.read_bytes();raw=request(tick=198100+cooldowns,actor=ACTOR,indices=(),amounts=())
                self.mono[0]+=rule['cooldown_ms']/1000-.0001;self.assertLess(result(g.handle_request(0x3e80,raw)),0);self.unchanged(m,before,saved);self.mono[0]+=.000101
                self.assertEqual(result(g.handle_request(0x3e80,raw)),0);cooldowns+=1
        self.wall[0]=start;self.assertEqual((boundaries,cooldowns),(44,13));print('PHASE194_SOURCE_BOUNDARIES',boundaries,'GATES',gates,'COOLDOWNS',cooldowns)

    def test_all381_previous_permanent_consumers_and_zero_time_protocol_remain_intact(self):
        m,g,role=self.mall();base=deepcopy(m.store.state);cases=0
        for k,e in self.baseline['previous_title_entries'].items():
            self.mono[0]+=1;self.seed(m,base,int(k));raw=request(tick=199000+cases,actor=ACTOR,indices=(),amounts=())
            packets=g.handle_request(0x3e80,raw);self.assertEqual(result(packets),0,(k,self.events[-3:]))
            self.assertIn(response(0xc1d,struct.pack('>HI',e['title_id'],0)),packets)
            _,owned,stamps=decode_initial(next(p for p in packets if int.from_bytes(p[4:8],'big')==0xc1f));self.assertIn(e['title_id'],owned);self.assertFalse(any(stamps))
            before,saved=deepcopy(m.store.state),m.store.path.read_bytes();self.assertEqual(result(g.handle_request(0x3e80,raw)),0);self.unchanged(m,before,saved)
            self.assertIn(e['title_id'],titles.owned(before,now=self.wall[0]+1000*86400));cases+=1
        self.assertEqual(cases,381);print('PHASE194_PRIOR_PERMANENT_CONSUMERS',cases)


    def test_all11_expired_history_slots_allow_unrelated_save_and_cold_but_unearned_slots_reject(self):
        from native_purchase_store import PurchaseError
        m,g,role=self.mall();base=deepcopy(m.store.state);cases=0
        for key,seconds in original.resources()['title_lifetimes'].items():
            tid=int(key);draft=deepcopy(base);progress=ensure(draft);progress['titles'][key]=int(self.wall[0])-seconds
            progress['selected_titles'][0]=tid;m.store._commit(draft);m._restore()
            self.assertNotIn(tid,titles.owned(m.store.state,now=self.wall[0]));self.assertEqual(titles.selected(m.store.state,now=self.wall[0]),[0]*8)
            draft=deepcopy(m.store.state);draft.wallets['bound_silver']=1;m.store._commit(draft);m._restore();expected=deepcopy(m.store.state)
            cold,h,_=self.mall();self.assertEqual(cold.store.state,expected);self.assertEqual(cold.store.state.achievements['selected_titles'][0],tid)
            self.assertEqual(decode_initial(titles.initial(cold.store.state,now=self.wall[0])[0])[1],set())
            before,saved=deepcopy(cold.store.state),cold.store.path.read_bytes();unearned=deepcopy(before);unearned.achievements['selected_titles'][1]=1
            with self.assertRaisesRegex(PurchaseError,'尚未获得'):cold.store._commit(unearned)
            self.unchanged(cold,before,saved);m,g=cold,h;cases+=1
        self.assertEqual(cases,11);print('PHASE194_EXPIRED_HISTORY_SAVE_COLD_UNEARNED_REJECT',cases)


class BatchSessions(unittest.TestCase):
    fixture=prior.BatchSessions.fixture
    cold=prior.BatchSessions.cold

    @classmethod
    def setUpClass(cls):
        cls.baseline=read(OUT/'baseline.json');cls.entries={str(k):original.resources()['items'][str(k)]for k in cls.baseline['title_source_ids']}

    def test_all13_real_uses_wear_failure_retry_cold_online_expiry_replay_and_reacquire(self):
        f,s,m=self.fixture();base=deepcopy(m.store.state);base.items=[];base.equipped=[];start=f.wall[0];cases=0;expired=0;colds=0
        try:
            for k,e in self.entries.items():
                for flags in(0,1):
                    start=f.wall[0];f.mono[0]+=1;f.tick+=1;draft=deepcopy(base);expiry,duration=initial_fields(int(k),f.wall[0])
                    draft.items=[NormalItem(int(k),5,1,7,flags=flags,expire_time=expiry,expire_duration=duration)];m.store._commit(draft);m._restore()
                    raw=request(tick=f.tick,actor=f.actor,indices=(),amounts=());nonce=s.gifts.nonce;before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    with patch('native_purchase_store.os.replace',side_effect=OSError('phase194 real source'))as failed:self.assertLess(result(s.handle_request(0x3e80,raw)),0)
                    self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                    packets=s.handle_request(0x3e80,raw);self.assertEqual(result(packets),0,(k,f.case.events[-3:]));tid=e['title_id'];seconds=e['title']['nExpireTime']*3600
                    self.assertIn(response(0xc1d,struct.pack('>HI',tid,int(start)if seconds else 0)),packets)
                    slots=[0]*8;slots[cases%8]=tid;select=partner_request(0xc1e,f.actor,struct.pack('>8H',*slots));before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    with patch('native_purchase_store.os.replace',side_effect=OSError('phase194 real select'))as failed:self.assertEqual(s.handle_request(0xc1e,select),[])
                    self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));self.assertTrue(s.handle_request(0xc1e,select));self.assertEqual(titles.selected(m.store.state,now=f.wall[0]),slots)
                    expected=deepcopy(m.store.state);s,m=self.cold(f,s);colds+=1;self.assertEqual(m.store.state.achievements['titles'],expected.achievements['titles']);self.assertEqual(titles.selected(m.store.state,now=f.wall[0]),slots)
                    current=s.gifts.nonce;s.gifts.nonce=nonce;saved=m.store.path.read_bytes();self.assertEqual(result(s.handle_request(0x3e80,raw)),0);s.gifts.nonce=current;self.assertEqual(m.store.path.read_bytes(),saved)
                    if seconds:
                        f.wall[0]=start+seconds-1;self.assertIn(tid,titles.owned(m.store.state,now=f.wall[0]));self.assertFalse(any(int.from_bytes(p[4:8],'big')==0xc20 for p in s.fashion.expire()))
                        before,saved=deepcopy(m.store.state),m.store.path.read_bytes();f.wall[0]+=1;packets=s.fashion.expire()
                        self.assertIn(response(0xc20,struct.pack('>H',tid)),packets);self.assertIn(response(0xc21,bytes(17)),packets)
                        self.assertEqual(decode_initial(next(p for p in packets if int.from_bytes(p[4:8],'big')==0xc1f))[1],set())
                        self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));self.assertEqual(s.fashion.expire(),[]);self.assertNotIn(tid,titles.owned(m.store.state,now=f.wall[0]));self.assertEqual(titles.selected(m.store.state,now=f.wall[0]),[0]*8)
                        self.assertEqual(s.handle_request(0xc1e,select),[]);current=s.gifts.nonce;s.gifts.nonce=nonce
                        replay=s.handle_request(0x3e80,raw);s.gifts.nonce=current;self.assertEqual(result(replay),0);self.assertFalse(any(int.from_bytes(p[4:8],'big')==0xc1d for p in replay));self.assertNotIn(tid,decode_initial(next(p for p in replay if int.from_bytes(p[4:8],'big')==0xc1f))[1])
                        s,m=self.cold(f,s);colds+=1;self.assertNotIn(tid,decode_initial(s.fashion.initial_titles()[0])[1]);self.assertEqual(titles.selected(m.store.state,now=f.wall[0]),[0]*8)
                        draft=deepcopy(m.store.state);expiry,duration=initial_fields(int(k),f.wall[0]);draft.items=[NormalItem(int(k),51,1,7,flags=flags,expire_time=expiry,expire_duration=duration)];m.store._commit(draft);m._restore();f.tick+=1;f.mono[0]+=1;renew=request(tick=f.tick,actor=f.actor,indices=(),amounts=())
                        before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                        with patch('native_purchase_store.os.replace',side_effect=OSError('phase194 real reacquire'))as failed:self.assertLess(result(s.handle_request(0x3e80,renew)),0)
                        self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));self.assertEqual(result(s.handle_request(0x3e80,renew)),0,(k,f.case.events[-3:]));self.assertEqual(m.store.state.achievements['titles'][str(tid)],int(f.wall[0]));self.assertEqual(titles.selected(m.store.state,now=f.wall[0]),[0]*8);expired+=1
                    cases+=1
            self.assertEqual((cases,expired,colds),(26,22,48));print('PHASE194_REAL_USES',cases,'ONLINE_EXPIRY_REACQUIRE',expired,'COLD',colds)
        finally:s.close()


class BatchCurrency(unittest.TestCase):
    setUp=common.BatchRules.setUp
    mall=prior.BatchRules.mall
    unchanged=prior.BatchRules.unchanged
    seed=BatchRules.seed
    fixture=prior.BatchSessions.fixture
    cold=prior.BatchSessions.cold

    @classmethod
    def setUpClass(cls):
        from native_mall_catalog import MallCatalog
        cls.baseline=read(OUT/'baseline.json');cls.rules=load_catalog();cls.mall_catalog=MallCatalog()
        cls.entries={str(k):cls.rules['items'][str(k)]for k in cls.baseline['currency_source_ids']}

    def test_three_complete_sources_prior_resources_all20000_weighted_tickets_and_empty_result(self):
        from collections import Counter
        from gift_weighted_rules import draw_weighted
        import currency_consumer_catalog as currency
        import gift_inventory_rules as inventory
        b=self.baseline;data=inventory.resources();old=b['previous_inventory'];expected=read(OUT/'expected_rules.json')
        self.assertEqual({k:currency.resources()['items'][k]for k in b['previous_currency_entries']},b['previous_currency_entries'])
        for section,value in old.items():
            self.assertEqual({k:data[section][k]for k in value}if isinstance(value,dict)else data[section],value,section)
        cases=0
        for k,r in self.entries.items():
            self.assertEqual(r,expected[k]);self.assertEqual(r['batch_max'],1)
            if k=='9554054':continue
            self.assertTrue(all(w['batch_scaled']is False for w in r['wallet_grants']));before=deepcopy(r);hist=Counter()
            for ticket in range(10000):
                index=ticket if ticket<3 else 3;choice=r['weighted_draws'][0]['choices'][index];random=Mock(return_value=ticket)
                planned,draws=draw_weighted(r,1,{},random);random.assert_called_once_with(10000)
                self.assertEqual(planned,[(g,1)for g in choice['grants']]);self.assertEqual(draws,[dict(control_id=1069,drop_id=10624+index,reward_id=choice['reward_id'])]);hist[index]+=1;cases+=1
            self.assertEqual(dict(hist),{0:1,1:1,2:1,3:9997});self.assertEqual(r,before)
        self.assertEqual(cases,20000);print('PHASE194_CURRENCY_TICKETS',cases)

    def test_all_three_outcomes_flags_default_single_full_rollback_hot_and_cold(self):
        m,g,role=self.mall();base=deepcopy(m.store.state);cases=0
        for k,r in self.entries.items():
            for ticket in((None,)if k=='9554054'else(0,1,2,3,9999)):
                for flags in(0,1):
                    for batch in(0,1):
                        self.mono[0]+=1;item=self.seed(m,base,int(k),flags,count=min(2,self.mall_catalog.policies[int(k)].stack_limit))
                        raw=request(tick=210000+cases,actor=ACTOR,batch=batch,indices=(),amounts=())
                        grants=[]if ticket is None else r['weighted_draws'][0]['choices'][min(ticket,3)]['grants']
                        wallets=[dict(currency=w['currency'],count=w['count'])for w in r['wallet_grants']]
                        expected=common.expected_gift(m,g,r,item,raw,1,grants,wallets);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                        g.randbelow=Mock(return_value=ticket)if ticket is not None else Mock(side_effect=AssertionError('fixed source drew'))
                        with patch('native_purchase_store.os.replace',side_effect=OSError('phase194 currency'))as failed:self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                        self.assertTrue(failed.called);self.unchanged(m,before,saved);packets=g.handle_request(0x3e80,raw)
                        self.assertEqual(result(packets),0,(k,ticket,self.events[-3:]));self.assertEqual(m.store.state,expected);self.assertIn(m.money(),packets);self.assertIn(build_used(int(k),1,1),packets)
                        if ticket is None:g.randbelow.assert_not_called()
                        else:self.assertEqual(g.randbelow.call_count,2)
                        saved=m.store.path.read_bytes();g.randbelow=Mock(side_effect=AssertionError('hot replay drew'));self.assertEqual(result(g.handle_request(0x3e80,raw)),0);self.unchanged(m,expected,saved)
                        expected.items.sort(key=lambda i:i.position);cold,h,_=self.mall();h.randbelow=Mock(side_effect=AssertionError('cold replay drew'));self.assertEqual(cold.store.state,expected);self.assertEqual(result(h.handle_request(0x3e80,raw)),0);self.unchanged(cold,expected,saved);m,g=cold,h;cases+=1
        self.assertEqual(cases,44);print('PHASE194_CURRENCY_ATOMIC_HOT_COLD',cases)

    def test_all_wallet_capacities_request_gates_and_three_exact_cooldowns(self):
        from native_purchase_store import MAX_MONEY
        m,g,role=self.mall();base=deepcopy(m.store.state);capacities=0;gates=0;cooldowns=0
        for k,r in self.entries.items():
            checks={v['currency']:v for v in r['wallet_capacity_checks']}
            for w in r['wallet_grants']:
                limit=checks[w['currency']]['maximum']if w['currency']in checks else MAX_MONEY
                for over in(1,0):
                    self.mono[0]+=1;draft=deepcopy(base);draft.wallets[w['currency']]=limit-w['count']+over;self.seed(m,draft,int(k));g.randbelow=Mock(return_value=9999);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    packets=g.handle_request(0x3e80,request(tick=220000+capacities,actor=ACTOR,indices=(),amounts=()))
                    if over:self.assertLess(result(packets),0,(k,w));self.unchanged(m,before,saved)
                    else:self.assertEqual(result(packets),0,(k,w,self.events[-3:]));self.assertEqual(m.store.state.wallets[w['currency']],limit)
                    capacities+=1
            self.mono[0]+=1;self.seed(m,base,int(k),count=min(2,self.mall_catalog.policies[int(k)].stack_limit));g.randbelow=Mock(side_effect=AssertionError('invalid request drew'));before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            for kw in(dict(batch=2),dict(action=7),dict(reward=1),dict(indices=(0,),amounts=(1,))):
                packets=g.handle_request(0x3e80,request(tick=221000+gates,actor=ACTOR,**(dict(indices=(),amounts=())|kw)))
                if packets is not None:self.assertLess(result(packets),0)
                self.unchanged(m,before,saved);gates+=1
            self.mono[0]+=1;item=self.seed(m,base,int(k));g.randbelow=Mock(return_value=9999);self.assertEqual(result(g.handle_request(0x3e80,request(tick=222000+cooldowns,actor=ACTOR,indices=(),amounts=()))),0)
            draft=deepcopy(m.store.state);draft.items=[replace(item,guid=51)];m.store._commit(draft);m._restore();before,saved=deepcopy(m.store.state),m.store.path.read_bytes();raw=request(tick=222100+cooldowns,actor=ACTOR,indices=(),amounts=())
            self.mono[0]+=.1999;self.assertLess(result(g.handle_request(0x3e80,raw)),0);self.unchanged(m,before,saved);self.mono[0]+=.000101;self.assertEqual(result(g.handle_request(0x3e80,raw)),0);cooldowns+=1
        self.assertEqual((capacities,gates,cooldowns),(12,12,3));print('PHASE194_CURRENCY_CAPACITY_GATES_COOLDOWNS',capacities,gates,cooldowns)

    def test_real_sources_both_flags_all_outcomes_cold_and_entire_child_wrapper_chains(self):
        f,s,m=self.fixture();base=deepcopy(m.store.state);base.items=[];base.equipped=[];cases=0;children=0;colds=0
        try:
            for k,r in self.entries.items():
                for ticket in((None,)if k=='9554054'else(0,1,2,3,9999)):
                    for flags in(0,1):
                        f.mono[0]+=1;f.tick+=1;draft=deepcopy(base);draft.items=[NormalItem(int(k),5,1,7,flags=flags)];m.store._commit(draft);m._restore();s.gifts.randbelow=Mock(return_value=ticket)if ticket is not None else Mock(side_effect=AssertionError('fixed real source drew'))
                        raw=request(tick=f.tick,actor=f.actor,indices=(),amounts=());nonce=s.gifts.nonce;before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                        with patch('native_purchase_store.os.replace',side_effect=OSError('phase194 real currency'))as failed:self.assertLess(result(s.handle_request(0x3e80,raw)),0)
                        self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));packets=s.handle_request(0x3e80,raw);self.assertEqual(result(packets),0,(k,ticket,f.case.events[-3:]));self.assertIn(m.money(),packets)
                        for w in r['wallet_grants']:self.assertEqual(m.store.state.wallets[w['currency']],base.wallets.get(w['currency'],0)+w['count'])
                        goods=[]if ticket is None else r['weighted_draws'][0]['choices'][min(ticket,3)]['grants']
                        self.assertEqual(sorted((i.template_id,i.count,i.flags)for i in m.store.state.items),sorted((v['template_id'],v['count'],1)for v in goods))
                        expected=deepcopy(m.store.state);s,m=self.cold(f,s);colds+=1;self.assertEqual(m.store.state.items,expected.items);self.assertEqual(m.store.state.wallets,expected.wallets);old=s.gifts.nonce;s.gifts.nonce=nonce;saved=m.store.path.read_bytes();self.assertEqual(result(s.handle_request(0x3e80,raw)),0);s.gifts.nonce=old;self.assertEqual(m.store.path.read_bytes(),saved)
                        paths=([1410009]if ticket==0 else[2220169,1410008]if ticket==1 else[450013001]if ticket==2 else[])
                        branch=deepcopy(m.store.state)
                        for option in(range(6)if ticket==2 else range(1)):
                            if option:m.store._commit(deepcopy(branch));m._restore()
                            for child in paths:
                                item=next(i for i in m.store.state.items if i.template_id==child);f.mono[0]+=1;f.tick+=1;amount=10 if child==450013001 else 1
                                childraw=request(tick=f.tick,actor=f.actor,slot=item.position,batch=amount,indices=(option,)if child==450013001 else(),amounts=(amount,)if child==450013001 else())
                                before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                                with patch('native_purchase_store.os.replace',side_effect=OSError('phase194 real child'))as failed:self.assertLess(result(s.handle_request(0x3e80,childraw)),0)
                                self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));self.assertEqual(result(s.handle_request(0x3e80,childraw)),0,(child,option,f.case.events[-3:]))
                                target=180908 if child==1410009 else 1410008 if child==2220169 else 180932 if child==1410008 else 450012001+option
                                self.assertEqual([(i.template_id,i.count,i.flags)for i in m.store.state.items],[(target,amount,1)]);saved=m.store.path.read_bytes();self.assertEqual(result(s.handle_request(0x3e80,childraw)),0);self.assertEqual(m.store.path.read_bytes(),saved);children+=1
                        cases+=1
            self.assertEqual((cases,children,colds),(22,36,22));print('PHASE194_CURRENCY_REAL_USES_CHILDREN_COLD',cases,children,colds)
        finally:s.close()


class BatchActions(unittest.TestCase):
    clocked=boundary.FashionExpiryBoundaryTests.clocked
    queue=boundary.FashionExpiryBoundaryTests.queue
    after_deadline=boundary.FashionExpiryBoundaryTests.after_deadline
    relayed=boundary.FashionExpiryBoundaryTests.relayed

    def case(self,*,mixed=False):
        original_case=boundary.AzhuCase;durations=original.resources()['title_lifetimes']
        def seeded(*args,**kw):
            prepare=kw['prepare_before_mechanic']
            def together(x):
                prepare(x);draft=deepcopy(x.store.state);progress=ensure(draft)
                progress['titles'].update({k:int(x.deadline)-seconds for k,seconds in durations.items()});progress['selected_titles']=list(map(int,list(durations)[:8]))
                if not mixed:draft.fashion_owned={k:0 for k in draft.fashion_owned}
                x.r._commit(draft);x.c.active[2]._restore();x.title_stamps={(int(k),progress['titles'][k])for k in durations}
            return original_case(*args,**dict(kw,prepare_before_mechanic=together))
        with patch.object(boundary,'AzhuCase',side_effect=seeded):return boundary.FashionExpiryBoundaryTests.case(self,book=False)

    def test_all11_titles_only_old_boundary_retains_active_then_expires_once_without_store_write(self):
        native_case=boundary.AzhuCase
        def initialized_case(*args,**kwargs):
            prepare=kwargs['prepare_before_mechanic']
            def initialize_input(x):
                commit=x.store._commit
                with patch.object(x.store,'_commit',side_effect=lambda draft:x.r.document_mechanics.initializing_request(commit,draft)):
                    prepare(x)
            return native_case(*args,**(kwargs|dict(prepare_before_mechanic=initialize_input)))
        with patch.object(boundary,'AzhuCase',side_effect=initialized_case):
            x=self.case()
        row=self.queue(x);self.after_deadline(x);x.c.poll_azhu_actions();self.assertFalse(row.completed[1].action.fashion_expiries)
        before,saved=deepcopy(x.store.state),x.store.path.read_bytes();profile,revision=x.c.profile,x.entry._row_profile_revision
        row=self.queue(x)
        with self.relayed(x)as records:packets=x.c.poll_azhu_actions()
        self.assertEqual(len(records),1);receipt,relay,following=records[0];self.assertEqual(receipt.prepared.titles,frozenset(x.title_stamps));self.assertFalse(receipt.committed)
        self.assertIsNone(receipt.effects.stage);self.assertIsNone(receipt.profile_install);self.assertIs(x.c.profile,profile);self.assertEqual(x.entry._row_profile_revision,revision)
        self.assertIs(receipt.after,receipt.action.before.before_store);self.assertEqual(receipt.after.achievements,before.achievements)
        self.assertEqual(x.store.state.achievements,before.achievements);self.assertEqual(x.c.fashion.title_expiry_seen,x.title_stamps)
        self.assertEqual({struct.unpack_from('>H',p,12)[0]for p in packets if int.from_bytes(p[4:8],'big')==0xc20},{tid for tid,_ in x.title_stamps})
        self.assertIn(response(0xc21,bytes(17)),packets);self.assertIs(following.read.before_store,receipt.after)
        again=self.queue(x);x.c.poll_azhu_actions();self.assertEqual(again.completed[0],[]);self.assertFalse(again.completed[1].action.fashion_expiries)
        print('PHASE194_ACTION_ALL11_TITLES_HISTORICAL_BOUNDARY_NO_WRITE',11)

    def test_all11_mixed_ordinary_expiry_commit_failure_preserves_title_notification_and_retries(self):
        native_case=boundary.AzhuCase
        def initialized_case(*args,**kwargs):
            prepare=kwargs['prepare_before_mechanic']
            def initialize_input(x):
                commit=x.store._commit
                with patch.object(x.store,'_commit',side_effect=lambda draft:x.r.document_mechanics.initializing_request(commit,draft)):
                    prepare(x)
            return native_case(*args,**(kwargs|dict(prepare_before_mechanic=initialize_input)))
        with patch.object(boundary,'AzhuCase',side_effect=initialized_case):
            x=self.case(mixed=True)
        self.after_deadline(x);fashion=x.c.fashion;seen=set(fashion.title_expiry_seen)
        before,saved=deepcopy(x.store.state),x.store.path.read_bytes()
        with patch.object(fashion,'commit',side_effect=OSError('phase194 mixed expiry'))as failed:
            with self.assertRaisesRegex(OSError,'phase194 mixed expiry'):fashion.expire()
        failed.assert_called_once();self.assertEqual(fashion.title_expiry_seen,seen);self.assertEqual((x.store.state,x.store.path.read_bytes()),(before,saved))
        packets=fashion.expire();self.assertEqual(fashion.title_expiry_seen,x.title_stamps)
        self.assertEqual({struct.unpack_from('>H',p,12)[0]for p in packets if int.from_bytes(p[4:8],'big')==0xc20},{tid for tid,_ in x.title_stamps});self.assertEqual(fashion.expire(),[])
        print('PHASE194_ORDINARY_MIXED_EXPIRY_FAILURE_RETRY',11)

    def test_all11_titles_only_background_and_received_scheduler_paths_share_original_boundary(self):
        for received in(False,True):
            native_case=boundary.AzhuCase
            def initialized_case(*args,**kwargs):
                prepare=kwargs['prepare_before_mechanic']
                def initialize_input(x):
                    commit=x.store._commit
                    with patch.object(x.store,'_commit',side_effect=lambda draft:x.r.document_mechanics.initializing_request(commit,draft)):
                        prepare(x)
                return native_case(*args,**(kwargs|dict(prepare_before_mechanic=initialize_input)))
            with patch.object(boundary,'AzhuCase',side_effect=initialized_case):
                x=self.case()
            self.after_deadline(x);x.clock.advance(.1)
            with self.clocked(x):
                if received:
                    raw=x.request(0x48f,bytes(1));frame,receipt_boundary=x.replay.receive_frames(boundary.FrameReader(),boundary.wire(raw))[0];self.assertEqual(x.replay.respond_received(frame,receipt_boundary),[])
                else:list(x.c.poll_replies())
            rows=list(x.c._azhu_actions.pending);self.assertTrue(rows);self.assertEqual(rows[0].callback,x.c._action_fashion_expiry)
            if received:self.assertIs(rows[0].boundary,rows[1].boundary);self.assertIs(rows[0].boundary,receipt_boundary)
            x.advance_samples(.2)
            with self.relayed(x)as records:x.c.poll_azhu_actions()
            self.assertEqual(len(records),1);receipt,relay,following=records[0];self.assertEqual(receipt.prepared.titles,frozenset(x.title_stamps));self.assertEqual(x.c.fashion.title_expiry_seen,x.title_stamps)
            if received:self.assertEqual(rows[0].completed[1].action.at,rows[1].completed[1].action.at)
        print('PHASE194_ACTION_SCHEDULER_PATHS',2)
