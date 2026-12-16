"""Original level fractions must agree with the actual native panel divisor."""
import copy,json,struct,sys,unittest
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from career_profiles import load_profiles
from native_attribute_units import wire_precision
from additional_attributes import normalize_node_attributes
from native_growth_profile import compose_profile
from native_shenbing_profile import compose_profile as shenbing_profile
from native_ratings import field_source

class PanelUnitTests(unittest.TestCase):
    def test_all_careers_keep_actual_level_rate_bases(self):
        # Explicit literals from the original 14-career level table, not values
        # generated through the same conversion helper as the assertion.
        for level,expected in ((1,[1004,704,104,4,1000,3]),(130,[1490,1190,590,490,1100,392])):
            profiles=load_profiles(level)
            self.assertEqual(len(profiles),14)
            for career,profile in profiles.items():
                with self.subTest(level=level,career=career):
                    self.assertEqual(profile['fight'][37:43],expected)
        self.assertEqual(load_profiles(130)[5]['fight'][41]/10,110.)
    def test_three_percent_node_displays_three_percent_and_retains_metadata(self):
        row=normalize_node_attributes({'m_fHitPCT':'0.03','m_fCritPCT':'0.03','m_fCritDamage':'0.03',
            'm_fDodgePCT':'0.03','m_fCritHoldOut':'0.03','m_fCritDamageHoldOut':'0.03'})
        self.assertEqual(row['fight'][37:43],[30]*6)
        self.assertEqual([v/10 for v in row['fight'][37:43]],[3.]*6)
        self.assertTrue(all(f['resource_precision']=='0.0001' and f['precision']=='0.001' for f in row['field_sources']))
    def test_shenbing_exact_three_percent_and_primary_conversion_share_units(self):
        base=load_profiles(130)[5]
        from unittest.mock import patch
        from native_shenbing_profile import resources
        catalog,effects,fight,derivation,enums,careers=resources()
        class Catalog:
            def granted_skills(self,progress):return [123]
        effect={'123':dict(ops=[dict(family='fight',property='CritRate',operator='Add',exact_value='0.03',affects_zhanli=True)])}
        # Avoid unrelated skill resolution: the fake source is only a stat.
        with patch('native_shenbing_profile.resources',return_value=(Catalog(),effect,fight,derivation,enums,careers)), \
             patch('native_skill_entries.entries_for_skills',return_value=[]):
            result=shenbing_profile(base,{'rows':[1]})
        self.assertEqual(result['fight'][39]-base['fight'][39],30)
    def test_fresh_composition_keeps_bases_and_never_adds_extra_hundred_crit_damage(self):
        base=load_profiles(130)[5];before=copy.deepcopy(base)
        empty=SimpleNamespace(cultivation={},shenbing={'rows':{},'qls_enabled':0,'last_toggle':0},equipped=[])
        profile=compose_profile(base,empty)
        self.assertEqual(base,before)
        self.assertEqual(compose_profile(base,empty),profile)
        self.assertGreaterEqual(profile['fight'][41],1100)
        self.assertLess(profile['fight'][41],4000)
        self.assertEqual(field_source('m_fHitRateTransRatio')[2],Decimal('.001'))
    def test_only_proven_wire_fields_override_resource_precision(self):
        for index in range(37,45):self.assertEqual(wire_precision(index,'0.0001'),Decimal('.001'))
        for index in (0,36,45,48,91,99,156):self.assertEqual(wire_precision(index,'0.0001'),Decimal('.0001'))
        for index in (-1,169,True):
            with self.assertRaises(ValueError):wire_precision(index,'1')
        for precision in ('0','-1','NaN','Infinity'):
            with self.assertRaises(ValueError):wire_precision(0,precision)

if __name__=='__main__':unittest.main()
