"""68种非商城礼包、110个等级区间与原奖励期限整批验收。"""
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
OUT=ROOT.parent/"mall_purchase_repair_nine_agents_20261127/phase168_reward_batch_20261204"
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

    def test_exact68_nonmall_delta_all5145_prior_rules_original_records_and_child_followups(self):
        b=self.baseline;keys=set(map(str,b["source_ids"]))
        self.assertEqual((len(self.rules["items"]),len(self.rules["unsupported"])),(5213,1275))
        self.assertEqual(set(self.rules["items"])-b["before_rule_hashes"].keys(),keys)
        self.assertEqual(set(self.rules["unsupported"]),set(b["before_pending_ids"])-keys)
        self.assertEqual(b["outside_direct_mall_ids"],b["source_ids"])
        for k,h in b["before_rule_hashes"].items():self.assertEqual(sha256(canonical(self.rules["items"][k]).encode()).hexdigest(),h,k)
        for k,r in b["expected_rules"].items():self.assertEqual(self.rules["items"][k],r,k)
        records=read(OUT/"original_records.json")
        self.assertEqual(set(records["records"])|set(records["equipment_slices"]),keys|set(b["targets"]))
        self.assertTrue(all(len(v["row"])==233 for v in records["records"].values()))
        self.assertTrue(records["pool_redecode"]["eof"]and records["pool_redecode"]["all_rows_equal"])
        self.assertEqual(records["pool_redecode"]["rows"],1685)
        self.assertEqual((len(self.samples),len(b["targets"]),len(b["pool_ids"])),(110,315,69))
        self.assertEqual(sum("level_variants"in self.rules["items"][k]for k in keys),13)
        self.assertEqual(sum(len(self.rules["items"][k].get("level_variants",[]))for k in keys),55)
        for k,children in b["pending_child_rewards"].items():
            self.assertTrue(set(children)-keys<=self.rules["unsupported"].keys())
            self.assertTrue(set(children)<={str(g["template_id"])for g in reward_grants(self.rules["items"][k])})

    def test_all110_level_intervals_both_endpoints_flags_default_single_atomic_retry_hot_cold(self):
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
        self.assertEqual(count,880)

    def test_thirteen_original_level_scripts_independent_literal_oracle_every_level(self):
        pools={
            1000585:[(1,9182),(51,9183)],1000672:[(1,9408),(51,9409)],
            1000748:list(zip((1,41,51,61,71),range(9541,9546))),
            1000750:list(zip((1,41,51,61,71),range(9547,9552))),
            1000937:list(zip((1,41,51,61,71),range(9668,9673))),
            1001004:list(zip((1,41,51,61,71,81),range(9682,9688))),
            1001006:[(1,9600)],1002550:[(1,30223)],1002606:[(1,30329)],
            1400030:list(zip((1,41,51,61,71),range(9643,9648))),
            1400031:list(zip((1,41,51,61,71),range(9648,9653))),
            2500033:list(zip((1,61,71,80,81),(4530,4532,4534,4536,4538))),
            2500039:list(zip((1,61,71,80,81),(4530,4532,4534,4536,4538))),
        }
        steps=[(1,150019,7,20000),(41,150019,13,40000),(51,150019,18,60000),
               (61,150019,22,80000),(71,150020,3,100000),(81,150020,4,150000)]
        self.assertEqual({str(k)for k in pools},{k for k,r in self.baseline["expected_rules"].items()if"level_variants"in r})
        for tid,choices in pools.items():
            variants=self.rules["items"][str(tid)]["level_variants"]
            for level in range(1,201):
                actual=next(v["rule"]for v in variants if v["min_level"]<=level<=v["max_level"])
                expected=next(pool for minimum,pool in reversed(choices)if level>=minimum)
                self.assertEqual([p["pool_id"]for p in actual["cached_pools"]],[expected],(tid,level))
                if tid==1001006:
                    _,goods,count,silver=next(v for v in reversed(steps)if level>=v[0])
                    self.assertEqual([(g["template_id"],g["count"],g["bound"])for g in actual["grants"]],[(goods,count,True)])
                    self.assertEqual(actual["wallet_grants"],[dict(currency="bound_silver",count=silver)])
                elif tid in(1002550,1002606):
                    expected_goods=[(1801551,5),(1001692,20)]+([(18041314,5)]if tid==1002606 else[])+([(20261014,35)]if level>=160 else[])
                    self.assertEqual([(g["template_id"],g["count"])for g in actual["grants"]],expected_goods)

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

    def test_all69_original_pool_fields_choices_weights_binding_and_policy_mutations(self):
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
                    self.assertEqual(out["total_weight"],sum(v["m_nWeight"]for v in g["m_vecNpcDropItems"]))
                    for ii,(node,choice)in enumerate(zip(g["m_vecNpcDropItems"],out["choices"])):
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

    def test_all129_original_lifetimes_actual_delivery_activation_exact_expiry_and_cold_load(self):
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

    def test_all110_wallet_exact_cap_and_one_over_preserve_whole_gift(self):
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
        self.assertGreater(cases,110)

    def test_additional_native_money_three_slots_exact_original_caps_and_6cd_wire(self):
        from gift_simple_rules import gift_money_capacity
        limits=read(ROOT/"static/mall/original_resource_audit_20261111.json")["money_limits"]
        bindings={int(k):p["binding"]for k,p in self.policies.items()}
        for key,slots in self.baseline["additional_money_sources"].items():
            row=self.rules["items"][key]
            with self.assertRaisesRegex(ValueError,"currency_rule"):compile_simple(self.rows[key],self.mall_catalog.items,bindings,money_limits=limits)
            self.assertEqual(compile_simple(self.rows[key],self.mall_catalog.items,bindings,money_limits=limits,additional_money_types=slots),row)
            m,g,_=self.connect(int(key),label=f"native-money-{key}")
            packets=g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()));self.assertEqual(result(packets),0)
            wire=next(p for p in packets if int.from_bytes(p[4:8],"big")==0x6cd)
            for slot in slots:
                cap=gift_money_capacity(limits,slot);currency=cap["currency"]
                self.assertIn(cap,row["wallet_capacity_checks"])
                self.assertEqual(struct.unpack_from(">Q",wire,20+slot*8)[0],m.store.state.wallets[currency])

    def test_three_original_limited_sources_shared_113_save_failure_retry_reset_and_wire(self):
        from native_identity_cook_boxes import shared_counter_packet
        for tid in self.baseline["limited_source_ids"]:
            row=self.rules["items"][str(tid)];limit=row["item_use_limit"]
            for flags in(0,1):
                label=f"limit-{tid}-{flags}";m,g,_=self.connect(tid,count=2,flags=flags,label=label)
                draft=deepcopy(m.store.state);period=original_periods(self.wall[0],limit)
                entry=dict(day_key=period["day"],week_key=period["week"],day_count=max(0,limit["day_limit"]-1),week_count=max(0,limit["week_limit"]-1))
                draft.identity["activities"]["vitality_items"]=dict(version=1,last_ms=int(self.wall[0]*1000),counts={str(limit["id"]):entry},cooldowns={})
                m.store._commit(draft);m._restore();before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                raw=request(slot=7,actor=m.actor,indices=(),amounts=());grants,wallets,tickets,_,_=common.plan(row)
                want=expected_gift(m,g,row,before.items[0],raw,1,grants,wallets);g.randbelow=Mock(side_effect=tickets)
                with patch("native_purchase_store.os.replace",side_effect=OSError("phase168 limit save")):
                    self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));g.randbelow=Mock(side_effect=tickets)
                packets=g.handle_request(0x3e80,raw);self.assertEqual(result(packets),0);self.assertEqual(m.store.state,want)
                wire=shared_counter_packet(want.identity,int(self.wall[0]));self.assertIn(wire,packets);saved=m.store.path.read_bytes()
                cold,h,_=self.connect(tid,flags=flags,label=label)
                with patch.object(h,"randbelow",side_effect=AssertionError("cold limited drew")):
                    self.assertEqual(result(h.handle_request(0x3e80,raw)),0)
                    raw2=request(tick=2,slot=7,actor=m.actor,indices=(),amounts=())
                    self.assertLess(result(h.handle_request(0x3e80,raw2)),0)
                self.assertEqual(cold.store.path.read_bytes(),saved)
                if limit["id"]==113:
                    cold.store.policies=self.mall_catalog.policies
                    other=2420007 if tid==2410316 else 2410316;draft=deepcopy(cold.store.state)
                    draft.items=[NormalItem(other,draft.next_guid,1,7,flags=flags)];draft.next_guid+=1
                    end,duration=initial_fields(other,self.wall[0]);draft.items[0]=replace(draft.items[0],expire_time=end,expire_duration=duration)
                    cold.store._commit(draft);cold._restore();saved=cold.store.path.read_bytes()
                    with patch.object(h,"randbelow",side_effect=AssertionError("shared 113 drew")):
                        self.assertLess(result(h.handle_request(0x3e80,raw2)),0)
                    self.assertEqual(cold.store.path.read_bytes(),saved)

    def test_source_exact_monday_clock_rollback_and_130_unlimited_acquisitions_keep_reward_counts(self):
        from datetime import datetime,timedelta,timezone
        boundary=datetime(2026,12,6,23,59,59,tzinfo=timezone(timedelta(hours=8))).timestamp()
        for tid in self.baseline["limited_source_ids"]:
            row=self.rules["items"][str(tid)];limit=row["item_use_limit"]
            for flags in(0,1):
                self.wall[0]=boundary;m,g,_=self.connect(tid,flags=flags,label=f"reset-{tid}-{flags}")
                previous.BatchRules.seed_shared(self,m,limit,daily=42,weekly=limit["week_limit"])
                raw=request(slot=7,actor=m.actor,indices=(),amounts=());before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch.object(g,"randbelow",side_effect=AssertionError("old week drew")):
                    self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));self.wall[0]+=1
                grants,wallets,tickets,_,_=common.plan(row);g.randbelow=Mock(side_effect=tickets)
                want=expected_gift(m,g,row,before.items[0],raw,1,grants,wallets)
                self.assertEqual(result(g.handle_request(0x3e80,raw)),0);self.assertEqual(m.store.state,want)
                entry=m.store.state.identity["activities"]["vitality_items"]["counts"][str(limit["id"])]
                self.assertEqual((entry["day_count"],entry["week_count"]),(1,1))
                m,g,_=self.connect(tid,flags=flags,label=f"rollback-{tid}-{flags}")
                previous.BatchRules.seed_shared(self,m,limit,daily=0,weekly=0,last_ms=int(self.wall[0]*1000)+1)
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch.object(g,"randbelow",side_effect=AssertionError("clock rollback drew")):
                    self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
        count=0
        for tid in self.baseline["source_ids"]:
            row=self.rules["items"][str(tid)]
            if"item_use_limit"in row:continue
            for flags in(0,1):
                m,g,_=self.connect(tid,flags=flags,label=f"acquire-{tid}-{flags}")
                draft=deepcopy(m.store.state);counts={}
                for k,l in self.original["count_limit_rows"].items():
                    p=original_periods(self.wall[0],l)
                    counts[k]=dict(day_key=p["day"],week_key=p["week"],day_count=max(l["day_limit"],0),week_count=max(l["week_limit"],0))
                shared=dict(version=1,last_ms=int(self.wall[0]*1000),counts=counts,cooldowns={})
                draft.identity["activities"]["vitality_items"]=shared;m.store._commit(draft);m._restore()
                actual=next((v["rule"]for v in row.get("level_variants",[])if v["min_level"]<=150<=v["max_level"]),row)
                _,_,tickets,_,_=common.plan(actual);g.randbelow=Mock(side_effect=tickets)
                self.assertEqual(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0,self.events[-3:])
                self.assertEqual(m.store.state.identity["activities"]["vitality_items"],shared);count+=1
        self.assertEqual(count,130)

    def test_all110_interval_full_bag_invalid_batch_cooldown_and_instance_expiry(self):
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
    def test_real_career_all110_intervals_both_flags_all315_rewards_and_every_cold_receipt(self):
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
