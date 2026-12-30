"""已核实的字段布局与当前本地路由回归。
camp 布局依据 camp_raw_disassembly_20261126.txt；状态业务映射另行验收。
"""
import copy
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

import yulingong_catalog as catalog
import yulingong_protocol as wire
from native_purchase_store import PurchaseStore
from native_yulingong import Yulingong
from yulingong_state import initial

ACTOR = 0xFEDCBA9876543210


def request(mid, body, actor=ACTOR, tick=1):
    return struct.pack('>IIIIQI', 28 + len(body), mid, 0, tick, actor, mid) + body


def read_node_fields(packet, offset):
    # 原生前三项为 iStatus/iChallenge_cnt/iQuality；这里只读原始向量，不赋业务语义。
    fields = struct.unpack_from('>4i', packet, offset)
    count = fields[3]
    if not 0 <= count <= 40:
        raise ValueError('stNode 词缀计数超出0..40')
    fields += struct.unpack_from('>' + str(count + 2) + 'i', packet, offset + 16)
    return fields, offset + 24 + 4 * count


class YulingongProtocolTests(unittest.TestCase):
    def parse_query(self, packet):
        self.assertEqual(struct.unpack_from('>III', packet),
                         (len(packet), wire.QUERY_REPLY, wire.QUERY_REPLY))
        offset = 12

        def take(fmt):
            nonlocal offset
            values = struct.unpack_from(fmt, packet, offset)
            offset += struct.calcsize(fmt)
            return values

        available, highest = take('>2i')
        self.assertTrue(1 <= available <= 20)
        self.assertTrue(0 <= highest <= available)
        # 首字段 A 决定 master 数组长度；第二字段 H 是已清最高层。
        masters = take('>' + str(available) + 'i')
        self.assertTrue(all(flag in (0, 1) for flag in masters))
        map_offset = offset
        route, camp_count = take('>2i')
        self.assertEqual(camp_count, 6)
        nodes = []
        camps = []
        for _ in range(camp_count):
            node_count, = take('>i')
            self.assertTrue(0 <= node_count <= 5)
            for _ in range(node_count):
                record, offset = read_node_fields(packet, offset)
                nodes.append(record)
            imprint_num, imprint_count = take('>2i')
            self.assertTrue(0 <= imprint_count <= 9)
            camp_imprints = [take('>2i') for _ in range(imprint_count)]
            selected, = take('>i')
            candidates = [take('>2i') for _ in range(3)]
            camps.append(NS(node_count=node_count, imprint_num=imprint_num,
                            imprints=camp_imprints, selected=selected, candidates=candidates))
        imprint_count, = take('>i')
        self.assertTrue(0 <= imprint_count <= 9)
        imprints = [take('>2i') for _ in range(imprint_count)]
        stamina = take('>4i')
        forge = take('>iiBQiiB')
        self.assertEqual(offset, len(packet))
        return NS(available=available, highest=highest, masters=masters, map_offset=map_offset,
                  route=route, nodes=nodes, camps=camps, imprints=imprints, stamina=stamina, forge=forge)

    def test_only_client_request_opcodes_are_admitted(self):
        self.assertEqual(wire.REQUESTS,
                         {0x4395, 0x4397, 0x4399, 0x439C, 0x43B1, 0x43B3, 0x43B5,
                          0x43E4, 0x43E6})
        for mid in (0x4396, 0x4398, 0x439A, 0x439B, 0x439D,
                    0x43B2, 0x43B4, 0x43B6, 0x43E5, 0x43E7, 0xFFFF):
            with self.subTest(mid=mid), self.assertRaises(ValueError):
                wire.decode(request(mid, bytes(4)), mid, ACTOR)

    def test_request_bodies_preserve_route_positions_and_signed_fields(self):
        cases = (
            (wire.QUERY, struct.pack('>i', 102), dict(level=102)),
            (wire.RECON, struct.pack('>3i', 110, 5, 4),
             dict(level=110, camp_pos=6, node_pos=5)),
            (wire.CHALLENGE, struct.pack('>4iB', 102, 5, 4, 1, 1),
             dict(level=102, camp_pos=6, node_pos=5, double_drop=1, training=True)),
            (wire.CHALLENGE, struct.pack('>4iB', 1, 0, 0, 0, 0),
             dict(level=1, camp_pos=1, node_pos=1, double_drop=0, training=False)),
            (wire.QUIT, struct.pack('>i', -1), dict(reserved=-1)),
            (wire.IMPRINT_GET, struct.pack('>2i', 102, 5),
             dict(level=102, camp_pos=5)),
            (wire.IMPRINT_SELECT, struct.pack('>3i', 102, 5, 2),
             dict(level=102, camp_pos=5, index=2)),
            (wire.IMPRINT_RESET, struct.pack('>2i', 102, 5),
             dict(level=102, camp_pos=5)),
            (wire.FORGE_DO, struct.pack('>iiBi', 0x30, 2, 1, 7),
             dict(bag_type=0x30, bag_pos=2, forge_type=1, target_attr=7)),
            (wire.FORGE_SAVE, struct.pack('>iiB', 0x30, 2, 1),
             dict(bag_type=0x30, bag_pos=2, is_save=True)),
            (wire.FORGE_SAVE, struct.pack('>iiB', 0x30, 2, 0),
             dict(bag_type=0x30, bag_pos=2, is_save=False)),
        )
        for mid, body, expected in cases:
            with self.subTest(mid=mid, expected=expected):
                self.assertEqual(wire.decode(request(mid, body, tick=2**32 - 1),
                                             mid, ACTOR), expected)

    def test_wire_zero_based_positions_map_to_catalog_one_based_slots(self):
        request_body = struct.pack('>4iB', 102, 5, 4, 0, 0)
        decoded = wire.decode(request(wire.CHALLENGE, request_body), wire.CHALLENGE, ACTOR)
        self.assertEqual((decoded['camp_pos'], decoded['node_pos']), (6, 5))
        slots = catalog.resources()['level_nodes']['102']
        self.assertEqual(int(slots[(decoded['camp_pos'] - 1) * 5 + decoded['node_pos'] - 1]), 3502)

    def test_each_request_rejects_bad_envelope_and_body_size(self):
        for mid, size in ((wire.QUERY, 4), (wire.RECON, 12),
                          (wire.CHALLENGE, 17), (wire.QUIT, 4),
                          (wire.IMPRINT_GET, 8), (wire.IMPRINT_SELECT, 12),
                          (wire.IMPRINT_RESET, 8), (wire.FORGE_DO, 13),
                          (wire.FORGE_SAVE, 9)):
            original = request(mid, bytes(size))
            mutations = [original[:-1], original + bytes(1), bytearray(original)]
            for offset, fmt, value in ((0, '>I', len(original) + 1),
                                       (4, '>I', mid + 1), (8, '>I', 1),
                                       (16, '>Q', ACTOR - 1), (24, '>I', mid + 1)):
                changed = bytearray(original)
                struct.pack_into(fmt, changed, offset, value)
                mutations.append(bytes(changed))
            for index, changed in enumerate(mutations):
                with self.subTest(mid=mid, mutation=index), self.assertRaises(ValueError):
                    wire.decode(changed, mid, ACTOR)

    def test_actor_must_be_an_owned_unsigned_64_bit_integer(self):
        packet = request(wire.QUERY, struct.pack('>i', 1))
        for actor in (0, -1, 2**64, True, str(ACTOR), None):
            with self.subTest(actor=actor), self.assertRaises(ValueError):
                wire.decode(packet, wire.QUERY, actor)
        for actor in (1, 2**64 - 1):
            packet = request(wire.QUERY, struct.pack('>i', 1), actor)
            self.assertEqual(wire.decode(packet, wire.QUERY, actor), dict(level=1))

    def test_training_byte_accepts_only_zero_and_one(self):
        for training in (2, 255):
            body = struct.pack('>4iB', 1, 0, 0, 0, training)
            with self.subTest(training=training), self.assertRaisesRegex(ValueError, '训练模式'):
                wire.decode(request(wire.CHALLENGE, body), wire.CHALLENGE, ACTOR)

    def test_all_routes_follow_native_camp_framing_and_preserve_node_positions(self):
        for route, slots in catalog.resources()['level_nodes'].items():
            route = int(route)
            cleared = [node for index, node in enumerate(slots) if node and index % 3 == 0]
            masters = [catalog.master_node_ids(level) for level in range(1, 12)]
            with self.subTest(route=route):
                flags = tuple(int(any(node in cleared for node in ids)) for ids in masters)
                highest = max((index + 1 for index, flag in enumerate(flags) if flag), default=0)
                available = min(11, highest + 1)
                packet = wire.query(route, available, cleared, 800, slots, masters)
                snapshot = self.parse_query(packet)
                self.assertEqual((snapshot.route, snapshot.stamina[0]), (route, 800))
                expected_counts = [4] * 5 + [5] if route <= 10 else [1] * 5 + [5]
                self.assertEqual([camp.node_count for camp in snapshot.camps], expected_counts)
                self.assertEqual(len(snapshot.nodes), sum(expected_counts))
                self.assertEqual((snapshot.available, snapshot.highest), (available, highest))
                self.assertEqual(snapshot.masters, flags[:available])
                self.assertEqual(snapshot.map_offset, 20 + 4 * available)
                self.assertEqual(len(packet), 314 + 4 * available + sum(
                    24 + 4 * fields[3] for fields in snapshot.nodes))
                self.assertEqual(snapshot.imprints, [])

    def test_production_camp_preserves_all_independent_imprint_fields(self):
        nodes = [wire._node(1, 0, 0), wire._node(2, 7, 1, (220011,))]
        imprints = ((0x01020304, -7), (0x11223344, 2**31 - 1))
        candidates = ((17, 3), (19, -2), (23, 0))
        data = wire._camp(nodes, 37, imprints, -1, candidates)
        expected = struct.pack('>i', 2) + b''.join(nodes)
        expected += struct.pack('>2i', 37, 2)
        expected += b''.join(struct.pack('>2i', *pair) for pair in imprints)
        expected += struct.pack('>i', -1)
        expected += b''.join(struct.pack('>2i', *pair) for pair in candidates)
        self.assertEqual(data, expected)
        self.assertEqual(len(data), 40 + sum(map(len, nodes)) + 8 * len(imprints))
        self.assertEqual(len(wire._camp([], 0, (), 0, ((0, 0),) * 3)), 40)

    def test_query_progress_preserves_sparse_layers_and_final_branch_clear(self):
        masters = [catalog.master_node_ids(level) for level in range(1, 12)]
        slots = catalog.resources()['level_nodes']['102']
        snapshot = self.parse_query(wire.query(102, 11, [42, 3502], 60, slots, masters))
        self.assertEqual(snapshot.masters, (0, 1) + (0,) * 8 + (1,))
        self.assertEqual(snapshot.imprints, [])
        self.assertEqual((snapshot.route, snapshot.available, snapshot.highest), (102, 11, 11))

    def test_query_does_not_reuse_camp_coordinates_as_challenge_counts(self):
        slots = catalog.resources()['level_nodes']['102']
        masters = [catalog.master_node_ids(level) for level in range(1, 12)]
        snapshot = self.parse_query(wire.query(102, 11, [], 100, slots, masters))
        self.assertTrue(snapshot.nodes)
        self.assertEqual({fields[1] for fields in snapshot.nodes}, {0})
        self.assertEqual({fields[2] for fields in snapshot.nodes}, {0})

    def test_query_node_headers_follow_catalog_slots_without_coordinate_leakage(self):
        resources = catalog.resources()
        slots_by_route = resources['level_nodes']
        cleared = [next(int(node) for node in slots if node)
                   for slots in slots_by_route.values()]
        masters = [catalog.master_node_ids(level) for level in range(1, 12)]
        for route, slots in slots_by_route.items():
            route = int(route)
            with self.subTest(route=route):
                snapshot = self.parse_query(wire.query(
                    route, 11, cleared, 100, slots, masters))
                expected = []
                for camp_index in range(6):
                    camp_slots = slots[camp_index * 5:(camp_index + 1) * 5]
                    count = max((index + 1 for index, node in enumerate(camp_slots) if node),
                                default=0)
                    self.assertEqual(snapshot.camps[camp_index].node_count, count)
                    for node_pos, node_id in enumerate(camp_slots[:count], 1):
                        status = (catalog.node_status(route, camp_index + 1, node_pos, cleared)
                                  if node_id else 0)
                        expected.append((status, 0, 0))
                self.assertEqual([fields[:3] for fields in snapshot.nodes], expected)
                self.assertEqual(len(snapshot.nodes), len(expected))

        first_route = self.parse_query(wire.query(
            1, 11, [1], 100, slots_by_route['1'], masters))
        self.assertEqual([fields[:3] for fields in first_route.nodes[:4]],
                         [(3, 0, 0), (2, 0, 0), (1, 0, 0), (1, 0, 0)])

    def test_query_final_layer_cap_keeps_map_imprints_empty(self):
        slots = catalog.resources()['level_nodes']['1']
        masters = [catalog.master_node_ids(level) for level in range(1, 12)]
        cleared = [node for node in slots if node] + [3501]
        snapshot = self.parse_query(wire.query(1, 11, cleared, 100, slots, masters))
        self.assertEqual((snapshot.available, snapshot.highest), (11, 11))
        self.assertEqual(snapshot.masters, (1,) + (0,) * 9 + (1,))
        self.assertEqual(snapshot.imprints, [])
        with self.assertRaisesRegex(ValueError, '层数'):
            wire.query(1, 1, cleared, 100, slots, [[21]] * 21)

    def test_decoder_reads_master_count_from_a_and_rejects_h_sized_arrays(self):
        map_body = struct.pack('>2i', 102, 6)
        map_body += bytes(40 * 6)
        map_body += struct.pack('>i', 0)
        tail = map_body + struct.pack('>4i', 0x01020304, -2, 12345, 0) + bytes(26)
        cases = ((1, 0, (0,)), (3, 2, (0, 1, 0)),
                 (11, 10, (0,) * 9 + (1, 0)), (11, 11, (0,) * 10 + (1,)))
        for available, highest, flags in cases:
            with self.subTest(available=available, highest=highest):
                prefix = struct.pack('>2i', available, highest)
                encoded_flags = struct.pack('>' + str(available) + 'i', *flags)
                packet = wire.packet(wire.QUERY_REPLY, prefix + encoded_flags + tail)
                snapshot = self.parse_query(packet)
                self.assertEqual((snapshot.available, snapshot.highest, snapshot.masters),
                                 (available, highest, flags))
                self.assertEqual(snapshot.map_offset, 20 + 4 * available)
                self.assertEqual((snapshot.route, snapshot.nodes, snapshot.imprints), (102, [], []))
                self.assertEqual(snapshot.stamina, (0x01020304, -2, 12345, 0))
                self.assertEqual(snapshot.forge, (0,) * 7)
                self.assertEqual(len(packet), 314 + 4 * available)
                if available != highest:
                    wrong_flags = encoded_flags[:4 * highest]
                    malformed = wire.packet(wire.QUERY_REPLY, prefix + wrong_flags + tail)
                    with self.assertRaises((AssertionError, struct.error)):
                        self.parse_query(malformed)
                extra_flags = encoded_flags + bytes(4)
                malformed = wire.packet(wire.QUERY_REPLY, prefix + extra_flags + tail)
                with self.assertRaises((AssertionError, struct.error)):
                    self.parse_query(malformed)

    def test_node_variable_affix_layout_preserves_raw_field_vectors(self):
        # 本用例只检查标量原样传递；状态语义由 node_semantics 回归单独验收。
        raw_prefix = (-7, 0x01020304, 12345)
        for affixes in ((), (220011,), tuple(range(1, 41))):
            with self.subTest(count=len(affixes)):
                record = wire._node(*raw_prefix, affixes)
                self.assertEqual(len(record), 24 + 4 * len(affixes))
                values, end = read_node_fields(record, 0)
                self.assertEqual(end, len(record))
                self.assertEqual(values, raw_prefix + (len(affixes),) + affixes + (0, 0))
        with self.assertRaisesRegex(ValueError, '词缀'):
            wire._node(*raw_prefix, tuple(range(41)))

    def test_query_decoder_reads_variable_raw_nodes_and_nonzero_tails(self):
        vectors = [(-7, 0x01020304, 12345, count, *range(1, count + 1), 0x11223344, -2)
                   for count in (0, 1, 40)]
        # 独立向量采用已核实camp线码；数值只验证有符号字段，不定义状态枚举。
        map_body = struct.pack('>3i', 102, 6, len(vectors))
        map_body += b''.join(struct.pack('>' + str(len(values)) + 'i', *values)
                             for values in vectors)
        map_body += bytes(36) + bytes(40 * 5)
        map_body += struct.pack('>i', 0)
        body = struct.pack('>3i', 1, 0, 0) + map_body
        body += struct.pack('>4i', 0x01020304, -2, 12345, 0) + bytes(26)
        packet = wire.packet(wire.QUERY_REPLY, body)
        snapshot = self.parse_query(packet)
        self.assertEqual(snapshot.nodes, vectors)
        self.assertEqual(snapshot.imprints, [])
        self.assertEqual(snapshot.stamina, (0x01020304, -2, 12345, 0))
        self.assertEqual(len(packet), 318 + sum(24 + 4 * values[3] for values in vectors))

    def test_recon_challenge_finish_and_quit_packet_fields(self):
        recon = wire.recon(102, 6, 5, 3502, [])
        self.assertEqual(struct.unpack_from('>III', recon), (52, 0x4398, 0x4398))
        self.assertEqual(struct.unpack_from('>4i', recon, 12), (102, 5, 4, 0))
        fields, end = read_node_fields(recon, 28)
        self.assertEqual(end, len(recon))
        self.assertEqual(fields, (1, 0, 0, 0, 0, 0))
        for cleared, status in (([], 2), ([1], 3)):
            with self.subTest(cleared=cleared):
                response = wire.recon(1, 1, 1, 999999, cleared)
                self.assertEqual(len(response), 52)
                self.assertEqual(struct.unpack_from('>4i', response, 12), (1, 0, 0, 0))
                node_fields, end = read_node_fields(response, 28)
                self.assertEqual(node_fields, (status, 0, 0, 0, 0, 0))
                self.assertEqual(end, len(response))
        challenge = wire.challenge_reply(102, 6, 5, -1, ACTOR)
        self.assertEqual(struct.unpack_from('>III', challenge), (36, 0x439A, 0x439A))
        self.assertEqual(struct.unpack_from('>4iQ', challenge, 12), (102, 5, 4, -1, ACTOR))
        for won, training in ((False, False), (True, False), (True, True)):
            with self.subTest(won=won, training=training):
                finish = wire.finished(102, 6, 5, won, 600, 170, 1, training)
                self.assertEqual(struct.unpack_from('>III', finish), (41, 0x439B, 0x439B))
                self.assertEqual(struct.unpack_from('>7iB', finish, 12),
                                 (102, 5, 4, int(won), 600, 170, 1, int(training)))
        quit_packet = wire.quit_reply(-1)
        self.assertEqual(struct.unpack('>IIIi', quit_packet), (16, 0x439D, 0x439D, -1))

    def test_recon_failure_vectors_preserve_coordinates_and_zero_the_complete_node(self):
        # schema: node_recon_contract_20261126.txt:40-64；坐标: native_node_wire_bridge_20261126.txt:29。
        # -1/全零节点是本地失败契约，不据零占位推断原服次数初值或方向。
        cases = ((1, 1, 1, 1, (1,), (1, 0, 0, -1)),
                 (102, 6, 5, 3502, (3502,), (102, 5, 4, -1)),
                 (1, 0, 1, 0, (), (1, -1, 0, -1)),
                 (1, 1, 0, 0, (), (1, 0, -1, -1)),
                 (1, -(2**31) + 1, 2**31, 0, (),
                  (1, -(2**31), 2**31 - 1, -1)),
                 (1, 2**31, -(2**31) + 1, 0, (),
                  (1, 2**31 - 1, -(2**31), -1)))
        for route, camp, position, node_id, cleared, expected_prefix in cases:
            with self.subTest(route=route, camp=camp, position=position, cleared=cleared):
                response = wire.recon(route, camp, position, node_id, cleared, code=-1)
                expected = struct.pack('>III4i', 52, 0x4398, 0x4398, *expected_prefix)
                self.assertEqual(response, expected + bytes(24))


