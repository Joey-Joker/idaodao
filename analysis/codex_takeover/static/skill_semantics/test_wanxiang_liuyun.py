"""Real first/second inputs, four positive issued DEFAULTs and one Store each."""
import copy,unittest
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as fixture
from static.skill_semantics import audit_description_forms as audit
from native_wanxiang_liuyun import ROOT,VISUAL,NUMERIC,SECOND,project

class LiuyunTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();cls.profiles=fixture.load_profiles(130)
 def ready(self):
  p=copy.deepcopy(self.profiles[13]);p['_description_semantics_enabled']=True
  f=fixture.RouteCase(p);self.addCleanup(f.close);e=f.skills.entry_skills;f.effect.powers[9]=(0,100)
  return f,e
 def test_four_real_hits_quarter_second_twelve_ink_no_hidden_permission(self):
  f,e=self.ready();times=[];old=f.r.emit
  def emit(kind,**values):
   old(kind,**values)
   if kind=='dungeon_player_hit':times.append(f.clock())
  f.r.emit=emit;profile=copy.deepcopy(e.profile);audit.route(f,ROOT,2811);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual([s['skill']for s in e.pending['plan']['stages']],[VISUAL]*4)
  # Drive the actual exposed schedule deadlines exactly;50ms quantized
  # polling otherwise introduces real,expected scheduler jitter.
  for _ in range(20):
   if not e.pending:break
   f.clock.now=e.pending['next_at'];f.r.accepted(f.skills.poll_replies())
  self.assertEqual(len(times),4)
  for left,right in zip(times,times[1:]):self.assertAlmostEqual(right-left,.25,places=3)
  self.assertEqual(f.effect.powers[9],(12,100));self.assertEqual(e.profile,profile)
  self.assertNotIn(NUMERIC,e.profile['skills']);self.assertFalse(any(q.get('skill')==NUMERIC for q in e.issued.values()))
  self.assertFalse(any(a.get('kind')=='periodic_area_damage'for k,v in f.events if k.endswith('_committed')for a in v.get('unexecuted',())))
 def test_second_form_requires_second_real_input_preserves_cd_and_gains_twenty(self):
  f,e=self.ready();audit.route(f,ROOT,2812);audit.pump(f,2);cooldowns=copy.deepcopy(f.r.cooldowns);hp=f.r.boss['hp'][0]
  audit.route(f,ROOT,2813);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual([s['skill']for s in e.pending['plan']['stages']],[SECOND]);audit.pump(f,3)
  self.assertLess(f.r.boss['hp'][0],hp);self.assertEqual(f.effect.powers[9][0],32);self.assertEqual(f.r.cooldowns,cooldowns)
 def test_failed_first_damage_store_retries_only_same_actual_instant(self):
  f,e=self.ready();audit.route(f,ROOT,2814);raw=None
  for _ in range(30):
   values=f.skills.poll_replies()
   if any((e.authorize(q)or{}).get('kind')=='default'for q in values):raw=values;break
   f.r.accepted(values);f.clock.advance(.05)
  self.assertIsNotNone(raw);before=copy.deepcopy((e.state,e.serial,f.r.store.state,f.r.boss,f.r.rng.getstate(),f.effect.powers));disk=f.r.store.path.read_bytes()
  with patch.object(f.r.store,'_commit',side_effect=OSError('same original quarter-second Store failure')):self.assertEqual(f.r.accepted(raw),[])
  self.assertEqual((e.state,e.serial,f.r.store.state,f.r.boss,f.r.rng.getstate(),f.effect.powers),before);self.assertEqual(f.r.store.path.read_bytes(),disk)
  f.clock.advance(.31);retry=f.skills.poll_replies();self.assertEqual(retry,raw);self.assertTrue(f.r.accepted(retry));hp=f.r.boss['hp'];ink=f.effect.powers[9]
  f.r.accepted(retry);self.assertEqual((f.r.boss['hp'],f.effect.powers[9]),(hp,ink))
 def test_source_marker_tamper_and_new_input_cancel_tail(self):
  f,e=self.ready();audit.route(f,ROOT,2815);row=e.pending['plan']['stages'][0]['row'];bad=copy.deepcopy(row);bad['words'][25]+=1
  with self.assertRaises(ValueError):project(e,ROOT,bad)
  # Actual second-input branch cancels the remaining first-form schedule.
  audit.pump(f,.6);count=len([v for k,v in f.events if k=='dungeon_player_hit']);f.clock.advance(.8)
  audit.route(f,ROOT,2816);self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual([s['skill']for s in e.pending['plan']['stages']],[SECOND])
  audit.pump(f,3);hits=[v for k,v in f.events if k=='dungeon_player_hit'];self.assertEqual(len(hits),count+1)

if __name__=='__main__':unittest.main()
