"""纯内存固定地址fixture；不打开进程、调用native或读取角色文件。"""
from pathlib import Path
from unittest.mock import patch
import contextlib,copy,io,json,struct,sys,tempfile,unittest
CORE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(CORE))
import read_youyu_follow_mode as reader

BASE=0x180000000
ACL=0x200000000
ROWS=0x210000000
PLAN=reader.load_request()
EXE=PLAN['module']['expected_original_exe_sha256']


class Memory:
    def __init__(self,triples=(),*,nonnull=True,cache=0):
        self.regions={};self.calls=[];self.counts={};self.change=None
        f=PLAN['fixed_fields'];self.pointer=BASE+int(f['acl_global']['module_rva'],16)
        self.cache=BASE+int(f['cache']['module_rva'],16)
        self.regions[self.pointer]=struct.pack('<Q',ACL if nonnull else 0);self.regions[self.cache]=bytes([cache])
        self.regions[ACL]=struct.pack('<Q',BASE+int(f['acl_vtable']['module_rva'],16))
        self.regions[ACL+0x10]=struct.pack('<QQQ',ROWS,ROWS+41*len(triples),ROWS+41*len(triples))
        for i,triple in enumerate(triples):self.regions[ROWS+41*i]=struct.pack('<iii',*triple)
        for guard in PLAN['exact_native_code_guards']:
            self.regions[BASE+int(guard['module_rva'],16)]=bytes.fromhex(guard['hex'])

    def __call__(self,address,size):
        self.calls.append((address,size));self.counts[address]=self.counts.get(address,0)+1
        if self.change:self.change(self,address,self.counts[address])
        if address not in self.regions or len(self.regions[address])!=size:
            raise AssertionError('Reader touched bytes outside exact fixed guard/global/header/prefix regions')
        return self.regions[address]


