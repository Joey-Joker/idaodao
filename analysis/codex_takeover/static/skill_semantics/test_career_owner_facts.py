"""Actual public/private registry and original selected event facts, cold only."""
from pathlib import Path
import copy,sys,unittest
from dataclasses import replace
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'static/combat')]
from static.skill_semantics import test_career_area_owner as fixtures
from static.skill_semantics import test_career_puppet_runtime as puppet_fixtures
from native_entry_runtime import _snapshot
from native_entry_world import snapshot
from native_career_mechanic_facts import augment as original_facts
from native_career_enhancements import enhance_profile
from native_knack_effects import expand_groups
from native_solo_team import SoloTeam
from native_skill_event_modifiers import prepare as prepare_event
import native_career_owner_facts as facts
import native_wudu_mechanics as wudu
import native_tangmen_mechanics as tangmen
import native_yihua_mechanics as yihua
import native_shenwei_mechanics as shenwei

class OwnerFactTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixtures.ActualOwnerTests.setUpClass();cls.profiles=fixtures.ActualOwnerTests.profiles
 def world(self,career=9):return fixtures.ActualOwnerTests.world(self,career)
 def dungeon(self,career=9):return fixtures.ActualOwnerTests.dungeon(self,career)
 def context(self,w,e,root,private=True):
  c=(_snapshot if private else snapshot)(w,dict(spell=0,flow=0,target=0,observe_only=True))
  if not private:c['target']=sorted(w.visible)[0] # Fixture selects an actual registered actor;not combat proof.
  return original_facts(w,e,c,root=root,flow=1,generation=e.generation+1,ordinal=1,phase=root,row=e.row(root))
 def selected(self,career,gid,root):
  f,w,e=self.dungeon(career);p=copy.deepcopy(e.profile)
  p.update(_knack_deco_groups=[gid],deco_ids=expand_groups([gid]));p=enhance_profile(p)
  w.c.profile=p;e.update_profile(p);return f,w,e,self.context(w,e,root)
 def apply(self,w,e,c,root=None,**kw):return facts.augment(w,e,c,row=e.row(root or c['root']),**kw)

 def test_HP_distance_Dingli_effective_row_and_actual_skill_aliases_detached(self):
  f,w,e=self.dungeon();c=self.context(w,e,20002001);before=copy.deepcopy((c,e.profile,e.state,w.store.state,w.rng.getstate()))
  out=self.apply(w,e,c);self.assertEqual(out['target_hp_before'],tuple(w.boss['hp']));self.assertEqual(out['target_hp'],out['target_hp_before'])
  self.assertEqual(out['target_powers'][3],w.boss['dingli']);self.assertEqual(out['distance'],out['distance_cm'])
  self.assertEqual(out['effective_row']['id'],20002001);self.assertIsInstance(out['actual_skill_id'],int)
  self.assertEqual((c,e.profile,e.state,w.store.state,w.rng.getstate()),before)
 def test_original_boss_normal_elite_metadata_only_never_title_or_private_guess(self):
  f,w,e=self.dungeon();c=self.context(w,e,20002001);out=self.apply(w,e,c)
  self.assertTrue(out['target_is_boss']);self.assertFalse(out['target_is_elite'])
  w.boss['row']=copy.deepcopy(w.boss['row'])
  w.boss['row']['original_definition']['attributes']['enumNpcType']='UNRECOVERED';w.boss['is_elite']=True
  out=self.apply(w,e,c);self.assertIsNone(out['target_is_boss']);self.assertTrue(out['target_is_elite'])
  self.assertIn('registered explicit',out['fact_origins']['target_is_elite'])
  f2,w2,e2=self.world();c2=self.context(w2,e2,20002001,False);out=self.apply(w2,e2,c2)
  self.assertFalse(out['target_is_boss']);self.assertFalse(out['target_is_elite'])
  node=w2.state['mobs'][c2['target']];node['original_definition']['attributes']['enumNpcType']='ET_ELITE'
  self.assertTrue(self.apply(w2,e2,c2)['target_is_elite'])
 def test_private_actual_aggro_aliases_public_UI_selection_is_not_combat(self):
  f,w,e=self.dungeon();c=self.context(w,e,20002001);c['battle']=True
  out=self.apply(w,e,c);self.assertFalse(out['battle']);self.assertIs(out['in_battle'],False);self.assertIs(out['in_combat'],False)
  w.boss['aggro']=True;self.assertTrue(self.apply(w,e,c)['in_battle'])
  f2,w2,e2=self.world();c2=self.context(w2,e2,20002001,False);c2['battle']=True
  out=self.apply(w2,e2,c2);self.assertFalse(out['battle']);self.assertIn('LOCAL public combat',out['fact_origins']['battle'])
 def test_zhenwu_public_battle_tracks_known_native_sample_without_an_impact(self):
  f,w,e=self.world(0)
  for active in (False,True,False):
   c=self.context(w,e,18108001,False)
   c['native_status']['battle']=dict(known=True,value=active,actor_state=2 if active else 0)
   out=self.apply(w,e,c)
   self.assertEqual([out[key]for key in ('battle','in_battle','in_combat')],[active]*3)

 def test_private_battle_uses_live_enemy_aggro_and_ends_after_last_enemy_dies(self):
  f,w,e=self.dungeon(0);root=18108001
  c=self.context(w,e,root);c.update(target=None,target_powers={})
  boss=w.boss;boss['aggro']=False
  add=copy.deepcopy(boss);add.update(actor=boss['actor']+1,aggro=True)
  w.dungeon_units={add['actor']:add}
  for active,enemy,expected in ((True,True,True),(True,False,False),(False,True,False)):
   add.update(aggro=active,enemy=enemy)
   self.assertIs(self.apply(w,e,c,root)['in_combat'],expected)
  boss['aggro']=True;boss['hp']=(0,boss['hp'][1])
  self.assertIs(self.apply(w,e,c,root)['in_combat'],False)

 def test_no_implicit_NPC_immunity_is_LOCAL_and_native_status_stays_unknown(self):
  f,w,e=self.dungeon();c=self.context(w,e,20002001);out=self.apply(w,e,c)
  self.assertFalse(out['target_control_immune']);self.assertFalse(out['target_super_armor']);self.assertFalse(out['target_superarmor'])
  self.assertIsNone(out['native_target_control_immune']);self.assertIn('LOCAL',out['fact_origins']['target_control_immune'])
  self.assertEqual(out['fact_kinds']['target_control_immune'],'offline_simulation')
 def test_explicit_NPC_armor_or_current_owned_lease_proves_local_resistance(self):
  f,w,e=self.dungeon();c=self.context(w,e,20002001);w.boss['super_armor_until']=e.clock()+5
  self.assertTrue(self.apply(w,e,c)['target_control_immune']);w.boss.pop('super_armor_until')
  e.state=e.fresh_state(c['scope']);e.scope=c['scope'];e.state['status']['career_effect_leases']={'a':dict(target=c['target'],scope=c['scope'],generation=id(w.boss),until=e.clock()+5,kind='superarmor',modifiers={'immune_control':1})}
  self.assertTrue(self.apply(w,e,c)['target_super_armor'])
  e.state['status']['career_effect_leases']['a']['generation']=999
  self.assertFalse(self.apply(w,e,c)['target_super_armor'])
 def test_incoming_attacker_controls_only_current_registered_hostile(self):
  f,w,e=self.dungeon();c=self.context(w,e,20002001);c['attacker']=w.boss['actor']
  out=self.apply(w,e,c);self.assertFalse(out['attacker_control_immune']);self.assertFalse(out['attacker_super_armor'])
  c['attacker']=123
  with self.assertRaises(ValueError):self.apply(w,e,c)
 def test_real_SoloTeam_id0_proves_empty_roster_and_Yihua_allies_do_not_raise(self):
  f,w,e=self.dungeon();c=self.context(w,e,20009001)
  w.c.team=SoloTeam(dict(actor_id=e.actor),'fixture',lambda:None,lambda *a,**kw:None)
  out=self.apply(w,e,c);self.assertTrue(out['team_roster_verified']);self.assertEqual(out['team'],[])
  plan=yihua.evaluate('cast',e.profile,e.fresh_state(c['scope']),dict(out,now=e.clock()))
  self.assertIsNotNone(plan);self.assertFalse(out['party_authorized'])
 def test_real_one_character_team_has_only_real_self_no_phantom_allies(self):
  f,w,e=self.dungeon();c=self.context(w,e,20009001)
  w.c.team=SoloTeam(dict(actor_id=e.actor),'fixture',lambda:None,lambda *a,**kw:None);w.c.team.team_id=99;w.c.team.team_type=2
  out=self.apply(w,e,c);self.assertEqual([r['actor']for r in out['team']],[e.actor]);self.assertTrue(out['team_authorized'])
  self.assertEqual(out['team'][0]['scope'],c['scope']);self.assertTrue(out['team'][0]['team_verified'])
 def test_missing_or_foreign_team_remains_unverified_not_fake_empty_proof(self):
  f,w,e=self.dungeon();c=self.context(w,e,20009001)
  self.assertFalse(self.apply(w,e,c)['team_roster_verified'])
  w.c.team=SoloTeam(dict(actor_id=e.actor+1),'fixture',lambda:None,lambda *a,**kw:None)
  self.assertFalse(self.apply(w,e,c)['team_roster_verified'])
  w.c.team=SoloTeam(dict(actor_id=e.actor),'wrong',lambda:None,lambda *a,**kw:None);w.c.session_nonce='real'
  with self.assertRaises(ValueError):self.apply(w,e,c)
 def test_hostile_roster_current_scope_excludes_service_caster_dead_invisible_layer(self):
  f,w,e=self.world();c=self.context(w,e,20002001,False);out=self.apply(w,e,c)
  self.assertEqual({a['actor']for a in out['hostiles']},set(w.visible));self.assertTrue(out['hostile_roster_verified'])
  other=next(a for a in w.visible if a!=c['target']);w.state['mobs'][other]['alive']=False
  self.assertNotIn(other,{a['actor']for a in self.apply(w,e,c)['hostiles']})
  node=w.state['mobs'][c['target']];p=node['physical_position'];node['physical_position']=(*p[:3],1)
  with self.assertRaises(ValueError):self.apply(w,e,c)
 def test_yihua_hostile_control_uses_scoped_LOCAL_simulation_and_no_native_claim(self):
  f,w,e=self.world();c=self.context(w,e,20011001,False);out=self.apply(w,e,c)
  plan=yihua.evaluate('cast',e.profile,e.fresh_state(c['scope']),dict(out,now=e.clock()))
  self.assertTrue(any(a['kind']=='control'for a in plan.actions));self.assertTrue(all(a['scope']==c['scope']for a in out['hostiles']))
 def test_ground_preparation_never_becomes_motion_active_or_native_arrival(self):
  f,w,e=self.dungeon();c=self.context(w,e,20004001);c.update(career_motion_preparation_only=True,pose_verified=True,forward_motion_owner_verified=True)
  out=self.apply(w,e,c);self.assertTrue(out['motion_preparation_available']);self.assertIsNone(out['motion_active']);self.assertIsNone(out['motion_arrival_verified'])
 def test_no_sister_or_image_or_elite_is_created_by_alias_helper(self):
  f,w,e=self.dungeon();out=self.apply(w,e,self.context(w,e,20002001))
  self.assertNotIn('sister',out);self.assertNotIn('image',out);self.assertNotIn('motion_active',out)
 def test_source_row_hidden_root_or_foreign_actual_event_identity_rejects(self):
  f,w,e=self.dungeon();c=self.context(w,e,20002001)
  with self.assertRaises(ValueError):facts.augment(w,e,c,row=e.row(20007001))
  e.profile['_description_semantics_enabled']=False;self.assertEqual(facts.augment(w,e,c),c)
 def test_actual_tangmen_fenghua_event_owns_only_matching_crit_once(self):
  f,w,e,c=self.selected(4,14114100,14114001);state=e.fresh_state(c['scope'])
  event=prepare_event(e,14114001,14114001,state,c,flow=1,generation=e.generation+1,phase='default:1')
  self.assertEqual(event.crit_add,.25);out=self.apply(w,e,c,event_modifiers=event)
  self.assertIn('fenghua.wuqu_crit',out['already_applied_features'])
  p=tangmen.evaluate('before_damage',e.profile,state,dict(out,now=e.clock()))
  self.assertEqual(p.modifiers.get('crit_add',0),0);self.assertEqual(event.crit_add+p.modifiers.get('crit_add',0),.25)
  with self.assertRaises(ValueError):self.apply(w,e,dict(c,target=c['target']+1),event_modifiers=event)
 def test_selected_event_false_never_claims_feature_ownership(self):
  f,w,e,c=self.selected(4,14114100,14114001)
  with patch.object(e,'condition',return_value=False):event=prepare_event(e,14114001,14114001,e.fresh_state(c['scope']),c,flow=1,generation=e.generation+1,phase='default:1')
  out=self.apply(w,e,c,event_modifiers=event);self.assertNotIn('fenghua.wuqu_crit',out.get('already_applied_features',()))
 def test_wudu_active_original_event_and_pure_guard_yield_double_not_quadruple(self):
  f,w,e,c=self.selected(5,19003200,17121901);w.boss['super_armor']=True;state=e.fresh_state(c['scope'])
  with patch.object(e,'condition',return_value=True):event=prepare_event(e,17121901,17121901,state,c,flow=1,generation=e.generation+1,phase='default:1')
  self.assertEqual(event.damage_factor,2);out=self.apply(w,e,c,event_modifiers=event)
  self.assertEqual(out['native_event_damage_groups'],[19003200]);plan=wudu.evaluate('before_damage',e.profile,state,dict(out,now=e.clock()))
  self.assertEqual(event.damage_factor*plan.modifiers.get('damage_multiplier',1),2)
 def test_wudu_original_event_not_triggered_keeps_pure_double(self):
  f,w,e,c=self.selected(5,19003200,17121901);w.boss['super_armor']=True;state=e.fresh_state(c['scope'])
  with patch.object(e,'condition',return_value=False):event=prepare_event(e,17121901,17121901,state,c,flow=1,generation=e.generation+1,phase='default:1')
  out=self.apply(w,e,c,event_modifiers=event);self.assertNotIn(19003200,out.get('native_event_damage_groups',()))
  plan=wudu.evaluate('before_damage',e.profile,state,dict(out,now=e.clock()));self.assertEqual(plan.modifiers['damage_multiplier'],2)
 def test_shenwei_actual_original_crit_event_prevents_same_pure_half_add(self):
  f,w,e,c=self.selected(2,15305300,15305001);state=e.fresh_state(c['scope'])
  with patch.object(e,'condition',return_value=True):event=prepare_event(e,15305001,15305001,state,c,flow=1,generation=e.generation+1,phase='default:1')
  out=self.apply(w,e,c,event_modifiers=event);self.assertEqual(out['native_event_crit_groups'],[15305300])
  plan=shenwei.evaluate('before_damage',e.profile,state,dict(out,now=e.clock()))
  self.assertEqual(event.crit_add+plan.modifiers.get('crit_add',0),.5)
 def test_original_logic_damage_leaf_alias_is_not_visual_root_or_hidden_permission(self):
  f,w,e=self.dungeon(5);c=self.context(w,e,17106001);skills=copy.deepcopy(e.profile['skills'])
  out=self.apply(w,e,c);self.assertEqual(out['actual_skill_id'],17106501)
  self.assertEqual(out['effective_row']['id'],17106001);self.assertEqual(e.profile['skills'],skills)
 def test_readonly_roster_is_detached_and_rebuilt_from_current_hp_and_controls(self):
  f,w,e=self.dungeon();c=self.context(w,e,20002001)
  first=self.apply(w,e,c);actor=w.boss['actor']
  old=next(t for t in first['hostiles']if t['actor']==actor);hp=old['hp']
  w.boss['hp']=(hp[0]-1,hp[1]);w.boss['control_immune']=True
  second=self.apply(w,e,c);current=next(t for t in second['hostiles']if t['actor']==actor)
  self.assertEqual(old['hp'],hp);self.assertFalse(old['control_immune'])
  self.assertEqual(current['hp'],w.boss['hp']);self.assertTrue(current['control_immune'])
  current['hp']=(0,hp[1]);self.assertGreater(w.boss['hp'][0],0)
 def test_event_physical_operand_mutation_is_not_trusted_ownership(self):
  f,w,e,c=self.selected(4,14114100,14114001);state=e.fresh_state(c['scope'])
  event=prepare_event(e,14114001,14114001,state,c,flow=1,generation=e.generation+1,phase='default:1')
  bad=replace(event,operands=(replace(event.operands[0],value='0.5'),))
  with self.assertRaises(ValueError):self.apply(w,e,c,event_modifiers=bad)
  bad=replace(event,identity=replace(event.identity,skill=14114101))
  with self.assertRaises(ValueError):self.apply(w,e,c,event_modifiers=bad)

class PhysicalPuppetFactTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):puppet_fixtures.RuntimeTests.setUpClass();cls.profiles=puppet_fixtures.RuntimeTests.profiles
 def test_only_actual_transport_bridge_projects_physical_not_raw_wire_Z(self):
  f,e,r,tx,rx,events=puppet_fixtures.RuntimeTests.ready(self);c=r._snapshot()[2]
  c.update(root=14114001,flow=1,generation=e.generation+1,phase=14114001,ordinal=1)
  out=facts.augment(f.r,e,c,row=e.row(14114001));self.assertEqual(out['puppet']['position'][2],1000)
  self.assertFalse(out['puppet']['client_physics_observed'])
 # Reuse only fixture constructors,not its TestCase class as an imported suite.
 start=puppet_fixtures.RuntimeTests.start
 ready=puppet_fixtures.RuntimeTests.ready

if __name__=='__main__':unittest.main()
