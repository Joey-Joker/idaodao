"""Real Cultivation executor + temporary real PurchaseStore; no live role."""
import copy,struct,sys,unittest
from pathlib import Path
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE),str(CORE/'static')]
import test_gm_tool as fixtures
from native_cultivation import Cultivation
from cultivation_state import SYSTEMS
from career_profiles import load_profiles
import native_fusion as f
from skillbar_protocol import build_config_payload,decode_config_payload

def req(mid,body,seq=1):return struct.pack('>IIQQI',28+len(body),mid,seq,fixtures.ACTOR,mid)+body
def opcode(p):return int.from_bytes(p[4:8],'big')

@unittest.skipUnless('fusion'in SYSTEMS,'Root-owned VERSION19/cultivation.fusion migration not yet installed')
class FusionAtomicTests(unittest.TestCase):
    def setUp(self):
        self.case=fixtures.GMTests();self.case.setUp();self.mall=self.case.mall
        self.role=dict(fixtures.ROLE,level=200);self.base=load_profiles(200)[self.role['career']]
        self.row=f.options(self.role['career'])[0];self.events=[];self.prepared=[]
        self.hotbar=build_config_payload(bytes(6)+struct.pack('>ii',1,0),
            [(1,[(s,3)for s in self.row['source_skills']]+[(0,0)]*28)]+[(1,[(0,0)]*30)]*2,bytes(8))
        self.engine=self.make_engine(self.mall,'fusion-atomic-fixture');self.before=copy.deepcopy(self.mall.store.state)
    def tearDown(self):self.case.tearDown()
    def make_engine(self,mall,nonce):
        def profile():return f.compose_profile(self.base,mall.store.state.cultivation['fusion'])
        def prepare(progress,**kw):return f.compose_profile(self.base,progress['fusion']),copy.deepcopy(mall.store.state.powers)
        def committed(p):self.prepared.append(p);return []
        return Cultivation(mall,self.role,nonce,lambda *a,**k:self.events.append((a,k)),
            adapters={'fusion':f.adapter(self.role,profile_provider=profile,hotbar_provider=lambda:self.hotbar)},
            prepare_profile=prepare,post_commit=committed)
    def send(self,op,seq=1):
        raw=req(0x1b3b,struct.pack('>ii',self.row['serial'],op),seq)
        return self.engine.handle_request(0x1b3b,raw)
    def test_real_executor_merge_retry_reload_separate(self):
        out=self.send(0);self.assertEqual(opcode(out[-1]),0x1b3c)
        self.assertEqual(self.mall.store.state.cultivation['fusion']['selected_serial'],self.row['serial'])
        self.assertEqual(set(self.prepared[-1]['skills'])&set(self.row['source_skills']),set())
        raw=self.mall.store.path.read_bytes();self.send(0);self.assertEqual(self.mall.store.path.read_bytes(),raw)
        loaded=self.case.make_mall();self.assertEqual(loaded.store.state.cultivation['fusion'],self.mall.store.state.cultivation['fusion'])
        self.engine=self.make_engine(loaded,'fusion-atomic-relogin');self.send(1,seq=2)
        self.assertEqual(loaded.store.state.cultivation['fusion']['selected_serial'],0)
        self.assertEqual(self.prepared[-1]['skills'],self.base['skills'])
        for key in('items','wallets','equipped','powers','gm_history','shenbing','fashion_owned','travel','identity','bag_slots','installed_bags'):
            self.assertEqual(getattr(loaded.store.state,key),getattr(self.before,key))
        for key in loaded.store.state.cultivation:
            if key!='fusion':self.assertEqual(loaded.store.state.cultivation[key],self.before.cultivation[key])
    def test_failed_commit_never_changes_state_or_returns_success_ack(self):
        self.mall.store._commit(copy.deepcopy(self.mall.store.state))
        old=self.mall.store.state;saved=self.mall.store.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('synthetic blocked save')):
            with self.assertRaises(OSError):self.send(0)
        self.assertIs(self.mall.store.state,old);self.assertEqual(self.mall.store.path.read_bytes(),saved)
        self.assertFalse(self.prepared)
    def test_info_is_read_only_and_context_cannot_replay_another_variant(self):
        self.send(0);saved=self.mall.store.path.read_bytes()
        out=self.engine.handle_request(0x1b31,req(0x1b31,b'\0',seq=4))
        self.assertIn(0x1b32,[opcode(x)for x in out]);self.assertEqual(self.mall.store.path.read_bytes(),saved)
        other=f.options(self.role['career'])[1]
        reply=self.engine.handle_request(0x1b3b,req(0x1b3b,struct.pack('>ii',other['serial'],0),seq=5))
        self.assertEqual(struct.unpack_from('>i',reply[-1],20)[0],-120008)
        self.assertEqual(self.mall.store.path.read_bytes(),saved)
    def test_late_old_merge_receipt_does_not_restore_obsolete_native_ui_state(self):
        self.send(0,seq=1);self.send(1,seq=2);saved=self.mall.store.path.read_bytes()
        replies=self.send(0,seq=1)
        self.assertEqual(self.mall.store.path.read_bytes(),saved)
        self.assertEqual(self.mall.store.state.cultivation['fusion']['selected_serial'],0)
        self.assertIn(0x1b32,[opcode(p)for p in replies])
        self.assertFalse(any(opcode(p)==0x1b3c and struct.unpack_from('>i',p,16)[0]==0 for p in replies))
    def test_first_info_does_not_persist_or_normalize_legacy_empty_selection(self):
        path=self.mall.store.path;before=path.read_bytes()if path.exists()else None
        out=self.engine.handle_request(0x1b31,req(0x1b31,b'\0',seq=77))
        self.assertIn(0x1b32,[opcode(p)for p in out])
        self.assertEqual(self.mall.store.state.cultivation['fusion'],{})
        self.assertEqual(path.read_bytes()if path.exists()else None,before)

if __name__=='__main__':unittest.main()