class FollowModeTests(unittest.TestCase):
    def sample(self,memory):return reader.capture(memory,BASE,object(),EXE,copy.deepcopy(PLAN))

    def test_null_acl_uses_raw_cache_zero_or_nonzero_and_rereads_exact_guards(self):
        for cache,new in((0,False),(1,True),(255,True)):
            with self.subTest(cache=cache):
                m=Memory(nonnull=False,cache=cache);out=self.sample(m);d=out['conditions']
                self.assertTrue(d['known']);self.assertIs(d['new_mode'],new)
                self.assertEqual(d['mode'],'new'if new else'old');self.assertEqual(d['before']['cache'],cache)
                self.assertTrue(d['cache_authoritative']);self.assertTrue(d['stable']);self.assertTrue(d['capture_complete'])
                self.assertEqual(d['read_bytes'],400);self.assertEqual(len(out['native_mode_code_guards']),2)
                self.assertNotIn(ACL,[address for address,size in m.calls])

    def test_nonnull_empty_is_old_even_when_cached_new(self):
        for zero_header in(False,True):
            with self.subTest(zero_header=zero_header):
                m=Memory(cache=255)
                if zero_header:m.regions[ACL+0x10]=bytes(24)
                d=self.sample(m)['conditions'];self.assertTrue(d['known']);self.assertEqual(d['mode'],'old')
                self.assertEqual(d['before']['row_count'],0);self.assertFalse(d['cache_authoritative'])

    def test_only_exact_triple_selects_new_without_reading_other29_row_bytes(self):
        m=Memory([(1,187,18),(2,187,17),(1,188,17),(-1,187,17),(1,187,17)],cache=0)
        d=self.sample(m)['conditions'];self.assertTrue(d['known']);self.assertEqual(d['mode'],'new')
        self.assertEqual(d['match_indices'],[4]);self.assertEqual(d['before']['row_count'],5)
        self.assertEqual([n for a,n in m.calls if ROWS<=a<ROWS+41*5],[12]*10)
        self.assertEqual(d['before']['prefix_sha256'],d['after']['prefix_sha256'])

    def test_nonnull_no_match_ignores_stale_nonzero_cache(self):
        d=self.sample(Memory([(1,187,18),(0,0,0)],cache=255))['conditions']
        self.assertTrue(d['known']);self.assertEqual(d['mode'],'old');self.assertEqual(d['match_indices'],[])
        self.assertFalse(d['cache_authoritative'])

    def test_malformed_vtable_and_vector_headers_are_unknown(self):
        headers=[(ROWS+41,ROWS,ROWS+41),(ROWS,ROWS+1,ROWS+41),(ROWS,ROWS+41,ROWS+42),
                 (0,1,1),(1,1,1),(ROWS,ROWS+41,ROWS)]
        for header in headers:
            with self.subTest(header=header):
                m=Memory();m.regions[ACL+0x10]=struct.pack('<QQQ',*header)
                d=self.sample(m)['conditions'];self.assertFalse(d['known']);self.assertIsNone(d['mode'])
        m=Memory();m.regions[ACL]=struct.pack('<Q',BASE+0x12345)
        self.assertEqual(self.sample(m)['conditions']['reason'],'acl_vtable')

    def test_external_read_error_and_partial_read_are_unknown_never_old(self):
        for failure in('exception','partial'):
            with self.subTest(failure=failure):
                m=Memory([(1,187,17)])
                def read(address,size):
                    if address==ROWS:
                        if failure=='exception':raise OSError('unreadable owned header')
                        return b'x'
                    return m(address,size)
                d=self.sample(read)['conditions'];self.assertFalse(d['known']);self.assertIsNone(d['mode'])
                self.assertFalse(d['stable']);self.assertFalse(d['capture_complete'])

    def test_changed_global_cache_header_vtable_prefix_and_post_guard_are_unknown(self):
        guard_at=BASE+int(PLAN['exact_native_code_guards'][0]['module_rva'],16)
        for field in('pointer','cache','header','vtable','row','guard'):
            with self.subTest(field=field):
                m=Memory([(1,187,17)]);address={'pointer':m.pointer,'cache':m.cache,'header':ACL+0x10,
                    'vtable':ACL,'row':ROWS,'guard':guard_at}[field]
                def mutate(mem,at,n):
                    if at==address and n==2:
                        raw=mem.regions[at];mem.regions[at]=bytes([raw[0]^1])+raw[1:]
                m.change=mutate;d=self.sample(m)['conditions']
                self.assertFalse(d['known']);self.assertIsNone(d['new_mode']);self.assertIsNone(d['mode'])
                self.assertTrue(d['reason'].startswith(('changed_','native_code_guard_mismatch')))

    def test_wrong_initial_guard_or_exe_is_unknown(self):
        m=Memory();at=BASE+int(PLAN['exact_native_code_guards'][0]['module_rva'],16)
        m.regions[at]=bytes(len(m.regions[at]));d=self.sample(m)['conditions']
        self.assertFalse(d['known']);self.assertTrue(d['reason'].startswith('native_code_guard_mismatch'))
        m=Memory();d=reader.capture(m,BASE,None,'0'*64,PLAN)['conditions']
        self.assertFalse(d['known']);self.assertEqual(m.calls,[])

    def test_row_byte_and_time_local_caps_never_allow_partial_old(self):
        m=Memory([(0,0,0)]*4096);d=self.sample(m)['conditions']
        self.assertTrue(d['known']);self.assertEqual(d['read_bytes'],98768);self.assertLessEqual(d['read_bytes'],100000)
        m=Memory();m.regions[ACL+0x10]=struct.pack('<QQQ',ROWS,ROWS+41*4097,ROWS+41*4097)
        d=self.sample(m)['conditions'];self.assertEqual(d['reason'],'local_4096_row_budget');self.assertIsNone(d['mode'])
        reads=reader.Reads(Memory())
        with self.assertRaisesRegex(reader.Unknown,'100000_byte_budget'):reads(ROWS,100001)
        now=[0.];m=Memory(nonnull=False)
        def slow(at,size):
            result=m(at,size);now[0]=3.;return result
        with patch.object(reader.time,'monotonic',side_effect=lambda:now[0]):d=self.sample(slow)['conditions']
        self.assertEqual(d['reason'],'local_2_second_budget');self.assertIsNone(d['mode'])

    def test_runner_reuses_owned_identity_wrapper_with_only_fixed_capture_injected(self):
        def owned_run(token):
            return dict(schema='prior',token=token,capture_module=capture.__module__,
                plan_schema=load_request()['schema'],cap=(MAX_BYTES,MAX_SECONDS),sources=source_hashes(load_request()))
        with patch.object(reader.owned_reader,'run',owned_run):out=reader.run('a'*32)
        self.assertEqual(out['schema'],'owned-youyu-follow-dispatcher-mode-v1')
        self.assertEqual(out['capture_module'],'read_youyu_follow_mode');self.assertEqual(out['cap'],(100000,2.))
        self.assertIn('read_youyu_follow_mode.py',out['sources']);self.assertIn('offline_prototype.py',out['sources'])

    def test_cli_accepts_only_standard_session_and_refuses_existing_result_or_error(self):
        with tempfile.TemporaryDirectory()as temporary,patch.object(reader,'HERE',Path(temporary)):
            target=Path(temporary)/'static/mall/fashion_resources';target.mkdir(parents=True)
            for suffix in('.json','.error.json'):
                path=target/('a'*32+'_youyu_follow_mode'+suffix);path.write_text('keep')
                with self.assertRaises(FileExistsError),patch.object(reader,'run')as run:reader.main(['--session','a'*32])
                run.assert_not_called();self.assertEqual(path.read_text(),'keep');path.unlink()
            with self.assertRaises(ValueError):reader.main(['--session','not-a-token'])
            with contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):reader.main(['--pid','12'])


if __name__=='__main__':unittest.main()
