"""55种非商城礼包、奖励领取与实际使用原限次整批验收。"""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import json,struct,unittest
from unittest.mock import Mock,call,patch

from gift_catalog import load_catalog,reward_grants
from gift_cached_random_rules import draw_cached,LIFETIME
from gift_inventory_rules import resources,compile_original,date_lifetimes
from native_items import NormalItem,EquipmentItem
from native_item_lifetime import initial_fields,activate
from native_mall_catalog import MallCatalog
from native_purchase_store import MAX_MONEY
from static import test_phase114_batch as common
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase167_limit_batch_20261204'
read=lambda p:json.loads(p.read_bytes())
canonical=lambda v:json.dumps(v,ensure_ascii=False,sort_keys=True)


from datetime import datetime,timedelta,timezone
from static import test_phase166_batch as previous


def original_periods(now,limit):
    local=datetime.fromtimestamp(int(now),timezone(timedelta(hours=8)))
    day=local.replace(hour=limit['day_hour'],minute=limit['day_minute'],second=0,microsecond=0)
    if day>local:day-=timedelta(days=1)
    week=local.replace(hour=limit['week_hour'],minute=limit['week_minute'],second=0,microsecond=0)-timedelta(days=(local.isoweekday()-(limit['week_day']or 1))%7)
    if week>local:week-=timedelta(days=7)
    return dict(day=str(int(day.timestamp())),week=str(int(week.timestamp())))


def expected_gift(mall,gifts,rule,item,raw,batch,grants,wallets):
    wanted=common.expected_gift(mall,gifts,rule,item,raw,batch,grants,wallets)
    if 'item_use_limit'in rule:
        limit=rule['item_use_limit'];key=str(limit['id']);now=mall.store.wall_clock()
        old=wanted.identity['activities'].get('vitality_items',{})
        counts=deepcopy(old)if old else dict(version=1,last_ms=0,counts={},cooldowns={})
        period=original_periods(now,limit);entry=counts['counts'].get(key,dict(day_key='',week_key='',day_count=0,week_count=0))
        for label in ('day','week'):
            entry[label+'_count']=(entry[label+'_count']if entry[label+'_key']==period[label]else 0)+batch
            entry[label+'_key']=period[label]
        counts['counts'][key]=entry;counts['last_ms']=int(now*1000)
        wanted.identity['activities']['vitality_items']=counts
    return wanted


