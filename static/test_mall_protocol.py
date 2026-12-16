"""Independent native STORE field/length and rejection checks."""
from pathlib import Path
import struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from mall_protocol import *
ACTOR=0x10000034fa033
def request(entry=0,detail=bytes(4),rows=((9001,2,100,0),)):
    body=struct.pack('>Bi',0,len(rows))+b''.join(struct.pack('>iiiB',*r) for r in rows)
    body+=bytes([entry])+detail+struct.pack('>ii',-1,0)
    return struct.pack('>IIIIQI',28+len(body),0x3a6b,0,19,ACTOR,0x3a6b)+body
class MallProtocolTests(unittest.TestCase):
    def test_account_and_limits_independent_unpack(self):
        packet=build_account_info(123456,890)
        self.assertEqual(struct.unpack('>IIIiIQ',packet),(28,0x3a68,0x3a68,0,123456,890))
        self.assertEqual(struct.unpack('>IIIiiiii',build_empty_limit_info()),(32,0x3a6a,0x3a6a,0,0,0,0,0))
    def test_normal_single_buy_and_result(self):
        packet=request();self.assertEqual(len(packet),59)
        parsed=decode_buy_request(packet,ACTOR)
        self.assertEqual(parsed['rows'],[dict(commodity_id=9001,count=2,price=100,price_type=0)])
        self.assertEqual(parsed['client_tick'],19)
        result=build_buy_result(parsed,200)
        self.assertEqual(len(result),51)
        self.assertEqual(struct.unpack_from('>iBQi',result,12),(0,0,200,1))
        self.assertEqual(struct.unpack_from('>iiiB',result,29),(9001,2,100,0))
        self.assertEqual(result[42:],bytes(9))
    def test_limit_maps_native_order_and_bounds(self):
        packet=build_limit_info(personal=((7001,2),(7002,3)),server_remaining=((8001,9),),accumulate_remaining=((9001,4),),daojucheng=((10001,5),))
        self.assertEqual(struct.unpack_from('>IIIi',packet),(72,0x3a6a,0x3a6a,0))
        self.assertEqual(struct.unpack_from('>iii',packet,16),(1,8001,9))
        self.assertEqual(struct.unpack_from('>iiiii',packet,28),(2,7001,2,7002,3))
        self.assertEqual(struct.unpack_from('>iii',packet,48),(1,9001,4))
        self.assertEqual(struct.unpack_from('>iii',packet,60),(1,10001,5))
        for kwargs in ({'server_remaining':((1,0),)*101},{'personal':((1,0),)*801},{'accumulate_remaining':((1,0),)*801},{'daojucheng':((1,0),)*801},{'personal':((1,True),)}):
            with self.assertRaises(ValueError):build_limit_info(**kwargs)
    def test_turing_entry_and_cart_bounds(self):
        parsed=decode_buy_request(request(1,struct.pack('>Bi',1,7)),ACTOR)
        self.assertEqual(parsed['entry_detail'],b'\1\0\0\0\7')
        self.assertEqual(len(build_buy_result(parsed,200)),52)
        many=decode_buy_request(request(rows=((1,1,1,0),)*50),ACTOR)
        self.assertEqual(len(many['rows']),50)
    def test_malformed_and_foreign_rejected(self):
        good=request()
        for bad in (good[:-1],good+b'\0',request(2,bytes(4)),request(rows=((1,1,1,0),)*51)):
            with self.assertRaises(ValueError):decode_buy_request(bad,ACTOR)
        with self.assertRaises(ValueError):decode_buy_request(good,ACTOR+1)
        bad=bytearray(good);struct.pack_into('>i',bad,29,-1)
        with self.assertRaises(ValueError):decode_buy_request(bytes(bad),ACTOR)
    def test_query_ownership(self):
        q=struct.pack('>IIIIQIi',32,0x3a67,0,1,ACTOR,0x3a67,0)
        self.assertEqual(decode_empty_query(q,0x3a67,ACTOR),0)
        with self.assertRaises(ValueError):decode_empty_query(q,0x3a67,ACTOR+1)
    def test_consume_info_and_salegift_info(self):
        self.assertEqual(struct.unpack('>IIIiQi',build_consume_info(0x123456789,17)),(28,0x3a73,0x3a73,0,0x123456789,17))
        self.assertEqual(struct.unpack('>IIIiiqq',build_salegift_info()),(36,0x3a75,0x3a75,0,0,0,0))
        self.assertEqual(struct.unpack('>IIIiiqq',build_salegift_info(101,123456789012,234567890123)),(36,0x3a75,0x3a75,0,101,123456789012,234567890123))
        for mid in (0x3a72,0x3a74):
            query=struct.pack('>IIIIQI',32,mid,0,0x54a,ACTOR,mid)+bytes.fromhex('813cbea8')
            # Real query contains an uninitialized/dummy i32; do not interpret
            # the negative value as gift identity or an application error.
            self.assertEqual(decode_empty_query(query,mid,ACTOR),-2126725464)
            with self.assertRaises(ValueError):decode_empty_query(query,mid,ACTOR+1)
        for args in ((-1,), (2**64,), (0,0)):
            with self.assertRaises(ValueError):build_consume_info(*args)
        with self.assertRaises(ValueError):build_salegift_info(gift_amount=2**63)
if __name__=='__main__':unittest.main()
