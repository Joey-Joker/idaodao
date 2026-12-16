"""82种非商城礼包整批原始记录、概率、事务和真实会话验收。"""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import json,struct,unittest
from unittest.mock import Mock,call,patch

from gift_catalog import load_catalog,reward_grants
from gift_cached_random_rules import draw_cached,LIFETIME
from gift_inventory_rules import resources,compile_original,date_lifetimes
from native_items import NormalItem
from native_mall_catalog import MallCatalog
from native_purchase_store import MAX_MONEY
from static import test_phase114_batch as common
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase165_inventory_batch_20261204'
read=lambda p:json.loads(p.read_bytes())
canonical=lambda v:json.dumps(v,ensure_ascii=False,sort_keys=True)


class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    connect=common.BatchRules.connect

    @classmethod
    def setUpClass(cls):
        cls.baseline=read(OUT/'baseline.json');cls.rules=load_catalog();cls.mall_catalog=MallCatalog()
        cls.original=resources();cls.rows=read(ROOT/'static/gifts/item_gift_rows.json')['items']
        cls.policies=read(ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json')

    def test_exact82_nonmall_delta_all4943_prior_rules_and285_original_records(self):
        b=self.baseline;keys=set(map(str,b['source_ids']))
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(5025,1463))
        self.assertEqual(b['outside_direct_mall_ids'],b['source_ids'])
        self.assertEqual(set(self.rules['items'])-b['before_rule_hashes'].keys(),keys)
        self.assertEqual(set(self.rules['unsupported']),set(b['before_pending_ids'])-keys)
        for k,h in b['before_rule_hashes'].items():self.assertEqual(sha256(canonical(self.rules['items'][k]).encode()).hexdigest(),h,k)
        for k,e in self.original['sources'].items():self.assertEqual(self.rules['items'][k],e['expected_rule'])
        records=read(OUT/'original_records.json')
        self.assertEqual((len(records['records']),len(records['equipment_slices'])),(248,37))
        raw={p:(ROOT/p).read_bytes()for p in records['sources_sha256']}
        for p,h in records['sources_sha256'].items():self.assertEqual(sha256(raw[p]).hexdigest(),h)
        for k,e in (records['records']|records['equipment_slices']).items():
            p=e['policy'];self.assertEqual(sha256(raw[e['source']][p['source_offset']:p['source_offset']+p['source_size']]).hexdigest(),e['slice_sha256'],k)
        for k in keys:
            record=records['records'][k]['row'];self.assertEqual(len(record),233)
            self.assertFalse(any(record['nGCDGroupIDArray'])or any(record['fGCDLengthArray']))
        self.assertEqual(records['pool_redecode']['rows'],1685)
        self.assertTrue(records['pool_redecode']['all_rows_equal']and records['pool_redecode']['eof'])
        todo=list(keys);seen=set()
        while todo:
            k=todo.pop()
            if k in seen:continue
            seen.add(k);self.assertNotIn(k,self.rules['unsupported'])
            if k in self.rules['items']:todo.extend(str(g['template_id'])for g in reward_grants(self.rules['items'][k]))

    def test_all20_original_pools150_choices_probability_counts_order_and_binding(self):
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
        self.assertEqual(choices,150)

    def test_full_source_pool_and_reward_policies_reject_changed_controls(self):
        from native_item_lifetime import rules as lifetimes
        audit=read(ROOT/'static/mall/original_resource_audit_20261111.json')
        audit['item_policies']=self.policies;audit['npc_drop_client']['matches']=[]
        pools={int(k):p for k,p in self.original['pools'].items()}
        restored={k:{f:p[f]or 0 for f in LIFETIME[:-1]}for k,p in lifetimes().items()}
        for k,e in self.original['sources'].items():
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

    def test_all328_flags_default_single_atomic_retry_hot_cold(self):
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
                        want=common.expected_gift(m,g,row,before.items[0],raw,1,grants,wallets)
                        g.randbelow=Mock(side_effect=tickets)
                        with patch('native_purchase_store.os.replace',side_effect=OSError('phase165 batch save'))as failed:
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
        self.assertEqual(count,328)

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
                                    want=common.expected_gift(m,g,row,m.store.state.items[0],raw,1,grants,wallets)
                                    g.randbelow=Mock(side_effect=tickets)
                                    self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:])
                                    self.assertEqual(m.store.state,want);cases+=1
        self.assertGreaterEqual(cases,600)

    def test_all82_level_batch_exact_cooldown_and_explicit_instance_expiry(self):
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

    def test_all122_date_templates_unset_exact_deadlines_and_control_mutations(self):
        from native_item_lifetime import rules,initial_fields,activate,LOCAL_DATE_ITEMS
        original=rules();dates=date_lifetimes();self.assertEqual(len(dates),122)
        for key,policy in dates.items():
            self.assertEqual(tuple(policy[f]for f in LIFETIME[:-1]),(1,0,0,0,0,0))
            tid=int(key);self.assertEqual(initial_fields(tid,1000),(0,0))
            item=NormalItem(tid,5,1,7);self.assertEqual(activate(item,1000),item)
            for delta in (-1,0,1):
                item=NormalItem(tid,5,1,7,expire_time=1000+delta)
                if delta>0:self.assertEqual(activate(item,1000),item)
                else:
                    with self.assertRaisesRegex(ValueError,'item_expired'):activate(item,1000)
            for field in LIFETIME[1:-1]:
                bad=deepcopy(original);bad[key][field]=1
                with patch('native_item_lifetime.rules',return_value=bad):
                    with self.assertRaisesRegex(ValueError,'not_recovered'):initial_fields(tid,1000)
        for k,p in original.items():
            if p['expire_type']==1 and k not in dates and int(k)not in LOCAL_DATE_ITEMS:
                with self.assertRaisesRegex(ValueError,'not_recovered'):initial_fields(int(k),1000)

    def test_all_wallet_branches_exact_caps_and_overflow_keep_entire_gift(self):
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
                        cap=caps.get(currency,MAX_MONEY);draft=deepcopy(m.store.state);draft.wallets[currency]=cap-amount+over
                        m.store._commit(draft);m._restore();saved=m.store.path.read_bytes();g.randbelow=Mock(side_effect=tickets)
                        raw=request(slot=7,actor=m.actor,indices=(),amounts=());code=result(g.handle_request(0x3e80,raw))
                        if over:self.assertLess(code,0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(draft,saved))
                        else:self.assertEqual((code,m.store.state.wallets[currency]),(0,cap))
                        cases+=1
        self.assertGreater(cases,150)

    def test_all82_full_bag_branch_capacity_and_complete_source_preservation(self):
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
    def test_real_career_session_all82_both_flags_all203_rewards_and_cold_replay(self):
        from static import test_career_session_integration as roles
        from native_role_store import save_roles
        case=roles.CareerSessionTests();case.setUp();self.addCleanup(case.tearDown)
        role=dict(case.session.roles.roles[0],career=5,level=150)
        save_roles(case.root/'offline_roles.json',[role]);actor=role['actor_id']
        session=case.fresh();case.login(session);case.select(session,role)
        store=session.active[2].store;now=[store.mono_clock()+100];wall=self.wall
        store.mono_clock=session.gifts.clock=lambda:now[0];store.wall_clock=lambda:wall[0]
        tick=60000;replays=[];seen=set();openings=0
        for tid in self.baseline['source_ids']:
            row=self.rules['items'][str(tid)]
            selections=[(None,0)]
            selections.extend(((pi,gi),ci)for pi,p in enumerate(row.get('cached_pools',[]))for gi,g in enumerate(p['groups'])for ci in range(len(g['choices'])))
            for flags in (0,1):
                for selected,index in selections:
                    tick+=1;now[0]+=5;draft=deepcopy(store.state)
                    draft.items=[NormalItem(tid,5,1,7,flags=flags)]
                    for w in ('bound_silver','bound_points','shenbing_soul','langwen_smelt_points'):draft.wallets[w]=0
                    store._commit(draft);session.active[2]._restore()
                    raw=request(tick=tick,slot=7,actor=actor,indices=(),amounts=())
                    grants,wallets,tickets,sizes,_=common.plan(row,selected=selected,index=index)
                    want=common.expected_gift(session.active[2],session.gifts,row,draft.items[0],raw,1,grants,wallets)
                    session.gifts.randbelow=Mock(side_effect=tickets)
                    self.assertEqual(result(session.handle_request(0x3e80,raw)),0,case.events[-3:])
                    self.assertEqual(store.state,want);self.assertEqual(session.gifts.randbelow.call_args_list,[call(n)for n in sizes])
                    seen.update(i.template_id for i in store.state.items);replays.append(raw);openings+=1
        self.assertEqual(seen,set(map(int,self.baseline['targets'])))
        nonce=session.session_nonce;want=deepcopy(store.state)
        from native_purchase_store import PurchaseStore
        with patch('native_mall.PurchaseStore',side_effect=lambda *a,**kw:
                   PurchaseStore(*a,**dict(kw,wall_clock=lambda:wall[0],mono_clock=lambda:now[0]))):
            session=case.fresh();session.session_nonce=nonce;case.login(session);case.select(session,role)
        store=session.active[2].store;store.mono_clock=session.gifts.clock=lambda:now[0];store.wall_clock=lambda:wall[0]
        saved=store.path.read_bytes()
        with patch.object(session.gifts,'randbelow',side_effect=AssertionError('cold session drew')):
            for raw in replays:self.assertEqual(result(session.handle_request(0x3e80,raw)),0)
        self.assertEqual(store.path.read_bytes(),saved)
        for field in ('items','wallets','receipts','gift_ready_at','next_guid'):
            self.assertEqual(getattr(store.state,field),getattr(want,field))
        self.assertEqual(openings,464)


if __name__=='__main__':unittest.main()
