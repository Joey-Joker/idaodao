import unittest
from static.skill_semantics import audit_native_animation_phase_identity as phase


class OriginalDescriptorAssociationTests(unittest.TestCase):
    def test_original_argument_positions_and_packet_field_assignments(self):
        self.assertTrue(phase.verify())
        e = phase.evidence()
        self.assertEqual(e['entry']['guarded_return_address'], '0x3718340')
        self.assertIn('packet00', e['fields']['request_skill'])
        self.assertIn('packet215', e['fields']['request_flow'])
        self.assertIn('packet04', e['fields']['actor'])

    def test_original_sn_is_not_request_flow_or_its_truncation(self):
        e = phase.evidence()
        self.assertIn('global71e3250 increment', e['native_SN_source']['fallback'])
        self.assertIn('independent of request_flow', e['fields']['full_SN'])
        self.assertFalse(e['loaded'])
        self.assertIn('not a server paid-cast capability', e['collector_policy']['authority'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
