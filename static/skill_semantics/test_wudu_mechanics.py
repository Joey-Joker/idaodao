"""Each new Wudu description clause plus transaction/unknown-fact guards.

These exercise pure executable proposals; external-owner rows remain marked
delegated, and neither these tests nor a matrix imply visual acceptance.
"""
from pathlib import Path
import copy
import json
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from career_profiles import load_profiles
from native_knack_effects import expand_groups
from native_career_mechanic_state import NAMESPACE
import native_wudu_mechanics as w

ACTOR=281475032260659;TARGET=(2<<48)+991
SCOPE=(ACTOR,10001,'wudu-scene',0)


class WuduTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.base=load_profiles(130)[5]

    def setUp(self):
        self.profile=copy.deepcopy(type(self).base)
        self.state=dict(buffs={'unrelated':{'id':7}},career_semantics={'8':dict(statuses={'other':{'until':9999}},once=[],counters={})})
        self.powers={0:(500,1000),1:(100,100),4:(500,1000),9:(500,1000)}
        self.now=100.;self.serial=0;self.plans=[]

    def select(self,gid):
        self.profile['_knack_deco_groups']=[gid];self.profile['deco_ids']=expand_groups([gid])

    def context(self,root,**kw):
        self.serial+=1
        c=dict(scope=SCOPE,powers=copy.deepcopy(self.powers),now=self.now,root=root,
            phase=root,flow=self.serial,generation=1,ordinal=1,event_id='event:'+str(self.serial),
            target=TARGET,target_alive=True,target_is_enemy=True,target_is_player=False,
            target_super_armor=False,target_control_immune=False,target_hp_before=(1000,1000),
            hit=True,damage=100,killed=False,target_count=1,distance=200,accepted=True,battle=False,
            position=(1000,1000,1000,0))
        c.update(kw);return c

    def apply(self,event,root,**kw):
        c=self.context(root,**kw);before=copy.deepcopy(self.state);powers=copy.deepcopy(self.powers);profile=copy.deepcopy(self.profile)
        plan=w.evaluate(event,self.profile,self.state,c)
        self.assertEqual(self.state,before);self.assertEqual(self.powers,powers);self.assertEqual(self.profile,profile)
        if plan is not None:
            plan.validate(self.profile,self.state,c);self.state=plan.install(self.state);self.powers.update(plan.power_changes());self.plans.append(plan)
            self.assertEqual(self.state['buffs'],before['buffs']);self.assertEqual(self.state[NAMESPACE]['8'],before[NAMESPACE]['8'])
        return plan

    def actions(self,kind=None):
        rows=[a for p in self.plans for a in p.actions]
        return rows if kind is None else[a for a in rows if a['kind']==kind]

    def setup_feature(self,feature):
        groups={
            'knack.50202':19001100,'knack.50203':19001200,'knack.50204':19001300,
            'knack.50402':19002100,'knack.50403':19002200,'knack.50404':19002300,
            'knack.50602':19003100,'knack.50603':19003200,'knack.50604':19003300,
            'knack.50802':19004100,'knack.50803':19004200,'knack.50804':19004300,
            'knack.50002':17110101,'knack.50003':17110201,'knack.50004':17110301}
        if feature in groups:self.select(groups[feature])
        if feature=='basic.final_reset':self.apply('hit',w.BASIC,phase=17100301)
        elif feature in('basic.area','baohun.area','black.area'):
            root,phase={'basic.area':(w.BASIC,17100101),'baohun.area':(w.BAOHUN,17101101),'black.area':(w.BLACK,w.BLACK)}[feature]
            self.apply('before_damage',root,phase=phase)
        elif feature=='baohun.rush':self.apply('cast',w.BAOHUN)
        elif feature=='suoming.rush':self.apply('cast',w.SUOMING)
        elif feature in('basic.shadow','stealth.shadow'):
            self.apply('cast',w.STEALTH);self.apply('cast',w.BASIC,flow=80)
            self.apply('before_damage',w.BASIC,flow=80);self.apply('hit',w.BASIC,flow=80)
        elif feature=='basic.launch':
            self.apply('cast',1107005,movement_accepted=True);self.apply('hit',w.BASIC)
        elif feature in('baohun.second','baohun.evade'):
            self.apply('cast',w.BAOHUN);self.apply('incoming',0,incoming_ordinary=True)
            self.apply('incoming',0,incoming_ordinary=True)
        elif feature=='baohun.soul':self.apply('hit',w.BAOHUN,phase=17101201)
        elif feature in('phoenix.suppress','phoenix.soul'):self.apply('hit',w.PHOENIX,phase=17102601)
        elif feature in('phoenix.air','suoming.air','kuang.air'):
            root={'phoenix.air':w.PHOENIX,'suoming.air':w.SUOMING,'kuang.air':w.KUANGFENG}[feature]
            self.apply('cast',root,source_low_airborne=True)
        elif feature in('bianfu.retreat','bianfu.immunity'):
            self.apply('cast',w.BIANFU,bianfu_operation='open');self.apply('incoming',0,incoming_ordinary=True)
        elif feature=='feique.immunity':
            self.apply('cast',w.FEIQUE);self.apply('incoming',0)
        elif feature=='feique.single':self.apply('before_damage',w.FEIQUE,phase=17104301,target_count=1)
        elif feature=='feique.whiff':self.apply('hit',w.FEIQUE,phase=17104301,target_count=0,hit=False,damage=0,paid_costs={9:200})
        elif feature=='feique.longzhu':
            self.apply('before_damage',w.FEIQUE,longzhu_feique=True,target_has_owned_soul=True)
            self.apply('hit',w.FEIQUE,longzhu_feique=True,target_count=8)
            self.apply('incoming',0)
        elif feature=='black.broken':self.apply('hit',w.BLACK,target_dingli_broken=True)
        elif feature=='lingshe.pull':self.apply('hit',w.LINGSHE)
        elif feature=='lingshe.longzhu':
            self.apply('before_damage',w.LINGSHE,longzhu_lingshe=True)
            self.apply('hit',w.LINGSHE,longzhu_lingshe=True,proc_roll=.1)
        elif feature in('kuang.near','kuang.soul'):self.apply('hit',w.KUANGFENG)
        elif feature=='kuang.execute':self.apply('before_damage',w.KUANGFENG,target_hp_before=(20,100))
        elif feature=='kuang.elite':self.apply('hit',w.KUANGFENG,target_hp_before=(10,100),damage=10,killed=True,target_is_elite=True)
        elif feature in('suoming.launch','suoming.longzhu'):
            self.apply('hit',w.SUOMING,longzhu_suoming=True);self.apply('hit',w.BASIC)
        elif feature=='parasite.implant':self.apply('cast',w.PARASITE)
        elif feature=='parasite.stacks':self.apply('cast',w.PARASITE);self.apply('hit',w.BASIC)
        elif feature in('parasite.detonate','shenyi.activate'):
            self.apply('cast',w.PARASITE);self.apply('hit',w.BASIC);self.apply('cast',w.SHENYI)
        elif feature in('stealth.base','stealth.ghost'):
            self.apply('cast',w.STEALTH);self.apply('incoming',0,incoming_ordinary=True)
        elif feature=='stealth.sense':
            self.apply('cast',w.STEALTH)
            for _ in range(3):self.apply('cast',w.STEALTH,target_in_front=True)
        elif feature=='soul.burst':
            self.apply('hit',w.KUANGFENG);self.now=110
            self.apply('tick',0,targets={str(TARGET):dict(alive=True,enemy=True,visible=True)})
        elif feature=='soul.shaqi':self.powers[9]=(1000,1000);self.apply('tick',0,battle=True)
        elif feature=='knack.50202':self.apply('hit',w.BLACK)
        elif feature=='knack.50203':
            self.apply('before_damage',w.BLACK,target_is_player=False);self.apply('hit',w.BLACK);self.now=101
            self.apply('tick',0,targets={str(TARGET):dict(alive=True,enemy=True,visible=True)})
        elif feature=='knack.50204':self.apply('before_damage',w.BLACK);self.apply('hit',w.BLACK)
        elif feature=='knack.50402':self.apply('before_damage',w.FEIQUE);self.apply('hit',w.FEIQUE)
        elif feature=='knack.50403':self.apply('before_damage',w.FEIQUE,target_is_player=False)
        elif feature=='knack.50404':self.apply('before_damage',w.FEIQUE,target_count=3,target_is_player=True,target_player_count=3)
        elif feature=='knack.50602':self.apply('hit',w.KUANGFENG,distance=200)
        elif feature=='knack.50603':self.apply('before_damage',w.KUANGFENG,target_super_armor=True)
        elif feature=='knack.50604':
            self.apply('hit',w.KUANGFENG,target_hp_before=(10,100),damage=10)
            self.apply('cast',w.BASIC,flow=81);self.apply('before_damage',w.BASIC,flow=81)
        elif feature in('knack.50802','knack.50804'):
            self.apply('hit',w.KUANGFENG);self.apply('cast',w.SHENYI)
        elif feature=='knack.50803':
            self.apply('hit',w.KUANGFENG);self.apply('before_damage',w.BASIC)
        elif feature=='knack.50002':self.apply('cast',w.PARASITE)
        elif feature=='knack.50003':
            self.apply('cast',w.PARASITE)
            for _ in range(10):self.apply('hit',w.BASIC)
            self.apply('cast',w.SHENYI,target_is_player=False)
        elif feature=='knack.50004':
            self.apply('cast',w.PARASITE);self.apply('hit',w.BASIC)
            self.apply('cast',w.SHENYI);self.apply('hit',w.SHENYI,target_count=4);self.apply('incoming',0)
        else:self.fail('No actual feature scenario '+feature)

    def test_matrix_covers_exact_15_roots_and_18_current_variants(self):
        rows=w.feature_matrix()
        self.assertEqual(set(r['root']for r in rows),set(w.ROOTS)-w.fusion.ROOTS);self.assertEqual(len(set(w.ROOTS)-w.fusion.ROOTS),15)
        self.assertEqual(sum(r['feature_id'].startswith('knack.')for r in rows),18)
        self.assertTrue(all(r['runtime_executed_by_this_module']is False for r in rows))

    def test_unknown_condition_facts_do_not_become_true(self):
        self.select(19003200)
        plan=self.apply('before_damage',w.KUANGFENG,target_super_armor=None)
        self.assertNotIn('knack.50603',plan.handled)
        self.select(19002200)
        for player in (True,None):
            plan=self.apply('before_damage',w.FEIQUE,target_is_player=player)
            self.assertNotIn('damage_multiplier',plan.modifiers)
        plan=self.apply('cast',w.PHOENIX,source_low_airborne=None)
        self.assertNotIn('allow_low_airborne',plan.modifiers)

    def test_no_hit_or_no_positive_damage_never_implants_pulls_or_heals(self):
        for changes in(dict(hit=False),dict(damage=0),dict(killed=None)):
            plan=self.apply('hit',w.KUANGFENG,**changes)
            self.assertFalse(plan.actions);self.assertFalse(plan.power_changes())
        plan=self.apply('hit',w.LINGSHE,hit=False);self.assertFalse(plan.actions)

    def test_soul_expiry_and_reimplant_delegate_one_tracking_consume_without20pct_credit(self):
        old=self.powers[9];self.apply('hit',w.KUANGFENG)
        plan=self.apply('hit',w.KUANGFENG)
        consumes=[a for a in plan.actions if a['kind']=='delegate'and a['operation']=='prepare_consume']
        self.assertEqual(len(consumes),1);row=consumes[0]
        self.assertEqual(row['source_actor'],ACTOR);self.assertEqual(row['scope'],list(SCOPE))
        self.assertTrue(row['cancel_expiry']);self.assertTrue(row['commit_consume_after_same_store'])
        self.assertTrue(row['no_resource_credit_here']);self.assertEqual(self.powers[9],old)
        burst=next(a for a in plan.actions if a['kind']=='soul_damage')
        self.assertLess(plan.actions.index(row),plan.actions.index(burst))

    def test_shenyi_soul_deadline_selects_activation_or_expiry_before_consuming(self):
        self.select(19004100)
        for elapsed,reason,multiplier in((9.999,'activate',2),(10,'expiry',1),(10.25,'expiry',1)):
            with self.subTest(elapsed=elapsed):
                self.apply('hit',w.KUANGFENG);self.now+=elapsed
                powers=copy.deepcopy(self.powers);plan=self.apply('cast',w.SHENYI)
                consumes=[a for a in plan.actions if a['kind']=='delegate'and a['operation']=='prepare_consume']
                bursts=[a for a in plan.actions if a['kind']=='soul_damage']
                self.assertEqual(len(consumes),1);self.assertEqual(len(bursts),1)
                self.assertEqual(consumes[0]['reason'],reason)
                self.assertEqual((bursts[0]['reason'],bursts[0]['multiplier']),(reason,multiplier))
                self.assertEqual((bursts[0]['flat'],bursts[0]['attack_factor']),(4,.216))
                self.assertLess(plan.actions.index(consumes[0]),plan.actions.index(bursts[0]))
                self.assertTrue(consumes[0]['cancel_expiry']);self.assertTrue(consumes[0]['no_resource_credit_here'])
                self.assertEqual(any(a['kind']=='target_debuff'for a in plan.actions),reason=='activate')
                self.assertEqual(self.powers,powers);self.assertFalse(plan.power_changes())
                self.assertNotIn(str(TARGET),self.state[NAMESPACE]['5']['counters']['souls'])
                again=self.apply('cast',w.SHENYI)
                self.assertFalse(any(a['kind']=='soul_damage'for a in again.actions))
                tick=self.apply('tick',0,targets={str(TARGET):dict(alive=True,enemy=True,visible=True)})
                self.assertFalse(any(a['kind']=='soul_damage'for a in tick.actions))

    def test_boss_or_player_extra_recovery_is_passed_to_the_tracking_owner(self):
        self.apply('hit',w.KUANGFENG)
        p=self.apply('hit',w.KUANGFENG,target_is_boss=False,target_is_player=True)
        row=next(a for a in p.actions if a['kind']=='delegate'and a['operation']=='prepare_consume')
        self.assertIs(row['target_is_boss'],False);self.assertIs(row['target_is_player'],True)
        self.assertIn('verified boss or signed player30%',row['extra_recovery_policy'])
        self.assertEqual(self.powers[9],(500,1000))

    def test_one_launch_area_keeps_all_real_targets_and_one_ten_second_cooldown(self):
        self.apply('cast',1107005,movement_accepted=True)
        self.apply('hit',w.BASIC,flow=81,target=TARGET)
        self.now=100.1;p=self.apply('hit',w.BASIC,flow=81,target=TARGET+1)
        self.assertTrue(any(a['kind']=='control'for a in p.actions))
        self.assertEqual(self.state[NAMESPACE]['5']['counters']['launch_ready_at'],110)
        p=self.apply('hit',w.BASIC,flow=82)
        self.assertFalse(any(a['kind']=='control'for a in p.actions))

    def test_two_mutually_exclusive_forms_cannot_stack_in_forged_profile(self):
        self.profile['_knack_deco_groups']=[19002100,19002200]
        self.profile['deco_ids']=expand_groups(self.profile['_knack_deco_groups'])
        with self.assertRaisesRegex(ValueError,'Conflicting'):
            self.apply('before_damage',w.FEIQUE)

    def test_wrong_soul_expiry_target_facts_or_death_never_pay(self):
        self.apply('hit',w.KUANGFENG);self.now=110
        plan=self.apply('tick',0,targets={str(TARGET):dict(alive=False,enemy=True,visible=True)})
        self.assertFalse(plan.actions);self.assertFalse(plan.power_changes())
        self.assertEqual(self.powers[9],(500,1000))

    def test_tick_actions_keep_real_passive_source_instead_of_root_zero(self):
        self.apply('hit',w.KUANGFENG);self.now=110
        p=self.apply('tick',0,targets={str(TARGET):dict(alive=True,enemy=True,visible=True)})
        self.assertTrue(p.actions)
        self.assertTrue(all(a['source_root']==w.SOUL for a in p.actions))
        self.assertTrue(all(a['trigger_root']==0 for a in p.actions))

    def test_passive_cannot_become_c2s_castable_or_add_parasite_direct_hit_stacks(self):
        self.assertIsNone(self.apply('cast',w.SOUL))
        self.assertIsNone(self.apply('cast',w.CHUANFENG))
        self.apply('cast',w.PARASITE);self.apply('hit',w.SOUL)
        self.assertEqual(self.state[NAMESPACE]['5']['statuses']['parasite:'+str(TARGET)]['stacks'],0)

    def test_baohun_incoming_followup_keeps_original_root_receipt_and_never_new_fee(self):
        self.apply('cast',w.BAOHUN,flow=71,generation=8)
        p=self.apply('incoming',0,incoming_ordinary=True)
        row=next(a for a in p.actions if a['kind']=='authorized_followup')
        self.assertEqual((row['source_root'],row['root'],row['skill']),(w.BAOHUN,w.BAOHUN,17101201))
        self.assertEqual((row['flow'],row['generation']),(71,8))
        self.assertTrue(row['no_new_charge']);self.assertTrue(row['require_original_entry_receipt'])
        self.assertEqual(row['at_position'],[1000,1000,1000,0])

    def test_feique_whiff_requires_actual_cost_receipt_and_refunds_once(self):
        c=self.context(w.FEIQUE,phase=17104301,target_count=0,hit=False,damage=0,paid_costs={9:200})
        plan=w.evaluate('hit',self.profile,self.state,c);self.assertEqual(plan.power_changes()[9],(600,1000))
        state=plan.install(self.state);again=w.evaluate('hit',self.profile,state,c)
        self.assertTrue(again.duplicate);self.assertFalse(again.power_changes())
        for paid in({}, {9:0}):
            q=self.apply('hit',w.FEIQUE,phase=17104301,target_count=0,hit=False,damage=0,paid_costs=paid)
            self.assertFalse(q.power_changes())

    def test_existing_drinking_and_knack_cd_projection_are_not_applied_twice(self):
        p=self.apply('before_damage',w.KUANGFENG,target_hp_before=(10,100),existing_effects=['wudu_blood_execute'])
        self.assertNotIn('damage_multiplier',p.modifiers);self.assertNotIn('crit_add',p.modifiers)
        self.assertEqual(p.modifiers['force_crit'],1) # legacy.8 cap is not true guaranteed critical
        self.select(17110101)
        p=self.apply('cast',w.PARASITE,effective_row={'_knack_semantics':{'applied':[{'row_id':17110101,'field':64}]}})
        self.assertNotIn('cooldown_delta_ms',p.modifiers)

    def test_second_bianfu_cancel_is_not_a_second_retreat_or_fee(self):
        p=self.apply('cast',w.BIANFU,bianfu_operation='cancel')
        self.assertFalse(p.actions);self.assertFalse(p.power_changes());self.assertFalse(p.modifiers)

    def test_shaqi_removes_only_its_own_buff_when_full_pool_or_battle_condition_ends(self):
        self.powers[9]=(1000,1000);self.apply('tick',0,battle=True)
        self.powers[9]=(999,1000);p=self.apply('tick',0,battle=True)
        rows=[a for a in p.actions if a['kind']=='remove_conditional_stat_buff']
        self.assertEqual(rows[0]['buff_id'],171087);self.assertTrue(rows[0]['owned_only'])

    def test_sense_stays_five_plus_four_point_five_and_locks_only_after_three(self):
        self.apply('cast',w.STEALTH)
        for i in range(4):self.apply('cast',w.STEALTH,target_in_front=True)
        row=self.state[NAMESPACE]['5']['statuses']['stealth']
        self.assertEqual((row['senses'],row['until']),(3,109.5))
        locks=[a for a in self.actions('target_debuff')if a.get('status')=='qinggong_lock']
        self.assertEqual(len(locks),1);self.assertEqual(locks[0]['seconds'],3)

    def test_ghost_dingli_protection_requires_ordinary_hit_and_original_window(self):
        self.apply('cast',w.STEALTH)
        for elapsed,ordinary,bypass,protected in((0,True,False,True),(1.499,True,False,True),
                (1.5,True,False,False),(0,False,False,False),(0,True,True,False)):
            with self.subTest(elapsed=elapsed,ordinary=ordinary,bypass=bypass):
                self.now=100+elapsed
                c=self.context(0,incoming_ordinary=ordinary,bypass_immunity=bypass)
                plan=w.evaluate('incoming',self.profile,self.state,c)
                self.assertEqual(bool(plan.modifiers.get('wudu_ghost_prevent_dingli_damage')),protected)

    def test_other_wudu_defenses_do_not_grant_ghost_dingli_protection(self):
        self.apply('cast',w.BIANFU,bianfu_operation='open')
        plan=self.apply('incoming',0,incoming_ordinary=True)
        self.assertEqual(plan.modifiers['damage_multiplier'],0)
        self.assertNotIn('wudu_ghost_prevent_dingli_damage',plan.modifiers)
        self.now+=1
        self.apply('cast',w.FEIQUE)
        plan=self.apply('incoming',0,incoming_ordinary=True)
        self.assertEqual(plan.modifiers['immune_control'],1)
        self.assertNotIn('wudu_ghost_prevent_dingli_damage',plan.modifiers)

    def test_parasite_stacks_cap10_and_pojun_requires_more_than3_actual_targets(self):
        self.select(17110301);self.apply('cast',w.PARASITE)
        for _ in range(14):self.apply('hit',w.BASIC)
        self.assertEqual(self.state[NAMESPACE]['5']['statuses']['parasite:'+str(TARGET)]['stacks'],10)
        self.apply('cast',w.SHENYI)
        p=self.apply('hit',w.SHENYI,target_count=3);self.assertNotIn(9,p.power_changes())
        p=self.apply('hit',w.SHENYI,target_count=4);self.assertEqual(p.power_changes()[9],(1000,1000))

    def test_unknown_or_nonelite_kill_never_grants_elite_heal(self):
        p=self.apply('hit',w.KUANGFENG,target_hp_before=(10,100),damage=10,killed=True,target_is_elite=None)
        self.assertFalse(p.power_changes())

    def test_lingshe85percent_never_uses_an_unknown_or_failed_roll(self):
        for roll in(None,.85,.99):
            p=self.apply('hit',w.LINGSHE,longzhu_lingshe=True,proc_roll=roll)
            self.assertFalse(any(a['kind']=='delegate'for a in p.actions))
        p=self.apply('hit',w.LINGSHE,longzhu_lingshe=True,proc_roll=.849)
        self.assertTrue(any(a['kind']=='delegate'for a in p.actions))

    def test_scene_reset_and_dead_tick_clear_only_wudu_namespace_no_reward(self):
        self.apply('cast',w.STEALTH);other=copy.deepcopy(self.state[NAMESPACE]['8'])
        self.apply('reset',0)
        self.assertEqual(self.state[NAMESPACE]['8'],other);self.assertFalse(self.state[NAMESPACE]['5']['statuses'])
        self.apply('hit',w.KUANGFENG);self.powers[0]=(0,1000);self.now=110
        p=self.apply('tick',0,targets={str(TARGET):dict(alive=True,enemy=True,visible=True)})
        self.assertFalse(p.power_changes());self.assertFalse(any(a['kind']=='soul_damage'for a in p.actions))

    def test_all_three_bianfu_forms_never_duplicate_owned_kernel_resources(self):
        for gid in(19005100,19005200,19005300):
            self.select(gid);p=self.apply('cast',w.BIANFU,bianfu_operation='cancel')
            self.assertFalse(p.power_changes())
            self.assertFalse(any(a['kind']in('native_buff','resource')for a in p.actions))

    def test_profile_and_namespace_cas_prevent_stale_install(self):
        c=self.context(w.PARASITE);p=w.evaluate('cast',self.profile,self.state,c)
        changed=copy.deepcopy(self.profile);changed['level']=129
        with self.assertRaises(ValueError):p.validate(changed,self.state,c)
        after=p.install(self.state)
        with self.assertRaises(ValueError):p.install(after)

    def test_real_store_io_failure_leaves_heal_and_namespace_uninstalled_then_retry_once(self):
        from native_purchase_store import PurchaseStore
        c=self.context(w.KUANGFENG,target_hp_before=(10,100),damage=10,killed=True,target_is_elite=True)
        p=w.evaluate('hit',self.profile,self.state,c);self.assertEqual(p.power_changes()[0],(800,1000))
        before=copy.deepcopy(self.state)
        with tempfile.TemporaryDirectory()as folder:
            store=PurchaseStore(Path(folder)/'pure-wudu.json',ACTOR,{},initial_powers={0:self.powers[0],1:self.powers[1]})
            store._commit(store.state);saved=store.path.read_bytes();proposed=copy.deepcopy(store.state)
            proposed.powers[0]=p.power_changes()[0];p.validate(self.profile,self.state,c)
            with patch('native_purchase_store.os.replace',side_effect=OSError('real disk full')):
                with self.assertRaises(OSError):store._commit(proposed)
            self.assertEqual(store.path.read_bytes(),saved);self.assertEqual(self.state,before)
            self.assertEqual(self.powers[0],(500,1000));store._commit(proposed)
            self.state=p.install(self.state);self.powers.update(p.power_changes())
            again=w.evaluate('hit',self.profile,self.state,c)
            self.assertTrue(again.duplicate);self.assertFalse(again.power_changes())


