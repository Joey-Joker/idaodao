"""原起飞的分类桶/曲线输入证据；只解释历史指令，不运行客户端。"""
from pathlib import Path
import hashlib
import struct
import sys
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parent
sys.path[:0] = [str(CORE), str(CORE / 'static'), str(CORE / 'static/mall')]
import current_listen_static as native
import emulate_empty_actor as em
from fashion_paired_flight import original


def run_block(cpu, start, stop):
    # 仅在选定基本块之外安装解释器终止符，块内仍使用保存的原字节。
    instruction = em.instruction
    boundary = next(native.MD.disasm(b'\xc3', stop))
    with patch.object(em, 'instruction', side_effect=lambda at: boundary if at == stop else instruction(at)):
        cpu.run(start)


class JumpBucketTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if hashlib.sha256(native.DUMP).hexdigest() != 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061':
            raise ValueError('历史代码快照身份已改变')
        source = original()
        if source['rows']['1200033']['fields']['m_nBehaviorID'] != 15052:
            raise ValueError('执手起飞原表现已改变')
        cls.strikes = source['motion_behaviors']['rows']['15052']['strikes']

    def test_native_bucket_uses_type_tag_seven_not_jump_signature(self):
        base_ins = em.instruction(0x3711185)
        jump_ins = em.instruction(0x371213e)
        base = base_ins.address + base_ins.size + base_ins.operands[1].mem.disp
        jump = jump_ins.address + jump_ins.size + jump_ins.operands[1].mem.disp
        self.assertEqual((base, jump), (0x78e3f70, 0x78e4018))
        self.assertEqual(jump - base, 7 * 24)
        # 分类元数据的首字节与 stJumpBehavior 自身的 m_nSignature 是不同字段。
        for tag in (7, self.strikes[0]['jump'][0]['m_nSignature']):
            with self.subTest(tag=tag):
                cpu = em.CPU(b'')
                metadata, buckets = em.OUTPUT + 0x1000, em.OUTPUT + 0x2000
                cpu.write(metadata, tag, 1)
                cpu.write(cpu.reg['rsp'] + 0x30, metadata, 8)
                cpu.write(cpu.reg['rsp'] + 0x78, buckets, 8)
                run_block(cpu, 0x4a02682, 0x4a0269e)
                self.assertEqual(cpu.get('rax') - buckets, tag * 24)
                self.assertEqual(cpu.get('rax') - buckets == jump - base, tag == 7)

    def test_original_consumer_takes_wait_from_selected_strikes_first_node(self):
        waits = []
        for strike in self.strikes[:2]:
            with self.subTest(strike=strike['strike']):
                cpu = em.CPU(b'')
                vector, pointers, node, controller = (em.OUTPUT + n * 0x1000 for n in range(1, 5))
                first = strike['jump'][0]
                bits = int.from_bytes(struct.pack('<f', first['m_fLeftTime']), 'little')
                cpu.write(vector, pointers, 8)
                cpu.write(pointers, node, 8)
                cpu.write(node + 0xc, bits, 4)
                cpu.reg.update(r12=vector, rbx=0, r15=controller)
                run_block(cpu, 0x2f53030, 0x2f53049)
                actual = cpu.read(controller + 0x3bc, 4)
                self.assertEqual(actual, bits)
                waits.append(struct.unpack('<f', actual.to_bytes(4, 'little'))[0])
        self.assertEqual(waits[0], 0.)
        self.assertAlmostEqual(waits[1], .03, places=7)
        self.assertTrue(all(not s['jump'] for s in self.strikes[2:]))

    def test_original_consumer_reads_distinct_height_and_width_fields(self):
        for strike in self.strikes[:2]:
            for index, row in enumerate(strike['jump']):
                with self.subTest(strike=strike['strike'], node=index):
                    vector, pointers, node = (em.OUTPUT + n * 0x1000 for n in range(1, 4))
                    for field, offset, start, stop, register in (
                        ('heightScale', 0x1c, 0x2f53270, 0x2f5327d, 'xmm2'),
                        ('widthScale', 0x18, 0x2f5328b, 0x2f53296, 'xmm1'),
                    ):
                        cpu = em.CPU(b'')
                        cpu.write(vector, pointers, 8)
                        cpu.write(pointers + index * 8, node, 8)
                        for name, off in (('heightScale', 0x1c), ('widthScale', 0x18)):
                            cpu.write(node + off, int.from_bytes(struct.pack('<f', row[name]), 'little'), 4)
                        cpu.reg.update(r12=vector, r13=index, rcx=node)
                        run_block(cpu, start, stop)
                        bits = int.from_bytes(struct.pack('<f', row[field]), 'little')
                        self.assertEqual(cpu.get(register), bits)


if __name__ == '__main__':
    unittest.main(verbosity=2)
