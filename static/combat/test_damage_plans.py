from pathlib import Path
import copy,sys,unittest
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE))
from damage_plans import catalog,resolve_damage_source,local_raw_damage,UnsupportedCombatSource,LOCAL_POLICY

class DamagePlanTests(unittest.TestCase):
    def test_capture_dependency_closure_and_exact_wudu_delegation(self):
        data=catalog();self.assertEqual(len(data['nodes']),57)
        plan=resolve_damage_source(17106001)
        self.assertEqual(plan['path'],[17106001,17106501]);self.assertEqual(plan['fields']['m_eLifeDamageType'],6)
        self.assertEqual(plan['fields']['m_nLifeDamageValue'],2);self.assertEqual(plan['entrance_selection']['range'],1400)
    def test_multi_child_and_combined_control_logic_are_not_silently_damage(self):
        for sid in (17100001,26261,26262,62350,70020):
            with self.assertRaises(UnsupportedCombatSource):resolve_damage_source(sid)
        self.assertEqual(resolve_damage_source(17100101)['damage_skill'],17100101)
    def test_boss_original_coefficients_determine_opt_in_local_amount(self):
        xie=resolve_damage_source(62105);xu=resolve_damage_source(61001);ying=resolve_damage_source(66601)
        self.assertEqual(local_raw_damage(xie,external_attack=100,internal_attack=50,policy=LOCAL_POLICY),150)
        self.assertEqual(local_raw_damage(xu,external_attack=100,internal_attack=50,policy=LOCAL_POLICY),300)
        self.assertEqual(local_raw_damage(ying,external_attack=100,internal_attack=50,policy=LOCAL_POLICY),450)
        with self.assertRaises(UnsupportedCombatSource):local_raw_damage(xie,external_attack=100,internal_attack=50,policy='official')
    def test_source_is_pure_and_unknown_dependency_fails_closed(self):
        data=copy.deepcopy(catalog());before=copy.deepcopy(data);plan=resolve_damage_source(17106001,data=data);self.assertEqual(data,before)
        plan['entrance_selection']['range']=1;self.assertEqual(data,before)
        del data['nodes']['17106501']
        with self.assertRaises(UnsupportedCombatSource):resolve_damage_source(17106001,data=data)

if __name__=='__main__':unittest.main()
