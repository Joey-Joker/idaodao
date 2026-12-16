"""Root-only recovery tests; never queries a deferred outgoing skill."""
from pathlib import Path
import struct,sys,tempfile,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
import read_common_client_roots as wrapper
from static.learning import common_client_roots_reader as reader
from static.learning.test_common_cast_dependency_reader import fixture,cast_expression
from read_tiger_tail_skill_conditions import BoundedRead
from static.learning.historical_reader_fixture import common_request
from static.learning import common_cast_dependency_reader as dependency


class RootOnlyTests(unittest.TestCase):
    def setUp(self):
        for module in(reader,dependency,wrapper):
            lease=patch.object(module,'load_request',side_effect=common_request);lease.start();self.addCleanup(lease.stop)
    def test14_roots_all8slots_flags_are_actual_and_dependency_not_claimed(self):
        m,base,defs,nodes,req,src,proof,add=fixture()
        for i,sid in enumerate(reader.FIXED_ROOTS):
            raw=bytearray(m.blocks[defs[sid]]);raw[0x3c]=i%2;m.put(defs[sid],raw)
        rd=BoundedRead(m.rd,clock=lambda:0);out=wrapper.capture(rd,base,proof,proof['original_exe_sha256'],req);d=out['conditions']
        self.assertTrue(d['root_capture_complete']);self.assertFalse(d['dependency_closure_complete']);self.assertEqual(d['requested'],list(reader.FIXED_ROOTS));self.assertEqual(len(d['rows']),14)
        self.assertEqual([r['learning_fields']['client_skill']for r in d['rows']],[i%2 for i in range(14)])
        self.assertTrue(all(set(r['functions'])==set(reader.FUNCTION_OFFSETS)for r in d['rows']));self.assertLess(rd.bytes_read,128*1024)

    def test256_declared_and_literal_and_symbolic_edges_deferred_without_lookups(self):
        m,base,defs,nodes,req,src,proof,add=fixture();sid=reader.FIXED_ROOTS[0];targets=list(range(5000000,5000256));add(sid,targets)
        expr,cell=cast_expression(m,base,7000000);raw=bytearray(m.blocks[defs[sid]]);struct.pack_into('<Q',raw,0x190,expr);m.put(defs[sid],raw)
        d=reader.read_common_client_roots(m.rd,base)
        self.assertTrue(d['root_capture_complete']);self.assertFalse(d['dependency_closure_complete']);self.assertEqual(len(d['rows']),14);self.assertEqual(len(d['deferred_outgoing']),257)
        queried={p for p,n in m.reads if n==8};bucket=src['native_before']['buckets'];count=src['native_before']['bucket_count']
        root_bucket_addresses={bucket+sid%count*8 for sid in reader.FIXED_ROOTS}
        for target in(*targets,7000000):
            address=bucket+target%count*8
            if address not in root_bucket_addresses:self.assertNotIn(address,queried)
        expr,cell=cast_expression(m,base,'SymbolicNoQuery');raw=bytearray(m.blocks[defs[sid]]);struct.pack_into('<Q',raw,0x190,expr);m.put(defs[sid],raw)
        d=reader.read_common_client_roots(m.rd,base);self.assertTrue(d['root_capture_complete']);self.assertEqual(len(d['unresolved_symbolic_targets']),1);self.assertFalse(d['dependency_closure_complete'])

    def test_changed_root_and_guard_and_deadline_fail_without_claiming_closure(self):
        m,base,defs,nodes,req,src,proof,add=fixture();sid=reader.FIXED_ROOTS[0];hits=[0]
        def rd(p,n):
            raw=m.rd(p,n)
            if p==defs[sid]:
                hits[0]+=1
                if hits[0]>1:return bytes([raw[0]^1])+raw[1:]
            return raw
        with self.assertRaisesRegex(ValueError,'Immutable'):reader.read_common_client_roots(rd,base)
        tick=[0]
        def clock():tick[0]+=1;return tick[0]
        with self.assertRaises(ValueError):reader.read_common_client_roots(m.rd,base,clock=clock)
        with self.assertRaises(ValueError):wrapper.capture(m.rd,base+4096,proof,proof['original_exe_sha256'],req)

    def test_only_exact5aa_session_new_exclusive_path_preserves_old_failure(self):
        for token in('a'*32,'../x',None):
            with self.assertRaises(ValueError):wrapper.run(token)
        for option in('--part','--ids','--pid','--output','--address','--execute'):
            with self.assertRaises(SystemExit),patch('sys.stderr'):wrapper.main(['--session',reader.SOURCE_SESSION,option,'1'])
        with tempfile.TemporaryDirectory()as folder,patch.object(wrapper,'HERE',Path(folder)),patch.object(wrapper,'run',return_value={'root_capture_complete':True,'dependency_closure_complete':False})as run:
            root=Path(folder)/'static/learning';root.mkdir(parents=True);old=root/(reader.SOURCE_SESSION+'_common_cast_client_prediction.error.json');old.write_bytes(b'old_guard_failure')
            wrapper.main(['--session',reader.SOURCE_SESSION]);self.assertEqual(old.read_bytes(),b'old_guard_failure');self.assertEqual(run.call_count,1)
            with self.assertRaises(FileExistsError):wrapper.main(['--session',reader.SOURCE_SESSION])


if __name__=='__main__':unittest.main()
