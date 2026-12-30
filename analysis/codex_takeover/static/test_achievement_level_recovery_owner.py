"""登录前等级恢复须尊重真实socket归属，并在Registry锁外写盘。"""
from copy import deepcopy
import json
from pathlib import Path
import socket
import sys
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(CORE), str(CORE / 'static'),
                str(CORE / 'static/mall'), str(CORE / 'static/identity')]

import actor_experience_rewards as rewards
import actor_experience_state
from achievement_duel_store import OUTBOX_FILE, has_pending
from career_session import create_career_handlers
from gm_online_level import xp_thresholds
from native_purchase_store import PurchaseStore
from native_raid_team import Registry, TeamRejected
from native_role_store import load_roles


class AchievementLevelRecoveryOwnerTests(unittest.TestCase):
    def setUp(self):
        from test_career_session_integration import CANDIDATE
        from test_mall_wardrobe_achievements import WardrobeAchievementTests

        self.fixture = WardrobeAchievementTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.candidate = CANDIDATE
        self.registry = Registry()

    def _session(self, *, login=True, select=False):
        session = create_career_handlers(
            self.candidate, lambda *args, **kwargs: None,
            team_registry=self.registry)[0]
        connection, client = socket.socketpair()
        self.addCleanup(connection.close)
        self.addCleanup(client.close)
        self.addCleanup(session.close)
        session.bind_connection(connection)
        if login:
            self.fixture.fixture.login(session)
        if select:
            self.fixture.fixture.select(session, self.fixture.role)
        return session

    def _pending(self, owner):
        self.fixture.loaded(owner)
        self.assertTrue(owner.scene_ready)
        store, role = owner.active[2].store, owner.role
        current = actor_experience_state.view(store.state, role)
        amount = xp_thresholds()[(role['career'], current['level'])] - current['current']
        proposed = deepcopy(store.state)
        actor_experience_state.credit(proposed, role, amount)
        token = '9' * 32 + '.' + 'a' * 64
        proposed.world_experience['history'][token] = amount
        with patch.object(rewards, 'save_roles', side_effect=OSError('角色文件写入中断')):
            with self.assertRaisesRegex(rewards.ExperienceDeliveryError, '角色文件写入中断'):
                owner.experience.commit(proposed, 'world', token)
        key = rewards.journal_key(store.actor, 'world', token)
        self.assertTrue(store.state.gm_history[key]['result']['_pending_role_write'])
        self.assertEqual(load_roles(store.path.parent / 'offline_roles.json')[0]['level'], role['level'])
        store.assert_current_save()
        return store, key

    def test_second_socket_login_and_select_preserve_online_pending(self):
        owner = self._session(select=True)
        store, key = self._pending(owner)
        lease = owner.team.lease
        loser = PurchaseStore(store.path.parent / 'level-owner-loser.json', store.actor + 1, {})
        loser._commit(deepcopy(loser.state), duel_victory=(
            '7' * 32, store.actor, 30, store.path.name))
        outbox = store.path.parent / OUTBOX_FILE
        paths = [store.path, store.path.parent / 'offline_roles.json', outbox]
        before = [path.read_bytes() for path in paths]
        second = self._session(login=False)
        with patch.object(rewards, 'recover_roles', wraps=rewards.recover_roles) as recover:
            self.fixture.fixture.login(second)
            self.assertEqual([path.read_bytes() for path in paths], before)
            store.assert_current_save()
            with self.assertRaisesRegex(TeamRejected, '同一角色已有在线连接'):
                self.fixture.fixture.select(second, self.fixture.role)
            self.assertEqual(recover.call_count, 0)
        self.assertEqual([path.read_bytes() for path in paths], before)
        store.assert_current_save()
        self.assertTrue(store.state.gm_history[key]['result']['_pending_role_write'])
        self.assertTrue(json.loads(store.path.read_text(encoding='utf-8'))['gm_history'][key]['result']['_pending_role_write'])
        self.assertTrue(has_pending(store.path.parent, store.actor, store.path.name))
        self.assertEqual(self.registry.actors[store.actor], lease.token)
        self.assertIsNone(second.team)
        self.assertEqual(second.active, [])
        self.assertEqual(self.registry._activations, {})
        previous = owner.role['level']
        receipts = deepcopy(store.state.world_experience['history'])
        counters = dict(store.state.achievements['counters'])
        packets = owner.experience.recover()
        self.assertTrue(packets)
        self.assertEqual(owner.role['level'], previous + 1)
        self.assertEqual(owner.profile['level'], previous + 1)
        self.assertEqual(store.state.actor_experience['level'], previous + 1)
        self.assertEqual(load_roles(paths[1])[0]['level'], previous + 1)
        self.assertFalse(store.state.gm_history[key]['result']['_pending_role_write'])
        self.assertFalse(owner.experience.pending)
        self.assertFalse(json.loads(store.path.read_text(encoding='utf-8'))['gm_history'][key]['result']['_pending_role_write'])
        self.assertFalse(has_pending(store.path.parent, store.actor, store.path.name))
        self.assertEqual({name: store.state.achievements['counters'].get(name, 0) - counters.get(name, 0)
                          for name in ('8', '5', '6', '254')},
                         {'8': 1, '5': 1, '6': 0, '254': 30})
        self.assertEqual(store.state.world_experience['history'], receipts)
        store.assert_current_save()
        settled = [path.read_bytes() for path in paths]
        self.assertEqual(owner.experience.recover(), [])
        store.recover_duel_victories()
        self.assertEqual([path.read_bytes() for path in paths], settled)
        self.assertEqual(store.state.world_experience['history'], receipts)
        store.assert_current_save()
        self.assertEqual(self.registry.actors[store.actor], lease.token)
        print('LEVEL_OWNER_EVIDENCE=' + json.dumps(dict(
            entry='login_then_select', online_pending_unchanged=True,
            owner_current=True, lease_unchanged=True, duel_queue_unchanged_before_recovery=True,
            recovered_level=owner.role['level'], pending=False, duel_victory_count=1,
            repeated_recovery_unchanged=True)), flush=True)

    def test_offline_pending_recovers_with_reservation_outside_registry_lock(self):
        owner = self._session(select=True)
        store, key = self._pending(owner)
        previous = owner.role['level']
        owner.close()
        self.assertNotIn(store.actor, self.registry.actors)
        second = self._session(login=False)
        observed = []
        save = rewards.save_roles
        commit = PurchaseStore._commit

        def assert_reserved(operation):
            self.assertFalse(self.registry.lock._is_owned())
            reservation = self.registry._activations[store.actor]
            self.assertIs(reservation[0], second.connection)
            self.assertEqual(reservation[1], second.session_nonce)
            observed.append(operation)

        def save_roles(path, roles):
            assert_reserved('save_roles')
            return save(path, roles)

        def commit_store(candidate, proposed, **kwargs):
            self.assertIsNot(candidate, store)
            assert_reserved('_commit')
            return commit(candidate, proposed, **kwargs)

        with patch.object(rewards, 'save_roles', save_roles), patch.object(PurchaseStore, '_commit', commit_store):
            self.fixture.fixture.login(second)
        self.assertEqual(observed, ['save_roles', '_commit'])
        self.assertFalse(json.loads(store.path.read_text(encoding='utf-8'))['gm_history'][key]['result']['_pending_role_write'])
        role = next(r for r in second.roles.roles if r['actor_id'] == store.actor)
        self.assertEqual(role['level'], previous + 1)
        self.assertEqual(load_roles(store.path.parent / 'offline_roles.json')[0]['level'], previous + 1)
        self.assertEqual(self.registry._activations, {})
        print('LEVEL_OWNER_EVIDENCE=' + json.dumps(dict(
            entry='offline_login', previous_level=previous, level=role['level'],
            pending=False, writes=observed, registry_lock_held=False)), flush=True)

    def test_conflicting_reservation_skips_only_that_actor(self):
        session, other = self._session(), self._session()
        role = self.fixture.role
        extra = dict(role, actor_id=role['actor_id'] + 1, name='恢复检查')
        recover = rewards.recover_roles
        called = []

        def observe(root, roles, policies):
            self.assertFalse(self.registry.lock._is_owned())
            called.extend(r['actor_id'] for r in roles)
            return recover(root, roles, policies)

        with self.registry.activation(role['actor_id'], other.session_nonce, other.connection):
            reservation = dict(self.registry._activations)
            with patch.object(rewards, 'recover_roles', observe):
                session.recover_role_levels([role, extra])
            self.assertEqual(called, [extra['actor_id']])
            self.assertEqual(self.registry._activations, reservation)
        self.assertEqual(self.registry._activations, {})

    def test_internal_recovery_errors_propagate_and_release_reservation(self):
        session = self._session()
        role = self.fixture.role
        for error in (OSError('真实恢复写盘失败'), TeamRejected('恢复内部失败')):
            with self.subTest(error=type(error).__name__):
                def fail(root, roles, policies):
                    self.assertFalse(self.registry.lock._is_owned())
                    self.assertIn(role['actor_id'], self.registry._activations)
                    raise error
                with patch.object(rewards, 'recover_roles', fail):
                    with self.assertRaises(type(error)) as caught:
                        session.recover_role_levels([role])
                self.assertIs(caught.exception, error)
                self.assertEqual(self.registry._activations, {})

    def test_same_owner_nested_reservation_survives_recovery(self):
        session = self._session()
        role = self.fixture.role
        with self.registry.activation(role['actor_id'], session.session_nonce, session.connection):
            reservation = dict(self.registry._activations)
            session.recover_role_levels([role])
            self.assertEqual(self.registry._activations, reservation)
        self.assertEqual(self.registry._activations, {})

    def test_without_registry_keeps_original_batch_call(self):
        roles = [self.fixture.role, dict(self.fixture.role, actor_id=self.fixture.actor + 1)]
        with patch.object(rewards, 'recover_roles') as recover:
            self.fixture.session.recover_role_levels(roles)
        self.assertEqual(recover.call_count, 1)
        self.assertIs(recover.call_args.args[1], roles)


if __name__ == '__main__':
    unittest.main()
