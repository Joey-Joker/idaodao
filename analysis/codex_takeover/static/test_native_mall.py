"""Original-catalog checkout and live bag integration, using temporary saves."""
from pathlib import Path
from types import SimpleNamespace
from dataclasses import replace
import struct,sys,tempfile,unittest
from threading import Event,Thread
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
    def attach(self,nonce='session',wallets=None,ordinary_history=True):
        effect=SimpleNamespace(powers={0:(280,280),1:(500,500),9:(326,326)},ready_at={},clock=lambda:100.)
        bag=SimpleNamespace(items={(2,17):NormalItem(2220250,5,4,17)},effect_handler=effect)
        self.items=SimpleNamespace(actor=ACTOR,save_path=self.path,bag=bag,
                                   transfers=SimpleNamespace(stack_limits={}))
        mall=Mall(self.items,nonce,lambda event,**kw:self.events.append((event,kw)),
                  catalog=self.catalog,wallets=wallets)
        # 本组保留普通洗颜丸交易回归；角色此前已用首购，物品已移走。
        # 新首购用例传ordinary_history=False，单独验证全新角色及迁移。
        if ordinary_history:
            mall.store.state.receipts.setdefault('ordinary-fixture-prior-313',dict(product_id='c313.0',
                template_id=150300,quantity=1,pack_count=1,currency='bound_points',unit_price=0,flags=1,purchase_limit=None))
        return mall
    def error(self,replies):
        result=next(p for p in replies if int.from_bytes(p[4:8],'big')==0x3a6c)
        return struct.unpack_from('>i',result,12)[0]

    def test_active_pet_service_books_can_be_bought_and_expired_listings_keep_balances(self):
        from native_system_chat import build_system_chat

        mall = self.attach(wallets={'points': 100000, 'bound_points': 100000, 'score': 0})
        stamp = 1795120000
        mall.store.wall_clock = lambda: stamp
        mall.persist()
        saved = mall.store.path.read_bytes()
        books = {30106009, 30106010}
        listings = [row for row in self.catalog.products.values()
                    if any(item['template_id'] in books for item in row['items'])]
        shop_listings = {256, 299}
        mail_listings = {370, 371}
        self.assertEqual(len(listings), 32)
        self.assertTrue(shop_listings | mail_listings <= {row['id'] for row in listings})
        expired_notice = build_system_chat('该商品售卖期已结束。', server_time=stamp)
        for tick, row in enumerate(listings, 30):
            if row['id'] in shop_listings | mail_listings:
                continue
            with self.subTest(listing=row['id']):
                replies = mall.handle_request(0x3a6b, request(
                    [(row['id'], 1, row['price'], row['currency_id'])], tick=tick))
                self.assertEqual(self.error(replies), -68520)
                self.assertIn(expired_notice, replies)
                self.assertEqual(mall.store.path.read_bytes(), saved)
        for tick, (listing, currency, price) in enumerate(
                ((256, 0, 6800), (299, 1, 6800), (370, 0, 25800), (371, 1, 25800)), 101):
            replies = mall.handle_request(0x3a6b, request([(listing, 1, price, currency)], tick=tick))
            self.assertEqual(self.error(replies), 0)
        self.assertEqual(mall.store.state.wallets['points'], 67400)
        self.assertEqual(mall.store.state.wallets['bound_points'], 67400)
        self.assertEqual(sum(item.count for item in mall.store.state.items if item.template_id == 30106010), 2)
        self.assertEqual(sum(item.count for item in mall.store.state.items if item.template_id == 30106009), 2)

    def test_special_offer_gifts_reject_new_charges_and_preserve_paid_receipt(self):
        # 保留旧方法名供既有runner调用；授权后两款可新购，已付回执仍跳过报价。
        mall = self.attach(wallets={'points': 100000, 'bound_points': 100000, 'score': 0})
        now = 1795120000
        mall.store.wall_clock = lambda: now
        lines = ((9684, 1, 660, 1), (10631, 1, 980, 0))
        old = request([lines[0]], tick=101)
        self.assertEqual(self.error(mall.handle_request(0x3a6b, old)), 0)
        paid = mall.store.path.read_bytes()
        self.assertEqual(mall.store.state.wallets['bound_points'], 99340)
        with patch.object(self.catalog, 'quote', side_effect=AssertionError('paid replay must not requote')):
            self.assertEqual(self.error(mall.handle_request(0x3a6b, old)), 0)
        self.assertFalse(self.events[-1][1]['new_commit'])
        self.assertEqual(mall.store.path.read_bytes(), paid)
        orders = [old]
        for tick, cart in enumerate(([lines[0]], [lines[1]], [(256,1,6800,0), lines[1]]), 102):
            packet = request(cart, tick=tick)
            self.assertEqual(self.error(mall.handle_request(0x3a6b, packet)), 0)
            self.assertTrue(self.events[-1][1]['new_commit'])
            orders.append(packet)
        paid = mall.store.path.read_bytes()
        with patch.object(self.catalog, 'quote', side_effect=AssertionError('paid replay must not requote')):
            for packet in orders:
                self.assertEqual(self.error(mall.handle_request(0x3a6b, packet)), 0)
                self.assertFalse(self.events[-1][1]['new_commit'])
                self.assertEqual(mall.store.path.read_bytes(), paid)
        self.assertEqual(mall.store.state.wallets, dict(points=91240, bound_points=98680, score=0))
        self.assertCountEqual([(i.template_id, i.count, i.flags) for i in mall.store.state.items
                               if i.template_id in (2491252, 2491253)],
                              [(2491252, 2, 1), (2491253, 2, 1)])

    def test_partner_training_books_purchase_and_replay(self):
        from native_mall_catalog import PARTNER_TRAINING_BOOK
        mall = self.attach(wallets={'points': 100000, 'bound_points': 100000, 'score': 0})
        mall.store.wall_clock = lambda: 1795120000
        orders = [(10785, 1, 1000, 1), (10784, 1, 500, 1), (10254, 1, 500, 1), (10390, 1, 500, 1)]
        for tick, order in enumerate(orders, 89):
            paid = request([order], tick=tick)
            self.assertEqual(self.error(mall.handle_request(0x3a6b, paid)), 0)
            saved = mall.store.path.read_bytes()
            self.assertEqual(self.error(mall.handle_request(0x3a6b, paid)), 0)
            self.assertEqual(mall.store.path.read_bytes(), saved)
        self.assertEqual(mall.store.state.wallets['points'], 100000)
        self.assertEqual(mall.store.state.wallets['bound_points'], 97500)
        self.assertEqual(sum(item.count for item in mall.store.state.items
                             if item.template_id == PARTNER_TRAINING_BOOK), 5)

    def test_house_goods_pending_consumer_never_debits_or_reorders_committed_receipt(self):
        from native_mall_catalog import HOUSE_BUILD_ITEM_PURCHASE_NOTICE, HOUSE_BUILD_ITEM_UNAVAILABLE
        from native_system_chat import build_system_chat

        mall = self.attach(wallets={'points': 100000, 'bound_points': 100000, 'score': 0})
        now = 1795120000
        mall.store.wall_clock = lambda: now
        pack_orders = [(4861, 1, 480, 0), (4862, 3, 1440, 0), (4863, 1, 480, 1), (4864, 1, 480, 1)]
        materials = [(499, 1, 5800, 0), (500, 1, 5800, 1), (501, 1, 8800, 0), (502, 1, 8800, 1)]
        paid_pack = request(pack_orders, tick=101)
        paid_material = request([materials[1]], tick=102)
        self.assertEqual(self.error(mall.handle_request(0x3a6b, paid_pack)), 0)
        with patch('native_mall_catalog.PENDING_HOUSE_BUILD_ITEMS', frozenset()):
            self.assertEqual(self.error(mall.handle_request(0x3a6b, paid_material)), 0)
        saved = mall.store.path.read_bytes()
        for paid in (paid_pack, paid_material):
            self.assertEqual(self.error(mall.handle_request(0x3a6b, paid)), 0)
        carts = [[line] for line in materials] + [[(428, 1, 3000, 1), materials[1]]]
        for tick, cart in enumerate(carts, 103):
            replies = mall.handle_request(0x3a6b, request(cart, tick=tick))
            self.assertEqual(self.error(replies), -68520)
            self.assertIn(build_system_chat(HOUSE_BUILD_ITEM_PURCHASE_NOTICE, server_time=now), replies)
            self.assertEqual(self.events[-1][1]['reason'], HOUSE_BUILD_ITEM_UNAVAILABLE)
            self.assertEqual(mall.store.path.read_bytes(), saved)
        self.assertEqual(mall.store.state.wallets['points'], 98080)
        self.assertEqual(mall.store.state.wallets['bound_points'], 93240)
        self.assertEqual({item.template_id: item.count for item in mall.store.state.items},
                         {2220250: 4, 2490610: 1, 2490611: 3, 2490612: 1, 2490613: 1, 575003: 1})

    def test_legacy_blueprint_orders_charge_original_prices_and_deliver_original_binding(self):
        mall = self.attach(wallets={'points': 150000, 'bound_points': 150000, 'score': 0})
        mall.store.wall_clock = lambda: 1795120000
        products = (
            (572003, 451, 428, 3000), (572004, 1390, 1391, 5000),
            (571003, 452, 429, 8000), (571004, 1388, 1389, 12000),
            (570003, 453, 430, 40000), (570005, 1358, 1359, 40000),
        )
        orders = [(sku, 1, price, currency) for _, points, bound, price in products
                  for currency, sku in enumerate((points, bound))]
        for tick, line in enumerate(orders, 201):
            packet = request([line], tick=tick)
            self.assertEqual(self.error(mall.handle_request(0x3a6b, packet)), 0)
            saved = mall.store.path.read_bytes()
            self.assertEqual(self.error(mall.handle_request(0x3a6b, packet)), 0)
            self.assertEqual(mall.store.path.read_bytes(), saved)
        reloaded = PurchaseStore(mall.store.path, ACTOR, mall.store.policies)
        self.assertEqual(reloaded.state.wallets['points'], 42000)
        self.assertEqual(reloaded.state.wallets['bound_points'], 42000)
        templates = {template for template, *_ in products}
        self.assertCountEqual([(item.template_id, item.flags, item.count) for item in reloaded.state.items
                               if item.template_id in templates],
                              [(template, flag, 1) for template in templates for flag in (0, 1)])

    def test_paint_lottery_checkout_preserves_paid_tickets_and_blocks_further_debits(self):
        from copy import deepcopy

        mall = self.attach(wallets={'points':1000000, 'bound_points':10000, 'score':0})
        stamp = 1795120000
        mall.store.wall_clock = lambda: stamp
        ticket = (10508, 1, 980, 0)
        box = (10506, 1, 1280, 0)
        historical = request([ticket, box], tick=101)
        self.assertEqual(self.error(mall.handle_request(0x3a6b, historical)), 0)
        paid = mall.store.path.read_bytes()
        with patch.object(self.catalog, 'quote', side_effect=AssertionError('paid replay must not requote')):
            self.assertEqual(self.error(mall.handle_request(0x3a6b, historical)), 0)
        self.assertFalse(self.events[-1][1]['new_commit'])
        self.assertEqual(mall.store.path.read_bytes(), paid)
        orders = [historical]
        for tick, cart in ((102, [ticket]), (103, [box]), (104, [(256,1,6800,0), box])):
            packet = request(cart, tick=tick)
            self.assertEqual(self.error(mall.handle_request(0x3a6b, packet)), 0)
            self.assertTrue(self.events[-1][1]['new_commit'])
            orders.append(packet)
        boundary = request([(10508,13,12740,0), (10506,597,764160,0)], tick=105)
        self.assertEqual(self.error(mall.handle_request(0x3a6b, boundary)), 0)
        self.assertTrue(self.events[-1][1]['new_commit'])
        orders.append(boundary)
        self.assertEqual({product: mall.personal_counts()[product] for product in (10508, 10506)},
                         {10508: 15, 10506: 600})
        self.assertEqual(mall.store.state.wallets, dict(points=210500, bound_points=10000, score=0))
        self.assertCountEqual([(i.template_id, i.count, i.flags) for i in mall.store.state.items
                               if i.template_id in (3000511, 1001913)],
                              [(3000511, 615, 0), (1001913, 600, 0)])
        self.assertEqual(sum(i.count for i in mall.store.state.items if i.template_id == 30106010), 1)
        state, paid = deepcopy(mall.store.state), mall.store.path.read_bytes()
        bag = dict(mall.items.bag.items)
        with patch.object(mall.store, 'purchase_cart', wraps=mall.store.purchase_cart) as commit:
            for tick, cart in ((106, [ticket]), (107, [box]),
                               (108, [(256,1,6800,0), box]),
                               (109, [ticket, (256,1,6800,0)])):
                with self.subTest(tick=tick):
                    self.assertEqual(self.error(mall.handle_request(0x3a6b, request(cart, tick=tick))), -68524)
                    self.assertEqual(self.events[-1][1]['reason'], 'Purchase limit exceeded')
                    self.assertFalse(self.events[-1][1]['new_commit'])
                    self.assertEqual(mall.store.state, state)
                    self.assertEqual(mall.items.bag.items, bag)
                    self.assertEqual(mall.store.path.read_bytes(), paid)
            commit.assert_not_called()
        with patch.object(self.catalog, 'quote', side_effect=AssertionError('limit replay must not requote')):
            for packet in orders:
                self.assertEqual(self.error(mall.handle_request(0x3a6b, packet)), 0)
                self.assertFalse(self.events[-1][1]['new_commit'])
        self.assertEqual(mall.store.state, state)
        self.assertEqual(mall.store.path.read_bytes(), paid)
        cold = self.attach()
        cold.store.wall_clock = lambda: stamp
        state.items.sort(key=lambda item: (item.container, item.position))
        self.assertEqual(cold.store.state, state)
        with patch.object(self.catalog, 'quote', side_effect=AssertionError('cold replay must not requote')):
            for packet in orders:
                self.assertEqual(self.error(cold.handle_request(0x3a6b, packet)), 0)
                self.assertFalse(self.events[-1][1]['new_commit'])
        self.assertEqual(cold.store.state, state)
        self.assertEqual(cold.store.path.read_bytes(), paid)
        self.assertEqual(PurchaseStore(cold.store.path, ACTOR, cold.store.policies).state, state)

    def test_makeup_ink_purchases_both_currencies_without_recharging(self):
        from housing_legacy_dresser import INK

        mall = self.attach(wallets={'points': 10000, 'bound_points': 10000, 'score': 0})
        stamp = 1795120000
        mall.store.wall_clock = lambda: stamp
        regular = (1361, 1, 100, 0)
        bound = (1362, 3, 300, 1)
        checkout = request([regular, bound], tick=101)
        self.assertEqual(self.error(mall.handle_request(0x3a6b, checkout)), 0)
        saved = mall.store.path.read_bytes()
        self.assertEqual(self.error(mall.handle_request(0x3a6b, checkout)), 0)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        replies = mall.handle_request(0x3a6b, request([(1362, 3, 100, 1)], tick=102))
        self.assertEqual(self.error(replies), -68520)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        self.assertEqual(mall.store.state.wallets['points'], 9900)
        self.assertEqual(mall.store.state.wallets['bound_points'], 9700)
        ink = [item for item in mall.store.state.items if item.template_id == INK]
        self.assertEqual(sorted((item.flags, item.count) for item in ink), [(0, 1), (1, 3)])

    def test_zanhua_checkout_preserves_historical_order_and_held_box(self):
        mall = self.attach(wallets={'points':10000, 'bound_points':10000, 'score':0})
        stamp = 1795120000
        mall.store.wall_clock = lambda: stamp
        order = [(9388,1,600,0)]
        historical = request(order, tick=101)
        self.assertEqual(self.error(mall.handle_request(0x3a6b, historical)), 0)
        paid = mall.store.path.read_bytes()
        with patch.object(self.catalog, 'quote', side_effect=AssertionError('paid replay must not requote')):
            self.assertEqual(self.error(mall.handle_request(0x3a6b, historical)), 0)
        self.assertFalse(self.events[-1][1]['new_commit'])
        self.assertEqual(mall.store.path.read_bytes(), paid)
        orders = [historical]
        for tick, cart in ((102, order), (103, [(256,1,6800,0), *order])):
            packet = request(cart, tick=tick)
            self.assertEqual(self.error(mall.handle_request(0x3a6b, packet)), 0)
            self.assertTrue(self.events[-1][1]['new_commit'])
            orders.append(packet)
        paid = mall.store.path.read_bytes()
        replies = mall.handle_request(0x3a6b, request([(24155,1,480,0)],tick=104))
        self.assertEqual(self.error(replies), -68520)
        self.assertEqual(self.events[-1][1]['reason'], 'sale_ended')
        self.assertEqual(mall.store.path.read_bytes(), paid)
        with patch.object(self.catalog, 'quote', side_effect=AssertionError('paid replay must not requote')):
            for packet in orders:
                self.assertEqual(self.error(mall.handle_request(0x3a6b, packet)), 0)
                self.assertFalse(self.events[-1][1]['new_commit'])
                self.assertEqual(mall.store.path.read_bytes(), paid)
        self.assertEqual(mall.store.state.wallets, dict(points=1400, bound_points=10000, score=0))
        self.assertEqual(sum(i.count for i in mall.store.state.items if i.template_id == 1801419), 3)
        self.assertTrue(all(i.flags == 1 for i in mall.store.state.items if i.template_id == 1801419))

    def test_draw_ticket_checkout_checks_original_window_and_keeps_balance(self):
        from mall_sale_time import DRAW_TICKET_NOTICE
        from native_system_chat import build_system_chat

        mall = self.attach()
        mall.persist()
        saved = mall.store.path.read_bytes()
        start = int(datetime(2026,10,23,tzinfo=LOCAL_TIME).timestamp())
        end = int(datetime(2026,11,3,23,59,59,tzinfo=LOCAL_TIME).timestamp())
        stamp = [start-1]
        mall.store.wall_clock = lambda: stamp[0]
        for seq, moment, notice in (
            (20,start-1,'该商品尚未开始售卖。'),
            (21,start,DRAW_TICKET_NOTICE),
            (22,end,DRAW_TICKET_NOTICE),
            (23,end+1,'该商品售卖期已结束。'),
        ):
            stamp[0] = moment
            for product in (11614,11615,11616):
                with self.subTest(product=product, stamp=moment):
                    packets = mall.handle_request(0x3a6b,request([(product,1,600,0)],tick=seq))
                    self.assertEqual(self.error(packets),-68520)
                    self.assertIn(build_system_chat(notice,server_time=moment),packets)
                    self.assertEqual(mall.store.path.read_bytes(),saved)
        packets = mall.handle_request(0x3a6b,request([(312,1,8000,0),(11491,1,500,0)],tick=24))
        self.assertEqual(self.error(packets),-68520)
        self.assertIn(build_system_chat(DRAW_TICKET_NOTICE,server_time=stamp[0]),packets)
        self.assertEqual(mall.store.path.read_bytes(),saved)
        self.assertEqual(mall.store.state.wallets['points'],1000000)
        self.assertFalse(any(item.template_id in (1002385,1002722,1002723,1002724)
                             for item in mall.store.state.items))

    def test_wenxin_pack_checkout_requires_level_92(self):
        from native_system_chat import build_system_chat
        mall=self.attach()
        mall.role={'level':91,'model':'00000000'}
        now=int(mall.store.wall_clock())
        mall.store.wall_clock=lambda:now
        orders=[(24001,1,980,0),(24002,1,980,1)]
        for order in orders:
            with self.subTest(product=order[0]):
                replies=mall.handle_request(0x3a6b,request([order]))
                self.assertEqual(self.error(replies),-68520)
                self.assertIn(build_system_chat('92级以上才能购买',server_time=now),replies)
        self.assertFalse(mall.store.path.exists())
        mall.role['level']=92
        packet=request(orders)
        self.assertEqual(self.error(mall.handle_request(0x3a6b,packet)),0)
        self.assertEqual(mall.store.state.wallets,{'points':999020,'bound_points':999020,'score':1000000})
        self.assertEqual({i.template_id:(i.count,i.flags) for i in mall.store.state.items if i.template_id!=2220250},
                         {33350021:(1,1),33350022:(1,1),1000929:(2,1)})
        saved=mall.store.path.read_bytes()
        self.assertEqual(self.error(mall.handle_request(0x3a6b,packet)),0)
        self.assertEqual(mall.store.path.read_bytes(),saved)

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
    def test_concurrent_exact_retry_checks_receipt_before_requoting(self):
        mall=self.attach();packet=request([(313,1,8000,1)])
        quote_entered=Event();release_quote=Event();second_lock_requested=Event()
        original_quote=mall.catalog.quote
        from native_purchase_store import transaction_lock as store_transaction_lock
        quote_calls=0;lock_calls=0;results=[];failures=[]
        def quote(*args,**kwargs):
            nonlocal quote_calls
            quote_calls+=1
            if quote_calls==1:
                quote_entered.set()
                if not release_quote.wait(5):raise TimeoutError('timed out waiting to release first checkout quote')
            return original_quote(*args,**kwargs)
        def transaction_lock_for_store(store):
            nonlocal lock_calls
            lock_calls+=1
            if lock_calls==2:second_lock_requested.set()
            return store_transaction_lock(store)
        def checkout():
            try:results.append(mall.handle_request(0x3a6b,packet))
            except Exception as exc:failures.append(exc)
        with patch.object(mall.catalog,'quote',side_effect=quote), \
             patch('native_mall.transaction_lock',side_effect=transaction_lock_for_store):
            first=Thread(target=checkout);second=None;first.start()
            try:
                self.assertTrue(quote_entered.wait(5),'first checkout did not reach quote')
                second=Thread(target=checkout);second.start()
                self.assertTrue(second_lock_requested.wait(5),'second checkout did not reach transaction lock')
            finally:
                release_quote.set()
                first.join(5)
                if second is not None:second.join(5)
        self.assertFalse(first.is_alive());self.assertFalse(second.is_alive())
        self.assertEqual(failures,[])
        self.assertEqual(len(results),2)
        self.assertEqual([self.error(reply) for reply in results],[0,0])
        self.assertEqual([fields['new_commit'] for event,fields in self.events if event=='mall_purchase'],[True,False])
        self.assertEqual(quote_calls,1)
        self.assertEqual(mall.store.state.wallets['bound_points'],992000)
        self.assertEqual(sum(item.count for item in mall.store.state.items if item.template_id==150300),1)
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
            failed=mall.handle_request(0x3a6b,request([(313,1,8000,1)]))
        self.assertEqual(self.error(failed),-68520)
        self.assertEqual([int.from_bytes(p[4:8],'big')for p in failed],[0x3a6c])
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
        limits=next(p for p in replies if int.from_bytes(p[4:8],'big')==0x3a6a)
        result=next(p for p in replies if int.from_bytes(p[4:8],'big')==0x3a6c)
        self.assertGreater(replies.index(limits),replies.index(result))
        self.assertEqual(struct.unpack_from('>7i',limits,12),(0,0,1,1,1,0,0))
        retry=mall.handle_request(0x3a6b,packet)
        self.assertEqual(next(p for p in retry if int.from_bytes(p[4:8],'big')==0x3a6a),limits)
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
