"""Pure Taibai state/action contracts; no game/Store/native access."""
import copy
from dataclasses import FrozenInstanceError
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from career_profiles import load_profiles
from native_career_enhancements import enhance_profile
from native_knack_effects import expand_groups
from native_career_mechanic_state import NAMESPACE
import native_taibai_mechanics as t

ACTOR=0x10000034fa033;NPC=0x2000000000049


class TaibaiMechanicTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.base=load_profiles(130)[1]

    def setUp(self):self.make()

    def make(self,*groups,sword=2):
        p=copy.deepcopy(self.base)
        p.update(_knack_deco_groups=list(groups),deco_ids=expand_groups(list(groups)))
        self.profile=enhance_profile(p)
        self.state={'other':'unchanged',NAMESPACE:{'5':dict(statuses={},once=[],counters={})}}
        self.context=dict(scope=(ACTOR,10001,'a'*32,0),powers={0:(500,1000),1:(100,758),4:(0,1000),9:(sword,5)},
            now=100.,flow=1,generation=1,ordinal=1,target=NPC,phase=0,
            target_is_player=False,target_is_boss=False,target_is_elite=False,
            controlled=False,target_count=1,target_player_count=0,hit=True,damage=100,
            target_superarmor=False,target_broken=False,target_knocked_down=False,
            target_powers={0:(1000,1000)},position=(1000,2000,3000,0),
            effect_owners={'drinking':'taibai'},phase_scalar_groups=[],
            counterable=True,attack_distance=100)
        self.serial=0

    def quote(self,event,root,**updates):
        self.serial+=1
        c=copy.deepcopy(self.context);c.update(root=root,event_id='e'+str(self.serial));c.update(updates)
        return t.evaluate(event,self.profile,self.state,c),c

    def commit(self,event,root,**updates):
        plan,c=self.quote(event,root,**updates)
        if plan is not None:
            plan.validate(self.profile,self.state,c)
            self.state=plan.install(self.state)
            self.context['powers'].update(plan.power_changes())
        return plan

    def actions(self,plan,kind):return [a for a in plan.actions if a['kind']==kind]
    def own(self):return self.state[NAMESPACE]['1']
    def empower(self):self.commit('cast',t.WUHEN,flow=99)

    def test_other_career_unrelated_root_and_passive_cast_no_grant(self):
        self.assertIsNone(t.evaluate('cast',dict(self.profile,id=5),self.state,dict(self.context,root=t.WUHEN)))
        self.assertIsNone(t.evaluate('cast',self.profile,self.state,dict(self.context,root=123)))
        with self.assertRaisesRegex(ValueError,'passive'):self.quote('cast',t.PASSIVE)

    def test_quote_immutable_and_no_install_before_io_commit(self):
        before=copy.deepcopy((self.state,self.context,self.profile))
        p,c=self.quote('cast',t.WUHEN)
        self.assertEqual((self.state,self.context,self.profile),before)
        self.assertTrue(p.validate(self.profile,self.state,c))
        with self.assertRaises(FrozenInstanceError):p.event_key='changed'
        # Simulated owning writer fails before installation; proposal alone
        # still did not grant a counter/recast or alter the source pools.
        try:raise OSError('isolated writer failed before install')
        except OSError:pass
        self.assertEqual((self.state,self.context,self.profile),before)
        self.state=p.install(self.state)
        self.assertIn('wuhen',self.own()['statuses'])

    def test_same_event_deduplicates_and_stale_cas_rejects(self):
        p,c=self.quote('cast',t.WUHEN)
        self.state=p.install(self.state)
        again=t.evaluate('cast',self.profile,self.state,c)
        self.assertTrue(again.duplicate);self.assertFalse(again.actions)
        with self.assertRaisesRegex(ValueError,'stale'):p.install(self.state)
        for changed in (dict(c,scope=(ACTOR,10002,'b'*32,0)),dict(c,powers={**c['powers'],9:(0,5)})):
            with self.assertRaises(ValueError):p.validate(self.profile,self.state,changed)

    def test_same_cast_flow_new_label_cannot_grant_more_sword_or_recast(self):
        self.commit('cast',t.FENGLEI,event_id='first')
        sword=self.context['powers'][9]
        p=self.commit('cast',t.FENGLEI,event_id='retransmit-renamed',target=NPC+1)
        self.assertTrue(p.duplicate)
        self.assertFalse(p.actions)
        self.assertEqual(self.context['powers'][9],sword)

    def test_wuhen_three_seconds_counter_grants_one_sword_each_verified_attack(self):
        self.commit('cast',t.WUHEN)
        p=self.commit('incoming',62105,event_id='attack-a')
        self.assertEqual(self.context['powers'][9][0],3)
        self.assertEqual(self.actions(p,'cancel_incoming_damage')[0]['amount'],100)
        self.commit('incoming',62105,event_id='attack-b')
        self.assertEqual(self.context['powers'][9][0],4)
        p=self.commit('incoming',62105,now=103,event_id='expired')
        self.assertFalse(self.actions(p,'cancel_incoming_damage'))
        self.assertEqual(self.context['powers'][9][0],4)

    def test_wuhen_counter_requires_distance_target_counterability_and_actual_hit(self):
        self.commit('cast',t.WUHEN)
        for changes in (dict(attack_distance=501),dict(attack_distance=None),dict(counterable=None),dict(target=0),dict(hit=False)):
            p=self.commit('incoming',62105,**changes)
            self.assertFalse(self.actions(p,'cancel_incoming_damage'))
        self.assertEqual(self.context['powers'][9][0],2)

    def test_wuhen_explicit_control_only_attack_can_be_countered(self):
        self.commit('cast',t.WUHEN)
        p=self.commit('incoming',62105,damage=0,attack_has_control=True)
        self.assertTrue(self.actions(p,'cancel_incoming_control'))
        self.assertEqual(self.context['powers'][9][0],3)

    def test_wuhen_wuqu_one_recast_preserves_initial_cd_and_no_third_bypass(self):
        self.make(16122100)
        first=self.commit('cast',t.WUHEN,flow=1)
        self.assertFalse(self.actions(first,'cast_admission_override'))
        second=self.commit('cast',t.WUHEN,flow=2,now=114)
        admission=self.actions(second,'cast_admission_override')[0]
        self.assertTrue(admission['preserve_initial_cooldown'])
        self.assertFalse(self.actions(second,'cooldown'))
        third,c=self.quote('cast',t.WUHEN,flow=3,now=114.1)
        self.assertFalse(self.actions(third,'cast_admission_override'))
        # The existing real CD guard must reject this ordinary third proposal;
        # it is deliberately not installed by this fixture.
        self.assertNotIn('wuhen_recast',self.own()['statuses'])

    def test_wuhen_recast_cannot_break_control_and_window_expires(self):
        self.make(16122100);self.commit('cast',t.WUHEN)
        p=self.commit('cast',t.WUHEN,flow=2,controlled=True)
        action,=self.actions(p,'allow_controlled_cast')
        self.assertEqual(action,{'feature':'wuhen.wuqu','states':['suppression'],'kind':'allow_controlled_cast','source_root':t.WUHEN})
        from native_player_combat_control import _covers
        self.assertTrue(_covers(action,'suppression'))
        self.assertFalse(_covers(action,'airborne'))
        self.assertFalse(self.actions(p,'cleanse_control_request'))
        self.assertTrue(self.actions(p,'cast_admission_override'))
        p,c=self.quote('cast',t.WUHEN,flow=3,now=115)
        self.assertFalse(self.actions(p,'cast_admission_override'))

    def test_wuhen_wuqu_exact_twenty_second_boundary_and_guard_only_recast(self):
        self.make(16122100)
        self.commit('cast',t.WUHEN)
        before,_=self.quote('cast',t.WUHEN,flow=2,now=119.999)
        self.assertTrue(self.actions(before,'cast_admission_override'))
        expired,_=self.quote('cast',t.WUHEN,flow=2,now=120)
        self.assertFalse(self.actions(expired,'cast_admission_override'))
        for root in (t.TIANFENG,t.FEIYAN,t.FENGLEI,t.POXUE):
            with self.subTest(root=root):
                self.make(16122100,sword=3)
                self.commit('cast',t.WUHEN)
                again=self.commit('cast',t.WUHEN,flow=2,now=119)
                self.assertEqual(self.actions(again,'counter_window')[0]['seconds'],1.5)
                self.assertFalse(self.actions(again,'cleanse_control_request'))
                cast=self.commit('cast',root,flow=3,now=119.1)
                meta=self.own()['statuses'].get('cast:'+str(root)+':3:1',{})
                self.assertFalse(meta.get('empowered'))
                self.assertFalse(self.actions(cast,'end_counter_window'))
                guarded=self.commit('incoming',62105,now=120.499)
                self.assertTrue(self.actions(guarded,'cancel_incoming_damage'))
                expired=self.commit('incoming',62105,now=120.5)
                self.assertFalse(self.actions(expired,'cancel_incoming_damage'))

    def test_wuhen_qisha_boss_tianfeng_total4_not8_and_unknown_not_boss(self):
        self.make(16122200);self.empower();self.commit('cast',t.TIANFENG)
        p=self.commit('before_damage',t.TIANFENG,target_is_boss=True)
        self.assertEqual(p.modifiers['damage_multiplier'],4)
        p=self.commit('before_damage',t.TIANFENG,target_is_boss=None,ordinal=2)
        self.assertEqual(p.modifiers['damage_multiplier'],2)
        self.assertTrue(self.actions(p,'requires_fact'))

    def test_wuhen_four_consuming_skills_save_only_current_cast_empowerment(self):
        for root in(t.TIANFENG,t.FEIYAN,t.FENGLEI,t.POXUE):
            self.make(sword=3);self.empower();p=self.commit('cast',root)
            self.assertNotIn('wuhen',self.own()['statuses'])
            self.assertTrue(self.actions(p,'end_counter_window'))
            status=self.own()['statuses']['cast:'+str(root)+':1:1']
            self.assertTrue(status['empowered'])

    def test_tianfeng_five_phase_cd_on_cast_attempt_and_completion_sword_once(self):
        self.empower();self.commit('cast',t.TIANFENG)
        reductions=[]
        for ordinal in range(1,6):
            self.commit('before_damage',t.TIANFENG,ordinal=ordinal)
            p=self.commit('hit',t.TIANFENG,ordinal=ordinal)
            reductions.extend(a['delta_ms']for a in self.actions(p,'cooldown'))
        self.assertEqual(reductions,[-1000,-1000,-1000,-1000,-2500])
        self.assertEqual(self.context['powers'][9][0],3)
        p=self.commit('hit',t.TIANFENG,ordinal=5,target=NPC+1)
        self.assertFalse(self.actions(p,'cooldown'))
        self.assertEqual(self.context['powers'][9][0],3)
        self.assertEqual(self.actions(p,'control_request')[0]['control'],'airborne')

    def test_tianfeng_actual_finished_whiff_still_gains_sword_not_inferred_early(self):
        self.commit('cast',t.TIANFENG)
        self.commit('hit',t.TIANFENG,ordinal=4,hit=False,sequence_complete=True)
        self.assertEqual(self.context['powers'][9][0],2)
        self.commit('hit',t.TIANFENG,ordinal=5,hit=False,sequence_complete=True)
        self.assertEqual(self.context['powers'][9][0],3)

    def test_authenticated_combo_identity_keeps_empower_across_distinct_inputs(self):
        self.empower()
        for ordinal in range(1,6):
            self.commit('cast',t.TIANFENG,flow=ordinal,ordinal=ordinal,combo_id='owned-combo-1')
            phase=self.commit('before_damage',t.TIANFENG,flow=ordinal,ordinal=ordinal,combo_id='owned-combo-1')
            self.assertEqual(phase.modifiers['damage_multiplier'],2)
            self.commit('hit',t.TIANFENG,flow=ordinal,ordinal=ordinal,combo_id='owned-combo-1')
        self.assertEqual(self.context['powers'][9][0],3)
        # A new actual sequence does not inherit the consumed empowerment.
        self.commit('cast',t.TIANFENG,flow=10,ordinal=1,combo_id='owned-combo-2')
        plain=self.commit('before_damage',t.TIANFENG,flow=10,ordinal=1,combo_id='owned-combo-2')
        self.assertNotIn('damage_multiplier',plain.modifiers)

    def test_yuntai_cd_once_per_actual_segment_not_per_area_target(self):
        changes=[]
        for ordinal in(1,2,3):
            p=self.commit('hit',t.YUNTAI,ordinal=ordinal)
            changes.extend(a['delta_ms']for a in self.actions(p,'cooldown'))
            self.commit('hit',t.YUNTAI,ordinal=ordinal,target=NPC+1)
        self.assertEqual(changes,[-1000,-1000,-2000])
        self.assertEqual(self.context['powers'][9][0],3)

    def test_canglong_base_hit_windows_expire_at_original_three_and_one_seconds(self):
        self.commit('hit',t.CANGLONG)
        self.assertEqual(self.own()['statuses']['canglong_fenglei']['until'],103)
        self.assertEqual(self.own()['statuses']['canglong_yuluo']['until'],101)
        p=self.commit('cast',t.FENGLEI,now=102)
        self.assertEqual(self.actions(p,'range_add_request')[0]['centimeters'],500)
        self.commit('tick',0,now=103)
        self.assertNotIn('canglong_fenglei',self.own()['statuses'])

    def test_canglong_wuqu_uses_original_motion_and_reduces_cd_once(self):
        self.make(16103100)
        p=self.commit('cast',t.CANGLONG)
        self.assertTrue(self.actions(p,'delegate_motion'))
        self.assertFalse(self.actions(p,'motion_distance_add_request'))
        self.assertEqual(self.actions(p,'global_cooldown_request')[0]['lengths_ms'],[400.,300.])
        p=self.commit('hit',t.CANGLONG)
        self.assertEqual(self.actions(p,'cooldown')[0]['delta_ms'],-2000)
        p=self.commit('hit',t.CANGLONG,target=NPC+1)
        self.assertFalse(self.actions(p,'cooldown'))

    def test_canglong_qisha_requires_known_nonplayer_target(self):
        self.make(16103200)
        p=self.commit('hit',t.CANGLONG,target_is_player=False)
        self.assertEqual(self.actions(p,'cooldown')[0]['skill'],t.FENGLEI)
        self.assertTrue(self.actions(p,'cooldown')[0]['reset'])
        for value in(True,None):
            p=self.commit('hit',t.CANGLONG,target_is_player=value)
            self.assertFalse(self.actions(p,'cooldown'))

    def test_canglong_pojun_damage_not_double_projected_and_return_once(self):
        self.make(16103300);self.commit('cast',t.CANGLONG)
        p=self.commit('before_damage',t.CANGLONG,phase_scalar_groups=[])
        self.assertEqual(p.modifiers['damage_multiplier'],3)
        p=self.commit('before_damage',t.CANGLONG,phase_scalar_groups=[16103300])
        self.assertNotIn('damage_multiplier',p.modifiers)
        p=self.commit('hit',t.CANGLONG,last_phase=True)
        self.assertEqual(self.actions(p,'return_to_cast_origin')[0]['position'],[1000,2000,3000,0])
        p=self.commit('tick',0,now=101)
        self.assertFalse(self.actions(p,'return_to_cast_origin'))

    def test_canglong_delayed_return_requires_saved_terrain_validated_origin(self):
        self.make(16103300);self.commit('cast',t.CANGLONG)
        p=self.commit('tick',0,now=100.8)
        self.assertTrue(self.actions(p,'return_to_cast_origin')[0]['terrain_validation_required'])
        self.make(16103300)
        p=self.commit('cast',t.CANGLONG,position=None)
        self.assertTrue(self.actions(p,'requires_fact'))
        p=self.commit('tick',0,now=101)
        self.assertFalse(self.actions(p,'return_to_cast_origin'))

    def test_feiyan_original_sword_hit_counts_and_consumption(self):
        for sword,count in((1,2),(2,3),(3,4),(4,6),(5,11)):
            self.make(sword=sword);p=self.commit('cast',t.FEIYAN)
            self.assertEqual(self.context['powers'][9][0],0)
            self.assertEqual(self.actions(p,'sequence_request')[0]['hits'],count)
            self.assertEqual(self.actions(p,'cooldown')[0]['delta_ms'],-1000*sword)
        self.make(sword=0)
        with self.assertRaisesRegex(ValueError,'at least one'):self.quote('cast',t.FEIYAN)

    def test_feiyan_same_target25percent_and_pojun_double_hit10percent(self):
        self.make(sword=2);self.commit('cast',t.FEIYAN)
        first=self.commit('before_damage',t.FEIYAN,ordinal=1)
        self.assertNotIn('damage_multiplier',first.modifiers)
        second=self.commit('before_damage',t.FEIYAN,ordinal=2)
        self.assertEqual(second.modifiers['damage_multiplier'],.25)
        other=self.commit('before_damage',t.FEIYAN,ordinal=3,target=NPC+1)
        self.assertNotIn('damage_multiplier',other.modifiers)
        with self.assertRaisesRegex(ValueError,'hit budget'):self.quote('before_damage',t.FEIYAN,ordinal=4)
        self.make(16122300,sword=5);self.empower();p=self.commit('cast',t.FEIYAN)
        self.assertEqual(self.actions(p,'sequence_request')[0]['hits'],22)
        self.assertTrue(self.actions(p,'control_immunity_request'))
        self.commit('before_damage',t.FEIYAN,ordinal=1)
        second=self.commit('before_damage',t.FEIYAN,ordinal=2)
        self.assertEqual(second.modifiers['damage_multiplier'],.1)

    def test_fenglei_cast_gain_and_empowered_suppression_range(self):
        self.empower();p=self.commit('cast',t.FENGLEI)
        self.assertEqual(self.context['powers'][9][0],3)
        self.assertEqual(self.actions(p,'range_add_request')[0]['centimeters'],500)
        p=self.commit('hit',t.FENGLEI)
        self.assertEqual(self.actions(p,'control_request')[0]['seconds'],2)

    def test_fenglei_drinking_threshold2_and_forcecrit_owned_delegation(self):
        self.commit('cast',t.FENGLEI)
        p=self.commit('before_damage',t.FENGLEI,target_powers={0:(200,1000)})
        self.assertEqual(p.modifiers['damage_multiplier'],2)
        self.assertEqual(p.modifiers['crit_rate_add'],.03)
        self.assertEqual(p.modifiers['force_crit'],1)
        self.assertEqual(p.modifiers['unblockable'],1)
        p=self.commit('before_damage',t.FENGLEI,target_powers={0:(200,1000)},effect_owners={'drinking':'existing'})
        self.assertNotIn('damage_multiplier',p.modifiers)
        p=self.commit('before_damage',t.FENGLEI,target_powers={0:(200,1000)},effect_owners={})
        self.assertTrue(self.actions(p,'requires_fact'))

    def test_fenglei_drinking_elite_kill_local_heal_and_xp_once(self):
        self.commit('cast',t.FENGLEI)
        self.commit('before_damage',t.FENGLEI,target_powers={0:(100,1000)})
        p=self.commit('hit',t.FENGLEI,killed=True,target_is_elite=True)
        self.assertEqual(self.context['powers'][0][0],600)
        self.assertEqual(self.context['powers'][4][0],50)
        self.assertTrue(any(a.get('skill')==t.FENGLEI and a.get('reset')for a in self.actions(p,'cooldown')))

    def test_fenglei_wuqu_broken_target_and_original_range_delegated(self):
        self.make(16107100);p=self.commit('cast',t.FENGLEI)
        self.assertTrue(self.actions(p,'delegate_range'))
        p=self.commit('hit',t.FENGLEI,target_broken=True)
        self.assertEqual([a['control'] for a in self.actions(p,'control_request')],['suppression'])
        p=self.commit('hit',t.FENGLEI,target_broken=False)
        self.assertFalse(self.actions(p,'control_request'))
        p=self.commit('hit',t.FENGLEI,target_broken=None)
        self.assertFalse(self.actions(p,'control_request'))
        self.empower()
        self.commit('cast',t.FENGLEI,flow=77)
        p=self.commit('hit',t.FENGLEI,flow=77,target_broken=True)
        self.assertEqual([a['control'] for a in self.actions(p,'control_request')],['suppression'])

    def test_fenglei_qisha_seven_second_single_extra_and_no_refresh_by_extra_hit(self):
        self.make(16107200);self.commit('cast',t.FENGLEI,flow=1)
        self.commit('hit',t.FENGLEI,flow=1,target_superarmor=True)
        self.assertEqual(self.own()['statuses']['fenglei_recast']['until'],107)
        p=self.commit('cast',t.FENGLEI,flow=2,now=106)
        self.assertTrue(self.actions(p,'cast_admission_override'))
        self.commit('hit',t.FENGLEI,flow=2,now=106,target_superarmor=True)
        self.assertNotIn('fenglei_recast',self.own()['statuses'])

    def test_fenglei_qisha_npc_stack30_consumed_large_local_hit_and_expiry(self):
        self.make(16107200);self.commit('cast',t.FENGLEI)
        self.commit('hit',t.FENGLEI)
        for i in range(29):self.commit('hit',t.HUIFENG,flow=i+10)
        self.assertEqual(self.own()['statuses']['jianshi']['layers'],30)
        self.commit('cast',t.FENGLEI,flow=100)
        self.assertNotIn('jianshi',self.own()['statuses'])
        p=self.commit('before_damage',t.FENGLEI,flow=100)
        self.assertEqual(p.modifiers['damage_multiplier'],3)
        self.commit('hit',t.FENGLEI,flow=100)
        self.commit('tick',0,now=130)
        self.assertNotIn('jianshi',self.own()['statuses'])

    def test_fenglei_qisha_knack_change_clears_momentum_and_recast(self):
        self.make(16107200)
        self.commit('cast',t.FENGLEI)
        self.commit('hit',t.FENGLEI,target_superarmor=True)
        self.assertIn('jianshi',self.own()['statuses'])
        self.assertIn('fenglei_recast',self.own()['statuses'])
        self.profile.update(_knack_deco_groups=[16107100],deco_ids=expand_groups([16107100]))
        self.commit('cast',t.YUNTAI,flow=2)
        self.assertNotIn('jianshi',self.own()['statuses'])
        self.assertNotIn('fenglei_recast',self.own()['statuses'])
        self.profile.update(_knack_deco_groups=[16107200],deco_ids=expand_groups([16107200]))
        self.commit('hit',t.YUNTAI,flow=2)
        self.assertNotIn('jianshi',self.own()['statuses'])

    def test_fenglei_pojun_on_execute_hit_not_restricted_to_kill(self):
        self.make(16107300,sword=1);self.commit('cast',t.FENGLEI)
        self.commit('before_damage',t.FENGLEI,target_powers={0:(100,1000)})
        p=self.commit('hit',t.FENGLEI,killed=False)
        self.assertEqual(self.context['powers'][9][0],5)
        resets={a['skill']for a in self.actions(p,'cooldown')if a.get('reset')}
        self.assertEqual(resets,{t.WUHEN,t.YANHUI})
        self.assertTrue(self.actions(p,'area_damage_request')[0]['quote_each_owned_target'])

    def test_huifeng_cast_sword_wuqu_existing_real_cd(self):
        self.make(16108100);p=self.commit('cast',t.HUIFENG)
        self.assertEqual(self.context['powers'][9][0],3)
        self.assertTrue(self.actions(p,'delegate_effect'))
        self.assertEqual(next(r['cdLength']for r in self.profile['resources']['rows']if r['id']==t.HUIFENG),5000)

    def test_huifeng_qisha_double_npc_and_reduce_once_only_without_player_hit(self):
        self.make(16108200)
        p=self.commit('before_damage',t.HUIFENG)
        self.assertEqual(p.modifiers['damage_multiplier'],2)
        p=self.commit('before_damage',t.HUIFENG,target_is_player=True)
        self.assertNotIn('damage_multiplier',p.modifiers)
        p=self.commit('hit',t.HUIFENG,target_knocked_down=True,target_count=2,target_player_count=0,huifeng_npc_group=True)
        self.assertFalse(self.actions(p,'control_request'))
        self.assertEqual([(a['skill'],a['delta_ms']) for a in self.actions(p,'cooldown')],[(t.FEIYAN,-1000)])
        self.assertFalse(self.actions(self.commit('hit',t.HUIFENG,target_count=2,target_player_count=0,huifeng_npc_group=True),'cooldown'))
        for flow,player,count in ((2,True,1),(3,False,1),(4,False,None)):
            p=self.commit('hit',t.HUIFENG,flow=flow,target_is_player=player,target_player_count=count)
            self.assertFalse(self.actions(p,'cooldown'))

    def test_huifeng_pojun_actual_target_count_capped5_unknown_not_one(self):
        self.make(16108300)
        p=self.commit('hit',t.HUIFENG,target_is_player=True,target_player_count=6,target_count=12)
        self.assertEqual(self.actions(p,'cooldown')[0]['delta_ms'],-5000)
        p=self.commit('hit',t.HUIFENG,flow=2,target_is_player=True,target_player_count=None)
        self.assertFalse(self.actions(p,'cooldown'))
        self.assertTrue(self.actions(p,'requires_fact'))
        p=self.commit('hit',t.HUIFENG,flow=3,target_is_player=True,target_player_count=1,target_count=8)
        self.assertFalse(self.actions(p,'cooldown'))

    def test_yuluo_base_second_single_and_canglong_multiplier(self):
        self.commit('cast',t.YULUO)
        self.assertEqual(self.context['powers'][9][0],2)
        self.commit('hit',t.CANGLONG)
        p=self.commit('before_damage',t.YULUO,ordinal=2,target_count=1)
        self.assertEqual(p.modifiers['damage_multiplier'],2.25)
        p=self.commit('before_damage',t.YULUO,ordinal=2,target_count=None,now=101)
        self.assertNotIn('damage_multiplier',p.modifiers)

    def test_yuluo_wuqu_actual_second_single_sword(self):
        self.make(16113100)
        p=self.commit('cast',t.YULUO)
        self.assertTrue(self.actions(p,'delegate_effect'))
        self.assertEqual(self.actions(p,'global_cooldown_request')[0]['lengths_ms'],[600.,500.])
        self.commit('hit',t.YULUO,ordinal=2,target_count=1,target_player_count=0)
        self.assertEqual(self.context['powers'][9][0],2)
        self.commit('hit',t.YULUO,ordinal=2,target_count=3,target_player_count=1,yuluo_player_hit_group=True)
        self.assertEqual(self.context['powers'][9][0],3)
        self.commit('hit',t.YULUO,ordinal=2,target_count=3,target_player_count=1,yuluo_player_hit_group=True)
        self.assertEqual(self.context['powers'][9][0],3)

    def test_yuluo_qisha35_not_double_applied_on_projected_phase(self):
        self.make(16113200)
        p=self.commit('before_damage',t.YULUO,ordinal=2,target_count=2,phase_scalar_groups=[])
        self.assertEqual(p.modifiers['damage_multiplier'],1.35)
        p=self.commit('before_damage',t.YULUO,ordinal=2,target_count=2,phase_scalar_groups=[16113200])
        self.assertNotIn('damage_multiplier',p.modifiers)

    def test_yuluo_pojun_any_target50_and_actual_players_scale_local_armor(self):
        self.make(16113300)
        first=self.commit('hit',t.YULUO,ordinal=1,target_player_count=2)
        self.assertEqual(self.actions(first,'superarmor_request')[0]['seconds'],2)
        second=self.commit('before_damage',t.YULUO,ordinal=2,target_count=3,target_player_count=3)
        self.assertAlmostEqual(second.modifiers['damage_multiplier'],1.8)

    def test_poxue_base_control_and_player_defense(self):
        p=self.commit('hit',t.POXUE,target_is_player=True)
        self.assertEqual(self.actions(p,'target_status_request')[0]['movement_speed_percent'],-30)
        self.assertEqual(self.actions(p,'target_stat_modifier')[0]['external_defense_multiplier'],.9)
        self.assertEqual(self.actions(p,'target_stat_modifier')[0]['seconds'],15)

    def test_poxue_empowered_sword_fill_and_four_second_seal(self):
        self.empower();self.commit('cast',t.POXUE)
        self.assertEqual(self.context['powers'][9][0],5)
        p=self.commit('hit',t.POXUE)
        self.assertEqual(self.actions(p,'control_request')[0]['control'],'seal_move_and_skills')
        self.assertEqual(self.actions(p,'control_request')[0]['seconds'],4)

    def test_yanxia_other_all_cd_neixi240_never_substitutes_mp_or_dingli(self):
        p=self.commit('cast',t.YANXIA)
        skills={a['skill']for a in self.actions(p,'cooldown')}
        self.assertEqual(skills,t.ROOTS-{t.YANXIA,t.PASSIVE}-t.fusion.ROOTS)
        restore=self.actions(p,'resource_restore')[0]
        self.assertEqual((restore['resource'],restore['amount']),('neixi',240))
        self.assertTrue(restore['native_mapping_required'])
        self.assertFalse(p.power_changes())

    def test_yanhui_base_loss_and_wuqu_preserves_up_to_two(self):
        self.make(sword=3);self.commit('cast',t.YANHUI)
        self.assertEqual(self.context['powers'][9][0],0)
        self.make(16112100,sword=3);p=self.commit('cast',t.YANHUI)
        self.assertEqual(self.context['powers'][9][0],2)
        self.assertTrue(self.actions(p,'clear_control')[0]['remove_dingli_break'])
        self.make(16112100,sword=0);self.commit('cast',t.YANHUI)
        self.assertEqual(self.context['powers'][9][0],0)

    def test_yanhui_qisha_reduces_threat_without_speed(self):
        self.make(16112200);p=self.commit('cast',t.YANHUI)
        self.assertFalse(self.actions(p,'stat_lease'))
        self.assertEqual(self.actions(p,'threat_modify_request')[0]['percent'],-50)

    def test_yanhui_pojun_only_known_uncontrolled_reduces20(self):
        self.make(16112300)
        p=self.commit('cast',t.YANHUI,controlled=False)
        self.assertEqual(self.actions(p,'cooldown')[0]['delta_ms'],-20000)
        for flag in(True,None):
            p=self.commit('cast',t.YANHUI,controlled=flag)
            self.assertFalse(self.actions(p,'cooldown'))

    def test_passive_exact_external_component_and_crit_by_current_sword(self):
        for sword in(0,1,5):
            self.make(sword=sword);p=self.commit('before_damage',t.HUIFENG)
            self.assertEqual(self.actions(p,'combat_stat_modifier')[0]['external_attack_multiplier'],1+.02*sword)
            self.assertEqual(p.modifiers['crit_rate_add'],.01*sword)
        self.profile['skills'].remove(t.PASSIVE)
        p=self.commit('before_damage',t.HUIFENG)
        self.assertFalse(self.actions(p,'combat_stat_modifier'))

    def test_current_longzhu_description_needs_no_fabricated_legacy_progress(self):
        plain=self.commit('hit',t.CANGLONG)
        self.assertEqual(self.actions(plain,'stat_lease')[0]['speed_multiplier'],1.5)
        self.assertEqual(self.actions(plain,'stat_lease')[0]['seconds'],5)
        p=self.commit('cast',t.HUIFENG)
        self.assertEqual(self.actions(p,'stat_lease')[0]['external_defense_add'],410)
        p=self.commit('hit',t.YULUO)
        self.assertEqual(self.actions(p,'target_stat_modifier')[0]['hit_rate_add'],-.15)

    def test_xp_cost_motion_and_area_keep_existing_owner_no_free_resource(self):
        p=self.commit('cast',t.XP)
        self.assertTrue(self.actions(p,'delegate_effect'))
        self.assertFalse(p.power_changes())

    def test_page_change_scope_death_reset_clear_only_own_transients(self):
        self.make(16122100);self.commit('cast',t.WUHEN)
        old=copy.deepcopy(self.state[NAMESPACE]['5'])
        self.profile['_knack_deco_groups']=[];self.profile['deco_ids']=[]
        self.commit('tick',0)
        self.assertFalse(self.own()['statuses'])
        self.assertEqual(self.state[NAMESPACE]['5'],old)
        self.commit('cast',t.WUHEN)
        self.commit('tick',0,scope=(ACTOR,10002,'b'*32,0))
        self.assertFalse(self.own()['statuses'])
        self.commit('cast',t.WUHEN)
        self.commit('reset',0)
        self.assertFalse(self.own()['statuses'])
        with self.assertRaisesRegex(ValueError,'Dead'):
            self.quote('cast',t.WUHEN,powers={**self.context['powers'],0:(0,1000)})

    def test_page_change_cannot_execute_old_pending_canglong_return(self):
        self.make(16103300);self.commit('cast',t.CANGLONG)
        self.profile['_knack_deco_groups']=[];self.profile['deco_ids']=[]
        p=self.commit('tick',0,now=101)
        self.assertFalse(self.actions(p,'return_to_cast_origin'))

    def test_missing_target_and_uncommitted_choice_rejected(self):
        for root in(t.TIANFENG,t.FEIYAN,t.FENGLEI,t.POXUE):
            with self.assertRaisesRegex(ValueError,'selected target'):self.quote('cast',root,target=0)
        self.make(16122100);self.profile['deco_ids']=[]
        with self.assertRaisesRegex(ValueError,'Uncommitted'):self.quote('cast',t.WUHEN)


if __name__=='__main__':unittest.main()
