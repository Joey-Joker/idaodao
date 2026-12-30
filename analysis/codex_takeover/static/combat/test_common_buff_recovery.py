import copy,hashlib,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
import read_common_buff_recovery as r

class RecoveryTests(unittest.TestCase):
    def test_exact_frozen_source_and_complete_disjoint64_45_split(self):
        raw=r.MANIFEST.read_bytes();self.assertEqual(r.MANIFEST_SHA,hashlib.sha256(raw).hexdigest())
        m=json.loads(raw);self.assertEqual(dict(exact_ids=100,groups=9,total=109),m['counts'])
        selected=[]
        for p in m['parts']:
            keys=[('ID',i)for i in p['exact_buff_ids']]+[('Group',i)for i in p['buff_group_references']]
            self.assertLessEqual(len(keys),64);selected.extend(keys)
            self.assertTrue(all((x['kind'],int(x['literal']))in keys for x in p['references']))
        self.assertEqual([64,45],[len(p['exact_buff_ids'])+len(p['buff_group_references'])for p in m['parts']])
        self.assertEqual(109,len(set(selected)));self.assertEqual(109,len(selected))
        source=r.original.source_path(r.SESSION).read_bytes();self.assertEqual(r.INPUT_SHA,hashlib.sha256(source).hexdigest())
        ids,groups,refs,unresolved=r.extract(json.loads(source))
        self.assertEqual(set(selected),{('ID',i)for i in ids}|{('Group',i)for i in groups})
        # Captured5aa source bindings are historical. If post-capture production
        # catalog inputs change,the live recovery path must reject them instead
        # of rewriting a successful snapshot's proof to the new source SHA.
        try:current=r.build_manifest()
        except ValueError:
            with self.assertRaises(ValueError):r.load_manifest()
        else:self.assertEqual(m,current)
    def test_old_cap_and_old_sources_unchanged(self):
        d=json.loads(r.original.source_path(r.SESSION).read_bytes())
        with self.assertRaisesRegex(ValueError,'64'):r.original.derive(d)
        for path,sha in [('read_common_buff_conditions.py','0e0e9925a07ac96fc92aefbdcd28bff34545d72b25386c2f6ef5e4dc4ab96a35'),
            ('read_entry_buff_conditions.py','293aeb3355f0bd37933d9c9fa63772a50d3b1df5588762b4aa486bc6e1a9e58e'),
            ('static/combat/entry_buff_condition_reader.py','651256b1c0ecaa7716d227134e9949037dbf0bd40e243d6fd541396c82a9577e')]:
            self.assertEqual(sha,hashlib.sha256((CORE/path).read_bytes()).hexdigest())
    def test_scope_and_manifest_mutation_fail_before_rpm(self):
        for token,part in [('b'*32,'part1'),(r.SESSION,'part3'),('../x','part1')]:
            with self.assertRaises(ValueError):r.output_paths(token,part)
        with tempfile.TemporaryDirectory()as tmp:
            p=Path(tmp)/'manifest.json';p.write_bytes(r.MANIFEST.read_bytes()+b' ')
            with patch.object(r,'MANIFEST',p):
                with self.assertRaisesRegex(ValueError,'SHA'):r.load_manifest()
    def fake_run(self,root,callback,clock=lambda:0):
        def paths(token,part):
            p=Path(root)/(part+'.json');return p,p.with_suffix('.error.json')
        with patch.object(r,'load_manifest',return_value={}),patch.object(r,'output_paths',side_effect=paths),patch.object(r,'run_part',side_effect=callback):
            return r.run(r.SESSION,clock=clock)
    def test_success_preserves_two_separate_artifacts_and_partial_flag(self):
        with tempfile.TemporaryDirectory()as tmp:
            seen=[]
            def part(token,p):seen.append(p);return dict(bytes_read=2110000,rpm_elapsed_seconds=.8,capture_complete=p=='part1')
            out=self.fake_run(tmp,part);self.assertEqual(['part1','part2'],seen);self.assertEqual(4220000,out['actual_total_bytes'])
            self.assertEqual(['part1','part2'],out['completed_parts']);self.assertFalse(out['capture_complete'])
            self.assertTrue((Path(tmp)/'part1.json').exists());self.assertTrue((Path(tmp)/'part2.json').exists())
    def test_middle_scope_failure_keeps_first_no_retry(self):
        with tempfile.TemporaryDirectory()as tmp:
            seen=[]
            def part(token,p):
                seen.append(p)
                if p=='part2':raise ValueError('owned PIDctime changed')
                return dict(bytes_read=1,rpm_elapsed_seconds=.1,capture_complete=True)
            with self.assertRaisesRegex(ValueError,'PIDctime'):self.fake_run(tmp,part)
            self.assertEqual(['part1','part2'],seen);self.assertTrue((Path(tmp)/'part1.json').exists())
            error=json.loads((Path(tmp)/'part2.error.json').read_bytes());self.assertEqual(['part1'],error['completed_parts'])
            with self.assertRaises(FileExistsError):self.fake_run(tmp,part)
            self.assertEqual(['part1','part2'],seen)
    def test_aggregate_deadline_stops_second_without_reading(self):
        with tempfile.TemporaryDirectory()as tmp:
            ticks=iter([0,0,21]);seen=[]
            def part(token,p):seen.append(p);return dict(bytes_read=1,rpm_elapsed_seconds=.1,capture_complete=True)
            with self.assertRaisesRegex(ValueError,'20second'):self.fake_run(tmp,part,clock=lambda:next(ticks))
            self.assertEqual(['part1'],seen)

if __name__=='__main__':unittest.main()
