"""No live session, process reads, gameplay or real artifacts in these tests."""
import copy,io,tempfile,unittest,sys
from pathlib import Path
from contextlib import redirect_stderr
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import read_all_entry_conditions as allrun

TOKEN='a'*32

class Clock:
    def __init__(self):self.now=0.
    def __call__(self):return self.now

class RunnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.manifest=allrun.load_manifest()
    def setUp(self):
        self.clock=Clock();self.calls=[];self.saved=[]
        self.anchor=dict(session=TOKEN,owner=dict(pid=1,created=2,exe='owner'),
            game=dict(pid=3,created=4,exe='game'),root='fixture',exe_sha256='e'*64,
            portal_scope=dict(actor='281475032260659',map_id=10011,scene='b'*32,
                nonce='c'*32,owner_lease='d'*32,revision=1),store_sha256='f'*64)
    def data(self,batch,complete=True):
        ids=next(b['skill_ids']for b in self.manifest['batches']if b['name']==batch)
        return dict(schema='owned-original79-entry-condition-batch-v1',read_only=True,
            session=TOKEN,batch=batch,manifest_sha256=allrun.MANIFEST_SHA256,stable=True,
            native_calls=False,process_writes=False,owner=self.anchor['owner'],game=self.anchor['game'],
            portal_store_before=self.anchor['portal_scope'],portal_store_after=self.anchor['portal_scope'],
            store_sha256_before=self.anchor['store_sha256'],store_sha256_after=self.anchor['store_sha256'],
            bytes_read=1000,rpm_elapsed_seconds=.1,capture_complete=complete,
            conditions=dict(requested=ids,batch=batch,manifest_sha256=allrun.MANIFEST_SHA256,
                rows=[dict(id=i)for i in ids]if complete else [],missing=[]if complete else [ids[0]],expression_errors=[]))
    def batch(self,token,batch,anchor,deadline):
        self.calls.append(batch);self.assertEqual(token,TOKEN)
        self.assertLessEqual(deadline,self.clock()+10)
        self.clock.now+=.5
        return dict(kind='result',before=copy.deepcopy(self.anchor),after=copy.deepcopy(self.anchor),
            data=self.data(batch),worker_seconds=.5)
    def persist(self,token,batch,data):
        self.saved.append((batch,copy.deepcopy(data)))
        return dict(batch=batch,path='synthetic-only',sha256='0'*64)
    def runall(self,worker=None,hashes=None):
        return allrun.collect_all(TOKEN,run_batch=worker or self.batch,persist=self.persist,
            hashes=hashes or (lambda:{'fixture':'fixed'}),clock=self.clock,manifest=self.manifest)
    def test_success_six_original_results_fixed_order(self):
        r=self.runall();self.assertTrue(r['complete']);self.assertEqual(r['status'],'complete')
        self.assertEqual(self.calls,list(allrun.BATCH_NAMES));self.assertEqual(r['completed_batches'],self.calls)
        self.assertEqual(r['actual_total_bytes'],6000);self.assertTrue(r['bytes_accounting_complete'])
        self.assertEqual(len(self.saved),6);self.assertEqual(r['implicit_retries'],0)
    def test_midway_scope_change_stops_without_retry(self):
        def worker(*args):
            result=self.batch(*args)
            if args[1]=='batch3':result['after']['portal_scope']['scene']='9'*32
            return result
        r=self.runall(worker);self.assertFalse(r['complete']);self.assertEqual(self.calls,['batch1','batch2','batch3'])
        self.assertEqual(r['completed_batches'],['batch1','batch2']);self.assertEqual(len(self.saved),2)
        self.assertEqual(r['actual_total_bytes'],3000)
    def test_timeout_keeps_only_existing_no_retry(self):
        def worker(*args):
            if args[1]!='batch3':return self.batch(*args)
            self.calls.append(args[1]);self.clock.now=args[3]
            return dict(kind='error',before=self.anchor,after=None,data=None,timed_out=True,error='deadline expired')
        r=self.runall(worker);self.assertFalse(r['complete']);self.assertEqual(self.calls,['batch1','batch2','batch3'])
        self.assertEqual(r['completed_batches'],['batch1','batch2']);self.assertEqual(len(self.saved),2)
        self.assertEqual(r['actual_total_bytes'],2000);self.assertFalse(r['bytes_accounting_complete'])
        self.assertEqual(r['unreported_failed_batch_max_bytes'],1048576)
    def test_partial_original_saved_but_not_complete_or_retried(self):
        def worker(*args):
            result=self.batch(*args)
            if args[1]=='batch3':result['data']=self.data('batch3',complete=False)
            return result
        r=self.runall(worker);self.assertFalse(r['complete']);self.assertEqual(len(self.saved),3)
        self.assertFalse(self.saved[-1][1]['capture_complete'])
        self.assertEqual(r['completed_batches'],['batch1','batch2']);self.assertEqual(self.calls,['batch1','batch2','batch3'])
        self.assertEqual(r['actual_total_bytes'],3000);self.assertTrue(r['bytes_accounting_complete'])
    def test_total_deadline_prevents_next_batch(self):
        def worker(*args):
            result=self.batch(*args);self.clock.now=60.;return result
        r=self.runall(worker);self.assertFalse(r['complete']);self.assertEqual(self.calls,['batch1'])
        self.assertEqual(len(self.saved),1);self.assertIn('deadline',r['error'])
    def test_changed_source_stops_before_next_read(self):
        def hashes():return {'fixture':'changed'if len(self.calls)>=2 else 'fixed'}
        r=self.runall(hashes=hashes);self.assertFalse(r['complete']);self.assertEqual(self.calls,['batch1','batch2'])
        self.assertEqual(len(self.saved),1);self.assertIn('source changed',r['error'])
    def test_cli_has_no_batch_or_output_override(self):
        for extra in (['--batch','batch1'],['--output','elsewhere'],['--ids','13400001']):
            with self.subTest(extra=extra),redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):
                allrun.main(['--session',TOKEN,*extra])
    def test_existing_artifact_prevents_any_resampling(self):
        with tempfile.TemporaryDirectory()as directory:
            root=Path(directory);(root/'static/combat').mkdir(parents=True)
            (root/'static/combat'/f'{TOKEN}_entry_conditions_batch2.json').write_text('{}')
            with patch.object(allrun,'HERE',root),patch.object(allrun,'collect_all')as collect:
                with self.assertRaisesRegex(ValueError,'Existing'):allrun.main(['--session',TOKEN])
                collect.assert_not_called()
    def test_unknown_function_is_not_treated_as_empty(self):
        def worker(*args):
            result=self.batch(*args);result['data']['capture_complete']=False
            result['data']['conditions']['expression_errors']=[dict(pointer='0x12345',error='unknown native vtable')]
            return result
        r=self.runall(worker);self.assertFalse(r['complete']);self.assertEqual(len(self.saved),1)
        self.assertEqual(r['completed_batches'],[])
    def test_hung_owned_helper_is_terminated_without_any_game_process_action(self):
        from types import SimpleNamespace as NS
        clock=Clock();events=[]
        class Channel:
            def poll(self,seconds=0):clock.now+=seconds;return False
            def close(self):events.append('channel_close')
        class Child:
            def __init__(self,**kwargs):
                self.alive=False;self.target=kwargs['target'];self.args=kwargs['args']
            def start(self):self.alive=True;events.append('child_start')
            def is_alive(self):return self.alive
            def terminate(self):self.alive=False;events.append('owned_child_terminate')
            def join(self,**kwargs):events.append('child_join')
            def kill(self):raise AssertionError('Already terminated child must not be killed again')
        ctx=NS(Pipe=lambda **kwargs:(Channel(),Channel()),Process=Child)
        with patch.object(allrun.multiprocessing,'get_context',return_value=ctx),patch.object(allrun.time,'monotonic',clock):
            result=allrun.run_fixed_batch(TOKEN,'batch1',None,.12)
        self.assertTrue(result['timed_out']);self.assertEqual(events.count('owned_child_terminate'),1)
        self.assertLessEqual(clock.now,.12);self.assertIn('child_join',events)

if __name__=='__main__':unittest.main()
