"""洞见每个原协议直接通过保留客户端总解码器解释验证。"""
import struct,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'static/mall'))
from emulate_empty_actor import CPU,OUTPUT
import canpian_protocol as wire

ACTOR=281475032260659


class CanpianProtocolTests(unittest.TestCase):
    def packet(self,mid,body,actor=ACTOR):
        return struct.pack('>IIQQI',28+len(body),mid,7,actor,mid)+body

    def decoded(self,mid,body):
        cpu=CPU(struct.pack('>I',mid)+body)
        self.assertEqual(cpu.run(0x3c1ea60),(0,4+len(body)))
        return cpu

    def test_native_fixed_request_fields(self):
        cases=((0x435e,'>B',(0,),{'reserved':0}),
               (0x4360,'>i',(123,),{'bag_pos':123}),
               (0x4362,'>ii',(3,4),{'canpian_pos':3,'cont_pos':4}),
               (0x4364,'>i',(3,),{'canpian_pos':3}),
               (0x4366,'>iQ',(4,2**34),{'cont_pos':4,'xiuwei':2**34}),
               (0x436e,'>ii',(3,4),{'source_pos':3,'destination_pos':4}))
        for mid,fmt,values,expected in cases:
            with self.subTest(mid=hex(mid)):
                body=struct.pack(fmt,*values);self.decoded(mid,body)
                self.assertEqual(wire.decode_request(mid,self.packet(mid,body),ACTOR),dict(mid=mid,**expected))

    def test_native_result_fields_in_original_order(self):
        packets=(wire.swap_in_response(32,5),wire.mount_response(4,5),wire.unmount_response(4),
                 wire.upgrade_response(5),wire.swap_response(4,5,7,8))
        expected=((32,5,0),(4,5,0),(4,0),(5,0),(4,5,7,8,0))
        for packet,values in zip(packets,expected):
            with self.subTest(mid=packet[4:8].hex()):
                mid=int.from_bytes(packet[4:8],'big');cpu=self.decoded(mid,packet[12:])
                self.assertEqual([cpu.read(OUTPUT+4+i*4,4)for i in range(len(values))],list(values))

    def test_native_info_pages_and_failure_counter(self):
        packet=wire.actor_info([[1,-1,3],[-1]*10],17)
        cpu=self.decoded(0x435f,packet[12:])
        self.assertEqual(cpu.read(OUTPUT+4,1),2)
        self.assertEqual(cpu.read(OUTPUT+5,1),3)
        self.assertEqual(cpu.read(OUTPUT+6,4),1)
        self.assertEqual(cpu.read(OUTPUT+10,4),2**32-1)
        self.assertEqual(cpu.read(OUTPUT+46,1),10)
        self.assertEqual(cpu.read(OUTPUT+415,4),17)

    def test_native_page_sync(self):
        packet=wire.page_sync(2,[0,-1,14]);cpu=self.decoded(0x4370,packet[12:])
        self.assertEqual(cpu.read(OUTPUT+4,1),2)
        self.assertEqual(cpu.read(OUTPUT+5,1),3)
        self.assertEqual(cpu.read(OUTPUT+6,4),0)
        self.assertEqual(cpu.read(OUTPUT+10,4),2**32-1)

    def test_request_owner_and_exact_size(self):
        body=struct.pack('>ii',3,4)
        for raw in (self.packet(0x4362,body,ACTOR+1),self.packet(0x4362,body+b'\0'),self.packet(0x4362,body[:-1])):
            with self.assertRaises(ValueError):wire.decode_request(0x4362,raw,ACTOR)
        self.assertIsNone(wire.decode_request(0x4372,self.packet(0x4372,bytes(12)),ACTOR))

    def test_page_bounds_and_no_numeric_coercion(self):
        for pages in ([[0]*11],[[0]]*11,[[True]]):
            with self.assertRaises(ValueError):wire.actor_info(pages)
        for page in (-1,10,True):
            with self.assertRaises(ValueError):wire.page_sync(page,[])

    def test_native_recycle_container_position_array_and_error(self):
        positions=[dict(container=9,position=25),dict(container=2,position=65535)]
        body=struct.pack('>iBHBH',2,9,25,2,65535)
        cpu=self.decoded(0x436c,body)
        self.assertEqual((cpu.read(OUTPUT+4,4),cpu.read(OUTPUT+8,1),cpu.read(OUTPUT+9,2)),(2,9,25))
        self.assertEqual(wire.decode_request(0x436c,self.packet(0x436c,body),ACTOR),dict(mid=0x436c,positions=positions))
        packet=wire.recycle_response(positions,17);cpu=self.decoded(0x436d,packet[12:])
        self.assertEqual(cpu.read(OUTPUT+56,4),17)
        for raw in (body+b'\0',body[:-1],struct.pack('>i',17)+bytes(51),struct.pack('>i',-1)):
            with self.assertRaises(ValueError):wire.decode_request(0x436c,self.packet(0x436c,raw),ACTOR)

    def test_native_reset_cost_arrays_and_responses(self):
        for mid,head in ((0x4368,(5,2,2)),(0x436a,(5,2))):
            body=struct.pack('>'+str(len(head)+4)+'i',*head,30,1,41,99)
            cpu=self.decoded(mid,body)
            self.assertEqual(cpu.read(OUTPUT+4,4),5)
            command=wire.decode_request(mid,self.packet(mid,body),ACTOR)
            self.assertEqual(command['cost_items'],[dict(position=30,count=1),dict(position=41,count=99)])
            if mid==0x4368:self.assertEqual(command['attr_pos'],2)
            for raw in (body+b'\0',body[:-1],struct.pack('>'+str(len(head))+'i',*head[:-1],17)+bytes(136)):
                with self.assertRaises(ValueError):wire.decode_request(mid,self.packet(mid,raw),ACTOR)
        for packet,expected in ((wire.sub_reset_response(5,2,7),(5,2,7)),(wire.teji_reset_response(5,7),(5,7))):
            cpu=self.decoded(int.from_bytes(packet[4:8],'big'),packet[12:])
            self.assertEqual(tuple(cpu.read(OUTPUT+4+i*4,4)for i in range(len(expected))),expected)


if __name__=='__main__':unittest.main()
