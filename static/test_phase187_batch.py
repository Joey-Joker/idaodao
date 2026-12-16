"""419种图案、70件原脚印和6种完整自选整批验证；角色仅系统Temp。"""
from collections import defaultdict
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace as NS
import json,struct,unittest
from unittest.mock import patch

from gift_catalog import load_catalog,reward_grants
from native_gifts import Gifts
from native_items import NormalItem,EquipmentItem,build_used
from native_item_lifetime import initial_fields,activate,rules as lifetime_rules
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from timed_fashion_catalog import aliases
from head_print_item_catalog import resources as head_resources
import native_head_print as prints
from static import test_phase114_batch as common
from static import test_phase142_batch as sessions
from static import test_phase54_mixed_gender_gift as mixed
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase187_appearance_batch_20261205'
read=lambda p:json.loads(p.read_bytes())
canonical=lambda v:json.dumps(v,ensure_ascii=False,sort_keys=True)
ACTOR=281475032260659


def expected_head(progress,entry,now):
    owned=list(progress.get('owned',[]));timed={k:v for k,v in progress.get('timed',{}).items()if v>now}
    shown=[v if not v or v in owned or str(v)in timed else 0 for v in progress.get('shown',[0,0,0])]
    style=int(entry['style']['nID']);seconds=entry['seconds']
    if seconds:timed[str(style)]=max(int(now),timed.get(str(style),0))+seconds
    else:owned=sorted([*owned,style])
    value=dict(owned=owned,shown=shown)
    if timed:value['timed']=timed
    return value


