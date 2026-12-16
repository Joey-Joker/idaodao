"""任务协议以保存的原客户端decoder验证；不访问游戏或玩家存档。"""
from dataclasses import replace
from pathlib import Path
import struct
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE.parent / 'mall')]
from emulate_empty_actor import CPU, OUTPUT, STREAM
import quest_protocol as q

ACTOR = 0x1000000012345
QUEST = q.AcceptedQuest(44001, 1800, 1760000000, 123, 0, 1,
                        tuple(range(11, 19)), 150, 456789, ACTOR)
RANDOM = dict(last_peek=21, period_end=22, uncommit_count=23, inherit_count=24,
              max_acceptable=25, last_replace=26, replaced_count=27, cur_committed=28,
              play_type=6, round=dict(in_round=1, committed=(31, 32), accepted=(33,),
                                      accepted_level=150), total_committed=34)
CYCLE = dict(inherit_count=41, start_time=42, commit_count=43, second_start=44, second_commit=45)


def request(mid, body, actor=ACTOR):
    return struct.pack('>IIIIQI', 28 + len(body), mid, 0, 1, actor, mid) + body


class QuestProtocol(unittest.TestCase):
    def decode(self, packet, decoder):
        cpu = CPU(packet[12:])
        if decoder == 0x3a8c960:
            cpu.reg['rdx'] = int.from_bytes(packet[4:8], 'big')
            cpu.reg['r8'] = STREAM
        self.assertEqual(cpu.run(decoder), (0, len(packet) - 12))
        return cpu

    def test_owned_variable_requests(self):
        for kind, values in ((0, ()), (1, (ACTOR,)), (2, (1, -7)), (3, (123,)),
                             (4, ()), (5, ()), (6, ()), (7, (-11, 22))):
            with self.subTest(kind=kind):
                body = struct.pack('>IB', 44001, kind) + struct.pack('>' + q.ENTRY_FORMATS[kind], *values)
                for mid, decoder in ((q.ACCEPT_REQ, 0x3a8a680), (q.COMMIT_REQ, 0x3a8b150)):
                    wire = body + (struct.pack('>I', 0x1234) if mid == q.COMMIT_REQ else b'')
                    cpu = CPU(wire)
                    self.assertEqual(cpu.run(decoder), (0, len(wire)))
                    self.assertEqual(q.decode_request(request(mid, wire), ACTOR),
                                     (mid, 44001, (kind, values), 0x1234 if mid == q.COMMIT_REQ else None))
        self.assertEqual(q.decode_request(request(q.CANCEL_REQ, struct.pack('>I', 44001)), ACTOR),
                         (q.CANCEL_REQ, 44001, None, None))

    def test_reject_foreign_and_malformed_requests(self):
        good = request(q.ACCEPT_REQ, struct.pack('>IBQ', 44001, 1, ACTOR))
        broken = (good[:-1], good + b'\0', request(q.ACCEPT_REQ, b'\0\0\0\1\x08'),
                  request(q.ACCEPT_REQ, b'\0\0\0\1\x01'), request(q.ACCEPT_REQ, b'\0\0\0\1\0', ACTOR+1),
                  request(q.CANCEL_REQ, bytes(5)), request(q.ACCEPT_REQ, bytes(4)))
        for wire in broken:
            with self.subTest(wire=wire.hex()), self.assertRaises(ValueError):
                q.decode_request(wire, ACTOR)
        bad_selector = good[:24] + struct.pack('>I', q.COMMIT_REQ) + good[28:]
        with self.assertRaises(ValueError):
            q.decode_request(bad_selector, ACTOR)

    def test_full_snapshot_original_decoder(self):
        packet = q.build_snapshot(ACTOR, 1760000123, accepted=(QUEST,), committed=(44000,),
            committed_groups=(200,), groups=((1800, 1, (44001, 44002), (44000,), RANDOM),
                                             (1900, 2, (), (), CYCLE)),
            group_expiry=((1800, 1760000999),), quick_group_id=1800, quick_quests=(44001, 44002),
            quick_random_groups=((1800, 2),), expired_quests=((44001, 1760000998),),
            quick_complete=1, quick_complete_version=12345, reborn_chapters=((2, 1760000997),), vote_result=3)
        cpu = self.decode(packet, 0x3ace3a0)
        self.assertEqual(cpu.read(OUTPUT, 8), ACTOR)
        root = OUTPUT + 12
        for offset, size, value in ((0, 4, 1), (4, 4, 44001), (8, 4, 1800),
                (4+0xbb, 4, 150), (4+0x118, 8, 456789), (4+0x120, 8, ACTOR),
                (0xd484, 4, 1800), (0xd488, 1, 2), (0xd489, 4, 44001),
                (0xd499, 1, 1), (0xd49a, 4, 1800), (0xd49e, 1, 2),
                (0xd4ae, 1, 1), (0xd4af, 4, 44001), (0xd4b3, 4, 1760000998),
                (0xd68f, 1, 1), (0xd690, 4, 12345), (0xd694, 1, 1),
                (0xd695, 1, 2), (0xd696, 4, 1760000997), (0xd735, 1, 3)):
            self.assertEqual(cpu.read(root + offset, size), value, hex(offset))
        self.assertEqual(cpu.read(root + 0x73a4 + 44000//8, 1), 1)
        groups = root + 0x93a4
        self.assertEqual(cpu.read(groups + 200//8, 1), 1)
        first = groups + 0x101
        self.assertEqual(cpu.read(first + 4, 1), 1)
        self.assertEqual(cpu.read(first + 0x8d + 0x20, 1), 6)
        self.assertEqual(cpu.read(first + 0x8d + 0xae, 4), 34)
        second = first + 0x13f
        self.assertEqual(cpu.read(second + 4, 1), 2)
        self.assertEqual([cpu.read(second + 0x8d + i*4, 4) for i in range(5)], list(range(41, 46)))
        empty = q.build_snapshot(ACTOR, 0)
        self.assertEqual(len(empty) - 12, 8480)
        self.decode(empty, 0x3ace3a0)

    def test_accepted_unions_original_decoder(self):
        for kind, values in ((0, bytes(16)), (1, (ACTOR, 10004, 99)), (2, (123,)),
                (3, (10004, 99)), (4, (10004, 99)), (5, (123,)), (6, (-1, 2, 3, 1)),
                (7, (123,)), (8, (123,)), (9, (ACTOR,))):
            row = replace(QUEST, grt=((kind, values),))
            wire = q._accepted(row)
            cpu = CPU(wire)
            self.assertEqual(cpu.run(0x3a83fd0), (0, len(wire)), kind)
            self.assertEqual(cpu.read(OUTPUT + 0x33, 1), kind)
            self.assertEqual(cpu.read(OUTPUT + 0x118, 8), 456789)
        for kind, values in ((0, (3,)), (1, (1,)), (2, (90,)), (3, (2, 44001)),
                             (4, (1, 10161004)), (5, bytes(16))):
            wire = q._accepted(replace(QUEST, deco=((kind, values),)))
            cpu = CPU(wire)
            self.assertEqual(cpu.run(0x3a83fd0), (0, len(wire)), kind)
            self.assertEqual(cpu.read(OUTPUT + 0xc3, 1), kind)
            self.assertEqual(cpu.read(OUTPUT + 0x120, 8), ACTOR)

    def test_results_and_cancel_journal(self):
        for mid in (q.ACCEPT_RSP, q.COMMIT_RSP, q.CANCEL_RSP):
            rows = ((1, (1800, 1, CYCLE)), (2, (1900, 2, RANDOM)), (3, (1801,)),
                    (20, (123,)), (28, (44002,)), (29, (44003, 150)), (30, (44001,)))
            cpu = self.decode(q.build_result(mid, 44001, 0, journal=rows), 0x3a8c960)
            start = OUTPUT + (13 if mid == q.CANCEL_RSP else 12)
            self.assertEqual(cpu.read(start, 1), 1)
            self.assertEqual(cpu.read(start + 1 + 4, 1), 1)
            self.assertEqual(cpu.read(start + 1 + 5, 4), 41)
            second = start + 0xb8
            self.assertEqual(cpu.read(second + 1 + 4, 1), 2)
            self.assertEqual(cpu.read(second + 1 + 5 + 0xae, 4), 34)
        for mid in (q.ACCEPT_RSP, q.COMMIT_RSP):
            self.decode(q.build_result(mid, 44001, 0), 0x3a8c960)
        self.decode(q.build_result(q.CANCEL_RSP, 44001, -1), 0x3a8c960)
        with self.assertRaises(ValueError):
            q.build_result(q.CANCEL_RSP, 44001, 0)
        with self.assertRaises(ValueError):
            q.build_result(q.CANCEL_RSP, 44001, 0, journal=((30, (44002,)),))

    def test_absolute_counter_and_state_events(self):
        cpu = self.decode(q.build_events(((1, (44001, 7, 1000, ACTOR)), (2, (44001, 3)))), 0x3a89e10)
        first = OUTPUT + 4
        self.assertEqual(cpu.read(first + 5, 1), 7)
        self.assertEqual(cpu.read(first + 6, 4), 1000)
        self.assertEqual(cpu.read(first + 10, 1), 1)
        self.assertEqual(cpu.read(first + 11, 8), ACTOR)
        self.assertEqual(cpu.read(first + 0x1e2 + 5, 1), 3)
        self.decode(q.build_events(((1, (44001, 0, 0, None)),)), 0x3a89e10)
        with self.assertRaises(ValueError):
            q.build_events(((1, (44001, 8, 1, None)),))
        with self.assertRaises(ValueError):
            q.build_events(((2, (44001, 3)),) * 11)

    def test_snapshot_limits_and_committed_lifecycle(self):
        for kwargs in (dict(accepted=(QUEST,), committed=(44001,)), dict(committed=(65536,)),
                       dict(committed_groups=(2048,)), dict(accepted=(QUEST,)*101),
                       dict(quick_quests=(44001,)*5)):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                q.build_snapshot(ACTOR, 0, **kwargs)
        with self.assertRaises(ValueError):
            q.build_snapshot(ACTOR, 0, accepted=(replace(QUEST, counters=(0,)),))


if __name__ == '__main__':
    unittest.main()
