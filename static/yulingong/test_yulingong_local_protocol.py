"""本地羽林宫协议投影：完整成功结构、旧默认字节及无副作用快照。"""
import copy
from pathlib import Path
import struct
import sys
import unittest

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

import yulingong_protocol as wire
from yulingong_catalog import master_node_ids, resources
from static.yulingong.test_yulingong_camp_layout import decode_camp
from static.yulingong.test_yulingong_forge_protocol import decode_forge_data, query_forge_offset


def local_state():
    return dict(nodes={}, camps={}, forge=dict(pending=None, items={}, roll=0), receipts={})


def camps_from_query(packet):
    level, = struct.unpack_from('>i', packet, 12)
    offset = 20 + 4 * level
    route, count = struct.unpack_from('>2i', packet, offset)
    offset += 8
    camps = []
    for _ in range(count):
        start = offset
        nodes, = struct.unpack_from('>i', packet, offset)
        offset += 4
        for _ in range(nodes):
            affixes, = struct.unpack_from('>i', packet, offset + 12)
            offset += 24 + affixes * 4
        imprint_count, = struct.unpack_from('>i', packet, offset + 4)
        offset += 8 + imprint_count * 8 + 4 + 24
        camps.append(decode_camp(packet[start:offset]))
    return route, camps, offset


