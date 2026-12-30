"""Original market group packets, fixed prices and atomic material exchange."""
from pathlib import Path
from dataclasses import replace,asdict
import copy,json,struct,sys,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_market import Market
from market_protocol import decode_group_request,build_group_response
from npc_protocol import NpcShopStock,build_npc_shop_open_response
from native_items import NormalItem,EquipmentItem
from native_purchase_store import Offer,PurchaseError
from test_npc_shops import ShopTests,OWNER,req

def group(shops,sequence=1,actor=OWNER):
    body=struct.pack('>Bi',9,len(shops))+b''.join(struct.pack('>I',s) for s in shops)
    return struct.pack('>IIQQI',28+len(body),0x37de,sequence,actor,0x37de)+body
def op(p):return int.from_bytes(p[4:8],'big')
def error(packets):return int.from_bytes(next(p for p in reversed(packets)if op(p)==0x37dd and p[12]==2)[-4:],'big',signed=True)

class MarketTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ShopTests.setUpClass()
        cls.catalog=json.loads((Path(__file__).parent/'market/market_catalog.json').read_text(encoding='utf-8'))
    def setUp(self):
        self.base=ShopTests();self.base.setUp();self.mall=self.base.mall;self.events=[]
        self.market=Market(self.mall,'market-test',lambda k,**kw:self.events.append((k,kw)),catalog=self.catalog)
    def tearDown(self):self.base.tearDown()
    def open(self,*shops):return self.market.handle_request(0x37de,group(shops))
    def buy(self,shop,shelf,count=1,sequence=2):return self.market.handle_request(0x37de,req(2,0,shop,shelf,count,sequence=sequence))
    def save_bag(self,items):
        state=self.mall.store.state
        self.mall.store.commit_inventory(items,state.powers,state.ready_at,equipped=state.equipped)
        self.mall._restore()
    def test_actual_group_queries_reply_and_contain_each_child(self):
        request=bytes.fromhex('00000029000037de000000000000067900010000034fa033000037de090000000200000fd900000fee')
        self.assertEqual(decode_group_request(request,OWNER),[4057,4078])
        packets=self.market.handle_request(0x37de,request);packet=packets[-1]
        self.assertEqual([op(p) for p in packets],[0x37dd])
        self.assertEqual(struct.unpack_from('>Bii',packet,12),(9,0,2))
        offset=21;seen=[]
        for _ in range(2):
            npc,shop,err,dynamic,refresh,kind,type_count,next_buy,count=struct.unpack_from('>QIiBIBiiI',packet,offset)
            self.assertEqual((npc,err),(0,0));self.assertGreater(count,0);seen.append(shop)
            offset+=34+count*42
        self.assertEqual(offset,len(packet));self.assertEqual(seen,[4057,4078])
        self.assertEqual(int.from_bytes(packet[:4],'big'),len(packet))
    def test_original_identity_bow_shelf_visible_and_buyable_without_fake_dynamic_rod(self):
        self.open(4190)
        for shop,shelf,tid,currency,cost in((4190,10253,4021001,'bound_silver',10000),):
            self.assertIn(shelf,[s.shelf_id for s in self.market.stocks(shop)])
            before=self.mall.store.state.wallets[currency]
            self.assertEqual(error(self.buy(shop,shelf,sequence=shelf)),0)
            self.assertEqual(self.mall.store.state.wallets[currency],before-cost)
            item=next(i for i in self.mall.store.state.items if i.template_id==tid)
            self.assertIs(type(item),EquipmentItem);self.assertEqual(item.use_count,0)
        self.assertIsNone(self.catalog['shelves']['10253']['item_name'])
        self.assertEqual(self.market.catalog['shelves']['10253']['item_name'],'普通猎弓')
        # Its rod shelf belongs to an original weighted dynamic shop, whose
        # refresh rules are still unavailable; recovering its name is no stock.
        self.assertFalse(self.market.allowed_shop(4137));self.assertEqual(self.market.stocks(4137),[])
        self.open(4042)
        self.assertTrue(self.market.allowed_shop(4042))
        self.assertIn(4022,[s.shelf_id for s in self.market.stocks(4042)])
        before=self.mall.store.state.wallets['silver']
        self.assertEqual(error(self.buy(4042,4022,sequence=10618)),0)
        self.assertEqual(self.mall.store.state.wallets['silver'],before-5000)
        self.assertIs(type(next(i for i in self.mall.store.state.items if i.template_id==4024004)),EquipmentItem)
    def test_group_wire_reuses_exact_native_child_and_bounds(self):
        stocks=[NpcShopStock(18001,price=(1,0,0),original_price=(1,0,0))]
        single=build_npc_shop_open_response(0,4057,stocks,error=0,allow_global=True)
        grouped=build_group_response([(4057,stocks,0)])
        self.assertEqual(grouped[21:],single[13:])
        for malformed in (group([4057])[:-1],group([4057,4057]),group([0]),group(list(range(1,7))),group([4057],actor=OWNER+1)):
            with self.subTest(packet=malformed.hex()),self.assertRaises(ValueError):decode_group_request(malformed,OWNER)
    def test_tiankui_shelves_display_without_quote_or_money_feedback(self):
        now=[100.];self.market.clock=lambda:now[0]
        packets=self.open(4063);self.assertEqual([op(p) for p in packets],[0x37dd])
        self.assertEqual(len(self.market.stocks(4063)),14)
        self.assertTrue(all(s.shelf_id not in self.market.offers for s in self.market.stocks(4063)))
        self.assertEqual(self.market.handle_request(0x37de,group([4063],sequence=2)),[])
        now[0]+=.51
        self.assertEqual([op(p) for p in self.open(4063)],[0x37dd])
        self.assertNotEqual(error(self.buy(4063,self.market.stocks(4063)[0].shelf_id)),0)
        self.assertFalse(self.mall.store.state.receipts)
    def test_every_original_market_group_handles_optional_metadata(self):
        for key,row in self.catalog['shops'].items():
            with self.subTest(shop=key,name=row['attributes'].get('szName')):
                replies=self.open(int(key))
                if self.market.allowed_shop(int(key)):
                    self.assertTrue(replies)
                    self.assertEqual([op(p) for p in replies],[0x37dd]*(2 if int(key) in self.market.limit_sync_shops else 1))
                    self.assertEqual(int.from_bytes(replies[0][:4],'big'),len(replies[0]))
                    self.assertTrue(all(self.market.catalog['shelves'][str(s.shelf_id)]['item_name'] is not None for s in self.market.stocks(int(key))))
                else:self.assertEqual(replies,[])
        for shop in (4150,4278):
            self.assertNotIn('eShopRefreshType',self.catalog['shops'][str(shop)]['attributes'])
            self.assertTrue(self.market.allowed_shop(shop))
            self.assertGreater(len(self.market.stocks(shop)),0)
    def test_song_shop_exchanges_all_original_fixed_book_shelves(self):
        from housing_legacy_bookshelf import SONG_MONEY_SLOT, SONG_SHOP, SONG_WALLET, exchange_shelves
        from money_protocol import MONEY_TYPES, build_money_sync
        from mall.emulate_empty_actor import CPU

        stock_rows = exchange_shelves()
        self.assertEqual(len(stock_rows), 92)
        self.assertEqual(stock_rows[5400], (231001, 50000))
        self.assertNotEqual(error(self.buy(SONG_SHOP, 5400)), 0)
        self.assertEqual({s.shelf_id: s.price[0] for s in self.market.stocks(SONG_SHOP)},
                         {shelf: cost for shelf, (_, cost) in stock_rows.items()})
        grouped, = self.open(SONG_SHOP)
        single, = self.market.handle_request(0x37de, req(1, 0, SONG_SHOP, sequence=8))
        self.assertEqual(grouped[21:], single[13:])
        self.assertEqual(struct.unpack_from('>QIiBIBiiI', grouped, 21), (0, SONG_SHOP, 0, 1, 0, 0, 0, 0, 92))
        self.assertEqual(CPU(single[13:]).run(0x3A64010), (0, len(single)-13))

        store = self.mall.store
        draft = copy.deepcopy(store.state)
        draft.wallets[SONG_WALLET] = 100000000
        draft.island_profit = dict(total=100000, weekly=10000, updated=int(store.wall_clock()))
        store._commit(draft)
        expected_balance = draft.wallets[SONG_WALLET]
        previous = store.path.read_bytes()
        self.assertNotEqual(error(self.buy(SONG_SHOP, 14497)), 0)
        held = [0] * MONEY_TYPES
        held[SONG_MONEY_SLOT] = expected_balance-49999
        self.mall.money_template = build_money_sync(OWNER, [0]*MONEY_TYPES, negative=held)
        self.assertNotEqual(error(self.buy(SONG_SHOP, 5400)), 0)
        self.assertEqual(store.path.read_bytes(), previous)
        self.mall.money_template = build_money_sync(OWNER, [0]*MONEY_TYPES)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated failed buy')):
            with self.assertRaises(OSError):
                self.buy(SONG_SHOP, 5400)
        self.assertEqual(store.path.read_bytes(), previous)
        for sequence, (shelf, (book, cost)) in enumerate(stock_rows.items(), 10):
            with self.subTest(shelf=shelf, book=book):
                if len(store.state.items) == 32:
                    self.assertNotEqual(error(self.buy(SONG_SHOP, shelf, sequence=sequence)), 0)
                    self.assertEqual(store.state.wallets[SONG_WALLET], expected_balance)
                    self.save_bag([])
                packets = self.buy(SONG_SHOP, shelf, sequence=sequence)
                self.assertEqual(error(packets), 0)
                expected_balance -= cost
                self.assertEqual(store.state.wallets[SONG_WALLET], expected_balance)
                balance, = [p for p in packets if op(p) == 0x6cd]
                self.assertEqual(struct.unpack_from('>Q', balance, 20+8*SONG_MONEY_SLOT), (expected_balance,))
                delivered, = [item for item in store.state.items if item.template_id == book]
                self.assertEqual((delivered.container, delivered.count, delivered.flags), (2, 1, 1))
                self.assertEqual(store.state.island_profit, draft.island_profit)
                saved = store.path.read_bytes()
                self.assertEqual(error(self.buy(SONG_SHOP, shelf, sequence=sequence)), 0)
                self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(len(store.state.receipts), 92)
        self.base.make()
        restored = self.base.mall.store.state
        self.assertEqual(restored.wallets[SONG_WALLET], expected_balance)
        self.assertEqual(restored.items, store.state.items)
        self.assertEqual(restored.island_profit, draft.island_profit)
    def test_pvp_material_purchase_consumes_once_and_delivers_equipment(self):
        shelf=18001;offer=self.market.offers[shelf]
        self.assertEqual((offer.template_id,offer.currency,offer.unit_price),(6101039,'item.532304',1))
        self.save_bag([NormalItem(532304,500,2,0,flags=1)]);self.open(4057)
        wallets=dict(self.mall.store.state.wallets);packets=self.buy(4057,shelf)
        self.assertEqual(error(packets),0);self.assertEqual([op(p) for p in packets],[0x6f5,0x3e82,0x6cd,0x37dd])
        source=next(i for i in self.mall.store.state.items if i.template_id==532304)
        item=next(i for i in self.mall.store.state.items if i.template_id==6101039)
        self.assertEqual(source.count,1);self.assertIs(type(item),EquipmentItem);self.assertEqual(item.flags,1)
        self.assertEqual(self.mall.store.state.wallets,wallets)
        state=copy.deepcopy(self.mall.store.state);self.buy(4057,shelf);self.assertEqual(state,self.mall.store.state)
        self.buy(4057,shelf,sequence=3);self.assertEqual(len(self.mall.store.state.items),2)
        self.assertTrue(all(i.template_id==6101039 for i in self.mall.store.state.items))
        self.assertEqual(self.mall.consume(),0)
    def test_bound_material_first_and_final_stack_frees_bag_slot(self):
        rows=[EquipmentItem(6101039,100+i,i,1000) for i in range(31)]
        rows.append(NormalItem(532304,500,1,31,flags=1));self.save_bag(rows)
        self.open(4057);self.assertEqual(error(self.buy(4057,18001)),0)
        self.assertEqual(len(self.mall.store.state.items),32)
        self.assertTrue(all(isinstance(i,EquipmentItem) for i in self.mall.store.state.items))
        self.save_bag([NormalItem(532304,700,3,0),NormalItem(532304,701,2,1,flags=1)])
        self.assertEqual(error(self.buy(4057,18001,sequence=3)),0)
        self.assertEqual(next(i.count for i in self.mall.store.state.items if i.guid==700),3)
        self.assertEqual(next(i.count for i in self.mall.store.state.items if i.guid==701),1)
    def test_insufficient_materials_and_full_bag_roll_back(self):
        self.open(4057);before=self.mall.store.path.read_bytes();self.assertNotEqual(error(self.buy(4057,18001)),0)
        self.assertEqual(before,self.mall.store.path.read_bytes())
        rows=[EquipmentItem(6101039,100+i,i,1000) for i in range(31)]
        rows.append(NormalItem(532304,500,2,31));self.save_bag(rows);before=self.mall.store.path.read_bytes()
        self.assertNotEqual(error(self.buy(4057,18001,sequence=3)),0);self.assertEqual(before,self.mall.store.path.read_bytes())
    def test_money_purchase_and_wallet_and_gm_history_persist(self):
        shop=4190;eligible=[sid for sid in self.catalog['shops'][str(shop)]['shelf_ids'] if sid in self.market.offers and self.market.offers[sid].currency=='bound_silver']
        self.assertTrue(eligible);shelf=min(eligible,key=lambda sid:self.market.offers[sid].unit_price)
        self.open(shop);offer=self.market.offers[shelf];before=self.mall.store.state.wallets['bound_silver']
        self.assertEqual(error(self.buy(shop,shelf)),0)
        self.assertEqual(self.mall.store.state.wallets['bound_silver'],before-offer.unit_price)
        self.assertEqual(self.mall.store.state.wallets['points'],1000000)
        self.base.make();self.assertEqual(self.base.mall.store.state.wallets['bound_silver'],before-offer.unit_price)
    def test_all_eighteen_original_langwen_point_shelves_debit_deliver_reload_and_retry(self):
        shelves=[sid for sid in range(11068,11086)if sid in self.market.offers
            and self.market.offers[sid].currency=='langwen_smelt_points']
        self.assertEqual(set(shelves),set(range(11068,11086)))
        self.assertEqual(self.market.offers[11067].purchase_limit,10);self.assertEqual(self.market.offers[11095].purchase_limit,5)
        self.open(4226);baseline=copy.deepcopy(self.mall.store.state)
        for shelf in shelves:
            for count in(1,3):
                with self.subTest(shelf=shelf,count=count):
                    state=copy.deepcopy(baseline);state.items=[];state.wallets['langwen_smelt_points']=100000
                    self.mall.store._commit(state);self.mall._restore();offer=self.market.offers[shelf]
                    packet=req(2,0,4226,shelf,count,sequence=shelf*10+count)
                    result=self.market.handle_request(0x37de,packet);self.assertEqual(error(result),0)
                    expected=100000-offer.unit_price*count
                    self.assertEqual(self.mall.store.state.wallets['langwen_smelt_points'],expected)
                    self.assertEqual([(i.template_id,i.count,i.flags)for i in self.mall.store.state.items],[(offer.template_id,count,1)])
                    wire=next(p for p in result if op(p)==0x6cd)
                    self.assertEqual(struct.unpack_from('>Q',wire,20+19*8)[0],expected)
                    saved=self.mall.store.path.read_bytes();self.market.handle_request(0x37de,packet)
                    self.assertEqual(self.mall.store.path.read_bytes(),saved)
                    decoded=self.mall.store._decode(json.loads(saved));self.mall.store._validate(decoded)
                    self.assertEqual(decoded,self.mall.store.state)
    def test_eighteen_langwen_rewards_have_original_permanent_zero_limit_policies(self):
        doc=json.loads((Path(__file__).parent/'mall/langwen_exchange_item_policies_20261111.json').read_bytes())
        self.assertTrue(doc['read_only']);self.assertTrue(doc['capture_complete']);self.assertTrue(doc['stable'])
        self.assertEqual(doc['missing_items'],[])
        expected={self.catalog['shelves'][str(sid)]['item_id']for sid in range(11068,11086)}
        self.assertEqual(set(map(int,doc['item_policies'])),expected)
        for row in doc['item_policies'].values():
            self.assertEqual(row['binding'],0)
            self.assertTrue(all(row[k]==0 for k in('expire_type','expire_duration','expire_type2','expire_duration2',
                'expire_cron_bytes','expire_cron2_bytes','count_limit_id')))
    def test_recovered_gift_points_can_buy_real_langwen_and_plan_exact_guid_mount(self):
        from native_gifts import Gifts
        from test_simple_gift_rewards import request as use_request
        import native_langwen as lw
        import longzhu_protocol as lp
        self.open(4226);baseline=copy.deepcopy(self.mall.store.state);resources=lw.catalog()
        for tid,amount in((1001653,300),(1001806,1000),(1001808,100),(2460222,500)):
            with self.subTest(gift=tid):
                state=copy.deepcopy(baseline);state.items=[NormalItem(tid,500,1,7,flags=1)]
                self.mall.store._commit(state);self.mall._restore()
                gifts=Gifts(self.mall,dict(actor_id=OWNER,career=5,level=200),'chain',lambda *a,**kw:None)
                self.assertEqual(struct.unpack_from('>i',gifts.handle_request(0x3e80,use_request(tick=tid))[-1],13)[0],0)
                result=self.buy(4226,11068,sequence=tid);self.assertEqual(error(result),0)
                self.assertEqual(self.mall.store.state.wallets['langwen_smelt_points'],amount-10)
                rune=next(i for i in self.mall.store.state.items if i.template_id==432110101)
                item=resources['items'][rune.template_id];kind=resources['groups'][int(item['nGroupId'])]['nTypeId']
                slot,position=next(k for k,r in resources['sockets'].items()if kind in r['nAllowLangwenTypeId'].split(';'))
                role=dict(actor_id=OWNER,career=5,level=200,inventory=[asdict(i)for i in self.mall.store.state.items])
                progress=lp.read_slot_info(lp.slot_info([dict(jinggong_level=0,zhuomo_level=0,teji_id=0,fumo=[])for _ in range(13)])[12:])
                progress=lw.quote(role,progress,dict(action='langwen_unlock',slot=slot,position=position),100.)['progress']
                plan=lw.quote(role,progress,dict(action='langwen_operation',operations=[dict(type=0,slot=slot,position=position,id=rune.template_id,source_id=0)],
                    costs=[dict(position=rune.position,count=1,in_bag=1)]),100.)
                self.assertEqual(plan['consumes'],[dict(guid=rune.guid,count=1)])
    def test_langwen_exchange_insufficient_points_full_bag_and_disk_failure_are_atomic(self):
        self.open(4226);baseline=copy.deepcopy(self.mall.store.state)
        for failure in('insufficient','full','disk'):
            state=copy.deepcopy(baseline);state.wallets['langwen_smelt_points']=9 if failure=='insufficient'else 100
            if failure=='full':state.items=[NormalItem(2002018,500+i,9999,i)for i in range(32)]
            self.mall.store._commit(state);self.mall._restore();saved=self.mall.store.path.read_bytes()
            if failure=='disk':
                with patch('native_purchase_store.os.replace',side_effect=OSError('disk')):
                    with self.assertRaises(OSError):self.buy(4226,11068)
            else:self.assertNotEqual(error(self.buy(4226,11068)),0)
            self.assertEqual(self.mall.store.state,state);self.assertEqual(self.mall.store.path.read_bytes(),saved)
    def test_disk_error_does_not_ack_or_deduct(self):
        self.save_bag([NormalItem(532304,500,1,0)]);self.open(4057);before=self.mall.store.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('test')):
            with self.assertRaises(OSError):self.buy(4057,18001)
        self.assertEqual(before,self.mall.store.path.read_bytes());self.assertEqual(self.mall.store.state.items[0].count,1)
    def test_no_forged_shop_or_shelf_and_preserve_npc_route(self):
        self.assertNotEqual(error(self.buy(4057,18001)),0)
        self.open(4057);self.assertNotEqual(error(self.buy(4078,18001)),0)
        self.assertFalse(self.market.allowed_shop(3013));self.assertFalse(self.market.allowed_shop(4137))
        self.assertIsNone(self.market.handle_request(0x37de,req(1,0x2000000000123,3023)))
        forged=bytearray(req(2,0,4057,18001,1));forged[16:24]=(OWNER+1).to_bytes(8,'big')
        with self.assertRaises(ValueError):self.market.handle_request(0x37de,bytes(forged))
    def test_money_and_barter_in_one_cart_rollback_and_material_not_produced_to_pay_itself(self):
        self.save_bag([NormalItem(532304,500,1,0)])
        one=Offer('a',6101039,1,'item.532304',1,1);two=Offer('b',180932,1,'silver',2_000_000)
        before=self.mall.store.path.read_bytes()
        with self.assertRaises(PurchaseError):self.mall.store.purchase_cart([(one,1),(two,1)],'fail')
        self.assertEqual(before,self.mall.store.path.read_bytes())
        # Outputs cannot be counted as available payment in the same transaction.
        self.save_bag([])
        with self.assertRaises(PurchaseError):self.mall.store.purchase(Offer('x',532304,10,'item.532304',1),1,'self-pay')
    def test_coordinator_dispatches_group_and_global_buy_before_npc_handler(self):
        from test_career_session_integration import CareerSessionTests
        case=CareerSessionTests();case.setUp()
        try:
            role=case.session.roles.roles[0];case.select(case.session,role);actor=role['actor_id']
            packets=case.session.handle_request(0x37de,group([4057,4078,4190],actor=actor))
            self.assertEqual(op(packets[-1]),0x37dd);self.assertEqual(packets[-1][12],9)
            self.assertGreater(len(packets[-1]),128*1024)
            from native_local_server import FrameReader,wire
            reader=FrameReader();encoded=wire(packets[-1]);decoded=[]
            for offset in range(0,len(encoded),65536):decoded.extend(reader.feed(encoded[offset:offset+65536]))
            self.assertEqual(decoded,[packets[-1]])
            market=case.session.market
            eligible=[sid for sid in market.catalog['shops']['4190']['shelf_ids'] if sid in market.offers and market.offers[sid].currency=='bound_silver']
            shelf=min(eligible,key=lambda sid:market.offers[sid].unit_price)
            packet=bytearray(req(2,0,4190,shelf,1));packet[16:24]=actor.to_bytes(8,'big')
            self.assertEqual(error(case.session.handle_request(0x37de,bytes(packet))),0)
        finally:case.tearDown()

if __name__=='__main__':unittest.main()
