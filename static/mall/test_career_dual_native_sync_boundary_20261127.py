"""解释历史原指令验证衍武同步边界；数据仅为解码夹具，不表示角色资格或初始状态。"""
import hashlib
import struct
import unittest

from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM, m


SYNC = 0x78BD
SLOT_READER = 0x3AD58C0
SYNC_READER = 0x3AD63D0
DISPATCH_READER = 0x3CB09F0


class DualNativeSyncBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if hashlib.sha256(m.DUMP).hexdigest() != 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061':
            raise ValueError('历史客户端捕获身份已变化')

    def test_slot_reader_consumes_explicit_values_and_fourteen_entries(self):
        for unlocked, careers in ((0, ()), (2, (1, 5)), (13, tuple(range(14)))):
            with self.subTest(unlocked=unlocked, careers=careers):
                wire = struct.pack('>ii', unlocked, len(careers))
                wire += b''.join(struct.pack('>i', career) for career in careers)
                cpu = CPU(wire)
                self.assertEqual(cpu.run(SLOT_READER), (0, len(wire)))
                self.assertEqual(cpu.read(OUTPUT, 4), unlocked)
                self.assertEqual(cpu.read(OUTPUT + 4, 4), len(careers))
                self.assertEqual(tuple(cpu.read(OUTPUT + 8 + 4*i, 4)
                                       for i in range(len(careers))), careers)

    def test_slot_reader_bounds_apply_to_array_not_unlocked_policy(self):
        for count, error in ((-1, 0xFFFFFFFA), (15, 0xFFFFFFF9)):
            with self.subTest(count=count):
                self.assertEqual(CPU(struct.pack('>ii', 0, count)).run(SLOT_READER), (error, 8))
        # 原解码器不检查这个字段的业务范围；不能据其接受99反推服务器允许99槽。
        self.assertEqual(CPU(struct.pack('>ii', 99, 0)).run(SLOT_READER), (0, 8))

    def test_slots_alone_cannot_replace_full_sync(self):
        self.assertEqual(CPU(bytes(8)).run(SYNC_READER), (0xFFFFFFFE, 8))
        for size in range(56):
            with self.subTest(size=size):
                # 多一字节后备空间仅供零长度复制；原stream的声明长度仍严格截断。
                cpu = CPU(bytes(size + 1))
                cpu.write(STREAM + 16, size, 8)
                self.assertNotEqual(cpu.run(SYNC_READER)[0], 0)
        self.assertEqual(CPU(bytes(56)).run(SYNC_READER), (0, 56))
        # 返回已消费长度，不擅自把解码器当成完整外层报文的尾部检查器。
        self.assertEqual(CPU(bytes(57)).run(SYNC_READER), (0, 56))

    def test_opcode_dispatch_reaches_composite_reader_and_nested_slot_reader(self):
        slots = struct.pack('>iiii', 2, 2, 1, 5)
        body = bytes(44) + slots + bytes(4)
        cpu = CPU(struct.pack('>I', SYNC) + body)
        self.assertEqual(cpu.run(DISPATCH_READER), (0, len(body) + 4))
        self.assertEqual(cpu.read(OUTPUT + 4 + 0x1B77C, 4), 2)
        self.assertEqual(cpu.read(OUTPUT + 4 + 0x1B780, 4), 2)
        self.assertEqual(cpu.read(OUTPUT + 4 + 0x1B784, 4), 1)
        self.assertEqual(cpu.read(OUTPUT + 4 + 0x1B788, 4), 5)
        self.assertIn('0x3ad63d0', [call[1] for call in cpu.calls])
        self.assertIn('0x3ad58c0', [call[1] for call in cpu.calls])

    def test_composite_scalar_fields_remain_distinct(self):
        body = bytearray(56)
        struct.pack_into('>iii', body, 0, 1, 17, 23)
        struct.pack_into('>ii', body, 16, 31, 47)
        cpu = CPU(bytes(body))
        self.assertEqual(cpu.run(SYNC_READER), (0, 56))
        self.assertEqual([cpu.read(OUTPUT + offset, 4)
                          for offset in (0, 4, 8, 0x6730, 0x6734)], [1, 17, 23, 31, 47])

    def test_prior_variable_length_array_moves_slot_wire_position(self):
        # 第四数组在原结构+0x1A218计数，线上的槽段位置不能固定为44。
        prefix = bytearray(36)
        struct.pack_into('>i', prefix, 32, 2)
        slots = struct.pack('>iii', 1, 1, 5)
        body = bytes(prefix) + bytes((3, 7)) + bytes(8) + slots + bytes(4)
        cpu = CPU(body)
        self.assertEqual(cpu.run(SYNC_READER), (0, len(body)))
        self.assertEqual(cpu.read(OUTPUT + 0x1A218, 4), 2)
        self.assertEqual(cpu.bytes(OUTPUT + 0x1A21C, 2), bytes((3, 7)))
        self.assertEqual([cpu.read(OUTPUT + offset, 4)
                          for offset in (0x1B77C, 0x1B780, 0x1B784)], [1, 1, 5])


if __name__ == '__main__':
    unittest.main(verbosity=2)
