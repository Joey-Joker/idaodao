import sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import identity_contract_npcs as n
from identity_contract import ContractRuleError

class OriginalTemplateTests(unittest.TestCase):
    def test_exact_binary_source2010_rows_and_arrest603(self):
        c=n.templates();self.assertEqual(len(c.data['rows']),2010)
        self.assertEqual(c.row(5,1)['attributes']['nMAX_HP'],24)
        self.assertEqual(c.row(5,200)['attributes']['nMAX_HP'],3358)
        self.assertEqual(c.row(7,80)['attributes']['nMAX_HP'],6477)
        self.assertEqual(c.row(7,80)['attributes']['nWAIGONG_ATK_MIN'],389)
        self.assertTrue(all(f['type']in('int32','float32')for f in c.data['fields']))
    def test_all28_arrest_npcs_have_exact_base_but_no_fake_final_hp(self):
        for row in n._npcs().values():
            x=n.ingredients(row['id'],130,'AT_HIGH')
            self.assertEqual(x['selected_level'],80);self.assertIn(x['template_id'],(5,6,7))
            self.assertGreater(x['base']['attributes']['nMAX_HP'],0)
            self.assertFalse(x['composition_resolved'])
        x=n.ingredients(10104901,130,'AT_HIGH')
        self.assertEqual(x['property_coefficients']['nMAX_HP'],'23')
        self.assertEqual(x['property_coefficients']['nWAIGONG_ATK_MIN'],'2')
        self.assertNotEqual(x['base']['attributes']['nMAX_HP'],23)
    def test_original_tier_level_cap_is_explicit_not_negative_one(self):
        self.assertEqual(n.select_level(31,'AT_LOW'),31)
        self.assertEqual(n.select_level(90,'AT_LOW'),40)
        self.assertEqual(n.select_level(130,'AT_MEDIUM'),60)
        self.assertEqual(n.select_level(130,'AT_HIGH'),80)
        with self.assertRaises(ContractRuleError):n.select_level(201,'AT_HIGH')
        with self.assertRaises(ContractRuleError):n.templates().row(5,-1)
    def test_exact_rare_treasure_template_bases_also_available(self):
        for tid in(27,33):
            self.assertGreater(n.templates().row(tid,130)['attributes']['nMAX_HP'],0)
    def test_detached_source_and_bad_identity(self):
        x=n.templates().row(5,1);x['attributes']['nMAX_HP']=1
        self.assertEqual(n.templates().row(5,1)['attributes']['nMAX_HP'],24)
        with self.assertRaises(ContractRuleError):n.original_npc(1)
        with self.assertRaises(ContractRuleError):n.templates().row(True,1)
if __name__=='__main__':unittest.main()
