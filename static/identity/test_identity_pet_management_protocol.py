"""Actual retained native decoder instruction emulation; no native execution."""
import struct,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'static/mall'))
from emulate_empty_actor import CPU,OUTPUT,STREAM
import identity_pet_management_protocol as p

OWNER=281475032260659
PET=0x6000123456789abc


def request(body,owner=OWNER):return struct.pack('>IIQQI',28+len(body),0x48db,1,owner,0x48db)+body


class ManagementProtocol(unittest.TestCase):
    def native(self,body,mid):
        cpu=CPU(body);cpu.reg.update(rdx=mid,r8=STREAM)
        self.assertEqual(cpu.run(0x39a39b0),(0,len(body)))
        return cpu

    def test_original_delete_decoder_and_golden(self):
        body=p.delete_body(PET)
        self.assertEqual(body.hex(),'026000123456789abc')
        cpu=self.native(body,0x48db)
        self.assertEqual(cpu.read(OUTPUT,1),2);self.assertEqual(cpu.read(OUTPUT+1,8),PET)
        self.assertEqual(p.decode_request(request(body),OWNER),dict(action='delete_pet',rid=PET))

    def test_original_rename_decoder_utf8_and_golden(self):
        body=p.rename_body(PET,'小猫')
        self.assertEqual(body.hex(),'056000123456789abc00000007e5b08fe78cab00')
        cpu=self.native(body,0x48db)
        self.assertEqual(cpu.read(OUTPUT,1),5);self.assertEqual(cpu.read(OUTPUT+1,8),PET)
        self.assertEqual(cpu.bytes(OUTPUT+9,7),'小猫'.encode()+b'\0')
        self.assertEqual(p.decode_request(request(body),OWNER),dict(action='rename_pet',rid=PET,name='小猫'))

    def test_original_31byte_boundary_not_characters(self):
        for name in('a'*31,'猫'*10+'x'):
            body=p.rename_body(PET,name);self.native(body,0x48db)
            self.assertEqual(p.decode_request(request(body),OWNER)['name'],name)
        for name in('','a'*32,'猫'*11,'a\0b','\ud800'):
            with self.assertRaises(ValueError):p.rename_body(PET,name)

    def test_original_reply_both_rid_not_null_placeholder(self):
        for tag,build in((2,p.delete_reply),(5,p.rename_reply)):
            for error in(0,p.ERROR_NOT_EXIST,p.ERROR_CANNOT_SET_NAME):
                packet=build(PET,error=error);body=packet[12:]
                self.assertEqual(len(body),13)
                cpu=self.native(body,0x48dc)
                self.assertEqual(cpu.read(OUTPUT,4),error&0xffffffff)
                self.assertEqual(cpu.read(OUTPUT+4,1),tag)
                self.assertEqual(cpu.read(OUTPUT+5,8),PET)

    def test_original_delete_notify(self):
        packet=p.delete_notify(PET);cpu=self.native(packet[12:],0x48dd)
        self.assertEqual(cpu.read(OUTPUT,1),5);self.assertEqual(cpu.read(OUTPUT+1,8),PET)

    def test_original_info_sync_full_record(self):
        from static.identity.test_identity_hunting_pet_protocol import PetProtocol
        row=PetProtocol().row();row['name']='新名字'
        cpu=self.native(p.info_sync(row)[12:],0x48dd)
        self.assertEqual(cpu.read(OUTPUT,1),13)
        self.assertEqual(cpu.read(OUTPUT+1,8),row['rid'])
        self.assertEqual(cpu.bytes(OUTPUT+13,len('新名字'.encode())+1),'新名字'.encode()+b'\0')

    def test_malformed_envelope_owner_tag_or_trailing_rejected(self):
        good=p.rename_body(PET,'小猫')
        for raw in(request(good,OWNER+1),request(b''),request(b'\x06'),request(good+b'x'),request(p.delete_body(PET)+b'x'),request(b'\x02')):
            with self.assertRaises(ValueError):p.decode_request(raw,OWNER)
        raw=bytearray(request(good));raw[24:28]=b'\0'*4
        with self.assertRaises(ValueError):p.decode_request(raw,OWNER)

    def test_invalid_native_cstrings_native_decoder_rejects(self):
        for raw in(b'noNUL',b'a\0b\0',b'x'*32+b'\0'):
            body=b'\x05'+struct.pack('>QI',PET,len(raw))+raw
            cpu=CPU(body);cpu.reg.update(rdx=0x48db,r8=STREAM)
            code,_=cpu.run(0x39a39b0);self.assertNotEqual(code,0)
            with self.assertRaises(ValueError):p.decode_request(request(body),OWNER)

    def test_empty_native_cstring_is_stricter_ui_boundary(self):
        # Codec alone accepts terminal-NUL-only; UI2B78CD5 rejects empty.
        body=b'\x05'+struct.pack('>QI',PET,1)+b'\0';self.native(body,0x48db)
        with self.assertRaises(ValueError):p.decode_request(request(body),OWNER)

    def test_strict_unsigned_fields_and_no_hidden_economics(self):
        for rid in(0,-1,2**64,True,'1'):
            with self.assertRaises(ValueError):p.delete_body(rid)
        for err in(True,-2**31-1,2**31):
            with self.assertRaises(ValueError):p.rename_reply(PET,error=err)
        self.assertEqual(set(p.decode_request(request(p.rename_body(PET,'名')),OWNER)),{'action','rid','name'})


if __name__=='__main__':unittest.main()
