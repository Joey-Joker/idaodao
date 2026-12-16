"""Offline ADD, DEL and UPDATE native protocol regression."""
from pathlib import Path
import struct
import sys
import unittest

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE))
from native_buff_protocol import build_buff_add, build_buff_remove, build_buff_update
from static.protocol.buff_codec_oracle import decode_remove, removed_pairs
from static.mall.emulate_empty_actor import CPU, OUTPUT
import current_listen_static as native

ACTOR = 281475032260659


class BuffProtocolTests(unittest.TestCase):
    def test_original_decoder_restores_distinct_instance_and_template(self):
        for buff, instance in ((11017, 0x45530002), (11028, 0x45530003),
                               (180108, 17), (171041, 0x12345678),
                               (0, 0xffffffff), (0xffffffff, 0)):
            packet = build_buff_remove(ACTOR, buff, instance)
            decoded = decode_remove(packet)
            self.assertEqual(len(packet), 32)
            self.assertEqual(decoded, dict(target=ACTOR, count=1,
                                           records=[dict(instance=instance, buff_id=buff)]))
            self.assertEqual(removed_pairs(packet), [(buff, instance)])

    def test_old_916_wire_reproduces_wrong_native_identity(self):
        old = bytes.fromhex('00000020000001620000016200010000034fa0330000000100002b0945530002')
        self.assertEqual(decode_remove(old)['records'],
                         [dict(instance=11017, buff_id=0x45530002)])
        self.assertNotEqual(old, build_buff_remove(ACTOR, 11017, 0x45530002))
        self.assertEqual(build_buff_remove(ACTOR, 11017, 0x45530002)[24:],
                         bytes.fromhex('4553000200002b09'))

    def test_original_debug_labels_and_delete_consumer_are_independent(self):
        # 3BF0800 names +0 Instance and +4 Buff; not ADD's opposite order.
        self.assertEqual(native.rd(0x3BF0814, 2), bytes.fromhex('8b01'))
        self.assertEqual(native.rd(0x3BF084A, 3), bytes.fromhex('8b4604'))
        for address, label in ((0x3BF082F, '[dwInstanceID]'),
                               (0x3BF084D, '[dwBuffID]')):
            instruction = next(native.MD.disasm(native.rd(address, 7), address))
            self.assertEqual(native.string(address + 7 + instruction.operands[1].mem.disp), label)
        # 162 handler copies the two u32 unchanged into 2F8DC00's input pair.
        self.assertEqual(native.rd(0x1D1B971, 2), bytes.fromhex('8b06'))
        self.assertEqual(native.rd(0x1D1B97F, 3), bytes.fromhex('8b4604'))
        self.assertEqual(native.rd(0x2F8DC81, 4), bytes.fromhex('458b4e04'))
        self.assertEqual(native.rd(0x2F8DD11, 5), bytes.fromhex('443b4c2450'))
        self.assertEqual(native.rd(0x2F8DD08, 5), bytes.fromhex('488b4c2458'))
        self.assertEqual(native.rd(0x2F8DD0D, 4), bytes.fromhex('48c1e920'))
        self.assertEqual(native.rd(0x2F8DD26, 3), bytes.fromhex('41390e'))

    def test_original_decoder_bounds_and_truncation_remain_strict(self):
        def packet(body): return struct.pack('>III', 12 + len(body), 0x162, 0x162) + body
        for count in (-1, 129):
            with self.assertRaises(ValueError): decode_remove(packet(struct.pack('>Qi', ACTOR, count)))
        truncated = packet(struct.pack('>QiI', ACTOR, 1, 17))
        with self.assertRaises(ValueError): decode_remove(truncated)
        self.assertEqual(decode_remove(packet(struct.pack('>Qi', ACTOR, 0)))['records'], [])

    def test_add_wire_and_public_api_bounds_unchanged(self):
        packet = build_buff_add(ACTOR, 11017, ACTOR, 0x45530002, 86400000)
        self.assertEqual(struct.unpack_from('>IQIBIHBB', packet, 24),
                         (11017, ACTOR, 0x45530002, 0, 86400000, 1, 0, 0))
        for buff, instance in ((-1, 1), (1, -1), (2**32, 1), (1, 2**32), (True, 1)):
            with self.assertRaises(ValueError): build_buff_remove(ACTOR, buff, instance)

    def test_update_preserves_the_original_instance_and_changes_layers(self):
        instance = 0x45530002
        for layers, milliseconds in ((9, 29123), (1, 50)):
            packet = build_buff_update(ACTOR, 181539, instance, milliseconds, layers=layers)
            self.assertEqual(struct.unpack_from('>III', packet), (38, 0x168, 0x168))
            cpu = CPU(packet[12:])
            self.assertEqual(cpu.run(0x3BF0DA0), (0, len(packet) - 12))
            self.assertEqual([cpu.read(OUTPUT+off, width) for off, width in
                              ((0, 8), (8, 4), (12, 4), (16, 4), (20, 4), (24, 2))],
                             [ACTOR, 1, instance, 181539, milliseconds, layers])
        for address, label in ((0x3BF0C3F, '[dwInstanceID]'), (0x3BF0C5D, '[dwBuffID]'),
                               (0x3BF0C84, '[dwExpireLength]'), (0x3BF0CAC, '[wStackLayer]')):
            instruction = next(native.MD.disasm(native.rd(address, 7), address))
            self.assertEqual(native.string(address + 7 + instruction.operands[1].mem.disp), label)

    def test_update_requires_a_positive_remainder(self):
        for lifetime, layers in ((0, 1), (1, 0), (1, 65536), (-1, 3), (1, True)):
            with self.assertRaises(ValueError):
                build_buff_update(ACTOR, 181539, 0x45530002, lifetime, layers=layers)


if __name__ == '__main__': unittest.main()
