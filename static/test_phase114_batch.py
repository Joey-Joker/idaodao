from collections import Counter
from copy import copy,deepcopy
from dataclasses import asdict,replace
from functools import cache
from hashlib import sha256
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import Mock,call,patch

from achievement_events import record_changes
from gift_catalog import load_catalog,reward_grants
from gift_cached_random_rules import compile_cached,draw_cached
from gift_decoded_cached_rules import compile_pool
from gm_core import execute
from native_gifts import build_result
from native_items import NormalItem,build_used
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer
from static import test_phase66_lianwu_bundles as fixtures
from static import test_phase58_growth_bundles as growth
from static import test_phase63_affix_bundles as affix
from static import test_phase112_lotus_bundle as lotus
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
BASELINE=OUT/'phase114_batch_baseline_20261202.json'

@cache
def resources():
    return json.loads(BASELINE.read_bytes()),load_catalog(),MallCatalog()


def plan(rule,*,selected=None,index=0,edge=False,hit=True):
    grants=list(rule['grants']);wallets=list(rule.get('wallet_grants',[]));tickets=[];sizes=[];outcomes=[]
    for pi,pool in enumerate(rule.get('cached_pools',[])):
        for gi,group in enumerate(pool['groups']):
            n,d=group['probability']['numerator'],group['probability']['denominator']
            if not n:continue
            if n<d:
                passed=hit if selected==(pi,gi) else True
                tickets.append(n-1 if passed else n);sizes.append(d)
                if not passed:continue
            choice=group['choices'][index if selected==(pi,gi) else 0]
            ticket=sum(c['weight'] for c in group['choices'][:choice['index']])+(choice['weight']-1 if edge else 0)
            for _ in range(group['rounds']):
                tickets.append(ticket);sizes.append(group['total_weight']);grants.extend(choice['grants']);wallets.extend(choice.get('wallet_grants',[]))
                outcomes.append(dict(pool_id=pool['pool_id'],parcel_index=group['parcel_index'],group_index=group['group_index'],item_index=choice['index']))
    return grants,wallets,tickets,sizes,outcomes


def expected_gift(mall,gifts,rule,item,raw,batch,grants,wallets):
    from weekly_calendar_events import prepare,record
    from weekly_calendar_state import MAX_COUNTER
    before=mall.store.state;draft=deepcopy(before);draft.items.remove(item)
    if item.count>batch:draft.items.append(replace(item,count=item.count-batch))
    source_bound=int(bool(item.flags&1) or rule['binding'] in (1,2));entries=[]
    for idx,g in enumerate(grants):
        bound=source_bound if g['bound'] is None else g['bound']
        offer=Offer(f'use.{item.template_id}.{source_bound}.{idx}',g['template_id'],g['count'],'points',0,int(bool(bound) or g['binding']==2))
        mall.store._deliver(draft,offer,batch);entries.append(dict(asdict(offer),quantity=batch))
    for g in wallets:draft.wallets[g['currency']]=draft.wallets.get(g['currency'],0)+g['count']*batch
    for currency, stat in (('bound_silver', 4294), ('native_money_11', 4290)):
        credited=draft.wallets.get(currency,0)-before.wallets.get(currency,0)
        if credited and prepare(draft,gifts.role['level'],mall.store.wall_clock()):
            remaining=MAX_COUNTER-draft.weekly_calendar['statistics'].get(str(stat),0)
            record(draft,stat,min(credited,remaining),gifts.role['level'],mall.store.wall_clock())
    marker=dict(asdict(Offer(f'use.{item.template_id}.{source_bound}.0',item.template_id,1,'points',0,source_bound)),quantity=batch)
    draft.receipts[gifts._request_token(raw)]=dict(lines=entries or [marker])
    draft.gift_ready_at={t:end for t,end in draft.gift_ready_at.items() if end>gifts.clock()}
    if rule['cooldown_ms']:draft.gift_ready_at[item.template_id]=gifts.clock()+rule['cooldown_ms']/1000
    record_changes(before,draft,mall.store)
    return draft


