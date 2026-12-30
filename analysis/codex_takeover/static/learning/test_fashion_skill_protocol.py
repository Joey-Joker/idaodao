"""原生解码器独立验证临时时装技能协议，不向真实客户端发包。"""
from pathlib import Path
import struct,sys,unittest

CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static'),str(CORE/'static/mall')]
from emulate_empty_actor import CPU,OUTPUT
import current_listen_static as native
from fashion_skill_protocol import build_skill_change


class FashionSkillProtocolTests(unittest.TestCase):
    def test_original_selector_dispatch_and_cpu_decode_both_operations(self):
        # 3C34148: selector-FE7; byte dispatch then dword RVA table.
        ordinal=native.rd(0x3c357fc+0x10cf-0xfe7,1)[0]
        target=native.IB+struct.unpack('<I',native.rd(0x3c357a0+ordinal*4,4))[0]
        self.assertEqual(target,0x3c343fc)
        for forget in(False,True):
            packet=build_skill_change(20200937,forget=forget,source_type=1)
            self.assertEqual(struct.unpack('>III',packet[:12]),(28,0x10cf,0x10cf))
            cpu=CPU(packet[8:]);self.assertEqual(cpu.run(0x3c3c6f0),(0,20))
            self.assertEqual([cpu.read(OUTPUT+4*n,4)for n in range(5)],
                             [0x10cf,0,int(forget),20200937,1])

    def test_original_consumer_learn_forget_and_temporary_source_branch(self):
        self.assertEqual(native.rd(0x2cbe292,6),bytes.fromhex('8b420483f801'))
        self.assertEqual(native.rd(0x2cbe2c2,3),bytes.fromhex('8b5308'))
        self.assertEqual(native.rd(0x2cbe302,3),bytes.fromhex('8b5308'))
        self.assertEqual(native.rd(0x2cbe38c,7),bytes.fromhex('448b430c8b5308'))
        self.assertEqual(native.rd(0x2fc5877,4),bytes.fromhex('4183ff01'))

    def test_rejects_unproven_fields(self):
        for sid in(0,-1,True,2**31):
            with self.assertRaises(ValueError):build_skill_change(sid,forget=False,source_type=1)
        with self.assertRaises(ValueError):build_skill_change(20200937,forget=0,source_type=1)
        for source in(True,2,-1):
            with self.assertRaises(ValueError):build_skill_change(20200937,forget=False,source_type=source)


if __name__=='__main__':unittest.main()
