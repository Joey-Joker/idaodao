import copy,hashlib,json,struct,sys,unittest
from pathlib import Path
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.combat import entry_buff_condition_reader as r
import read_entry_buff_conditions as wrapper

class Memory:
    def __init__(self,expression=False):
        self.data={};self.counts={};self.base=0x400000;self.world=0x10000000;self.manager=0x11000000;self.buckets=0x12000000
        self.put(self.base+0x6AE5058,struct.pack('<Q',self.world));self.put(self.world+0x2F0,struct.pack('<Q',self.manager))
        self.put(self.manager+0x98,struct.pack('<QI',self.buckets,13));self.heads=[0]*13;self.nodes={};self.defs={}
        ids=r.load_request()['exact_buff_ids']+[99900001,99900002]
        for i,sid in enumerate(ids):
            p=0x20000000+i*0x1000;node=0x30000000+i*0x40;group=131212 if sid==99900001 else 1004 if sid==99900002 else 77
            raw=bytearray(0xC0);struct.pack_into('<I',raw,0,sid);struct.pack_into('<I',raw,0x20,12345)
            struct.pack_into('<iii',raw,0x70,group,2,3);struct.pack_into('<4i',raw,0x7C,9,8,7,6);raw[0xB0]=1
            self.put(p,raw);slot=i%13;self.put(node,struct.pack('<I4xQQ',sid,p,self.heads[slot]));self.heads[slot]=node
            self.nodes[sid]=node;self.defs[sid]=p
        self.put(self.buckets,struct.pack('<13Q',*self.heads));self.qs=0x40000000
        if expression:
            raw=bytearray(0x68);struct.pack_into('<Q',raw,0,self.base+0x556FBF8-0x400000);self.put(self.qs,raw)
            self.put(self.defs[1015]+0x28,struct.pack('<Q',self.qs))
        self.mutate=None
    def put(self,p,b):
        for i,c in enumerate(b):self.data[p+i]=c
    def rd(self,p,n):
        self.counts[(p,n)]=self.counts.get((p,n),0)+1
        raw=bytes(self.data[p+i]for i in range(n))
        if self.mutate:raw=self.mutate(p,n,self.counts[(p,n)],raw)
        return raw

class BuffTests(unittest.TestCase):
    def test_complete_actual_members_not_group_equals_id(self):
        m=Memory();d=r.read_entry_buffs(m.rd,m.base)
        self.assertTrue(d['stable']);self.assertTrue(d['capture_complete']);self.assertEqual(51,d['scanned'])
        self.assertEqual([99900001],d['group_members']['131212']);self.assertNotIn(131212,d['group_members']['131212'])
        row=next(x for x in d['rows']if x['id']==131212);self.assertEqual(77,row['group'])
        self.assertTrue(row['requested_id']);self.assertFalse(row['requested_group']);self.assertEqual([9,8,7,6],row['categories'])
        self.assertEqual(9,len(row['functions']));self.assertTrue(all(v['null']for v in row['functions'].values()))
        self.assertLess(d['read_bytes'],4*1024*1024)
    def test_original_qs_null_and_nonnull_distinct(self):
        m=Memory(True);d=r.read_entry_buffs(m.rd,m.base);row=next(x for x in d['rows']if x['id']==1015)
        self.assertFalse(row['functions']['PersistFunc']['null']);self.assertEqual([],row['functions']['PersistFunc']['frames'])
        self.assertTrue(row['functions']['SkillOutFunc']['null'])
    def test_unknown_vtable_not_null(self):
        m=Memory(True);m.put(m.qs,struct.pack('<Q',0xDEADBEEF));d=r.read_entry_buffs(m.rd,m.base)
        self.assertFalse(d['capture_complete']);self.assertFalse(d['qs_complete'])
        v=d['rows'][0]['functions']['PersistFunc'];self.assertIn('error',v);self.assertNotIn('null',v)
    def test_membership_changes_rejected(self):
        m=Memory();p=m.defs[99900001]+0x70
        m.mutate=lambda a,n,c,b:struct.pack('<i',123)if a==p and n==4 and c==2 else b
        with self.assertRaisesRegex(ValueError,'membership changed'):r.read_entry_buffs(m.rd,m.base)
    def test_qs_changes_rejected(self):
        m=Memory(True)
        m.mutate=lambda a,n,c,b:b[:-1]+b'\x01'if a==m.qs and n==0x68 and c==2 else b
        with self.assertRaisesRegex(ValueError,'QS source changed'):r.read_entry_buffs(m.rd,m.base)
    def test_bucket_change_and_cycle_rejected(self):
        m=Memory();m.mutate=lambda a,n,c,b:b'\0'*n if a==m.buckets and c==2 else b
        with self.assertRaisesRegex(ValueError,'heads changed'):r.read_entry_buffs(m.rd,m.base)
        m=Memory();sid=1015;m.put(m.nodes[sid]+16,struct.pack('<Q',m.nodes[sid]))
        with self.assertRaisesRegex(ValueError,'cyclic'):r.read_entry_buffs(m.rd,m.base)
    def test_missing_id_is_explicit(self):
        m=Memory();p=m.defs[1015];node=m.nodes[1015];m.put(p,struct.pack('<I',99900003));m.put(node,struct.pack('<I',99900003))
        d=r.read_entry_buffs(m.rd,m.base);self.assertEqual([1015],d['missing_ids']);self.assertFalse(d['capture_complete']);self.assertTrue(d['membership_complete'])
    def test_byte_and_deadline_fail_closed(self):
        m=Memory()
        with patch.object(r,'MAX_BYTES',65540):
            with self.assertRaisesRegex(ValueError,'bound'):r.read_entry_buffs(m.rd,m.base)
        ticks=iter([0,11])
        with self.assertRaisesRegex(ValueError,'bound'):r.read_entry_buffs(m.rd,m.base,clock=lambda:next(ticks))
    def test_qs_budget_stop_preserves_prefix_and_unknown(self):
        m=Memory(True)
        with patch.object(r,'MAX_BYTES',65536+23160):d=r.read_entry_buffs(m.rd,m.base)
        self.assertTrue(d['stable']);self.assertFalse(d['qs_complete']);self.assertTrue(d['rows'][0]['functions']['PersistFunc']['unread'])
    def test_wrapper_four_mib_guard_paths_and_identity(self):
        rd=wrapper.BoundedRead(lambda p,n:b'\0'*n,clock=lambda:0)
        self.assertEqual(4097,len(rd(0x10000,4097)));self.assertEqual(2,rd.calls)
        with self.assertRaises(ValueError):rd(0x10000,wrapper.MAX_BYTES)
        with self.assertRaises(ValueError):wrapper.output_paths('../x')
        out,error=wrapper.output_paths('a'*32);self.assertEqual(CORE/'static/combat'/('a'*32+'_entry_buff_conditions.json'),out)
        self.assertEqual('.json',error.suffix)
        before=dict(state='running',token='a',owner={'pid':1},game={'pid':2},root='x',game_sha256='y')
        wrapper.verify_record_unchanged(before,copy.deepcopy(before));after=copy.deepcopy(before);after['game']['pid']=3
        with self.assertRaises(ValueError):wrapper.verify_record_unchanged(before,after)

if __name__=='__main__':unittest.main()
