"""Validate shipped career joins and native resources before launcher integration."""
import unittest
from build_skill_profiles import HERE, build, integration_profiles, read

class ProfileEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runtime=read(HERE/'career_runtime.json')
        cls.catalog=build(cls.runtime)
        cls.profiles=integration_profiles(cls.catalog,cls.runtime)['profiles']

    def test_all_actual_careers_have_exact_rank1_resources(self):
        self.assertEqual(set(self.profiles),{str(i) for i in range(14)})
        for p in self.profiles.values():
            rows={r['id']:r for r in p['resources']['rows']}
            for sid in p['skills']:
                r=rows[sid]
                self.assertEqual((r['words'][0],r['group_at8'],r['byte_at28']),(sid,sid,1))

    def test_native_id_joins_ignore_object_iteration_order(self):
        equipment=read(HERE/'equipment_profiles.json')['profiles']
        for cid,tag in [('6','SL'),('8','SD'),('9','YH')]:
            self.assertEqual(equipment[cid]['enum'],tag)
            self.assertEqual(self.catalog['careers'][int(cid)]['skill_tag'],tag)

    def test_no_passive_or_unmapped_skill_in_default_bar(self):
        for p in self.profiles.values():
            rows={r['id']:r for r in p['resources']['rows']}
            for sid in p['main_slots']:
                self.assertIn(sid,p['skills'])
                self.assertFalse((rows[sid]['words'][15]>>16)&255)
                self.assertTrue(rows[sid]['behaviorID'] or sid in p['branches'])

    def test_existing_shenwei_not_regressed(self):
        p=self.profiles['2']
        self.assertEqual(len(p['skills']),13)
        self.assertEqual(p['main_slots'],[15301001,15303001,15304001,15306001])
        self.assertEqual(p['branches'],{15303001:15303101,15306001:15306101})

    def test_current_names_not_legacy_and_heap_names_decode(self):
        self.assertEqual(self.profiles['1']['skill_names']['16101001'],'天峰五云剑')
        self.assertEqual(self.profiles['0']['skill_names']['18108001'],'剑气·和光同尘')

if __name__=='__main__':unittest.main()
