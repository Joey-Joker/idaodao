from pathlib import Path
import struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from build_create_role_probe import Reader,records_from_file
from native_role_protocol import *

HERE=Path(__file__).resolve().parents[1]
RECORDS=records_from_file(HERE/'player_speed_candidate.dat')
def record(mid,d):return next(b for m,direction,b in RECORDS if m==mid and direction==d)

class RoleCodecTests(unittest.TestCase):
    def setUp(self):
        self.create=decode_create_request(record(0x2f8,1))
        response=record(0x303,0);reader=Reader(response[16:-8])
        self.role=read_actor_info(reader);reader.end()
    def test_original_create_and_enter_response_byteexact(self):
        self.assertEqual(build_create_response(self.role,self.create['tail']),record(0x303,0))
        request=decode_enter_request(record(0x320,1))
        self.assertEqual(request['name'],b'')
        self.assertEqual(build_enter_response(request['uid'],request['actor_id'],request['tail']),record(0x32b,0))
    def test_empty_login_original_byteexact(self):
        original=record(0x2ef,0);decoded=decode_login_response(original)
        self.assertEqual(build_login_response(decoded['uid'],[],decoded['server_time'],decoded['tail']),original)
    def test_delete_and_restore_layout(self):
        actor=self.role['actor_id'];tail=bytes(range(8))
        for mid,size in [(0x30c,80),(0x311,48)]:
            raw=struct.pack('>IIQQIIQ',size,mid,10,actor+1,mid,5555,actor)+bytes(size-48)+tail
            self.assertEqual(decode_delete_request(mid,raw),dict(uid=5555,actor_id=actor,tail=tail))
            for bad in (raw[:-1],raw[:24]+bytes(4)+raw[28:],struct.pack('>I',size+1)+raw[4:]+b'\0'):
                with self.assertRaises(ValueError):decode_delete_request(mid,bad)
            if mid==0x30c:
                with self.assertRaises(ValueError):decode_delete_request(mid,raw[:40]+b'X'+raw[41:])
        self.assertEqual(build_delete_response(0x317,actor,tail),struct.pack('>IIIiQ8s',32,0x317,0x317,0,actor,tail))
        for mid in (0x318,0x31b):
            self.assertEqual(build_delete_response(mid,actor,tail,deadline=12345),struct.pack('>IIIiQi8s',36,mid,mid,0,actor,12345,tail))
    def test_role_list_boundaries_and_changed_career_model(self):
        for count in (1,10):
            roles=[dict(self.role,actor_id=self.role['actor_id']+i,career=i,name=('role'+str(i)).encode()) for i in range(count)]
            response=build_login_response(self.create['uid'],roles,123,bytes.fromhex('0000000100000002'))
            self.assertEqual(decode_login_response(response)['roles'],roles)
            self.assertEqual(decode_login_response(response)['tail'],bytes.fromhex('0000000100000002'))
        with self.assertRaises(ValueError):build_login_response(5555,[self.role]*11,123)
        with self.assertRaises(ValueError):build_login_response(5555,[self.role]*2,123)
    def test_request_truncation_and_selector_errors(self):
        for mid,decode in [(0x2f8,decode_create_request),(0x320,decode_enter_request)]:
            original=record(mid,1)
            for bad in (original[:-1],original+b'\0',original[:24]+bytes(4)+original[28:]):
                with self.assertRaises(ValueError):decode(bad)
    def test_login_bad_count_and_trailing_bytes(self):
        original=build_login_response(5555,[self.role],123)
        for count in (-1,11):
            bad=original[:20]+struct.pack('>i',count)+original[24:]
            with self.assertRaises(ValueError):decode_login_response(bad)
        for bad in (original[:-1],original+b'\0'):
            with self.assertRaises(ValueError):decode_login_response(bad)
    def test_actor_input_validation(self):
        for overrides in [dict(model=self.role['model'][:-1]),dict(name=b''),dict(name=b'x'*32),
                          dict(name=b'bad\0name'),dict(actor_id=0),dict(level=0),dict(career=True)]:
            with self.assertRaises(ValueError):build_actor_info(dict(self.role,**overrides))
        model=bytearray(self.role['model']);struct.pack_into('>i',model,136,31)
        with self.assertRaises(ValueError):build_actor_info(dict(self.role,model=bytes(model)))

if __name__=='__main__':unittest.main()
