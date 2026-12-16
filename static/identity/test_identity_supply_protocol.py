"""Interpret original native decoders; never execute a target function."""
import struct,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'static/mall'))
from emulate_empty_actor import CPU,OUTPUT,STREAM
from identity_supply_protocol import personal_limits,is_limit_request

class SupplyProtocol(unittest.TestCase):
    def test_original_wrapper_action7_and_exact_five_fields(self):
        rows=[dict(iSiid=3623,dwCount=2,iRefresh=0,iLast_refresh=0,iStock=7),dict(iSiid=3654,dwCount=20,iRefresh=0,iLast_refresh=0,iStock=19)]
        wire=personal_limits(rows)[12:];cpu=CPU(wire);cpu.reg.update(rdx=0x37dd,r8=STREAM)
        self.assertEqual(cpu.run(0x3a66cf0),(0,len(wire)))
        self.assertEqual(cpu.read(OUTPUT,1),7);self.assertEqual(cpu.read(OUTPUT+1,4),2)
        for i,row in enumerate(rows):
            self.assertEqual([cpu.read(OUTPUT+5+i*20+j*4,4)for j in range(5)],list(row.values()))
        empty=personal_limits([])[12:];cpu=CPU(empty);cpu.reg.update(rdx=0x37dd,r8=STREAM)
        self.assertEqual(cpu.run(0x3a66cf0),(0,len(empty)))
    def test_request_exact_owner_and_snapshot_bounds(self):
        raw=struct.pack('>IIQQI',29,0x37de,1,123,0x37de)+b'\x07'
        self.assertTrue(is_limit_request(raw,123))
        for wrong in(raw+b'\0',raw[:-1]+b'\x01'):
            with self.assertRaises(ValueError):is_limit_request(wrong,123)
        with self.assertRaises(ValueError):is_limit_request(raw,124)
        row=dict(iSiid=3623,dwCount=0,iRefresh=0,iLast_refresh=0,iStock=7)
        for rows in([row,row],[row]*5001,[dict(row,dwCount=-1)],[dict(row,iStock=True)]):
            with self.assertRaises(ValueError):personal_limits(rows)
    def test_captured_live_login_query_five_byte_payload(self):
        raw=bytes.fromhex('00000021000037de000000000000036500010000034fa033000037de0700000000')
        actor=281475032260659
        self.assertTrue(is_limit_request(raw,actor))
        cpu=CPU(raw[28:]);cpu.reg.update(rdx=0x37de,r8=STREAM)
        self.assertEqual(cpu.run(0x3a66cf0),(0,5));self.assertEqual(cpu.read(OUTPUT,1),7)
        self.assertEqual(cpu.read(OUTPUT+1,4),0)
        # A lone tag was an old offline fixture, not the complete native union.
        short=CPU(b'\x07');short.reg.update(rdx=0x37de,r8=STREAM)
        result,consumed=short.run(0x3a66cf0)
        self.assertEqual((result&0xffffffff,consumed),(0xfffffffe,1))
        for value in(1,2,0x000cf627,-1):
            query=raw[:-4]+struct.pack('>i',value)
            self.assertTrue(is_limit_request(query,actor))
            cpu=CPU(query[28:]);cpu.reg.update(rdx=0x37de,r8=STREAM)
            self.assertEqual(cpu.run(0x3a66cf0),(0,5))
            self.assertEqual(cpu.read(OUTPUT+1,4),value&0xffffffff)

if __name__=='__main__':unittest.main()
