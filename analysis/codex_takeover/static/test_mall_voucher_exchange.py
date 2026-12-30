"""商城珍藏兑换券从购买、开包到兑换和培养。"""
from collections import Counter
from datetime import datetime
import copy
import struct
import unittest
from unittest.mock import patch

from mall_period_policy import LOCAL_TIME
from native_canpian import _catalog as fragment_catalog
from native_items import NormalItem
from native_market import Market
from native_purchase_store import PurchaseError
from native_role_store import save_roles
from test_career_session_integration import CareerSessionTests as SessionFixture
from test_langwen_weekly_exchange import limit_rows
from test_native_mall import request as checkout
from test_native_select_gifts import request as use_item
import test_native_market as market_fixture
from xinfa_fragment_item import initial as initial_fragment


def request(actor, opcode, flow, body):
    return struct.pack('>IIQQI', 28 + len(body), opcode, flow, actor, opcode) + body


def result(packets, opcode, offset=12):
    packet = next(p for p in packets if market_fixture.op(p) == opcode)
    return struct.unpack_from('>i', packet, offset)[0]


class VoucherExchangeTests(unittest.TestCase):
    def test_original_purple_affix_voucher_shelves_and_card_assembly(self):
        from pathlib import Path
        import json

        from affix_catalog import resources
        from native_market import PURPLE_AFFIX_EXCHANGE_CATALOG
        from static.mall.emulate_empty_actor import CPU
        from static.test_affix_assembly import snapshot

        case = SessionFixture()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=150)
        save_roles(case.root / 'offline_roles.json', [role])
        actor = role['actor_id']
        flow = 100

        def enter():
            session = case.fresh()
            case.login(session)
            case.select(session, role)
            return session, session.active[2].store

        def send(opcode, body):
            nonlocal flow
            flow += 1
            packet = request(actor, opcode, flow, body)
            return packet, session.handle_request(opcode, packet)

        def stock(tid):
            return sum(item.count for item in store.state.items if item.template_id==tid)

        session, store = enter()
        saved_catalog = json.loads(PURPLE_AFFIX_EXCHANGE_CATALOG.read_bytes())
        origin = json.loads((Path(__file__).parent/'mall/pending_material_original_shop_consumers_20261119.json').read_bytes())
        pool = origin['matched_items']['2490335']['shelves']
        original = {sid:origin['shelves'][str(sid)] for sid in pool if origin['shelves'][str(sid)]['shops']==[4127]}
        self.assertEqual(list(original), list(range(16403, 16433)))
        self.assertEqual(saved_catalog['shops']['4127']['shelf_ids'], list(original))
        self.assertEqual({stock.shelf_id for stock in session.market.stocks(4127)}, set(original))
        rows = resources()['items']

        state = copy.deepcopy(store.state)
        initial_wallets = dict(state.wallets)
        state.items.append(NormalItem(1801132, state.next_guid, 30, 10, flags=1))
        state.next_guid += 1
        store._commit(state)
        session.active[2]._restore()
        session.gifts.clock = lambda: float(flow)
        for _ in original:
            box = next(item for item in store.state.items if item.template_id==1801132)
            flow += 1
            replies = session.handle_request(0x3e80, use_item(flow, box.position, actor, indices=(), amounts=()))
            self.assertEqual(result(replies, 0x3e81, 13), 0)
        self.assertEqual((stock(1801132), stock(2490335)), (0, 300))
        saved = store.path.read_bytes()
        first_order = struct.pack('>BQIiI', 2, 0, 4127, 16403, 1)
        self.assertLess(market_fixture.error(send(0x37de, first_order)[1]), 0)
        self.assertEqual(store.path.read_bytes(), saved)
        opened = send(0x37de, struct.pack('>BQI', 1, 0, 4127))[1]
        self.assertEqual(result(opened, 0x37dd, 25), 0)
        self.assertEqual(CPU(opened[0][13:]).run(0x3a64010), (0, len(opened[0])-13))

        mounted = {}
        for index, (shelf, row) in enumerate(original.items(), 1):
            tid = row['item']
            order_body = struct.pack('>BQIiI', 2, 0, 4127, shelf, 1)
            if index==1:
                with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated voucher write failure')):
                    with self.assertRaisesRegex(OSError, 'isolated voucher write failure'):
                        send(0x37de, order_body)
                self.assertEqual(store.path.read_bytes(), saved)
            order, replies = send(0x37de, order_body)
            self.assertEqual(market_fixture.error(replies), 0)
            card, = [item for item in store.state.items if item.template_id==tid]
            self.assertEqual((card.count, card.flags, stock(2490335)), (1, 1, 300-10*index))
            saved = store.path.read_bytes()
            self.assertEqual(market_fixture.error(session.handle_request(0x37de, order)), 0)
            self.assertEqual(store.path.read_bytes(), saved)
            equip, slot = rows[str(tid)]['AllowEquipPosArray'][0], rows[str(tid)]['AllowPosArray'][0]
            load, replies = send(0x45dd, struct.pack('>iiii', 2, card.position, equip, slot))
            self.assertEqual(result(replies, 0x45de), 0)
            self.assertEqual(snapshot(replies)[1][equip][slot], tid)
            self.assertEqual(stock(tid), 0)
            saved = store.path.read_bytes()
            self.assertEqual(result(session.handle_request(0x45dd, load), 0x45de), 0)
            self.assertEqual(store.path.read_bytes(), saved)
            mounted[f'{equip}:{slot}'] = tid
        self.assertEqual(store.state.wallets, initial_wallets)
        saved = store.path.read_bytes()
        self.assertLess(market_fixture.error(send(0x37de, first_order)[1]), 0)
        self.assertEqual(store.path.read_bytes(), saved)

        session, store = enter()
        self.assertEqual(store.state.cultivation['affix']['slots'], mounted)
        saved = store.path.read_bytes()
        _, replies = send(0x45e1, bytes(1))
        _, slots, _ = snapshot(replies)
        self.assertEqual({f'{part}:{slot_id}': tid for part, cards in slots.items()
                          for slot_id, tid in enumerate(cards) if tid}, mounted)
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(result(send(0x45e3, struct.pack('>ii', equip, slot))[1], 0x45e4), 0)
        returned, = [item for item in store.state.items if item.template_id==tid]
        self.assertEqual((returned.count, returned.flags), (1, 1))

    def test_mall_gifts_fund_original_exchange_and_progression(self):
        case = SessionFixture()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=150)
        save_roles(case.root / 'offline_roles.json', [role])
        session = case.fresh()
        case.login(session)
        case.select(session, role)
        actor = role['actor_id']
        mall = session.active[2]
        state = copy.deepcopy(mall.store.state)
        state.wallets.update(points=500000, bound_silver=10**9, xiuwei=10**9)
        state.cultivation['xinfa'] = dict(bag={'0': dict(id=522, exp=0, level=0, cycle=0,
                                                       primary=[0]*8, peiyang_value=7)}, pages={}, page=0)
        state.items = [NormalItem(180932, state.next_guid, 19, 0, flags=1),
                       NormalItem(450031002, state.next_guid+1, 99, 1, flags=1)]
        state.xinfa_fragments = [NormalItem(450023001, state.next_guid+2, 1, 0, container=9, flags=1,
                                            subtype=13, xinfa_fragment=initial_fragment(450023001))]
        state.next_guid += 3
        mall.store._commit(state)
        mall._restore()

        def call(opcode, flow, body):
            return session.handle_request(opcode, request(actor, opcode, flow, body))

        tick = 100
        rows = [(10651, 3, 28800*3, 0), (10902, 3, 28800*3, 0), (10652, 3, 16800*3, 0)]
        replies = session.handle_request(0x3a6b, checkout(rows, tick=tick, actor=actor))
        self.assertEqual(result(replies, 0x3a6c), 0)
        self.assertEqual(mall.store.state.wallets['points'], 500000-sum(row[2] for row in rows))
        now = 100.0
        session.gifts.clock = lambda: now
        for tid, count in ((2491279, 3), (2491410, 3), (2491280, 3)):
            for _ in range(count):
                item = next(i for i in mall.store.state.items if i.template_id == tid)
                tick += 1
                now += 1.0
                replies = call(0x3e80, tick, struct.pack('>BBHBIHHHi', 3, 2, item.position, 0, 0, 1, 0, 0, 77))
                self.assertEqual(result(replies, 0x3e81, offset=13), 0)
        totals = lambda: Counter({tid: sum(i.count for i in mall.store.state.items if i.template_id == tid)
                                  for tid in (1801578, 16339, 180932, 450031002)})
        self.assertEqual(totals()[1801578], 210)
        opened = session.handle_request(0x37de, market_fixture.group([4278], sequence=120, actor=actor))
        limits = next(p for p in opened if market_fixture.op(p) == 0x37dd and p[12] == 7)
        limit_rows = {row[0]: row[1:] for row in struct.iter_unpack('>iIiii', limits[17:])}
        for shelf in (16230, 16500, 17186):
            self.assertEqual(limit_rows[shelf], (0, 0, 0, 0))
        self.assertIn(7100, limit_rows)
        self.assertIn(11067, limit_rows)
        wallets = dict(mall.store.state.wallets)
        for shelf, count in ((16230, 2), (16500, 1), (17186, 1)):
            replies = call(0x37de, shelf, struct.pack('>BQIiI', 2, 0, 4278, shelf, count))
            self.assertEqual(market_fixture.error(replies), 0)
        self.assertEqual(totals(), Counter({1801578: 12, 16339: 2, 180932: 20, 450031002: 100}))
        self.assertEqual(mall.store.state.wallets, wallets)
        self.assertTrue(all(i.flags == 1 for i in mall.store.state.items if i.template_id in (16339, 180932)))

        item = next(i for i in mall.store.state.items if i.template_id == 16339)
        exchange = struct.pack('>HiiHiiii', 0, 16339, 1, 2, item.position, 0, 0, 0)
        self.assertEqual(result(call(0x459f, 121, exchange), 0x45a0), 0)
        self.assertEqual(mall.store.state.cultivation['xinfa']['bag']['0']['peiyang_value'], 107)
        self.assertEqual(result(call(0x45eb, 122, struct.pack('>i', 0)), 0x45ec), 0)
        self.assertEqual(mall.store.state.cultivation['zhenpai']['slots']['0']['level'], 1)
        levels = fragment_catalog()['levels']
        experience = sum(int(levels['ITEM_QUALITY_5', level]['nExpLimit']) for level in range(1, 15))
        self.assertEqual(result(call(0x4366, 123, struct.pack('>iQ', 0, experience)), 0x4367, offset=16), 0)
        material = next(i for i in mall.store.state.items if i.template_id == 450031002)
        before_silver = mall.store.state.wallets['bound_silver']
        reset = struct.pack('>iiii', 0, 1, material.position, 100)
        self.assertEqual(result(call(0x436a, 124, reset), 0x436b, offset=16), 0)
        self.assertEqual(mall.store.state.wallets['bound_silver'], before_silver-20000000)
        self.assertEqual(totals(), Counter({1801578: 12}))
        cold = case.fresh()
        case.login(cold)
        case.select(cold, role)
        restored = cold.active[2].store.state
        self.assertEqual(restored.cultivation, mall.store.state.cultivation)
        self.assertEqual(restored.xinfa_fragments, mall.store.state.xinfa_fragments)
        counts = {row['shelf_id']:row['bought'] for row in cold.market.limit_rows()}
        self.assertEqual([counts[shelf] for shelf in (16230, 16500, 17186)], [2, 1, 1])

    def test_fixed_shelves_keep_permanent_caps_and_atomic_settlement(self):
        case = market_fixture.MarketTests()
        case.setUpClass()
        case.setUp()
        self.addCleanup(case.tearDown)
        mall = case.mall
        shop = 4278
        now = datetime(2026, 11, 16, tzinfo=LOCAL_TIME).timestamp()
        mall.store.wall_clock = lambda: now
        case.save_bag([NormalItem(1801578, 400, 7, 0, flags=1), NormalItem(1801578, 401, 6500, 1)])
        case.open(shop, 4226)
        for shelf, cap in ((16230, 250), (16500, 5), (17186, 500)):
            with self.subTest(shelf=shelf):
                saved = mall.store.path.read_bytes()
                self.assertLess(market_fixture.error(case.buy(4226, shelf, sequence=shelf)), 0)
                with patch('native_purchase_store.os.replace', side_effect=OSError('fixture disk full')):
                    with self.assertRaises(OSError):
                        case.buy(shop, shelf, cap, sequence=shelf)
                self.assertEqual(mall.store.path.read_bytes(), saved)
                replies = case.buy(shop, shelf, cap, sequence=shelf)
                self.assertEqual(market_fixture.error(replies), 0)
                limits = next(p for p in replies if market_fixture.op(p) == 0x37dd and p[12] == 7)
                _, bought, _, _, extra = next(row for row in struct.iter_unpack('>iIiii', limits[17:]) if row[0] == shelf)
                self.assertEqual(bought, cap)
                self.assertEqual(cap + extra - bought, 0)
                committed = mall.store.path.read_bytes()
                now += 8*86400
                self.assertLess(market_fixture.error(case.buy(shop, shelf, sequence=shelf+1)), 0)
                self.assertEqual(market_fixture.error(case.buy(shop, shelf, cap, sequence=shelf)), 0)
                self.assertEqual(mall.store.path.read_bytes(), committed)
                self.assertEqual(next(r['bought'] for r in case.market.limit_rows() if r['shelf_id'] == shelf), cap)
        vouchers = [i for i in mall.store.state.items if i.template_id == 1801578]
        self.assertEqual([(i.count, i.flags) for i in vouchers], [(357, 0)])
        saved = mall.store.path.read_bytes()
        self.assertLess(market_fixture.error(case.buy(4226, 24506, sequence=24506)), 0)
        self.assertEqual(mall.store.path.read_bytes(), saved)

    def test_monthly_shelves_use_calendar_month_and_replay_without_spending_new_quota(self):
        case = market_fixture.MarketTests()
        case.setUpClass()
        case.setUp()
        self.addCleanup(case.tearDown)
        mall = case.mall
        now = datetime(2026, 12, 31, 23, 59, tzinfo=LOCAL_TIME).timestamp()
        before_reset = datetime(2027, 1, 1, 0, 0, 59, tzinfo=LOCAL_TIME).timestamp()
        reset = int(before_reset + 1)
        next_reset = int(datetime(2027, 2, 1, 0, 1, tzinfo=LOCAL_TIME).timestamp())
        mall.store.wall_clock = lambda: now
        case.save_bag([NormalItem(1801578, 400, 6000, 0, flags=1)])
        case.open(4278)
        shelves = ((16231, 500), (16327, 500), (40487, 5), (42833, 5))
        for shelf, cap in shelves:
            packets = case.buy(4278, shelf, cap, sequence=shelf)
            self.assertEqual(market_fixture.error(packets), 0)
            self.assertEqual(limit_rows(packets)[shelf], (cap, reset, 0, 0))
        saved = mall.store.path.read_bytes()
        now = before_reset
        for shelf, cap in shelves:
            self.assertEqual(limit_rows([case.market.limits()])[shelf], (cap, reset, 0, 0))
            self.assertLess(market_fixture.error(case.buy(4278, shelf, sequence=shelf+10)), 0)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        now = reset
        for shelf, cap in shelves:
            packets = case.buy(4278, shelf, cap, sequence=shelf)
            self.assertEqual(market_fixture.error(packets), 0)
            self.assertEqual(limit_rows(packets)[shelf], (0, next_reset, 0, 0))
        self.assertEqual(mall.store.path.read_bytes(), saved)
        case.base.make()
        cold = case.base.mall
        cold.store.wall_clock = lambda: now
        market = Market(cold, 'cold-voucher', lambda *args, **kwargs: None)
        market.handle_request(0x37de, market_fixture.group([4278]))
        for shelf, _ in shelves:
            packets = market.handle_request(0x37de, market_fixture.req(2, 0, 4278, shelf, 1, sequence=shelf+100))
            self.assertEqual(market_fixture.error(packets), 0)
            self.assertEqual(limit_rows(packets)[shelf], (1, next_reset, 0, 0))
        self.assertEqual(next(i.count for i in cold.store.state.items if i.template_id == 1801578), 2856)
        now = datetime(2027, 3, 1, 0, 0, 59, tzinfo=LOCAL_TIME).timestamp()
        self.assertEqual(limit_rows([market.limits()])[42833][1], int(now+1))
        row = market.catalog['shelves']['42833']
        with self.assertRaisesRegex(PurchaseError, '货架配置不符'):
            market.quote(dict(row, source=dict(row['source'], refresh_mode=3)))

    def test_original_monthly_rewards_feed_cultivation_runes_and_soul_wallet(self):
        import native_langwen as langwen
        from xinfa_catalog import yanxi_rows

        case = SessionFixture()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=150)
        save_roles(case.root / 'offline_roles.json', [role])
        session = case.fresh()
        case.login(session)
        case.select(session, role)
        actor = role['actor_id']
        mall = session.active[2]
        state = copy.deepcopy(mall.store.state)
        state.wallets.update(points=50000, silver=10**9, shenbing_soul=9999600)
        state.cultivation['xinfa'] = dict(
            bag={'0': dict(id=510, exp=0, level=0, cycle=0, primary=[0]*8)}, pages={}, page=0,
            new_bag={'0': dict(id=1001, source_id=510, source_position=0, cycle=3,
                               bitmap=[0]*(max(yanxi_rows(1001, 3))+1))},
            pages_new={'0': {'0': 0}},
        )
        state.items = [NormalItem(151301, state.next_guid, 24, 0, flags=1)]
        state.next_guid += 1
        mall.store._commit(state)
        mall._restore()

        def call(opcode, flow, body):
            return session.handle_request(opcode, request(actor, opcode, flow, body))

        def use(template, flow, batch=1, indices=()):
            item = next(i for i in mall.store.state.items if i.template_id == template)
            raw = use_item(tick=flow, slot=item.position, actor=actor, batch=batch,
                           indices=indices, amounts=(1,)*len(indices))
            return session.handle_request(0x3e80, raw), raw

        buy = checkout([(10651, 1, 28800, 0)], tick=100, actor=actor)
        self.assertEqual(result(session.handle_request(0x3a6b, buy), 0x3a6c), 0)
        self.assertEqual(result(use(2491279, 101)[0], 0x3e81, 13), 0)
        session.handle_request(0x37de, market_fixture.group([4278], sequence=102, actor=actor))
        for shelf, count in ((16231, 3), (16327, 3), (42833, 1)):
            self.assertEqual(market_fixture.error(call(0x37de, shelf, struct.pack('>BQIiI', 2, 0, 4278, shelf, count))), 0)
        self.assertEqual(next(i.count for i in mall.store.state.items if i.template_id == 1801578), 9)
        self.assertEqual(result(call(0x4572, 103, struct.pack('>iB', 0, 5)), 0x4573), 0)
        self.assertEqual(mall.store.state.cultivation['xinfa']['new_bag']['0']['bitmap'][5], 1)
        self.assertFalse(any(i.template_id in (151301, 151302) for i in mall.store.state.items))

        saved = mall.store.path.read_bytes()
        self.assertLess(result(use(1801612, 104, batch=3)[0], 0x3e81, 13), 0)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        responses, raw = use(1801612, 105, batch=2)
        self.assertEqual(result(responses, 0x3e81, 13), 0)
        self.assertIn(mall.money(), responses)
        self.assertEqual(mall.store.state.wallets['shenbing_soul'], 10000000)
        self.assertEqual(next(i.count for i in mall.store.state.items if i.template_id == 1801612), 1)
        saved = mall.store.path.read_bytes()
        self.assertEqual(result(session.handle_request(0x3e80, raw), 0x3e81, 13), 0)
        self.assertEqual(mall.store.path.read_bytes(), saved)

        resources = langwen.catalog()
        chosen = []
        clock = 100.0
        session.gifts.clock = lambda: clock
        for index, tid in enumerate((432330101, 432330201, 432330301)):
            clock += 1
            self.assertEqual(result(use(1801195, 110+index, indices=(index,))[0], 0x3e81, 13), 0)
            item = next(i for i in mall.store.state.items if i.template_id == tid)
            self.assertEqual((item.flags, item.count), (1, 1))
            kind = resources['groups'][int(resources['items'][tid]['nGroupId'])]['nTypeId']
            slot, pos = next(key for key, row in resources['sockets'].items() if key not in chosen and
                             kind in row['nAllowLangwenTypeId'].split(';') and int(row['nUnlockLevel']) <= role['level'])
            chosen.append((slot, pos))
            self.assertEqual(result(call(0x4356, 120+index, struct.pack('>ii', slot, pos)), 0x4357), 0)
            operation = struct.pack('>9iB', 1, 0, slot, pos, tid, 0, 1, item.position, 1, 1)
            self.assertEqual(result(call(0x4358, 130+index, operation), 0x4359), 0)
            self.assertIn([pos, tid], mall.store.state.cultivation['longzhu']['slots'][slot]['langwen'])
        self.assertFalse(any(i.template_id in (1801195, 432330101, 432330201, 432330301) for i in mall.store.state.items))

        cold = case.fresh()
        case.login(cold)
        case.select(cold, role)
        restored = cold.active[2].store.state
        self.assertEqual(restored.cultivation, mall.store.state.cultivation)
        self.assertEqual(restored.wallets, mall.store.state.wallets)

    def test_forge_material_can_be_exchanged_and_spent_on_activation(self):
        case = SessionFixture()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=150)
        save_roles(case.root / 'offline_roles.json', [role])
        session = case.fresh()
        case.login(session)
        case.select(session, role)
        actor = role['actor_id']
        mall = session.active[2]
        state = copy.deepcopy(mall.store.state)
        state.wallets.update(points=150000, bound_silver=200000000)
        guid = state.next_guid
        state.items = [NormalItem(180908, guid, 5, 0, flags=1), NormalItem(180904, guid+1, 4, 1, flags=1)]
        state.next_guid += 2
        mall.store._commit(state)
        mall._restore()

        buy = checkout([(10651, 3, 86400, 0), (10652, 1, 16800, 0)], tick=100, actor=actor)
        self.assertEqual(result(session.handle_request(0x3a6b, buy), 0x3a6c), 0)
        clock = 100.0
        session.gifts.clock = lambda: clock
        for flow, tid in enumerate((2491279, 2491279, 2491279, 2491280), 101):
            item = next(i for i in mall.store.state.items if i.template_id == tid)
            raw = use_item(tick=flow, slot=item.position, actor=actor, indices=(), amounts=())
            clock += 1
            self.assertEqual(result(session.handle_request(0x3e80, raw), 0x3e81, 13), 0)

        def market(action, flow, shop, shelf=0, count=0):
            body = (struct.pack('>BQI', 1, 0, shop) if action == 1 else
                    struct.pack('>BQIiI', 2, 0, shop, shelf, count))
            return session.handle_request(0x37de, request(actor, 0x37de, flow, body))

        market(1, 110, 4278)
        self.assertEqual(market_fixture.error(market(2, 111, 4278, 40487, 5)), 0)
        self.assertEqual(next(i.count for i in mall.store.state.items if i.template_id == 1801578), 5)
        self.assertEqual(next(i.count for i in mall.store.state.items if i.template_id == 180908), 10)
        market(1, 112, 4108)
        wallets = dict(mall.store.state.wallets)
        self.assertEqual(market_fixture.error(market(2, 113, 4108, 6419, 1)), 0)
        self.assertEqual(mall.store.state.wallets, wallets)
        self.assertFalse(any(i.template_id == 180908 for i in mall.store.state.items))
        furnace = next(i for i in mall.store.state.items if i.template_id == 180904)
        self.assertEqual((furnace.count, furnace.flags), (5, 1))
        raw = request(actor, 0x433a, 114, struct.pack('>IHBH', 4, 5, 2, furnace.position))
        self.assertEqual(result(session.handle_request(0x433a, raw), 0x433b), 0)
        self.assertEqual(mall.store.state.cultivation['longzhu']['slots'][4]['teji_id'], 27101)
        self.assertFalse(any(i.template_id == 180904 for i in mall.store.state.items))

        cold = case.fresh()
        case.login(cold)
        case.select(cold, role)
        self.assertEqual(cold.active[2].store.state.cultivation['longzhu'], mall.store.state.cultivation['longzhu'])
