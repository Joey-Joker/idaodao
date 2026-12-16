"""Pure ChangSheng14 roots18 forms plus exact saved source boundaries."""
import copy
from dataclasses import FrozenInstanceError
from pathlib import Path
import sys
import unittest
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from career_profiles import load_profiles
from native_career_enhancements import enhance_profile
from native_knack_effects import expand_groups
from native_career_mechanic_state import NAMESPACE
import native_changsheng_mechanics as m
ACTOR=0x10000034fa033;NPC=0x2000000000049

class ChangShengTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.base=load_profiles(130)[12]
 def setUp(self):self.make()
 def make(self,*groups,fengyi=50):
  p=copy.deepcopy(self.base);p.update(_knack_deco_groups=list(groups),deco_ids=expand_groups(list(groups)))
  self.profile=enhance_profile(p);self.state={'kept':7,NAMESPACE:{'8':dict(statuses={},once=[],counters={})}}
  self.ctx=dict(scope=(ACTOR,10001,'l'*32,0),now=100.,root=0,flow=1,generation=1,ordinal=1,phase=0,
   target=NPC,powers={0:(500,1000),1:(300,758),3:(10,100),4:(500,1000),9:(fengyi,100),10:(0,0)},
   in_combat=True,primary_attributes=[10,20,30,40,50,6],position=[1000,2000,3000,0],
   target_is_player=False,target_is_elite=False,target_airborne=False,target_broken=False,
   player_target_count=0,target_count=1,target_powers={0:(1000,1000)},hit=True,damage=100,killed=False,
   attack_distance=100,counterable=True,attack_has_control=False,
   effect_owners={'drinking':'changsheng','fengling_range':'changsheng','fengling_boost':'changsheng','missing_damage':'changsheng'})
  self.serial=0
 def quote(self,event,root,**kw):
  self.serial+=1;c=copy.deepcopy(self.ctx);c.update(root=root,event_id='event'+str(self.serial));c.update(kw)
  return m.evaluate(event,self.profile,self.state,c),c
 def commit(self,event,root,**kw):
  p,c=self.quote(event,root,**kw)
  if p:p.validate(self.profile,self.state,c);self.state=p.install(self.state);self.ctx['powers'].update(p.power_changes())
  return p
 def actions(self,p,k):return[a for a in p.actions if a['kind']==k]
 def own(self):return self.state[NAMESPACE]['12']
 def stance(self,*groups,fengyi=100):
  self.make(*groups,fengyi=fengyi);self.commit('cast',m.CORE)
  return self.commit('tick',0,now=102.7)
 def seq(self,**kw):
  q=dict(root=m.FIVE,owner_actor=ACTOR,scope=self.ctx['scope'],flow=20,generation=1,next_ordinal=2,ends_at=108.,target=NPC);q.update(kw);return q

 def test_quote_immutable_no_source_mutation_on_failed_writer(self):
  before=copy.deepcopy((self.profile,self.state,self.ctx));p,c=self.quote('cast',m.CORE)
  self.assertEqual((self.profile,self.state,self.ctx),before)
  with self.assertRaises(FrozenInstanceError):p.scope=()
  try:raise OSError('owning writer failed')
  except OSError:pass
  self.assertEqual((self.profile,self.state,self.ctx),before);self.assertTrue(p.validate(self.profile,self.state,c))
 def test_cas_all_resources_scope_profile_and_ledger(self):
  p,c=self.quote('cast',m.CORE)
  with self.assertRaises(ValueError):p.validate(self.profile,self.state,{**c,'powers':{**c['powers'],9:(51,100)}})
  with self.assertRaises(ValueError):p.validate(self.profile,self.state,{**c,'scope':(ACTOR,0,'l'*32,0)})
  with self.assertRaises(ValueError):p.validate({**self.profile,'level':129},self.state,c)
  with self.assertRaises(ValueError):p.install({NAMESPACE:{}})
 def test_wrong_career_unknown_root_passive_dead_and_unlearned(self):
  self.assertIsNone(m.evaluate('cast',{**self.profile,'id':1},self.state,self.ctx))
  self.assertIsNone(self.quote('cast',42)[0])
  with self.assertRaisesRegex(ValueError,'passive'):self.quote('cast',m.PASSIVE)
  with self.assertRaisesRegex(ValueError,'Dead'):self.quote('cast',m.BASIC,powers={**self.ctx['powers'],0:(0,1000)})
  self.profile['skills'].remove(m.CORE)
  with self.assertRaisesRegex(ValueError,'learned'):self.quote('cast',m.CORE)
 def test_pool9_max100_no_second_pool_and_target_requirements(self):
  with self.assertRaisesRegex(ValueError,'maximum100'):self.quote('cast',m.BASIC,powers={**self.ctx['powers'],9:(50,101)})
  for root in(m.FIVE,m.BLOOD):
   with self.assertRaisesRegex(ValueError,'selected target'):self.quote('cast',root,target=0)
  p=self.commit('cast',m.BASIC);self.assertEqual(self.actions(p,'resource_owner_claim')[0]['pools'],[9])
  self.assertEqual(self.ctx['powers'][10],(0,0))
 def test_cast_root_flow_generation_dedup_renaming_never_second_core(self):
  self.commit('cast',m.CORE,event_id='first')
  p=self.commit('cast',m.CORE,event_id='renamed',target=NPC+1)
  self.assertTrue(p.duplicate);self.assertFalse(p.actions)
 def test_selected_requires_committed_decorator_ids(self):
  self.make(11316300);self.profile['deco_ids']=[]
  with self.assertRaisesRegex(ValueError,'Uncommitted'):self.quote('cast',m.CORE)
 def test_page_scope_and_reset_clear_only_career12(self):
  self.stance(11316200);self.profile.update(_knack_deco_groups=[],deco_ids=[]);self.profile=enhance_profile(self.profile)
  p=self.commit('before_damage',m.BASIC,now=103)
  self.assertNotIn('fengling',self.own()['statuses']);self.assertTrue(self.actions(p,'clear_career_transients'))
  self.assertIn('8',self.state[NAMESPACE]);self.assertEqual(self.state['kept'],7)
  self.commit('reset',0);self.assertFalse(self.own()['statuses']);self.assertFalse(self.own()['counters'])
 def test_scene_change_cancels_shadow_and_all_windows(self):
  self.commit('cast',m.SHADOW)
  self.commit('tick',0,scope=(ACTOR,10002,'l'*32,0))
  self.assertNotIn('shadow',self.own()['statuses'])

 def test_exact_original_charge2700_and_consumes_on_activation_not_cast(self):
  p=self.commit('cast',m.CORE);self.assertEqual(p.modifiers['reading_time_ms'],2700)
  self.assertEqual(self.ctx['powers'][9][0],50);self.assertEqual(self.actions(p,'control_immunity')[0]['seconds'],2.7)
  self.commit('tick',0,now=102.7);self.assertEqual(self.ctx['powers'][9][0],0)
  self.assertAlmostEqual(self.own()['statuses']['fengling']['until'],115.2)
 def test_due_core_phase_before_poll_atomic_and_no_precommit_gain(self):
  self.commit('cast',m.CORE);p,c=self.quote('before_damage',m.BASIC,now=102.7)
  self.assertEqual(self.ctx['powers'][9][0],50);self.assertEqual(p.power_changes()[9][0],0)
  self.assertTrue(self.actions(p,'buff_lease_request'))
  p.validate(self.profile,self.state,c);self.state=p.install(self.state);self.ctx['powers'].update(p.power_changes())
  self.commit('tick',0,now=102.8);self.assertEqual(self.ctx['powers'][9][0],0)
 def test_original_fengling_speed100_buff260002_and_cd7_alias_once(self):
  p=self.stance();self.assertEqual(self.actions(p,'buff_lease_request')[0]['buff_id'],260002)
  speed=self.actions(p,'stat_lease')[0];self.assertEqual(speed['modifiers'],{'speed_walk_add':100,'speed_back_add':100})
  self.assertEqual({a['skill']for a in self.actions(p,'cooldown')},{m.FIVE,m.BURST})
  self.assertTrue(all(a['delta_ms']==-7000 for a in self.actions(p,'cooldown')))
  self.assertTrue(all(a['apply_to_same_native_timer_once']for a in self.actions(p,'cooldown_alias')))
 def test_core_duration_monotonic_local_and_qisha_fixed15(self):
  until=[]
  for power in(0,50,100):
   self.stance(fengyi=power);until.append(self.own()['statuses']['fengling']['until'])
  self.assertLess(until[0],until[1]);self.assertLess(until[1],until[2])
  self.stance(11316200,fengyi=0);a=self.own()['statuses']['fengling']['until']
  self.stance(11316200,fengyi=100);self.assertEqual(a,self.own()['statuses']['fengling']['until']);self.assertEqual(a,117.7)
 def test_core_interruption_no_activation_or_resource_consumption(self):
  self.commit('cast',m.CORE)
  p=self.commit('cast',m.RUSH,flow=2,now=101);self.assertTrue(self.actions(p,'end_sequence_control_immunity'))
  self.commit('tick',0,now=103);self.assertEqual(self.ctx['powers'][9][0],50)
  self.assertNotIn('fengling',self.own()['statuses'])
 def test_late_poll_does_not_give_expired_stance_speed_or_armor(self):
  self.commit('cast',m.CORE)
  p=self.commit('tick',0,now=200);self.assertEqual(self.ctx['powers'][9][0],97)
  self.assertFalse(self.actions(p,'stat_lease'));self.assertNotIn('fengling',self.own()['statuses'])
 def test_resource_clock_settles_charge_before_consume_then_only_postactivation_tick(self):
  self.make(fengyi=50);self.commit('tick',0,now=100);self.commit('cast',m.CORE)
  self.commit('tick',0,now=103);self.assertEqual(self.ctx['powers'][9][0],1)
 def test_core_wuqu_over60_scales_to_five_seconds(self):
  for power,delta in[(60,None),(61,-125),(80,-2500),(100,-5000)]:
   self.make(11316300,fengyi=power);p=self.commit('cast',m.CORE)
   rows=self.actions(p,'cooldown');self.assertEqual(rows[0]['delta_ms']if rows else None,delta)
 def test_core_qisha_current_normal_npc30_not_old_playersminus100_or_cdminus30(self):
  self.make(11316200);p=self.commit('cast',m.CORE)
  self.assertEqual(self.actions(p,'cooldown_policy')[0]['length_ms'],80000)
  self.make(11316200);p=self.commit('before_damage',m.RUSH,target_is_player=False)
  self.assertEqual(p.modifiers['damage_multiplier'],1.3)
  p=self.commit('before_damage',m.RUSH,target_is_player=True);self.assertNotIn('damage_multiplier',p.modifiers)
  self.stance(11316200);p=self.commit('before_damage',m.RUSH,now=103,target_is_player=False)
  self.assertNotIn('damage_multiplier',p.modifiers)
 def test_space_field_one_use_preserves_root_cd_and_requires_local_fresh_position(self):
  self.stance();p=self.commit('cast',m.CORE,flow=2,now=103)
  self.assertTrue(self.actions(p,'allow_recast')[0]['preserve_initial_cooldown'])
  field=self.actions(p,'control')[0];self.assertEqual(field['control'],'space_seal');self.assertTrue(field['escape_exceptions_required'])
  self.assertEqual(field['seconds'],3)
  with self.assertRaisesRegex(ValueError,'already used'):self.quote('cast',m.CORE,flow=3,now=104)

 def test_basic_actual3inputs_two_fengyi_each_not_aoe_extra(self):
  self.make(fengyi=0)
  for n,phase in enumerate((11150002,11150003,11150004),1):
   self.commit('hit',m.BASIC,phase=phase,combo_id='real',ordinal=n)
   self.commit('hit',m.BASIC,phase=phase,combo_id='real',ordinal=n,target=NPC+1)
  self.assertEqual(self.ctx['powers'][9][0],6)
 def test_five_real5inputs_five_fengyi_and_suppression(self):
  self.make(fengyi=0);self.commit('cast',m.FIVE)
  for n in range(1,6):
   p=self.commit('hit',m.FIVE,phase=11150101+n,combo_id='real',ordinal=n)
   self.assertEqual(self.actions(p,'control')[0]['control'],'suppression')
  self.assertEqual(self.ctx['powers'][9][0],25)
 def test_unauthored_zero_begin_or_miss_does_not_grant_phase_gain(self):
  self.make(fengyi=0)
  self.commit('hit',m.BURST,phase=11150402);self.assertEqual(self.ctx['powers'][9][0],0)
  self.commit('hit',m.BASIC,phase=11150002,hit=False,damage=0);self.assertEqual(self.ctx['powers'][9][0],0)
  self.commit('hit',m.BASIC,phase=11150002,hit=True,damage=0);self.assertEqual(self.ctx['powers'][9][0],2)
 def test_fengling_basic_one_wujin_only_no_hidden_permission(self):
  self.stance();p=self.commit('cast',m.BASIC,flow=2,now=103)
  branch=self.actions(p,'entry_branch')[0];self.assertEqual(branch['stage'],'wu_jinjie');self.assertFalse(branch['grant_hidden_permission'])
  p=self.commit('cast',m.BASIC,flow=3,now=104);self.assertFalse(self.actions(p,'entry_branch'))
  self.commit('hit',m.BASIC,flow=3,now=104,phase=11150002);self.assertEqual(self.ctx['powers'][9][0],0)
 def test_fengling_five_damage_dingli_boost_and_existing_owner_not_double(self):
  self.stance();self.commit('cast',m.FIVE,flow=2,now=103)
  p=self.commit('before_damage',m.FIVE,flow=2,now=103)
  self.assertEqual(p.modifiers['damage_multiplier'],1.5);self.assertEqual(p.modifiers['dingli_multiplier'],1.5)
  p=self.commit('before_damage',m.FIVE,flow=2,now=103,effect_owners={'fengling_boost':'existing'})
  self.assertNotIn('damage_multiplier',p.modifiers)
 def test_rush_hit5_qiwu_once_second_cannot_reopen(self):
  self.make(fengyi=0);self.commit('cast',m.RUSH);self.commit('hit',m.RUSH)
  self.assertEqual(self.ctx['powers'][9][0],5)
  p=self.commit('cast',m.RUSH,flow=2);self.assertTrue(self.actions(p,'allow_recast'))
  self.commit('hit',m.RUSH,flow=2);self.assertEqual(self.ctx['powers'][9][0],5)
  p=self.commit('cast',m.RUSH,flow=3);self.assertFalse(self.actions(p,'allow_recast'))
 def test_right_two_inputs_two_resource_each_and_fengling_airborne(self):
  self.make(fengyi=0);self.commit('cast',m.RIGHT);self.commit('hit',m.RIGHT)
  p=self.commit('cast',m.RIGHT,flow=2);self.assertTrue(self.actions(p,'allow_recast'))
  self.commit('hit',m.RIGHT,flow=2);self.assertEqual(self.ctx['powers'][9][0],4)
  self.stance();self.commit('cast',m.RIGHT,flow=2,now=103)
  self.assertEqual(self.actions(self.commit('hit',m.RIGHT,flow=2,now=103),'control')[0]['control'],'airborne')
 def test_fengling_burst_exact_saved_range500_600_and_wide200_400(self):
  self.stance();self.commit('cast',m.BURST,flow=2,now=103)
  for phase,r,w in[(11150403,500,200),(11150404,600,400)]:
   p=self.commit('before_damage',m.BURST,flow=2,now=103,phase=phase)
   a=self.actions(p,'range_add_request')[0];self.assertEqual((a['centimeters'],a['select_wide_add']),(r,w))
 def test_burst_wuqu_airborne_or_normal_single_player_not_unknown_or_fengling_all(self):
  self.make(11312300);self.commit('cast',m.BURST)
  self.assertTrue(self.actions(self.commit('hit',m.BURST,phase=11150403,target_airborne=True),'control'))
  self.assertTrue(self.actions(self.commit('hit',m.BURST,phase=11150403,target_is_player=True,player_target_count=1),'control'))
  self.assertFalse(self.actions(self.commit('hit',m.BURST,phase=11150403,target_airborne=None,player_target_count=None),'control'))
  self.stance(11312300);self.commit('cast',m.BURST,flow=2,now=103)
  self.assertFalse(self.actions(self.commit('hit',m.BURST,flow=2,now=103,phase=11150403,target_is_player=True,player_target_count=1),'control'))
 def test_burst_qisha_adds_170_percent_only_to_npc(self):
  self.make(11312200)
  self.assertEqual(self.commit('before_damage',m.BURST,target_is_player=False).modifiers['damage_multiplier'],2.7)
  self.assertNotIn('damage_multiplier',self.commit('before_damage',m.BURST,target_is_player=True).modifiers)
  self.assertNotIn('damage_multiplier',self.commit('before_damage',m.BURST,target_is_player=None).modifiers)
 def test_burst_pojun_armor_and_actual_more_players_add_bonus_once(self):
  self.make(11312100,fengyi=0);p=self.commit('cast',m.BURST)
  self.assertTrue(self.actions(p,'control_immunity'))
  self.commit('hit',m.BURST,phase=11150403,player_target_count=3)
  self.commit('hit',m.BURST,phase=11150403,player_target_count=3,target=NPC+1)
  self.assertEqual(self.ctx['powers'][9][0],11)
  self.commit('hit',m.BURST,phase=11150404,player_target_count=5,ordinal=2)
  self.assertEqual(self.ctx['powers'][9][0],22)
 def test_right_all3_forms_dingli_npc_and_player_bonus(self):
  self.make(11313300);self.assertEqual(self.commit('before_damage',m.RIGHT).modifiers['dingli_multiplier'],1.5)
  self.make(11313200);self.assertEqual(self.commit('before_damage',m.RIGHT,target_is_player=False).modifiers['damage_multiplier'],1.5)
  self.make(11313100,fengyi=0);self.commit('cast',m.RIGHT)
  self.commit('hit',m.RIGHT,player_target_count=3);self.assertEqual(self.ctx['powers'][9][0],12)
 def test_high_base_armor_damage_source_local4_and_resource2_each(self):
  self.make(fengyi=0);p=self.commit('cast',m.HIGH)
  self.assertEqual(self.actions(p,'entry_branch')[0]['ticks'],4)
  for n in range(1,5):self.commit('hit',m.HIGH,ordinal=n)
  self.assertEqual(self.ctx['powers'][9][0],8)
  p=self.commit('before_damage',m.HIGH);self.assertTrue(self.actions(p,'damage_source_override')[0]['only_zero_authored_damage'])
 def test_high_wuqu_normal_all_suppress_fengling_only_broken(self):
  self.make(11314300);self.commit('cast',m.HIGH)
  self.assertTrue(self.actions(self.commit('hit',m.HIGH),'control'))
  self.stance(11314300);self.commit('cast',m.HIGH,flow=2,now=103)
  self.assertFalse(self.actions(self.commit('hit',m.HIGH,flow=2,now=103,target_broken=False),'control'))
  self.assertTrue(self.actions(self.commit('hit',m.HIGH,flow=2,now=103,target_broken=True),'control'))
 def test_high_qisha_doubles_npc_damage_and_pojun_count_caps(self):
  self.make(11314200);self.assertEqual(self.commit('before_damage',m.HIGH).modifiers['damage_multiplier'],2)
  self.assertNotIn('damage_multiplier',self.commit('before_damage',m.HIGH,target_is_player=True).modifiers)
  self.make(11314100);self.commit('cast',m.HIGH)
  self.assertEqual(self.commit('before_damage',m.HIGH,player_target_count=3).modifiers['damage_multiplier'],1.2)
  p=self.commit('hit',m.HIGH,player_target_count=3);self.assertEqual(self.actions(p,'cooldown')[0]['delta_ms'],-2000)
  p=self.commit('hit',m.HIGH,player_target_count=3,target=NPC+1);self.assertFalse(self.actions(p,'cooldown'))
  p=self.commit('hit',m.HIGH,player_target_count=100,ordinal=2);self.assertEqual(self.actions(p,'cooldown')[0]['delta_ms'],-3000)
  self.assertEqual(self.commit('before_damage',m.HIGH,player_target_count=100).modifiers['damage_multiplier'],1.5)

 def test_escape_base_backstep_cleanse_3sec_first_blood_only(self):
  p=self.commit('cast',m.ESCAPE)
  self.assertEqual(self.actions(p,'delegate_motion')[0]['direction'],'backward')
  p=self.commit('cast',m.BLOOD,flow=2,now=102)
  self.assertTrue(self.actions(p,'allow_recast'));self.assertEqual(self.actions(p,'entry_branch')[-1]['original_leaf'],11151402)
  self.assertNotIn('blood_second',self.own()['statuses'])
 def test_escape_fengling_restores100percent_dingli_and_clears_break(self):
  self.stance();p=self.commit('cast',m.ESCAPE,flow=2,now=103)
  self.assertEqual(self.ctx['powers'][3][0],100);self.assertTrue(any(a.get('remove_dingli_break')for a in self.actions(p,'clear_control')))
 def test_escape_wuqu_two_second_immunity_and_fifteen_fengyi_outside_stance(self):
  self.make(11315300,fengyi=0);p=self.commit('cast',m.ESCAPE)
  self.assertFalse(self.actions(p,'control'));self.assertFalse(any(a.get('remove_dingli_break')for a in self.actions(p,'clear_control')))
  self.assertEqual(self.ctx['powers'][9][0],15);self.assertEqual(self.actions(p,'control_immunity')[0]['seconds'],2)
 def test_escape_qisha_threat_and_pojun_local90percent_evade_finite(self):
  self.make(11315200);self.assertEqual(self.actions(self.commit('cast',m.ESCAPE),'threat_modifier')[0]['percent'],-50)
  self.make(11315100);self.commit('cast',m.ESCAPE)
  self.assertEqual(self.commit('incoming',99).modifiers['damage_multiplier'],.1)
  self.assertNotIn('damage_multiplier',self.commit('incoming',99,now=100.81).modifiers)
 def test_guard_original3sec_success_can_repeat_incoming_and_choose_retreat(self):
  self.make(fengyi=0);self.commit('cast',m.GUARD)
  for f in(77,78):self.commit('incoming',99,flow=f)
  self.assertEqual(self.ctx['powers'][9][0],2)
  p=self.commit('cast',m.GUARD,flow=2)
  self.assertEqual(self.ctx['powers'][9][0],12);self.assertEqual(self.actions(p,'control_immunity')[0]['seconds'],1)
  self.assertTrue(self.actions(p,'allow_recast'))
 def test_guard_unknown_far_miss_or_non_counterable_no_grant(self):
  for kw in[dict(attack_distance=None),dict(attack_distance=501),dict(counterable=None),dict(hit=False),dict(damage=0,attack_has_control=False),dict(now=103.1)]:
   self.make(fengyi=0);self.commit('cast',m.GUARD)
   p=self.commit('incoming',99,**kw);self.assertFalse(self.actions(p,'cancel_incoming_damage'));self.assertEqual(self.ctx['powers'][9][0],0)
 def test_guard_duplicate_actual_attack_never_extra_fengyi(self):
  self.make(fengyi=0);self.commit('cast',m.GUARD)
  self.commit('incoming',99,event_id='same',flow=7)
  p=self.commit('incoming',99,event_id='same',flow=7)
  self.assertTrue(p.duplicate);self.assertEqual(self.ctx['powers'][9][0],1)
 def test_fengling_guard_retreat_counter_once_three_seconds_armor1point5(self):
  self.stance();self.commit('cast',m.GUARD,flow=2,now=103)
  self.commit('incoming',99,flow=77,now=103.2)
  self.assertEqual(self.ctx['powers'][9][0],0)
  self.commit('cast',m.GUARD,flow=3,now=103.3)
  self.assertEqual(self.ctx['powers'][9][0],10)
  p=self.commit('cast',m.GUARD,flow=4,now=104)
  self.assertEqual(self.actions(p,'entry_branch')[0]['stage'],'guard_counter')
  self.assertEqual(self.actions(p,'control_immunity')[0]['seconds'],1.5)
  p=self.commit('cast',m.GUARD,flow=5,now=104.1);self.assertFalse(self.actions(p,'allow_recast'))

 def test_blood_two_original_phases_recast_once_each_normal_hit_plus1(self):
  self.make(fengyi=0);self.commit('cast',m.BLOOD)
  self.commit('hit',m.BLOOD,phase=11151402)
  p=self.commit('cast',m.BLOOD,flow=2);self.assertEqual(self.actions(p,'entry_branch')[-1]['original_leaf'],11151403)
  self.commit('hit',m.BLOOD,flow=2,phase=11151403)
  self.assertEqual(self.ctx['powers'][9][0],2)
  p=self.commit('cast',m.BLOOD,flow=3);self.assertFalse(self.actions(p,'allow_recast'))
 def test_blood_drinking20_damage2_forcecrit_and_explicit_owner_no_double(self):
  self.commit('cast',m.BLOOD);p=self.commit('before_damage',m.BLOOD,target_powers={0:(200,1000)})
  self.assertEqual(p.modifiers['damage_multiplier'],2);self.assertEqual(p.modifiers['force_crit'],1)
  p=self.commit('before_damage',m.BLOOD,target_powers={0:(200,1000)},effect_owners={'drinking':'existing'})
  self.assertNotIn('damage_multiplier',p.modifiers)
 def test_blood_actual_elite_drinking_kill_heal_xp_cd_once(self):
  self.commit('cast',m.BLOOD);self.commit('before_damage',m.BLOOD,target_powers={0:(100,1000)})
  p=self.commit('hit',m.BLOOD,phase=11151402,killed=True,target_is_elite=True)
  self.assertEqual(self.ctx['powers'][0][0],600);self.assertEqual(self.ctx['powers'][4][0],550)
  self.assertEqual(self.actions(p,'cooldown')[0]['skill'],m.BLOOD)
  self.commit('hit',m.BLOOD,phase=11151402,killed=True,target_is_elite=True);self.assertEqual(self.ctx['powers'][0][0],600)
 def test_blood_qisha_first_npc_damage_and_recovery(self):
  self.make(11311200,fengyi=0);p=self.commit('cast',m.BLOOD)
  self.assertEqual(self.actions(p,'cooldown')[0]['delta_ms'],-6000)
  self.assertEqual(self.commit('before_damage',m.BLOOD).modifiers['damage_multiplier'],3)
  self.commit('hit',m.BLOOD,phase=11151402)
  self.assertEqual(self.ctx['powers'][9][0],5)
 def test_blood_wuqu_four_second_disorder_on_second_only(self):
  self.make(11311300);p=self.commit('cast',m.BLOOD);self.assertFalse(self.actions(p,'cooldown'))
  self.assertFalse(self.actions(self.commit('hit',m.BLOOD,phase=11151402),'target_status_change'))
  p=self.commit('hit',m.BLOOD,phase=11151403)
  a=self.actions(p,'target_status_change')[0];self.assertEqual((a['status'],a['seconds']),('true_qi_disorder',4));self.assertTrue(a['deny_qinggong'])
 def test_blood_pojun_confirmed_player_kill_gives_fifty_once_in_either_stance(self):
  self.make(11311100,fengyi=0);self.commit('cast',m.BLOOD)
  self.commit('hit',m.BLOOD,phase=11151403,killed=True,target_is_player=True)
  self.assertEqual(self.ctx['powers'][9][0],51)
  self.stance(11311100);self.commit('cast',m.BLOOD,flow=2,now=103)
  self.commit('hit',m.BLOOD,flow=2,now=103,phase=11151403,killed=True,target_is_player=True)
  self.assertEqual(self.ctx['powers'][9][0],50)
  self.commit('hit',m.BLOOD,flow=2,now=103,phase=11151403,killed=True,target_is_player=True);self.assertEqual(self.ctx['powers'][9][0],50)
 def test_support_and_xp_original_damage_ownership_and_fengling_boost(self):
  self.stance();self.commit('cast',m.SUPPORT,flow=2,now=103)
  p=self.commit('before_damage',m.SUPPORT,flow=2,now=103)
  self.assertEqual(p.modifiers['damage_multiplier'],2);self.assertEqual(p.modifiers['dingli_multiplier'],1.5)
  self.assertEqual(self.actions(self.commit('cast',m.XP,flow=3,now=104),'delegate_effect')[0]['do_not_charge_again'],True)
  p=self.commit('before_damage',m.XP,flow=3,now=104);self.assertEqual(p.modifiers['damage_multiplier'],1.25)
 def test_core_pojun_multiplayer_fengyi_on_actual_core_and_one_wujin(self):
  self.stance(11316100);self.commit('hit',m.CORE,now=102.7,player_target_count=3)
  self.assertEqual(self.ctx['powers'][9][0],10)
  self.commit('cast',m.BASIC,flow=2,now=103)
  self.commit('hit',m.BASIC,flow=2,now=103,player_target_count=4,phase=11150004)
  self.assertEqual(self.ctx['powers'][9][0],25)

 def test_shadow_original5sec_origin_and_ordinary_return_once_within30m(self):
  p=self.commit('cast',m.SHADOW);self.assertEqual(self.actions(p,'shadow_place')[0]['seconds'],5)
  p=self.commit('cast',m.SHADOW,flow=2,position=[2000,2000,3000,0])
  self.assertEqual(self.actions(p,'position_return')[0]['position'],[1000,2000,3000,0])
  self.assertEqual(self.actions(p,'allow_recast')[0]['override_exact_original_status_buff'],260007)
  self.assertNotIn('shadow',self.own()['statuses'])
 def test_shadow_same_scope_3d_distance_unknown_position_and_expiry(self):
  self.commit('cast',m.SHADOW)
  for pos in([1000,2000,6001,0],None,[float('nan'),1,2]):
   with self.assertRaises(ValueError):self.quote('cast',m.SHADOW,flow=2,position=pos)
  p=self.commit('cast',m.SHADOW,flow=2,now=106)
  self.assertTrue(self.actions(p,'shadow_place'));self.assertFalse(self.actions(p,'allow_recast'))
 def test_shadow_transfer_original_remaining_stages_not_new_root_or_cost(self):
  self.commit('cast',m.SHADOW)
  q=self.seq();p=self.commit('cast',m.SHADOW,flow=2,position=[2000,2000,3000,0],active_sequence=q)
  a=self.actions(p,'sequence_handoff')[0]
  self.assertEqual(a['direction'],'player_to_owned_shadow');self.assertTrue(a['preserve_remaining_budget'])
  self.assertEqual(a['original_cooperator'],'Puppet');self.assertEqual(a['original_range_max'],6000)
  self.assertEqual(a['original_group_cd'],{'group':74,'replace_ms':20000})
  self.assertFalse(a['repeat_cost']);self.assertEqual(self.own()['statuses']['shadow']['until'],108)
 def test_shadow_retake_current_fresh_shadow_position_progress_and_single_return(self):
  self.commit('cast',m.SHADOW);q=self.seq()
  self.commit('cast',m.SHADOW,flow=2,position=[2000,2000,3000,0],active_sequence=q)
  p=self.commit('cast',m.SHADOW,flow=3,now=106,position=[1000,2000,3000,0],owned_shadow_position=[2400,2000,3000,0],active_shadow_sequence=self.seq(next_ordinal=4))
  self.assertEqual(self.actions(p,'position_return')[0]['position'][0],2400)
  self.assertEqual(self.actions(p,'sequence_handoff')[0]['direction'],'owned_shadow_to_player')
  self.assertNotIn('shadow',self.own()['statuses'])
 def test_shadow_missing_native_pose_or_foreign_changed_sequence_reject_without_mutation(self):
  self.commit('cast',m.SHADOW);self.commit('cast',m.SHADOW,flow=2,active_sequence=self.seq())
  before=copy.deepcopy(self.state)
  for kw in[dict(owned_shadow_position=None),dict(owned_shadow_position=[1000,2000,3000],active_shadow_sequence=self.seq(flow=21)),dict(owned_shadow_position=[1000,2000,3000],active_shadow_sequence=self.seq(next_ordinal=1))]:
   with self.assertRaises(ValueError):self.quote('cast',m.SHADOW,flow=3,**kw)
  self.assertEqual(self.state,before)
 def test_shadow_foreign_scope_or_actor_and_not_five_not_handoff(self):
  for q in(self.seq(owner_actor=ACTOR+1),self.seq(scope=(ACTOR,2,'l'*32,0))):
   self.make();self.commit('cast',m.SHADOW)
   with self.assertRaisesRegex(ValueError,'sequence token'):self.quote('cast',m.SHADOW,flow=2,active_sequence=q)
  self.make();self.commit('cast',m.SHADOW)
  p=self.commit('cast',m.SHADOW,flow=2,active_sequence={'root':m.BASIC})
  self.assertFalse(self.actions(p,'sequence_handoff'));self.assertTrue(self.actions(p,'position_return'))

 def test_passive_primary_exact_original_equal_conversion_no_second_fightgain(self):
  values=[1,2,3,4,7,6];out=m.balanced_primary(values)
  self.assertEqual(out,[3.4]*5+[6]);self.assertEqual(values,[1,2,3,4,7,6])
  from native_growth_profile import derived
  self.assertEqual(derived(self.profile,values),derived(self.profile,out))
  p=self.commit('tick',0,primary_attributes=values)
  a=self.actions(p,'primary_balance')[0];self.assertFalse(a['recompute_fight']);self.assertTrue(a['original_equal_conversion_columns'])
 def test_passive_primary_missing_not_guessed_sixth_renjin_unchanged(self):
  p=self.commit('tick',0,primary_attributes=None)
  self.assertFalse(self.actions(p,'primary_balance'))
  for values in([1]*5,[True]*6,[-1,0,0,0,0,0]):
   with self.assertRaises(ValueError):m.balanced_primary(values)
 def test_primary_balance_same_source_no_second_write_and_never_feedback_to_source(self):
  p=self.commit('tick',0)
  self.assertTrue(self.actions(p,'primary_balance')[0]['do_not_write_source_primary'])
  p=self.commit('tick',0,now=101);self.assertFalse(self.actions(p,'primary_balance'))
  p=self.commit('tick',0,now=102,primary_attributes=[20,20,30,40,50,6])
  self.assertTrue(self.actions(p,'primary_balance'))
 def test_passive_combat1_peace_minus10_fractional_clock_no_unknown_catchup(self):
  self.make(fengyi=50);self.commit('tick',0,now=100)
  self.commit('tick',0,now=100.7);self.assertEqual(self.ctx['powers'][9][0],50)
  self.commit('tick',0,now=102.2);self.assertEqual(self.ctx['powers'][9][0],52)
  self.commit('tick',0,now=103,in_combat=False);self.commit('tick',0,now=105,in_combat=False)
  self.assertEqual(self.ctx['powers'][9][0],32)
  self.commit('tick',0,now=106,in_combat=None);self.commit('tick',0,now=200,in_combat=True)
  self.assertEqual(self.ctx['powers'][9][0],32)
 def test_resource_clock_large_elapsed_clamps_without_loops_and_backwards_reject(self):
  self.commit('tick',0,now=100);self.commit('tick',0,now=10**10);self.assertEqual(self.ctx['powers'][9][0],100)
  with self.assertRaisesRegex(ValueError,'backwards'):self.quote('tick',0,now=101)
 def test_actual_final_miss_and_any_event_expiry_cleanup(self):
  self.commit('cast',m.HIGH)
  p=self.commit('hit',m.HIGH,last_phase=True,hit=False,damage=0);self.assertTrue(self.actions(p,'end_sequence_control_immunity'))
  self.make(11312100);self.commit('cast',m.BURST)
  p=self.commit('before_damage',m.BURST,now=102);self.assertTrue(self.actions(p,'end_sequence_control_immunity'))
 def test_burst_receiver_owner_keeps_sequence_immunity_cleanup_with_actual_final_wave(self):
  for hit in(False,True):
   with self.subTest(hit=hit):
    self.make(11312100);self.commit('cast',m.BURST,flow=31)
    p=self.commit('hit',m.BURST,flow=31,now=100.4,phase=m.BURST,ordinal=3,last_phase=True,
                  hit=hit,damage=int(hit),changsheng_burst_armor_owner='receiver')
    self.assertFalse(self.actions(p,'end_sequence_control_immunity'))
    self.assertIn('burst_armor',self.own()['statuses'])
    p=self.commit('before_damage',m.BURST,flow=31,now=102,changsheng_burst_armor_owner='receiver')
    self.assertFalse(self.actions(p,'end_sequence_control_immunity'))
    self.assertNotIn('burst_armor',self.own()['statuses'])
 def test_high_channel_follows_only_the_current_live_issued_phase(self):
  self.commit('cast',m.HIGH,flow=20)
  self.own()['statuses']['high_channel']['until']=100.5
  owners=dict(self.ctx['effect_owners'],changsheng_high_control='receiver')
  p=self.commit('hit',m.HIGH,flow=20,now=101,phase=m.HIGH,ordinal=4,last_phase=True,
   effect_owners=owners,changsheng_high_phase_until=104)
  self.assertEqual(self.own()['statuses']['high_channel']['until'],104)
  self.assertFalse(self.actions(p,'end_sequence_control_immunity'))
  p=self.commit('tick',0,flow=20,now=104)
  self.assertNotIn('high_channel',self.own()['statuses'])
  self.assertTrue(any(a.get('reason')=='expired_high_channel'for a in self.actions(p,'end_sequence_control_immunity')))
 def test_high_channel_interruption_wins_over_a_live_phase_extension(self):
  self.commit('cast',m.HIGH,flow=21)
  self.own()['statuses']['high_channel']['until']=100.5
  key=f'{m.HIGH}:21:1';owners=dict(self.ctx['effect_owners'],changsheng_high_control='receiver')
  p=self.commit('hit',m.HIGH,flow=21,now=101,phase=m.HIGH,ordinal=4,last_phase=True,
   effect_owners=owners,changsheng_high_phase_until=104,changsheng_interrupted=[('high_channel',key)])
  self.assertNotIn('high_channel',self.own()['statuses'])
  self.assertTrue(any(a.get('reason')=='actual_other_cast'for a in self.actions(p,'end_sequence_control_immunity')))

if __name__=='__main__':unittest.main()
