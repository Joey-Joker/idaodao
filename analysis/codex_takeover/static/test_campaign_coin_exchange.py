"""Exercise the original activity coin shop links, stock, and exchanges with temporary saves."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import struct
import time
import unittest
from unittest.mock import patch

from native_items import NormalItem
from native_market import (HAIR_DYE_TOKEN_EXCHANGE_CATALOG, LEGACY_EVENT_EXCHANGE_CATALOG,
                           PENGUIN_RACE_EXCHANGE_CATALOG, VOUCHER_REDEMPTION_CATALOG,
                           campaign_exchange_catalog)
from native_purchase_store import Offer
from native_role_store import save_roles
from static.mall.emulate_empty_actor import CPU
from static import test_career_session_integration as roles
from static import test_native_gifts as gifts
from static import test_native_mall as mall
from static import test_native_market as market


def request(actor, action, shop, *, shelf=0, count=1, sequence=1):
    body = struct.pack('>BQI', action, 0, shop)
    if action == 2:
        body += struct.pack('>iI', shelf, count)
    return struct.pack('>IIIIQI', 28 + len(body), 0x37de, 0, sequence, actor, 0x37de) + body


def personal_limits(replies):
    packet = next(p for p in replies if roles.op(p) == 0x37dd and p[12] == 7)
    rows = list(struct.iter_unpack('>iIiii', packet[17:]))
    assert len(rows) == struct.unpack_from('>i', packet, 13)[0]
    return {shelf: (bought, refresh, previous, stock) for shelf, bought, refresh, previous, stock in rows}


class CampaignCoinExchangeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        market.MarketTests.setUpClass()

    def test_linggu_coin_original_shelves_costs_binding_and_condition(self):
        case = market.MarketTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        store = case.mall.store
        baseline = deepcopy(store.state)
        path = Path(__file__).parent / 'mall/linggu_coin_original_shop_shelves_20261119.json'
        original = json.loads(path.read_bytes())
        shop, coin = 4332, original['coin']
        attached = [row for row in original['matched_shelves'] if row['dwShopIDArray'] == [shop]]
        opened = case.market.handle_request(0x37de, request(store.actor, 1, shop))
        self.assertEqual(struct.unpack_from('>BQIi', opened[0], 12), (1, 0, shop, 0))
        self.assertEqual(CPU(opened[0][13:]).run(0x3a64010), (0, len(opened[0]) - 13))
        self.assertEqual([row.shelf_id for row in case.market.stocks(shop)], [row['dwID'] for row in attached])
        self.assertEqual(len(attached), 15)
        for row in attached:
            shelf, item = row['dwID'], row['dwItemID']
            cost, quantity = row['nCost1Param1'], row['nPackNum']
            with self.subTest(shelf=shelf):
                state = deepcopy(baseline)
                state.items = [NormalItem(coin, state.next_guid, cost, 0, flags=1)]
                state.next_guid += 1
                store._commit(state)
                case.mall._restore()
                saved = store.path.read_bytes()
                order = request(store.actor, 2, shop, shelf=shelf, sequence=shelf)
                replies = case.market.handle_request(0x37de, order)
                if row['buyCondition']:
                    self.assertEqual(shelf, 17638)
                    self.assertLess(market.error(replies), 0)
                    self.assertEqual(store.path.read_bytes(), saved)
                    continue
                self.assertEqual(market.error(replies), 0)
                self.assertEqual(personal_limits(replies)[shelf], (1, 0, 0, 0))
                self.assertEqual(case.market.offers[shelf].purchase_limit, row['nPersonalLimit'])
                self.assertEqual(store.state.wallets, baseline.wallets)
                self.assertTrue(all(i.template_id == item and i.flags & 1 for i in store.state.items))
                self.assertEqual(sum(i.count if isinstance(i, NormalItem) else 1 for i in store.state.items), quantity)
        for shelf in (17624, 17631):
            self.assertNotIn(shelf, case.market.offers)

    def test_linggu_avatar_requires_committed_openings_and_is_limited_once(self):
        from native_avatar_frame import FRAME, ITEM, SET_REQUEST, SET_RESULT, SYNC
        from static.mall.emulate_empty_actor import OUTPUT
        from static.test_mall_voucher_exchange import request as native_request
        from wardrobe_achievements import LINGGU_ACHIEVEMENT, LINGGU_OPEN_AT

        case = roles.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=150)
        save_roles(case.root/'offline_roles.json', [role])
        actor = role['actor_id']
        wall = LINGGU_OPEN_AT - 1
        monotonic = 1000000

        def enter():
            session = case.fresh()
            case.login(session)
            case.select(session, role)
            session.advance_ranking = lambda: None
            store = session.active[2].store
            store.wall_clock = lambda: wall
            store.mono_clock = session.gifts.clock = lambda: monotonic
            session.gifts.randbelow = lambda maximum: maximum - 1
            return session, store

        session, store = enter()

        def send(mid, seq, body):
            return session.handle_request(mid, native_request(actor, mid, seq, body))

        def count(item):
            return sum(i.count for i in store.state.items if i.template_id == item)

        def claim(seq):
            packets = send(0x1d6d, seq, struct.pack('>I', LINGGU_ACHIEVEMENT))
            return struct.unpack_from('>IiI', next(p for p in packets if roles.op(p) == 0x1d6e), 12)

        def buy(seq):
            packets = session.handle_request(0x3a6b, mall.request([(10525, 50, 44000, 0)], tick=seq, actor=actor))
            return struct.unpack_from('>i', next(p for p in packets if roles.op(p) == 0x3a6c), 12)[0]

        def loaded(seq):
            return send(0xd47, seq, struct.pack('>III', session.travel.location['map_id'], 0, 0))

        def requirement_sent(packets):
            return any(14270 in struct.unpack_from(f'>{(len(p)-16)//4}I', p, 16)
                       for p in packets if roles.op(p) == 0x1d79)

        def select_frame(seq, value):
            packets = send(SET_REQUEST, seq, struct.pack('>i', value))
            self.assertEqual([roles.op(packet) for packet in packets], [SET_RESULT])
            return struct.unpack('>ii', packets[0][12:])

        def synced_frame(packets, expected):
            data = next(packet[12:] for packet in packets if roles.op(packet) == SYNC)
            decoded = CPU(data)
            self.assertEqual(decoded.run(0x3908b50), (0, len(data)))
            self.assertEqual([decoded.read(OUTPUT + off, 4) for off in (0x408, 0x40c, 0x410, 0x414)],
                             [1, expected, FRAME, 0])
            self.assertEqual([decoded.read(OUTPUT + off, 4) for off in (0x102c, 0x1030, 0x1034)],
                             [2, 9170, 9001])

        wall = 1693954800
        self.assertEqual(buy(6200), 0)
        saved = store.path.read_bytes()
        self.assertLess(buy(6201), 0)
        self.assertEqual(store.path.read_bytes(), saved)
        wall += 7 * 86400
        self.assertEqual(buy(6202), 0)
        self.assertEqual(count(2491128), 100)
        self.assertLess(claim(6203)[1], 0)

        wall = LINGGU_OPEN_AT - 1
        session.handle_request(0x37de, request(actor, 1, 4332))
        position = next(i.position for i in store.state.items if i.template_id == 2491128)
        first = gifts.request(6204, position, actor, batch=99)
        result = session.handle_request(0x3e80, first)
        self.assertEqual(gifts.error(result), 0)
        self.assertFalse(requirement_sent(result))
        self.assertEqual(count(2491129), 198)
        locked = request(actor, 2, 4332, shelf=17638, sequence=6205)
        saved = store.path.read_bytes()
        self.assertEqual(gifts.error(session.handle_request(0x3e80, first)), 0)
        self.assertLess(claim(6206)[1], 0)
        replies = session.handle_request(0x37de, locked)
        self.assertLess(market.error(replies), 0)
        self.assertIn('9.20后且开启100个铃鼓吟咏礼解锁'.encode(), b''.join(replies))
        self.assertEqual(store.path.read_bytes(), saved)
        wall = LINGGU_OPEN_AT
        self.assertLess(claim(6216)[1], 0)
        self.assertEqual(store.path.read_bytes(), saved)
        wall = LINGGU_OPEN_AT - 1

        monotonic += 1
        last = gifts.request(6207, position, actor, batch=1)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated gift commit failure')):
            io_failed = session.handle_request(0x3e80, last)
            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
        self.assertEqual(store.path.read_bytes(), saved)
        result = session.handle_request(0x3e80, last)
        self.assertEqual(gifts.error(result), 0)
        self.assertFalse(requirement_sent(result))
        self.assertLess(claim(6208)[1], 0)
        self.assertEqual(count(2491129), 200)

        wall = LINGGU_OPEN_AT
        self.assertTrue(requirement_sent(session.handle_request(0x3e80, last)))
        wall = time.time()
        session, store = enter()
        self.assertTrue(requirement_sent(loaded(6209)))
        session.handle_request(0x37de, request(actor, 1, 4332))
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated achievement commit failure')):
            self.assertLess(claim(6210)[1], 0)
        self.assertLess(market.error(session.handle_request(0x37de, locked)), 0)
        self.assertEqual(claim(6211), (LINGGU_ACHIEVEMENT, 0, int(wall)))
        saved = store.path.read_bytes()
        self.assertEqual(claim(6212), (LINGGU_ACHIEVEMENT, 0, int(wall)))
        self.assertEqual(store.path.read_bytes(), saved)
        result = session.handle_request(0x37de, locked)
        self.assertEqual(market.error(result), 0)
        self.assertEqual(personal_limits(result)[17638], (1, 0, 0, 0))
        self.assertEqual((count(2491129), count(2491130)), (180, 1))
        item = next(i for i in store.state.items if i.template_id == 2491130)
        self.assertEqual(item.flags & 1, 1)
        saved = store.path.read_bytes()
        self.assertEqual(market.error(session.handle_request(0x37de, locked)), 0)
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(gifts.error(session.handle_request(0x3e80, gifts.request(6213, item.position, actor))), 0)
        self.assertEqual((count(2491130), count(ITEM)), (0, 1))
        proposed = deepcopy(store.state)
        proposed.head_print = dict(owned=[9170], shown=[9170, 0, 0], timed={'9001': int(wall) + 86400})
        store._commit(proposed)
        old = json.loads(store.path.read_bytes())
        self.assertNotIn('avatar_frame', old)
        old['version'] = 154
        old.pop('achievements', None)
        store.path.write_text(json.dumps(old), encoding='utf-8')

        session, store = enter()
        sync = next(p for p in loaded(6214) if roles.op(p) == 0x1d6b)
        rows, = struct.unpack_from('>I', sync, 20)
        self.assertIn((LINGGU_ACHIEVEMENT, int(wall)), tuple(struct.iter_unpack('>II', sync[24:24 + rows*8])))
        opened = session.handle_request(0x37de, request(actor, 1, 4332))
        self.assertEqual(personal_limits(opened)[17638], (1, 0, 0, 0))
        self.assertLess(market.error(session.handle_request(0x37de, request(actor, 2, 4332, shelf=17638,
                                                                          sequence=6215))), 0)
        self.assertEqual((count(2491129), count(ITEM)), (180, 1))
        self.assertFalse(store.state.avatar_frame)
        self.assertLess(select_frame(6217, FRAME)[0], 0)
        self.assertEqual(session.handle_request(SET_REQUEST,
            native_request(actor + 1, SET_REQUEST, 6218, struct.pack('>i', FRAME))), [])
        item = next(i for i in store.state.items if i.template_id == ITEM)
        unlock = gifts.request(6219, item.position, actor)
        saved = store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated frame unlock failure')):
            io_failed = session.handle_request(0x3e80, unlock)
            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(count(ITEM), 1)
        replies = session.handle_request(0x3e80, unlock)
        self.assertEqual(gifts.error(replies), 0)
        synced_frame(replies, 0)
        self.assertEqual((count(ITEM), store.state.avatar_frame), (0, dict(owned=[FRAME], shown=0)))

        with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated frame select failure')):
            self.assertLess(select_frame(6220, FRAME)[0], 0)
        self.assertEqual(store.state.avatar_frame, dict(owned=[FRAME], shown=0))
        self.assertLess(select_frame(6221, FRAME + 1)[0], 0)
        self.assertEqual(select_frame(6222, FRAME), (0, FRAME))
        self.assertEqual(select_frame(6223, 0), (0, 0))
        self.assertEqual(select_frame(6224, FRAME), (0, FRAME))
        saved = store.path.read_bytes()
        replay = session.handle_request(0x3e80, unlock)
        self.assertEqual(gifts.error(replay), 0)
        synced_frame(replay, FRAME)
        self.assertEqual(store.path.read_bytes(), saved)

        # A duplicate from isolated inventory must remain in the bag.
        proposed = deepcopy(store.state)
        store._deliver(proposed, Offer('fixture.duplicate.nanfeng.frame', ITEM, 1, 'points', 0, 1), 1)
        store._commit(proposed)
        session.active[2]._restore()
        monotonic += 1
        item = next(i for i in store.state.items if i.template_id == ITEM)
        saved = store.path.read_bytes()
        replies = session.handle_request(0x3e80, gifts.request(6225, item.position, actor))
        self.assertLess(gifts.error(replies), 0)
        self.assertIn('无法重复使用'.encode(), b''.join(replies))
        self.assertEqual(store.path.read_bytes(), saved)
        session, store = enter()
        synced_frame(loaded(6226), FRAME)
        self.assertEqual((count(2491129), count(ITEM), store.state.avatar_frame),
                         (180, 1, dict(owned=[FRAME], shown=FRAME)))
        self.assertEqual(store.state.head_print['shown'], [9170, 0, 0])

    def test_linggu_shards_exchange_and_pay_original_refinement(self):
        from native_zhenpai import base
        from static.test_mall_voucher_exchange import request as native_request

        case = roles.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=150)
        save_roles(case.root/'offline_roles.json', [role])
        session = case.fresh()
        case.login(session)
        case.select(session, role)
        actor = role['actor_id']
        store = session.active[2].store

        def count(item):
            return sum(i.count for i in store.state.items if i.template_id == item)

        definition = base(role['career'], 0, 1)
        self.assertEqual(definition['materials'], [{'template_id': 180932, 'count': 20}])
        proposed = deepcopy(store.state)
        proposed.wallets['bound_silver'] = definition['money']
        store._deliver(proposed, Offer('fixture.linggu.coins', 2491129, 240, 'points', 0, 1), 1)
        store._deliver(proposed, Offer('fixture.zhenpai.stones', 180932, 19, 'points', 0, 1), 1)
        store._commit(proposed)
        session.active[2]._restore()

        session.handle_request(0x37de, request(actor, 1, 4332, sequence=6290))
        fragments = request(actor, 2, 4332, shelf=17634, count=10, sequence=6291)
        self.assertEqual(market.error(session.handle_request(0x37de, fragments)), 0)
        self.assertEqual((count(2491129), count(180909)), (0, 10))
        opened = session.handle_request(0x37de, request(actor, 1, 4316, sequence=6292))
        panel = opened[0]
        self.assertEqual(struct.unpack_from('>BQIi', panel, 12), (1, 0, 4316, 0))
        self.assertEqual(struct.unpack_from('>Ii', panel, 43), (1, 17187))
        self.assertEqual(CPU(panel[13:]).run(0x3a64010), (0, len(panel) - 13))
        saved = store.path.read_bytes()
        insufficient = request(actor, 2, 4316, shelf=17187, count=2, sequence=6293)
        self.assertLess(market.error(session.handle_request(0x37de, insufficient)), 0)
        self.assertEqual(store.path.read_bytes(), saved)
        exchange = request(actor, 2, 4316, shelf=17187, sequence=6294)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated shard exchange failure')):
            with self.assertRaisesRegex(OSError, 'isolated shard exchange failure'):
                session.handle_request(0x37de, exchange)
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(market.error(session.handle_request(0x37de, exchange)), 0)
        self.assertEqual((count(180909), count(180932)), (0, 20))
        self.assertTrue(all(i.flags & 1 for i in store.state.items if i.template_id == 180932))

        refine = native_request(actor, 0x45eb, 6295, struct.pack('>i', 0))
        packets = session.handle_request(0x45eb, refine)
        result = next(p for p in packets if roles.op(p) == 0x45ec)
        self.assertEqual(struct.unpack_from('>i', result, 12)[0], 0)
        self.assertEqual((count(180932), store.state.wallets['bound_silver']), (0, 0))
        expected = {'slots': {'0': dict(group=definition['group'], level=1, cuixing=False)}}
        self.assertEqual(store.state.cultivation['zhenpai'], expected)
        self.assertEqual(store.state.fashion_owned[definition['fashion']], 0)
        saved = store.path.read_bytes()
        self.assertEqual(market.error(session.handle_request(0x37de, exchange)), 0)
        self.assertEqual(store.path.read_bytes(), saved)
        restored = case.fresh()
        case.login(restored)
        case.select(restored, role)
        self.assertEqual(restored.active[2].store.state.cultivation['zhenpai'], expected)

    def test_mall_li_xia_reward_feeds_original_fashion_material_exchange(self):
        case = roles.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=150)
        save_roles(case.root/'offline_roles.json', [role])
        session = case.fresh()
        case.login(session)
        case.select(session, role)
        actor = role['actor_id']
        store = session.active[2].store
        store.wall_clock = lambda: 1795053600

        def stock(tid):
            return sum(i.count for i in store.state.items if i.template_id == tid)

        buy = mall.request([(10692, 1, 19800, 0)], actor=actor)
        result = next(p for p in session.handle_request(0x3a6b, buy) if roles.op(p) == 0x3a6c)
        self.assertEqual(struct.unpack_from('>i', result, 12), (0,))
        self.assertEqual(stock(2491325), 5)
        balances = dict(store.state.wallets)
        session.handle_request(0x37de, request(actor, 1, 4369))
        material = request(actor, 2, 4369, shelf=41052, sequence=41052)
        saved = store.path.read_bytes()
        self.assertLess(market.error(session.handle_request(0x37de, material)), 0)
        self.assertEqual(store.path.read_bytes(), saved)

        state = deepcopy(store.state)
        store._deliver(state, Offer('fixture.li.xia.balance', 2491325, 75, 'points', 0, 0), 1)
        store._commit(state)
        session.active[2]._restore()
        self.assertEqual(market.error(session.handle_request(0x37de, material)), 0)
        self.assertEqual((stock(2491325), stock(180933)), (0, 1))

        opened = session.handle_request(0x37de, request(actor, 1, 4321))
        panel = opened[0]
        self.assertEqual(struct.unpack_from('>BQIi', panel, 12), (1, 0, 4321, 0))
        self.assertEqual(struct.unpack_from('>Ii', panel, 43), (1, 17265))
        self.assertEqual(CPU(panel[13:]).run(0x3a64010), (0, len(panel) - 13))
        self.assertEqual(personal_limits(opened)[17265], (0, 0, 0, 0))
        order = request(actor, 2, 4321, shelf=17265, sequence=17265)
        saved = store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated fashion material save failure')):
            with self.assertRaisesRegex(OSError, 'isolated fashion material save failure'):
                session.handle_request(0x37de, order)
        self.assertEqual(store.path.read_bytes(), saved)
        replies = session.handle_request(0x37de, order)
        self.assertEqual(market.error(replies), 0)
        result = next(p for p in replies if roles.op(p) == 0x37dd and p[12] == 2)
        self.assertEqual(CPU(result[13:]).run(0x3a64820), (0, len(result) - 13))
        self.assertEqual(personal_limits(replies)[17265], (1, 0, 0, 0))
        dust = next(i for i in store.state.items if i.template_id == 180936)
        self.assertEqual((stock(180933), dust.count, dust.flags & 1), (0, 1, 1))
        saved = store.path.read_bytes()
        self.assertEqual(market.error(session.handle_request(0x37de, order)), 0)
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertLess(market.error(session.handle_request(0x37de,
            request(actor, 2, 4321, shelf=17265, sequence=17266))), 0)

        state = deepcopy(store.state)
        store._deliver(state, Offer('fixture.fashion.exchange.limit', 180933, 10, 'points', 0, 1), 1)
        store._commit(state)
        session.active[2]._restore()
        replies = session.handle_request(0x37de, request(actor, 2, 4321, shelf=17265, count=9, sequence=17267))
        self.assertEqual(market.error(replies), 0)
        self.assertEqual(personal_limits(replies)[17265], (10, 0, 0, 0))
        self.assertEqual((stock(180933), stock(180936)), (1, 10))
        saved = store.path.read_bytes()
        beyond = request(actor, 2, 4321, shelf=17265, sequence=17268)
        self.assertLess(market.error(session.handle_request(0x37de, beyond)), 0)
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(store.state.wallets, balances)

        cold = case.fresh()
        case.login(cold)
        case.select(cold, role)
        cold_store = cold.active[2].store
        cold_store.wall_clock = lambda: 1795053600 + 35 * 86400
        opened = cold.handle_request(0x37de, request(actor, 1, 4321))
        self.assertEqual(personal_limits(opened)[17265], (10, 0, 0, 0))
        self.assertLess(market.error(cold.handle_request(0x37de, beyond)), 0)
        self.assertEqual(cold_store.state.wallets, balances)
        self.assertEqual(sum(i.count for i in cold_store.state.items if i.template_id == 180936), 10)

    def test_original_catalog_exchanges_all_one_hundred_shelves(self):
        self.check_original_catalog_exchanges(campaign_exchange_catalog(), 5, 100)

    def test_legacy_event_coin_original_ordinary_shops_and_all_shelves(self):
        catalog = json.loads(LEGACY_EVENT_EXCHANGE_CATALOG.read_bytes())
        raw = (Path(__file__).resolve().parents[1] / catalog['evidence']['raw_shop_rows']).read_bytes()
        self.assertEqual(sha256(raw).hexdigest(), catalog['evidence']['sha256'])
        specialized = json.loads(raw)['penguin_race_shops']
        self.assertEqual(set(specialized), {'4436', '4437', '4438', '4440'})
        self.assertTrue(set(specialized).isdisjoint(catalog['shops']))
        self.check_original_catalog_exchanges(catalog, 17, 353)

    def test_chunshan_goose_exchange_use_selection_and_expiration(self):
        from native_avatar_frame import (
            BACKGROUND, BACKGROUND_DUPLICATE, BACKGROUND_ITEM, BACKGROUND_SECONDS,
            BACKGROUND_SET_REQUEST, BACKGROUND_SET_RESULT, DEFAULT_BACKGROUND, FRAME, SYNC,
        )
        from static.mall.emulate_empty_actor import OUTPUT, STREAM
        from static.test_mall_voucher_exchange import request as native_request

        case = roles.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = case.session.roles.roles[0]
        actor = role['actor_id']
        wall = int(time.time())
        mono = 10000

        def enter():
            session = case.fresh()
            case.login(session)
            case.select(session, role)
            store = session.active[2].store
            store.wall_clock = lambda: wall
            store.mono_clock = session.gifts.clock = lambda: mono
            return session, store

        def select(seq, style, owner=actor):
            body = struct.pack('>i', style)
            replies = session.handle_request(BACKGROUND_SET_REQUEST,
                native_request(owner, BACKGROUND_SET_REQUEST, seq, body))
            if owner != actor:
                self.assertEqual(replies, [])
                return None
            packet, = replies
            self.assertEqual(roles.op(packet), BACKGROUND_SET_RESULT)
            for mid, payload in ((BACKGROUND_SET_REQUEST, body), (BACKGROUND_SET_RESULT, packet[12:])):
                decoder = CPU(payload)
                decoder.reg.update(rdx=mid, r8=STREAM, r9=1)
                self.assertEqual(decoder.run(0x3b7e5a0), (0, len(payload)))
            return struct.unpack('>ii', packet[12:])

        def sync(packets, expected, frame):
            packet, = (packet for packet in packets if roles.op(packet) == SYNC)
            decoder = CPU(packet[12:])
            decoder.reg.update(rdx=SYNC, r8=STREAM, r9=1)
            self.assertEqual(decoder.run(0x3b7e5a0), (0, len(packet) - 12))
            self.assertEqual(tuple(decoder.read(OUTPUT + offset, 4) for offset in range(0xc24, 0xc34, 4)), expected)
            self.assertEqual(tuple(decoder.read(OUTPUT + offset, 4) for offset in range(0x408, 0x418, 4)), frame)

        def position():
            return next(item.position for item in store.state.items if item.template_id == BACKGROUND_ITEM)

        def login_sync(seq):
            return session.handle_request(0xd47, native_request(actor, 0xd47, seq,
                struct.pack('>III', session.travel.location['map_id'], 0, 0)))

        session, store = enter()
        self.assertLess(select(700, BACKGROUND)[0], 0)
        proposed = deepcopy(store.state)
        store._deliver(proposed, Offer('fixture.goose.coins', 3000685, 200, 'points', 0, 1), 1)
        store._commit(proposed)
        session.active[2]._restore()
        saved = store.path.read_bytes()
        doc = json.loads(saved)
        self.assertNotIn('card_background', doc)
        doc.pop('achievements', None)
        doc.pop('charm', None)
        doc['version'] = 167
        store.path.write_text(json.dumps(doc), encoding='utf-8')

        session, store = enter()
        session.handle_request(0x37de, request(actor, 1, 4357))
        purchase = session.handle_request(0x37de, request(actor, 2, 4357, shelf=40733, sequence=701))
        self.assertEqual(market.error(purchase), 0)
        self.assertEqual(personal_limits(purchase)[40733], (1, 0, 0, 0))
        self.assertEqual(sum(item.count for item in store.state.items if item.template_id == 3000685), 100)
        before = store.path.read_bytes()
        self.assertLess(market.error(session.handle_request(0x37de,
            request(actor, 2, 4357, shelf=40733, sequence=702))), 0)
        self.assertEqual(store.path.read_bytes(), before)

        use = gifts.request(703, position(), actor)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated gift commit failure')):
            io_failed = session.handle_request(0x3e80, use)
            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
        self.assertEqual(store.path.read_bytes(), before)
        unlocked = session.handle_request(0x3e80, use)
        deadline = wall + BACKGROUND_SECONDS
        self.assertEqual(gifts.error(unlocked), 0)
        self.assertEqual(store.state.card_background,
                         dict(owned=[], shown=DEFAULT_BACKGROUND, timed={str(BACKGROUND): deadline}))
        self.assertFalse(any(item.template_id == BACKGROUND_ITEM for item in store.state.items))
        sync(unlocked, (1, DEFAULT_BACKGROUND, BACKGROUND, deadline), (0, 0, 0, 0))

        proposed = deepcopy(store.state)
        proposed.avatar_frame = dict(owned=[FRAME], shown=FRAME)
        store._deliver(proposed, Offer('fixture.goose.replacement', BACKGROUND_ITEM, 1, 'points', 0, 1), 1)
        store._commit(proposed)
        session.active[2]._restore()
        before = store.path.read_bytes()
        self.assertIsNone(select(704, BACKGROUND, actor + 1))
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated selection failure')):
            self.assertLess(select(705, BACKGROUND)[0], 0)
        self.assertEqual(store.path.read_bytes(), before)
        self.assertEqual(select(706, BACKGROUND), (0, BACKGROUND))
        self.assertEqual(select(707, DEFAULT_BACKGROUND), (0, DEFAULT_BACKGROUND))
        self.assertEqual(select(708, BACKGROUND), (0, BACKGROUND))
        before = store.path.read_bytes()
        replay = session.handle_request(0x3e80, use)
        self.assertEqual(gifts.error(replay), 0)
        sync(replay, (1, BACKGROUND, BACKGROUND, deadline), (1, FRAME, FRAME, 0))
        mono += 1
        duplicate = session.handle_request(0x3e80, gifts.request(709, position(), actor))
        self.assertLess(gifts.error(duplicate), 0)
        self.assertIn(BACKGROUND_DUPLICATE.encode(), b''.join(duplicate))
        self.assertEqual(store.path.read_bytes(), before)

        session, store = enter()
        sync(login_sync(710), (1, BACKGROUND, BACKGROUND, deadline), (1, FRAME, FRAME, 0))
        wall = deadline
        self.assertEqual(select(711, BACKGROUND), (-120008, DEFAULT_BACKGROUND))
        session, store = enter()
        sync(login_sync(712), (0, DEFAULT_BACKGROUND, 0, 0), (1, FRAME, FRAME, 0))
        renewed = session.handle_request(0x3e80, gifts.request(713, position(), actor))
        self.assertEqual(gifts.error(renewed), 0)
        sync(renewed, (1, DEFAULT_BACKGROUND, BACKGROUND, deadline + BACKGROUND_SECONDS), (1, FRAME, FRAME, 0))

    def test_penguin_race_item_coin_shops_exchange_every_fixed_shelf(self):
        catalog = json.loads(PENGUIN_RACE_EXCHANGE_CATALOG.read_bytes())
        raw = (Path(__file__).resolve().parents[1] / catalog['evidence']['raw_shop_rows']).read_bytes()
        self.assertEqual(sha256(raw).hexdigest(), catalog['evidence']['sha256'])
        self.check_original_catalog_exchanges(catalog, 4, 106, local_panel=True, excluded={42700})

    def test_ordinary_voucher_redemption_all_supported_shelves(self):
        catalog = json.loads(VOUCHER_REDEMPTION_CATALOG.read_bytes())
        raw = (Path(__file__).resolve().parents[1] / catalog['evidence']['raw_shop_rows']).read_bytes()
        self.assertEqual(sha256(raw).hexdigest(), catalog['evidence']['sha256'])
        season_maps = json.loads(raw)['season_restricted_map_shelves']
        self.assertEqual(len(season_maps), 15)
        self.assertTrue(all(v['original_policy']['expire_type'] == 1 for v in season_maps.values()))
        self.check_original_catalog_exchanges(catalog, 12, 735, excluded=set(map(int, season_maps)))

    def check_original_catalog_exchanges(self, catalog, shop_count, shelf_count, *, local_panel=False, excluded=()):
        case = market.MarketTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        store = case.mall.store
        baseline = deepcopy(store.state)
        source_path = Path(__file__).resolve().parents[1] / catalog['evidence']['raw_shop_rows']
        original = json.loads(source_path.read_bytes())['penguin_race_shops' if local_panel else 'shops']
        self.assertEqual(set(original), set(catalog['shops']))
        shops = list(map(int, original))
        self.assertEqual(len(shops), shop_count)
        if not local_panel:
            for start in range(0, len(shops), 5):
                group = shops[start:start+5]
                grouped = case.market.handle_request(0x37de, market.group(group, actor=store.actor))[0]
                self.assertEqual(struct.unpack_from('>Bii', grouped, 12), (9, 0, len(group)))
                self.assertEqual(CPU(grouped[13:]).run(0x3a64540), (0, len(grouped) - 13))
        verified = 0
        for shop_id, data in original.items():
            shop = int(shop_id)
            rows = [row for row in data['source_shelves'] if row['dwID'] not in excluded]
            if local_panel:
                self.assertNotIn(shop, case.market.opened)
                opened = [case.market.limits()]
            else:
                opened = case.market.handle_request(0x37de, request(store.actor, 1, shop))
                panel = opened[0]
                self.assertEqual(struct.unpack_from('>BQIi', panel, 12), (1, 0, shop, 0))
                self.assertEqual(CPU(panel[13:]).run(0x3a64010), (0, len(panel) - 13))
            stock = {row.shelf_id: row.price[0] for row in case.market.stocks(shop)}
            self.assertEqual(set(stock), {row['dwID'] for row in rows})
            for row in rows:
                shelf, item = row['dwID'], row['dwItemID']
                cost, quantity, limit = row['nCost1Param1'], row['nPackNum'], row['nPersonalLimit']
                coin, = row['nCost1Param2Array']
                with self.subTest(shop=shop, shelf=shelf):
                    self.assertEqual(stock[shelf], cost)
                    self.assertEqual(personal_limits(opened).get(shelf), (0, 0, 0, 0) if limit else None)
                    offer = case.market.offers[shelf]
                    self.assertEqual((offer.template_id, offer.pack_count, offer.currency, offer.unit_price,
                                      offer.flags, offer.purchase_limit), (item, quantity, f'item.{coin}', cost, 1, limit or None))
                    state = deepcopy(baseline)
                    state.items = []
                    store._deliver(state, Offer('fixture.campaign.exchange', coin, cost, 'points', 0, 1), 1)
                    store._commit(state)
                    case.mall._restore()
                    order = request(store.actor, 2, shop, shelf=shelf, sequence=shelf)
                    replies = case.market.handle_request(0x37de, order)
                    self.assertEqual(market.error(replies), 0)
                    if limit:
                        self.assertEqual(personal_limits(replies)[shelf], (1, 0, 0, 0))
                    self.assertEqual(store.state.wallets, baseline.wallets)
                    self.assertTrue(all(i.template_id == item and i.flags & 1 for i in store.state.items))
                    delivered = sum(i.count if isinstance(i, NormalItem) else 1 for i in store.state.items)
                    self.assertEqual(delivered, quantity)
                    verified += 1
        self.assertEqual(verified, shelf_count)

    def test_three_generations_of_half_price_coupons_redeem_after_mall_sale_ends(self):
        from static.test_mall_voucher_exchange import request as native_request

        case = roles.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=150)
        save_roles(case.root/'offline_roles.json', [role])
        session = case.fresh()
        case.login(session)
        case.select(session, role)
        actor = role['actor_id']
        store = session.active[2].store
        windows = json.loads((Path(__file__).parent/'mall/sale_windows_20261112.json').read_bytes())['windows']
        pairs = (
            (4207, (9843, 1801090, 0, 10718, 1001478), (9846, 1801091, 1, 10779, 7101079),
             tuple(range(6100189, 6100193))),
            (4339, (10545, 1801715, 1, 40104, 1001479), (10546, 1801716, 0, 40168, 6007042),
             tuple(range(8101051, 8101055))),
            (4394, (10916, 2491415, 0, 41779, 1001480), (10919, 2491416, 1, 41951, 8101035),
             tuple(range(6100929, 6100933))),
        )

        def stock(tid):
            return sum(getattr(i, 'count', 1) for i in store.state.items if i.template_id == tid)

        collected = set()
        initial = dict(store.state.wallets)
        for shop, clothing, ornament, garments in pairs:
            now = windows[str(clothing[0])]['opens_at']
            store.wall_clock = lambda: now
            cart = [(item[0], 1, price, item[2])
                    for item, price in ((clothing, 10800), (ornament, 5400))]
            packets = session.handle_request(0x3a6b, mall.request(cart, tick=shop, actor=actor))
            self.assertEqual(struct.unpack_from('>i', next(p for p in packets if roles.op(p) == 0x3a6c), 12), (0,))
            self.assertEqual((stock(clothing[1]), stock(ornament[1])), (1, 1))
            now = windows[str(clothing[0])]['closes_at']
            before = store.path.read_bytes()
            denied = session.handle_request(0x3a6b, mall.request(cart, tick=shop+10000, actor=actor))
            self.assertLess(struct.unpack_from('>i', next(p for p in denied if roles.op(p) == 0x3a6c), 12)[0], 0)
            self.assertEqual(store.path.read_bytes(), before)
            balances = dict(store.state.wallets)
            session.handle_request(0x37de, request(actor, 1, shop))
            for _, coupon, _, shelf, reward in (clothing, ornament):
                order = request(actor, 2, shop, shelf=shelf, sequence=shelf)
                self.assertEqual(market.error(session.handle_request(0x37de, order)), 0)
                self.assertEqual((stock(coupon), stock(reward)), (0, 1))
                saved = store.path.read_bytes()
                self.assertEqual(market.error(session.handle_request(0x37de, order)), 0)
                self.assertEqual(store.path.read_bytes(), saved)

            box = next(i for i in store.state.items if i.template_id == clothing[4])
            raw = gifts.request(clothing[0], box.position, actor)
            self.assertEqual(gifts.error(session.handle_request(0x3e80, raw)), 0)
            self.assertEqual(stock(clothing[4]), 0)
            for tid in (*garments, ornament[4]):
                item = next(i for i in store.state.items if i.template_id == tid)
                self.assertTrue(item.flags & 1)
                body = struct.pack('>BBHi', 1, 2, item.position, tid)
                packets = session.handle_request(0x48a, native_request(actor, 0x48a, tid, body))
                fid, = session.fashion.catalog['by_item'][str(tid)]
                reply = next(p for p in packets if roles.op(p) == 0x48b)
                self.assertEqual(struct.unpack_from('>iBi', reply, 12), (0, 1, fid))
                collected.add(fid)
            self.assertEqual(store.state.wallets, balances)
        self.assertEqual(len(collected), 15)
        self.assertEqual(initial['points'] - store.state.wallets['points'], 27000)
        self.assertEqual(initial['bound_points'] - store.state.wallets['bound_points'], 21600)
        cold = case.fresh()
        case.login(cold)
        case.select(cold, role)
        self.assertTrue(collected <= cold.active[2].store.state.fashion_owned.keys())

    def test_voucher_dyes_and_compass_rewards_are_usable(self):
        from fashion_dye_protocol import decode_dye
        from fashion_protocol import build_set_wire
        from static.test_mall_voucher_exchange import request as native_request

        case = roles.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=150)
        save_roles(case.root/'offline_roles.json', [role])
        session = case.fresh()
        case.login(session)
        case.select(session, role)
        actor = role['actor_id']
        store = session.active[2].store
        gender = int.from_bytes(bytes.fromhex(role['model'])[:4], 'big')
        state = deepcopy(store.state)
        body_fashion = 5142
        outfit = [0] * 35
        outfit[2] = body_fashion
        state.fashion_owned[body_fashion] = 0
        state.fashion_sets = {1: build_set_wire(outfit).hex()}
        state.fashion_active = 1
        for tid, count in ((1801101, 30), (3000423, 1)):
            store._deliver(state, Offer('fixture.voucher', tid, count, 'points', 0, 1), 1)
        store._commit(state)
        session.active[2]._restore()

        def stock(tid):
            return sum(item.count for item in store.state.items if item.template_id == tid)

        session.handle_request(0x37de, request(actor, 1, 4212))
        colors = ((2490093, 16965), (2490094, 16966), (2490152, 16970),
                  (2490153, 16969), (3000173, 16971))
        for shelf, (tid, config) in enumerate(colors, 13070):
            order = request(actor, 2, 4212, shelf=shelf, count=6, sequence=shelf)
            self.assertEqual(market.error(session.handle_request(0x37de, order)), 0)
            self.assertEqual((stock(tid), stock(1801101)), (6, 6*(13074-shelf)))
            color = config + 7*gender
            dye = struct.pack('>Bi', 2, color) + bytes(33)
            body = struct.pack('>BiiiBB', 5, 1, body_fashion, 0, 0, 1) + dye + struct.pack('>i', shelf)
            replies = session.handle_request(0x48a, native_request(actor, 0x48a, shelf, body))
            response = next(p for p in replies if roles.op(p) == 0x48b)
            self.assertEqual(struct.unpack_from('>i', response, 12), (0,))
            self.assertEqual(stock(tid), 0)
            record = store.state.fashion_dyes[body_fashion]
            self.assertEqual(decode_dye(bytes.fromhex(record['current']))['config'], color)
            self.assertEqual(record['saved'][shelf-13070], dye.hex())

        session.handle_request(0x37de, request(actor, 1, 4414))
        order = request(actor, 2, 4414, shelf=42298, sequence=42298)
        self.assertEqual(market.error(session.handle_request(0x37de, order)), 0)
        self.assertEqual((stock(3000423), stock(1801578)), (0, 3))
        self.assertTrue(all(i.flags == 1 for i in store.state.items if i.template_id == 1801578))
        saved = store.path.read_bytes()
        missing = request(actor, 2, 4414, shelf=42298, sequence=42299)
        self.assertLess(market.error(session.handle_request(0x37de, missing)), 0)
        self.assertEqual(store.path.read_bytes(), saved)

        session.handle_request(0x37de, request(actor, 1, 4278))
        redeem = request(actor, 2, 4278, shelf=16327, sequence=16327)
        self.assertEqual(market.error(session.handle_request(0x37de, redeem)), 0)
        self.assertEqual((stock(1801578), stock(1801612)), (0, 1))
        reward = next(i for i in store.state.items if i.template_id == 1801612)
        balance = store.state.wallets['shenbing_soul']
        self.assertEqual(gifts.error(session.handle_request(0x3e80, gifts.request(16327, reward.position, actor))), 0)
        self.assertEqual((stock(1801612), store.state.wallets['shenbing_soul']), (0, balance+200))
        cold = case.fresh()
        case.login(cold)
        case.select(cold, role)
        self.assertEqual(cold.active[2].store.state.fashion_dyes, store.state.fashion_dyes)
        self.assertEqual(cold.active[2].store.state.wallets['shenbing_soul'], balance+200)

    def test_voucher_reward_boxes_use_original_gender_branches(self):
        from tempfile import TemporaryDirectory
        from native_gifts import Gifts
        from static.test_native_select_gifts import NativeSelectGiftsTests, ROLE, request as use, error

        rows = (
            (1001462, (7101027, 7101028, 7101029, 7101030, 20182669), 7101083, 7101081),
            (1001463, (6000278, 6000279, 6000280, 6000281, 20162013), 6007145, 6007146),
            (1001513, (6100454, 6100455, 6100456, 6100457), 6100716, 6100717),
            (2490657, (), 6100918, 6100919),
            (2490849, (), 6100857, 6100858),
        )
        fixture = NativeSelectGiftsTests()
        fixture.setUpClass()
        fixture.now = [100.]
        for gender in range(3):
            for box, fixed, male, other in rows:
                with self.subTest(gender=gender, box=box), TemporaryDirectory() as root:
                    fixture.root = Path(root)
                    bag = fixture.attach([NormalItem(box, 5, 1, 7, flags=1)])
                    role = dict(ROLE, model=struct.pack('>I', gender).hex(), level=150)
                    gift = Gifts(bag, role, 'voucher-gift', lambda *args, **kw: None,
                                 catalog=fixture.rules, clock=lambda: 100.)
                    packet = use(indices=(), amounts=())
                    self.assertEqual(error(gift.handle_request(0x3e80, packet)), 0)
                    actual = [(i.template_id, i.flags) for i in bag.store.state.items]
                    self.assertCountEqual(actual, [(i, 1) for i in (*fixed, male if gender == 0 else other)])
                    saved = bag.store.path.read_bytes()
                    self.assertEqual(error(gift.handle_request(0x3e80, packet)), 0)
                    self.assertEqual(bag.store.path.read_bytes(), saved)
                    self.assertEqual(fixture.attach().store.state, bag.store.state)

    def test_linglin_exchange_direct_accessories_collect_in_wardrobe(self):
        from static.test_mall_voucher_exchange import request as native_request

        case = roles.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=150)
        save_roles(case.root/'offline_roles.json', [role])
        session = case.fresh()
        case.login(session)
        case.select(session, role)
        actor = role['actor_id']
        store = session.active[2].store
        state = deepcopy(store.state)
        store._deliver(state, Offer('fixture.linglin', 2490656, 195, 'points', 0, 1), 1)
        store._commit(state)
        session.active[2]._restore()
        session.handle_request(0x37de, request(actor, 1, 4158))
        accessories = ((13359, 4017421, 3716), (8542, 6100978, 4064), (9034, 8101004, 3143),
                       (13172, 8101749, 3609), (14175, 8102648, 4306), (14265, 8102742, 4355),
                       (14899, 8103959, 4166), (16450, 8105285, 1897))
        for shelf, tid, fid in accessories:
            exchange = request(actor, 2, 4158, shelf=shelf, sequence=shelf)
            self.assertEqual(market.error(session.handle_request(0x37de, exchange)), 0)
            reward = next(i for i in store.state.items if i.template_id == tid)
            self.assertTrue(reward.flags & 1)
            body = struct.pack('>BBHi', 1, 2, reward.position, tid)
            replies = session.handle_request(0x48a, native_request(actor, 0x48a, tid, body))
            reply = next(p for p in replies if roles.op(p) == 0x48b)
            self.assertEqual(struct.unpack_from('>iBi', reply, 12), (0, 1, fid))
            self.assertFalse(any(i.template_id == tid for i in store.state.items))
        self.assertFalse(any(i.template_id == 2490656 for i in store.state.items))
        cold = case.fresh()
        case.login(cold)
        case.select(cold, role)
        self.assertTrue(all(cold.active[2].store.state.fashion_owned[fid] == 0 for _, _, fid in accessories))

    def test_tianji_voucher_silver_and_original_heart_pages(self):
        case = roles.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=150)
        save_roles(case.root/'offline_roles.json', [role])
        session = case.fresh()
        case.login(session)
        case.select(session, role)
        actor = role['actor_id']
        store = session.active[2].store
        state = deepcopy(store.state)
        for tid, count in ((3000446, 2), (106025, 250), (18031348, 100)):
            store._deliver(state, Offer('fixture.voucher', tid, count, 'points', 0, 1), 1)
        store._commit(state)
        session.active[2]._restore()
        session.handle_request(0x37de, request(actor, 1, 4301))
        exchange = request(actor, 2, 4301, shelf=17179, count=2, sequence=17179)
        self.assertEqual(market.error(session.handle_request(0x37de, exchange)), 0)
        silver = next(i for i in store.state.items if i.template_id == 1001612)
        self.assertEqual((silver.count, silver.flags), (2, 1))
        money = store.state.wallets['bound_silver']
        self.assertEqual(gifts.error(session.handle_request(0x3e80, gifts.request(17179, silver.position, actor, batch=2))), 0)
        self.assertEqual(store.state.wallets['bound_silver'], money+4000000)
        self.assertFalse(any(i.template_id in (3000446, 1001612) for i in store.state.items))

        session.handle_request(0x37de, request(actor, 1, 4069))
        heart_books = (*zip(range(4384, 4389), range(6333, 6338), range(516, 521)),
                       (17777, 18031347, 526))
        for shelf, tid, xinfa in heart_books:
            exchange = request(actor, 2, 4069, shelf=shelf, sequence=shelf)
            self.assertEqual(market.error(session.handle_request(0x37de, exchange)), 0)
            book = next(i for i in store.state.items if i.template_id == tid)
            self.assertEqual((book.count, book.flags), (1, 1))
            learn = gifts.request(shelf, book.position, actor)
            replies = session.handle_request(0x3e80, learn)
            self.assertEqual(gifts.error([p for p in replies if roles.op(p) == 0x3e81]), 0)
            self.assertFalse(any(i.template_id == tid for i in store.state.items))
        self.assertFalse(any(i.template_id in (106025, 18031348) for i in store.state.items))
        cold = case.fresh()
        case.login(cold)
        case.select(cold, role)
        restored = cold.active[2].store.state
        self.assertEqual(restored.wallets['bound_silver'], money+4000000)
        self.assertTrue({xinfa for _, _, xinfa in heart_books} <=
                        {book['id'] for book in restored.cultivation['xinfa']['bag'].values()})

    def test_legacy_exchange_all_eighteen_wardrobe_items_collect_and_equip(self):
        from static.combat import audit_normal_skill_routes as skill_audit
        from fashion_protocol import build_set_wire
        from literal_skill_books import unlocked
        from role_fashion_projection import project_role_fashion
        from skill_protocol import decode_learn_all
        from static.test_mall_voucher_exchange import request as native_request

        case = roles.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=150)
        save_roles(case.root/'offline_roles.json', [role])
        session = case.fresh()
        case.login(session)
        case.select(session, role)
        actor = role['actor_id']
        mall_service = session.active[2]
        store = mall_service.store
        state = deepcopy(store.state)
        for tid, amount in ((1801418, 262), (3000795, 2500), (3000798, 1500)):
            store._deliver(state, Offer('fixture.legacy.exchange', tid, amount, 'points', 0, 1), 1)
        store._commit(state)
        mall_service._restore()

        def stock(tid):
            return sum(getattr(i, 'count', 1) for i in store.state.items if i.template_id == tid)

        def outfit_request(body, sequence):
            replies = session.handle_request(0x48a, native_request(actor, 0x48a, sequence, body))
            return next(p for p in replies if roles.op(p) == 0x48b)

        for shop, offers in (
            (4259, ((14397, 1801417), (14398, 8103176), (14400, 8103198), (14401, 8103178))),
            (4428, ((42536, 8109586),)),
            (4432, ((42653, 3000799), (42654, 3000800))),
        ):
            session.handle_request(0x37de, request(actor, 1, shop))
            for shelf, tid in offers:
                raw = request(actor, 2, shop, shelf=shelf, sequence=shelf)
                self.assertEqual(market.error(session.handle_request(0x37de, raw)), 0)
                self.assertEqual(stock(tid), 1)
        self.assertEqual(tuple(stock(tid) for tid in (1801418, 3000795, 3000798)), (0, 0, 0))

        for tid in (1801417, 3000799, 3000800):
            box = next(i for i in store.state.items if i.template_id == tid)
            raw = gifts.request(tid, box.position, actor)
            self.assertEqual(gifts.error(session.handle_request(0x3e80, raw)), 0)
            self.assertEqual(stock(tid), 0)
            saved = store.path.read_bytes()
            self.assertEqual(gifts.error(session.handle_request(0x3e80, raw)), 0)
            self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(stock(2020024), 1)
        emote = next(i for i in store.state.items if i.template_id == 2020024)
        self.assertEqual(emote.flags & 1, 1)
        learn = gifts.request(2020024, emote.position, actor)
        replies = session.handle_request(0x3e80, learn)
        result = next(p for p in replies if roles.op(p) == 0x3e81)
        self.assertEqual(gifts.error([result]), 0)
        learned = next(p for p in replies if roles.op(p) == 0x187)
        self.assertIn(20200808, {row.skill_id for row in decode_learn_all(learned)[1]})
        self.assertEqual(stock(2020024), 0)
        saved = store.path.read_bytes()
        retry = session.handle_request(0x3e80, learn)
        self.assertEqual(gifts.error([next(p for p in retry if roles.op(p) == 0x3e81)]), 0)
        self.assertEqual(store.path.read_bytes(), saved)

        outfits = (
            ((0, 8103070, 4546), (2, 8103071, 4547), (3, 8103072, 4548), (6, 8103073, 4549),
             (5, 8103176, 4599), (9, 8109586, 6706), (12, 8103198, 4610)),
            ((0, 8109992, 8081), (2, 8109993, 8082), (3, 8109994, 8083), (6, 8109995, 8084),
             (1, 8109996, 8085), (5, 8103178, 4600)),
            ((0, 8110046, 8139), (2, 8110047, 8140), (3, 8110048, 8141), (6, 8110049, 8142),
             (1, 8110050, 8143)),
        )
        for index, rows in enumerate(outfits, 1):
            selected = [0]*35
            for slot, tid, fid in rows:
                item = next(i for i in store.state.items if i.template_id == tid)
                self.assertEqual((stock(tid), item.flags & 1), (1, 1))
                reply = outfit_request(struct.pack('>BBHi', 1, 2, item.position, tid), tid)
                self.assertEqual(struct.unpack_from('>iBi', reply, 12), (0, 1, fid))
                self.assertEqual((store.state.fashion_owned[fid], stock(tid)), (0, 0))
                selected[slot] = fid
            result = outfit_request(bytes((2, index))+build_set_wire(selected)+struct.pack('>i', index), 400+index)
            self.assertEqual(struct.unpack_from('>iBB', result, 12), (0, 2, index))
            result = outfit_request(struct.pack('>BBi', 3, index, index), 500+index)
            self.assertEqual(struct.unpack_from('>iBB', result, 12), (0, 3, index))
            projection = project_role_fashion(store.state)['equipment']
            self.assertEqual({slot: projection[16+slot] for slot, _, _ in rows},
                             {slot: tid for slot, tid, _ in rows})
        cold = case.fresh()
        case.login(cold)
        case.select(cold, role)
        restored = cold.active[2].store.state
        self.assertEqual((restored.fashion_owned, restored.fashion_sets, restored.fashion_active),
                         (store.state.fashion_owned, store.state.fashion_sets, 3))
        self.assertIn(20200808, unlocked(restored.skill_books))
        skill_audit.fixture.RuntimeTests.setUpClass()
        stage = skill_audit.RouteCase(cold.profile)
        self.addCleanup(stage.close)
        stage.route(20200808, 7)
        stage.drain()
        self.assertTrue(stage.skills.entry_skills.last_result['accepted'], stage.events[-12:])
        self.assertTrue(any(roles.op(p) == 0x15f and struct.unpack_from('>I', p, 12)[0] == 20200808
                            for p in stage.outputs))

    def test_penguin_panel_native_request_costumes_open_and_collect(self):
        from fashion_protocol import build_set_wire
        from role_fashion_projection import _definitions
        from static.test_mall_voucher_exchange import request as native_request

        case = roles.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=150)
        save_roles(case.root/'offline_roles.json', [role])
        session = case.fresh()
        case.login(session)
        case.select(session, role)
        actor = role['actor_id']
        store = session.active[2].store
        costumes = (
            (4436, 42701, 3000802, 3200, 3000804, range(8110081, 8110085)),
            (4437, 42744, 3000805, 120, 3000808, range(8109997, 8110002)),
            (4438, 42770, 3000809, 750, 3000810, range(8110183, 8110188)),
            (4440, 42804, 3000811, 750, 3000812, range(8110122, 8110127)),
        )
        state = deepcopy(store.state)
        for _, _, coin, cost, _, _ in costumes:
            store._deliver(state, Offer('fixture.penguin.coins', coin, cost*2, 'points', 0, 1), 1)
        store._commit(state)
        session.active[2]._restore()
        saved = store.path.read_bytes()

        def stock(tid):
            return sum(getattr(i, 'count', 1) for i in store.state.items if i.template_id == tid)

        def buy(shop, shelf, sequence):
            return session.handle_request(0x37de, request(actor, 2, shop, shelf=shelf, sequence=sequence))

        def wardrobe(body, sequence):
            packets = session.handle_request(0x48a, native_request(actor, 0x48a, sequence, body))
            return next(p for p in packets if roles.op(p) == 0x48b)

        definitions = _definitions(None)
        collected = set()

        def collect(tid):
            item = next(i for i in store.state.items if i.template_id == tid)
            self.assertEqual((stock(tid), item.flags & 1), (1, 1))
            result = wardrobe(struct.pack('>BBHi', 1, 2, item.position, tid), tid)
            fid, = session.fashion.catalog['by_item'][str(tid)]
            self.assertEqual(struct.unpack_from('>iBi', result, 12), (0, 1, fid))
            self.assertIn(fid, store.state.fashion_owned)
            collected.add(fid)
            return fid

        query = native_request(actor, 0x37de, 2000, struct.pack('>Bi', 7, 0))
        units = personal_limits(session.handle_request(0x37de, query))
        for _, shelf, _, _, _, _ in costumes:
            self.assertEqual(units[shelf], (0, 0, 0, 0))
        self.assertEqual(session.market.opened, set())
        self.assertLess(market.error(buy(4437, 42701, 2001)), 0)
        self.assertLess(market.error(buy(4436, 42700, 2002)), 0)
        self.assertEqual(store.path.read_bytes(), saved)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated penguin exchange write failure')):
            with self.assertRaisesRegex(OSError, 'isolated penguin exchange write failure'):
                buy(4436, 42701, 2003)
        self.assertEqual(store.path.read_bytes(), saved)
        outfits = {}
        for index, (shop, shelf, coin, cost, gift, garments) in enumerate(costumes, 1):
            packets = buy(shop, shelf, shelf)
            self.assertEqual(market.error(packets), 0)
            self.assertEqual(personal_limits(packets)[shelf], (1, 0, 0, 0))
            self.assertEqual((stock(coin), stock(gift)), (cost, 1))
            saved = store.path.read_bytes()
            self.assertEqual(market.error(buy(shop, shelf, shelf)), 0)
            self.assertLess(market.error(buy(shop, shelf, shelf+10000)), 0)
            self.assertEqual(store.path.read_bytes(), saved)

            box = next(i for i in store.state.items if i.template_id == gift)
            self.assertEqual(gifts.error(session.handle_request(0x3e80, gifts.request(gift, box.position, actor))), 0)
            self.assertEqual(stock(gift), 0)
            ids = [0] * 35
            extras = ()
            if index == 1:
                extras = (8110086, 8110087)
                for extra_shelf in (42726, 42727):
                    result = buy(4436, extra_shelf, extra_shelf)
                    self.assertEqual(market.error(result), 0)
                self.assertEqual(stock(3000802), 1400)
            for tid in (*garments, *extras):
                fid = collect(tid)
                slot = definitions[str(fid)]['allowed_set_slots'][0]
                self.assertEqual(ids[slot], 0)
                ids[slot] = fid
            outfit = build_set_wire(ids)
            result = wardrobe(bytes((2, index)) + outfit + struct.pack('>i', shelf), shelf)
            self.assertEqual(struct.unpack_from('>iBB', result, 12), (0, 2, index))
            result = wardrobe(struct.pack('>BBi', 3, index, shelf), shelf+1)
            self.assertEqual(struct.unpack_from('>iBB', result, 12), (0, 3, index))
            self.assertEqual(store.state.fashion_active, index)
            outfits[index] = outfit.hex()
        # An existing bundle can be opened independently of the purchase price.
        state = deepcopy(store.state)
        store._deliver(state, Offer('fixture.penguin.existing.bundle', 3000803, 1, 'points', 0, 1), 1)
        store._commit(state)
        session.active[2]._restore()
        bundle = next(i for i in store.state.items if i.template_id == 3000803)
        raw = gifts.request(3000803, bundle.position, actor)
        self.assertEqual(gifts.error(session.handle_request(0x3e80, raw)), 0)
        self.assertEqual({tid: stock(tid) for tid in (3000803, 3000804, 8110086, 8110087)},
                         {3000803: 0, 3000804: 1, 8110086: 1, 8110087: 1})
        saved = store.path.read_bytes()
        self.assertEqual(gifts.error(session.handle_request(0x3e80, raw)), 0)
        self.assertEqual(store.path.read_bytes(), saved)
        cold = case.fresh()
        case.login(cold)
        case.select(cold, role)
        stock_after_relog = personal_limits(cold.handle_request(0x37de, query))
        self.assertTrue(all(stock_after_relog[shelf][0] == 1 for _, shelf, _, _, _, _ in costumes))
        restored = cold.active[2].store.state
        self.assertTrue(collected <= restored.fashion_owned.keys())
        self.assertEqual(restored.fashion_sets, outfits)
        self.assertEqual(restored.fashion_active, 4)

    def test_penguin_shenpo_exchange_cashout_cap_and_retry(self):
        case = roles.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=150)
        save_roles(case.root/'offline_roles.json', [role])
        session = case.fresh()
        case.login(session)
        case.select(session, role)
        actor = role['actor_id']
        store = session.active[2].store
        cap = 10000000
        state = deepcopy(store.state)
        store._deliver(state, Offer('fixture.penguin.shenpo', 3000811, 45, 'points', 0, 1), 1)
        state.wallets['shenbing_soul'] = cap - 59
        store._commit(state)
        session.active[2]._restore()

        order = request(actor, 2, 4440, shelf=42829, count=3, sequence=42829)
        self.assertEqual(market.error(session.handle_request(0x37de, order)), 0)
        self.assertFalse(any(i.template_id == 3000811 for i in store.state.items))
        token = next(i for i in store.state.items if i.template_id == 18031308)
        self.assertEqual((token.count, token.flags), (3, 1))

        raw = gifts.request(61, token.position, actor, batch=3)
        saved = store.path.read_bytes()
        self.assertLess(gifts.error(session.handle_request(0x3e80, raw)), 0)
        self.assertEqual(store.path.read_bytes(), saved)
        state = deepcopy(store.state)
        state.wallets['shenbing_soul'] -= 1
        store._commit(state)
        session.active[2]._restore()
        result = session.handle_request(0x3e80, raw)
        self.assertEqual(gifts.error(result), 0)
        wire = next(p for p in result if roles.op(p) == 0x6cd)
        self.assertEqual(struct.unpack_from('>Q', wire, 20 + 13 * 8), (cap,))
        self.assertEqual(store.state.wallets['shenbing_soul'], cap)
        self.assertFalse(any(i.template_id == 18031308 for i in store.state.items))
        saved = store.path.read_bytes()
        self.assertEqual(gifts.error(session.handle_request(0x3e80, raw)), 0)
        self.assertEqual(store.path.read_bytes(), saved)
        cold = case.fresh()
        case.login(cold)
        case.select(cold, role)
        self.assertEqual(cold.active[2].store.state.wallets['shenbing_soul'], cap)

    def test_penguin_feature_rune_pays_original_lingshi_upgrade(self):
        from native_items import EquipmentItem
        from static.mall.emulate_empty_actor import OUTPUT
        from static.test_mall_voucher_exchange import request as native_request

        case = roles.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=150)
        save_roles(case.root/'offline_roles.json', [role])
        session = case.fresh()
        case.login(session)
        case.select(session, role)
        actor = role['actor_id']
        store = session.active[2].store
        state = deepcopy(store.state)
        store._deliver(state, Offer('fixture.penguin.feature', 3000811, 350, 'points', 0, 1), 1)
        template = 4020501
        guid = store.allocate_guid(state, store.inventory_guids(state))
        extension = dict(main_attr=8102012, refine=0, identified=1, lingli=1300, refining=0,
                         entries=[dict(id=1012, refine=0), dict(id=1022, refine=0)])
        state.equipped.append(EquipmentItem(template, guid, 0, store.policies[template].durability,
                                            container=52, flags=1, lingshi=extension))
        store._commit(state)
        session.active[2]._restore()

        raw = native_request(actor, 0x207a, 1, bytes((0,)))

        def upgrade():
            return next(p for p in session.handle_request(0x207a, raw) if roles.op(p) == 0x207b)

        before = store.path.read_bytes()
        self.assertLess(struct.unpack_from('>i', upgrade(), 12)[0], 0)
        self.assertEqual(store.path.read_bytes(), before)
        order = request(actor, 2, 4440, shelf=42806, sequence=42806)
        self.assertEqual(market.error(session.handle_request(0x37de, order)), 0)
        rune = next(item for item in store.state.items if item.template_id == 3333031)
        self.assertEqual((rune.count, rune.flags), (1, 1))
        answer = upgrade()
        self.assertEqual(struct.unpack('>iBI', answer[12:]), (0, 0, 1))
        decoded = CPU(answer[12:])
        self.assertEqual(decoded.run(0x3a53a10), (0, len(answer)-12))
        self.assertEqual(decoded.read(OUTPUT + 5, 4), 1)
        self.assertFalse(any(i.template_id in (3000811, 3333031) for i in store.state.items))
        self.assertEqual(store.state.cultivation['lingshi']['slots'], {'0': 1})
        saved = store.path.read_bytes()
        self.assertEqual(upgrade(), answer)
        self.assertEqual(store.path.read_bytes(), saved)
        cold = case.fresh()
        case.login(cold)
        case.select(cold, role)
        restored = cold.active[2].store.state
        self.assertEqual(restored.cultivation['lingshi']['slots'], {'0': 1})
        self.assertEqual(next(i for i in restored.equipped if i.guid == guid).lingshi, extension)

    def test_lingshi_choice_boxes_deliver_wearable_original_gear_at_every_grade(self):
        from dataclasses import replace
        from native_lingshi_catalog import enum_quality, enum_slot, tables
        from static.test_mall_voucher_exchange import request as native_request
        from static.test_native_select_gifts import request as select_request

        case = roles.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=160)
        save_roles(case.root/'offline_roles.json', [role])
        actor = role['actor_id']
        sequence = 300

        def enter():
            current = case.fresh()
            case.login(current)
            case.select(current, role)
            current.gifts.clock = lambda: float(sequence)
            return current, current.active[2].store

        session, store = enter()
        sources = ((4428,42537,3000795), (4432,42629,3000798), (4440,42805,3000811))
        draft = deepcopy(store.state)
        for _, _, coin in sources:
            store._deliver(draft, Offer(f'fixture.lingshi.coin.{coin}',coin,16000,'points',0,1),1)
        for template in (3333302,3333303,3333305,3333306,3333308,3333309):
            store._deliver(draft, Offer(f'fixture.lingshi.choice.{template}',template,4,'points',0,1),1)
        store._commit(draft)
        session.active[2]._restore()
        for shop, shelf, coin in sources:
            session.handle_request(0x37de,request(actor,1,shop,sequence=shop))
            answer = session.handle_request(0x37de,request(actor,2,shop,shelf=shelf,count=4,sequence=shelf))
            self.assertEqual(market.error(answer), 0)
            self.assertFalse(any(item.template_id==coin for item in store.state.items))

        def bag(template):
            return next(item for item in store.state.items if item.template_id==template)

        def open_box(template, option=None):
            nonlocal sequence
            sequence += 1
            slot = bag(template).position
            packet = (gifts.request(sequence,slot,actor) if option is None else
                      select_request(sequence,slot,actor,indices=(option,)))
            self.assertEqual(gifts.error(session.handle_request(0x3e80,packet)),0)
            return packet

        equipment = {int(r['iItemId']):r for r in tables()['LingshiTable']}
        entries = {int(r['iEntryId']): enum_quality(r['eEntryQuality'], True) for r in tables()['LingshiEntryTable']}
        awarded = {}
        for tier in range(3):
            for grade in range(3):
                for offset in range(4):
                    source = 3333401+12*tier+4*grade+offset
                    template = 4020509+200*tier+20*offset-grade
                    slot = 4*tier+offset
                    if grade==0:
                        open_box(3333320,offset%2)
                        open_box(3333321+offset%2,2*tier+offset//2)
                    else:
                        open_box(3333301+3*tier+grade,offset)
                    if source==3333401:
                        before = store.path.read_bytes()
                        with patch('native_inventory_store.atomic_replace',side_effect=OSError('fixture Lingshi write failure')):
                            sequence += 1
                            io_failed = session.handle_request(0x3e80, gifts.request(sequence, bag(source).position, actor))
                            self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in io_failed], [0x3e81])
                            self.assertEqual(int.from_bytes(io_failed[0][13:17], 'big', signed=True), -120008)
                        self.assertEqual(store.path.read_bytes(),before)
                    packet = open_box(source)
                    item = bag(template)
                    self.assertEqual((item.flags, item.lingshi is not None),(1,True))
                    ext = item.lingshi
                    self.assertEqual((ext['identified'],ext['main_attr']),(1,int(equipment[template]['iMainAttrId'])))
                    self.assertGreater(ext['lingli'],0)
                    self.assertEqual(enum_slot(equipment[template]['eSlotType']),slot)
                    qualities = [entries[part['id']] for part in ext['entries']]
                    self.assertEqual((qualities.count(4),qualities.count(5)),((1,1),(2,0),(1,0))[grade])
                    saved = store.path.read_bytes()
                    self.assertEqual(gifts.error(session.handle_request(0x3e80,packet)),0)
                    self.assertEqual(store.path.read_bytes(),saved)
                    sequence += 1
                    transfer = struct.pack('>BBHBHHi',1,2,item.position,52,slot,0,sequence)
                    session.handle_request(0x3e80,native_request(actor,0x3e80,sequence,transfer))
                    worn = next(row for row in store.state.equipped if row.guid==item.guid)
                    self.assertEqual((worn.position,worn.container,worn.lingshi),(slot,52,ext))
                    awarded[item.guid] = ext
        self.assertEqual(len(awarded),36)
        session, store = enter()
        retained = {i.guid:i.lingshi for i in (*store.state.items,*store.state.equipped) if i.guid in awarded}
        self.assertEqual(retained,awarded)
        self.assertEqual(sum(i.container==52 for i in store.state.equipped),12)

        legacy = bag(4020509)
        draft = deepcopy(store.state)
        index = draft.items.index(legacy)
        draft.items[index] = replace(legacy,lingshi=None)
        store._deliver(draft,Offer('fixture.unbound.lingshi',4020709,1,'points',0,0),1)
        unbound = draft.items[-1]
        store._commit(draft)
        session, store = enter()
        repaired = bag(4020509)
        self.assertEqual((repaired.guid,repaired.position,repaired.flags),(legacy.guid,legacy.position,1))
        self.assertEqual(repaired.lingshi['identified'],1)
        qualities = [entries[part['id']] for part in repaired.lingshi['entries']]
        self.assertEqual((qualities.count(4),qualities.count(5)),(1,1))
        self.assertIn(unbound,store.state.items)
        repaired_awards = {i.guid:i.lingshi for i in (*store.state.items,*store.state.equipped) if i.guid in awarded}
        self.assertEqual(repaired_awards,dict(awarded)|{legacy.guid:repaired.lingshi})
        session, store = enter()
        self.assertEqual(bag(4020509),repaired)

    def test_mall_bonus_jiannian_coin_exchanges_and_silver_cashout(self):
        case = roles.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=150)
        save_roles(case.root/'offline_roles.json', [role])
        session = case.fresh()
        case.login(session)
        case.select(session, role)
        actor = role['actor_id']
        store = session.active[2].store
        now = store.mono_clock()
        store.mono_clock = session.gifts.clock = lambda: now
        session.gifts.randbelow = lambda maximum: 0
        balance = dict(store.state.wallets)

        def stock(tid):
            return sum(item.count for item in store.state.items if item.template_id == tid)

        buy = mall.request([(10651, 1, 28800, 0)], tick=10651, actor=actor)
        packets = session.handle_request(0x3a6b, buy)
        self.assertEqual(struct.unpack_from('>i', next(p for p in packets if roles.op(p) == 0x3a6c), 12), (0,))
        self.assertEqual(store.state.wallets['points'], balance['points'] - 28800)
        self.assertEqual(stock(2491283), 3)
        bag = next(item for item in store.state.items if item.template_id == 2491283)
        opened = session.handle_request(0x3e80, gifts.request(18000, bag.position, actor, batch=3))
        self.assertEqual(gifts.error(opened), 0)
        self.assertEqual((stock(2491283), stock(2491278)), (0, 3))

        session.handle_request(0x37de, request(actor, 1, 4359))
        order = request(actor, 2, 4359, shelf=40755, count=3, sequence=18001)
        saved = store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated exchange write failure')):
            with self.assertRaisesRegex(OSError, 'isolated exchange write failure'):
                session.handle_request(0x37de, order)
        self.assertEqual(store.path.read_bytes(), saved)
        exchanged = session.handle_request(0x37de, order)
        self.assertEqual(market.error(exchanged), 0)
        self.assertEqual(personal_limits(exchanged)[40755], (3, 0, 0, 0))
        self.assertEqual((stock(2491278), stock(20200997)), (0, 3))
        saved = store.path.read_bytes()
        self.assertEqual(market.error(session.handle_request(0x37de, order)), 0)
        self.assertEqual(store.path.read_bytes(), saved)
        short = request(actor, 2, 4359, shelf=40755, sequence=18002)
        self.assertLess(market.error(session.handle_request(0x37de, short)), 0)
        self.assertEqual(store.path.read_bytes(), saved)

        voucher = next(item for item in store.state.items if item.template_id == 20200997)
        batch = gifts.request(18003, voucher.position, actor, batch=3)
        self.assertLess(gifts.error(session.handle_request(0x3e80, batch)), 0)
        self.assertEqual(store.path.read_bytes(), saved)
        for index in range(3):
            now += 1
            reward = session.handle_request(0x3e80, gifts.request(18004 + index, voucher.position, actor))
            self.assertEqual(gifts.error(reward), 0)
            self.assertEqual(stock(20200997), 2 - index)
        self.assertEqual(stock(20200997), 0)
        self.assertEqual(store.state.wallets['bound_silver'], balance.get('bound_silver', 0) + 15000000)
        cold = case.fresh()
        case.login(cold)
        case.select(cold, role)
        opened = cold.handle_request(0x37de, request(actor, 1, 4359))
        self.assertEqual(personal_limits(opened)[40755], (3, 0, 0, 0))
        self.assertEqual(cold.active[2].store.state.wallets, store.state.wallets)

    def test_jinghuayuan_dyes_from_original_coin_shop_apply_and_persist(self):
        from fashion_dye_protocol import decode_dye
        from fashion_protocol import build_set_wire
        from static.test_mall_voucher_exchange import request as native_request
        from static.test_native_select_gifts import request as choose

        for index, template, color in ((3, 2490969, 27237), (4, 2491024, 28096)):
            with self.subTest(template=template):
                case = roles.CareerSessionTests()
                case.setUp()
                self.addCleanup(case.tearDown)
                role = dict(case.session.roles.roles[0], career=5, level=150)
                save_roles(case.root/'offline_roles.json', [role])
                actor = role['actor_id']
                hair = 4047
                self.assertEqual(int.from_bytes(bytes.fromhex(role['model'])[:4], 'big'), 0)

                def enter():
                    session = case.fresh()
                    case.login(session)
                    case.select(session, role)
                    return session, session.active[2].store

                def stock(tid):
                    return sum(item.count for item in store.state.items if item.template_id==tid)

                session, store = enter()
                state = deepcopy(store.state)
                style = [0]*35
                style[17] = hair
                state.fashion_owned[hair] = 0
                state.fashion_sets = {1: build_set_wire(style).hex()}
                state.fashion_active = 1
                store._deliver(state, Offer('fixture.jinghuayuan.coins', 1801675, 1194, 'points', 0, 1), 1)
                store._commit(state)
                session.active[2]._restore()

                wallet = store.state.wallets['points']
                bill = mall.request([(9984, 1, 7800, 0)], tick=600, actor=actor)
                replies = session.handle_request(0x3a6b, bill)
                ack = next(p for p in replies if roles.op(p)==0x3a6c)
                self.assertEqual(struct.unpack_from('>i', ack, 12)[0], 0)
                self.assertEqual((stock(1801675), store.state.wallets['points']), (1200, wallet-7800))
                session.handle_request(0x37de, request(actor, 1, 4308))
                exchange = request(actor, 2, 4308, shelf=17009, count=10, sequence=601)
                self.assertEqual(market.error(session.handle_request(0x37de, exchange)), 0)
                self.assertEqual((stock(1801675), stock(1801585)), (0,10))

                tick = 610
                session.gifts.clock = lambda: float(tick)
                for _ in range(10):
                    tick += 1
                    box = next(item for item in store.state.items if item.template_id==1801585)
                    packet = choose(tick, box.position, actor, indices=(index,))
                    self.assertEqual(gifts.error(session.handle_request(0x3e80, packet)), 0)
                self.assertEqual((stock(1801585), stock(template)), (0,10))
                self.assertTrue(all(item.flags==1 for item in store.state.items if item.template_id==template))

                tint = struct.pack('>Bi', 2, color) + bytes(33)
                body = struct.pack('>BiiiBB', 5, 1, hair, 0, 0, 1) + tint + struct.pack('>i', tick+1)
                apply = native_request(actor, 0x48a, tick+1, body)
                replies = session.handle_request(0x48a, apply)
                ack = next(p for p in replies if roles.op(p)==0x48b)
                self.assertEqual(struct.unpack_from('>i', ack, 12)[0], 0)
                self.assertEqual(stock(template), 0)
                dressing = deepcopy(store.state.fashion_dyes)
                self.assertEqual(decode_dye(bytes.fromhex(dressing[hair]['current']))['config'], color)
                saved = store.path.read_bytes()
                session.handle_request(0x48a, apply)
                self.assertEqual(store.path.read_bytes(), saved)
                session, store = enter()
                self.assertEqual(store.state.fashion_dyes, dressing)
                self.assertEqual(stock(template), 0)

    def test_qingsi_token_all_original_colors_exchange_and_apply_in_wardrobe(self):
        from fashion_dye_protocol import decode_dye
        from fashion_protocol import build_set_wire
        from static.test_mall_voucher_exchange import request as native_request

        case = roles.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=150)
        save_roles(case.root/'offline_roles.json', [role])
        session = case.fresh()
        case.login(session)
        case.select(session, role)
        actor = role['actor_id']
        store = session.active[2].store
        gender = int.from_bytes(bytes.fromhex(role['model'])[:4], 'big')
        state = deepcopy(store.state)
        hair = 4047
        outfit = [0] * 35
        outfit[17] = hair
        state.fashion_owned[hair] = 0
        state.fashion_sets = {1: build_set_wire(outfit).hex()}
        state.fashion_active = 1
        for item in (1801418, 2490841):
            store._deliver(state, Offer('fixture.qingsi.exchange', item, 50, 'points', 0, 1), 1)
        store._commit(state)
        session.active[2]._restore()

        def stock(tid):
            return sum(item.count for item in store.state.items if item.template_id == tid)

        session.handle_request(0x37de, request(actor, 1, 4259))
        initial = request(actor, 2, 4259, shelf=14408, count=10, sequence=25)
        self.assertEqual(market.error(session.handle_request(0x37de, initial)), 0)
        self.assertEqual((stock(1801418), stock(2490841)), (0, 60))

        catalog = json.loads(HAIR_DYE_TOKEN_EXCHANGE_CATALOG.read_bytes())
        source_path = Path(__file__).resolve().parents[1] / catalog['evidence']['raw_shop_rows']
        raw = source_path.read_bytes()
        self.assertEqual(sha256(raw).hexdigest(), catalog['evidence']['sha256'])
        source = json.loads(raw)['shops']['4194']['source_shelves']
        self.assertEqual({row['dwID'] for row in source}, set(range(6583, 6589)))
        self.assertTrue(all(row['nCost1Param1'] == row['nPackNum'] == 1 and row['bBound'] for row in source))
        opened = session.handle_request(0x37de, request(actor, 1, 4194))
        self.assertEqual(CPU(opened[0][13:]).run(0x3a64010), (0, len(opened[0]) - 13))
        for index, row in enumerate(source):
            shelf, item = row['dwID'], row['dwItemID']
            order = request(actor, 2, 4194, shelf=shelf, count=10, sequence=shelf)
            self.assertEqual(market.error(session.handle_request(0x37de, order)), 0)
            self.assertEqual((stock(item), stock(2490841)), (10, 50 - 10*index))
            self.assertTrue(all(i.flags == 1 for i in store.state.items if i.template_id == item))
            saved = store.path.read_bytes()
            session.handle_request(0x37de, order)
            self.assertEqual(store.path.read_bytes(), saved)

            color = 1445 + 3*(item - 2490683) + gender
            dye = struct.pack('>Bi', 2, color) + bytes(33)
            body = struct.pack('>BiiiBB', 5, 1, hair, 0, 0, 1) + dye + struct.pack('>i', shelf)
            packet = native_request(actor, 0x48a, shelf, body)
            if index == 0:
                before = deepcopy(store.state)
                with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated dye write failure')) as failed:
                    rejected = session.handle_request(0x48a, packet)
                failed.assert_called_once()
                ack = next(p for p in rejected if roles.op(p) == 0x48b)
                self.assertLess(struct.unpack_from('>i', ack, 12)[0], 0)
                self.assertEqual(store.state, before)
                self.assertEqual(store.path.read_bytes(), saved)
            replies = session.handle_request(0x48a, packet)
            response = next(p for p in replies if roles.op(p) == 0x48b)
            self.assertEqual(struct.unpack_from('>i', response, 12), (0,))
            self.assertEqual(stock(item), 0)
            record = store.state.fashion_dyes[hair]
            self.assertEqual(decode_dye(bytes.fromhex(record['current']))['config'], color)
            self.assertEqual(record['saved'][index], dye.hex())
        cold = case.fresh()
        case.login(cold)
        case.select(cold, role)
        self.assertEqual(cold.active[2].store.state.fashion_dyes, store.state.fashion_dyes)

    def test_mall_dyes_and_costume_trade_in_then_spend_original_rewards(self):
        from static.mall.emulate_empty_actor import OUTPUT
        from static.test_mall_voucher_exchange import request as native_request

        case = roles.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=150)
        save_roles(case.root/'offline_roles.json', [role])
        session = case.fresh()
        case.login(session)
        case.select(session, role)
        actor = role['actor_id']
        store = session.active[2].store
        state = deepcopy(store.state)
        store._deliver(state, Offer('fixture.trade-in.coins', 1801418, 190, 'points', 0, 1), 1)
        store._commit(state)
        session.active[2]._restore()
        wallets = dict(store.state.wallets)

        def stock(tid):
            return sum(item.count for item in store.state.items if item.template_id == tid)

        for shop, orders in ((4259, ((14397, 1), (14408, 18))),
                             (4194, tuple((shelf, 3) for shelf in range(6583, 6589)))):
            session.handle_request(0x37de, request(actor, 1, shop))
            for shelf, quantity in orders:
                result = session.handle_request(0x37de, request(actor, 2, shop, shelf=shelf,
                                                                count=quantity, sequence=shelf))
                self.assertEqual(market.error(result), 0)
        self.assertEqual((stock(1801418), stock(2490841), stock(1801417)), (0, 0, 1))

        npc = 0x2000000000123

        def send(sequence, body):
            return session.handle_request(0x37de, native_request(actor, 0x37de, sequence, body))

        def sale(sequence, body):
            return next(p for p in send(sequence, body) if roles.op(p) == 0x37dd and p[12] == 3)

        evidence = json.loads((Path(__file__).parent/'mall/mall_item_trade_in_original_20261120.json').read_bytes())
        self.assertEqual(set(map(int, evidence['items'])), {1801417, *range(2490683, 2490689)})
        vendor = session.npc_shops
        with patch.object(vendor.world, 'interaction_point',
                          side_effect=lambda target: {'template_id': 10108085} if target == npc else None):
            for key, source in evidence['items'].items():
                tid = int(key)
                item = next(i for i in store.state.items if i.template_id == tid)
                wire = struct.pack('>BQIIB', 3, npc, 2, item.position, 0)
                saved = store.path.read_bytes()
                if tid == 1801417:
                    self.assertLess(struct.unpack_from('>i', sale(tid, wire), 29)[0], 0)
                    self.assertEqual(store.path.read_bytes(), saved)
                    panel = send(33, struct.pack('>BQI', 1, npc, 3023))[0]
                    self.assertEqual(struct.unpack_from('>i', panel, 25), (0,))
                    before = deepcopy(store.state)
                    with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated sale write failure')) as failed:
                        rejected = sale(tid, wire)
                    failed.assert_called_once()
                    self.assertLess(struct.unpack_from('>i', rejected, 29)[0], 0)
                    self.assertEqual(store.state, before)
                    self.assertEqual(store.path.read_bytes(), saved)
                material, amount = source['nSellItem'], source['nSellItemNum'] * item.count
                previous = stock(material)
                packet = sale(tid, wire)
                self.assertEqual(struct.unpack_from('>i', packet, 29), (0,))
                self.assertEqual((stock(material), stock(tid)), (previous + amount, 0))
                self.assertTrue(all(i.flags & 1 for i in store.state.items if i.template_id == material))
                decoded = CPU(packet[13:])
                self.assertEqual(decoded.run(0x3a64c10), (0, len(packet) - 13))
                self.assertEqual(decoded.read(OUTPUT + 0x16, 4), tid)
                self.assertEqual(packet[-2:], bytes((0, 0)))
                saved = store.path.read_bytes()
                self.assertEqual(sale(tid, wire), packet)
                self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual((stock(1801418), stock(1801584)), (50, 18))
        self.assertEqual(store.state.wallets, wallets)
        for shop, shelf in ((4259, 14420), (4215, 16243)):
            session.handle_request(0x37de, request(actor, 1, shop))
            self.assertEqual(market.error(session.handle_request(0x37de, request(actor, 2, shop, shelf=shelf,
                                                                                 sequence=shelf))), 0)
        self.assertEqual((stock(1801418), stock(1801584), stock(2490689)), (49, 4, 1))
        cold = case.fresh()
        case.login(cold)
        case.select(cold, role)
        self.assertCountEqual(cold.active[2].store.state.items, store.state.items)

    def test_mall_awards_all_five_coins_then_open_exchange_and_relogin(self):
        case = roles.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=150)
        save_roles(case.root/'offline_roles.json', [role])
        session = case.fresh()
        case.login(session)
        case.select(session, role)
        actor = role['actor_id']
        store = session.active[2].store
        store.wall_clock = lambda: 1795053600
        now = store.mono_clock()
        store.mono_clock = session.gifts.clock = lambda: now
        balance = dict(store.state.wallets)
        exchanges = (
            (4308, 16990, 1801675, 9984, 7800, 6),
            (4353, 40347, 2491241, 10618, 22800, 5),
            (4369, 41034, 2491325, 10692, 19800, 5),
            (4374, 41125, 2491364, 10740, 25800, 10),
            (4389, 41399, 2491372, 10744, 25800, 10),
        )

        def stock(tid):
            return sum(i.count for i in store.state.items if i.template_id == tid)

        order = mall.request([(product, 1, price, 0) for _, _, _, product, price, _ in exchanges], actor=actor)
        bought = session.handle_request(0x3a6b, order)
        self.assertEqual(struct.unpack_from('>i', next(p for p in bought if roles.op(p) == 0x3a6c), 12), (0,))
        self.assertEqual(store.state.wallets['points'], balance['points'] - 102000)
        self.assertEqual([stock(coin) for _, _, coin, _, _, _ in exchanges], [6, 5, 5, 10, 10])
        after_buy = dict(store.state.wallets)
        saved = store.path.read_bytes()
        not_open = request(actor, 2, 4308, shelf=16990)
        self.assertLess(market.error(session.handle_request(0x37de, not_open)), 0)
        self.assertEqual(store.path.read_bytes(), saved)

        for shop, shelf, coin, _, _, count in exchanges:
            opened = session.handle_request(0x37de, request(actor, 1, shop))
            self.assertEqual(struct.unpack_from('>BQIi', opened[0], 12), (1, 0, shop, 0))
            self.assertEqual(personal_limits(opened)[shelf], (0, 0, 0, 0))
            raw = request(actor, 2, shop, shelf=shelf, sequence=shelf)
            if shop == 4308:
                saved = store.path.read_bytes()
                wrong_shelf = request(actor, 2, shop, shelf=40347)
                self.assertLess(market.error(session.handle_request(0x37de, wrong_shelf)), 0)
                too_many = request(actor, 2, shop, shelf=shelf, count=count+1)
                self.assertLess(market.error(session.handle_request(0x37de, too_many)), 0)
                with patch('native_inventory_store.atomic_replace', side_effect=OSError('isolated exchange write failure')):
                    with self.assertRaisesRegex(OSError, 'isolated exchange write failure'):
                        session.handle_request(0x37de, raw)
                self.assertEqual(store.path.read_bytes(), saved)
            replies = session.handle_request(0x37de, raw)
            self.assertEqual(market.error(replies), 0)
            self.assertEqual(personal_limits(replies)[shelf], (1, 0, 0, 0))
            self.assertEqual(stock(coin), count - 1)
            saved = store.path.read_bytes()
            self.assertEqual(market.error(session.handle_request(0x37de, raw)), 0)
            self.assertEqual(store.path.read_bytes(), saved)

        self.assertEqual(stock(1801114), 5)
        self.assertEqual(store.state.wallets, after_buy)
        silver_box = next(i for i in store.state.items if i.template_id == 1801114)
        raw = gifts.request(slot=silver_box.position, actor=actor, batch=5)
        self.assertEqual(gifts.error(session.handle_request(0x3e80, raw)), 0)
        silver = after_buy.get('bound_silver', 0)
        self.assertEqual((stock(1801114), store.state.wallets['bound_silver']), (0, silver + 15000000))

        # Fund a one-time shelf separately so a second request reaches the limit check.
        state = deepcopy(store.state)
        store._deliver(state, Offer('fixture.campaign.limit', 2491372, 200, 'points', 0, 0), 1)
        store._commit(state)
        session.active[2]._restore()
        limited = request(actor, 2, 4389, shelf=41405, sequence=600)
        self.assertEqual(market.error(session.handle_request(0x37de, limited)), 0)
        self.assertEqual(stock(3000392), 75)
        before = stock(2491372)
        saved = store.path.read_bytes()
        another = request(actor, 2, 4389, shelf=41405, sequence=601)
        denied = session.handle_request(0x37de, another)
        self.assertLess(market.error(denied), 0)
        self.assertEqual(store.path.read_bytes(), saved)

        cold = case.fresh()
        case.login(cold)
        case.select(cold, role)
        stale_bytes = store.path.read_bytes()
        changed = request(actor, 2, 4389, shelf=41399, sequence=602)
        self.assertLess(market.error(session.handle_request(0x37de, changed)), 0)
        self.assertEqual(store.path.read_bytes(), stale_bytes)
        cold_store = cold.active[2].store
        cold_store.wall_clock = lambda: 1795053600 + 35 * 86400
        query = roles.partner_request(0x37de, actor, struct.pack('>Bi', 7, 0))
        for shelf in [*(row[1] for row in exchanges), 41405]:
            self.assertEqual(personal_limits(cold.handle_request(0x37de, query))[shelf], (1, 0, 0, 0))
        self.assertEqual(sum(i.count for i in cold_store.state.items if i.template_id == 2491372), before)
        self.assertEqual(cold_store.state.wallets['bound_silver'], silver + 15000000)
