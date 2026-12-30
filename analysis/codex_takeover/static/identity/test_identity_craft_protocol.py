import struct,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'static/mall')]
import identity_craft_protocol as p
from emulate_empty_actor import CPU,OUTPUT,STREAM
ACTOR=281475032260659
def request(mid,body,actor=ACTOR):return struct.pack('>IIQQI',28+len(body),mid,1,actor,mid)+body
def native(start,body):
    cpu=CPU(body);cpu.run(start)
    if cpu.get('eax')!=0 or cpu.read(STREAM+8,8)!=len(body):raise AssertionError('Native decoder rejected/not fully consumed')
    return cpu

class CraftProtocolTests(unittest.TestCase):
    def test_original_manufacture_request_native_offsets(self):
        body=struct.pack('>ii6iii',13001,2,2,0,3,2,31,5,1,1)
        command=p.decode_request(0x45CF,request(0x45CF,body),ACTOR)
        self.assertEqual(command['materials'],[dict(bag_type=2,bag_slot=0,item_num=3),dict(bag_type=2,bag_slot=31,item_num=5)])
        cpu=native(0x397cfa0,body)
        self.assertEqual(cpu.read(OUTPUT,4),13001);self.assertEqual(cpu.read(OUTPUT+4,4),2)
        self.assertEqual(cpu.read(OUTPUT+8,4),2);self.assertEqual(cpu.read(OUTPUT+12,4),0);self.assertEqual(cpu.read(OUTPUT+16,4),3)
        self.assertEqual(cpu.read(OUTPUT+0x188,4),1);self.assertEqual(cpu.read(OUTPUT+0x18c,4),1)
    def test_legacy_npc_recipe_request_and_original_result_order(self):
        body=struct.pack('>Qiiiii',2**49+99,7,1,2,32,1)
        c=p.decode_request(0x45BB,request(0x45BB,body),ACTOR);self.assertEqual(c['npc'],2**49+99)
        cpu=native(0x397c100,body);self.assertEqual(cpu.read(OUTPUT+8,4),7)
        cpu=native(0x38ff400,p.craft_result(7,9,-1)[12:])
        self.assertEqual([cpu.read(OUTPUT+o,4) for o in (0,4,8)],[7,9,0xffffffff])
    def test_book_original_recipe_ids_are_u16_not_i32(self):
        packet=p.skill_book([dict(skill_type=3,level=1,exp=11,recipes=[7,13001,65535])])
        cpu=native(0x397c8e0,packet[12:])
        self.assertEqual(cpu.read(OUTPUT,4),1)
        self.assertEqual([cpu.read(OUTPUT+4+o,4) for o in (0,4,8,12)],[3,1,11,3])
        self.assertEqual([cpu.read(OUTPUT+20+i*2,2) for i in range(3)],[7,13001,65535])
    def test_proficiency_luck_points_and_exchange_exact_native_scalars(self):
        packet=p.proficiency([dict(skill_type=3,level=2,exp=7,next_exp=100)])
        cpu=native(0x397d530,packet[12:]);self.assertEqual(cpu.read(OUTPUT+16,4),100)
        native(0x397d830,p.luck([dict(level=1,value=2)])[12:])
        native(0x3935220,p.create_points(100,1000)[12:])
        c=p.decode_request(0x45D7,request(0x45D7,struct.pack('>iB',100,3)),ACTOR)
        self.assertEqual((c['vitality'],c['skill_type']),(100,3))
        native(0x38f4dd0,struct.pack('>iB',100,3))
    def test_bounds_wrong_actor_truncation_trailing(self):
        raw=request(0x45CF,struct.pack('>iiii',3,0,0,0))
        for invalid in (raw[:-1],raw+b'\0',request(0x45CF,struct.pack('>ii',3,33))):
            with self.assertRaises(ValueError):p.decode_request(0x45CF,invalid,ACTOR)
        with self.assertRaises(ValueError):p.decode_request(0x45CF,raw,ACTOR+1)
        with self.assertRaises(ValueError):p.skill_book([dict(skill_type=1,level=1,exp=0,recipes=[65536])])

if __name__=='__main__':unittest.main()
