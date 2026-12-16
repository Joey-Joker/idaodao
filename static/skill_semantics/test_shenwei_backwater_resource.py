"""Real paid Shenwei casts and resource changes in original temporary Stores."""
import copy,unittest
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as fixture
from static.skill_semantics import audit_description_forms as audit

class BackwaterResourceTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();cls.profiles=fixture.load_profiles(130)
 def ready(self):
  p=copy.deepcopy(self.profiles[2]);p['_description_semantics_enabled']=True
  f=fixture.RouteCase(p);self.addCleanup(f.close);return f,f.r,f.skills.entry_skills
 def test_actual_backwater_suppresses_real_channel_gain_until_expiry(self):
  f,r,e=self.ready();audit.route(f,15311001,3900);self.assertTrue(e.last_result['accepted'],e.last_result);audit.pump(f,1)
  maximum=f.effect.powers[9][1];self.assertEqual(f.effect.powers[9],(maximum,maximum))
  audit.route(f,15303001,3901);self.assertTrue(e.last_result['accepted'],e.last_result);audit.pump(f,1)
  spent=f.effect.powers[9][0];self.assertLess(spent,maximum)
  before=r.boss['hp'][0];audit.route(f,15304001,3902);self.assertTrue(e.last_result['accepted'],e.last_result);audit.pump(f,5)
  self.assertLess(r.boss['hp'][0],before);self.assertEqual(f.effect.powers[9][0],spent)
  f.clock.now=e.state['career_semantics']['2']['statuses']['backwater']['until']+.01
  audit.route(f,15306001,3903);self.assertTrue(e.last_result['accepted'],e.last_result);audit.pump(f,1)
  self.assertGreater(f.effect.powers[9][0],spent)
  self.assertFalse(any(k=='career_description_phase_exception'for k,v in f.events))
 def test_backwater_failed_original_store_does_not_refill_or_install_lock(self):
  f,r,e=self.ready();maximum=f.effect.powers[9][1];f.effect.powers[9]=(maximum//2,maximum)
  before=copy.deepcopy((e.state,e.serial,e.generation,r.store.state,r.rng.getstate(),f.effect.powers));disk=r.store.path.read_bytes()
  with patch.object(r.store,'_commit',side_effect=OSError('isolated backwater Store failure')):audit.route(f,15311001,3910)
  self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,e.serial,e.generation,r.store.state,r.rng.getstate(),f.effect.powers),before)
  self.assertEqual(r.store.path.read_bytes(),disk)
  audit.route(f,15311001,3911);self.assertTrue(e.last_result['accepted'],e.last_result)
  self.assertEqual(f.effect.powers[9],(maximum,maximum))

if __name__=='__main__':unittest.main()
