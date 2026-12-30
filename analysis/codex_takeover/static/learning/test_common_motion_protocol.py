import math,struct,sys,unittest
from pathlib import Path
CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE),str(CORE/'static/mall'),str(CORE/'static')]
import common_motion_protocol as p
from skill_protocol import build_cast_visual_probe
from skill_behavior_protocol import with_behavior
from skill_movement_protocol import MovePoint,build_move_event
import emulate_empty_actor as em

def events():
    return [p.build_soar_event(height=1500,distance=300,soar_time=800,slide_velocity=400,slide_velocity_max=10000,slide_gravity=1500,slide_speed_factor=1),
        p.build_descend_event(gravity=1500,speed_factor=1,velocity=400,velocity_max=10000,start_time=0),p.build_smash_event(),p.build_ascend_event()]

class CommonMotionProtocolTests(unittest.TestCase):
    def test_original_union_decoders_exact_values_and_short_rejection(self):
        for event in events():
            raw=event[1:];c=em.CPU(raw);c.reg.update(rdx=event[0],r8=em.STREAM)
            self.assertEqual(c.run(0x3BEE3E0),(0,len(raw)))
            if event[0]==45:
                self.assertEqual([c.read(em.OUTPUT+i*4,4)for i in range(6)],[1500,300,800,400,10000,1500])
                self.assertEqual(c.read(em.OUTPUT+24,4),struct.unpack('<I',struct.pack('<f',1))[0])
            if event[0]==46:
                self.assertEqual(c.read(em.OUTPUT,4),1500);self.assertEqual(c.read(em.OUTPUT+8,4),400)
                self.assertEqual(c.read(em.OUTPUT+12,4),10000)
            for n in range(len(raw)):
                cpu=em.CPU(raw[:n]);cpu.reg.update(rdx=event[0],r8=em.STREAM)
                self.assertNotEqual(cpu.run(0x3BEE3E0)[0],0)
    def test_composed_real15f_decoder_with_direction_behavior_and_native_path(self):
        base=with_behavior(build_cast_visual_probe(1101700,0x10000034FA033,5,routine=0x101,caster_direction=1.2),1101710)
        move=build_move_event([MovePoint(100,200,300,0),MovePoint(200,300,1050,0)],1.2)
        out=p.append_events(base,[move,*events()]);self.assertEqual(out[37],base[37]+5)
        self.assertEqual(out[-8:],base[-8:]);self.assertEqual(out[12:37],base[12:37])
        cpu=em.CPU(out[12:]);self.assertEqual(cpu.run(0x3BEFEF0),(0,len(out)-12))
        for n in range(len(out)-12):self.assertNotEqual(em.CPU(out[12:12+n]).run(0x3BEFEF0)[0],0)
    def test_reserved30_is_noop_not_supported_motion(self):
        c=em.CPU(b'');c.reg.update(rdx=30,r8=em.STREAM);self.assertEqual(c.run(0x3BEE3E0),(0,0))
        base=build_cast_visual_probe(1,2,3,routine=0x101)
        with self.assertRaises(ValueError):p.append_events(base,[bytes([30])])
    def test_strict_types_floats_existing_union_and_event_count(self):
        with self.assertRaises(ValueError):p.build_ascend_event(reserved=1)
        with self.assertRaises(ValueError):p.build_smash_event(target_index=256)
        with self.assertRaises(ValueError):p.build_descend_event(gravity=1,speed_factor=math.nan,velocity=1,velocity_max=1,start_time=0)
        base=build_cast_visual_probe(1,2,3,routine=0x101)
        for event in(events()[0][:-1],events()[1]+b'0'):
            with self.assertRaises(ValueError):p.append_events(base,[event])
        bad=bytearray(base);bad[37]=1
        with self.assertRaises(ValueError):p.append_events(bytes(bad),[events()[0]])

if __name__=='__main__':unittest.main()
