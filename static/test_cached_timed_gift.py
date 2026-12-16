"""豪门盛筵礼的原六组奖励与既有30天收藏链路，全部使用临时存档。"""
from collections import Counter
from pathlib import Path
import copy,json,struct,sys,unittest
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parent),str(Path(__file__).resolve().parents[1])]
import test_cached_random_gifts as fixtures
from gift_cached_random_rules import compile_cached
from native_fashion import Fashion
from fashion_protocol import build_set_wire
from role_fashion_projection import project_role_fashion
from timed_fashion_catalog import aliases

TID=9554012
TIMED=(4013107,4017108)

class CachedTimedGiftTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixtures.CachedRandomTests.setUpClass()
    def setUp(self):
        self.fixture=fixtures.CachedRandomTests();self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
        self.mall,self.gifts=self.fixture.attach(TID)
        self.now=1700000100;self.mall.store.wall_clock=lambda:self.now
        self.gifts.randbelow=lambda n:0
    def open(self):
        replies=self.gifts.handle_request(0x3e80,fixtures.request())
        self.assertEqual(int.from_bytes(replies[-1][13:17],'big',signed=True),0)
    def test_original_six_groups_exact_binding_and_use_clocks_survive_reload(self):
        row=self.gifts.catalog['items'][str(TID)]
        self.assertEqual(len(row['cached_pools'][0]['groups']),6)
        self.open()
        self.assertEqual(fixtures.totals(self.mall.store.state),Counter({9554006:10,9554007:1,30101102:1,40102152:10,4013107:1,4017108:1}))
        for item in self.mall.store.state.items:
            self.assertEqual(item.flags,1)
            self.assertEqual((item.expire_time,item.expire_duration),(0,2592000)if item.template_id in TIMED else(0,0))
        loaded,_=self.fixture.attach(TID)
        self.assertEqual(loaded.store.state,self.mall.store.state)
        before=loaded.store.path.read_bytes()
        self.gifts.randbelow=lambda n:self.fail('committed request must not redraw')
        self.open();self.assertEqual(self.mall.store.path.read_bytes(),before)
    def test_both_rewards_collect_equip_project_reload_and_expire_without_reset(self):
        self.open();fashion=Fashion(self.mall,dict(actor_id=self.mall.actor,career=5,level=200),lambda *a,**kw:None)
        ids=[0]*35;deadline=self.now+2592000
        for tid in TIMED:
            item=next(i for i in self.mall.store.state.items if i.template_id==tid)
            body=struct.pack('>BBHi',1,2,item.position,17)
            packet=struct.pack('>IIIIQI',28+len(body),0x48a,0,tid,self.mall.actor,0x48a)+body
            replies=fashion.handle_request(0x48a,packet)
            ack=next(p for p in replies if int.from_bytes(p[4:8],'big')==0x48b)
            self.assertEqual(int.from_bytes(ack[12:16],'big',signed=True),0)
            row=aliases()[str(tid)];ids[row['positions'][0]-16]=row['fashion_id']
            self.assertEqual(self.mall.store.state.fashion_owned[row['fashion_id']],deadline)
        fashion.commit(sets={1:build_set_wire(ids).hex()},active=1)
        self.assertFalse(any(i.template_id in TIMED for i in self.mall.store.state.items))
        loaded,_=self.fixture.attach(TID)
        self.assertEqual(loaded.store.state.fashion_owned,self.mall.store.state.fashion_owned)
        for tid in TIMED:
            row=aliases()[str(tid)];slot=row['positions'][0]
            self.assertEqual(project_role_fashion(loaded.store.state,now=deadline-1)['equipment'][slot],row['canonical_template'])
            self.assertEqual(project_role_fashion(loaded.store.state,now=deadline)['equipment'][slot],0)
        self.now=deadline;fashion.expire()
        self.assertEqual(self.mall.store.state.fashion_owned,loaded.store.state.fashion_owned)
    def test_opened_ten_scrolls_read_as_batch_then_persist_5000_xiuwei(self):
        import test_simple_gift_rewards as simple
        self.open();book=next(i for i in self.mall.store.state.items if i.template_id==40102152)
        before=self.mall.store.state.wallets.get('xiuwei',0)
        packet=simple.request(batch=10,slot=book.position)
        replies=self.gifts.handle_request(0x3e80,packet)
        self.assertEqual(int.from_bytes(replies[-1][13:17],'big',signed=True),0)
        self.assertEqual(self.mall.store.state.wallets['xiuwei'],before+5000)
        self.assertFalse(any(i.template_id==40102152 for i in self.mall.store.state.items))
        loaded,_=self.fixture.attach(TID);self.assertEqual(loaded.store.state,self.mall.store.state)
        saved=self.mall.store.path.read_bytes();self.gifts.handle_request(0x3e80,packet)
        self.assertEqual(self.mall.store.path.read_bytes(),saved)
    def test_box_white_sheep_uses_existing_pet_adoption_and_cold_reload(self):
        from types import SimpleNamespace as NS
        from static.identity.test_native_identity_pets import Pets
        from native_gifts import Gifts
        from native_items import NormalItem
        from native_purchase_store import PurchaseStore
        case=Pets();case.setUp();self.addCleanup(case.doCleanups)
        f=case.f;state=copy.deepcopy(f.store.state);state.items=[NormalItem(TID,state.next_guid,1,7,flags=1)];state.next_guid+=1
        f.store._commit(state);mall=f.host.mall
        mall.items=NS(bag=NS(items={}))
        def restore():mall.items.bag.items={(i.container,i.position):i for i in f.store.state.items}
        mall._restore=restore;restore()
        gifts=Gifts(mall,dict(actor_id=mall.actor,career=5,level=130),'pet-box',lambda *a,**kw:None,catalog=self.gifts.catalog,randbelow=lambda n:0)
        replies=gifts.handle_request(0x3e80,fixtures.request())
        self.assertEqual(int.from_bytes(replies[-1][13:17],'big',signed=True),0)
        sheep=next(i for i in f.store.state.items if i.template_id==30101102)
        body=struct.pack('>BBHBIHHHi',3,2,sheep.position,0,0,1,0,0,77)
        packet=struct.pack('>IIIIQI',28+len(body),0x3e80,0,2,mall.actor,0x3e80)+body
        replies=case.rt.handle_request(0x3e80,packet)
        self.assertEqual(len(case.rt.state['owned']),1)
        self.assertEqual(next(iter(case.rt.state['owned'].values()))['type_id'],30101102)
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x48dd for p in replies))
        self.assertFalse(any(i.template_id in (TID,30101102)for i in f.store.state.items))
        loaded=PurchaseStore(f.path,mall.actor,f.policies,wall_clock=f.clock)
        self.assertEqual(loaded.state.identity,f.store.state.identity)
        saved=f.path.read_bytes();case.rt.handle_request(0x3e80,packet)
        self.assertEqual(f.path.read_bytes(),saved)
    def test_failed_persistence_keeps_source_rewards_receipt_and_clocks_atomic(self):
        before=copy.deepcopy(self.mall.store.state);saved=self.mall.store.path.read_bytes()if self.mall.store.path.exists()else None
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk full')):
            io_failed = self.gifts.handle_request(0x3e80, fixtures.request())
            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
        self.assertEqual(self.mall.store.state,before)
        self.assertEqual(self.mall.store.path.read_bytes()if self.mall.store.path.exists()else None,saved)
    def test_only_exact_verified_use_lifetimes_are_accepted(self):
        for field,value in [('expire_type',2),('expire_duration',60),('expire_type2',3),('expire_duration2',10),('expire_cron_bytes',1),('expire_cron2_bytes',1),('count_limit_id',123)]:
            with self.subTest(field=field),self.assertRaisesRegex(ValueError,'cached_reward_lifetime_or_limit'):
                audit=copy.deepcopy(self.fixture.audit);audit['item_policies'][str(TIMED[0])][field]=value
                compile_cached(self.fixture.rows[str(TID)],self.mall.catalog.items,audit)

if __name__=='__main__':unittest.main()
