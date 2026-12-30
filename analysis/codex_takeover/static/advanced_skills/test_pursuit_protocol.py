"""Decode the original x64 15F in the bounded CPU; no running game."""
from pathlib import Path
import struct,sys,unittest
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'static/mall'))
from emulate_empty_actor import CPU,OUTPUT
from wudu_pursuit_protocol import build_pursuit_visual
from native_dungeon_packets import append_damage_feedback,_cast_layout

A=0x10000034fa033;B=0x2000000000123

class PursuitProtocolTests(unittest.TestCase):
    def test_original_decoder_target_direction_and_variable_length_path(self):
        p=build_pursuit_visual(A,B,65535,(100,200,10,0),(1600,700,12,0))
        cpu=CPU(p[12:]);self.assertEqual(cpu.run(0x3befef0),(0,len(p)-12))
        self.assertEqual(cpu.read(OUTPUT+4,8),A)
        self.assertEqual(cpu.read(OUTPUT+0x14,1),1)
        self.assertEqual(cpu.read(OUTPUT+0x15,8),B)
        targets,count_at,end,tags=_cast_layout(p)
        self.assertEqual(targets,[B]);self.assertEqual(tags,[36,31])
        self.assertEqual(struct.unpack_from('>HH',p,41),(65535,257))
        move=count_at+1+7
        self.assertEqual(p[move:move+2],bytes((31,0)))
        self.assertEqual(p[move+4],2)
        pts=[tuple(int.from_bytes(p[move+5+i*10+j*3:move+8+i*10+j*3],'big') for j in range(3)) for i in range(2)]
        self.assertEqual(pts,[(100,200,10),(1600,700,12)])
        self.assertNotIn(37,tags)
    def test_target2_does_not_collide_with_caster_or_cooperator_indices(self):
        p=build_pursuit_visual(A,B,9,(100,200,10,0),(200,100,20,0))
        q=append_damage_feedback(p,[(B,5,95,0)])
        cpu=CPU(q[12:]);self.assertEqual(cpu.run(0x3befef0),(0,len(q)-12))
        self.assertEqual(cpu.read(OUTPUT+0x21a+2*0x111+1,1),2)
    def test_invalid_actors_layers_coordinates_and_flow_reject(self):
        for actor,target,flow,start,end in (
            (B,A,1,(1,1,1,0),(2,2,2,0)),
            (A,A,1,(1,1,1,0),(2,2,2,0)),
            (A,B,65536,(1,1,1,0),(2,2,2,0)),
            (A,B,1,(1,1,1,0),(2,2,2,1)),
            (A,B,1,(1,1,-1,0),(2,2,2,0)),
            (A,B,1,(1,1,1,0),(2**24,2,2,0)),
        ):
            with self.assertRaises(ValueError):build_pursuit_visual(actor,target,flow,start,end)

if __name__=='__main__':unittest.main()
