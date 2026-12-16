import struct
import unittest
from static.skill_semantics import audit_native_animation_identity as identity


class OriginalInstanceIdentityTests(unittest.TestCase):
    def test_constructor_caller_getter_and_metadata_fixed_byte_guards(self):
        self.assertTrue(identity.verify())

    def test_exact_original_vtable_binds_runtime_slot_and_product_getter(self):
        q = lambda va: struct.unpack('<Q', identity.saved.rd(va, 8))[0]
        self.assertEqual(q(0x5656A00 + 0xA0), 0x29FDD10)
        self.assertEqual(q(0x5656A00 + 0xB0), 0x18DE920)
        self.assertEqual(q(0x54AF540 + 0xB0), 0x1AB6100)

    def test_sn_and_local_signature_never_claim_root_flow_or_definition_id(self):
        report = identity.report()
        self.assertFalse(report['loaded'])
        self.assertFalse(report['context_sn_10']['learned_root_or_protocol_flow_known'])
        self.assertFalse(report['definition']['signature_is_fullskill_behavior_id'])
        self.assertFalse(report['definition']['original_definition_pointer_retained'])
        self.assertIn('exact context SN -> FullSkill/current paid root/phase mapping', report['missing'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
