"""95种原非商城奖励用途集中验证，保留零时长GCD数组与末尾分号。"""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import json,struct,unittest
from unittest.mock import patch

import currency_consumer_catalog as currency
import title_item_catalog as title_source
import wardrobe_title as titles
from gift_catalog import load_catalog
from native_items import NormalItem,build_used
from native_purchase_store import MAX_MONEY
from static import test_phase188_batch as prior
from static import test_phase114_batch as common
from static.test_phase190_batch import rewards
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
from achievement_state import ensure

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase191_zero_duration_currency_batch_20261205'
ACTOR=prior.ACTOR
read=lambda p:json.loads(p.read_bytes())
canonical=lambda v:json.dumps(v,ensure_ascii=False,sort_keys=True)


def entries(b):
    return ({str(k):currency.resources()['items'][str(k)]for k in b['currency_source_ids']}|
            {str(k):title_source.resources()['items'][str(k)]for k in b['title_source_ids']})


class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    mall=prior.BatchRules.mall
    seed=prior.BatchRules.seed
    unchanged=prior.BatchRules.unchanged

    @classmethod
    def setUpClass(cls):
        from native_mall_catalog import MallCatalog
        cls.baseline=read(OUT/'baseline.json');cls.rules=load_catalog()
        cls.entries=entries(cls.baseline);cls.mall_catalog=MallCatalog()

    def test_all95_full_original_fields_zero_duration_and_semicolon_rules_and6561_prior(self):
        from native_item_lifetime import rules as lifetimes
        b=self.baseline;expected=read(OUT/'expected_rules.json')|read(OUT/'title_expected_rules.json')
        records=read(OUT/'original_records.json')|read(OUT/'title_original_records.json')
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(6656,965))
        self.assertEqual((len(self.entries),len(currency.resources()['items']),len(title_source.resources()['items'])),(95,285,381))
        self.assertEqual(set(self.rules['items'])-b['before_rule_hashes'].keys(),set(self.entries))
        self.assertEqual(set(self.rules['unsupported']),set(b['before_pending_ids']))
        for k,h in b['before_rule_hashes'].items():
            self.assertEqual(sha256(canonical(json.loads(json.dumps(self.rules['items'][k]))).encode()).hexdigest(),h,k)
        self.assertEqual(lifetimes(),b['prior_lifetimes'])
        self.assertEqual({k:currency.resources()['items'][k]for k in b['previous_currency_entries']},b['previous_currency_entries'])
        self.assertEqual({k:title_source.resources()['items'][k]for k in b['previous_title_entries']},b['previous_title_entries'])
        for k,e in self.entries.items():
            r=self.rules['items'][k];self.assertEqual(r,expected[k],k);self.assertEqual(len(records[k]['row']),233)
            if 'compiler'in e:
                self.assertEqual(r['wallet_grants'],rewards(e),k)
                original=records[k]['row'];self.assertFalse(any(original['nGCDGroupIDArray']))
                self.assertFalse(any(original['fGCDLengthArray']))
                self.assertTrue(all(f in(0.0,1.0)for f in original['fGCDFactorArray']))
            else:
                self.assertEqual(r['script'],f"LuaActorGetTitle({e['title_id']});")
                self.assertFalse(any(e['title'][f]for f in('nExpireTime','nExpireDateArray','nSpell_id','nWear_buff_id','nBehaviorId','bVariable','bResetTimingOnReobtain','enNoticeChannel','szNoticeStr','strLoginImg')))
        self.assertEqual(b['existing_membership_zero_duration_cd'],dict(nGCDGroupIDArray=[0],fGCDFactorArray=[1.0],fGCDLengthArray=[0.0]))
        remaining=read(OUT/'remaining_currency_sources.json');self.assertEqual(len(remaining),193)
        self.assertFalse(set(remaining)&self.rules['items'].keys())

    def test_all95_both_flags_default_single_multi_atomic_retry_hot_and_cold(self):
        m,g,role=self.mall();base=deepcopy(m.store.state);cases=0
        for k,e in self.entries.items():
            r=self.rules['items'][k];stack=self.mall_catalog.policies[int(k)].stack_limit
            batches=(0,1,3)if min(stack,r.get('batch_max',1))>=3 else(0,1)
            for flags in(0,1):
                for batch in batches:
                    self.mono[0]+=1;item=self.seed(m,base,int(k),flags,count=min(max(2,batch),stack))
                    raw=request(tick=191000+cases,actor=ACTOR,batch=batch,indices=(),amounts=())
                    expected=common.expected_gift(m,g,r,item,raw,batch or 1,[],rewards(e)if'compiler'in e else[])
                    if'title_id'in e:ensure(expected)['titles'][str(e['title_id'])]=int(self.wall[0])
                    before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    with patch('native_purchase_store.os.replace',side_effect=OSError('phase191 full transaction')):
                        self.assertLess(result(g.handle_request(0x3e80,raw)),0,k)
                    self.unchanged(m,before,saved)
                    packets=g.handle_request(0x3e80,raw);self.assertEqual(result(packets),0,(k,self.events[-3:]))
                    self.assertEqual(m.store.state,expected,k)
                    self.assertIn(build_used(int(k),batch or 1,int(bool(flags)or r['binding']in(1,2))),packets)
                    saved=m.store.path.read_bytes();self.assertEqual(result(g.handle_request(0x3e80,raw)),0);self.unchanged(m,expected,saved)
                    cold,h,_=self.mall();self.assertEqual(cold.store.state,expected,k)
                    self.assertEqual(result(h.handle_request(0x3e80,raw)),0);self.unchanged(cold,expected,saved);m,g=cold,h;cases+=1
        want=sum(2*(3 if min(self.mall_catalog.policies[int(k)].stack_limit,self.rules['items'][k].get('batch_max',1))>=3 else 2)for k in self.entries)
        self.assertEqual(cases,want);print('PHASE191_ATOMIC_RETRY_HOT_COLD',cases)

    def test_all74_wallet_caps_all21_owned_title_guards_and_all95_exact_source_cooldowns(self):
        m,g,role=self.mall();base=deepcopy(m.store.state);caps=0;owned=0;cooldowns=0
        for n,(k,e)in enumerate(self.entries.items()):
            r=self.rules['items'][k]
            if'compiler'in e:
                for reward in rewards(e):
                    name,amount=reward['currency'],reward['count']
                    cap=next((c['maximum']for c in r.get('wallet_capacity_checks',[])if c['currency']==name),MAX_MONEY)
                    for over in(1,0):
                        self.mono[0]+=1;draft=deepcopy(base);draft.wallets[name]=cap-amount+over;self.seed(m,draft,int(k))
                        before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                        raw=request(tick=192000+caps,actor=ACTOR,indices=(),amounts=());packets=g.handle_request(0x3e80,raw)
                        if over:self.assertLess(result(packets),0,k);self.unchanged(m,before,saved)
                        else:self.assertEqual(result(packets),0,(k,self.events[-3:]));self.assertEqual(m.store.state.wallets[name],cap)
                        caps+=1
            else:
                self.mono[0]+=1;draft=deepcopy(base);ensure(draft)['titles'][str(e['title_id'])]=int(self.wall[0])-1
                self.seed(m,draft,int(k));before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                self.assertLess(result(g.handle_request(0x3e80,request(tick=193000+n,actor=ACTOR,indices=(),amounts=()))),0,k)
                self.unchanged(m,before,saved);owned+=1
            self.mono[0]+=1;self.seed(m,base,int(k))
            self.assertEqual(result(g.handle_request(0x3e80,request(tick=194000+n,actor=ACTOR,indices=(),amounts=()))),0,k)
            if not r['cooldown_ms']:continue
            draft=deepcopy(m.store.state);draft.items=[NormalItem(int(k),51,1,7)]
            if'title_id'in e:ensure(draft)['titles'].pop(str(e['title_id']))
            m.store._commit(draft);m._restore();before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            raw=request(tick=195000+n,actor=ACTOR,indices=(),amounts=())
            self.mono[0]+=r['cooldown_ms']/1000-.0001
            self.assertLess(result(g.handle_request(0x3e80,raw)),0,k);self.unchanged(m,before,saved);self.mono[0]+=.000101
            self.assertEqual(result(g.handle_request(0x3e80,raw)),0,k);cooldowns+=1
        self.assertEqual((caps,owned,cooldowns),(148,21,95));print('PHASE191_CAPS',caps,'OWNED_TITLES',owned,'CD',cooldowns)

    def test_all95_source_level_batch_and_target_gates(self):
        m,g,role=self.mall();base=deepcopy(m.store.state);cases=0
        for k,e in self.entries.items():
            r=self.rules['items'][k];self.mono[0]+=1;self.seed(m,base,int(k))
            before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            for kw in(dict(batch=r.get('batch_max',1)+1),dict(action=7),dict(reward=1),dict(indices=(0,),amounts=(1,))):
                packets=g.handle_request(0x3e80,request(tick=196000+cases,actor=ACTOR,**(dict(indices=(),amounts=())|kw)))
                if packets is not None:self.assertLess(result(packets),0,k)
                self.unchanged(m,before,saved);cases+=1
            if e['item']['min_level']>1:
                role['level']=e['item']['min_level']-1
                self.assertLess(result(g.handle_request(0x3e80,request(tick=197000+cases,actor=ACTOR,indices=(),amounts=()))),0,k)
                self.unchanged(m,before,saved);role['level']=200;cases+=1
        self.assertGreaterEqual(cases,380);print('PHASE191_GATES',cases)