class YulingongLocalProtocolTests(unittest.TestCase):
    def query(self, route=1, *, local=None, cleared=()):
        return wire.query(route, 11, cleared, 137,
                          resources()['level_nodes'][str(route)],
                          [master_node_ids(level) for level in range(1, 12)],
                          forge_level=3, forge_score=1234, local=local)

    def test_legacy_empty_map_is_literal_golden_with_no_local_argument(self):
        expected = bytes.fromhex('0000013e 00004396 00004396 00000001 00000000 00000000 '
                                 '00000066 00000006')
        expected += bytes(6 * 40 + 4)
        expected += struct.pack('>4i', 100, 0, 0, 0) + bytes(26)
        self.assertEqual(len(expected), 318)
        self.assertEqual(wire.query(102, 1, [], 100, [0] * 30, [[]]), expected)

    def test_empty_local_preserves_all_route_default_bytes(self):
        local = local_state()
        for route in resources()['level_nodes']:
            with self.subTest(route=route):
                self.assertEqual(self.query(int(route)), self.query(int(route), local=local))
        self.assertEqual(local, local_state())

    def test_query_projects_node_attempts_quality_affixes_without_changing_status(self):
        local = local_state()
        local['nodes']['1'] = dict(attempts=7, quality=3, affixes=[220011, 220012])
        local['nodes']['2'] = dict(attempts=4, quality=1, affixes=[])
        before = copy.deepcopy(local)
        _, camps, _ = camps_from_query(self.query(local=local, cleared=[1]))
        first, second, third = camps[0]['astNode_arr'][:3]
        self.assertEqual((first['iStatus'], first['iChallenge_cnt'], first['iQuality'], first['affix_arr']),
                         (3, 7, 3, (220011, 220012)))
        self.assertEqual((second['iStatus'], second['iChallenge_cnt'], second['iQuality']), (2, 4, 1))
        self.assertEqual((third['iChallenge_cnt'], third['iQuality'], third['affix_arr']), (0, 0, ()))
        self.assertEqual(local, before)

    def test_sparse_node_slots_stay_empty_even_with_a_zero_key(self):
        local = local_state()
        local['nodes']['0'] = dict(attempts=9, quality=4, affixes=[17])
        packet = wire.query(1, 1, [], 100, [1, 0, 3] + [0] * 27, [[]], local=local)
        _, camps, _ = camps_from_query(packet)
        hole = camps[0]['astNode_arr'][1]
        self.assertEqual((hole['iStatus'], hole['iChallenge_cnt'], hole['iQuality'], hole['affix_arr']),
                         (0, 0, 0, ()))

    def test_query_projects_route_specific_camp_records_and_pads_three_candidates(self):
        local = local_state()
        local['camps']['1:0'] = dict(imprints=[[11, 2], [12, 3]], candidates=[[21, 1]],
                                    selected=-1, spent=300, roll=3)
        local['camps']['102:0'] = dict(imprints=[[31, 1]], candidates=[], selected=2, spent=100, roll=1)
        before = copy.deepcopy(local)
        for route, imprints, number, selected, candidates in (
            (1, ((11, 2), (12, 3)), 3, -1, ((21, 1), (0, 0), (0, 0))),
            (102, ((31, 1),), 1, 2, ((0, 0),) * 3),
        ):
            with self.subTest(route=route):
                _, camps, offset = camps_from_query(self.query(route, local=local))
                first = camps[0]
                self.assertEqual((first['iImprint_num'], first['iImprint_cnt']), (number, len(imprints)))
                self.assertEqual(first['astImprint_arr'], imprints)
                self.assertEqual(first['iTmp_imprint_selected'], selected)
                self.assertEqual(first['astTmp_imprint_arr'], candidates)
                self.assertEqual(camps[1]['astImprint_arr'], ())
                self.assertEqual(struct.unpack_from('>i', self.query(route, local=local), offset), (0,))
        self.assertEqual(local, before)

    def test_three_candidates_are_fixed_inline_but_get_reply_is_count_prefixed(self):
        local = local_state()
        candidates = [[11, 1], [12, 2], [13, 3]]
        local['camps']['1:5'] = dict(imprints=[], candidates=candidates, selected=2, spent=100, roll=1)
        _, camps, _ = camps_from_query(self.query(local=local))
        self.assertEqual(camps[5]['astTmp_imprint_arr'], tuple(map(tuple, candidates)))
        packet = wire.imprint_result(wire.IMPRINT_GET, dict(level=1, camp_pos=5), dict(candidates=candidates))
        self.assertEqual(struct.unpack('>10i', packet[12:]), (1, 5, 0, 3, 11, 1, 12, 2, 13, 3))
        self.assertEqual(len(packet), 52)

    def test_imprint_get_success_literal_golden(self):
        result = dict(candidates=[[0x01020304, -7], [0x11223344, -2147483648]])
        expected = bytes.fromhex('0000002c 000043b2 000043b2 00000066 00000005 00000000 00000002 '
                                 '01020304 fffffff9 11223344 80000000')
        self.assertEqual(wire.imprint_result(wire.IMPRINT_GET, dict(level=102, camp_pos=5), result), expected)

    def test_imprint_select_and_reset_success_literal_goldens(self):
        req = dict(level=102, camp_pos=5, index=2)
        expected = bytes.fromhex('00000024 000043b4 000043b4 00000066 00000005 00000002 00000000 '
                                 '01020304 fffffff9')
        self.assertEqual(wire.imprint_result(wire.IMPRINT_SELECT, req, dict(pair=[0x01020304, -7])), expected)
        self.assertEqual(wire.imprint_result(wire.IMPRINT_RESET, req, dict(refunded=100)),
                         bytes.fromhex('00000018 000043b6 000043b6 00000066 00000005 00000000'))

    def test_imprint_get_zero_to_three_candidates_preserves_signed_fields(self):
        candidates = [[1, -1], [2, -2], [3, -3]]
        req = dict(level=-2147483648, camp_pos=2147483647)
        for count in range(4):
            with self.subTest(count=count):
                packet = wire.imprint_result(wire.IMPRINT_GET, req, dict(candidates=candidates[:count]))
                self.assertEqual(len(packet), 28 + 8 * count)
                self.assertEqual(struct.unpack_from('>4i', packet, 12), (-2147483648, 2147483647, 0, count))
                self.assertEqual(packet[28:], b''.join(struct.pack('>2i', *pair) for pair in candidates[:count]))

    def test_array_limits_and_pair_shapes_reject_before_serializing(self):
        req = dict(level=1, camp_pos=0, index=0)
        for candidates in ([[1, 1]] * 4, [[1]], [[1, 2, 3]]):
            with self.subTest(candidates=candidates), self.assertRaises(ValueError):
                wire.imprint_result(wire.IMPRINT_GET, req, dict(candidates=candidates))
        with self.assertRaises(ValueError):
            wire.imprint_result(wire.IMPRINT_SELECT, req, dict(pair=[1]))
        with self.assertRaises(ValueError):
            wire.imprint_result(wire.QUERY, req, {})
        local = local_state()
        local['nodes']['1'] = dict(attempts=1, quality=1, affixes=list(range(41)))
        with self.assertRaisesRegex(ValueError, '词缀'):
            self.query(local=local)
        local['nodes'].clear()
        local['camps']['1:0'] = dict(imprints=[], candidates=[[1, 1]] * 4, selected=0, spent=100, roll=1)
        with self.assertRaisesRegex(ValueError, '候选'):
            self.query(local=local)

    def test_forge_pending_snapshot_uses_guid_value_and_leaves_distribution_empty(self):
        forge = dict(pending=dict(guid=0xFEDCBA9876543210, bag_type=2, bag_pos=17,
                                  forge_type=2, target_attr=-7, value=3), items={}, roll=1)
        before = copy.deepcopy(forge)
        expected = bytes.fromhex('00000026 000043e3 000043e3 00000003 000004d2 '
                                 '02 fedcba9876543210 fffffff9 00000003 00')
        packet = wire.forge_data(3, 1234, forge=forge)
        self.assertEqual(packet, expected)
        data = decode_forge_data(packet[12:])
        self.assertEqual((data['ullForging_item'], data['iResult_value'], data['bLevel_cnt']),
                         (0xFEDCBA9876543210, 3, 0))
        self.assertEqual(forge, before)

    def test_forge_multi_attribute_pending_has_sorted_parallel_arrays_literal_golden(self):
        forge = dict(pending=dict(guid=0xFEDCBA9876543210, bag_type=2, bag_pos=17,
                                  forge_type=3, target_attr=0, value=0,
                                  attributes={'110': 3, '2': 7, '19': 1, '7': 5}),
                     items={}, roll=1)
        expected = bytes.fromhex('00000046 000043e3 000043e3 00000003 000004d2 '
                                 '03 fedcba9876543210 00000000 00000000 04 '
                                 '00000002 00000007 00000013 0000006e '
                                 '00000007 00000005 00000001 00000003')
        for reverse in (False, True):
            with self.subTest(reverse=reverse):
                if reverse:
                    forge['pending']['attributes'] = dict(reversed(tuple(forge['pending']['attributes'].items())))
                before = copy.deepcopy(forge)
                packet = wire.forge_data(3, 1234, forge=forge)
                self.assertEqual(packet, expected)
                data = decode_forge_data(packet[12:])
                self.assertEqual((data['bLevel_cnt'], data['level_attr'], data['level_rate']),
                                 (4, (2, 7, 19, 110), (7, 5, 1, 3)))
                self.assertEqual(forge, before)

    def test_query_projects_two_to_four_attribute_candidates_and_clears_snapshot(self):
        entries = (('110', 3), ('2', 7), ('19', 1), ('7', 5))
        for count in range(2, 5):
            with self.subTest(count=count):
                local = local_state()
                attrs = dict(entries[:count])
                local['forge']['pending'] = dict(guid=123, bag_type=2, bag_pos=0, forge_type=3,
                                                target_attr=0, value=0, attributes=attrs)
                local['forge']['roll'] = 1
                before = copy.deepcopy(local)
                packet = self.query(local=local)
                body = packet[query_forge_offset(packet):]
                data = decode_forge_data(body)
                ordered = sorted(attrs, key=int)
                self.assertEqual((data['bForge_type'], data['ullForging_item'],
                                  data['iTarget_attr'], data['iResult_value'], data['bLevel_cnt']),
                                 (3, 123, 0, 0, count))
                self.assertEqual(data['level_attr'], tuple(map(int, ordered)))
                self.assertEqual(data['level_rate'], tuple(attrs[attr] for attr in ordered))
                self.assertEqual(len(body), 26 + 8 * count)
                self.assertEqual(body, wire.forge_data(3, 1234, forge=local['forge'])[12:])
                self.assertEqual(len(packet), len(self.query()) + 8 * count)
                self.assertEqual(local, before)
                local['forge']['pending'] = None
                self.assertEqual(self.query(local=local), self.query())

    def test_forge_multi_attribute_count_above_four_rejects_notification_and_query(self):
        local = local_state()
        local['forge']['pending'] = dict(guid=123, bag_type=2, bag_pos=0, forge_type=3,
                                        target_attr=0, value=0,
                                        attributes={str(attr): 1 for attr in range(1, 6)})
        local['forge']['roll'] = 1
        with self.assertRaisesRegex(ValueError, '4'):
            wire.forge_data(3, 1234, forge=local['forge'])
        with self.assertRaisesRegex(ValueError, '4'):
            self.query(local=local)

    def test_query_forge_tail_equals_notification_and_clears_after_save(self):
        local = local_state()
        local['forge']['pending'] = dict(guid=123, bag_type=2, bag_pos=0,
                                         forge_type=1, target_attr=21, value=4)
        local['forge']['roll'] = 1
        for pending in (copy.deepcopy(local['forge']['pending']), None):
            with self.subTest(pending=pending):
                local['forge']['pending'] = pending
                packet = self.query(local=local)
                self.assertEqual(packet[query_forge_offset(packet):],
                                 wire.forge_data(3, 1234, forge=local['forge'])[12:])
        self.assertEqual(wire.forge_data(3, 1234, forge=local['forge']), wire.forge_data(3, 1234))

    def test_recon_info_is_complete_and_failure_ignores_success_info(self):
        info = dict(attempts=4, quality=3, affixes=[220011, 220012])
        before = copy.deepcopy(info)
        packet = wire.recon(1, 1, 1, 1, [], info=info)
        self.assertEqual(struct.unpack('>12i', packet[12:]),
                         (1, 0, 0, 0, 2, 4, 3, 2, 220011, 220012, 0, 0))
        rejected = wire.recon(1, 1, 1, 1, [], code=-1, info=info)
        self.assertEqual(struct.unpack('>10i', rejected[12:]), (1, 0, 0, -1, 0, 0, 0, 0, 0, 0))
        self.assertEqual(info, before)


if __name__ == '__main__':
    unittest.main()
