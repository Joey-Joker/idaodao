"""Actual old row/event projections versus current pure owners; no live files."""
from pathlib import Path
from dataclasses import replace
import copy,sys,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from career_profiles import load_profiles
from native_knack_effects import expand_groups
from native_career_enhancements import enhance_profile
from native_entry_skills import EntrySkills
from native_career_mechanic_dispatch import Builder
import native_career_description_overrides as override
import native_knack_semantics as nk
import native_skill_event_modifiers as ev
from native_career_damage_modifiers import bind
from native_dungeon_damage import Combatant,CombatStats,POLICY,quote_player_attack
from static.skill_semantics.test_incoming_pre_hp_damage import node

ACTOR=0x10000034fa033;NPC=0x2000000000049
class OriginalSourceEntry(EntrySkills):
 def row(self,sid):
  # This fixture deliberately observes the retained pre-repair source so the
  # old/new comparison remains meaningful after production Entry is hooked.
  with patch.object(override,'project_effective_row',side_effect=lambda profile,row:copy.deepcopy(row)):
   return super().row(sid)

class DescriptionOverrideTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.profiles=load_profiles(130)
 def profile(self,career,gid,enabled=True):
  p=copy.deepcopy(self.profiles[career]);p['_knack_deco_groups']=[gid];p['deco_ids']=expand_groups([gid])
  if enabled:p['_description_semantics_enabled']=True
  return p
 def row(self,p,sid):return next(r for r in p['resources']['rows']if r['id']==sid)
 def event(self):
  p=self.profile(3,13102120);e=OriginalSourceEntry(ACTOR,enhance_profile(p),clock=lambda:100.)
  ctx=dict(scope=(ACTOR,10001,'source-override-fixture',0),root=13102101,phase=13102201,
   flow=7,generation=1,ordinal=1,event_id='actual-owned-test-phase',now=100.,target=NPC,
   target_is_player=False,target_is_boss=True,target_powers={i:(10000,10000)for i in range(15)},
   powers={i:(v,v)for i,v in enumerate(e.profile['powers'])},position=(0,0,0,0),
   distance=100,target_count=1,target_superarmor=False,battle=True,private=False,native_height=0,native_status={})
  ctx['powers'][0]=(1000,1000);state=e.fresh_state(ctx['scope'])
  event=ev.prepare(e,13102101,13102201,state,ctx,flow=7,generation=1,phase='actual-phase')
  return p,e,state,ctx,event
 def test_decoded_cd_conflicts_restore_exact_original_base_only(self):
  for career,gid,root,old_delta in((8,19112200,19290001,None),(12,11316200,11151101,-30000)):
   with self.subTest(group=gid):
    p=self.profile(career,gid);base=self.row(p,root);enhanced=enhance_profile(p);old=self.row(enhanced,root);before=copy.deepcopy(enhanced)
    if old_delta is None:self.assertEqual(old['cdLength'],13000)
    else:self.assertEqual(old['cdLength'],base['cdLength']+old_delta)
    new=override.project_effective_row(enhanced,old)
    self.assertEqual(new['cdLength'],base['cdLength']);self.assertEqual(new['words'],old['words']);self.assertEqual(new['selection'],old['selection'])
    self.assertEqual(enhanced,before);self.assertEqual(new,override.project_effective_row(enhanced,new))
 def test_conglong_wuqu_retains_original_cd_once_through_entry_and_projection(self):
  p=self.profile(10,11111024);base=self.row(p,11121001);self.assertEqual(base['cdLength'],68000)
  enhanced=enhance_profile(p);composed=self.row(enhanced,11121001);before=copy.deepcopy((p,enhanced))
  self.assertEqual(composed['cdLength'],65000)
  projected=override.project_effective_row(enhanced,composed)
  self.assertEqual(projected['cdLength'],65000);self.assertEqual(projected['words'],composed['words']);self.assertEqual(projected['selection'],composed['selection'])
  applied=[dict(row_id=11111024,field=64,operation=0,operand=-3000.)]
  self.assertEqual(projected['_knack_semantics']['applied'],applied);self.assertFalse(projected['_description_overrides']['suppressed'])
  self.assertEqual(override.project_effective_row(enhanced,projected),projected)
  entry=EntrySkills(ACTOR,enhanced,clock=lambda:100.)
  first=entry.row(11121001);second=entry.row(11121001)
  self.assertEqual(first['cdLength'],65000);self.assertEqual(first['_knack_semantics']['applied'],applied)
  self.assertFalse(first['_description_overrides']['suppressed']);self.assertEqual(second,first)
  self.assertEqual((p,enhanced),before)
 def test_shaolin_wusheng_wuqu_preserves_original_five_second_cd_and_gcd(self):
  p=self.profile(6,11013013);base=self.row(p,11013002);enhanced=enhance_profile(p);row=self.row(enhanced,11013002)
  self.assertEqual(row['cdLength'],base['cdLength']-5000)
  self.assertEqual(override.project_effective_row(enhanced,row),row)
  wire=override.wire_decorator_filter(p)
  self.assertTrue(wire['ready']);self.assertFalse(wire['removed'])
  self.assertEqual(wire['effective_ids'],expand_groups([11013013]))
  self.assertIn(11013014,wire['effective_ids'])
 def test_default_gate_does_not_change_old_rows_frames_or_wire(self):
  p=self.profile(8,19112200,enabled=False);old=self.row(enhance_profile(p),19290001)
  self.assertEqual(override.project_effective_row(p,old),old)
  wire=override.wire_decorator_filter(p);self.assertEqual(wire['effective_ids'],p['deco_ids']);self.assertTrue(wire['ready']);self.assertFalse(wire['removed'])
 def test_real_original_pishan_conditional20_event_removed_without_extra_crit(self):
  p,e,state,ctx,event=self.event();self.assertAlmostEqual(event.crit_add,.2);self.assertTrue(event.complete)
  before=copy.deepcopy((e.profile,state,ctx));filtered=override.filter_event_modifiers(e.profile,13102101,event)
  self.assertEqual(filtered.crit_add,0);self.assertFalse(filtered.operands);self.assertTrue(filtered.complete)
  b=Builder(e.profile,state,ctx);b.add('before_damage');mods=b.finish().modifiers
  self.assertEqual(mods.get('crit_add',0),0)
  math=bind(mods,actor=ACTOR,target=NPC,root=13102101,skill=13102201,scope=ctx['scope'],flow=7,generation=1,phase='actual-phase')
  caster=Combatant(ACTOR,'player',1000,1000,level=130,stats=CombatStats(crit_rate=.1),
   skill_catalog=dict(nodes={'13102201':node(100)}))
  target=Combatant(NPC,'npc',10000,10000,level=130,position=(100,0,0,0))
  q=quote_player_attack(13102201,caster,target,policy=POLICY,rng=lambda:.5,
   event_modifiers=filtered,career_modifiers=math)
  self.assertAlmostEqual(q['hits'][0]['crit_chance'],.1)
  self.assertEqual((e.profile,state,ctx),before)
  self.assertEqual(override.filter_event_modifiers(e.profile,13102101,filtered),filtered)
 def test_removed_crit_ignores_obsolete_target_life_and_rage_predicates(self):
  p,e,state,ctx,event=self.event();ctx['target_powers']={0:(100,10000)}
  old=ev.prepare(e,13102101,13102201,state,ctx,flow=7,generation=1,phase='actual-phase')
  self.assertFalse(old.complete) # old unused Rage predicate has no snapshot
  filtered=override.filter_event_modifiers(e.profile,13102101,old)
  self.assertTrue(filtered.complete);self.assertEqual(filtered.crit_add,0)
  b=Builder(e.profile,state,ctx);b.add('before_damage')
  self.assertEqual(b.finish().modifiers.get('crit_add',0),0)
  foreign=ev.Diagnostic('unimplemented_condition',15305300,0,-1,'unrelated source')
  with_other=replace(old,diagnostics=old.diagnostics+(foreign,))
  self.assertIn(foreign,override.filter_event_modifiers(e.profile,13102101,with_other).diagnostics)
 def test_actual_sourced_precast_frames_are_excluded_without_touching_base(self):
  p,e,state,ctx,event=self.event();row=e.row(13102201);base=dict(index=999,conditions=[],operations=[])
  row['functions']['PreCastFunc']['frames'].append(base)
  out=override.project_effective_row(e.profile,row)
  self.assertEqual(out['functions']['PreCastFunc']['frames'],[base])
  self.assertEqual(out,override.project_effective_row(e.profile,out))
  self.assertEqual(e.profile['deco_ids'],expand_groups([13102120]))
 def test_kuang_mixed_reading_replaced_but_original_behavior_callback_retained(self):
  p=self.profile(8,19113200);e=OriginalSourceEntry(ACTOR,enhance_profile(p),clock=lambda:100.)
  body=e.row(19108201);charge=e.row(19108101)
  b=override.project_effective_row(e.profile,body);c=override.project_effective_row(e.profile,charge)
  oldbody=[op for f in body['functions']['PreCastFunc']['frames']for op in f['operations']if op['operation_name']=='ModifyEventSkill']
  self.assertTrue(any(op['arguments'][0]['value']=='ReadingTime'and op['arguments'][2]['value']=='1000'for op in oldbody))
  self.assertFalse(any(f.get('_knack_source',{}).get('row_id')==19113201 for f in b['functions']['PreCastFunc']['frames']))
  behavior=[op for f in c['functions']['PreCastFunc']['frames']for op in f['operations']if op['operation_name']=='ChangeSkillBehavior']
  self.assertTrue(any(op['arguments'][0]['value']=='19108401'for op in behavior))
 def test_production_entry_row_uses_current_contract_before_planning(self):
  p=self.profile(3,13102120);e=EntrySkills(ACTOR,enhance_profile(p),clock=lambda:100.)
  self.assertFalse(any(f.get('_knack_source',{}).get('row_id')==13102121
   for f in e.row(13102201)['functions']['PreCastFunc']['frames']))
  p=self.profile(8,19112200);e=EntrySkills(ACTOR,enhance_profile(p),clock=lambda:100.)
  self.assertEqual(e.row(19290001)['cdLength'],self.row(p,19290001)['cdLength'])
 def test_unlearned_root_cannot_borrow_selected_group_override_authority(self):
  p=self.profile(10,11111024);p['skills']=[sid for sid in p['skills']if sid!=11121001]
  wire=override.wire_decorator_filter(p)
  self.assertEqual(wire['effective_ids'],p['deco_ids']);self.assertFalse(wire['removed'])
 def test_changed_guard_or_selected_source_annotation_is_rejected(self):
  p,e,state,ctx,event=self.event();row=e.row(13102201);frames=row['functions']['PreCastFunc']['frames']
  frame=next(f for f in frames if f.get('_knack_source'))
  frame['conditions'][0]['arguments'][2]['value']='999999'
  with self.assertRaisesRegex(ValueError,'guards/operations changed'):override.project_effective_row(e.profile,row)
  row=e.row(13102201);row['functions']['PreCastFunc']['frames'][0]['_knack_source']['group_id']=13103020
  with self.assertRaisesRegex(ValueError,'field/group changed'):override.project_effective_row(e.profile,row)
 def test_source_scalar_filter_requires_exact_legacy_operand(self):
  p=self.profile(12,11316200);r=self.row(p,11151101)
  good=dict(row_id=11316200,group_id=11316200,field=64,operation='add',value=-30000)
  other=dict(row_id=11316200,group_id=11316200,field=5,operation='multiply',value=1.3)
  result=override.filter_scalar_operations(p,r,[good,other]);self.assertEqual(result['operations'],[other]);self.assertEqual(len(result['suppressed']),1)
  self.assertEqual(result['suppressed'][0]['operation'],good)
  with self.assertRaisesRegex(ValueError,'operand differs'):override.filter_scalar_operations(p,r,[dict(good,value=-5000)])
  with self.assertRaisesRegex(ValueError,'operand differs'):override.filter_scalar_operations(p,r,[dict(good,operation='replace')])
  with self.assertRaisesRegex(ValueError,'selected source group changed'):override.filter_scalar_operations(p,r,[dict(good,group_id=11111024)])
 def test_conglong_wuqu_scalar_filter_preserves_cd_and_other_fields(self):
  p=self.profile(10,11111024);r=self.row(p,11121001)
  good=dict(row_id=11111024,group_id=11111024,field=64,operation='add',value=-3000)
  other=dict(row_id=11111024,group_id=11111024,field=5,operation='multiply',value=1.3)
  unselected=dict(row_id=11316200,group_id=11316200,field=64,operation='add',value=-30000)
  operations=[good,other,unselected];before=copy.deepcopy((p,r,operations))
  result=override.filter_scalar_operations(p,r,operations)
  self.assertEqual(result['operations'],operations);self.assertFalse(result['suppressed'])
  self.assertEqual(override.filter_scalar_operations(p,r,result['operations']),result)
  self.assertEqual((p,r,operations),before)
 def test_unknown_field72_payload_stays_unknown_and_wire_requires_current_owner(self):
  p=self.profile(8,19108200);before=copy.deepcopy(p);wire=override.wire_decorator_filter(p)
  self.assertFalse(wire['ready']);self.assertFalse(wire['field72_parsed']);self.assertEqual(wire['effective_ids'],[])
  self.assertEqual(wire['removed'][0]['whole_physical_row_fields'],[72]);self.assertEqual(wire['removed'][0]['field72_payload'],'UNCAPTURED_NOT_PARSED')
  approved=override.wire_decorator_filter(p,implemented_owners=wire['required_owners'])
  self.assertTrue(approved['ready']);self.assertEqual(p,before)
 def test_mixed_field_wire_row_does_not_hide_loss_of_original_behavior(self):
  p=self.profile(8,19113200);wire=override.wire_decorator_filter(p,implemented_owners=['shendao.kuang_qisha_current'])
  self.assertFalse(wire['ready']);self.assertIn('restore_original_field:19113202:68',wire['missing_owners'])
  row=next(r for r in wire['removed']if r['row_id']==19113202)
  self.assertEqual(row['whole_physical_row_fields'],[72,68]);self.assertEqual(row['collateral_fields'],[68])
  self.assertEqual(row['legacy_frames'][0]['frame']['operations'][0]['operation_name'],'ChangeSkillBehavior')
  self.assertEqual(row['legacy_frames'][0]['frame']['operations'][0]['arguments'][0]['value'],'19108401')
 def test_conglong_wuqu_wire_candidate_requires_original_field64_owner(self):
  p=self.profile(10,11111024);before=copy.deepcopy(p)
  wire=override.wire_decorator_filter(p,implemented_owners=['conglong.pulao_wuqu_current'])
  self.assertFalse(wire['ready']);self.assertEqual(wire['missing_owners'],['restore_original_field:11111024:64'])
  row=wire['removed'][0]
  self.assertEqual(row['row_id'],11111024);self.assertEqual(row['whole_physical_row_fields'],[64])
  self.assertEqual(row['suppressed_fields'],[]);self.assertEqual(row['collateral_fields'],[64]);self.assertEqual(row['legacy_cd'],-3000.)
  approved=override.wire_decorator_filter(p,implemented_owners=wire['required_owners'])
  self.assertTrue(approved['ready']);self.assertEqual(approved['effective_ids'],[])
  self.assertEqual(wire['original_ids'],p['deco_ids']);self.assertFalse(wire['selection_changed']);self.assertEqual(p,before)
 def test_unrelated_decorators_and_foreign_row_group_are_preserved(self):
  p=self.profile(3,13102120);p['deco_ids'].append(123456)
  wire=override.wire_decorator_filter(p);self.assertEqual(wire['effective_ids'],[123456])
  p,e,state,ctx,event=self.event();row=e.row(13102201);row['group_at8']=13101001
  self.assertEqual(override.project_effective_row(e.profile,row),row)
 def test_incomplete_selection_foreign_career_and_definition_drift_rejected(self):
  p=self.profile(3,13102120);p['deco_ids'].remove(13102121)
  with self.assertRaisesRegex(ValueError,'not physically committed'):override.wire_decorator_filter(p)
  p=self.profile(3,13102120);p['id']=8
  with self.assertRaisesRegex(ValueError,'career changed'):override.wire_decorator_filter(p)
  p=self.profile(3,13102120);data=copy.deepcopy(nk.resources());data['catalog']['definitions']['13102121']['fields'].append(4)
  with patch('native_knack_semantics.resources',return_value=data):
   with self.assertRaisesRegex(ValueError,'source/fields/frame guard changed'):override.wire_decorator_filter(p)
 def test_forged_event_operand_cannot_subtract_some_other_crit(self):
  p,e,state,ctx,event=self.event();op=event.operands[0]
  forged=replace(event,operands=(replace(op,value='.5'),))
  with self.assertRaisesRegex(ValueError,'operand differs'):override.filter_event_modifiers(e.profile,13102101,forged)
 def test_projected_row_requires_owned_recomposition_for_selection_or_gate_change(self):
  p=self.profile(10,11111024);ep=enhance_profile(p);new=override.project_effective_row(ep,self.row(ep,11121001))
  changed=copy.deepcopy(ep);changed['_description_semantics_enabled']=False
  with self.assertRaisesRegex(ValueError,'recomposition'):override.project_effective_row(changed,new)
 def test_wire_candidate_is_detached_and_cannot_mutate_cached_required_owners(self):
  p=self.profile(8,19113200);before=override.wire_decorator_filter(p)
  mutated=override.wire_decorator_filter(p)
  mutated['removed'][0]['required_owners'].clear();mutated['removed'][0]['source_rows'].clear()
  mutated['removed'][0]['current_contract']['szKnackTips']='forged'
  self.assertEqual(override.wire_decorator_filter(p),before)
 def test_description_groups_have_exact_source_guarded_candidates(self):
  from static.skill_semantics.build_description_override_evidence import SPEC
  total=0
  for career,root,gid,owner,policy in SPEC:
   with self.subTest(group=gid):
    p=self.profile(career,gid);before=copy.deepcopy(p);wire=override.wire_decorator_filter(p)
    self.assertFalse(wire['ready']);self.assertIn(owner,wire['required_owners'])
    expected=set(expand_groups([gid]))
    self.assertEqual({a['row_id']for a in wire['removed']},expected)
    self.assertEqual(p,before);total+=len(wire['removed'])
  self.assertEqual(total,28)

if __name__=='__main__':unittest.main(verbosity=2)
