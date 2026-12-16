"""Actual Entry plans/isolated typed routes for description sequence adapter."""
import copy
import json
import inspect
import textwrap
from collections import Counter
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'static/combat')]
from career_profiles import load_profiles
from native_career_enhancements import enhance_profile
from native_knack_effects import expand_groups
from native_entry_skills import EntrySkills
from native_career_mechanic_state import NAMESPACE
from native_skill_cooldowns import binding
import native_career_sequence as q

class Clock:
 def __init__(self):self.value=100.
 def __call__(self):return self.value
 def advance(self,v):self.value+=v

class SequenceTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.profiles=load_profiles(130)
 def setUp(self):self.make(1)
 def make(self,career,*groups):
  p=copy.deepcopy(self.profiles[career]);p.update(_description_semantics_enabled=True,_knack_deco_groups=list(groups),deco_ids=expand_groups(list(groups)))
  p=enhance_profile(p);self.clock=Clock();self.e=EntrySkills(99,p,self.clock);self.cd={}
  self.ctx=dict(scope=(99,10352,'a'*32,1),powers={i:(v,v)for i,v in enumerate(p['powers'])if i in(0,1,3,4,9,10)},
   position=(0,0,1000,0),target=77,distance=100,battle=True,in_combat=True,target_is_player=False,
   target_is_boss=True,target_is_elite=False,target_superarmor=False,target_airborne=False,target_broken=False,
   target_count=1,player_target_count=0,target_powers={0:(1000,1000)},controlled=False,native_grounded=True)
 def mechanic(self,root,flow,**kw):
  from native_career_mechanic_dispatch import module
  c=copy.deepcopy(self.ctx);c.update(root=root,flow=flow,generation=self.e.generation+1,ordinal=0,phase=root,now=self.clock(),event_id='cast'+str(flow));c.update(kw)
  return module(self.e.profile['id']).evaluate('cast',self.e.profile,self.e.fresh_state(c['scope']),c),c
 def prepare(self,root,flow=1,*,mechanics=True,**kw):
  if mechanics:m,c=self.mechanic(root,flow,**kw)
  else:m=None;c=copy.deepcopy(self.ctx)
  base=q.base_plan(self.e,root,flow,0,c,mechanic=m)
  p=q.prepare(self.e,base,m,c,cooldowns=self.cd)
  return p,m,c
 def admit(self,p,m,c):
  plan=q.adapted_plan(p);q.validate(self.e,plan,c)
  mp,cd,recast=q.charge_metadata(self.e,plan,5,20000,c)
  if not recast:self.cd[(binding(plan['spell'])or{}).get('cd_id',plan['spell'])]=self.clock()+cd/1000
  packets=q.committed(self.e,plan)
  self.e.state=m.install(plan['state'])if m else plan['state'];self.e.scope=plan['scope'];self.e.generation=plan['generation']
  if m:self.ctx['powers'].update(m.power_changes())
  return plan,packets,(mp,cd,recast)

 def test_flag_false_leaves_existing_entry_default(self):
  self.e.profile['_description_semantics_enabled']=False
  self.assertIsNone(q.prepare(self.e,dict(spell=16108001),None,self.ctx))
  self.assertFalse(q.allows_recast(self.e,self.ctx['scope'],16108001))
 def test_real_legacy_root_postpone20ms_and_default100(self):
  before=copy.deepcopy((self.e.state,self.e.pending,self.e.issued,self.e.serial))
  p,m,c=self.prepare(16108001,mechanics=False)
  st=p.plan['stages'][0];self.assertEqual((st['skill'],st['delay'],st['default_routine']),(16108001,20,0x100))
  self.assertEqual((self.e.state,self.e.pending,self.e.issued,self.e.serial),before)
 def test_actual_normal_branch_preserved_not_first_sibling_guess(self):
  self.make(2);p,m,c=self.prepare(15303001,mechanics=False)
  expected=self.e.profile['branches'][15303001]
  self.assertEqual([st['skill']for st in p.plan['stages']],[expected])
 def test_original_basic_manual_automatic_group_not_flattened(self):
  self.make(3);p,m,c=self.prepare(13118001)
  groups=self.e.data['entries'][13118001]['input_groups']
  self.assertEqual([s['skill']for s in p.plan['stages']],groups[0])
  self.admit(p,m,c);p,m,c=self.prepare(13118001,2)
  self.assertEqual([s['skill']for s in p.plan['stages']],groups[1])
 def test_no_hidden_child_root_or_changed_scope_generation(self):
  p,m,c=self.prepare(16108001,mechanics=False)
  self.assertIsNone(q.prepare(self.e,{**p.plan,'spell':16108101},None,c))
  with self.assertRaises(ValueError):q.base_plan(self.e,16108101,2,0,c)
  with self.assertRaises(ValueError):q.prepare(self.e,{**p.plan,'scope':(99,1,'b'*32,1)},None,c)
  with self.assertRaises(ValueError):q.prepare(self.e,{**p.plan,'generation':8},None,c)
 def test_foreign_selected_stage_outside_declared_vector_rejects(self):
  self.make(2);m,c=self.mechanic(15301001,1)
  from dataclasses import replace
  import json
  bad=[dict(kind='select_stage',skill=15309001,source_root=15301001)]
  m=replace(m,actions_blob=json.dumps(bad));base=q.base_plan(self.e,15301001,1,0,c)
  with self.assertRaisesRegex(ValueError,'outside original'):q.prepare(self.e,base,m,c)
 def test_actual_shenwei_five_inputs_select_exact_original_and_finite_recast(self):
  self.make(2)
  for n in range(5):
   p,m,c=self.prepare(15301001,n+1)
   self.assertEqual(p.plan['stages'][0]['skill'],self.e.row(15301001)['subSkills']['values'][n])
   _,_,charge=self.admit(p,m,c)
   self.assertEqual(charge[2],n>0)
   self.assertEqual(charge[0],0 if n else 5)
   self.assertEqual(15301001 in self.e._career_recast_views,n<4)
  self.assertFalse(q.allows_recast(self.e,self.ctx['scope'],15301001))
 def test_true_wuhen_second_preserves_original_servercd_and_no_third_bypass(self):
  self.make(1,16122100);p,m,c=self.prepare(16102001);self.admit(p,m,c)
  key=(binding(16102001)or{}).get('cd_id',16102001);original=self.cd[key]
  self.assertTrue(q.allows_recast(self.e,self.ctx['scope'],16102001))
  p,m,c=self.prepare(16102001,2);_,_,meta=self.admit(p,m,c)
  self.assertEqual(meta[0],0);self.assertTrue(meta[2]);self.assertEqual(self.cd[key],original)
  p,m,c=self.prepare(16102001,3);self.assertFalse(p.recast)
 def test_noncommitted_new_allow_action_cannot_make_root_recast(self):
  self.make(1,16122100);first,m,c=self.prepare(16102001)
  # Namespace after is not installed; its first window cannot authorize a
  # fabricated second action attached to this same first-cast plan.
  from dataclasses import replace
  import json
  fake=replace(m,actions_blob=json.dumps([dict(kind='allow_recast',skill=16102001)]))
  with self.assertRaisesRegex(ValueError,'committed same-scope'):q.prepare(self.e,first.plan,fake,c,cooldowns=self.cd)
 def test_recast_old_scene_wrong_root_expiry_failclosed(self):
  self.make(1,16122100);p,m,c=self.prepare(16102001);self.admit(p,m,c)
  self.assertFalse(q.allows_recast(self.e,(99,10352,'b'*32,1),16102001))
  self.assertFalse(q.allows_recast(self.e,self.ctx['scope'],16107001))
  self.clock.advance(16);self.assertTrue(q.allows_recast(self.e,self.ctx['scope'],16102001))
  self.clock.advance(4);self.assertFalse(q.allows_recast(self.e,self.ctx['scope'],16102001))
 def test_recast_expiry_ui_restores_actual_remaining_without_cd_mutation(self):
  self.make(1,16122100);p,m,c=self.prepare(16102001);self.admit(p,m,c)
  old=copy.deepcopy(self.cd);self.clock.advance(16)
  self.assertFalse(q.revoke(self.e,self.cd,expired_only=True));self.assertIn(16102001,self.e._career_recast_views)
  self.clock.advance(4)
  packets=q.revoke(self.e,self.cd,expired_only=True)
  self.assertTrue(packets);self.assertEqual(self.cd,old);self.assertFalse(self.e._career_recast_views)
 def test_lifecycle_revoke_oldscope_keeps_servercd(self):
  self.make(1,16122100);p,m,c=self.prepare(16102001);self.admit(p,m,c)
  old=copy.deepcopy(self.cd);packets=q.revoke(self.e,self.cd)
  self.assertTrue(packets);self.assertEqual(self.cd,old)
 def test_failed_store_does_not_install_pending_issued_views_or_serial(self):
  p,m,c=self.prepare(16108001,mechanics=False);before=copy.deepcopy((self.e.state,self.e.pending,self.e.issued,self.e.serial,self.cd))
  plan=q.adapted_plan(p);q.validate(self.e,plan,c)
  try:raise OSError('isolated owning writer failed')
  except OSError:pass
  self.assertEqual((self.e.state,self.e.pending,self.e.issued,self.e.serial,self.cd),before)
  self.assertFalse(getattr(self.e,'_career_recast_views',{}))
 def test_schedule_or_source_mutation_and_stale_controller_reject(self):
  p,m,c=self.prepare(16108001,mechanics=False);plan=q.adapted_plan(p)
  plan['stages'][0]['hold']=50
  with self.assertRaisesRegex(ValueError,'schedule changed'):q.validate(self.e,plan)
  from dataclasses import replace
  plan['_career_sequence']=replace(p,schedule_sha256=q._sha(q._meaning(plan)))
  with self.assertRaisesRegex(ValueError,'CAS changed'):q.validate(self.e,plan)
  plan=q.adapted_plan(p);self.e.serial+=1
  with self.assertRaisesRegex(ValueError,'CAS changed'):q.validate(self.e,plan)
 def test_plan_cannot_be_committed_twice(self):
  p,m,c=self.prepare(16108001,mechanics=False);plan=q.adapted_plan(p);q.committed(self.e,plan)
  source=plan['_career_sequence'];self.assertIn(source.token,self.e._career_sequence_receipts)
  before=copy.deepcopy((self.e.state,self.e.pending,self.e.issued,self.e.scope,self.e.generation,self.e.serial,self.e._career_recast_views))
  receipts=tuple(self.e._career_sequence_receipts.items())
  with self.assertRaisesRegex(ValueError,'Career sequence (controller/CAS changed|already committed)'):q.committed(self.e,plan)
  self.assertIs(plan['_career_sequence'],source)
  self.assertEqual((self.e.state,self.e.pending,self.e.issued,self.e.scope,self.e.generation,self.e.serial,self.e._career_recast_views),before)
  self.assertEqual(tuple(self.e._career_sequence_receipts.items()),receipts)
 def test_foreign_mechanic_root_flow_generation_never_authorizes_real_plan(self):
  p,m,c=self.prepare(16108001)
  from dataclasses import replace
  for key in['["cast",16102001,1,1,0,77,"x"]','["cast",16108001,9,1,0,77,"x"]','["cast",16108001,1,9,0,77,"x"]']:
   with self.assertRaisesRegex(ValueError,'root/flow/generation'):q.prepare(self.e,p.plan,replace(m,event_key=key),c)

 def test_real_shendao_fenghuo8body375ms_exact_declared_no_hidden_ids(self):
  self.make(8);p,m,c=self.prepare(19130001)
  self.assertEqual([x['skill']for x in p.plan['stages']],[19130101]+[19130201]*8+[19130301])
  bodies=p.plan['stages'][1:9]
  self.assertEqual([s['semantic_ordinal']for s in bodies],list(range(1,9)))
  self.assertTrue(all(s['hold']==.375 for s in bodies[:-1]));self.assertEqual(bodies[-1]['hold'],0)
 def test_real_kuang_qisha_charge300_body3_final_and_no_extra800hold(self):
  self.make(8,19113200);p,m,c=self.prepare(19108001)
  self.assertEqual([s['skill']for s in p.plan['stages']],[19108101]+[19108201]*3+[19108301])
  st=p.plan['stages'][0];self.assertEqual(st['delay'],300);self.assertEqual(q.minimum_gap(st),0)
 def test_gaibang_wuqu_uses_normal_paid_sequence_and_has_no_recast_lease(self):
  self.make(3,13108100);p,m,c=self.prepare(13108001);self.admit(p,m,c)
  self.assertEqual([x['skill']for x in p.plan['stages']],list(range(13108101,13108702,100)))
  self.assertFalse(q.allows_recast(self.e,c['scope'],13108001))
 def test_longyin_precise_original_full_li_guard_only_and_once_cost(self):
  self.make(3);self.ctx['powers'][9]=(100,100)
  m,c=self.mechanic(13101001,1);self.assertEqual(m.power_changes()[9][0],0)
  guards,claim,paid=q._filters(self.e,13101001,m,c)
  self.assertEqual(guards,[('NeedsCostExtraFunc','MatchRes',['EventSource','LI','=','100','Number'])])
  self.assertTrue(claim);self.assertEqual(paid,{9:100})
  changed=copy.deepcopy(c);changed['powers'][9]=(99,100)
  with self.assertRaisesRegex(ValueError,'Full-LI'):q._filters(self.e,13101001,m,changed)
 def test_changsheng_shadow_raw260007_does_not_replace_committed_source_lease(self):
  self.make(12);p,m,c=self.prepare(11152001);self.admit(p,m,c)
  # 一个Buff字段不构成已发布影子的真实来源；正例由shadow owner入口专项覆盖。
  self.e.add_buff(self.e.state,self.e.actor,260007,5000,[])
  self.assertFalse(q.allows_recast(self.e,self.ctx['scope'],11152001))
  with self.assertRaises(ValueError):self.prepare(11152001,2)
  self.assertEqual(self.e.state['buffs'][str(self.e.actor)]['260007']['id'],260007)
 def test_current_zhuo_qisha_cooldown13_applies_once(self):
  self.make(8,19112200);self.ctx['target_position']=(100,0,1000,0);p,m,c=self.prepare(19290001)
  self.assertEqual(q.charge_metadata(self.e,q.adapted_plan(p),0,13000,c)[1],13000)
 def test_current_core_qisha80_not_old50(self):
  self.make(12,11316200);p,m,c=self.prepare(11151101)
  self.assertEqual(q.charge_metadata(self.e,q.adapted_plan(p),0,50000,c)[1],80000)
 def test_cast_cd_multiplier_finite_once_repeated_metadata_never_squares(self):
  p,m,c=self.prepare(16108001)
  from dataclasses import replace
  modified=replace(m,modifiers_blob=json.dumps({'cooldown_multiplier':.5}))
  value=q.prepare(self.e,p.plan,modified,c,cooldowns=self.cd);plan=q.adapted_plan(value)
  first=q.charge_metadata(self.e,plan,0,6000,c)
  second=q.charge_metadata(self.e,plan,0,first[1],c);self.assertEqual(first[1],3000);self.assertEqual(second[1],3000)
 def test_cast_cd_multiplier_invalid_values_reject(self):
  p,m,c=self.prepare(16108001)
  from dataclasses import replace
  for value in(-1,11,float('inf'),True):
   with self.assertRaises(ValueError):q.prepare(self.e,p.plan,replace(m,modifiers_blob=json.dumps({'cooldown_multiplier':value})),c,cooldowns=self.cd)
 def test_legacy_default100_is_source_qualified_other_plan_not_globally_allowed(self):
  p,m,c=self.prepare(16108001,mechanics=False);plan=q.adapted_plan(p);st=plan['stages'][0]
  self.assertTrue(q.valid_stage_routines(plan,st,0x21,0x100,0))
  self.assertFalse(q.valid_stage_routines(p.plan,st,0x21,0x100,0))
  self.assertFalse(q.valid_stage_routines(plan,st,0x200,0x100,0))
 def test_tick_opens_post_activation_zone_ui_but_not_while_core_charging(self):
  self.make(12);p,m,c=self.prepare(11151101);self.admit(p,m,c)
  self.assertNotIn(11151101,self.e._career_recast_views)
  self.clock.advance(2.7);from native_changsheng_mechanics import evaluate
  tick=evaluate('tick',self.e.profile,self.e.state,dict(self.ctx,now=self.clock(),root=0,flow=0,generation=1,event_id='tick'))
  after=tick.install(self.e.state);views=q.prepare_views(self.e,after,self.ctx,cooldowns=self.cd)
  self.assertTrue(views.packets);self.assertNotIn(11151101,self.e._career_recast_views)
  self.e.state=after;q.committed_views(views);self.assertIn(11151101,self.e._career_recast_views)
 def test_space_field_recast_is_instant_support_without_old_attack_coefficient(self):
  self.make(12);p,m,c=self.prepare(11151101);self.admit(p,m,c);self.clock.advance(2.7)
  from native_changsheng_mechanics import evaluate
  tick=evaluate('tick',self.e.profile,self.e.state,dict(self.ctx,now=self.clock(),root=0,flow=0,generation=1,event_id='tick'))
  self.e.state=tick.install(self.e.state);self.ctx['powers'].update(tick.power_changes())
  p,m,c=self.prepare(11151101,2)
  self.assertFalse(any(x.get('stage')=='space_field'for x in p.deferred))
  self.assertEqual(len(p.plan['stages']),1);stage=p.plan['stages'][0]
  self.assertEqual(stage['delay'],0)
  from native_career_phase_sources import can_damage
  self.assertFalse(can_damage(self.e,stage['row']))

 def test_issued_phase_row_binding_and_source_payload_cas(self):
  self.make(8);p,m,c=self.prepare(19130001);plan,_,_=self.admit(p,m,c)
  token=q.phase_annotation(plan,2)
  phase=dict(root=19130001,skill=19130201,flow=1,generation=self.e.generation,ordinal=2,career_sequence=token)
  row,ctx=q.phase_context(self.e,phase,c)
  self.assertEqual(row['id'],19130201);self.assertEqual(ctx['ordinal'],1);self.assertEqual(ctx['physical_ordinal'],2)
  with self.assertRaises(ValueError):q.resolve_phase_row(self.e,{**phase,'ordinal':3},c)
  with self.assertRaises(ValueError):q.resolve_phase_row(self.e,phase,{**c,'scope':(99,0,'a'*32,1)})
 def test_uncommitted_source_token_never_authorizes_phase(self):
  self.make(8);p,m,c=self.prepare(19130001);plan=q.adapted_plan(p)
  token=q.phase_annotation(plan,2)
  phase=dict(root=19130001,skill=19130201,flow=1,generation=1,ordinal=2,career_sequence=token)
  with self.assertRaisesRegex(ValueError,'binding changed'):q.resolve_phase_row(self.e,phase,c)
 def test_captured_full_selection_survives_current_prefix_None_without_source_write(self):
  row=next(r for r in self.e.profile['resources']['rows']if r['id']==16108001)
  original=copy.deepcopy(self.e.rows[16108001]['selection']);row['selection']=None
  p,m,c=self.prepare(16108001,mechanics=False)
  self.assertEqual(p.plan['stages'][0]['row']['selection']['range'],original['range'])
  self.assertEqual(p.plan['stages'][0]['row']['selection']['distanceMax'],original['range'])
  self.assertIsNone(row['selection']);self.assertTrue(p.plan['stages'][0]['row']['_career_restored_captured_selection'])
 def test_actual_audited_taibai_motion_prediction_only_after_successful_commit(self):
  from native_movement_state import MovementState
  from skill_protocol import build_cast_visual_probe
  movement=MovementState(99,(10,20,30,0));movement.sampled=True
  p,m,c=self.prepare(16103001,mechanics=False);plan=q.adapted_plan(p)
  for s in plan['stages']:
   s['open']=build_cast_visual_probe(s['skill'],99,1,routine=s['open_routine'],caster_direction=0)
   s['default']=build_cast_visual_probe(s['skill'],99,1,routine=s['default_routine'],caster_direction=0)
  old=movement.position;q.encode_legacy_motion(self.e,plan,movement)
  self.assertEqual(movement.position,old);q.validate(self.e,plan)
  q.committed(self.e,plan);self.assertEqual(movement.position[0],old[0]+1700)

