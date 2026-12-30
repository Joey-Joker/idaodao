"""用历史客户端实际解码指令验证榜型联合，避免 Python 编解码互证。"""
import hashlib
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'static'), str(ROOT / 'static/mall')]
from emulate_empty_actor import CPU, OUTPUT, STREAM, m
from native_ranking_protocol import encode_entry
import native_gongli_ranking as ranking
from static import test_gongli_ranking as fixtures

ACTOR = fixtures.ACTOR


class RankingEntryProtocolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if hashlib.sha256(m.DUMP).hexdigest() != 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061':
            raise ValueError('排行条目 oracle 的历史 DX12 dump 身份不符')

    def decode_entry(self, board, body):
        cpu = CPU(body)
        cpu.put('rdx', board)
        cpu.put('r8', STREAM)
        self.assertEqual(cpu.run(0x3a1e8e0), (0, len(body)))
        return cpu

    def test_all_supported_boards_have_native_decodable_empty_entries(self):
        for board in sorted(ranking.SUPPORTED_BOARDS):
            with self.subTest(board=board):
                self.decode_entry(board, encode_entry(board, ACTOR, 0, dict(career=0, duration=0)))

    def test_investment_and_charm_preserve_unsigned_64_bit_scores(self):
        score = 2**40 + 123
        for board in (91, 106):
            with self.subTest(board=board):
                cpu = self.decode_entry(board, encode_entry(board, ACTOR, score, {}))
                self.assertEqual(cpu.read(OUTPUT, 8), ACTOR)
                self.assertEqual(cpu.read(OUTPUT + 10, 8), score)

    def test_tower_preserves_round_career_and_duration(self):
        cpu = self.decode_entry(122, encode_entry(122, ACTOR, 105, dict(career=2, duration=37)))
        self.assertEqual(cpu.read(OUTPUT + 10, 2), 105)
        self.assertEqual(cpu.read(OUTPUT + 12, 2), 2)
        self.assertEqual(cpu.read(OUTPUT + 14, 4), 37)

    def test_shensi_preserves_unsigned_short_level(self):
        cpu = self.decode_entry(209, encode_entry(209, ACTOR, 180, {}))
        self.assertEqual(cpu.read(OUTPUT + 10, 2), 180)

    def test_family_entries_preserve_native_fields(self):
        name = '天涯明月刀'.encode('utf-8')
        score = 2**63 + 123
        for board, alliance in ((112, 5), (113, 6)):
            with self.subTest(board=board):
                family = dict(id=2**63 + 456, name='天涯明月刀', level=0x1234,
                              leader=2**63 + 789, alliance=alliance)
                body = encode_entry(board, family['id'], score, dict(family=family, last_rank=-9))
                self.assertEqual(body, struct.pack('>QI', family['id'], len(name) + 1) + name + b'\0'
                                 + struct.pack('>hQBhQ', 0x1234, family['leader'], alliance, -9, score))
                cpu = self.decode_entry(board, body)
                self.assertEqual(cpu.read(OUTPUT, 8), family['id'])
                self.assertEqual(cpu.bytes(OUTPUT + 8, len(name) + 1), name + b'\0')
                self.assertEqual(cpu.read(OUTPUT + 0x28, 2), 0x1234)
                self.assertEqual(cpu.read(OUTPUT + 0x2a, 8), family['leader'])
                self.assertEqual(cpu.read(OUTPUT + 0x32, 1), alliance)
                self.assertEqual(int.from_bytes(cpu.bytes(OUTPUT + 0x33, 2), 'little', signed=True), -9)
                self.assertEqual(cpu.read(OUTPUT + 0x35, 8), score)
                self.assertTrue(any(call[1] == '0x39b2eb0' for call in cpu.calls))

    def test_family_unknown_last_rank_defaults_to_zero(self):
        family = dict(id=ACTOR + 1, name='帮派', level=3, leader=ACTOR, alliance=5)
        for board in (112, 113):
            with self.subTest(board=board):
                cpu = self.decode_entry(board, encode_entry(board, family['id'], 42, dict(family=family)))
                self.assertEqual(cpu.read(OUTPUT + 0x33, 2), 0)
                self.assertEqual(cpu.read(OUTPUT + 0x35, 8), 42)

    def test_family_name_accepts_full_native_capacity(self):
        name = '月' * 10 + 'A'
        family = dict(id=ACTOR + 1, name=name, level=3, leader=ACTOR, alliance=6)
        for board in (112, 113):
            with self.subTest(board=board):
                body = encode_entry(board, family['id'], 42, dict(family=family, last_rank=200))
                self.assertEqual(struct.unpack_from('>I', body, 8)[0], 32)
                cpu = self.decode_entry(board, body)
                self.assertEqual(cpu.bytes(OUTPUT + 8, 32), name.encode('utf-8') + b'\0')
                self.assertEqual(cpu.read(OUTPUT + 0x28, 2), 3)
                self.assertEqual(cpu.read(OUTPUT + 0x33, 2), 200)
                self.assertEqual(cpu.read(OUTPUT + 0x35, 8), 42)

    def test_family_name_rejects_invalid_cstrings(self):
        for board in (112, 113):
            for name in ('A' * 32, '月' * 11, '帮\0派'):
                with self.subTest(board=board, name=name):
                    family = dict(id=ACTOR + 1, name=name, level=3, leader=ACTOR, alliance=5)
                    with self.assertRaisesRegex(ValueError, 'CString'):
                        encode_entry(board, family['id'], 42, dict(family=family))

    def test_family_entry_rejects_actor_as_family_subject(self):
        family = dict(id=ACTOR + 1, name='帮派', level=3, leader=ACTOR, alliance=5)
        for board in (112, 113):
            with self.subTest(board=board):
                with self.assertRaisesRegex(ValueError, '帮派编号'):
                    encode_entry(board, ACTOR, 42, dict(family=family))

    def test_family_entry_requires_all_family_fields(self):
        family = dict(id=ACTOR + 1, name='帮派', level=3, leader=ACTOR, alliance=5)
        for board in (112, 113):
            for field in family:
                with self.subTest(board=board, field=field):
                    incomplete = {key: value for key, value in family.items() if key != field}
                    with self.assertRaises(KeyError):
                        encode_entry(board, family['id'], 42, dict(family=incomplete))

    def test_unranked_family_entries_keep_zero_placeholder(self):
        expected = struct.pack('>QI', 0, 1) + b'\0' + bytes(21)
        for board in (112, 113):
            with self.subTest(board=board):
                body = encode_entry(board, ACTOR, 999, dict(last_rank=7))
                self.assertEqual(body, expected)
                cpu = self.decode_entry(board, body)
                self.assertEqual(cpu.bytes(OUTPUT, 0x3d), bytes(0x3d))

    def test_nonempty_family_list_and_personal_packets_decode(self):
        for board, alliance in ((112, 5), (113, 6)):
            for period in (1, 2):
                with self.subTest(board=board, period=period):
                    families = [dict(id=ACTOR + 1, name='天涯帮', level=3, leader=ACTOR, alliance=alliance),
                                dict(id=ACTOR + 2, name='月' * 10 + 'A', level=5,
                                     leader=ACTOR + 10, alliance=alliance)]
                    scores = (2**63 + 42, 123)
                    entries = [encode_entry(board, family['id'], score,
                                            dict(family=family, last_rank=index))
                               for index, (family, score) in enumerate(zip(families, scores), 1)]
                    listed = (struct.pack('>iIIiIII', 0, board, 0, period, 2, 1, 2)
                              + b''.join(entries) + struct.pack('>iQ', 123, 9))
                    cpu = CPU(listed)
                    self.assertEqual(cpu.run(0x3a21840), (0, len(listed)))
                    for index, family in enumerate(families):
                        base = OUTPUT + 28 + index * 0x17a
                        self.assertEqual(cpu.read(base, 8), family['id'])
                        self.assertEqual(cpu.read(base + 0x35, 8), scores[index])
                        self.assertEqual(cpu.read(base + 0x33, 2), index + 1)
                    personal = struct.pack('>IIiH', board, period, 0, 2) + entries[1]
                    cpu = CPU(personal)
                    self.assertEqual(cpu.run(0x3a21fb0), (0, len(personal)))
                    self.assertEqual(cpu.read(OUTPUT + 14, 8), families[1]['id'])
                    self.assertEqual(cpu.read(OUTPUT + 14 + 0x35, 8), scores[1])

    def test_full_current_and_previous_list_and_personal_packets_decode(self):
        fixture = fixtures.GongliRankingTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        charm = patch('wardrobe_achievements.role_charm', return_value=123)
        charm.start()
        self.addCleanup(charm.stop)
        fixture.session.active[2].store.state.travel = {}
        for board in sorted(ranking.SUPPORTED_BOARDS):
            for period in (1, 2):
                with self.subTest(board=board, period=period):
                    listed, = fixture.handle(ranking.DATA, struct.pack('>IiIIQ', board, period, 1, 10, 0))
                    personal, = fixture.handle(ranking.SELF, struct.pack('>Ii', board, period))
                    for packet, decoder in ((listed, 0x3a21840), (personal, 0x3a21fb0)):
                        cpu = CPU(packet[12:])
                        self.assertEqual(cpu.run(decoder), (0, len(packet) - 12))


if __name__ == '__main__':
    unittest.main()
