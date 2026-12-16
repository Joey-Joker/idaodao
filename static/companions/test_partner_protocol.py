import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'static' / 'mall'))
import partner_protocol as protocol
from emulate_empty_actor import CPU, OUTPUT


def record():
    return dict(id=11, level=103, exp=12345, meridian_level=2, acupoint_idx=9,
                unlocked=1, attrib_updated=1, zhanli=4567,
                prime_attrs=[(1, 12.5, 11.25), (5, 33.0, 30.0)],
                second_attrs=[(17, 125.5, 110.25)], equip=[101, 102, 103, 104],
                friendly=600, last_dispatch=1794900000, npc_rid=0x100000100001,
                advanced=1, advanced_quality=4, expedition_zhanli=789)


def info():
    return dict(partners=[record()], equipment=[dict(tid=15113, id=101, partner_id=11,
                prime_attrs=[(1, 22.5, 20.0)], second_attrs=[(17, 44.5, 40.0)],
                bound=1, sell_times=2, trade_limit=1794900060)], equipment_cur_id=105,
                formation=[11, 1, 2, 3, 4, 5, 6], infight=11,
                dispatches=[dict(id=1001, partner_id=11, end_time=1794901000, count=1,
                                 boss_reward=[1, 2, 3, 4, 5, 6])],
                dispatch_complete=[2, 3, 4], dispatch_refresh_time=1794898800,
                sea_war_score=42, forge_guarantees=[(15113, 7, 8), (15114, 9, 10)])


def decode(address, body):
    cpu = CPU(body)
    status, consumed = cpu.run(address)
    return cpu, status, consumed


class PartnerProtocolTests(unittest.TestCase):
    def test_nonzero_partner_fields_match_original_decoder_memory(self):
        body = protocol.partner_record(record())
        cpu, status, consumed = decode(0x3ab5e70, body)
        self.assertEqual((status, consumed), (0, len(body)))
        for offset, value, width in [(0, 11, 4), (4, 103, 4), (8, 12345, 4),
                                     (12, 2, 4), (16, 9, 4), (20, 1, 1),
                                     (21, 1, 1), (22, 4567, 4), (26, 2, 4),
                                     (126, 1, 4), (2158, 101, 4), (2170, 104, 4),
                                     (2174, 600, 4), (2178, 1794900000, 4),
                                     (2182, 0x100000100001, 8), (2190, 1, 1),
                                     (2191, 4, 4), (2195, 789, 4)]:
            self.assertEqual(cpu.read(OUTPUT + offset, width), value, offset)
        self.assertEqual(struct.unpack('<iff', cpu.bytes(OUTPUT + 30, 12)), (1, 12.5, 11.25))
        self.assertEqual(struct.unpack('<iff', cpu.bytes(OUTPUT + 130, 12)), (17, 125.5, 110.25))

    def test_nonzero_full_list_matches_original_union_decoder(self):
        packet = protocol.build_list(info())
        cpu, status, consumed = decode(0x3b9d970, packet[8:])
        self.assertEqual((status, consumed), (0, len(packet) - 8))
        self.assertEqual(cpu.read(OUTPUT, 4), protocol.LIST_RSP)
        # 外层 selector 占4B内存，stInfo 的固定偏移由3ab8480确定。
        base = OUTPUT + 4
        for offset, value in [(0, 1), (4, 11), (0x225c4, 1),
                              (0x225c8, 15113), (0x36ac8, 105),
                              (0x36acc, 11), (0x36ae4, 6), (0x36ae8, 11),
                              (0x36aec, 1), (0x36af0, 3), (0x36af4, 1001),
                              (0x372c4, 2), (0x372cc, 4),
                              (0x372e0, 1794898800), (0x372e4, 42), (0x372e8, 2)]:
            self.assertEqual(cpu.read(base + offset, 4), value, hex(offset))

    def test_each_truncated_list_fails_original_decoder(self):
        body = struct.pack('>I', protocol.LIST_RSP) + protocol.list_info(info())
        for length in range(len(body)):
            _, status, _ = decode(0x3b9d970, body[:length])
            self.assertNotEqual(status, 0, length)

    def test_mutation_responses_match_original_decoder(self):
        packets = [protocol.build_unlock(-120008, record()),
                   protocol.build_training(-120008, record()), protocol.build_training(0, record()),
                   protocol.build_formation(0, [11, 1, 2, 3, 4, 5, 6], 11),
                   protocol.build_infight(-120008, 11)]
        for packet in packets:
            _, status, consumed = decode(0x3b9d970, packet[8:])
            self.assertEqual((status, consumed), (0, len(packet) - 8))

    def test_request_actor_and_exact_length(self):
        actor = 0x100000010001
        def request(mid, body):
            return struct.pack('>IIQQI', 28 + len(body), mid, 0, actor, mid) + body
        for mid, body, expected in [
                (protocol.LIST_REQ, b'\0', dict(reserved=0)),
                (protocol.UNLOCK_REQ, struct.pack('>i', 11), dict(partner_id=11)),
                (protocol.TRAINING_REQ, struct.pack('>iiiii', 11, 1, 1, 3330203, 1),
                 dict(partner_id=11, level_increment=1, chips=[(3330203, 1)])),
                (protocol.FORMATION_REQ, struct.pack('>7i', 11, 1, 2, 3, 4, 5, 6),
                 dict(formation=[11, 1, 2, 3, 4, 5, 6]))]:
            packet = request(mid, body)
            self.assertEqual(protocol.decode_request(mid, packet, actor), expected)
            with self.assertRaises(ValueError):
                protocol.decode_request(mid, packet, actor + 1)
            with self.assertRaises(ValueError):
                protocol.decode_request(mid, request(mid, body + b'\0'), actor)

    def test_training_request_rejects_material_count_over_native_limit(self):
        actor = 0x100000010001
        body = struct.pack('>iii', 11, 1, 6)
        packet = struct.pack('>IIQQI', 28 + len(body), protocol.TRAINING_REQ,
                             1, actor, protocol.TRAINING_REQ) + body
        with self.assertRaisesRegex(ValueError, '原生容量'):
            protocol.decode_request(protocol.TRAINING_REQ, packet, actor)


if __name__ == '__main__':
    unittest.main()