def _feature_test(feature):
    def test(self):
        self.setup_feature(feature)
        plans=[p for p in self.plans if feature in p.handled]
        self.assertTrue(plans,'No executable proposal reached '+feature)
        self.assertTrue(any(p.actions or p.modifiers or p.before_namespace!=p.after_namespace for p in plans))
        action_expectations={
          'basic.final_reset':('cooldown',dict(skill=w.BLACK,reset=True)),
          'basic.area':('attack_shape_from_original_selection',dict(skill=17100101,replace_single_target_selection=True,no_extra_damage=True)),
          'baohun.area':('attack_shape_from_original_selection',dict(skill=17101101,replace_single_target_selection=True,no_extra_charge=True)),
          'black.area':('attack_shape_from_original_selection',dict(skill=w.BLACK,replace_single_target_selection=True)),
          'baohun.rush':('self_rush',dict(distance_cm=300,require_ground=True,unless_existing_authorized_motion=True)),
          'suoming.rush':('rush_target',dict(target=TARGET,maximum_range_cm=1500,stop_distance_cm=150)),
          'basic.launch':('control',dict(control='knockup',seconds=2)),
          'baohun.second':('authorized_followup',dict(skill=17101201,no_new_charge=True)),
          'baohun.evade':('authorized_followup',dict(skill=17101201,reason='actual_incoming_hit')),
          'baohun.soul':('delegate',dict(operation='implant_owned_mark',seconds=10)),
          'phoenix.suppress':('control',dict(control='suppress',seconds=2)),
          'phoenix.soul':('delegate',dict(operation='implant_owned_mark',seconds=10)),
          'bianfu.retreat':('retreat',dict(relative='backward',distance_cm=300)),
          'black.broken':('control',dict(control='knockdown',seconds=2)),
          'lingshe.pull':('pull_target',dict(relative='front',distance_cm=150,same_layer=True)),
          'kuang.near':('control',dict(control='knockdown',seconds=2)),
          'kuang.soul':('delegate',dict(operation='implant_owned_mark',seconds=10)),
          'kuang.elite':('cooldown',dict(skill=w.KUANGFENG,reset=True)),
          'suoming.launch':('control',dict(control='knockup')),
          'suoming.longzhu':('delegate',dict(operation='implant_owned_mark')),
          'parasite.implant':('target_status',dict(status='parasite',stacks=0,max_stacks=10)),
          'parasite.stacks':('target_status',dict(status='parasite_depth',stacks=1)),
          'parasite.detonate':('parasite_damage',dict(multiplier=1,local_base_formula=True)),
          'shenyi.activate':('parasite_damage',dict(target=TARGET)),
          'stealth.base':('stealth',dict(active=True,seconds=5)),
          'stealth.sense':('target_debuff',dict(status='qinggong_lock',disable_qinggong=True,seconds=3)),
          'soul.burst':('soul_damage',dict(flat=4,attack_factor=.216,requires_tracking_owned_mark=True)),
          'soul.shaqi':('conditional_stat_buff',dict(buff_id=171087,external_attack_multiplier=1.1,speed_multiplier=1.2)),
          'knack.50402':('control',dict(control='knockup')),
          'knack.50602':('cooldown',dict(skill=w.LINGSHE,delta_ms=-2000)),
          'knack.50604':('area_damage_from_committed_hit',dict(exclude_targets=[TARGET])),
          'knack.50802':('soul_damage',dict(multiplier=2,reason='activate')),
          'knack.50803':('target_debuff',dict(incoming_damage_multiplier=1.05,seconds=10)),
          'knack.50804':('soul_area_and_spread',dict(radius_cm=500,exclude_owned_soul=True)),
          'knack.50003':('extra_parasite_damage',dict(base_damage_multiplier=1.)),
          'knack.50004':('area_detonation',dict(radius_cm=800,no_paralysis=True))}
        modifier_expectations={
          'phoenix.air':('allow_low_airborne',1),'suoming.air':('allow_low_airborne',1),
          'kuang.air':('allow_low_airborne',1),'bianfu.immunity':('damage_multiplier',0),
          'stealth.ghost':('damage_multiplier',0),'feique.immunity':('immune_control',1),
          'feique.single':('damage_multiplier',1.5),'feique.longzhu':('damage_multiplier',.4),
          'lingshe.longzhu':('cast_range_add_cm',200),'kuang.execute':('force_crit',1),
          'knack.50203':('damage_multiplier',1.2),'knack.50204':('self_movement_multiplier',0),
          'knack.50403':('damage_multiplier',1.3),'knack.50404':('damage_multiplier',1.4),
          'knack.50603':('damage_multiplier',2),
          'knack.50002':('cooldown_delta_ms',-3000),'knack.50004':('immune_control',1)}
        if feature in action_expectations:
            kind,fields=action_expectations[feature]
            self.assertTrue(any(all(a.get(k)==v for k,v in fields.items())for a in self.actions(kind)),(feature,kind,fields,self.actions()))
        if feature in modifier_expectations:
            field,value=modifier_expectations[feature]
            self.assertTrue(any(field in p.modifiers and abs(p.modifiers[field]-value)<1e-9 for p in self.plans),feature)
        if feature=='stealth.ghost':
            self.assertTrue(any(p.modifiers.get('immune_control')==1 for p in self.plans),feature)
        if feature=='knack.50204':
            self.assertFalse(self.actions('control'))
            self.assertTrue(all('reading_time_ms' not in p.modifiers and 'damage_multiplier' not in p.modifiers for p in self.plans))
        if feature=='knack.50604':
            lease,=self.actions('stat_lease')
            self.assertEqual((lease['target'],lease['external_attack_multiplier'],lease['seconds']),(ACTOR,1.1,20))
            self.assertFalse(any(p.modifiers.get('force_crit') for p in self.plans))
        if feature=='knack.50202':
            self.assertEqual(self.state[NAMESPACE]['5']['counters']['launch_ready_at'],100)
            self.assertEqual(self.state[NAMESPACE]['5']['statuses']['launch_ready']['until'],103)
        if feature=='knack.50203':
            self.assertFalse(self.actions('periodic_damage'))
            for player in (True,None):
                plan=self.apply('before_damage',w.BLACK,target_is_player=player)
                self.assertEqual(plan.modifiers['self_movement_multiplier'],0)
                self.assertNotIn('damage_multiplier',plan.modifiers)
        if feature=='feique.whiff':self.assertEqual(self.powers[9],(600,1000))
        if feature=='kuang.elite':self.assertEqual(self.powers[0],(800,1000))
        if feature=='knack.50004':self.assertEqual(self.powers[9],(1000,1000))
        self.assertEqual(self.powers[1],(100,100)) # no duplicate entry/Feique MP fee
    return test


for feature,root,description,owner in w.FEATURES:
    if owner=='new':setattr(WuduTests,'test_feature_'+feature.replace('.','_'),_feature_test(feature))


if __name__=='__main__':unittest.main(verbosity=2)
