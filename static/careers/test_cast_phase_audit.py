import unittest
from audit_cast_phase_snapshot import classify

class CandidateTests(unittest.TestCase):
    def row(self, cast_type=2, duration=260, phases=None):
        return {'castType': cast_type, 'castLengthMs': duration, 'phases': phases or [
            {'usage': 2, 'enabledAnimationCount': 1},
            {'usage': 1, 'enabledAnimationCount': 0}]}

    def test_postpone_chant_only_animation(self):
        r = classify(self.row())
        self.assertEqual(r['classification'], 'staged_cast_candidate')
        self.assertEqual(r['delaySeconds'], .26)

    def test_instant_and_default_animation_are_not_candidates(self):
        self.assertEqual(classify(self.row(cast_type=0))['classification'], 'not_candidate')
        r = self.row(phases=[{'usage': 3, 'enabledAnimationCount': 1}])
        self.assertEqual(classify(r)['classification'], 'not_candidate')

    def test_invalid_durations_and_read_error_rejected(self):
        for duration in (0, -1, float('nan'), float('inf')):
            self.assertEqual(classify(self.row(duration=duration))['classification'], 'not_candidate')
        self.assertEqual(classify({'error': 'bounds'})['classification'], 'read_error')

if __name__ == '__main__':
    unittest.main()