class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp

    @classmethod
    def setUpClass(cls):
        cls.baseline=read(OUT/'baseline.json');cls.rules=load_catalog();cls.mall_catalog=MallCatalog()
        cls.heads=head_resources()['items'];cls.old=read(OUT/'catalog_before.json')

    def mall(self,label='batch'):
        effect=NS(powers={0:(100,280),1:(100,500)},ready_at={},clock=lambda:self.mono[0])
        owner=NS(actor=ACTOR,save_path=self.root/(label+'.json'),bag=NS(items={},effect_handler=effect),transfers=NS(stack_limits={}))
        with patch('native_mall.PurchaseStore',side_effect=lambda *a,**kw:PurchaseStore(*a,**(kw|dict(wall_clock=lambda:self.wall[0],mono_clock=lambda:self.mono[0])))):
            mall=Mall(owner,'phase187',lambda *a,**kw:None,catalog=self.mall_catalog)
        role=dict(actor_id=ACTOR,career=5,level=200,model=struct.pack('>I',0).hex())
        gifts=Gifts(mall,role,'phase187',lambda e,**kw:self.events.append((e,kw)),catalog=self.rules,clock=lambda:self.mono[0])
        mall.persist()
        return mall,gifts,role

    def seed(self,mall,base,tid,flags=0,*,count=1):
        state=deepcopy(base);deadline,duration=initial_fields(tid,self.wall[0])
        state.items=[NormalItem(tid,5,count,7,flags=flags,expire_time=deadline,expire_duration=duration)]
        mall.store._commit(state);mall._restore()
        return state.items[0]

    def same(self,m,before,saved):
        self.assertEqual(m.store.state,before);self.assertEqual(m.store.path.read_bytes(),saved)

    def test_exact413_new_entries_all5517_old_rules509_records_and70_aliases(self):
        b=self.baseline;new=set(b['new_head_ids'])|set(map(str,b['source_ids']))
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(5930,965))
        self.assertEqual(len(new),413);self.assertEqual(set(self.rules['items'])-b['before_rule_hashes'].keys(),new)
        self.assertEqual(set(self.rules['unsupported']),set(b['before_pending_ids'])-set(map(str,b['source_ids'])))
        self.assertEqual(set(b['outside_direct_mall_ids']),new)
        for key,h in b['before_rule_hashes'].items():self.assertEqual(sha256(canonical(self.rules['items'][key]).encode()).hexdigest(),h,key)
        for key,row in (b['expected_head_rules']|b['expected_select_rules']).items():self.assertEqual(self.rules['items'][key],row,key)
        self.assertEqual(aliases(),b['prior_aliases']|b['expected_aliases'])
        pairs={k:dict(expire_type=3,expire_duration=v['duration'],expire_type2=0,expire_duration2=0,expire_cron_bytes=0,expire_cron2_bytes=0)for k,v in b['expected_aliases'].items()}
        self.assertEqual(lifetime_rules(),b['prior_lifetimes']|b['head_lifetimes']|pairs)
        records=read(OUT/'original_records.json')['records'];self.assertEqual(len(records),509)
        self.assertTrue(all(len(v['row'])==233 for v in records.values()))
        for k,e in self.heads.items():
            self.assertEqual(e['slot'],{'E_HEAD_PRINT_DISPLAY_POS_FIRST':0,'E_HEAD_PRINT_DISPLAY_POS_SECOND':1,'E_HEAD_PRINT_DISPLAY_POS_THIRD':2}[e['style']['enDisplayPos']])
            self.assertEqual(prints.STYLE_SLOTS[int(e['style']['nID'])],e['slot'])
            self.assertEqual(e['original'],records[k])
        self.assertEqual(len(prints.STYLE_SLOTS),303)
        self.assertTrue(all(self.heads[k]['slot']==1 for k in('2490935','1083940','1801425')))

    def test_resource_identity_and_actual_row_policy_mutations_are_rejected(self):
        import head_print_item_catalog as original
        rows=read(ROOT/'static/gifts/item_gift_rows.json')['items']
        policies=read(ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json')
        items=read(ROOT/'static/mall/item_catalog.json')['items']
        raw=Path.read_bytes
        original.resources.cache_clear()
        with patch.object(Path,'read_bytes',lambda p:b'{}'if p==original.SOURCE else raw(p)):
            with self.assertRaisesRegex(ValueError,'resources changed'):original.resources()
        original.resources.cache_clear();original.resources()
        for field,value in [('other_effect','Unknown()'),('condition','false'),('skill',1),('use_num',2),('batch_max',2)]:
            changed=deepcopy(rows);changed['1083940'][field]=value
            with self.assertRaisesRegex(ValueError,'item or policy changed'):original.apply_rules(dict(items={},unsupported={}),changed,policies,items)
        for field in('binding','expire_type','expire_duration','count_limit_id'):
            changed=deepcopy(policies);changed['1083940'][field]+=1
            with self.assertRaisesRegex(ValueError,'item or policy changed'):original.apply_rules(dict(items={},unsupported={}),rows,changed,items)

    def test_all419_two_flags_default_single_atomic_retry_hot_and_cold(self):
        m,g,_=self.mall();base=deepcopy(m.store.state);cases=0
        for key,entry in self.heads.items():
            tid=int(key)
            for flags in(0,1):
                self.mono[0]+=1;item=self.seed(m,base,tid,flags)
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                raw=request(tick=10000+cases,actor=m.actor,batch=flags,indices=(),amounts=())
                want=common.expected_gift(m,g,self.rules['items'][key],item,raw,1,[],[])
                want.head_print=expected_head(before.head_print,entry,self.wall[0])
                with patch('native_purchase_store.os.replace',side_effect=OSError('phase187 head atomic'))as failed:
                    self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                self.assertTrue(failed.called);self.same(m,before,saved)
                packets=g.handle_request(0x3e80,raw)
                self.assertEqual(result(packets),0,(key,self.events[-3:]));self.assertEqual(m.store.state,want,key)
                self.assertIn(build_used(tid,1,1),packets)
                self.assertIn(prints.initial(want,self.wall[0])[0],packets)
                if entry['notice']:self.assertIn(entry['notice'].encode(),b''.join(packets))
                elif tid in(2491756,2491757):self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x6f0 for p in packets))
                saved=m.store.path.read_bytes();self.assertEqual(result(g.handle_request(0x3e80,raw)),0);self.same(m,want,saved)
                cold,h,_=self.mall();self.assertEqual(cold.store.state,want)
                self.assertEqual(result(h.handle_request(0x3e80,raw)),0);self.same(cold,want,saved)
                cases+=1
        self.assertEqual(cases,838);print('PHASE187_HEAD_ATOMIC_COLD',cases)

    def test_all303_styles_three_correct_slots_wrong_slots_clear_and_saved_validation(self):
        m,_,_=self.mall('slots');base=deepcopy(m.store.state);entries={int(e['style']['nID']):e for e in self.heads.values()};checks=0
        for style,entry in entries.items():
            state=deepcopy(base);state.head_print=expected_head({},entry,self.wall[0]);m.store._commit(state)
            for slot in range(3):
                body=struct.pack('>ii',slot,style);raw=struct.pack('>IIIIQI',36,prints.SET_REQUEST,0,checks,m.actor,prints.SET_REQUEST)+body
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes();packets=prints.set_display(m.store,raw)
                code=struct.unpack_from('>i',packets[0],12)[0]
                if slot==entry['slot']:
                    self.assertEqual(code,0);self.assertEqual(m.store.state.head_print['shown'][slot],style)
                else:self.assertLess(code,0);self.same(m,before,saved)
                checks+=1
            changed=deepcopy(m.store.state.head_print);changed['shown']=[0,0,0];changed['shown'][(entry['slot']+1)%3]=style
            with self.assertRaisesRegex(ValueError,'ownership or display'):prints.validate(changed)
            raw=struct.pack('>IIIIQIii',36,prints.SET_REQUEST,0,checks,m.actor,prints.SET_REQUEST,entry['slot'],0)
            self.assertEqual(struct.unpack_from('>i',prints.set_display(m.store,raw)[0],12)[0],0)
            self.assertEqual(m.store.state.head_print['shown'],[0,0,0])
        self.assertEqual(checks,909);print('PHASE187_STYLE_SLOT_CHECKS',checks)

    def test_original_item_expiry_all72_get_rows_and_legacy_missing_birth_reject(self):
        m,g,_=self.mall('expiry');base=deepcopy(m.store.state);anchor=self.wall[0];checks=0
        for key,policy in self.baseline['head_lifetimes'].items():
            self.wall[0]=anchor;tid=int(key);item=self.seed(m,base,tid);self.assertEqual(policy['expire_type'],2)
            self.assertEqual((item.expire_time,item.expire_duration),(int(anchor)+policy['expire_duration'],0))
            self.assertEqual(activate(item,item.expire_time-1),item)
            for source,when in [(item,item.expire_time),(replace(item,expire_time=0),anchor)]:
                state=deepcopy(base);state.items=[source];m.store._commit(state);m._restore();self.wall[0]=when
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes();self.mono[0]+=1
                self.assertLess(result(g.handle_request(0x3e80,request(tick=20000+checks,actor=m.actor,indices=(),amounts=()))),0,key)
                self.same(m,before,saved);checks+=1
        self.assertEqual(checks,144);print('PHASE187_GET_EXPIRY_REJECTIONS',checks)

    def test_multi_duration_renewals_expired_ownership_and_signed31_exact_cap(self):
        state=NS(head_print={});grouped=defaultdict(dict)
        for e in self.heads.values():
            if e['seconds']:grouped[int(e['style']['nID'])][e['seconds']]=e
        checks=0
        for style,by_duration in grouped.items():
            if len(by_duration)<2:continue
            state.head_print={};end=int(self.wall[0])
            for seconds,entry in sorted(by_duration.items()):
                prints.unlock(state,style,self.wall[0],seconds=seconds);end+=seconds
                self.assertEqual(state.head_print['timed'][str(style)],end);checks+=1
            state.head_print['shown'][prints.STYLE_SLOTS[style]]=style
            self.assertEqual(prints.effective(state.head_print,end-1)[2][prints.STYLE_SLOTS[style]],style)
            self.assertEqual(prints.effective(state.head_print,end)[2][prints.STYLE_SLOTS[style]],0)
            seconds=min(by_duration);prints.unlock(state,style,end,seconds=seconds)
            self.assertEqual(state.head_print['timed'][str(style)],end+seconds)
        for style,by_duration in grouped.items():
            seconds=min(by_duration);state.head_print={}
            prints.unlock(state,style,prints.MAX_EXPIRY-seconds,seconds=seconds)
            self.assertEqual(state.head_print['timed'][str(style)],prints.MAX_EXPIRY)
            state.head_print={}
            from native_purchase_store import PurchaseError
            with self.assertRaises(PurchaseError):prints.unlock(state,style,prints.MAX_EXPIRY-seconds+1,seconds=seconds)
            self.assertEqual(state.head_print,{})
        self.assertGreater(checks,100);print('PHASE187_MULTI_DURATION_RENEWALS',checks,'TIMED_STYLE_CAPS',len(grouped))

    def test_all419_level_and_batch_gates_and_original200ms_cooldown(self):
        m,g,role=self.mall('gates');base=deepcopy(m.store.state);checks=0
        for key in self.heads:
            row=self.rules['items'][key];self.mono[0]+=1;self.seed(m,base,int(key))
            for label in('level','batch'):
                role['level']=row['min_level']-1 if label=='level'else 200
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                raw=request(tick=60000+checks,actor=m.actor,batch=2 if label=='batch'else 1,indices=(),amounts=())
                self.assertLess(result(g.handle_request(0x3e80,raw)),0,(key,label));self.same(m,before,saved);checks+=1
        role['level']=200;self.seed(m,base,1083940);raw=request(tick=70000,actor=m.actor,indices=(),amounts=())
        self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
        state=deepcopy(m.store.state);end,duration=initial_fields(1083940,self.wall[0]);state.items=[NormalItem(1083940,6,1,7,expire_time=end,expire_duration=duration)]
        m.store._commit(state);m._restore();deadline=state.gift_ready_at[1083940]
        self.mono[0]=deadline-.000001;before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
        raw=request(tick=70001,actor=m.actor,indices=(),amounts=());self.assertLess(result(g.handle_request(0x3e80,raw)),0);self.same(m,before,saved)
        self.mono[0]=deadline;self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
        self.assertEqual(checks,838);print('PHASE187_SOURCE_GATE_REJECTIONS',checks)

    def test_three_slots_coexist_permanent_duplicate_display_io_and_exact_independent_expiry(self):
        m,_,_=self.mall('coexist');state=deepcopy(m.store.state);selected=[]
        for slot in range(3):
            entry=next(e for e in self.heads.values()if e['slot']==slot and e['seconds'])
            state.head_print=expected_head(state.head_print,entry,self.wall[0]);style=int(entry['style']['nID'])
            state.head_print['shown'][slot]=style;state.head_print['timed'][str(style)]=int(self.wall[0])+slot+1;selected.append(style)
        permanent=next(e for e in self.heads.values()if not e['seconds']);style=int(permanent['style']['nID'])
        state.head_print=expected_head(state.head_print,permanent,self.wall[0]);m.store._commit(state)
        from native_purchase_store import PurchaseError
        before=deepcopy(state.head_print)
        with self.assertRaises(PurchaseError):prints.unlock(state,style,self.wall[0],seconds=0)
        self.assertEqual(state.head_print,before)
        for elapsed in(0,1,2,3):
            self.assertEqual(prints.effective(m.store.state.head_print,self.wall[0]+elapsed)[2],[v if slot>=elapsed else 0 for slot,v in enumerate(selected)])
        raw=struct.pack('>IIIIQIii',36,prints.SET_REQUEST,0,75000,m.actor,prints.SET_REQUEST,2,0)
        before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('phase187 display atomic'))as failed:
            self.assertLess(struct.unpack_from('>i',prints.set_display(m.store,raw)[0],12)[0],0)
        self.assertTrue(failed.called);self.same(m,before,saved)
        self.assertEqual(struct.unpack_from('>i',prints.set_display(m.store,raw)[0],12)[0],0)
        cold,_,_=self.mall('coexist');self.assertEqual(cold.store.state.head_print,m.store.state.head_print)

    def test_all6_choices_every30_option_two_flags_io_and_exact21_reward_lifetimes(self):
        m,g,_=self.mall('choices');base=deepcopy(m.store.state);cases=0;seen=set()
        for tid in self.baseline['source_ids']:
            row=self.rules['items'][str(tid)]
            for choice in row['choices']:
                for flags in(0,1):
                    self.mono[0]+=1;item=self.seed(m,base,tid,flags);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    raw=request(tick=30000+cases,actor=m.actor,indices=(choice['index'],))
                    want=common.expected_gift(m,g,row,item,raw,1,choice['grants'],[])
                    with patch('native_purchase_store.os.replace',side_effect=OSError('phase187 choice atomic'))as failed:self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                    self.assertTrue(failed.called);self.same(m,before,saved)
                    self.assertEqual(result(g.handle_request(0x3e80,raw)),0,(tid,choice['index'],self.events[-3:]));self.assertEqual(m.store.state,want)
                    for reward in m.store.state.items:
                        key=str(reward.template_id);seen.add(key)
                        if key in self.baseline['expected_aliases']:
                            self.assertIsInstance(reward,EquipmentItem);self.assertEqual((reward.expire_time,reward.expire_duration),(0,self.baseline['expected_aliases'][key]['duration']))
                        elif key=='1083940':self.assertEqual((reward.expire_time,reward.expire_duration),(int(self.wall[0])+2592000,0))
                        else:self.assertEqual((reward.expire_time,reward.expire_duration),(0,0))
                        self.assertEqual(reward.flags&1,1)
                    saved=m.store.path.read_bytes();self.assertEqual(result(g.handle_request(0x3e80,raw)),0);self.same(m,want,saved)
                    cold,h,_=self.mall('choices');self.assertEqual(cold.store.state,want);self.assertEqual(result(h.handle_request(0x3e80,raw)),0);self.same(cold,want,saved)
                    cases+=1
        self.assertEqual(cases,60);self.assertEqual(seen,set(self.baseline['targets']));print('PHASE187_CHOICE_ATOMIC_COLD',cases)

    def test_all43_existing_parent_sources_all_affected_options_and_new_consumers(self):
        m,g,_=self.mall('parents');base=deepcopy(m.store.state);cases=0;seen=set()
        for key,targets in self.baseline['prior_affected_sources'].items():
            row=self.rules['items'][key]
            options=[(c['index'],c['grants'])for c in row.get('choices',[])if {str(x['template_id'])for x in c['grants']}&set(targets)]or[(None,row.get('grants',[]))]
            for index,grants in options:
                self.mono[0]+=1;item=self.seed(m,base,int(key));before=deepcopy(m.store.state)
                raw=request(tick=40000+cases,actor=m.actor,indices=()if index is None else(index,),amounts=()if index is None else(1,))
                want=common.expected_gift(m,g,row,item,raw,1,grants,row.get('wallet_grants',[]))
                self.assertEqual(result(g.handle_request(0x3e80,raw)),0,(key,self.events[-3:]));self.assertEqual(m.store.state,want)
                actual={str(i.template_id):i for i in m.store.state.items}
                for target in set(targets)&actual.keys():
                    reward=actual[target]
                    self.assertEqual((reward.expire_time,reward.expire_duration),initial_fields(int(target),self.wall[0]))
                    if target in self.heads:
                        prior_head=deepcopy(m.store.state.head_print)
                        self.mono[0]+=1;raw=request(tick=50000+cases,slot=reward.position,actor=m.actor,indices=(),amounts=())
                        self.assertEqual(result(g.handle_request(0x3e80,raw)),0,(target,self.events[-3:]))
                        self.assertEqual(m.store.state.head_print,expected_head(prior_head,self.heads[target],self.wall[0]))
                seen.add(key);cases+=1
        self.assertEqual(len(seen),43);print('PHASE187_PRIOR_PARENT_OPTIONS',cases)


