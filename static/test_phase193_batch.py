"""非商城随机货币、双钱包、宋钱周利润及日历周限整批验证。"""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from datetime import datetime,timedelta,timezone
from hashlib import sha256
from pathlib import Path
import json,re,struct,unittest
from unittest.mock import Mock,call,patch

import currency_consumer_catalog as currency
from gift_catalog import load_catalog
from gift_weighted_rules import draw_weighted
from native_item_lifetime import initial_fields,activate,rules as lifetimes
from native_items import NormalItem,build_used
from native_purchase_store import MAX_MONEY
from native_system_chat import build_system_chat
from static import test_phase188_batch as prior
from static import test_phase167_batch as limited
from static import test_phase114_batch as common
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase193_mixed_consumers_batch_20261205'
ACTOR=prior.ACTOR
read=lambda p:json.loads(p.read_bytes())
canonical=lambda v:json.dumps(v,ensure_ascii=False,sort_keys=True)
MONEY={1:'bound_silver',11:'native_money_11',13:'shenbing_soul',19:'langwen_smelt_points'}
CALL=re.compile('LuaAddActorMoney[(] *([0-9]+) *, *([0-9]+)(?: *[*] *GetItemBatchUseCount[(][)])? *(?:, *(?:true|false))? *[)]')
ZONE=timezone(timedelta(hours=8))


def original_draw(entry,ticket):
    script=entry['item']['other_effect'];prefix,body=script.split('local a = LuaRandomInt(',1)
    size_text,body=body.split(')',1);size=int(size_text)
    fixed=[dict(currency=MONEY[int(m[1])],count=int(m[2]))for m in CALL.finditer(prefix)]
    for threshold,amount in re.findall('a<=([0-9]+) then LuaAddActorMoney[(]1,([0-9]+)[)]',body):
        if ticket<=int(threshold):return size,fixed,[dict(currency='bound_silver',count=int(amount))]
    return size,fixed,[]


def tickets(entry):
    if entry['compiler']!='literal_wallet':return [None]
    script=entry['item']['other_effect'];size=int(script.split('LuaRandomInt(')[1].split(')')[0]);start=0;values=[]
    for threshold in re.findall('a<=([0-9]+)',script):
        end=min(size-1,int(threshold));values.extend((start,end));start=end+1
    if start<size:values.extend((start,size-1))
    return sorted(set(values))


def rewards(entry,ticket=None):
    if ticket is not None:
        _,fixed,drawn=original_draw(entry,ticket);return fixed+drawn
    return [dict(currency=MONEY[int(m[1])],count=int(m[2]))for m in CALL.finditer(entry['item']['other_effect'])]


def expected_profit(before,wall,amount):
    old=before or dict(total=0,weekly=0,updated=int(wall))
    def monday(stamp):
        local=datetime.fromtimestamp(stamp,ZONE);return (local-timedelta(days=local.weekday())).date()
    weekly=old['weekly']if monday(old['updated'])==monday(wall)else 0
    return dict(total=old['total']+amount,weekly=weekly+amount,updated=int(wall))


