"""Pure source and actual issued Entry/tempStore tests;no game startup."""
import copy,unittest
from dataclasses import replace
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as fixture
from native_knack_effects import expand_groups
import native_wanxiang_missing_source as source

class WanxiangSourceTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();cls.profiles=fixture.load_profiles(130)
 def ready(self,group=None):
  p=copy.deepcopy(self.profiles[13]);p['_description_semantics_enabled']=True
  if group:p['_knack_deco_groups']=[group];p['deco_ids']=expand_groups([group])
  f=fixture.RouteCase(p);self.addCleanup(f.close);return f,f.r,f.skills.entry_skills
 def answer_ground(self,f,e):
  bridge=getattr(e,'_career_motion_bridge',None)
  if bridge is None:return False
  answered=False
  for row in bridge.rows.values():
   j=row['pending'].job
   if row['prepared']is not None:continue
   f.f.terrain.results[j.ticket]=dict(scene=j.authority.scope[2],points=[dict(**q,ok=True,physical_z=j.begin['physical_position'][2],wire_z=j.begin['position'][2])for q in j.points]);answered=True
  return answered
 def pump(self,f,e,*,before_store=False):
  for _ in range(100):
   self.answer_ground(f,e);raw=f.skills.poll_replies()
   bridge=getattr(e,'_career_motion_bridge',None)
   if before_store and raw and bridge is not None and any(row['prepared']is not None for row in bridge.rows.values()):return raw
   f.r.accepted(raw)
   if any(k=='dungeon_player_hit'for k,v in f.events):return raw
   f.clock.advance(.02)
  self.fail('Original phase did not reach ground-ready damage: '+str([(k,v)for k,v in f.events if 'reject'in k or'fail'in k][-6:]))
 def test_numeric_projection_keeps_each_root_schedule_selection_and_current_donor_raw(self):
  for root in source.ROOTS:
   f,r,e=self.ready();row=e.stage_row(root,root);before=copy.deepcopy((e.state,e.profile,e.serial,e.generation,r.store.state));new=source.project(e,root,row)
   self.assertEqual(new['words'][24:29],source._current(e,source.DONOR)['words'][24:29]);self.assertEqual(new['id'],root);self.assertEqual(new['selection'],row['selection']);self.assertEqual(new['behaviorID'],row['behaviorID']);self.assertFalse(new[source.MARKER]['original_callback_restored']);self.assertFalse(new[source.MARKER]['donor_decorators_copied']);self.assertEqual(source.project(e,root,new),new);self.assertTrue(source.selected_only(e,dict(root=root,skill=root),new));self.assertEqual((e.state,e.profile,e.serial,e.generation,r.store.state),before)
 def test_selected_donor_modifier_never_copies_to_requested_root(self):
  f,r,e=self.ready();e.profile['deco_ids']=[11412100];old=copy.deepcopy(e.profile);row=source.project(e,source.ROOTS[0],e.row(source.ROOTS[0]));self.assertEqual(row['words'][24:29],source._current(e,source.DONOR)['words'][24:29]);self.assertEqual(e.profile,old)
 def test_recovered_original_callback_or_positive_fields_win_and_invalid_source_rejects(self):
  f,r,e=self.ready();root=source.ROOTS[0];row=e.row(root);raw=source._current(e,root)
  raw['logicFunction']='0x12345678';self.assertEqual(source.project(e,root,row),row);raw['logicFunction']='0x0'
  raw['subSkills']={'values':[11160304]};self.assertEqual(source.project(e,root,row),row);raw['subSkills']={'values':[]}
  e.profile['skills']=[s for s in e.profile['skills']if s!=source.DONOR]
  with self.assertRaises(ValueError):source.project(e,root,row)
 def test_production_original_root_primary_positive_no_hidden_permission(self):
  for root in source.ROOTS:
   f,r,e=self.ready();before=copy.deepcopy(e.profile);f.route(root,2211)
   self.assertTrue(e.last_result['accepted'],e.last_result);self.assertIsNotNone(e.pending);stage=e.pending['plan']['stages'][0];self.assertEqual(stage['skill'],root);self.assertIn(source.MARKER,stage['row']);self.pump(f,e)
   hits=[v for k,v in f.events if k=='dungeon_player_hit'];self.assertTrue(hits);self.assertTrue(any(v['damage']>0 for v in hits));self.assertEqual(e.profile,before)
 def test_original_phase_store_failure_no_hp_rng_or_double_consume(self):
  f,r,e=self.ready();f.route(source.ROOTS[0],2212);raw=self.pump(f,e,before_store=True);before=copy.deepcopy((r.boss,r.rng.getstate(),e.state,e.serial,f.effect.powers));disk=r.store.path.read_bytes()
  with patch.object(r.store,'_commit',side_effect=OSError('isolated Wanxiang primary Store failure')):self.assertEqual(r.accepted(raw),[])
  self.assertEqual((r.boss,r.rng.getstate(),e.state,e.serial,f.effect.powers),before);self.assertEqual(r.store.path.read_bytes(),disk)
  f.clock.advance(.31);retry=f.skills.poll_replies();self.assertEqual(retry,raw);r.accepted(retry);installed=copy.deepcopy((r.boss,f.effect.powers));r.accepted(retry);self.assertEqual((r.boss,f.effect.powers),installed)
 def test_ground_path_requires_exact_actual_paid_source_root_phase_and_cast_action(self):
  f,r,e=self.ready();f.route(11163501,2213);self.pump(f,e,before_store=True)
  row=next(iter(e._career_motion_bridge.rows.values()));a=row['pending'].job.authority;action=row['pending'].job.action
  self.assertTrue(source.described_ground_path(a,action))
  for field,value in(('root',11160301),('skill',11163601),('ordinal',2),('kind','cast')):
   self.assertFalse(source.described_ground_path(replace(a,**{field:value}),action))
  for field,value in(('distance_cm',1501),('source_root',11160301),('mode','backstep'),('kind','retreat')):
   self.assertFalse(source.described_ground_path(a,dict(action,**{field:value})))
  self.assertFalse(source.described_ground_path(a,dict(action,unsealed_extra=True)))
  plan=dict(a.cast_plan);plan.pop('_career_cast');self.assertFalse(source.described_ground_path(replace(a,cast_plan=plan),action))
 def test_ground_path_rejects_stale_profile_source_and_does_not_claim_arrival(self):
  f,r,e=self.ready();f.route(11163501,2214);self.pump(f,e,before_store=True)
  row=next(iter(e._career_motion_bridge.rows.values()));a=row['pending'].job.authority;action=row['pending'].job.action
  old=e.profile;changed=copy.deepcopy(old);changed['level']+=1;e.profile=changed
  self.assertFalse(source.described_ground_path(a,action));e.profile=old
  pose=f.movement.position;native=f.f.terrain.point;raw=[row['prepared'].raw];r.accepted(raw)
  self.assertEqual(f.movement.position,pose);self.assertEqual(f.f.terrain.point,native);self.assertFalse(e.state['status']['career_motion_issued']['arrival_verified'])

if __name__=='__main__':unittest.main()
