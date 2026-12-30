import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import identity_hunting_catalog as c

class OriginalHuntingResourceTests(unittest.TestCase):
    def test_original_resource_counts_and_unverified_live_equivalence(self):
        resource=c.catalog()
        self.assertEqual(len(resource['animals']),166)
        self.assertEqual(len(resource['traps']),17)
        self.assertEqual(len(resource['damage_effects']),6)
        self.assertFalse(resource['runtime_equivalence_verified'])
    def test_original_no_shoot_cat_gate_and_explicit_actor_level(self):
        with self.assertRaises(ValueError):c.target_resource_requirements(30101001,130,'shoot')
        with self.assertRaises(ValueError):c.target_resource_requirements(30104001,30,'shoot')
        quote=c.target_resource_requirements(30104001,31,'shoot')
        self.assertTrue(quote['live_validation_required'])
        self.assertEqual(quote['grants'],[])
    def test_captured_entity_is_not_a_granted_inventory_item(self):
        facts=c.target_resource_requirements(30101001,130,'capture')
        self.assertEqual(facts['captured_entity_id'],30101001)
        self.assertEqual(facts['cage_id_requires_item_validation'],30101001)
        self.assertEqual(facts['grants'],[])
        with self.assertRaises(ValueError):c.target_resource_requirements(30104001,130,'capture')
    def test_definitions_return_detached_copies_and_fail_unknown(self):
        first=c.trap(3000);first['nCaptureRate1']='0'
        self.assertEqual(c.trap(3000)['nCaptureRate1'],'100')
        for invalid in (0,True,90000000):
            with self.assertRaises(ValueError):c.animal(invalid)

if __name__=='__main__':unittest.main()
