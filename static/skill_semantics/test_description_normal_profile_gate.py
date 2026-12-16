"""Normal role composition reaches all fourteen adapters without fixture flags."""
import copy,unittest
from unittest.mock import patch
from types import SimpleNamespace
from career_profiles import load_profiles
from native_growth_profile import compose_profile
from native_entry_skills import EntrySkills
import native_career_description_gate as gate

class NormalProfileGateTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.profiles=load_profiles(130)
 def state(self):return SimpleNamespace(cultivation={},shenbing={'rows':{},'qls_enabled':0,'last_toggle':0},equipped=[])
 def test_disabled_release_preserves_ordinary_profile_and_explicit_test_flags(self):
  self.assertIs(type(gate.ENABLED),bool);p=copy.deepcopy(self.profiles[5]);before=copy.deepcopy(p)
  with patch.object(gate,'ENABLED',False):q=compose_profile(p,self.state())
  self.assertNotIn('_description_semantics_enabled',q);self.assertEqual(p,before)
  for value in (False,True):
   p['_description_semantics_enabled']=value;self.assertIs(gate.project(p),p)
  p['_description_semantics_enabled']=1
  with self.assertRaises(ValueError):gate.project(p)
 def test_reviewed_enable_flows_through_actual_growth_and_entry_for_every_career(self):
  before=copy.deepcopy(self.profiles)
  with patch.object(gate,'ENABLED',True):
   for career,base in self.profiles.items():
    p=compose_profile(base,self.state());self.assertIs(p['_description_semantics_enabled'],True)
    e=EntrySkills(281475032260659,p)
    self.assertTrue(any(v.get('description_semantics')for k,v in e.data['entries'].items()if v['career']==career),career)
  self.assertEqual(self.profiles,before)

if __name__=='__main__':unittest.main()
