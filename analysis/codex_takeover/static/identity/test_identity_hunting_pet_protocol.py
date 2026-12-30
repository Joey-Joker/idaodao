"""Original retained native decoder emulation, no live process functions."""
import copy,sys,struct,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'static/mall'))
from emulate_empty_actor import CPU,OUTPUT,STREAM
import identity_hunting_pet_protocol as p

class PetProtocol(unittest.TestCase):
    def row(self):
        return dict(rid=1234567890123,type_id=30101001,name='虎纹猫',gender=0,propagate_count=0,birth_time=1000,life_state=1,status_mask=0,
            max_common_skills=1,common_skills=[dict(skill_id=30100,max_level=1)],max_special_skills=1,special_skills=[dict(skill_id=30110,max_level=1)],
            vitality=dict(current=100,maximum=100,next_restore=2**32-1,last_update=1000,restore_sec=0,restore_count=0),
            frozen_time=0,purity_value=0,quick_grow_count=0)
    def native(self,body,decoder,mid=None):
        cpu=CPU(body)
        if mid is not None:cpu.reg.update(rdx=mid,r8=STREAM)
        self.assertEqual(cpu.run(decoder),(0,len(body)));return cpu
    def test_original_record_decoder_values_and_notifications(self):
        row=self.row();cpu=self.native(p.encode_record(row),0x399f8d0)
        self.assertEqual(cpu.read(OUTPUT,8),row['rid']);self.assertEqual(cpu.read(OUTPUT+8,4),row['type_id'])
        self.assertEqual(cpu.read(OUTPUT+0x42,4),1);self.assertEqual(cpu.read(OUTPUT+0x86,4),1)
        self.assertEqual(cpu.read(OUTPUT+0x9e,4),100)
        self.native(p.pet_born(row)[12:],0x39a39b0,0x48dd)
        self.native(p.pet_bag([row])[12:],0x39a39b0,0x48dd)
        self.native(p.pet_bag([])[12:],0x39a39b0,0x48dd)
        self.native(p.pet_bag_reply([row])[12:],0x39a39b0,0x48dc)
    def test_record_bounds_and_no_implicit_defaults(self):
        for change in(dict(name='字'*11),dict(gender=3),dict(common_skills=[dict(skill_id=1,max_level=1)]*9)):
            row=self.row();row.update(change)
            with self.assertRaises(ValueError):p.encode_record(row)
        row=self.row();del row['vitality']
        with self.assertRaises(ValueError):p.encode_record(row)
        with self.assertRaises(ValueError):p.pet_bag([self.row(),self.row()])
    def test_original_exact_request_decoder_getbag_status(self):
        for body in(b'\x01'+struct.pack('>i',0),b'\x09'+struct.pack('>QiB',1234567890123,1,1)):
            self.native(body,0x39a39b0,0x48db)
            raw=struct.pack('>IIQQI',28+len(body),0x48db,1,123,0x48db)+body
            self.assertIn(p.decode_request(raw,123)['action'],('get_pet_bag','set_pet_status'))
    def test_own_follow_reply_status_and_pet_vitality_native_decoders(self):
        row=self.row()
        self.native(p.skill_reply(row['rid'],90011,123)[12:],0x39a39b0,0x48dc)
        self.native(p.status_reply(row['rid'],3,True)[12:],0x39a39b0,0x48dc)
        self.native(p.vitality_notify(row['rid'],row['vitality'])[12:],0x39a39b0,0x48dd)
        body=b'\x04'+struct.pack('>iQiiiQ',1,row['rid'],0,90011,0,123)
        self.native(body,0x39a39b0,0x48db)
        raw=struct.pack('>IIQQI',28+len(body),0x48db,1,123,0x48db)+body
        self.assertEqual(p.decode_request(raw,123)['skill_id'],90011)

    def test_original_show_request_and_ground_reply(self):
        rid = self.row()['rid']
        position = [10100,20500,-80,0]
        body = struct.pack('>BiQiii4i',4,1,rid,0,90002,1,*position)
        self.native(body,0x39a39b0,0x48db)
        raw = struct.pack('>IIQQI',28+len(body),0x48db,1,123,0x48db)+body
        self.assertEqual(p.decode_request(raw,123),
                         dict(action='show_pet',rid=rid,skill_id=90002,position=position))
        reply = p.show_reply(rid,90002,position)
        cpu = self.native(reply[12:],0x39a39b0,0x48dc)
        self.assertEqual(cpu.bytes(OUTPUT+5,32),struct.pack('<Qii4i',rid,90002,1,*position))
        shortened = CPU(reply[12:-1])
        shortened.reg.update(rdx=0x48dc,r8=STREAM)
        self.assertNotEqual(shortened.run(0x39a39b0)[0],0)

if __name__=='__main__':unittest.main()
