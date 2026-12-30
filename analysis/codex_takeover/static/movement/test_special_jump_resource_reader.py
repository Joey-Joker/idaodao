"""Synthetic memory only. No process APIs, game inputs or real stores."""
from pathlib import Path
import json,struct,sys,tempfile,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE),str(Path(__file__).parent)]
import special_jump_resource_reader as r
import read_special_jump_resources as w
from static.combat.test_gaibang_skill_condition_reader import Memory
from static.learning.test_common_cast_dependency_reader import cast_expression
from read_tiger_tail_skill_conditions import BoundedRead,validate_session
from build_special_jump_request import build


def fixture():
    m=Memory();base=0x10000000;world=0x20000000;sm=0x30000000;bm=0x31000000;table=0x32000000
    sb=0x40000000;bb=0x41000000;count=65521;request=r.load_request();defs={};nodes={}
    m.put(base+0x6AE5058,struct.pack('<Q',world));m.put(world+0x190,struct.pack('<Q',sm));m.put(world+0x1A8,struct.pack('<Q',table));m.put(world+0x2F0,struct.pack('<Q',bm))
    m.put(sm+0x98,struct.pack('<QI',sb,count));m.put(bm+0x98,struct.pack('<QI',bb,count));m.put(table+0x78,struct.pack('<QQ',0x50000000,0x50000100))
    def add(sid,buff=False):
        raw=bytearray(0xC0 if buff else 0x238);struct.pack_into('<I',raw,0,sid)
        if not buff:
            prefix=request['expected_prefix'].get(str(sid),dict(group=sid,rank=1,flags_word15=256))
            struct.pack_into('<I',raw,8,prefix['group']);raw[0x28]=prefix['rank'];struct.pack_into('<I',raw,60,prefix['flags_word15'])
            struct.pack_into('<I',raw,0x1A0,sid)
        p=m.allocate(raw);bucket=bb if buff else sb;head_at=bucket+sid%count*8
        old=struct.unpack('<Q',m.blocks.get(head_at,bytes(8)))[0];node=m.allocate(struct.pack('<I4xQQ',sid,p,old))
        m.put(head_at,struct.pack('<Q',node));defs[sid]=p;nodes[sid]=node
    for b in request['batches']:
        for sid in b['skill_ids']:add(sid)
        for sid in b['buff_ids']:add(sid,True)
    proof=json.loads(w.PROOF.read_bytes())
    for g in proof['guards']:m.put(base+int(g['va'],16)-0x400000,bytes.fromhex(g['expected_hex']))
    bp=json.loads(w.BUFF_PROOF.read_bytes())['guards'][0];m.put(base+int(bp['va'],16)-0x400000,bytes.fromhex(bp['bytes']))
    return m,base,defs,nodes,request,proof,add


