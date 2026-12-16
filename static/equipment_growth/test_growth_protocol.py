from pathlib import Path
import struct,sys,unittest
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'static/mall'))
from emulate_empty_actor import CPU,OUTPUT
import equipment_growth_protocol as p

class GrowthProtocolTests(unittest.TestCase):
    def original(self,mid,body):
        cpu=CPU(struct.pack('>I',mid)+body)
        self.assertEqual(cpu.run(0x3c1ea60),(0,4+len(body)))
        self.assertEqual(cpu.read(OUTPUT,4),mid)
        return cpu
    def request(self,mid,body,actor=659):
        return struct.pack('>IIIIQI',28+len(body),mid,0,1,actor,mid)+body
    def test_both_original_request_decoders(self):
        for mid,action in ((0x4330,'jinggong'),(0x4336,'zhuomo')):
            body=struct.pack('>HBHH',12,2,259,513)
            cpu=self.original(mid,body)
            self.assertEqual([cpu.read(OUTPUT+4+o,s)for o,s in ((0,2),(2,1),(3,2),(5,2))],[12,2,259,513])
            self.assertEqual(p.decode_request(mid,self.request(mid,body),659),dict(action=action,slot=12,material_container=2,material_position=259,count=513))
    def test_both_responses_original_union(self):
        for action,mid in (('jinggong',0x4331),('zhuomo',0x4337)):
            packet=p.upgrade_response(action,12,-7)
            cpu=self.original(mid,packet[12:])
            self.assertEqual((cpu.read(OUTPUT+4,4),cpu.read(OUTPUT+8,2)),(2**32-7,12))
    def test_every_truncated_original_packet_fails(self):
        for mid,body in ((0x4330,struct.pack('>HBHH',12,2,259,513)),(0x4336,struct.pack('>HBHH',12,2,259,513)),(0x4331,p.upgrade_response('jinggong',12)[12:]),(0x4337,p.upgrade_response('zhuomo',12)[12:])):
            wire=struct.pack('>I',mid)+body
            for end in range(len(wire)):
                with self.subTest(mid=mid,end=end):self.assertNotEqual(CPU(wire[:end]).run(0x3c1ea60)[0],0)
    def test_native_envelope_and_boundary_rejection(self):
        body=struct.pack('>HBHH',0,2,1,1)
        for raw in (self.request(0x4330,body,660),self.request(0x4330,body+b'\0'),self.request(0x4330,body[:-1]),self.request(0x4330,struct.pack('>HBHH',13,2,1,1)),self.request(0x4330,struct.pack('>HBHH',0,2,1,0))):
            with self.assertRaises(ValueError):p.decode_request(0x4330,raw,659)
        self.assertIsNone(p.decode_request(1,b'',659))
        with self.assertRaises(ValueError):p.upgrade_response('jinggong',13)

if __name__=='__main__':unittest.main()
