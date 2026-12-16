"""战斗胜利在重绑、关闭和写盘失败时的持久化回归。"""
from collections import OrderedDict, deque
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock, RLock, get_ident
from types import ModuleType, SimpleNamespace
import os
import sys
import unittest
from unittest.mock import patch

from achievement_duel_store import has_pending
from native_player_combat_transfer import (
    Ack, Binding, CommittedTransferError, Owner, Prepared, Request, Transfers, UncommittedStoreError,
    _Job, _request_signature, _stamp,
)
from native_purchase_store import PurchaseStore
from native_raid_team import PeerLease, Registry


def transfer_registry():
    # 只初始化事务和场景查询需要的 Registry 字段。
    registry = Registry.__new__(Registry)
    registry.clock = lambda: 10
    registry.lock, registry.presence_lock = RLock(), Lock()
    registry.peers = {}
    return registry


class AchievementDuelEdgesTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory(prefix='achievement-duel-edge-')
        self.addCleanup(self.directory.cleanup)
        self.store = PurchaseStore(Path(self.directory.name) / 'winner.json', 73, {})
        self.store._commit(deepcopy(self.store.state))
        self.store.recover_duel_victories()
        duel_token = 'c' * 32
        loser = PurchaseStore(Path(self.directory.name) / 'loser.json', 74, {})
        loser._commit(deepcopy(loser.state), duel_victory=(duel_token, 73, 30, self.store.path.name))
        self.manager = Transfers(transfer_registry())
        save_root = os.path.normcase(str(self.store.path.parent.resolve()))
        binding = Binding(73, 'winner', 'nonce', (73, 10001, 'test', 0), 1, 'binding',
                          save_root=save_root, save_name=self.store.path.name)
        target = Binding(74, 'loser', 'nonce', (74, 10001, 'test', 0), 2, 'target-binding',
                         save_root=save_root, save_name=loser.path.name)
        owner = object.__new__(Owner)
        owner.manager, owner.store, owner.binding = self.manager, self.store, binding
        owner.lease = SimpleNamespace(token='winner')
        owner.closed = owner.executing = False
        owner.active = duel_token
        owner.outbox, owner.history = deque(), OrderedDict()
        owner.fault = owner.pojun_contact = None
        owner.pending_combat_victories, owner.combat_achievement_updated = [], False
        owner.snapshot = lambda: {'scope': binding.scope}
        # 仅替代连接归属检查；结算、关闭及临时存档读写使用生产实现。
        owner._own = lambda **kwargs: None
        owner.prepare_source = lambda request, ack: Prepared(
            None, lambda: None, lambda: None, {}, changes={})
        self.owner = owner
        request = Request(duel_token, 'lethal', binding, target, {}, 10, 20)
        self.job = _Job(request, _request_signature(request), _stamp(owner._snapshot()))
        self.manager.jobs[request.token] = self.job
        self.manager.bindings['winner'] = binding
        self.manager.reserved['winner'] = request.token
        self.job.target_committed = True
        self.manager._reply(self.job, Ack(True, {
            'plan': {'duel_defeat': True, 'duel_elapsed_seconds': 30},
        }))

    def test_acknowledged_victory_survives_direct_close_and_repeated_close(self):
        self.owner.close()

        cold = PurchaseStore(self.store.path, 73, {})
        counters = cold.state.achievements['counters']
        self.assertEqual({key: counters[key] for key in ('8', '5', '6', '254')},
                         {'8': 1, '5': 1, '6': 0, '254': 30})
        self.assertEqual(self.owner.pending_combat_victories, [])
        self.assertTrue(self.owner.closed)
        saved = self.store.path.read_bytes()
        self.owner.close()
        self.assertEqual(self.store.path.read_bytes(), saved)

    def test_failed_victory_write_can_close_after_retry_without_replaying_ack(self):
        before = deepcopy(self.store.state)
        saved = self.store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('duel disk fault')):
            with self.assertRaises(UncommittedStoreError):
                self.owner.poll()
            self.assertEqual(self.job.status, 'settled')
            self.assertIsNone(self.owner.active)
            self.assertEqual(self.owner.pending_combat_victories, [30])
            with self.assertRaises(UncommittedStoreError):
                self.owner.close()
            self.assertFalse(self.owner.closed)
            self.assertIn('winner', self.manager.bindings)
            self.assertEqual(self.store.state, before)
            self.assertEqual(self.store.path.read_bytes(), saved)

        self.owner.close()
        cold = PurchaseStore(self.store.path, 73, {})
        self.assertEqual(cold.state.achievements['counters']['8'], 1)
        self.assertEqual(cold.state.achievements['counters']['5'], 1)
        self.assertEqual(cold.state.achievements['counters']['254'], 30)
        self.assertTrue(self.owner.closed)
        self.assertEqual(self.owner.pending_combat_victories, [])
        saved = self.store.path.read_bytes()
        self.owner.close()
        self.assertEqual(self.store.path.read_bytes(), saved)

    def test_close_allows_family_registry_read_while_save_guard_is_held(self):
        from threading import Event, Thread
        from native_purchase_store import purchase_save_guard

        guard_held, read_requested, read_finished = Event(), Event(), Event()
        errors = []

        def family_presence():
            try:
                with purchase_save_guard:
                    guard_held.set()
                    if not read_requested.wait(2):
                        raise AssertionError('关闭未进入待提交胜利阶段')
                    self.manager.registry.scene_actors(10001, 0, 0)
                    read_finished.set()
            except Exception as error:
                errors.append(error)

        commit = self.owner._commit_pending_combat_victories

        def commit_after_presence():
            read_requested.set()
            self.assertTrue(read_finished.wait(2), '关闭持有Registry锁，阻塞保存锁内的领地人数查询')
            commit()

        worker = Thread(target=family_presence)
        worker.start()
        try:
            self.assertTrue(guard_held.wait(2))
            with patch.object(self.owner, '_commit_pending_combat_victories', commit_after_presence):
                self.owner.close()
        finally:
            read_requested.set()
            worker.join(3)
        self.assertFalse(worker.is_alive())
        self.assertEqual(errors, [])
        cold = PurchaseStore(self.store.path, 73, {})
        self.assertEqual(cold.state.achievements['counters']['8'], 1)
        self.assertTrue(self.owner.closed)


class AchievementVictoryAttachTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory(prefix='achievement-victory-attach-')))
        self.winner = PurchaseStore(root / 'winner.json', 0x1000000000073, {})
        self.loser = PurchaseStore(root / 'loser.json', 0x1000000000074, {})
        for store in (self.winner, self.loser):
            store._commit(deepcopy(store.state))
        self.manager = Transfers(transfer_registry())

        # 使用内存连接和最小技能身份，保留实际的 Transfers.bind 与 Store。
        class EntrySkills:
            def __init__(self, actor):
                self.actor, self.profile = actor, {}

        entry_module = ModuleType('native_entry_skills')
        entry_module.EntrySkills = self.entry_type = EntrySkills
        self.enterContext(patch.dict(sys.modules, {'native_entry_skills': entry_module}))

    def bind(self, store, label, *, prepare_target=None):
        registry = self.manager.registry
        lease = PeerLease(store.actor, label, get_ident())
        connection = SimpleNamespace(fileno=lambda: 1)
        registry.peers[label] = SimpleNamespace(lease=lease, nonce=label, connection=connection,
                                               member={'map_id': 10001}, scene=label, ready=True)
        entry = self.entry_type(store.actor)
        coordinator = SimpleNamespace(connection=connection, session_nonce=label, role={'actor_id': store.actor},
                                      team=SimpleNamespace(registry=registry, lease=lease),
                                      active=[SimpleNamespace(entry_skills=entry)], profile=entry.profile)
        return self.manager.bind(lease, SimpleNamespace(c=coordinator, store=store), entry,
                                 snapshot=lambda: {'scope': (store.actor, 10001, label, 0),
                                                   'achievements': store.state.achievements},
                                 validate_request=lambda request: None, prepare_target=prepare_target,
                                 prepare_source=lambda request, ack: Prepared(
                                     None, lambda: None, lambda: None, {}, changes={}))

    def queue_manor(self):
        self.loser._commit(deepcopy(self.loser.state),
                           manor_victory=('a' * 32, self.winner.actor, 200251, self.winner.path.name))

    def has_pending(self):
        return has_pending(self.winner.path.parent, self.winner.actor, self.winner.path.name)

    def test_rebind_after_lost_ack_consumes_once_outside_registry_lock(self):
        def prepare_target(request):
            proposed = deepcopy(self.loser.state)
            proposed.powers[0] = (0, proposed.powers[0][1])

            def lose_ack():
                raise RuntimeError('受方已落盘，回执丢失')

            return Prepared(proposed, lambda: None, lose_ack,
                            {'plan': {'killed': True, 'manor_achievement_event': 200251}})

        source = self.bind(self.winner, 'source-before')
        target = self.bind(self.loser, 'target', prepare_target=prepare_target)
        token = source.submit('manor-lethal', target.lease, {}, deadline=20)
        with self.assertRaisesRegex(CommittedTransferError, '回执丢失'):
            target.poll()
        job = self.manager.jobs[token]
        self.assertTrue(job.target_committed)
        self.assertIsNone(job.ack)
        source.close()
        self.assertTrue(self.has_pending())

        saved = self.winner.path.read_bytes()
        recover = self.winner.recover_duel_victories

        def recover_unlocked():
            self.assertFalse(self.manager.registry.lock._is_owned())
            recover()

        with patch.object(self.winner, 'recover_duel_victories', side_effect=recover_unlocked) as recovery:
            rebound = self.bind(self.winner, 'source-after')
            recovery.assert_not_called()
            self.assertEqual(self.winner.path.read_bytes(), saved)
            self.assertFalse(rebound.pending_combat_victories)
            rebound.poll()
            self.assertEqual(self.winner.state.achievements.get('counters'), {'1764': 1})
            self.assertFalse(self.has_pending())
            self.assertTrue(rebound.combat_achievement_updated)
            rebound.combat_achievement_updated = False
            saved = self.winner.path.read_bytes()
            rebound.poll()
            recovery.assert_called_once_with()
        self.assertEqual(self.winner.path.read_bytes(), saved)
        self.assertFalse(rebound.combat_achievement_updated)

    def test_first_check_waits_for_active_source_ack(self):
        self.queue_manor()
        source = self.bind(self.winner, 'source')
        target = self.bind(self.loser, 'target', prepare_target=lambda request: Prepared(
            deepcopy(self.loser.state), lambda: None, lambda: None, {'plan': {'killed': False}}))
        token = source.submit('outgoing-phase', target.lease, {}, deadline=20)
        with patch.object(self.winner, 'recover_duel_victories', wraps=self.winner.recover_duel_victories) as recovery:
            source.poll()
            self.assertEqual(source.active, token)
            recovery.assert_not_called()
            self.assertTrue(self.has_pending())
            self.assertFalse(source.combat_achievement_updated)
            target.poll()
            source.poll()
            self.assertIsNone(source.active)
            self.assertEqual(self.manager.jobs[token].status, 'settled')
            recovery.assert_called_once_with()
        self.assertEqual(self.winner.state.achievements['counters'], {'1764': 1})

    def test_first_check_remains_pending_after_failed_save(self):
        self.queue_manor()
        owner = self.bind(self.winner, 'source')
        saved = self.winner.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('attach disk fault')):
            with self.assertRaisesRegex(UncommittedStoreError, 'attach disk fault'):
                owner.poll()
        self.assertTrue(self.has_pending())
        self.assertEqual(self.winner.path.read_bytes(), saved)
        self.assertFalse(owner.combat_achievement_updated)
        owner.poll()
        self.assertFalse(self.has_pending())
        self.assertEqual(self.winner.state.achievements['counters'], {'1764': 1})
        self.assertTrue(owner.combat_achievement_updated)

    def test_attach_and_late_ack_do_not_refresh_an_already_claimed_event(self):
        self.queue_manor()
        self.winner.recover_duel_victories()
        cold = PurchaseStore(self.winner.path, self.winner.actor, {})
        saved = cold.path.read_bytes()
        owner = self.bind(cold, 'source')
        with patch.object(cold, '_commit', wraps=cold._commit) as commit:
            owner.poll()
            self.assertFalse(owner.combat_achievement_updated)
            owner.pending_combat_victories.append(200251)
            owner.poll()
            self.assertEqual(commit.call_count, 0)
        self.assertEqual(owner.pending_combat_victories, [])
        self.assertFalse(owner.combat_achievement_updated)
        self.assertEqual(cold.path.read_bytes(), saved)
        self.assertEqual(cold.state.achievements['counters'], {'1764': 1})


if __name__ == '__main__':
    unittest.main()
