"""真实socket重复选角与首次并发激活：取得角色归属前不得写盘。"""
from copy import deepcopy
from pathlib import Path
import json
import socket
import sys
from threading import Event, Thread, current_thread, get_ident
import traceback
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(CORE), str(CORE / 'static'),
                str(CORE / 'static/mall'), str(CORE / 'static/identity')]

from achievement_duel_store import OUTBOX_FILE, has_pending
from career_session import create_career_handlers
from native_purchase_store import PurchaseError, PurchaseStore, _save_digest
from native_raid_team import RaidTeam, Registry, TeamRejected
import progression_state


class AchievementRoleOwnerTests(unittest.TestCase):
    def setUp(self):
        from test_career_session_integration import CANDIDATE
        from test_mall_wardrobe_achievements import WardrobeAchievementTests

        self.fixture = WardrobeAchievementTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.candidate = CANDIDATE
        self.registry = Registry()

    def _session(self):
        session = create_career_handlers(
            self.candidate, lambda *args, **kwargs: None,
            team_registry=self.registry)[0]
        connection, client = socket.socketpair()
        self.addCleanup(connection.close)
        self.addCleanup(client.close)
        session.bind_connection(connection)
        self.fixture.fixture.login(session)
        return session

    def _pending(self, winner):
        loser = PurchaseStore(winner.path.parent / 'role-owner-loser.json',
                              winner.actor + 1, {})
        loser._commit(deepcopy(loser.state), duel_victory=(
            '7' * 32, winner.actor, 30, winner.path.name))
        return winner.path.parent / OUTBOX_FILE

    def _duplicate_selection(self, *, mismatched_powers):
        owner = self._session()
        self.addCleanup(owner.close)
        self.fixture.fixture.select(owner, self.fixture.role)
        self.assertIs(type(owner.team), RaidTeam)
        store = owner.active[2].store
        if mismatched_powers:
            draft = deepcopy(store.state)
            draft.powers[0] = (1, 1)
            store._commit(draft)
        outbox = self._pending(store)
        before, pending = store.path.read_bytes(), outbox.read_bytes()
        rejected = self._session()
        self.addCleanup(rejected.close)
        self.assertEqual(store.path.read_bytes(), before)
        store.assert_current_save()
        observations = []
        align = progression_state.align_powers

        def observe_alignment(mall, profile, emit):
            entry = dict(has_team=rejected.team is not None,
                         actor_already_online=store.actor in self.registry.actors,
                         recovery_enabled=mall.store._duel_recovery_enabled,
                         before_powers=list(mall.store.state.powers[0]))
            result = align(mall, profile, emit)
            entry.update(changed=result, after_powers=list(mall.store.state.powers[0]))
            observations.append(entry)
            return result

        failure = None
        with patch.object(progression_state, 'align_powers', observe_alignment):
            try:
                self.fixture.fixture.select(rejected, self.fixture.role)
            except TeamRejected as error:
                failure = dict(message=str(error), frames=[
                    f'{Path(frame.filename).name}:{frame.lineno}:{frame.name}'
                    for frame in traceback.extract_tb(error.__traceback__)])
        self.assertIsNotNone(failure, '第二socket必须拒绝已有在线角色')
        self.assertEqual(failure['message'], '同一角色已有在线连接')
        self.assertTrue(any(frame.endswith(':activation') for frame in failure['frames']))
        after = store.path.read_bytes()
        try:
            store.assert_current_save()
            current_error = None
        except PurchaseError as error:
            current_error = str(error)
        evidence = dict(
            scenario='duplicate_misaligned' if mismatched_powers else 'duplicate_aligned',
            alignment=observations, rejection=failure,
            before_sha256=_save_digest(before), after_sha256=_save_digest(after),
            file_changed=after != before, owner_current_error=current_error,
            queue_unchanged=outbox.read_bytes() == pending,
            pending=has_pending(store.path.parent, store.actor, store.path.name),
            rejected_active_count=len(rejected.active))
        print('ROLE_OWNER_EVIDENCE=' + json.dumps(evidence, ensure_ascii=False), flush=True)
        self.assertIsNone(rejected.team)
        self.assertIs(self.registry.peers[owner.team.lease.token].connection, owner.connection)
        self.assertEqual(outbox.read_bytes(), pending)
        self.assertTrue(evidence['pending'])
        self.assertEqual(evidence['rejected_active_count'], 0)
        self.assertEqual(observations, [])
        lease=owner.team.lease
        self.fixture.fixture.select(owner, self.fixture.role)
        self.assertIs(owner.team.lease, lease)
        self.assertEqual(self.registry._activations, {})
        return evidence

    def test_duplicate_aligned_selection_preserves_pending_and_owner(self):
        evidence = self._duplicate_selection(mismatched_powers=False)
        self.assertFalse(evidence['file_changed'])
        self.assertIsNone(evidence['owner_current_error'])

    def test_duplicate_selection_must_not_align_or_stale_online_owner(self):
        evidence = self._duplicate_selection(mismatched_powers=True)
        self.assertEqual(evidence['after_sha256'], evidence['before_sha256'],
                         '第二socket在TeamRejected前执行了align_powers写盘')
        self.assertIsNone(evidence['owner_current_error'])

    def test_two_first_activations_must_not_write_before_actor_is_owned(self):
        seed = self.fixture.store
        draft = deepcopy(seed.state)
        draft.powers[0] = (1, 1)
        seed._commit(draft)
        self._pending(seed)
        labels = ('first', 'second')
        sessions = {}
        first_aligning, release = Event(), Event()
        finished = {label: Event() for label in labels}
        entered, outcomes, writes, cleanup_errors = {}, {}, [], []
        align, commit = progression_state.align_powers, PurchaseStore._commit

        def ordered_alignment(mall, profile, emit):
            label = current_thread().name.removeprefix('role-owner-')
            session=sessions[label]
            entered[label] = dict(actor_owned=seed.actor in self.registry.actors,
                                  reserved=self.registry._activations.get(seed.actor)==(
                                      session.connection,session.session_nonce,get_ident()),
                                  recovery_enabled=mall.store._duel_recovery_enabled,
                                  digest=mall.store.persisted_sha256)
            self.assertEqual(label, 'first', '第二激活不得进入初始化')
            first_aligning.set()
            if not finished['second'].wait(10):
                raise AssertionError('第二激活未立即拒绝正在激活的角色')
            return align(mall, profile, emit)

        def observe_commit(store, proposed, **kwargs):
            if store.path != seed.path:
                return commit(store, proposed, **kwargs)
            before = store.path.read_bytes()
            with self.registry.lock:
                token = self.registry.actors.get(store.actor)
                registered = token is not None and (
                    self.registry.peers[token].lease.owner_thread == get_ident())
                session=sessions[current_thread().name.removeprefix('role-owner-')]
                reserved=self.registry._activations.get(store.actor)==(
                    session.connection,session.session_nonce,get_ident())
            row = dict(thread=current_thread().name, owned=registered or reserved,
                       registered=registered, reserved=reserved,
                       recovery_enabled=store._duel_recovery_enabled)
            try:
                return commit(store, proposed, **kwargs)
            except Exception as error:
                row['error'] = type(error).__name__
                raise
            finally:
                row['file_changed'] = store.path.read_bytes() != before
                writes.append(row)

        def select(label):
            try:
                session = sessions[label] = self._session()
                self.fixture.fixture.select(session, self.fixture.role)
                store = session.active[2].store
                outcomes[label] = dict(result='selected',
                                       wins=store.state.achievements['counters']['8'])
            except Exception as error:
                outcomes[label] = dict(result=type(error).__name__, message=str(error), frames=[
                    f'{Path(frame.filename).name}:{frame.lineno}:{frame.name}'
                    for frame in traceback.extract_tb(error.__traceback__)])
            finally:
                finished[label].set()
                release.wait(15)
                if label in sessions:
                    try:
                        sessions[label].close()
                    except Exception as error:
                        cleanup_errors.append((label, type(error).__name__, str(error)))

        workers = [Thread(target=select, args=(label,), name='role-owner-' + label,
                          daemon=True) for label in labels]
        try:
            with patch.object(progression_state, 'align_powers', ordered_alignment), \
                    patch.object(PurchaseStore, '_commit', observe_commit):
                workers[0].start()
                self.assertTrue(first_aligning.wait(20), '第一激活未到达实际对齐入口')
                workers[1].start()
                for event in finished.values():
                    self.assertTrue(event.wait(20), '受控首次激活未完成')
                evidence = dict(scenario='two_first_activations', entered=entered,
                                outcomes=outcomes, writes=writes,
                                queue_empty=not has_pending(seed.path.parent, seed.actor, seed.path.name))
                print('ROLE_OWNER_EVIDENCE=' + json.dumps(evidence, ensure_ascii=False), flush=True)
                self.assertFalse(entered['first']['actor_owned'])
                self.assertTrue(entered['first']['reserved'])
                self.assertNotIn('second', entered)
                self.assertEqual(outcomes['first']['result'], 'selected')
                self.assertEqual(outcomes['second']['result'], 'TeamRejected')
                self.assertEqual(outcomes['first']['wins'], 1)
                self.assertTrue(evidence['queue_empty'])
                self.assertEqual(self.registry._activations, {})
                self.assertEqual([row for row in writes if row['file_changed'] and not row['owned']], [],
                                 '初始化写盘缺少本线程的激活reservation或已注册owner')
        finally:
            release.set()
            for worker in workers:
                if worker.ident is not None:
                    worker.join(5)
            self.assertFalse(any(worker.is_alive() for worker in workers))
            self.assertEqual(cleanup_errors, [])


