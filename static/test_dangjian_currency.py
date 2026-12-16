"""Purchase, open, spend and reload the original Dangjian currency."""
import copy
from datetime import datetime
import struct
import unittest
from unittest.mock import patch

from native_purchase_store import MAX_MONEY
from native_role_store import save_roles
from mall_period_policy import LOCAL_TIME
import test_career_session_integration as session_fixture
import test_currency_gift_rewards as gift_fixture
from test_mall_voucher_exchange import request, result
from test_native_mall import request as checkout
from test_simple_gift_rewards import request as use
import test_native_market as market_fixture
from xinfa_items import book_rules


class DangjianCurrencyTests(unittest.TestCase):
    def test_checkout_open_exchange_learn_and_reload(self):
        case = session_fixture.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=150)
        save_roles(case.root / 'offline_roles.json', [role])
        session = case.fresh()
        case.login(session)
        case.select(session, role)
        actor = role['actor_id']
        mall = session.active[2]

        def call(opcode, flow, body):
            return session.handle_request(opcode, request(actor, opcode, flow, body))

        def owned(tid):
            return next(item for item in mall.store.state.items if item.template_id == tid)

        def bag_use(tick, tid, count):
            return call(0x3e80, tick, struct.pack('>BBHBIHHHi', 3, 2, owned(tid).position, 0, 0, count, 0, 0, 77))

        original_wallets = dict(mall.store.state.wallets)
        order = checkout([(1400, 75, 75*3800, 1)], tick=301, actor=actor)
        self.assertEqual(result(session.handle_request(0x3a6b, order), 0x3a6c), 0)
        self.assertEqual(owned(2490097).count, 75)
        saved = mall.store.path.read_bytes()
        self.assertEqual(result(session.handle_request(0x3a6b, order), 0x3a6c), 0)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        self.assertEqual(mall.store.state.wallets['bound_points'], original_wallets['bound_points']-75*3800)

        use_body = struct.pack('>BBHBIHHHi', 3, 2, owned(2490097).position, 0, 0, 75, 0, 0, 77)
        packets = call(0x3e80, 302, use_body)
        self.assertEqual(result(packets, 0x3e81, 13), 0)
        money = next(packet for packet in packets if market_fixture.op(packet) == 0x6cd)
        self.assertEqual(struct.unpack_from('>Q', money, 20+5*8)[0], 7500)
        self.assertEqual(mall.store.state.wallets['dangjian'], 7500)
        self.assertFalse(any(item.template_id == 2490097 for item in mall.store.state.items))
        saved = mall.store.path.read_bytes()
        self.assertEqual(result(call(0x3e80, 302, use_body), 0x3e81, 13), 0)
        self.assertEqual(mall.store.path.read_bytes(), saved)

        session.handle_request(0x37de, market_fixture.group([4038, 4069], sequence=303, actor=actor))
        bought = call(0x37de, 304, struct.pack('>BQIiI', 2, 0, 4038, 3961, 50))
        self.assertEqual(market_fixture.error(bought), 0)
        self.assertEqual((owned(106025).count, owned(106025).flags), (50, 1))
        self.assertEqual(mall.store.state.wallets['dangjian'], 0)
        self.assertEqual(struct.unpack_from('>Q', mall.money(), 20+5*8)[0], 0)
        saved = mall.store.path.read_bytes()
        self.assertEqual(market_fixture.error(call(0x37de, 304, struct.pack('>BQIiI', 2, 0, 4038, 3961, 50))), 0)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        self.assertLess(market_fixture.error(call(0x37de, 305, struct.pack('>BQIiI', 2, 0, 4038, 3961, 1))), 0)
        self.assertEqual(mall.store.path.read_bytes(), saved)

        bought = call(0x37de, 306, struct.pack('>BQIiI', 2, 0, 4069, 4384, 1))
        self.assertEqual(market_fixture.error(bought), 0)
        self.assertFalse(any(item.template_id == 106025 for item in mall.store.state.items))
        self.assertEqual((owned(6333).count, owned(6333).flags), (1, 1))
        self.assertEqual(result(bag_use(307, 6333, 1), 0x3e81, 13), 0)
        self.assertFalse(any(item.template_id == 6333 for item in mall.store.state.items))
        xinfa_id = book_rules()[6333]['xinfa_id']
        cold = case.fresh()
        case.login(cold)
        case.select(cold, role)
        loaded = cold.active[2].store.state
        self.assertEqual(loaded.wallets, mall.store.state.wallets)
        self.assertIn(xinfa_id, {row['id'] for row in loaded.cultivation['xinfa']['bag'].values()})

    def test_original_permanent_residual_page_limits(self):
        case = market_fixture.MarketTests()
        case.setUpClass()
        case.setUp()
        self.addCleanup(case.tearDown)
        state = copy.deepcopy(case.mall.store.state)
        state.wallets.update(dangjian=100000, tiankui=987, native_money_6=654)
        case.mall.store._commit(state)
        case.open(4038)
        for shelf, item_id in ((11115, 16339), (11189, 16340), (11191, 16342), (11192, 18031348)):
            with self.subTest(shelf=shelf):
                self.assertEqual(market_fixture.error(case.buy(4038, shelf, 50, sequence=shelf)), 0)
                item = next(i for i in case.mall.store.state.items if i.template_id == item_id)
                self.assertEqual((item.count, item.flags), (50, 1))
                limits = {row['shelf_id']: row['bought'] for row in case.market.limit_rows()}
                self.assertEqual(limits[shelf], 50)
                saved = case.mall.store.path.read_bytes()
                self.assertLess(market_fixture.error(case.buy(4038, shelf, sequence=shelf+200000)), 0)
                self.assertEqual(case.mall.store.path.read_bytes(), saved)
        wallets = case.mall.store.state.wallets
        self.assertEqual((wallets['dangjian'], wallets['tiankui'], wallets['native_money_6']), (60000, 987, 654))

    def test_original_scheduled_shelves_reset_at_configured_second(self):
        case = market_fixture.MarketTests()
        case.setUpClass()
        case.setUp()
        self.addCleanup(case.tearDown)
        state = copy.deepcopy(case.mall.store.state)
        state.wallets['dangjian'] = 100000
        original = datetime(2026, 7, 1, 0, 1, 1, tzinfo=LOCAL_TIME).timestamp()
        refresh = datetime(2026, 10, 1, 0, 1, 1, tzinfo=LOCAL_TIME).timestamp()
        following = datetime(2027, 1, 1, 0, 1, 1, tzinfo=LOCAL_TIME).timestamp()
        now = refresh-1
        case.mall.store.wall_clock = lambda: now
        case.mall.store._commit(state)
        case.open(4038)
        for shelf, count, reward in ((6567, 3, 180932), (6568, 5, 1082003)):
            self.assertEqual(market_fixture.error(case.buy(4038, shelf, count, sequence=shelf)), 0)
            item = next(i for i in case.mall.store.state.items if i.template_id == reward)
            self.assertEqual((item.count, item.flags), (count, 1))
            self.assertLess(market_fixture.error(case.buy(4038, shelf, sequence=shelf+10000)), 0)
        self.assertEqual(case.mall.store.state.wallets['dangjian'], 66000)
        first = {row['shelf_id']: row for row in case.market.limit_rows()}
        self.assertEqual((first[6567]['last_refresh'], first[6567]['refresh']), (original, refresh))
        self.assertEqual((first[6567]['bought'], first[6568]['bought']), (3, 5))
        saved = case.mall.store.path.read_bytes()
        now = refresh
        second = {row['shelf_id']: row for row in case.market.limit_rows()}
        self.assertEqual((second[6568]['last_refresh'], second[6568]['refresh']), (refresh, following))
        self.assertEqual((second[6567]['bought'], second[6568]['bought']), (0, 0))
        self.assertEqual(market_fixture.error(case.buy(4038, 6567, 3, sequence=6567)), 0)
        self.assertEqual(case.mall.store.path.read_bytes(), saved)
        self.assertEqual(market_fixture.error(case.buy(4038, 6567, sequence=36567)), 0)
        self.assertEqual(market_fixture.error(case.buy(4038, 6568, sequence=36568)), 0)
        self.assertEqual(case.mall.store.state.wallets['dangjian'], 56000)

    def test_use_overflow_write_failure_and_stale_store_can_only_credit_once(self):
        case = gift_fixture.CurrencyGiftTests()
        case.setUpClass()
        case.setUp()
        self.addCleanup(case.doCleanups)
        mall, handler = case.attach(2490097, 2)
        state = copy.deepcopy(mall.store.state)
        state.wallets['dangjian'] = MAX_MONEY-199
        mall.store._commit(state)
        saved = mall.store.path.read_bytes()
        self.assertLess(gift_fixture.result(handler.handle_request(0x3e80, use(batch=2))), 0)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('fixture disk full')):
            io_failed = handler.handle_request(0x3e80, use(tick=2))
            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        self.assertEqual(mall.store.state, state)
        stale, stale_handler = case.attach(2490097, 2)
        self.assertEqual(gift_fixture.result(handler.handle_request(0x3e80, use(tick=2))), 0)
        saved = mall.store.path.read_bytes()
        self.assertLess(gift_fixture.result(stale_handler.handle_request(0x3e80, use(tick=3))), 0)
        self.assertEqual(stale.store.path.read_bytes(), saved)
        loaded, _ = case.attach(2490097, 2)
        self.assertEqual(loaded.store.state.wallets['dangjian'], MAX_MONEY-99)
        self.assertEqual(next(i.count for i in loaded.store.state.items if i.template_id == 2490097), 1)
