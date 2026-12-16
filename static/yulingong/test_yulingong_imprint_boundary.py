"""羽林宫未保存印记选择时，通关节点不得成为地图印记。

节点按 ylg_wire_nested.txt 的 0x0390d040 跳过 24+4*N 字节；
地图印记尾按 0x03b893e0 定位；camp 按 camp_raw_disassembly_20261126.txt
完整跳过正式印记与固定三项临时候选。
节点前三项的原生 status/challenge_count/quality 来源尚未解决，不断言其枚举。
"""
import struct
import sys
import unittest
from pathlib import Path

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

from yulingong_catalog import master_node_ids, resources
import yulingong_protocol as wire


class YulingongImprintBoundaryTests(unittest.TestCase):
    def assert_empty_map_imprints(self, route_id, cleared_count):
        slots = resources()['level_nodes'][str(route_id)]
        route_nodes = [node for node in slots if node]
        other_nodes = [node for node in resources()['level_nodes']['1']
                       if node and node not in route_nodes]
        cleared = sorted((route_nodes + other_nodes)[:cleared_count])
        self.assertEqual(len(cleared), cleared_count)
        masters = [master_node_ids(level) for level in range(1, 12)]
        packet = wire.query(route_id, 11, cleared, 137, slots, masters)
        self.assertEqual(struct.unpack_from('>III', packet),
                         (len(packet), 0x4396, 0x4396))

        maximum = struct.unpack_from('>i', packet, 12)[0]
        self.assertGreaterEqual(maximum, 0)
        self.assertLessEqual(maximum, 20)
        offset = 20 + maximum * 4  # master_node_passed 由首字段决定长度。
        self.assertEqual(struct.unpack_from('>2i', packet, offset), (route_id, 6))
        offset += 8
        for camp_index in range(6):
            node_count, = struct.unpack_from('>i', packet, offset)
            camp_slots = slots[camp_index * 5:(camp_index + 1) * 5]
            expected_count = max((index + 1 for index, node in enumerate(camp_slots)
                                  if node), default=0)
            self.assertEqual(node_count, expected_count)
            offset += 4
            for node_index in range(node_count):
                affix_count = struct.unpack_from('>i', packet, offset + 12)[0]
                self.assertGreaterEqual(affix_count, 0)
                self.assertLessEqual(affix_count, 40)
                node_size = (6 + affix_count) * 4
                if not camp_slots[node_index]:
                    self.assertEqual(packet[offset:offset + node_size], bytes(24))
                offset += node_size
            imprint_num, camp_imprint_count = struct.unpack_from('>2i', packet, offset)
            self.assertEqual((imprint_num, camp_imprint_count), (0, 0))
            offset += 8
            # 本地无印记候选；不据此指定原生未选择哨兵。
            selected, = struct.unpack_from('>i', packet, offset)
            self.assertEqual(selected, 0)
            offset += 4
            self.assertEqual(struct.unpack_from('>6i', packet, offset), (0,) * 6)
            offset += 24

        imprint_count = struct.unpack_from('>i', packet, offset)[0]
        self.assertEqual(imprint_count, 0,
                         '没有印记选择记录时，cleared_nodes不能注入印记ID/品质')
        offset += 4
        self.assertEqual(struct.unpack_from('>i', packet, offset)[0], 137,
                         '零印记数量之后应立即进入体力字段')
        # 四个尾部整数与空 stForge_data；不推定进度字段或节点状态枚举。
        self.assertEqual(len(packet) - offset, 4 * 4 + struct.calcsize('>iiBQiiB'))

    def test_no_cleared_nodes_has_no_map_imprints(self):
        for route_id in (1, 102):
            with self.subTest(route=route_id):
                self.assert_empty_map_imprints(route_id, 0)

    def test_one_cleared_node_does_not_become_a_map_imprint(self):
        for route_id in (1, 102):
            with self.subTest(route=route_id):
                self.assert_empty_map_imprints(route_id, 1)

    def test_more_than_nine_cleared_nodes_do_not_become_map_imprints(self):
        for route_id in (1, 102):
            with self.subTest(route=route_id):
                self.assert_empty_map_imprints(route_id, 10)


if __name__ == '__main__':
    unittest.main()
