"""真实私有房间和 Yulun group9 经 listener 拒绝揽月，准备与收发同 worker。"""
from contextlib import ExitStack
from pathlib import Path
import copy
import json
import socket
import sys
import tempfile
import threading
import traceback
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
OUT = CORE.parent / 'fashion_continue_20261126'
sys.path[:0] = [str(OUT), str(CORE), str(CORE / 'static'), str(CORE / 'static/learning')]

import next6_next_candidate_entry9_private_test as private
import native_entry_runtime as entry_runtime
from native_local_server import FrameReader, LocalServer, wire
from skill_support import build_cast_failure


class PrivateListenerTests(unittest.TestCase):
    start = private.PrivateGroup9Tests.start
    learn = private.PrivateGroup9Tests.learn
    loaded = private.PrivateGroup9Tests.loaded
    enter = private.PrivateGroup9Tests.enter
    sample = private.PrivateGroup9Tests.sample
    cast = private.PrivateGroup9Tests.cast
    yulun = private.PrivateGroup9Tests.yulun

    def test_private_real_yulun_group9_rejects_lanyue_through_listener(self):
        with tempfile.NamedTemporaryFile(prefix='next7_private_listener_', suffix='.server.jsonl',
                                         dir=OUT, delete=False) as log:
            log_path = Path(log.name)
        print('PRIVATE_LISTENER_LOG ' + str(log_path), flush=True)
        threads = {}
        bindings = []
        placement_requests = []
        placement_results = []
        request_commits = []
        delivered = threading.Event()
        observed = {}
        flow = 74

        def snapshot():
            return dict(state=copy.deepcopy(self.store.state), disk=self.store.path.read_bytes(),
                        receipts=copy.deepcopy(self.store.state.travel['instance']['casts']),
                        cooldowns=copy.deepcopy(self.m.cooldowns),
                        records=copy.deepcopy(self.m.shared_group_records), gcd=self.m.performance_gcd,
                        own_cooldowns=copy.deepcopy(self.c.dungeon.cooldowns),
                        own_casts=copy.deepcopy(self.c.dungeon.casts),
                        world_cooldowns=copy.deepcopy(self.c.world_mobs.cooldowns),
                        egret_cooldowns=copy.deepcopy(self.c.white_egret_summons.cooldowns))

        def answer_placement(message):
            self.sent.append(message)
            if message['type'] != 'fashion_placement_query':
                return
            threads['request'] = threading.get_ident()
            query = message['payload']
            placement_requests.append(copy.deepcopy(query))
            self.sample()
            placement_results.append(self.terrain.receive(dict(
                query, kind='fashion_placement_result', known=True, cylinder_ok=True,
                summon_ok=None, sample_sequence=self.sequence)))

        def handler_factory(emit):
            threads['prepare'] = threading.get_ident()
            observed['runtime_authority'] = observers.enter_context(
                patch.object(entry_runtime, 'authority', wraps=entry_runtime.authority))
            self.start(yulun=True)
            self.assertIsNone(self.c.connection)
            self.assertTrue(self.store.path.is_relative_to(self.f.root))
            self.c.active[1].power4.clock = lambda: 100.
            self.c.active[1].power4.reset()
            self.assertIn(private.CooldownRow(0, 9, 700, 700), private.rows(self.yulun()))
            self.m.clear_group(private.YULUN)
            self.now = self.m.cooldowns[(self.owner, 9)] - .0625
            self.assertLessEqual(self.m.cooldowns[(self.owner, 0)], self.now)
            self.assertLess(self.now, self.m.cooldowns[(self.owner, 9)])
            self.terrain.bind(answer_placement)
            self.sample()
            # 真正轮询一次以结算准备阶段的职业 tick，随后技能/资源时钟均保持固定。
            self.c.poll_replies()
            self.assertFalse(self.c.world_mobs.active())
            self.assertEqual(self.store.state.travel['instance']['phase'], 'active')
            self.assertIsNone(self.s.pending)
            observed['before'] = snapshot()
            observed['request'] = private.spatial.request(private.LANYUE, flow, actor=self.owner)
            original_bind = self.c.bind_connection
            original_commit = self.store._commit
            original_sent = self.c.response_sent

            def bind(connection):
                threads['bind'] = threading.get_ident()
                self.assertIsNone(self.c.connection)
                original_bind(connection)
                self.assertIs(self.c.connection, connection)
                bindings.append(connection)

            def commit(proposed):
                stack = traceback.extract_stack()
                request_scope = any(
                    frame.name == 'respond' and Path(frame.filename).resolve() == CORE / 'native_local_server.py'
                    or frame.name == 'poll' and Path(frame.filename).resolve() == CORE / 'native_fashion_spatial_cast.py'
                    for frame in stack)
                if request_scope:
                    request_commits.append(proposed)
                return original_commit(proposed)

            def response_sent(connection, packet):
                original_sent(connection, packet)
                if private.spatial.fixture.op(packet) == 0x17d:
                    threads['response'] = threading.get_ident()
                    observed['after'] = snapshot()
                    observed['result'] = copy.deepcopy(self.e.last_result)
                    observed['seen'] = (private.LANYUE, flow) in self.e.seen
                    observed['pending'] = (self.s.pending, self.e.pending)
                    delivered.set()

            observers.enter_context(patch.object(self.c, 'bind_connection', side_effect=bind))
            observers.enter_context(patch.object(self.c, 'response_sent', side_effect=response_sent))
            observers.enter_context(patch.object(self.store, '_commit', side_effect=commit))
            observed['plans'] = observers.enter_context(patch.object(self.e, 'plan', wraps=self.e.plan))
            self.assertIsNone(self.c.connection)
            emit('private_listener_prepared', actor=self.owner, spell=private.LANYUE,
                 now=self.now, group0=self.m.cooldowns[(self.owner, 0)],
                 group9=self.m.cooldowns[(self.owner, 9)], thread=threads['prepare'])
            return [self.c]

        with ExitStack() as observers:
            server = LocalServer(CORE / 'player_speed_candidate.dat', log_path, handler_factory).start()
            try:
                with socket.create_connection(('127.0.0.1', server.port), timeout=3) as client:
                    if not server.connected.wait(120):
                        self.fail(log_path.read_text(encoding='utf-8'))
                    client.settimeout(10)
                    client.sendall(wire(observed['request']))
                    reader = FrameReader()
                    packets = []
                    client.shutdown(socket.SHUT_WR)
                    while True:
                        try:
                            chunk = client.recv(65536)
                        except TimeoutError:
                            self.fail(log_path.read_text(encoding='utf-8'))
                        if not chunk:
                            break
                        packets.extend(reader.feed(chunk))
                    self.assertFalse(reader.pending)
                    self.assertEqual(packets, [build_cast_failure(private.LANYUE, flow)])
                    self.assertTrue(delivered.wait(10), log_path.read_text(encoding='utf-8'))
            finally:
                server.close()

        rejected = [packet for packet in packets if private.spatial.fixture.op(packet) == 0x17d]
        self.assertEqual(rejected, [build_cast_failure(private.LANYUE, flow)])
        self.assertEqual(observed['result']['spell'], private.LANYUE)
        self.assertEqual(observed['result']['flow'], flow)
        self.assertFalse(observed['result']['accepted'], observed['result'])
        self.assertEqual(observed['result']['reason'], '时装动作尚在公共或共享冷却')
        observed['plans'].assert_not_called()
        lanyue_authority_calls = [call for call in observed['runtime_authority'].call_args_list
                                 if call.args[1] in ('snapshot', 'commit')
                                 and call.args[2].get('spell') == private.LANYUE
                                 and call.args[2].get('flow') == flow]
        self.assertEqual([(call.args[1], call.args[2]) for call in lanyue_authority_calls],
                         [('snapshot', dict(spell=private.LANYUE, flow=flow, target=0))])
        self.assertIs(lanyue_authority_calls[0].args[0], self.c.dungeon)
        self.assertEqual(request_commits, [])
        self.assertEqual(observed['after'], observed['before'])
        self.assertFalse(observed['seen'])
        self.assertEqual(observed['pending'], (None, None))
        self.assertEqual(len(bindings), 1)
        self.assertEqual(set(threads), {'prepare', 'bind', 'request', 'response'})
        self.assertEqual(len(set(threads.values())), 1)
        self.assertNotEqual(threads['prepare'], threading.get_ident())
        self.assertEqual(len(placement_requests), 1)
        self.assertEqual(placement_requests[0]['skill_id'], private.LANYUE)
        self.assertEqual(placement_results, [True])
        rows = [json.loads(line) for line in log_path.read_text(encoding='utf-8').splitlines()]
        requests = [row for row in rows if row.get('kind') == 'request' and row.get('mid') == 0x172]
        self.assertEqual(len(requests), 1)
        self.assertEqual(requests[0]['hex'], observed['request'].hex())
        connection_id = requests[0]['connection_id']
        connection_rows = [row for row in rows if row.get('connection_id') == connection_id]
        responses = [row for row in connection_rows
                     if row.get('kind') in ('response', 'scheduled_response')]
        self.assertEqual([row['hex'] for row in responses], [rejected[0].hex()])
        self.assertEqual(responses[0]['mid'], 0x17d)
        self.assertEqual(sum(row.get('kind') == 'connected' for row in connection_rows), 1)
        self.assertEqual(sum(row.get('kind') == 'disconnected' for row in connection_rows), 1)
        self.assertFalse(any(row.get('kind') in ('connection_error', 'handler_close_error',
                                               'partial_frame_on_close') for row in rows), rows)
        self.assertFalse(server.connections)
        self.assertFalse(server.control_queues)
        self.assertFalse(server.thread.is_alive())
        self.assertTrue(all(not worker.is_alive() for worker in server.workers.values()))
        self.assertIsNone(self.c.connection)
