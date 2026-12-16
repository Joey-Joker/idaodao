"""Exact nonzero original city packets through retained native CPU decoder."""
from pathlib import Path
import sys,struct,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]));sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'mall'))
from emulate_empty_actor import CPU,OUTPUT
import identity_city_protocol as p
ACTOR=0x10000034fa033
def request(mid,body):return struct.pack('>IIQQI',28+len(body),mid,1,ACTOR,mid)+body
def work():return dict(energy=297,recovery_at=1000,skills=[dict(id=277001,level=1,points=7)],work_state=1,work_id=277001,
    start=1000,end=1300,reward_at=0,energy_cost=3,skill_point=3,money=6)
def row():return dict(juben_id=260001,npc_id=26000102,attributes=[3,6,2,4],items=[dict(id=99001,count=23)],work=work())
class CityCodecTests(unittest.TestCase):
    def native(self,packet):
        c=CPU(packet[8:]);ret,n=c.run(0x3cdd2b0);self.assertEqual(ret,0);self.assertEqual(n,len(packet)-8);return c
    def test_all_exact_basic_requests(self):
        for mid,body in[(0x8ad5,b'\x01'),(0x8ad7,struct.pack('>6i',260001,26000102,3,6,2,4)),
            (0x8ad9,bytes(4)),(0x8ae7,struct.pack('>2i',260001,26000102)),(0x8af2,struct.pack('>3i',0,260001,26000102)),
            (0x8af8,struct.pack('>2i',260001,26000102)),(0x8b39,bytes(4)),(0x8b3b,struct.pack('>2i',277001,5)),
            (0x8b3d,struct.pack('>2i',277001,1)),(0x8b3f,struct.pack('>i',277001))]:
            self.assertIsNotNone(p.decode_request(mid,request(mid,body),ACTOR));self.native(p.response(mid,body))
            with self.assertRaises(ValueError):p.decode_request(mid,request(mid,body+b'\0'),ACTOR)
    def test_native_result_packets_both_errors_and_success(self):
        for mid in(0x8ad8,0x8ada,0x8ae8,0x8af3,0x8af9,0x8b3c,0x8b3e,0x8b40):
            for e in(0,-120008):self.native(p.result(mid,e,juben_id=260001,npc_id=26000102))
    def test_native_full_nonzero_sync_all_nesting_and_counts(self):
        self.native(p.snapshot(0,0,[]))
        c=self.native(p.snapshot(260001,26000102,[row()],work_skills=[dict(id=277001,level=1)]))
        self.assertEqual(c.read(OUTPUT+4,4),260001)
        self.assertEqual(c.read(OUTPUT+8,4),26000102)
        self.assertEqual(c.read(OUTPUT+4+0xc+0x14,4),260001)
        self.assertEqual(c.read(OUTPUT+4+0xc+0x2ac,4),297)
    def test_native_full_work_info_actual_field_offsets(self):
        c=self.native(p.work_info(260001,26000102,work()));base=OUTPUT+4+8
        self.assertEqual(c.read(base,4),297);self.assertEqual(c.read(base+4,4),1000)
        self.assertEqual(c.read(base+0xfc,4),1);self.assertEqual(c.read(base+0x100,4),277001)
        self.assertEqual(c.read(base+0x118,4),3);self.assertEqual(c.read(base+0x120,4),6)
    def test_owner_and_native_bounds(self):
        with self.assertRaises(ValueError):p.decode_request(0x8ad9,request(0x8ad9,bytes(4)),ACTOR+1)
        with self.assertRaises(ValueError):p.snapshot(260001,26000102,[row()]*4)
        with self.assertRaises(ValueError):p.work_data(dict(work(),skills=[dict(id=1,level=1,points=0)]*21))
        with self.assertRaises(ValueError):p.failure(dict(mid=0x8ad9),0)
if __name__=='__main__':unittest.main()
