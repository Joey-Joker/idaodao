import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'static' / 'mall'))
import child_protocol as protocol
import native_child_catalog
from build_create_role_probe import cs
from emulate_empty_actor import CPU, OUTPUT, STREAM


def child():
    power_rows = native_child_catalog.index('powers')
    return dict(rid=0x100000020001, index=2, created=1794900000, name='小师妹', nickname='师兄',
                trend=3, trend_changed=1794800000,
                powers=[[i + 20, int(power_rows[i + 1]['iUpperBound'])] for i in range(11)],
                prime=list(range(100, 108)),
                fashion=dict(changed=1, selected=2,
                             sets=[[index * 100 + i for i in range(35)] for index in range(30)]),
                model=(struct.pack('>i', 1) + bytes(260)).hex(),
                growth=[1, 2, 3, 4],
                lesson=dict(start=1794900010,
                            cy=[dict(id=11, prime_get=[1, 2, 3], power_get=[4, 5])],
                            wy=[dict(id=2, prime_get=[15, 0, 0, 0, 25], power_get=[0] * 9 + [3])],
                            cy_master=6, wy_master=7),
                tour=[3, 1], combine_slots=[1, 0], passive_slots=[1, 1, 0, 0, 0],
                limits=[[2, 1794900000, 8]], level=4, exp=0x100000003,
                flavor=[1, 2, 3, 1794900000],
                quest=dict(updated=1794900000, entries=[[1, 2, 0x100000004, 1]], exclusive_count=3))


def full():
    page = dict(name='常用', children=[dict(index=i, combine=[101, 102],
                passive=[201, 202, 203, 204, 205]) for i in range(3)], practice=2)
    return dict(unlocked=3, children=[child()], practice=2, wardrobe=('01' + '00' * 1249),
                skills=dict(collect_value=42, entries=[[1001, 23, 1]], selected=1, pages=[page] * 10),
                cards=dict(entries=[dict(id=5, sources=[[1, 2], [3, 4], [5, 6]])],
                           collect_value=12), last_abandon=1794700000, exclusive_quests=[[5, 6]])


def decode(mid, body):
    cpu = CPU(body)
    cpu.put('rdx', mid)
    cpu.put('r8', STREAM)
    status, consumed = cpu.run(0x3bd21c0)
    return cpu, status, consumed


class ChildProtocolTests(unittest.TestCase):
    def test_nonzero_child_matches_original_decoder(self):
        body = protocol.child_record(child())
        cpu = CPU(body)
        self.assertEqual(cpu.run(0x3aae490), (0, len(body)))
        for offset, value, width in [(0, 0x100000020001, 8), (8, 2, 4),
                (12, 1794900000, 4), (0x50, 3, 4), (0x58, 20, 4),
                (0x5c, int(native_child_catalog.index('powers')[1]['iUpperBound']), 4),
                (0xb0, 100, 4), (0xcc, 107, 4), (0xd0, 1, 4), (0xd4, 2, 1),
                (0x16f5, 1, 4), (0x1705, 1794900010, 4), (0x1709, 1, 4),
                (0x1815, 1, 4), (0x1929, 3, 4), (0x1931, 1, 1),
                (0x1938, 1, 4), (0x1a2c, 4, 4), (0x1a30, 0x100000003, 8),
                (0x1a38, 1, 4), (0x1a48, 1794900000, 4), (0x1a4c, 1, 4)]:
            self.assertEqual(cpu.read(OUTPUT + offset, width), value, hex(offset))
        self.assertEqual(cpu.bytes(OUTPUT + 0x10, 10), '小师妹'.encode('utf-8') + b'\0')

    def test_full_packet_matches_original_message_selector(self):
        packet = protocol.build_full(full())
        cpu, status, consumed = decode(protocol.FULL_SYNC, packet[12:])
        self.assertEqual((status, consumed), (0, len(packet) - 12))
        for offset, value, width in [(0, 3, 1), (1, 1, 1), (2, 0x100000020001, 8),
                (0x4f97, 2, 4), (0x4f9b, 1, 1), (0x547d, 42, 4),
                (0x5481, 1, 4), (0x5485, 1001, 4), (0x5d32, 1, 4),
                (0x5d36, 5, 4), (0x69ba, 1794700000, 4), (0x69be, 1, 4)]:
            self.assertEqual(cpu.read(OUTPUT + offset, width), value, hex(offset))

    def test_responses_match_original_decoders(self):
        for packet in [protocol.build_single(0, child()), protocol.build_adopt(-120008),
                protocol.build_abandon(-120008),
                protocol.build_check_name(0, '小师妹'), protocol.build_name(0, 2, '师妹'),
                protocol.build_name(0, 2, '师兄', nickname=True),
                protocol.build_practice(0, 2), protocol.build_lesson(0, 2, child()['lesson'])]:
            mid = int.from_bytes(packet[4:8], 'big')
            _, status, consumed = decode(mid, packet[12:])
            self.assertEqual((status, consumed), (0, len(packet) - 12), hex(mid))

    def test_request_actor_length_and_original_adopt_decoder(self):
        actor = 0x100000010001
        body = cs('小师妹'.encode('utf-8')) + cs('师兄'.encode('utf-8')) + struct.pack('>3i', 3, 6, 9)
        def request(data):
            return struct.pack('>IIQQI', 28 + len(data), protocol.ADOPT_REQ, 9, actor, protocol.ADOPT_REQ) + data
        expected = dict(name='小师妹', nickname='师兄', trend=3, powers=[6, 9])
        self.assertEqual(protocol.decode_request(protocol.ADOPT_REQ, request(body), actor), expected)
        cpu, status, consumed = decode(protocol.ADOPT_REQ, body)
        self.assertEqual((status, consumed), (0, len(body)))
        self.assertEqual(cpu.read(OUTPUT + 0x40, 4), 3)
        self.assertEqual(cpu.read(OUTPUT + 0x44, 4), 6)
        self.assertEqual(cpu.read(OUTPUT + 0x48, 4), 9)
        for data, foreign in [(body[:-1], actor), (body + b'\0', actor), (body, actor + 1)]:
            with self.assertRaises(ValueError):
                protocol.decode_request(protocol.ADOPT_REQ, request(data), foreign)

    def test_truncated_packets_fail_original_decoder(self):
        body = protocol.full_data(full())
        for cut in [0, 1, 2, 17, 50, 100, 4400, 5000, len(body) - 1]:
            _, status, _ = decode(protocol.FULL_SYNC, body[:cut])
            self.assertNotEqual(status, 0, cut)


if __name__ == '__main__':
    unittest.main()
