from pathlib import Path
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import identity_performance_atlas as p

class OriginalAtlasCatalogTests(unittest.TestCase):
    def test_original89_and_exact_creation_link_not_manufacture_unlock_all(self):
        c=p.catalog();self.assertEqual(len(c['rows']),89);self.assertFalse(c['runtime_equivalence_verified'])
        row=p.atlas(151)
        self.assertEqual((row['map_id'],row['regions']),(10010,[21]))
        self.assertEqual(row['cast_skill_id'],2128001);self.assertEqual(row['cast_time_ms'],32000)
        self.assertEqual(row['materials'],[dict(template_id=40103052,amount=1)])
        self.assertEqual((row['recipe_id'],row['item_id']),(1001,40102101))
    def test_original_map10011_nine_and_conditions_not_approved_from_labels(self):
        rows=p.for_map(10011);self.assertEqual(len(rows),9)
        row=p.atlas(254);self.assertEqual(row['regions'],[5])
        self.assertEqual([(c['id'],c['param']) for c in row['conditions']],[(10002,1),(11603,1),(9,18107),(9,18108)])
        self.assertNotIn('grants',row);self.assertNotIn('eligible',row)
    def test_native_region_membership_not_radius_guess_and_detached_output(self):
        self.assertTrue(p.geometric_gate(256,10011,19))
        self.assertFalse(p.geometric_gate(256,10010,19));self.assertFalse(p.geometric_gate(256,10011,2))
        first=p.atlas(256);first['regions'].append(999)
        self.assertNotIn(999,p.atlas(256)['regions'])
        with self.assertRaises(ValueError):p.atlas(0)

if __name__=='__main__':unittest.main()
