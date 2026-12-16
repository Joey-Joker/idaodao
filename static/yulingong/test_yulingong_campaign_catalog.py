"""历史难度解锁与本回合据点门禁使用各自的真实通关集合。"""
import unittest
import copy
import struct
from types import SimpleNamespace

from yulingong_catalog import challenge_node, master_node_ids, node_status, resources
import yulingong_protocol as wire
from yulingong_cycles import ensure_cycle
from yulingong_state import initial, local_initial
from static.yulingong.test_yulingong_local_protocol import camps_from_query


class CampaignCatalogTests(unittest.TestCase):
    def test_round_reset_keeps_difficulty_unlock_but_relocks_map_predecessors(self):
        history = list(range(1, 22))
        self.assertIsNotNone(challenge_node(2, 1, 1, history, round_nodes=[]))
        self.assertEqual(node_status(1, 1, 1, history, round_nodes=[]), 2)
        self.assertIsNone(challenge_node(1, 1, 2, history, round_nodes=[]))
        self.assertEqual(node_status(1, 1, 2, history, round_nodes=[]), 1)
        self.assertIsNotNone(challenge_node(1, 1, 2, history, round_nodes=[1]))

    def test_boss_requires_all_five_current_leaders(self):
        history = list(range(1, 22))
        self.assertIsNone(challenge_node(1, 6, 5, history, round_nodes=[]))
        self.assertIsNone(challenge_node(1, 6, 5, history, round_nodes=[4, 8, 12, 16]))
        self.assertIsNotNone(challenge_node(1, 6, 5, history,
                                          round_nodes=[4, 8, 12, 16, 20]))

    def test_current_round_cannot_unlock_a_difficulty_without_historical_master(self):
        self.assertIsNone(challenge_node(2, 1, 1, [], round_nodes=[1, 4, 8, 12, 16, 20]))

    def test_legacy_callers_keep_existing_status_and_gate_contract(self):
        self.assertEqual(node_status(1, 1, 1, [1]), 3)
        self.assertIsNotNone(challenge_node(1, 1, 2, [1]))
        self.assertIsNone(challenge_node(1, 1, 2, []))


class CampaignQueryProjectionTests(unittest.TestCase):
    def test_query_and_recon_project_current_round_and_separate_boss_remaining(self):
        progress = dict(initial(1000), cleared_nodes=list(range(1, 22)), local=local_initial())
        progress['local']['cycles'] = {}
        proposed = SimpleNamespace(travel={'yulingong': progress})
        ensure_cycle(proposed, 1, now=1000, node_ids=list(range(1, 22)), can_reset=True)
        cycle = progress['local']['cycles']['1']
        cycle['cleared_nodes'] = []
        cycle['boss_failures']['21'] = 2
        progress['local']['nodes']['1'] = dict(attempts=17, refreshes=0, quality=0, affixes=[])
        progress['local']['nodes']['21'] = dict(attempts=9, refreshes=0, quality=0, affixes=[])
        before = copy.deepcopy(progress)
        packet = wire.query(1, 2, progress['cleared_nodes'], 100,
                            resources()['level_nodes']['1'],
                            [master_node_ids(level) for level in (1, 2)],
                            local=progress['local'])
        _, camps, _ = camps_from_query(packet)
        first, second = camps[0]['astNode_arr'][:2]
        boss = camps[5]['astNode_arr'][4]
        self.assertEqual((first['iStatus'], first['iChallenge_cnt']), (2, 17))
        self.assertEqual(second['iStatus'], 1)
        self.assertEqual(boss['iChallenge_cnt'], 1)
        recon = wire.recon(1, 6, 5, 21, progress['cleared_nodes'],
                           info=progress['local']['nodes']['21'], local=progress['local'])
        self.assertEqual(struct.unpack_from('>2i', recon, 28), (1, 1))
        self.assertEqual(progress, before)


if __name__ == '__main__':
    unittest.main()
