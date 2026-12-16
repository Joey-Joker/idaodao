"""Real captured identity passive through complete gear/growth/rating pipeline."""
import copy,sys,unittest
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from career_profiles import load_profiles
from native_growth_profile import compose_profile
from identity_core import initial_core
from identity_state import default_progress
from cultivation_state import default_progress as cultivation_progress
from shenbing_state import default_progress as shenbing_progress
from skill_support import restriction_reason

class IdentityGrowthTests(unittest.TestCase):
    def test_original_hunting_entry_learning_composes_without_fake_flat_bonus(self):
        from identity_core import quote
        core=initial_core(130,'SEX_MALE',100)
        role=dict(level=130,gender='SEX_MALE')
        core=quote(role,core,dict(action='change',identity_id=7,identity_index=1),100)['progress']
        q=quote(role,core,dict(action='learn',identity_id=7,talent_id=120,talent_level=1),100)
        self.assertEqual(q['costs']['talent_exp'],0)
        base=load_profiles(130)[5]
        state=SimpleNamespace(cultivation=cultivation_progress(),shenbing=shenbing_progress(),equipped=[],identity=default_progress())
        before=compose_profile(base,state);state.identity['core']=q['progress'];after=compose_profile(base,state)
        self.assertEqual(after['primary'],before['primary']);self.assertEqual(after['fight'],before['fight'])
        self.assertIn(910035,after['skills'])
        self.assertEqual([r['skill_id']for r in after['_identity_active_skills']],[910035])
    def test_real_gen_gu8_is_derived_once_and_learning_identity_retained(self):
        base=load_profiles(130)[5]
        state=SimpleNamespace(cultivation=cultivation_progress(),shenbing=shenbing_progress(),equipped=[],identity=default_progress())
        plain=compose_profile(base,state)
        core=initial_core(130,'SEX_MALE',100)
        core['identities']=[dict(identity_index=1,identity_id=8,identity_state=2,level=1,consume_exp=0,talents=[dict(talent_id=58,talent_level=1)])]
        state.identity['core']=core;before=copy.deepcopy(base)
        actual=compose_profile(base,state)
        self.assertEqual(actual['primary'][1]-plain['primary'][1],8)
        self.assertEqual(actual['fight'][0]-plain['fight'][0],40)
        self.assertEqual(actual['powers'][0]-plain['powers'][0],40)
        self.assertIn({'group_id':927101,'level':1,'skill_id':927101,'type':0},actual['skill_entries'])
        self.assertEqual(restriction_reason(927101,actual['resources']),'passive_skill_not_active_cast')
        self.assertEqual(base,before);self.assertEqual(compose_profile(base,state),actual)

if __name__=='__main__':unittest.main()
