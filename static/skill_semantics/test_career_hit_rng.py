"""Actual Yihua primary procs share one original atomic Store/RNG stream."""
from pathlib import Path
import copy,sys,unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.combat import audit_normal_skill_routes as audit
from native_knack_effects import expand_groups
from native_career_enhancements import enhance_profile


class ActualHitRngTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):audit.fixture.RuntimeTests.setUpClass();cls.base=audit.load_profiles(130)[9]
 def case(self):
  p=copy.deepcopy(self.base);p.update(_description_semantics_enabled=True,
   _knack_deco_groups=[20009020],deco_ids=expand_groups([20009020]))
  f=audit.RouteCase(enhance_profile(p));self.addCleanup(f.close)
  f.r.rng.seed(4);f.effect.powers[9]=(20,100);return f,f.skills.entry_skills
 def phase(self,f,e):
  for _ in range(8):
   if e.pending:f.clock.advance(max(0,e.pending['next_at']-f.clock())+.001)
   packets=f.skills.poll_replies()
   if any(e.authorize(p)and e.authorize(p)['kind']=='default'for p in packets):return packets
   f.r.accepted(packets)
  self.fail('No actual DEFAULT')
 def assert_receipts(self,f,e):
  rows={v['feature']:v for v in e.state['status']['career_hit_rng'].values()}
  self.assertEqual(set(rows),{'huasha.qisha','mingyu.absorb'})
  self.assertNotEqual(rows['huasha.qisha']['token'],rows['mingyu.absorb']['token'])
  self.assertNotEqual(rows['huasha.qisha']['roll'],rows['mingyu.absorb']['roll'])
  self.assertEqual(rows['huasha.qisha']['original_rng_after'],rows['mingyu.absorb']['original_rng_before'])
  count=e.state['career_semantics']['9']['counters'].get('mingyu',{}).get('layers',0)
  self.assertEqual(count,int(rows['mingyu.absorb']['roll']<.2))
 def test_positive_real_hit_independent_procs_and_single_current_yuling_grant(self):
  f,e=self.case();f.route(20002001,921)
  self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(f.effect.powers[9],(30,100))
  packets=self.phase(f,e);f.r.accepted(packets);self.assert_receipts(f,e)
  saved=copy.deepcopy((e.state,f.r.rng.getstate(),f.store.state,f.effect.powers))
  f.r.accepted(packets);self.assertEqual((e.state,f.r.rng.getstate(),f.store.state,f.effect.powers),saved)
 def test_store_failure_never_consumes_proc_roll_or_grants_layer_then_same_raw_retries_once(self):
  f,e=self.case();f.route(20002001,922);packets=self.phase(f,e)
  saved=copy.deepcopy((e.state,f.r.rng.getstate(),f.store.state,f.effect.powers));disk=f.store.path.read_bytes()
  with patch.object(f.store,'_commit',side_effect=OSError('isolated proc Store failure')):
   self.assertEqual(f.r.accepted(packets),[])
  self.assertEqual((e.state,f.r.rng.getstate(),f.store.state,f.effect.powers),saved)
  self.assertEqual(f.store.path.read_bytes(),disk)
  f.clock.advance(.3);self.assertEqual(f.skills.poll_replies(),packets)
  f.r.accepted(packets);self.assert_receipts(f,e)


if __name__=='__main__':unittest.main()
