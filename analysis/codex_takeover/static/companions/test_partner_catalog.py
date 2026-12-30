import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import native_partner_catalog as catalog


class PartnerCatalogTests(unittest.TestCase):
    def test_original_unlock_growth_and_favor_rows_are_indexed(self):
        li_yutang = catalog.partners()[1]
        self.assertEqual((li_yutang['name'], int(li_yutang['frag_id']), int(li_yutang['frag_count'])),
                         ('离玉堂', 3330221, 30))
        self.assertEqual(catalog.experience_items()[3330200]['exp'], '500')
        self.assertEqual(catalog.experience_items()[3330203]['exp'], '50000')
        self.assertEqual(catalog.experience_levels()[(1, 1)], 1000)
        self.assertEqual(catalog.experience_levels()[(1, 200)], 400000)
        self.assertEqual(catalog.experience_levels()[(2, 200)], 800000)
        self.assertEqual(catalog.advancement_rows()[(1, 1, 0)]['frag_cost'], '6')
        self.assertEqual(catalog.favor_stages()[(1, 1)]['stage_down'], '0')
        self.assertIn(3330901, catalog.favor_items())

    def test_dispatch_and_equipment_keep_original_gates_and_costs(self):
        dispatch = catalog.dispatches()[1001]
        self.assertEqual((dispatch['nCostItemId'], dispatch['nCostItemCount']), ('3330300', '1'))
        self.assertEqual(dispatch['secondUnlockCondStr'], '完整通关“普通·血战苍梧城”')
        weapon = next(row for row in catalog.equipment().values() if row['ePos'] == 'PEP_WEAPON')
        self.assertGreater(int(weapon['nId']), 0)
        forge = next(iter(catalog.equipment_forge().values()))
        self.assertEqual(len(forge['nWeight'].split(';')), 3)


if __name__ == '__main__':
    unittest.main()
