import struct,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'static/mall')]
import identity_treasure_protocol as p
from emulate_empty_actor import CPU,OUTPUT,STREAM
ACTOR=281475032260659

def native(start,packet):
    body=packet[12:]
    cpu=CPU(body);cpu.run(start)
    if cpu.get('eax')!=0 or cpu.read(STREAM+8,8)!=len(body):
        raise AssertionError((hex(start),cpu.get('eax'),cpu.read(STREAM+8,8),len(body)))
    return cpu

class TreasureProtocolTests(unittest.TestCase):
    def test_single_request_original_slot_count_and_rsp(self):
        body=struct.pack('>iB',31,5)
        raw=struct.pack('>IIQQI',33,0x4807,1,ACTOR,0x4807)+body
        self.assertEqual(p.decode_request(0x4807,raw,ACTOR)['count'],5)
        c=CPU(body);c.run(0x38f4dd0)
        self.assertEqual(c.read(OUTPUT,4),31);self.assertEqual(c.read(OUTPUT+4,1),5)
        native(0x38f24d0,p.single_result(-1))
        for bad in (raw+b'0',raw[:-1]):
            with self.assertRaises(ValueError):p.decode_request(0x4807,bad,ACTOR)
        with self.assertRaises(ValueError):p.decode_request(0x4807,raw,ACTOR+1)

    def test_map_scan_original_u16_districts(self):
        packet=p.map_result(10002,2**49+1,[dict(district_id=3,count=7)],10,20)
        c=native(0x39967c0,packet)
        self.assertEqual(c.read(OUTPUT+12,2),1)
        self.assertEqual(c.read(OUTPUT+14,4),3)
        self.assertEqual(c.read(OUTPUT+18,4),7)
        self.assertEqual(c.read(OUTPUT+0x20e,4),10)
        native(0x39654f0,p.finding(10002,2**49+1,20))

    def test_position_discriminated_success_failure_union(self):
        row=dict(x=-10,y=30,distance=40,timestamp=50,expires=60)
        c=native(0x3996960,p.position_result(10002,7,row))
        self.assertEqual(c.read(OUTPUT+16,4),0xfffffff6)
        self.assertEqual(c.read(OUTPUT+28,4),50)
        failure=dict(error=-131500,range=2,direction=3,timestamp=50,expires=60)
        c=native(0x3996960,p.position_result(10002,7,failure))
        self.assertEqual(c.read(OUTPUT+16,4),2)
        self.assertEqual(c.read(OUTPUT+20,4),3)
        self.assertEqual(c.read(OUTPUT+28,4),50)

    def test_point_dig_vanish_original_offsets(self):
        point=dict(x=10,y=20,return_time=30,expires=40)
        c=native(0x3996e90,p.point_found(10002,7,point))
        self.assertEqual([c.read(OUTPUT+12+o,4)for o in (0,4,8,12)],[10,20,30,40])
        c=native(0x3996c80,p.dig_result(10002,7,10,20))
        self.assertEqual(c.read(OUTPUT+4,4),10002)
        native(0x3995e70,p.vanish(10002,7,10,20))

    def test_actor_info_nested_counts_and_empty_login(self):
        row=dict(x=10,y=20,distance=30,timestamp=40,expires=50)
        point=dict(x=10,y=20,return_time=30,expires=40)
        c=native(0x3996b10,p.actor_info(10002,7,positions=[row],points=[point],
            normal_count=dict(id=1,last_update=2,daily=3,weekly=4,monthly=5,free_num=6)))
        self.assertEqual(c.read(OUTPUT+0x420,2),1)
        self.assertEqual(c.read(OUTPUT+0x49a,4),1)
        self.assertEqual(c.read(OUTPUT+0x500+8,2),3)
        native(0x3996b10,p.actor_info(10002,7))
        native(0x39394a0,p.counter(dict(id=1,daily=20)))

    def test_original_caps_scalar_types(self):
        with self.assertRaises(ValueError):p.brief_body([dict(district_id=1,count=1)]*65)
        with self.assertRaises(ValueError):p.actor_info(10002,7,points=[{}]*6)
        with self.assertRaises(ValueError):p.single_result(True)

if __name__=='__main__':unittest.main()