class YulingongProtocolRoutingTests(unittest.TestCase):
    def setUp(self):
        self.events = []
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'role.json'
        self.store = PurchaseStore(self.path, ACTOR, {}, wall_clock=lambda: 100)
        self.store.state.travel['yulingong'] = initial(100)
        self.store._commit(copy.deepcopy(self.store.state))
        commit = patch.object(self.store, '_commit', wraps=self.store._commit)
        self.addCleanup(commit.stop)
        self.commit = commit.start()
        coordinator = NS(role=dict(actor_id=ACTOR), session_nonce='protocol-routing-fixture',
                         active=(None, None, NS(store=self.store)),
                         instances=NS(_seen=lambda inner, **kwargs: False))
        self.runtime = Yulingong(coordinator, lambda *args, **kwargs: self.events.append((args, kwargs)),
                                 wall_clock=lambda: 100)

    def test_new_role_queries_keep_global_a_one_h_zero_on_every_route(self):
        for route in catalog.resources()['route_levels']:
            route = int(route)
            with self.subTest(route=route):
                packets = self.runtime.handle_request(wire.QUERY,
                    request(wire.QUERY, struct.pack('>i', route)))
                self.assertEqual(len(packets), 1)
                self.assertEqual(struct.unpack_from('>5i', packets[0], 12),
                                 (1, 0, 0, route, 6))
                snapshot = YulingongProtocolTests.parse_query(self, packets[0])
                self.assertEqual((snapshot.available, snapshot.highest, snapshot.masters),
                                 (1, 0, (0,)))
                self.assertEqual(snapshot.route, route)
        self.assertEqual(self.store.state.travel['yulingong']['cleared_nodes'], [])

    def test_queries_use_all_catalog_masters_even_when_requesting_an_earlier_route(self):
        progress_cases = [(0, []), (0, [1])]
        progress_cases += [(level, [node]) for level in range(1, 12)
                           for node in catalog.master_node_ids(level)]
        for highest, cleared in progress_cases:
            self.store.state.travel['yulingong']['cleared_nodes'] = cleared
            available = min(11, highest + 1)
            flags = ((0,) * (highest - 1) + (1,) if highest else ())
            flags += (0,) * (available - len(flags))
            for route in catalog.resources()['route_levels']:
                route = int(route)
                with self.subTest(route=route, highest=highest, cleared=cleared):
                    packets = self.runtime.handle_request(wire.QUERY,
                        request(wire.QUERY, struct.pack('>i', route)))
                    self.assertEqual(len(packets), 1)
                    snapshot = YulingongProtocolTests.parse_query(self, packets[0])
                    self.assertEqual((snapshot.available, snapshot.highest), (available, highest))
                    self.assertEqual(snapshot.masters, flags)
                    self.assertEqual(snapshot.map_offset, 20 + 4 * available)
                    self.assertEqual(snapshot.route, route)
        self.assertEqual(self.store.state.travel['yulingong']['cleared_nodes'], cleared)

    def test_recon_without_material_rejects_all_270_unlocked_slots_without_committing(self):
        proposed = copy.deepcopy(self.store.state)
        proposed.travel['yulingong']['cleared_nodes'] = sorted({
            int(node) for slots in catalog.resources()['level_nodes'].values() for node in slots if node})
        self.store._commit(proposed)
        self.commit.reset_mock()
        self.assertEqual(self.store.state.items, [])
        before = copy.deepcopy(self.store.state)
        disk = self.path.read_bytes()
        tested = 0
        expected_events = []
        for route, slots in catalog.resources()['level_nodes'].items():
            route = int(route)
            for index, node in enumerate(slots):
                if not node:
                    continue
                camp, position = index // 5, index % 5
                with self.subTest(route=route, camp=camp, position=position):
                    self.assertIsNotNone(catalog.challenge_node(
                        route, camp + 1, position + 1, before.travel['yulingong']['cleared_nodes']))
                    packets = self.runtime.handle_request(wire.RECON,
                        request(wire.RECON, struct.pack('>3i', route, camp, position)))
                    self.assertEqual(len(packets), 2)
                    self.assertEqual(struct.unpack_from('>III', packets[0]),
                                     (52, wire.RECON_REPLY, wire.RECON_REPLY))
                    self.assertEqual(struct.unpack_from('>4i', packets[0], 12),
                                     (route, camp, position, -1))
                    fields, end = read_node_fields(packets[0], 28)
                    self.assertEqual(end, len(packets[0]))
                    self.assertEqual(fields, (0, 0, 0, 0, 0, 0))
                    self.assertEqual(int.from_bytes(packets[1][4:8], 'big'), 0x1343)
                    error = ('本地终局词缀请在离线面板配置，不消耗普通刷新道具'
                             if catalog.route_level(route) == 11
                             else '本地词缀刷新需要背包永久道具 19201×1')
                    self.assertIn(error.encode('utf-8'), packets[1])
                    expected_events.append((('yulingong_action_rejected',),
                        {'mid': wire.RECON, 'error': error}))
                tested += 1
        self.assertEqual(tested, 270)
        self.commit.assert_not_called()
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.path.read_bytes(), disk)
        self.assertEqual(self.events, expected_events)

    def test_invalid_query_routes_return_only_rejection_chat(self):
        cases = [(wire.QUERY, struct.pack('>i', route)) for route in (0, 12, 101, 111, -1)]
        for mid, body in cases:
            with self.subTest(mid=mid, body=body):
                packets = self.runtime.handle_request(mid, request(mid, body))
                self.assertEqual(len(packets), 1)
                self.assertNotIn(int.from_bytes(packets[0][4:8], 'big'),
                                 (wire.QUERY_REPLY, wire.RECON_REPLY))
        self.assertEqual(len(self.events), len(cases))

    def test_invalid_recon_returns_failure_and_preserves_progress(self):
        before = copy.deepcopy(self.store.state)
        disk = self.path.read_bytes()
        cases = ((1, 0, 1), (1, 0, 4), (1, -1, 0), (1, 6, 0), (1, 0, -1), (1, 0, 5),
                 (0, 0, 0), (111, 0, 0), (1, 2**31 - 1, 2**31 - 1),
                 (1, -(2**31), 2**31 - 1), (1, 2**31 - 1, -(2**31)))
        for route, camp, position in cases:
            with self.subTest(route=route, camp=camp, position=position):
                self.assertIsNone(catalog.challenge_node(route, camp + 1, position + 1, []))
                packets = self.runtime.handle_request(wire.RECON,
                    request(wire.RECON, struct.pack('>3i', route, camp, position)))
                self.assertEqual(len(packets), 2)
                self.assertEqual(struct.unpack_from('>III', packets[0]),
                                 (52, wire.RECON_REPLY, wire.RECON_REPLY))
                self.assertEqual(struct.unpack_from('>4i', packets[0], 12),
                                 (route, camp, position, -1))
                fields, end = read_node_fields(packets[0], 28)
                self.assertEqual(fields, (0, 0, 0, 0, 0, 0))
                self.assertEqual(end, len(packets[0]))
                self.assertNotEqual(int.from_bytes(packets[1][4:8], 'big'), wire.RECON_REPLY)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.path.read_bytes(), disk)
        self.commit.assert_not_called()
        expected_events = [(('yulingong_action_rejected',),
                            {'mid': wire.RECON, 'error': ('羽林宫路线不存在' if catalog.route_level(route) is None
                                else '该羽林宫节点尚未解锁或缺少场景')})
                           for route, _, _ in cases]
        self.assertEqual(self.events, expected_events)

    def test_missing_recon_scene_returns_failure_without_success_node(self):
        before = copy.deepcopy(self.store.state)
        disk = self.path.read_bytes()
        node = catalog.node_at(1, 1, 1)
        with patch.object(catalog, 'scene', return_value=None) as scene:
            packets = self.runtime.handle_request(wire.RECON,
                request(wire.RECON, struct.pack('>3i', 1, 0, 0)))
            scene.assert_called_once_with(1, node['PlaneId'])
        self.assertEqual(len(packets), 2)
        self.assertEqual(packets[0],
                         struct.pack('>III4i', 52, 0x4398, 0x4398, 1, 0, 0, -1) + bytes(24))
        self.assertEqual(struct.unpack_from('>4i', packets[0], 12), (1, 0, 0, -1))
        self.assertEqual(read_node_fields(packets[0], 28), ((0, 0, 0, 0, 0, 0), 52))
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.path.read_bytes(), disk)
        self.commit.assert_not_called()
        self.assertEqual(self.events, [(('yulingong_action_rejected',),
                                       {'mid': wire.RECON, 'error': '该羽林宫节点尚未解锁或缺少场景'})])

    def test_double_drop_validation_lives_in_the_challenge_handler(self):
        for double_drop in (-1, 2):
            body = struct.pack('>4iB', 1, 0, 0, double_drop, 0)
            packet = request(wire.CHALLENGE, body)
            with self.subTest(double_drop=double_drop):
                self.assertEqual(wire.decode(packet, wire.CHALLENGE, ACTOR)['double_drop'], double_drop)
                packets = self.runtime.handle_request(wire.CHALLENGE, packet)
                self.assertEqual(struct.unpack_from('>4iQ', packets[0], 12),
                                 (1, 0, 0, -1, ACTOR))
        self.commit.assert_not_called()

    def test_zero_based_invalid_challenge_coordinates_are_rejected_without_commit(self):
        before = self.store.state
        cases = ((-1, 0), (6, 0), (0, -1), (0, 5))
        for camp, node in cases:
            with self.subTest(camp=camp, node=node):
                body = struct.pack('>4iB', 1, camp, node, 0, 0)
                packets = self.runtime.handle_request(wire.CHALLENGE, request(wire.CHALLENGE, body))
                self.assertEqual(struct.unpack_from('>4iQ', packets[0], 12),
                                 (1, camp, node, -1, ACTOR))
        self.assertEqual(self.store.state, before)
        self.commit.assert_not_called()

    def test_malformed_requests_propagate_before_business_error_replies(self):
        for mid, size in ((wire.QUERY, 4), (wire.RECON, 12),
                          (wire.CHALLENGE, 17), (wire.QUIT, 4)):
            with self.subTest(mid=mid), self.assertRaises(ValueError):
                self.runtime.handle_request(mid, request(mid, bytes(size), ACTOR - 1))
        self.commit.assert_not_called()
        self.assertEqual(self.events, [])

    def test_client_finish_notification_cannot_change_progress(self):
        packet = request(wire.FINISH, struct.pack('>7iB', 1, 1, 1, 1, 1, 170, 0, 0))
        self.assertIsNone(self.runtime.handle_request(wire.FINISH, packet))
        self.assertEqual(self.store.state.travel['yulingong']['cleared_nodes'], [])
        self.commit.assert_not_called()


if __name__ == '__main__':
    unittest.main()
