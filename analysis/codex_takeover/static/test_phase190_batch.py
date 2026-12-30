"""211种原货币及修为奖励用途的集中验收。"""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import json,re,struct,unittest
from unittest.mock import patch

import currency_consumer_catalog as original
from gift_catalog import load_catalog
from native_items import NormalItem,build_used
from native_purchase_store import MAX_MONEY,allocation_slots
from static import test_phase188_batch as prior
from static import test_phase114_batch as common
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase190_currency_batch_20261205'
ACTOR=prior.ACTOR
read=lambda p:json.loads(p.read_bytes())
canonical=lambda v:json.dumps(v,ensure_ascii=False,sort_keys=True)
MONEY={0:'silver',1:'bound_silver',2:'bound_points',6:'native_money_6',9:'tiankui',13:'shenbing_soul',15:'qingmei_tokens',19:'langwen_smelt_points'}
CALL=re.compile('LuaAddActorMoney[(] *([0-9]+) *, *([0-9]+)(?: *[*] *GetItemBatchUseCount[(][)])? *(?:, *(?:true|false))? *[)]')


def rewards(entry):
    script=entry['item']['other_effect']
    if entry['compiler']=='xiuwei':
        count=int(script.split('(')[1].split('*')[0].split(')')[0])
        return [dict(currency='xiuwei',count=count)]
    return [dict(currency=MONEY[int(m[1])],count=int(m[2]))for m in CALL.finditer(script)]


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

    def test_all211_full_original_records_rules_limits_and6350_previous_entries(self):
        from native_item_lifetime import rules as lifetimes
        b=self.baseline;expected=read(OUT/'expected_rules.json')
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(6561,965))
        self.assertEqual(set(self.rules['items'])-b['before_rule_hashes'].keys(),set(self.entries))
        self.assertEqual(set(self.rules['unsupported']),set(b['before_pending_ids']))
        for k,h in b['before_rule_hashes'].items():
            value=json.loads(json.dumps(self.rules['items'][k]))
            self.assertEqual(sha256(canonical(value).encode()).hexdigest(),h,k)
        self.assertEqual(lifetimes(),b['prior_lifetimes']);self.assertEqual(len(self.entries),211)
        currencies=set();records=read(OUT/'original_records.json')
        for k,e in self.entries.items():
            r=self.rules['items'][k];self.assertEqual(r,expected[k],k)
            self.assertEqual(r['wallet_grants'],rewards(e),k);currencies.update(v['currency']for v in rewards(e))
            self.assertFalse(r['grants']);self.assertEqual(len(records[k]['row']),233)
            self.assertFalse(any(records[k]['row'][f]for f in('nGCDGroupIDArray','fGCDFactorArray','fGCDLengthArray')))
            self.assertFalse(any(e['policy'][f]for f in('expire_type','expire_duration','expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes','count_limit_id')))
        self.assertEqual(len(currencies),9);self.assertEqual(sum(e['compiler']=='xiuwei'for e in self.entries.values()),14)
        self.assertEqual(sum(len(rewards(e))>1 for e in self.entries.values()),5)
        excluded=read(OUT/'excluded_sources.json');self.assertFalse(set(excluded)&self.rules['items'].keys())
        self.assertEqual(Counter(v['reason']for v in excluded.values())['original_shared_cooldown_not_registered'],74)

    def test_original_resource_policy_and_limit_drift_guards(self):
        data=read(original.SOURCE);saved=Path.read_bytes;original.resources.cache_clear()
        with patch.object(Path,'read_bytes',lambda p:b'{}'if p==original.SOURCE else saved(p)):
            with self.assertRaisesRegex(ValueError,'resources changed'):original.resources()
        original.resources.cache_clear()
        for field in('item','policy','money_limits','xiuwei_limits'):
            changed=deepcopy(data)
            if field in('item','policy'):
                entry=next(iter(changed['items'].values()))
                key='other_effect'if field=='item'else'binding'
                entry[field][key]='changed'if field=='item'else entry[field][key]+1
            else:changed[field].pop()
            with patch.object(original,'resources',return_value=changed):
                with self.assertRaisesRegex(ValueError,'policy changed|limits changed'):
                    original.apply_rules(dict(items={},unsupported={}))

    def test_all211_both_flags_default_single_and_multi_atomic_retry_hot_and_cold(self):
        m,g,role=self.mall();base=deepcopy(m.store.state);cases=0
        for k,e in self.entries.items():
            r=self.rules['items'][k];stack=self.mall_catalog.policies[int(k)].stack_limit
            batches=(0,1,3)if min(stack,r['batch_max'])>=3 else(0,1)
            for flags in(0,1):
                for batch in batches:
                    self.mono[0]+=1;count=min(max(2,batch),stack)
                    item=self.seed(m,base,int(k),flags,count=count)
                    raw=request(tick=190000+cases,actor=ACTOR,batch=batch,indices=(),amounts=())
                    expected=common.expected_gift(m,g,r,item,raw,batch or 1,[],rewards(e))
                    before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    with patch('native_purchase_store.os.replace',side_effect=OSError('phase190 full currency save')):
                        self.assertLess(result(g.handle_request(0x3e80,raw)),0,k)
                    self.unchanged(m,before,saved)
                    packets=g.handle_request(0x3e80,raw);self.assertEqual(result(packets),0,(k,batch,self.events[-3:]))
                    self.assertEqual(m.store.state,expected,k)
                    self.assertIn(build_used(int(k),batch or 1,int(bool(flags)or e['policy']['binding']in(1,2))),packets)
                    if e['compiler']=='xiuwei':
                        from jingmai_protocol import build_xiuwei_sync
                        self.assertIn(build_xiuwei_sync(expected.wallets['xiuwei']),packets)
                    saved=m.store.path.read_bytes();self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
                    self.unchanged(m,expected,saved)
                    cold,h,_=self.mall();self.assertEqual(cold.store.state,expected,k)
                    self.assertEqual(result(h.handle_request(0x3e80,raw)),0);self.unchanged(cold,expected,saved)
                    m,g=cold,h;cases+=1
        self.assertGreaterEqual(cases,1000);print('PHASE190_ATOMIC_RETRY_HOT_COLD',cases)

    def test_all211_every_wallet_exact_capacity_and_overflow_preserves_source(self):
        from gift_simple_rules import unbound_silver_limits
        m,g,role=self.mall();base=deepcopy(m.store.state);cases=0
        for k,e in self.entries.items():
            r=self.rules['items'][k]
            for reward in rewards(e):
                currency,amount=reward['currency'],reward['count']
                cap=next((c['maximum']for c in r.get('wallet_capacity_checks',[])if c['currency']==currency),
                         unbound_silver_limits()[role['level']-1]if currency=='silver'else MAX_MONEY)
                self.assertLessEqual(amount,cap,k)
                for over in(1,0):
                    self.mono[0]+=1;draft=deepcopy(base);draft.wallets[currency]=cap-amount+over
                    self.seed(m,draft,int(k));before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    packets=g.handle_request(0x3e80,request(tick=200000+cases,actor=ACTOR,indices=(),amounts=()))
                    if over:self.assertLess(result(packets),0,k);self.unchanged(m,before,saved)
                    else:self.assertEqual(result(packets),0,(k,currency,self.events[-3:]));self.assertEqual(m.store.state.wallets[currency],cap)
                    cases+=1
        self.assertEqual(cases,432);print('PHASE190_EXACT_CAPS',cases)

    def test_all211_original_gates_and_exact_cooldowns_with_stack_one_sources(self):
        m,g,role=self.mall();base=deepcopy(m.store.state);cases=0
        for n,(k,e)in enumerate(self.entries.items()):
            r=self.rules['items'][k];tid=int(k)
            self.mono[0]+=1;self.seed(m,base,tid)
            before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            for kw in(dict(batch=r['batch_max']+1),dict(action=7),dict(reward=1),dict(indices=(0,),amounts=(1,))):
                raw=request(tick=210000+cases,actor=ACTOR,**(dict(indices=(),amounts=())|kw))
                packets=g.handle_request(0x3e80,raw)
                if packets is not None:self.assertLess(result(packets),0,k)
                self.unchanged(m,before,saved);cases+=1
            if e['item']['min_level']>1:
                role['level']=e['item']['min_level']-1
                packets=g.handle_request(0x3e80,request(tick=210000+cases,actor=ACTOR,indices=(),amounts=()))
                self.assertLess(result(packets),0,k);self.unchanged(m,before,saved);cases+=1;role['level']=200
            self.assertEqual(result(g.handle_request(0x3e80,request(tick=220000+n,actor=ACTOR,indices=(),amounts=()))),0,k)
            if not r['cooldown_ms']:continue
            draft=deepcopy(m.store.state);draft.items=[NormalItem(tid,51,1,7)]
            m.store._commit(draft);m._restore();before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            raw=request(tick=230000+n,actor=ACTOR,indices=(),amounts=())
            self.mono[0]+=r['cooldown_ms']/1000-.0001
            self.assertLess(result(g.handle_request(0x3e80,raw)),0,k);self.unchanged(m,before,saved)
            self.mono[0]+=.000101
            self.assertEqual(result(g.handle_request(0x3e80,raw)),0,k)
        print('PHASE190_GATES',cases,'COOLDOWNS',188)

    def test_all211_full_bags_and_original_maximum_batches(self):
        from gift_simple_rules import unbound_silver_limits
        m,g,role=self.mall();base=deepcopy(m.store.state);full=0;maximum=0
        for n,(k,e)in enumerate(self.entries.items()):
            tid=int(k);r=self.rules['items'][k];self.mono[0]+=1;draft=deepcopy(base)
            slots=allocation_slots(NormalItem(tid,1,1,0),draft.bag_slots)
            draft.items=[NormalItem(tid,500+p,1,p)for p in slots]
            m.store._commit(draft);m._restore()
            raw=request(tick=240000+n,actor=ACTOR,slot=slots[0],indices=(),amounts=())
            self.assertEqual(result(g.handle_request(0x3e80,raw)),0,k)
            self.assertEqual(len(m.store.state.items),len(slots)-1);full+=1
            if r['batch_max']==1:continue
            batch=min(r['batch_max'],self.mall_catalog.policies[int(k)].stack_limit);self.mono[0]+=1
            self.seed(m,base,tid,count=batch);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            allowed=True
            for reward in rewards(e):
                currency,amount=reward['currency'],reward['count']*batch
                cap=next((c['maximum']for c in r.get('wallet_capacity_checks',[])if c['currency']==currency),
                         unbound_silver_limits()[199]if currency=='silver'else MAX_MONEY)
                allowed=allowed and before.wallets.get(currency,0)+amount<=cap
            raw=request(tick=250000+n,actor=ACTOR,batch=batch,indices=(),amounts=())
            packets=g.handle_request(0x3e80,raw)
            if allowed:
                self.assertEqual(result(packets),0,(k,batch,self.events[-3:]))
                self.assertFalse(m.store.state.items)
                for reward in rewards(e):self.assertEqual(m.store.state.wallets[reward['currency']],before.wallets.get(reward['currency'],0)+reward['count']*batch)
            else:self.assertLess(result(packets),0,k);self.unchanged(m,before,saved)
            maximum+=1
        self.assertEqual((full,maximum),(211,130));print('PHASE190_FULL_BAGS',full,'MAX_BATCH',maximum)


