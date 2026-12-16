"""原426下架拒绝→已有沐月拆盒→领取/完整角色重登/到期，临时角色。"""
from pathlib import Path
import struct,sys,unittest
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parent),str(Path(__file__).resolve().parents[1])]
import test_career_session_integration as fixtures
from native_purchase_store import PurchaseStore,Offer

def op(p):return int.from_bytes(p[4:8],'big')

class ReusableGiftRouteTests(unittest.TestCase):
    def test_off_shelf_426_rejects_and_owned_monthly_box_works_across_relogin_and_expiry(self):
        case=fixtures.CareerSessionTests();case.setUp();self.addCleanup(case.tearDown)
        role=case.create(5);session=case.session;case.select(session,role)
        mall=session.active[2];self.wall=1700000000.;self.mono=100.
        mall.store.wall_clock=lambda:self.wall;mall.store.mono_clock=lambda:self.mono
        session.gifts.clock=lambda:self.mono
        actor=mall.actor
        def packet(mid,body,tick):return struct.pack('>IIIIQI',28+len(body),mid,0,tick,actor,mid)+body
        def use(tid,tick):
            source=next(i for i in session.active[2].store.state.items if i.template_id==tid)
            return packet(0x3e80,struct.pack('>BBHBIHHHi',3,2,source.position,0,0,0,0,0,0),tick)
        def ack(packets,mid,offset):
            result=next(p for p in reversed(packets)if op(p)==mid)
            return int.from_bytes(result[offset:offset+4],'big',signed=True)
        product=mall.catalog.products[426]
        price=0 if product['is_free']else product['discount']if product['use_discount']else product['price']
        body=struct.pack('>BiiiiB',0,1,426,1,price,product['currency_id'])+bytes(5)+struct.pack('>ii',-1,0)
        before=dict(mall.store.state.wallets)
        self.assertEqual(product['off_sell'],1)
        self.assertLess(ack(session.handle_request(0x3a6b,packet(0x3a6b,body,1)),0x3a6c,12),0)
        self.assertEqual(mall.store.state.wallets,before)
        # 已拥有物品的隔离夹具；保留原下架标志，不伪造商城购买成功。
        mall.store.purchase(Offer('owned.parent.fixture',2490018,1,'points',0,1),1,'owned.parent');mall._restore()
        self.assertEqual(ack(session.handle_request(0x3e80,use(2490018,2)),0x3e81,13),0)
        source=next(i for i in mall.store.state.items if i.template_id==2490019)
        self.assertEqual(source.expire_time,int(self.wall)+2592000)
        self.assertTrue(any(i.template_id==2490013 for i in mall.store.state.items))
        points=mall.store.state.wallets['bound_points'];self.assertEqual(ack(session.handle_request(0x3e80,use(2490019,3)),0x3e81,13),0)
        self.assertEqual(mall.store.state.wallets['bound_points'],points+200)
        self.assertIn(source,mall.store.state.items)
        fresh=case.fresh();case.login(fresh);self.mono=7
        def factory(*args,**kwargs):
            kwargs.update(wall_clock=lambda:self.wall,mono_clock=lambda:self.mono)
            return PurchaseStore(*args,**kwargs)
        with patch('native_mall.PurchaseStore',side_effect=factory):case.select(fresh,role)
        session=fresh;mall=session.active[2];self.assertIn(source,mall.store.state.items)
        self.assertLess(ack(session.handle_request(0x3e80,use(2490019,4)),0x3e81,13),0)
        self.assertEqual(mall.store.state.wallets['bound_points'],points+200)
        self.wall+=82800;self.mono+=82800
        self.assertEqual(ack(session.handle_request(0x3e80,use(2490019,5)),0x3e81,13),0)
        self.assertEqual(mall.store.state.wallets['bound_points'],points+400)
        expired=use(2490019,6);self.mono+=source.expire_time-self.wall;self.wall=source.expire_time
        result=session.handle_request(0x3e80,expired)
        self.assertEqual(ack(result,0x3e81,13),-117004)
        self.assertFalse(any(i.template_id==2490019 for i in mall.store.state.items))
        self.assertEqual(mall.store.state.wallets['bound_points'],points+400)
        self.assertTrue(any(op(p)==0x3e82 for p in result))

if __name__=='__main__':unittest.main()
