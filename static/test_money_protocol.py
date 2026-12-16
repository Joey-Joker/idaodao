"""Independent wire checks against native 6CD offsets and field widths."""
from pathlib import Path
import sys
import struct
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from money_protocol import build_money_sync, update_mall_balances


class MoneyWireTests(unittest.TestCase):
    def test_native_layout(self):
        current = [100+i for i in range(38)]
        negative = [200+i for i in range(38)]
        weekly = [(i, i+1, i+2, i+3, i+4, i+5) for i in range(38)]
        accumulated = [(i, i+6, i+7, i+8, i+9) for i in range(38)]
        packet = build_money_sync(0x1122334455667788, current, negative=negative, weekly=weekly, accumulated=accumulated)
        self.assertEqual(struct.unpack_from('>IIIQ', packet), (3364, 0x6cd, 0x6cd, 0x1122334455667788))
        self.assertEqual(struct.unpack_from('>38Q', packet, 20), tuple(current))
        self.assertEqual(struct.unpack_from('>38Q', packet, 12+0x138), tuple(negative))
        for i in range(38):
            self.assertEqual(struct.unpack_from('>i5q', packet, 12+0x268+44*i), weekly[i])
            self.assertEqual(struct.unpack_from('>iQiQi', packet, 12+0x8f0+28*i), accumulated[i])

    def test_preserve_unrelated_balances(self):
        initial = list(range(38))
        updated = update_mall_balances(initial, bound_points=12345, score=6789)
        self.assertEqual(initial, list(range(38)))
        self.assertEqual(updated[:2], [0, 1])
        self.assertEqual(updated[2:4], [12345, 6789])
        self.assertEqual(updated[4:], initial[4:])
        packet = build_money_sync(1, updated)
        self.assertEqual(len(packet), 3364)
        self.assertEqual(struct.unpack_from('>i5q', packet, 12+0x268+44*37), (37, 0, 0, 0, 0, 0))

    def test_invalid(self):
        for actor, balances in ((0, [0]*38), (1, [0]*37), (1, [0]*37+[-1]), (True, [0]*38)):
            with self.assertRaises(ValueError):
                build_money_sync(actor, balances)
        with self.assertRaises(ValueError):
            build_money_sync(1, [0]*38, weekly=[(0,)*5]*38)


if __name__ == '__main__':
    unittest.main()
