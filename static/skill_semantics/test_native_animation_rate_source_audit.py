import unittest
from static.skill_semantics import audit_native_animation_rate as audit

class SavedAnimationRateTests(unittest.TestCase):
 def test_original_saved_fixed_bytes_and_full_control_key(self):self.assertTrue(audit.validate())
 def test_metadata_byte_boolean_never_misreported_as_multiplier(self):
  r=audit.evidence();fields=r['definitions']['animation_behavior']
  self.assertEqual(fields['global_speed_scale']['offset'],'0x6d');self.assertIn('boolean',fields['global_speed_scale']['type'])
  self.assertEqual(fields['element_size'],8);self.assertEqual(fields['scale_f32_offset'],4)
 def test_tampered_byte_is_rejected_without_native_writer(self):
  first=next(iter(audit.GUARDS.values()))[0]
  def changed(va,n):return b'\0'*n if va==first else audit.original.rd(va,n)
  with self.assertRaises(ValueError):audit.validate(changed)
 def test_original_graph_consumer_is_not_a_paid_skill_permission_or_packet(self):
  r=audit.evidence();self.assertFalse(r['implementation']['production_added']);self.assertFalse(r['implementation']['native_rate_verified'])
  self.assertFalse(r['implementation']['codec_invented']);self.assertTrue(r['unresolved']);self.assertIn('No actor/skill/flow',r['definitions']['lua_sync']['permission'])

if __name__=='__main__':unittest.main(verbosity=2)
