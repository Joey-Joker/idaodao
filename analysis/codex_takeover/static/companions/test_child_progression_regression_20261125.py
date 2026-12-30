import copy
import struct
import unittest
from unittest.mock import patch

import test_offline_companion_progression as previous
from test_offline_companion_progression import request, result
import child_adventures
import child_protocol as child
import native_child_catalog as catalog


class ChildProgressionRegressionTests(unittest.TestCase):
    setUp = previous.OfflineProgressionTests.setUp
    services = previous.OfflineProgressionTests.services
    adopt = previous.OfflineProgressionTests.adopt

    def test_story_reward_preserves_attribute_above_changed_trend_cap(self):
        store, service, _ = self.services()
        self.assertEqual(result(self.adopt(service), child.ADOPT_RSP), 0)
        draft = copy.deepcopy(store.state)
        row = draft.children['children'][0]
        row['trend'] = 4
        before = catalog.training_cap(self.role['career'], row, 1, 4)
        row['prime'][4] = before
        row['tour'][0] = 1
        store._commit(draft)

        trend = request(child.TREND_REQ, struct.pack('>2i', 1, 5), 20)
        self.assertEqual(result(service.handle_request(child.TREND_REQ, trend), child.TREND_RSP), 0)
        row = store.state.children['children'][0]
        self.assertGreater(before, catalog.training_cap(self.role['career'], row, 1, 4))
        self.assertEqual(row['prime'][4], before)
        rule = next(r for r in child_adventures.groups() if r['m_iTreeId'] == '1001')
        with patch('child_adventures.groups', return_value=[rule]):
            service.handle_request(child.TREE_GROUP_REQ,
                request(child.TREE_GROUP_REQ, struct.pack('>2i', 1, 1), 21))
        step = request(child.TREE_SELECT_REQ, struct.pack('>4i', 1, 1001, 1, 2), 22)
        packets = service.handle_request(child.TREE_SELECT_REQ, step)
        reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == child.TREE_SELECT_RSP)
        self.assertEqual(struct.unpack_from('>i', reply, 28)[0], 0)

        finish = request(child.TREE_SELECT_REQ, struct.pack('>4i', 1, 1001, 2, 3), 23)
        original = copy.deepcopy(store.state)
        saved = self.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            packets = service.handle_request(child.TREE_SELECT_REQ, finish)
        reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == child.TREE_SELECT_RSP)
        self.assertEqual(struct.unpack_from('>i', reply, 28)[0], -120008)
        self.assertEqual(store.state, original)
        self.assertEqual(self.path.read_bytes(), saved)

        packets = service.handle_request(child.TREE_SELECT_REQ, finish)
        reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == child.TREE_SELECT_RSP)
        self.assertEqual(struct.unpack_from('>i', reply, 28)[0], 0)
        row = store.state.children['children'][0]
        self.assertEqual(row['prime'][4], before)
        self.assertEqual(row['tour'], [0, 0])
        journey = store.state.children['tour_progress'][str(row['rid'])]
        self.assertEqual((journey['active'], journey['route'], journey['completed']), (0, [1, 2, 3], [1001]))
        self.assertEqual(store.state.children['pending_chats'][str(row['rid'])], 1001)
        saved = self.path.read_bytes()
        reloaded, restored, _ = self.services()
        self.assertEqual(reloaded.state.children, store.state.children)
        restored.handle_request(child.TREE_SELECT_REQ, finish)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_auto_story_positive_attribute_reward_caps_only_the_gain(self):
        rule = next(r for r in child_adventures.groups() if r['m_iTreeId'] == '1001')
        node = next(n for n in child_adventures.trees()['1001']['nodes'] if n['m_iID'] == '3')
        reward = next(r for r in node['rewards'] if r['m_eRewardType'] == 'E_ATNR_ATTR')
        slot, gain = int(reward['m_iPram1']), int(reward['m_iPram2'])
        for offset, expected_offset in ((-gain - 1, -1), (-1, 0), (0, 0), (2, 2)):
            with self.subTest(offset=offset):
                self.path = self.path.with_name('auto_' + str(offset) + '.json')
                store, service, _ = self.services()
                self.assertEqual(result(self.adopt(service), child.ADOPT_RSP), 0)
                draft = copy.deepcopy(store.state)
                row = draft.children['children'][0]
                row['trend'] = 5
                cap = catalog.training_cap(self.role['career'], row, 1, slot)
                before = cap + offset
                row['prime'][slot] = before
                row['tour'][0] = 1
                store._commit(draft)
                with patch('child_adventures.groups', return_value=[rule]):
                    packets = service.handle_request(child.TREE_AUTO_REQ,
                        request(child.TREE_AUTO_REQ, struct.pack('>i', 1), 30))
                reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == child.TREE_AUTO_RSP)
                self.assertEqual(struct.unpack_from('>i', reply, len(reply) - 16)[0], 0)
                row = store.state.children['children'][0]
                self.assertEqual(row['prime'][slot], cap + expected_offset)
                journey = store.state.children['tour_progress'][str(row['rid'])]
                self.assertEqual((journey['active'], journey['route']), (0, [1, 2, 3]))


if __name__ == '__main__':
    unittest.main()
