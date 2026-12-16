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
def resources():return json.loads((OUT/'phase125_batch_baseline_20261203.json').read_bytes()),load_catalog(),MallCatalog()

class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    connect=common.BatchRules.connect
    test_all6_level_single_batch_bag_capacity_and_exact_cooldown=common.BatchRules.test_all34_level_batch_capacity_and_exact_original_cooldowns
    test_every_source_wallet_capacity=branches.BatchRules.test_all_original_branches_both_flags_and_each_wallet_capacity

    @classmethod
    def setUpClass(cls):
        b,cls.rules,cls.mall_catalog=resources();cls.baseline=dict(b,cached_source_ids=b['candidate_ids'])

    def test_exact31_definitions35_original_rows_and4095_prior_rules(self):
        b=self.baseline
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(4101,2367))
        self.assertEqual(set(self.rules['items'])-set(b['existing_rule_sha256']),set(b['expected_rules']))
        self.assertEqual(set(self.rules['unsupported']),set(b['prior_unsupported_ids'])-set(b['expected_rules']))
        self.assertEqual((len(b['candidate_ids']),len(b['original_rows']),len(b['original_pools'])),(6,35,0))
        for key,r in b['expected_rules'].items():self.assertEqual(self.rules['items'][key],r,key)
        for key,digest in b['existing_rule_sha256'].items():self.assertEqual(sha256(json.dumps(self.rules['items'][key],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),digest,key)
        for key,v in b['original_rows'].items():
            self.assertEqual(len(v['row']),233,key);self.assertFalse(v['policy']['count_limit_id'])
        for key in map(str,b['candidate_ids']):
            row=b['original_rows'][key]['row'];self.assertFalse(any(row['nGCDGroupIDArray']) or any(row['fGCDLengthArray']))

    def test_all22_original_lifetimes20_equipment_and_original_wear_gates(self):
        b=self.baseline;restored=lifetime_rules();eq=EquipmentCatalog()
        self.assertEqual((len(b['timed_lifetimes']),len(b['original_equipment'])),(22,20))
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

    def test_original_scripts_unknown_conditions_and_effects_rejected(self):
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

    def test_all6_both_flags_full_state_failed_save_retry_hot_cold_and_use_clocks(self):
        for tid in self.baseline['candidate_ids']:
            rule=self.rules['items'][str(tid)]
            for flags in (0,1):
                label=f'open-{tid}-{flags}';m,g,_=self.connect(tid,flags=flags,label=label);m.persist()
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes();raw=request(slot=7,actor=m.actor,indices=(),amounts=())
                grants,wallets,tickets,sizes,_=common.plan(rule);expected=common.expected_gift(m,g,rule,before.items[0],raw,1,grants,wallets)
                with patch.object(g,'randbelow',Mock(side_effect=tickets)),patch('native_purchase_store.os.replace',side_effect=OSError('phase125 gift'))as failed:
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
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase125 collection'))as failed:self.assertLess(self.ack(s.handle_request(mid,raw)),0)
            self.assertTrue(failed.called);self.unchanged(m,before,saved)
        self.assertEqual(self.ack(s.handle_request(mid,raw)),0,f.case.events[-3:])
        self.assertFalse(any(i.guid==item.guid for i in m.store.state.items))
        self.assertEqual(m.store.state.fashion_owned[alias['fashion_id']],deadline)
        after,saved=deepcopy(m.store.state),m.store.path.read_bytes();self.assertEqual(self.ack(s.handle_request(mid,raw)),0);self.unchanged(m,after,saved)
        return raw,mid,alias,deadline

    def identity_ack(self,packets,mid):
        return int.from_bytes(next(packet for packet in packets if int.from_bytes(packet[4:8],'big')==mid)[12:16],'big',signed=True)

    def test_all6_actual_sources_both_flags_original_third_reset_atomic_retry_and_cold(self):
        from native_purchase_store import PurchaseStore
        for flags in (0,1):
            f,s,m,base=self.make_fixture();seen=set()
            try:
                for tid in self.baseline['candidate_ids']:
                    with self.subTest(parent=tid,flags=flags):
                        draft=deepcopy(base);draft.identity['core']['talent_exp']['exp']=60000
                        m.store._commit(draft);m._restore();s.fashion.completed.clear();s.fashion.expiry_seen.clear()
                        gift_history=[self.source(f,s,m,tid,flags)];token=next(item for item in m.store.state.items if item.template_id==9554010)
                        self.assertEqual((token.count,token.flags),(1,1))
                        for ordinal,cost in ((1,100000),(2,500000)):
                            self.assertEqual(self.identity_ack(s.handle_request(0xc27,self.packet(f,0xc27,b'\x08\x01')),0xc28),0,f.case.events[-3:])
                            before=deepcopy(m.store.state)
                            self.assertEqual(self.identity_ack(s.handle_request(0xc29,self.packet(f,0xc29,b'\x08')),0xc2a),0,f.case.events[-3:])
                            self.assertEqual(m.store.state.identity['core']['reset_times'],ordinal)
                            self.assertEqual(next(item for item in m.store.state.items if item.guid==token.guid),token)
                            self.assertEqual(m.store.state.wallets,dict(before.wallets,bound_silver=before.wallets['bound_silver']-cost))
                        self.assertEqual(self.identity_ack(s.handle_request(0xc27,self.packet(f,0xc27,b'\x08\x01')),0xc28),0)
                        learn=self.packet(f,0xc4f,bytes((8,16,1)))
                        response=next(packet for packet in s.handle_request(0xc4f,learn)if int.from_bytes(packet[4:8],'big')==0xc50)
                        self.assertEqual(struct.unpack('>BBBi',response[12:]),(8,16,1,0),f.case.events[-3:])
                        self.assertEqual(m.store.state.identity['core']['talent_exp']['exp'],44800)
                        reset_raw=self.packet(f,0xc29,b'\x08');before,saved=deepcopy(m.store.state),m.store.path.read_bytes();reset_nonce=s.identity.tx.nonce
                        with patch('native_purchase_store.os.replace',side_effect=OSError('phase125 reset'))as failed:
                            with self.assertRaises(OSError):s.handle_request(0xc29,reset_raw)
                        self.assertTrue(failed.called);self.unchanged(m,before,saved)
                        self.assertEqual(self.identity_ack(s.handle_request(0xc29,reset_raw),0xc2a),0,f.case.events[-3:])
                        self.assertFalse(any(item.guid==token.guid for item in m.store.state.items))
                        self.assertEqual(m.store.state.identity['core']['reset_times'],3)
                        self.assertEqual((m.store.state.identity['core']['talent_exp']['exp'],m.store.state.identity['core']['talent_exp']['cost_exp']),(60000,0))
                        self.assertEqual(m.store.state.wallets,before.wallets)
                        self.assertEqual(m.store.state.items,[item for item in before.items if item.guid!=token.guid])
                        after,saved=deepcopy(m.store.state),m.store.path.read_bytes();self.assertEqual(self.identity_ack(s.handle_request(0xc29,reset_raw),0xc2a),0);self.unchanged(m,after,saved)
                        self.assertEqual(self.identity_ack(s.handle_request(0xc27,self.packet(f,0xc27,b'\x08\x01')),0xc28),0)
                        before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                        self.assertLess(self.identity_ack(s.handle_request(0xc29,self.packet(f,0xc29,b'\x08')),0xc2a),0)
                        self.unchanged(m,before,saved)
                        ids=[0]*35;selected={}
                        for index,item in enumerate([item for item in m.store.state.items if str(item.template_id)in self.baseline['original_aliases']]):
                            _,_,alias,deadline=self.collect(f,s,m,item,legacy=bool((index+flags)%2),failure=index==0)
                            seen.add(str(item.template_id));ids[alias['positions'][0]-16]=alias['fashion_id'];selected[alias['positions'][0]]=(alias,deadline)
                        s.fashion.commit(sets={1:build_set_wire(ids).hex()},active=1)
                        loaded=PurchaseStore(m.store.path,m.actor,self.mall_catalog.policies,wall_clock=lambda:f.wall[0],mono_clock=lambda:f.mono[0])
                        self.assertEqual(loaded.state.identity,m.store.state.identity);self.assertEqual(loaded.state.fashion_owned,m.store.state.fashion_owned);self.assertEqual(loaded.state.wallets,m.store.state.wallets)
                        for slot,(alias,deadline)in selected.items():
                            self.assertEqual(project_role_fashion(loaded.state,now=deadline-1)['equipment'][slot],alias['canonical_template'])
                            self.assertEqual(project_role_fashion(loaded.state,now=deadline)['equipment'][slot],0)
                self.assertEqual(seen,set(self.baseline['original_aliases']))
                s,m=self.cold(f,s,m);self.replay(s,m,gift_history)
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch.object(s.identity.tx,'nonce',reset_nonce):self.assertEqual(self.identity_ack(s.handle_request(0xc29,reset_raw),0xc2a),0)
                self.unchanged(m,before,saved)
            finally:s.close()