class BatchSessions(unittest.TestCase):
    fixture=prior.BatchSessions.fixture
    cold=prior.BatchSessions.cold

    @classmethod
    def setUpClass(cls):cls.entries=original.resources()['items'];cls.rules=load_catalog()

    def test_all211_both_flags_real_uses_money_xiuwei_replay_and_cold(self):
        f,s,m=self.fixture();base=deepcopy(m.store.state);base.items=[];base.equipped=[];cases=0;colds=0
        try:
            for k,e in self.entries.items():
                for flags in(0,1):
                    f.tick+=1;f.mono[0]+=1;r=self.rules['items'][k]
                    batch=3 if min(r['batch_max'],m.catalog.policies[int(k)].stack_limit)>=3 else 1
                    draft=deepcopy(base);draft.items=[NormalItem(int(k),5,batch,7,flags=flags)]
                    m.store._commit(draft);m._restore();before=deepcopy(m.store.state)
                    raw=request(tick=f.tick,actor=f.actor,batch=batch,indices=(),amounts=());nonce=s.gifts.nonce
                    if not flags:
                        saved=m.store.path.read_bytes()
                        with patch('native_purchase_store.os.replace',side_effect=OSError('phase190 real currency transaction')):
                            self.assertLess(result(s.handle_request(0x3e80,raw)),0,k)
                        self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                    packets=s.handle_request(0x3e80,raw);self.assertEqual(result(packets),0,(k,f.case.events[-3:]))
                    self.assertFalse(m.store.state.items)
                    for reward in rewards(e):self.assertEqual(m.store.state.wallets[reward['currency']],before.wallets.get(reward['currency'],0)+reward['count']*batch)
                    self.assertIn(0x6cd,[int.from_bytes(p[4:8],'big')for p in packets])
                    if e['compiler']=='xiuwei':
                        from jingmai_protocol import build_xiuwei_sync
                        self.assertIn(build_xiuwei_sync(m.store.state.wallets['xiuwei']),packets)
                    saved=m.store.path.read_bytes();expected=deepcopy(m.store.state)
                    self.assertEqual(result(s.handle_request(0x3e80,raw)),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(expected,saved));cases+=1
                    if cases%30==0:
                        s,m=self.cold(f,s);colds+=1;self.assertEqual(m.store.state.wallets,expected.wallets)
                        current=s.gifts.nonce;s.gifts.nonce=nonce
                        saved=m.store.path.read_bytes();self.assertEqual(result(s.handle_request(0x3e80,raw)),0);s.gifts.nonce=current
                        self.assertEqual((m.store.state.wallets,m.store.path.read_bytes()),(expected.wallets,saved))
            self.assertEqual((cases,colds),(422,14));print('PHASE190_REAL_USES',cases,'COLD',colds)
        finally:s.close()

    def test_six_parent_reward_chains_reach_real_consumers(self):
        b=read(OUT/'baseline.json');f,s,m=self.fixture();base=deepcopy(m.store.state);base.items=[];base.equipped=[];cases=0
        try:
            for currency,example in b['parent_examples'].items():
                key=example['parent'];r=self.rules['items'][key];option=example['option']
                f.tick+=1;f.mono[0]+=1;draft=deepcopy(base);draft.items=[NormalItem(int(key),5,1,7)]
                m.store._commit(draft);m._restore()
                kw=(dict(indices=(),amounts=())if option is None else dict(indices=(option,),amounts=(1,))if r.get('multi_select')==1 else dict(reward=option,indices=(),amounts=()))
                raw=request(tick=f.tick,actor=f.actor,**kw)
                self.assertEqual(result(s.handle_request(0x3e80,raw)),0,(key,f.case.events[-3:]))
                item=next(i for i in m.store.state.items if i.template_id==int(example['target']));before=deepcopy(m.store.state)
                f.tick+=1;f.mono[0]+=1;child=request(tick=f.tick,actor=f.actor,slot=item.position,indices=(),amounts=())
                self.assertEqual(result(s.handle_request(0x3e80,child)),0,(key,example['target'],f.case.events[-3:]))
                for reward in rewards(self.entries[example['target']]):self.assertEqual(m.store.state.wallets[reward['currency']],before.wallets.get(reward['currency'],0)+reward['count'])
                cases+=1
            expected=deepcopy(m.store.state);s,m=self.cold(f,s);self.assertEqual(m.store.state.wallets,expected.wallets)
            self.assertEqual(cases,6);print('PHASE190_PARENT_CHAINS',cases)
        finally:s.close()
