"""完整请求边界与原客户端解码器交叉验证；仅解释历史字节。"""
from dataclasses import replace
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'static/mall')]
import native_player_combat_protocol as wire
from emulate_empty_actor import CPU, OUTPUT, STREAM

ACTOR = 0x1000000001234
PEER = 0x1000000005678


def request(mid, body, actor=ACTOR, tick=0xFFFFFFFF):
    return struct.pack('>IIIIQI', 28 + len(body), mid, 0, tick, actor, mid) + body


class PlayerCombatProtocolTests(unittest.TestCase):
    def info(self, foes=()):
        return wire.PkInfo(3, 1025, 1, 50, -1, 2, 3, 0, 1, 0, foes)

    def native(self, packet, mid, address, expected):
        self.assertEqual(struct.unpack_from('>III', packet), (len(packet), mid, mid))
        body = packet[12:]
        cpu = CPU(body)
        if mid in (wire.DUEL_ACTION, wire.DUEL_RESULT, wire.DUEL_EVENT):
            cpu.put('rdx', mid)
            cpu.put('r8', STREAM)
        self.assertEqual(cpu.run(address), (0, len(body)))
        self.assertEqual(cpu.bytes(OUTPUT, len(expected)), expected)

    def test_mode_request_keeps_original_signed_values(self):
        for mode in (-2**31, -1, 0, 1, 3, 5, 8, 2**31 - 1):
            with self.subTest(mode=mode):
                packet = request(wire.PK_MODE_REQUEST, struct.pack('>i', mode))
                self.assertEqual(wire.decode_request(wire.PK_MODE_REQUEST, packet, ACTOR), dict(mode=mode))
                cpu = CPU(packet[28:])
                self.assertEqual(cpu.run(0x38F24D0), (0, 4))
                self.assertEqual(cpu.bytes(OUTPUT, 4), struct.pack('<i', mode))

    def test_duel_action_requests_match_original_union(self):
        for action in (0, 1, 2):
            body = struct.pack('>BQ', action, PEER)
            packet = request(wire.DUEL_ACTION, body)
            self.assertEqual(wire.decode_request(wire.DUEL_ACTION, packet, ACTOR), dict(action=action, peer=PEER))
            self.native(wire.response(wire.DUEL_ACTION, body), wire.DUEL_ACTION,
                        0x3C1F900, struct.pack('<BQ', action, PEER))

    def test_request_rejects_truncated_extra_wrong_header_and_owner(self):
        for mid, body in ((wire.PK_MODE_REQUEST, struct.pack('>i', 3)),
                          (wire.DUEL_ACTION, struct.pack('>BQ', 0, PEER))):
            packet = request(mid, body)
            malformed = [packet[:cut] for cut in range(len(packet))]
            malformed += [packet + b'\0', bytearray(packet), request(mid, body, actor=PEER)]
            for offset in (0, 4, 8, 16, 24):
                changed = bytearray(packet)
                changed[offset] ^= 1
                malformed.append(bytes(changed))
            for bad in malformed:
                with self.subTest(mid=mid, packet=bad):
                    with self.assertRaises(ValueError):
                        wire.decode_request(mid, bad, ACTOR)
        with self.assertRaises(ValueError):
            wire.decode_request(0xC79, request(0xC79, b'\0' * 8), ACTOR)
        with self.assertRaises(ValueError):
            wire.decode_request(wire.PK_MODE_REQUEST, request(wire.PK_MODE_REQUEST, b'\0' * 4), 0)

    def test_duel_request_rejects_unknown_action_and_zero_peer(self):
        for action, peer in ((3, PEER), (255, PEER), (0, 0)):
            with self.assertRaises(ValueError):
                wire.decode_request(wire.DUEL_ACTION, request(wire.DUEL_ACTION, struct.pack('>BQ', action, peer)), ACTOR)

    def test_mode_result_original_decoder_and_ranges(self):
        for result, mode in ((0, 1), (0, 3), (-123, 8), (-2**31, 2**31 - 1)):
            self.native(wire.mode_result(result, mode), wire.PK_MODE_RESULT,
                        0x38F3320, struct.pack('<ii', result, mode))
        for result, mode in ((True, 1), (0, False), (2**31, 1), (0, -2**31 - 1)):
            with self.assertRaises(ValueError):
                wire.mode_result(result, mode)

    def test_pk_zero_one_and_maximum_foes_original_decoder(self):
        for count in (0, 1, 80):
            foes = tuple(PEER + i for i in range(count))
            info = self.info(foes)
            decoded = struct.pack('<BHBHbBBBBBB', 3, 1025, 1, 50, -1, 2, 3, 0, 1, 0, count)
            decoded += b''.join(struct.pack('<Q', foe) for foe in foes)
            body = wire.pk_info(info)
            cpu = CPU(body)
            self.assertEqual(cpu.run(0x3AC22C0), (0, len(body)))
            self.assertEqual(cpu.bytes(OUTPUT, len(decoded)), decoded)
            self.native(wire.pk_update(ACTOR, info), wire.PK_UPDATE, 0x3ADE570,
                        struct.pack('<QBBB', ACTOR, 1, 0, 6) + decoded)

    def test_pk_boundaries_keep_signed_rule_state_and_byte_fields(self):
        info = wire.PkInfo(255, 65535, 255, 65535, -128, 255, 255, 255, 255, 255)
        expected = struct.pack('<BHBHbBBBBBB', 255, 65535, 255, 65535, -128, 255, 255, 255, 255, 255, 0)
        self.native(wire.pk_update(ACTOR, info), wire.PK_UPDATE, 0x3ADE570,
                    struct.pack('<QBBB', ACTOR, 1, 0, 6) + expected)
        for changes in (dict(mode=256), dict(pk_value=-1), dict(temp_time=65536),
                        dict(temp_name=True), dict(rule_state=-129), dict(rule_state=128),
                        dict(peace=256), dict(foes=(PEER,) * 81), dict(foes=(0,)),
                        dict(foes=(2**64,))):
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    wire.pk_info(replace(self.info(), **changes))

    def test_pk_original_decoder_rejects_excess_count_and_truncation(self):
        base = wire.pk_info(self.info())[:-1]
        for body, status in ((base + b'\x51' + struct.pack('>Q', PEER) * 81, 0xFFFFFFF9),
                             (wire.pk_info(self.info((PEER,)))[:-1], 0xFFFFFFFE)):
            cpu = CPU(body)
            self.assertEqual(cpu.run(0x3AC22C0)[0], status)

    def test_duel_results_original_decoder(self):
        for action in (0, 1, 2):
            for result in (0, -17):
                self.native(wire.duel_result(action, result, PEER), wire.DUEL_RESULT,
                            0x3C1F900, struct.pack('<BiQ', action, result, PEER))

    def test_duel_invite_start_finish_original_decoder(self):
        for event in (0, 2):
            self.native(wire.duel_event(event, PEER), wire.DUEL_EVENT,
                        0x3C1F900, struct.pack('<BQ', event, PEER))
        self.native(wire.duel_event(3, PEER, reason=-27), wire.DUEL_EVENT,
                    0x3C1F900, struct.pack('<BiQ', 3, -27, PEER))

    def test_duel_event_rejects_wrong_variant_and_missing_reason(self):
        for event, peer, reason in ((1, PEER, None), (3, PEER, None), (0, PEER, 0),
                                    (2, PEER, 0), (3, PEER, 2**31), (True, PEER, None),
                                    (2, 0, None)):
            with self.assertRaises(ValueError):
                wire.duel_event(event, peer, reason=reason)
        for action, result, peer in ((3, 0, PEER), (0, True, PEER), (0, 0, -1)):
            with self.assertRaises(ValueError):
                wire.duel_result(action, result, peer)

    def test_cancel_invite_original_decoder_keeps_both_roles(self):
        self.native(wire.duel_cancel(-23, ACTOR, PEER), wire.DUEL_EVENT,
                    0x3C1F900, struct.pack('<BiQQ', 1, -23, ACTOR, PEER))
        body = wire.duel_cancel(0, ACTOR, PEER)[12:]
        for cut, consumed in ((5, 5), (13, 13), (20, 13)):
            cpu = CPU(body[:cut])
            cpu.put('rdx', wire.DUEL_EVENT)
            cpu.put('r8', STREAM)
            self.assertEqual(cpu.run(0x3C1F900), (0xFFFFFFFE, consumed))
        for reason, inviter, invitee in ((None, ACTOR, PEER), (2**31, ACTOR, PEER),
                                        (0, 0, PEER), (0, ACTOR, 0)):
            with self.assertRaises(ValueError):
                wire.duel_cancel(reason, inviter, invitee)

    def test_finish_original_decoder_requires_counterpart_rid(self):
        body = wire.duel_event(3, PEER, reason=0)[12:]
        for cut in (5, 12):
            cpu = CPU(body[:cut])
            cpu.put('rdx', wire.DUEL_EVENT)
            cpu.put('r8', STREAM)
            self.assertEqual(cpu.run(0x3C1F900), (0xFFFFFFFE, 5))


if __name__ == '__main__':
    unittest.main()
