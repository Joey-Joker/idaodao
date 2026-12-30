"""Check the item-call wire contract against the retained DX12 decoders."""

import struct
import unittest

import native_rally_protocol as rally
from static.jingmai.select_codec import select
from static.mall.emulate_empty_actor import CPU, OUTPUT

CALLER = 0x1000000000064
RECIPIENT = CALLER + 1
GROUP = 0xA400000000000123
MAP_ID = 10004


def owner_request(body, actor=RECIPIENT):
    return struct.pack(">IIIIQI", 28 + len(body), 0x4F11, 0, 123, actor, 0x4F11) + body


class RallyWireTest(unittest.TestCase):
    def assert_original(self, leaf, body, fields):
        cpu = CPU(body)
        self.assertEqual(cpu.run(leaf), (0, len(body)))
        for offset, size, expected in fields:
            self.assertEqual(cpu.read(OUTPUT + offset, size), expected & ((1 << (size * 8)) - 1))
        for length in range(len(body)):
            self.assertNotEqual(CPU(body[:length]).run(leaf)[0], 0)
        return cpu

    def assert_response(self, packet, opcode):
        self.assertEqual(struct.unpack_from(">III", packet), (len(packet), opcode, opcode))
        return packet[12:]

    def test_original_item_call_dispatch_selects_the_expected_decoders(self):
        decoders = {
            0x4F11: 0x3A48260,
            0x4F12: 0x3A484E0,
            0x4F13: 0x3A48720,
            0x4F14: 0x3A48BB0,
            0x4F15: 0x3A49090,
            0x4F16: 0x3A49350,
            0x4F2A: 0x3A4B280,
        }
        for opcode, decoder in decoders.items():
            with self.subTest(opcode=opcode):
                self.assertEqual(select(opcode, start=0x3A4BB00)[1], decoder)

    def test_accept_requires_the_real_owner_and_matches_original_fields(self):
        for call_type, item in rally.ITEMS_BY_TYPE.items():
            with self.subTest(call_type=call_type):
                body = struct.pack(">BQIQi", call_type, GROUP, item, CALLER, MAP_ID)
                decoded = rally.decode_transport_request(owner_request(body), RECIPIENT)
                self.assertEqual(decoded, dict(call_type=call_type, group=GROUP, item=item,
                                               caller=CALLER, map_id=MAP_ID))
                self.assert_original(0x3A48260, body, (
                    (0, 1, call_type), (1, 8, GROUP), (10, 4, item), (14, 8, CALLER), (22, 4, MAP_ID)))
                with self.assertRaisesRegex(ValueError, "身份"):
                    rally.decode_transport_request(owner_request(body, actor=CALLER), RECIPIENT)
                for malformed in (body[:-1], body + bytes(1)):
                    with self.assertRaisesRegex(ValueError, "长度"):
                        rally.decode_transport_request(owner_request(malformed), RECIPIENT)
                other_item = rally.ITEMS_BY_TYPE[3 - call_type]
                with self.assertRaisesRegex(ValueError, "目标"):
                    rally.decode_transport_request(owner_request(
                        struct.pack(">BQIQi", call_type, GROUP, other_item, CALLER, MAP_ID)), RECIPIENT)

    def test_sender_response_keeps_item_limits_and_transport_result(self):
        for call_type, item in rally.ITEMS_BY_TYPE.items():
            with self.subTest(call_type=call_type):
                maximum, duration = (150, 30) if call_type == rally.GUILD else (300, 180)
                body = self.assert_response(rally.item_use_result(0, item, call_type, maximum, duration), 0x4F13)
                self.assert_original(0x3A48720, body, (
                    (0, 4, 0), (4, 4, item), (8, 1, call_type), (9, 4, maximum), (13, 4, duration)))
                error = -120008
                body = self.assert_response(rally.transport_result(error, call_type, GROUP, item), 0x4F12)
                self.assert_original(0x3A484E0, body, (
                    (0, 4, error), (4, 1, call_type), (5, 8, GROUP), (14, 4, item)))

    def test_invitation_preserves_utf8_sender_scope_and_recipient_count(self):
        name = "十二个字内的原帮派角色1"
        encoded = name.encode() + bytes(1)
        self.assertEqual(len(encoded), 35)
        with self.assertRaises(ValueError):
            rally.invitation(rally.GUILD, GROUP, 9554041, CALLER, name, MAP_ID,
                             sub_type=0, sub_data=0, reject_reply_in_battle=1)
        for call_type, item in rally.ITEMS_BY_TYPE.items():
            name = "帮派召集者的角色名称1"
            encoded = name.encode() + bytes(1)
            self.assertEqual(len(encoded), 32)
            subtypes = (0,) if call_type == rally.GUILD else (1, 2)
            for sub_type in subtypes:
                with self.subTest(call_type=call_type, sub_type=sub_type):
                    sub_data = 87605 if sub_type else 0
                    notice = rally.invitation(call_type, GROUP, item, CALLER, name, MAP_ID,
                                              sub_type=sub_type, sub_data=sub_data, reject_reply_in_battle=1)
                    body = self.assert_response(notice, 0x4F14)
                    cpu = self.assert_original(0x3A48BB0, body, (
                        (0, 1, call_type), (1, 8, GROUP), (10, 4, item), (14, 8, CALLER),
                        (54, 1, sub_type), (55, 4, sub_data), (59, 4, MAP_ID), (63, 4, 1)))
                    self.assertEqual(cpu.bytes(OUTPUT + 22, 32), encoded)
            for ended in (False, True):
                body = self.assert_response(rally.invitation_count(call_type, GROUP, item, 8, ended), 0x4F15)
                self.assert_original(0x3A49090, body, (
                    (0, 1, call_type), (1, 8, GROUP), (10, 4, item), (14, 4, 8), (18, 1, ended)))

    def test_actor_and_cooldown_sync_keep_distinct_time_pairs(self):
        rows = ((0, 0), (1561397720, 180), (1561397730, 300), (0, 0), (0, 0))
        body = self.assert_response(rally.cooldown_info(rows), 0x4F2A)
        values = tuple(value for row in rows for value in row)
        self.assert_original(0x3A4B280, body, tuple((4 * i, 4, value) for i, value in enumerate(values)))
        for call_type in rally.ITEMS_BY_TYPE:
            with self.subTest(call_type=call_type):
                body = self.assert_response(rally.actor_info(call_type, GROUP, 1561397750, 15, rows), 0x4F16)
                fields = ((0, 1, call_type), (1, 8, GROUP), (10, 4, 1561397750), (14, 4, 15))
                self.assert_original(0x3A49350, body,
                                     fields + tuple((18 + 4 * i, 4, value) for i, value in enumerate(values)))

if __name__ == "__main__":
    unittest.main()
