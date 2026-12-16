"""All career profiles retain exact current God root learning on rank change."""
from pathlib import Path
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from career_profiles import load_profiles
from native_shenbing_profile import compose_profile
from native_shenbing_entry import profile_decorators
from native_shenbing_active import project,ROOTS
from native_entry_skills import EntrySkills
from shenbing_state import default_progress

ACTOR=(1<<48)|100

class ActiveProfilesTests(unittest.TestCase):
    def test_all_fourteen_careers_five_ranks_keep_only_current_active_root(self):
        for career,base in load_profiles(155).items():
            controller=None;old=None
            for level,root in ROOTS.items():
                with self.subTest(career=career,level=level):
                    p=default_progress();p['rows'][13]=dict(level=level,zhiliao={},zhuhun=1)
                    profile=project(profile_decorators(compose_profile(base,p),p),p)
                    if controller is None:controller=EntrySkills(ACTOR,profile,clock=lambda:100.)
                    else:controller.update_profile(profile)
                    self.assertTrue(controller.handles(root));self.assertIn(root,profile['skills'])
                    if old is not None:self.assertFalse(controller.handles(old))
                    self.assertNotIn(202664036,profile['skills']);self.assertNotIn(202664037,profile['skills'])
                    self.assertEqual(profile['_shenbing_active']['root'],root);old=root

if __name__=='__main__':unittest.main()
