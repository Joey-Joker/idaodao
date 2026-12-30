from pathlib import Path
import struct,sys,unittest
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'static/mall'))
from emulate_empty_actor import CPU,OUTPUT
import langwen_protocol as p


class OriginalLangwenCodec(unittest.TestCase):
    ACTOR=281475032260659
    def request(self,mid,body,actor=None):
        return struct.pack('>IIIIQI',28+len(body),mid,0,1,actor or self.ACTOR,mid)+body
    def native(self,mid,body):
        result=CPU(struct.pack('>I',mid)+body)
        self.assertEqual(result.run(0x3c1ea60),(0,4+len(body)))
        return result
    def test_unlock_original_decoder_and_native_response(self):
        body=struct.pack('>ii',12,7)
        decoded=p.decode_request(0x4356,self.request(0x4356,body),self.ACTOR)
        self.assertEqual(decoded,dict(action='langwen_unlock',slot=12,position=7))
        cpu=self.native(0x4356,body)
        self.assertEqual((cpu.read(OUTPUT+4,4),cpu.read(OUTPUT+8,4)),(12,7))
        packet=p.unlock_response(12,7,-123)
        cpu=self.native(0x4357,packet[12:])
        self.assertEqual([cpu.read(OUTPUT+4+i*4,4)for i in range(3)],[2**32-123,12,7])
    def test_original_operation_decoder_multiple_rows_and_costs(self):
        operations=[dict(type=0,slot=0,position=1,id=432110101,source_id=0),
                    dict(type=1,slot=12,position=7,id=432110102,source_id=432110101)]
        body=struct.pack('>i',2)+b''.join(struct.pack('>iiiii',*[r[k]for k in p.OP_FIELDS])for r in operations)
        body+=struct.pack('>i',2)+struct.pack('>iiB',35,1,1)+struct.pack('>iiB',7,3,0)
        row=p.decode_request(0x4358,self.request(0x4358,body),self.ACTOR)
        self.assertEqual(row['operations'],operations)
        self.assertEqual(row['costs'],[dict(position=35,count=1,in_bag=1),dict(position=7,count=3,in_bag=0)])
        cpu=self.native(0x4358,body);base=OUTPUT+4
        self.assertEqual(cpu.read(base,4),2)
        self.assertEqual([cpu.read(base+4+20*j+4*i,4)for j in range(2)for i in range(5)],
                         [r[k]for r in operations for k in p.OP_FIELDS])
        self.assertEqual(cpu.read(base+0xa4,4),2)
        self.assertEqual([cpu.read(base+0xa8+9*j+i,s)for j in range(2)for i,s in ((0,4),(4,4),(8,1))],[35,1,1,7,3,0])
        cpu=self.native(0x4359,p.operation_response(operations,-7)[12:])
        self.assertEqual(cpu.read(OUTPUT+4,4),2**32-7)
        self.assertEqual(cpu.read(OUTPUT+8,4),2)
        self.assertEqual([cpu.read(OUTPUT+12+20*j+4*i,4)for j in range(2)for i in range(5)],
                         [r[k]for r in operations for k in p.OP_FIELDS])
    def test_native_and_host_truncation_and_ownership_reject(self):
        body=struct.pack('>i',1)+struct.pack('>iiiii',0,0,0,432110101,0)+struct.pack('>i',1)+struct.pack('>iiB',1,1,1)
        for end in range(len(body)):
            with self.assertRaises(ValueError):p.decode_request(0x4358,self.request(0x4358,body[:end]),self.ACTOR)
            self.assertNotEqual(CPU(struct.pack('>I',0x4358)+body[:end]).run(0x3c1ea60)[0],0)
        with self.assertRaises(ValueError):p.decode_request(0x4358,self.request(0x4358,body,self.ACTOR+1),self.ACTOR)
        with self.assertRaises(ValueError):p.decode_request(0x4358,self.request(0x4358,body+b'\0'),self.ACTOR)
        for count in (-1,9):
            with self.assertRaises(ValueError):p.decode_request(0x4358,self.request(0x4358,struct.pack('>i',count)),self.ACTOR)
        for count in (-1,17):
            with self.assertRaises(ValueError):p.decode_request(0x4358,self.request(0x4358,struct.pack('>ii',0,count)),self.ACTOR)
    def test_full_scheme_data_original_decoder(self):
        schemes=[dict(name='离线方案',slots=[[[0,432110101],[1,0]],*([[]]*12)]),
                 dict(name='另一套',slots=[[],[[4,432330301]]])]
        body=p.data([(432110101,3),(432330301,4)],schemes,1)[12:]
        cpu=CPU(struct.pack('>I',0x8ac2)+body)
        self.assertEqual(cpu.run(0x3cd62b0),(0,len(body)+4))
        base=OUTPUT+4
        self.assertEqual([cpu.read(base+i,4)for i in(0,4,8,12,16)],[2,432110101,3,432330301,4])
        self.assertEqual(cpu.read(base+0x804,4),2)
        self.assertEqual(cpu.read(base+0x808,1),'离'.encode()[0])
        self.assertEqual(cpu.read(base+0x808+0x40,4),13)
        self.assertEqual(cpu.read(base+0x808+0x44,1),2)
        self.assertEqual(cpu.read(base+0x808+0x45,4),0)
        self.assertEqual(cpu.read(base+0x808+0x49,4),432110101)
        # Native scheme stride=0x40(name)+4(count)+13*0x41(socket array).
        stride=0x391
        self.assertEqual(cpu.read(base+0x808+stride,1),'另'.encode()[0])
        self.assertEqual(cpu.read(base+0x808+5*stride,4),1)
        for end in range(len(body)):
            self.assertNotEqual(CPU(struct.pack('>I',0x8ac2)+body[:end]).run(0x3cd62b0)[0],0)

if __name__=='__main__':unittest.main()
