"""Original-catalog checkout and live bag integration, using temporary saves."""
from pathlib import Path
from types import SimpleNamespace
from dataclasses import replace
import struct,sys,tempfile,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_items import NormalItem
from native_purchase_store import PurchaseStore
from datetime import datetime
from mall_period_policy import LOCAL_TIME,period_suffix

ACTOR=0x10000034fa033
def request(rows,tick=19,actor=ACTOR):
    body=struct.pack('>Bi',0,len(rows))+b''.join(struct.pack('>iiiB',*r) for r in rows)
    body+=bytes(5)+struct.pack('>ii',-1,0)
    return struct.pack('>IIIIQI',28+len(body),0x3a6b,0,tick,actor,0x3a6b)+body

class MallTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.catalog=MallCatalog()
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'role.json'
        self.events=[]
    def tearDown(self):self.tmp.cleanup()
    def attach(self,nonce='session',wallets=None):
        effect=SimpleNamespace(powers={0:(280,280),1:(500,500),9:(326,326)},ready_at={},clock=lambda:100.)
        bag=SimpleNamespace(items={(2,17):NormalItem(2220250,5,4,17)},effect_handler=effect)
        self.items=SimpleNamespace(actor=ACTOR,save_path=self.path,bag=bag,
                                   transfers=SimpleNamespace(stack_limits={}))
        return Mall(self.items,nonce,lambda event,**kw:self.events.append((event,kw)),
                    catalog=self.catalog,wallets=wallets)
    def error(self,replies):
        result=next(p for p in replies if int.from_bytes(p[4:8],'big')==0x3a6c)
        return struct.unpack_from('>i',result,12)[0]
    def test_original_goods_debit_deliver_move_and_restart(self):
        mall=self.attach();packet=request([(313,2,16000,1)])
        self.assertEqual(self.error(mall.handle_request(0x3a6b,packet)),0)
        self.assertEqual(mall.store.state.wallets['bound_points'],984000)
        self.assertEqual(sum(i.count for i in mall.store.state.items if i.template_id==150300),2)
        moved={}
        for key,item in self.items.bag.items.items():
            item=replace(item,position=31) if item.template_id==150300 else item
            moved[(item.container,item.position)]=item
        self.items.bag.items=moved;self.items.persist()
        loaded=self.attach('new-session')
        self.assertEqual(loaded.store.state.wallets['bound_points'],984000)
        self.assertEqual(self.items.bag.items[(2,31)].template_id,150300)
        self.assertEqual(self.items.bag.items[(2,17)].count,4)
        self.assertFalse(self.path.exists())
    def test_exact_retry_does_not_double_charge_but_later_order_does(self):
        mall=self.attach();packet=request([(313,1,8000,1)])
        mall.handle_request(0x3a6b,packet);mall.handle_request(0x3a6b,packet)
        self.assertEqual(mall.store.state.wallets['bound_points'],992000)
        mall.handle_request(0x3a6b,request([(313,1,8000,1)],tick=20))
        self.assertEqual(mall.store.state.wallets['bound_points'],984000)
    def test_reported_three_bags_total_price_install_and_restart(self):
        from native_bag_expansion import BagExpansion
        for commodity,tid,total,currency,capacity in ((80,9554009,14400,'points',86),
                                                     (9791,9554077,58200,'bound_points',152)):
            with self.subTest(commodity=commodity):
                self.path=Path(self.tmp.name)/f'role-{commodity}.json'
                mall=self.attach();kind=self.catalog.products[commodity]['currency_id']
                packet=request([(commodity,3,total,kind)])
                self.assertEqual(self.error(mall.handle_request(0x3a6b,packet)),0)
                bags=[i for i in mall.store.state.items if i.template_id==tid]
                self.assertEqual(len(bags),3)
                saved=mall.store.path.read_bytes()
                self.assertEqual(self.error(mall.handle_request(0x3a6b,packet)),0)
                self.assertEqual(mall.store.path.read_bytes(),saved)
                handler=BagExpansion(mall,{'level':130},'session',lambda *a,**kw:None)
                for sequence,bag in enumerate(bags,1):
                    body=struct.pack('>BBHB',1,2,bag.position,3)+struct.pack('>HHi',sequence-1,0,77)
                    inner=struct.pack('>IIIIQI',28+len(body),0x3e80,0,sequence,ACTOR,0x3e80)+body
                    self.assertEqual(struct.unpack_from('>i',handler.handle_request(0x3e80,inner)[-1],13)[0],0)
                loaded=self.attach('next-session')
                self.assertEqual(loaded.store.state.bag_slots,capacity)
                self.assertEqual({i.guid for i in loaded.store.state.installed_bags},{i.guid for i in bags})
                self.assertEqual(loaded.store.state.wallets[currency],1000000-total)
    def test_batch_rejects_unit_price_or_tampered_total_without_commit(self):
        mall=self.attach()
        for price in (4800,14399,14401):
            self.assertLess(self.error(mall.handle_request(0x3a6b,request([(80,3,price,0)]))),0)
            self.assertFalse(mall.store.path.exists())
            self.assertEqual(mall.store.state.wallets['points'],1000000)
    def test_cart_price_tampering_and_insufficient_money_never_commit(self):
        mall=self.attach(wallets={'points':0,'bound_points':8000,'score':0})
        for rows in ([(313,1,1,1)],[(313,2,16000,1)],[(313,1,8000,0)]):
            self.assertLess(self.error(mall.handle_request(0x3a6b,request(rows))),0)
            self.assertEqual(mall.store.state.wallets['bound_points'],8000)
            self.assertEqual(len(mall.store.state.items),1)
            self.assertFalse(mall.store.path.exists())
    def test_wrong_actor_rejected_and_io_failure_never_acknowledged(self):
        mall=self.attach()
        with self.assertRaises(ValueError):mall.handle_request(0x3a6b,request([(313,1,8000,1)],actor=ACTOR+1))
        before=dict(self.items.bag.items)
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk failure')):
            with self.assertRaises(OSError):mall.handle_request(0x3a6b,request([(313,1,8000,1)]))
        self.assertEqual(self.items.bag.items,before)
        self.assertEqual(mall.store.state.wallets['bound_points'],1000000)
    def test_absolute_zero_discount_and_bundle_charge_once(self):
        mall=self.attach()
        original=self.catalog.products[313]
        product=dict(original,use_discount=1,discount=0,
                     items=[{'template_id':150300,'count':1},{'template_id':2220250,'count':2}])
        with patch.dict(self.catalog.products,{313:product}):
            self.assertEqual(self.error(mall.handle_request(0x3a6b,request([(313,1,0,1)]))),0)
        self.assertEqual(mall.store.state.wallets['bound_points'],1000000)
        self.assertEqual(sum(i.count for i in self.items.bag.items.values() if i.template_id==2220250),6)
    def test_forever_limit_and_retry_absolute_personal_count(self):
        mall=self.attach();packet=request([(1,1,0,0)])
        replies=mall.handle_request(0x3a6b,packet)
        self.assertEqual(self.error(replies),0)
        self.assertEqual(int.from_bytes(replies[-1][4:8],'big'),0x3a6a)
        self.assertEqual(struct.unpack_from('>7i',replies[-1],12),(0,0,1,1,1,0,0))
        retry=mall.handle_request(0x3a6b,packet)
        self.assertEqual(retry[-1],replies[-1])
        self.assertEqual(self.error(mall.handle_request(0x3a6b,request([(1,1,0,0)],tick=20))),-68524)
    def test_wallet_sync_preserves_other_currencies_and_metadata(self):
        from money_protocol import build_money_sync
        mall=self.attach()
        original=build_money_sync(ACTOR,list(range(38)))
        packets=mall.decorate_replies(0x320,[original]);packet=next(p for p in reversed(packets) if int.from_bytes(p[4:8],'big')==0x6cd)
        self.assertEqual(struct.unpack_from('>4Q',packet,20),(0,1,1000000,1000000))
        self.assertEqual(packet[20+4*8:],original[20+4*8:])

    def test_real_weekly_gift_delivers_and_enforces_fifteen_after_restart(self):
        mall=self.attach();mall.store.wall_clock=lambda:datetime(2026,10,30,12,tzinfo=LOCAL_TIME).timestamp()
        packet=request([(10498,15,59700,0)])
        self.assertEqual(self.error(mall.handle_request(0x3a6b,packet)),0)
        self.assertEqual(mall.store.state.wallets['points'],940300)
        self.assertEqual(sum(i.count for i in mall.store.state.items if i.template_id==45110104),15)
        self.assertEqual(struct.unpack_from('>7i',mall.limits(),12),(0,0,1,10498,15,0,0))
        loaded=self.attach('new-session');loaded.store.wall_clock=mall.store.wall_clock
        before=loaded.store.path.read_bytes()
        self.assertEqual(self.error(loaded.handle_request(0x3a6b,request([(10498,1,3980,0)],tick=20))),-68524)
        self.assertEqual(loaded.store.path.read_bytes(),before)

    def test_week_rollover_exact_retry_and_new_order(self):
        mall=self.attach();mall.store.wall_clock=lambda:datetime(2026,11,1,23,59,tzinfo=LOCAL_TIME).timestamp()
        packet=request([(10498,15,59700,0)])
        mall.handle_request(0x3a6b,packet)
        mall.store.wall_clock=lambda:datetime(2026,11,2,0,0,tzinfo=LOCAL_TIME).timestamp()
        self.assertEqual(struct.unpack_from('>7i',mall.limits(),12),(0,0,1,10498,0,0,0))
        self.assertEqual(self.error(mall.handle_request(0x3a6b,packet)),0)
        self.assertEqual(mall.store.state.wallets['points'],940300)
        self.assertEqual(self.error(mall.handle_request(0x3a6b,request([(10498,1,3980,0)],tick=20))),0)
        self.assertEqual(mall.store.state.wallets['points'],936320)
        self.assertEqual(sum(i.count for i in mall.store.state.items if i.template_id==45110104),16)
        self.assertEqual(struct.unpack_from('>7i',mall.limits(),12),(0,0,1,10498,1,0,0))

    def test_periodic_bundle_duplicate_cart_rows_count_orders_not_parts(self):
        mall=self.attach();base=self.catalog.products[10498]
        product=dict(base,personal_limit_count=2,
                     items=[{'template_id':45110104,'count':1},{'template_id':2220250,'count':2}])
        with patch.dict(self.catalog.products,{10498:product}):
            self.assertEqual(self.error(mall.handle_request(0x3a6b,request([(10498,1,3980,0)]*2))),0)
            self.assertEqual(self.error(mall.handle_request(0x3a6b,request([(10498,1,3980,0)],tick=20))),-68524)
            self.assertEqual(sum(i.count for i in mall.store.state.items if i.template_id==2220250),8)
            self.assertEqual(struct.unpack_from('>7i',mall.limits(),12),(0,0,1,10498,2,0,0))

    def test_calendar_policy_and_unrecovered_weekend(self):
        at=lambda s:datetime.fromisoformat(s).replace(tzinfo=LOCAL_TIME).timestamp()
        self.assertEqual(period_suffix(1,at('2026-11-01T00:00')),'.p1.202611')
        self.assertEqual(period_suffix(2,at('2026-11-01T23:59')),'.p2.20261026')
        self.assertEqual(period_suffix(3,at('2026-10-30T00:00')),'.p3.20261030')
        mall=self.attach();product=dict(self.catalog.products[10498],personal_limit_period=5)
        with patch.dict(self.catalog.products,{10498:product}):
            self.assertLess(self.error(mall.handle_request(0x3a6b,request([(10498,1,3980,0)]))),0)
            self.assertFalse(mall.store.path.exists())

if __name__=='__main__':unittest.main()
