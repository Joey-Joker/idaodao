"""28种非商城礼包：原绑定说明、全等级分支和真实会话统一验收。"""
from collections import Counter,defaultdict
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import json,re,struct,unittest,unicodedata
from unittest.mock import Mock,call,patch
from gift_catalog import load_catalog,reward_grants
from gift_cached_random_rules import draw_cached,LIFETIME
from gift_decoded_cached_rules import compile_pool
from gift_inventory_rules import resources,compile_original
from gift_simple_rules import unbound_silver_limits
from native_item_lifetime import initial_fields,activate,rules as lifetime_rules
from native_items import NormalItem,EquipmentItem
from native_mall_catalog import MallCatalog
from native_purchase_store import MAX_MONEY,Offer,PurchaseStore
from static import test_phase114_batch as common
from static import test_phase167_batch as previous
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase175_binding_batch_20261204'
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
        cls.samples=cls.baseline['scenarios']

    def test_exact28_nonmall_37_scenarios_all5430_prior_rules_and_original_records(self):
        b=self.baseline;keys=set(map(str,b['source_ids']))
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(5458,1030))
        self.assertEqual((len(keys),len(self.samples)),(28,37))
        self.assertEqual(b['source_ids'],b['outside_direct_mall_ids'])
        self.assertEqual(set(self.rules['items'])-b['before_rule_hashes'].keys(),keys)
        self.assertEqual(set(self.rules['unsupported']),set(b['before_pending_ids'])-keys)
        for k,h in b['before_rule_hashes'].items():self.assertEqual(sha256(canonical(self.rules['items'][k]).encode()).hexdigest(),h,k)
        for k,r in b['expected_rules'].items():self.assertEqual(self.rules['items'][k],r,k)
        old=read(OUT/'inventory_gift_resources_20261204.json.before')
        self.assertEqual((len(old['sources']),len(self.original['sources'])),(487,515))
        for field,values in old.items():
            if type(values)is dict:
                for k,v in values.items():self.assertEqual(self.original[field][k],v,(field,k))
            else:self.assertEqual(self.original[field],values)
        raw=read(OUT/'original_records.json');self.assertEqual((len(raw['records']),len(raw['equipment_slices'])),(86,9))
        self.assertTrue(all(len(v['row'])==233 for v in raw['records'].values()))
        self.assertEqual(raw['pool_redecode']['rows'],1685)
        self.assertTrue(raw['pool_redecode']['eof']and raw['pool_redecode']['all_rows_equal'])
        for children in b['pending_child_rewards'].values():self.assertTrue(set(children)<=self.rules['unsupported'].keys())

    def test_all52_bindings_match_full_original_descriptions_and_manufacturing_tiers(self):
        raw=read(OUT/'original_records.json')['records'];seen=0
        clean=lambda s:re.sub(r'\s+','',unicodedata.normalize('NFKC',re.sub('<[^>]*>','',s)))
        for pid,proofs in self.original['binding_proofs'].items():
            pool=self.original['pools'][pid]
            for coordinate,p in proofs.items():
                origin=raw[str(p['source'])];description=origin['row']['szExplain']
                self.assertEqual(p['description'],description)
                self.assertEqual(sha256(description.encode()).hexdigest(),p['description_sha256'])
                self.assertEqual(p['source_record_sha256'],origin['slice_sha256'])
                self.assertIn(p['quoted_line'],clean(description))
                self.assertRegex(origin['row']['OtherEffect'],r'LuaActorUseRandomBox\(\s*'+pid+r'\s*\)')
                pi,gi,ni=map(int,coordinate.split(':'));node=pool['m_vecNpcDropParcels'][pi]['m_vecNpcDropItemGroups'][gi]['m_vecNpcDropItems'][ni]
                self.assertEqual((p['pool_id'],p['coordinate'],p['template_id']),(int(pid),coordinate,node['m_nItemId']))
                self.assertEqual(p['name'],self.mall_catalog.items[str(p['template_id'])]['name'])
                self.assertIs(type(p['bound']),bool)
                if p['method']=='original_gold_manufacturing_tier':
                    target=raw[str(p['template_id'])]['row'];self.assertEqual((target['enumQuality'],target['szTypeTips']),(4,'制造材料'))
                    tier=re.search(r'([一二三四五六七八九十]+)级',p['name'])[1]
                    self.assertIn('任意的'+tier+'级金色图谱',p['quoted_line'])
                elif p['method']=='house_plan_exact_suffix':self.assertIn(p['name'].split('房屋',1)[1],p['quoted_line'])
                else:self.assertIn(clean(p['name']),p['quoted_line'])
                seen+=1
        self.assertEqual(seen,52)

    def test_default_rejections_full_pool_guards_and_each_binding_proof_required(self):
        data=self.original;proofs=data['binding_proofs'];items=self.mall_catalog.items;pol=self.policies
        defaults_rejected=0;required=0
        for pid in self.baseline['pool_ids']:
            pool=data['pools'][str(pid)];before=deepcopy(pool);bindings={k:p['bound']for k,p in proofs.get(str(pid),{}).items()}
            compile_pool(pool,items,pol,conditional_bindings=bindings)
            try:compile_pool(pool,items,pol)
            except ValueError:defaults_rejected+=1
            for coord in bindings:
                missing=dict(bindings);missing.pop(coord)
                with self.assertRaisesRegex(ValueError,'conditional_decoded_binding'):compile_pool(pool,items,pol,conditional_bindings=missing)
                invalid=dict(bindings);invalid[coord]=1
                with self.assertRaisesRegex(ValueError,'invalid_original_description_binding'):compile_pool(pool,items,pol,conditional_bindings=invalid)
                required+=1
            for field,value in [('is_limitplay',4),('m_enDispatchMode',1),('m_ePracticePlayType',2),('m_training_nodrop',True)]:
                bad=deepcopy(pool);bad[field]=value
                with self.assertRaises(ValueError):compile_pool(bad,items,pol,conditional_bindings=bindings)
            bad=deepcopy(pool);bad['m_vecNpcDropParcels'][0]['m_vecNpcDropItemGroups'][0]['m_nDropCtrlId']=324
            with self.assertRaises(ValueError):compile_pool(bad,items,pol,conditional_bindings=bindings)
            bad=deepcopy(pool);bad['m_vecNpcDropParcels'][0]['m_vecNpcDropItemGroups'][0]['m_vecNpcDropItems'][0]['m_nIndepDropCtrlId']=558
            with self.assertRaises(ValueError):compile_pool(bad,items,pol,conditional_bindings=bindings)
            self.assertEqual(pool,before)
        self.assertEqual(required,52);self.assertGreaterEqual(defaults_rejected,17)
        audit=read(ROOT/'static/mall/original_resource_audit_20261111.json');audit['item_policies']=pol;audit['npc_drop_client']['matches']=[]
        pools={int(k):v for k,v in data['pools'].items()}
        life={k:{f:p[f]or 0 for f in LIFETIME[:-1]}for k,p in lifetime_rules().items()}
        for key in map(str,self.baseline['source_ids']):
            saved=data['sources'][key]
            with self.assertRaisesRegex(ValueError,'source changed'):compile_original(dict(self.rows[key],other_effect='evil()'),items,audit,pools,life)
            pid=saved['binding_pool_ids'][0];bad=deepcopy(data);proof=next(iter(bad['binding_proofs'][str(pid)].values()));proof['template_id']+=1
            with patch('gift_inventory_rules.resources',return_value=bad):
                with self.assertRaisesRegex(ValueError,'identity changed'):compile_original(self.rows[key],items,audit,pools,life)

    def test_nine_level_scripts_literal_oracle_all200_levels_and_all_fixed_rewards(self):
        low={1001020:[9697,9692],1001021:[9696,9692,9694,9695],1001037:[9718,9692],1001052:[9718,9692],
             1001062:[9770,9692],1001138:[9780,9692],1001159:[30051,9692],1002027:[9802,9693],4000050:[9797,9795,9693]}
        high={k:[9693 if p==9692 else 9796 if p==9693 else p for p in pools]for k,pools in low.items()}
        for tid in low:
            variants=self.rules['items'][str(tid)]['level_variants']
            for level in range(1,201):
                row=next(v['rule']for v in variants if v['min_level']<=level<=v['max_level'])
                self.assertEqual([p['pool_id']for p in row['cached_pools']],(low if level<=80 else high)[tid])
                self.assertEqual(row['script'],self.rows[str(tid)]['other_effect'])

    def test_existing2490246_delivers_original30day4017301_and_replays_cold(self):
        self.assertEqual(self.baseline['prior_lifetime_intersections'],{'2490246':['4017301']})
        for flags in(0,1):
            label=f'prior-timed-{flags}';m,g,_=self.connect(2490246,flags=flags,label=label)
            raw=request(slot=7,actor=m.actor,indices=(),amounts=())
            self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:])
            item,=[i for i in m.store.state.items if i.template_id==4017301]
            self.assertEqual((item.expire_time,item.expire_duration),(0,2592000))
            saved=m.store.path.read_bytes();cold,h,_=self.connect(2490246,flags=flags,label=label)
            self.assertEqual(result(h.handle_request(0x3e80,raw)),0);self.assertEqual(cold.store.path.read_bytes(),saved)
            self.assertEqual([i for i in cold.store.state.items if i.template_id==4017301],[item])


    def test_all37_intervals_flags_default_single_atomic_retry_hot_and_cold(self):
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
                        with patch("native_purchase_store.os.replace",side_effect=OSError("phase175 save"))as failed:
                            self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                        self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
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
        self.assertEqual(count,296);print("PHASE175_ATOMIC_COLD",count)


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
        self.assertEqual(cases,self.baseline["branch_cases"]);print("PHASE175_WEIGHT_BOUNDARIES",cases)


    def test_all21_original_lifetimes_delivery_activation_exact_expiry_and_cold_load(self):
        from native_purchase_store import PurchaseStore
        for key,p in self.baseline["new_lifetimes"].items():
            tid=int(key);now=self.wall[0];kind=p["expire_type"];duration=p["expire_duration"]
            self.assertEqual(p,{f:self.policies[key][f]for f in LIFETIME[:-1]})
            self.assertEqual(initial_fields(tid,now),(0,0)if kind==1 else(int(now)+duration,0)if kind==2 else(0,duration))
            m,_,_=self.connect(1000623,label=f"deliver-{tid}")
            m.store.policies=self.mall_catalog.policies
            draft=deepcopy(m.store.state);draft.items=[]
            m.store._deliver(draft,Offer(f"phase175.{tid}",tid,1,"points",0,1),1);m.store._commit(draft);m._restore()
            item=m.store.state.items[0];self.assertEqual((item.expire_time,item.expire_duration),initial_fields(tid,now))
            cold=PurchaseStore(m.store.path,m.actor,self.mall_catalog.policies,wall_clock=lambda:self.wall[0],mono_clock=lambda:self.mono[0])
            self.assertEqual(cold.state.items,[item])
            if kind==1:
                self.assertEqual(activate(item,now),item)
                explicit=replace(item,expire_time=int(now)+2);self.assertEqual(activate(explicit,now+1),explicit)
                with self.assertRaisesRegex(ValueError,"item_expired"):activate(explicit,now+2)
            else:
                started=activate(item,now+1);end=int(now)+duration+(1 if kind==3 else 0)
                self.assertEqual((started.expire_time,started.expire_duration),(end,0))
                self.assertEqual(activate(started,end-1),started)
                with self.assertRaisesRegex(ValueError,"item_expired"):activate(started,end)
                if kind==2:
                    with self.assertRaisesRegex(ValueError,"birth_time_missing"):activate(replace(item,expire_time=0),now)
            for field in("expire_type2","expire_duration2","expire_cron_bytes","expire_cron2_bytes"):
                bad=deepcopy(lifetime_rules());bad[key][field]=1
                with patch("native_item_lifetime.rules",return_value=bad):
                    with self.assertRaisesRegex(ValueError,"not_recovered"):initial_fields(tid,now)


    def test_all37_wallet_exact_cap_and_one_over_preserve_whole_gift(self):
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
        self.assertGreater(cases,20);print("PHASE175_WALLETS",cases)


    def test_all37_intervals_full_bag_invalid_batch_cooldown_and_expiry(self):
        for si,s in enumerate(self.samples):
            tid=s["source"];row=s["rule"];level=s["min_level"]
            for tag,batch,delta,full in(("batch",2,None,False),("expired",1,0,False),("after",1,-1,False),("bag",1,None,True)):
                m,g,_=self.connect(tid,count=2,level=level,label=f"{tag}-{si}",free=[]if full else None)
                if delta is not None:
                    draft=deepcopy(m.store.state);draft.items[0]=replace(draft.items[0],expire_time=int(self.wall[0])+delta)
                    m.store._commit(draft);m._restore()
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes();grants,wallets,tickets,_,_=common.plan(row);g.randbelow=Mock(side_effect=tickets)
                code=result(g.handle_request(0x3e80,request(slot=7,batch=batch,actor=m.actor,indices=(),amounts=())))
                if tag=="bag"and not grants:self.assertEqual(code,0)
                else:self.assertLess(code,0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            self.mono[0]=100.;m,g,_=self.connect(tid,count=2,level=level,label=f"cd-{si}")
            _,_,tickets,_,_=common.plan(row);g.randbelow=Mock(side_effect=tickets)
            self.assertEqual(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0)
            raw=request(tick=2,slot=7,actor=m.actor,indices=(),amounts=());cd=row["cooldown_ms"]/1000
            if cd:
                self.mono[0]=100.+cd-.001;before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch.object(g,"randbelow",side_effect=AssertionError("cooldown drew")):
                    self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            self.mono[0]=100.+cd;g.randbelow=Mock(side_effect=tickets)
            self.assertEqual(result(g.handle_request(0x3e80,raw)),0)


    @patch.dict("native_welfare.Welfare.__init__.__kwdefaults__",clock=lambda:1796011200.)
    def test_real_career_all37_intervals_both_flags_all66_rewards_and_cold_receipts(self):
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
                with patch.object(session.gifts,"randbelow",side_effect=AssertionError("real cold redraw")):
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
                        want=expected_gift(session.active[2],session.gifts,row,draft.items[0],raw,1,grants,wallets);session.gifts.randbelow=Mock(side_effect=tickets)
                        self.assertEqual(result(session.handle_request(0x3e80,raw)),0,case.events[-3:]);self.assertEqual(store.state,want)
                        self.assertEqual(session.gifts.randbelow.call_args_list,[call(n)for n in sizes])
                        seen.update(i.template_id for i in store.state.items);replays.append(raw);openings+=1
                        if len(replays)==80:cold_replay()
            if replays:cold_replay()
        self.assertEqual(openings,self.baseline["session_openings"]);self.assertEqual(seen,set(map(int,self.baseline["targets"])))
        self.assertGreaterEqual(segments,(openings+79)//80)
        print("PHASE175_REAL_CAREER",openings,"COLD_SEGMENTS",segments)
