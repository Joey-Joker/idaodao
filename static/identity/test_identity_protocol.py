import sys,struct,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import identity_protocol as p
ACTOR=0x10000034fa033
def request(mid,body):return struct.pack('>IIIIQI',28+len(body),mid,0,1,ACTOR,mid)+body
EXP=dict(zip(p.EXP_FIELDS,(100000,200000,15,300000,99,1600000000)))
ROW={'identity_index':1,'identity_id':9,'identity_state':2,'level':1,'consume_exp':120,
     'talents':[{'talent_id':1,'talent_level':2},{'talent_id':30,'talent_level':1}]}

class IdentityProtocolTests(unittest.TestCase):
    def test_requests_fields_sizes_and_actor(self):
        self.assertEqual(p.decode_request(0xc27,request(0xc27,b'\x09\x01'),ACTOR)['identity_index'],1)
        self.assertEqual(p.decode_request(0xc29,request(0xc29,b'\x09'),ACTOR)['identity_id'],9)
        self.assertEqual(p.decode_request(0xc2b,request(0xc2b,b'\x02'),ACTOR)['identity_index'],2)
        cmd=p.decode_request(0xc4f,request(0xc4f,b'\x09\x1e\x01'),ACTOR)
        self.assertEqual((cmd['identity_id'],cmd['talent_id'],cmd['talent_level']),(9,30,1))
        self.assertEqual(p.decode_request(0xc51,request(0xc51,b'\x09\x02'),ACTOR)['page'],2)
        for mid in p.REQUESTS:
            with self.assertRaises(ValueError):p.decode_request(mid,request(mid,b''),ACTOR)
        with self.assertRaises(ValueError):p.decode_request(0xc29,request(0xc29,b'\x09'),ACTOR+1)

    def test_snapshot_full_roundtrip(self):
        train=[{'identity_id':9,'talent_id':30,'talent_level':1,'value':-12}]
        auto=[{'identity_id':4,'talent_id':3,'talent_level':2}]
        expected={'talent_exp':EXP,'identities':[ROW], 'reset_times':2,'last_reset_time':123,
                  'train':train,'has_return_auto_learn_exp':1,'auto_learn':auto}
        self.assertEqual(p.decode_snapshot(p.initial(EXP,[ROW],2,123,train,1,auto)),expected)
        self.assertEqual(p.decode_snapshot(p.single(ROW)),ROW)
        self.assertEqual(len(p.initial(dict.fromkeys(p.EXP_FIELDS,0),[])),53)

    def test_original_reply_shapes(self):
        self.assertEqual(p.change(-123)[12:],struct.pack('>i',-123))
        self.assertEqual(p.cancel(-123)[12:],struct.pack('>i',-123))
        self.assertEqual(p.unlock(3,-123)[12:],struct.pack('>iB',-123,3))
        self.assertEqual(p.learn(9,30,1,-123)[12:],struct.pack('>BBBi',9,30,1,-123))
        self.assertEqual(p.one_click_upgrade(9,2,-123)[12:],struct.pack('>BBi',9,2,-123))
        for mid,body in ((0xc27,b'\x09\x01'),(0xc29,b'\x09'),(0xc2b,b'\x02'),(0xc4f,b'\x09\x1e\x01'),(0xc51,b'\x09\x02')):
            self.assertNotEqual(p.failure(p.decode_request(mid,request(mid,body),ACTOR),-123)[12:],bytes(4))

    def test_native_counts_bound_and_truncation(self):
        with self.assertRaises(ValueError):p.initial(EXP,[ROW]*13)
        with self.assertRaises(ValueError):p.single(dict(ROW,talents=ROW['talents']*51))
        with self.assertRaises(ValueError):p.initial(EXP,[],train=[{'identity_id':1,'talent_id':1,'talent_level':1,'value':0}]*201)
        with self.assertRaises(ValueError):p.initial(EXP,[],auto_learn=[{'identity_id':1,'talent_id':1,'talent_level':1}]*201)
        for packet in (p.initial(EXP,[ROW]),p.single(ROW),p.attributes(range(97))):
            with self.assertRaises(ValueError):p.decode_snapshot(packet[:-1])
            with self.assertRaises(ValueError):p.decode_snapshot(packet+b'\0')
        with self.assertRaises(ValueError):p.attributes([0]*96)
        with self.assertRaises(ValueError):p.attributes([False]*97)

    def test_original_native_decoder_accepts_full_snapshot(self):
        # Interprets archived decoder instructions, never attaches or executes
        # machine code. Distinct values expose misplaced counts/packed strides.
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'mall'))
        from emulate_empty_actor import CPU,OUTPUT
        train=[{'identity_id':9,'talent_id':30,'talent_level':1,'value':-12}]
        auto=[{'identity_id':4,'talent_id':3,'talent_level':2}]
        wire=p.initial(EXP,[ROW],2,123,train,1,auto)[12:]
        cpu=CPU(wire);ret,used=cpu.run(0x3ad3130)
        self.assertEqual((ret,used),(0,len(wire)))
        self.assertEqual(cpu.read(OUTPUT+0x20,4),1)
        self.assertEqual(cpu.bytes(OUTPUT+0x24,3),b'\x01\x09\x02')
        self.assertEqual(cpu.read(OUTPUT+0x2f,2),2)
        self.assertEqual(cpu.bytes(OUTPUT+0x31,4),b'\x01\x02\x1e\x01')
        self.assertEqual(cpu.read(OUTPUT+0xa20,2),1)
        self.assertEqual(cpu.bytes(OUTPUT+0xa22,3),b'\x09\x1e\x01')
        self.assertEqual(cpu.read(OUTPUT+0xf9a,1),1)
        self.assertEqual(cpu.read(OUTPUT+0xf9b,2),1)
        self.assertEqual(cpu.bytes(OUTPUT+0xf9d,3),b'\x04\x03\x02')

if __name__=='__main__':unittest.main()
