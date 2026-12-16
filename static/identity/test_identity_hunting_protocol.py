import sys,struct,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import identity_hunting_protocol as p

class HuntingProtocol(unittest.TestCase):
    actor=0x10000034fa033
    def request(self,mid,body):return struct.pack('>IIIIQI',28+len(body),mid,0,1,self.actor,mid)+body
    def native(self,body,decoder):
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'mall'))
        from emulate_empty_actor import CPU,OUTPUT
        cpu=CPU(body);self.assertEqual(cpu.run(decoder),(0,len(body)));return cpu,OUTPUT
    def test_original_three_request_decoders_and_field_offsets(self):
        for kind,size in ((0,28),(1,56),(2,36)):
            fields={k:0 for k in p.FIELDS[kind]}
            fields.update({k:0.25 for k in fields if k.startswith('angle_')or k=='strength'})
            if 'target'in fields:fields['target']=9876543210123
            if 'spell_id'in fields:fields['spell_id']=2000003
            body=p.request_payload(kind,fields);self.assertEqual(len(body),4+size)
            cpu,out=self.native(body,0x399bdd0)
            self.assertEqual(cpu.read(out,4),kind)
            if 'target'in fields:self.assertEqual(cpu.read(out+4+(0x30 if kind==1 else 8),8),fields['target'])
            self.assertEqual(p.decode_request(0x48e6,self.request(0x48e6,body),self.actor)['action'],('shoot_prepare','shoot_release','shoot_success')[kind])
    def test_notify_original_native_and_no_padding(self):
        rows=((p.prepare_sync(self.actor,[1,0,0]),24),(p.release_sync(self.actor,[1,0,0],0.8,987),36),(p.hit_sync(self.actor,987,True),22))
        for packet,size in rows:
            self.assertEqual(len(packet[12:]),size)
            cpu,out=self.native(packet[12:],0x399d040)
            self.assertEqual(cpu.read(out+4,8),self.actor)
        self.native(p.result(2,-123)[12:],0x38f3320)
        self.native(p.ground_info()[12:],0x399d150)
    def test_strict_unknown_owner_lengths_and_finiteness(self):
        f={k:0 for k in p.FIELDS[0]};body=p.request_payload(0,f)
        for bad in(body[:-1],body+b'\0',struct.pack('>i',3)):
            with self.assertRaises(ValueError):p.decode_request(0x48e6,self.request(0x48e6,bad),self.actor)
        with self.assertRaises(ValueError):p.decode_request(0x48e6,self.request(0x48e6,body),self.actor+1)
        f['angle_x']=float('nan')
        with self.assertRaises(ValueError):p.request_payload(0,f)
    def test_original_trap_sync_count_and_outcome_native_decoders(self):
        row=dict(rid=1234567890123,expires=1793540000,position=[100,200,300,0],map_id=10011)
        for count in(0,1,5):
            body=p.trap_sync([row]*count)[12:];self.assertEqual(len(body),8+count*36)
            cpu,out=self.native(body,0x399d040);self.assertEqual(cpu.read(out+4,4),count)
            if count:self.assertEqual(cpu.read(out+8,8),row['rid']);self.assertEqual(cpu.read(out+8+32,4),10011)
        for success in(False,True):
            body=p.trap_outcome(987,row['rid'],success=success)[12:]
            cpu,out=self.native(body,0x399d040);self.assertEqual(cpu.read(out,4),2 if success else 1);self.assertEqual(cpu.read(out+4,8),987)
        self.native(p.trap_timeout(row['rid'])[12:],0x399d040)
        with self.assertRaises(ValueError):p.trap_sync([row]*6)

if __name__=='__main__':unittest.main()
