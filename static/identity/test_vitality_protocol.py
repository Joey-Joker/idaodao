"""Independent native field/order/bounds checks; no role saves or live state."""
from pathlib import Path
import struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from vitality_protocol import *

class VitalityCodecTests(unittest.TestCase):
    def test_sync_original_six_fields(self):
        packet=build_sync(12,450,0xFFFFFFFF,1700000000,3600,30)
        expected=bytes.fromhex('0000002400000e1100000e110000000c000001c2ffffffff6553f10000000e100000001e')
        self.assertEqual(packet,expected)
        self.assertEqual(decode_sync(packet),dict(current=12,maximum=450,next_restore=0xFFFFFFFF,last_update=1700000000,restore_sec=3600,restore_count=30))
    def test_notice_signed_delta(self):
        self.assertEqual(build_change(-12),bytes.fromhex('0000001000000e1200000e12fffffff4'))
        for value in (-2**31,-12,0,12,2**31-1):self.assertEqual(decode_change(build_change(value)),value)
    def test_lack_selector(self):
        self.assertEqual(build_lack_notice(1),bytes.fromhex('0000001000000e1300000e1300000001'))
        for value in (0,1,-1):self.assertEqual(decode_lack_notice(build_lack_notice(value)),value)
    def test_native_scalar_extremes_without_policy_defaults(self):
        values=(-2**31,2**31-1,0,2**32-1,-2**31,2**31-1)
        self.assertEqual(tuple(decode_sync(build_sync(*values)).values()),values)
    def test_reject_wrong_field_types_and_widths(self):
        valid=[1,100,0xFFFFFFFF,0,0,0]
        for index,invalids in enumerate(((True,1.0,2**31,-2**31-1),(False,'100',2**31),(True,-1,2**32),(False,-1,2**32),(True,2**31),(False,2**31))):
            for bad in invalids:
                values=valid.copy();values[index]=bad
                with self.assertRaises(ValueError):build_sync(*values)
        for builder in (build_change,build_lack_notice):
            for bad in (True,False,1.0,'1',2**31,-2**31-1):
                with self.assertRaises(ValueError):builder(bad)
    def test_reject_malformed_envelopes_and_trailing_data(self):
        packet=build_sync(1,2,0,0,0,0)
        for bad in (bytearray(packet),packet[:-1],packet+b'\0',bytes([1])+packet[1:],packet[:4]+struct.pack('>I',CHANGE)+packet[8:],packet[:8]+struct.pack('>I',CHANGE)+packet[12:]):
            with self.assertRaises(ValueError):decode_sync(bad)
        with self.assertRaises(ValueError):decode_change(build_lack_notice(1))
        with self.assertRaises(ValueError):decode_lack_notice(build_change(1))

if __name__=='__main__':unittest.main()
