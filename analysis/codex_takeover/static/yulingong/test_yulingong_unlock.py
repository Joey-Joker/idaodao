import copy
import struct
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

import native_yulingong
import yulingong_protocol as wire
from yulingong_catalog import (challenge_node, master_node_ids, node_at, node_status,
                               resources, route_level)
from yulingong_state import initial


class UnlockRulesTests(unittest.TestCase):
    def test_native_module_preserves_the_catalog_challenge_export(self):
        self.assertIs(native_yulingong.challenge_node, challenge_node)

    def test_invalid_positions_and_empty_master_slots_have_no_challenge(self):
        for route, camp, node in ((0, 1, 1), (1, 0, 1), (1, 7, 1),
                                  (1, 1, 0), (1, 1, 6), (1, 6, 1),
                                  (1, True, 1), (1, 1, True)):
            with self.subTest(route=route, camp=camp, node=node):
                self.assertIsNone(challenge_node(route, camp, node, []))
                self.assertEqual(node_status(route, camp, node, []), 0)

    def test_same_camp_predecessor_is_required(self):
        self.assertEqual(node_status(1, 1, 1, []), 2)
        self.assertEqual(node_status(1, 1, 2, []), 1)
        self.assertIsNone(challenge_node(1, 1, 2, [5]))
        self.assertEqual(challenge_node(1, 1, 2, [1])[0]['Id'], '2')
        self.assertIsNone(challenge_node(1, 1, 3, [1]))
        self.assertEqual(challenge_node(1, 1, 3, [1, 2])[0]['Id'], '3')

    def test_completed_node_remains_replayable_with_its_predecessor(self):
        cleared = [1, 2]
        self.assertEqual(node_status(1, 1, 2, cleared), 3)
        self.assertEqual(challenge_node(1, 1, 2, cleared)[0]['Id'], '2')
        self.assertEqual(cleared, [1, 2])

    def test_master_requires_all_five_elites_not_a_foreign_elite(self):
        elites = {4, 8, 12, 16, 20}
        for missing in elites:
            cleared = sorted((elites - {missing}) | {25})
            with self.subTest(missing=missing):
                self.assertIsNone(challenge_node(1, 6, 5, cleared))
                self.assertEqual(node_status(1, 6, 5, cleared), 1)
        self.assertEqual(challenge_node(1, 6, 5, sorted(elites))[0]['Id'], '21')
        self.assertEqual(node_status(1, 6, 5, sorted(elites)), 2)

    def test_next_difficulty_requires_previous_master_and_own_elites(self):
        self.assertIsNone(challenge_node(2, 1, 1, [4, 8, 12, 16, 20]))
        self.assertEqual(challenge_node(2, 1, 1, [21])[0]['Id'], '22')
        elites = [int(node_at(2, camp, 4)['Id']) for camp in range(1, 6)]
        self.assertIsNone(challenge_node(2, 6, 5, elites))
        self.assertIsNone(challenge_node(2, 6, 5, [4, 8, 12, 16, 20, 21]))
        self.assertEqual(challenge_node(2, 6, 5, [21, *elites])[0]['Id'], '42')

    def test_each_terminal_branch_master_unlocks_the_next_difficulty(self):
        masters = master_node_ids(10)
        self.assertEqual(masters, [3410])
        self.assertIn(3410, masters)
        next_routes = [int(route) for route, ordinal in resources()['route_levels'].items()
                       if ordinal == 11]
        self.assertEqual(len(next_routes), 10)
        for route in next_routes:
            with self.subTest(route=route):
                self.assertEqual(route_level(route), 11)
                self.assertIsNotNone(challenge_node(route, 1, 1, masters))

    def test_query_and_recon_share_status_for_reachable_and_completed_nodes(self):
        slots = resources()['level_nodes']['1']
        for cleared in ([], [1], [1, 2], [4, 8, 12, 16, 20],
                        [1, 2, 4, 8, 12, 16, 20, 21]):
            with self.subTest(cleared=cleared):
                query = wire.query(1, 1, cleared, 100, slots, [master_node_ids(1)])
                offset = 12 + 8 + 4
                self.assertEqual(struct.unpack_from('>2i', query, offset), (1, 6))
                offset += 8
                for camp in range(1, 7):
                    count = struct.unpack_from('>i', query, offset)[0]
                    offset += 4
                    for node in range(1, count + 1):
                        status, _, _, affix_count = struct.unpack_from('>4i', query, offset)
                        offset += 24 + 4 * affix_count
                        source = node_at(1, camp, node)
                        if source is None:
                            self.assertEqual(status, 0)
                            continue
                        expected = 3 if int(source['Id']) in cleared else (
                            2 if challenge_node(1, camp, node, cleared) else 1)
                        self.assertEqual(status, expected, (camp, node, cleared))
                        recon = wire.recon(1, camp, node, int(source['Id']), cleared)
                        self.assertEqual(struct.unpack_from('>i', recon, 28)[0], status)
                    imprint_count = struct.unpack_from('>i', query, offset + 4)[0]
                    offset += 12 + 8 * imprint_count + 24


