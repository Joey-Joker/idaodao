"""Real medicine use requests share one vitality/material/quota transaction."""
import copy,struct,sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[2]),str(Path(__file__).resolve().parent)]
import test_native_identity as fixtures
from native_items import NormalItem
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore

class NativeVitalityMedicineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.policies=MallCatalog().policies
    def setUp(self):
        fixtures.NativeIdentityTests.setUp(self);self.now=1000;self.identity.clock=lambda:self.now
    def seed(self,items,current):
        p=copy.deepcopy(self.mall.store.state);p.items=items;p.identity['vitality']['current']=current;self.mall.store._commit(p)
    def use(self,slot,flow=1):
        return fixtures.request(0x3e80,struct.pack('>BBHBIHHHi',3,2,slot,0,0,0,0,0,flow),flow)
    def accepted(self,packets):
        p=next(x for x in packets if int.from_bytes(x[4:8],'big')==0x3e81)
        return int.from_bytes(p[13:17],'big',signed=True)==0
    def test_partial_capacity_clamp_original_amount_item_and_reload_once(self):
        self.seed([NormalItem(9554016,400,2,0)],63800);raw=self.use(0)
        packets=self.identity.handle_request(0x3e80,raw);self.assertTrue(self.accepted(packets))
        self.assertEqual(self.identity.state['vitality']['current'],64000);self.assertEqual(self.mall.store.state.items[0].count,1)
        self.assertNotIn(0xda3,[int.from_bytes(p[4:8],'big') for p in packets])
        delta=next(p for p in packets if int.from_bytes(p[4:8],'big')==0xe12)
        self.assertEqual(struct.unpack('>i',delta[12:])[0],200)
        saved=self.path.read_bytes();self.identity.handle_request(0x3e80,raw);self.assertEqual(self.path.read_bytes(),saved)
        loaded=PurchaseStore(self.path,fixtures.ACTOR,self.policies,wall_clock=lambda:1000,mono_clock=lambda:100)
        self.assertEqual(loaded.state,self.mall.store.state)
    def test_daily_shared_two_uses_across_different_medicines_then_original_reset(self):
        self.seed([NormalItem(t,400+i,1,i) for i,t in enumerate((9554016,9554017,9554018))],60000)
        for i in (0,1):self.assertTrue(self.accepted(self.identity.handle_request(0x3e80,self.use(i,i+1))))
        before=copy.deepcopy(self.mall.store.state)
        self.assertFalse(self.accepted(self.identity.handle_request(0x3e80,self.use(2,3))))
        self.assertEqual(self.mall.store.state,before)
        self.now+=86400
        self.identity._recover(force_anchor=True)
        self.assertEqual(self.identity.state['vitality']['current'],64000)
        # A day offline now recovers vitality. Medicine still needs a real
        # deficit after that recovery, independently of its reset quota.
        self.seed(list(self.mall.store.state.items),60000)
        self.assertTrue(self.accepted(self.identity.handle_request(0x3e80,self.use(2,4))))
        self.assertEqual(self.identity.state['activities']['vitality_items']['counts']['5']['day_count'],1)
    def test_weekly_ten_limit_has_no_independent_daily_cap(self):
        self.seed([NormalItem(9554070,400,11,0)],30000)
        for i in range(10):
            self.now=1000+i
            self.assertTrue(self.accepted(self.identity.handle_request(0x3e80,self.use(0,i+1))))
        before=copy.deepcopy(self.mall.store.state);self.now+=1
        self.assertFalse(self.accepted(self.identity.handle_request(0x3e80,self.use(0,11))))
        self.assertEqual(self.mall.store.state,before)
        self.now+=7*86400
        self.identity._recover(force_anchor=True)
        self.assertEqual(self.identity.state['vitality']['current'],64000)
        self.seed(list(self.mall.store.state.items),60000)
        self.assertTrue(self.accepted(self.identity.handle_request(0x3e80,self.use(0,12))))
    def test_full_and_failed_save_never_destroy_medicine_or_increment_quota(self):
        self.seed([NormalItem(9554057,400,1,0)],64000);old=copy.deepcopy(self.mall.store.state)
        self.assertFalse(self.accepted(self.identity.handle_request(0x3e80,self.use(0))))
        self.assertEqual(self.mall.store.state,old)
        self.seed(old.items,60000);old=copy.deepcopy(self.mall.store.state);saved=self.path.read_bytes();raw=self.use(0,2)
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk unavailable')):
            with self.assertRaises(OSError):self.identity.handle_request(0x3e80,raw)
        self.assertEqual(self.mall.store.state,old);self.assertEqual(self.path.read_bytes(),saved)
        self.assertTrue(self.accepted(self.identity.handle_request(0x3e80,raw)))
        self.assertEqual(self.identity.state['vitality']['current'],63000)

if __name__=='__main__':unittest.main()
