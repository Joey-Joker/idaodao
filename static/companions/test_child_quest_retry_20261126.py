import copy
import struct
import unittest
from unittest.mock import patch

import test_offline_companion_progression as previous
from test_offline_companion_progression import request, result
import child_protocol as child


class ChildQuestRetryTests(unittest.TestCase):
    setUp = previous.OfflineProgressionTests.setUp
    services = previous.OfflineProgressionTests.services
    adopt = previous.OfflineProgressionTests.adopt

    def test_failed_save_waits_five_elapsed_seconds_when_wall_clock_changes(self):
        for label, wall_shift in (('backward', -500), ('forward', 3600)):
            with self.subTest(clock=label):
                self.path = self.path.with_name(label + '.json')
                self.now = 1795130000
                elapsed = [500]
                store, service, _ = self.services()
                store.mono_clock = lambda: elapsed[0]
                self.assertEqual(result(self.adopt(service), child.ADOPT_RSP), 0)
                draft = copy.deepcopy(store.state)
                draft.children['children'][0]['growth'][0] = 2
                store._commit(draft)
                raw = request(child.QUEST_REQ, struct.pack('>4i', 1, 1, 0, 0), 2)
                self.assertEqual(result(service.handle_request(child.QUEST_REQ, raw), child.QUEST_RSP), 0)
                self.now += 1000
                before = copy.deepcopy(store.state)
                saved = self.path.read_bytes()
                with patch('native_inventory_store.atomic_replace', side_effect=OSError('quest save unavailable')):
                    self.assertEqual(len(service.poll_quests()), 0)
                self.assertEqual(store.state, before)
                self.assertEqual(self.path.read_bytes(), saved)

                self.now += wall_shift
                elapsed[0] += 4
                self.assertEqual(len(service.poll_quests()), 0)
                self.assertEqual(store.state, before)
                self.assertEqual(self.path.read_bytes(), saved)
                elapsed[0] += 1
                self.assertTrue(service.poll_quests())
                pupil = store.state.children['children'][0]
                self.assertEqual(pupil['quest']['entries'][0][3], 1)
                self.assertEqual(store.state.wallets['bound_silver'], 200000)
                saved = self.path.read_bytes()
                self.assertEqual(len(service.poll_quests()), 0)
                self.assertEqual(self.path.read_bytes(), saved)
                reloaded, _, _ = self.services()
                self.assertEqual(reloaded.state.children, store.state.children)
                self.assertEqual(reloaded.state.wallets, store.state.wallets)


if __name__ == '__main__':
    unittest.main()
