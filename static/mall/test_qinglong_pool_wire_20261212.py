"""只用合成数据和留存的青龙解码器核对封包。"""

import struct
import unittest

import qinglong_pool_wire as wire
from static.mall.emulate_empty_actor import CPU, OUTPUT


ACTOR = 0x123456789ABCDEF0


def request(mid, body):
    return struct.pack('>IIQQI', 28 + len(body), mid, 51, ACTOR, mid) + body


class QinglongPoolWireTests(unittest.TestCase):
    def assert_native(self, payload, fmt, *fields):
        cpu = CPU(payload)
        self.assertEqual(cpu.run(0x3CC80F0), (0, len(payload)))
        self.assertEqual(cpu.bytes(OUTPUT, len(payload)), struct.pack('<' + fmt, *fields))

    def test_select_preserves_order_and_native_count_bounds(self):
        self.assertEqual(wire.SELECT_REQUEST, 0x811D)
        for rows in ((), tuple(range(351, 367)), (0xFFFFFFFF,)):
            with self.subTest(rows=rows):
                fmt = f'i{len(rows)}I'
                inner = request(0x811D, struct.pack('>' + fmt, len(rows), *rows))
                self.assertEqual(wire.decode_select(inner, ACTOR), rows)
                self.assert_native(inner[24:], 'I' + fmt, 0x811D, len(rows), *rows)

    def test_hit_uses_the_selected_row_id(self):
        # 七期第 351 行的 reward_id 为 1909275。界面方法 656 的 0x107..0x119
        # 比较行号后才计算格号，即使重排也应回传 351。
        inner = request(0x811D, struct.pack('>i3I', 3, 353, 351, 352))
        rows = wire.decode_select(inner, ACTOR)
        self.assertEqual(rows, (353, 351, 352))
        self.assert_native(inner[24:], 'Ii3I', 0x811D, 3, 353, 351, 352)
        packet = wire.spin_result(0, rows[1], bonus_item_id=1002385, bonus_item_num=1)
        self.assertEqual(packet, struct.pack('>IIIiIII', 28, 0x8120, 0x8120, 0, 351, 1002385, 1))
        self.assert_native(packet[8:], 'IiIII', 0x8120, 0, 351, 1002385, 1)

    def test_reject_invalid_count_and_incomplete_selection(self):
        for body in (struct.pack('>i', -1), struct.pack('>i17I', 17, *range(17)),
                     struct.pack('>iI', 2, 351)):
            inner = request(0x811D, body)
            with self.assertRaises(ValueError):
                wire.decode_select(inner, ACTOR)
            self.assertNotEqual(CPU(inner[24:]).run(0x3CC80F0)[0], 0)

    def test_spin_and_reset_preserve_signed_request_word(self):
        self.assertEqual((wire.SPIN_REQUEST, wire.RESET_REQUEST), (0x811F, 0x8125))
        for mid, decode in ((0x811F, wire.decode_spin), (0x8125, wire.decode_reset)):
            for value in (0, -17, 123456):
                inner = request(mid, struct.pack('>i', value))
                self.assertEqual(decode(inner, ACTOR), value)
                self.assert_native(inner[24:], 'Ii', mid, value)

    def test_reject_wrong_role_header_and_body_length(self):
        for mid, decode, body in ((0x811D, wire.decode_select, struct.pack('>iI', 1, 351)),
                                  (0x811F, wire.decode_spin, bytes(4)),
                                  (0x8125, wire.decode_reset, bytes(4))):
            inner = request(mid, body)
            with self.assertRaises(ValueError):
                decode(inner, ACTOR ^ (1 << 48))
            for offset in (0, 4, 24):
                bad = bytearray(inner)
                bad[offset + 3] ^= 1
                with self.subTest(mid=mid, offset=offset), self.assertRaises(ValueError):
                    decode(bad, ACTOR)
            for bad_body in (b'', body[:3], body[:-1], body + bytes(4)):
                with self.subTest(mid=mid, size=len(bad_body)), self.assertRaises(ValueError):
                    decode(request(mid, bad_body), ACTOR)

    def test_select_and_reset_replies(self):
        self.assertEqual((wire.SELECT_REPLY, wire.RESET_REPLY), (0x811E, 0x8126))
        for mid, encode in ((0x811E, wire.select_result), (0x8126, wire.reset_result)):
            for error in (0, -120008):
                packet = encode(error)
                self.assertEqual(packet, struct.pack('>IIIi', 16, mid, mid, error))
                self.assert_native(packet[8:], 'Ii', mid, error)

    def test_spin_hit_and_bonus_are_separate_fields(self):
        self.assertEqual(wire.SPIN_REPLY, 0x8120)
        for args, expected in (((0, 352), (0, 352, 0, 0)),
                               ((-120008,), (-120008, 0, 0, 0)),
                               ((0, 0x80000001, 0x80000002, 0xFFFFFFFF),
                                (0, 0x80000001, 0x80000002, 0xFFFFFFFF))):
            with self.subTest(args=args):
                packet = wire.spin_result(*args)
                self.assertEqual(packet, struct.pack('>IIIiIII', 28, 0x8120, 0x8120, *expected))
                self.assert_native(packet[8:], 'IiIII', 0x8120, *expected)
                self.assertNotEqual(CPU(packet[8:-1]).run(0x3CC80F0)[0], 0)
