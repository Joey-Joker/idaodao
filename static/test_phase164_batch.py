"""40种非商城同规则礼包的整批原始证据、事务与真实会话验收。"""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from fractions import Fraction
from pathlib import Path
import json,re,struct,unittest
from unittest.mock import Mock,call,patch

from gift_catalog import load_catalog,reward_grants
from gift_cached_random_rules import draw_cached
from gift_literal_random_rules import compile_literal_random
from gift_weighted_rules import draw_weighted
from native_items import NormalItem
from native_mall_catalog import MallCatalog
from native_purchase_store import MAX_MONEY,MAX_LINES
from static import test_phase114_batch as common
from static import test_phase131_batch as prior
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase164_literal_batch_20261204'
read=lambda p:json.loads(p.read_bytes())
canonical=lambda v:json.dumps(json.loads(json.dumps(v)),ensure_ascii=False,sort_keys=True)


def planned(rule,*,selected=None,index=0,edge=False,hit=True,batch=1):
    if rule['mode']=='native_cached_random':
        grants,wallets,tickets,sizes,outcomes=common.plan(rule,selected=selected,index=index,edge=edge,hit=hit)
        return [(g,1) for g in grants],wallets,tickets,sizes,outcomes
    grants,wallets,tickets,sizes,outcomes=prior.planned(rule,batch=batch,index=index,edge=edge)
    if len(grants)>MAX_LINES:
        merged={}
        for grant,quantity in grants:
            key=canonical(grant)
            if key in merged:merged[key]=(grant,merged[key][1]+quantity)
            else:merged[key]=(grant,quantity)
        grants=list(merged.values())
    return grants,wallets,tickets,sizes,outcomes


