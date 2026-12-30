from copy import deepcopy
from functools import cache
from hashlib import sha256
from pathlib import Path
import json, unittest
from unittest.mock import Mock, call, patch

from cooldown_protocol import CooldownRow, decode_cooldown
from gift_catalog import load_catalog
from gift_cached_random_rules import compile_cached, draw_cached
from gm_core import execute
from native_item_cooldowns import ITEM_CD, build_item_cooldown, shared_item_ids
from native_mall_catalog import MallCatalog
from native_purchase_store import MAX_RECEIPTS
import native_recovery_medicine as medicine
from static import test_phase114_batch as common
from static import test_phase119_batch as branches
from static import test_phase121_batch as previous
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1]; OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
@cache
def resources(): return json.loads((OUT/'phase122_batch_baseline_20261203.json').read_bytes()),load_catalog(),MallCatalog()

class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    connect=common.BatchRules.connect
    test_three_sources_both_flags_full_state_atomic_retry_hot_cold=common.BatchRules.test_all34_sources_both_flags_full_state_failed_save_retry_hot_and_cold
    test_three_levels_single_batch_capacity_and_exact_cooldowns=common.BatchRules.test_all34_level_batch_capacity_and_exact_original_cooldowns
    test_all_original_branches_both_flags_and_each_wallet_capacity=branches.BatchRules.test_all_original_branches_both_flags_and_each_wallet_capacity

    @classmethod
    def setUpClass(cls): cls.baseline,cls.rules,cls.mall_catalog=resources()

    def test_exact_three_definitions26_records_and4030_prior_rules(self):
        b=self.baseline
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(4033,2435))
        self.assertEqual(set(self.rules['items'])-set(b['existing_rule_sha256']),set(b['expected_rules']))
        self.assertEqual(set(self.rules['unsupported']),set(b['prior_unsupported_ids'])-set(b['expected_rules']))
        self.assertEqual((len(b['original_rows']),len(b['original_pools'])),(26,3))
        for key,rule in b['expected_rules'].items(): self.assertEqual(self.rules['items'][key],rule,key)
        for key,digest in b['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key],sort_keys=True,ensure_ascii=False).encode()).hexdigest(),digest,key)
        for key,row in b['original_rows'].items():
            self.assertEqual(len(row['row']),233)
            self.assertFalse(any(row['policy'][f] for f in ('expire_type','expire_duration','expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes','count_limit_id')),key)

    def test_all84_original_weight_interval_ends(self):
        checks=0
        for rule in self.baseline['expected_rules'].values():
            for pi,pool in enumerate(rule['cached_pools']):
                for gi,group in enumerate(pool['groups']):
                    for ci in range(len(group['choices'])):
                        for edge in (False,True):
                            grants,wallets,tickets,sizes,outcomes=common.plan(rule,selected=(pi,gi),index=ci,edge=edge)
                            rng=Mock(side_effect=tickets)
                            self.assertEqual(draw_cached(rule,rng,include_wallets=True),([(g,1) for g in grants],outcomes,wallets))
                            self.assertEqual(rng.call_args_list,[call(n) for n in sizes]); checks+=1
        self.assertEqual(checks,78)

    def test_strict_scripts_and_unresolved_wines_remain_blocked(self):
        b=self.baseline; rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
        policies={k:v['policy'] for k,v in b['original_rows'].items()}
        audit=dict(item_policies=policies,npc_drop_client=dict(matches=[]),money_limits=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits'])
        for tid in b['candidate_ids']:
            row=rows[str(tid)]
            for change in (dict(condition='return UnknownCondition()'),dict(other_effect=row['other_effect']+'UnknownCall()'),dict(cost_item=1)):
                with self.assertRaises(ValueError): compile_cached(dict(row,**change),self.mall_catalog.items,audit,decoded_pools={int(k):v for k,v in b['original_pools'].items()})
        wines=json.loads((OUT/'phase122_attribute_medicines_probe_20261203.json').read_bytes())
        self.assertEqual((len(wines['medicines']),len(wines['parent_candidates'])),(13,23))
        for key in wines['parent_candidates']: self.assertIn(key,self.rules['unsupported'])
        self.assertFalse(set(map(int,wines['medicines'])) & medicine.IMMEDIATE.keys())

class InnerMedicines(unittest.TestCase):
    open=previous.InstantMedicines.open
    setUp=previous.InstantMedicines.setUp
    reset=previous.InstantMedicines.reset
    raw=previous.InstantMedicines.raw
    unchanged=previous.InstantMedicines.unchanged
    test_all_eight_both_flags_full_state_atomic_retry_clamp_heal_cold_and_replay=previous.InstantMedicines.test_six_both_flags_full_state_atomic_retry_amount_clamp_heal_cold_and_replay
    test_all_eight_original_levels_scene_duel_buffs_and_single_self_envelopes=previous.InstantMedicines.test_six_original_levels_scene_duel_buffs_and_single_self_envelopes
    test_all_registered_shared_pairs_both_directions_exact180_seconds_and_independent_groups=previous.InstantMedicines.test_all_registered_shared_pairs_both_directions_exact180_seconds_and_independent_groups
    test_concurrent_retry_and_shared_medicines_commit_only_once=previous.InstantMedicines.test_concurrent_retry_and_two_shared_medicines_commit_only_once

    @classmethod
    def setUpClass(cls): cls.baseline,_,cls.catalog=resources()

    def test_two_original_inner_skills_amount_levels_and_native_group_wire(self):
        self.assertEqual(set(self.baseline['medicine_definitions']),{'2002018','9002043'})
        for key,row in self.baseline['medicine_definitions'].items():
            tid=int(key)
            self.assertEqual(medicine.IMMEDIATE[tid],(1,row['amount'],row['minimum_level']))
            self.assertEqual(ITEM_CD[tid],dict(skill_id=row['skill_id'],individual_ms=180000,groups=((1988,180000,1.0),)))
            for remaining in (180000,179999,1,0):
                actor,rows=decode_cooldown(build_item_cooldown(tid,remaining)[0])
                self.assertIsNone(actor)
                self.assertEqual(rows,[CooldownRow(2,tid,remaining,180000),CooldownRow(0,1988,remaining,180000)])
            self.assertEqual(set(shared_item_ids(tid)),{2002018,9002041,9002042,9002043})
        for key,row in self.baseline['prior_cooldown_config'].items(): self.assertEqual(json.loads(json.dumps(ITEM_CD[int(key)])),row)
        self.assertEqual(len(medicine.IMMEDIATE),8)

    def test_two_medicines_stale_save_and_receipt_capacity_leave_dose_untouched(self):
        for tid in (2002018,9002043):
            self.reset([tid]); raw=self.raw(tid)
            self.assertEqual(result(medicine.handle(self.coordinator,raw)),0)
            from native_purchase_store import PurchaseStore
            receipt=deepcopy(next(iter(self.mall.store.state.receipts.values())))
            newer=PurchaseStore(self.mall.store.path,self.mall.actor,self.catalog.policies,wall_clock=lambda:self.wall[0],mono_clock=lambda:self.mono[0])
            draft=deepcopy(newer.state); draft.powers[1]=(27,draft.powers[1][1]); newer._commit(draft)
            live=deepcopy(self.mall.store.state); saved=self.mall.store.path.read_bytes()
            for packet in (raw,self.raw(tid)):
                self.assertLess(result(medicine.handle(self.coordinator,packet)),0)
                self.assertEqual((self.mall.store.state,self.mall.store.path.read_bytes()),(live,saved))
            self.open('capacity-'+str(tid)); self.reset([tid]); raw=self.raw(tid)
            self.mall.store.state.receipts={str(i):deepcopy(receipt) for i in range(MAX_RECEIPTS)}
            before,saved=deepcopy(self.mall.store.state),self.mall.store.path.read_bytes()
            with patch.object(self.mall.store,'assert_current_save'):
                self.assertLess(result(medicine.handle(self.coordinator,raw)),0)
            self.unchanged(before,saved)

class BatchSessions(unittest.TestCase):
    make_fixture=previous.BatchSessions.make_fixture
    enter=previous.BatchSessions.enter
    packet=previous.BatchSessions.packet
    cold=previous.BatchSessions.cold
    advance=previous.BatchSessions.advance
    unchanged=previous.BatchSessions.unchanged
    replay=previous.BatchSessions.replay
    stock=previous.BatchSessions.stock
    gift=previous.BatchSessions.gift
    gem=previous.BatchSessions.gem
    cv=previous.BatchSessions.cv
    source=previous.BatchSessions.source
    dose=previous.BatchSessions.dose

    @classmethod
    def setUpClass(cls): cls.baseline,cls.rules,cls.mall_catalog=resources()

    def test_three_real_five_stage_chains_both_flags_delivered_medicines_and_cold_replays(self):
        for flags in (0,1):
            for first in (1000521,1000529,1000537):
                f,s,m,_=self.make_fixture(); history=[self.source(f,s,m,first,flags)]; doses=[]
                try:
                    for stage in range(5):
                        tid=first+stage
                        if stage:
                            self.assertEqual(self.stock(m,tid),1)
                            history.append(self.gift(f,s,m,tid,failure=stage==1))
                        grants=common.plan(self.rules['items'][str(tid)])[0]
                        drug=next(g['template_id'] for g in grants if g['template_id'] in medicine.IMMEDIATE)
                        doses.append(self.dose(f,s,m,drug,failure=stage==0))
                        for grant in grants:
                            child=grant['template_id']
                            if child in medicine.IMMEDIATE or first<=child<first+5: continue
                            if 110101<=child<=140503:
                                self.gem(f,s,m,next(i for i in m.store.state.items if i.template_id==child),failure=False)
                            elif str(child) in self.rules['items'] and self.rules['items'][str(child)].get('wallet_grants'):
                                item=next(i for i in m.store.state.items if i.template_id==child)
                                history.append(self.gift(f,s,m,child,count=item.count,failure=False))
                        if stage<4: self.assertEqual(self.stock(m,tid+1),1)
                    s,m=self.cold(f,s,m); self.replay(s,m,history)
                    before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    for nonce,raw in doses:
                        m.nonce=nonce; self.assertEqual(result(medicine.handle(s,raw)),0); self.unchanged(m,before,saved)
                finally: s.close()

    def test_two_inner_medicines_real_group_peers_both_directions_exact_boundary_and_cold(self):
        f,s,m,base=self.make_fixture()
        try:
            for first in (2002018,9002043):
                for second in (2002018,9002041,9002042,9002043):
                    if first==second: continue
                    m.store._commit(deepcopy(base)); m._restore()
                    for tid in (first,second):
                        f.tick+=1; execute(m,dict(action='grant',template_id=tid,count=2,bound=1),f'{1221000000+f.tick:032x}')
                    self.advance(f,180)
                    before_count={tid:self.stock(m,tid) for tid in (first,second)}
                    def use(tid):
                        f.tick+=1; item=next(i for i in m.store.state.items if i.template_id==tid)
                        return request(tick=f.tick,slot=item.position,actor=f.actor,indices=(),amounts=())
                    self.assertEqual(result(s.handle_request(0x3e80,use(first))),0)
                    raw=use(second); before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    self.assertLess(result(s.handle_request(0x3e80,raw)),0); self.unchanged(m,before,saved)
                    s,m=self.cold(f,s,m); self.advance(f,179.999)
                    before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    self.assertLess(result(s.handle_request(0x3e80,raw)),0); self.unchanged(m,before,saved)
                    self.advance(f,.001); self.assertEqual(result(s.handle_request(0x3e80,raw)),0,(first,second))
                    self.assertEqual({tid:self.stock(m,tid) for tid in (first,second)},{tid:n-1 for tid,n in before_count.items()})
        finally: s.close()
