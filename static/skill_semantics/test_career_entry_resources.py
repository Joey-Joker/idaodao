"""Opt-in source closure and permissions; no client or real Store writes."""
from pathlib import Path
import copy,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from career_profiles import load_profiles
from native_entry_skills import EntrySkills
from native_career_entry_resources import catalog,entry_resources,DEDICATED


class CareerEntryResourcesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.profiles=load_profiles(130)
    def test_default_does_not_promote_normal_roots_or_enable_description_owner(self):
        p=self.profiles[2];e=EntrySkills(281475032260659,p)
        self.assertFalse(e.handles(15305001));self.assertFalse(e.description_dedicated)
        self.assertEqual(entry_resources(p,e.rows,e.data['entries'])['entries'],{})
    def test_fourteen_career_learned_active_principals_are_source_bound(self):
        data,_=catalog()
        for career,p in self.profiles.items():
            base=EntrySkills(281475032260659,p)
            marked=copy.deepcopy(p);marked['_description_semantics_enabled']=True
            e=EntrySkills(281475032260659,marked)
            for row in data[career]['principal_skills']:
                sid=row['skill_id'];prefix=next(r for r in p['resources']['rows']if r['id']==sid)
                passive=row.get('passive_symbol')or(prefix['words'][15]>>16)&255
                if passive:
                    self.assertFalse(e.handles(sid));continue
                if sid in DEDICATED:
                    self.assertEqual(e.handles(sid),base.handles(sid));self.assertIn(sid,e.description_dedicated);continue
                if sid in p['skills']:
                    self.assertTrue(e.handles(sid),(career,sid))
                    self.assertTrue(e.data['entries'][sid]['description_semantics'])
            self.assertEqual(p,self.profiles[career])
    def test_original_basic_metadata_and_child_permissions_remain_exact(self):
        p=copy.deepcopy(self.profiles[2]);base=EntrySkills(281475032260659,p)
        p['_description_semantics_enabled']=True;e=EntrySkills(281475032260659,p)
        root=15306001
        self.assertEqual(e.data['entries'][root]['mode'],base.data['entries'][root]['mode'])
        self.assertEqual(e.data['entries'][root]['input_groups'],base.data['entries'][root]['input_groups'])
        for sid in e.row(root)['subSkills']['values']:
            self.assertIn(sid,e.rows);self.assertFalse(e.handles(sid))
    def test_unlearned_principal_is_not_granted_by_catalog_presence(self):
        p=copy.deepcopy(self.profiles[2]);p['_description_semantics_enabled']=True;p['skills'].remove(15305001)
        e=EntrySkills(281475032260659,p)
        self.assertFalse(e.handles(15305001))
    def test_missing_callback_capture_is_not_presented_as_original_null(self):
        p=copy.deepcopy(self.profiles[2]);p['_description_semantics_enabled']=True;e=EntrySkills(281475032260659,p)
        row=e.rows[15305001]
        self.assertTrue(row['functions']['NeedsStatusFunc']['offline_omitted_unknown'])
        self.assertFalse(row['functions']['NeedsStatusFunc']['null'])
        self.assertEqual(e.data['entries'][15305001]['mode'],'description_legacy')


if __name__=='__main__':unittest.main()
