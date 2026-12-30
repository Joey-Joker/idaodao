"""Replay the original portable exchange and the downstream palette requests."""

from copy import deepcopy
from datetime import datetime, timedelta
import struct
import unittest
from unittest.mock import call, patch

from fashion_protocol import build_set_wire
from fitting_lottery_protocol import DRAW_REQ, DRAW_RSP
from mall_period_policy import LOCAL_TIME
from native_fitting_lottery import PAINT_ACTIVITY, PAINT_DRAW_NOTICE
from native_hair_palette import DECOMPOSE, DECOMPOSE_RESULT, SECOND_STAR_ITEMS, THIRD_STAR_ITEMS, UNMOUNT, UNMOUNT_RESULT, boards, dye_colors, item_palettes
from native_market import PAINT_GIFT_NOTICE, PAINT_PENDING_SHELVES, YANNANFEI_LEVEL_NOTICE
from native_purchase_store import Offer
from native_role_store import save_roles
from native_system_chat import build_system_chat
from static.test_career_session_integration import CareerSessionTests, op
from static.test_native_gifts import error as gift_error, request as item_request
from static.test_native_market import error as market_error
from static.test_native_select_gifts import request as select_request
from test_langwen_weekly_exchange import limit_rows


class PaintAndYannanfeiTests(unittest.TestCase):
    def test_four_and_five_star_random_rewards_open_and_unavailable_draw_preserves_tickets(self):
        case = CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=130)
        actor = role['actor_id']
        now = int(datetime(2026, 11, 20, 12, tzinfo=LOCAL_TIME).timestamp())
        save_roles(case.root/'offline_roles.json', [role])

        def enter():
            session = case.fresh()
            case.login(session)
            case.select(session, role)
            store = session.active[2].store
            store.wall_clock = session.fitting_lottery.clock = lambda: now
            return session, store

        session, store = enter()
        initial_inventory = [(item.template_id,item.count) for item in store.state.items]
        proposed = deepcopy(store.state)
        cases = (
            (3000623, (3000514, 3000515, 3000516)),
            (3000624, (3000517, 3000518, 3000520, 3000521, 3000522)),
            (3000672, range(3000664, 3000667)),
            (3000673, range(3000667, 3000672)),
            (3000714, range(3000706, 3000709)),
            (3000715, range(3000709, 3000714)),
            (3000758, range(3000745, 3000748)),
            (3000759, range(3000748, 3000753)),
        )
        for tid, count in [(3000511, 10), *((box, 2 * len(templates)) for box, templates in cases)]:
            store._deliver(proposed, Offer(f'test.paint-drop.{tid}', tid, count, 'points', 0, 1), 1)
        store._commit(proposed)
        session.active[2]._restore()
        saved = store.path.read_bytes()
        for sequence, (config, count) in enumerate(((27,-1),(28,-1),(27,200)), 120):
            body = struct.pack('>3i', PAINT_ACTIVITY, config, count)
            packet = struct.pack('>IIQQI', 28+len(body), DRAW_REQ, sequence, actor, DRAW_REQ) + body
            ack, = session.handle_request(DRAW_REQ, packet)
            self.assertEqual(op(ack), DRAW_RSP)
            self.assertEqual(struct.unpack_from('>5i', ack, 12), (-120008, PAINT_ACTIVITY, config, count, 0))
        self.assertEqual(store.path.read_bytes(), saved)

        def bag_request(template, sequence, batch=1):
            slot = next(item.position for item in store.state.items if item.template_id == template)
            return item_request(tick=sequence, slot=slot, actor=actor, batch=batch)

        receipts = []
        sequence = 200
        for box, templates in cases:
            branches = len(templates)
            session.gifts.randbelow = lambda _: self.fail('批量超限不应抽取')
            self.assertLess(gift_error(session.handle_request(0x3e80, bag_request(box, sequence, 2))), 0)
            for index, template in enumerate(templates):
                for edge in (0,99):
                    sequence += 2
                    def pick(stop):
                        self.assertEqual(stop, 100 * branches)
                        return 100*index+edge
                    session.gifts.randbelow = pick
                    packet = bag_request(box, sequence)
                    self.assertEqual(gift_error(session.handle_request(0x3e80, packet)), 0)
                    received, = [item for item in store.state.items if item.template_id == template]
                    self.assertEqual((received.count, received.flags), (1,1))
                    self.assertEqual(gift_error(session.handle_request(0x3e80, bag_request(template, sequence+1))), 0)
                    receipts.append(packet)
        expected = {item_palettes()[tid][0] for _, templates in cases for tid in templates}
        self.assertEqual(len(expected), 32)
        self.assertEqual(set(store.state.fashion_palettes.values()), expected)
        self.assertEqual(len(store.state.fashion_palettes), 64)
        self.assertEqual([(item.template_id,item.count) for item in store.state.items],
                         [*initial_inventory,(3000511,10)])
        saved = store.path.read_bytes()
        session.gifts.randbelow = lambda _: self.fail('重送时不应再次抽取')
        for packet in receipts:
            self.assertEqual(gift_error(session.handle_request(0x3e80, packet)), 0)
        self.assertEqual(store.path.read_bytes(), saved)
        palettes = dict(store.state.fashion_palettes)
        session, store = enter()
        self.assertEqual(store.state.fashion_palettes, palettes)

    def test_original_jade_shelves_unlock_all_three_four_and_five_star_palettes(self):
        case = CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=130)
        actor = role['actor_id']
        save_roles(case.root/'offline_roles.json', [role])
        wall = datetime(2026, 11, 2, 0, 1, tzinfo=LOCAL_TIME)
        sequence = 100

        def enter():
            session = case.fresh()
            case.login(session)
            case.select(session, role)
            store = session.active[2].store
            store.wall_clock = lambda: wall.timestamp()
            session.gifts.clock = lambda: float(sequence)
            return session, store

        def send(mid, body):
            nonlocal sequence
            sequence += 1
            request = struct.pack('>IIQQI', 28 + len(body), mid, sequence, actor, mid) + body
            return request, session.handle_request(mid, request)

        def buy(shelf):
            return send(0x37de, struct.pack('>BQIiI', 2, 0, 4402, shelf, 1))

        def hold(template):
            return next(item for item in store.state.items if item.template_id == template)

        def count(template):
            return sum(item.count for item in store.state.items if item.template_id == template)

        def use(template, choice=None):
            nonlocal sequence
            sequence += 1
            slot = hold(template).position
            request = (item_request(tick=sequence, slot=slot, actor=actor) if choice is None
                       else select_request(tick=sequence, slot=slot, actor=actor, indices=(choice,)))
            self.assertEqual(gift_error(session.handle_request(0x3e80, request)), 0)

        def result(mid, body, reply):
            _, packets = send(mid, body)
            packet = next(packet for packet in packets if op(packet) == reply)
            return struct.unpack_from('>i', packet, 12)[0]

        session, store = enter()
        draft = deepcopy(store.state)
        draft.fashion_owned[5150] = 0
        for tid, amount in ((3000509, 1600), (3000508, 30), (3000523, 3)):
            store._deliver(draft, Offer(f'test.jade.source.{tid}', tid, amount, 'points', 0, 1), 1)
        store._commit(draft)
        session.active[2]._restore()
        open_body = struct.pack('>BQI', 1, 0, 4402)
        _, packets = send(0x37de, open_body)
        self.assertEqual(set((42171,42172,42174)) & limit_rows(packets).keys(), {42171,42172,42174})
        before = store.path.read_bytes()
        _, packets = buy(42176)
        self.assertLess(market_error(packets), 0)
        self.assertIn(build_system_chat(PAINT_PENDING_SHELVES[42176], server_time=int(wall.timestamp())), packets)
        self.assertEqual(store.path.read_bytes(), before)

        examples = {}
        rules = session.gifts.catalog['items']
        all_boards = set()
        for shelf, box, stars, cap, cost in ((42174,3000526,3,10,8), (42171,3000736,4,2,20), (42172,3000757,5,1,50)):
            if stars == 3:
                awards = THIRD_STAR_ITEMS
            else:
                awards = [choice['grants'][0]['template_id'] for choice in rules[str(box)]['choices']]
            self.assertEqual(len(awards), {3:71,4:20,5:12}[stars])
            for index, template in enumerate(awards):
                if index % cap == 0 and index:
                    before = store.path.read_bytes()
                    self.assertLess(market_error(buy(shelf)[1]), 0)
                    self.assertEqual(store.path.read_bytes(), before)
                    if stars == 3:
                        wall += timedelta(weeks=1)
                    else:
                        wall = datetime(wall.year+wall.month//12, wall.month%12+1, 1, 0, 1, tzinfo=LOCAL_TIME)
                    _, packets = send(0x37de, open_body)
                    self.assertEqual(limit_rows(packets)[shelf][0], 0)
                jade = count(3000509)
                request, packets = buy(shelf)
                self.assertEqual(market_error(packets), 0)
                self.assertEqual(limit_rows(packets)[shelf][0], index%cap+1)
                self.assertEqual(count(3000509), jade-cost)
                self.assertEqual((hold(box).count, hold(box).flags), (1,1))
                if not index:
                    saved = store.path.read_bytes()
                    self.assertEqual(market_error(session.handle_request(0x37de, request)), 0)
                    self.assertEqual(store.path.read_bytes(), saved)
                if stars == 3:
                    def pick(stop):
                        self.assertEqual(stop, 7100)
                        return 100 * index
                    session.gifts.randbelow = pick
                use(box, None if stars == 3 else index)
                self.assertEqual((hold(template).count, hold(template).flags), (1,1))
                self.assertEqual(count(box), 0)
                use(template)
                self.assertEqual(count(template), 0)
                rid = next(reversed(store.state.fashion_palettes))
                board = store.state.fashion_palettes[rid]
                self.assertEqual((board, boards()[board][2]), (item_palettes()[template][0], stars))
                self.assertNotIn(board, all_boards)
                all_boards.add(board)
                examples.setdefault(stars, (rid,board))
        self.assertEqual(count(3000509), 32)
        self.assertEqual(len(all_boards), 103)

        saved_palettes = dict(store.state.fashion_palettes)
        session, store = enter()
        self.assertEqual(store.state.fashion_palettes, saved_palettes)
        fid = 5150
        outfit = [0] * 35
        outfit[17] = fid
        self.assertEqual(result(0x48a, bytes((2,1))+build_set_wire(outfit)+struct.pack('>i', 700), 0x48b), 0)
        self.assertEqual(result(0x48a, bytes((3,1))+struct.pack('>i', 701), 0x48b), 0)
        for stars, (rid, board) in examples.items():
            hsl = []
            for color in sorted(boards()[board][:2]):
                hue, sat, lum = dye_colors()[color]
                hsl.extend((hue, sat[0], lum[0]))
            dye = bytes((4,)) + struct.pack('>Q10B21sQi', rid,0,0,50,50,*hsl,bytes(21),0,0)
            apply_dye = struct.pack('>BiiiBB', 5,1,fid,0,0,1)+dye+struct.pack('>i', 702+stars)
            self.assertEqual(result(0x48a, apply_dye, 0x48b), 0)
            self.assertEqual(store.state.fashion_dyes[fid]['current'], dye.hex())
            self.assertEqual(result(UNMOUNT, struct.pack('>Q', rid), UNMOUNT_RESULT), 0)
        self.assertEqual((count(3000508),count(3000523)), (0,0))
        third = [rid for rid,board in store.state.fashion_palettes.items() if boards()[board][2]==3][:2]
        selected = struct.pack('>i4Q', 4,*third,examples[4][0],examples[5][0])
        with patch('native_hair_palette.randbelow', side_effect=(149,150)) as roll:
            self.assertEqual(result(DECOMPOSE, selected, DECOMPOSE_RESULT), 0)
        self.assertEqual(roll.call_args_list, [call(1000),call(1000)])
        self.assertEqual((len(store.state.fashion_palettes), count(3000509)), (99,53))

    def test_exchange_actual_costs_periods_and_downstream_painting(self):
        case = CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=100)
        actor = role['actor_id']
        wall = datetime(2026, 11, 22, 12, tzinfo=LOCAL_TIME)
        flow = 100

        def enter(level):
            role['level'] = level
            save_roles(case.root/'offline_roles.json', [role])
            session = case.fresh()
            case.login(session)
            case.select(session, role)
            store = session.active[2].store
            store.wall_clock = lambda: wall.timestamp()
            session.gifts.clock = lambda: float(flow)
            return session, store

        def send(mid, body):
            nonlocal flow
            flow += 1
            raw = struct.pack('>IIQQI', 28 + len(body), mid, flow, actor, mid) + body
            return raw, session.handle_request(mid, raw)

        def exchange(shop, shelf, count=1):
            return send(0x37de, struct.pack('>BQIiI', 2, 0, shop, shelf, count))

        def open_shop(shop):
            _, packets = send(0x37de, struct.pack('>BQI', 1, 0, shop))
            return limit_rows(packets)

        def count(tid):
            return sum(item.count for item in store.state.items if item.template_id == tid)

        def use(tid):
            nonlocal flow
            flow += 1
            slot = next(item.position for item in store.state.items if item.template_id == tid)
            packets = session.handle_request(0x3e80, item_request(tick=flow, slot=slot, actor=actor))
            self.assertEqual(gift_error(packets), 0)
            return packets

        def status(packets, mid):
            return struct.unpack_from('>i', next(p for p in packets if op(p) == mid), 12)[0]

        session, store = enter(100)
        draft = deepcopy(store.state)
        draft.wallets['bound_silver'] = 10**7
        draft.fashion_owned[5150] = 0
        for tid, amount in ((1801570, 1020), (3000510, 1300), (3000509, 20)):
            store._deliver(draft, Offer(f'test.paint-source.{tid}', tid, amount, 'points', 0, 1), 1)
        store._commit(draft)
        session.active[2]._restore()
        original = store.path.read_bytes()
        self.assertNotEqual(market_error(exchange(4418, 16190)[1]), 0)
        sunday_limits = open_shop(4418)
        monday = wall.replace(hour=0) + timedelta(days=1, minutes=1)
        self.assertEqual(sunday_limits[16190][:2], (0, int(monday.timestamp())))
        _, packets = exchange(4418, 16190)
        self.assertIn(build_system_chat(YANNANFEI_LEVEL_NOTICE, server_time=int(wall.timestamp())), packets)
        self.assertNotEqual(market_error(packets), 0)
        self.assertEqual(store.path.read_bytes(), original)

        session, store = enter(101)
        open_shop(4418)
        raw, packets = exchange(4418, 16190, 100)
        self.assertEqual(market_error(packets), 0)
        self.assertEqual(limit_rows(packets)[16190][:2], (100, int(monday.timestamp())))
        self.assertEqual((count(1801570), count(3330226)), (20, 100))
        original = store.path.read_bytes()
        self.assertEqual(market_error(session.handle_request(0x37de, raw)), 0)
        self.assertEqual(store.path.read_bytes(), original)
        session, store = enter(101)
        self.assertEqual(open_shop(4418)[16190][0], 100)
        wall = monday - timedelta(seconds=1)
        self.assertNotEqual(market_error(exchange(4418, 16190)[1]), 0)
        wall = monday
        self.assertEqual(market_error(exchange(4418, 16190)[1]), 0)
        self.assertEqual((count(1801570), count(3330226)), (10, 101))
        self.assertTrue(all(item.flags == 1 for item in store.state.items if item.template_id == 3330226))

        monthly = datetime(2026, 12, 1, 0, 1, tzinfo=LOCAL_TIME)
        self.assertEqual(open_shop(4402)[42177][:2], (0, int(monthly.timestamp())))
        self.assertEqual(market_error(exchange(4402, 42177, 2)[1]), 0)
        self.assertNotEqual(market_error(exchange(4402, 42177)[1]), 0)
        self.assertEqual(market_error(exchange(4402, 42175)[1]), 0)
        self.assertEqual((count(3000509), count(3000510)), (11, 1310))
        saved = store.path.read_bytes()
        _, packets = exchange(4402, 42178)
        self.assertNotEqual(market_error(packets), 0)
        self.assertIn(build_system_chat(PAINT_GIFT_NOTICE, server_time=int(wall.timestamp())), packets)
        self.assertEqual(store.path.read_bytes(), saved)

        for shelf, quantity, template, packed in (
            (42179, 6, 3000508, 6), (42173, 1, 3000508, 10), (42181, 1, 1801584, 1),
            (42183, 1, 10701030, 20), (42184, 1, 1000929, 1),
        ):
            self.assertEqual(market_error(exchange(4402, shelf, quantity)[1]), 0)
            self.assertEqual(count(template), packed)
        self.assertEqual((count(3000509), count(3000510)), (10, 1283))
        before_silver = store.state.wallets['bound_silver']
        use(1000929)
        self.assertEqual(count(1000929), 0)
        self.assertEqual(store.state.wallets['bound_silver'], before_silver + 1000000)

        granite = next(item for item in store.state.items if item.template_id == 10701030)
        _, packets = send(0x4336, struct.pack('>HBHH', 0, 2, granite.position, 1))
        self.assertEqual(status(packets, 0x4337), 0)
        self.assertEqual(count(10701030), 19)

        tiers = {item: item_palettes()[item][0] for item in SECOND_STAR_ITEMS}
        for index, (item, board) in enumerate(tiers.items()):
            if index in (10, 20):
                previous = wall
                self.assertNotEqual(market_error(exchange(4402, 42180)[1]), 0)
                wall += timedelta(days=7)
                if previous < monthly <= wall:
                    self.assertEqual(market_error(exchange(4402, 42177)[1]), 0)
            self.assertEqual(market_error(exchange(4402, 42180)[1]), 0)
            session.gifts.randbelow = lambda bound: 100 * index
            use(3000525)
            self.assertEqual(count(item), 1)
            use(item)
            self.assertIn(board, store.state.fashion_palettes.values())
        self.assertEqual(set(store.state.fashion_palettes.values()), set(tiers.values()))
        self.assertEqual(count(3000510), 83)

        fid = 5150
        outfit = [0] * 35
        outfit[17] = fid
        self.assertEqual(status(send(0x48a, bytes((2,1)) + build_set_wire(outfit) + struct.pack('>i', 700))[1], 0x48b), 0)
        self.assertEqual(status(send(0x48a, bytes((3,1)) + struct.pack('>i', 701))[1], 0x48b), 0)
        rid, board = next(iter(store.state.fashion_palettes.items()))
        hsl = []
        for color in sorted(boards()[board][:2]):
            hue, sat, lum = dye_colors()[color]
            hsl.extend((hue, sat[0], lum[0]))
        dye = bytes((4,)) + struct.pack('>Q10B21sQi', rid, 0, 0, 50, 50, *hsl, bytes(21), 0, 0)
        body = struct.pack('>BiiiBB', 5, 1, fid, 0, 0, 1) + dye + struct.pack('>i', 702)
        self.assertEqual(status(send(0x48a, body)[1], 0x48b), 0)
        self.assertEqual(count(3000508), 0)
        self.assertEqual(store.state.fashion_dyes[fid]['current'], dye.hex())
        session, store = enter(101)
        self.assertEqual(store.state.fashion_dyes[fid]['current'], dye.hex())
        self.assertEqual(status(send(UNMOUNT, struct.pack('>Q', rid))[1], UNMOUNT_RESULT), 0)
        self.assertEqual(count(3000523), 2)
        body = struct.pack('>i2Q', 2,rid,next(r for r in store.state.fashion_palettes if r!=rid))
        materials = count(3000510), count(3000509)
        before = store.path.read_bytes()
        with patch('native_hair_palette.randbelow', side_effect=(149,150)), patch(
                'native_inventory_store.atomic_replace', side_effect=OSError('fixture decompose write failure')):
            self.assertLess(status(send(DECOMPOSE, body)[1], DECOMPOSE_RESULT), 0)
        self.assertEqual(store.path.read_bytes(), before)
        with patch('native_hair_palette.randbelow', side_effect=(149,150)) as roll:
            raw, packets = send(DECOMPOSE, body)
        self.assertEqual(roll.call_args_list, [call(1000),call(1000)])
        self.assertEqual(status(packets, DECOMPOSE_RESULT), 0)
        self.assertEqual((count(3000510),count(3000509)), (materials[0]+20,materials[1]+1))
        session, store = enter(101)
        saved = store.path.read_bytes()
        with patch('native_hair_palette.randbelow') as roll:
            duplicate = session.handle_request(DECOMPOSE, raw)
        roll.assert_not_called()
        self.assertEqual(next(p for p in duplicate if op(p)==DECOMPOSE_RESULT),
                         next(p for p in packets if op(p)==DECOMPOSE_RESULT))
        self.assertEqual(store.path.read_bytes(), saved)
