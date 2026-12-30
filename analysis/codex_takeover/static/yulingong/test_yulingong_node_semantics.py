"""独立核验 stNode 首字段在线路中的状态值。
"""
import struct
import sys
import unittest
from pathlib import Path

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

import yulingong_catalog as catalog
import yulingong_protocol as wire


def decode_node(data, offset):
    if offset + 16 > len(data):
        raise ValueError("stNode 首部被截断")
    status = struct.unpack_from(">i", data, offset)[0]
    affix_count = struct.unpack_from(">i", data, offset + 12)[0]
    if not 0 <= affix_count <= 40:
        raise ValueError("stNode 词缀数量超出原生范围")
    end = offset + 24 + 4 * affix_count
    if end > len(data):
        raise ValueError("stNode 内容被截断")
    return status, end


def decode_query_nodes(data):
    size, message, echo = struct.unpack_from(">III", data)
    if (size, message, echo) != (len(data), wire.QUERY_REPLY, wire.QUERY_REPLY):
        raise ValueError("查询响应包头不匹配")
    offset = 12
    available, _highest = struct.unpack_from(">2i", data, offset)
    # 首字段是master层数；第二字段是最高完成层，不是数组长度。
    offset += 8 + 4 * available
    route_id, camp_count = struct.unpack_from(">2i", data, offset)
    offset += 8
    if camp_count != 6:
        raise ValueError("营地数量不符合协议")
    nodes = {}
    for camp_pos in range(1, camp_count + 1):
        node_count = struct.unpack_from(">i", data, offset)[0]
        offset += 4
        for node_pos in range(1, node_count + 1):
            status, offset = decode_node(data, offset)
            nodes[(camp_pos, node_pos)] = status
        imprint_count = struct.unpack_from(">2i", data, offset + 0)[1]
        offset += 8 + 8 * imprint_count
        offset += 4 + 3 * 8  # selected index and exactly three temporary pairs
    return route_id, available, nodes


class YulingongNodeStatusWireTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = catalog.resources()
        cls.masters = [catalog.master_node_ids(level)
                       for level in range(1, max(cls.data["route_levels"].values()) + 1)]

    def test_query_first_wire_integer_is_catalog_status(self):
        slots = self.data["level_nodes"]["1"]
        for cleared, expected_nodes in ((set(), {(1, 1): 2, (1, 2): 1}),
                                        ({1}, {(1, 1): 3, (1, 2): 2})):
            packet = wire.query(1, 1, cleared, 100, slots, self.masters)
            wire_route, available, nodes = decode_query_nodes(packet)
            with self.subTest(cleared=cleared):
                self.assertEqual(wire_route, 1)
                self.assertGreaterEqual(available, 1)
                for coordinate, expected in expected_nodes.items():
                    self.assertEqual(nodes[coordinate], expected)

    def test_recon_first_wire_integer_covers_empty_locked_undergoing_and_cleared(self):
        cases = ((1, 1, 1, 1, [], 2),
                 (1, 1, 2, 2, [], 1),
                 (1, 1, 1, 1, [1], 3),
                 (1, 1, 2, 2, [1], 2),
                 (1, 6, 1, 0, [], 0))
        for route_id, camp_pos, node_pos, node_id, cleared, expected in cases:
            packet = wire.recon(route_id, camp_pos, node_pos, node_id, cleared)
            size, message, echo = struct.unpack_from(">III", packet)
            self.assertEqual((size, message, echo), (len(packet), wire.RECON_REPLY, wire.RECON_REPLY))
            self.assertEqual(struct.unpack_from(">4i", packet, 12),
                             (route_id, camp_pos - 1, node_pos - 1, 0))
            actual, end = decode_node(packet, 28)
            with self.subTest(expected=expected, route=route_id, camp=camp_pos, node=node_pos, cleared=cleared):
                self.assertEqual(actual, expected)
                self.assertEqual(end, len(packet))

    def test_high_id_query_keeps_empty_slots_and_recon_sends_status(self):
        slots = self.data["level_nodes"]["102"]
        query_packet = wire.query(102, 11, [3502], 100, slots, self.masters)
        route_id, available, nodes = decode_query_nodes(query_packet)
        self.assertEqual((route_id, available), (102, 11))
        self.assertEqual([nodes[(6, node_pos)] for node_pos in range(1, 6)],
                         [0, 0, 0, 0, 3])

        recon_packet = wire.recon(102, 6, 5, 3502, [3502])
        status, end = decode_node(recon_packet, 28)
        self.assertEqual(status, 3)
        self.assertNotEqual(status, 3502)
        self.assertEqual(end, len(recon_packet))


if __name__ == "__main__":
    unittest.main()
