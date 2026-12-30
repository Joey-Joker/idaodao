import struct,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import knack_protocol as p
ACTOR=0x10000034fa033

def request(mid,body):return struct.pack('>IIIIQI',28+len(body),mid,0,1,ACTOR,mid)+body
def name(value):
    raw=value.encode('utf-8')+b'\0';return struct.pack('>I',len(raw))+raw


class KnackProtocolTests(unittest.TestCase):
    def test_actual_select_request_shape_six_slots(self):
        for pos,kid in enumerate((50203,50403,50603,50803,51003,50003)):
            out=p.decode_request(0x196d,request(0x196d,struct.pack('>Bi',pos,kid)),ACTOR)
            self.assertEqual((out['action'],out['slot'],out['knack_id']),('select',pos,kid))

    def test_original_empty_info_matches_validated_initialization(self):
        self.assertEqual(p.info(0,[],[]).hex(),'000000120000196600001966000000000000')

    def test_full_info_preserves_pages_positions_and_distinct_decorator_ids(self):
        page={'name':'七杀','is_default':1,'knack_ids':[50203,50403,50603,50803,51003,50003]}
        packet=p.info(0,[page],[19001200,19002200])
        # First page name starts immediately after INFO's two u8 fields.
        self.assertEqual(packet[14:25],bytes.fromhex('00000007')+'七杀'.encode()+b'\0')
        self.assertEqual(p.decode_info(packet),{'active':0,'pages':[page],'deco_group_ids':[19001200,19002200]})

    def test_fixed_six_empty_slots_do_not_compact_positions(self):
        page={'name':'自由','is_default':0,'knack_ids':[0,50403,0,0,0,0]}
        self.assertEqual(p.decode_info(p.info(0,[page]))['pages'],[page])

    def test_native_name_bounds_nul_and_canonical_wire(self):
        for value in ('','x'*31,'测试名字'):
            parsed=p.decode_request(0x1969,request(0x1969,b'\x02'+name(value)),ACTOR)
            self.assertEqual((parsed['page'],parsed['name']),(2,value))
        for value in ('x'*32,'\0','测'*11):
            with self.assertRaises(ValueError):p.rename(0,value)
        for raw in (struct.pack('>I',0),struct.pack('>I',33)+b'x'*32+b'\0',name('ok')[:-1]+b'x',struct.pack('>I',4)+b'a\0b\0'):
            with self.assertRaises(ValueError):p.decode_request(0x1969,request(0x1969,b'\0'+raw),ACTOR)

    def test_batch_create_native_names_then_default_flags(self):
        body=struct.pack('>i',2)+name('七杀')+b'\x01'+name('自由')+b'\x00'
        out=p.decode_request(0x1971,request(0x1971,body),ACTOR)
        self.assertEqual(out['pages'],[{'name':'七杀','is_default':1},{'name':'自由','is_default':0}])
        for count in (-1,11):
            with self.assertRaises(ValueError):p.decode_request(0x1971,request(0x1971,struct.pack('>i',count)),ACTOR)

    def test_native_ack_field_order_error_not_success_fallback(self):
        error=123456 # Synthetic error value tests schema only, not an invented enum.
        self.assertEqual(p.switch(3,error)[12:],struct.pack('>Bi',3,error))
        self.assertEqual(p.delete(3,error)[12:],struct.pack('>Bi',3,error))
        self.assertEqual(p.rename(3,'页',error)[12:],b'\x03'+name('页')+struct.pack('>i',error))
        self.assertEqual(p.select(2,50603,error)[12:],struct.pack('>iBi',error,2,50603))
        self.assertEqual(p.create(error)[12:],struct.pack('>i',error))
        self.assertEqual(p.batch_create(error)[12:],struct.pack('>i',error))
        with self.assertRaises(ValueError):p.failure({'action':'info'},error)
        with self.assertRaises(ValueError):p.failure({'action':'select','slot':0,'knack_id':50203},0)

    def test_actor_envelopes_trailing_and_native_counts(self):
        pkt=request(0x1965,bytes(4))
        self.assertEqual(p.decode_request(0x1965,pkt,ACTOR)['query'],0)
        with self.assertRaises(ValueError):p.decode_request(0x1965,pkt,ACTOR+1)
        with self.assertRaises(ValueError):p.decode_request(0x1965,request(0x1965,bytes(5)),ACTOR)
        with self.assertRaises(ValueError):p.info(0,[{'name':'a','is_default':0,'knack_ids':[]}]*11)
        with self.assertRaises(ValueError):p.info(0,[{'name':'a','is_default':0,'knack_ids':[0]*7}])
        with self.assertRaises(ValueError):p.info(0,[],[0]*11)
        for bad in (p.info(0,[],[])[:-1],p.info(0,[],[])+b'\0'):
            with self.assertRaises(ValueError):p.decode_info(bad)

    def test_single_create_is_default_before_name(self):
        out=p.decode_request(0x196f,request(0x196f,b'\x01'+name('七杀')),ACTOR)
        self.assertEqual((out['is_default'],out['name']),(1,'七杀'))
        self.assertEqual(p.decode_request(0x1967,request(0x1967,b'\x03'),ACTOR)['page'],3)
        # Preserve semantic-invalid slot for an original failure reply, never use
        # that byte as a page index until adapter/catalog validation succeeds.
        self.assertEqual(p.decode_request(0x196d,request(0x196d,b'\xff'+bytes(4)),ACTOR)['slot'],255)


if __name__=='__main__':unittest.main()
