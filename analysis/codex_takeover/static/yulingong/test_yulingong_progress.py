"""羽林宫查询进度与原生数组布局的定向回归。

原生依据：tmp/ylg_scripts/ylg_wire_schema.json 的 0x4396 字段顺序；
ylg_wire_encoders.txt 中 0x03b898d0 按首个整数写 master_node_passed，
循环比较 [RBX]，第二个整数不是数组长度。
可挑战层遵循 challenge_node 的前层大统领准入规则和原表解锁说明；
末尾两个进度字段及 passed 的九项选择规则尚无消费者证据，不在此推定。
"""
import struct
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from travel_state import default_progress

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

from native_yulingong import Yulingong, challenge_node
from yulingong_catalog import master_node_ids, route_level
import yulingong_protocol as wire


class YulingongProgressTests(unittest.TestCase):
    def snapshot(self, route_id, cleared_nodes):
        travel = default_progress()
        travel['yulingong'] = dict(
            stamina=100, stamina_at=100, cleared_nodes=sorted(cleared_nodes),
            forge_total_score=0)
        state = NS(travel=travel)
        store = NS(state=state)
        store._commit = lambda proposed: setattr(store, 'state', proposed)
        coordinator = NS(active=(None, None, NS(store=store)))
        runtime = Yulingong(coordinator, lambda *args, **kwargs: None,
                            wall_clock=lambda: 100)
        return runtime._snapshot(route_id)

    def assert_native_prefix(self, packet, maximum, completed, flags, route_id):
        self.assertEqual(struct.unpack_from('>III', packet),
                         (len(packet), wire.QUERY_REPLY, wire.QUERY_REPLY))
        self.assertEqual(struct.unpack_from('>2i', packet, 12), (maximum, completed))
        self.assertEqual(struct.unpack_from('>' + str(maximum) + 'i', packet, 20), flags)
        self.assertEqual(struct.unpack_from('>2i', packet, 20 + maximum * 4),
                         (route_id, 6))

    def test_new_character_writes_one_zero_master_flag_before_map(self):
        self.assert_native_prefix(self.snapshot(1, []), 1, 0, (0,), 1)

    def test_browsing_locked_route_does_not_advertise_an_unearned_maximum(self):
        self.assertIsNotNone(challenge_node(1, 1, 1, []))
        self.assertIsNone(challenge_node(102, 1, 1, []))
        self.assert_native_prefix(self.snapshot(102, []), 1, 0, (0,), 102)

    def test_first_master_unlock_is_reported_while_browsing_previous_route(self):
        cleared = [21]
        self.assertIsNotNone(challenge_node(2, 1, 1, cleared))
        self.assertIsNone(challenge_node(3, 1, 1, cleared))
        self.assert_native_prefix(self.snapshot(1, cleared), 2, 1, (1, 0), 1)

    def test_final_branch_master_remains_layer_eleven_on_its_own_route(self):
        self.assertEqual(route_level(102), 11)
        self.assertIn(3502, master_node_ids(11))
        cleared = [master_node_ids(level)[0] for level in range(1, 11)] + [3502]
        self.assert_native_prefix(self.snapshot(102, cleared), 11, 11, (1,) * 11, 102)

    def test_final_branch_clear_is_not_hidden_when_querying_route_one(self):
        cleared = [master_node_ids(level)[0] for level in range(1, 11)] + [3502]
        self.assert_native_prefix(self.snapshot(1, cleared), 11, 11, (1,) * 11, 1)


if __name__ == '__main__':
    unittest.main()
