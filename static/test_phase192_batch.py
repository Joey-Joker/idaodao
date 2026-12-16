"""非商城货币、原容量条件和DATE/GET期限整批验证。"""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import json,re,struct,unittest
from unittest.mock import patch

import currency_consumer_catalog as currency
from gift_catalog import load_catalog
from native_item_lifetime import initial_fields,activate,rules as lifetimes
from native_items import NormalItem,build_used
from native_purchase_store import MAX_MONEY
from static import test_phase188_batch as prior
from static import test_phase114_batch as common
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase192_currency_batch_20261205'
ACTOR=prior.ACTOR
read=lambda p:json.loads(p.read_bytes())
canonical=lambda v:json.dumps(v,ensure_ascii=False,sort_keys=True)
MONEY={0:'silver',1:'bound_silver',2:'bound_points',3:'score',6:'native_money_6',9:'tiankui',11:'native_money_11',
       12:'native_money_12',13:'shenbing_soul',15:'qingmei_tokens',16:'native_money_16',17:'martial_tokens',
       19:'langwen_smelt_points',21:'villa_shells',23:'partner_tokens',35:'native_money_35'}
CALL=re.compile('LuaAddActorMoney[(] *([0-9]+) *, *([0-9]+)(?: *[*] *GetItemBatchUseCount[(][)])? *(?:, *(?:true|false))? *[)]')


def entries(b):
    return {str(k):currency.resources()['items'][str(k)]for k in b['source_ids']}


def rewards(e):
    script=e['item']['other_effect']
    if e['compiler']=='xiuwei':
        return [dict(currency='xiuwei',count=int(script.split('(')[1].split('*')[0].split(')')[0]))]
    return [dict(currency=MONEY[int(m[1])],count=int(m[2]))for m in CALL.finditer(script)]


def presentation(e,wall):
    from native_system_chat import build_system_chat
    from skill_protocol import response
    return [response(0xbe3,struct.pack('>I',p['id']))if p['kind']=='read_text'else
            build_system_chat(p['text'],server_time=int(wall))for p in e.get('presentation',[])]


