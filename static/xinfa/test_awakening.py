"""Original two-phase awakening, mall pill usage, and recoverable refunds."""

import copy
import struct
import unittest
from dataclasses import replace
from unittest.mock import patch

import xinfa_catalog as catalog
from emulate_empty_actor import CPU, OUTPUT
from jingmai_catalog import node_tables
from native_items import NormalItem
from native_role_store import save_roles
from test_mall_voucher_exchange import result
from test_native_mall import request as checkout
from xinfa_nodes import topology
from xinfa_skills import cost_rows


class AwakeningTests(unittest.TestCase):
    def test_awaken_shura_then_buy_and_use_purple_reset_pill(self):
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
        state.wallets.update(xiuwei=5_000_000, points=10_000)
        ranks = node_tables()[0]
        maximum = {}
        for group, rank in ranks:
            maximum[group] = max(rank, maximum.get(group, 0))

        # Prior paid ranks are fixture data. All new nodes, the purchase,
        # material charge, potential refund and pill use use real entry points.
        prior = {catalog.array(catalog.cycle_row(501, stage), 'm_nTopologyID')[0] for stage in range(7)}
        history = {}
        paid_nodes = 0
        for (board, node), entry in topology().items():
            if board not in prior:
                continue
            group = catalog.integer(entry, 'm_nAcupointGroup')
            rank = maximum[group]
            history[f'{board}:{node}'] = rank
            paid_nodes += sum(catalog.integer(ranks[group, i], 'm_nExp') for i in range(1, rank+1))
        active = [{'channel': 0, 'position': int(key.split(':')[1]), 'level': rank}
                  for key, rank in history.items() if key.startswith('1016:')]
        book = {'id': 501, 'cycle': 6, 'level': 0, 'exp': 0, 'node_levels': history,
                'active': active, 'skills': [19000037], 'primary_levels': [1] + [0] * 7,
                'peiyang_value': 480}
        state.cultivation['xinfa'] = {'bag': {'0': book}, 'pages': {'0': {'0': 0}}, 'page_names': ['心法一']}
        used = {item.position for item in state.items if item.container == 2}
        slot = next(s for s in range(state.bag_slots) if s not in used)
        state.items.append(NormalItem(150245, state.next_guid, 29, slot, flags=1))
        state.next_guid += 1
        mall.store._commit(state)
        mall._restore()
        flow = 20

        def call(mid, body, *, keep=False):
            nonlocal flow
            flow += 1
            raw = struct.pack('>IIQQI', 28 + len(body), mid, flow, actor, mid) + body
            packets = session.handle_request(mid, raw)
            return (raw, packets) if keep else packets

        def heart():
            return mall.store.state.cultivation['xinfa']['bag']['0']

        def count(tid):
            return sum(i.count for i in mall.store.state.items if i.template_id == tid)

        start, packets = call(0x45a1, b'\0\0', keep=True)
        self.assertEqual(result(packets, 0x45a2), 0)
        self.assertEqual((heart()['cycle'], heart()['is_awake'], count(150245)), (6, 1, 29))
        self.assertIn(1207, catalog.effect_ids(mall.store.state.cultivation['xinfa'])['equipped']['0'])
        before = mall.store.path.read_bytes()
        self.assertNotEqual(result(call(0x45a1, b'\0\0'), 0x45a2), 0)
        self.assertEqual(mall.store.path.read_bytes(), before)
        for node in (0, 1, 4, 6, 9, 12, 14):
            body = struct.pack('>BBBBH', 1, 0, node, 0, 0)
            self.assertEqual(result(call(0x458c, body), 0x458d), 0)
        self.assertEqual(mall.store.state.wallets['xiuwei'], 1_340_000)
        before = mall.store.path.read_bytes()
        self.assertNotEqual(result(call(0x45a1, b'\0\0'), 0x45a2), 0)
        self.assertEqual(mall.store.path.read_bytes(), before)
        self.assertEqual(count(150245), 29)

        state = copy.deepcopy(mall.store.state)
        existing = next(i for i in state.items if i.template_id == 150245)
        state.items[state.items.index(existing)] = replace(existing, count=30)
        mall.store._commit(state)
        mall._restore()
        before = mall.store.path.read_bytes()
        with patch('native_purchase_store.os.replace', side_effect=OSError('fixture disk full')):
            finish, packets = call(0x45a1, b'\0\0', keep=True)
        self.assertNotEqual(result(packets, 0x45a2), 0)
        self.assertEqual(mall.store.path.read_bytes(), before)
        self.assertEqual(count(150245), 30)
        self.assertEqual(result(session.handle_request(0x45a1, finish), 0x45a2), 0)
        self.assertEqual((heart()['cycle'], heart()['is_awake'], heart()['awake_level']), (7, 0, 1))
        self.assertEqual((heart()['peiyang_value'], heart()['primary_levels']), (500, [0] * 8))
        attrs = catalog.effect_ids(mall.store.state.cultivation['xinfa'])['equipped']['0']
        self.assertEqual(attrs[-2:], [1207, 1208])
        self.assertEqual(count(150245), 0)
        before = mall.store.path.read_bytes()
        self.assertEqual(result(session.handle_request(0x45a1, start), 0x45a2), 0)
        self.assertEqual(result(session.handle_request(0x45a1, finish), 0x45a2), 0)
        self.assertEqual(mall.store.path.read_bytes(), before)

        self.assertEqual(result(call(0x45a5, bytes(3)), 0x45a6), 0)
        self.assertEqual((heart()['peiyang_value'], heart()['primary_levels'][0]), (400, 1))

        flow += 1
        packet = checkout([(332, 1, 8800, 0)], tick=flow, actor=actor)
        self.assertEqual(result(session.handle_request(0x3a6b, packet), 0x3a6c), 0)
        self.assertEqual((count(150302), mall.store.state.wallets['points']), (1, 1200))
        reset, packets = call(0x45b5, b'\0\0', keep=True)
        self.assertEqual(result(packets, 0x45b6, 22), 0)
        response = next(p for p in packets if p[4:8] == bytes.fromhex('000045b6'))
        cpu = CPU(response[12:])
        self.assertEqual(cpu.run(0x398d830), (0, 14))
        paid_skills = sum(cost_rows()[sid]['cost_xiuwei'] for sid in range(19000031, 19000038))
        self.assertEqual(cpu.read(OUTPUT + 2, 8), paid_nodes + 3_660_000 + paid_skills)
        self.assertEqual((count(150302), count(150245)), (0, 30))
        self.assertEqual((heart()['cycle'], heart()['is_awake'], heart()['awake_level'], heart()['peiyang_value']),
                         (0, 0, 0, 500))
        self.assertEqual((heart()['node_levels'], heart()['skills']), ({}, []))
        after = mall.store.path.read_bytes()
        self.assertEqual(result(session.handle_request(0x45b5, reset), 0x45b6, 22), 0)
        self.assertEqual(mall.store.path.read_bytes(), after)
        cold = case.fresh()
        case.login(cold)
        case.select(cold, role)
        self.assertEqual(cold.active[2].store.state.cultivation['xinfa'], mall.store.state.cultivation['xinfa'])
        self.assertEqual(sum(i.count for i in cold.active[2].store.state.items if i.template_id == 150245), 30)

    def test_original_all_awake_material_pairs_and_unawakened_gold_potential(self):
        from xinfa_reset import quote as reset
        from xinfa_nodes import selected_topology

        ranks = node_tables()[0]
        maximum = {}
        for group, rank in ranks:
            maximum[group] = max(rank, maximum.get(group, 0))
        cases = catalog.rows('XinFaAwakeTable')
        self.assertEqual(len(cases), 22)
        for rule in cases:
            heart = int(rule['m_nXinFaID'])
            cycle = int(rule['m_nCycle'])
            with self.subTest(heart=heart, cycle=cycle):
                row = {'id': heart, 'cycle': cycle - 1, 'is_awake': 1, 'level': 0, 'exp': 0,
                       'peiyang_value': 425}
                awake_board = selected_topology(row)
                old_boards = {selected_topology(dict(row, cycle=i, is_awake=0)) for i in range(cycle)}
                row['node_levels'] = {
                    f'{board}:{node}': maximum[int(entry['m_nAcupointGroup'])]
                    for (board, node), entry in topology().items() if board in old_boards | {awake_board}
                }
                with self.assertRaisesRegex(ValueError, '处于高阶突破状态'):
                    reset({'bag': {'0': row}}, {'position': 0})
                completed, charged = catalog.old_breakthrough(row)
                self.assertEqual((completed['cycle'], completed['is_awake'], completed['awake_level']),
                                 (cycle, 0, 1))
                self.assertEqual(charged, [{'template_id': int(rule['m_nAwakeItemIDArray'][0]['v']),
                                            'count': int(rule['m_nAwakeItemNumArray'][0]['v'])}])
                quote = reset({'bag': {'0': completed}}, {'position': 0})
                self.assertEqual(quote['grants'], [dict(charged[0], flags=1)])
                self.assertEqual(quote['materials'], [{'template_id': 150302, 'count': 1}])
                self.assertEqual(quote['progress']['bag']['0']['peiyang_value'], 425)

        base = {'id': 518, 'cycle': 0, 'level': 0, 'exp': 0, 'peiyang_value': 23,
                'primary_levels': [1] + [0] * 7, 'active': [{'channel': 0, 'position': 0, 'level': 1}]}
        base['node_levels'] = {f'{selected_topology(base)}:0': 1}
        quote = reset({'bag': {'0': base}}, {'position': 0})
        self.assertEqual(quote['grants'], [])
        self.assertEqual(quote['materials'], [{'template_id': 150302, 'count': 1}])
        self.assertEqual((quote['progress']['bag']['0']['peiyang_value'],
                          quote['progress']['bag']['0']['primary_levels']), (23, [1] + [0] * 7))
