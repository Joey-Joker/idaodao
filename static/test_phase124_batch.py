from copy import deepcopy
from functools import cache
from hashlib import sha256
from pathlib import Path
import json,struct,unittest
from unittest.mock import Mock,call,patch

from gift_catalog import load_catalog,reward_grants
from gift_cached_random_rules import compile_cached,draw_cached
from gift_simple_rules import apply_simple_rules,compile_simple
from native_mall_catalog import MallCatalog
from native_item_lifetime import initial_fields,rules as lifetime_rules
from native_equipment_catalog import EquipmentCatalog
from fashion_protocol import build_set_wire
from role_fashion_projection import project_role_fashion
from static import test_phase114_batch as common
from static import test_phase116_batch as sessions
from static import test_phase119_batch as branches
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1]; OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
@cache
def resources():return json.loads((OUT/'phase124_batch_baseline_20261203.json').read_bytes()),load_catalog(),MallCatalog()

class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    connect=common.BatchRules.connect
    test_all31_level_single_batch_bag_capacity_and_exact_cooldown=common.BatchRules.test_all34_level_batch_capacity_and_exact_original_cooldowns
    test_every_cached_choice_both_flags_and_wallet_capacity=branches.BatchRules.test_all_original_branches_both_flags_and_each_wallet_capacity

    @classmethod
    def setUpClass(cls):
        b,cls.rules,cls.mall_catalog=resources();cls.baseline=dict(b,cached_source_ids=b['candidate_ids'])

    def test_exact31_definitions155_original_rows_and4064_prior_rules(self):
        b=self.baseline
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(4095,2373))
        self.assertEqual(set(self.rules['items'])-set(b['existing_rule_sha256']),set(b['expected_rules']))
        self.assertEqual(set(self.rules['unsupported']),set(b['prior_unsupported_ids'])-set(b['expected_rules']))
        self.assertEqual((len(b['candidate_ids']),len(b['original_rows']),len(b['original_pools'])),(31,155,2))
        for key,r in b['expected_rules'].items():self.assertEqual(self.rules['items'][key],r,key)
        for key,digest in b['existing_rule_sha256'].items():self.assertEqual(sha256(json.dumps(self.rules['items'][key],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),digest,key)
        for key,v in b['original_rows'].items():
            self.assertEqual(len(v['row']),233,key);self.assertFalse(v['policy']['count_limit_id'])
        for key in map(str,b['candidate_ids']):
            row=b['original_rows'][key]['row'];self.assertFalse(any(row['nGCDGroupIDArray']) or any(row['fGCDLengthArray']))

    def test_all85_original_lifetimes76_equipment_and_original_wear_gates(self):
        b=self.baseline;restored=lifetime_rules();eq=EquipmentCatalog()
        self.assertEqual((len(b['timed_lifetimes']),len(b['original_equipment'])),(85,76))
        for key,value in b['timed_lifetimes'].items():
            self.assertEqual(restored[key],value,key)
            self.assertEqual(initial_fields(int(key),1700000000),(0,value['expire_duration']))
            alias=b['original_aliases'][key];self.assertEqual(alias['duration'],value['expire_duration'])
            if key in b['original_equipment']:
                self.assertEqual(eq.row(int(key)),b['original_equipment'][key])
                for sex in (1,2,3):
                    for container in (1,8):
                        self.assertEqual(eq.require_eligible(int(key),alias['positions'][0],level=160,career=5,sex=sex,container=container)['template_id'],int(key))
            else:self.assertIn(alias['kind'],('mount','tack'))

    def test_all_weight_interval_ends_rounds_and_probability_hit_miss(self):
        checks=0
        for rule in self.baseline['expected_rules'].values():
            for pi,pool in enumerate(rule.get('cached_pools',[])):
                for gi,group in enumerate(pool['groups']):
                    for ci in range(len(group['choices'])):
                        for edge in (False,True):
                            grants,wallets,tickets,sizes,outcomes=common.plan(rule,selected=(pi,gi),index=ci,edge=edge)
                            rng=Mock(side_effect=tickets)
                            self.assertEqual(draw_cached(rule,rng,include_wallets=True),([(g,1)for g in grants],outcomes,wallets[len(rule.get('wallet_grants',[])):]))
                            self.assertEqual(rng.call_args_list,[call(n)for n in sizes]);checks+=1
                    n,d=group['probability']['numerator'],group['probability']['denominator']
                    if 0<n<d:
                        for hit,ticket in ((True,0),(True,n-1),(False,n),(False,d-1)):
                            grants,wallets,tickets,sizes,outcomes=common.plan(rule,selected=(pi,gi),hit=hit)
                            tickets[next(i for i,size in enumerate(sizes)if size==d)]=ticket
                            rng=Mock(side_effect=tickets)
                            self.assertEqual(draw_cached(rule,rng,include_wallets=True),([(g,1)for g in grants],outcomes,wallets[len(rule.get('wallet_grants',[])):]))
                            self.assertEqual(rng.call_args_list,[call(v)for v in sizes])
        self.assertEqual(checks,48)

    def test_original_scripts_unknown_conditions_and_cached_time_controls_rejected(self):
        b=resources()[0];rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        pol={k:v['policy']for k,v in b['original_rows'].items()};bindings={int(k):v['binding']for k,v in pol.items()}
        limits=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']
        audit=dict(item_policies=pol,npc_drop_client=dict(matches=[]),money_limits=limits)
        pools={int(k):v for k,v in b['original_pools'].items()}
        for tid in b['candidate_ids']:
            row=rows[str(tid)]
            for change in (dict(condition='return UnknownCondition()'),dict(other_effect=row['other_effect']+'UnknownCall()'),dict(cost_item=1)):
                with self.assertRaises(ValueError):
                    if tid in b['cached_source_ids']:compile_cached(dict(row,**change),self.mall_catalog.items,audit,decoded_pools=pools)
                    else:compile_simple(dict(row,**change),self.mall_catalog.items,bindings,money_limits=limits)
        for tid in b['cached_source_ids']:
            row=rows[str(tid)]
            for key in {str(g['template_id'])for g in reward_grants(b['expected_rules'][str(tid)])}&b['timed_lifetimes'].keys():
                for field,value in (('expire_type',2),('expire_duration',1),('expire_type2',3),('expire_duration2',1),('expire_cron_bytes',1),('expire_cron2_bytes',1),('count_limit_id',1)):
                    changed=deepcopy(audit);changed['item_policies'][key][field]=value
                    with self.assertRaisesRegex(ValueError,'cached_reward_lifetime_or_limit'):compile_cached(row,self.mall_catalog.items,changed,decoded_pools=pools)
        for key in ('182447','2100208','2400150','2490114','2490548','20271048'):self.assertIn(key,self.rules['unsupported'])

    def test_fixed_registration_rejects_each_unmatched_time_field_or_count_limit(self):
        b=self.baseline;path=ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json';pol=json.loads(path.read_bytes());read=Path.read_bytes
        required={str(g['template_id'])for k in b['fixed_source_ids']for g in reward_grants(b['expected_rules'][k])}&b['timed_lifetimes'].keys()
        for field,value in (('expire_type',2),('expire_duration',1),('expire_type2',3),('expire_duration2',1),('expire_cron_bytes',1),('expire_cron2_bytes',1),('count_limit_id',1)):
            changed=deepcopy(pol)
            for key in required:changed[key][field]=value
            raw=json.dumps(changed).encode();document=deepcopy(self.rules)
            for key in b['fixed_source_ids']:del document['items'][key]
            with patch.object(Path,'read_bytes',lambda p:raw if p==path else read(p)):apply_simple_rules(document)
            self.assertFalse(set(b['fixed_source_ids'])&document['items'].keys(),field)

    def test_all31_both_flags_full_state_failed_save_retry_hot_cold_and_use_clocks(self):
        for tid in self.baseline['candidate_ids']:
            rule=self.rules['items'][str(tid)]
            for flags in (0,1):
                label=f'open-{tid}-{flags}';m,g,_=self.connect(tid,flags=flags,label=label);m.persist()
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes();raw=request(slot=7,actor=m.actor,indices=(),amounts=())
                grants,wallets,tickets,sizes,_=common.plan(rule);expected=common.expected_gift(m,g,rule,before.items[0],raw,1,grants,wallets)
                with patch.object(g,'randbelow',Mock(side_effect=tickets)),patch('native_purchase_store.os.replace',side_effect=OSError('phase124 gift'))as failed:
                    self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                g.randbelow=Mock(side_effect=tickets);self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-2:]);self.assertEqual(m.store.state,expected)
                self.assertEqual(g.randbelow.call_args_list,[call(n)for n in sizes])
                for item in m.store.state.items:self.assertEqual((item.expire_time,item.expire_duration),initial_fields(item.template_id,self.wall[0]))
                saved=m.store.path.read_bytes()
                with patch.object(g,'randbelow',side_effect=AssertionError('hot replay redrew')):self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(expected,saved))
                cold,handler,_=self.connect(tid,flags=flags,label=label);expected.items.sort(key=lambda i:i.position)
                self.assertEqual(cold.store.state,expected)
                with patch.object(handler,'randbelow',side_effect=AssertionError('cold replay redrew')):self.assertEqual(result(handler.handle_request(0x3e80,raw)),0)
                self.assertEqual((cold.store.state,cold.store.path.read_bytes()),(expected,saved))

