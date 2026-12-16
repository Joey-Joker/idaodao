"""Replay both original portable Wenxin exchanges and all selected outputs."""
import copy
from datetime import datetime
import json
import struct
import unittest
from unittest.mock import patch

from mall_period_policy import LOCAL_TIME
from native_gifts import Gifts
from native_items import NormalItem
from native_market import WENXIN_EXCHANGE_CATALOG,WENXIN_MONTHLY
from native_purchase_store import PurchaseStore
from static.mall.emulate_empty_actor import CPU
from test_career_session_integration import CareerSessionTests as SessionFixture
import test_native_market as fixture
from test_native_select_gifts import request as use_item


class WenxinExchangeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.MarketTests.setUpClass()

    def setUp(self):
        self.case=fixture.MarketTests()
        self.case.setUp();self.addCleanup(self.case.tearDown)
        self.mall=self.case.mall;self.market=self.case.market;self.store=self.mall.store
        self.market.role={'level':200}
        self.now=datetime(2026,11,19,12,tzinfo=LOCAL_TIME).timestamp()
        self.store.wall_clock=lambda:self.now
        self.clock=100.
        self.gifts=Gifts(self.mall,dict(level=200),self.market.nonce,lambda *a,**k:None,clock=lambda:self.clock)

    def test_original_portable_shop_packets_and_rows(self):
        source=json.loads(WENXIN_EXCHANGE_CATALOG.read_bytes())
        packets=self.case.open(4411,4424)
        grouped,limits=packets
        self.assertEqual((grouped[12],limits[12]),(9,7))
        self.assertEqual(struct.unpack_from('>Bii',grouped,12),(9,0,2))
        cpu=CPU(grouped[13:]);self.assertEqual(cpu.run(0x3a64540),(0,len(grouped)-13))
        offset=21
        for shop,count in ((4411,24),(4424,10)):
            self.assertEqual(struct.unpack_from('>QIi',grouped,offset),(0,shop,0))
            self.assertEqual(struct.unpack_from('>I',grouped,offset+30),(count,))
            stocks=self.market.stocks(shop)
            self.assertEqual([stock.shelf_id for stock in stocks],source['shops'][str(shop)]['shelf_ids'])
            for stock in stocks:
                row=source['shelves'][str(stock.shelf_id)]
                self.assertEqual(stock.price,(row['costs'][0]['cost_param1'],0,0))
            offset+=34+42*count
        self.assertEqual(offset,len(grouped))
        self.assertEqual(set(WENXIN_MONTHLY),{r['shelf_id'] for r in self.market.limit_rows()
                                              if r['shelf_id'] in WENXIN_MONTHLY and r['bought']==0})
        for shop in (4411,4424):
            packet=self.market.handle_request(0x37de,fixture.req(1,0,shop))[0]
            self.assertEqual((fixture.op(packet),packet[12]),(0x37dd,1))
            self.assertEqual(struct.unpack_from('>QIi',packet,13),(0,shop,0))

    def test_all_27_choice_shelves_pay_correct_ink_and_all_81_choices_use(self):
        self.case.open(4411,4424)
        base=copy.deepcopy(self.store.state);wallet=dict(base.wallets)
        rows=[(shop,shelf) for shop in (4411,4424) for shelf in self.market.catalog['shops'][str(shop)]['shelf_ids']
              if str(self.market.catalog['shelves'][str(shelf)]['item_id']) in self.gifts.catalog['items']]
        self.assertEqual(len(rows),27)
        for shop,shelf in rows:
            row=self.market.catalog['shelves'][str(shelf)]
            offer=self.market.offers[shelf]
            token,=row['costs'][0]['cost_param2']
            self.assertEqual(offer.currency,f'item.{token}')
            for index,choice in enumerate(self.gifts.catalog['items'][str(offer.template_id)]['choices']):
                with self.subTest(shelf=shelf,selection=index):
                    state=copy.deepcopy(base)
                    state.items=[NormalItem(token,state.next_guid,offer.unit_price+1,0,flags=int(token!=33350031))]
                    state.next_guid+=1
                    self.store._commit(state);self.mall._restore()
                    seq=shelf*10+index
                    self.market.role['level']=row['minimum_level']-1
                    before=self.store.path.read_bytes()
                    self.assertLess(fixture.error(self.case.buy(shop,shelf,sequence=seq)),0)
                    self.assertEqual(self.store.path.read_bytes(),before)
                    self.market.role['level']=self.gifts.role['level']=row['minimum_level']
                    self.assertEqual(fixture.error(self.case.buy(shop,shelf,sequence=seq)),0)
                    box=next(item for item in self.store.state.items if item.template_id==offer.template_id)
                    self.assertEqual((box.count,box.flags),(1,1))
                    self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id==token),1)
                    self.clock+=1
                    packets=self.gifts.handle_request(0x3e80,use_item(tick=seq,slot=box.position,indices=(index,)))
                    self.assertEqual(struct.unpack_from('>i',packets[-1],13),(0,))
                    grant,=choice['grants']
                    award=next(i for i in self.store.state.items if i.template_id==grant['template_id'])
                    self.assertEqual((award.count,award.flags),(1,int(grant['bound'])))
                    self.assertEqual(award.flags,int(token==33350032))
                    self.assertNotIn(box,self.store.state.items)
                    self.assertEqual(self.store.state.wallets,wallet)

    def test_monthly_caps_level_and_failed_orders_keep_materials(self):
        self.case.open(4411,4424)
        cap_now=datetime(2026,11,30,23,59,59,tzinfo=LOCAL_TIME)
        self.now=cap_now.timestamp()
        state=copy.deepcopy(self.store.state)
        state.items=[NormalItem(33350032,state.next_guid,9500,0,flags=1)]
        state.next_guid+=1
        self.store._commit(state);self.mall._restore()
        self.market.role['level']=134
        saved=self.store.path.read_bytes()
        self.assertLess(fixture.error(self.case.buy(4411,201160)),0)
        self.assertLess(fixture.error(self.case.buy(4424,201158)),0)
        self.assertLess(fixture.error(self.case.buy(4411,201105)),0)
        self.assertEqual(self.store.path.read_bytes(),saved)
        self.market.role['level']=135
        self.assertEqual(fixture.error(self.case.buy(4411,201160)),0)
        self.assertEqual(fixture.error(self.case.buy(4411,201161,20,sequence=3)),0)
        bought={r['shelf_id']:r for r in self.market.limit_rows()}
        boundary=datetime(2026,12,1,0,1,tzinfo=LOCAL_TIME).timestamp()
        self.assertEqual((bought[201160]['bought'],bought[201161]['bought'],bought[201161]['refresh']),(1,20,boundary))
        saved=self.store.path.read_bytes()
        self.assertEqual(fixture.error(self.case.buy(4411,201161,20,sequence=3)),0)
        self.assertLess(fixture.error(self.case.buy(4411,201161,1,sequence=4)),0)
        self.now=boundary-1
        self.assertLess(fixture.error(self.case.buy(4411,201160,1,sequence=5)),0)
        self.assertEqual(self.store.path.read_bytes(),saved)
        self.now=boundary
        with patch.object(self.store,'_commit',side_effect=OSError('full disk')):
            with self.assertRaisesRegex(OSError,'full disk'):self.case.buy(4411,201160,1,sequence=6)
        self.assertEqual(self.store.path.read_bytes(),saved)
        self.assertEqual(fixture.error(self.case.buy(4411,201160,1,sequence=6)),0)
        self.assertEqual(next(item.count for item in self.store.state.items if item.template_id==33350032),1700)
        reloaded=PurchaseStore(self.store.path,self.store.actor,self.store.policies)
        self.assertEqual(reloaded.state.receipts,self.store.state.receipts)

    def test_actual_role_draw_ink_exchange_choose_and_reload(self):
        from native_fitting_lottery import BOUND_WENXIN_WEIGHTS
        from native_role_store import save_roles
        case=SessionFixture();case.setUp();self.addCleanup(case.tearDown)
        role=dict(case.session.roles.roles[0],career=5,level=161)
        save_roles(case.root/'offline_roles.json',[role])
        session=case.fresh();case.login(session);case.select(session,role)
        actor=role['actor_id'];mall=session.active[2];store=mall.store
        now=datetime(2026,11,18,14,tzinfo=LOCAL_TIME).timestamp()
        store.wall_clock=lambda:now;session.fitting_lottery.clock=lambda:now
        session.fitting_lottery.randbelow=lambda limit:BOUND_WENXIN_WEIGHTS[0]
        free=[p for p in range(store.state.bag_slots) if (2,p) not in mall.items.bag.items]
        state=copy.deepcopy(store.state)
        state.items.extend([NormalItem(33350022,state.next_guid,20,free[0],flags=1),
                            NormalItem(33350031,state.next_guid+1,40,free[1])])
        state.next_guid+=2
        store._commit(state);mall._restore()
        wallet=dict(store.state.wallets)

        for tick in range(1,5):
            raw=struct.pack('>IIQQIiii',40,0x68b2,tick,actor,0x68b2,21,42,0)
            reply=next(p for p in session.handle_request(0x68b2,raw) if fixture.op(p)==0x68b3)
            self.assertEqual(struct.unpack_from('>5i',reply,12),(0,21,42,0,5))
        self.assertEqual(sum(i.count for i in store.state.items if i.template_id==33350032),100)
        self.assertTrue(session.handle_request(0x37de,fixture.group([4411,4424],actor=actor)))
        for shop,shelf,quantity,tick in ((4411,201159,1,10),(4424,51010,40,11),(4424,51003,1,12)):
            body=struct.pack('>BQIiI',2,0,shop,shelf,quantity)
            raw=struct.pack('>IIQQI',28+len(body),0x37de,tick,actor,0x37de)+body
            replies=session.handle_request(0x37de,raw)
            self.assertEqual(fixture.error(replies),0)
        for index,(box_tid,selected,target,bound) in enumerate(((33360014,1,33350204,1),(33360004,2,33350304,0)),13):
            box=next(item for item in store.state.items if item.template_id==box_tid)
            reply=session.handle_request(0x3e80,use_item(tick=index,actor=actor,slot=box.position,indices=(selected,)))
            self.assertEqual(struct.unpack_from('>i',reply[-1],13),(0,))
            self.assertTrue(any((i.template_id,i.count,i.flags)==(target,1,bound) for i in store.state.items))
        self.assertEqual(store.state.wallets,wallet)
        self.assertFalse(any(i.template_id in (33350033,33350022,33350031) for i in store.state.items))
        self.assertEqual(sum(i.count for i in store.state.items if i.template_id==33350032),20)
        restored=case.fresh();case.login(restored);case.select(restored,role)
        self.assertEqual(restored.active[2].store.state.items,sorted(store.state.items,key=lambda i:i.position))
