"""羽林宫确认队列：真实Registry/本机socketpair夹具，不启动游戏或访问角色存档。"""
from dataclasses import FrozenInstanceError
import copy
import socket
import threading
import unittest

from native_raid_team import PeerLease, Registry, TeamRejected
from yulingong_team import CONFIRM_SECONDS, RESULT_SECONDS, Confirmations


A = (1 << 48) | 100


def member(actor):
    return dict(actor=actor, name='test' + str(actor & 0xffff), map_id=10004, instance=0,
                x=100, y=200, hp=1000, max_hp=1000, mp=100, max_mp=100,
                career=5, level=130, gongli=1000, zhanli=1000)


class YulingongTeamTests(unittest.TestCase):
    def setUp(self):
        self.now = 100.0
        self.registry = Registry(clock=lambda: self.now, wall_clock=lambda: 123)
        self.queue = Confirmations(self.registry)
        self.connections = []
        self.addCleanup(self.close_connections)
        self.leader = self.peer(A)
        self.team_id = self.registry.create(self.leader)
        self.other = self.join(self.leader, A + 1)
        self.leases = [self.leader, self.other]

    def close_connections(self):
        for connection in self.connections:
            connection.close()

    def peer(self, actor, nonce=None):
        server, client = socket.socketpair()
        self.connections.extend((server, client))
        return self.registry.register(actor, nonce or 'session:' + str(actor), server,
                                      member(actor), scene='main', ready=True)

    def join(self, leader, actor):
        lease = self.peer(actor)
        token = self.registry.invite(leader, actor)
        self.assertTrue(self.registry.answer(lease, token, True))
        return lease

    def nonce(self, lease):
        return self.registry.peers[lease.token].nonce

    def levels(self, values=None):
        values = values or [1] * len(self.leases)
        return dict(zip((lease.token for lease in self.leases), values, strict=True))

    def start(self, request_id='a' * 32, *, raw=b'actual-entry', levels=None):
        return self.queue.start(self.leader, request_id, raw,
                                self.levels() if levels is None else levels,
                                nonce=self.nonce(self.leader))

    def answer(self, lease, token, accepted=True):
        return self.queue.answer(lease, token, accepted, nonce=self.nonce(lease))

    def status(self, token):
        return self.queue.status(self.leader, token, nonce=self.nonce(self.leader))

    def ready(self, token):
        return self.queue.ready(self.leader, token, nonce=self.nonce(self.leader))

    def unanimous(self, token):
        for lease in self.leases:
            result = self.answer(lease, token)
        self.assertEqual(result['phase'], 'ready')
        return self.ready(token)

    def test_real_roster_requires_every_member_including_leader(self):
        original = self.registry.room_snapshot(self.team_id)
        peer_state = {key: (copy.deepcopy(peer.member), tuple(peer.outbox), peer.nonce, peer.team_id)
                      for key, peer in self.registry.peers.items()}
        first = self.start()
        token = first['token']
        self.assertEqual(first['members'], (A, A + 1))
        self.assertEqual(first['answers'], {})
        self.assertEqual(first['deadline'], self.now + CONFIRM_SECONDS)
        self.assertEqual(self.answer(self.other, token)['phase'], 'waiting')
        with self.assertRaises(TeamRejected):
            self.ready(token)
        self.assertEqual(self.answer(self.leader, token)['phase'], 'ready')
        ticket = self.ready(token)
        self.assertIs(ticket.leases[0], self.leader)
        self.assertIs(ticket.leases[1], self.other)
        self.assertEqual(ticket.nonces, tuple(self.nonce(lease) for lease in self.leases))
        self.assertEqual(ticket.revision, original['revision'])
        self.assertEqual(ticket.raw, b'actual-entry')
        self.assertEqual(self.ready(token), ticket)
        with self.assertRaises(FrozenInstanceError):
            ticket.revision = 0
        self.assertEqual(self.registry.room_snapshot(self.team_id), original)
        self.assertEqual({key: (peer.member, tuple(peer.outbox), peer.nonce, peer.team_id)
                          for key, peer in self.registry.peers.items()}, peer_state)

    def test_only_actual_leader_may_start_or_obtain_ready_ticket(self):
        with self.assertRaises(TeamRejected):
            self.queue.start(self.other, 'a' * 32, b'entry', self.levels(),
                             nonce=self.nonce(self.other))
        result = self.start()
        self.unanimous(result['token'])
        with self.assertRaises(TeamRejected):
            self.queue.ready(self.other, result['token'], nonce=self.nonce(self.other))

    def test_five_real_members_allowed_but_six_member_raid_rejected(self):
        for actor in range(A + 2, A + 5):
            self.leases.append(self.join(self.leader, actor))
        first = self.start()
        self.assertEqual(len(first['members']), 5)
        self.assertEqual(len(self.unanimous(first['token']).leases), 5)
        self.registry.change_type(self.leader, 2)
        self.leases.append(self.join(self.leader, A + 5))
        self.assertEqual(self.status(first['token'])['phase'], 'cancelled')
        with self.assertRaisesRegex(TeamRejected, '5'):
            self.start('b' * 32)

    def test_pairwise_difficulty_span_not_just_distance_from_leader(self):
        self.leases.append(self.join(self.leader, A + 2))
        with self.assertRaisesRegex(TeamRejected, '难度差'):
            self.start(levels=self.levels([3, 1, 5]))
        first = self.start(levels=self.levels([3, 1, 2]))
        self.assertEqual(first['difficulties'], {A: 3, A + 1: 1, A + 2: 2})
        self.assertEqual(self.registry.peers[self.leader.token].member['level'], 130)

    def test_difficulty_reports_bind_actual_leases_and_reject_character_level(self):
        invalid = [None, {}, {A: 1, A + 1: 1},
                   {self.leader.token: 1, 'stale-session': 1}]
        for value in (True, 0, 12, 130, '1', None):
            invalid.append({self.leader.token: value, self.other.token: 1})
        for levels in invalid:
            with self.subTest(levels=levels), self.assertRaises(ValueError):
                self.queue.start(self.leader, 'a' * 32, b'entry', levels,
                                 nonce=self.nonce(self.leader))
        self.assertEqual(self.start()['phase'], 'waiting')

    def test_same_request_replays_without_extending_deadline_or_creating_records(self):
        first = self.start()
        self.now += 10
        self.assertEqual(self.start(), first)
        for raw, levels in ((b'different-entry', self.levels()),
                            (b'actual-entry', self.levels([2, 2]))):
            with self.subTest(raw=raw, levels=levels), self.assertRaises(TeamRejected):
                self.start(raw=raw, levels=levels)
        with self.assertRaisesRegex(TeamRejected, '正在等待'):
            self.start('b' * 32)
        self.assertEqual(len(self.queue._records), 1)
        self.now = first['deadline']
        replay = self.start()
        self.assertEqual(replay['token'], first['token'])
        self.assertEqual((replay['phase'], replay['reason']), ('cancelled', 'timeout'))

    def test_same_answer_is_idempotent_and_refusal_cannot_be_reopened(self):
        token = self.start()['token']
        yes = self.answer(self.other, token)
        self.assertEqual(self.answer(self.other, token), yes)
        no = self.answer(self.other, token, False)
        self.assertEqual((no['phase'], no['reason']), ('cancelled', 'rejected'))
        self.assertEqual(self.answer(self.other, token, False), no)
        with self.assertRaises(TeamRejected):
            self.answer(self.other, token, True)
        with self.assertRaises(TeamRejected):
            self.ready(token)

    def test_any_member_can_withdraw_before_admission_even_after_unanimous(self):
        token = self.start()['token']
        self.unanimous(token)
        result = self.answer(self.leader, token, False)
        self.assertEqual(result['answers'][A], False)
        self.assertEqual(result['phase'], 'cancelled')
        with self.assertRaises(TeamRejected):
            self.ready(token)

    def test_exact_twenty_second_boundary_cancels_waiting_and_ready(self):
        token = self.start()['token']
        self.answer(self.other, token)
        self.now += CONFIRM_SECONDS - 0.001
        self.answer(self.leader, token)
        self.ready(token)
        self.now = 120.0
        self.assertEqual(self.status(token)['reason'], 'timeout')
        with self.assertRaises(TeamRejected):
            self.ready(token)
        second = self.start('b' * 32)
        self.now = second['deadline']
        with self.assertRaises(TeamRejected):
            self.answer(self.other, second['token'])
        self.assertEqual(self.status(second['token'])['answers'], {})

    def test_room_revision_change_cancels_even_when_same_members_remain(self):
        token = self.start()['token']
        self.unanimous(token)
        self.registry.change_type(self.leader, 2)
        result = self.status(token)
        self.assertEqual((result['phase'], result['reason']), ('cancelled', 'roster_changed'))
        self.assertEqual(result['members'], (A, A + 1))
        self.assertEqual(self.start('b' * 32)['phase'], 'waiting')

    def test_actual_member_leave_and_join_cancel_the_captured_roster(self):
        first = self.start()
        self.registry.leave(self.other)
        self.assertEqual(self.status(first['token'])['reason'], 'roster_changed')
        third = self.join(self.leader, A + 2)
        self.leases = [self.leader, third]
        second = self.start('b' * 32)
        self.leases.append(self.join(self.leader, A + 3))
        self.assertEqual(self.status(second['token'])['reason'], 'roster_changed')

    def test_nonce_drift_cancels_without_relying_on_room_revision(self):
        token = self.start()['token']
        self.unanimous(token)
        revision = self.registry.rooms[self.team_id].revision
        # 故障注入：正常重连会换lease；这里单独检验nonce护栏。
        with self.registry.lock:
            self.registry.peers[self.other.token].nonce = 'replacement-session'
        self.assertEqual(self.registry.rooms[self.team_id].revision, revision)
        self.assertEqual(self.status(token)['reason'], 'session_changed')
        with self.assertRaises(TeamRejected):
            self.ready(token)

    def test_connection_close_or_scene_not_ready_cancels(self):
        token = self.start()['token']
        self.registry.publish(self.other, member(self.other.actor), scene='main', ready=False)
        self.assertEqual(self.status(token)['reason'], 'not_ready')
        self.registry.publish(self.other, member(self.other.actor), scene='main', ready=True)
        second = self.start('b' * 32)
        self.registry.peers[self.other.token].connection.close()
        self.assertEqual(self.status(second['token'])['reason'], 'session_changed')

    def test_outsider_forged_lease_and_stale_caller_nonce_are_rejected(self):
        token = self.start()['token']
        outsider = self.peer(A + 2)
        forged = PeerLease(self.other.actor, self.other.token, self.other.owner_thread)
        self.assertEqual(forged, self.other)
        self.assertIsNot(forged, self.other)
        for lease in (outsider, forged):
            with self.subTest(lease=lease), self.assertRaises(TeamRejected):
                self.queue.answer(lease, token, True, nonce=self.nonce(lease))
        with self.assertRaises(TeamRejected):
            self.queue.answer(self.other, token, True, nonce='old-session')
        self.assertEqual(self.status(token)['answers'], {})

    def test_socket_owner_thread_is_enforced_without_changing_answers(self):
        token = self.start()['token']
        errors = []
        def foreign_owner():
            try:
                self.answer(self.other, token)
            except Exception as error:
                errors.append(error)
        worker = threading.Thread(target=foreign_owner)
        worker.start()
        worker.join(3)
        self.assertFalse(worker.is_alive())
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], TeamRejected)
        self.assertEqual(self.status(token)['answers'], {})

    def test_bounded_retention_rejects_full_queue_then_releases_both_indexes(self):
        self.queue = Confirmations(self.registry, capacity=2)
        first = self.start()
        self.answer(self.other, first['token'], False)
        second = self.start('b' * 32)
        self.answer(self.other, second['token'], False)
        with self.assertRaisesRegex(TeamRejected, '队列已满'):
            self.start('c' * 32)
        self.assertEqual(self.start()['phase'], 'cancelled')
        self.assertEqual(len(self.queue._records), 2)
        self.assertEqual(len(self.queue._requests), 2)
        self.now = first['deadline'] + RESULT_SECONDS
        self.queue.expire()
        self.assertEqual((len(self.queue._records), len(self.queue._requests)), (0, 0))
        self.assertEqual(self.start('c' * 32)['phase'], 'waiting')
        with self.assertRaises(TeamRejected):
            self.status(first['token'])

    def test_expire_reports_cancellation_once_and_views_are_detached(self):
        first = self.start()
        first['answers'][A] = True
        first['difficulties'][A] = 11
        self.assertEqual(self.status(first['token'])['answers'], {})
        self.assertEqual(self.status(first['token'])['difficulties'][A], 1)
        self.now = first['deadline']
        expired = self.queue.expire()
        self.assertEqual(len(expired), 1)
        self.assertEqual(expired[0]['reason'], 'timeout')
        self.assertEqual(self.queue.expire(), ())

    def test_reconnect_reuses_actor_but_not_old_lease_or_request_namespace(self):
        first = self.start()
        old_lease = self.leader
        self.registry.unregister(old_lease)
        self.queue.expire()
        self.leader = self.peer(A, nonce='fresh-session')
        self.registry.create(self.leader)
        self.leases = [self.leader]
        second = self.start()
        self.assertNotEqual(second['token'], first['token'])
        self.assertNotEqual(self.leader.token, old_lease.token)
        self.assertEqual(second['members'], (A,))
        self.assertEqual(second['phase'], 'waiting')
        self.assertEqual(self.answer(self.leader, second['token'])['phase'], 'ready')
        with self.assertRaises(TeamRejected):
            self.queue.status(old_lease, first['token'], nonce='session:' + str(A))

    def test_input_boundaries_reject_before_creating_confirmation(self):
        for request_id in ('', 'A' * 32, 'a' * 31, None):
            with self.subTest(request_id=request_id), self.assertRaises(ValueError):
                self.start(request_id)
        for raw in (b'', b'x' * 4097, 'entry', bytearray(b'entry')):
            with self.subTest(raw_type=type(raw)), self.assertRaises(ValueError):
                self.start(raw=raw)
        first = self.start()
        for accepted in (None, 0, 1, 'yes'):
            with self.subTest(accepted=accepted), self.assertRaises(ValueError):
                self.answer(self.other, first['token'], accepted)
        self.assertEqual(self.status(first['token'])['answers'], {})
        for capacity in (0, -1, True, 1.5):
            with self.subTest(capacity=capacity), self.assertRaises(ValueError):
                Confirmations(self.registry, capacity=capacity)


if __name__ == '__main__':
    unittest.main()
