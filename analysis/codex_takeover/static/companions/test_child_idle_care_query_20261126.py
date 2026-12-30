import copy
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'static'))

import test_offline_companion_progression as previous
from test_offline_companion_progression import request, result
import child_care
import child_lessons
import child_protocol as child
import native_inventory_store


class ChildIdleCareQueryTests(unittest.TestCase):
    setUp = previous.OfflineProgressionTests.setUp
    services = previous.OfflineProgressionTests.services
    adopt = previous.OfflineProgressionTests.adopt

    def idle_child(self):
        self.now = child_care.daily_boundary(self.now) + 86400 - 1
        self.elapsed = 500
        store, service, _ = self.services()
        store.mono_clock = lambda: self.elapsed
        self.assertEqual(result(self.adopt(service), child.ADOPT_RSP), 0)
        draft = copy.deepcopy(store.state)
        draft.children['children'][0]['powers'][10][0] = 99
        store._commit(draft)
        self.assertNotIn('lesson_progress', store.state.children)
        self.assertFalse(child_care.due(store.state.children, self.now))
        return store, service, self.now + 1

    def query(self, service, mid):
        body = b'\0' if mid == child.FULL_REQ else struct.pack('>i', 1)
        return service.handle_request(mid, request(mid, body, 20))

    def assert_query(self, packets, store, mid, trust):
        row = store.state.children['children'][0]
        self.assertEqual(row['powers'][10][0], trust)
        expected = (child.build_full(store.state.children) if mid == child.FULL_REQ
                    else child.build_single(0, row))
        self.assertIn(expected, packets)

    def settles_idle_query(self, mid):
        store, service, boundary = self.idle_child()
        before = store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', wraps=native_inventory_store.atomic_replace) as save:
            self.assert_query(self.query(service, mid), store, mid, 99)
            save.assert_not_called()
            self.assertEqual(store.path.read_bytes(), before)
            self.now = boundary
            packets = self.query(service, mid)
            self.assert_query(packets, store, mid, 94)
            save.assert_called_once()
            row = store.state.children['children'][0]
            self.assertIn(child.build_power_change(1, 10, 99, 94), packets)
            self.assertEqual(store.state.children['care_updated'][str(row['rid'])], boundary)
            self.assertEqual(row['growth'], [1, 0, 1, 1])
            saved = store.path.read_bytes()
            self.assert_query(self.query(service, mid), store, mid, 94)
            save.assert_called_once()
            self.assertEqual(store.path.read_bytes(), saved)

        cold, restored, _ = self.services()
        with patch('native_inventory_store.atomic_replace', side_effect=AssertionError('idle query wrote again')):
            self.assert_query(self.query(restored, mid), cold, mid, 94)
        self.assertEqual(cold.state.children, store.state.children)
        self.assertEqual(store.path.read_bytes(), saved)

    def test_full_query_settles_idle_child_before_response_once(self):
        self.settles_idle_query(child.FULL_REQ)

    def test_single_query_settles_idle_child_before_response_once(self):
        self.settles_idle_query(child.SINGLE_REQ)

    def test_lesson_retry_deadline_does_not_block_idle_daily_care(self):
        for mid in (child.FULL_REQ, child.SINGLE_REQ):
            with self.subTest(mid=hex(mid)):
                self.path = self.path.with_name(f'lesson-retry-{mid}.json')
                store, service, boundary = self.idle_child()
                service.lesson_retry_at = self.elapsed + 60
                self.now = boundary
                with patch('native_inventory_store.atomic_replace', wraps=native_inventory_store.atomic_replace) as save:
                    packets = self.query(service, mid)
                    self.assert_query(packets, store, mid, 94)
                    save.assert_called_once()
                self.assertEqual(service.lesson_retry_at, self.elapsed + 60)
                self.assertIn(child.build_power_change(1, 10, 99, 94), packets)

    def test_active_lesson_retry_returns_care_without_settling_lessons(self):
        for mid in (child.FULL_REQ, child.SINGLE_REQ):
            with self.subTest(mid=hex(mid)):
                self.path = self.path.with_name(f'active-lesson-retry-{mid}.json')
                store, service, boundary = self.idle_child()
                raw = request(child.LESSON_REQ, struct.pack('>7i', 1, *([22] * 6)), 2)
                self.assertEqual(result(service.handle_request(child.LESSON_REQ, raw), child.LESSON_RSP), 0)
                row = store.state.children['children'][0]
                rid = str(row['rid'])
                self.assertEqual(store.state.children['lesson_progress'], {rid: 0})
                service.lesson_retry_at = self.elapsed + 60
                retry_at = service.lesson_retry_at
                before = copy.deepcopy(store.state.children)
                achievements = copy.deepcopy(store.state.achievements)
                saved = store.path.read_bytes()
                with patch('native_inventory_store.atomic_replace', wraps=native_inventory_store.atomic_replace) as save:
                    self.assertFalse(child_care.due(store.state.children, self.now))
                    self.assertEqual(service.poll_lessons(), [])
                    packets = self.query(service, mid)
                    self.assert_query(packets, store, mid, 99)
                    self.assertEqual(len(packets), 1)
                    save.assert_not_called()
                    self.assertEqual(store.state.children, before)
                    self.assertEqual(store.path.read_bytes(), saved)

                    self.now = boundary + 1100
                    self.assertTrue(child_care.due(store.state.children, self.now))
                    self.assertEqual(child_lessons.due_slots(row, self.now), 6)
                    self.assertLess(store.mono_clock(), retry_at)
                    packets = self.query(service, mid)
                    self.assert_query(packets, store, mid, 94)
                    row = store.state.children['children'][0]
                    self.assertEqual(packets[:2], [child.build_single(0, row),
                                                 child.build_power_change(1, 10, 99, 94)])
                    self.assertEqual(len(packets), 3 if mid == child.FULL_REQ else 2)
                    expected = copy.deepcopy(before)
                    expected['children'][0]['powers'][10][0] = 94
                    expected['care_updated'][rid] = boundary
                    self.assertEqual(store.state.children, expected)
                    self.assertEqual(store.state.achievements, achievements)
                    self.assertEqual(service.lesson_retry_at, retry_at)
                    save.assert_called_once()
                    saved = store.path.read_bytes()

                    self.assertEqual(service.poll_lessons(), [])
                    packets = self.query(service, mid)
                    self.assert_query(packets, store, mid, 94)
                    self.assertEqual(len(packets), 1)
                    self.assertEqual(store.state.children, expected)
                    self.assertEqual(store.state.achievements, achievements)
                    self.assertEqual(service.lesson_retry_at, retry_at)
                    save.assert_called_once()
                    self.assertEqual(store.path.read_bytes(), saved)

    def test_failed_idle_query_save_retries_after_five_monotonic_seconds(self):
        for mid in (child.FULL_REQ, child.SINGLE_REQ):
            for shift in (-500, 3600):
                with self.subTest(mid=hex(mid), wall_shift=shift):
                    self.path = self.path.with_name(f'{mid}-{shift}.json')
                    store, service, boundary = self.idle_child()
                    self.now = boundary + 600
                    before = copy.deepcopy(store.state)
                    saved = store.path.read_bytes()
                    replace_file = native_inventory_store.atomic_replace
                    attempts = []

                    def fail_first(*args, **kwargs):
                        attempts.append(None)
                        if len(attempts) == 1:
                            raise OSError('idle care save unavailable')
                        return replace_file(*args, **kwargs)

                    with patch('native_inventory_store.atomic_replace', side_effect=fail_first):
                        packets = self.query(service, mid)
                        self.assertEqual(len(attempts), 1)
                        self.assert_query(packets, store, mid, 99)
                        self.assertNotIn(child.build_power_change(1, 10, 99, 94), packets)
                        self.assertEqual(store.state, before)
                        self.assertEqual(store.path.read_bytes(), saved)
                        self.assertEqual(service.care_retry_at, 505)
                        self.now += shift
                        self.elapsed += 4
                        self.assert_query(self.query(service, mid), store, mid, 99)
                        self.assertEqual(len(attempts), 1)
                        self.assertEqual(store.state, before)
                        self.assertEqual(store.path.read_bytes(), saved)
                        self.elapsed += 1
                        packets = self.query(service, mid)
                        self.assert_query(packets, store, mid, 94)
                        self.assertEqual(len(attempts), 2)
                        self.assertIn(child.build_power_change(1, 10, 99, 94), packets)
                        row = store.state.children['children'][0]
                        self.assertEqual(store.state.children['care_updated'][str(row['rid'])], boundary)
                        saved = store.path.read_bytes()
                        self.assert_query(self.query(service, mid), store, mid, 94)
                        self.assertEqual(len(attempts), 2)
                        self.assertEqual(store.path.read_bytes(), saved)
                    cold, _, _ = self.services()
                    self.assertEqual(cold.state.children, store.state.children)

if __name__ == '__main__':
    unittest.main()
