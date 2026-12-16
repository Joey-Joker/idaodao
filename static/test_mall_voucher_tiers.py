"""Original progressive voucher prices and their post-exchange consumers."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from datetime import datetime
import copy
import json
import struct
import unittest
from unittest.mock import patch

from mall_period_policy import LOCAL_TIME
from native_items import NormalItem
from native_role_store import save_roles
from test_career_session_integration import CareerSessionTests as SessionFixture
from test_langwen_weekly_exchange import limit_rows
from test_mall_voucher_exchange import request, result
from test_native_mall import request as checkout
from test_native_select_gifts import request as use_item
import test_native_market as market_fixture


class VoucherTierTests(unittest.TestCase):
    def test_original_tier_prices_charge_both_sides_of_boundary_and_persist(self):
        proof = Path(__file__).parent / 'mall/voucher_tier_original_price_evidence_20261118.json'
        original = json.loads(proof.read_bytes())['shelves']
        case = market_fixture.MarketTests()
        case.setUpClass()
        case.setUp()
        self.addCleanup(case.tearDown)
        mall = case.mall
        now = datetime(2026, 12, 31, 23, 59, tzinfo=LOCAL_TIME).timestamp()
        mall.store.wall_clock = lambda: now
        case.save_bag([NormalItem(1801578, 401, 5000, 0, flags=1)])
        case.open(4278)
        sent = 5000
        for shelf in (24505, 24506, 40369, 40370, 42408):
            with self.subTest(shelf=shelf):
                definition = original[str(shelf)]
                low_cap, total_cap = definition['limits']
                low, high = definition['prices']
                self.assertIn(shelf, {s.shelf_id for s in case.market.stocks(4278)})
                self.assertEqual(market_fixture.error(case.buy(4278, shelf, low_cap-1, sequence=shelf)), 0)
                sent -= (low_cap-1)*low
                saved = mall.store.path.read_bytes()
                with patch('native_purchase_store.os.replace', side_effect=OSError('fixture disk full')):
                    with self.assertRaises(OSError):
                        case.buy(4278, shelf, 2, sequence=shelf+100000)
                self.assertEqual(mall.store.path.read_bytes(), saved)
                packets = case.buy(4278, shelf, 2, sequence=shelf+100000)
                self.assertEqual(market_fixture.error(packets), 0)
                self.assertEqual(limit_rows(packets)[shelf][0], low_cap+1)
                lines = list(mall.store.state.receipts.values())[-1]['lines']
                self.assertEqual([(line['quantity'], line['unit_price']) for line in lines], [(1, low), (1, high)])
                sent -= low+high
                self.assertEqual(market_fixture.error(case.buy(4278, shelf, total_cap-low_cap-1, sequence=shelf+200000)), 0)
                sent -= (total_cap-low_cap-1)*high
                self.assertEqual(next(i.count for i in mall.store.state.items if i.template_id == 1801578), sent)
                saved = mall.store.path.read_bytes()
                self.assertLess(market_fixture.error(case.buy(4278, shelf, sequence=shelf+300000)), 0)
                self.assertEqual(market_fixture.error(case.buy(4278, shelf, 2, sequence=shelf+100000)), 0)
                self.assertEqual(mall.store.path.read_bytes(), saved)
                self.assertEqual(limit_rows([case.market.limits()])[shelf][0], total_cap)
        now = datetime(2027, 1, 1, 0, 1, tzinfo=LOCAL_TIME).timestamp()
        saved = mall.store.path.read_bytes()
        self.assertEqual(market_fixture.error(case.buy(4278, 40369, 2, sequence=140369)), 0)
        self.assertEqual(mall.store.path.read_bytes(), saved)
        self.assertEqual(limit_rows([case.market.limits()])[40369][0], 0)
        self.assertEqual(market_fixture.error(case.buy(4278, 40369, sequence=500001)), 0)
        self.assertEqual(next(i.count for i in mall.store.state.items if i.template_id == 1801578), sent-18)
        self.assertEqual(limit_rows([case.market.limits()])[24506][0], 0)
        self.assertEqual(market_fixture.error(case.buy(4278, 24506, sequence=500002)), 0)
        self.assertEqual(next(i.count for i in mall.store.state.items if i.template_id == 1801578), sent-21)
        self.assertEqual(next(i.count for i in mall.store.state.items if i.template_id == 3333051), 71)

    def test_simultaneous_boundary_orders_share_the_same_purchased_count(self):
        case = market_fixture.MarketTests()
        case.setUpClass()
        case.setUp()
        self.addCleanup(case.tearDown)
        mall = case.mall
        case.save_bag([NormalItem(1801578, 401, 200, 0, flags=1)])
        case.open(4278)
        self.assertEqual(market_fixture.error(case.buy(4278, 40369, 5)), 0)
        with ThreadPoolExecutor(max_workers=2) as executor:
            jobs = [executor.submit(case.buy, 4278, 40369, 1, flow) for flow in (101, 102)]
            codes = [market_fixture.error(job.result()) for job in jobs]
        self.assertEqual(codes, [0, 0])
        self.assertEqual(next(i.count for i in mall.store.state.items if i.template_id == 1801578), 67)
        self.assertEqual(limit_rows([case.market.limits()])[40369][0], 7)

    def test_mall_gifts_fund_four_tiered_shelves_and_real_growth_consumers(self):
        case = SessionFixture()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=200)
        save_roles(case.root / 'offline_roles.json', [role])
        session = case.fresh()
        case.login(session)
        case.select(session, role)
        actor = role['actor_id']
        mall = session.active[2]
        state = copy.deepcopy(mall.store.state)
        state.wallets['points'] = 100000
        mall.store._commit(state)
        mall._restore()
        time = 100.0
        flow = 100
        session.gifts.clock = lambda: time

        def call(mid, payload):
            nonlocal flow
            flow += 1
            return session.handle_request(mid, request(actor, mid, flow, payload))

        def use(tid, index=None):
            nonlocal flow, time
            item = next(i for i in mall.store.state.items if i.template_id == tid)
            flow += 1
            time += 1
            indices = () if index is None else (index,)
            raw = use_item(tick=flow, slot=item.position, actor=actor, indices=indices,
                           amounts=(1,)*len(indices))
            self.assertEqual(result(session.handle_request(0x3e80, raw), 0x3e81, 13), 0, tid)

        buy = checkout([(10651, 3, 86400, 0)], tick=flow, actor=actor)
        self.assertEqual(result(session.handle_request(0x3a6b, buy), 0x3a6c), 0)
        for _ in range(3):
            use(2491279)
        call(0x37de, struct.pack('>BQI', 1, 0, 4278))
        for shelf, count in ((40369, 1), (24505, 3), (42408, 3), (40370, 3)):
            self.assertEqual(market_fixture.error(call(0x37de, struct.pack('>BQIiI', 2, 0, 4278, shelf, count))), 0)
        self.assertEqual(next(i.count for i in mall.store.state.items if i.template_id == 1801578), 3)

        use(1002401)
        for box, shenbing, materials in (
            (2491243, 20, (1081901, 1081902, 1081903)),
            (2491403, 25, (1082601, 1082602, 1082603)),
            (2491401, 26, (1082701, 1082702, 1082703)),
        ):
            for index, template in enumerate(materials):
                use(box, index)
                item = next(i for i in mall.store.state.items if i.template_id == template)
                self.assertEqual((item.flags, item.count), (1, 1))
            self.assertEqual(result(call(0x76c1, struct.pack('>i', shenbing)), 0x76c2), 0)
            self.assertFalse(any(i.template_id in materials for i in mall.store.state.items))
            self.assertIn(shenbing, mall.store.state.shenbing['rows'])

        use(2491169, 0)
        use(2491169, 0)
        use(2491169, 1)
        for box, templates in ((45110005, (45002601, 45002701)), (45110004, (45002401, 45002501))):
            for index, template in enumerate(templates):
                use(box, index)
                item = next(i for i in mall.store.state.items if i.template_id == template)
                self.assertEqual((item.flags, item.count), (1, 1))
                use(template)
                self.assertFalse(any(i.template_id == template for i in mall.store.state.items))
        self.assertEqual({k:mall.store.state.cultivation['jingwei']['bag'][k] for k in ('2401','2501','2601','2701')},
                         {'2401':1, '2501':1, '2601':1, '2701':1})

        cold = case.fresh()
        case.login(cold)
        case.select(cold, role)
        restored = cold.active[2].store.state
        self.assertEqual(restored.cultivation['jingwei'], mall.store.state.cultivation['jingwei'])
        self.assertEqual(restored.shenbing, mall.store.state.shenbing)
