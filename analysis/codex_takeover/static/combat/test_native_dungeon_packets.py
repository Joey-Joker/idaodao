"""Original x64 packet decoders in a bounded CPU interpreter; no client."""
from pathlib import Path
import struct
import sys
import unittest

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
sys.path.insert(0,str(HERE.parent/'mall'))
from emulate_empty_actor import CPU,OUTPUT
from native_dungeon_packets import (append_damage_feedback,build_npc_attack,
    build_unit_powers,build_unit_dead,build_player_alive,build_npc_move,
    build_npc_stop,build_npc_walk_speed,build_same_scene_revive)
from skill_protocol import build_cast_visual_probe
from skill_direction_protocol import with_cooperator_direction
from skill_movement_protocol import MovePoint,MoveSegment,with_move_path

PLAYER=0x10000034FA033
NPC=0x2000000000123
NPC2=0x2000000000124


class DungeonPacketTests(unittest.TestCase):
    def decode_cast(self,p):
        cpu=CPU(p[12:])
        self.assertEqual(cpu.run(0x3befef0),(0,len(p)-12))
        return cpu

    def test_accepted_direction_and_move_preserved_one_original_cast(self):
        p=build_cast_visual_probe(17105001,PLAYER,9,routine=256,caster_direction=1.25)
        points=[MovePoint(123,456,789),MovePoint(223,556,799)]
        p=with_move_path(p,points,1.25,segments=[MoveSegment(1,0,123),MoveSegment(2,1)])
        q=append_damage_feedback(p,[(NPC,77,123,0)],skill_id=17105001,caster=PLAYER,request_flow=9)
        # Exactly same skill/caster/cooperator and unchanged flow/routine/events.
        self.assertEqual(q[12:32],p[12:32])
        self.assertEqual(q[41:45],p[33:37])
        self.assertEqual(q[46:46+len(p[38:-8])],p[38:-8])
        self.assertEqual(q[-8:],p[-8:])
        cpu=self.decode_cast(q)
        self.assertEqual(cpu.read(OUTPUT+0x14,1),1)
        self.assertEqual(cpu.read(OUTPUT+0x15,8),NPC)
        self.assertEqual(cpu.read(OUTPUT+0x219,1),3)
        off=OUTPUT+0x21a+2*0x111
        self.assertEqual(cpu.read(off,1),37)
        self.assertEqual(cpu.read(off+1,1),2)
        self.assertEqual(cpu.read(off+4,4),77)
        self.assertEqual(cpu.read(off+17,4),123)

    def test_damage_parts_survive_original_decoder_without_an_extra_hp_event(self):
        from native_dungeon_packets import npc_damage_feedback,build_damage_feedback_packets
        visual=build_cast_visual_probe(18101101,PLAYER,9,routine=256)
        rows=[(NPC+i,1800,3200,1,360,120) for i in range(65)]
        packets=build_damage_feedback_packets(visual,rows)
        self.assertEqual([len(npc_damage_feedback(p,PLAYER)) for p in packets],[64,1])
        cpu=self.decode_cast(packets[1]);off=OUTPUT+0x21a
        self.assertEqual(cpu.read(OUTPUT+0x219,1),1)
        self.assertEqual([cpu.read(off+n,4) for n in (4,8,12,17)],[1800,360,120,3200])
        self.assertEqual(cpu.read(off+16,1),1)
        self.assertEqual(npc_damage_feedback(packets[1],PLAYER),[dict(target=str(NPC+64),
            amount=1800,extra=360,weather=120,current_hp=3200,critical=True)])
        for parts in [(1000,801),(-1,0),(0,-1),(1,),(True,0)]:
            with self.assertRaises(ValueError):append_damage_feedback(visual,[(NPC,1800,3200,1,*parts)])

    def test_cooperator_and_existing_target_indices_preserved(self):
        p=with_cooperator_direction(build_cast_visual_probe(18102201,PLAYER,99,
            routine=256,caster_direction=0.2),0.3)
        p=bytearray(p)
        struct.pack_into('>Q',p,24,NPC2)
        # Existing NPC target before decorating; indices0/1 remain reserved.
        p=p[:33]+struct.pack('>Q',NPC)+p[33:]
        p[32]=1
        struct.pack_into('>I',p,0,len(p))
        q=append_damage_feedback(bytes(p),[(NPC,1,0,1),(NPC2,2,10,0)])
        cpu=self.decode_cast(q)
        self.assertEqual(cpu.read(OUTPUT+0x14,1),1)
        first=OUTPUT+0x21a+2*0x111
        self.assertEqual(cpu.read(first+1,1),2)
        self.assertEqual(cpu.read(first+0x111,1),13)
        self.assertEqual(cpu.read(first+0x111+1,1),2)
        self.assertEqual(cpu.read(first+2*0x111,1),37)
        self.assertEqual(cpu.read(first+2*0x111+1,1),1)

    def test_npc_attack_original15f_and_hp_da3(self):
        visual,power=build_npc_attack(62105,NPC,22,routine=1,direction=0.5,
            target=PLAYER,damage=42,current_hp=58,maximum_hp=100)
        cpu=self.decode_cast(visual)
        self.assertEqual(cpu.read(OUTPUT+4,8),NPC)
        self.assertEqual(cpu.read(OUTPUT+0x15,8),PLAYER)
        cpu=CPU(power[12:])
        self.assertEqual(cpu.run(0x3ade570),(0,len(power)-12))
        self.assertEqual(cpu.read(OUTPUT+16,4),58)
        self.assertEqual(cpu.read(OUTPUT+20,4),100)

    def test_hp_dingli_mask_order_and_zero_hp(self):
        p=build_unit_powers(NPC,hp=(0,1234),dingli=(12,100))
        cpu=CPU(p[12:])
        self.assertEqual(cpu.run(0x3ade570),(0,len(p)-12))
        self.assertEqual(cpu.read(OUTPUT+11,4),9)
        self.assertEqual(cpu.read(OUTPUT+15,1),2)
        self.assertEqual([cpu.read(OUTPUT+16+i*4,4) for i in range(4)],[0,1234,12,100])

    def test_native_npc_walk_speed_decoder(self):
        packet=build_npc_walk_speed(NPC,300)
        cpu=CPU(packet[12:])
        self.assertEqual(cpu.run(0x3ade570),(0,len(packet)-12))
        self.assertEqual(cpu.read(OUTPUT,8),NPC)
        self.assertEqual(cpu.read(OUTPUT+10,1),11)
        self.assertEqual(cpu.read(OUTPUT+11,2),300)

    def test_death_and_alive_original_decoders_all_short_negatives(self):
        dead=build_unit_dead(NPC,timestamp=123)
        alive=build_player_alive(PLAYER,hp=456,mp=12,position=(111,222,333,4))
        for p,va in ((dead,0x38f5fd0),(alive,0x3ad1530)):
            cpu=CPU(p[12:])
            self.assertEqual(cpu.run(va),(0,len(p)-12))
            for n in range(len(p)-12):
                self.assertNotEqual(CPU(p[12:12+n]).run(va)[0],0)
        cpu=CPU(alive[12:]);cpu.run(0x3ad1530)
        self.assertEqual(cpu.read(OUTPUT,8),PLAYER)
        self.assertEqual([cpu.read(OUTPUT+i,4) for i in (8,12,16,20,24)],[456,12,111,222,333])
        self.assertEqual(cpu.read(OUTPUT+28,1),4)

    def test_invalid_and_unknown_fail_closed_without_partial_packet(self):
        p=build_cast_visual_probe(123,PLAYER,2,routine=1)
        for kwargs in ({'caster':NPC},{'skill_id':124},{'request_flow':3}):
            with self.assertRaises(ValueError):append_damage_feedback(p,[(NPC,1,5,0)],**kwargs)
        q=append_damage_feedback(p,[(NPC,1,5,0)])
        with self.assertRaises(ValueError):append_damage_feedback(q,[(NPC,1,4,0)])
        unknown=bytearray(p[:-8]+b'\xff'+p[-8:]);unknown[37]=1
        struct.pack_into('>I',unknown,0,len(unknown))
        with self.assertRaises(ValueError):append_damage_feedback(bytes(unknown),[(NPC,1,5,0)])
        for damages in ([],[(NPC,0,5,0)],[(NPC,1,-1,0)],[(NPC,1,5,True)],[(NPC,1,5,0)]*2):
            with self.assertRaises(ValueError):append_damage_feedback(p,damages)
        for n in range(len(q)):
            with self.assertRaises(ValueError):append_damage_feedback(q[:n],[(NPC,1,4,0)])

    def test_original_bc_move_native_decoder_fields_and_short_negatives(self):
        for accel in (-32768,0,32767):
            p=build_npc_move(NPC,(0,65535,0x10000,1),(0xffffff,456,789,2),
                             1.25,speed=600,acceleration=accel,behavior_param=17)
            cpu=CPU(p[12:])
            self.assertEqual(cpu.run(0x393ec40),(0,len(p)-12))
            self.assertEqual(cpu.read(OUTPUT,8),NPC)
            self.assertEqual(cpu.read(OUTPUT+8,2),600)
            self.assertEqual(cpu.read(OUTPUT+0x10,2),accel&0xffff)
            self.assertEqual(cpu.read(OUTPUT+0x12,1),2)
            self.assertEqual(cpu.read(OUTPUT+0x13,1),0)
            self.assertEqual(cpu.read(OUTPUT+0x14,2),0)
            self.assertEqual(cpu.read(OUTPUT+0x17,2),65535)
            self.assertEqual(cpu.read(OUTPUT+0x19,1),1)
            self.assertEqual(cpu.read(OUTPUT+0x1c,1),1)
            self.assertEqual(cpu.read(OUTPUT+0xdb,1),0)
            self.assertEqual(cpu.read(OUTPUT+0xdc,1),1)
            self.assertEqual(cpu.read(OUTPUT+0xdd,4),0x3fa00000)
            self.assertEqual(cpu.read(OUTPUT+0xe1,1),17)
        for n in range(len(p)-12):
            self.assertNotEqual(CPU(p[12:12+n]).run(0x393ec40)[0],0)

    def test_npc_stop_single_point_and_compact_bounds(self):
        p=build_npc_stop(NPC,(123,456,789,0),0.5)
        cpu=CPU(p[12:])
        self.assertEqual(cpu.run(0x393ec40),(0,len(p)-12))
        self.assertEqual(cpu.read(OUTPUT+8,2),0)
        self.assertEqual(cpu.read(OUTPUT+0x12,1),1)
        self.assertEqual(cpu.read(OUTPUT+0x13,1),0)
        self.assertEqual(cpu.read(OUTPUT+0x14,2),123)
        for pos in ((-1,2,3,0),(1,2,0x1000000,0),(1,2,3,128),(1,2,None,0)):
            with self.assertRaises(ValueError):build_npc_stop(NPC,pos,0.0)
        with self.assertRaises(ValueError):build_npc_stop(PLAYER,(1,2,3,0),0.0)
        with self.assertRaises(ValueError):build_npc_move(NPC,(1,2,3,0),(4,5,6,0),0.0,speed=0)

    def test_same_scene_revive_original_state_feedback_order(self):
        packets=build_same_scene_revive(PLAYER,hp=(100,100),mp=(50,50),
            dingli=(30,100),position=(10,20,1000,0),direction=1.0)
        self.assertEqual([int.from_bytes(p[4:8],'big') for p in packets],[0xda3,0x53d,0xb])
        for p,va in zip(packets,(0x3ade570,0x3ad1530)):
            self.assertEqual(CPU(p[12:]).run(va),(0,len(p)-12))
        cpu=CPU(packets[0][12:]);cpu.run(0x3ade570)
        self.assertEqual(cpu.read(OUTPUT+11,4),11)
        self.assertEqual(cpu.read(OUTPUT+15,1),3)
        self.assertEqual([cpu.read(OUTPUT+16+i*4,4) for i in range(6)],
                         [100,100,50,50,30,100])


if __name__=='__main__':unittest.main()
