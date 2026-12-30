import copy
import struct
import threading
import unittest

import child_protocol
import test_offline_companion_progression as previous
from test_offline_companion_progression import request, result


class ChildRequestConcurrencyTests(unittest.TestCase):
    setUp = previous.OfflineProgressionTests.setUp
    services = previous.OfflineProgressionTests.services
    adopt = previous.OfflineProgressionTests.adopt

    def test_single_snapshot_finishes_before_concurrent_abandon(self):
        store, service, _ = self.services()
        self.assertEqual(result(self.adopt(service), child_protocol.ADOPT_RSP), 0)
        pupil = copy.deepcopy(store.state.children['children'][0])
        index = pupil['index']
        snapshot_started = threading.Event()
        finish_snapshot = threading.Event()
        abandon_started = threading.Event()
        abandon_finished = threading.Event()
        errors, snapshots, abandon_packets = [], [], []
        original_poll = service.poll_lessons

        def delayed_poll():
            snapshot_started.set()
            if not finish_snapshot.wait(5):
                raise TimeoutError('child snapshot was not released')
            return original_poll()

        service.poll_lessons = delayed_poll

        def query():
            try:
                snapshots.extend(service.handle_request(
                    child_protocol.SINGLE_REQ,
                    request(child_protocol.SINGLE_REQ, struct.pack('>i', index), 2)))
            except Exception as error:
                errors.append(error)

        def abandon():
            abandon_started.set()
            try:
                abandon_packets.extend(service.handle_request(
                    child_protocol.ABANDON_REQ,
                    request(child_protocol.ABANDON_REQ, struct.pack('>i', index), 3)))
            except Exception as error:
                errors.append(error)
            finally:
                abandon_finished.set()

        query_thread = threading.Thread(target=query)
        abandon_thread = threading.Thread(target=abandon)
        query_thread.start()
        try:
            self.assertTrue(snapshot_started.wait(2))
            abandon_thread.start()
            self.assertTrue(abandon_started.wait(2))
            abandon_was_blocked = not abandon_finished.wait(0.1)
        finally:
            finish_snapshot.set()
            query_thread.join(2)
            if abandon_thread.ident is not None:
                abandon_thread.join(2)

        self.assertFalse(query_thread.is_alive())
        self.assertFalse(abandon_thread.is_alive())
        self.assertEqual(errors, [])
        self.assertTrue(abandon_was_blocked)
        self.assertEqual(snapshots, [child_protocol.build_single(0, pupil)])
        self.assertEqual(result(abandon_packets, child_protocol.ABANDON_RSP), 0)
        self.assertEqual(store.state.children['children'], [])