class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    mall=prior.BatchRules.mall
    unchanged=prior.BatchRules.unchanged

    @classmethod
    def setUpClass(cls):
        from native_mall_catalog import MallCatalog
        cls.baseline=read(OUT/'baseline.json');cls.rules=load_catalog()
        cls.entries=entries(cls.baseline);cls.mall_catalog=MallCatalog()

    def seed(self,m,base,tid,flags=0,*,count=1):
        expiry,duration=initial_fields(tid,self.wall[0])
        item=NormalItem(tid,5,count,7,flags=flags,expire_time=expiry,expire_duration=duration)
        draft=deepcopy(base);draft.items=[item];m.store._commit(draft);m._restore();return item

    def test_full_original_records_all_prior_rules_and_original_lifetimes(self):
        b=self.baseline;expected=read(OUT/'expected_rules.json');n=len(self.entries)
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(6656+n,965))
        self.assertEqual(len(currency.resources()['items']),285+n)
        self.assertEqual(set(self.rules['items'])-b['before_rule_hashes'].keys(),set(self.entries))
        self.assertEqual(set(self.rules['unsupported']),set(b['before_pending_ids']))
        for k,h in b['before_rule_hashes'].items():
            self.assertEqual(sha256(canonical(json.loads(json.dumps(self.rules['items'][k]))).encode()).hexdigest(),h,k)
        self.assertEqual(lifetimes(),b['prior_lifetimes']|currency.resources()['lifetimes'])
        self.assertEqual({k:currency.resources()['items'][k]for k in b['previous_currency_entries']},b['previous_currency_entries'])
        records=read(OUT/'original_records.json');raw=(ROOT/'static/mall/general_item_resources_20261112/ItemTable_Retail_plain.bin').read_bytes()
        for k,e in self.entries.items():
            r=self.rules['items'][k];self.assertEqual(r,expected[k],k);v=records[k]
            self.assertEqual(len(v['row']),233);self.assertEqual(sha256(raw[v['offset']:v['offset']+v['size']]).hexdigest(),v['sha256'])
            self.assertEqual(r['script'],e['item']['other_effect']);self.assertEqual(r.get('condition',''),e['item']['condition'])
            self.assertEqual(r['wallet_grants'],rewards(e));self.assertFalse(r['grants']);self.assertEqual(e['policy']['count_limit_id'],0)
            self.assertFalse(any(v['row']['nGCDGroupIDArray']));self.assertFalse(any(v['row']['fGCDLengthArray']))
            self.assertTrue(all(f in(0.0,1.0)for f in v['row']['fGCDFactorArray']))
            self.assertEqual(r.get('presentation',[]),e.get('presentation',[]))
            for check in e.get('capacity_checks',[]):self.assertIn(check,r['wallet_capacity_checks'])
        remaining=read(OUT/'remaining_currency_sources.json')
        self.assertEqual(len(remaining)+n,193);self.assertFalse(set(remaining)&self.rules['items'].keys())
        print('PHASE192_SOURCES',n,'LIFETIMES',dict(Counter(v['expire_type']for v in currency.resources()['lifetimes'].values())))

    def test_all_sources_both_flags_default_single_multi_atomic_retry_hot_and_cold(self):
        m,g,role=self.mall();base=deepcopy(m.store.state);cases=0
        for k,e in self.entries.items():
            r=self.rules['items'][k];stack=self.mall_catalog.policies[int(k)].stack_limit
            batches=(0,1,3)if min(stack,r.get('batch_max',1))>=3 else(0,1)
            for flags in(0,1):
                for batch in batches:
                    self.mono[0]+=1;item=self.seed(m,base,int(k),flags,count=min(max(2,batch),stack))
                    raw=request(tick=192000+cases,actor=ACTOR,batch=batch,indices=(),amounts=())
                    expected=common.expected_gift(m,g,r,item,raw,batch or 1,[],rewards(e))
                    before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    with patch('native_purchase_store.os.replace',side_effect=OSError('phase192 full transaction')):
                        failed=g.handle_request(0x3e80,raw);self.assertLess(result(failed),0,k)
                    self.unchanged(m,before,saved)
                    for packet in presentation(e,self.wall[0]):self.assertNotIn(packet,failed)
                    packets=g.handle_request(0x3e80,raw);self.assertEqual(result(packets),0,(k,self.events[-3:]))
                    self.assertEqual(m.store.state,expected,k)
                    self.assertIn(build_used(int(k),batch or 1,int(bool(flags)or r['binding']in(1,2))),packets)
                    self.assertIn(m.money(),packets)
                    for reward in rewards(e):
                        if reward['currency']=='xiuwei':
                            from jingmai_protocol import build_xiuwei_sync
                            self.assertIn(build_xiuwei_sync(expected.wallets['xiuwei']),packets)
                        else:
                            slot=next(t for t,name in MONEY.items()if name==reward['currency'])
                            self.assertEqual(struct.unpack_from('>Q',m.money(),20+slot*8)[0],expected.wallets[reward['currency']])
                    for packet in presentation(e,self.wall[0]):self.assertIn(packet,packets)
                    saved=m.store.path.read_bytes();packets=g.handle_request(0x3e80,raw)
                    self.assertEqual(result(packets),0);self.unchanged(m,expected,saved)
                    for packet in presentation(e,self.wall[0]):self.assertIn(packet,packets)
                    cold,h,_=self.mall();self.assertEqual(cold.store.state,expected,k)
                    packets=h.handle_request(0x3e80,raw);self.assertEqual(result(packets),0);self.unchanged(cold,expected,saved)
                    for packet in presentation(e,self.wall[0]):self.assertIn(packet,packets)
                    m,g=cold,h;cases+=1
        want=sum(2*(3 if min(self.mall_catalog.policies[int(k)].stack_limit,self.rules['items'][k].get('batch_max',1))>=3 else 2)for k in self.entries)
        self.assertEqual(cases,want);print('PHASE192_ATOMIC_RETRY_HOT_COLD',cases)

    def test_wallet_exact_capacity_batch_required_notices_and_source_cooldowns(self):
        from gift_simple_rules import unbound_silver_limits
        from native_system_chat import build_system_chat
        m,g,role=self.mall();base=deepcopy(m.store.state);caps=0;cooldowns=0;notices=0;max_batches=0;over_batches=0
        for n,(k,e)in enumerate(self.entries.items()):
            r=self.rules['items'][k];amounts=Counter()
            for reward in rewards(e):amounts[reward['currency']]+=reward['count']
            checks={c['currency']:c for c in r.get('wallet_capacity_checks',[])}
            batches=(1,3)if min(self.mall_catalog.policies[int(k)].stack_limit,r['batch_max'])>=3 else(1,)
            for batch in batches:
                for name,amount in amounts.items():
                    check=checks.get(name);cap=(check['maximum']if check else unbound_silver_limits()[199]if name=='silver'else MAX_MONEY)
                    required=max(amount,check['required']if check else 0)*batch
                    for over in(1,0):
                        self.mono[0]+=1;draft=deepcopy(base);draft.wallets[name]=cap-required+over
                        self.seed(m,draft,int(k),count=batch);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                        packets=g.handle_request(0x3e80,request(tick=194000+caps,actor=ACTOR,batch=batch,indices=(),amounts=()))
                        if over:
                            self.assertLess(result(packets),0,k);self.unchanged(m,before,saved)
                            if check and check.get('notice'):
                                self.assertIn(build_system_chat(check['notice'],server_time=int(self.wall[0])),packets);notices+=1
                        else:
                            self.assertEqual(result(packets),0,(k,batch,name,self.events[-3:]))
                            self.assertEqual(m.store.state.wallets[name],cap-required+amount*batch)
                        caps+=1
            if 'capacity_checks'in e:
                source_max=min(self.mall_catalog.policies[int(k)].stack_limit,r['batch_max'])
                largest=min(source_max,*(c['maximum']//max(c['required'],amounts[c['currency']])for c in e['capacity_checks']))
                self.assertGreaterEqual(largest,1,k);zero=deepcopy(base)
                for name in amounts:zero.wallets[name]=0
                self.mono[0]+=1;self.seed(m,zero,int(k),count=largest)
                self.assertEqual(result(g.handle_request(0x3e80,request(tick=195000+max_batches,actor=ACTOR,batch=largest,indices=(),amounts=()))),0,k)
                for name,amount in amounts.items():self.assertEqual(m.store.state.wallets[name],amount*largest)
                max_batches+=1
                if source_max>largest:
                    self.mono[0]+=1;self.seed(m,zero,int(k),count=source_max);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    self.assertLess(result(g.handle_request(0x3e80,request(tick=195500+over_batches,actor=ACTOR,batch=source_max,indices=(),amounts=()))),0,k)
                    self.unchanged(m,before,saved);over_batches+=1
            self.mono[0]+=1;self.seed(m,base,int(k))
            self.assertEqual(result(g.handle_request(0x3e80,request(tick=196000+n,actor=ACTOR,indices=(),amounts=()))),0,k)
            if not r['cooldown_ms']:continue
            draft=deepcopy(m.store.state);expiry,duration=initial_fields(int(k),self.wall[0])
            draft.items=[NormalItem(int(k),51,1,7,expire_time=expiry,expire_duration=duration)]
            m.store._commit(draft);m._restore();before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            raw=request(tick=197000+n,actor=ACTOR,indices=(),amounts=());self.mono[0]+=r['cooldown_ms']/1000-.0001
            self.assertLess(result(g.handle_request(0x3e80,raw)),0,k);self.unchanged(m,before,saved);self.mono[0]+=.000101
            self.assertEqual(result(g.handle_request(0x3e80,raw)),0,k);cooldowns+=1
        self.assertEqual(max_batches,len(self.baseline['capacity_source_ids']))
        print('PHASE192_CAPS',caps,'NOTICES',notices,'CD',cooldowns,'MAX_BATCHES',max_batches,'OVER_BATCHES',over_batches)

    def test_source_levels_batch_action_and_target_gates(self):
        m,g,role=self.mall();base=deepcopy(m.store.state);cases=0
        for k,e in self.entries.items():
            r=self.rules['items'][k];self.mono[0]+=1;self.seed(m,base,int(k))
            before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            for kw in(dict(batch=r['batch_max']+1),dict(action=7),dict(reward=1),dict(indices=(0,),amounts=(1,))):
                packets=g.handle_request(0x3e80,request(tick=198000+cases,actor=ACTOR,**(dict(indices=(),amounts=())|kw)))
                if packets is not None:self.assertLess(result(packets),0,k)
                self.unchanged(m,before,saved);cases+=1
            if e['item']['min_level']>1:
                role['level']=e['item']['min_level']-1
                self.assertLess(result(g.handle_request(0x3e80,request(tick=199000+cases,actor=ACTOR,indices=(),amounts=()))),0,k)
                self.unchanged(m,before,saved);role['level']=200;cases+=1
        self.assertGreaterEqual(cases,4*len(self.entries));print('PHASE192_GATES',cases)

    def test_all_date_get_initial_fields_missing_birth_and_exact_expiry_cold(self):
        m,g,role=self.mall();base=deepcopy(m.store.state);start=self.wall[0];cases=0;missing=0
        timed=currency.resources()['lifetimes']
        for k,p in timed.items():
            tid=int(k);expected=(0,0)if p['expire_type']==1 else(int(start)+p['expire_duration'],0)
            self.assertEqual(initial_fields(tid,start),expected,k)
            blank=NormalItem(tid,5,1,7)
            if p['expire_type']==2:
                with self.assertRaisesRegex(ValueError,'legacy_get_birth_time_missing'):activate(blank,start)
                self.mono[0]+=1;draft=deepcopy(base);draft.items=[blank];m.store._commit(draft);m._restore()
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                self.assertLess(result(g.handle_request(0x3e80,request(tick=200000+missing,actor=ACTOR,indices=(),amounts=()))),0,k)
                self.unchanged(m,before,saved);missing+=1
            else:self.assertEqual(activate(blank,start),blank)
            for edge in(-1,0,1):
                self.mono[0]+=1;self.wall[0]=start;item=self.seed(m,base,tid)
                deadline=int(start)+5;draft=deepcopy(m.store.state);draft.items=[replace(item,expire_time=deadline,expire_duration=0)]
                m.store._commit(draft);m._restore();m,g,role=self.mall();self.assertEqual(m.store.state.items,draft.items)
                self.wall[0]=deadline+edge;before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                packets=g.handle_request(0x3e80,request(tick=201000+cases,actor=ACTOR,indices=(),amounts=()))
                if edge<0:self.assertEqual(result(packets),0,(k,self.events[-3:]))
                else:self.assertLess(result(packets),0,k);self.unchanged(m,before,saved)
                cases+=1
        self.wall[0]=start;self.assertEqual(cases,3*len(timed));print('PHASE192_EXACT_LIFETIMES',cases,'MISSING_GET_BIRTH',missing)


class BatchSessions(unittest.TestCase):
    fixture=prior.BatchSessions.fixture
    cold=prior.BatchSessions.cold

    @classmethod
    def setUpClass(cls):
        cls.baseline=read(OUT/'baseline.json');cls.entries=entries(cls.baseline);cls.rules=load_catalog()

    def test_all_sources_both_flags_real_use_presentation_rollback_replay_and_cold(self):
        f,s,m=self.fixture();base=deepcopy(m.store.state);base.items=[];base.equipped=[];cases=0;colds=0;shown=0
        try:
            for k,e in self.entries.items():
                for flags in(0,1):
                    f.tick+=1;f.mono[0]+=1;r=self.rules['items'][k]
                    batch=3 if min(r['batch_max'],m.catalog.policies[int(k)].stack_limit)>=3 else 1
                    expiry,duration=initial_fields(int(k),f.wall[0]);draft=deepcopy(base)
                    draft.items=[NormalItem(int(k),5,batch,7,flags=flags,expire_time=expiry,expire_duration=duration)]
                    m.store._commit(draft);m._restore();before=deepcopy(m.store.state);saved=m.store.path.read_bytes()
                    raw=request(tick=f.tick,actor=f.actor,batch=batch,indices=(),amounts=());nonce=s.gifts.nonce
                    if not flags:
                        with patch('native_purchase_store.os.replace',side_effect=OSError('phase192 real use')):
                            failed=s.handle_request(0x3e80,raw);self.assertLess(result(failed),0,k)
                        self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                        for packet in presentation(e,f.wall[0]):self.assertNotIn(packet,failed)
                    packets=s.handle_request(0x3e80,raw);self.assertEqual(result(packets),0,(k,f.case.events[-3:]));self.assertFalse(m.store.state.items)
                    for reward in rewards(e):self.assertEqual(m.store.state.wallets[reward['currency']],before.wallets.get(reward['currency'],0)+reward['count']*batch)
                    for packet in presentation(e,f.wall[0]):self.assertIn(packet,packets);shown+=1
                    expected=deepcopy(m.store.state);saved=m.store.path.read_bytes();packets=s.handle_request(0x3e80,raw)
                    self.assertEqual(result(packets),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(expected,saved))
                    for packet in presentation(e,f.wall[0]):self.assertIn(packet,packets)
                    cases+=1
                    if cases%10==0:
                        s,m=self.cold(f,s);colds+=1;self.assertEqual(m.store.state.wallets,expected.wallets)
                        current=s.gifts.nonce;s.gifts.nonce=nonce;saved=m.store.path.read_bytes()
                        packets=s.handle_request(0x3e80,raw);self.assertEqual(result(packets),0);s.gifts.nonce=current;self.assertEqual(m.store.path.read_bytes(),saved)
                        for packet in presentation(e,f.wall[0]):self.assertIn(packet,packets)
            self.assertEqual(cases,2*len(self.entries));self.assertEqual(shown,2*sum(len(e.get('presentation',[]))for e in self.entries.values()))
            print('PHASE192_REAL_USES',cases,'COLD',colds,'PRESENTATION',shown)
        finally:s.close()
