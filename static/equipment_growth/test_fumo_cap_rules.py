from pathlib import Path
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from static.equipment_growth.fumo_cap_rules import legacy_item_caps
import native_fumo as f

class FumoCapTests(unittest.TestCase):
    def test_original_explicit_cap_then_fumo_and_old_jiangxin_ratio(self):
        row=legacy_item_caps(100,20,[11101])
        self.assertEqual((row['legacy_enhance_base'],row['fumo_bonus'],row['legacy_enhance_max'],row['legacy_jiangxin_max']),(20,3,23,3))
        self.assertEqual(row['jiangxin_level_rate'],15)
    def test_original_fallback_polynomial_and_all_source_bonus_sizes(self):
        self.assertEqual(legacy_item_caps(100,0,[])['legacy_enhance_max'],30)
        source=f.resources()['EquipFumoAttrTable']
        self.assertEqual({r['nAddEnhanceLevelMax']for r in source},{0,3,6,9})
        ids=[next(r['nID']for r in source if r['nAddEnhanceLevelMax']==amount)for amount in (6,9)]
        row=legacy_item_caps(100,0,ids)
        self.assertEqual((row['fumo_bonus'],row['legacy_enhance_max'],row['legacy_jiangxin_max']),(15,45,6))

if __name__=='__main__':unittest.main()