class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    connect=previous.BatchRules.connect

    @classmethod
    def setUpClass(cls):
        cls.baseline=read(OUT/'baseline.json');cls.rules=load_catalog();cls.mall_catalog=MallCatalog()
        cls.original=resources();cls.rows=read(ROOT/'static/gifts/item_gift_rows.json')['items']
        cls.policies=read(ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json')

    def test_exact55_nonmall_delta_all5090_prior_rules_and250_original_records(self):
        b=self.baseline;keys=set(map(str,b['source_ids']))
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(5145,1343))
        self.assertEqual(b['outside_direct_mall_ids'],b['source_ids'])
        self.assertEqual(set(self.rules['items'])-b['before_rule_hashes'].keys(),keys)
        self.assertEqual(set(self.rules['unsupported']),set(b['before_pending_ids'])-keys)
        for k,h in b['before_rule_hashes'].items():
            self.assertEqual(sha256(canonical(self.rules['items'][k]).encode()).hexdigest(),h,k)
        for k,r in b['expected_rules'].items():self.assertEqual(self.rules['items'][k],r,k)
        records=read(OUT/'original_records.json')
        self.assertEqual((len(records['records']),len(records['equipment_slices'])),(189,61))
        self.assertEqual(set(records['records'])|set(records['equipment_slices']),keys|set(b['targets']))
        self.assertTrue(records['pool_redecode']['all_rows_equal']and records['pool_redecode']['eof'])
        self.assertEqual(records['pool_redecode']['rows'],1685)
        fields=('id','day_limit','week_limit','day_hour','day_minute','week_day','week_hour','week_minute')
        self.assertEqual(len(b['count_limit_rows']),7)
        for row in b['count_limit_rows'].values():
            self.assertEqual(tuple(row[f]for f in fields),struct.unpack('<8i',bytes.fromhex(row['raw'])))
            self.assertTrue(row['native_verified'])
        for key,lid in b['item_use_limits'].items():self.assertEqual(self.policies[key]['count_limit_id'],lid)
        self.assertEqual(b['limited_source_ids'],[1090154])

    def test_all54_acquisitions_preserve_exhausted_original_reward_use_counters(self):
        for tid in self.baseline['source_ids']:
            if tid==1090154:continue
            row=self.rules['items'][str(tid)]
            for flags in (0,1):
                m,g,_=self.connect(tid,flags=flags,label=f'reward-caps-{tid}-{flags}')
                draft=deepcopy(m.store.state);counts={}
                for k,l in self.baseline['count_limit_rows'].items():
                    keys=original_periods(self.wall[0],l)
                    counts[k]=dict(day_key=keys['day'],week_key=keys['week'],day_count=max(l['day_limit'],0),week_count=max(l['week_limit'],0))
                state=dict(version=1,last_ms=int(self.wall[0]*1000),counts=counts,cooldowns={'9554047':int(self.wall[0]*1000)+9999})
                draft.identity['activities']['vitality_items']=state
                m.store._commit(draft);m._restore()
                raw=request(slot=7,actor=m.actor,indices=(),amounts=())
                grants,wallets,tickets,_,_=common.plan(row);g.randbelow=Mock(side_effect=tickets)
                want=expected_gift(m,g,row,m.store.state.items[0],raw,1,grants,wallets)
                self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:]);self.assertEqual(m.store.state,want)
                self.assertEqual(m.store.state.identity['activities']['vitality_items'],state)

    def seed_shared(self,m,limit,*,daily,weekly,last_ms=None):
        draft=deepcopy(m.store.state);now=self.wall[0];period=original_periods(now,limit)
        draft.identity['activities']['vitality_items']=dict(version=1,last_ms=int(now*1000)if last_ms is None else last_ms,
            counts={str(limit['id']):dict(day_key=period['day'],week_key=period['week'],day_count=daily,week_count=weekly)},cooldowns={})
        m.store._commit(draft);m._restore()

    def test_source_weekly20_shared_counts_before_draw_save_failure_retry_and_cold_wire(self):
        tid=1090154;row=self.rules['items'][str(tid)];limit=row['item_use_limit']
        self.assertEqual((limit['id'],limit['day_limit'],limit['week_limit']),(11,-1,20))
        for flags in (0,1):
            label=f'limit-atomic-{flags}';m,g,_=self.connect(tid,flags=flags,count=2,label=label)
            self.seed_shared(m,limit,daily=9,weekly=19)
            before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            raw=request(slot=7,actor=m.actor,indices=(),amounts=())
            grants,wallets,tickets,_,_=common.plan(row)
            want=expected_gift(m,g,row,before.items[0],raw,1,grants,wallets)
            g.randbelow=Mock(side_effect=tickets)
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase167 count save'))as failed:
                self.assertLess(result(g.handle_request(0x3e80,raw)),0)
            self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            g.randbelow=Mock(side_effect=tickets);packets=g.handle_request(0x3e80,raw)
            self.assertEqual(result(packets),0);self.assertEqual(m.store.state,want)
            wire=next(p for p in packets if int.from_bytes(p[4:8],'big')==0x54da)
            self.assertEqual(struct.unpack('>iIIHHHi',wire[12:]),(1,11,int(self.wall[0]),10,20,0,0))
            saved=m.store.path.read_bytes()
            with patch.object(g,'randbelow',side_effect=AssertionError('hot redraw')):
                replay=g.handle_request(0x3e80,raw);self.assertEqual(result(replay),0);self.assertIn(wire,replay)
            cold,h,_=self.connect(tid,flags=flags,label=label)
            self.assertEqual(cold.store.state.identity,want.identity)
            from native_key_boxes import KeyBoxes
            from static.test_key_boxes import query
            shared=KeyBoxes(cold,g.role,'phase167-query',lambda *a,**kw:None,clock=lambda:self.wall[0])
            self.assertEqual(shared.handle_request(0x54d9,query()),[wire])
            with patch.object(h,'randbelow',side_effect=AssertionError('cold redraw')):
                self.assertEqual(result(h.handle_request(0x3e80,raw)),0)
            self.assertEqual(cold.store.path.read_bytes(),saved)
            self.mono[0]+=1
            raw2=request(tick=2,slot=7,actor=m.actor,indices=(),amounts=())
            with patch.object(h,'randbelow',side_effect=AssertionError('over-limit drew')):
                self.assertLess(result(h.handle_request(0x3e80,raw2)),0)
            self.assertEqual(cold.store.path.read_bytes(),saved)
            self.assertEqual(self.events[-1][1]['reason'],'gift_item_use_week_limit')

    def test_source_exact_monday_reset_daily_reset_and_rejected_request_retries(self):
        tid=1090154;row=self.rules['items'][str(tid)];limit=row['item_use_limit']
        for reset,local,weekly in (
                ('week',datetime(2026,12,6,23,59,59,tzinfo=timezone(timedelta(hours=8))),20),
                ('day',datetime(2026,12,8,23,59,59,tzinfo=timezone(timedelta(hours=8))),5)):
            self.wall[0]=local.timestamp();m,g,_=self.connect(tid,label=f'reset-{reset}')
            self.seed_shared(m,limit,daily=77,weekly=weekly)
            raw=request(slot=7,actor=m.actor,indices=(),amounts=());before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            grants,wallets,tickets,_,_=common.plan(row)
            if reset=='week':
                with patch.object(g,'randbelow',side_effect=AssertionError('old week drew')):
                    self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            self.wall[0]+=1
            want=expected_gift(m,g,row,before.items[0],raw,1,grants,wallets);g.randbelow=Mock(side_effect=tickets)
            self.assertEqual(result(g.handle_request(0x3e80,raw)),0);self.assertEqual(m.store.state,want)
            counter=m.store.state.identity['activities']['vitality_items']['counts']['11']
            self.assertEqual((counter['day_count'],counter['week_count']),(1,1 if reset=='week'else 6))

    def test_source_clock_rollback_bag_failure_and_other_shared_ids_preserved(self):
        tid=1090154;row=self.rules['items'][str(tid)];limit=row['item_use_limit']
        for tag,clock_bad,full in (('clock',True,False),('bag',False,True),('others',False,False)):
            m,g,_=self.connect(tid,count=2,label=tag,free=[]if full else None)
            self.seed_shared(m,limit,daily=4,weekly=4,last_ms=int(self.wall[0]*1000)+(1 if clock_bad else 0))
            draft=deepcopy(m.store.state)
            l=self.baseline['count_limit_rows']['6'];p=original_periods(self.wall[0],l)
            other=dict(day_key=p['day'],week_key=p['week'],day_count=3,week_count=9)
            draft.identity['activities']['vitality_items']['counts']['6']=other
            m.store._commit(draft);m._restore();before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            raw=request(slot=7,actor=m.actor,indices=(),amounts=());_,_,tickets,_,_=common.plan(row)
            g.randbelow=Mock(side_effect=AssertionError('clock drew')if clock_bad else tickets)
            code=result(g.handle_request(0x3e80,raw))
            if clock_bad or full:
                self.assertLess(code,0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            else:
                self.assertEqual(code,0);state=m.store.state.identity['activities']['vitality_items']
                self.assertEqual(state['counts']['6'],other);self.assertEqual(state['counts']['11']['week_count'],5)

    def test_all35_original_pools_choices_probability_counts_order_and_binding(self):
        choices=0
        for key in map(str,self.baseline['source_ids']):
            rule=self.rules['items'][key];self.assertEqual(rule['script'],self.rows[key]['other_effect'])
            for compiled in rule.get('cached_pools',[]):
                original=self.original['pools'][str(compiled['pool_id'])]
                self.assertEqual((original['m_enDispatchMode'],original['m_fDispatchParam1'],original['m_fDispatchParam2']),(0,1,1))
                groups=[(pi,gi,p,g)for pi,p in enumerate(original['m_vecNpcDropParcels'])for gi,g in enumerate(p['m_vecNpcDropItemGroups'])]
                self.assertEqual(len(groups),len(compiled['groups']))
                for (pi,gi,p,g),out in zip(groups,compiled['groups']):
                    n,d=g['m_fPosibility'].as_integer_ratio()
                    self.assertEqual((out['parcel_index'],out['group_index'],out['rounds'],out['probability']),(pi,gi,g['m_nRound'],dict(numerator=n,denominator=d)))
                    self.assertEqual(out['total_weight'],sum(v['m_nWeight']for v in g['m_vecNpcDropItems']))
                    self.assertEqual(len(out['choices']),len(g['m_vecNpcDropItems']))
                    for ii,(node,choice)in enumerate(zip(g['m_vecNpcDropItems'],out['choices'])):
                        self.assertEqual((choice['index'],choice['weight']),(ii,node['m_nWeight']))
                        if node['m_enType']==2:
                            self.assertEqual(choice['grants'],[])
                            self.assertEqual(choice['wallet_grants'],[dict(currency={1:'bound_silver',3:'bound_points'}[node['m_enMoneyType']],count=node['m_nCount'])])
                        else:
                            self.assertEqual(choice['grants'],[dict(template_id=node['m_nItemId'],count=node['m_nCount'],
                                bound=any(v['m_bBound']for v in (original,p,g,node)),binding=self.policies[str(node['m_nItemId'])]['binding'])])
                        choices+=1
        self.assertEqual(choices,self.baseline['choice_visits'])

    def test_full_source_pool_and_reward_policies_reject_changed_controls(self):
        from native_item_lifetime import rules as lifetimes
        audit=read(ROOT/'static/mall/original_resource_audit_20261111.json')
        audit['item_policies']=self.policies;audit['npc_drop_client']['matches']=[]
        pools={int(k):p for k,p in self.original['pools'].items()}
        restored={k:{f:p[f]or 0 for f in LIFETIME[:-1]}for k,p in lifetimes().items()}
        for k in map(str,self.baseline['source_ids']):
            e=self.original['sources'][k]
            row=e['row']
            for change in (dict(condition='return Unknown()'),dict(skill=99),dict(cost_item=1),dict(other_effect=row['other_effect']+';Unknown()')):
                with self.assertRaisesRegex(ValueError,'source changed'):compile_original(dict(row,**change),self.mall_catalog.items,audit,pools,restored)
            target=str(reward_grants(e['expected_rule'])[0]['template_id'])
            bad=deepcopy(audit);bad['item_policies'][target]['count_limit_id']=1
            with self.assertRaises(ValueError):compile_original(row,self.mall_catalog.items,bad,pools,restored)
            if e['compiler']=='cached':
                for field,value in (('is_limitplay',4),('m_fDispatchParam1',.8),('m_enDispatchMode',1)):
                    bad=deepcopy(pools);pid=e['expected_rule']['cached_pools'][0]['pool_id'];bad[pid][field]=value
                    with self.assertRaisesRegex(ValueError,'pool changed'):compile_original(row,self.mall_catalog.items,audit,bad,restored)

    def test_all220_flags_default_single_atomic_retry_hot_cold(self):
        count=0
        for tid in self.baseline['source_ids']:
            row=self.rules['items'][str(tid)]
            for flags in (0,1):
                for batch in (0,1):
                    with self.subTest(source=tid,flags=flags,batch=batch):
                        label=f'atomic-{tid}-{flags}-{batch}';m,g,_=self.connect(tid,flags=flags,label=label)
                        m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                        raw=request(slot=7,batch=batch,actor=m.actor,indices=(),amounts=())
                        grants,wallets,tickets,sizes,_=common.plan(row)
                        want=expected_gift(m,g,row,before.items[0],raw,1,grants,wallets)
                        g.randbelow=Mock(side_effect=tickets)
                        with patch('native_purchase_store.os.replace',side_effect=OSError('phase167 batch save'))as failed:
                            self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                        self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                        g.randbelow=Mock(side_effect=tickets)
                        self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:])
                        self.assertEqual(m.store.state,want);self.assertEqual(g.randbelow.call_args_list,[call(n)for n in sizes])
                        saved=m.store.path.read_bytes()
                        with patch.object(g,'randbelow',side_effect=AssertionError('hot redrew')):self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
                        self.assertEqual((m.store.state,m.store.path.read_bytes()),(want,saved))
                        cold,h,_=self.connect(tid,flags=flags,label=label)
                        want.items.sort(key=lambda i:i.position);self.assertEqual(cold.store.state,want)
                        with patch.object(h,'randbelow',side_effect=AssertionError('cold redrew')):self.assertEqual(result(h.handle_request(0x3e80,raw)),0)
                        self.assertEqual(cold.store.path.read_bytes(),saved);count+=1
        self.assertEqual(count,220)

    def test_all_random_choices_both_weight_edges_probability_hit_miss_and_flags(self):
        cases=0
        for tid in self.baseline['source_ids']:
            row=self.rules['items'][str(tid)]
            for pi,pool in enumerate(row.get('cached_pools',[])):
                for gi,group in enumerate(pool['groups']):
                    for ci in range(len(group['choices'])):
                        for edge in (False,True):
                            for hit in ([False,True]if group['probability']['numerator']<group['probability']['denominator']else[True]):
                                grants,wallets,tickets,sizes,outcomes=common.plan(row,selected=(pi,gi),index=ci,edge=edge,hit=hit)
                                rng=Mock(side_effect=tickets)
                                drawn_wallets=wallets[len(row.get('wallet_grants',[])):]
                                self.assertEqual(draw_cached(row,rng,include_wallets=True),([(g,1)for g in grants],outcomes,drawn_wallets))
                                self.assertEqual(rng.call_args_list,[call(n)for n in sizes])
                                for flags in (0,1):
                                    m,g,_=self.connect(tid,flags=flags,label=f'branch-{cases}')
                                    raw=request(slot=7,actor=m.actor,indices=(),amounts=())
                                    want=expected_gift(m,g,row,m.store.state.items[0],raw,1,grants,wallets)
                                    g.randbelow=Mock(side_effect=tickets)
                                    self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:])
                                    self.assertEqual(m.store.state,want);cases+=1
        self.assertEqual(cases,self.baseline['branch_cases'])

    def test_all55_level_batch_exact_cooldown_and_explicit_instance_expiry(self):
        for tid in self.baseline['source_ids']:
            row=self.rules['items'][str(tid)]
            for tag,level,batch in (('level',row['min_level']-1,1),('batch',150,2)):
                m,g,_=self.connect(tid,label=f'{tag}-{tid}',level=level)
                m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch.object(g,'randbelow',side_effect=AssertionError('invalid drew')):
                    self.assertLess(result(g.handle_request(0x3e80,request(slot=7,batch=batch,actor=m.actor,indices=(),amounts=()))),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            self.mono[0]=100.;m,g,_=self.connect(tid,count=2,label=f'cooldown-{tid}')
            _,_,tickets,_,_=common.plan(row);g.randbelow=Mock(side_effect=tickets)
            self.assertEqual(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0)
            slot=next(i.position for i in m.store.state.items if i.template_id==tid)
            raw=request(tick=2,slot=slot,actor=m.actor,indices=(),amounts=());cd=row['cooldown_ms']/1000
            if cd:
                self.mono[0]=100.+cd-.001;before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch.object(g,'randbelow',side_effect=AssertionError('cooldown drew')):self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            self.mono[0]=100.+cd;g.randbelow=Mock(side_effect=tickets)
            self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
            for delta in (1,0,-1):
                m,g,_=self.connect(tid,label=f'expiry-{tid}-{delta}')
                draft=deepcopy(m.store.state);draft.items[0]=replace(draft.items[0],expire_time=int(self.wall[0])+delta)
                m.store._commit(draft);m._restore();saved=m.store.path.read_bytes()
                raw=request(slot=7,actor=m.actor,indices=(),amounts=());g.randbelow=Mock(side_effect=tickets)
                code=result(g.handle_request(0x3e80,raw))
                if delta<=0:self.assertLess(code,0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(draft,saved))
                else:
                    self.assertEqual(code,0);saved=m.store.path.read_bytes();self.wall[0]+=2
                    with patch.object(g,'randbelow',side_effect=AssertionError('expired receipt drew')):self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
                    self.assertEqual(m.store.path.read_bytes(),saved)

    def test_all_wallet_branches_exact_caps_and_overflow_keep_entire_gift(self):
        from gift_simple_rules import unbound_silver_limits
        cases=0
        for tid in self.baseline['source_ids']:
            row=self.rules['items'][str(tid)];selections=[(None,0)]
            selections.extend(((pi,gi),ci)for pi,p in enumerate(row.get('cached_pools',[]))for gi,g in enumerate(p['groups'])for ci,c in enumerate(g['choices'])if c.get('wallet_grants'))
            for selected,index in selections:
                _,wallets,tickets,_,_=common.plan(row,selected=selected,index=index)
                totals={}
                for w in wallets:totals[w['currency']]=totals.get(w['currency'],0)+w['count']
                caps={w['currency']:w['maximum']for w in row.get('wallet_capacity_checks',[])}
                for currency,amount in totals.items():
                    for over in (0,1):
                        m,g,_=self.connect(tid,label=f'wallet-{cases}')
                        cap=unbound_silver_limits()[149]if currency=='silver'else caps.get(currency,MAX_MONEY)
                        draft=deepcopy(m.store.state);draft.wallets[currency]=cap-amount+over
                        m.store._commit(draft);m._restore();saved=m.store.path.read_bytes();g.randbelow=Mock(side_effect=tickets)
                        raw=request(slot=7,actor=m.actor,indices=(),amounts=());code=result(g.handle_request(0x3e80,raw))
                        if over:self.assertLess(code,0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(draft,saved))
                        else:self.assertEqual((code,m.store.state.wallets[currency]),(0,cap))
                        cases+=1
        self.assertEqual(cases,self.baseline['wallet_cases'])

    def test_all55_full_bag_branch_capacity_and_complete_source_preservation(self):
        for tid in self.baseline['source_ids']:
            row=self.rules['items'][str(tid)]
            for hit in (False,True):
                grants,wallets,tickets,_,_=common.plan(row,hit=hit)
                m,g,_=self.connect(tid,count=2,free=[],label=f'bag-{tid}-{hit}')
                m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes();g.randbelow=Mock(side_effect=tickets)
                code=result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=())))
                if grants:self.assertLess(code,0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                else:self.assertEqual(code,0);self.assertEqual(next(i.count for i in m.store.state.items if i.template_id==tid),1)

    @patch.dict('native_welfare.Welfare.__init__.__kwdefaults__',clock=lambda:1796011200.)
    def test_real_career_session_all55_both_flags_all197_rewards_and_cold_replay(self):
        from static import test_career_session_integration as roles
        from native_role_store import save_roles
        case=roles.CareerSessionTests();case.setUp();self.addCleanup(case.tearDown)
        role=dict(case.session.roles.roles[0],career=5,level=150)
        save_roles(case.root/'offline_roles.json',[role]);actor=role['actor_id']
        session=case.fresh();case.login(session);case.select(session,role)
        store=session.active[2].store;now=[store.mono_clock()+100];wall=self.wall
        store.mono_clock=session.gifts.clock=lambda:now[0];store.wall_clock=lambda:wall[0]
        base_identity=deepcopy(store.state.identity)
        tick=60000;replays=[];seen=set();openings=0
        nonce=session.session_nonce;cold_segments=0
        def cold_replay():
            nonlocal session,store,cold_segments
            want=deepcopy(store.state);want.items.sort(key=lambda i:i.position)
            from native_purchase_store import PurchaseStore
            with patch('native_mall.PurchaseStore',side_effect=lambda *a,**kw:
                       PurchaseStore(*a,**dict(kw,wall_clock=lambda:wall[0],mono_clock=lambda:now[0]))):
                session=case.fresh();session.session_nonce=nonce;case.login(session);case.select(session,role)
            store=session.active[2].store;store.mono_clock=session.gifts.clock=lambda:now[0];store.wall_clock=lambda:wall[0]
            saved=store.path.read_bytes();before=deepcopy(store.state)
            for field in ('items','wallets','receipts','gift_ready_at','next_guid'):
                self.assertEqual(getattr(store.state,field),getattr(want,field))
            with patch.object(session.gifts,'randbelow',side_effect=AssertionError('cold session drew')):
                for raw in replays:self.assertEqual(result(session.handle_request(0x3e80,raw)),0)
            self.assertEqual((store.state,store.path.read_bytes()),(before,saved))
            cold_segments+=1;replays.clear()
            # Each completed segment has proved its real cold receipts. Separate
            # later independent scenarios within the existing save-size contract.
            draft=deepcopy(store.state);draft.receipts.clear();store._commit(draft);session.active[2]._restore()
        for tid in self.baseline['source_ids']:
            row=self.rules['items'][str(tid)]
            selections=[(None,0)]
            selections.extend(((pi,gi),ci)for pi,p in enumerate(row.get('cached_pools',[]))for gi,g in enumerate(p['groups'])for ci in range(len(g['choices'])))
            for flags in (0,1):
                for selected,index in selections:
                    tick+=1;now[0]+=5;draft=deepcopy(store.state)
                    draft.identity=deepcopy(base_identity)
                    expire_time,expire_duration=initial_fields(tid,wall[0])
                    draft.items=[NormalItem(tid,5,1,7,flags=flags,expire_time=expire_time,expire_duration=expire_duration)]
                    for w in ('bound_silver','bound_points','shenbing_soul','langwen_smelt_points'):draft.wallets[w]=0
                    store._commit(draft);session.active[2]._restore()
                    raw=request(tick=tick,slot=7,actor=actor,indices=(),amounts=())
                    grants,wallets,tickets,sizes,_=common.plan(row,selected=selected,index=index)
                    want=expected_gift(session.active[2],session.gifts,row,draft.items[0],raw,1,grants,wallets)
                    session.gifts.randbelow=Mock(side_effect=tickets)
                    self.assertEqual(result(session.handle_request(0x3e80,raw)),0,case.events[-3:])
                    self.assertEqual(store.state,want);self.assertEqual(session.gifts.randbelow.call_args_list,[call(n)for n in sizes])
                    seen.update(i.template_id for i in store.state.items);replays.append(raw);openings+=1
                    if len(replays)==80:cold_replay()
        self.assertEqual(seen,set(map(int,self.baseline['targets'])))
        if replays:cold_replay()
        self.assertEqual(openings,self.baseline['session_openings'])
        self.assertEqual(cold_segments,(openings+79)//80)
