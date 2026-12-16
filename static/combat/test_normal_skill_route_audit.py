"""Actual typed normal paths and audit coverage,not hand-injected child15F."""
from pathlib import Path
import json,sys,unittest
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1];sys.path[:0]=[str(CORE),str(HERE)]
import audit_normal_skill_routes as a
from career_profiles import load_profiles

class NormalRouteAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.profiles=load_profiles(130);a.fixture.RuntimeTests.setUpClass()
    def test_all217_current_learned_and_script_references_covered_with_source_provenance(self):
        d=json.loads((HERE/'normal_skill_route_audit.json').read_text(encoding='utf8'))
        expected={(cid,sid)for cid,p in self.profiles.items()for sid in set(p['skills'])|set(p.get('script_casts',()))}
        self.assertEqual({(r['career'],r['spell'])for r in d['rows']},expected)
        self.assertEqual(len(d['rows']),len(expected));self.assertEqual(d['sources'],a.stamps())
        self.assertEqual(d['summary']['exceptions'],[])
        for r in d['rows']:
            for result in (r['baseline'],r['prepared']):
                if result is None:continue
                self.assertIsNone(result['exception']);self.assertTrue(result['original_parameters_unchanged'])
                self.assertTrue(result['saved_hp_matches_runtime'])
                if result['classification']=='accepted_damage_committed':self.assertGreater(result['damage'],0);self.assertTrue(result['hit_events'])
                if result['classification']=='unsupported_career_branch':self.assertFalse(result['visual_skills']);self.assertEqual(result['damage'],0)
    def test_real_wudu_entry_reaches_timed_damage_but_child_requires_real_window(self):
        entry=a.scenario(self.profiles[5],17104001)
        self.assertEqual(entry['classification'],'accepted_damage_committed');self.assertIn(17104301,entry['visual_skills'])
        closed=a.scenario(self.profiles[5],17104301)
        opened=a.scenario(self.profiles[5],17104301,prepare=17104001)
        self.assertEqual(closed['classification'],'normal_condition_rejected')
        self.assertEqual(opened['classification'],'accepted_damage_committed');self.assertEqual(opened['preparation'][0]['spell'],17104001)
    def test_real_zhenwu_parent_now_routes_owned_delayed_child_without_bypassing_permission(self):
        closed=a.scenario(self.profiles[0],18102001)
        opened=a.scenario(self.profiles[0],18102001,prepare=18101001)
        direct=a.scenario(self.profiles[0],18101501,prepare=18101001)
        self.assertEqual(closed['classification'],'normal_condition_rejected')
        self.assertEqual(opened['classification'],'accepted_damage_committed');self.assertGreater(opened['damage'],0)
        self.assertIn(18101501,opened['visual_skills']);self.assertIn(18102201,opened['visual_skills'])
        self.assertFalse(any(x.get('reason')=='resolved_skill_not_descendant'for x in opened['rejections']))
        self.assertEqual(direct['classification'],'accepted_damage_committed')
    def test_gaibang_root_requires_xp_and_actual_passive_is_not_an_active_cast(self):
        r=a.scenario(self.profiles[3],13400001);self.assertEqual(r['classification'],'normal_condition_rejected')
        self.assertTrue(any(x.get('reason')=='xp_below_500'for x in r['rejections']))
        d=json.loads((HERE/'normal_skill_route_audit.json').read_text(encoding='utf8'))
        passive=next(x for x in d['rows']if x['baseline']['classification']=='passive_not_active_cast')
        self.assertGreater(passive['baseline']['original_flag_byte'],0)
        self.assertEqual(r['original_flag_byte'],0)

if __name__=='__main__':unittest.main()