class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    connect=common.BatchRules.connect

    @classmethod
    def setUpClass(cls):
        cls.baseline=read(OUT/'baseline.json')
        cls.rules=load_catalog();cls.mall_catalog=MallCatalog()
        cls.rows=read(ROOT/'static/gifts/item_gift_rows.json')['items']
        cls.policies=read(ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json')

    def test_exact40_delta114_records_and_all4903_prior_rules(self):
        b=self.baseline;keys=set(map(str,b['source_ids']))
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(4943,1545))
        self.assertEqual(set(self.rules['items'])-set(b['before_rule_hashes']),keys)
        self.assertEqual(set(self.rules['unsupported']),set(b['before_pending_ids'])-keys)
        for key,digest in b['before_rule_hashes'].items():
            self.assertEqual(sha256(canonical(self.rules['items'][key]).encode()).hexdigest(),digest,key)
        for name,digest in b['raw_resources_sha256'].items():
            self.assertEqual(sha256((ROOT/name).read_bytes()).hexdigest(),digest,name)
        records=read(OUT/'original_records.json');self.assertEqual(len(records['records']),114)
        raw=(ROOT/records['source']).read_bytes()
        self.assertEqual(sha256(raw).hexdigest(),records['source_sha256'])
        for key,entry in records['records'].items():
            p=entry['policy'];self.assertEqual(len(entry['row']),233)
            self.assertEqual(sha256(raw[p['source_offset']:p['source_offset']+p['source_size']]).hexdigest(),entry['slice_sha256'])
        seen=set();todo=list(keys)
        while todo:
            key=todo.pop();self.assertNotIn(key,self.rules['unsupported'])
            if key in seen:continue
            seen.add(key);row=self.rules['items'].get(key)
            if row is not None:todo.extend(str(g['template_id']) for g in reward_grants(row))
        for key in keys:self.assertEqual(self.rules['items'][key]['script'],self.rows[key]['other_effect'])

    def test_literal_all_tickets_match_independent_raw_thresholds_and_batch_loop(self):
        for tid in self.baseline['literal_ids']:
            key=str(tid);row=self.rules['items'][key];script=self.rows[key]['other_effect']
            size=int(re.search(r'LuaRandomInt\((\d+)\)',script)[1])
            branches=[(int(v),int(t)) for v,t in re.findall(r'(?:if|elseif) a>=(\d+) then AddGoods\((\d+),1,true\)',script)]
            default=int(re.search(r'else AddGoods\((\d+),1,true\) end$',script)[1])
            want=Counter(next((t for v,t in branches if ticket>=v),default) for ticket in range(size))
            draw,=row['weighted_draws'];actual=Counter()
            for ticket in range(draw['total_weight']):
                rng=Mock(return_value=ticket);grants,_=draw_weighted(row,1,{},rng)
                (grant,n),=grants;self.assertEqual((n,grant['count'],grant['bound']),(1,1,True))
                actual[grant['template_id']]+=1
            self.assertEqual({k:Fraction(v,draw['total_weight']) for k,v in actual.items()},
                             {k:Fraction(v,size) for k,v in want.items()},key)
        row=self.rules['items']['2100207'];draw,=row['weighted_draws']
        actual=Counter()
        for ticket in range(1000):
            grants,_=draw_weighted(row,1,{},lambda n,t=ticket:t)
            actual[grants[0][0]['template_id']]+=1
        self.assertEqual(actual,Counter({150263:151,150245:300,150261:549}))
        self.assertTrue(draw['batch_scaled']);self.assertEqual(row['batch_max'],999)

    def test_all40_both_flags_default_single_max_rollback_retry_hot_cold(self):
        count=0
        for tid in self.baseline['source_ids']:
            row=self.rules['items'][str(tid)]
            for flags in (0,1):
                for batch in sorted({0,1,row['batch_max']}):
                    with self.subTest(source=tid,flags=flags,batch=batch):
                        quantity=batch or 1;label=f'atomic-{tid}-{flags}-{batch}'
                        m,g,_=self.connect(tid,flags=flags,count=quantity,label=label)
                        m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                        raw=request(slot=7,batch=batch,actor=m.actor,indices=(),amounts=())
                        grants,wallets,tickets,sizes,_=planned(row,batch=quantity)
                        want=prior.expected(m,g,row,before.items[0],raw,quantity,grants,wallets)
                        g.randbelow=Mock(side_effect=tickets)
                        with patch('native_purchase_store.os.replace',side_effect=OSError('phase164 grouped save')) as failed:
                            self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                        self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                        g.randbelow=Mock(side_effect=tickets)
                        self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:])
                        self.assertEqual(m.store.state,want);self.assertEqual(g.randbelow.call_args_list,[call(n) for n in sizes])
                        saved=m.store.path.read_bytes()
                        with patch.object(g,'randbelow',side_effect=AssertionError('hot replay redrew')):
                            self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
                        self.assertEqual((m.store.state,m.store.path.read_bytes()),(want,saved))
                        cold,h,_=self.connect(tid,flags=flags,count=quantity,label=label)
                        want.items.sort(key=lambda i:i.position);self.assertEqual(cold.store.state,want)
                        with patch.object(h,'randbelow',side_effect=AssertionError('cold replay redrew')):
                            self.assertEqual(result(h.handle_request(0x3e80,raw)),0)
                        self.assertEqual(cold.store.path.read_bytes(),saved);count+=1
        self.assertEqual(count,162)

    def test_all_random_branches_both_interval_edges_and_flags(self):
        cases=0
        for tid in self.baseline['source_ids']:
            row=self.rules['items'][str(tid)];branches=[]
            for pi,pool in enumerate(row.get('cached_pools',[])):
                for gi,group in enumerate(pool['groups']):
                    branches.extend(((pi,gi),i,hit) for i in range(len(group['choices'])) for hit in ([True,False] if group['probability']['numerator']<group['probability']['denominator'] else [True]))
            for draw in row.get('weighted_draws',[]):branches.extend((None,i,True) for i in range(len(draw['choices'])))
            for selected,index,hit in branches:
                for edge in (False,True):
                    grants,wallets,tickets,sizes,outcomes=planned(row,selected=selected,index=index,edge=edge,hit=hit)
                    rng=Mock(side_effect=tickets)
                    if row['mode']=='native_cached_random':
                        got,results,money=draw_cached(row,rng,include_wallets=True)
                        self.assertEqual((got,results,money),(grants,outcomes,wallets))
                    else:self.assertEqual(draw_weighted(row,1,{},rng),(grants,outcomes))
                    self.assertEqual(rng.call_args_list,[call(n) for n in sizes])
                    for flags in (0,1):
                        label=f'branch-{tid}-{selected}-{index}-{hit}-{edge}-{flags}'
                        m,g,_=self.connect(tid,flags=flags,label=label)
                        raw=request(slot=7,actor=m.actor,indices=(),amounts=())
                        want=prior.expected(m,g,row,m.store.state.items[0],raw,1,grants,wallets)
                        g.randbelow=Mock(side_effect=tickets)
                        self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:])
                        self.assertEqual(m.store.state,want);cases+=1
        self.assertGreater(cases,400)

    def test_all40_level_batch_exact_cooldown_and_instance_expiry(self):
        for tid in self.baseline['source_ids']:
            row=self.rules['items'][str(tid)]
            for tag,level,batch in (('level',row['min_level']-1,1),('batch',150,row['batch_max']+1)):
                m,g,_=self.connect(tid,label=f'{tag}-{tid}',level=level)
                m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch.object(g,'randbelow',side_effect=AssertionError('invalid request drew')):
                    self.assertLess(result(g.handle_request(0x3e80,request(slot=7,batch=batch,actor=m.actor,indices=(),amounts=()))),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            self.mono[0]=100.;m,g,_=self.connect(tid,count=2,label=f'cd-{tid}')
            _,_,tickets,_,_=planned(row);g.randbelow=Mock(side_effect=tickets)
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
                m.store._commit(draft);m._restore();before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                raw=request(slot=7,actor=m.actor,indices=(),amounts=());g.randbelow=Mock(side_effect=tickets)
                response=result(g.handle_request(0x3e80,raw))
                if delta<=0:
                    self.assertLess(response,0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                else:
                    self.assertEqual(response,0);saved=m.store.path.read_bytes();self.wall[0]+=2
                    with patch.object(g,'randbelow',side_effect=AssertionError('expired receipt redrew')):self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
                    self.assertEqual(m.store.path.read_bytes(),saved)

    def test_all_fixed_wallet_caps_and_full_bag_rejections_keep_complete_gift(self):
        for tid in self.baseline['source_ids']:
            row=self.rules['items'][str(tid)]
            if row['mode']!='native_simple_rewards':continue
            caps={v['currency']:v['maximum'] for v in row.get('wallet_capacity_checks',[])}
            caps['bound_points']=MAX_MONEY
            for wallet in row['wallet_grants']:
                for over in (0,1):
                    m,g,_=self.connect(tid,label=f'cap-{tid}-{wallet["currency"]}-{over}')
                    draft=deepcopy(m.store.state);draft.wallets[wallet['currency']]=caps[wallet['currency']]-wallet['count']+over
                    m.store._commit(draft);m._restore();saved=m.store.path.read_bytes()
                    response=result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=())))
                    if over:self.assertLess(response,0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(draft,saved))
                    else:self.assertEqual((response,m.store.state.wallets[wallet['currency']]),(0,caps[wallet['currency']]))
            m,g,_=self.connect(tid,count=2,label=f'full-{tid}',free=[])
            m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            self.assertLess(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0)
            self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))

    def test_new_literal_rewards_reject_unknown_lifetime_and_limit_changes(self):
        audit=read(ROOT/'static/mall/original_resource_audit_20261111.json');audit['item_policies']=self.policies
        for tid in self.baseline['literal_ids']:
            row=self.rows[str(tid)];target=str(reward_grants(self.rules['items'][str(tid)])[0]['template_id'])
            for field,value in (('expire_type',2),('expire_duration',1),('count_limit_id',1)):
                local=deepcopy(audit);local['item_policies'][target][field]=value
                with self.assertRaises(ValueError):compile_literal_random(row,self.mall_catalog.items,local,decoded_pools={})

    def test_confirmed_date_rewards_unset_explicit_deadlines_and_unknown_controls(self):
        from native_item_lifetime import LOCAL_DATE_ITEMS,rules,initial_fields,activate
        fields=('expire_type','expire_duration','expire_type2','expire_duration2',
                'expire_cron_bytes','expire_cron2_bytes')
        original=rules();checked=set()
        for tid in self.baseline['literal_ids']:
            for grant in reward_grants(self.rules['items'][str(tid)]):
                key=str(grant['template_id'])
                if key not in original:continue
                checked.add(int(key));self.assertEqual(tuple(self.policies[key][f] for f in fields),(1,0,0,0,0,0))
                self.assertEqual(initial_fields(int(key),1000),(0,0))
                for delta in (0,1,-1):
                    item=NormalItem(int(key),5,1,7,expire_time=1000+delta)
                    if delta<=0:
                        with self.assertRaisesRegex(ValueError,'item_expired'):activate(item,1000)
                    else:self.assertEqual(activate(item,1000),item)
                item=NormalItem(int(key),5,1,7);self.assertEqual(activate(item,1000),item)
                for field in fields[1:]:
                    bad=deepcopy(original);bad[key][field]=1
                    with patch('native_item_lifetime.rules',return_value=bad):
                        with self.assertRaisesRegex(ValueError,'not_recovered'):initial_fields(int(key),1000)
        self.assertEqual(checked,LOCAL_DATE_ITEMS);self.assertEqual(len(checked),15)
        for key,policy in original.items():
            if policy['expire_type']==1 and int(key) not in checked:
                with self.assertRaisesRegex(ValueError,'not_recovered'):initial_fields(int(key),1000)

    def test_real_session_all40_both_flags_cold_replay_and_two_market_consumers(self):
        from static import test_career_session_integration as roles
        from static import test_native_market as market
        from static.test_npc_shops import req as shop_request
        from native_role_store import save_roles
        case=roles.CareerSessionTests();case.setUp();self.addCleanup(case.tearDown)
        role=dict(case.session.roles.roles[0],career=5,level=150)
        save_roles(case.root/'offline_roles.json',[role]);actor=role['actor_id']
        session=case.fresh();case.login(session);case.select(session,role)
        store=session.active[2].store;now=[store.mono_clock()+100]
        store.mono_clock=session.gifts.clock=lambda:now[0]
        tick=50000;replays=[];count=0
        for tid in self.baseline['source_ids']:
            row=self.rules['items'][str(tid)]
            for flags in (0,1):
                tick+=1;now[0]+=5
                draft=deepcopy(store.state);draft.items=[NormalItem(tid,5,1,7,flags=flags)]
                store._commit(draft);session.active[2]._restore()
                raw=request(tick=tick,slot=7,actor=actor,indices=(),amounts=())
                grants,wallets,tickets,_,_=planned(row)
                want=prior.expected(session.active[2],session.gifts,row,draft.items[0],raw,1,grants,wallets)
                session.gifts.randbelow=Mock(side_effect=tickets)
                self.assertEqual(result(session.handle_request(0x3e80,raw)),0,case.events[-3:])
                self.assertEqual(store.state,want);replays.append(raw);count+=1
        self.assertEqual(count,80)
        nonce=session.session_nonce
        session=case.fresh();session.session_nonce=nonce
        case.login(session);case.select(session,role);store=session.active[2].store
        store.mono_clock=session.gifts.clock=lambda:now[0]
        saved=store.path.read_bytes()
        with patch.object(session.gifts,'randbelow',side_effect=AssertionError('cold session redrew')):
            for raw in replays:self.assertEqual(result(session.handle_request(0x3e80,raw)),0)
        self.assertEqual(store.path.read_bytes(),saved)
        for tid,batch,shop,shelf,cost,reward in ((2100207,10,4104,15764,150263,111403),(88398,1,4014,3516,2400020,2400007)):
            now[0]+=5;tick+=1;draft=deepcopy(store.state);draft.items=[NormalItem(tid,5,batch,7,flags=1)]
            store._commit(draft);session.active[2]._restore()
            row=self.rules['items'][str(tid)];_,_,tickets,_,_=planned(row,batch=batch)
            session.gifts.randbelow=Mock(side_effect=tickets)
            self.assertEqual(result(session.handle_request(0x3e80,request(tick=tick,slot=7,batch=batch,actor=actor,indices=(),amounts=()))),0)
            before=sum(i.count for i in store.state.items if i.template_id==cost)
            session.handle_request(0x37de,market.group([shop],sequence=tick+1,actor=actor))
            buy=bytearray(shop_request(2,0,shop,shelf,1,sequence=tick+2))
            buy[16:24]=actor.to_bytes(8,'big');buy=bytes(buy)
            self.assertEqual(market.error(session.handle_request(0x37de,buy)),0)
            unit=session.market.offers[shelf].unit_price
            self.assertEqual(sum(i.count for i in store.state.items if i.template_id==cost),before-unit)
            self.assertTrue(any(i.template_id==reward for i in store.state.items));tick+=3
        complete=deepcopy(store.state);complete.items.sort(key=lambda item:item.position)
        complete.gift_ready_at={tid:end for tid,end in complete.gift_ready_at.items() if end>now[0]}
        cold=case.fresh();case.login(cold);case.select(cold,role)
        self.assertEqual(cold.active[2].store.state,complete)
