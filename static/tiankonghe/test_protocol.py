"""用历史客户端原始指令解码天空盒包；不执行客户端、不访问进程。"""
from pathlib import Path
import struct
import sys
import unittest

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1]
sys.path[:0] = [str(BASE), str(HERE.parent / 'mall')]
from tiankonghe_protocol import build_skybox
from emulate_empty_actor import CPU, OUTPUT


class SkyboxProtocolTests(unittest.TestCase):
    def test_original_union_decodes_all_six_skies_and_clear(self):
        actor = 281475032260659
        for sky_id in (1, 2, 3, 4, 5, 7, 0):
            with self.subTest(sky_id=sky_id):
                remaining = 0 if sky_id == 0 else 180
                packet = build_skybox(sky_id, actor, remaining)
                self.assertEqual(len(packet), 32)
                self.assertEqual(struct.unpack_from('>III', packet), (32, 0x404, 0x404))
                cpu = CPU(packet[8:])
                cpu.put('r8d', 3)
                status, consumed = cpu.run(0x3c3c6f0)
                self.assertEqual((status, consumed), (0, 24))
                self.assertEqual(cpu.read(OUTPUT, 4), 0x404)
                self.assertEqual(cpu.read(OUTPUT + 4, 4), sky_id)
                self.assertEqual(cpu.read(OUTPUT + 8, 4), 0)
                self.assertEqual(cpu.read(OUTPUT + 12, 8), actor)
                self.assertEqual(cpu.read(OUTPUT + 20, 4), remaining)

    def test_original_decoder_rejects_truncated_duration(self):
        packet = build_skybox(1, 281475032260659, 180)
        cpu = CPU(packet[12:-1])
        status, consumed = cpu.run(0x39af2f0)
        self.assertEqual(status, 0xfffffffe)
        self.assertEqual(consumed, 16)


if __name__ == '__main__':
    unittest.main()
