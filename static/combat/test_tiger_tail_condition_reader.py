"""Fixed2 original CastSkill targets only;no process or real Store actions."""
from pathlib import Path
import copy,io,json,struct,sys,unittest
from unittest.mock import patch
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1];sys.path[:0]=[str(CORE),str(HERE)]
from static.combat.tiger_tail_condition_reader import read_tiger_tail_conditions,SKILL_IDS,FUNCTION_OFFSETS
from test_gaibang_skill_condition_reader import Memory
import test_owned_gaibang_condition_reader as old
import read_tiger_tail_skill_conditions as owned

def fixture():
    m=Memory();base=0x10000000;world=0x20000000;manager=0x30000000;buckets=0x40000000;count=65521;defs={}
    m.put(base+0x6ae5058,struct.pack('<Q',world));m.put(world+0x190,struct.pack('<Q',manager));m.put(manager+0x98,struct.pack('<QI',buckets,count))
    for i,sid in enumerate(SKILL_IDS):
        raw=bytearray(0x1a4);struct.pack_into('<III',raw,0,sid,0,sid);struct.pack_into('<I',raw,0x1a0,131220+i)
        defs[sid]=m.allocate(raw);node=0x50000000+i*0x100
        m.put(node,struct.pack('<I4xQQ',sid,defs[sid],0));m.put(buckets+8*(sid%count),struct.pack('<Q',node))
    return m,base,defs

class TigerTailReaderTests(unittest.TestCase):
    def test_fixed_two_exact_buckets_raw_coefficients_and_eight_nulls_unchanged(self):
        m,base,defs=fixture();before=dict(m.blocks);d=read_tiger_tail_conditions(m.rd,base)
        self.assertEqual(d['requested'],[13122001,13120101]);self.assertEqual([r['id']for r in d['rows']],list(SKILL_IDS))
        self.assertEqual(d['missing'],[]);self.assertEqual(d['expression_errors'],[]);self.assertTrue(d['stable']);self.assertEqual(before,m.blocks)
        self.assertTrue(all(set(r['functions'])==set(FUNCTION_OFFSETS)and all(f['null']for f in r['functions'].values())for r in d['rows']))
        reads=[(p,n)for p,n in m.reads if 0x40000000<=p<0x40000000+65521*8]
        self.assertEqual(len(reads),4);self.assertTrue(all(n==8 for p,n in reads));self.assertLess(d['read_bytes'],65536)
    def test_vtable_error_is_not_null_and_changed_record_or_deadline_rejects(self):
        m,base,defs=fixture();expr=m.allocate(bytes(0x68));raw=bytearray(m.blocks[defs[SKILL_IDS[0]]]);struct.pack_into('<Q',raw,0x118,expr);m.put(defs[SKILL_IDS[0]],raw)
        d=read_tiger_tail_conditions(m.rd,base);self.assertTrue(d['expression_errors']);self.assertNotIn('null',d['rows'][0]['functions']['NeedsStatusFunc'])
        m,base,defs=fixture();seen=[0]
        def rd(p,n):
            raw=m.rd(p,n)
            if p==defs[SKILL_IDS[0]]and n==0x1a4:
                seen[0]+=1
                if seen[0]>1:return b'X'+raw[1:]
            return raw
        with self.assertRaises(ValueError):read_tiger_tail_conditions(rd,base)
        with self.assertRaises(ValueError):read_tiger_tail_conditions(m.rd,base,max_seconds=11)
    def test_wrapper_exact_session_record_scope_and_native_sentinel_guards(self):
        r=old.record();self.assertEqual(owned.validate_record(r,old.TOKEN,old.EXE,old.HASH),r['game'])
        info,state,doc=old.scope();before=owned.validate_scope(info,state,doc,r)
        end=dict(before,scene='e'*32)
        with self.assertRaises(ValueError):owned.verify_unchanged(before,end,info,info,r,r)
        state['in_instance']=True
        with self.assertRaises(ValueError):owned.validate_scope(info,state,doc,r)
        m,p,cache=old.native(10001);m.i(cache+0x898,0xFFFFFFFF^0xA59CF5B6)
        self.assertEqual(owned.native_context(owned.BoundedRead(m.read),0x400000,10001)['cache_map_status'],'unavailable_sentinel')
        with self.assertRaises(ValueError):owned.native_context(owned.BoundedRead(m.read),0x400000,10011)
    def test_wrapper_budget_guards_code_proof_and_read_only_cli(self):
        reads=[];rd=owned.BoundedRead(lambda p,n:(reads.append((p,n))or bytes(n)),clock=lambda:0)
        rd(0x100000,owned.MAX_BYTES)
        with self.assertRaises(ValueError):rd(0x100000,1)
        self.assertEqual(sum(n for p,n in reads),owned.MAX_BYTES)
        proof=json.loads((HERE/'gaibang_skill_lookup_native.json').read_bytes());m=old.Memory()
        for g in proof['guards']:m.put(int(g['va'],16),bytes.fromhex(g['expected_hex']))
        self.assertEqual(len(owned.validate_code_guards(m.read,0x400000,proof,old.HASH)),17)
        for key in ('--pid','--address','--ids','--batch','--execute','--output'):
            with patch('sys.stderr',new_callable=io.StringIO),patch.object(owned,'run')as run:
                with self.assertRaises(SystemExit):owned.main(['--session',old.TOKEN,key,'1'])
                run.assert_not_called()

if __name__=='__main__':unittest.main()