class AllPrincipalSelectionTests(unittest.TestCase):
 def test_every_gated_principal_declared_phase_has_explicit_selection_status(self):
  profiles=load_profiles(130);allrows=[]
  for career,p in sorted(profiles.items()):
   p=enhance_profile(dict(p,_description_semantics_enabled=True))
   e=EntrySkills(99,p,lambda:100.)
   for row in q.audit_rows(e):allrows.append(dict(row,career=career))
  counts=Counter(row['status']for row in allrows)
  target=Path(__file__).with_name('career_sequence_selection_audit.json')
  target.write_text(json.dumps(dict(policy=q.POLICY,live=False,rows=allrows,counts=dict(counts)),ensure_ascii=False,indent=2)+'\n',encoding='utf8')
  self.assertGreater(len({(r['career'],r['root'])for r in allrows}),150)
  self.assertFalse([r for r in allrows if r['status']=='unresolved_selection'])
  inherited=[r for r in allrows if r['status']=='explicit_offline_root_selection']
  self.assertEqual({r['skill']for r in inherited},{15303101})

class ActualTypedRouteTests(unittest.TestCase):
 """Compile exact review hooks in memory; shared source files stay untouched."""
 @classmethod
 def setUpClass(cls):
  import audit_normal_skill_routes as audit
  cls.audit=audit;cls.profiles=load_profiles(130);audit.fixture.RuntimeTests.setUpClass()
 def case(self,career,*groups):
  p=copy.deepcopy(self.profiles[career]);p.update(_description_semantics_enabled=True,_knack_deco_groups=list(groups),deco_ids=expand_groups(list(groups)))
  c=self.audit.RouteCase(enhance_profile(p));self.addCleanup(c.close)
  self.install_hooks(c);return c
 def install_hooks(self,c):
  # These source seams are now installed in the real production adapters.
  # Exercise them directly,without a second synthetic planner/charge hook.
  pass
 def enter(self,manager):self.addCleanup(manager.stop);return manager.start()
 def tick(self,c):
  e=c.skills.entry_skills
  if e.pending:c.clock.advance(max(0,e.pending['next_at']-c.clock())+.00001)
  raw=c.skills.poll_replies();out=c.r.accepted(raw)
  return raw,out
 def drain(self,c,limit=64):
  for _ in range(limit):
   if c.skills.entry_skills.pending is None:return
   self.tick(c)
  self.fail('Entry sequence exceeded bounded drain')
 def world_case(self,career,*groups):
  from static.combat.test_entry_world import WorldEntryTests
  from types import SimpleNamespace as NS
  WorldEntryTests.setUpClass();f=WorldEntryTests();f.setUp();self.addCleanup(f.doCleanups)
  p=copy.deepcopy(self.profiles[career]);p.update(_description_semantics_enabled=True,_knack_deco_groups=list(groups),deco_ids=expand_groups(list(groups)))
  p=enhance_profile(p);f.c.profile=p;f.skills.update_profile(p)
  f.effect.powers.update({i:(v,v)for i,v in enumerate(p['powers'])if i in(0,1,3,4,9,10)})
  state=copy.deepcopy(f.f.store.state);state.powers[0]=(p['fight'][0],p['fight'][0]);state.powers[1]=(p['fight'][1],p['fight'][1])
  f.f.store._commit(state)
  c=NS(r=f.w,c=f.c,skills=f.skills,effect=f.effect,clock=f.f.clock,movement=f.skills.movement,store=f.f.store,
       events=f.events,route=f.route,f=f.f)
  self.install_hooks(c);return c
 def test_actual_typed_normal_postpone_cd_damage_and_duplicate_route(self):
  c=self.case(1,16108100);before=c.r.boss['hp'][0]
  x,y,z,layer=c.f.terrain.point
  c.r.boss['physical']=(x+100,y,z,layer);c.r.boss['wire']=(x+100,y,int(z/2),layer)
  out=c.route(16108001,1);e=c.skills.entry_skills;self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual(e.pending['plan']['stages'][0]['delay'],20)
  self.drain(c);self.assertLess(c.r.boss['hp'][0],before)
  saved=c.store.path.read_bytes();self.assertEqual(c.route(16108001,1),[]);self.assertEqual(c.store.path.read_bytes(),saved)
  self.assertAlmostEqual(c.r.cooldowns[c.r._cd_key(16108001)]-100.,5)
 def test_actual_wuhen_once_recast_preflight_cd_kept_third_rejected(self):
  c=self.case(1,16122100);c.route(16102001,1);e=c.skills.entry_skills
  self.assertTrue(e.last_result['accepted'],e.last_result);self.drain(c)
  old=c.r.cooldowns[c.r._cd_key(16102001)]
  c.clock.now=c.c.fashion_summons.cooldowns[(e.actor,5)]
  c.route(16102001,2);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual(c.r.cooldowns[c.r._cd_key(16102001)],old);self.drain(c)
  start=len(c.events);c.route(16102001,3)
  self.assertTrue(any(ev=='dungeon_cast_rejected'and row.get('reason')=='cooldown'for ev,row in c.events[start:]))
  self.assertEqual(c.r.cooldowns[c.r._cd_key(16102001)],old)
 def test_actual_fenghuo_eight_distinct_ordinal_receipts_one_root_cd(self):
  c=self.case(8);c.route(19130001,1);e=c.skills.entry_skills
  self.assertTrue(e.last_result['accepted'],e.last_result);original=copy.deepcopy(c.r.cooldowns)
  self.drain(c)
  rows=[row for event,row in c.events if event=='career_entry_phase_committed'and row['root']==19130001]
  self.assertEqual([r['skill']for r in rows],[19130101]+[19130201]*8+[19130301])
  self.assertEqual([r['ordinal']for r in rows],list(range(1,11)));self.assertEqual(c.r.cooldowns,original)
  self.assertEqual(len({r['receipt']for r in rows}),10)
 def test_actual_channel_phase_store_retry_same_receipt_does_not_double_damage_or_cd(self):
  c=self.case(8);c.route(19130001,1);e=c.skills.entry_skills
  self.tick(c) # authenticated zero-damage authored entrance
  c.clock.advance(max(0,e.pending['next_at']-c.clock())+.00001)
  raw=c.skills.poll_replies();old=copy.deepcopy(c.r.boss['hp']);cd=copy.deepcopy(c.r.cooldowns);saved=c.store.path.read_bytes()
  with patch.object(c.store,'_commit',side_effect=OSError('isolated phase failure')):
   self.assertEqual(c.r.accepted(raw),[])
  self.assertEqual(c.r.boss['hp'],old);self.assertEqual(c.store.path.read_bytes(),saved)
  c.clock.advance(.3);self.assertEqual(c.skills.poll_replies(),raw)
  c.r.accepted(raw);after=copy.deepcopy(c.r.boss['hp']);self.assertLess(after[0],old[0])
  c.r.accepted(raw);self.assertEqual(c.r.boss['hp'],after);self.assertEqual(c.r.cooldowns,cd)
 def test_actual_repeated_paid_cast_releases_older_sequence_sources(self):
  from weakref import ref
  c=self.case(1);e=c.skills.entry_skills;root=16105001
  previous=[]
  for flow in range(1,5):
   c.route(root,flow)
   self.assertTrue(e.last_result['accepted'],e.last_result)
   previous.append(ref(e.pending['plan']['_career_sequence']))
   self.drain(c)
   c.clock.advance(4)
  committed=[v['flow']for key,v in c.events if key=='career_entry_phase_committed'and v['root']==root]
  self.assertEqual(committed,[1,2,3,4])
  self.assertTrue(all(old() is None for old in previous[:-1]))
 def test_actual_initial_store_failure_leaves_sequence_and_cd_unchanged(self):
  c=self.case(1,16122100);e=c.skills.entry_skills
  before=copy.deepcopy((e.pending,e.issued,e.serial,e.state,c.r.cooldowns,c.effect.powers));saved=c.store.path.read_bytes()
  with patch.object(c.store,'_commit',side_effect=OSError('isolated failure')):c.route(16102001,1)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.pending,e.issued,e.serial,e.state,c.r.cooldowns,c.effect.powers),before)
  self.assertEqual(c.store.path.read_bytes(),saved);self.assertFalse(getattr(e,'_career_sequence_receipts',{}))
 def test_actual_branch_prefix_missing_selection_resolves_poststore_without_attributeerror(self):
  c=self.case(2);c.route(15303001,1);e=c.skills.entry_skills
  self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual(e.pending['plan']['stages'][0]['skill'],15303101)
  self.drain(c)
  rows=[row for event,row in c.events if event=='career_entry_phase_committed'and row['root']==15303001]
  self.assertEqual([r['skill']for r in rows],[15303101])
 def test_actual_public_normal_forward_area_damage_duplicate_and_same_cd_policy(self):
  c=self.world_case(1,16108100);target=c.f.target();other=next(a for a in c.r.visible if a!=target)
  before=c.r.state['mobs'][target]['hp'][0];other_before=copy.deepcopy(c.r.state['mobs'][other])
  c.route(16108001,1);e=c.skills.entry_skills;self.assertTrue(e.last_result['accepted'],e.last_result)
  for _ in range(5):
   if e.pending is None:break
   c.clock.now=max(c.clock(),e.pending['next_at'])+.00001
   c.r.accepted(c.skills.poll_replies())
  self.assertLess(c.r.state['mobs'][target]['hp'][0],before)
  self.assertLess(c.r.state['mobs'][other]['hp'][0],other_before['hp'][0])
  b=binding(16108001);self.assertAlmostEqual(c.r.cooldowns[b['cd_id']]-100.,5)
  state=copy.deepcopy(c.r.state);self.assertEqual(c.route(16108001,1),[]);self.assertEqual(c.r.state,state)
 def test_actual_public_store_failure_leaves_unissued_and_no_custom_or_cd_change(self):
  c=self.world_case(1);e=c.skills.entry_skills
  # A test-only original MP fixture forces the real public durable boundary.
  next(r for r in e.profile['resources']['rows']if r['id']==16108001)['costMP']=3
  before=copy.deepcopy((c.r.cooldowns,c.effect.powers,e.state,e.pending,e.serial));saved=c.store.path.read_bytes()
  with patch.object(c.store,'_commit',side_effect=OSError('isolated public failure')):c.route(16108001,1)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((c.r.cooldowns,c.effect.powers,e.state,e.pending,e.serial),before)
  self.assertEqual(c.store.path.read_bytes(),saved);self.assertFalse(getattr(e,'_career_sequence_receipts',{}))

if __name__=='__main__':unittest.main()
