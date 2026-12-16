import copy
import socket
import struct
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

import test_remaining_companions as previous
from test_partner_protocol import decode, OUTPUT
import native_partner_growth as growth
from native_partner_summons import PartnerSummons
from native_local_server import LocalServer
from npc_protocol import NPC_ENTER_DECODER, build_npc_position_sync


class PartnerDeliveryTests(unittest.TestCase):
    services = previous.RemainingCompanionsTests.services

    def setUp(self):
        previous.RemainingCompanionsTests.setUp(self)
        self.store, _, self.service = self.services()
        self.service.unlock(1)
        self.service.set_infight(1)
        draft = copy.deepcopy(self.store.state)
        draft.powers[0] = (100, 100)
        self.store._commit(draft)
        self.connection, self.receiver = self.sockets()
        self.c = SimpleNamespace(scene_ready=True, partners=self.service, role=self.role,
            npcs=SimpleNamespace(map_id=10012, scene=5213), active=(None, None, self.service.mall),
            session_nonce='delivery', instance_id=2**63 + 17, connection=self.connection)
        self.sample = dict(position=(1000, 1000, 100, 0))
        self.terrain = SimpleNamespace(player_sample=lambda *args: self.sample)
        self.summons = PartnerSummons(self.c, self.terrain,
            lambda *a, **kw: self.events.append((a, kw)), clock=lambda: self.now)
        self.c.send_owned_response = self.summons.send
        self.c.response_sent = Mock()

    def sockets(self):
        a, b = socket.socketpair()
        self.addCleanup(a.close)
        self.addCleanup(b.close)
        b.settimeout(0.05)
        return a, b

    def send(self, packet):
        LocalServer._send_response(None, self.c.connection, packet, self.c)

    def receive(self):
        def read(size):
            data = bytearray()
            while len(data) < size:
                block = self.receiver.recv(size - len(data))
                self.assertTrue(block)
                data.extend(block)
            return bytes(data)
        return read(struct.unpack('<I', read(4))[0])

    def silence(self):
        with self.assertRaises(socket.timeout):
            self.receiver.recv(1)

    def spawn(self):
        packet, = self.summons.poll()
        self.send(packet)
        self.assertEqual(self.receive(), packet)
        listed, = self.summons.poll()
        self.send(listed)
        self.assertEqual(self.receive(), self.service.initial())
        return self.summons.entity

    def test_spawn_commits_only_after_socket_write_and_original_decoder_accepts(self):
        packet, = self.summons.poll()
        entity = self.summons.entity
        self.assertFalse(entity['sent'])
        self.assertEqual(self.service.npc_rids, {})
        self.assertEqual(self.events, [])
        self.assertIs(self.summons.poll()[0], packet)
        self.c.response_sent(self.connection, packet)
        self.assertFalse(entity['sent'])
        self.send(packet)
        received = self.receive()
        self.assertEqual(received, packet)
        cpu, status, consumed = decode(NPC_ENTER_DECODER, received[12:])
        self.assertEqual((status, consumed), (0, len(received) - 12))
        self.assertEqual(cpu.read(OUTPUT + 0x132, 8), entity['actor'])
        self.assertEqual(cpu.read(OUTPUT + 0x53d6, 8), self.role['actor_id'])
        self.assertEqual(cpu.read(OUTPUT + 0x15a, 4), 20211003)
        self.assertTrue(entity['sent'])
        self.assertEqual(self.service.npc_rids, {1: entity['actor']})
        self.send(packet)
        self.silence()
        listed, = self.summons.poll()
        self.send(listed)
        received = self.receive()
        cpu, status, consumed = decode(0x3b9d970, received[8:])
        self.assertEqual((status, consumed), (0, len(received) - 8))
        self.assertEqual(cpu.read(OUTPUT + 8 + 2182, 8), entity['actor'])
        self.send(listed)
        self.silence()
        self.assertEqual(self.summons.poll(), [])

    def test_move_position_commits_only_after_delivery_and_waits_for_spawn_list(self):
        spawn, = self.summons.poll()
        self.send(spawn)
        self.receive()
        listed, = self.summons.poll()
        self.assertEqual(listed.kind, 'list')
        self.send(listed)
        self.receive()
        self.now += 1
        self.sample['position'] = (1401, 1000, 100, 2)
        move, = self.summons.poll()
        self.assertEqual(move.kind, 'move')
        self.assertEqual(self.summons.entity['position'], (1000, 1000, 100, 0))
        self.send(move)
        self.assertEqual(self.receive(), move)
        self.assertEqual(self.summons.entity['position'], self.sample['position'])
        self.send(move)
        self.silence()

    def test_pending_follow_move_is_canceled_when_sample_recovers_near_last_position(self):
        entity = self.spawn()
        self.now += 1
        self.sample['position'] = (1401, 1000, 100, 0)
        stale, = self.summons.poll()

        sample, self.sample = self.sample, None
        self.assertEqual(self.summons.poll(), [stale])
        self.sample = dict(position=(1200, 1000, 100, 0))
        self.send(stale)
        self.silence()
        self.assertEqual(entity['position'], (1000, 1000, 100, 0))
        self.assertEqual(self.summons.pending, [])
        self.sample = sample

    def test_pending_follow_move_is_updated_when_sample_recovers_farther_away(self):
        entity = self.spawn()
        self.now += 1
        self.sample['position'] = (1401, 1000, 100, 0)
        stale, = self.summons.poll()

        sample, self.sample = self.sample, None
        self.assertEqual(self.summons.poll(), [stale])
        self.sample = dict(position=(2100, 1000, 100, 0))
        self.send(stale)
        self.silence()
        updated, = self.summons.pending
        self.assertIsNot(updated, stale)
        self.assertEqual(updated, build_npc_position_sync(entity['actor'], 2100, 1000, 100, 0))

        self.send(updated)
        self.assertEqual(self.receive(), updated)
        self.assertEqual(entity['position'], (2100, 1000, 100, 0))
        self.sample = sample

    def test_clear_unsent_spawn_and_delivered_spawn_are_distinct(self):
        spawn, = self.summons.poll()
        self.assertEqual(self.summons.clear(), [])
        self.send(spawn)
        self.silence()
        entity = self.spawn()
        self.service.set_infight(0)
        leave, = self.summons.poll()
        self.assertEqual(leave.kind, 'leave')
        self.assertEqual(self.service.npc_rids, {})
        self.assertIs(self.summons.poll()[0], leave)
        self.send(leave)
        self.assertEqual(self.receive(), leave)
        listed, = self.summons.poll()
        self.assertIsNone(listed.entity)
        self.send(listed)
        self.assertEqual(self.receive(), self.service.initial())
        self.assertNotIn(entity['actor'], self.service.npc_rids.values())
        self.assertEqual(self.summons.poll(), [])

    def test_rebuild_orders_leave_before_spawn_and_suppresses_stale_move(self):
        old = self.spawn()
        self.now += 1
        self.sample['position'] = (1500, 1000, 100, 0)
        move, = self.summons.poll()
        draft = copy.deepcopy(self.store.state)
        draft.partners['owned']['1']['level'] += 1
        self.store._commit(draft)
        leave, spawn = self.summons.poll()
        self.send(move)
        self.send(spawn)
        self.silence()
        self.send(leave)
        self.assertEqual(self.receive(), leave)
        self.send(leave)
        self.silence()
        self.send(spawn)
        self.assertEqual(self.receive(), spawn)
        listed, = self.summons.poll()
        self.send(listed)
        self.assertEqual(self.receive(), self.service.initial())
        self.assertNotEqual(old['actor'], self.service.npc_rids[1])

    def test_queued_packets_cancel_on_map_instance_role_nonce_and_connection_change(self):
        for field in ('map', 'instance', 'role', 'nonce', 'connection'):
            for kind in ('spawn', 'move', 'leave', 'list'):
                with self.subTest(field=field, kind=kind):
                    self.summons.reset()
                    if kind == 'spawn':
                        packet, = self.summons.poll()
                    else:
                        self.spawn()
                        if kind == 'move':
                            self.now += 1
                            p = self.sample['position']
                            self.sample['position'] = (p[0] + 500, p[1], p[2], p[3])
                            packet, = self.summons.poll()
                        else:
                            packet, = self.summons.clear()
                            if kind == 'list':
                                self.send(packet)
                                self.receive()
                                packet, = self.summons.pending
                    if field == 'map':
                        self.c.npcs.map_id += 1
                    elif field == 'instance':
                        self.c.instance_id += 1
                    elif field == 'role':
                        self.c.role = dict(self.c.role, actor_id=self.c.role['actor_id'] + 1)
                    elif field == 'nonce':
                        self.c.session_nonce += 'x'
                    else:
                        self.c.connection, self.receiver = self.sockets()
                    self.send(packet)
                    self.silence()
                    self.assertEqual(self.service.npc_rids, {})

    def test_explicit_reset_cancels_queue_even_when_scene_identity_is_reused(self):
        old = self.spawn()
        leave, = self.summons.clear()
        self.summons.reset()
        self.send(leave)
        self.silence()
        new = self.spawn()
        self.assertNotEqual(old['actor'], new['actor'])

    def test_recovery_carries_across_scenes_only_for_the_downed_partners_owner(self):
        old = self.spawn()
        self.summons.receive_hit(old, (0, old['hp'][1]))
        owner = self.c.role
        self.c.npcs.scene += 1
        self.assertEqual(self.summons.poll(), [])

        self.c.role = dict(owner, actor_id=owner['actor_id'] + 1)
        other, = self.summons.poll()
        self.assertEqual(other.kind, 'spawn')
        self.assertEqual(other.entity['scope'][1], self.c.role['actor_id'])
        self.now += 10
        self.summons.receive_hit(other.entity, (0, other.entity['hp'][1]))

        self.c.role = owner
        self.assertEqual(self.summons.poll(), [])
        self.c.role = dict(owner, actor_id=owner['actor_id'] + 1)
        self.assertEqual(self.summons.poll(), [])
        self.now += 20
        self.c.role = owner
        own, = self.summons.poll()
        self.assertEqual(own.kind, 'spawn')
        self.assertNotEqual(own.entity['actor'], old['actor'])
        self.c.role = dict(owner, actor_id=owner['actor_id'] + 1)
        self.assertEqual(self.summons.poll(), [])
        self.now += 10
        recovered, = self.summons.poll()
        self.assertEqual(recovered.kind, 'spawn')

    def test_send_checks_death_travel_and_progression_without_intervening_poll(self):
        for cause in ('death', 'travel', 'level', 'infight'):
            with self.subTest(cause=cause):
                before = copy.deepcopy(self.store.state)
                spawn, = self.summons.poll()
                draft = copy.deepcopy(before)
                if cause == 'death':
                    draft.powers[0] = (0, 100)
                elif cause == 'travel':
                    # 发送边界直接读取当前运行态；不构造无关的完整传送事务。
                    draft.travel['pending'] = {'to': 'next scene'}
                elif cause == 'level':
                    draft.partners['owned']['1']['level'] += 1
                else:
                    draft.partners['infight'] = 0
                self.store.state = draft
                self.send(spawn)
                self.silence()
                self.assertEqual(self.service.npc_rids, {})
                self.assertEqual(self.summons.pending, [])
                self.store.state = before

    def test_wrong_socket_foreign_packet_and_revoked_terrain_do_not_send(self):
        packet, = self.summons.poll()
        other, receiver = self.sockets()
        self.assertTrue(self.summons.send(other, packet))
        with self.assertRaises(socket.timeout):
            receiver.recv(1)
        foreign = PartnerSummons(self.c, self.terrain, lambda *a, **kw: None)
        self.assertTrue(foreign.send(self.connection, packet))
        self.sample = None
        self.send(packet)
        self.silence()
        self.assertEqual(self.service.npc_rids, {})
        self.sample = dict(position=(1000, 1000, 100, 0))
        self.send(packet)
        self.assertEqual(self.receive(), packet)
        ordinary = bytes(packet)
        self.assertFalse(self.summons.send(self.connection, ordinary))

    def test_pending_spawn_uses_sample_recovered_at_current_position(self):
        spawn, = self.summons.poll()
        sample, self.sample = self.sample, None
        self.send(spawn)
        self.silence()

        self.sample = dict(position=(2400, 1000, 100, 0))
        self.send(spawn)
        self.silence()
        updated, = self.summons.pending
        self.assertIsNot(updated, spawn)
        self.send(updated)
        self.assertEqual(self.receive(), updated)
        self.assertEqual(self.summons.entity['position'], (2400, 1000, 100, 0))
        listed, = self.summons.poll()
        self.send(listed)
        self.assertEqual(self.receive(), self.service.initial())
        self.sample = sample

    def test_sendall_failure_aborts_stream_and_reconnect_builds_a_fresh_entity(self):
        for kind in ('spawn', 'move', 'leave', 'list'):
            with self.subTest(kind=kind):
                self.summons.reset()
                failed = Mock()
                self.c.connection = failed
                spawn, = self.summons.poll()
                if kind == 'spawn':
                    packet = spawn
                else:
                    self.send(spawn)
                    packet, = self.summons.pending
                    if kind != 'list':
                        self.send(packet)
                        if kind == 'leave':
                            packet, = self.summons.clear()
                        else:
                            self.now += 1
                            p = self.sample['position']
                            self.sample['position'] = (p[0] + 500, p[1], p[2], p[3])
                            packet, = self.summons.poll()
                failed.sendall.side_effect = OSError('partial socket write')
                with self.assertRaisesRegex(OSError, 'partial socket write'):
                    self.send(packet)
                attempts = failed.sendall.call_count
                self.send(packet)
                self.assertEqual(self.summons.poll(), [])
                self.assertEqual(failed.sendall.call_count, attempts)
                self.assertEqual(self.service.npc_rids, {})
                self.assertIsNone(self.summons.entity)
                self.c.connection, self.receiver = self.sockets()
                self.spawn()

    def test_custom_attribute_projection_cannot_publish_an_unconfirmed_entity(self):
        self.service.project_record = lambda pid, progression: dict(
            growth.project_record(pid, progression), npc_rid=999)
        self.assertEqual(self.service._record(1, self.store.state.partners['owned']['1'])['npc_rid'], 0)
        entity = self.spawn()
        self.assertEqual(self.service._record(1, self.store.state.partners['owned']['1'])['npc_rid'], entity['actor'])


if __name__ == '__main__':
    unittest.main()
