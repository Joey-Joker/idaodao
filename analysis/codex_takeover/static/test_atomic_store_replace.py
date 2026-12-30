"""Actual temporary Windows share locks + bounded common writer retry."""
from pathlib import Path
import copy,errno,json,os,sys,tempfile,threading,time,unittest
from unittest.mock import patch
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent))
import native_inventory_store as legacy
from native_purchase_store import PurchaseStore,ItemPolicy,Offer,VERSION
from native_items import NormalItem
from native_local_server import _exception_fields

ACTOR=281475032260659

class AtomicReplaceTests(unittest.TestCase):
    def test_nonsharing_errors_have_no_retry(self):
        errors=[OSError(errno.EIO,'synthetic I/O failure'),FileNotFoundError(errno.ENOENT,'missing source')]
        unsupported=PermissionError(errno.EACCES,'unsupported Windows error');unsupported.winerror=87;errors.append(unsupported)
        for error in errors:
            with self.subTest(error=error),patch.object(legacy.os,'replace',side_effect=error) as replace,patch.object(legacy.time,'sleep') as sleep:
                with self.assertRaises(OSError):legacy.atomic_replace('unused-source','unused-target')
                self.assertEqual(replace.call_count,1);sleep.assert_not_called()

    @unittest.skipUnless(os.name=='nt','Exact Windows sharing semantics')
    def test_only_documented_windows_errors_retry_same_source(self):
        for code in (None,5,32,33):
            error=PermissionError(errno.EACCES,'synthetic sharing denial')
            if code is not None:error.winerror=code
            with self.subTest(code=code),patch.object(legacy.os,'replace',side_effect=[error,None]) as replace,patch.object(legacy.time,'sleep') as sleep:
                legacy.atomic_replace('source.tmp','target.json')
                self.assertEqual(replace.call_args_list[0],replace.call_args_list[1]);self.assertEqual(replace.call_count,2)
                sleep.assert_called_once_with(legacy.ATOMIC_REPLACE_BACKOFF[0])
        self.assertLessEqual(sum(legacy.ATOMIC_REPLACE_BACKOFF),.5)

    def test_traceback_is_bounded_retains_io_callsite_and_error_fields(self):
        def nested(n):
            if n:return nested(n-1)
            raise PermissionError(errno.EACCES,'synthetic lock','exact-temporary-save.json')
        try:nested(30)
        except PermissionError as error:
            fields=_exception_fields(error)
        self.assertEqual(fields['errno'],errno.EACCES);self.assertEqual(fields['filename'],'exact-temporary-save.json')
        self.assertLessEqual(len(fields['traceback']),4096);self.assertIn('nested',fields['traceback']);self.assertIn('PermissionError',fields['traceback'])
        try:
            try:raise PermissionError(errno.EACCES,'x'*6000,'save.json')
            except OSError as cause:raise legacy.SaveError('Cannot commit save') from cause
        except legacy.SaveError as error:fields=_exception_fields(error)
        self.assertEqual(fields['errno'],errno.EACCES);self.assertEqual(fields['filename'],'save.json');self.assertLessEqual(len(fields['traceback']),4096)

@unittest.skipUnless(os.name=='nt','Real Windows open(rb) denies DELETE sharing')
class WindowsStoreShareTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.path=self.root/'role.mall.json';self.policies={100:ItemPolicy('normal',9999)}
        self.store=PurchaseStore(self.path,ACTOR,self.policies,initial_wallets={'coin':100},wall_clock=lambda:100000.,mono_clock=lambda:100.)
        self.store._commit(copy.deepcopy(self.store.state));self.offer=Offer('shared.read.fixture',100,3,'coin',2)

    def test_actual_open_rb_blocks_replace_then_release_commits_purchase_once(self):
        before=self.store.state;held=self.path.open('rb');release=threading.Event();released=threading.Event();failures=[];attempts=[]
        real_replace=os.replace
        def release_reader():
            if release.wait(2):held.close();released.set()
        worker=threading.Thread(target=release_reader);worker.start()
        def replace(source,target):
            attempts.append((str(source),str(target)))
            try:return real_replace(source,target)
            except PermissionError as error:
                failures.append((error.errno,getattr(error,'winerror',None),self.store.state is before));release.set();raise
        try:
            with patch.object(legacy.os,'replace',side_effect=replace):self.assertTrue(self.store.purchase(self.offer,1,'one-offer'))
            self.assertTrue(released.wait(1));self.assertTrue(failures)
            self.assertTrue(all(e[0]==13 and e[1]in(5,32,33) and e[2] for e in failures))
            self.assertEqual(len({a[0] for a in attempts}),1) #One fsynced proposed file reused, never re-roll/rebuild.
            self.assertEqual(self.store.state.wallets['coin'],98);self.assertEqual(sum(i.count for i in self.store.state.items),3)
            reloaded=PurchaseStore(self.path,ACTOR,self.policies,wall_clock=lambda:100000.,mono_clock=lambda:100.)
            self.assertFalse(reloaded.purchase(self.offer,1,'one-offer'));self.assertEqual(len(reloaded.state.receipts),1)
            doc=json.loads(self.path.read_text(encoding='utf8'));self.assertEqual(doc['version'],VERSION)
            self.assertEqual(doc['installed_bags'],[]);self.assertEqual(doc['bag_expansion_history'],{})
            self.assertEqual(list(self.root.glob('*.tmp')),[])
        finally:
            release.set();held.close();worker.join(2)
        self.assertFalse(worker.is_alive())

    def test_actual_permanent_read_lock_is_bounded_and_keeps_file_state_receipt(self):
        before=self.store.state;raw=self.path.read_bytes();attempts=[];real_replace=os.replace
        def replace(source,target):attempts.append((str(source),str(target)));return real_replace(source,target)
        with self.path.open('rb'):
            start=time.monotonic()
            with patch.object(legacy.os,'replace',side_effect=replace):
                with self.assertRaises(PermissionError) as raised:self.store.purchase(self.offer,1,'must-not-consume')
            elapsed=time.monotonic()-start
            self.assertEqual(raised.exception.errno,13);self.assertIn(raised.exception.winerror,(5,32,33))
            self.assertEqual(len(attempts),len(legacy.ATOMIC_REPLACE_BACKOFF)+1)
            self.assertLess(elapsed,1.25);self.assertIs(self.store.state,before);self.assertEqual(self.path.read_bytes(),raw)
            self.assertNotIn('must-not-consume',self.store.state.receipts);self.assertEqual(list(self.root.glob('*.tmp')),[])

    def test_legacy_save_uses_same_retry_and_preserves_old_file_on_permanent_lock(self):
        path=self.root/'legacy.json';powers={0:(100,280),1:(250,500)}
        legacy.save_state(path,ACTOR,[NormalItem(2220250,1,2,0)],powers,{},wall_now=100000.,mono_now=100.)
        raw=path.read_bytes()
        with path.open('rb'):
            with self.assertRaises(legacy.SaveError) as raised:legacy.save_state(path,ACTOR,[],powers,{},wall_now=100000.,mono_now=100.)
            self.assertIsInstance(raised.exception.__cause__,PermissionError);self.assertEqual(path.read_bytes(),raw)
        self.assertEqual(list(self.root.glob('*.tmp')),[])

if __name__=='__main__':unittest.main()
