"""Original purchase, batch opening, reward intervals, and 60-opening progress."""
from collections import Counter
from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

from gift_pity_rules import CONTROL, DROP, GIFT, QUERY, SNAPSHOT
from fashion_dye_catalog import catalog as dye_catalog
from fashion_protocol import build_set_wire
from mall_period_policy import LOCAL_TIME
from native_fashion import Fashion
from native_items import NormalItem
from native_market import Market
from native_role_store import save_roles
from role_appearance_protocol import decode_avatar, encode_avatar
from role_fashion_projection import project_role_fashion
from static import test_campaign_coin_exchange as exchange
from static import test_career_session_integration as roles
from static import test_native_gifts as gifts
from static import test_native_mall as mall_requests
from static import test_native_market as market_tests
from static import test_native_fashion_advance as fashion
from static.mall.emulate_empty_actor import CPU, OUTPUT


def query(actor, kind):
    return struct.pack('>IIIIQIi', 32, QUERY, 0, 92, actor, QUERY, kind)


def progress(packets):
    return next(p[12:] for p in packets if roles.op(p) == SNAPSHOT)


def stock(state):
    result = Counter()
    for item in state.items:
        result[item.template_id] += item.count if isinstance(item, NormalItem) else 1
    return result


class HuanyiGiftTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        gifts.GiftTests.setUpClass()

    def test_mall_purchase_then_59_relogin_60_and_use_bound_dust(self):
        case = roles.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=150)
        save_roles(case.root / 'offline_roles.json', [role])
        actor = role['actor_id']

        def enter():
            session = case.fresh()
            case.login(session)
            case.select(session, role)
            return session, session.active[2].store

        session, store = enter()
        points = store.state.wallets['points']
        raw = mall_requests.request([(10486, 99, 65340, 0)], actor=actor)
        packet = next(p for p in session.handle_request(0x3a6b, raw) if roles.op(p) == 0x3a6c)
        self.assertEqual(struct.unpack_from('>i', packet, 12)[0], 0)
        self.assertEqual((points-store.state.wallets['points'], stock(store.state)[GIFT]), (65340, 99))
        old_doc = json.loads(store.path.read_bytes())
        old_doc['version'] = 132
        # 132版尚无248版新增的成就存档字段。
        del old_doc['achievements']
        store.path.write_text(json.dumps(old_doc), encoding='utf8')
        session, store = enter()
        self.assertEqual(store.state.gift_pity, {})

        raw_query = query(actor, 1)
        decoder = CPU(raw_query[28:])
        self.assertEqual(decoder.run(0x38f24d0), (0, 4))
        self.assertEqual(decoder.read(OUTPUT, 4), 1)
        self.assertEqual(progress(session.handle_request(QUERY, raw_query)), struct.pack('>ii', 1, 0))
        for kind in (2, 3):
            self.assertEqual(progress(session.handle_request(QUERY, query(actor, kind))), struct.pack('>ii', kind, 0))
        session.gifts.randbelow = lambda n: 0
        gift = next(i for i in store.state.items if i.template_id == GIFT)
        first = gifts.request(201, gift.position, actor, batch=59)
        packets = session.handle_request(0x3e80, first)
        self.assertEqual(gifts.error(packets), 0)
        self.assertEqual(progress(packets), struct.pack('>iiHHH', 1, 1, DROP, 59, 0))
        self.assertEqual((stock(store.state)[1801584], stock(store.state)[GIFT]), (59, 40))
        saved = store.path.read_bytes()
        session.gifts.randbelow = lambda n: self.fail('replayed request drew again')
        self.assertEqual(progress(session.handle_request(0x3e80, first)), struct.pack('>iiHHH', 1, 1, DROP, 59, 0))
        self.assertEqual(store.path.read_bytes(), saved)

        session, store = enter()
        wire = progress(session.handle_request(QUERY, raw_query))
        decoder = CPU(wire)
        self.assertEqual(decoder.run(0x3c579d0), (0, 14))
        self.assertEqual(tuple(decoder.read(OUTPUT+offset, 2) for offset in (8, 10, 12)), (DROP, 59, 0))
        session.gifts.randbelow = lambda n: self.fail('guaranteed opening called RNG')
        packets = session.handle_request(0x3e80, gifts.request(202, gift.position, actor))
        self.assertEqual(gifts.error(packets), 0)
        self.assertEqual(progress(packets), struct.pack('>iiHHH', 1, 1, DROP, 0, 1))
        self.assertEqual((stock(store.state)[180936], stock(store.state)[GIFT]), (1, 39))
        learned = session.handle_request(0x48a, fashion.advance_request(actor, 5020, tick=203))
        self.assertEqual(fashion.result(learned, 9), (0, 9, 5020, 0, 1, 1, 851))
        self.assertEqual(stock(store.state)[180936], 0)
        session.gifts.randbelow = lambda n: 999
        packets = session.handle_request(0x3e80, gifts.request(204, gift.position, actor))
        self.assertEqual(gifts.error(packets), 0)
        self.assertEqual(progress(packets), struct.pack('>iiHHH', 1, 1, DROP, 1, 1))
        rare = next(i for i in store.state.items if i.template_id == 20200924)
        self.assertEqual(rare.flags & 1, 1)
        self.assertEqual(gifts.error(session.handle_request(0x3e80, gifts.request(205, rare.position, actor))), 0)
        self.assertEqual((stock(store.state)[20200924], stock(store.state)[180936]), (0, 1))
        session, store = enter()
        self.assertEqual(store.state.gift_pity, {str(DROP): [1, 1]})
        self.assertEqual((store.state.wallets['points'], stock(store.state)[GIFT]), (points-65340, 38))
        session.handle_request(0x37de, exchange.request(actor, 1, 4215))
        order = exchange.request(actor, 2, 4215, shelf=16243, sequence=206)
        self.assertEqual(market_tests.error(session.handle_request(0x37de, order)), 0)
        self.assertEqual((stock(store.state)[1801584], stock(store.state)[2490689]), (45, 1))
        session.gifts.randbelow = lambda n: 330
        self.assertEqual(gifts.error(session.handle_request(0x3e80, gifts.request(207, gift.position, actor, batch=3))), 0)
        session.handle_request(0x37de, exchange.request(actor, 1, 4278))
        order = exchange.request(actor, 2, 4278, shelf=16327, sequence=208)
        self.assertEqual(market_tests.error(session.handle_request(0x37de, order)), 0)
        self.assertEqual((stock(store.state)[1801578], stock(store.state)[1801612]), (0, 1))

    def test_all_fifteen_hair_dye_sand_shelves_and_original_weekly_reset(self):
        case = gifts.GiftTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        mall = case.attach([NormalItem(1801584, 5, 4500, 7, flags=1)])
        store = mall.store
        actor = mall.actor
        now = [datetime(2026, 11, 15, 23, 59, tzinfo=LOCAL_TIME).timestamp()]
        store.wall_clock = lambda: now[0]
        market = Market(mall, 'hair-dye-test', lambda *a, **kw: None, role=gifts.ROLE)
        source = Path(__file__).resolve().parents[1]/'static/market/fashion_dye_sand_original_shelves_20261119.json'
        rows = json.loads(source.read_bytes())['original_shelves']
        self.assertEqual(len(rows), 15)
        fid = 4047
        wardrobe = Fashion(mall, dict(gifts.ROLE, model='00000000'), lambda *a, **kw: None)
        outfit = [0]*35
        outfit[17] = fid
        wardrobe.commit(owned={fid:0}, sets={1:build_set_wire(outfit).hex()}, active=1)
        dyes = dye_catalog()
        configs = {dyes['colors'][cid]['item']: cid for cid in dyes['basic'][(fid, 0)]['configs']}
        opened = market.handle_request(0x37de, exchange.request(actor, 1, 4215))
        self.assertEqual(exchange.personal_limits(opened)[16243][0], 0)
        for row in rows:
            with self.subTest(shelf=row['dwID']):
                sid, tid = row['dwID'], row['dwItemID']
                limit = row['nPersonalLimit']
                amount = limit or 10
                before = stock(store.state)[1801584]
                order = exchange.request(actor, 2, 4215, shelf=sid, count=amount, sequence=sid)
                response = market.handle_request(0x37de, order)
                self.assertEqual(market_tests.error(response), 0)
                self.assertEqual(before-stock(store.state)[1801584], amount*row['nCost1Param1'])
                item = next(i for i in store.state.items if i.template_id == tid)
                self.assertEqual((item.count, item.flags & 1), (amount, 1))
                if limit:
                    self.assertEqual(exchange.personal_limits(response)[sid][0], limit)
                    saved = store.path.read_bytes()
                    overflow = exchange.request(actor, 2, 4215, shelf=sid, sequence=sid+100000)
                    self.assertLess(market_tests.error(market.handle_request(0x37de, overflow)), 0)
                    self.assertEqual(store.path.read_bytes(), saved)
                dye = struct.pack('>Bi', 2, configs[tid]) + bytes(33)
                body = struct.pack('>iiiBB', 1, fid, 0, 0, 1) + dye + struct.pack('>i', 77)
                dye_request = fashion.wardrobe_request(actor, 5, body, sid)
                dyed = wardrobe.handle_request(0x48a, dye_request)
                ack = next(p for p in dyed if roles.op(p)==0x48b and p[16]==5)
                self.assertEqual(struct.unpack_from('>i', ack, 12)[0], 0)
                self.assertEqual(stock(store.state)[tid], amount-10)
                projection = project_role_fashion(store.state, now=now[0])
                avatar = encode_avatar(projection['equipment'], dyes=projection['equip_dyes'])
                self.assertEqual(decode_avatar(avatar)['dyes'], projection['equip_dyes'])
                self.assertIn(dye, [entry[2] for entry in projection['equip_dyes']])
        cold = case.attach()
        cold.store.wall_clock = lambda: now[0]
        self.assertEqual(cold.store.state.fashion_dyes, store.state.fashion_dyes)
        new = Market(cold, 'hair-dye-relogin', lambda *a, **kw: None, role=gifts.ROLE)
        now[0] = datetime(2026, 11, 16, 0, 0, 59, tzinfo=LOCAL_TIME).timestamp()
        result = new.handle_request(0x37de, exchange.request(actor, 1, 4215))
        self.assertEqual(exchange.personal_limits(result)[16243][0], 20)
        now[0] += 1
        self.assertEqual(next(row['bought'] for row in new.limit_rows() if row['shelf_id']==16243), 0)
        order = exchange.request(actor, 2, 4215, shelf=16243, sequence=16244)
        saved = cold.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated dye save fault')):
            with self.assertRaisesRegex(OSError, 'isolated dye save fault'):
                new.handle_request(0x37de, order)
        self.assertEqual(cold.store.path.read_bytes(), saved)
        self.assertEqual(exchange.personal_limits(new.handle_request(0x37de, order))[16243][0], 1)

    def test_batch_99_has_one_reward_per_box_and_resets_on_early_bound_dust(self):
        case = gifts.GiftTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        mall = case.attach([NormalItem(GIFT, 5, 99, 7, flags=1)])
        handler = case.handler_for(mall)
        tickets = iter([0]*3 + [994] + [0]*94)
        handler.randbelow = lambda n: next(tickets)
        packets = handler.handle_request(0x3e80, gifts.request(batch=99))
        self.assertEqual(gifts.error(packets), 0)
        self.assertEqual(stock(mall.store.state), Counter({1801584: 97, 180936: 2}))
        self.assertEqual(mall.store.state.gift_pity, {str(DROP): [35, 2]})
        opened = next(event for key, event in case.events if key == 'gift_opened')
        self.assertEqual(len(opened['weighted_draws']), 99)
        self.assertEqual(sum(row['guaranteed'] for row in opened['weighted_draws']), 1)
        self.assertEqual(opened['weighted_draws'][3],
                         dict(control_id=CONTROL, drop_id=DROP, reward_id=1902996, guaranteed=False))

    def test_both_ends_of_all_nine_intervals_and_both_wallet_rewards(self):
        case = gifts.GiftTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        mall = case.attach([NormalItem(GIFT, 5, 18, 7, flags=1)])
        handler = case.handler_for(mall)
        edges = [0, 179, 180, 329, 330, 449, 450, 649, 650, 803, 804, 963, 964, 993, 994, 998, 999, 999]
        tickets = iter(edges)
        handler.randbelow = lambda n: next(tickets)
        before = dict(mall.store.state.wallets)
        packets = handler.handle_request(0x3e80, gifts.request(batch=18))
        self.assertEqual(gifts.error(packets), 0)
        self.assertEqual(stock(mall.store.state), Counter({
            1801584: 2, 18021000: 2, 1801578: 2, 10701030: 50, 2490973: 2, 180936: 2, 20200924: 2,
        }))
        self.assertTrue(all(i.flags & 1 for i in mall.store.state.items))
        self.assertEqual(mall.store.state.wallets, before | {
            'bound_silver': 6000000, 'bound_points': before['bound_points']+1000,
        })
        money = next(p for p in packets if roles.op(p) == 0x6cd)
        self.assertEqual(struct.unpack_from('>QQ', money, 28), (6000000, before['bound_points']+1000))
        loaded = case.attach()
        self.assertEqual(loaded.store.state.gift_pity, {str(DROP): [2, 2]})
        self.assertEqual(loaded.store.state.wallets, mall.store.state.wallets)

    def test_full_bag_failed_save_stale_and_wallet_cap_never_advance_or_consume(self):
        case = gifts.GiftTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        other_items = [NormalItem(2002018, 100+i, 1, i) for i in range(32) if i != 7]
        mall = case.attach([*other_items, NormalItem(GIFT, 5, 3, 7, flags=1)])
        handler = case.handler_for(mall)
        store = mall.store
        state = deepcopy(store.state)
        state.gift_pity[str(DROP)] = [59, 0]
        store._commit(state)
        mall._restore()
        saved = store.path.read_bytes()
        request = gifts.request()
        self.assertLess(gifts.error(handler.handle_request(0x3e80, request)), 0)
        self.assertEqual(store.path.read_bytes(), saved)
        state = deepcopy(store.state)
        state.items.pop(0)
        store._commit(state)
        mall._restore()
        saved = store.path.read_bytes()
        stale = case.handler_for(case.attach())
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated save failure')):
            io_failed = handler.handle_request(0x3e80, request)
            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(store.state.gift_pity, {str(DROP): [59, 0]})
        self.assertEqual(gifts.error(handler.handle_request(0x3e80, request)), 0)
        saved = store.path.read_bytes()
        self.assertLess(gifts.error(stale.handle_request(0x3e80, gifts.request(tick=2))), 0)
        self.assertEqual(store.path.read_bytes(), saved)
        state = deepcopy(store.state)
        state.wallets['bound_silver'] = 500000000000
        store._commit(state)
        mall._restore()
        saved = store.path.read_bytes()
        handler.randbelow = lambda n: 650
        self.assertLess(gifts.error(handler.handle_request(0x3e80, gifts.request(tick=3))), 0)
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual((store.state.gift_pity, stock(store.state)[GIFT]), ({str(DROP): [0, 1]}, 2))
