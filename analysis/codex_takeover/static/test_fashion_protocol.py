from pathlib import Path
import struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from fashion_protocol import *

CAPTURE=bytes.fromhex('000000240000048a000000000000115f00010000034fa0330000048a0102000200040000')
ACTOR=0x10000034fa033


class FashionProtocolTests(unittest.TestCase):
    def test_real_collect_request(self):
        self.assertEqual(decode_collect_request(CAPTURE,ACTOR),dict(action=1,container=2,position=2,client_data=0x40000))

    def test_collect_result_native_widths(self):
        packet=build_collect_result(1234,0x40000)
        self.assertEqual(len(packet),30)
        self.assertEqual(struct.unpack('>IIIiBiiBi',packet),(30,0x48b,0x48b,0,1,1234,0,0,0x40000))
        self.assertEqual(struct.unpack_from('>iBiiBi',build_collect_result(0,-123,error=-10),12),(-10,1,0,0,0,-123))

    def test_reject_bad_envelopes(self):
        for p in (CAPTURE[:-1],CAPTURE+b'\0',CAPTURE[:28]+b'\4'+CAPTURE[29:]):
            with self.assertRaises(ValueError):decode_collect_request(p,ACTOR)
        with self.assertRaises(ValueError):decode_collect_request(CAPTURE,ACTOR+1)
        with self.assertRaises(ValueError):build_collect_result(0,0)
        with self.assertRaises(ValueError):build_collect_result(1,2**31)

    def test_native_set_and_equip_messages(self):
        ids=list(range(35));data=build_set_wire(ids,name='local')
        self.assertEqual(len(data),438)
        self.assertEqual(struct.unpack_from('>35i',data),tuple(ids))
        self.assertEqual(struct.unpack_from('>I',data,140)[0],6)
        self.assertEqual(data[144:150],b'local\0')
        self.assertEqual(struct.unpack_from('>ii',data,430),(0,0))
        def req(body):return struct.pack('>IIIIQI',28+len(body),0x48a,0,1,ACTOR,0x48a)+body
        parsed=decode_fashion_request(req(b'\2\1'+data+struct.pack('>i',0x1234)),ACTOR)
        self.assertEqual((parsed['set_index'],parsed['client_data'],parsed['fashion_ids']),(1,0x1234,tuple(ids)))
        result=build_set_result(1,data,0x1234)
        self.assertEqual(len(result),460)
        self.assertEqual(struct.unpack_from('>iBB',result,12),(0,2,1))
        self.assertEqual(result[18:-4],data)
        self.assertEqual(decode_fashion_request(req(b'\3\1'+struct.pack('>i',3)),ACTOR),dict(action=3,set_index=1,client_data=3))
        self.assertEqual(struct.unpack('>IIIiBBi',build_equip_result(1,3)),(22,0x48b,0x48b,0,3,1,3))

    def test_wardrobe_native_fixed_arrays(self):
        packet=build_wardrobe_info(((9,0),(9999,1234)))
        self.assertEqual(len(packet),174308)
        body=packet[12:]
        self.assertEqual(body[9//8],2)
        self.assertEqual(body[9999//8],128)
        self.assertEqual(struct.unpack_from('>i',body,1250+9999*4)[0],1234)
        # 1250 bit bytes,10000 i32 expiry,10000 (u64,i32) interactions.
        offset=1250+40000+120000
        self.assertEqual(body[offset:offset+25],bytes(25))
        self.assertEqual(body[offset+25],0)
        self.assertEqual(body[-30:],b'\0'+b'\1'*29)
        with self.assertRaises(ValueError):build_wardrobe_info(((10000,0),))
        with self.assertRaises(ValueError):validate_set_wire(bytes(432))

    def test_native_name_length_cursor_failure_regression(self):
        # Native failure was cursor+140+4 ->error-4 on an illegal name length0.
        # The former fixed-memory-layout set must be rejected now.
        with self.assertRaises(ValueError):validate_set_wire(bytes(460))
        data=build_set_wire(name=b'')
        self.assertEqual(len(data),433)
        self.assertEqual(data[140:145],b'\0\0\0\1\0')
        self.assertEqual(decode_set_wire(data)['name'],b'')
        for name in (b'a',b'x'*31):
            data=build_set_wire(name=name)
            self.assertEqual(len(data),433+len(name))
            self.assertEqual(decode_set_wire(data)['name'],name)
        bad=bytearray(build_set_wire(name=b'a'));bad[145]=1
        with self.assertRaises(ValueError):validate_set_wire(bad)
        bad=bytearray(build_set_wire(name=b'abc'));bad[145]=0
        with self.assertRaises(ValueError):validate_set_wire(bad)
        # Independent wire cursor, so no decoded-memory offsets are assumed.
        info=build_wardrobe_info(sets={2:build_set_wire(name=b'custom')})[12:]
        cursor=1250+40000+120000+4+4+9+4+4+1
        for index in range(1,31):
            cursor+=35*4
            length=struct.unpack_from('>I',info,cursor)[0];cursor+=4
            self.assertEqual(info[cursor:cursor+length],b'custom\0' if index==2 else b'\0')
            cursor+=length+35*4+35*4
            adjustments=struct.unpack_from('>i',info,cursor)[0];cursor+=4+18*adjustments+4
        self.assertEqual(cursor+30,len(info))


if __name__=='__main__':unittest.main()
