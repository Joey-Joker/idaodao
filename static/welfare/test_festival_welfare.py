from pathlib import Path
from datetime import datetime
import copy,struct,sys,tempfile,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from native_festival_welfare import Festival,INFO_REQ,INFO_RSP,CLAIM_REQ,CLAIM_RSP
from native_purchase_store import PurchaseStore
from native_mall_catalog import MallCatalog
from native_items import NormalItem
import welfare_state
ACTOR=281475032260659
def request(mid,value,actor=ACTOR):return struct.pack('>IIIIQIi',32,mid,0,1,actor,mid,value)
class Mall:
    def __init__(self,store):self.store=store;self.actor=store.actor
    def snapshot_packets(self):return[]
    def money(self):return b'money'
    def _restore(self):pass
class FestivalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.policies=MallCatalog().policies
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'role.json';self.addCleanup(self.tmp.cleanup)
        self.store=PurchaseStore(self.path,ACTOR,self.policies,initial_wallets={'points':100,'bound_points':0})
        self.now=datetime(2026,1,2,12,tzinfo=welfare_state.ZONE)
        self.service=Festival(Mall(self.store),lambda*a,**k:None,clock=lambda:self.now.timestamp())
    def claim(self,gid):return self.service.handle_request(CLAIM_REQ,request(CLAIM_REQ,gid))
    def test_original_new_year_reward_items_currency_replay_and_reload(self):
        self.claim(187);self.assertEqual(self.store.state.wallets['bound_points'],2026);self.assertEqual(self.store.state.wallets['bound_silver'],20260000)
        self.assertEqual(len(self.store.state.items),8);self.assertTrue(all(x.flags==1 for x in self.store.state.items))
        saved=self.path.read_bytes();self.claim(187);self.assertEqual(saved,self.path.read_bytes())
        loaded=PurchaseStore(self.path,ACTOR,self.policies);self.assertEqual(loaded.state.receipts,self.store.state.receipts)
        info=self.service.info();self.assertEqual(len(info),52);self.assertEqual(info[16+(187-1)//8]&(1<<((187-1)%8)),1<<((187-1)%8))
    def test_current_date_expired_never_grants_and_query_is_native_shape(self):
        self.now=datetime(2026,11,11,tzinfo=welfare_state.ZONE);self.assertFalse(any(self.service.active(r)for r in self.service.rows.values()))
        before=copy.deepcopy(self.store.state);reply=self.claim(187);self.assertEqual(struct.unpack_from('>ii',reply[0],12),(187,-120008));self.assertEqual(before,self.store.state)
        reply=self.service.handle_request(INFO_REQ,request(INFO_REQ,1));self.assertEqual(struct.unpack_from('>III',reply[0]),(52,INFO_RSP,INFO_RSP));self.assertEqual(reply[0][16:48],bytes(32))
    def test_full_bag_and_failed_save_leave_no_receipt_or_reward(self):
        proposed=copy.deepcopy(self.store.state);proposed.items=[NormalItem(2002018,100+i,9999,i)for i in range(32)];self.store._commit(proposed);saved=self.path.read_bytes()
        self.claim(187);self.assertEqual(saved,self.path.read_bytes())
        proposed.items=[];self.store._commit(proposed);saved=self.path.read_bytes()
        with patch.object(self.store,'_commit',side_effect=OSError('disk failed')):self.claim(187)
        self.assertEqual(saved,self.path.read_bytes());self.assertFalse(self.store.state.receipts)
    def test_foreign_request_and_original_hour24_boundary(self):
        self.assertEqual(self.service.handle_request(CLAIM_REQ,request(CLAIM_REQ,187,ACTOR+1)),[])
        self.now=datetime(2025,6,3,0,tzinfo=welfare_state.ZONE);self.assertTrue(self.service.active(self.service.rows[182]))
if __name__=='__main__':unittest.main()
