"""Actual normal attacks/two-input utility/conditions/temporary Store paths."""
import copy,unittest
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as fixture
from static.skill_semantics import audit_description_forms as audit
from native_knack_effects import expand_groups
from native_career_target_conditions import values,restrictions,npc_speed,KEY,amplify

class TargetConditionTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();cls.profiles=fixture.load_profiles(130)
 def ready(self,career,group=None):
  p=copy.deepcopy(self.profiles[career]);p['_description_semantics_enabled']=True
  if group:p['_knack_deco_groups']=[group];p['deco_ids']=expand_groups([group])
  f=fixture.RouteCase(p);self.addCleanup(f.close);return f,f.r,f.skills.entry_skills
 def jianghu(self,group=None):
  f,r,e=self.ready(3,group);hp=r.boss['hp'];dp=r.boss['dingli'];audit.route(f,13112001,2951);audit.pump(f,1)
  self.assertEqual((r.boss['hp'],r.boss['dingli']),(hp,dp));f.clock.advance(1);cd=copy.deepcopy(r.cooldowns)
  audit.route(f,13112001,2952);audit.pump(f,2)
  self.assertEqual(r.boss['hp'],hp);self.assertEqual(r.boss['dingli'],(dp[0]-50,dp[1]));self.assertEqual(r.cooldowns,cd)
  return f,r,e
 def test_jianghu_spray_fifty_dingli_and_four_layers_without_target_vulnerability(self):
  f,r,e=self.jianghu(13112200);self.assertEqual(values(e,r.boss['actor']),{})
  self.assertEqual(e.state['career_semantics']['3']['statuses']['zuiyi']['layers'],6)
  hp=r.boss['hp'];dp=r.boss['dingli'];audit.route(f,13112001,2952);self.assertEqual((r.boss['hp'],r.boss['dingli']),(hp,dp))
 def test_actual_following_attack_gets_twelve_percent_once_from_the_caster(self):
  import native_career_phase_bridge as phase
  for group,expected in ((None,1),(13112200,1.12)):
   f,r,e=self.jianghu(group);r.rng.seed(17);seen=[];original=phase.quote_player
   def capture(p,*args,**kwargs):
    result=original(p,*args,**kwargs);seen.append(p.math.damage_factor);return result
   with patch.object(phase,'quote_player',side_effect=capture):
    audit.route(f,13121001,2953);audit.pump(f,5)
   self.assertEqual(seen,[expected])
 def test_taibai_true_hit_slows_real_npc_speed_and_expires(self):
  f,r,e=self.ready(1);audit.route(f,16109001,2954);audit.pump(f,1);actor=r.boss['actor']
  self.assertEqual(npc_speed(r,e,actor,300),210);self.assertTrue(restrictions(e,actor)['deny_qinggong']);self.assertTrue(restrictions(e,actor)['deny_control_output'])
  f.clock.advance(3);self.assertEqual(npc_speed(r,e,actor,300),300);self.assertFalse(restrictions(e,actor)['deny_qinggong'])
 def test_changsheng_true_second_form_only_four_second_disorder(self):
  f,r,e=self.ready(12,11311300);actor=r.boss['actor'];audit.route(f,11151401,2955);audit.pump(f,1)
  self.assertFalse(restrictions(e,actor)['deny_qinggong']);f.clock.advance(1);audit.route(f,11151401,2956);audit.pump(f,1)
  self.assertTrue(restrictions(e,actor)['deny_qinggong']);rows=e.state['status'][KEY];self.assertEqual(len(rows),1)
  until=next(iter(rows.values()))['until'];f.clock.now=until;self.assertFalse(restrictions(e,actor)['deny_qinggong'])
 def test_actual_target_profile_or_spawn_change_drops_old_condition(self):
  f,r,e=self.ready(1);audit.route(f,16109001,2954);audit.pump(f,1);actor=r.boss['actor'];self.assertTrue(values(e,actor))
  e.profile['_knack_deco_groups']=[16112200];e.profile['deco_ids']=expand_groups([16112200]);self.assertFalse(values(e,actor))
  f,r,e=self.ready(1);audit.route(f,16109001,2954);audit.pump(f,1);actor=r.boss['actor'];self.assertTrue(values(e,actor));r.boss=copy.deepcopy(r.boss);self.assertFalse(values(e,actor))
 def test_same_utility_phase_save_failure_does_not_commit_dingli_or_debuff(self):
  f,r,e=self.ready(3,13112200);audit.route(f,13112001,2957);audit.pump(f,1);f.clock.advance(1);audit.route(f,13112001,2958)
  raw=None
  for _ in range(80):
   ps=f.skills.poll_replies()
   if any((e.authorize(q)or{}).get('kind')=='default'for q in ps):raw=ps;break
   r.accepted(ps);f.clock.advance(.05)
  self.assertIsNotNone(raw);before=copy.deepcopy((e.state,r.boss,r.store.state,r.rng.getstate()));disk=r.store.path.read_bytes()
  with patch.object(r.store,'_commit',side_effect=OSError('isolated utility phase failure')):self.assertEqual(r.accepted(raw),[])
  self.assertEqual((e.state,r.boss,r.store.state,r.rng.getstate()),before);self.assertEqual(r.store.path.read_bytes(),disk)
  f.clock.advance(.31);retry=f.skills.poll_replies();self.assertEqual(retry,raw);self.assertTrue(r.accepted(retry));self.assertEqual(e.state['career_semantics']['3']['statuses']['jiujin']['layers'],6)

if __name__=='__main__':unittest.main()
