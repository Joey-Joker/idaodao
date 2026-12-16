"""Fixed3 synthetic-memory tests; no process handle, native call or RPM."""
from pathlib import Path
import contextlib
import copy
import hashlib
import io
import json
import struct
import sys
import tempfile
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch, Mock

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE/'static/movement'), str(CORE/'static/combat')]
import native_first_jump
import read_jump_motion_resources as owned
from static.movement import jump_motion_reader_20261103 as reader
from static.movement import test_roll_motion_reader_20261103 as prior


def fixture():
    with patch.object(prior, 'reader', reader):
        return prior.fixture()


class JumpMotionTests(unittest.TestCase):
    def test_only_three_original_behaviors_all_views_and_no_skill_manager_reads(self):
        m, base, refs = fixture(); before = dict(m.blocks)
        data = reader.read_jump_motion(m.rd, base)
        self.assertEqual(m.blocks, before)
        self.assertEqual(data['requested_behaviors'], [11023,11024,11025])
        self.assertEqual(data['missing_behaviors'], [])
        self.assertEqual(len(data['rows']), 3)
        self.assertNotIn(0x20000000+0x190, [a for a,n in m.reads])
        self.assertEqual(data['read_bytes'], sum(n for a,n in m.reads))
        self.assertLess(data['read_bytes'], 983040)
        for row in data['rows']:
            self.assertEqual([e['usage'] for e in row['elements']], [32,1])
            self.assertEqual([s['strike_type'] for s in row['elements'][1]['groups'][0]['strikes']], [0,1])
            case = row['elements'][0]['groups'][0]['strikes'][0]['cases'][0]
            self.assertEqual(case['movement_groups'][0]['signed_length'], -82.25)
            self.assertEqual(case['events'][1]['duration'], .6000000238418579)
            self.assertEqual(case['events'][1]['enabled'], 1)
            self.assertEqual(case['events'][2]['raw_size'], 8)
            self.assertIn('UnknownTransitionBehavior', str(case['events'][2]['rtti']))
        self.assertEqual(len(owned.view_summary(data)), 9)
        self.assertEqual(len(owned.view_presence(data)), 6)
        self.assertTrue(all(v['present'] for v in owned.view_presence(data)))
        self.assertTrue(all(v['case_flags']=='010101' for v in owned.view_summary(data)))
        self.assertTrue(all(n==8 for a,n in m.reads if 0x41000000<=a<0x41000000+65521*8))

    def test_missing_and_empty_groups_are_unknown_without_materialization(self):
        m,base,refs=fixture();m.put(refs[-1]['head'],bytes(8))
        raw=bytearray(m.blocks[refs[0]['case']]);raw[0x40:0x58]=bytes(24);m.put(refs[0]['case'],raw)
        data=reader.read_jump_motion(m.rd,base)
        self.assertEqual(data['missing_behaviors'],[11025])
        self.assertEqual(data['rows'][-1]['motion_status'],'UNKNOWN_CACHED_BEHAVIOR_MISSING')
        self.assertEqual(owned.view_summary(data)[0]['group_cache_status'],'empty-unknown-materialization')
        self.assertIsNone(owned.view_presence(data)[-1]['present'])
        self.assertFalse(data['native_calls']);self.assertFalse(data['resource_loading'])

    def test_all_typed_curve_dash_flags_and_distinct_groups_keep_original_fixture(self):
        # Exercise unchanged, previously audited typed layouts with the NEW
        # fixed3 reader and its own namespace. No result is copied from fixed8.
        adapter=NS(**vars(reader));adapter.read_roll_motion=reader.read_jump_motion
        with patch.object(prior,'reader',adapter),patch.object(prior,'owned',owned):
            prior.ReaderTests().test_curve_dash_flags_and_multiple_original_groups_are_not_collapsed()

    def test_stability_cycle_type_nan_and_budget_fail_closed(self):
        adapter=NS(**vars(reader));adapter.read_roll_motion=reader.read_jump_motion
        with patch.object(prior,'reader',adapter),patch.object(prior,'owned',owned):
            prior.ReaderTests().test_node_cycle_typed_mismatch_nonfinite_and_mutation_fail_closed()
        m,base,refs=fixture()
        with patch.object(reader,'READ_LIMIT',128),self.assertRaises(ValueError):reader.read_jump_motion(m.rd,base)
        self.assertLessEqual(sum(n for a,n in m.reads),128)
        with self.assertRaises(ValueError):reader.read_jump_motion(lambda a,n:b'',base)
        with self.assertRaises(TypeError):reader.read_jump_motion(m.rd,base,ids=[11023])
        now=[0.]
        def clock():now[0]+=.2;return now[0]
        with self.assertRaises(ValueError):reader.read_jump_motion(m.rd,base,max_seconds=.1,clock=clock)

    def test_actual_canonical_source_and_17plus3_guards_aggregate_budget(self):
        manifest=owned.load_manifest()
        self.assertEqual([(r['skill_id'],r['behavior_id'])for r in manifest['original_rows']],
                         [(1101091,11023),(1101291,11024),(1101391,11025)])
        self.assertTrue(all(r['raw_size']==0x238 for r in manifest['original_rows']))
        m,base,refs=fixture()
        proof=json.loads((CORE/'static/combat/gaibang_skill_lookup_native.json').read_bytes())
        bp=json.loads((CORE/'static/combat/gaibang_behavior_lookup_native.json').read_bytes())
        for row in proof['guards']+bp['guards']:
            m.put(base+int(row['va'],16)-0x400000,bytes.fromhex(row['expected_hex']))
        rd=owned.BoundedRead(m.rd);data=owned.capture(rd,base,proof,bp,proof['original_exe_sha256'])
        self.assertEqual(len(data['native_lookup_code_guards']),17)
        self.assertEqual(len(data['native_behavior_code_guards']),3)
        self.assertEqual(rd.bytes_read,data['resources']['read_bytes']+2*(108+20))
        self.assertLess(rd.bytes_read,1048576)
        row=bp['guards'][0];m.put(base+int(row['va'],16)-0x400000,bytes(row['size']))
        with self.assertRaises(ValueError):owned.capture(owned.BoundedRead(m.rd),base,proof,bp,proof['original_exe_sha256'])

    def test_forged_fullskill_relation_rejects_even_if_raw_hash_updated(self):
        material=copy.deepcopy(native_first_jump.source());r=material['rows'][1101091]
        raw=bytearray.fromhex(r['raw_hex']);struct.pack_into('<I',raw,0x1A0,11060)
        r.update(raw_hex=raw.hex(),raw_sha256=hashlib.sha256(raw).hexdigest())
        with patch.object(native_first_jump,'source',return_value=material),self.assertRaises(ValueError):owned.original_rows()
        doc=json.loads(owned.REQUEST.read_bytes());doc['behavior_ids'][-1]=11063
        with tempfile.TemporaryDirectory()as temp:
            path=Path(temp)/'bad.json';path.write_text(json.dumps(doc),encoding='utf8')
            with patch.object(owned,'REQUEST',path),self.assertRaises(ValueError):owned.load_manifest()

    def test_cli_owned_running_guard_and_immutable_outputs(self):
        token='a'*32
        for extra in('--pid','--address','--ids','--batch'):
            with patch.object(owned,'run')as run,contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):
                owned.main(['--session',token,extra,'1'])
            run.assert_not_called()
        for token_bad in('A'*32,'a'*31,'../x'):
            with self.assertRaises(ValueError):owned.output_paths(token_bad)
        exe=CORE.parents[1]/'XVersion/WuXia_Client_dx12.exe'
        record=dict(token=token,state='complete',root=str(CORE.parents[1]),game_sha256='x')
        api=Mock(side_effect=AssertionError('No process APIs allowed in fixture'))
        fake=NS(RUNS=CORE/'offline_sessions',load_record=lambda p:record,EXE=exe,EXPECTED_EXE='x',api=api)
        with patch.dict(sys.modules,{'offline_prototype':fake,'read_panel_attributes':NS(MODULEENTRY32W=object)}):
            with self.assertRaises(ValueError):owned.run(token)
        api.assert_not_called()
        with tempfile.TemporaryDirectory()as temp:
            out=Path(temp)/'existing.json';out.write_bytes(b'original')
            with patch.object(owned,'output_paths',return_value=(out,out.with_suffix('.error.json'))),patch.object(owned,'run')as run:
                with self.assertRaises(FileExistsError):owned.main(['--session',token])
            self.assertEqual(out.read_bytes(),b'original');run.assert_not_called()

    def test_all_fixed8_reader_artifact_hashes_unchanged(self):
        ready=json.loads((CORE/'static/movement/ROLL_MOTION_READER_READY_20261103.json').read_bytes())
        for relative,expected in ready['source_sha256'].items():
            with self.subTest(path=relative):
                self.assertEqual(hashlib.sha256((CORE/relative).read_bytes()).hexdigest(),expected)


if __name__=='__main__':unittest.main()
