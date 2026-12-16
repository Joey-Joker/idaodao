"""真实断线关闭链保留已确认切磋胜利，保存恢复后再释放本连接。"""
from collections import deque
from contextlib import ExitStack
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread, get_ident
from types import SimpleNamespace as NS
from unittest.mock import patch
import random
import socket
import struct
import sys
import time
import unittest

CORE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(CORE), str(CORE / 'static'),
                str(CORE / 'static/mall'), str(CORE / 'static/identity')]

import native_gameplay
import native_local_server as transport
import native_purchase_store as purchases
from achievement_duel_store import JOURNAL_FILE
from career_profiles import load_profiles
from career_session import create_career_handlers
from fashion_youyu_cast import Casts, Owner as YouyuOwner
from fashion_youyu_peers import Peers
from native_entry_skills import EntrySkills
from native_player_combat_service import Owner as CombatOwner, Service
from native_player_combat_transfer import (
    Ack, Binding, Prepared, Request, UncommittedStoreError,
    _Job, _request_signature, _stamp,
)
from native_purchase_store import PurchaseStore
from native_raid_team import RaidTeam, Registry
from native_role_store import save_roles


class AchievementDuelDisconnectTests(unittest.TestCase):
    def test_real_disconnect_retries_two_failed_writes_before_releasing_owner(self):
        with TemporaryDirectory(prefix='achievement-duel-disconnect-') as folder, ExitStack() as patches:
            root = Path(folder)
            actor = 0x1000000000073
            role = dict(actor_id=actor, name='断线胜方', model=bytes(264).hex(),
                        career=0, level=1, map_id=10001, map_x=100, map_y=100, create_time=0)
            save_roles(root / 'offline_roles.json', [role])
            # 仅供真实 Roles/ReplaySession 构造使用，不读取已有角色或回放档。
            candidate = root / 'replay.dat'
            request = struct.pack('>II', 8, 0x320)
            response = struct.pack('>III', 12, 0x32b, 0x32b)
            candidate.write_bytes(struct.pack('<hiB', 0x320, len(request), 1) + request
                                  + struct.pack('<hiB', 0x32b, len(response), 0) + response)
            patches.enter_context(patch.object(native_gameplay, 'HERE', root))
            registry = Registry()
            service = Service(Casts(Peers(registry)))
            server_socket, client_socket = socket.socketpair()
            ready, receive, abort = Event(), Event(), Event()
            state, attempts, sleeps, steps, logs, thread_errors = {}, [], [], [], [], []
            original_replace = purchases._replace_purchase_bytes
            original_sleep = time.sleep
            real_replay = transport.ReplaySession

            def capture_replay(*args, **kwargs):
                session = real_replay(*args, **kwargs)
                state['replay'] = session
                return session

            def replace_bytes(path, data):
                if Path(path) != root / JOURNAL_FILE:
                    return original_replace(path, data)
                c, owner, tx, lease = (state[key] for key in ('coordinator', 'combat', 'tx', 'lease'))
                attempts.append(get_ident())
                self.assertEqual(get_ident(), lease.owner_thread)
                self.assertIs(c.connection, server_socket)
                self.assertIs(c.player_combat, owner)
                self.assertIs(c.team, state['team'])
                self.assertIs(server.connections[1], server_socket)
                self.assertIs(registry.peers[lease.token].connection, server_socket)
                self.assertIs(service.transfers.bindings[lease.token], tx.binding)
                self.assertIs(tx._own(closing=True), registry.peers[lease.token])
                self.assertFalse(owner.closed)
                self.assertFalse(tx.closed)
                self.assertFalse(c.team.detached)
                self.assertEqual(steps, ['source_prepare', 'source_install'])
                self.assertEqual(tx.pending_combat_victories, [30])
                self.assertEqual(state['job'].status, 'settled')
                self.assertEqual(state['store'].path.read_bytes(), state['before_bytes'])
                self.assertEqual(state['store'].state, state['before_state'])
                if len(attempts) <= 2 and not abort.is_set():
                    raise OSError('temporary duel save failure')
                self.assertLessEqual(len(attempts), 3, '保存恢复后不得再次提交胜利')
                return original_replace(path, data)

            def retry_sleep(delay):
                sleeps.append((delay, get_ident()))
                original_sleep(delay)

            class Tail:
                def poll_replies(tail):
                    self.assertNotIn('tx', state, '断线前不应再次执行常规 poll')
                    c = state['coordinator']
                    profile = dict(load_profiles()[0], _ratings=dict(gongli=1, zhanli=1))
                    scope = (actor, 10001, 'duel-disconnect', 0)
                    entry = EntrySkills(actor, profile)
                    entry.scope, entry.state = scope, {}
                    store = PurchaseStore(root / 'winner.json', actor, {})
                    store._commit(deepcopy(store.state))
                    state.update(store=store, before_bytes=store.path.read_bytes(),
                                 before_state=deepcopy(store.state))
                    c.role, c.profile, c.scene_ready = role, profile, True
                    c.npcs = NS(scene=scope[2], map_id=scope[1])
                    c.instances = NS(context=None)
                    c.travel = NS(location=dict(map_id=10001, x=100, y=100, layer=0),
                                  pause_instance=lambda: steps.append('travel_pause'))
                    effect = NS(powers={3: (20, 100)})
                    c.active = [NS(entry_skills=entry),
                                NS(bag=NS(effect_handler=effect),
                                   reset_power4=lambda: steps.append('power4_reset')), NS(store=store)]
                    c.team = RaidTeam(registry, c, state['emit'])
                    host = NS(c=c, store=store, map_id=10001, scene=scope[2],
                              rng=random.Random(0), cooldowns={}, league_cannons=None)
                    c.world_mobs = host
                    owner = CombatOwner(service, c, NS(host=host, entry=entry, tx=NS(lease=c.team.lease)))
                    c.player_combat = owner
                    tx, lease = owner.tx, c.team.lease
                    state.update(combat=owner, tx=tx, lease=lease, team=c.team)

                    def prepare_source(request, ack):
                        self.assertEqual(get_ident(), lease.owner_thread)
                        steps.append('source_prepare')
                        return Prepared(None, lambda: None, lambda: steps.append('source_install'), {}, changes={})

                    # 真实败方提交先建立持久待领取胜利，再注入对应的成功 ACK。
                    duel_token = 'a' * 32
                    loser = PurchaseStore(root / 'loser.json', actor + 1, {})
                    loser._commit(deepcopy(loser.state), duel_victory=(duel_token, actor, 30, store.path.name))
                    tx.prepare_source = prepare_source
                    target = Binding(actor + 1, 'target', 'target-nonce',
                                     (actor + 1, 10001, scope[2], 0), 2, 'target-binding',
                                     save_root=tx.binding.save_root, save_name=loser.path.name)
                    req = Request(duel_token, 'lethal', tx.binding, target, {},
                                  registry.clock(), registry.clock() + 60)
                    job = _Job(req, _request_signature(req), _stamp(tx._snapshot()))
                    service.transfers.jobs[req.token] = job
                    service.transfers.reserved[lease.token] = req.token
                    tx.active = req.token
                    job.target_committed = True
                    service.transfers._reply(job, Ack(True, {
                        'plan': {'duel_defeat': True, 'duel_elapsed_seconds': 30},
                    }))
                    state['job'] = job
                    patches.enter_context(patch.object(purchases, '_replace_purchase_bytes', side_effect=replace_bytes))
                    ready.set()
                    if not receive.wait(5):
                        raise AssertionError('测试端未释放断线接收等待')
                    return []

                def close(tail):
                    c, owner, tx, lease = (state[key] for key in ('coordinator', 'combat', 'tx', 'lease'))
                    self.assertEqual(get_ident(), lease.owner_thread)
                    self.assertTrue(owner.closed)
                    self.assertTrue(tx.closed)
                    self.assertIsNone(c.player_combat)
                    self.assertIsNone(c.connection)
                    self.assertIsNone(c.team)
                    self.assertTrue(c.puppet_runtime.closed)
                    self.assertTrue(c.sister_runtime.closed)
                    self.assertNotIn(lease.token, registry.peers)
                    self.assertNotIn(lease.token, service.transfers.bindings)
                    self.assertGreaterEqual(server_socket.fileno(), 0)
                    steps.append('tail_close')

            def handlers(emit):
                c, = create_career_handlers(candidate, emit, team_registry=registry)
                state.update(coordinator=c, emit=emit)
                return [c, Tail()]

            server = transport.LocalServer(candidate, root / 'server.jsonl', handlers)
            original_emit = server.emit

            def emit(kind, **fields):
                logs.append((kind, fields, get_ident()))
                original_emit(kind, **fields)

            server.emit = emit
            server.connections[1] = server_socket
            server.control_queues[1] = deque()
            patches.enter_context(patch.object(transport, 'ReplaySession', side_effect=capture_replay))
            patches.enter_context(patch.object(transport.time, 'sleep', side_effect=retry_sleep))

            def serve():
                try:
                    server._serve_connection(1, server_socket, ('127.0.0.1', 1))
                    replay = state['replay']
                    state['repeated_close'] = [replay.close(), replay.close()]
                    state['after_repeat_bytes'] = state['store'].path.read_bytes()
                except BaseException as error:
                    thread_errors.append(error)

            worker = Thread(target=serve, name='achievement-duel-socket-owner', daemon=True)
            try:
                worker.start()
                self.assertTrue(ready.wait(20), (thread_errors, logs))
                client_socket.close()
                receive.set()
                worker.join(10)
                self.assertFalse(worker.is_alive(), '真实关闭链未在恢复保存后退出')
                self.assertEqual(thread_errors, [])
                self.assertEqual(attempts, [worker.ident] * 3)
                self.assertEqual(sleeps, [(.1, worker.ident)] * 2)
                self.assertEqual(steps, ['source_prepare', 'source_install',
                                         'travel_pause', 'power4_reset', 'tail_close'], logs)
                self.assertEqual(state['repeated_close'], [[], []])
                self.assertEqual(state['after_repeat_bytes'], state['store'].path.read_bytes())
                self.assertNotEqual(state['after_repeat_bytes'], state['before_bytes'])
                self.assertEqual(server_socket.fileno(), -1)
                self.assertNotIn(1, server.connections)
                self.assertNotIn(1, server.control_queues)
                self.assertEqual(state['tx'].pending_combat_victories, [])
                self.assertEqual(service.transfers.jobs, {})
                self.assertEqual(service.relations.stores, {})
                lifecycle = [(kind, fields, thread) for kind, fields, thread in logs
                             if kind not in ('native_handler_poll_slow', 'native_poll_slow')]
                self.assertEqual([kind for kind, _, _ in lifecycle], [
                    'connected', 'handler_close_save_pending',
                    'handler_close_save_recovered', 'disconnected'])
                self.assertEqual([thread for _, _, thread in lifecycle], [worker.ident] * 4)
                self.assertEqual(lifecycle[2][1]['retries'], 2)
                cold = PurchaseStore(state['store'].path, actor, {})
                counters = cold.state.achievements['counters']
                self.assertEqual({key: counters[key] for key in ('8', '5', '6', '254')},
                                 {'8': 1, '5': 1, '6': 0, '254': 30})
            finally:
                abort.set()
                receive.set()
                client_socket.close()
                server.shutdown.set()
                worker.join(10)
                server_socket.close()
                server.listener.close()
                if server._log_stream is not None:
                    server._log_stream.close()

    def test_close_handlers_emit_oserror_does_not_interrupt_save_retry_or_cleanup(self):
        calls, logs = [], []

        class Saving:
            def close(self):
                calls.append(('saving', get_ident()))
                if len(calls) == 1:
                    raise UncommittedStoreError('temporary save failure')

        class Tail:
            def close(self):
                calls.append(('tail', get_ident()))

        def emit(kind, **fields):
            logs.append((kind, fields, get_ident()))
            raise OSError(kind + ' log failure')

        errors = transport.close_handlers([Saving(), Tail()], emit=emit)
        self.assertEqual(calls, [('saving', get_ident()), ('saving', get_ident()), ('tail', get_ident())])
        self.assertEqual([kind for kind, _, _ in logs],
                         ['handler_close_save_pending', 'handler_close_save_recovered'])
        self.assertEqual(logs[1][1]['retries'], 1)
        self.assertEqual([thread for _, _, thread in logs], [get_ident(), get_ident()])
        self.assertEqual(errors, [dict(handler='Saving', error=repr(OSError(kind + ' log failure')))
                                  for kind, _, _ in logs])

    def test_logout_releases_registry_before_role_list_and_victory_commit(self):
        with TemporaryDirectory(prefix='achievement-duel-logout-') as folder, ExitStack() as patches:
            root = Path(folder)
            actor, uid = 0x1000000000073, 73
            role = dict(actor_id=actor, name='注销胜方', model=bytes(264).hex(),
                        career=0, level=1, map_id=10001, map_x=100, map_y=100, create_time=0)
            save_roles(root / 'offline_roles.json', [role])
            candidate = root / 'replay.dat'
            request = struct.pack('>II', 8, 0x320)
            response = struct.pack('>III', 12, 0x32b, 0x32b)
            candidate.write_bytes(struct.pack('<hiB', 0x320, len(request), 1) + request
                                  + struct.pack('<hiB', 0x32b, len(response), 0) + response)
            patches.enter_context(patch.object(native_gameplay, 'HERE', root))
            registry = Registry()
            service = Service(Casts(Peers(registry)))
            emit = lambda *args, **kwargs: None
            c, = create_career_handlers(candidate, emit, team_registry=registry)
            server_socket, client_socket = socket.socketpair()
            patches.callback(client_socket.close)
            patches.callback(server_socket.close)
            c.bind_connection(server_socket)
            profile = dict(load_profiles()[0], _ratings=dict(gongli=1, zhanli=1))
            scope = (actor, 10001, 'duel-logout', 0)
            entry = EntrySkills(actor, profile)
            entry.scope, entry.state = scope, {}
            store = PurchaseStore(root / 'winner.json', actor, {})
            store._commit(deepcopy(store.state))
            c.role, c.profile, c.scene_ready = role, profile, True
            c.uid = c.roles.uid = uid
            c.npcs = NS(scene=scope[2], map_id=scope[1])
            c.instances = NS(context=None, close_family_battle_event=lambda: [])
            calls, writes, observations, errors = [], [], [], []
            c.travel = NS(location=dict(map_id=10001, x=100, y=100, layer=0),
                          pause_instance=lambda: calls.append('travel_pause'))
            c.active = [NS(entry_skills=entry),
                        NS(bag=NS(effect_handler=NS(powers={3: (20, 100)})),
                           reset_power4=lambda: calls.append('power4_reset')), NS(store=store)]
            team = c.team = RaidTeam(registry, c, emit)
            host = NS(c=c, store=store, map_id=scope[1], scene=scope[2],
                      rng=random.Random(0), cooldowns={}, league_cannons=None,
                      reset=lambda: calls.append('world_mobs_reset'))
            c.world_mobs = host
            combat = c.player_combat = CombatOwner(
                service, c, NS(host=host, entry=entry, tx=NS(lease=team.lease)))
            tx, lease, nonce = combat.tx, team.lease, c.session_nonce
            loser = PurchaseStore(root / 'loser.json', actor + 1, {})
            loser._commit(deepcopy(loser.state), duel_victory=('b' * 32, actor, 30, store.path.name))
            tx.pending_combat_victories.append(30)
            body = struct.pack('>II', uid, 2) + bytes(8)
            logout = struct.pack('>IIQQI', 28 + len(body), 0x2dd, 0, actor, 0x2dd) + body

            def claim(mid, packet):
                calls.append('youyu_request')
                self.assertEqual((mid, packet), (0x2dd, logout))
                return YouyuOwner.handle_request(youyu, mid, packet)

            def close_youyu(reason):
                self.assertEqual(reason, 'logout')
                self.assertTrue(tx.closed)
                calls.append('youyu_close')

            # 仅时装 owner 外壳为最小替身；handle_request 与真实 TransferOwner._own 均不替换。
            # 注销、角色列表、CombatOwner/TransferOwner 关闭及临时写盘均调用生产实现。
            youyu = c.fashion_youyu = NS(tx=tx, handle_request=claim, close=close_youyu)
            gates = [NS(start=Event(), held=Event(), read=Event(), done=Event()) for _ in range(2)]
            abort = Event()

            def family_presence():
                try:
                    for stage, gate in enumerate(gates):
                        if not gate.start.wait(5):
                            raise AssertionError('注销未到达保存锁并发检查阶段')
                        if abort.is_set():
                            return
                        with purchases.purchase_save_guard:
                            gate.held.set()
                            if not gate.read.wait(2):
                                raise AssertionError('保存锁已持有但未收到 Registry 查询请求')
                            actors = registry.scene_actors(10001, 0, 0)
                            observations.append((stage, actors, get_ident()))
                            gate.done.set()
                except BaseException as error:
                    errors.append(error)

            def after_presence(stage, callback, *args):
                gate = gates[stage]
                gate.start.set()
                self.assertTrue(gate.held.wait(2), '并发线程未取得保存锁')
                gate.read.set()
                label = ('return_to_role_list', '胜利关闭写盘')[stage]
                self.assertTrue(gate.done.wait(2), label + '继承 Registry 锁，阻塞保存锁内的场景人数查询')
                return callback(*args)

            returning, commit, write = c.return_to_role_list, tx._commit_pending_combat_victories, store._commit

            def write_victory(proposed):
                writes.append(get_ident())
                self.assertEqual(get_ident(), lease.owner_thread)
                self.assertIs(c.connection, server_socket)
                self.assertIs(service.transfers.bindings[lease.token], tx.binding)
                return write(proposed)

            family = Thread(target=family_presence, name='logout-save-guard-registry-reader', daemon=True)
            family.start()
            try:
                with patch.object(c, 'return_to_role_list', side_effect=lambda inner: after_presence(0, returning, inner)), \
                     patch.object(tx, '_commit_pending_combat_victories', side_effect=lambda: after_presence(1, commit)), \
                     patch.object(store, '_commit', side_effect=write_victory):
                    packets = c._handle_youyu_request(0x2dd, logout)
                family.join(3)
                self.assertFalse(family.is_alive())
                self.assertEqual(errors, [])
                self.assertNotEqual(family.ident, lease.owner_thread)
                self.assertEqual(observations, [(0, {actor}, family.ident), (1, {actor}, family.ident)])
                self.assertEqual(writes, [lease.owner_thread])
                self.assertEqual(calls, ['youyu_request', 'youyu_close', 'world_mobs_reset',
                                         'travel_pause', 'power4_reset'])
                self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in packets], [0x2ef])
                self.assertTrue(combat.closed)
                self.assertTrue(tx.closed)
                self.assertEqual(tx.pending_combat_victories, [])
                self.assertTrue(team.detached)
                self.assertEqual(registry.peers, {})
                self.assertEqual(service.transfers.bindings, {})
                self.assertIsNone(c.role)
                self.assertIsNone(c.player_combat)
                self.assertIsNone(c.fashion_youyu)
                self.assertEqual((list(c._youyu_requests), list(c._player_requests)), ([], []))
                self.assertIs(c.connection, server_socket)
                self.assertGreaterEqual(server_socket.fileno(), 0)
                self.assertNotEqual(c.session_nonce, nonce)
                cold = PurchaseStore(store.path, actor, {})
                self.assertEqual(cold.state.achievements['counters']['8'], 1)
                self.assertEqual(cold.state.achievements['counters']['254'], 30)
            finally:
                abort.set()
                for gate in gates:
                    gate.start.set()
                    gate.read.set()
                family.join(3)
                c.close()


if __name__ == '__main__':
    unittest.main()
