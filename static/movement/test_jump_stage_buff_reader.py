"""Fixed4 supplied fake memory; never opens game or real saves."""
from pathlib import Path
import copy,struct,sys,tempfile,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE),str(Path(__file__).parent)]
import jump_stage_buff_reader as r
import read_jump_stage_buffs as w
from build_jump_stage_buff_request import build
from test_special_jump_resource_reader import fixture as base_fixture
from static.learning.test_common_cast_dependency_reader import cast_expression
from read_tiger_tail_skill_conditions import BoundedRead


def fixture():
    m,base,defs,nodes,req,proof,add=base_fixture()
    for sid in r.BUFF_IDS:add(sid,True)
    return m,base,defs,nodes,proof


class Fixed4BuffTests(unittest.TestCase):
    def test_request_ids_are_exact_original_predicates_and_base_five_sources_unchanged(self):
        self.assertEqual(build(),r.load_request());self.assertEqual(r.BUFF_IDS,(11010,11012,11013,19050))
        self.assertEqual({v['buff']for v in build()['predicate_evidence']},set(r.BUFF_IDS))
        import hashlib
        for name,sha in r.FROZEN_BASE.items():self.assertEqual(hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest(),sha)

    def test_four_templates9qs_exact_buckets_no_active_state_serial_or_runtime_mutation(self):
        m,base,defs,nodes,proof=fixture();before=copy.deepcopy(m.blocks)
        rd=BoundedRead(m.rd,clock=lambda:0);d=w.capture(rd,base,proof,proof['original_exe_sha256'])['conditions']
        self.assertEqual([x['id']for x in d['buff_rows']],list(r.BUFF_IDS));self.assertEqual(d['missing_buffs'],[])
        self.assertTrue(d['fixed_capture_complete']);self.assertEqual(d['rows'],[]);self.assertEqual(m.blocks,before)
        self.assertFalse(d['active_buff_cache_read']);self.assertFalse(d['lifecycle_recovered']);self.assertIsNone(d['serial_layout'])
        for row in d['buff_rows']:
            self.assertEqual(len(bytes.fromhex(row['raw_hex'])),0xC0);self.assertEqual(len(row['functions']),9)
            self.assertFalse(row['active_state_known']);self.assertIsNone(row['current_serial']);self.assertIsNone(row['current_expiry'])
        reads={p for p,n in m.reads if 0x41000000<=p<0x41000000+65521*8}
        self.assertEqual(reads,{0x41000000+sid%65521*8 for sid in r.BUFF_IDS})
        self.assertNotIn((0x20000000+0x130,8),m.reads);self.assertFalse(any(base+0x60396A0<=p<base+0x60396A0+0x100 for p,n in m.reads))
        self.assertLess(rd.bytes_read,20*1024)

    def test_actual_qs_operations_are_retained_not_interpreted_as_active_or_generated(self):
        m,base,defs,nodes,proof=fixture();expr,cell=cast_expression(m,base,1101291)
        raw=bytearray(m.blocks[defs[11012]]);struct.pack_into('<Q',raw,0x28,expr);struct.pack_into('<i',raw,0xA8,7);m.put(defs[11012],raw)
        d=r.read_stage_buffs(m.rd,base);row=next(x for x in d['buff_rows']if x['id']==11012)
        self.assertEqual(row['param'],7);self.assertEqual(row['functions']['PersistFunc']['frames'][0]['operations'][0]['operation_name'],'CastSkill')
        self.assertFalse(row['active_state_known']);self.assertFalse(d['condition_evaluation']);self.assertFalse(d['native_calls'])

    def test_missing_wrong_key_cyclic_chain_and_immutable_mutation_are_fail_closed(self):
        m,base,defs,nodes,proof=fixture();m.put(0x41000000+11013%65521*8,bytes(8))
        d=r.read_stage_buffs(m.rd,base);self.assertEqual(d['missing_buffs'],[11013]);self.assertFalse(d['fixed_capture_complete'])
        m,base,defs,nodes,proof=fixture();m.put(nodes[11012],struct.pack('<I4xQQ',1,defs[11012],nodes[11012]))
        with self.assertRaisesRegex(ValueError,'cycle'):r.read_stage_buffs(m.rd,base)
        m,base,defs,nodes,proof=fixture();hits=[0]
        def changed(p,n):
            raw=m.rd(p,n)
            if p==defs[19050]and n==0xC0:
                hits[0]+=1
                if hits[0]>1:return bytes([raw[0]^1])+raw[1:]
            return raw
        with self.assertRaisesRegex(ValueError,'Immutable'):r.read_stage_buffs(changed,base)

    def test_guards_deadline_partial_reads_and_manifest_tamper(self):
        m,base,defs,nodes,proof=fixture()
        with self.assertRaises(ValueError):w.capture(m.rd,base+4096,proof,proof['original_exe_sha256'])
        with self.assertRaisesRegex(ValueError,'Partial'):r.read_stage_buffs(lambda *a:b'',base)
        ticks=[0]
        def clock():ticks[0]+=1;return ticks[0]
        with self.assertRaisesRegex(ValueError,'guard|deadline'):r.read_stage_buffs(m.rd,base,clock=clock)
        with tempfile.TemporaryDirectory()as folder:
            p=Path(folder)/'request.json';p.write_bytes(b'{}')
            with patch.object(r,'REQUEST',p),self.assertRaisesRegex(ValueError,'manifest SHA'):r.load_request()

    def test_cli_generic_owned_token_fixed_outputs_refuses_arbitrary_options_and_overwrite(self):
        token='7'*32
        for option in('--ids','--pid','--address','--part','--output','--execute'):
            with self.assertRaises(SystemExit),patch('sys.stderr'):w.main(['--session',token,option,'1'])
        with tempfile.TemporaryDirectory()as folder,patch.object(w,'CORE',Path(folder)),patch.object(w,'run',return_value={'static_definitions_only':True})as run:
            (Path(folder)/'static/movement').mkdir(parents=True);w.main(['--session',token]);self.assertEqual(run.call_count,1)
            with self.assertRaises(FileExistsError):w.main(['--session',token])
            self.assertEqual(run.call_count,1)
        with tempfile.TemporaryDirectory()as folder,patch.object(w,'CORE',Path(folder)),patch.object(w,'run',side_effect=OSError('synthetic')):
            (Path(folder)/'static/movement').mkdir(parents=True)
            with self.assertRaises(OSError):w.main(['--session',token])
            self.assertTrue(w.output_paths(token)[1].exists())
            with self.assertRaises(FileExistsError):w.main(['--session',token])


if __name__=='__main__':unittest.main()
