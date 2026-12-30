"""旧版已物理穿戴外装的兼容到期；新收藏分流见test_timed_fashion_route。"""
from pathlib import Path
import struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import test_career_session_integration as fixtures
from native_purchase_store import Offer
from native_items import item_wire

class LifetimeRouteTests(unittest.TestCase):
    def setUp(self):
        self.case=fixtures.CareerSessionTests();self.case.setUp();self.addCleanup(self.case.tearDown)
        self.role=self.case.create(5);self.session=self.case.session;self.case.select(self.session,self.role)
        self.mall=self.session.active[2];self.now=1000;self.mall.store.wall_clock=lambda:self.now
        self.mall.store.purchase(Offer('timed.test',6100967,1,'points',1),1,'timed-acquire');self.mall._restore()
        self.item=next(i for i in self.mall.store.state.items if i.template_id==6100967)

    def move(self,src,slot,dst,target,flow):
        body=struct.pack('>BBHBHHi',1,src,slot,dst,target,0,77)
        return struct.pack('>IIQQI',28+len(body),0x3e80,flow,self.mall.actor,0x3e80)+body

    def wear(self):
        self.wear_raw=self.move(2,self.item.position,1,18,1)
        # 构造旧版已落盘的物理外装，不经过新版衣柜收藏分流。
        result=self.session.cultivation.handle_request(0x3e80,self.wear_raw)
        ack=next(p for p in reversed(result)if int.from_bytes(p[4:8],'big')==0x3e81)
        self.assertEqual(int.from_bytes(ack[13:17],'big',signed=True),0)
        self.worn=next(i for i in self.mall.store.state.equipped if i.guid==self.item.guid)
        self.assertEqual(self.worn.expire_time,2593000)

    def assert_removed(self,packets):
        self.assertFalse(any(i.guid==self.item.guid for i in self.mall.store.state.equipped))
        updates=b''.join(p for p in packets if int.from_bytes(p[4:8],'big')==0x3e82)
        self.assertIn(struct.pack('>HB',18,1)+bytes(40),updates)
        self.assertNotIn(item_wire(self.worn),updates)

    def test_request_at_deadline_cleans_before_attempted_unequip(self):
        self.wear();self.now=self.worn.expire_time
        result=self.session.handle_request(0x3e80,self.move(1,18,2,self.item.position,2))
        self.assert_removed(result)
        ack=next(p for p in reversed(result)if int.from_bytes(p[4:8],'big')==0x3e81)
        self.assertLess(int.from_bytes(ack[13:17],'big',signed=True),0)
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x515 for p in result))

    def test_idle_poll_expires_then_old_wear_retry_cannot_resurrect(self):
        self.wear();self.now=self.worn.expire_time
        self.assert_removed(self.session.poll_replies())
        saved=self.mall.store.path.read_bytes()
        result=self.session.handle_request(0x3e80,self.wear_raw)
        self.assertEqual(self.mall.store.path.read_bytes(),saved)
        updates=b''.join(p for p in result if int.from_bytes(p[4:8],'big')==0x3e82)
        self.assertNotIn(item_wire(self.worn),updates)

    def test_fresh_character_entry_removes_already_expired_saved_clothing(self):
        self.wear();source_hash=self.mall.store.path.read_bytes()
        fresh=self.case.fresh();self.case.login(fresh)
        # The saved synthetic deadline is in the past for the real wall clock.
        result=self.case.select(fresh,self.role);state=fresh.active[2].store.state
        self.assertFalse(any(i.guid==self.item.guid for i in state.equipped))
        self.assertNotEqual(fresh.active[2].store.path.read_bytes(),source_hash)
        from role_fashion_projection import project_role_fashion
        self.assertEqual(project_role_fashion(state)['equipment'][18],0)
        self.assertFalse(any(item_wire(self.worn)in p for p in result if int.from_bytes(p[4:8],'big')==0x3e82))

if __name__=='__main__':unittest.main()
