"""二十种非商城完整礼包、子礼包身份及原货币容量统一验收。"""
from collections import Counter,defaultdict
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import json,re,struct,unicodedata,unittest
from unittest.mock import Mock,call,patch
from gift_catalog import load_catalog,reward_grants
from gift_cached_random_rules import compile_cached,draw_cached,LIFETIME
from gift_decoded_cached_rules import compile_pool
from gift_inventory_rules import resources,compile_original,apply_rules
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
OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase184_inventory_batch_20261205'
read=lambda p:json.loads(p.read_bytes())
canonical=lambda v:json.dumps(v,ensure_ascii=False,sort_keys=True)
clean=lambda s:re.sub(r'\s+','',unicodedata.normalize('NFKC',re.sub('<[^>]*>','',s)))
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

    def test_complete20_nonmall34_scenarios_all5476_prior_rules_and_original_records(self):
        b=self.baseline;keys=set(map(str,b['source_ids']))
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(5496,992))
        self.assertEqual((len(keys),len(self.samples),len(b['targets'])),(20,34,138))
        self.assertEqual(b['source_ids'],b['outside_direct_mall_ids'])
        self.assertEqual(set(self.rules['items'])-b['before_rule_hashes'].keys(),keys)
        self.assertEqual(set(self.rules['unsupported']),set(b['before_pending_ids'])-keys)
        for k,h in b['before_rule_hashes'].items():self.assertEqual(sha256(canonical(self.rules['items'][k]).encode()).hexdigest(),h,k)
        for k,r in b['expected_rules'].items():self.assertEqual(self.rules['items'][k],r,k)
        old=read(OUT/'inventory_gift_resources_20261204.json.before')
        self.assertEqual((len(old['sources']),len(self.original['sources'])),(533,553))
        for field,values in old.items():
            if type(values)is dict:
                for k,v in values.items():
                    if field=='binding_proofs':
                        for coord,p in v.items():self.assertEqual(self.original[field][k][coord],p,(field,k,coord))
                    else:self.assertEqual(self.original[field][k],v,(field,k))
            else:self.assertEqual(self.original[field],values)
        raw=read(OUT/'original_records.json')
        required=keys|set(b['targets'])|set(map(str,b['proof_source_ids']))|set(b['identity_child_ids'])|set(b['identity_child_targets'])|set(b['prior_lifetime_intersections'])
        self.assertEqual(set(raw['records'])|set(raw['equipment_slices']),required)
        self.assertTrue(all(len(v['row'])==233 for v in raw['records'].values()))
        self.assertEqual(raw['pool_redecode']['rows'],1685)
        self.assertTrue(raw['pool_redecode']['eof']and raw['pool_redecode']['all_rows_equal'])
        split=raw['split_pool_redecode'];self.assertTrue(split['eof']and split['all_rows_equal']);self.assertEqual(split['rows'],2)
        self.assertEqual(self.original['extra_pools'],{'24601':dict(table=split['table'],pool=split['pool'])})
        self.assertIn('20200960',self.rules['unsupported'])
        self.assertTrue(all(set(v)<=self.rules['unsupported'].keys()for v in b['pending_child_rewards'].values()))

    def test_all183_bindings_full_descriptions_original_children_and_exact_identities(self):
        raw=read(OUT/'original_records.json')['records'];seen=0;children=set();methods=Counter()
        for pid,proofs in self.baseline['batch_binding_proofs'].items():
            pool=self.original['pools'][pid]
            for coord,p in proofs.items():
                self.assertEqual(self.original['binding_proofs'][pid][coord],p)
                origin=raw[str(p['source'])];desc=origin['row']['szExplain']
                self.assertEqual((p['description'],p['source_record_sha256']),(desc,origin['slice_sha256']))
                self.assertEqual(sha256(desc.encode()).hexdigest(),p['description_sha256'])
                self.assertIn(p['quoted_line'],clean(desc));self.assertRegex(origin['row']['OtherEffect'],r'LuaActorUseRandomBox\(\s*'+pid+r'\s*\)')
                pi,gi,ni=map(int,coord.split(':'));node=pool['m_vecNpcDropParcels'][pi]['m_vecNpcDropItemGroups'][gi]['m_vecNpcDropItems'][ni]
                self.assertEqual((p['pool_id'],p['coordinate'],p['template_id']),(int(pid),coord,node['m_nItemId']))
                self.assertEqual(p['name'],self.mall_catalog.items[str(p['template_id'])]['name']);self.assertIs(type(p['bound']),bool)
                method=p['method'];methods[method]+=1
                if 'child_row'in p:
                    key=str(p['template_id']);children.add(key)
                    self.assertEqual(p['child_row'],self.rows[key]);self.assertEqual(p['child_source_record_sha256'],raw[key]['slice_sha256'])
                    self.assertEqual(p['child_expected_rule'],json.loads(json.dumps(self.rules['items'][key])))
                if method=='original_gold_manufacturing_tier':
                    target=raw[str(p['template_id'])]['row'];self.assertEqual((target['enumQuality'],target['szTypeTips']),(4,'制造材料'))
                    tier=re.search(r'([一二三四五六七八九十]+)级',p['name'])[1];self.assertIn('任意的'+tier+'级金色图谱',p['quoted_line'])
                elif method=='original_complete_child_gift_identity':
                    self.assertRegex(p['child_row']['other_effect'],r'^(?:\s*AddGoods\(\d+,\d+(?:,(?:true|false))?\);?\s*)+$')
                elif method=='original_complete_four_piece_fashion_set':
                    ids=[n['m_nItemId']for parcel in pool['m_vecNpcDropParcels']for g in parcel['m_vecNpcDropItemGroups']for n in g['m_vecNpcDropItems']]
                    prefix=clean(p['name'])[:-1];self.assertEqual({clean(self.mall_catalog.items[str(t)]['name'])for t in ids},{prefix+s for s in '冠袍腕履'})
                    self.assertIn(prefix+'(永久)',p['quoted_line']);self.assertIn('1套',p['quoted_line']);self.assertFalse(p['bound'])
                elif method=='original_explicit_all_outcomes_unbound':
                    self.assertEqual(desc,'开启可获得随机稀有古董一件（非绑定）')
                    nodes=[n for parcel in pool['m_vecNpcDropParcels']for g in parcel['m_vecNpcDropItemGroups']for n in g['m_vecNpcDropItems']]
                    self.assertEqual({n['m_nItemId']for n in nodes},{222807,222808,222907,223007,223008})
                    self.assertTrue(all(n['m_nCount']==1 and n['m_nExtCount']==0 and raw[str(n['m_nItemId'])]['row']['szTypeTips']=='家具'for n in nodes));self.assertFalse(p['bound'])
                elif method=='original_published_book_typo_exact_pool_identity_and_total200':
                    self.assertEqual((p['source'],int(pid),p['template_id'],p['name']),(1000992,9673,40102122,'抄本·雷峰夕照'))
                    nodes=[n for parcel in pool['m_vecNpcDropParcels']for g in parcel['m_vecNpcDropItemGroups']for n in g['m_vecNpcDropItems']if n['m_nItemId']==40102122]
                    self.assertEqual((len(nodes),sum(n['m_nCount']for n in nodes)),(3,200));self.assertFalse(p['bound'])
                elif method=='exact_original_reward_count':
                    self.assertRegex(p['quoted_line'],re.escape(clean(p['name']))+r'[:：*x×]'+str(node['m_nCount'])+r'(?![0-9])')
                elif method=='original_full_career_weapon_family_and_30day_lifetime':
                    self.assertEqual(p['template_id'],2490515);grants=list(reward_grants(self.rules['items']['2490515']))
                    self.assertEqual(len(grants),28)
                    for grant in grants:
                        key=str(grant['template_id']);self.assertIn('枯荣',self.mall_catalog.items[key]['name'])
                        self.assertEqual((self.policies[key]['expire_type'],self.policies[key]['expire_duration']),(3,2592000))
                else:self.assertEqual(method,'binding_section');self.assertIn(clean(p['name']),p['quoted_line'])
                seen+=1
        self.assertEqual(seen,183);self.assertEqual(children,set(self.baseline['identity_child_ids']));self.assertEqual(len(methods),8)

    def test_all_pool_controls_bindings_currency_allowlists_and_child_runtime_guards(self):
        data=self.original;items=self.mall_catalog.items;pol=self.policies;required=0
        for pid in self.baseline['pool_ids']:
            pool=data['pools'][str(pid)];before=deepcopy(pool)
            bindings={k:p['bound']for k,p in self.baseline['batch_binding_proofs'].get(str(pid),{}).items()}
            compile_pool(pool,items,pol,conditional_bindings=bindings)
            for coord in bindings:
                missing=dict(bindings);missing.pop(coord)
                with self.assertRaisesRegex(ValueError,'conditional_decoded_binding'):compile_pool(pool,items,pol,conditional_bindings=missing)
                invalid=dict(bindings);invalid[coord]=1
                with self.assertRaisesRegex(ValueError,'invalid_original_description_binding'):compile_pool(pool,items,pol,conditional_bindings=invalid)
                required+=1
            for field,value in [('is_limitplay',4),('m_enDispatchMode',1),('m_ePracticePlayType',2),('m_training_nodrop',True)]:
                bad=deepcopy(pool);bad[field]=value
                with self.assertRaises(ValueError):compile_pool(bad,items,pol,conditional_bindings=bindings)
            for field in('m_nDropCtrlId','m_nIndepDropCtrlId'):
                bad=deepcopy(pool);group=bad['m_vecNpcDropParcels'][0]['m_vecNpcDropItemGroups'][0]
                if field=='m_nDropCtrlId':group[field]=324
                else:group['m_vecNpcDropItems'][0][field]=558
                with self.assertRaises(ValueError):compile_pool(bad,items,pol,conditional_bindings=bindings)
            self.assertEqual(pool,before)
        self.assertEqual(required,183)
        audit=read(ROOT/'static/mall/original_resource_audit_20261111.json');audit['item_policies']=pol;audit['npc_drop_client']['matches']=[]
        pools={int(k):v for k,v in data['pools'].items()};life={k:{f:p[f]or 0 for f in LIFETIME[:-1]}for k,p in lifetime_rules().items()}
        for key in map(str,self.baseline['source_ids']):
            with self.assertRaisesRegex(ValueError,'source changed'):compile_original(dict(self.rows[key],other_effect='evil()'),items,audit,pools,life)
            if not data['sources'][key]['binding_pool_ids']:continue
            bad=deepcopy(data);pid=bad['sources'][key]['binding_pool_ids'][0];next(iter(bad['binding_proofs'][str(pid)].values()))['template_id']+=1
            with patch('gift_inventory_rules.resources',return_value=bad):
                with self.assertRaisesRegex(ValueError,'identity changed'):compile_original(self.rows[key],items,audit,pools,life)
        for t in (5,11):
            row=dict(self.rows['1300018'],other_effect=f'LuaAddActorMoney({t},1);LuaActorUseRandomBox(3011)')
            with self.assertRaisesRegex(ValueError,'unrecovered_cached_currency'):compile_cached(row,items,audit,decoded_pools=pools)
            rule=compile_cached(row,items,audit,decoded_pools=pools,additional_money_types=[t]);self.assertTrue(rule['wallet_grants'])
            bad=deepcopy(audit)
            if t==5:
                value=bytearray.fromhex(bad['money_limits'][0]['raw_hex']);struct.pack_into('<q',value,0x78,1);bad['money_limits'][0]['raw_hex']=value.hex()
            else:
                value=bytearray.fromhex(bad['money_limits'][0]['raw_hex']);struct.pack_into('<q',value,0xa8,1);bad['money_limits'][0]['raw_hex']=value.hex()
            with self.assertRaisesRegex(ValueError,'unsupported_original_'):compile_cached(row,items,bad,decoded_pools=pools,additional_money_types=[t])
        for tid in(1001200,2490515):
            bad=deepcopy(data);p=next(p for entries in bad['binding_proofs'].values()for p in entries.values()if p['template_id']==tid and 'child_row'in p)
            for field in ('child_row','child_expected_rule'):
                changed=deepcopy(bad);q=next(p for entries in changed['binding_proofs'].values()for p in entries.values()if p['template_id']==tid and 'child_row'in p)
                q[field]['other_effect'if field=='child_row'else'script']+=';evil()'
                with patch('gift_inventory_rules.resources',return_value=changed):
                    with self.assertRaisesRegex(ValueError,'description child identity changed'):apply_rules(deepcopy(self.rules))
        for field,value in [('m_nItemId',1),('m_enMoneyType',5)]:
            bad=deepcopy(pools[3011]);node=next(n for p in bad['m_vecNpcDropParcels']for g in p['m_vecNpcDropItemGroups']for n in g['m_vecNpcDropItems']if n['m_enType']==2)
            node[field]=value
            with self.assertRaisesRegex(ValueError,'decoded_wallet_reward'):compile_pool(bad,items,pol)

    def test_all13_original_level_scripts_literal_pools_for_every_usable_level(self):
        low={1001199:[9869,9821],1001211:[9874,9868],1001215:[9876,9870],1001228:[9881,9882],1001238:[9890,9888],1001240:[9891,9888],1001253:[9896,9888],1001255:[9897,9888],1001265:[9903,9888],1001336:[9914,9917],2400196:[30073,9693],2490666:[9918,9917]}
        for tid,ids in low.items():
            cut=81 if tid in(1001199,2400196)else 91
            high=([9869,9870]if tid==1001199 else[30073,9796]if tid==2400196 else[9914,9916]if tid==1001336 else[9918,9916]if tid==2490666 else[ids[0],9875]if tid in(1001211,1001215)else[9881,9880]if tid==1001228 else[ids[0],9889])
            for level in range(self.rows[str(tid)]['min_level'],201):
                rule=next(v['rule']for v in self.rules['items'][str(tid)]['level_variants']if v['min_level']<=level<=v['max_level'])
                self.assertEqual([p['pool_id']for p in rule['cached_pools']],ids if level<cut else high,(tid,level))
                self.assertEqual(rule['script'],self.rows[str(tid)]['other_effect'])
        for level in range(40,201):
            rule=next(v['rule']for v in self.rules['items']['1000992']['level_variants']if v['min_level']<=level<=v['max_level'])
            self.assertEqual([p['pool_id']for p in rule['cached_pools']],[9673]+([]if level<60 else[9674]if level<70 else[9675]))

    def test_four_alliance_silver_every200_levels_exact_cap_and_one_over(self):
        cases=0;limits=unbound_silver_limits()
        self.assertEqual(limits,tuple(r['bag_max']for r in read(ROOT/'static/mall/original_resource_audit_20261111.json')['money_limits']))
        for tid,amount in ((1300018,25000),(1300019,50000),(1300020,75000),(1300021,100000)):
            rule=self.rules['items'][str(tid)]
            self.assertEqual(rule['cached_wallets'],[dict(currency='silver',count=amount)])
            for level,cap in enumerate(limits,1):
                self.assertFalse(any(c['currency']=='silver'for c in rule.get('wallet_capacity_checks',[])))
                for over in (0,1):
                    m,g,_=self.connect(tid,level=level,label=f'alliance-{tid}-{level}-{over}')
                    draft=deepcopy(m.store.state);draft.wallets['silver']=cap-amount+over;m.store._commit(draft);m._restore()
                    saved=m.store.path.read_bytes();_,_,tickets,_,_=common.plan(rule);g.randbelow=Mock(side_effect=tickets)
                    code=result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=())))
                    if over:self.assertLess(code,0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(draft,saved))
                    else:self.assertEqual((code,m.store.state.wallets['silver']),(0,cap))
                    cases+=1
        self.assertEqual(cases,1600);print('PHASE184_ALLIANCE_LEVEL_CAPS',cases)

    def test_extra_money_and_silver_full38_slot_wire_metadata(self):
        from money_protocol import build_money_sync
        slots={'bound_silver':1,'silver':0,'native_money_11':11,'dangjian':5,'shenbing_soul':13}
        for tid in(1001199,1001211,1001215,1001265,2400196,1300018,1300019,1300020,1300021):
            level=150;rule=self.rules['items'][str(tid)]
            if 'level_variants'in rule:rule=next(v['rule']for v in rule['level_variants']if v['min_level']<=level<=v['max_level'])
            m,g,_=self.connect(tid,level=level,label=f'wire-{tid}')
            m.money_template=build_money_sync(m.actor,range(1000,1038),negative=range(38),weekly=[(i,i+1,i+2,i+3,i+4,i+5)for i in range(38)],accumulated=[(i,i+6,0,i+7,0)for i in range(38)])
            wire=bytearray(m.money());_,wallets,tickets,_,_=common.plan(rule);totals=Counter()
            for w in wallets:totals[w['currency']]+=w['count']
            for currency,amount in totals.items():struct.pack_into('>Q',wire,20+slots[currency]*8,m.store.state.wallets.get(currency,0)+amount)
            g.randbelow=Mock(side_effect=tickets);packets=g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))
            self.assertEqual(result(packets),0,self.events[-3:])
            self.assertEqual([p for p in packets if int.from_bytes(p[4:8],'big')==0x6cd],[bytes(wire)])

    def test_existing2420029_delivers_all_three_date_children_and_replays_cold(self):
        self.assertEqual(self.baseline['prior_lifetime_intersections'],{'2420029':['2420023','2420024','2420025']})
        rule=self.rules['items']['2420029']
        for index,tid in enumerate((2420023,2420024,2420025)):
            for flags in (0,1):
                label=f'old-date-{index}-{flags}';m,g,_=self.connect(2420029,flags=flags,label=label)
                _,_,tickets,_,_=common.plan(rule,selected=(0,0),index=index);g.randbelow=Mock(side_effect=tickets)
                raw=request(slot=7,actor=m.actor,indices=(),amounts=());self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
                child,=[i for i in m.store.state.items if i.template_id==tid];self.assertEqual((child.expire_time,child.expire_duration),(0,0))
                saved=m.store.path.read_bytes();cold,h,_=self.connect(2420029,flags=flags,label=label)
                with patch.object(h,'randbelow',side_effect=AssertionError('cold redraw')):self.assertEqual(result(h.handle_request(0x3e80,raw)),0)
                self.assertEqual(cold.store.path.read_bytes(),saved);self.assertIn(child,cold.store.state.items)

    def test_all22_identity_children35_branches_flags_atomic_retry_cold_and28_weapons(self):
        cases=0;seen=set();weapons=set()
        for key in self.baseline['identity_child_ids']:
            rule=self.rules['items'][key];variants=rule.get('career_grants',{5:rule['grants']}if 'grants'in rule else{})
            for career,grants in variants.items():
                selected=dict(rule,grants=grants)
                for flags in (0,1):
                    label=f'child-{key}-{career}-{flags}';m,g,role=self.connect(int(key),flags=flags,label=label);role['career']=int(career)
                    before,saved=deepcopy(m.store.state),m.store.path.read_bytes();raw=request(slot=7,actor=m.actor,indices=(),amounts=())
                    want=expected_gift(m,g,selected,before.items[0],raw,1,grants,[])
                    with patch('native_purchase_store.os.replace',side_effect=OSError('phase184 child save'))as failed:self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                    self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                    self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:]);self.assertEqual(m.store.state,want)
                    seen.update(i.template_id for i in m.store.state.items)
                    if int(key)==2490515:
                        for item in m.store.state.items:
                            self.assertEqual((item.expire_time,item.expire_duration),(0,2592000));weapons.add(item.template_id)
                            started=activate(item,self.wall[0]);self.assertEqual(started.expire_time,int(self.wall[0])+2592000)
                            with self.assertRaisesRegex(ValueError,'item_expired'):activate(started,started.expire_time)
                    saved=m.store.path.read_bytes();cold,h,r=self.connect(int(key),flags=flags,label=label);r['career']=int(career)
                    self.assertEqual(result(h.handle_request(0x3e80,raw)),0);self.assertEqual(cold.store.path.read_bytes(),saved);cases+=1
        self.assertEqual((cases,len(weapons)),(70,28));self.assertEqual(seen,set(map(int,self.baseline['identity_child_targets'])))
        print('PHASE184_CHILD_OPENINGS',cases,'TARGETS',len(seen),'USE30_WEAPONS',len(weapons))


    def test_all34_intervals_flags_default_single_atomic_retry_hot_and_cold(self):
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
                        with patch("native_purchase_store.os.replace",side_effect=OSError("phase184 save"))as failed:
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
        self.assertEqual(count,272);print("PHASE184_ATOMIC_COLD",count)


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
        self.assertEqual(cases,self.baseline["branch_cases"]);print("PHASE184_WEIGHT_BOUNDARIES",cases)


    def test_all4_original_lifetimes_delivery_activation_exact_expiry_and_cold_load(self):
        from native_purchase_store import PurchaseStore
        for key,p in self.baseline["new_lifetimes"].items():
            tid=int(key);now=self.wall[0];kind=p["expire_type"];duration=p["expire_duration"]
            self.assertEqual(p,{f:self.policies[key][f]for f in LIFETIME[:-1]})
            self.assertEqual(initial_fields(tid,now),(0,0)if kind==1 else(int(now)+duration,0)if kind==2 else(0,duration))
            m,_,_=self.connect(1000623,label=f"deliver-{tid}")
            m.store.policies=self.mall_catalog.policies
            draft=deepcopy(m.store.state);draft.items=[]
            m.store._deliver(draft,Offer(f"phase184.{tid}",tid,1,"points",0,1),1);m.store._commit(draft);m._restore()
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


    def test_all34_wallet_exact_cap_and_one_over_preserve_whole_gift(self):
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
        self.assertGreater(cases,20);print("PHASE184_WALLETS",cases)


    def test_all34_intervals_full_bag_invalid_batch_cooldown_and_expiry(self):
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
    def test_real_career_all34_intervals_both_flags_all138_rewards_and_cold_receipts(self):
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
        print("PHASE184_REAL_CAREER",openings,"COLD_SEGMENTS",segments)
