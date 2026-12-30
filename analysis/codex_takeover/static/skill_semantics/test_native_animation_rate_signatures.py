import unittest
from static.skill_semantics import audit_native_animation_rate_signatures as signatures


class OriginalRateSignatureBoundaries(unittest.TestCase):
    def test_register_slots_and_original_vtables_match_saved_source(self):
        self.assertTrue(signatures.verify())

    def test_actor_setters_not_mislabelled_per_behavior_interfaces(self):
        report = signatures.evidence()
        interfaces = report['original_interfaces']
        self.assertFalse(interfaces['1a8f150']['eligible_for_current_behavior_only'])
        self.assertIn('XMM2', interfaces['Actor virtual1e8 / own1a68140']['observed_arguments'][2])
        self.assertIn('XMM1', interfaces['1a8f150']['observed_arguments'][1])
        self.assertIn('UNKNOWN', interfaces['1a8f150']['return_type'])

    def test_original_runtime_setter_exists_but_has_no_verified_source_lifecycle(self):
        report = signatures.evidence()
        interface = report['original_interfaces']['CSkillAnimBehavior virtuala0 /29fdd10']
        self.assertFalse(interface['eligible_for_production_now'])
        self.assertIn('ALWAYS', interface['effects'])
        self.assertFalse(report['specific_skill_or_buff_source']['verified_rate_producer'])
        self.assertFalse(report['native_playback_rate_restored'])
        self.assertIn('STOP', report['conclusion'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