class BatchSessions(unittest.TestCase):
    enter=sessions.BatchSessions.enter
    packet=sessions.BatchSessions.packet
    cold=sessions.BatchSessions.cold
    unchanged=sessions.BatchSessions.unchanged
    replay=sessions.BatchSessions.replay
    ack=sessions.BatchSessions.ack
    collect=sessions.BatchSessions.collect

    @classmethod
    def setUpClass(cls):
        cls.baseline=read(OUT/'baseline.json');cls.baseline=dict(cls.baseline,original_aliases=cls.baseline['expected_aliases'])
        cls.rules=load_catalog();cls.mall_catalog=MallCatalog();cls.heads=head_resources()['items']

    def fixture(self):
        f=mixed.MixedGenderConsumers();f.setUp();self.addCleanup(f.doCleanups);f.role['level']=200
        s,m=self.enter(f);base=deepcopy(m.store.state);base.items=[];base.equipped=[];base.head_print={}
        return f,s,m,base

    def test_real_career_all419_consumers_display_native_wire_and_segmented_cold(self):
        f,s,m,base=self.fixture();cases=0;segments=0
        try:
            for key,entry in self.heads.items():
                f.tick+=1;f.mono[0]+=1;draft=deepcopy(base);deadline,duration=initial_fields(int(key),f.wall[0])
                draft.items=[NormalItem(int(key),5,1,7,flags=cases%2,expire_time=deadline,expire_duration=duration)]
                m.store._commit(draft);m._restore();raw=request(tick=f.tick,actor=f.actor,indices=(),amounts=());nonce=s.gifts.nonce
                self.assertEqual(result(s.handle_request(0x3e80,raw)),0,(key,f.case.events[-3:]))
                self.assertEqual(m.store.state.head_print,expected_head({},entry,f.wall[0]));style=int(entry['style']['nID'])
                shown=self.packet(f,prints.SET_REQUEST,struct.pack('>ii',entry['slot'],style))
                packets=s.handle_request(prints.SET_REQUEST,shown)
                self.assertEqual(struct.unpack_from('>i',next(p for p in packets if int.from_bytes(p[4:8],'big')==prints.SET_RESULT),12)[0],0)
                self.assertEqual(m.store.state.head_print['shown'][entry['slot']],style)
                from static.mall.emulate_empty_actor import CPU
                wire=prints.initial(m.store.state,f.wall[0])[0]
                self.assertEqual(CPU(struct.pack('>I',prints.SYNC)+wire[12:]).run(0x3CA5D80),(0,len(wire)-8))
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes();self.assertEqual(result(s.handle_request(0x3e80,raw)),0);self.unchanged(m,before,saved)
                cases+=1
                if cases%50==0 or cases==419:
                    s,m=self.cold(f,s,m);self.replay(s,m,[(nonce,raw)]);segments+=1
                    self.assertEqual(m.store.state.head_print,before.head_print)
            self.assertEqual(cases,419);self.assertEqual(segments,9);print('PHASE187_REAL_HEAD_CONSUMERS',cases,'COLD_SEGMENTS',segments)
        finally:s.close()

    def test_all70_footprints_two_flags_actual_collect_equip_unwear_cold_and_expiry(self):
        from fashion_protocol import build_set_wire
        from role_fashion_projection import project_role_fashion
        from gm_core import execute
        f,s,m,base=self.fixture();seen=set();options={}
        for tid in self.baseline['source_ids']:
            for c in self.rules['items'][str(tid)]['choices']:
                for grant in c['grants']:
                    if str(grant['template_id'])in self.baseline['expected_aliases']:options.setdefault(str(grant['template_id']),(tid,c['index']))
        cold_types=set();opened=0
        try:
            for key,alias in self.baseline['expected_aliases'].items():
                for flags in(0,1):
                    f.wall[0]+=2;f.mono[0]+=2;f.tick+=1;m.store._commit(deepcopy(base));m._restore();s.fashion.completed.clear();s.fashion.expiry_seen.clear()
                    if key in options:
                        tid,index=options[key];execute(m,dict(action='grant',template_id=tid,count=1,bound=flags),f'{187000000+f.tick:032x}')
                        source,=m.store.state.items;f.tick+=1
                        self.assertEqual(result(s.handle_request(0x3e80,request(tick=f.tick,slot=source.position,actor=f.actor,indices=(index,)))),0,f.case.events[-3:]);opened+=1
                    else:execute(m,dict(action='grant',template_id=int(key),count=1,bound=flags),f'{187000000+f.tick:032x}')
                    item,=m.store.state.items;self.assertEqual(str(item.template_id),key)
                    self.assertEqual((item.expire_time,item.expire_duration),(0,alias['duration']))
                    draft=deepcopy(m.store.state);draft.items=[replace(item,flags=flags)];m.store._commit(draft);m._restore();item,=m.store.state.items
                    _,_,actual,end=self.collect(f,s,m,item,legacy=bool(flags),failure=True);self.assertEqual(actual,alias)
                    ids=[0]*35;ids[28]=alias['fashion_id'];wire=build_set_wire(ids)
                    self.assertEqual(self.ack(s.handle_request(0x48a,self.packet(f,0x48a,bytes([2,1])+wire+bytes(4)))),0)
                    for selected in(1,0,1):
                        self.assertEqual(self.ack(s.handle_request(0x48a,self.packet(f,0x48a,struct.pack('>BBi',3,selected,0)))),0)
                        self.assertEqual(project_role_fashion(m.store.state,now=f.wall[0])['equipment'][44],alias['canonical_template']if selected else 0)
                        self.assertEqual(m.store.state.fashion_owned[alias['fashion_id']],end)
                    for when in(end-1,end):self.assertEqual(project_role_fashion(m.store.state,now=when)['equipment'][44],alias['canonical_template']if when<end else 0)
                    loaded=PurchaseStore(m.store.path,m.actor,self.mall_catalog.policies,wall_clock=lambda:f.wall[0],mono_clock=lambda:f.mono[0])
                    self.assertEqual(loaded.state.fashion_owned,m.store.state.fashion_owned)
                    kind=(alias['duration'],flags)
                    if kind not in cold_types:
                        s,m=self.cold(f,s,m);cold_types.add(kind)
                        self.assertEqual(project_role_fashion(m.store.state,now=f.wall[0])['equipment'][44],alias['canonical_template'])
                    with patch.object(m.store,'wall_clock',return_value=end):self.assertTrue(s.fashion.expire())
                    self.assertEqual(project_role_fashion(m.store.state,now=end)['equipment'][44],0)
                    self.assertEqual(m.store.state.fashion_sets[1],wire.hex());seen.add((key,flags))
            self.assertEqual(len(seen),140);self.assertEqual(opened,36);self.assertEqual(len(cold_types),10)
            print('PHASE187_REAL_FOOTPRINT_CONSUMERS',len(seen),'SOURCE_OPENINGS',opened,'COLD_TYPES',len(cold_types))
        finally:s.close()

    def test_real_all6_sources_every30_options_two_flags_and_head_reward_consumers(self):
        f,s,m,base=self.fixture();seen=set();sources=set();opened=0;heads=0;segments=0
        try:
            for tid in self.baseline['source_ids']:
                row=self.rules['items'][str(tid)]
                for choice in row['choices']:
                    for flags in(0,1):
                        f.tick+=1;f.mono[0]+=1;draft=deepcopy(base);deadline,duration=initial_fields(tid,f.wall[0])
                        draft.items=[NormalItem(tid,5,1,7,flags=flags,expire_time=deadline,expire_duration=duration)]
                        m.store._commit(draft);m._restore();source,=draft.items
                        raw=request(tick=f.tick,actor=f.actor,indices=(choice['index'],))
                        want=common.expected_gift(m,s.gifts,row,source,raw,1,choice['grants'],[])
                        with patch.object(s.gifts,'randbelow',side_effect=AssertionError('self-choice must not draw')):
                            self.assertEqual(result(s.handle_request(0x3e80,raw)),0,(tid,choice['index'],f.case.events[-3:]))
                        self.assertEqual(m.store.state,want);history=[(s.gifts.nonce,raw)]
                        for reward in list(m.store.state.items):
                            key=str(reward.template_id);seen.add(key)
                            self.assertEqual((reward.expire_time,reward.expire_duration),initial_fields(reward.template_id,f.wall[0]))
                            if key in self.heads:
                                f.tick+=1;f.mono[0]+=1;entry=self.heads[key]
                                use=request(tick=f.tick,slot=reward.position,actor=f.actor,indices=(),amounts=())
                                self.assertEqual(result(s.handle_request(0x3e80,use)),0,f.case.events[-3:]);history.append((s.gifts.nonce,use))
                                self.assertEqual(m.store.state.head_print,expected_head({},entry,f.wall[0]))
                                style=int(entry['style']['nID']);shown=self.packet(f,prints.SET_REQUEST,struct.pack('>ii',1,style))
                                packet=next(p for p in s.handle_request(prints.SET_REQUEST,shown)if int.from_bytes(p[4:8],'big')==prints.SET_RESULT)
                                self.assertEqual(struct.unpack_from('>i',packet,12)[0],0);self.assertEqual(m.store.state.head_print['shown'],[0,style,0]);heads+=1
                        opened+=1;sources.add(tid)
                        if choice is row['choices'][-1]and flags:
                            before=deepcopy(m.store.state);s,m=self.cold(f,s,m);self.replay(s,m,history)
                            self.assertEqual(m.store.state,before);segments+=1
            self.assertEqual(opened,60);self.assertEqual(heads,6);self.assertEqual(segments,6)
            self.assertEqual(seen,set(self.baseline['targets']));self.assertEqual(sources,set(self.baseline['source_ids']))
            print('PHASE187_REAL_ALL_CHOICE_OPTIONS',opened,'HEAD_REWARD_CONSUMERS',heads,'COLD_SEGMENTS',segments)
        finally:s.close()
