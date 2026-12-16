"""360种原永久称号道具及父礼包的集中验收。"""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import json,struct,unittest
from unittest.mock import patch

import title_item_catalog as original
import wardrobe_title as titles
from achievement_state import ensure,record_login
from gift_catalog import load_catalog
from native_items import NormalItem,build_used
from native_purchase_store import PurchaseStore
from static import test_phase188_batch as prior
from static import test_phase114_batch as common
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase189_title_batch_20261205'
ACTOR=prior.ACTOR
read=lambda p:json.loads(p.read_bytes())
canonical=lambda v:json.dumps(v,ensure_ascii=False,sort_keys=True)


class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    mall=prior.BatchRules.mall
    seed=prior.BatchRules.seed
    unchanged=prior.BatchRules.unchanged

    @classmethod
    def setUpClass(cls):
        from native_mall_catalog import MallCatalog
        cls.baseline=read(OUT/'baseline.json');cls.rules=load_catalog()
        cls.mall_catalog=MallCatalog();cls.entries=original.resources()['items']

    def test_all360_original_rules_1066_title_table_and5990_previous_rules(self):
        from native_item_lifetime import rules as lifetimes
        expected=read(OUT/'expected_rules.json');b=self.baseline
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(6350,965))
        self.assertEqual(set(self.rules['items'])-b['before_rule_hashes'].keys(),set(self.entries))
        self.assertEqual(set(self.rules['unsupported']),set(b['before_pending_ids']))
        self.assertEqual(len(self.entries),360);self.assertEqual(len({e['title_id']for e in self.entries.values()}),358)
        for k,h in b['before_rule_hashes'].items():
            normalized=json.loads(json.dumps(self.rules['items'][k]))
            self.assertEqual(sha256(canonical(normalized).encode()).hexdigest(),h,k)
        for k,e in self.entries.items():
            self.assertEqual(self.rules['items'][k],expected[k],k)
            self.assertFalse(any(e['title'][f]for f in('nExpireTime','nExpireDateArray','nSpell_id','nWear_buff_id','nBehaviorId','bVariable','bResetTimingOnReobtain')))
            self.assertEqual(e['item']['other_effect'],f"LuaActorGetTitle({e['title_id']})")
        table=original.resources()['original_table']
        self.assertEqual(table['rows'],1066);self.assertTrue(table['read_to_eof'])
        self.assertEqual(lifetimes(),b['prior_lifetimes'])
        records=read(OUT/'original_records.json');self.assertEqual(set(records),set(self.entries))
        self.assertTrue(all(len(v['row'])==233 for v in records.values()))
        excluded=read(OUT/'excluded_titles.json');self.assertEqual(len(excluded),186)
        self.assertEqual(excluded['10101144'],'source_shared_cooldown')
        self.assertFalse(set(excluded)&self.rules['items'].keys())

    def test_resource_and_original_source_policy_guards(self):
        source=read(original.SOURCE);saved=Path.read_bytes;original.resources.cache_clear()
        with patch.object(Path,'read_bytes',lambda p:b'{}'if p==original.SOURCE else saved(p)):
            with self.assertRaisesRegex(ValueError,'resources changed'):original.resources()
        original.resources.cache_clear()
        for field in('item','policy'):
            changed=deepcopy(source);entry=changed['items']['18002']
            key='other_effect'if field=='item'else'binding'
            entry[field][key]='changed'if field=='item'else entry[field][key]+1
            with patch.object(original,'resources',return_value=changed):
                with self.assertRaisesRegex(ValueError,'item or policy changed'):
                    original.apply_rules(dict(items={},unsupported={}))

    def test_all360_both_flags_atomic_failure_retry_complete_state_hot_and_cold_receipts(self):
        m,g,role=self.mall();base=deepcopy(m.store.state);cases=0
        for k,e in self.entries.items():
            for flags in(0,1):
                self.mono[0]+=1;item=self.seed(m,base,int(k),flags,count=min(2,self.mall_catalog.policies[int(k)].stack_limit))
                raw=request(tick=189000+cases,actor=ACTOR,batch=flags,indices=(),amounts=())
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                expected=common.expected_gift(m,g,self.rules['items'][k],item,raw,1,[],[])
                ensure(expected)['titles'][str(e['title_id'])]=int(self.wall[0])
                with patch('native_purchase_store.os.replace',side_effect=OSError('phase189 title acquisition')):
                    packets=g.handle_request(0x3e80,raw);self.assertLess(result(packets),0)
                self.unchanged(m,before,saved)
                packets=g.handle_request(0x3e80,raw);self.assertEqual(result(packets),0,(k,self.events[-3:]))
                self.assertEqual(m.store.state,expected,k)
                self.assertIn(titles.acquired(e['title_id']),packets)
                self.assertIn(build_used(int(k),1,int(bool(flags)or e['policy']['binding']in(1,2))),packets)
                saved=m.store.path.read_bytes();self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
                self.unchanged(m,expected,saved)
                cold,h,_=self.mall();self.assertEqual(cold.store.state,expected,k)
                self.assertEqual(result(h.handle_request(0x3e80,raw)),0);self.unchanged(cold,expected,saved)
                m,g=cold,h;cases+=1
        self.assertEqual(cases,720);print('PHASE189_ATOMIC_RETRY_HOT_COLD',cases)

    def test_all360_already_owned_titles_preserve_item_and_every_request_guard(self):
        m,g,role=self.mall();base=deepcopy(m.store.state);cases=0
        for n,(k,e)in enumerate(self.entries.items()):
            self.mono[0]+=1;draft=deepcopy(base)
            ensure(draft)['titles'][str(e['title_id'])]=int(self.wall[0])-3600
            self.seed(m,draft,int(k));before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            raw=request(tick=190000+n,actor=ACTOR,indices=(),amounts=())
            self.assertLess(result(g.handle_request(0x3e80,raw)),0,k);self.unchanged(m,before,saved);cases+=1
        k,e=next(iter(self.entries.items()));self.seed(m,base,int(k),count=2)
        for n,kw in enumerate((dict(batch=2),dict(action=7),dict(action=8),dict(reward=1),dict(indices=(0,),amounts=(1,)),dict(container=3))):
            before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            raw=request(tick=191000+n,actor=ACTOR,indices=(),amounts=(),**kw)if'indices'not in kw else request(tick=191000+n,actor=ACTOR,**kw)
            replies=g.handle_request(0x3e80,raw)
            if replies is not None:self.assertLess(result(replies),0)
            self.unchanged(m,before,saved);cases+=1
        for n,(k,e)in enumerate(self.entries.items()):
            if not e['item']['min_level']:continue
            role['level']=e['item']['min_level']-1;self.seed(m,base,int(k))
            before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            self.assertLess(result(g.handle_request(0x3e80,request(tick=192000+n,actor=ACTOR,indices=(),amounts=()))),0,k)
            self.unchanged(m,before,saved);cases+=1
        print('PHASE189_DUPLICATE_AND_GUARDS',cases)

    def test_all360_title_wire_bits_full_bag_and_exact_source_cooldown(self):
        from native_purchase_store import allocation_slots
        m,g,role=self.mall();base=deepcopy(m.store.state)
        draft=deepcopy(base);ensure(draft)['titles']={str(e['title_id']):int(self.wall[0])for e in self.entries.values()}
        m.store._commit(draft);m._restore();packet=titles.initial(m.store.state)[0]
        bits=packet[12+16+5:12+16+5+titles.TITLE_COUNT//8]
        self.assertEqual({tid for tid in range(titles.TITLE_COUNT)if bits[tid//8]&(1<<(tid%8))},titles.owned(draft))
        tid=int(next(iter(self.entries)));slots=allocation_slots(NormalItem(tid,1,1,0),base.bag_slots)
        draft=deepcopy(base);draft.items=[NormalItem(tid,500+p,2,p)for p in slots]
        m.store._commit(draft);m._restore();self.mono[0]+=1
        self.assertEqual(result(g.handle_request(0x3e80,request(tick=193000,slot=slots[0],actor=ACTOR,indices=(),amounts=()))),0)
        self.assertEqual(len(m.store.state.items),len(slots));self.assertEqual(next(i for i in m.store.state.items if i.guid==500+slots[0]).count,1)
        for n,(k,e)in enumerate(self.entries.items()):
            if not e['item']['cooldown']:continue
            self.seed(m,base,int(k));self.mono[0]+=1
            first=request(tick=194000+2*n,actor=ACTOR,indices=(),amounts=())
            self.assertEqual(result(g.handle_request(0x3e80,first)),0,k)
            draft=deepcopy(m.store.state);ensure(draft)['titles'].pop(str(e['title_id']))
            draft.items=[NormalItem(int(k),6,1,7)];m.store._commit(draft);m._restore()
            second=request(tick=194001+2*n,actor=ACTOR,indices=(),amounts=())
            before,saved=deepcopy(m.store.state),m.store.path.read_bytes();duration=e['item']['cooldown']/1000
            self.mono[0]+=duration-.0001;self.assertLess(result(g.handle_request(0x3e80,second)),0);self.unchanged(m,before,saved)
            self.mono[0]+=.000101;self.assertEqual(result(g.handle_request(0x3e80,second)),0,k)
        print('PHASE189_WIRE_AND_COOLDOWNS',360)


class BatchSessions(unittest.TestCase):
    fixture=prior.BatchSessions.fixture
    cold=prior.BatchSessions.cold

    @classmethod
    def setUpClass(cls):cls.entries=original.resources()['items']

    def test_all360_real_uses_native_title_selection_failure_retry_duplicate_and18_cold_segments(self):
        from static.test_career_session_integration import partner_request
        f,s,m=self.fixture();base=deepcopy(m.store.state);base.items=[];base.equipped=[];cases=0;colds=0
        try:
            for k,e in self.entries.items():
                f.tick+=1;f.mono[0]+=1;draft=deepcopy(base);draft.items=[NormalItem(int(k),5,1,7,flags=cases%2)]
                m.store._commit(draft);m._restore();raw=request(tick=f.tick,actor=f.actor,indices=(),amounts=())
                nonce=s.gifts.nonce;packets=s.handle_request(0x3e80,raw)
                self.assertEqual(result(packets),0,(k,f.case.events[-3:]));self.assertFalse(m.store.state.items)
                self.assertIn(titles.acquired(e['title_id']),packets)
                slots=[0]*8;slots[cases%8]=e['title_id']
                select=partner_request(titles.SELECT,f.actor,struct.pack('>8H',*slots))
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch('native_purchase_store.os.replace',side_effect=OSError('phase189 title select')):
                    self.assertEqual(s.handle_request(titles.SELECT,select),[])
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                replies=s.handle_request(titles.SELECT,select)
                self.assertIn(titles.SELECTED,[int.from_bytes(p[4:8],'big')for p in replies],(k,e['title_id'],f.case.events[-3:]));self.assertEqual(titles.selected(m.store.state),slots)
                if e['title_id']==titles.TITLE:self.assertIsNone(m.store.state.wardrobe_title_slot)
                saved=m.store.path.read_bytes();s.handle_request(titles.SELECT,select);self.assertEqual(m.store.path.read_bytes(),saved)
                self.assertEqual(result(s.handle_request(0x3e80,raw)),0);self.assertEqual(m.store.path.read_bytes(),saved);cases+=1
                if cases%20==0:
                    expected=deepcopy(m.store.state);record_login(expected,f.wall[0]);s,m=self.cold(f,s);colds+=1
                    self.assertEqual(m.store.state.achievements,expected.achievements)
                    self.assertEqual(titles.selected(m.store.state),slots)
                    current=s.gifts.nonce;s.gifts.nonce=nonce;self.assertEqual(result(s.handle_request(0x3e80,raw)),0);s.gifts.nonce=current
                    self.assertEqual(m.store.state.achievements,expected.achievements)
            self.assertEqual((cases,colds),(360,18));print('PHASE189_REAL_USES_SELECT',cases,'COLD',colds)
        finally:s.close()

    def test_all17_prior_parent_boxes_produce_all23_original_title_rewards_and_use_them(self):
        from static.test_career_session_integration import partner_request
        from gift_catalog import reward_grants
        b=read(OUT/'baseline.json');catalog=load_catalog();f,s,m=self.fixture()
        base=deepcopy(m.store.state);base.items=[];base.equipped=[];parents=set();rewards=set();cases=0
        try:
            for key,expected in b['parent_sources'].items():
                rule=catalog['items'][key];options=[c['index']for c in rule.get('choices',[])]or[None]
                for option in options:
                    f.tick+=1;f.mono[0]+=1;draft=deepcopy(base);draft.items=[NormalItem(int(key),5,1,7)]
                    m.store._commit(draft);m._restore()
                    kw=(dict(indices=(),amounts=())if option is None else
                        dict(indices=(option,),amounts=(1,))if rule.get('multi_select')==1 else dict(reward=option,indices=(),amounts=()))
                    raw=request(tick=f.tick,actor=f.actor,**kw)
                    self.assertEqual(result(s.handle_request(0x3e80,raw)),0,(key,option,f.case.events[-3:]))
                    goods=[i for i in m.store.state.items if str(i.template_id)in self.entries]
                    want=set(expected)if option is None else{g['template_id']for g in rule['choices'][option]['grants']} &set(expected)
                    self.assertEqual({i.template_id for i in goods},want,(key,option))
                    for item in goods:
                        f.tick+=1;f.mono[0]+=1;entry=self.entries[str(item.template_id)]
                        child=request(tick=f.tick,slot=item.position,actor=f.actor,indices=(),amounts=())
                        self.assertEqual(result(s.handle_request(0x3e80,child)),0,(key,item.template_id))
                        self.assertIn(entry['title_id'],titles.owned(m.store.state))
                        slots=[0]*8;slots[0]=entry['title_id'];select=partner_request(titles.SELECT,f.actor,struct.pack('>8H',*slots))
                        s.handle_request(titles.SELECT,select);self.assertEqual(titles.selected(m.store.state),slots)
                        rewards.add(item.template_id)
                    parents.add(key);cases+=1
            self.assertEqual(len(parents),17);self.assertEqual(rewards,set(t for values in b['parent_sources'].values()for t in values))
            expected=deepcopy(m.store.state);record_login(expected,f.wall[0]);s,m=self.cold(f,s)
            self.assertEqual(m.store.state.achievements,expected.achievements)
            print('PHASE189_PARENT_SOURCES',len(parents),'OPTIONS',cases,'TITLE_REWARDS',len(rewards))
        finally:s.close()
