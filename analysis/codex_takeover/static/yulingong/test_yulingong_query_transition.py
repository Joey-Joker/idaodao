"""羽林宫 query/recon 节点状态转换回归。
"""
import struct
import sys
import unittest
from pathlib import Path

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

import yulingong_protocol as wire
from yulingong_catalog import node_at, resources


class YulingongQueryTransitionTests(unittest.TestCase):
    def first_node_status(self, cleared):
        slots = resources()['level_nodes']['1']
        packet = wire.query(1, 1, cleared, 100, slots, [[21]])
        map_offset = 20 + 4
        first_node = map_offset + 12
        return struct.unpack_from('>i', packet, first_node)[0]

    def second_node_status(self, cleared):
        slots = resources()['level_nodes']['1']
        packet = wire.query(1, 1, cleared, 100, slots, [[21]])
        map_offset = 20 + 4
        first_node = map_offset + 12
        return struct.unpack_from('>i', packet, first_node + 24)[0]

    def test_query_reports_locked_undergoing_and_achieved_states(self):
        self.assertEqual(self.first_node_status([]), 2)
        self.assertEqual(self.second_node_status([]), 1)
        self.assertEqual(self.second_node_status([1]), 2)
        self.assertEqual(self.second_node_status([1, 2]), 3)

    def test_recon_reports_the_same_status_transition(self):
        node_id = int(node_at(1, 1, 2)['Id'])
        for cleared, expected in (([], 1), ([1], 2), ([1, 2], 3)):
            with self.subTest(cleared=cleared):
                packet = wire.recon(1, 1, 2, node_id, cleared)
                self.assertEqual(struct.unpack_from('>i', packet, 28)[0], expected)


if __name__ == '__main__':
    unittest.main()
