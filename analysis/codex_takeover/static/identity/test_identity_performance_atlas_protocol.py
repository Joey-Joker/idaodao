import sys,struct,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import identity_performance_atlas_protocol as p

class AtlasNativeProtocolTests(unittest.TestCase):
    actor=0x10000034fa033
    def request(self,mid,value):return struct.pack('>IIIIQII',32,mid,0,1,self.actor,mid,value)
    def cpu(self,packet,decoder):
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'mall'))
        from emulate_empty_actor import CPU,OUTPUT
        cpu=CPU(packet[12:]);self.assertEqual(cpu.run(decoder),(0,len(packet)-12));return cpu,OUTPUT
    def test_original_create_request_and_collect_list_reserved(self):
        self.assertEqual(p.decode_request(0x45c5,self.request(0x45c5,151),self.actor)['atlas_id'],151)
        self.assertEqual(p.decode_request(0x45c7,self.request(0x45c7,0),self.actor)['reserved'],0)
        with self.assertRaises(ValueError):p.decode_request(0x45c5,self.request(0x45c5,151),self.actor+1)
    def test_native_create_has_third_error_not_fake_two_fields(self):
        packet=p.create_result(151,40102101,-100);cpu,out=self.cpu(packet,0x38f9c40)
        self.assertEqual(cpu.read(out,4),151);self.assertEqual(cpu.read(out+4,4),40102101);self.assertEqual(cpu.read(out+8,4),2**32-100)
        self.assertEqual(p.decode_snapshot(packet),dict(atlas_id=151,item_id=40102101,error=-100))
    def test_native_full_fixed1000_timestamps_no_count(self):
        times=[0]*1000;times[150]=1700000000;times[999]=1700000010
        packet=p.collection_list(times);cpu,out=self.cpu(packet,0x397cc60)
        self.assertEqual(len(packet),4016);self.assertEqual(cpu.read(out+4+150*4,4),1700000000)
        self.assertEqual(cpu.read(out+4+999*4,4),1700000010)
        self.assertEqual(p.decode_snapshot(packet)['times'],times)
        with self.assertRaises(ValueError):p.collection_list(times[:-1])
    def test_native_single_collection_and_original_failure_fields(self):
        packet=p.collected(151,1700000000);cpu,out=self.cpu(packet,0x3961f50)
        self.assertEqual(cpu.read(out,4),151);self.assertEqual(cpu.read(out+4,4),1700000000)
        result=p.decode_snapshot(p.failure(dict(action='atlas_create',atlas_id=151),-9))
        self.assertEqual(result,dict(atlas_id=151,item_id=0,error=-9))
        self.assertEqual(p.decode_snapshot(p.failure(dict(action='atlas_collect_list'),-9))['error'],-9)

if __name__=='__main__':unittest.main()
