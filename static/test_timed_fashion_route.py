"""完整角色会话的限时衣柜收录、请求前/空闲/重登到期，不启动游戏窗口。"""
from pathlib import Path
import json,struct,sys,unittest
sys.path[:0]=[str(Path(__file__).resolve().parent),str(Path(__file__).resolve().parents[1])]
import test_career_session_integration as fixtures
from native_purchase_store import Offer,PurchaseStore
from unittest.mock import patch
from fashion_protocol import build_set_wire
from role_fashion_projection import project_role_fashion

def op(p):return int.from_bytes(p[4:8],'big')

class TimedFashionRouteTests(unittest.TestCase):
    def setUp(self):
        self.now=1796011200;self.started=self.now
        factory=patch('native_mall.PurchaseStore',side_effect=lambda *a,**kw:PurchaseStore(*a,**(kw|dict(wall_clock=lambda:self.now))))
        factory.start();self.addCleanup(factory.stop)
        self.case=fixtures.CareerSessionTests();self.case.setUp();self.addCleanup(self.case.tearDown)
        self.role=self.case.create(5);self.session=self.case.session;self.case.select(self.session,self.role)
        self.mall=self.session.active[2];self.mall.store.wall_clock=lambda:self.now
        self.mall.store.purchase(Offer('timed.test',6100967,1,'points',1),1,'timed-acquire');self.mall._restore()
        self.item=next(i for i in self.mall.store.state.items if i.template_id==6100967)
    def packet(self,mid,body,flow):
        return struct.pack('>IIQQI',28+len(body),mid,flow,self.mall.actor,mid)+body
    def collect_and_select(self,*,legacy=False):
        if legacy:
            self.collect_raw=self.packet(0x3e80,struct.pack('>BBHBHHi',1,2,self.item.position,1,18,0,77),1)
        else:self.collect_raw=self.packet(0x48a,struct.pack('>BBHi',1,2,self.item.position,0),1)
        result=self.session.handle_request(op(self.collect_raw),self.collect_raw)
        ack=next(p for p in result if op(p)==0x48b)
        self.assertEqual(int.from_bytes(ack[12:16],'big',signed=True),0)
        self.deadline=self.mall.store.state.fashion_owned[4057];self.assertEqual(self.deadline,self.started+2592000)
        ids=[0]*35;ids[2]=4057;self.wire=build_set_wire(ids,name='玄冥')
        save=self.packet(0x48a,b'\2\1'+self.wire+bytes(4),2)
        self.assertEqual(int.from_bytes(self.session.handle_request(0x48a,save)[-1][12:16],'big',signed=True),0)
        self.assertEqual(project_role_fashion(self.mall.store.state,now=self.now)['equipment'][18],6100963)
        self.assertFalse(any(i.guid==self.item.guid for i in self.mall.store.state.equipped))
    def assert_expired(self,packets):
        self.assertEqual(project_role_fashion(self.mall.store.state,now=self.now)['equipment'][18],0)
        self.assertEqual(self.mall.store.state.fashion_sets[1],self.wire.hex())
        self.assertTrue(any(op(p)==0x48c for p in packets))
        self.assertTrue(any(op(p)==0x48b and p[16]==3 for p in packets))
    def test_request_deadline_refreshes_before_rejecting_expired_save(self):
        self.collect_and_select();self.session.scene_ready=True;self.now=self.deadline
        before=self.mall.store.path.read_bytes()
        result=self.session.handle_request(0x48a,self.packet(0x48a,b'\2\1'+self.wire+bytes(4),4))
        self.assert_expired(result)
        self.assertLess(int.from_bytes(result[-1][12:16],'big',signed=True),0)
        self.assertEqual(self.mall.store.path.read_bytes(),before)
    def test_idle_poll_expires_then_original_container_retry_cannot_resurrect(self):
        self.collect_and_select(legacy=True);self.session.scene_ready=True;self.now=self.deadline
        self.assert_expired(self.session.poll_replies());before=self.mall.store.path.read_bytes()
        result=self.session.handle_request(0x3e80,self.collect_raw)
        self.assertEqual(self.mall.store.path.read_bytes(),before)
        self.assertFalse(any(op(p)==0x3e83 for p in result))
        self.assertEqual(project_role_fashion(self.mall.store.state,now=self.now)['equipment'][18],0)
    def test_fresh_entry_hides_expired_clothing_without_rewriting_original_preset(self):
        self.collect_and_select();before=self.mall.store.path.read_bytes();self.now=self.deadline
        fresh=self.case.fresh();self.case.login(fresh);self.case.select(fresh,self.role)
        state=fresh.active[2].store.state
        self.assertEqual(state.fashion_owned,{4057:self.deadline})
        self.assertEqual(state.fashion_sets[1],self.wire.hex())
        self.assertEqual(project_role_fashion(state,now=self.now)['equipment'][18],0)
        # 跨月重登会结算正常日历；验证衣柜及道具钱包与原回执保持原值。
        previous=json.loads(before);current=json.loads(fresh.active[2].store.path.read_bytes())
        for key in ('items','equipped','fashion_owned','fashion_sets','fashion_active','wallets','receipts'):
            self.assertEqual(current[key],previous[key],key)

if __name__=='__main__':unittest.main()
