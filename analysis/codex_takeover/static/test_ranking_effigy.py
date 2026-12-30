from pathlib import Path
import importlib.util
import struct
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import native_ranking_effigy as effigy


ACTOR = 0x10000034FA034
BOARDS = (63, 158, 159, 64, 106)
CAPTURED = bytes.fromhex(
    '00000034000038b5000000000000076f00010000034fa034000038b5'
    '000000050000003f0000009e0000009f000000400000006a')


def request(body, actor=ACTOR):
    return (struct.pack('>IIQQI', 28 + len(body), effigy.QUERY, 0, actor, effigy.QUERY)
            + body)


class EffigyTests(unittest.TestCase):
    def setUp(self):
        self.role = {'actor_id': ACTOR, 'career': 0}
        self.session = SimpleNamespace(
            role=self.role, active=[object()],
            profile={'_ratings': {'gongli': 100, 'zhanli': 50}})

    def handle(self, inner=CAPTURED, *, snapshot_ranks=None):
        return effigy.handle(effigy.QUERY, inner, self.session,
                             snapshot_ranks=snapshot_ranks)

    def test_captured_query(self):
        self.assertEqual(effigy.decode_query(CAPTURED), BOARDS)

    def test_query_zero_and_twenty(self):
        self.assertEqual(effigy.decode_query(request(bytes(4))), ())
        boards = tuple(range(-10, 10))
        self.assertEqual(effigy.decode_query(request(struct.pack('>i20i', 20, *boards))),
                         boards)

    def test_query_rejects_invalid_count_and_body_size(self):
        for body in (b'', b'\0', struct.pack('>i', -1), struct.pack('>i', 21),
                     struct.pack('>i', 1), struct.pack('>i', 0) + bytes(4),
                     struct.pack('>i', 1) + bytes(3)):
            with self.subTest(body=body.hex()), self.assertRaises(ValueError):
                effigy.decode_query(request(body))

    def test_query_rejects_invalid_envelope(self):
        for offset, value in ((0, 51), (4, 0x38B7), (24, 0x38B7)):
            inner = bytearray(CAPTURED)
            struct.pack_into('>I', inner, offset, value)
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                effigy.decode_query(inner)
        with self.assertRaises(ValueError):
            effigy.decode_query(CAPTURED[:27])

    def test_minimal_success_response(self):
        self.assertEqual(effigy.build_info_response(),
                         bytes.fromhex('00000014000038b6000038b60000000000000000'))

    def test_response_signed_fields_and_six_byte_stride(self):
        packet = effigy.build_info_response(((158, 1), (106, -1), (-63, -32768)),
                                            result=-7)
        self.assertEqual(struct.unpack_from('>III', packet), (38, 0x38B6, 0x38B6))
        self.assertEqual(packet[12:], struct.pack('>iiihihih',
                                                -7, 3, 158, 1, 106, -1, -63, -32768))

    def test_response_boundaries(self):
        self.assertEqual(len(effigy.build_info_response([(158, 32767)] * 20)), 140)
        with self.assertRaises(ValueError):
            effigy.build_info_response([(158, 1)] * 21)
        for board, rank in ((158, 32768), (158, -32769), (1 << 31, 1)):
            with self.subTest(board=board, rank=rank), self.assertRaises(struct.error):
                effigy.build_info_response(((board, rank),))

    def test_handler_returns_all_five_explicit_snapshot_ranks(self):
        snapshot = {63: 2, 158: 1, 159: 4, 64: 3, 106: 0}
        packet, = self.handle(snapshot_ranks=snapshot)
        self.assertEqual(struct.unpack_from('>IIIii', packet),
                         (50, 0x38B6, 0x38B6, 0, 5))
        self.assertEqual(tuple(struct.iter_unpack('>ih', packet[20:])),
                         ((63, 2), (158, 1), (159, 4), (64, 3), (106, 0)))

    def test_handler_does_not_substitute_current_ratings_for_missing_snapshot(self):
        self.session.profile['_ratings']['gongli'] = 987654
        self.assertEqual(self.handle(), [effigy.build_info_response()])

    def test_handler_preserves_order_and_duplicates(self):
        body = struct.pack('>i4i', 4, 106, 158, 106, 159)
        packet, = self.handle(request(body), snapshot_ranks={106: 3, 158: 1, 159: 2})
        self.assertEqual(tuple(struct.iter_unpack('>ih', packet[20:])),
                         ((106, 3), (158, 1), (106, 3), (159, 2)))

    def test_handler_preserves_explicit_zero_rank_including_flower_boards(self):
        packet, = self.handle(snapshot_ranks=dict.fromkeys(BOARDS, 0))
        self.assertEqual(tuple(struct.iter_unpack('>ih', packet[20:])),
                         tuple((board, 0) for board in BOARDS))

    def test_handler_partial_snapshot_and_empty_queries(self):
        packet, = self.handle(snapshot_ranks={63: 4, 64: 0, 999: 1})
        self.assertEqual(tuple(struct.iter_unpack('>ih', packet[20:])), ((63, 4), (64, 0)))
        self.assertEqual(self.handle(request(bytes(4)), snapshot_ranks={63: 1}),
                         [effigy.build_info_response()])
        self.assertEqual(self.handle(snapshot_ranks={}), [effigy.build_info_response()])

    def test_handler_rejects_malformed_and_foreign_actor(self):
        self.assertEqual(self.handle(request(struct.pack('>i', 21))), [])
        self.assertEqual(self.handle(request(bytes(4), actor=ACTOR + 1)), [])

    def test_handler_requires_active_role(self):
        self.session.active = []
        self.assertEqual(self.handle(), [])
        self.session.role = None
        self.assertEqual(self.handle(), [])

    def test_unrelated_opcode_is_not_handled(self):
        self.assertIsNone(effigy.handle(0x38B7, CAPTURED, self.session))

    def test_invalid_supplied_rank_is_not_silently_replaced(self):
        with self.assertRaises(struct.error):
            self.handle(snapshot_ranks={158: 32768})


class EffigyNativeOracleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parent / 'mall/emulate_empty_actor.py'
        spec = importlib.util.spec_from_file_location('effigy_native_cpu', path)
        cls.native = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.native)

    def test_jump_table_maps_b5_and_b6_to_verified_decoders(self):
        for mid, decoder in ((0x38B5, 0x39864D0), (0x38B6, 0x3A244E0)):
            with self.subTest(mid=mid):
                slot = 0x3C0B604 + 4 * (mid - 0x38A5)
                case = 0x400000 + struct.unpack('<I', self.native.m.rd(slot, 4))[0]
                self.assertEqual(self.native.m.rd(case, 4), bytes.fromhex('498bd0e8'))
                target = case + 8 + struct.unpack('<i', self.native.m.rd(case + 4, 4))[0]
                self.assertEqual(target, decoder)

    def test_printer_table_distinguishes_snapshot_queries_from_effigy(self):
        names = {0x38B5: b'[stSnapshot_rank_batch_query_req]',
                 0x38B6: b'[stSnapshot_rank_batch_query_rsp]',
                 0x38BD: b'[stEffigy_info_req]', 0x38BE: b'[stEffigy_info_rsp]'}
        for mid, name in names.items():
            with self.subTest(mid=mid):
                slot = 0x3C0BF80 + 4 * (mid - 0x38A5)
                case = 0x400000 + struct.unpack('<I', self.native.m.rd(slot, 4))[0]
                lea = case + 0x1A
                self.assertEqual(self.native.m.rd(lea, 3), bytes.fromhex('4c8d05'))
                target = lea + 7 + struct.unpack('<i', self.native.m.rd(lea + 3, 4))[0]
                self.assertEqual(self.native.m.rd(target, len(name) + 1), name + b'\0')

    def test_generated_responses_decode_and_consume_completely(self):
        examples = ((), ((158, 1), (159, 2), (106, 3)),
                    ((-63, -32768), (106, 32767)),
                    tuple((i, i + 1) for i in range(20)))
        for entries in examples:
            for result in (0, -7):
                wire = effigy.build_info_response(entries, result=result)[12:]
                expected = struct.pack('<ii', result, len(entries))
                expected += b''.join(struct.pack('<ih', *row) for row in entries)
                for decoder in (0x3A244E0, 0x3C0B350):
                    with self.subTest(count=len(entries), result=result, decoder=decoder):
                        cpu = self.native.CPU(wire)
                        if decoder == 0x3C0B350:
                            cpu.reg['rdx'] = effigy.INFO
                            cpu.reg['r8'] = self.native.STREAM
                        self.assertEqual(cpu.run(decoder), (0, len(wire)))
                        self.assertEqual(cpu.bytes(self.native.OUTPUT, len(expected)), expected)

    def test_captured_request_decodes_and_consumes_completely(self):
        wire = CAPTURED[28:]
        cpu = self.native.CPU(wire)
        self.assertEqual(cpu.run(0x39864D0), (0, len(wire)))
        self.assertEqual(cpu.bytes(self.native.OUTPUT, 24), struct.pack('<i5i', 5, *BOARDS))

    def test_native_decoder_rejects_counts_and_truncation(self):
        for count, error in ((-1, 0xFFFFFFFA), (21, 0xFFFFFFF9)):
            cpu = self.native.CPU(struct.pack('>ii', 0, count))
            self.assertEqual(cpu.run(0x3A244E0), (error, 8))
        wire = effigy.build_info_response(((158, 1),))[12:]
        for size in range(len(wire)):
            with self.subTest(size=size):
                error, cursor = self.native.CPU(wire[:size]).run(0x3A244E0)
                self.assertEqual(error, 0xFFFFFFFE)
                self.assertLessEqual(cursor, size)


if __name__ == '__main__':
    unittest.main()
