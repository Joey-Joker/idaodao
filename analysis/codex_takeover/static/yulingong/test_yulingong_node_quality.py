"""未生成词缀的本地节点应以白色品质0编码，与槽位无关。"""
import struct
import unittest

from static.yulingong import test_yulingong_protocol as protocol_fixture
from yulingong_catalog import resources, master_node_ids
import yulingong_protocol as wire


class YulingongNodeQualityTests(unittest.TestCase):
    def test_every_query_node_without_affixes_has_white_quality(self):
        catalog = resources()
        masters = [master_node_ids(level) for level in range(1, 12)]
        total = 0
        for route, slots in catalog['level_nodes'].items():
            with self.subTest(route=route):
                packet = wire.query(int(route), 1, [], 100, slots, masters)
                data = protocol_fixture.YulingongProtocolTests.parse_query(self, packet)
                self.assertTrue(data.nodes)
                self.assertEqual({(node[2], node[3]) for node in data.nodes}, {(0, 0)})
                total += sum(bool(node) for node in slots)
        self.assertEqual(total, 270)

    def test_every_recon_node_without_affixes_has_white_quality(self):
        total = 0
        for route, slots in resources()['level_nodes'].items():
            for index, node_id in enumerate(slots):
                if not node_id:
                    continue
                camp, node = divmod(index, 5)
                with self.subTest(route=route, camp=camp, node=node):
                    packet = wire.recon(int(route), camp + 1, node + 1, node_id, [])
                    self.assertEqual(struct.unpack_from('>4i', packet, 12),
                                     (int(route), camp, node, 0))
                    fields, end = protocol_fixture.read_node_fields(packet, 28)
                    self.assertEqual(end, len(packet))
                    self.assertEqual((fields[2], fields[3]), (0, 0))
                total += 1
        self.assertEqual(total, 270)


if __name__ == '__main__':
    unittest.main()