class SpecialJumpTests(unittest.TestCase):
    def test_manifest_is_original_fixed64_not_guessed_second_and14_exact_careers(self):
        d=r.load_request();self.assertEqual(build(),d)
        ids={sid for b in d['batches']for sid in b['skill_ids']}
        self.assertEqual(len(ids),64);self.assertNotIn(1101092,ids);self.assertTrue({1101091,1101291,1101391}<=ids)
        self.assertEqual(next(x for x in d['career_bindings']if x['career']==5),dict(career=5,marker=1109460,producer_leaf=1106530))
        self.assertEqual({x['career']for x in d['career_bindings']},set(range(14)))

    def test_three_batches_original_raw8qs9qs_no_player_ui_store_or_writes(self):
        m,base,defs,nodes,req,proof,add=fixture();before=dict(m.blocks);total=0
        for batch in r.BATCHES:
            m.reads=[];rd=BoundedRead(m.rd,clock=lambda:0);d=w.capture(rd,base,proof,proof['original_exe_sha256'],batch)['conditions']
            total+=len(d['rows']);self.assertTrue(d['fixed_capture_complete']);self.assertFalse(d['dependency_closure_complete'])
            self.assertTrue(d['stable']);self.assertEqual(d['context_before'],d['context_after']);self.assertEqual(m.blocks,before)
            for row in d['rows']:self.assertEqual(row['raw_size'],0x238);self.assertEqual(set(row['functions']),set(r.FUNCTION_OFFSETS))
            for row in d['buff_rows']:self.assertEqual(len(bytes.fromhex(row['raw_hex'])),0xC0);self.assertEqual(set(row['functions']),set(r.BUFF_FUNCTION_OFFSETS))
            self.assertLess(rd.bytes_read,200*1024);self.assertNotIn((0x20000000+0x130,8),m.reads)
            self.assertNotIn((0x50000000,4),m.reads)
            bucket_ranges=((0x40000000,65521*8),(0x41000000,65521*8))
            self.assertTrue(all(n==8 for p,n in m.reads if any(b<=p<b+length for b,length in bucket_ranges)))
        self.assertEqual(total,64)

    def test_original_atoms_and_unknown_outgoing_are_retained_never_looked_up(self):
        m,base,defs,nodes,req,proof,add=fixture();target=12345678;expr,cell=cast_expression(m,base,target)
        raw=bytearray(m.blocks[defs[1101000]]);struct.pack_into('<Q',raw,0x190,expr);m.put(defs[1101000],raw)
        out=r.read_special_jump_resources(m.rd,base,'jump_sources')
        self.assertEqual(out['deferred_outgoing'],[dict(source=1101000,target=target,kind='CastSkill:LogicFunc')])
        row=next(x for x in out['rows']if x['id']==1101000)
        self.assertEqual(row['functions']['LogicFunc']['frames'][0]['operations'][0]['arguments'][2]['value'],str(target))
        all_addresses={0x40000000+sid%65521*8 for b in req['batches']for sid in b['skill_ids']}
        address=0x40000000+target%65521*8
        self.assertNotIn(address,all_addresses);self.assertNotIn((address,8),m.reads)

    def test_missing_row_is_explicit_not_success_and_no_broad_scan(self):
        m,base,defs,nodes,req,proof,add=fixture();sid=1106530;m.put(0x40000000+sid%65521*8,bytes(8))
        out=r.read_special_jump_resources(m.rd,base,'career_skills')
        self.assertIn(sid,out['missing']);self.assertFalse(out['fixed_capture_complete'])
        self.assertLess(out['scanned_nodes'],40)

    def test_row_atom_and_context_immutable_verification_fail_closed(self):
        for kind in('row','atom','context'):
            m,base,defs,nodes,req,proof,add=fixture();expr,cell=cast_expression(m,base,1106530)
            raw=bytearray(m.blocks[defs[1200000]]);struct.pack_into('<Q',raw,0x190,expr);m.put(defs[1200000],raw)
            atom=struct.unpack_from('<Q',m.blocks[cell])[0];hits={}
            def changed(p,n):
                data=m.rd(p,n);hits[p,n]=hits.get((p,n),0)+1
                chosen=(p==defs[1200000]and n==0x238)if kind=='row'else(p==atom)if kind=='atom'else(p==base+0x6AE5058)
                if chosen and hits[p,n]>1:return bytes([data[0]^1])+data[1:]
                return data
            with self.subTest(kind=kind),self.assertRaisesRegex(ValueError,'Immutable|context'):r.read_special_jump_resources(changed,base,'career_skills')

    def test_bad_native_guard_qs_vtable_key_cycle_and_clock_rejected(self):
        m,base,defs,nodes,req,proof,add=fixture()
        with self.assertRaises(ValueError):w.capture(m.rd,base+4096,proof,proof['original_exe_sha256'],'career_skills')
        expr,cell=cast_expression(m,base,1106530);raw=bytearray(m.blocks[expr]);struct.pack_into('<Q',raw,0,123);m.put(expr,raw)
        raw=bytearray(m.blocks[defs[1200000]]);struct.pack_into('<Q',raw,0x190,expr);m.put(defs[1200000],raw)
        with self.assertRaisesRegex(ValueError,'vtable'):r.read_special_jump_resources(m.rd,base,'career_skills')
        m,base,defs,nodes,req,proof,add=fixture();m.put(nodes[1200000],struct.pack('<I4xQQ',1,defs[1200000],nodes[1200000]))
        with self.assertRaisesRegex(ValueError,'cycle'):r.read_special_jump_resources(m.rd,base,'career_skills')
        ticks=[0]
        def clock():ticks[0]+=1;return ticks[0]
        with self.assertRaisesRegex(ValueError,'guard|deadline'):r.read_special_jump_resources(m.rd,base,'career_skills',clock=clock)
        with self.assertRaisesRegex(ValueError,'Partial'):r.read_special_jump_resources(lambda *a:b'',base,'career_skills')

    def test_reserved_read_budget_and_outer_actual1mib_guard(self):
        m,base,defs,nodes,req,proof,add=fixture()
        with patch.object(r,'LIMIT',1024),self.assertRaisesRegex(ValueError,'bound|guard'):r.read_special_jump_resources(m.rd,base,'career_skills')
        rd=BoundedRead(lambda p,n:b'\0'*n,clock=lambda:0)
        rd(0x10000,1024*1024)
        with self.assertRaises(ValueError):rd(0x10000,1)

    def test_any_valid_owned_session_cli_fixed_only_exclusive_outputs_and_partial_preservation(self):
        token='7'*32;self.assertEqual(validate_session(token),token)
        for option in('--pid','--ids','--address','--output','--part','--execute'):
            with self.assertRaises(SystemExit),patch('sys.stderr'):w.main(['--session',token,option,'1'])
        result=dict(game={},owner={},module_base='0x400000',exe_sha256='a',sources={},conditions=dict(context_before={},context_after={}))
        with tempfile.TemporaryDirectory()as folder,patch.object(w,'CORE',Path(folder)),patch.object(w,'run_part',return_value=result)as run:
            (Path(folder)/'static/movement').mkdir(parents=True);w.main(['--session',token]);self.assertEqual(run.call_count,3)
            with self.assertRaises(FileExistsError):w.main(['--session',token])
            self.assertEqual(run.call_count,3)
        with tempfile.TemporaryDirectory()as folder,patch.object(w,'CORE',Path(folder)),patch.object(w,'run_part',side_effect=[result,OSError('synthetic')]):
            (Path(folder)/'static/movement').mkdir(parents=True)
            with self.assertRaises(OSError):w.main(['--session',token])
            self.assertTrue(w.output_paths(token,'career_skills')[0].exists());self.assertTrue(w.output_paths(token,'jump_sources')[1].exists())


if __name__=='__main__':unittest.main()
