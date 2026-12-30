from pathlib import Path
from fractions import Fraction
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import identity_merchant_catalog as p
from identity_catalog import IdentityCatalog

class MerchantCatalogTests(unittest.TestCase):
    def test_original_conflicting_minima_are_not_silently_selected(self):
        c=p.catalog();self.assertEqual(c.extra_minimums,(150000,600000))
        self.assertNotIn('money_to_extra_reward_item_price_min',c.original)
        self.assertEqual(c.buy_price,100000);self.assertEqual(len(c.prices),9)
        self.assertEqual(c.minimum_allocation,10)
    def test_original_two_brokers_not_unproven_jiangnan_or_xiashang(self):
        c=p.catalog();self.assertEqual(set(c.brokers),{10010,10012})
        self.assertEqual(c.brokers[10012]['source_z'],3838)
        self.assertTrue(all(x['template_id']==168003 for x in c.brokers.values()))
        self.assertEqual(p.CITIES,('开封','杭州','江南'))
    def test_actual155_gate_stays(self):
        c=IdentityCatalog()
        with self.assertRaises(ValueError):c.require_identity(6,130,'SEX_MALE')
        self.assertEqual(c.require_identity(6,155,'SEX_MALE')['nMinActorLevel'],'155')
    def test_exact_original_aggregate_formula_requires_input(self):
        self.assertEqual(p.original_dynamic_gongli(0),18000)
        self.assertEqual(p.original_dynamic_gongli(20000),18000)
        self.assertEqual(p.original_dynamic_gongli(27181),Fraction(489267,20))
        self.assertEqual(p.original_dynamic_gongli(43000),30000)
        self.assertEqual(p.original_dynamic_gongli(44100),30000)
        self.assertEqual(p.original_dynamic_gongli(97295),Fraction(1397927,20))
        for bad in(None,1.0,-1,True):
            with self.assertRaises(ValueError):p.original_dynamic_gongli(bad)
if __name__=='__main__':unittest.main()
