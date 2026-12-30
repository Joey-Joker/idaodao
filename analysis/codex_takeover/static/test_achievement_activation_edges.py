"""eighth：真实 socket 的预约、注册、注销归属边界，不打开角色存档。"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from threading import Barrier, Event, get_ident
from unittest.mock import patch
import socket
import sys
import unittest

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE))

from native_raid_team import Registry, TeamRejected


class EighthActivationEdgeTests(unittest.TestCase):
    def setUp(self):
        self.registry = Registry()
        self.actor = (1 << 48) + 873
        self.connections = []
        for _ in range(3):
            server, client = socket.socketpair()
            self.addCleanup(server.close)
            self.addCleanup(client.close)
            self.connections.append(server)
        self.owner, self.other, self.spare = self.connections
        self.member = dict(actor=self.actor, name='预约边界', map_id=10001,
                           x=0, y=0, hp=1, max_hp=1, mp=1, max_mp=1,
                           career=5, level=150, gongli=1, zhanli=1)
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix='eighth-activation')
        self.addCleanup(self.worker.shutdown, wait=True)

    def register(self, *, actor=None, connection=None, nonce='eighth-owner'):
        actor = self.actor if actor is None else actor
        connection = self.owner if connection is None else connection
        return self.registry.register(actor, nonce, connection, dict(self.member, actor=actor),
                                      scene='eighth-activation', ready=True)

    def assert_foreign_rejected(self):
        def contend():
            with self.assertRaises(TeamRejected):
                with self.registry.activation(self.actor, 'eighth-owner', self.owner):
                    self.fail('其他线程取得了本角色预约')
            with self.assertRaises(TeamRejected):
                self.register()

        self.worker.submit(contend).result(timeout=3)

    def test_eighth_nested_exception_keeps_outer_and_other_actor_reservations(self):
        registry = self.registry
        with registry.activation(self.actor + 1, 'eighth-other', self.other):
            other_reservation = registry._activations[self.actor + 1]
            with registry.activation(self.actor, 'eighth-owner', self.owner):
                outer = registry._activations[self.actor]
                for failure in (OSError('eighth-inner'), SystemExit('eighth-inner')):
                    with self.subTest(error=type(failure).__name__):
                        with self.assertRaises(type(failure)) as raised:
                            with registry.activation(self.actor, 'eighth-owner', self.owner):
                                raise failure
                        self.assertIs(raised.exception, failure)
                        self.assertIs(registry._activations[self.actor], outer)
                        self.assertIs(registry._activations[self.actor + 1], other_reservation)
                        self.assert_foreign_rejected()
                self.assertEqual(registry.actors, {})
                self.assertEqual(registry.peers, {})
            self.assertEqual(registry._activations, {self.actor + 1: other_reservation})
        self.assertEqual(registry._activations, {})

    def test_eighth_rejected_nested_identity_cannot_release_outer_reservation(self):
        registry = self.registry
        with registry.activation(self.actor, 'eighth-owner', self.owner):
            reservation = registry._activations[self.actor]
            for connection, nonce in ((self.other, 'eighth-owner'),
                                      (self.owner, 'eighth-different')):
                with self.subTest(nonce=nonce, same_connection=connection is self.owner):
                    with self.assertRaises(TeamRejected):
                        with registry.activation(self.actor, nonce, connection):
                            self.fail('不同连接或 nonce 取得了已有预约')
                    with self.assertRaises(TeamRejected):
                        self.register(connection=connection, nonce=nonce)
                    self.assertIs(registry._activations[self.actor], reservation)
            self.assert_foreign_rejected()
        self.assertEqual(registry._activations, {})

    def test_eighth_nested_register_unregister_preserves_outer_reservation(self):
        registry = self.registry
        with registry.activation(self.actor, 'eighth-owner', self.owner):
            reservation = registry._activations[self.actor]
            with registry.activation(self.actor, 'eighth-owner', self.owner):
                first = self.register()
                registry.unregister(first)
                self.assertIs(registry._activations[self.actor], reservation)
                self.assert_foreign_rejected()
                second = self.register()
                self.assertIsNot(first, second)
            self.assertIs(registry._activations[self.actor], reservation)
            self.assertIs(self.register(), second)
        self.assertEqual(registry._activations, {})
        self.assertEqual(registry.actors, {self.actor: second.token})
        self.assert_foreign_rejected()
        registry.unregister(second)
        self.assertEqual(registry.peers, {})

    def test_eighth_registered_owner_exception_preserves_lease_and_member(self):
        registry = self.registry
        lease = self.register()
        peer = registry.peers[lease.token]
        failure = OSError('eighth-registered')
        with self.assertRaises(OSError) as raised:
            with registry.activation(self.actor, 'eighth-owner', self.owner):
                with registry.activation(self.actor, 'eighth-owner', self.owner):
                    self.assertIs(self.register(), lease)
                self.assert_foreign_rejected()
                raise failure
        self.assertIs(raised.exception, failure)
        self.assertEqual(registry._activations, {})
        self.assertEqual(registry.actors, {self.actor: lease.token})
        self.assertIs(registry.peers[lease.token], peer)
        self.assertEqual(peer.member, self.member)
        self.assertFalse(peer.departing)
        self.assert_foreign_rejected()
        registry.unregister(lease)

    def test_eighth_failed_activation_releases_only_its_actor_for_next_owner(self):
        registry = self.registry
        with registry.activation(self.actor + 1, 'eighth-other', self.other):
            other_reservation = registry._activations[self.actor + 1]
            with self.assertRaisesRegex(SystemExit, 'eighth-abort'):
                with registry.activation(self.actor, 'eighth-owner', self.owner):
                    raise SystemExit('eighth-abort')
            self.assertEqual(registry._activations, {self.actor + 1: other_reservation})
            lease = self.worker.submit(self.register, connection=self.spare).result(timeout=3)
            self.assertNotEqual(lease.owner_thread, get_ident())
            self.worker.submit(registry.unregister, lease).result(timeout=3)
            self.assertIs(registry._activations[self.actor + 1], other_reservation)
        self.assertEqual(registry.actors, {})

    def test_eighth_recovery_reservation_rejects_register_already_validating(self):
        registry = self.registry
        validated, resume = Event(), Event()
        original = registry._member

        def paused_member(actor, member):
            snapshot = original(actor, member)
            validated.set()
            if not resume.wait(3):
                raise AssertionError('eighth-register 验证等待未释放')
            return snapshot

        with patch.object(registry, '_member', side_effect=paused_member):
            pending = self.worker.submit(self.register, connection=self.other)
            try:
                self.assertTrue(validated.wait(3), 'eighth-register 未进入成员验证')
                with registry.activation(self.actor, 'eighth-owner', self.owner):
                    reservation = registry._activations[self.actor]
                    resume.set()
                    with self.assertRaisesRegex(TeamRejected, '正在由其他连接激活'):
                        pending.result(timeout=3)
                    self.assertIs(registry._activations[self.actor], reservation)
                    self.assertEqual(registry.actors, {})
                    self.assertEqual(registry.peers, {})
            finally:
                resume.set()
        lease = self.worker.submit(self.register, connection=self.other).result(timeout=3)
        self.worker.submit(registry.unregister, lease).result(timeout=3)
        self.assertEqual(registry._activations, {})

    def test_eighth_registered_owner_blocks_recovery_on_same_connection_other_thread(self):
        registry = self.registry
        lease = self.worker.submit(self.register).result(timeout=3)
        with self.assertRaisesRegex(TeamRejected, '已有在线连接'):
            with registry.activation(self.actor, 'eighth-owner', self.owner):
                self.fail('恢复线程取得了已注册 socket 线程的角色')
        with self.assertRaisesRegex(TeamRejected, '已有在线连接'):
            self.register()
        self.assertEqual(registry._activations, {})
        self.assertEqual(registry.actors, {self.actor: lease.token})
        self.assertIs(self.worker.submit(self.register).result(timeout=3), lease)
        self.worker.submit(registry.unregister, lease).result(timeout=3)

    def test_eighth_simultaneous_recovery_and_direct_register_have_one_owner(self):
        registry = self.registry
        with ThreadPoolExecutor(max_workers=2, thread_name_prefix='eighth-race') as pool:
            for iteration in range(12):
                with self.subTest(iteration=iteration):
                    start = Barrier(2, timeout=3)
                    attempted = [Event(), Event()]

                    def recover():
                        start.wait()
                        try:
                            with registry.activation(self.actor, 'eighth-owner', self.owner):
                                attempted[0].set()
                                self.assertTrue(attempted[1].wait(3))
                                lease = self.register()
                                self.assertEqual(registry.actors, {self.actor: lease.token})
                                self.assertEqual(len(registry.peers), 1)
                                registry.unregister(lease)
                                return 'recovery'
                        except TeamRejected:
                            return 'rejected'
                        finally:
                            attempted[0].set()

                    def direct():
                        start.wait()
                        try:
                            lease = self.register(connection=self.other)
                        except TeamRejected:
                            return 'rejected'
                        else:
                            attempted[1].set()
                            try:
                                self.assertTrue(attempted[0].wait(3))
                                self.assertEqual(registry.actors, {self.actor: lease.token})
                                self.assertEqual(len(registry.peers), 1)
                            finally:
                                registry.unregister(lease)
                            return 'direct'
                        finally:
                            attempted[1].set()

                    recovery, registration = pool.submit(recover), pool.submit(direct)
                    outcomes = [recovery.result(timeout=5), registration.result(timeout=5)]
                    self.assertEqual(outcomes.count('rejected'), 1, outcomes)
                    self.assertEqual(registry._activations, {})
                    self.assertEqual(registry.actors, {})
                    self.assertEqual(registry.peers, {})

    def test_eighth_stale_unregister_preserves_replacement_and_reservations(self):
        registry = self.registry
        stale = self.register()
        registry.unregister(stale)
        with registry.activation(self.actor + 1, 'eighth-spare', self.spare):
            with registry.activation(self.actor, 'eighth-owner', self.other):
                replacement = self.register(connection=self.other)
                peer = registry.peers[replacement.token]
                reservations = dict(registry._activations)
                registry.unregister(stale)
                registry.unregister(stale)
                self.assertEqual(registry._activations, reservations)
                self.assertEqual(registry.actors, {self.actor: replacement.token})
                self.assertIs(registry.peers[replacement.token], peer)
                registry.unregister(replacement)
                self.assertEqual(registry._activations, reservations)
            self.assertEqual(set(registry._activations), {self.actor + 1})
        self.assertEqual(registry.peers, {})

    def test_eighth_copied_lease_cannot_unregister_owner_or_release_reservation(self):
        registry = self.registry
        lease = self.register()
        peer = registry.peers[lease.token]
        with registry.activation(self.actor, 'eighth-owner', self.owner):
            reservation = registry._activations[self.actor]
            with self.assertRaisesRegex(TeamRejected, '凭据已失效'):
                registry.unregister(replace(lease))
            self.assertIs(registry._activations[self.actor], reservation)
            self.assertIs(registry.peers[lease.token], peer)
            self.assertEqual(registry.actors, {self.actor: lease.token})
            self.assertFalse(peer.departing)
        registry.unregister(lease)

    def test_eighth_foreign_unregister_cannot_remove_owner_or_reservation(self):
        registry = self.registry
        lease = self.register()
        peer = registry.peers[lease.token]
        with registry.activation(self.actor, 'eighth-owner', self.owner):
            reservation = registry._activations[self.actor]
            with self.assertRaisesRegex(TeamRejected, '所属socket线程'):
                self.worker.submit(registry.unregister, lease).result(timeout=3)
            self.assertIs(registry._activations[self.actor], reservation)
            self.assertEqual(registry.actors, {self.actor: lease.token})
            self.assertIs(registry.peers[lease.token], peer)
            self.assertFalse(peer.departing)
        registry.unregister(lease)

    def test_eighth_invalid_register_preserves_reservation_until_valid_registration(self):
        registry = self.registry
        with registry.activation(self.actor, 'eighth-owner', self.owner):
            reservation = registry._activations[self.actor]
            for changes in (dict(nonce=''), dict(scene=''), dict(ready=1),
                            dict(member=dict(self.member, actor=self.actor + 1)),
                            dict(connection=object())):
                with self.subTest(changed=next(iter(changes))):
                    arguments = dict(actor=self.actor, nonce='eighth-owner', connection=self.owner,
                                     member=self.member, scene='eighth-activation', ready=True)
                    arguments.update(changes)
                    with self.assertRaises(TeamRejected):
                        registry.register(**arguments)
                    self.assertIs(registry._activations[self.actor], reservation)
                    self.assertEqual(registry.actors, {})
                    self.assertEqual(registry.peers, {})
            lease = self.register()
            registry.unregister(lease)
            self.assertIs(registry._activations[self.actor], reservation)
        self.assertEqual(registry._activations, {})

    def test_eighth_closed_socket_failure_releases_only_own_reservation(self):
        registry = self.registry
        with registry.activation(self.actor + 1, 'eighth-other', self.other):
            other_reservation = registry._activations[self.actor + 1]
            with self.assertRaises(OSError):
                with registry.activation(self.actor, 'eighth-owner', self.owner):
                    self.owner.close()
                    self.register()
            self.assertEqual(registry._activations, {self.actor + 1: other_reservation})
            self.assertEqual(registry.actors, {})
            self.assertEqual(registry.peers, {})
            lease = self.register(connection=self.spare)
            registry.unregister(lease)
        self.assertEqual(registry._activations, {})

    def test_eighth_depart_failure_preserves_owner_and_all_open_reservations(self):
        registry = self.registry
        for name, error_type in (('interaction_invites', OSError),
                                 ('tongxin_ceremony', SystemExit)):
            with self.subTest(stage=name, error=error_type.__name__):
                lease = self.register()
                peer = registry.peers[lease.token]
                failure = error_type('eighth-depart:' + name)
                with registry.activation(self.actor + 1, 'eighth-other', self.other):
                    with registry.activation(self.actor, 'eighth-owner', self.owner):
                        reservations = dict(registry._activations)
                        with patch.object(getattr(registry, name), 'depart', side_effect=failure):
                            with self.assertRaises(error_type) as raised:
                                registry.unregister(lease)
                        self.assertIs(raised.exception, failure)
                        self.assertEqual(registry._activations, reservations)
                        self.assertEqual(registry.actors, {self.actor: lease.token})
                        self.assertIs(registry.peers[lease.token], peer)
                        self.assertFalse(peer.departing)
                        self.assertTrue(peer.ready)
                        self.assert_foreign_rejected()
                        registry.unregister(lease)
                        self.assertEqual(registry._activations, reservations)
                        self.assert_foreign_rejected()
                self.assertEqual(registry._activations, {})
                self.assertEqual(registry.peers, {})

    def test_eighth_post_removal_failure_unwinds_only_own_reservation(self):
        registry = self.registry
        lease = self.register()
        peer = registry.peers[lease.token]
        failure = OSError('eighth-after-removal')
        with registry.activation(self.actor + 1, 'eighth-other', self.other):
            other_reservation = registry._activations[self.actor + 1]
            with self.assertRaises(OSError) as raised:
                with registry.activation(self.actor, 'eighth-owner', self.owner):
                    with patch.object(registry.tongxin_prepare, 'expire', side_effect=failure):
                        registry.unregister(lease)
            self.assertIs(raised.exception, failure)
            self.assertFalse(peer.departing)
            self.assertEqual(registry._activations, {self.actor + 1: other_reservation})
            self.assertEqual(registry.actors, {})
            self.assertEqual(registry.peers, {})
            replacement = self.worker.submit(self.register, connection=self.spare).result(timeout=3)
            registry.unregister(lease)
            self.assertEqual(registry.actors, {self.actor: replacement.token})
            self.worker.submit(registry.unregister, replacement).result(timeout=3)
            self.assertIs(registry._activations[self.actor + 1], other_reservation)
        self.assertEqual(registry._activations, {})

    def test_eighth_other_actor_register_unregister_does_not_touch_reservation(self):
        registry = self.registry
        with registry.activation(self.actor, 'eighth-owner', self.owner):
            reservation = registry._activations[self.actor]
            lease = self.worker.submit(self.register, actor=self.actor + 1,
                                       connection=self.other).result(timeout=3)
            self.assertEqual(registry._activations, {self.actor: reservation})
            self.assertEqual(registry.actors, {self.actor + 1: lease.token})
            self.worker.submit(registry.unregister, lease).result(timeout=3)
            self.assertIs(registry._activations[self.actor], reservation)
            self.assert_foreign_rejected()
        self.assertEqual(registry.peers, {})
        self.assertEqual(registry.actors, {})
        self.assertEqual(registry._activations, {})


if __name__ == '__main__':
    unittest.main()
