"""21种非商城来源、原日历及身份工具统一验收。"""
from collections import Counter,defaultdict
from copy import deepcopy
from dataclasses import replace
from datetime import datetime,timedelta,timezone
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
import json,struct,unittest
from unittest.mock import Mock,call,patch
from gift_catalog import load_catalog,reward_grants
from gift_cached_random_rules import compile_cached,draw_cached,LIFETIME
from gift_inventory_rules import resources,compile_original,apply_rules
from native_item_lifetime import initial_fields,activate,rules as lifetime_rules
from native_items import NormalItem,EquipmentItem
from native_mall_catalog import MallCatalog
from native_purchase_store import MAX_MONEY,Offer,PurchaseStore
from static import test_phase114_batch as common
from static import test_phase167_batch as previous
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
import identity_tools
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase185_inventory_batch_20261205'
read=lambda p:json.loads(p.read_bytes())
canonical=lambda v:json.dumps(v,ensure_ascii=False,sort_keys=True)
expected_gift=previous.expected_gift


class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    connect=previous.BatchRules.connect

    @classmethod
    def setUpClass(cls):
        cls.baseline=read(OUT/'baseline.json');cls.rules=load_catalog();cls.mall_catalog=MallCatalog()
        cls.original=resources();cls.rows=read(ROOT/'static/gifts/item_gift_rows.json')['items']
        cls.policies=read(ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json')
        cls.policies.update({k:v['policy']for k,v in cls.original['identity_tools'].items()})
        cls.samples=cls.baseline['scenarios']

    def test_complete21_nonmall_delta_all5496_prior_rules_and_original_records(self):
        b=self.baseline;keys=set(map(str,b['source_ids']))
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(5517,971))
        self.assertEqual(b['outside_direct_mall_ids'],b['source_ids'])
        self.assertEqual(set(self.rules['items'])-b['before_rule_hashes'].keys(),keys)
        self.assertEqual(set(self.rules['unsupported']),set(b['before_pending_ids'])-keys)
        for k,h in b['before_rule_hashes'].items():self.assertEqual(sha256(canonical(self.rules['items'][k]).encode()).hexdigest(),h,k)
        for k,v in b['expected_rules'].items():self.assertEqual(self.rules['items'][k],v,k)
        old=read(OUT/'inventory_gift_resources_20261204.json.before')
        self.assertEqual((len(old['sources']),len(self.original['sources'])),(553,574))
        for field,values in old.items():
            if isinstance(values,dict):
                for k,v in values.items():self.assertEqual(self.original[field][k],v,(field,k))
            else:self.assertEqual(self.original[field],values)
        raw=read(OUT/'original_records.json')
        self.assertEqual((len(raw['records']),len(raw['equipment_slices']),len(raw['identity_tools'])),(83,13,12))
        self.assertTrue(all(len(e['row'])==233 for e in raw['records'].values()))
        self.assertEqual(raw['pool_redecode']['rows'],1685)
        self.assertTrue(raw['pool_redecode']['eof']and raw['pool_redecode']['all_rows_equal'])
        self.assertEqual(raw['split_pool_redecode']['rows'],33)
        self.assertTrue(raw['split_pool_redecode']['eof']and raw['split_pool_redecode']['all_rows_equal'])
        self.assertEqual(len(raw['split_pool_redecode']['pools']),8)
        self.assertEqual(set(self.original['identity_tools']),set(b['identity_tools']))
        for k,v in self.original['identity_tools'].items():
            self.assertEqual(v['row'],identity_tools.row(int(k)))
            self.assertEqual(v['row'],raw['identity_tools'][k])
            self.assertEqual((v['item']['kind'],v['item']['source_table']),('equipment',0x2b0))
            self.assertEqual(self.mall_catalog.policies[int(k)],identity_tools.policies()[int(k)])
        self.assertEqual(b['prior_lifetime_intersections'],{})

    def test_source_pool_identity_and_unknown_controls_still_rejected(self):
        items=deepcopy(self.mall_catalog.items)
        items.update({k:v['item']for k,v in self.original['identity_tools'].items()})
        audit=read(ROOT/'static/mall/original_resource_audit_20261111.json')
        audit.update(item_policies=self.policies,npc_drop_client=dict(matches=[]))
        pools={int(k):v for k,v in self.original['pools'].items()}
        life={k:{f:p[f]or 0 for f in LIFETIME[:-1]}for k,p in lifetime_rules().items()}
        for key in map(str,self.baseline['source_ids']):
            with self.assertRaisesRegex(ValueError,'source changed'):compile_original(dict(self.rows[key],other_effect='evil()'),items,audit,pools,life)
        for tid in range(1200023,1200031):
            key=str(tid);saved=self.original['sources'][key]
            self.assertEqual((saved['compiler'],saved['base_compiler']),('growth_composite','cached'))
            self.assertEqual(saved['growth_required'],saved['expected_rule']['wallet_grants'][-1]['count'])
            self.assertIn(str(saved['growth_required']),self.rows[key]['condition'])
            for field,value in [('m_enDispatchMode',1),('is_limitplay',4),('m_training_nodrop',True)]:
                changed=deepcopy(pools);changed[tid][field]=value
                with self.assertRaises(ValueError):compile_cached(dict(self.rows[key],other_effect=f'LuaActorUseRandomBox({tid})',condition=''),items,audit,decoded_pools=changed)
        for key in self.baseline['identity_tools']:
            altered=deepcopy(self.original);altered['identity_tools'][key]['row']['name']='changed'
            with patch('gift_inventory_rules.resources',return_value=altered):
                with self.assertRaisesRegex(ValueError,'identity equipment changed'):apply_rules(deepcopy(self.rules))
        for key in ('2002025','2500025','2500026','2500027','2500028','2500029','2400233','2400234','2400235','2400236'):
            self.assertIn(key,self.rules['unsupported'])

    def test_all13_get_date_lifetimes_delivery_cold_and_exact_expiry(self):
        for key,p in self.baseline['new_lifetimes'].items():
            now=self.wall[0];tid=int(key);get=p['expire_type']==2;duration=p['expire_duration']
            self.assertEqual(p,{f:self.policies[key][f]for f in LIFETIME[:-1]})
            self.assertEqual(initial_fields(tid,now),(int(now)+duration,0)if get else(0,0))
            m,_,_=self.connect(1000623,label=f'life-{tid}');m.store.policies.update(self.mall_catalog.policies)
            draft=deepcopy(m.store.state);draft.items=[]
            m.store._deliver(draft,Offer('lifetime',tid,1,'points',0,1),1);m.store._commit(draft);m._restore()
            item,=m.store.state.items;self.assertEqual((item.expire_time,item.expire_duration),initial_fields(tid,now))
            loaded=PurchaseStore(m.store.path,m.actor,self.mall_catalog.policies,wall_clock=lambda:now,mono_clock=lambda:self.mono[0])
            self.assertEqual(loaded.state.items,[item])
            if get:
                self.assertEqual(activate(item,item.expire_time-1),item)
                with self.assertRaisesRegex(ValueError,'item_expired'):activate(item,item.expire_time)
                with self.assertRaisesRegex(ValueError,'legacy_get_birth_time_missing'):activate(replace(item,expire_time=0),now)
            else:
                self.assertEqual(activate(item,now),item)
                with self.assertRaisesRegex(ValueError,'item_expired'):activate(replace(item,expire_time=int(now)),now)

    def test_all6_calendar_deadlines_every_weekday_boundaries_and_missing_birth(self):
        zone=timezone(timedelta(hours=8));cases=0
        for key,entry in self.baseline['calendar_lifetimes'].items():
            tid=int(key);cron=entry['cron'];self.assertEqual(entry['lifetime'],{f:self.policies[key][f]for f in LIFETIME[:-1]})
            for day in range(7):
                for hour in(0,8,12,23):
                    now=datetime(2026,12,7+day,hour,0,tzinfo=zone)
                    if tid==88143:
                        wanted=now.replace(hour=0,minute=1,second=0)
                        if wanted<=now:wanted+=timedelta(days=1)
                    else:
                        wanted=now.replace(hour=int(cron[4]),minute=int(cron[5]),second=0)+timedelta(days=(int(cron[3])-now.isoweekday())%7)
                        if wanted<=now:wanted+=timedelta(days=7)
                    self.assertEqual(initial_fields(tid,now.timestamp()),(int(wanted.timestamp()),0));cases+=1
            stamp=int(wanted.timestamp());end,duration=initial_fields(tid,stamp-1)
            self.assertEqual((end,duration),(stamp,0))
            self.assertEqual(initial_fields(tid,stamp)[0],stamp+(86400 if tid==88143 else 604800))
            item=NormalItem(tid,700,1,0,expire_time=end)
            self.assertEqual(activate(item,end-1),item)
            with self.assertRaisesRegex(ValueError,'item_expired'):activate(item,end)
            with self.assertRaisesRegex(ValueError,'legacy_calendar_birth_time_missing'):activate(replace(item,expire_time=0),end-1)
        self.assertEqual(cases,168);print('PHASE185_CALENDAR_BOUNDARIES',cases)

    def test_three_original_weekly_limits_exact_cap_rollover_disk_failure_and_cold(self):
        import identity_vitality_items as counts
        for tid in(2460029,10530024,10530025):
            row=self.rules['items'][str(tid)];limit=row['item_use_limit'];lid=str(limit['id'])
            for flags in(0,1):
                label=f'cap-{tid}-{flags}';m,g,_=self.connect(tid,flags=flags,count=2,label=label)
                draft=deepcopy(m.store.state);period=counts.period_keys(int(self.wall[0]),limit)
                state=counts.validate_state({});state['last_ms']=int(self.wall[0]*1000)
                state['counts'][lid]=dict(day_key=period['day'],week_key=period['week'],day_count=0,week_count=limit['week_limit']-1)
                draft.identity['activities']['vitality_items']=state;m.store._commit(draft);m._restore()
                raw=request(slot=7,actor=m.actor,indices=(),amounts=())
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch('native_purchase_store.os.replace',side_effect=OSError('phase185 cap'))as failed:self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
                self.assertEqual(m.store.state.identity['activities']['vitality_items']['counts'][lid]['week_count'],limit['week_limit'])
                self.mono[0]+=1;raw2=request(tick=2,slot=7,actor=m.actor,indices=(),amounts=())
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                self.assertLess(result(g.handle_request(0x3e80,raw2)),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                cold,h,_=self.connect(tid,flags=flags,label=label);self.assertEqual(result(h.handle_request(0x3e80,raw)),0)
                self.assertEqual(cold.store.path.read_bytes(),saved)
                old_wall=self.wall[0];self.wall[0]+=7*86400;self.mono[0]+=1
                draft=deepcopy(cold.store.state);end,duration=initial_fields(tid,self.wall[0])
                source=next(i for i in draft.items if i.template_id==tid)
                draft.items[draft.items.index(source)]=replace(source,expire_time=end,expire_duration=duration)
                cold.store._commit(draft);cold._restore()
                self.assertEqual(result(h.handle_request(0x3e80,request(tick=3,slot=7,actor=m.actor,indices=(),amounts=()))),0)
                self.assertEqual(cold.store.state.identity['activities']['vitality_items']['counts'][lid]['week_count'],1)
                self.wall[0]=old_wall

    def test_all_sources_bag_invalid_batch_levels_and_explicit_expiry(self):
        for si,s in enumerate(self.samples):
            tid=s['source'];row=s['rule'];level=s['min_level']
            for tag,batch,delta,full in(('batch',2,None,False),('expired',1,0,False),('after',1,-1,False),('bag',1,None,True)):
                quantity=min(2,self.mall_catalog.policies[tid].stack_limit)
                m,g,_=self.connect(tid,count=quantity,level=level,label=f'{tag}-{si}',free=[]if full else None)
                if delta is not None:
                    draft=deepcopy(m.store.state);draft.items[0]=replace(draft.items[0],expire_time=int(self.wall[0])+delta);m.store._commit(draft);m._restore()
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes();grants,wallets,tickets,_,_=common.plan(row);g.randbelow=Mock(side_effect=tickets)
                code=result(g.handle_request(0x3e80,request(slot=7,batch=batch,actor=m.actor,indices=(),amounts=())))
                slots=sum((grant['count']+self.mall_catalog.policies[grant['template_id']].stack_limit-1)//self.mall_catalog.policies[grant['template_id']].stack_limit for grant in grants)
                if tag=='bag'and slots<=int(quantity==1):self.assertEqual(code,0)
                else:self.assertLess(code,0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            if level>1:
                m,g,_=self.connect(tid,level=level-1,label=f'level-{tid}');before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                self.assertLess(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))

    def test_all12_actual_identity_wear_unwear_flags_atomic_retry_cold_and_deadlines(self):
        from static.identity import test_native_identity as fixtures
        from native_identity import Identity
        cases=0
        for key in self.baseline['identity_tools']:
            tid=int(key);row=identity_tools.row(tid);slot=row['equipment']['positions'][0]
            for flags in(0,1):
                f=fixtures.NativeIdentityTests();f.policies=self.mall_catalog.policies;f.setUp();self.addCleanup(f.doCleanups)
                now=[1796011200.];f.mall.store.wall_clock=lambda:now[0]
                draft=deepcopy(f.mall.store.state);f.mall.store._deliver(draft,Offer('tool',tid,1,'points',0,flags),1)
                f.mall.store._commit(draft);item,=f.mall.store.state.items
                raw=fixtures.request(0x3e80,struct.pack('>BBHBHHi',1,2,item.position,7,slot,0,33),10)
                before,saved=deepcopy(f.mall.store.state),f.path.read_bytes()
                with patch('native_purchase_store.os.replace',side_effect=OSError('phase185 tool'))as failed:
                    with self.assertRaises(OSError):f.identity.handle_request(0x3e80,raw)
                self.assertTrue(failed.called);self.assertEqual((f.mall.store.state,f.path.read_bytes()),(before,saved))
                packets=f.identity.handle_request(0x3e80,raw);self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x3e81 and p[13:17]==bytes(4)for p in packets))
                worn,=f.mall.store.state.equipped;self.assertEqual((worn.template_id,worn.container,worn.position),(tid,7,slot))
                self.assertEqual((worn.expire_time,worn.expire_duration),(item.expire_time,item.expire_duration))
                self.assertEqual(bool(worn.flags&1),bool(flags or row['equipment']['binding']in(1,2)))
                saved=f.path.read_bytes();f.identity.handle_request(0x3e80,raw);self.assertEqual(f.path.read_bytes(),saved)
                loaded=PurchaseStore(f.path,fixtures.ACTOR,self.mall_catalog.policies,wall_clock=lambda:now[0],mono_clock=lambda:100)
                self.assertEqual(loaded.state,f.mall.store.state);f.mall.store=loaded
                f.identity=Identity(f.c,lambda *a,**kw:None,clock=lambda:1000)
                f.identity.handle_request(0x3e80,raw);self.assertEqual(f.path.read_bytes(),saved)
                if item.expire_time:
                    now[0]=item.expire_time-1;identity_tools.require_eligible(tid,slot,dict(f.c.role,core=f.identity.state['core']),item=worn,now=now[0])
                    now[0]+=1
                    with self.assertRaisesRegex(ValueError,'item_expired'):identity_tools.require_eligible(tid,slot,dict(f.c.role,core=f.identity.state['core']),item=worn,now=now[0])
                    with self.assertRaisesRegex(ValueError,'legacy_get_birth_time_missing'):identity_tools.require_eligible(tid,slot,dict(f.c.role,core=f.identity.state['core']),item=replace(worn,expire_time=0),now=now[0])
                remove=fixtures.request(0x3e80,struct.pack('>BBHBHHi',1,7,slot,2,3,0,33),11)
                f.identity.handle_request(0x3e80,remove);returned,=f.mall.store.state.items
                self.assertEqual((returned.guid,returned.expire_time,returned.expire_duration),(item.guid,item.expire_time,item.expire_duration));self.assertEqual(f.mall.store.state.equipped,[])
                if item.expire_time:
                    saved=f.path.read_bytes();before=deepcopy(f.mall.store.state)
                    again=fixtures.request(0x3e80,struct.pack('>BBHBHHi',1,2,3,7,slot,0,33),12)
                    f.identity.handle_request(0x3e80,again);self.assertEqual((f.mall.store.state,f.path.read_bytes()),(before,saved))
                cases+=1
        self.assertEqual(cases,24);print('PHASE185_REAL_TOOL_TRANSFERS',cases)

    def test_all_fishing_rods_actual_adapter_allows_before_and_rejects_exact_expiry(self):
        from native_identity_fishing import Fishing
        cases=0
        role=dict(career=5,level=130,model='00000000',core=dict(identities=[]))
        for key in self.baseline['identity_tools']:
            row=identity_tools.row(int(key))
            if 4 not in row['equipment']['positions']:continue
            end,duration=initial_fields(int(key),1000);item=EquipmentItem(int(key),300,4,0,container=7,expire_time=end,expire_duration=duration)
            now=[end-1 if end else 1000]
            host=SimpleNamespace(role=role,state=dict(core=role['core']),mall=SimpleNamespace(store=SimpleNamespace(state=SimpleNamespace(equipped=[item]),wall_clock=lambda:now[0])))
            fishing=object.__new__(Fishing);fishing.h=host
            self.assertEqual(fishing._tools(),(int(key),0))
            if end:
                now[0]=end
                with self.assertRaisesRegex(ValueError,'item_expired'):fishing._tools()
            cases+=1
        self.assertEqual(cases,11)

    def test_all11_rods_complete_real_fishing_settlement_and_expired_cast(self):
        from static.identity import test_native_identity_fishing as fixtures
        cases=0
        for key in self.baseline['identity_tools']:
            row=identity_tools.row(int(key))
            if 4 not in row['equipment']['positions']:continue
            f=fixtures.NativeFishingTests();f.policies=self.mall_catalog.policies;f.setUp();self.addCleanup(f.doCleanups)
            f.mall.store.wall_clock=lambda:f.now
            end,duration=initial_fields(int(key),f.now)
            draft=deepcopy(f.mall.store.state);draft.equipped=[EquipmentItem(int(key),500,4,0,container=7,expire_time=end,expire_duration=duration)]
            f.mall.store._commit(draft)
            fish,raw=f.pulling();packets=f.identity.handle_request(0x6403,raw)
            self.assertIn(0x640d,[int.from_bytes(p[4:8],'big')for p in packets])
            self.assertTrue(any(i.template_id==int(fish['nItemId'])for i in f.mall.store.state.items))
            saved=f.path.read_bytes();f.identity.handle_request(0x6403,raw);self.assertEqual(f.path.read_bytes(),saved)
            loaded=PurchaseStore(f.path,fixtures.ACTOR,self.mall_catalog.policies,wall_clock=lambda:f.now,mono_clock=lambda:100)
            self.assertEqual(loaded.state,f.mall.store.state)
            if end:
                f.now=end;before=deepcopy(f.mall.store.state);saved=f.path.read_bytes()
                f.cast(flow=10);self.assertEqual((f.mall.store.state,f.path.read_bytes()),(before,saved))
            cases+=1
        self.assertEqual(cases,11);print('PHASE185_COMPLETE_FISHING_RODS',cases)


    def test_all21_intervals_flags_default_single_atomic_retry_hot_and_cold(self):
            count=0
            for si,s in enumerate(self.samples):
                tid=s["source"];row=s["rule"]
                for endpoint,level in enumerate((s["min_level"],s["max_level"])):
                    for flags in (0,1):
                        for batch in (0,1):
                            label=f"atomic-{si}-{endpoint}-{level}-{flags}-{batch}"
                            m,g,_=self.connect(tid,level=level,flags=flags,label=label)
                            m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                            raw=request(slot=7,batch=batch,actor=m.actor,indices=(),amounts=())
                            grants,wallets,tickets,sizes,_=common.plan(row)
                            want=expected_gift(m,g,row,before.items[0],raw,1,grants,wallets);g.randbelow=Mock(side_effect=tickets)
                            with patch("native_purchase_store.os.replace",side_effect=OSError("phase185 save"))as failed:
                                self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                            self.assertTrue(failed.called,(tid,level,flags,batch,self.events[-1:]));self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                            g.randbelow=Mock(side_effect=tickets)
                            self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:]);self.assertEqual(m.store.state,want)
                            self.assertEqual(g.randbelow.call_args_list,[call(n)for n in sizes]);saved=m.store.path.read_bytes()
                            with patch.object(g,"randbelow",side_effect=AssertionError("hot redraw")):
                                self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
                            self.assertEqual((m.store.state,m.store.path.read_bytes()),(want,saved))
                            cold,h,_=self.connect(tid,level=level,flags=flags,label=label);want.items.sort(key=lambda i:i.position)
                            self.assertEqual(cold.store.state,want)
                            with patch.object(h,"randbelow",side_effect=AssertionError("cold redraw")):
                                self.assertEqual(result(h.handle_request(0x3e80,raw)),0)
                            self.assertEqual(cold.store.path.read_bytes(),saved);count+=1
            self.assertEqual(count,168);print("PHASE185_ATOMIC_COLD",count)


    def test_all_original_weight_edges_probability_hit_miss_flags_and_entire_result(self):
            cases=0
            for si,s in enumerate(self.samples):
                tid=s["source"];row=s["rule"]
                for pi,pool in enumerate(row.get("cached_pools",[])):
                    for gi,group in enumerate(pool["groups"]):
                        for ci in range(len(group["choices"])):
                            for edge in (False,True):
                                for hit in ([False,True]if group["probability"]["numerator"]<group["probability"]["denominator"]else[True]):
                                    grants,wallets,tickets,sizes,outcomes=common.plan(row,selected=(pi,gi),index=ci,edge=edge,hit=hit)
                                    rng=Mock(side_effect=tickets)
                                    self.assertEqual(draw_cached(row,rng,include_wallets=True),([(g,1)for g in grants],outcomes,wallets[len(row.get("wallet_grants",[])):]))
                                    self.assertEqual(rng.call_args_list,[call(n)for n in sizes])
                                    for flags in (0,1):
                                        m,g,_=self.connect(tid,level=s["min_level"],flags=flags,label=f"branch-{cases}")
                                        raw=request(slot=7,actor=m.actor,indices=(),amounts=());g.randbelow=Mock(side_effect=tickets)
                                        want=expected_gift(m,g,row,m.store.state.items[0],raw,1,grants,wallets)
                                        self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:]);self.assertEqual(m.store.state,want);cases+=1
            self.assertEqual(cases,self.baseline["branch_cases"]);print("PHASE185_WEIGHT_BOUNDARIES",cases)


    def test_all21_wallet_exact_cap_and_one_over_preserve_whole_gift(self):
            cases=0
            for si,s in enumerate(self.samples):
                row=s["rule"];selections=[(None,0)]
                selections.extend(((pi,gi),ci)for pi,p in enumerate(row.get("cached_pools",[]))for gi,g in enumerate(p["groups"])for ci,c in enumerate(g["choices"])if c.get("wallet_grants"))
                for selected,index in selections:
                    _,wallets,tickets,_,_=common.plan(row,selected=selected,index=index);totals=Counter()
                    for w in wallets:totals[w["currency"]]+=w["count"]
                    caps={w["currency"]:w["maximum"]for w in row.get("wallet_capacity_checks",[])}
                    for currency,amount in totals.items():
                        for over in(0,1):
                            m,g,_=self.connect(s["source"],level=s["min_level"],label=f"wallet-{cases}")
                            cap=unbound_silver_limits()[s["min_level"]-1]if currency=="silver"else caps.get(currency,MAX_MONEY)
                            self.assertGreaterEqual(cap,amount)
                            draft=deepcopy(m.store.state);draft.wallets[currency]=cap-amount+over;m.store._commit(draft);m._restore()
                            saved=m.store.path.read_bytes();g.randbelow=Mock(side_effect=tickets)
                            code=result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=())))
                            if over:self.assertLess(code,0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(draft,saved))
                            else:self.assertEqual((code,m.store.state.wallets[currency]),(0,cap))
                            cases+=1
            self.assertGreater(cases,20);print("PHASE185_WALLETS",cases)


    @patch.dict("native_welfare.Welfare.__init__.__kwdefaults__",clock=lambda:1796011200.)
    def test_real_career_all21_sources_both_flags_all87_rewards_and_cold_receipts(self):
            from dataclasses import asdict
            from static import test_career_session_integration as roles
            from native_role_store import save_roles
            from native_purchase_store import PurchaseStore
            case=roles.CareerSessionTests();case.setUp();self.addCleanup(case.tearDown)
            grouped=defaultdict(list)
            for s in self.samples:grouped[s["min_level"]].append(s)
            seen=set();openings=0;tick=70000;segments=0
            for level,samples in sorted(grouped.items()):
                role=dict(case.session.roles.roles[0],career=5,level=level);save_roles(case.root/"offline_roles.json",[role])
                session=case.fresh();case.login(session);case.select(session,role);actor=role["actor_id"]
                store=session.active[2].store;now=[store.mono_clock()+100];wall=self.wall
                store.mono_clock=session.gifts.clock=lambda:now[0];store.wall_clock=lambda:wall[0]
                base_identity=deepcopy(store.state.identity);nonce=session.session_nonce;replays=[]
                def cold_replay():
                    nonlocal session,store,segments
                    want=deepcopy(store.state);want.items.sort(key=lambda i:i.position)
                    with patch("native_mall.PurchaseStore",side_effect=lambda *a,**kw:PurchaseStore(*a,**dict(kw,wall_clock=lambda:wall[0],mono_clock=lambda:now[0]))):
                        session=case.fresh();session.session_nonce=nonce;case.login(session);case.select(session,role)
                    store=session.active[2].store;store.mono_clock=session.gifts.clock=lambda:now[0];store.wall_clock=lambda:wall[0]
                    for field in("items","wallets","receipts","gift_ready_at","next_guid"):
                        self.assertEqual(getattr(store.state,field),getattr(want,field))
                    before,saved=deepcopy(store.state),store.path.read_bytes()
                    with patch.object(session.gifts,"randbelow",side_effect=AssertionError("real cold redraw")),patch.object(session.family_wine,"randbelow",side_effect=AssertionError("family cold redraw")):
                        for raw in replays:self.assertEqual(result(session.handle_request(0x3e80,raw)),0)
                    self.assertEqual((store.state,store.path.read_bytes()),(before,saved));segments+=1;replays.clear()
                    draft=deepcopy(store.state);draft.receipts.clear();store._commit(draft);session.active[2]._restore()
                for s in samples:
                    tid=s["source"];row=s["rule"];selections=[(None,0)]
                    selections.extend(((pi,gi),ci)for pi,p in enumerate(row.get("cached_pools",[]))for gi,g in enumerate(p["groups"])for ci in range(len(g["choices"])))
                    for flags in(0,1):
                        for selected,index in selections:
                            tick+=1;now[0]+=max(5,row["cooldown_ms"]/1000+1);draft=deepcopy(store.state)
                            draft.identity=deepcopy(base_identity)
                            end,duration=initial_fields(tid,wall[0]);draft.items=[NormalItem(tid,5,1,7,flags=flags,expire_time=end,expire_duration=duration)]
                            for currency in draft.wallets:draft.wallets[currency]=0
                            store._commit(draft);session.active[2]._restore();raw=request(tick=tick,slot=7,actor=actor,indices=(),amounts=())
                            grants,wallets,tickets,sizes,_=common.plan(row,selected=selected,index=index)
                            if tid==1001407:
                                self.assertFalse(wallets);want=deepcopy(draft);want.items=[]
                                entries=[dict(asdict(Offer(f'use.{tid}.{flags}.0',tid,1,'points',0,flags)),quantity=1)]
                                for reward_index,grant in enumerate(grants,1):
                                    offer=Offer(f'use.{tid}.{flags}.{reward_index}',grant['template_id'],grant['count'],'points',0,int(bool(grant['bound'])or grant['binding']==2))
                                    store._deliver(want,offer,1);entries.append(dict(asdict(offer),quantity=1))
                                want.receipts['family.wine.'+nonce+'.'+sha256(raw).hexdigest()]=dict(lines=entries)
                                want.gift_ready_at[tid]=now[0]+row['cooldown_ms']/1000
                                consumer=session.family_wine
                            else:
                                want=expected_gift(session.active[2],session.gifts,row,draft.items[0],raw,1,grants,wallets)
                                consumer=session.gifts
                            consumer.randbelow=Mock(side_effect=tickets)
                            self.assertEqual(result(session.handle_request(0x3e80,raw)),0,case.events[-3:]);self.assertEqual(store.state,want)
                            self.assertEqual(consumer.randbelow.call_args_list,[call(n)for n in sizes])
                            seen.update(i.template_id for i in store.state.items);replays.append(raw);openings+=1
                            if len(replays)==80:cold_replay()
                if replays:cold_replay()
            self.assertEqual(openings,self.baseline["session_openings"]);self.assertEqual(seen,set(map(int,self.baseline["targets"])))
            self.assertGreaterEqual(segments,(openings+79)//80)
            print("PHASE185_REAL_CAREER",openings,"COLD_SEGMENTS",segments)