class BatchSessions(unittest.TestCase):
    make_fixture=sessions.BatchSessions.make_fixture
    enter=sessions.BatchSessions.enter
    packet=sessions.BatchSessions.packet
    cold=sessions.BatchSessions.cold
    advance=sessions.BatchSessions.advance
    unchanged=sessions.BatchSessions.unchanged
    replay=sessions.BatchSessions.replay
    source=sessions.BatchSessions.source
    gift=sessions.BatchSessions.gift

    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()

    def ack(self,packets):return int.from_bytes(next(p for p in packets if int.from_bytes(p[4:8],'big')==0x48b)[12:16],'big',signed=True)

    def collect(self,f,s,m,item,*,legacy=False,failure=False):
        alias=self.baseline['original_aliases'][str(item.template_id)];deadline=int(f.wall[0])+alias['duration']
        if legacy:raw=self.packet(f,0x3e80,struct.pack('>BBHBHHi',1,2,item.position,1,alias['positions'][0],0,123));mid=0x3e80
        else:raw=self.packet(f,0x48a,struct.pack('>BBHi',1,2,item.position,123));mid=0x48a
        before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
        if failure:
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase124 collection'))as failed:self.assertLess(self.ack(s.handle_request(mid,raw)),0)
            self.assertTrue(failed.called);self.unchanged(m,before,saved)
        self.assertEqual(self.ack(s.handle_request(mid,raw)),0,f.case.events[-3:])
        self.assertFalse(any(i.guid==item.guid for i in m.store.state.items))
        self.assertEqual(m.store.state.fashion_owned[alias['fashion_id']],deadline)
        after,saved=deepcopy(m.store.state),m.store.path.read_bytes();self.assertEqual(self.ack(s.handle_request(mid,raw)),0);self.unchanged(m,after,saved)
        return raw,mid,alias,deadline

    def test_all31_sources_both_flags_all85_collections_presets_cold_and_expiry(self):
        from native_purchase_store import PurchaseStore
        cases=json.loads((OUT/'phase124_test_plan_20261203.json').read_bytes())['cases']
        all_types={(row['kind'],row['duration'])for row in self.baseline['original_aliases'].values()}
        for flags in (0,1):
            f,s,m,base=self.make_fixture();seen=set();covered=set();samples=[]
            try:
                for case in cases:
                    tid=case['parent'];selected_group=tuple(case['selected'])if case['selected']is not None else None
                    with self.subTest(parent=tid,branch=case['index'],flags=flags):
                        m.store._commit(deepcopy(base));m._restore();s.fashion.completed.clear();s.fashion.expiry_seen.clear()
                        self.source(f,s,m,tid,flags,selected=selected_group,index=case['index'])
                        ids=[0]*35;selected={};deadlines=[]
                        actual=[item for item in m.store.state.items if str(item.template_id)in self.baseline['timed_lifetimes']]
                        self.assertTrue(actual);self.advance(f,10)
                        kinds={(self.baseline['original_aliases'][str(item.template_id)]['kind'],self.baseline['original_aliases'][str(item.template_id)]['duration'])for item in actual}
                        if kinds-covered:samples.append(case);covered.update(kinds)
                        for index,item in enumerate(actual):
                            self.assertEqual((item.expire_time,item.expire_duration),(0,self.baseline['timed_lifetimes'][str(item.template_id)]['expire_duration']))
                            _,_,alias,deadline=self.collect(f,s,m,item,legacy=bool((index+flags)%2),failure=index==0)
                            seen.add(str(item.template_id));ids[alias['positions'][0]-16]=alias['fashion_id'];selected[alias['positions'][0]]=(alias,deadline);deadlines.append(deadline)
                        wire=build_set_wire(ids)
                        self.assertEqual(self.ack(s.handle_request(0x48a,self.packet(f,0x48a,bytes([2,1])+wire+bytes(4)))),0)
                        self.assertEqual(self.ack(s.handle_request(0x48a,self.packet(f,0x48a,struct.pack('>BBi',3,1,0)))),0)
                        owned=deepcopy(m.store.state.fashion_owned)
                        loaded=PurchaseStore(m.store.path,m.actor,self.mall_catalog.policies,wall_clock=lambda:f.wall[0],mono_clock=lambda:f.mono[0])
                        self.assertEqual(loaded.state.fashion_owned,owned);self.assertEqual(loaded.state.fashion_sets[1],wire.hex());self.assertEqual(loaded.state.fashion_active,1)
                        for when in sorted({f.wall[0],*[end+delta for end in deadlines for delta in(-1,0)]}):
                            projection=project_role_fashion(loaded.state,now=when)['equipment']
                            for slot,(alias,end)in selected.items():self.assertEqual(projection[slot],alias['canonical_template']if when<end else 0)
                        with patch.object(m.store,'wall_clock',return_value=max(deadlines)):self.assertTrue(s.fashion.expire())
                        loaded=PurchaseStore(m.store.path,m.actor,self.mall_catalog.policies,wall_clock=lambda:max(deadlines),mono_clock=lambda:f.mono[0])
                        self.assertEqual(loaded.state.fashion_owned,owned);self.assertEqual(loaded.state.fashion_sets[1],wire.hex())
                        projection=project_role_fashion(loaded.state,now=max(deadlines))['equipment']
                        for slot in selected:self.assertEqual(projection[slot],0)
                        if tid==1000668:self.gift(f,s,m,1000669)
                self.assertEqual(seen,set(self.baseline['timed_lifetimes']));self.assertEqual(covered,all_types)
                m.store._commit(deepcopy(base));m._restore();s.fashion.completed.clear();s.fashion.expiry_seen.clear()
                history=[];ids=[0]*35;selected={};types=set();deadlines=[]
                for case in samples:
                    selected_group=tuple(case['selected'])if case['selected']is not None else None
                    history.append(self.source(f,s,m,case['parent'],flags,selected=selected_group,index=case['index']))
                    for item in [item for item in m.store.state.items if str(item.template_id)in self.baseline['timed_lifetimes']]:
                        _,_,alias,deadline=self.collect(f,s,m,item)
                        types.add((alias['kind'],alias['duration']));ids[alias['positions'][0]-16]=alias['fashion_id'];selected[alias['positions'][0]]=alias;deadlines.append(deadline)
                self.assertEqual(types,all_types)
                wire=build_set_wire(ids);s.fashion.commit(sets={1:wire.hex()},active=1);owned=deepcopy(m.store.state.fashion_owned)
                s,m=self.cold(f,s,m);self.replay(s,m,history)
                self.advance(f,max(deadlines)-f.wall[0]);s.close();s,m=self.enter(f)
                self.assertEqual(m.store.state.fashion_owned,owned);self.assertEqual(m.store.state.fashion_sets[1],wire.hex());self.replay(s,m,history)
                projection=project_role_fashion(m.store.state,now=f.wall[0])['equipment']
                for slot in selected:self.assertEqual(projection[slot],0)
            finally:s.close()