class BatchRules(unittest.TestCase):
    setUp=fixtures.LianwuBundleTests.setUp
    connect=fixtures.LianwuBundleTests.connect

    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()

    def test_35_original_definitions_94_records_all3850_prior_rules_and_exact_backlog(self):
        b=self.baseline
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(3885,2572))
        self.assertEqual(set(self.rules['items'])-set(b['existing_rule_sha256']),set(b['expected_rules']))
        self.assertEqual(set(self.rules['unsupported']),set(b['prior_unsupported_ids'])-set(b['expected_rules']))
        for key,r in b['expected_rules'].items():self.assertEqual(self.rules['items'][key],r,key)
        for key,h in b['existing_rule_sha256'].items():self.assertEqual(sha256(json.dumps(self.rules['items'][key],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),h,key)
        self.assertEqual(len(b['original_rows']),94);self.assertEqual(len(b['pool_ids']),30)
        for k,v in b['original_rows'].items():
            self.assertEqual(len(v['row']),233)
            self.assertFalse(any(v['row']['nGCDGroupIDArray']) or any(v['row']['fGCDLengthArray']))
        self.assertEqual(b['original_pools_redecoded']['rows'],1685)
        self.assertTrue(b['original_pools_redecoded']['all_rows_equal'])

    def test_every_original_weight_interval_both_ends_rounds_and_probability_boundary(self):
        cases=0
        for tid in self.baseline['cached_source_ids']:
            r=self.rules['items'][str(tid)];before=deepcopy(r)
            for pi,pool in enumerate(r['cached_pools']):
                for gi,g in enumerate(pool['groups']):
                    for ci in range(len(g['choices'])):
                        for edge in (False,True):
                            grants,wallets,tickets,sizes,outcomes=plan(r,selected=(pi,gi),index=ci,edge=edge)
                            random=Mock(side_effect=tickets)
                            self.assertEqual(draw_cached(r,random,include_wallets=True),([(g,1) for g in grants],outcomes,wallets))
                            self.assertEqual(random.call_args_list,[call(n) for n in sizes]);cases+=1
                    if 0<g['probability']['numerator']<g['probability']['denominator']:
                        grants,wallets,tickets,sizes,outcomes=plan(r,selected=(pi,gi),hit=False)
                        random=Mock(side_effect=tickets)
                        self.assertEqual(draw_cached(r,random,include_wallets=True),([(g,1) for g in grants],outcomes,wallets))
                        self.assertEqual(random.call_args_list,[call(n) for n in sizes])
            self.assertEqual(r,before)
        self.assertGreater(cases,200)

    def test_unknown_original_controls_conditions_and_lifetimes_remain_rejected(self):
        b=self.baseline;pol={k:v['policy'] for k,v in b['original_rows'].items()}
        audit=dict(item_policies=pol,npc_drop_client=dict(matches=[]))
        for key in map(str,b['cached_source_ids']):
            row=b['original_rows'][key]['row'];original=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items'][key]
            local=dict(audit)
            for change in (dict(condition='return IsVIP()'),dict(other_effect=original['other_effect']+';evil()')):
                with self.assertRaises(ValueError):compile_cached(dict(original,**change),self.mall_catalog.items,local,decoded_pools={int(k):p for k,p in b['original_pools'].items()})
        for pool in b['original_pools'].values():
            mutated=deepcopy(pool);mutated['is_limitplay']=4
            with self.assertRaises(ValueError):compile_pool(mutated,self.mall_catalog.items,pol)
        for key in ('1000078','20261091'):
            self.assertFalse(any(b['original_rows'][key]['policy'][f] for f in ('expire_type','expire_duration','count_limit_id')))
        for key in ('182447','2100208','2400150','2490114','2490548'):self.assertIn(key,self.rules['unsupported'])

    def test_all34_sources_both_flags_full_state_failed_save_retry_hot_and_cold(self):
        for tid in self.baseline['cached_source_ids']:
            r=self.rules['items'][str(tid)]
            for flags in (0,1):
                with self.subTest(source=tid,flags=flags):
                    label=f'open-{tid}-{flags}';mall,gifts,_=self.connect(tid,flags=flags,label=label)
                    mall.persist();before,saved=deepcopy(mall.store.state),mall.store.path.read_bytes()
                    raw=request(slot=7,actor=mall.actor,indices=(),amounts=())
                    grants,wallets,tickets,sizes,outcomes=plan(r);item=before.items[0]
                    expected=expected_gift(mall,gifts,r,item,raw,1,grants,wallets)
                    gifts.randbelow=Mock(side_effect=tickets)
                    with patch('native_purchase_store.os.replace',side_effect=OSError('phase114 batch source')) as failed:
                        self.assertLess(result(gifts.handle_request(0x3e80,raw)),0)
                    self.assertTrue(failed.called);self.assertEqual((mall.store.state,mall.store.path.read_bytes()),(before,saved))
                    gifts.randbelow=Mock(side_effect=tickets)
                    replies=gifts.handle_request(0x3e80,raw);self.assertEqual(result(replies),0,self.events[-2:]);self.assertEqual(mall.store.state,expected)
                    self.assertEqual(gifts.randbelow.call_args_list,[call(n) for n in sizes])
                    self.assertIn(build_used(tid,1,int(bool(flags) or r['binding'] in (1,2))),replies)
                    self.assertTrue(all((i.expire_time,i.expire_duration)==(0,0) for i in mall.store.state.items))
                    saved=mall.store.path.read_bytes()
                    with patch.object(gifts,'randbelow',side_effect=AssertionError('replay must not draw')):self.assertEqual(result(gifts.handle_request(0x3e80,raw)),0)
                    self.assertEqual((mall.store.state,mall.store.path.read_bytes()),(expected,saved))
                    cold,handler,_=self.connect(tid,flags=flags,label=label)
                    expected.items.sort(key=lambda i:i.position);self.assertEqual(cold.store.state,expected)
                    with patch.object(handler,'randbelow',side_effect=AssertionError('cold replay must not draw')):self.assertEqual(result(handler.handle_request(0x3e80,raw)),0)
                    self.assertEqual((cold.store.state,cold.store.path.read_bytes()),(expected,saved))

    def test_all34_level_batch_capacity_and_exact_original_cooldowns(self):
        for tid in self.baseline['cached_source_ids']:
            r=self.rules['items'][str(tid)]
            for label,level,batch in (('level',r['min_level']-1,1),('batch',160,2)):
                with self.subTest(source=tid,guard=label):
                    mall,gifts,_=self.connect(tid,label=f'{label}-{tid}',level=level);mall.persist()
                    before,saved=deepcopy(mall.store.state),mall.store.path.read_bytes()
                    with patch.object(gifts,'randbelow',side_effect=AssertionError('invalid request drew')):
                        self.assertLess(result(gifts.handle_request(0x3e80,request(batch=batch,slot=7,actor=mall.actor,indices=(),amounts=()))),0)
                    self.assertEqual((mall.store.state,mall.store.path.read_bytes()),(before,saved))
            self.mono[0]=100.;mall,gifts,_=self.connect(tid,label=f'cooldown-{tid}')
            state=deepcopy(mall.store.state);state.items.append(NormalItem(tid,mall.store.allocate_guid(state,{i.guid for i in state.items}),1,8,flags=1));mall.store._commit(state);mall._restore()
            grants,wallets,tickets,_,_=plan(r);gifts.randbelow=Mock(side_effect=tickets)
            self.assertEqual(result(gifts.handle_request(0x3e80,request(slot=7,actor=mall.actor,indices=(),amounts=()))),0)
            raw=request(tick=2,slot=8,actor=mall.actor,indices=(),amounts=());cd=r['cooldown_ms']/1000
            if cd:
                self.mono[0]=100.+cd-.001;before,saved=deepcopy(mall.store.state),mall.store.path.read_bytes()
                with patch.object(gifts,'randbelow',side_effect=AssertionError('cooldown drew')):self.assertLess(result(gifts.handle_request(0x3e80,raw)),0)
                self.assertEqual((mall.store.state,mall.store.path.read_bytes()),(before,saved))
            self.mono[0]=100.+cd;gifts.randbelow=Mock(side_effect=tickets);self.assertEqual(result(gifts.handle_request(0x3e80,raw)),0)
            totals=Counter()
            for g in grants:totals[g['template_id']]+=g['count']
            slots=sum((n+max(1,self.mall_catalog.policies[t].stack_limit)-1)//max(1,self.mall_catalog.policies[t].stack_limit) for t,n in totals.items())
            if slots>1:
                mall,gifts,_=self.connect(tid,label=f'capacity-{tid}',free=[i for i in range(32) if i!=7][:slots-2]);mall.persist()
                before,saved=deepcopy(mall.store.state),mall.store.path.read_bytes();gifts.randbelow=Mock(side_effect=tickets)
                self.assertLess(result(gifts.handle_request(0x3e80,request(slot=7,actor=mall.actor,indices=(),amounts=()))),0)
                self.assertEqual((mall.store.state,mall.store.path.read_bytes()),(before,saved))

    def test_new_silver_child_default_max_batch_full_money_wire_caps_and_rollback(self):
        from money_protocol import build_money_sync
        tid=20261091;r=self.rules['items'][str(tid)]
        self.assertEqual((r['batch_max'],r['cooldown_ms'],r['wallet_grants']),(9999,50,[dict(currency='bound_silver',count=2000)]))
        for flags in (0,1):
            for batch in (0,1,9999):
                with self.subTest(flags=flags,batch=batch):
                    quantity=batch or 1;mall,gifts,_=self.connect(tid,flags=flags,label=f'coin-{flags}-{batch}',count=quantity)
                    mall.money_template=build_money_sync(mall.actor,range(1000,1038),negative=range(38),weekly=[(i,i+1,i+2,i+3,i+4,i+5) for i in range(38)],accumulated=[(i,i+6,0,i+7,0) for i in range(38)])
                    mall.persist();before,saved=deepcopy(mall.store.state),mall.store.path.read_bytes();wire=bytearray(mall.money());struct.pack_into('>Q',wire,28,before.wallets.get('bound_silver',0)+quantity*2000)
                    raw=request(batch=batch,slot=7,actor=mall.actor,indices=(),amounts=());expected=expected_gift(mall,gifts,r,before.items[0],raw,quantity,[],r['wallet_grants'])
                    with patch('native_purchase_store.os.replace',side_effect=OSError('phase114 silver')) as failed:self.assertLess(result(gifts.handle_request(0x3e80,raw)),0)
                    self.assertTrue(failed.called);self.assertEqual((mall.store.state,mall.store.path.read_bytes()),(before,saved))
                    packets=gifts.handle_request(0x3e80,raw);self.assertEqual(result(packets),0);self.assertIn(bytes(wire),packets);self.assertEqual(mall.store.state,expected)
                    saved=mall.store.path.read_bytes();self.assertEqual(result(gifts.handle_request(0x3e80,raw)),0);self.assertEqual(mall.store.path.read_bytes(),saved)
            for over in (0,1):
                mall,gifts,_=self.connect(tid,flags=flags,label=f'cap-{flags}-{over}');state=deepcopy(mall.store.state);maximum=r['wallet_capacity_checks'][0]['maximum'];state.wallets['bound_silver']=maximum-2000+over;mall.store._commit(state);mall._restore()
                before,saved=deepcopy(mall.store.state),mall.store.path.read_bytes();code=result(gifts.handle_request(0x3e80,request(slot=7,actor=mall.actor,indices=(),amounts=())))
                if over:self.assertLess(code,0);self.assertEqual((mall.store.state,mall.store.path.read_bytes()),(before,saved))
                else:self.assertEqual(code,0);self.assertEqual(mall.store.state.wallets['bound_silver'],maximum)


class BatchSessions(unittest.TestCase):
    enter=growth.GrowthBundleSessionTests.enter
    make_fixture=growth.GrowthBundleSessionTests.make_fixture
    packet=growth.GrowthBundleSessionTests.packet
    cold=lotus.LotusSessions.cold
    advance=lotus.LotusSessions.advance
    material=lotus.LotusSessions.material

    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()

    def gift(self,f,s,m,tid,*,count=1,selected=None,index=0):
        item=next(i for i in m.store.state.items if i.template_id==tid);r=self.rules['items'][str(tid)];self.advance(f);f.tick+=1
        raw=request(tick=f.tick,slot=item.position,batch=count,actor=f.actor,indices=(),amounts=())
        grants,wallets,tickets,sizes,_=plan(r,selected=selected,index=index);expected=expected_gift(m,s.gifts,r,item,raw,count,grants,wallets)
        random=Mock(side_effect=tickets)
        with patch.object(s.gifts,'randbelow',random):self.assertEqual(result(s.handle_request(0x3e80,raw)),0,f.case.events[-2:])
        self.assertEqual(random.call_args_list,[call(n) for n in sizes]);self.assertEqual(m.store.state,expected)
        saved=m.store.path.read_bytes()
        with patch.object(s.gifts,'randbelow',side_effect=AssertionError('session replay drew')):self.assertEqual(result(s.handle_request(0x3e80,raw)),0)
        self.assertEqual((m.store.state,m.store.path.read_bytes()),(expected,saved))
        return s.gifts.nonce,raw

    def cv(self,f,s,m,mid,raw,command,p,*,item=None,failure=False):
        from native_cultivation import packets
        if item is None:command=dict(command,mid=mid)
        before,saved=deepcopy(m.store.state),m.store.path.read_bytes();expected=deepcopy(before);expected.cultivation['jingmai']=p['progress']
        if item:
            from cultivation_item_use_rules import item_rules
            expected.items.remove(item)
            if item.count>1:expected.items.append(replace(item,count=item.count-1))
            cooldown=item_rules()[str(item.template_id)]['cooldown_ms']
            if cooldown:
                now=m.store.mono_clock()
                expected.gift_ready_at={tid:end for tid,end in expected.gift_ready_at.items() if end>now}
                expected.gift_ready_at[item.template_id]=now+cooldown/1000
        reply=packets(p.get('response'))
        if item:reply.extend([build_used(item.template_id,1,item.flags&1),build_result(3,0,item.template_id,command['callback'])])
        if s.cultivation.prepare_profile:_,expected.powers=s.cultivation.prepare_profile(expected.cultivation,equipped=expected.equipped)
        token='cv_'+sha256(s.cultivation.nonce.encode()+b'\0jingmai\0'+raw).hexdigest();expected.cultivation_history[token]=dict(system='jingmai',command=command,response=[p.hex() for p in reply])
        if failure:
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase114 gem')) as failed:responses=s.handle_request(mid,raw)
            self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));self.assertFalse(all(p in responses for p in reply))
        responses=s.handle_request(mid,raw);self.assertTrue(all(p in responses for p in reply),f.case.events[-2:]);self.assertEqual(m.store.state,expected)
        saved=m.store.path.read_bytes();s.handle_request(mid,raw);self.assertEqual((m.store.state,m.store.path.read_bytes()),(expected,saved))
        return s.cultivation.nonce,mid,raw

    def gem(self,f,s,m,item,*,failure=False):
        import jingmai_gems as gems
        self.advance(f);f.tick+=1;raw=request(tick=f.tick,slot=item.position,actor=f.actor,indices=(),amounts=())
        role=dict(f.role,inventory=[asdict(i) for i in m.store.state.items]);p=gems.import_item_quote(role,m.store.state.cultivation['jingmai'],item.template_id,flags=item.flags,guid=item.guid)
        donor=p['source']['bag_position'];cmd=dict(action='import_gem',template_id=item.template_id,guid=item.guid,callback=struct.unpack_from('>i',raw,len(raw)-4)[0])
        first=self.cv(f,s,m,0x3e80,raw,cmd,p,item=item,failure=failure)
        target=next(g['position'] for g in m.store.state.cultivation['jingmai']['gems'] if g['position']!=donor)
        cmd=dict(action='gem_upgrade',position=target,gems=[donor],items=[]);p=gems.upgrade_quote(f.role,m.store.state.cultivation['jingmai'],cmd,f.wall[0]);self.assertGreater(p['source']['added_exp'],0)
        raw=self.packet(f,0x45a7,struct.pack('>4H',target,1,donor,0));second=self.cv(f,s,m,0x45a7,raw,cmd,p,failure=failure)
        return [first,second]

    def consume(self,f,s,m,source,*,failure=False):
        allowed={g['template_id'] for g in plan(self.rules['items'][str(source)])[0]}
        leaves=[]
        for item in [i for i in m.store.state.items if i.template_id in allowed]:
            tid=item.template_id
            if tid in self.baseline['cached_source_ids']:continue
            if tid in (10701017,10701018,10701019):
                for action in ('jinggong','zhuomo'):
                    self.advance(f);current=next(i for i in m.store.state.items if i.guid==item.guid);self.material(f,s,m,current,action,1,failure=failure)
                leaves.append(tid)
            elif 110101<=tid<=140103:
                self.gem(f,s,m,item,failure=failure);leaves.append(tid)
            else:
                r=self.rules['items'][str(tid)];self.assertTrue(r['wallet_grants']);self.assertFalse(r['grants'])
                before=Counter({g['currency']:g['count']*item.count for g in r['wallet_grants']});wallets=dict(m.store.state.wallets)
                self.gift(f,s,m,tid,count=item.count)
                for k,n in before.items():self.assertEqual(m.store.state.wallets[k],wallets.get(k,0)+n)
                leaves.append(tid)
        return leaves

    def replay(self,s,m,history):
        before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
        for nonce,raw in history:
            old=copy(s.gifts);old.nonce=nonce
            with patch.object(old,'randbelow',side_effect=AssertionError('old nonce drew')):self.assertEqual(result(old.handle_request(0x3e80,raw)),0)
        self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))

    def test_all27_other_sources_both_flags_real_rewards_consumers_and_full_cold(self):
        sources=[t for t in self.baseline['cached_source_ids'] if t not in (*range(1000727,1000732),1000930,1000931)]
        self.assertEqual(len(sources),27)
        for flags in (0,1):
            f,s,m,base=self.make_fixture();seen=set()
            for tid in sources:
                with self.subTest(source=tid,flags=flags):
                    m.store._commit(deepcopy(base));m._restore();f.tick+=1;execute(m,dict(action='grant',template_id=tid,count=1,bound=flags),f'{f.tick:032x}')
                    history=[self.gift(f,s,m,tid)];seen.update(self.consume(f,s,m,tid,failure=tid in (1000638,1000700,1000732)))
                    s,m=self.cold(f,s,m);self.replay(s,m,history)
            self.assertTrue({20261091,18010010,150019,150020,150200,10701017,10701018,10701019,140101,140102}.issubset(seen));s.close()

    def test_actual_five_stage_chain_both_flags_children_never_seeded_and_cold(self):
        for flags in (0,1):
            f,s,m,_=self.make_fixture();f.tick+=1;execute(m,dict(action='grant',template_id=1000727,count=1,bound=flags),f'{f.tick:032x}');history=[]
            for tid in range(1000727,1000732):
                history.append(self.gift(f,s,m,tid));self.consume(f,s,m,tid,failure=tid==1000727)
                self.assertFalse(any(i.template_id==tid for i in m.store.state.items))
                if tid<1000731:self.assertEqual(sum(i.count for i in m.store.state.items if i.template_id==tid+1),1)
                s,m=self.cold(f,s,m);self.replay(s,m,history)
            self.assertFalse(any(i.template_id in range(1000727,1000732) for i in m.store.state.items));s.close()

    def test_both_stone_boxes_every47_original_outcome_import_feed_rollback_and_cold(self):
        seen=set()
        for flags in (0,1):
            f,s,m,base=self.make_fixture()
            for tid in (1000930,1000931):
                r=self.rules['items'][str(tid)];targets=[]
                for pi,pool in enumerate(r['cached_pools']):
                    for gi,g in enumerate(pool['groups']):
                        for ci,c in enumerate(g['choices']):
                            if any(110101<=v['template_id']<=131203 for v in c['grants']):targets.append((pi,gi,ci,c['grants'][0]['template_id']))
                for pi,gi,ci,reward in targets:
                    with self.subTest(source=tid,reward=reward,flags=flags):
                        m.store._commit(deepcopy(base));m._restore();f.tick+=1;execute(m,dict(action='grant',template_id=tid,count=1,bound=flags),f'{f.tick:032x}')
                        history=[self.gift(f,s,m,tid,selected=(pi,gi),index=ci)]
                        actual=next(i for i in m.store.state.items if i.template_id==reward);self.gem(f,s,m,actual,failure=ci==0);seen.add(reward)
                        self.assertFalse(any(i.template_id==reward for i in m.store.state.items));self.assertEqual(len(m.store.state.cultivation['jingmai']['gems']),1)
                s,m=self.cold(f,s,m);self.replay(s,m,history)
            s.close()
        self.assertEqual(len(seen),47)

