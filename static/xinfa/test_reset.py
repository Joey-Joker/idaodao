"""Buy both original pills and exercise the native Xinfa reset transaction."""

import copy
import struct
import unittest
from unittest.mock import patch

from emulate_empty_actor import CPU, OUTPUT, STREAM
from native_items import NormalItem
from native_role_store import save_roles
from test_mall_voucher_exchange import result
from test_native_mall import request as checkout
from test_native_select_gifts import request as use_item
from xinfa_protocol import reset_credit_update


class ResetTests(unittest.TestCase):
    def test_mall_purchase_paid_ranks_reset_replay_and_reload(self):
        from test_career_session_integration import CareerSessionTests

        case = CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=130)
        save_roles(case.root / 'offline_roles.json', [role])
        session = case.fresh()
        case.login(session)
        case.select(session, role)
        actor = role['actor_id']
        mall = session.active[2]
        state = copy.deepcopy(mall.store.state)
        state.wallets.update(xiuwei=1_000_000, points=10000, bound_points=10000)
        occupied = {item.position for item in state.items if item.container == 2}
        first, second, *_ = [slot for slot in range(state.bag_slots) if slot not in occupied]
        state.items.extend([NormalItem(6304, state.next_guid, 2, first, flags=1),
                            NormalItem(6313, state.next_guid + 1, 1, second, flags=1)])
        state.next_guid += 2
        mall.store._commit(state)
        mall._restore()
        flow = 20

        def call(mid, body, *, keep=False):
            nonlocal flow
            flow += 1
            raw = struct.pack('>IIQQI', 28 + len(body), mid, flow, actor, mid) + body
            packets = session.handle_request(mid, raw)
            return (raw, packets) if keep else packets

        def value(mid, body, acknowledge, offset=12):
            self.assertEqual(result(call(mid, body), acknowledge, offset), 0)

        def heart_node(position, node):
            return call(0x458c, struct.pack('>BBBBH', 1, position, node, 0, 0))

        def pill_count(tid):
            return sum(i.count for i in mall.store.state.items if i.template_id == tid)

        def reset(position):
            return call(0x45b5, struct.pack('>H', position), keep=True)

        for tid in (6304, 6313):
            flow += 1
            item = next(i for i in mall.store.state.items if i.template_id == tid)
            raw = use_item(tick=flow, actor=actor, slot=item.position, indices=(), amounts=())
            self.assertEqual(result(session.handle_request(0x3e80, raw), 0x3e81, 13), 0)
        value(0x45af, struct.pack('>HBB', 0, 0, 0), 0x45b0, 16)

        # Spent legacy experience, a full breakthrough, two ranks in one skill family,
        # and real potential exchange/training, all through their regular entry points.
        value(0x459d, struct.pack('>Hi', 0, 37), 0x459e)
        for node in (0, 2, 6, 4, 8):
            self.assertEqual(result(heart_node(0, node), 0x458d), 0)
        value(0x45a1, struct.pack('>H', 0), 0x45a2)
        for sid in (19000031, 19000032):
            old_skill, packets = call(0x45ad, struct.pack('>Hi', 0, sid), keep=True)
            self.assertEqual(result(packets, 0x45ae, 26), 0)
        book = next(i for i in mall.store.state.items if i.template_id == 6304)
        value(0x459f, struct.pack('>HiiHiiii', 0, 6304, 1, 1, book.position, 0, 0, 0), 0x45a0)
        value(0x45a5, struct.pack('>HB', 0, 0), 0x45a6)

        for node in (0, 3):
            self.assertEqual(result(heart_node(1, node), 0x458d), 0)
        value(0x45ad, struct.pack('>Hi', 1, 19000141), 0x45ae, 26)

        file_before = mall.store.path.read_bytes()
        self.assertNotEqual(result(reset(0)[1], 0x45b6, 22), 0)
        self.assertEqual(mall.store.path.read_bytes(), file_before)

        flow += 1
        raw = checkout([(333, 1, 0, 1)], tick=flow, actor=actor)
        self.assertEqual(result(session.handle_request(0x3a6b, raw), 0x3a6c), 0)
        self.assertEqual((pill_count(150301), pill_count(150302)), (1, 1))
        self.assertEqual(mall.store.state.wallets['bound_points'], 10000)
        file_before = mall.store.path.read_bytes()
        with patch('native_purchase_store.os.replace', side_effect=OSError('fixture disk full')):
            blue, failed = reset(0)
        self.assertNotEqual(result(failed, 0x45b6, 22), 0)
        self.assertEqual(mall.store.path.read_bytes(), file_before)
        self.assertEqual((pill_count(150301), pill_count(150302)), (1, 1))

        before = mall.store.state.wallets['xiuwei']
        self.assertEqual(before, 1_000_000 - 136037 - 42000)
        self.assertEqual(result(session.handle_request(0x45b5, blue), 0x45b6, 22), 0)
        self.assertEqual((pill_count(150301), pill_count(150302)), (0, 1))
        xinfa = mall.store.state.cultivation['xinfa']
        self.assertEqual(xinfa['reset_xiuwei'], 136037)
        self.assertEqual(xinfa['pages']['0']['0'], 0)
        row = xinfa['bag']['0']
        self.assertEqual((row['cycle'], row['level'], row['exp'], row['node_levels'], row['skills']),
                         (0, 0, 0, {}, []))
        self.assertEqual((row['primary_levels'][0], row['peiyang_value']), (1, 80))
        self.assertNotIn(19000032, session.profile['skills'])
        self.assertFalse(any(packet[4:8] == bytes.fromhex('000045ae')
                             for packet in session.handle_request(0x45ad, old_skill)))

        purple, packets = reset(1)
        self.assertEqual(result(packets, 0x45b6, 22), 0)
        response = next(packet for packet in packets if packet[4:8] == bytes.fromhex('000045b6'))
        decoder = CPU(response[12:])
        self.assertEqual(decoder.run(0x398d830), (0, 14))
        self.assertEqual((decoder.read(OUTPUT, 2), decoder.read(OUTPUT + 2, 8)), (1, 178037))
        self.assertEqual((pill_count(150301), pill_count(150302)), (0, 0))
        self.assertEqual(mall.store.state.wallets['xiuwei'], before)

        # Refunds pay a real node and a real skill. Late replays keep the new balance.
        self.assertEqual(result(heart_node(0, 0), 0x458d), 0)
        packets = heart_node(0, 2)
        self.assertEqual(result(packets, 0x458d), 0)
        self.assertIn(reset_credit_update(174037), packets)
        value(0x45ad, struct.pack('>Hi', 0, 19000031), 0x45ae, 26)
        self.assertEqual(mall.store.state.wallets['xiuwei'], before)
        file_after = mall.store.path.read_bytes()
        packets = session.handle_request(0x45b5, purple)
        response = next(packet for packet in packets if packet[4:8] == bytes.fromhex('000045b6'))
        self.assertEqual(struct.unpack_from('>HQi', response, 12), (1, 144037, 0))
        self.assertEqual(mall.store.path.read_bytes(), file_after)
        self.assertNotEqual(result(reset(0)[1], 0x45b6, 22), 0)

        flow += 1
        raw = checkout([(332, 1, 8800, 0)], tick=flow, actor=actor)
        self.assertEqual(result(session.handle_request(0x3a6b, raw), 0x3a6c), 0)
        self.assertEqual(pill_count(150302), 1)
        self.assertEqual(mall.store.state.wallets['points'], 1200)
        self.assertNotEqual(result(reset(0)[1], 0x45b6, 22), 0)
        self.assertEqual(pill_count(150302), 1)
        self.assertEqual(result(heart_node(1, 0), 0x458d), 0)
        self.assertEqual(result(heart_node(1, 3), 0x458d), 0)
        self.assertEqual(result(reset(1)[1], 0x45b6, 22), 0)
        self.assertEqual(pill_count(150302), 0)
        self.assertEqual(mall.store.state.cultivation['xinfa']['reset_xiuwei'], 144037)

        cold = case.fresh()
        case.login(cold)
        case.select(cold, role)
        loaded = cold.active[2].store.state
        self.assertEqual(loaded.cultivation['xinfa'], mall.store.state.cultivation['xinfa'])
        self.assertEqual(loaded.wallets['xiuwei'], before)

    def test_native_reset_request_and_credit_notification(self):
        request = CPU(struct.pack('>H', 3))
        self.assertEqual(request.run(0x393c990), (0, 2))
        self.assertEqual(request.read(OUTPUT, 2), 3)
        notification = CPU(reset_credit_update(2**32 + 12000)[12:])
        notification.reg.update(rcx=STREAM, rdx=OUTPUT)
        self.assertEqual(notification.run(0x38e8430), (0, 8))
        self.assertEqual(notification.read(OUTPUT, 8), 2**32 + 12000)

    def test_incomplete_old_history_awakened_and_empty_books_refused(self):
        from xinfa_reset import quote

        for row in (dict(id=501, cycle=1), dict(id=501, cycle=0, awake_level=1),
                    dict(id=516, cycle=0), dict(id=510, cycle=0)):
            progress = {'bag': {'0': row}}
            with self.assertRaises(ValueError):
                quote(progress, {'position': 0})
