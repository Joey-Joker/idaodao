from pathlib import Path
import json
import struct
import sys
import unittest
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import native_ranking_queries as ranking

ACTOR = 281475032260660
CAPTURE = ROOT / 'offline_sessions/8f1f728ef3224c1e9498d05c41cc63bf.server.jsonl'


def request(mid, body, actor=ACTOR):
    return struct.pack('>IIIIQI', 28 + len(body), mid, 0, 7, actor, mid) + body


def captured_requests():
    with CAPTURE.open(encoding='utf-8') as stream:
        return [(line, row['mid'], bytes.fromhex(row['hex']))
                for line, text in enumerate(stream, 1)
                if (row := json.loads(text)).get('kind') == 'request'
                and row.get('mid') in ranking.REQUESTS]


def actor_fixture():
    # 原生子 decoder 验证的最小外观；唯一必需 CString 位于 486。
    appearance = bytes(486) + struct.pack('>I', 1) + bytes(1)
    return ranking.encode_actor(ACTOR, '天涯', -7, appearance, 3, 1, '明月', bytes(474))


class RankingQueriesTests(unittest.TestCase):
    def test_summary_layout_includes_versions_and_empty_board(self):
        body = (struct.pack('>iIIIiii', -3, 2, 158, 1, -11, 123456, 321)
                + struct.pack('>II', 159, 0))
        self.assertEqual(ranking.build_summary([(158, [(-11, 123456, 321)]), (159, [])],
                                               result=-3),
                         struct.pack('>III', 12 + len(body), 0x38BA, 0x38BA) + body)

    def test_period_layout_has_instances_refresh_and_no_return_code(self):
        instance = actor_fixture()
        packet = ranking.build_period(158, 2, [instance], 234567)
        self.assertEqual(packet[12:], struct.pack('>Iii', 158, 2, 1) + instance
                         + struct.pack('>i', 234567))
        self.assertEqual(instance[:19], struct.pack('>QI', ACTOR, 7) + '天涯'.encode() + b'\0')
        self.assertEqual(struct.unpack_from('>i', instance, 19), (-7,))
        self.assertEqual(len(ranking.build_period(158, 2, [], 0)), 28)

    def test_batch_layout_uses_unsigned_short_rank_and_no_return_code(self):
        packet = ranking.build_batch([(158, 2, 65535), (159, -1, 0)])
        self.assertEqual(packet, struct.pack('>IIIiIiHIiH', 36, 0x38C0, 0x38C0,
                                            2, 158, 2, 65535, 159, -1, 0))

    def test_decode_preserves_order_duplicates_and_signed_fields(self):
        self.assertEqual(ranking.decode_request(ranking.SUMMARY, request(ranking.SUMMARY,
                         struct.pack('>4i', 3, 158, -1, 158)), ACTOR), (158, -1, 158))
        self.assertEqual(ranking.decode_request(ranking.PERIOD, request(ranking.PERIOD,
                         struct.pack('>Ii', 0xFFFFFFFF, -2)), ACTOR), (0xFFFFFFFF, -2))
        pairs = ((158, 2), (159, 1), (158, 2))
        body = struct.pack('>i', 3) + b''.join(struct.pack('>Ii', *pair) for pair in pairs)
        self.assertEqual(ranking.decode_request(ranking.BATCH, request(ranking.BATCH, body),
                                                ACTOR), pairs)

    def test_empty_request_arrays_are_native_valid(self):
        for mid in (ranking.SUMMARY, ranking.BATCH):
            self.assertEqual(ranking.decode_request(mid, request(mid, bytes(4)), ACTOR), ())

    def test_native_count_limits_and_exact_lengths(self):
        for mid, maximum, row in ((ranking.SUMMARY, 35, struct.pack('>i', 158)),
                                  (ranking.BATCH, 253, struct.pack('>Ii', 158, 2))):
            body = struct.pack('>i', maximum) + row * maximum
            self.assertEqual(len(ranking.decode_request(mid, request(mid, body), ACTOR)), maximum)
            for bad in (struct.pack('>i', -1), struct.pack('>i', maximum + 1) + row * (maximum + 1),
                        body[:-1], body + b'x', b''):
                with self.subTest(mid=hex(mid), length=len(bad)), self.assertRaises(ValueError):
                    ranking.decode_request(mid, request(mid, bad), ACTOR)
        for body in (bytes(7), bytes(9)):
            with self.assertRaises(ValueError):
                ranking.decode_request(ranking.PERIOD, request(ranking.PERIOD, body), ACTOR)

    def test_envelope_and_actor_mismatch_are_rejected(self):
        packet = request(ranking.PERIOD, struct.pack('>Ii', 158, 2))
        bad_selector = packet[:24] + struct.pack('>I', ranking.BATCH) + packet[28:]
        for bad, actor in ((packet, ACTOR + 1), (packet[:-1], ACTOR),
                           (bad_selector, ACTOR), (packet[:20], ACTOR)):
            with self.assertRaises(ValueError):
                ranking.decode_request(ranking.PERIOD, bad, actor)

    def test_response_limits_and_scalar_widths(self):
        for call in (lambda: ranking.build_summary([(158, [])] * 36),
                     lambda: ranking.build_summary([(158, [(1, 2, 3)] * 13)]),
                     lambda: ranking.build_period(158, 1, [b''] * 21, 0),
                     lambda: ranking.build_batch([(158, 2, 0)] * 254),
                     lambda: ranking.build_batch([(158, 2, 65536)]),
                     lambda: ranking.build_batch([(158, 2, -1)])):
            with self.assertRaises((ValueError, struct.error)):
                call()

    def test_actor_string_native_utf8_bounds(self):
        args = (1, b'a' * 31, 0, b'', 0, 0, b'', b'')
        self.assertIn(struct.pack('>I', 32) + b'a' * 31 + b'\0', ranking.encode_actor(*args))
        for name in (b'a' * 32, '天' * 11, b'a\0b'):
            with self.assertRaises(ValueError):
                ranking.encode_actor(1, name, 0, b'', 0, 0, b'', b'')
            with self.assertRaises(ValueError):
                ranking.encode_actor(1, b'', 0, b'', 0, 0, name, b'')

    def test_handle_uses_explicit_source_and_preserves_query_order(self):
        source = Mock()
        source.versions.return_value = [(10, 20, 30)]
        source.self_rank.side_effect = [65535, 0]
        source.period_actors.return_value = ([actor_fixture()], 40)
        summary, = ranking.handle(ranking.SUMMARY, request(ranking.SUMMARY,
                                  struct.pack('>3i', 2, 158, 158)), ACTOR, source)
        self.assertEqual(summary, ranking.build_summary([(158, [(10, 20, 30)])] * 2))
        self.assertEqual(source.versions.call_count, 2)
        periodic, = ranking.handle(ranking.PERIOD, request(ranking.PERIOD,
                                   struct.pack('>Ii', 158, 2)), ACTOR, source)
        self.assertEqual(periodic, ranking.build_period(158, 2, [actor_fixture()], 40))
        source.period_actors.assert_called_once_with(158, 2)
        body = struct.pack('>iIiIi', 2, 158, 2, 159, 1)
        batch, = ranking.handle(ranking.BATCH, request(ranking.BATCH, body), ACTOR, source)
        self.assertEqual(batch, ranking.build_batch([(158, 2, 65535), (159, 1, 0)]))
        self.assertEqual([call.args for call in source.self_rank.call_args_list], [(158, 2), (159, 1)])

    def test_malformed_and_unrelated_do_not_call_source(self):
        source = Mock()
        self.assertIsNone(ranking.handle(0x38A7, b'', ACTOR, source))
        self.assertEqual(ranking.handle(ranking.PERIOD, b'', ACTOR, source), [])
        self.assertEqual(source.mock_calls, [])

    def test_source_failures_are_exposed(self):
        source = Mock()
        source.versions.side_effect = RuntimeError('缺少榜单版本快照')
        with self.assertRaisesRegex(RuntimeError, '缺少榜单版本快照'):
            ranking.handle(ranking.SUMMARY, request(ranking.SUMMARY,
                           struct.pack('>ii', 1, 158)), ACTOR, source)

    def test_original_capture_35_boards_and_88_previous_periods(self):
        records = captured_requests()
        self.assertEqual([line for line, _, _ in records], [40, 126, 1200, 1781])
        for line, mid, inner in records:
            decoded = ranking.decode_request(mid, inner, int.from_bytes(inner[16:24], 'big'))
            self.assertEqual(len(decoded), 35 if mid == ranking.SUMMARY else 88)
            if mid == ranking.SUMMARY:
                self.assertEqual(decoded[:6], (106, 63, 153, 162, 158, 159))
                self.assertEqual(decoded[-5:], (203, 204, 213, 214, 218))
            else:
                self.assertEqual(decoded[0], (158, 2))
                self.assertEqual(decoded[-1], (218, 2))
                self.assertEqual({period for _, period in decoded}, {2})


class NativeCodecTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(ROOT / 'static/mall'))
        from emulate_empty_actor import CPU, OUTPUT, m
        cls.CPU, cls.OUTPUT, cls.native_reader = CPU, OUTPUT, m

    def test_version_selectors_match_native_enum_registration(self):
        for lea, value, name in ((0x1B000E2, ranking.VERSION_RUNTIME,
                                  b'E_RANK_BOARD_VERSION_RUNTIME'),
                                 (0x1B0014F, ranking.VERSION_SNAPSHOT,
                                  b'E_RANK_BOARD_VERSION_SNAPSHOT')):
            with self.subTest(value=value):
                self.assertEqual(self.native_reader.rd(lea, 3), bytes.fromhex('488d15'))
                target = lea + 7 + struct.unpack('<i', self.native_reader.rd(lea + 3, 4))[0]
                self.assertEqual(self.native_reader.rd(target, len(name) + 1), name + b'\0')
                self.assertEqual(self.native_reader.rd(lea + 7, 5), b'\xb9' + struct.pack('<I', value))

    def native(self, packet):
        # 从消息 selector 开始，经过真实 union 分发及其子 decoder。
        wire = packet[8:]
        cpu = self.CPU(wire)
        self.assertEqual(cpu.run(0x3C0C020), (0, len(wire)))
        return cpu

    def test_summary_native_decode_nonempty_and_maximum_versions(self):
        packet = ranking.build_summary([(158 + i, [(7, -10, 65535)] * 12) for i in range(35)])
        cpu = self.native(packet)
        self.assertEqual(cpu.read(self.OUTPUT + 8, 4), 35)
        self.assertEqual(cpu.read(self.OUTPUT + 12, 4), 158)
        self.assertEqual(cpu.read(self.OUTPUT + 16, 4), 12)
        self.assertEqual(cpu.read(self.OUTPUT + 20, 4), 7)
        self.native(ranking.build_summary([], result=-1))

    def test_period_native_decode_nonempty_actor_and_refresh(self):
        cpu = self.native(ranking.build_period(158, 2, [actor_fixture()], 123456))
        self.assertEqual(cpu.read(self.OUTPUT + 4, 4), 158)
        self.assertEqual(cpu.read(self.OUTPUT + 8, 4), 2)
        self.assertEqual(cpu.read(self.OUTPUT + 12, 4), 1)
        self.assertEqual(cpu.read(self.OUTPUT + 16, 8), ACTOR)
        self.assertEqual(cpu.read(self.OUTPUT + 12 + 0x1777C, 4), 123456)
        self.native(ranking.build_period(158, 2, [], 0))

    def test_batch_native_decode_maximum_count_and_rank(self):
        cpu = self.native(ranking.build_batch([(158, 2, 65535)] * 253))
        self.assertEqual(cpu.read(self.OUTPUT + 4, 4), 253)
        self.assertEqual(cpu.read(self.OUTPUT + 16, 2), 65535)
        self.native(ranking.build_batch([]))

    def test_native_array_limits_and_truncated_responses(self):
        self.native(ranking.build_period(158, 2, [actor_fixture()] * 20, 123456))
        invalid = [
            struct.pack('>Iii', 0x38BA, 0, 36),
            struct.pack('>IiiII', 0x38BA, 0, 1, 158, 13),
            struct.pack('>IIii', 0x38BE, 158, 2, 21),
            struct.pack('>Ii', 0x38C0, 254),
        ]
        for packet in (ranking.build_summary([(158, [(7, 8, 9)])]),
                       ranking.build_period(158, 2, [actor_fixture()], 123456),
                       ranking.build_batch([(158, 2, 65535)])):
            invalid.append(packet[8:-1])
        for wire in invalid:
            with self.subTest(wire=wire[:20].hex()):
                self.assertNotEqual(self.CPU(wire).run(0x3C0C020)[0], 0)

    def test_original_requests_consume_all_native_bytes(self):
        for line, mid, inner in captured_requests():
            with self.subTest(line=line, mid=hex(mid)):
                wire = inner[24:]
                self.assertEqual(self.CPU(wire).run(0x3C0C020), (0, len(wire)))
        body = struct.pack('>Ii', 158, 2)
        wire = request(ranking.PERIOD, body)[24:]
        self.assertEqual(self.CPU(wire).run(0x3C0C020), (0, len(wire)))


if __name__ == '__main__':
    unittest.main()