class EntryUnlockTests(unittest.TestCase):
    def make_entry(self, cleared, stamina=100):
        state = NS(travel={'pending': None, 'instance': None,
                           'yulingong': dict(initial(1000), cleared_nodes=sorted(cleared),
                                             stamina=stamina)}, powers=[(100, 100)])
        store = NS(state=state)
        commits = []
        origin = dict(map_id=10012, x=1, y=2, z=3, layer=0, direction=0.0)

        def change_instance(target, context, token, replies, **kwargs):
            proposed = copy.deepcopy(store.state)
            kwargs['prepare_entry'](proposed)
            proposed.travel['instance'] = copy.deepcopy(context)
            commits.append((target, context, kwargs))
            store.state = proposed
            return replies

        coordinator = NS(active=(None, None, NS(store=store)), dungeon=True,
                         scene_ready=True, role={'level': 120, 'actor_id': 123},
                         session_nonce='unlock-memory-only',
                         travel=NS(change_instance=change_instance,
                                   current_location=lambda: origin.copy()),
                         instances=NS(_seen=lambda *args, **kwargs: False))
        handler = native_yulingong.Yulingong(coordinator, lambda *args, **kwargs: None,
                                            wall_clock=lambda: 1000)
        return handler, store, commits

    @staticmethod
    def enter(handler, route, camp, node, training):
        request = dict(level=route, camp_pos=camp, node_pos=node,
                       double_drop=0, training=training)
        return handler._enter(request, b'unlock-test')

    def test_training_does_not_bypass_same_camp_predecessor(self):
        for training in (False, True):
            handler, store, commits = self.make_entry([])
            before = copy.deepcopy(store.state.travel)
            with self.subTest(training=training):
                with self.assertRaisesRegex(ValueError, '尚未解锁'):
                    self.enter(handler, 1, 1, 2, training)
                self.assertEqual(store.state.travel, before)
                self.assertEqual(commits, [])

    def test_training_does_not_bypass_five_elites_or_previous_difficulty(self):
        for training in (False, True):
            for route, camp, node, cleared in (
                    (1, 6, 5, [4, 8, 12, 16]),
                    (2, 1, 1, []), (2, 6, 5, [25, 29, 33, 37, 41])):
                handler, store, commits = self.make_entry(cleared)
                before = copy.deepcopy(store.state.travel)
                with self.subTest(training=training, route=route, camp=camp, node=node):
                    with self.assertRaisesRegex(ValueError, '尚未解锁'):
                        self.enter(handler, route, camp, node, training)
                    self.assertEqual(store.state.travel, before)
                    self.assertEqual(commits, [])

    def test_completed_ordinary_node_replays_with_formal_or_training_entry(self):
        for training in (False, True):
            handler, store, commits = self.make_entry([1, 2])
            with self.subTest(training=training):
                replies = self.enter(handler, 1, 1, 2, training)
                self.assertEqual(len(commits), 1)
                challenge = store.state.travel['instance']['yulingong']
                self.assertEqual((challenge['node_id'], challenge['training']), (2, training))
                self.assertEqual(store.state.travel['yulingong']['cleared_nodes'], [1, 2])
                self.assertEqual(store.state.travel['yulingong']['stamina'], 100 if training else 80)
                self.assertEqual(struct.unpack_from('>4i', replies[0], 12), (1, 0, 1, 0))

    def test_training_needs_no_stamina_but_formal_entry_rejects_atomically(self):
        for training in (False, True):
            handler, store, commits = self.make_entry([], stamina=0)
            before = copy.deepcopy(store.state.travel)
            with self.subTest(training=training):
                if training:
                    self.enter(handler, 1, 1, 1, True)
                    self.assertEqual(len(commits), 1)
                    self.assertEqual(store.state.travel['yulingong']['stamina'], 0)
                else:
                    with self.assertRaisesRegex(ValueError, '体力不足'):
                        self.enter(handler, 1, 1, 1, False)
                    self.assertEqual(commits, [])
                    self.assertEqual(store.state.travel, before)

    def test_cross_route_entry_uses_catalog_difficulty_for_both_modes(self):
        for training in (False, True):
            handler, store, commits = self.make_entry([21])
            with self.subTest(training=training):
                self.enter(handler, 2, 1, 1, training)
                self.assertEqual(len(commits), 1)
                challenge = store.state.travel['instance']['yulingong']
                self.assertEqual((challenge['level'], challenge['node_id']), (2, 22))
                self.assertEqual(store.state.travel['yulingong']['cleared_nodes'], [21])

if __name__ == '__main__':
    unittest.main()
