import unittest
from pathlib import Path
from static.skill_semantics import native_animation_rate_diagnostic as collector
from static.skill_semantics.audit_native_animation_rate import original

class PreparedDiagnosticTests(unittest.TestCase):
 def test_all_generated_fixed_byte_guards_match_saved_original_artifacts(self):
  c=collector.configuration()
  for g in c['guards']:self.assertEqual(original.rd(g['va'],len(g['bytes'])),bytes(g['bytes']),g['name'])
 def test_only_bounded_sampling_options_not_actor_or_skill_guesses(self):
  for options in(dict(max_records=513),dict(max_instances=33),dict(max_curve_points=33),dict(max_per_instance=True),dict(actor=123),dict(root=19170201)):
   with self.subTest(options=options),self.assertRaises(ValueError):collector.configuration(**options)
 def test_prepared_source_is_reproducible_default_disarmed_and_has_no_native_writer(self):
  source=collector.hook_source();self.assertEqual(source,Path(collector.HERE/'native_animation_rate_diagnostic.prepared.js').read_text(encoding='utf8'))
  self.assertIn('armed: false',source);self.assertIn('original_behavior_pointer: null',source)
  self.assertNotIn('NativeFunction(',source);self.assertNotIn('eval(',source);self.assertNotIn('.writeFloat(',source)

if __name__=='__main__':unittest.main(verbosity=2)