class RegistryActivationTests(unittest.TestCase):
    def setUp(self):
        self.registry=Registry()
        self.actor=0x1000000000073
        self.connections=[]
        for _ in range(2):
            connection,client=socket.socketpair()
            self.addCleanup(connection.close)
            self.addCleanup(client.close)
            self.connections.append(connection)
        self.member=dict(actor=self.actor,name='归属测试',map_id=10001,x=0,y=0,
                         hp=1,max_hp=1,mp=1,max_mp=1,career=5,level=150,gongli=1,zhanli=1)

    def test_reservation_blocks_direct_register_and_other_thread_but_not_other_actor(self):
        registry=self.registry
        owner,other=self.connections
        results=[]
        finished=Event()

        def competing_thread():
            try:
                with registry.lock:
                    results.append('registry_unlocked')
                with self.assertRaises(TeamRejected):
                    with registry.activation(self.actor,'nonce',owner):
                        self.fail('其他线程取得了本角色reservation')
                with self.assertRaises(TeamRejected):
                    registry.register(self.actor,'nonce',owner,self.member,scene='test')
                with registry.activation(self.actor+1,'other',other):
                    results.append('other_actor_allowed')
            except Exception as error:
                results.append(repr(error))
            finally:
                finished.set()

        with registry.activation(self.actor,'nonce',owner):
            with registry.activation(self.actor,'nonce',owner):
                pass
            self.assertIn(self.actor,registry._activations)
            with self.assertRaises(TeamRejected):
                registry.register(self.actor,'nonce',other,self.member,scene='test')
            with self.assertRaises(TeamRejected):
                registry.register(self.actor,'different',owner,self.member,scene='test')
            worker=Thread(target=competing_thread,daemon=True)
            worker.start()
            try:
                self.assertTrue(finished.wait(3),'reservation持有了Registry锁或阻塞了其他actor')
            finally:
                worker.join(1)
            self.assertEqual(results,['registry_unlocked','other_actor_allowed'])
        self.assertEqual(registry._activations,{})
        self.assertEqual(registry.actors,{})

    def test_exception_releases_reservation_and_existing_owner_can_reenter(self):
        registry=self.registry
        owner,other=self.connections
        with self.assertRaisesRegex(OSError,'activation failure'):
            with registry.activation(self.actor,'nonce',owner):
                raise OSError('activation failure')
        self.assertEqual(registry._activations,{})
        with registry.activation(self.actor,'nonce',owner):
            lease=registry.register(self.actor,'nonce',owner,self.member,scene='test')
        with registry.activation(self.actor,'nonce',owner):
            self.assertIs(registry.register(self.actor,'nonce',owner,self.member,scene='test'),lease)
        with self.assertRaises(TeamRejected):
            with registry.activation(self.actor,'nonce',other):
                self.fail('其他连接取得了已有owner的角色')
        with self.assertRaises(TeamRejected):
            with registry.activation(self.actor,'different',owner):
                self.fail('其他nonce取得了已有owner的角色')
        self.assertEqual(registry._activations,{})


if __name__ == '__main__':
    unittest.main()