class BatchSessions(unittest.TestCase):
    fixture=prior.BatchSessions.fixture
    cold=prior.BatchSessions.cold

    @classmethod
    def setUpClass(cls):cls.baseline=read(OUT/'baseline.json');cls.entries=entries(cls.baseline);cls.rules=load_catalog()

    def test_all95_both_flags_real_use_title_selection_rollback_replay_and_cold(self):
        from static.test_career_session_integration import partner_request
        f,s,m=self.fixture();base=deepcopy(m.store.state);base.items=[];base.equipped=[];cases=0;colds=0;wear=0
        try:
            for k,e in self.entries.items():
                for flags in(0,1):
                    f.tick+=1;f.mono[0]+=1;r=self.rules['items'][k]
                    batch=3 if min(r.get('batch_max',1),m.catalog.policies[int(k)].stack_limit)>=3 else 1
                    draft=deepcopy(base);draft.items=[NormalItem(int(k),5,batch,7,flags=flags)]
                    m.store._commit(draft);m._restore();before=deepcopy(m.store.state);saved=m.store.path.read_bytes()
                    raw=request(tick=f.tick,actor=f.actor,batch=batch,indices=(),amounts=());nonce=s.gifts.nonce
                    if not flags:
                        with patch('native_purchase_store.os.replace',side_effect=OSError('phase191 real use')):
                            self.assertLess(result(s.handle_request(0x3e80,raw)),0,k)
                        self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                    packets=s.handle_request(0x3e80,raw);self.assertEqual(result(packets),0,(k,f.case.events[-3:]));self.assertFalse(m.store.state.items)
                    if'compiler'in e:
                        for reward in rewards(e):self.assertEqual(m.store.state.wallets[reward['currency']],before.wallets.get(reward['currency'],0)+reward['count']*batch)
                    else:
                        self.assertIn(titles.acquired(e['title_id']),packets);slots=[0]*8;slots[cases%8]=e['title_id']
                        select=partner_request(titles.SELECT,f.actor,struct.pack('>8H',*slots));before=deepcopy(m.store.state);saved=m.store.path.read_bytes()
                        with patch('native_purchase_store.os.replace',side_effect=OSError('phase191 real title select')):
                            self.assertEqual(s.handle_request(titles.SELECT,select),[])
                        self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                        s.handle_request(titles.SELECT,select);self.assertEqual(titles.selected(m.store.state),slots);wear+=1
                    expected=deepcopy(m.store.state);saved=m.store.path.read_bytes()
                    self.assertEqual(result(s.handle_request(0x3e80,raw)),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(expected,saved));cases+=1
                    if cases%10==0:
                        s,m=self.cold(f,s);colds+=1;self.assertEqual(m.store.state.wallets,expected.wallets);self.assertEqual(titles.selected(m.store.state),titles.selected(expected))
                        current=s.gifts.nonce;s.gifts.nonce=nonce;saved=m.store.path.read_bytes()
                        self.assertEqual(result(s.handle_request(0x3e80,raw)),0);s.gifts.nonce=current;self.assertEqual(m.store.path.read_bytes(),saved)
            self.assertEqual((cases,colds,wear),(190,19,42));print('PHASE191_REAL_USES',cases,'COLD',colds,'TITLE_SELECTIONS',wear)
        finally:s.close()
