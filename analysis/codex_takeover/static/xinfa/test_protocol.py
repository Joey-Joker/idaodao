"""Run our bytes through original decoder instructions in the offline interpreter."""
from pathlib import Path
import struct,sys,unittest
HERE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(HERE));sys.path.insert(0,str(HERE/'static/mall'))
import xinfa_protocol as p
from emulate_empty_actor import CPU,OUTPUT

class CodecTests(unittest.TestCase):
    def decode(self,packet,codec):
        cpu=CPU(packet[12:]);result,n=cpu.run(codec)
        self.assertEqual(result,0);self.assertEqual(n,len(packet)-12)
        return cpu
    def test_full_empty_info_native(self):
        packet=p.info({});self.assertEqual(len(packet),343)
        c=self.decode(packet,0x39897c0)
        self.assertEqual(c.read(OUTPUT+4+0x16a,2),65535)
    def test_realistic_old_bag_native(self):
        state={'page_names':['测试'],'bag':{'3':{'id':401,'level':2,'cycle':1,'primary':[11,12,13,14,15,16,17,18]}},'pages':{'0':{'2':3}}}
        c=self.decode(p.info(state),0x39897c0)
        self.assertEqual(c.read(OUTPUT+4+0x2a6,2),3)
        self.assertEqual(c.read(OUTPUT+4+0x2a8,4),401)
        self.assertEqual(c.read(OUTPUT+4+0x2a8+8,1),2)
        self.assertEqual(c.read(OUTPUT+4+0x2a8+0xa,4),11)
        self.assertEqual(c.read(OUTPUT+4+0x16a+4,2),3)
    def test_new_group_potential_row_native(self):
        row=dict(id=522,level=0,cycle=0,peiyang_value=5000,primary=[0]*8,
                 primary_levels=[1,0,0,2,0,0,0,0],primary_exp=[0]*8)
        c=self.decode(p.bag_update(0,row),0x398a5f0)
        self.assertEqual(c.read(OUTPUT+2+0x6e,4),5)
        self.assertEqual([c.read(OUTPUT+2+0x72+12*i+4,4) for i in range(5)],[1,0,0,2,0])
        self.assertEqual(c.read(OUTPUT+2+0x72+12*4,4),4)
        self.assertEqual(c.read(OUTPUT+2+0x72+8,4),0)
        self.assertEqual(c.read(OUTPUT+2+0xae,4),0)
        legacy=self.decode(p.bag_update(3,dict(id=501)),0x398a5f0)
        self.assertEqual(legacy.read(OUTPUT+2+0x6e,4),0)
        self.assertEqual(len(p.bag_update(0,row)),12+2+122+12*5+4)
        c=self.decode(p.info({'bag':{'0':row}}),0x39897c0)
        self.assertEqual(c.read(OUTPUT+4+0x2a8+0x6e,4),5)
        self.assertEqual(c.read(OUTPUT+4+0x2a8+0x72+12*3+4,4),2)
    def test_notifications_and_acks_native(self):
        ordinary=self.decode(p.bag_update(3,{'id':401},0),0x398a5f0)
        self.assertEqual(ordinary.read(OUTPUT+0x437,4),0)
        acquired=self.decode(p.bag_update(3,{'id':401},1),0x398a5f0)
        self.assertEqual(acquired.read(OUTPUT+0x437,4),1)
        self.decode(p.place_response(3,2,0),0x398c200)
        self.decode(p.take_response(2,0),0x398c620)
        self.decode(p.simple_response(0x459e),0x38f24d0)
        self.decode(p.simple_response(0x45a6),0x38f24d0)
        self.decode(p.exchange_response(3,100),0x398d130)
        self.decode(p.yanxi_response(3,7),0x394c9a0)
        self.decode(p.yanxi_break_response(3,2),0x3922530)
        self.decode(p.skill_response(3,19000031,4000),0x398d5d0)
        self.decode(p.training_response(3),0x398c800)
        self.decode(p.training_response(65535),0x398c800)
        self.decode(p.bag_update(3,{'id':501,'skills':[19000031]}),0x398a5f0)
        self.decode(p.bag_update(3,{'id':501,'active':[{'channel':3,'position':6,'level':1}]}),0x398a5f0)
    def test_new_bag_compact_arrays_native(self):
        row=dict(id=1001,source_id=510,source_position=9,cw_ids=[401,501],cw_efficiency=[1,2],
            nx_attrs=[3556,3557],nx_qualities=[3,4],nx_candidates=[[3558,3559],[3560]],bitmap=[3,2,0],cycle=1,instance_uid='123456789')
        c=self.decode(p.response(1,p.new_row(row)),0x3984620)
        self.assertEqual(c.read(OUTPUT,4),1001);self.assertEqual(c.read(OUTPUT+8,2),9)
        self.assertEqual(c.read(OUTPUT+0xb2,8),123456789)
        self.decode(p.info({'new_bag':{'0':row},'pages_new':{'0':{'2':0}}}),0x39897c0)
    def test_tengxin_and_milestone_original_codecs(self):
        from xinfa_tengxin_protocol import tengxin_response,milestone_row,info_with_milestones
        milestone={'group_id':1,'total_count':5,'claimed':0,
                   'cw_pity':[{'efficiency':2,'progress':3},{'efficiency':3,'progress':5}],
                   'nx_pity':[{'id':1,'progress':2}]}
        row=dict(id=1001,source_id=510,source_position=2,cw_ids=[501],cw_efficiency=[1],
                 nx_attrs=[3331],nx_qualities=[3],nx_candidates=[[]],bitmap=[0]*17,cycle=1,instance_uid='123')
        self.decode(tengxin_response(2,151102,[(0,row)],milestone),0x3985f80)
        self.decode(tengxin_response(2,151102,error=1),0x3985f80)
        self.decode(p.response(1,milestone_row(milestone)),0x39852c0)
        self.decode(info_with_milestones({'new_bag':{'0':row},'milestones':{'1':milestone}}),0x39897c0)
    def test_known_request_shapes(self):
        actor=123
        for mid,body in [(0x45af,struct.pack('>HBB',3,2,0)),(0x45b1,b'\2\0'),(0x459d,struct.pack('>Hi',3,10)),(0x45a1,b'\0\3'),(0x45ab,bytes(4))]:
            raw=struct.pack('>IIQQI',28+len(body),mid,0,actor,mid)+body
            self.assertEqual(p.decode_request(mid,raw,actor)['mid'],mid)
            with self.assertRaises(ValueError):p.decode_request(mid,raw,actor+1)
            with self.assertRaises(ValueError):p.decode_request(mid,raw+b'\0',actor)
    def test_exchange_separate_count_position_arrays_native(self):
        body=struct.pack('>Hi',65535,6304)+struct.pack('>i2H2i',2,1,2,3,5)+struct.pack('>ii',0,0)+struct.pack('>i',0)
        self.decode(p.response(1,body),0x398ce50)
        raw=struct.pack('>IIQQI',28+len(body),0x459f,0,123,0x459f)+body
        decoded=p.decode_request(0x459f,raw,123)
        self.assertEqual(decoded['items'],[{'count':1,'position':3},{'count':2,'position':5}])

if __name__=='__main__':unittest.main()
