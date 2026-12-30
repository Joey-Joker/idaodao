"""实际原生解码器验证致死事件；不启动游戏或改角色存档。"""
import struct,sys,unittest
from pathlib import Path
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static'),str(CORE/'static/mall')]
import emulate_empty_actor as em
from native_dungeon_packets import append_damage_feedback,_cast_layout
from skill_protocol import build_cast_visual_probe
from skill_direction_protocol import with_caster_direction

class KillFeedbackTests(unittest.TestCase):
    def test_all_career_drinking_roots_carry_native_kill_only_for_lethal_hit(self):
        from native_career_drinking_owner import CAREERS
        for career,root in CAREERS.items():
            with self.subTest(career=career):
                base=with_caster_direction(build_cast_visual_probe(root,0x10000034fa033,7,routine=0x101),.5)
                dead=0x20000034fa034;alive=dead+1
                packet=append_damage_feedback(base,[(dead,20,0,1),(alive,20,60,0)])
                self.assertEqual(_cast_layout(packet)[3],[36,37,13,37])
                cpu=em.CPU(packet[12:]);code,cursor=cpu.run(0x3befef0)
                self.assertEqual((code,cursor),(0,len(packet)-12))
                self.assertEqual(cpu.read(em.OUTPUT+0x219,1),4)
                self.assertEqual(cpu.read(em.OUTPUT+0x21a+2*0x111,1),13)
                self.assertEqual(cpu.read(em.OUTPUT+0x21b+2*0x111,1),2)
                with self.assertRaises(ValueError):append_damage_feedback(packet,[(dead,20,0,1)])

    def test_nonlethal_packet_keeps_existing_event_layout(self):
        base=build_cast_visual_probe(18105001,0x10000034fa033,7,routine=0x101)
        packet=append_damage_feedback(base,[(0x20000034fa034,20,1,1)])
        self.assertEqual(_cast_layout(packet)[3],[37])

    def test_original_kill_schema_dispatch_and_consumer_match_saved_binary(self):
        n=em.m
        self.assertEqual(n.IB+struct.unpack('<I',n.rd(0x3befb7c+12*4,4))[0],0x3beed1b)
        self.assertEqual(n.string(0x57e6880),'[stEffectKill]')
        self.assertEqual(n.IB+struct.unpack('<I',n.rd(0x3bee854+12*4,4))[0],0x3bee43a)
        self.assertEqual(n.rd(0x2cc6742,4),bytes.fromhex('c6407301'))
        cpu=em.CPU(b'');cpu.reg.update(rdx=13,r8=em.STREAM)
        self.assertNotEqual(cpu.run(0x3bee3e0)[0],0)

if __name__=='__main__':unittest.main()
