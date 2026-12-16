"""Isolated mall-to-potential migration through original 459B and 459F packets."""

import copy
import struct
import unittest
from unittest.mock import patch

from emulate_empty_actor import CPU, OUTPUT
from native_items import NormalItem
from native_role_store import save_roles
from test_mall_voucher_exchange import result
from test_native_mall import request as checkout
from test_native_select_gifts import request as use_item
from xinfa_potential import quote_reset


class PotentialResetTests(unittest.TestCase):
    def test_buy_both_orders_convert_existing_ranks_and_reuse_refunds(self):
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
        state.wallets['bound_points'] = 100000
        used = {item.position for item in state.items if item.container == 2}
        slots = iter(slot for slot in range(state.bag_slots) if slot not in used)
        for tid, count in ((6333, 2), (6334, 1), (6313, 2), (6332, 1)):
            state.items.append(NormalItem(tid, state.next_guid, count, next(slots), flags=1))
            state.next_guid += 1
        mall.store._commit(state)
        mall._restore()
        flow = 20

        def item(tid):
            return next(i for i in mall.store.state.items if i.template_id == tid)

        def call(mid, body, *, keep=False):
            nonlocal flow
            flow += 1
            raw = struct.pack('>IIQQI', 28 + len(body), mid, flow, actor, mid) + body
            packets = session.handle_request(mid, raw)
            return (raw, packets) if keep else packets

        def exchange(heart_slot, tid, count):
            body = struct.pack('>HiiHiiii', heart_slot, tid, 1, count, item(tid).position, 0, 0, 0)
            self.assertEqual(result(call(0x459f, body), 0x45a0), 0)

        for tid in (6333, 6334, 6313, 6332):
            flow += 1
            raw = use_item(tick=flow, actor=actor, slot=item(tid).position, indices=(), amounts=())
            self.assertEqual(result(session.handle_request(0x3e80, raw), 0x3e81, 13), 0)
        for idx, tid in ((0, 6333), (2, 6313)):
            exchange(idx, tid, 1)
            self.assertEqual(result(call(0x45a5, struct.pack('>HB', idx, 0)), 0x45a6), 0)
        self.assertNotEqual(result(call(0x459b, b'\0\0'), 0x45ba), 0)

        flow += 1
        raw = checkout([(5642, 1, 18800, 1), (7798, 1, 18800, 1)], tick=flow, actor=actor)
        self.assertEqual(result(session.handle_request(0x3a6b, raw), 0x3a6c), 0)
        self.assertEqual(mall.store.state.wallets['bound_points'], 62400)
        before_capacity = mall.store.state
        full = copy.deepcopy(before_capacity)
        full.cultivation['xinfa']['bag']['0']['peiyang_value'] = 25000
        occupied = {i.position for i in full.items if i.container == 2}
        for slot in range(full.bag_slots):
            if slot not in occupied:
                full.items.append(NormalItem(6313, full.next_guid, 1, slot, flags=1))
                full.next_guid += 1
        mall.store._commit(full)
        mall._restore()
        snap = mall.store.path.read_bytes()
        self.assertNotEqual(result(call(0x459b, b'\0\0'), 0x45ba), 0)
        self.assertEqual(mall.store.path.read_bytes(), snap)
        mall.store._commit(before_capacity)
        mall._restore()

        snap = mall.store.path.read_bytes()
        self.assertNotEqual(result(call(0x459b, b'\0\1'), 0x45ba), 0)
        self.assertEqual(mall.store.path.read_bytes(), snap)
        with patch('native_purchase_store.os.replace', side_effect=OSError('fixture disk full')):
            gold, failed = call(0x459b, b'\0\0', keep=True)
        self.assertNotEqual(result(failed, 0x45ba), 0)
        self.assertEqual(mall.store.path.read_bytes(), snap)
        self.assertEqual((item(2018071901).count, item(2019110801).count), (1, 1))

        self.assertEqual(result(session.handle_request(0x459b, gold), 0x45ba), 0)
        purple, packets = call(0x459b, b'\0\2', keep=True)
        self.assertEqual(result(packets, 0x45ba), 0)
        packet = next(p for p in packets if p[4:8] == bytes.fromhex('000045ba'))
        cpu = CPU(packet[12:])
        self.assertEqual(cpu.run(0x398d130), (0, 10))
        self.assertEqual((cpu.read(OUTPUT + 4, 2), cpu.read(OUTPUT + 6, 4)), (2, 510))
        self.assertEqual((item(2018071902).count, item(2019110802).count), (500, 100))
        self.assertEqual((item(2018071902).flags, item(2019110802).flags), (1, 1))
        self.assertFalse(any(i.template_id in (2018071901, 2019110801) for i in mall.store.state.items))
        for idx in ('0', '2'):
            row = mall.store.state.cultivation['xinfa']['bag'][idx]
            self.assertEqual((row['primary_levels'], row['peiyang_value']), ([0] * 8, 0))

        exchange(1, 2018071902, 500)
        exchange(3, 2019110802, 100)
        snap = mall.store.path.read_bytes()
        self.assertEqual(result(session.handle_request(0x459b, purple), 0x45ba), 0)
        self.assertEqual(mall.store.path.read_bytes(), snap)

        cold = case.fresh()
        case.login(cold)
        case.select(cold, role)
        loaded = cold.active[2].store.state
        self.assertEqual(loaded.cultivation['xinfa'], mall.store.state.cultivation['xinfa'])
        self.assertEqual([loaded.cultivation['xinfa']['bag'][i]['peiyang_value'] for i in ('1', '3')], [500, 400])
        self.assertFalse(any(i.template_id in (2018071902, 2019110802) for i in loaded.items))

    def test_original_rates_fractional_remainder_and_missing_opening(self):
        role = {'bag_slots': 68}
        for heart, rate in ((516, 1), (517, 1), (518, 1), (519, 1), (520, 1),
                            (510, 5), (608, 20), (609, 2), (610, 5), (611, 2),
                            (612, 5), (515, 4), (521, 5), (514, 20)):
            with self.subTest(heart=heart):
                row = {'id': heart, 'peiyang_value': 4 * rate - 1, 'cycle': 2}
                quote = quote_reset(role, {'bag': {'0': row}}, {'position': 0})
                self.assertEqual(quote['grants'][0]['count'], 3)
                self.assertEqual(quote['progress']['bag']['0']['peiyang_value'], rate - 1)
                self.assertEqual(quote['progress']['bag']['0']['cycle'], 2)
                self.assertEqual(quote['materials'][0]['template_id'], 2018071901 if rate == 1 else 2019110801)
                awake = dict(row, cycle=9, awake_level=1, is_awake=1,
                             primary_levels=[1] + [0] * 7, primary_exp=[1] + [0] * 7)
                quote = quote_reset(role, {'bag': {'0': awake}}, {'position': 0})
                self.assertEqual(quote['grants'][0]['count'], (4 * rate + 20) // rate)
                self.assertEqual(quote['progress']['bag']['0']['awake_level'], 1)
        for row in ({'id': 510, 'peiyang_value': 4}, {'id': 501, 'peiyang_value': 500},
                    {'id': 516, 'awake_level': 2, 'peiyang_value': 40}):
            with self.assertRaises(ValueError):
                quote_reset(role, {'bag': {'0': row}}, {'position': 0})