class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    mall=prior.BatchRules.mall
    unchanged=prior.BatchRules.unchanged

    @classmethod
    def setUpClass(cls):
        from native_mall_catalog import MallCatalog
        cls.baseline=read(OUT/'baseline.json');cls.rules=load_catalog();cls.mall_catalog=MallCatalog()
        cls.entries={str(k):currency.resources()['items'][str(k)]for k in cls.baseline['source_ids']}

    def seed(self,m,base,tid,flags=0,*,count=1):
        expiry,duration=initial_fields(tid,self.wall[0]);draft=deepcopy(base)
        item=NormalItem(tid,5,count,7,flags=flags,expire_time=expiry,expire_duration=duration)
        draft.items=[item];m.store._commit(draft);m._restore();return item

    def test_original20_sources_all6774_prior_rules_resources_and_lifetimes(self):
        b=self.baseline;expected=read(OUT/'expected_rules.json');records=read(OUT/'original_records.json')
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(6794,965))
        self.assertEqual(len(currency.resources()['items']),423)
        self.assertEqual(set(self.rules['items'])-b['before_rule_hashes'].keys(),set(self.entries))
        self.assertEqual(self.rules['unsupported'],read(OUT/'catalog_before.json')['unsupported'])
        for key,h in b['before_rule_hashes'].items():
            self.assertEqual(sha256(canonical(json.loads(json.dumps(self.rules['items'][key]))).encode()).hexdigest(),h,key)
        self.assertEqual({k:currency.resources()['items'][k]for k in b['previous_currency_entries']},b['previous_currency_entries'])
        self.assertEqual(lifetimes(),b['prior_lifetimes']|currency.resources()['lifetimes'])
        raw=(ROOT/'static/mall/general_item_resources_20261112/ItemTable_Retail_plain.bin').read_bytes()
        for k,e in self.entries.items():
            r=self.rules['items'][k];self.assertEqual(r,expected[k],k);v=records[k]
            self.assertEqual(len(v['row']),233);self.assertEqual(sha256(raw[v['offset']:v['offset']+v['size']]).hexdigest(),v['sha256'])
            self.assertEqual(r['script'],e['item']['other_effect']);self.assertEqual(r.get('condition',''),e['item']['condition'])
            self.assertFalse(r['grants']);self.assertFalse(any(v['row']['nGCDGroupIDArray']));self.assertFalse(any(v['row']['fGCDLengthArray']))
            if 'item_use_limit'in r:
                limit=r['item_use_limit'];self.assertEqual(e['policy']['count_limit_id'],limit['id'])
                self.assertEqual(tuple(limit[f]for f in('id','day_limit','week_limit','day_hour','day_minute','week_day','week_hour','week_minute')),struct.unpack('<8i',bytes.fromhex(limit['raw'])))
                self.assertEqual((limit['day_limit'],limit['week_limit'],limit['week_day'],limit['week_hour'],limit['week_minute']),(-1,1,0,8,0))
            else:self.assertEqual(e['policy']['count_limit_id'],0)
        remaining=read(OUT/'remaining_currency_sources.json');self.assertEqual(len(remaining),58);self.assertFalse(set(remaining)&self.rules['items'].keys())
        self.assertEqual((len(self.entries),len(records)),(20,20))
        print('PHASE193_SOURCES',len(self.entries),'REMAINING_CURRENCY',len(remaining))

    def test_all11500_literal_tickets_original_thresholds_opt_in_and_catalog_immutable(self):
        cases=0;counts={}
        for k,e in self.entries.items():
            if e['compiler']!='literal_wallet':continue
            rule=self.rules['items'][k];before=deepcopy(rule);size,_,_=original_draw(e,0);hist=Counter()
            random=Mock(side_effect=AssertionError('opt-in rejection must not draw'))
            with self.assertRaisesRegex(ValueError,'require include_wallets'):draw_weighted(rule,1,{},random)
            random.assert_not_called()
            for ticket in range(size):
                _,fixed,drawn=original_draw(e,ticket);random=Mock(return_value=ticket);progress={}
                planned,outcomes,wallets=draw_weighted(rule,1,progress,random,include_wallets=True)
                self.assertEqual(planned,[]);self.assertEqual(wallets,drawn,(k,ticket));self.assertEqual(progress,{})
                self.assertEqual(outcomes,[dict(control_id=0,drop_id=0,reward_id=0)]);random.assert_called_once_with(size)
                hist[sum(g['count']for g in drawn)]+=1
                if wallets:wallets[0]['count']=-1
                cases+=1
            self.assertEqual(rule,before);counts[k]=dict(hist)
            self.assertEqual([{a:v for a,v in g.items()if a!='batch_scaled'}for g in rule['wallet_grants']],fixed)
        self.assertEqual(cases,11500)
        old=self.rules['items']['40102066']if '40102066'in self.rules['items']else next(v for v in self.rules['items'].values()if v.get('weighted_draws')and not any(c.get('wallet_grants')for d in v['weighted_draws']for c in d['choices']))
        self.assertEqual(len(draw_weighted(old,1,{},Mock(return_value=0))),2)
        self.assertEqual(len(draw_weighted(old,1,{},Mock(return_value=0),include_wallets=True)),3)
        print('PHASE193_ALL_TICKETS',cases,'ORIGINAL_HISTOGRAMS',counts)

    def test_all_sources_all_random_intervals_both_flags_atomic_retry_hot_cold_wire(self):
        m,g,role=self.mall();g.island_profit_limit=lambda:10**10;base=deepcopy(m.store.state);cases=0
        for k,e in self.entries.items():
            rule=self.rules['items'][k];stack=self.mall_catalog.policies[int(k)].stack_limit
            batches=(0,1,3)if min(stack,rule['batch_max'])>=3 else(0,1)
            for ticket in tickets(e):
                for flags in(0,1):
                    for batch in batches:
                        self.mono[0]+=1;item=self.seed(m,base,int(k),flags,count=min(max(2,batch),stack))
                        raw=request(tick=193000+cases,actor=ACTOR,batch=batch,indices=(),amounts=());amount=batch or 1
                        wallet=rewards(e,ticket);expected=limited.expected_gift(m,g,rule,item,raw,amount,[],wallet)
                        if 'island_profit'in rule:expected.island_profit=expected_profit(base.island_profit,self.wall[0],rule['island_profit']*amount)
                        before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                        g.randbelow=Mock(return_value=ticket)if ticket is not None else Mock(side_effect=AssertionError('nonrandom source drew'))
                        with patch('native_purchase_store.os.replace',side_effect=OSError('phase193 atomic'))as failed:
                            self.assertLess(result(g.handle_request(0x3e80,raw)),0,k)
                        self.assertTrue(failed.called);self.unchanged(m,before,saved)
                        if ticket is not None:g.randbelow.assert_called_once_with(original_draw(e,ticket)[0]);g.randbelow.reset_mock()
                        packets=g.handle_request(0x3e80,raw);self.assertEqual(result(packets),0,(k,ticket,self.events[-3:]));self.assertEqual(m.store.state,expected,(k,ticket))
                        if ticket is not None:g.randbelow.assert_called_once_with(original_draw(e,ticket)[0])
                        else:g.randbelow.assert_not_called()
                        self.assertIn(build_used(int(k),amount,int(bool(flags)or rule['binding']in(1,2))),packets);self.assertIn(m.money(),packets)
                        for reward in wallet:
                            slot=next(t for t,name in MONEY.items()if name==reward['currency'])
                            self.assertEqual(struct.unpack_from('>Q',m.money(),20+slot*8)[0],expected.wallets[reward['currency']])
                        saved=m.store.path.read_bytes();g.randbelow=Mock(side_effect=AssertionError('hot replay drew'))
                        self.assertIn(m.money(),g.handle_request(0x3e80,raw));self.unchanged(m,expected,saved)
                        cold,h,_=self.mall();h.island_profit_limit=lambda:10**10;h.randbelow=Mock(side_effect=AssertionError('cold replay drew'))
                        self.assertEqual(cold.store.state,expected);packets=h.handle_request(0x3e80,raw)
                        self.assertEqual(result(packets),0);self.assertIn(cold.money(),packets);self.unchanged(cold,expected,saved)
                        m,g=cold,h;cases+=1
        self.assertEqual(cases,sum(len(tickets(e))*2*(3 if min(self.mall_catalog.policies[int(k)].stack_limit,self.rules['items'][k]['batch_max'])>=3 else 2)for k,e in self.entries.items()))
        print('PHASE193_ATOMIC_HOT_COLD',cases)

    def test_all_random_outcomes_dual_wallet_exact_capacity_and_over_one(self):
        m,g,role=self.mall();g.island_profit_limit=lambda:10**10;base=deepcopy(m.store.state);cases=0
        for k,e in self.entries.items():
            rule=self.rules['items'][k];checks={c['currency']:c for c in rule.get('wallet_capacity_checks',[])}
            batches=(1,3)if min(rule['batch_max'],self.mall_catalog.policies[int(k)].stack_limit)>=3 else(1,)
            for ticket in tickets(e):
                amounts=Counter()
                for reward in rewards(e,ticket):amounts[reward['currency']]+=reward['count']
                for batch in batches:
                    for name,amount in amounts.items():
                        check=checks.get(name);cap=check['maximum']if check else MAX_MONEY
                        required=max(amount,check['required']if check else 0)*batch
                        for over in(1,0):
                            self.mono[0]+=1;draft=deepcopy(base);draft.wallets[name]=cap-required+over;self.seed(m,draft,int(k),count=batch)
                            before,saved=deepcopy(m.store.state),m.store.path.read_bytes();g.randbelow=Mock(return_value=ticket)
                            packets=g.handle_request(0x3e80,request(tick=194000+cases,actor=ACTOR,batch=batch,indices=(),amounts=()))
                            if over:self.assertLess(result(packets),0,(k,ticket,name));self.unchanged(m,before,saved)
                            else:
                                self.assertEqual(result(packets),0,(k,ticket,name,self.events[-3:]));self.assertEqual(m.store.state.wallets[name],cap-required+amount*batch)
                            cases+=1
        print('PHASE193_CAPACITY_BOUNDARIES',cases)

    def test_two_profit_sources_flags_batch_exact_week_cap_rollover_and_missing_context(self):
        import island_profit_state
        m,g,role=self.mall();base=deepcopy(m.store.state);start=self.wall[0];cases=0
        for k,e in self.entries.items():
            rule=self.rules['items'][k]
            if 'island_profit'not in rule:continue
            for flags in(0,1):
                for batch in(1,3):
                    amount=rule['island_profit']*batch
                    for offset in(1,0):
                        self.mono[0]+=1;self.seed(m,base,int(k),flags,count=batch);g.island_profit_limit=lambda a=amount,o=offset:a-o
                        before,saved=deepcopy(m.store.state),m.store.path.read_bytes();raw=request(tick=195000+cases,actor=ACTOR,batch=batch,indices=(),amounts=())
                        packets=g.handle_request(0x3e80,raw)
                        if offset:
                            self.assertLess(result(packets),0);self.unchanged(m,before,saved)
                            self.assertIn(build_system_chat('本周宋钱利润不足无法使用。',server_time=int(self.wall[0])),packets)
                        else:
                            self.assertEqual(result(packets),0,(k,self.events[-3:]));self.assertEqual(m.store.state.island_profit,dict(total=amount,weekly=amount,updated=int(self.wall[0])))
                        cases+=1
                    self.mono[0]+=1;g.island_profit_limit=lambda:10**10;draft=deepcopy(base)
                    check=next(c for c in rule['wallet_capacity_checks']if c['currency']=='native_money_11')
                    draft.wallets['native_money_11']=check['maximum']-amount+1;self.seed(m,draft,int(k),flags,count=batch)
                    before,saved=deepcopy(m.store.state),m.store.path.read_bytes();packets=g.handle_request(0x3e80,request(tick=195100+cases,actor=ACTOR,batch=batch,indices=(),amounts=()))
                    self.assertLess(result(packets),0);self.unchanged(m,before,saved)
                    self.assertIn(build_system_chat(island_profit_state.BALANCE_LIMIT_NOTICE,server_time=int(self.wall[0])),packets);cases+=1
            self.mono[0]+=1;self.seed(m,base,int(k));g.island_profit_limit=None
            before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            self.assertLess(result(g.handle_request(0x3e80,request(tick=195300+cases,actor=ACTOR,indices=(),amounts=()))),0);self.unchanged(m,before,saved);cases+=1
            reset=datetime(2026,12,7,0,0,tzinfo=ZONE).timestamp();self.wall[0]=reset;self.mono[0]+=1
            draft=deepcopy(base);draft.island_profit=dict(total=100000,weekly=100000,updated=int(reset)-1)
            self.seed(m,draft,int(k),count=3);g.island_profit_limit=lambda:3*rule['island_profit']
            raw=request(tick=195400+cases,actor=ACTOR,batch=3,indices=(),amounts=())
            self.assertEqual(result(g.handle_request(0x3e80,raw)),0);self.assertEqual(m.store.state.island_profit,dict(total=100000+3*rule['island_profit'],weekly=3*rule['island_profit'],updated=int(reset)));cases+=1
            self.wall[0]=start
        self.assertEqual(cases,28);print('PHASE193_PROFIT_BOUNDARIES',cases)

    def test_calendar_every_weekday_exact_deadline_missing_birth_week_cap_and_next_week(self):
        m,g,role=self.mall();base=deepcopy(m.store.state);start=self.wall[0];calendars=currency.resources()['calendar_lifetimes'];boundaries=0;limits=0
        for k,entry in calendars.items():
            tid=int(k);rule=self.rules['items'][k];limit=rule['item_use_limit'];lid=str(limit['id'])
            for day in range(7):
                for hour in(0,8,12,23):
                    now=datetime(2026,12,7+day,hour,tzinfo=ZONE);wanted=now.replace(hour=8)+timedelta(days=(-now.weekday())%7)
                    if wanted<=now:wanted+=timedelta(days=7)
                    self.assertEqual(initial_fields(tid,now.timestamp()),(int(wanted.timestamp()),0));boundaries+=1
            deadline=int(datetime(2026,12,7,8,tzinfo=ZONE).timestamp());self.assertEqual(initial_fields(tid,deadline-1),(deadline,0));self.assertEqual(initial_fields(tid,deadline),(deadline+604800,0))
            for edge in(-1,0,1):
                self.wall[0]=deadline+edge;self.mono[0]+=1;draft=deepcopy(base);draft.items=[NormalItem(tid,5,1,7,expire_time=deadline)]
                m.store._commit(draft);m._restore();m,g,role=self.mall();before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                packets=g.handle_request(0x3e80,request(tick=196000+boundaries,actor=ACTOR,indices=(),amounts=()))
                if edge<0:self.assertEqual(result(packets),0,(k,self.events[-3:]))
                else:self.assertLess(result(packets),0);self.unchanged(m,before,saved)
                boundaries+=1
            self.wall[0]=deadline-1;self.mono[0]+=1;blank=NormalItem(tid,5,1,7)
            with self.assertRaisesRegex(ValueError,'legacy_calendar_birth_time_missing'):activate(blank,self.wall[0])
            draft=deepcopy(base);draft.items=[blank];m.store._commit(draft);m._restore();before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            self.assertLess(result(g.handle_request(0x3e80,request(tick=196100+boundaries,actor=ACTOR,indices=(),amounts=()))),0);self.unchanged(m,before,saved);boundaries+=1
            for flags in(0,1):
                self.wall[0]=deadline-10;self.mono[0]+=1;self.seed(m,base,tid,flags,count=2);raw=request(tick=196200+limits,actor=ACTOR,indices=(),amounts=())
                self.assertEqual(result(g.handle_request(0x3e80,raw)),0);self.assertEqual(m.store.state.identity['activities']['vitality_items']['counts'][lid]['week_count'],1)
                self.mono[0]+=1;before,saved=deepcopy(m.store.state),m.store.path.read_bytes();second=request(tick=196300+limits,actor=ACTOR,indices=(),amounts=())
                self.assertLess(result(g.handle_request(0x3e80,second)),0);self.unchanged(m,before,saved)
                cold,h,role=self.mall();self.assertEqual(result(h.handle_request(0x3e80,raw)),0);self.unchanged(cold,before,saved)
                self.wall[0]=deadline;self.mono[0]+=1;self.assertLess(result(h.handle_request(0x3e80,second)),0);self.unchanged(cold,before,saved)
                draft=deepcopy(cold.store.state);expiry,duration=initial_fields(tid,self.wall[0]);draft.items=[replace(draft.items[0],expire_time=expiry,expire_duration=duration)]
                cold.store._commit(draft);cold._restore();before,saved=deepcopy(cold.store.state),cold.store.path.read_bytes()
                with patch('native_purchase_store.os.replace',side_effect=OSError('phase193 week rollover'))as failed:self.assertLess(result(h.handle_request(0x3e80,second)),0)
                self.assertTrue(failed.called);self.unchanged(cold,before,saved);self.assertEqual(result(h.handle_request(0x3e80,second)),0)
                self.assertEqual(cold.store.state.identity['activities']['vitality_items']['counts'][lid]['week_count'],1);m,g=cold,h;limits+=1
        self.wall[0]=start;self.assertEqual((boundaries,limits),(64,4));print('PHASE193_CALENDAR_BOUNDARIES',boundaries,'WEEKLY_CAP_ROLLOVER',limits)

    def test_all_source_request_levels_and_exact_individual_cooldowns(self):
        m,g,role=self.mall();g.island_profit_limit=lambda:10**10;base=deepcopy(m.store.state);gates=0;cooldowns=0
        for n,(k,e)in enumerate(self.entries.items()):
            rule=self.rules['items'][k];self.mono[0]+=1;self.seed(m,base,int(k));before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            g.randbelow=Mock(side_effect=AssertionError('invalid request drew'))
            for kw in(dict(batch=rule['batch_max']+1),dict(action=7),dict(reward=1),dict(indices=(0,),amounts=(1,))):
                packets=g.handle_request(0x3e80,request(tick=197000+gates,actor=ACTOR,**(dict(indices=(),amounts=())|kw)))
                if packets is not None:self.assertLess(result(packets),0,k)
                self.unchanged(m,before,saved);gates+=1
            if rule['min_level']>1:
                role['level']=rule['min_level']-1;self.assertLess(result(g.handle_request(0x3e80,request(tick=197500+gates,actor=ACTOR,indices=(),amounts=()))),0)
                self.unchanged(m,before,saved);role['level']=200;gates+=1
            if not rule['cooldown_ms']:continue
            self.mono[0]+=1;item=self.seed(m,base,int(k));g.randbelow=Mock(return_value=0)
            self.assertEqual(result(g.handle_request(0x3e80,request(tick=198000+n,actor=ACTOR,indices=(),amounts=()))),0,(k,self.events[-3:]))
            draft=deepcopy(m.store.state);draft.items=[replace(item,guid=51)];m.store._commit(draft);m._restore();before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            raw=request(tick=198100+n,actor=ACTOR,indices=(),amounts=());self.mono[0]+=rule['cooldown_ms']/1000-.0001
            self.assertLess(result(g.handle_request(0x3e80,raw)),0);self.unchanged(m,before,saved);self.mono[0]+=.000101
            self.assertEqual(result(g.handle_request(0x3e80,raw)),0,(k,self.events[-3:]));cooldowns+=1
        self.assertEqual(cooldowns,sum(bool(self.rules['items'][k]['cooldown_ms'])for k in self.entries));print('PHASE193_GATES',gates,'COOLDOWNS',cooldowns)


