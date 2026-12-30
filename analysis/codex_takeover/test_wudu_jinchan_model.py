import unittest
from wudu_jinchan_model import activate, active, cancel, absorb, WUQU

class JinchanModelTest(unittest.TestCase):
    def test_expiry_boundary_and_no_refund(self):
        s = activate(10)
        self.assertTrue(active(s, 24.999))
        self.assertFalse(active(s, 25))
        self.assertEqual(cancel(s, 25, 20, 100, {WUQU}), (None, 20, False))
    def test_active_wuqu_refund_once_and_cap(self):
        s, p, used = cancel(activate(0), 1, 80, 100, {WUQU})
        self.assertEqual((s, p, used), (None, 100, True))
        self.assertEqual(cancel(s, 2, p, 100, {WUQU}), (None, 100, False))
    def test_other_branch(self):
        self.assertEqual(cancel(activate(0), 1, 10, 100, {19005200}), (None, 10, True))
    def test_absorb_and_break(self):
        s, p, d, broken = absorb(activate(0), 1, 100, 100, 35)
        self.assertEqual((p, d, broken), (50, 0, False))
        self.assertEqual(absorb(s, 2, p, 100, 40), (None, 0, 5, True))
    def test_expired_and_zero_damage(self):
        s = activate(0)
        self.assertEqual(absorb(s, 15, 100, 100, 30), (None, 100, 30, False))
        self.assertEqual(absorb(s, 1, 100, 100, 0), (s, 100, 0, False))
    def test_invalid_values(self):
        with self.assertRaises(ValueError): absorb(activate(0), 1, 101, 100, 1)
        with self.assertRaises(ValueError): activate(float('nan'))

if __name__ == '__main__': unittest.main()
