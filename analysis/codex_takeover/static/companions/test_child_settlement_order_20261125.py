import copy
import struct
import unittest
from unittest.mock import patch

import child_care
import child_protocol as child
import native_inventory_store
import test_offline_companion_progression as previous
from test_offline_companion_progression import request, result


class ChildSettlementOrderTests(unittest.TestCase):
    setUp = previous.OfflineProgressionTests.setUp
    services = previous.OfflineProgressionTests.services
    adopt = previous.OfflineProgressionTests.adopt

    def scheduled_child(self):
        boundary = child_care.daily_boundary(self.now) + 86400
        self.now = boundary - 1100
        store, service, _ = self.services()
        self.assertEqual(result(self.adopt(service), child.ADOPT_RSP), 0)
        proposed = copy.deepcopy(store.state)
        proposed.children['children'][0]['powers'][10][0] = 99
        store._commit(proposed)
        raw = request(child.LESSON_REQ, struct.pack('>7i', 1, *([22] * 6)), 2)
        self.assertEqual(result(service.handle_request(child.LESSON_REQ, raw), child.LESSON_RSP), 0)
        self.now = boundary + 1
        return store, service, boundary

    def test_query_settles_daily_decay_before_offline_lesson_reward(self):
        for mid, body in ((child.FULL_REQ, b'\0'), (child.SINGLE_REQ, struct.pack('>i', 1))):
            with self.subTest(mid=hex(mid)):
                self.path = self.path.with_name(str(mid) + '.json')
                store, service, boundary = self.scheduled_child()
                self.assertTrue(service.handle_request(mid, request(mid, body, 3)))
                row = store.state.children['children'][0]
                self.assertEqual(row['powers'][10][0], 96)
                self.assertEqual(row['growth'][1], 1)
                self.assertEqual(store.state.children['care_updated'][str(row['rid'])], boundary)
                saved = self.path.read_bytes()
                self.assertEqual(service.poll_care(), [])
                self.assertEqual(service.poll_lessons(), [])
                self.assertEqual(self.path.read_bytes(), saved)
                cold, _, _ = self.services()
                self.assertEqual(cold.state.children, store.state.children)

    def test_failed_daily_save_blocks_lesson_until_daily_retry_succeeds(self):
        store, service, _ = self.scheduled_child()
        before = copy.deepcopy(store.state)
        saved = self.path.read_bytes()
        replace_file = native_inventory_store.atomic_replace
        calls = []

        def fail_first(*args, **kwargs):
            calls.append(None)
            if len(calls) == 1:
                raise OSError('daily save unavailable')
            return replace_file(*args, **kwargs)

        with patch('native_inventory_store.atomic_replace', side_effect=fail_first):
            self.assertEqual(service.poll_care(), [])
            self.assertEqual(len(service.poll_lessons()), 0)
            self.assertEqual(len(calls), 1)
        self.assertEqual(store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.now += 4
        self.assertEqual(service.poll_lessons(), [])
        self.assertEqual(self.path.read_bytes(), saved)
        self.now += 1
        self.assertTrue(service.poll_lessons())
        row = store.state.children['children'][0]
        self.assertEqual((row['powers'][10][0], row['growth'][1]), (96, 1))
        saved = self.path.read_bytes()
        self.assertEqual(service.poll_care(), [])
        self.assertEqual(service.poll_lessons(), [])
        self.assertEqual(self.path.read_bytes(), saved)
