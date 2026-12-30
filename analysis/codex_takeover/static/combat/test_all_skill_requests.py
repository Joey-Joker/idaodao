from pathlib import Path
import hashlib,sys,unittest
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE))
from build_all_skill_requests import build

class AllSkillRequestsTests(unittest.TestCase):
    def test_candidate_scope_source_and_exact_id_set(self):
        d=build();self.assertEqual(d['ai_ids'],551)
        self.assertEqual(len(d['skill_ids']),2863)
        self.assertEqual(set(d['skill_ids']),{s for a in d['ai_sources'] for s in a['skill_ids']})
        self.assertEqual(len(d['selected_existing_map_skill_ids']),85)
        self.assertTrue(set(d['selected_existing_map_skill_ids'])<=set(d['skill_ids']))
        self.assertEqual(hashlib.sha256((HERE.parent/d['source']['path']).read_bytes()).hexdigest(),d['source']['sha256'])
        self.assertLessEqual(len(d['skill_ids']),4096)
        known=set(d['existing_capture']['covered_requested']);missing=set(d['existing_capture']['missing_requested'])
        self.assertFalse(known&missing);self.assertEqual(known|missing,set(d['skill_ids']))

if __name__=='__main__':unittest.main()
