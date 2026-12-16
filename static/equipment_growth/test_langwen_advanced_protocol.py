from pathlib import Path
import struct,sys,unittest
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'static/mall'))
from emulate_empty_actor import CPU,OUTPUT
import langwen_advanced_protocol as p


class OriginalAdvancedCodec(unittest.TestCase):
    ACTOR=281475032260659
    def request(self,mid,body):return struct.pack('>IIIIQI',28+len(body),mid,0,1,self.ACTOR,mid)+body
    def native(self,mid,body):
        c=CPU(struct.pack('>I',mid)+body)
        self.assertEqual(c.run(0x3cd62b0 if mid>=0x8000 else 0x3c1ea60),(0,4+len(body)))
        return c
    def test_smelt_swap_original_decoders(self):
        costs=struct.pack('>i',2)+struct.pack('>iiB',35,1,1)+struct.pack('>iiB',432110101,2,0)
        for mid,body in [(0x435a,costs),(0x435c,struct.pack('>iiiB',0,35,432110102,1)+costs)]:
            c=self.native(mid,body);command=p.decode_request(mid,self.request(mid,body),self.ACTOR)
            self.assertEqual(command['costs'],[dict(position=35,count=1,in_bag=1),dict(position=432110101,count=2,in_bag=0)])
            base=OUTPUT+4
            if mid==0x435c:
                self.assertEqual([c.read(base+i,s)for i,s in ((0,4),(4,4),(8,4),(12,1))],[0,35,432110102,1])
            for end in range(len(body)):
                with self.assertRaises(ValueError):p.decode_request(mid,self.request(mid,body[:end]),self.ACTOR)
                self.assertNotEqual(CPU(struct.pack('>I',mid)+body[:end]).run(0x3c1ea60)[0],0)
        c=self.native(0x435d,p.swap_response(1,dict(position=35,in_bag=1),432110101,432110102)[12:])
        self.assertEqual([c.read(OUTPUT+4+i,s)for i,s in ((0,4),(4,4),(8,4),(12,4),(16,1),(17,4),(21,4))],[0,1,35,432110101,1,432110101,432110102])
        self.native(0x435b,p.smelt_response()[12:])
    def test_original_scheme_requests_and_replies(self):
        text='方案二'.encode()+b'\0';name=struct.pack('>I',len(text))+text
        samples=[(0x8ac3,struct.pack('>i',2),'langwen_scheme_switch'),(0x8ac7,struct.pack('>i',2),'langwen_scheme_delete'),
                 (0x8ac5,name+struct.pack('>i',-1),'langwen_scheme_create'),(0x8ac9,struct.pack('>i',2)+name,'langwen_scheme_rename')]
        for mid,body,action in samples:
            self.native(mid,body);command=p.decode_request(mid,self.request(mid,body),self.ACTOR)
            self.assertEqual(command['action'],action)
            reply=p.scheme_response(action,index=2,name='方案二');self.native(int.from_bytes(reply[4:8],'big'),reply[12:])
            for end in range(len(body)):
                with self.assertRaises(ValueError):p.decode_request(mid,self.request(mid,body[:end]),self.ACTOR)
                self.assertNotEqual(CPU(struct.pack('>I',mid)+body[:end]).run(0x3cd62b0)[0],0)
        with self.assertRaises(ValueError):p.scheme_response('langwen_scheme_create',name='字'*11)
    def test_counts_ownership_and_tail(self):
        for mid,max_count,prefix in [(0x435a,32,b''),(0x435c,16,struct.pack('>iiiB',0,35,432110102,1))]:
            for count in(-1,max_count+1):
                with self.assertRaises(ValueError):p.decode_request(mid,self.request(mid,prefix+struct.pack('>i',count)),self.ACTOR)
        body=struct.pack('>i',1)
        with self.assertRaises(ValueError):p.decode_request(0x8ac3,self.request(0x8ac3,body),self.ACTOR+1)
        with self.assertRaises(ValueError):p.decode_request(0x8ac3,self.request(0x8ac3,body+b'\0'),self.ACTOR)

if __name__=='__main__':unittest.main()
