import unittest
from static.skill_semantics import audit_native_animation_rate_candidate as candidate


class TemporaryProductFeasibilityTests(unittest.TestCase):
    def test_exact_original_curve_edge_reset_and_onend_guards(self):
        self.assertTrue(candidate.verify())

    def test_original_normal_reset_is_boosted_despite_restored_field(self):
        for factor in (1.3, 2):
            with self.subTest(factor=factor):
                trace = candidate.curve_end_counterexample(multiplier=factor)
                self.assertEqual(trace['product_after_CAS_restore'], trace['product_before'])
                self.assertNotEqual(trace['reset_graph_argument'], trace['product_before'])
                self.assertEqual(trace['curve_index'], -1)
                self.assertFalse(trace['on_end_repeats_reset'])
                self.assertFalse(trace['baseline_reset_guaranteed'])

    def test_unchanged_no_boost_is_the_control_case(self):
        self.assertTrue(candidate.curve_end_counterexample(multiplier=1)['baseline_reset_guaranteed'])

    def test_unsafe_candidate_has_no_writer_or_backend_authority(self):
        report = candidate.evidence()
        self.assertIn('DO NOT IMPLEMENT', report['decision'])
        self.assertFalse(report['candidate_only_future_API']['enabled'])
        self.assertFalse(report['implementation']['native_writer_added'])
        self.assertFalse(report['implementation']['backend_grant_API_implemented'])
        self.assertFalse(report['implementation']['process_contact'])

    def test_literal_rate_is_not_old_local_hold_approximation(self):
        math = candidate.evidence()['math']
        self.assertAlmostEqual(math['literal_30_percent']['duration_multiplier'], 1/1.3)
        self.assertNotAlmostEqual(math['literal_30_percent']['duration_multiplier'], .7)
        self.assertEqual(math['literal_100_percent']['duration_multiplier'], .5)


if __name__ == '__main__':
    unittest.main(verbosity=2)
