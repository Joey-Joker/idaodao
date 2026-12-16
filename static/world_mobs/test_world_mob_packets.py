"""Pure public-map packet composition; original x64 decoder verification."""
from pathlib import Path
import struct,sys,unittest
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
sys.path.insert(0,str(HERE.parent/'mall'))
from emulate_empty_actor import CPU,OUTPUT
from world_mob_packets import *
from skill_protocol import build_cast_visual_probe
from native_dungeon_packets import append_damage_feedback
PLAYER=0x10000034fa033
NPC=0x2000000001234


class WorldMobPacketTests(unittest.TestCase):
    def test_cast_identity_default_and_flow_preserved(self):
        p=build_cast_visual_probe(17105001,PLAYER,7,routine=0x101)
        self.assertEqual(accepted_identity(p),dict(caster=PLAYER,skill_id=17105001,
            request_flow=7,routine=0x101,is_default=True,targets=()))
        q=hit_feedback(p,target=NPC,damage=11,hp=(89,100),caster=PLAYER,
            skill_id=17105001,request_flow=7)
        self.assertEqual([int.from_bytes(x[4:8],'big') for x in q],[0x15f,0xda3])
        for packet,decoder in zip(q,(0x3befef0,0x3ade570)):
            self.assertEqual(CPU(packet[12:]).run(decoder),(0,len(packet)-12))
        self.assertEqual(accepted_identity(q[0])['targets'],(NPC,))

    def test_lethal_hit_retains_corpse_until_separate_leave(self):
        p=build_cast_visual_probe(17105001,PLAYER,7,routine=0x100)
        packets=hit_feedback(p,target=NPC,damage=100,hp=(0,100),caster=PLAYER,
            skill_id=17105001,request_flow=7,timestamp=123)
        self.assertEqual([int.from_bytes(x[4:8],'big') for x in packets],[0x15f,0xda3,0x533])
        cpu=CPU(packets[2][12:]);self.assertEqual(cpu.run(0x38f5fd0),(0,12))
        self.assertEqual(cpu.read(OUTPUT,4),123)
        self.assertEqual(cpu.read(OUTPUT+4,8),NPC)

    def test_reject_unaccepted_duplicate_or_mismatched_hit(self):
        kwargs=dict(target=NPC,damage=1,hp=(99,100),caster=PLAYER,skill_id=17105001,request_flow=7)
        p=build_cast_visual_probe(17105001,PLAYER,7,routine=1)
        with self.assertRaises(ValueError):hit_feedback(p,**kwargs)
        p=build_cast_visual_probe(17105001,PLAYER,7,routine=0x100)
        for change in ({'caster':PLAYER+1},{'request_flow':8},{'target':PLAYER},
                       {'damage':0},{'timestamp':123},{'hp':(0,100)}):
            with self.assertRaises(ValueError):hit_feedback(p,**(kwargs|change))
        q=append_damage_feedback(p,[(NPC,1,99,0)])
        with self.assertRaises(ValueError):hit_feedback(q,**kwargs)

    def test_spawn_refresh_positive_hp_and_native_leave(self):
        # Synthetic IDs validate codecs only; no resource placement is granted.
        spawn=NpcSpawn(NPC,7788,100,200,300,name='test',hp=(100,100),camp=9,nature=3)
        packets=refresh_feedback(spawn,dingli=(10,10))
        self.assertEqual([int.from_bytes(x[4:8],'big') for x in packets],[0x597,0x58d,0xda3])
        cpu=CPU(packets[0][12:])
        # PrimitiveU64 decoder takes streamRCX/outputRDX, unlike struct codecs.
        cpu.reg['rcx'],cpu.reg['rdx']=cpu.reg['rdx'],cpu.reg['rcx']
        self.assertEqual(cpu.run(0x38e8430),(0,8))
        self.assertEqual(cpu.read(OUTPUT,8),NPC)
        cpu=CPU(packets[2][12:]);self.assertEqual(cpu.run(0x3ade570),(0,len(packets[2])-12))
        self.assertEqual(cpu.read(OUTPUT+11,4),9)
        with self.assertRaises(ValueError):spawn_feedback(NpcSpawn(NPC,7788,1,2,3))
        with self.assertRaises(ValueError):spawn_feedback(NpcSpawn(NPC,7788,1,2,3,hp=(0,100)))

    def test_cast_time_selection_precedes_union_without_nearest_fallback(self):
        req=dict(selected_target_id=NPC,target_type=1,target_raw=(NPC+1).to_bytes(8,'big').hex())
        self.assertEqual(selected_candidate(req),NPC)
        req['selected_target_id']=0
        self.assertEqual(selected_candidate(req),NPC+1)
        req.update(target_type=3,target_raw='')
        self.assertEqual(selected_candidate(req),0)
        req.update(target_type=1,target_raw='xx')
        with self.assertRaises(ValueError):selected_candidate(req)


if __name__=='__main__':unittest.main()
