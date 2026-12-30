"""仅核验新增十榜的空条目，oracle 为历史原生解码指令。"""
import hashlib
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'static'), str(ROOT / 'static/mall')]
from emulate_empty_actor import CPU, NeedString, OUTPUT, STREAM, m
from native_ranking_protocol import encode_entry
from skill_protocol import response

ACTOR = 0x8123456789ABCDEF
ENTRY_LENGTHS = {35: 36, 108: 14, 109: 14, 110: 14, 111: 14,
                 116: 33, 117: 33, 149: 36, 200: 14, 201: 26}
UNION_BOARDS = (116, 117)
CSTRING_BOARDS = (35, 116, 117, 149)


class RankingAdditionalEntriesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if hashlib.sha256(m.DUMP).hexdigest() != 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061':
            raise ValueError('新增排行条目 oracle 的历史 DX12 dump 身份不符')

    def decode_entry(self, board, body):
        cpu = CPU(body)
        cpu.put('rdx', board)
        cpu.put('r8', STREAM)
        self.assertEqual(cpu.run(0x3a1e8e0), (0, ENTRY_LENGTHS[board]))
        return cpu

    def test_empty_entries_have_exact_native_lengths_and_subjects(self):
        for board, length in ENTRY_LENGTHS.items():
            with self.subTest(board=board):
                body = encode_entry(board, ACTOR, 0, {})
                self.assertEqual(len(body), length)
                if board in (35, 149):
                    expected = struct.pack('>QI', ACTOR, 1) + b'\0' + bytes(23)
                    decoded_length = 0x3f
                elif board in UNION_BOARDS:
                    expected = bytes(8) + struct.pack('>I', 1) + b'\0' + bytes(20)
                    decoded_length = 0x3c
                else:
                    expected = struct.pack('>Q', ACTOR) + bytes(length - 8)
                    decoded_length = length
                self.assertEqual(body, expected)
                cpu = self.decode_entry(board, body)
                subject = 0 if board in UNION_BOARDS else ACTOR
                self.assertEqual(cpu.read(OUTPUT, 8), subject)
                self.assertEqual(cpu.bytes(OUTPUT + 8, decoded_length - 8),
                                 bytes(decoded_length - 8))

    def test_union_dispatch_uses_observed_native_subdecoders(self):
        for board in ENTRY_LENGTHS:
            with self.subTest(board=board):
                cpu = self.decode_entry(board, encode_entry(board, ACTOR, 0, {}))
                if board in (35, 149):
                    expected = [('0x3a1eaa9', '0x3a19100'),
                                ('0x3a19110', '0x39b29f0'),
                                ('0x3a1eabd', '0x38f3320')]
                elif board in UNION_BOARDS:
                    expected = [('0x3a1f41f', '0x3a19580'),
                                ('0x3a19590', '0x39b3230'),
                                ('0x3a1ea5f', '0x38e8430')]
                elif board == 201:
                    expected = [('0x3a1eeb6', '0x3a1d070')]
                else:
                    site = ('0x3a1f3a5' if board in (108, 109) else
                            '0x3a1f3d4' if board in (110, 111) else '0x3a1ee91')
                    expected = [(site, '0x3a19970')]
                calls = [(call[0], call[1]) for call in cpu.calls]
                for call in expected:
                    self.assertIn(call, calls)

    def test_nonzero_scores_and_metadata_cannot_populate_empty_fields(self):
        metadata = dict(career=9, duration=123, last_rank=7, balance=999999,
                        level=42, wave=18, family=dict(id=ACTOR),
                        union=dict(id=ACTOR))
        for board in ENTRY_LENGTHS:
            for score in (1, 2**63 + 123):
                with self.subTest(board=board, score=score):
                    self.assertEqual(encode_entry(board, ACTOR, score, metadata),
                                     encode_entry(board, ACTOR, 0, {}))

    def test_decoder_consumes_only_the_exact_entry(self):
        for board in ENTRY_LENGTHS:
            with self.subTest(board=board):
                body = encode_entry(board, ACTOR, 0, {})
                self.decode_entry(board, body + b'\xa5' * 8)

    def test_every_truncated_entry_is_rejected(self):
        for board in ENTRY_LENGTHS:
            body = encode_entry(board, ACTOR, 0, {})
            for length in range(len(body)):
                with self.subTest(board=board, length=length):
                    cpu = CPU(body[:length])
                    cpu.put('rdx', board)
                    cpu.put('r8', STREAM)
                    result, consumed = cpu.run(0x3a1e8e0)
                    self.assertEqual(result, 0xfffffffe)
                    self.assertLessEqual(consumed, length)

    def test_native_cstrings_require_one_terminal_nul(self):
        for board in CSTRING_BOARDS:
            body = encode_entry(board, ACTOR, 0, {})
            self.assertEqual(body[8:13], b'\0\0\0\1\0')
            for label, damaged, error in (
                    ('unterminated', body[:12] + b'A' + body[13:], 0xfffffffb),
                    ('extra_nul', body[:8] + struct.pack('>I', 2) + b'\0\0' + body[13:], 0xfffffffb),
                    ('over_capacity', body[:8] + struct.pack('>I', 33) + bytes(33) + body[13:], 0xfffffffd)):
                with self.subTest(board=board, label=label):
                    cpu = CPU(damaged)
                    cpu.put('rdx', board)
                    cpu.put('r8', STREAM)
                    self.assertEqual(cpu.run(0x3a1e8e0)[0], error)
            with self.subTest(board=board, label='zero_length'):
                cpu = CPU(body[:8] + bytes(4) + body[12:])
                cpu.put('rdx', board)
                cpu.put('r8', STREAM)
                # CPU 用 NeedString 截获原生 -4；测试不修补输入。
                with self.assertRaises(NeedString) as error:
                    cpu.run(0x3a1e8e0)
                self.assertEqual(error.exception.args, (8,))

    def test_complete_self_packets_decode_for_both_periods(self):
        for board, length in ENTRY_LENGTHS.items():
            for period in (1, 2):
                with self.subTest(board=board, period=period):
                    entry = encode_entry(board, ACTOR, 0, {})
                    packet = response(0x38aa, struct.pack('>IIiH', board, period, 0, 0) + entry)
                    self.assertEqual(len(packet), 26 + length)
                    self.assertEqual(struct.unpack_from('>III', packet),
                                     (len(packet), 0x38aa, 0x38aa))
                    # 运输头之后从原生消息selector开始，经过消息和榜型两级分派。
                    cpu = CPU(packet[8:])
                    self.assertEqual(cpu.run(0x3c0c020), (0, len(packet) - 8))
                    self.assertEqual(cpu.read(OUTPUT, 4), 0x38aa)
                    base = OUTPUT + 4
                    self.assertEqual(cpu.read(base, 4), board)
                    self.assertEqual(cpu.read(base + 4, 4), period)
                    self.assertEqual(cpu.read(base + 8, 4), 0)
                    self.assertEqual(cpu.read(base + 12, 2), 0)
                    self.assertEqual(cpu.read(base + 14, 8),
                                     0 if board in UNION_BOARDS else ACTOR)
                    targets = [call[1] for call in cpu.calls]
                    self.assertIn('0x3a21fb0', targets)

    def test_every_truncated_self_packet_is_rejected(self):
        for board in ENTRY_LENGTHS:
            for period in (1, 2):
                entry = encode_entry(board, ACTOR, 0, {})
                message = struct.pack('>IIIiH', 0x38aa, board, period, 0, 0) + entry
                for length in range(len(message)):
                    with self.subTest(board=board, period=period, length=length):
                        cpu = CPU(message[:length])
                        result, consumed = cpu.run(0x3c0c020)
                        self.assertEqual(result, 0xfffffffe)
                        self.assertLessEqual(consumed, length)

    def test_unrelated_board_remains_unsupported(self):
        with self.assertRaisesRegex(ValueError, '尚未定义榜型 999'):
            encode_entry(999, ACTOR, 0, {})


if __name__ == '__main__':
    unittest.main()
