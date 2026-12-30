"""Pure supplied-memory orchestration for the bounded Rose name probe."""
from pathlib import Path
from types import SimpleNamespace
import copy,struct,sys,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from static.shenbing import passive_name_only_reader as reader

class NameProbeTests(unittest.TestCase):
    def fixture(self,*,match=False,changed=False):
        req=reader._request();membership={sid:g for g,ids in req['members'].items()for sid in ids}
        memory={};calls=[]
        def private():
            module=SimpleNamespace(FUNCTION_OFFSETS={'PersistFunc':0x28})
            def capture(*args,**kwargs):
                data=module.load_request();calls.append((list(data['exact_buff_ids']),dict(module.FUNCTION_OFFSETS)));rows=[]
                for sid in data['exact_buff_ids']:
                    p=0x10000000+sid*0x2000;name=p+0x400;desc=p+0x800
                    raw=bytearray(0xc0);struct.pack_into('<I',raw,0,sid);struct.pack_into('<QQ',raw,8,name,desc)
                    text='蔷薇饮血判定'if match and membership[sid]==1199200 else'其他技能状态'
                    memory[p]=bytes(raw);memory[name]=text.encode()+b'\0';memory[desc]=b'\0'
                    rows.append(dict(id=sid,group=membership[sid],definition=hex(p),raw_hex=bytes(raw).hex(),
                        string_pointers=dict(name=hex(name),description=hex(desc))))
                return dict(rows=rows,capture_complete=True,missing_ids=[],expression_errors=[])
            module.read_entry_buffs=capture;return module
        def rd(at,n):
            for p,value in memory.items():
                if p<=at<p+max(len(value),16):
                    out=value[at-p:at-p+n].ljust(n,b'\0')
                    if changed and n==0xc0:out=bytes([out[0]^1])+out[1:]
                    return out
            raise ValueError('fake memory range')
        return private,rd,calls
    def test_no_keyword_is_bounded_negative_not_global_absence(self):
        private,rd,calls=self.fixture()
        with patch.object(reader,'_private',side_effect=private):result=reader.read_passive_candidate_names(rd,0x400000,clock=lambda:0.)
        self.assertTrue(result['capture_complete']);self.assertEqual(result['selected_ids'],[])
        self.assertEqual(len(calls),1);self.assertEqual(calls[0][1],{})
        self.assertIn('not all native Buff names',result['search_boundary'])
    def test_keyword_selects_only_observed_group_for_full_callbacks(self):
        private,rd,calls=self.fixture(match=True)
        with patch.object(reader,'_private',side_effect=private):result=reader.read_passive_candidate_names(rd,0x400000,clock=lambda:0.)
        self.assertTrue(result['capture_complete']);self.assertEqual(result['selected_groups'],[1199200])
        self.assertEqual(result['selected_ids'],list(range(1199200,1199216)))
        self.assertEqual(len(calls),2);self.assertEqual(calls[0][1],{});self.assertTrue(calls[1][1])
    def test_changed_prefix_is_rejected_before_selecting_more_resources(self):
        private,rd,calls=self.fixture(match=True,changed=True)
        with patch.object(reader,'_private',side_effect=private),self.assertRaisesRegex(ValueError,'prefix changed'):
            reader.read_passive_candidate_names(rd,0x400000,clock=lambda:0.)
        self.assertEqual(len(calls),1)

if __name__=='__main__':unittest.main()