class BatchSessions(unittest.TestCase):
    fixture=prior.BatchSessions.fixture
    cold=prior.BatchSessions.cold

    @classmethod
    def setUpClass(cls):
        cls.baseline=read(OUT/'baseline.json');cls.rules=load_catalog()
        cls.entries={str(k):currency.resources()['items'][str(k)]for k in cls.baseline['source_ids']}

    def test_all20_sources_every_random_interval_flags_real_fail_retry_hot_cold_money_profit_count(self):
        f,s,m=self.fixture(level=200);base=deepcopy(m.store.state);base.items=[];base.equipped=[];cases=0;colds=0
        try:
            for k,e in self.entries.items():
                for ticket in tickets(e):
                    for flags in(0,1):
                        f.tick+=1;f.mono[0]+=1;rule=self.rules['items'][k]
                        batch=3 if min(rule['batch_max'],m.catalog.policies[int(k)].stack_limit)>=3 else 1
                        s.profile['fight'][117]=10**9;expiry,duration=initial_fields(int(k),f.wall[0]);draft=deepcopy(base)
                        draft.items=[NormalItem(int(k),5,batch,7,flags=flags,expire_time=expiry,expire_duration=duration)]
                        m.store._commit(draft);m._restore();before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                        raw=request(tick=f.tick,actor=f.actor,batch=batch,indices=(),amounts=());nonce=s.gifts.nonce
                        s.gifts.randbelow=Mock(return_value=ticket)if ticket is not None else Mock(side_effect=AssertionError('nonrandom real source drew'))
                        with patch('native_purchase_store.os.replace',side_effect=OSError('phase193 real save'))as failed:self.assertLess(result(s.handle_request(0x3e80,raw)),0,k)
                        self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                        if ticket is not None:s.gifts.randbelow.assert_called_once_with(original_draw(e,ticket)[0]);s.gifts.randbelow.reset_mock()
                        packets=s.handle_request(0x3e80,raw);self.assertEqual(result(packets),0,(k,ticket,f.case.events[-3:]));self.assertFalse(m.store.state.items);self.assertIn(m.money(),packets)
                        if ticket is not None:s.gifts.randbelow.assert_called_once_with(original_draw(e,ticket)[0])
                        amounts=Counter()
                        for reward in rewards(e,ticket):amounts[reward['currency']]+=reward['count']*batch
                        for name,amount in amounts.items():self.assertEqual(m.store.state.wallets[name],before.wallets.get(name,0)+amount)
                        if 'island_profit'in rule:self.assertEqual(m.store.state.island_profit,expected_profit(before.island_profit,f.wall[0],rule['island_profit']*batch))
                        if 'item_use_limit'in rule:self.assertEqual(m.store.state.identity['activities']['vitality_items']['counts'][str(rule['item_use_limit']['id'])]['week_count'],1)
                        expected,saved=deepcopy(m.store.state),m.store.path.read_bytes();s.gifts.randbelow=Mock(side_effect=AssertionError('real hot replay drew'))
                        replay=s.handle_request(0x3e80,raw);self.assertEqual(result(replay),0);self.assertIn(m.money(),replay);self.assertEqual((m.store.state,m.store.path.read_bytes()),(expected,saved));cases+=1
                        if cases%10==0 or k in('9100506','40102076','10530020','10530022'):
                            s,m=self.cold(f,s);colds+=1;s.profile['fight'][117]=10**9
                            self.assertEqual((m.store.state.wallets,m.store.state.island_profit,m.store.state.identity),(expected.wallets,expected.island_profit,expected.identity))
                            current=s.gifts.nonce;s.gifts.nonce=nonce;s.gifts.randbelow=Mock(side_effect=AssertionError('real cold replay drew'));saved=m.store.path.read_bytes()
                            replay=s.handle_request(0x3e80,raw);s.gifts.nonce=current;self.assertEqual(result(replay),0);self.assertIn(m.money(),replay);self.assertEqual(m.store.path.read_bytes(),saved)
            self.assertEqual(cases,2*sum(len(tickets(e))for e in self.entries.values()));print('PHASE193_REAL_USES',cases,'COLD',colds)
        finally:s.close()
