from pathlib import Path
import struct,sys,unittest
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'static/mall'))
from emulate_empty_actor import CPU,OUTPUT
import longzhu_protocol as p

class LongzhuCodecTests(unittest.TestCase):
    def native(self,mid,body):
        cpu=CPU(struct.pack('>I',mid)+body)
        result,cursor=cpu.run(0x3b823f0 if mid in (0x1997,0x1998) else 0x3c1ea60)
        self.assertEqual((result,cursor),(0,len(body)+4))
        self.assertEqual(cpu.read(OUTPUT,4),mid)
        return cpu
    def test_response_original_decoder_and_union(self):
        for state in (0,1):
            packet=p.switch_response(state,-123)
            cpu=self.native(0x4349,packet[12:])
            self.assertEqual(cpu.read(OUTPUT+4,1),state)
            self.assertEqual(cpu.read(OUTPUT+5,4),2**32-123)
        packet=p.upgrade_response(12,-7)
        cpu=self.native(0x433b,packet[12:])
        self.assertEqual(cpu.read(OUTPUT+4,4),2**32-7)
        self.assertEqual(cpu.read(OUTPUT+8,4),12)
    def test_real_request_shapes_original_decoder(self):
        cpu=self.native(0x433a,struct.pack('>IHBH',7,3,2,31))
        self.assertEqual([cpu.read(OUTPUT+4+off,size) for off,size in ((0,4),(4,2),(6,1),(7,2))],[7,3,2,31])
        for state in (0,1):self.assertEqual(self.native(0x4348,bytes([state])).read(OUTPUT+4,1),state)
        self.assertEqual(self.native(0x1997,struct.pack('>i',0)).read(OUTPUT+4,4),0)
    def test_teji_effect_actor_event_original_decoder(self):
        for state in (0,1):
            packet=p.teji_sync(281475032260659,state,[4409,4509,34801])
            cpu=CPU(packet[12:]);self.assertEqual(cpu.run(0x3ade570),(0,len(packet)-12))
            self.assertEqual(cpu.read(OUTPUT,8),281475032260659)
            self.assertEqual(cpu.read(OUTPUT+8,1),1)
            self.assertEqual(cpu.read(OUTPUT+9,1),0)
            self.assertEqual(cpu.read(OUTPUT+10,1),40)
            self.assertEqual(cpu.read(OUTPUT+11,1),state)
            self.assertEqual(cpu.read(OUTPUT+12,1),3)
            self.assertEqual([cpu.read(OUTPUT+13+2*i,2) for i in range(3)],[4409,4509,34801])
        for ids in ([1]*2,[0],[65536],[1]*25):
            with self.assertRaises(ValueError):p.teji_sync(1,0,ids)
    def test_full_thirteen_slot_data_original_decoder(self):
        rows=[dict(teji_id=1000+i,teji_exp=77+i,zhuomo_level=i,jinggong_level=2*i) for i in range(13)]
        rows[1]['langwen']=[[11,22],[-3,44]]
        packet=p.slot_info(rows,jinggong_cd=123,zhuomo_cd=456,cur_fumo_plan=1,teji_has_delete=1)
        cpu=self.native(0x1998,packet[12:]);base=OUTPUT+4
        self.assertEqual(cpu.read(base,1),13)
        for i in range(13):
            address=base+1+i*0x4dc
            self.assertEqual(cpu.read(address,2),i)
            self.assertEqual(cpu.read(address+6,2),2*i)
            self.assertEqual(cpu.read(address+0x4d,4),1000+i)
            self.assertEqual(cpu.read(address+0x51,4),77+i)
        self.assertEqual(cpu.read(base+1+0x4dc+0xc,1),2)
        self.assertEqual(cpu.read(base+0x3f2d,4),123)
        self.assertEqual(cpu.read(base+0x3f31,4),456)
        self.assertEqual(cpu.read(base+0x3f35,1),1)
        self.assertEqual(cpu.read(base+0x3f37,1),1)
    def test_truncated_original_payloads_reject(self):
        for mid,body,entry in ((0x4349,p.switch_response(1)[12:],0x3c1ea60),
                              (0x433b,p.upgrade_response(1)[12:],0x3c1ea60),
                              (0x1998,p.slot_info([{'teji_id':101,'teji_exp':9}])[12:],0x3b823f0)):
            wire=struct.pack('>I',mid)+body
            for n in range(len(wire)):
                with self.subTest(mid=mid,n=n):self.assertNotEqual(CPU(wire[:n]).run(entry)[0],0)
    def test_actor_bounds_shape(self):
        actor=123
        def req(mid,body,owner=actor):return struct.pack('>IIIIQI',28+len(body),mid,0,1,owner,mid)+body
        self.assertEqual(p.decode_request(0x4348,req(0x4348,b'\1'),actor),{'action':'switch_effect','state':1})
        self.assertEqual(p.decode_request(0x433a,req(0x433a,struct.pack('>IHBH',2,4,2,3)),actor)['count'],4)
        for raw in (req(0x4348,b'\1',124),req(0x4348,b'\2'),req(0x4348,b'')):
            with self.assertRaises(ValueError):p.decode_request(0x4348,raw,actor)
        for rows in ([{}]*14,[dict(fumo=[1])],[dict(unknown=1)],[dict(langwen=[[1,2]]*9)]):
            with self.assertRaises(ValueError):p.slot_info(rows)
        self.assertEqual(p.decode_request(123,b'',actor),None)
    def test_existing_shared_slot_fumo_preserved_and_native_decoded(self):
        fumo=[[dict(level=8,sets=[[10,20,30,40,50],[11,21,31,41,51]],spares=[[60,70]])],
              [dict(level=4,sets=[[1,2,3,4,5]],spares=[]),dict(level=9,sets=[],spares=[[9,8],[7,6]])]]
        packet=p.slot_info([dict(teji_id=100,teji_exp=200,fumo=fumo)],jinggong_cd=-1,zhuomo_cd=123,
            cur_fumo_plan=1,fumo_has_delete=2,teji_has_delete=3)
        cpu=self.native(0x1998,packet[12:]);base=OUTPUT+4+1+0x55
        self.assertEqual(cpu.read(base,1),2)
        sub=base+1+1 # firstplan count byte then first subposition
        self.assertEqual(cpu.read(sub,4),8)
        self.assertEqual(cpu.read(sub+4,4),2)
        self.assertEqual(cpu.read(sub+8,4),10)
        self.assertEqual(cpu.read(sub+0xd0,1),1)
        self.assertEqual(cpu.read(sub+0xd1,4),60)
        decoded=p.read_slot_info(packet[12:])
        self.assertEqual(decoded['slots'][0]['fumo'],fumo)
        self.assertEqual(p.slot_info(**decoded),packet)
        for end in range(len(packet)-12):
            with self.assertRaises(ValueError):p.read_slot_info(packet[12:12+end])

if __name__=='__main__':unittest.main()
