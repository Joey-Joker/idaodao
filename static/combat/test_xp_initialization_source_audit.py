"""Explicit zero-current initialization and original units,no free XP grant."""
from pathlib import Path
import json,sys,unittest
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parents[1]))
from career_profiles import load_profiles

class XpInitializationAuditTests(unittest.TestCase):
    def test_all14_profiles_have_original_maximum_and_explicit_zero_current_pair(self):
        d=json.loads((HERE/'xp_initialization_source_audit.json').read_text(encoding='utf8'));profiles=load_profiles(130)
        self.assertEqual({r['career']for r in d['initialization']},set(profiles));self.assertEqual(d['power_index'],4)
        for row in d['initialization']:
            p=profiles[row['career']]
            self.assertEqual(row['original_xp_max'],p['fight'][64]);self.assertEqual(row['original_xp_restore_literal'],p['fight'][65])
            self.assertEqual(row['profile_power4_literal'],p['powers'][4]);self.assertEqual(p['powers'][4],0)
            self.assertFalse(row['missing_server_current_max_pair']);self.assertTrue(row['items_initializer_has_xp4'])
            self.assertEqual(row['initialized_power4'],[0,p['fight'][64]])
            self.assertFalse(row['legacy_positive_only_initializer_has_xp4'])
        self.assertFalse(d['current_offline_recovery']['login_refill']);self.assertEqual(d['current_offline_recovery']['current_when_missing'],0)
    def test_showxp_and_nuqi_are_not_mislabeled_authoritative_xp_gain(self):
        d=json.loads((HERE/'xp_initialization_source_audit.json').read_text(encoding='utf8'))
        calls=d['retained_common_scope']['xp_named_qs_calls'];self.assertEqual(len(calls),6)
        self.assertEqual({r['function']for r in calls},{'ShowActorXp'})
        self.assertIsNone(d['proven_positive_xp_producer']);self.assertFalse(d['distinct_field']['proves_xp_gain'])
        self.assertIn('not recovered',d['positive_numeric_input']['unknown'])
        self.assertTrue(all(r['original_xp_restore_literal']==1 for r in d['initialization']))

if __name__=='__main__':unittest.main()
