"""Offline interpretation of original decoders/prepass; no native execution."""
import hashlib,json,struct,sys,unittest
from pathlib import Path
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static'),str(CORE/'static/mall')]
import emulate_empty_actor as em
from skill_protocol import build_cast_visual_probe
from skill_direction_protocol import with_caster_direction,with_cooperator_direction
from skill_behavior_protocol import with_behavior

class BehaviorProtocolTests(unittest.TestCase):
    def packet(self,direction=False):
        p=build_cast_visual_probe(13103001,0x10000034fa033,7,routine=257)
        return with_caster_direction(p,.5)if direction else p
    def decode(self,packet):
        cpu=em.CPU(packet[12:]);code,cursor=cpu.run(0x3befef0)
        self.assertEqual((code,cursor),(0,len(packet)-12));return cpu
    def test_original_decoder_full_frame_and_native_offsets(self):
        p=with_behavior(self.packet(),131031,strike_type=0);cpu=self.decode(p)
        self.assertEqual(cpu.read(em.OUTPUT+0x219,1),2)
        self.assertEqual(cpu.read(em.OUTPUT+0x21a,1),59)
        self.assertEqual(cpu.read(em.OUTPUT+0x21b,4),131031)
        self.assertEqual(cpu.read(em.OUTPUT+0x21a+0x111,1),58)
        self.assertEqual(cpu.read(em.OUTPUT+0x21b+0x111,1),0)
        self.assertEqual(p[12:37],self.packet()[12:37]);self.assertEqual(p[-8:],self.packet()[-8:])
    def test_directions_and_cooperator_are_retained(self):
        for p in(self.packet(True),with_cooperator_direction(self.packet(True),.5)):
            q=with_behavior(p,131037,strike_type=1);cpu=self.decode(q)
            self.assertEqual(q[38:len(p)-8],p[38:-8]);self.assertEqual(cpu.read(em.OUTPUT+0x219,1),p[37]+2)
    def test_all_five_original_gaibang_choices_are_serializable(self):
        for b in(131031,131032,131033,131036,131037):
            cpu=self.decode(with_behavior(self.packet(),b));self.assertEqual(cpu.read(em.OUTPUT+0x21b,4),b)
    def test_each_short_event_payload_is_rejected_by_original_dispatcher(self):
        for kind,body in((59,struct.pack('>i',131031)),(58,b'\x00')):
            for length in range(len(body)):
                cpu=em.CPU(body[:length]);cpu.reg.update(rdx=kind,r8=em.STREAM)
                error,_=cpu.run(0x3bee3e0);self.assertNotEqual(error,0)
    def test_descriptor_prepass_replaces_zero_before_behavior_lookup(self):
        cpu=self.decode(with_behavior(self.packet(True),131036,strike_type=1));desc=em.OUTPUT+0x10000
        cpu.reg.update(r15=em.OUTPUT,rdi=desc,r14=em.m.IB,r13=0,rsp=em.STACK+0x80000)
        cpu.write(cpu.reg['rsp'],0,8);cpu.write(desc+0x94,0,4);cpu.write(desc+0xb0,123,8)
        original=em.instruction
        def instruction(va):
            # Only two diagnostics and the block's end are stubbed. All event
            # indexing, switch dispatch and descriptor writes are original.
            if va in(0x6b9530,0x708910,0x371a912):return next(em.m.MD.disasm(b'\xc3',va,count=1))
            if va==0x371a7f0:
                # Original CDQE is a no-op only for these checked nonnegative
                # event selectors. The existing bounded decoder CPU lacks it.
                self.assertLess(cpu.get('eax'),2**31)
                return next(em.m.MD.disasm(b'\x66\x90',va,count=1))
            return original(va)
        with patch.object(em,'instruction',instruction):cpu.run(0x371a7b7)
        self.assertEqual(cpu.read(desc+0x94,4),131036);self.assertEqual(cpu.read(desc+0x98,4),1)
        self.assertEqual(cpu.read(em.OUTPUT,4),13103001)
    def test_native_switch_labels_and_order_are_exact(self):
        native=em.m
        table=native.rd(0x371ad44,58);targets=struct.unpack('<9I',native.rd(0x371ad20,36))
        self.assertEqual(native.IB+targets[table[59-2]],0x371a885)
        self.assertEqual(native.IB+targets[table[58-2]],0x371a8ae)
        self.assertEqual(native.string(0x57e6f10),'[stBehaviorID]')
        self.assertEqual(native.string(0x57e6f00),'[stStrikeType]')
        self.assertEqual(native.rd(0x3718221,5),bytes.fromhex('e87a240000'))
        self.assertEqual(native.rd(0x371833b,5),bytes.fromhex('e8d0080000'))
    def test_invalid_or_unknown_templates_refuse(self):
        for behavior in(0,-1,2**31,True):
            with self.assertRaises(ValueError):with_behavior(self.packet(),behavior)
        with self.assertRaises(ValueError):with_behavior(self.packet(),131031,strike_type=7)
        with self.assertRaises(ValueError):with_behavior(with_behavior(self.packet(),131031),131032)
        p=bytearray(self.packet());p[32]=1
        with self.assertRaises(ValueError):with_behavior(bytes(p),131031)

if __name__=='__main__':unittest.main()
