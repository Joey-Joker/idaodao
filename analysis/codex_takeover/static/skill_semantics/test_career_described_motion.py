"""Three real C2S/paid Cast/DEFAULT routes,original ground and temporary Store."""
import copy,unittest
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as audit
from static.skill_semantics import test_career_sister_production as sister_fixture
from native_dungeon_packets import _cast_layout
import native_career_described_motion as described

class DescribedMotionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  audit.fixture.RuntimeTests.setUpClass();cls.profiles=audit.load_profiles(130);sister_fixture.ProductionTests.setUpClass()
 def ready(self,career,root):
  if career==11:
   fixture=sister_fixture.ProductionTests();self.addCleanup(fixture.doCleanups);f,e,service,tx,rx=fixture.ready()
  else:
   profile=copy.deepcopy(self.profiles[career]);profile['_description_semantics_enabled']=True
   f=audit.RouteCase(profile);self.addCleanup(f.close);e=f.skills.entry_skills
  f.r.boss['super_armor']=False
  x,y,z,layer=f.r.boss['physical'];f.f.terrain.point=(x-600,y,z,layer)
  if career==6:
   f.route(11015001,1400);self.assertTrue(e.last_result['accepted']);f.drain()
  f.route(root,1401);self.assertTrue(e.last_result['accepted'],e.last_result)
  return f,e
 def ground(self,career,root):
  f,e=self.ready(career,root);packets=[]
  for _ in range(80):
   ps=f.skills.poll_replies();packets.extend(f.r.accepted(ps))
   bridge=getattr(e,'_career_motion_bridge',None)
   rows=[]if bridge is None else[r for r in bridge.rows.values()if r['pending'].job.authority.root==root]
   if rows:return f,e,rows[0]['pending'],packets
   f.clock.advance(.05)
  self.fail('Real source DEFAULT did not reach scoped ground owner: '+repr([(k,v.get('reason'))for k,v in f.events[-5:]]))
 def answer(self,f,p):
  j=p.job;f.f.terrain.results[j.ticket]=dict(scene=j.authority.scope[2],points=[dict(**q,ok=True,physical_z=f.f.terrain.point[2],wire_z=10)for q in j.points])
 def finish(self,f,e,p,*,io=False):
  before=copy.deepcopy((e.state,f.store.state,f.r.boss,f.effect.powers));rng=f.r.rng.getstate();self.answer(f,p)
  if io:
   with patch.object(f.store,'_commit',side_effect=OSError('described motion Store IO')):self.assertEqual(f.r.accepted([p.raw]),[])
   self.assertEqual((e.state,f.store.state,f.r.boss,f.effect.powers),before);self.assertEqual(f.r.rng.getstate(),rng)
   self.assertFalse(e.authorize(p.raw).get('done'));f.clock.advance(.26)
   from native_career_phase_guard import poll
   self.assertEqual(poll(e),[p.raw])
  with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:out=f.r.accepted([p.raw]);self.assertEqual(saves.call_count,1)
  self.assertTrue(e.authorize(p.raw)['done']);self.assertFalse(e.state['status']['career_motion_issued']['arrival_verified'])
  self.assertEqual(f.store.state.travel['instance']['location'],before[1].travel['instance']['location'])
  return out
 def test_static_exact_original_two_flat_backsteps_and_ref1_source_are_preserved(self):
  rows=described.sources();self.assertEqual([v['length']for v in rows[described.CLEANSE]['events']],[-700,-200])
  self.assertEqual(rows[described.TALANG]['events'][0]['refPosType'],1)
  rows[described.CLEANSE]['events'][0]['height']=50;self.assertEqual(described.sources()[described.CLEANSE]['events'][0]['height'],0)
 def test_real_shaolin_behavior0_marker_remains_first_motion_occurs_only_on_second_original_stage(self):
  f,e,p,earlier=self.ground(6,described.ASH);a=p.job.authority
  self.assertEqual((a.ordinal,a.skill,a.behavior),(2,11008001,11008001));self.assertFalse(any(31 in _cast_layout(v)[3]for v in earlier if int.from_bytes(v[4:8],'big')==0x15f))
  first=[v for k,v in f.events if k=='career_entry_phase_committed'and v.get('root')==described.ASH]
  self.assertEqual([(v['ordinal'],v['skill'])for v in first],[(1,11008000)])
  plan=copy.deepcopy(e.pending['plan']);self.assertEqual(described.first_cast_ordinal(e,plan),2)
  plan['stages'][1]['row']['behaviorID']=0
  with self.assertRaises(ValueError):described.first_cast_ordinal(e,plan)
  out=self.finish(f,e,p);self.assertTrue(any(31 in _cast_layout(v)[3]for v in out if int.from_bytes(v[4:8],'big')==0x15f))
  # 当前寂灭是手动续段；一次输入只结算原入口/第一击，不自动发余下五击。
  for _ in range(3):
   if not e.pending:break
   f.drain()
  committed=[v['ordinal']for k,v in f.events if k=='career_entry_phase_committed'and v.get('root')==described.ASH]
  self.assertEqual(committed,[1,2]);self.assertIsNone(e.pending)
  later=[v for v in f.outputs if int.from_bytes(v[4:8],'big')==0x15f and 31 in _cast_layout(v)[3]]
  self.assertEqual(len(later),0)
 def test_real_shendao_current_15m_has_one_grounded31_and_original_damage(self):
  f,e,p,earlier=self.ground(8,described.TALANG);spec=described.ground_spec(p.job.authority,p.job.action)
  self.assertEqual(spec['signed_distance_cm'],1500);self.assertEqual(spec['original_distance_cm'],1300)
  self.assertEqual(p.job.points[-1]['x']-p.job.points[0]['x'],1500);hp=f.r.boss['hp']
  out=self.finish(f,e,p);moves=[v for v in out if int.from_bytes(v[4:8],'big')==0x15f and 31 in _cast_layout(v)[3]]
  self.assertEqual(len(moves),1);self.assertIn(37,_cast_layout(moves[0])[3]);self.assertLess(f.r.boss['hp'][0],hp[0])
 def test_real_xueyi_flat_signed_groups_become_one900cm_backward_path_without_fake_timing(self):
  f,e,p,earlier=self.ground(11,described.CLEANSE);spec=described.ground_spec(p.job.authority,p.job.action)
  self.assertEqual(spec['signed_distance_cm'],-900);self.assertFalse(spec['timing_recovered']);self.assertEqual(len(spec['original_timing']),2)
  self.assertEqual(p.job.points[-1]['x']-p.job.points[0]['x'],-900)
  out=self.finish(f,e,p);self.assertEqual(sum(_cast_layout(v)[3].count(31)for v in out if int.from_bytes(v[4:8],'big')==0x15f),1)
 def test_three_actual_sources_store_failure_replay_same_phase_not_additional_move(self):
  for career,root in((6,described.ASH),(8,described.TALANG),(11,described.CLEANSE)):
   f,e,p,earlier=self.ground(career,root);out=self.finish(f,e,p,io=True)
   self.assertEqual(sum(_cast_layout(v)[3].count(31)for v in out if int.from_bytes(v[4:8],'big')==0x15f),1)
   after=copy.deepcopy((e.state,f.store.state,f.r.boss,f.effect.powers));f.r.accepted([p.raw]);self.assertEqual((e.state,f.store.state,f.r.boss,f.effect.powers),after)
 def test_no_foreign_action_can_borrow_an_exact_described_source_exception(self):
  for career,root in((8,described.TALANG),(11,described.CLEANSE)):
   f,e,p,earlier=self.ground(career,root);forged=dict(p.job.action,source_root=999)
   with self.assertRaises(ValueError):described.ground_spec(p.job.authority,forged)
 def test_new_actual_cast_or_original_scene_reset_revokes_old_pending_move(self):
  for career,root,next_root in((6,described.ASH,11015001),(8,described.TALANG,19107001),(11,described.CLEANSE,11141018)):
   for change in('cast','scene'):
    f,e,p,earlier=self.ground(career,root);self.answer(f,p)
    if change=='cast':f.route(next_root,1402);self.assertTrue(e.last_result['accepted'],e.last_result)
    else:e.reset() # The actual Entry scene lifecycle revokes all old issued phases.
    before=copy.deepcopy((e.state,f.store.state,f.r.boss,f.effect.powers))
    with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:out=f.r.accepted([p.raw]);self.assertEqual(saves.call_count,0)
    self.assertEqual((e.state,f.store.state,f.r.boss,f.effect.powers),before)
    self.assertFalse(any(31 in _cast_layout(v)[3]for v in out if int.from_bytes(v[4:8],'big')==0x15f))
 def test_original_same_scene_respawn_revokes_old_real_pending_target_lifetime(self):
  f,e,p,earlier=self.ground(8,described.TALANG);self.answer(f,p);old=f.r.boss;f.r._retry();self.assertIsNot(f.r.boss,old)
  before=copy.deepcopy((e.state,f.store.state,f.r.boss,f.effect.powers))
  with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:out=f.r.accepted([p.raw]);self.assertEqual(saves.call_count,0)
  self.assertEqual((e.state,f.store.state,f.r.boss,f.effect.powers),before)
  self.assertFalse(any(31 in _cast_layout(v)[3]for v in out if int.from_bytes(v[4:8],'big')==0x15f))

if __name__=='__main__':unittest.main(verbosity=2)
