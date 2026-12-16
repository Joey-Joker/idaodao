from pathlib import Path
import struct,sys,unittest
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'static/mall'))
from emulate_empty_actor import CPU,OUTPUT
import fumo_protocol as p

class FumoProtocolTests(unittest.TestCase):
    def original(self,mid,body):
        cpu=CPU(struct.pack('>I',mid)+body)
        self.assertEqual(cpu.run(0x3c1ea60),(0,4+len(body)))
        return cpu
    def request(self,mid,body,actor=659):return struct.pack('>IIIIQI',28+len(body),mid,0,1,actor,mid)+body
    def test_real_reset_confirm_and_book_request_layout(self):
        for mid,body in ((0x434e,struct.pack('>BHB',1,12,1)),(0x4350,struct.pack('>BHBBB',1,12,1,1,2)),(0x4352,struct.pack('>ii',2,514))):
            cpu=self.original(mid,body)
            command=p.decode_request(mid,self.request(mid,body),659)
            if mid==0x4352:
                self.assertEqual((cpu.read(OUTPUT+4,4),cpu.read(OUTPUT+8,4)),(2,514))
                self.assertEqual(command,dict(action='fumo_learn',container=2,position=514))
            else:
                self.assertEqual([cpu.read(OUTPUT+4+off,size)for off,size in ((0,1),(1,2),(3,1))],[1,12,1])
                if mid==0x4350:self.assertEqual((cpu.read(OUTPUT+8,1),cpu.read(OUTPUT+9,1)),(1,2))
                self.assertEqual(command['subposition'],1)
    def test_original_response_layouts(self):
        for action,mid in (('fumo_reset',0x434f),('fumo_confirm',0x4351)):
            command=dict(action=action,container=1,position=12,subposition=1,operation=1)
            body=p.operation_response(command,-7)[12:];cpu=self.original(mid,body)
            self.assertEqual((cpu.read(OUTPUT+4,1),cpu.read(OUTPUT+5,2),cpu.read(OUTPUT+7,1)),(1,12,1))
            self.assertEqual(cpu.read(OUTPUT+8+(action=='fumo_confirm'),4),2**32-7)
    def test_original_full_learned_and_notification(self):
        rows=[[0,1,3],[12,2,2]]
        for mid,packet in ((0x4354,p.full_info(rows,2)),(0x4355,p.learned_notification(rows))):
            cpu=self.original(mid,packet[12:]);self.assertEqual(cpu.read(OUTPUT+4,4),2)
            for index,row in enumerate(rows):
                base=OUTPUT+8+9*index
                self.assertEqual([cpu.read(base+off,size)for off,size in ((0,4),(4,1),(5,4))],row)
            if mid==0x4354:self.assertEqual((cpu.read(OUTPUT+4+0x248,1),cpu.read(OUTPUT+4+0x249,1)),(2,0))
    def test_all_original_truncations_fail(self):
        packets=[(0x434e,struct.pack('>BHB',1,12,1)),(0x4350,struct.pack('>BHBBB',1,12,1,1,2)),(0x4352,struct.pack('>ii',2,514)),(0x4354,p.full_info([[0,1,3]])[12:]),(0x4355,p.learned_notification([[0,1,3]])[12:])]
        for mid,body in packets:
            wire=struct.pack('>I',mid)+body
            for end in range(len(wire)):
                with self.subTest(mid=mid,end=end):self.assertNotEqual(CPU(wire[:end]).run(0x3c1ea60)[0],0)
    def test_boundary_rejects(self):
        for mid,body in ((0x434e,struct.pack('>BHB',1,12,2)),(0x4350,struct.pack('>BHBBB',1,12,1,1,10)),(0x4352,struct.pack('>ii',-1,1))):
            with self.assertRaises(ValueError):p.decode_request(mid,self.request(mid,body),659)
        with self.assertRaises(ValueError):p.full_info([[0,1,3],[0,1,2]])
    def test_pod_bytes_match_original_cpu_decoders(self):
        from longzhu_protocol import fumo
        rows=[[0,1,3],[12,2,2]];cpu=self.original(0x4354,p.full_info(rows,2)[12:])
        self.assertEqual(p.full_info_pod(rows,2),cpu.bytes(OUTPUT+4,0x38a))
        plans=[[dict(level=3,sets=[[100,11101,105,11102,7],[90,11103,0,0,0]],spares=[[60,11104]])],
            [dict(level=2,sets=[[60,21101,0,0,4]],spares=[]),dict(level=1,sets=[[30,22101,0,0,0]],spares=[[25,22102]])]]
        cpu=CPU(fumo(plans));self.assertEqual(cpu.run(0x39194b0),(0,len(fumo(plans))))
        self.assertEqual(p.fumo_pod(plans),cpu.bytes(OUTPUT,0x487))
        slots=[dict(fumo=plans)]+[dict(fumo=[])for _ in range(12)]
        pod=p.slot_array_pod(slots)
        self.assertEqual((pod[0],len(pod)),(13,1+13*0x487))
        self.assertEqual(pod[1:1+0x487],p.fumo_pod(plans))

if __name__=='__main__':unittest.main()
