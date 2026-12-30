"""An Entry root consumes the original shared group 9 ledger."""
import copy
import unittest
from pathlib import Path
from unittest.mock import patch

import native_entry_world as world
from native_local_server import FrameReader, LocalServer, wire
from skill_support import build_cast_failure
import test_fashion_next6_cross_groups as cross

HEART_DANCE = 20164002
YULUN = 20182846


class EntryGroup9Tests(unittest.TestCase):
    start = cross.CrossGroupSessionTests.start
    sample = cross.CrossGroupSessionTests.sample
    cast = cross.CrossGroupSessionTests.cast
    summon = cross.CrossGroupSessionTests.summon

    def acquire_yulun_group9(self):
        self.start(HEART_DANCE, YULUN)
        self.assertEqual([(g['id'], int(g['duration_ms'])) for g in cross.binding(HEART_DANCE)['groups']],
                         [(0, 600), (9, 700)])
        self.summon(YULUN)
        self.assertEqual(self.m.cooldowns[(self.owner, 9)], 100.7)
        self.assertEqual(self.m.shared_group_records[(self.owner, 9)], (100.7, 700))
        self.m.clear_group(YULUN)

    def test_live_yulun_group9_rejects_entry_before_plan_and_store(self):
        self.acquire_yulun_group9()
        self.now = self.m.cooldowns[(self.owner, 9)] - .0625
        self.sample()
        self.assertLess(self.m.cooldowns[(self.owner, 0)], self.now)
        self.assertGreater(self.m.cooldowns[(self.owner, 9)], self.now)
        before = copy.deepcopy(self.m.cooldowns)
        records = copy.deepcopy(self.m.shared_group_records)
        performance_gcd = self.m.performance_gcd
        state = copy.deepcopy(self.store.state)
        disk = self.store.path.read_bytes()
        with patch.object(self.e, 'plan', wraps=self.e.plan) as plans, \
             patch.object(self.store, '_commit', wraps=self.store._commit) as commits:
            out = self.cast(HEART_DANCE, 80)
        plans.assert_not_called()
        commits.assert_not_called()
        self.assertFalse(self.e.last_result['accepted'], self.e.last_result)
        self.assertIn('冷却', self.e.last_result['reason'])
        self.assertIn(0x17d, map(cross.spatial.fixture.op, out))
        self.assertFalse(cross.rows(out))
        self.assertNotIn(0x15f, map(cross.spatial.fixture.op, out))
        self.assertEqual(self.m.cooldowns, before)
        self.assertEqual(self.m.shared_group_records, records)
        self.assertEqual(self.m.performance_gcd, performance_gcd)
        self.assertEqual(self.store.state, state)
        self.assertEqual(self.store.path.read_bytes(), disk)
        self.assertNotIn((HEART_DANCE, 80), self.e.seen)

    def test_group9_is_rechecked_after_plan_before_commit(self):
        self.acquire_yulun_group9()
        self.now = self.m.cooldowns[(self.owner, 9)]
        self.sample()
        plan = self.e.plan
        deadline = self.now + 1.0

        def concurrent_group9(*args, **kwargs):
            result = plan(*args, **kwargs)
            self.m.cooldowns[(self.owner, 9)] = deadline
            self.m.shared_group_records[(self.owner, 9)] = (deadline, 1000)
            return result

        state = copy.deepcopy(self.store.state)
        disk = self.store.path.read_bytes()
        records = copy.deepcopy(self.m.shared_group_records)
        records[(self.owner, 9)] = (deadline, 1000)
        performance_gcd = self.m.performance_gcd
        with patch.object(self.e, 'plan', side_effect=concurrent_group9) as plans, \
             patch.object(self.store, '_commit', wraps=self.store._commit) as commits:
            out = self.cast(HEART_DANCE, 81)
        plans.assert_called_once()
        commits.assert_not_called()
        self.assertFalse(self.e.last_result['accepted'], self.e.last_result)
        self.assertIn('冷却', self.e.last_result['reason'])
        self.assertIn(0x17d, map(cross.spatial.fixture.op, out))
        self.assertEqual(self.m.cooldowns[(self.owner, 9)], deadline)
        self.assertEqual(self.m.shared_group_records[(self.owner, 9)], (deadline, 1000))
        self.assertEqual(self.m.shared_group_records, records)
        self.assertEqual(self.m.performance_gcd, performance_gcd)
        self.assertEqual(self.store.state, state)
        self.assertEqual(self.store.path.read_bytes(), disk)
        self.assertNotIn((HEART_DANCE, 81), self.e.seen)

    def test_exact_group9_deadline_accepts_and_installs_original_700ms(self):
        self.acquire_yulun_group9()
        self.now = self.m.cooldowns[(self.owner, 9)]
        self.sample()
        out = self.cast(HEART_DANCE, 82)
        self.assertTrue(self.e.last_result['accepted'], self.e.last_result)
        shared_rows = [row for row in cross.rows(out) if row.type == 0 and row.id in (0, 9)]
        self.assertEqual(shared_rows, [cross.CooldownRow(0, 0, 600, 600),
                                       cross.CooldownRow(0, 9, 700, 700)])
        self.assertEqual(self.m.cooldowns[(self.owner, 0)], 101.3)
        self.assertEqual(self.m.performance_gcd, (self.owner, 101.3, 600))
        self.assertEqual(self.m.cooldowns[(self.owner, 9)], 101.4)
        self.assertEqual(self.m.shared_group_records[(self.owner, 9)], (101.4, 700))

    def test_production_listener_routes_heart_dance_group9_rejection(self):
        import json
        import socket
        import tempfile
        import traceback

        logs = tempfile.TemporaryDirectory()
        self.addCleanup(logs.cleanup)

        def handler_factory(emit):
            self.acquire_yulun_group9()
            self.now = self.m.cooldowns[(self.owner, 9)] - .0625
            self.sample()
            self.assertIsNone(self.c.connection)
            self.assertTrue(self.c.world_mobs.active())
            self.assertLess(self.m.cooldowns[(self.owner, 0)], self.now)
            self.assertGreater(self.m.cooldowns[(self.owner, 9)], self.now)
            return [self.c]

        server = LocalServer(cross.spatial.fixture.CANDIDATE, Path(logs.name) / 'heart_dance_group9.server.jsonl',
                             handler_factory).start()
        request_commits = []

        def observe_commit(proposed):
            stack = traceback.extract_stack()
            ingress_request = any(frame.name == 'respond' and
                                  Path(frame.filename).resolve() == cross.spatial.CORE / 'native_local_server.py'
                                  for frame in stack)
            if ingress_request:
                request_commits.append(proposed)
            return original_commit(proposed)

        try:
            with socket.create_connection(('127.0.0.1', server.port), timeout=3) as client:
                client.settimeout(3)
                if not server.connected.wait(30):
                    self.fail(server.log_path.read_text(encoding='utf-8'))
                c = self.c
                before_cooldowns = copy.deepcopy(self.m.cooldowns)
                before_records = copy.deepcopy(self.m.shared_group_records)
                before_gcd = self.m.performance_gcd
                before_world_cooldowns = copy.deepcopy(c.world_mobs.cooldowns)
                before_store = copy.deepcopy(self.store.state)
                before_disk = self.store.path.read_bytes()
                original_commit = self.store._commit
                inner = cross.spatial.request(HEART_DANCE, 83, actor=self.owner)
                with patch.object(self.e, 'plan', wraps=self.e.plan) as plans, \
                     patch.object(self.store, '_commit', side_effect=observe_commit), \
                     patch.object(world, 'authority', wraps=world.authority) as authority:
                    client.sendall(wire(inner))
                    reader = FrameReader()
                    packets = []
                    while not any(cross.spatial.fixture.op(packet) == 0x17d for packet in packets):
                        try:
                            chunk = client.recv(65536)
                        except TimeoutError:
                            self.fail(server.log_path.read_text(encoding='utf-8'))
                        if not chunk:
                            self.fail(server.log_path.read_text(encoding='utf-8'))
                        packets.extend(reader.feed(chunk))
                    self.assertFalse(reader.pending)
                    plans.assert_not_called()
                    self.assertEqual([call.args[1] for call in authority.call_args_list
                                      if call.args[2]['spell'] == HEART_DANCE], ['snapshot'])
        finally:
            server.close()

        failures = [packet for packet in packets if cross.spatial.fixture.op(packet) == 0x17d]
        self.assertEqual(len(failures), 1)
        self.assertIn(build_cast_failure(HEART_DANCE, 83), failures)
        self.assertFalse(self.e.last_result['accepted'], self.e.last_result)
        self.assertIn('冷却', self.e.last_result['reason'])
        self.assertEqual(request_commits, [])
        self.assertEqual(self.m.cooldowns, before_cooldowns)
        self.assertEqual(self.m.shared_group_records, before_records)
        self.assertEqual(self.m.performance_gcd, before_gcd)
        self.assertEqual(c.world_mobs.cooldowns, before_world_cooldowns)
        self.assertEqual(self.store.state, before_store)
        self.assertEqual(self.store.path.read_bytes(), before_disk)
        self.assertNotIn((HEART_DANCE, 83), self.e.seen)
        self.assertFalse(any(cross.spatial.fixture.op(packet) == 0x15f for packet in packets))
        rows_log = [json.loads(line) for line in server.log_path.read_text(encoding='utf-8').splitlines()]
        request_rows = [row for row in rows_log if row.get('kind') == 'request' and row.get('mid') == 0x172]
        response_rows = [row for row in rows_log if row.get('kind') == 'response' and row.get('mid') == 0x17d]
        self.assertEqual(len(request_rows), 1)
        self.assertEqual(request_rows[0]['hex'], inner.hex())
        self.assertEqual(len(response_rows), 1)
        self.assertEqual(response_rows[0]['hex'], failures[0].hex())
        self.assertEqual(request_rows[0]['connection_id'], response_rows[0]['connection_id'])
        self.assertFalse(any(row.get('kind') == 'connection_error' for row in rows_log))
        connection_id = request_rows[0]['connection_id']
        self.assertEqual([row['hex'] for row in rows_log if row.get('kind') == 'response' and
                          row.get('connection_id') == connection_id],
                         [build_cast_failure(HEART_DANCE, 83).hex()])
        self.assertEqual(len([row for row in rows_log if row.get('kind') == 'connected' and
                             row.get('connection_id') == connection_id]), 1)
        self.assertEqual(len([row for row in rows_log if row.get('kind') == 'disconnected' and
                             row.get('connection_id') == connection_id]), 1)
        self.assertFalse(any(row.get('kind') == 'handler_close_error' and
                             row.get('connection_id') == connection_id for row in rows_log))
        self.assertFalse(server.connections)
        self.assertFalse(server.control_queues)


if __name__ == '__main__':
    unittest.main(verbosity=2)
