"""Supplied-memory only: string observations remain bounded and immutable."""
from pathlib import Path
from types import SimpleNamespace
import copy,struct,sys,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from static.shenbing import passive_resource_reader as reader

class ReaderTests(unittest.TestCase):
    def fixture(self,*,changed=False,unterminated=False):
        address=0x90000;name=0x91000;desc=0x93000
        prefix=bytearray(0xc0);struct.pack_into('<QQ',prefix,8,name,desc)
        data={address:bytes(prefix),name:(b'A'*4096 if unterminated else '黑刀·神鉴'.encode()+b'\0'),desc:b'\0'}
        row=dict(id=20268204,definition=hex(address),raw_hex=bytes(prefix).hex(),string_pointers=dict(name=hex(name),description=hex(desc)))
        result=dict(rows=[row],read_bytes=1000,capture_complete=True)
        def rd(at,n):
            if at==address and changed:return bytes([1])+bytes(prefix)[1:]
            for p,raw in data.items():
                if p<=at<p+max(len(raw),16):return raw[at-p:at-p+n].ljust(n,b'\0')
            raise ValueError('unmapped fake observation')
        return SimpleNamespace(read_entry_buffs=lambda *args,**kw:copy.deepcopy(result)),rd
    def test_fixed_request_and_utf8_names_round_trip(self):
        request=reader.request();self.assertEqual((len(request['skill_ids']),len(request['exact_buff_ids'])),(65,96))
        module,rd=self.fixture()
        with patch.object(reader,'_private',return_value=module):
            result=reader.read_passive_buffs(rd,0x140000000,clock=lambda:0.)
        self.assertTrue(result['capture_complete']);self.assertEqual(result['rows'][0]['name_utf8'],'黑刀·神鉴')
        self.assertEqual(result['rows'][0]['description_utf8'],'')
        self.assertLess(result['read_bytes'],4*1024*1024)
    def test_name_and_definition_must_still_match_after_read(self):
        module,rd=self.fixture(changed=True)
        with patch.object(reader,'_private',return_value=module),self.assertRaisesRegex(ValueError,'prefix changed'):
            reader.read_passive_buffs(rd,0x140000000,clock=lambda:0.)
    def test_unterminated_name_does_not_become_an_empty_success(self):
        module,rd=self.fixture(unterminated=True)
        with patch.object(reader,'_private',return_value=module):
            result=reader.read_passive_buffs(rd,0x140000000,clock=lambda:0.)
        self.assertFalse(result['capture_complete']);self.assertIn('4096',result['string_errors'][0]['error'])

if __name__=='__main__':unittest.main()
