"""39种非商城礼包、原引用清单和混合修为整批验收。"""
from collections import Counter,defaultdict
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import json,struct,unittest
from unittest.mock import Mock,call,patch
from gift_catalog import load_catalog,reward_grants
from gift_cached_random_rules import draw_cached,LIFETIME
from gift_inventory_rules import resources,compile_original
from gift_simple_rules import compile_simple,unbound_silver_limits
from native_item_lifetime import initial_fields,activate,rules as lifetime_rules
from native_items import NormalItem,EquipmentItem
from native_mall_catalog import MallCatalog
from native_purchase_store import MAX_MONEY,Offer
from static import test_phase114_batch as common
from static import test_phase167_batch as previous
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT.parent/"mall_purchase_repair_nine_agents_20261127/phase169_list_growth_batch_20261204"
read=lambda p:json.loads(p.read_bytes())
canonical=lambda v:json.dumps(v,ensure_ascii=False,sort_keys=True)
expected_gift=previous.expected_gift
original_periods=previous.original_periods


class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    connect=previous.BatchRules.connect

    @classmethod
    def setUpClass(cls):
        cls.baseline=read(OUT/"baseline.json");cls.rules=load_catalog();cls.mall_catalog=MallCatalog()
        cls.original=resources();cls.rows=read(ROOT/"static/gifts/item_gift_rows.json")["items"]
        cls.policies=read(ROOT/"static/mall/general_item_resources_20261112/all_item_policies_39654.json")
        cls.samples=cls.baseline["scenarios"]

    def test_exact39_nonmall_delta_all5213_prior_rules_and_original_records(self):
        b=self.baseline;keys=set(map(str,b["source_ids"]))
        self.assertEqual((len(self.rules["items"]),len(self.rules["unsupported"])),(5252,1236))
        self.assertEqual(set(self.rules["items"])-b["before_rule_hashes"].keys(),keys)
        self.assertEqual(set(self.rules["unsupported"]),set(b["before_pending_ids"])-keys)
        self.assertEqual(b["outside_direct_mall_ids"],b["source_ids"])
        for k,h in b["before_rule_hashes"].items():self.assertEqual(sha256(canonical(self.rules["items"][k]).encode()).hexdigest(),h,k)
        for k,r in b["expected_rules"].items():self.assertEqual(self.rules["items"][k],r,k)
        self.assertEqual(b["source_modes"],dict(mixed_xiuwei=16,cached=19,simple=4))
        records=read(OUT/"original_records.json")
        self.assertEqual(set(records["records"])|set(records["equipment_slices"]),keys|set(b["targets"]))
        self.assertTrue(all(len(v["row"])==233 for v in records["records"].values()))
        self.assertTrue(records["pool_redecode"]["eof"]and records["pool_redecode"]["all_rows_equal"])
        self.assertEqual(records["list_redecode"]["rows"],243)
        self.assertTrue(records["list_redecode"]["all_rows_equal"]and records["list_redecode"]["eof"])
        self.assertEqual((len(self.samples),len(b["targets"]),len(b["pool_ids"])),(39,205,19))
        self.assertEqual(len(b["drop_item_list_ids"]),23)

    def test_four_original_minimum_conditions_and_sixteen_exact_growth_amounts(self):
        source=read(ROOT/"static/welfare/5295b5be7fc2414b8e0291d9bfba2493_tabs_growth_resources.json")
        self.assertEqual(self.original["xiuwei_limits"],source["tables"]["xiuwei_limits"])
        count=0
        for key in map(str,self.baseline["source_ids"]):
            r=self.rules["items"][key];raw=self.rows[key]
            if self.original["sources"][key]["compiler"]=="mixed_xiuwei":
                amount=int(raw["other_effect"].split("LuaAddActorXiuwei(")[1].split(")")[0])
                self.assertEqual([w for w in r["wallet_grants"]if w["currency"]=="xiuwei"],[dict(currency="xiuwei",count=amount)])
                self.assertEqual(r["condition"],raw["condition"]);count+=1
            if key in self.baseline["minimum_conditions"]:
                minimum=int(raw["condition"].split("(")[1].split(")")[0])
                self.assertEqual(r["min_level"],max(minimum,raw["min_level"]))
                for flags in(0,1):
                    m,g,_=self.connect(int(key),level=r["min_level"]-1,flags=flags,label=f"minimum-{key}-{flags}")
                    before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    with patch.object(g,"randbelow",side_effect=AssertionError("underlevel draw")):
                        self.assertLess(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0)
                    self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
        self.assertEqual(count,16)

    def test_original_list_controls_and_complete_resource_hash_guard(self):
        import gift_inventory_rules as module
        audit=read(ROOT/"static/mall/original_resource_audit_20261111.json");audit["item_policies"]=self.policies;audit["npc_drop_client"]["matches"]=[]
        pools={int(k):v for k,v in self.original["pools"].items()}
        restored={k:{f:p[f]or 0 for f in LIFETIME[:-1]}for k,p in lifetime_rules().items()}
        for s in self.samples:
            if not s["rule"].get("cached_pools"):continue
            pid=s["rule"]["cached_pools"][0]["pool_id"]
            group=next(g for p in pools[pid]["m_vecNpcDropParcels"]for g in p["m_vecNpcDropItemGroups"]if g["m_nItemListId"])
            lid=str(group["m_nItemListId"]);bad=deepcopy(self.original);bad["drop_item_lists"][lid][0]["m_nWeight"]+=1
            with patch.object(module,"resources",return_value=bad):
                with self.assertRaisesRegex(ValueError,"compiled rule changed"):compile_original(self.rows[str(s["source"])],self.mall_catalog.items,audit,pools,restored)
            bad=deepcopy(self.original);bad["drop_item_lists"][lid][0]["m_nIndepDropCtrlId"]=98765
            with patch.object(module,"resources",return_value=bad):
                with self.assertRaisesRegex(ValueError,"item_control"):compile_original(self.rows[str(s["source"])],self.mall_catalog.items,audit,pools,restored)
        p=self.root/"altered-resources.json";p.write_bytes(module.SOURCE.read_bytes()+b" ")
        module.resources.cache_clear()
        with patch.object(module,"SOURCE",p):
            with self.assertRaisesRegex(ValueError,"resources changed"):module.resources()
        module.resources.cache_clear()

    def test_all39_level_intervals_both_endpoints_flags_default_single_atomic_retry_hot_cold(self):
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
                        with patch("native_purchase_store.os.replace",side_effect=OSError("phase168 save"))as failed:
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
        self.assertEqual(count,312)

    def test_all_random_weight_edges_probability_hit_miss_flags_and_entire_result(self):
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
        self.assertEqual(cases,self.baseline["branch_cases"])

    def test_all19_original_pool_fields_choices_weights_binding_and_policy_mutations(self):
        audit=read(ROOT/"static/mall/original_resource_audit_20261111.json");audit["item_policies"]=self.policies;audit["npc_drop_client"]["matches"]=[]
        pools={int(k):v for k,v in self.original["pools"].items()}
        restored={k:{f:p[f]or 0 for f in LIFETIME[:-1]}for k,p in lifetime_rules().items()}
        visits=0
        for s in self.samples:
            for compiled in s["rule"].get("cached_pools",[]):
                raw=pools[compiled["pool_id"]]
                original=[(pi,gi,p,g)for pi,p in enumerate(raw["m_vecNpcDropParcels"])for gi,g in enumerate(p["m_vecNpcDropItemGroups"])]
                self.assertEqual(len(original),len(compiled["groups"]))
                for (pi,gi,p,g),out in zip(original,compiled["groups"]):
                    n,d=g["m_fPosibility"].as_integer_ratio()
                    self.assertEqual((out["parcel_index"],out["group_index"],out["rounds"],out["probability"]),(pi,gi,g["m_nRound"],dict(numerator=n,denominator=d)))
                    nodes=self.original["drop_item_lists"][str(g["m_nItemListId"])]if g["m_nItemListId"]else g["m_vecNpcDropItems"]
                    self.assertEqual(len(out["choices"]),len(nodes))
                    self.assertEqual(out["total_weight"],sum(v["m_nWeight"]for v in nodes))
                    for ii,(node,choice)in enumerate(zip(nodes,out["choices"])):
                        self.assertEqual((choice["index"],choice["weight"]),(ii,node["m_nWeight"]))
                        if node["m_enType"]==2:
                            self.assertEqual(choice["wallet_grants"],[dict(currency={1:"bound_silver",3:"bound_points"}[node["m_enMoneyType"]],count=node["m_nCount"])])
                        else:self.assertEqual(choice["grants"],[dict(template_id=node["m_nItemId"],count=node["m_nCount"],bound=any(v["m_bBound"]for v in(raw,p,g,node)),binding=self.policies[str(node["m_nItemId"])]["binding"])])
                        visits+=1
        self.assertEqual(visits,self.baseline["choice_visits"])
        for key in map(str,self.baseline["source_ids"]):
            row=self.rows[key]
            for change in(dict(condition="return Unknown()"),dict(skill=99),dict(other_effect=row["other_effect"]+";Unknown()")):
                with self.assertRaisesRegex(ValueError,"source changed"):compile_original(dict(row,**change),self.mall_catalog.items,audit,pools,restored)
            candidates=self.rules["items"][key].get("level_variants",[dict(rule=self.rules["items"][key])])
            for v in candidates:
                if not v["rule"].get("cached_pools"):continue
                pid=v["rule"]["cached_pools"][0]["pool_id"];bad=deepcopy(pools);bad[pid]["is_limitplay"]=4
                with self.assertRaisesRegex(ValueError,"pool changed"):compile_original(row,self.mall_catalog.items,audit,bad,restored)
                break

    def test_all18_original_lifetimes_actual_delivery_activation_exact_expiry_and_cold_load(self):
        from native_purchase_store import PurchaseStore
        for key,p in self.baseline["new_lifetimes"].items():
            tid=int(key);now=self.wall[0];kind=p["expire_type"];duration=p["expire_duration"]
            self.assertEqual(p,{f:self.policies[key][f]for f in LIFETIME[:-1]})
            self.assertEqual(initial_fields(tid,now),(0,0)if kind==1 else(int(now)+duration,0)if kind==2 else(0,duration))
            m,_,_=self.connect(1000623,label=f"deliver-{tid}")
            m.store.policies=self.mall_catalog.policies
            draft=deepcopy(m.store.state);draft.items=[]
            m.store._deliver(draft,Offer(f"phase168.{tid}",tid,1,"points",0,1),1);m.store._commit(draft);m._restore()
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

    def test_all39_wallet_exact_cap_and_one_over_preserve_whole_gift(self):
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
        self.assertGreaterEqual(cases,64)

    def test_all39_interval_full_bag_invalid_batch_cooldown_and_instance_expiry(self):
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
    def test_real_career_all39_intervals_both_flags_all205_rewards_and_every_cold_receipt(self):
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

