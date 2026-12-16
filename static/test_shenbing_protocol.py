import struct,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from shenbing_protocol import *

ACTOR=0x1000000001234


class ShenbingProtocolTests(unittest.TestCase):
    def test_empty_initialization(self):
        p=build_shenbing_data(ACTOR)
        self.assertEqual(len(p),29)
        self.assertEqual(struct.unpack('>IIIQiBi',p),(29,0x76c9,0x76c9,ACTOR,0,0,0))

    def test_nonempty_dynamic_wire_and_fixed_native(self):
        rows=(ShenbingState(11,2,(ZhiliaoState(101,3,17,12345),ZhiliaoState(102,4,19,12346)),37,1),ShenbingState(12,0))
        p=build_shenbing_data(ACTOR,rows,qls_enabled=1,last_toggle_time=12347)
        self.assertEqual(len(p),95)
        self.assertEqual(struct.unpack_from('>Qi',p,12),(ACTOR,2))
        self.assertEqual(struct.unpack_from('>11i',p,24),(11,2,2,101,3,17,12345,102,4,19,12346))
        self.assertEqual(struct.unpack_from('>iB',p,68),(37,1))
        self.assertEqual(struct.unpack_from('>iiiiB',p,73),(12,0,0,0,0))
        self.assertEqual(struct.unpack_from('>Bi',p,90),(1,12347))
        native=build_shenbing_native_image(ACTOR,rows,qls_enabled=1,last_toggle_time=12347)
        self.assertEqual(len(native),0x4535)
        self.assertEqual(struct.unpack_from('<Qi',native),(ACTOR,2))
        self.assertEqual(struct.unpack_from('<iii',native,12),(11,2,2))
        self.assertEqual(struct.unpack_from('<iiii',native,24),(101,3,17,12345))
        self.assertEqual(struct.unpack_from('<iB',native,12+0xac),(37,1))
        self.assertEqual(struct.unpack_from('<iii',native,12+0xb1),(12,0,0))
        self.assertEqual(struct.unpack_from('<Bi',native,8+0x4528),(1,12347))

    def test_maximum_wire_within_transport(self):
        rows=tuple(ShenbingState(i+1,1,tuple(ZhiliaoState(j+1,1) for j in range(10))) for i in range(100))
        self.assertEqual(len(build_shenbing_data(ACTOR,rows)),17729)
        with self.assertRaises(ValueError):build_shenbing_data(ACTOR,rows+(ShenbingState(101,1),))
        with self.assertRaises(ValueError):build_shenbing_data(ACTOR,(ShenbingState(1,1,tuple(ZhiliaoState(i+1,1) for i in range(11))),))

    def test_duplicate_ids_and_range(self):
        badrows=[(ShenbingState(1,1),ShenbingState(1,2)),(ShenbingState(0,1),),(ShenbingState(1,-1),),(ShenbingState(1,1,zhuhun_enabled=2),),(ShenbingState(1,1,(ZhiliaoState(1,1),ZhiliaoState(1,2))),)]
        for rows in badrows:
            with self.assertRaises(ValueError):build_shenbing_data(ACTOR,rows)
        for actor in (0,0x2000000001234,True):
            with self.assertRaises(ValueError):build_shenbing_data(actor)

    def request(self,mid,value,actor=ACTOR):
        return struct.pack('>IIIIQIi',32,mid,0,789,actor,mid,value)

    def test_requests_are_only_one_resource_id(self):
        for mid in (0x76c1,0x76c3,0x76c5,0x76c7,0x76cc):
            self.assertEqual(decode_shenbing_request(self.request(mid,11),ACTOR)['value'],11)
            with self.assertRaises(ValueError):decode_shenbing_request(self.request(mid,0),ACTOR)
        self.assertEqual(decode_shenbing_request(self.request(0x76ca,0),ACTOR)['action'],'toggle_qls')
        with self.assertRaises(ValueError):decode_shenbing_request(self.request(0x76ca,2),ACTOR)

    def test_request_ownership_and_exact_length(self):
        p=self.request(0x76c1,11)
        for bad in (p[:-1],p+b'\0',self.request(0x76c2,11),self.request(0x76c1,11,ACTOR+1),p[:24]+struct.pack('>I',0x76c3)+p[28:]):
            with self.assertRaises(ValueError):decode_shenbing_request(bad,ACTOR)

    def test_result_response_field_order(self):
        self.assertEqual(struct.unpack('>IIIii',build_activate_response(11,error=-99)),(20,0x76c2,0x76c2,-99,11))
        self.assertEqual(struct.unpack('>IIIii',build_activate_response(101,error=0,zhiliao=True)),(20,0x76c4,0x76c4,0,101))
        self.assertEqual(struct.unpack('>IIIiii',build_shenbing_levelup_response(11,3,error=0)),(24,0x76c6,0x76c6,0,3,11))
        self.assertEqual(struct.unpack('>IIIiiii',build_zhiliao_levelup_response(101,4,1234,error=0)),(28,0x76c8,0x76c8,0,4,101,1234))
        self.assertEqual(struct.unpack('>IIIiii',build_qls_toggle_response(1,1234,error=0)),(24,0x76cb,0x76cb,0,1,1234))
        self.assertEqual(struct.unpack('>IIIiB',build_zhuhun_response(1,error=0)),(17,0x76cd,0x76cd,0,1))
        with self.assertRaises(TypeError):build_activate_response(11)


if __name__=='__main__':unittest.main()
