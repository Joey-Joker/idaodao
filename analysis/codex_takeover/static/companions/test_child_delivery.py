import copy
import socket
import struct
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

import test_remaining_companions as previous
from test_partner_protocol import decode, OUTPUT
from child_protocol import LESSON_REQ, LESSON_RSP
import child_lessons
from native_local_server import LocalServer
from npc_protocol import NpcSpawn, NPC_ENTER_DECODER, build_npc_position_sync
import fashion_child_companion as child
from fashion_child_delivery import Delivery


class ChildDeliveryTests(unittest.TestCase):
    services = previous.RemainingCompanionsTests.services
    adopt = previous.RemainingCompanionsTests.adopt

    def setUp(self):
        previous.RemainingCompanionsTests.setUp(self)
        self.store, self.service, _ = self.services()
        self.adopt(self.service)
        draft = copy.deepcopy(self.store.state)
        draft.children['practice'] = 1
        draft.powers[0] = (100, 100)
        self.store._commit(draft)
        self.connection, self.receiver = self.sockets()
        self.c = SimpleNamespace(scene_ready=True, role=dict(self.role, name='师兄'),
            npcs=SimpleNamespace(map_id=10012, scene=5213), active=(None, None, self.service.mall),
            profile=dict(id=5, _role_gender=0, _literal_book_skills=[child.SPELL]),
            session_nonce='child-delivery', instance_id=2**63 + 17, connection=self.connection)
        self.sample = dict(position=(1000, 1000, 100, 0))
        self.m = SimpleNamespace(c=self.c, clock=lambda: self.now, child_companion=None,
            terrain=SimpleNamespace(player_sample=lambda *a: self.sample))
        self.m._scope = lambda: (self.c.role['actor_id'], self.c.npcs.map_id, self.c.npcs.scene,
                                self.c.instance_id) if self.c.scene_ready else None
        self.d = self.m.child_delivery = Delivery(self.m)
        self.c.send_owned_response = self.d.send
        self.c.response_sent = Mock()

    def sockets(self):
        a, b = socket.socketpair()
        self.addCleanup(a.close)
        self.addCleanup(b.close)
        b.settimeout(.01)
        return a, b

    def queue(self):
        self.d.bind()
        pupil = child._practice(self.store)
        npc = NpcSpawn((2 << 48) | 123, child.TEMPLATE, 1000, 1000, 100,
                       name=pupil['name'], hp=(700, 700), level=20, camp=14, nature=3)
        companion = child.Companion(self.m._scope(), pupil['rid'], npc.actor, npc, child._appearance(pupil))
        spawn = child.build_spawn(npc, pupil, self.role['actor_id'], 5, 0, '师兄')
        return self.d.set_target(companion, spawn)

    def send(self, packet):
        LocalServer._send_response(None, self.c.connection, packet, self.c)

    def receive(self):
        def read(size):
            result = bytearray()
            while len(result) < size:
                part = self.receiver.recv(size-len(result))
                self.assertTrue(part)
                result.extend(part)
            return bytes(result)
        return read(struct.unpack('<I', read(4))[0])

    def silence(self):
        with self.assertRaises(socket.timeout):
            self.receiver.recv(1)

    def flush(self, packets):
        for packet in packets:
            self.send(packet)
            self.assertEqual(self.receive(), packet)

    def test_spawn_then_owner_rid_commits_after_delivery_and_decodes_original(self):
        spawn, link = self.queue()
        self.assertIsNone(self.m.child_companion)
        self.send(link)
        self.silence()
        self.send(spawn)
        raw = self.receive()
        cpu, status, used = decode(NPC_ENTER_DECODER, raw[12:])
        self.assertEqual((status, used), (0, len(raw)-12))
        self.assertEqual(cpu.read(OUTPUT+0x53ee, 8), self.role['actor_id'])
        self.assertIsNone(self.m.child_companion)
        self.send(link)
        self.assertEqual(self.receive(), child.respawn(spawn.companion.actor))
        self.assertIs(self.m.child_companion, spawn.companion)
        for packet in (spawn, link):
            self.send(packet)
            self.silence()
        self.assertEqual(self.d.poll(), [])

    def test_follow_threshold_layer_throttle_and_committed_position(self):
        self.flush(self.queue())
        original = self.m.child_companion
        self.sample['position'] = (1300, 1000, 100, 0)
        self.now += .5
        self.assertEqual(self.d.poll(), [])
        self.sample['position'] = (1301, 1000, 100, 0)
        self.assertEqual(self.d.poll(), [])
        self.now += .5
        move, = self.d.poll()
        self.assertEqual(move, build_npc_position_sync(original.actor, 1301, 1000, 100, 0))
        self.assertIs(self.m.child_companion, original)
        self.assertIs(self.d.poll()[0], move)
        self.flush([move])
        self.assertEqual(self.m.child_companion.npc.x, 1301)
        self.sample['position'] = (1301, 1000, 100, 2)
        self.now += .5
        self.flush(self.d.poll())
        self.assertEqual(self.m.child_companion.npc.layer, 2)
        self.send(move)
        self.silence()

    def test_pending_follow_move_is_canceled_when_sample_recovers_near_last_position(self):
        self.flush(self.queue())
        original = self.m.child_companion
        self.now += .5
        self.sample['position'] = (1400, 1000, 100, 0)
        stale, = self.d.poll()

        sample, self.sample = self.sample, None
        self.send(stale)
        self.silence()
        self.assertIs(self.d.pending[0], stale)

        self.sample = dict(position=(1100, 1000, 100, 0))
        self.send(stale)
        self.silence()
        self.assertEqual(self.d.pending, [])
        self.assertIs(self.d.sent, original)
        self.assertIs(self.m.child_companion, original)
        self.sample = sample

    def test_pending_follow_move_is_updated_when_sample_recovers_farther_away(self):
        self.flush(self.queue())
        original = self.m.child_companion
        self.now += .5
        self.sample['position'] = (1400, 1000, 100, 0)
        stale, = self.d.poll()

        sample, self.sample = self.sample, None
        self.send(stale)
        self.silence()
        self.assertIs(self.d.pending[0], stale)

        self.sample = dict(position=(2100, 1000, 100, 0))
        self.send(stale)
        self.silence()
        updated, = self.d.pending
        self.assertIsNot(updated, stale)
        self.assertEqual(updated, build_npc_position_sync(original.actor, 2100, 1000, 100, 0))

        self.flush([updated])
        self.assertEqual(self.m.child_companion.npc.x, 2100)
        self.assertIs(self.d.sent, self.m.child_companion)
        self.sample = sample

    def test_cancel_unsent_and_clear_partially_or_fully_delivered(self):
        for count in range(3):
            with self.subTest(sent_packets=count):
                self.d.reset()
                queued = self.queue()
                self.flush(queued[:count])
                cleanup = child.clear(self.m)
                self.assertEqual([p.kind for p in cleanup], [[], ['leave'], ['leave', 'unlink']][count])
                self.assertIsNone(self.m.child_companion)
                self.assertEqual(child.clear(self.m), cleanup)
                for packet in queued:
                    self.send(packet)
                    self.silence()
                self.flush(cleanup)
                self.assertEqual(self.d.poll(), [])

    def test_committed_lesson_revokes_queued_or_visible_companion(self):
        for count, expected in enumerate(([], ['leave'], ['leave', 'unlink'])):
            with self.subTest(sent_packets=count):
                self.d.reset()
                queued = self.queue()
                self.flush(queued[:count])
                started = self.now
                raw = previous.request(LESSON_REQ, struct.pack('>7i', 1, *([22] * 6)), 80 + count)
                self.assertEqual(previous.result(self.service.handle_request(LESSON_REQ, raw), LESSON_RSP), 0)
                cleanup = self.d.poll()
                self.assertEqual([p.kind for p in cleanup], expected)
                self.assertIsNone(self.m.child_companion)
                for packet in queued[count:]:
                    self.send(packet)
                    self.silence()
                self.flush(cleanup)
                self.assertIsNone(self.d.sent)
                self.assertIsNone(self.d.registered)
                self.now = started + 1050
                pupil = child._practice(self.store)
                self.assertTrue(child_lessons.attending(pupil, int(self.store.wall_clock())))
                self.service.poll_lessons()
                self.assertEqual(self.store.state.children['children'][0]['growth'][1], count)
                self.now += 1
                self.assertFalse(child_lessons.attending(pupil, int(self.store.wall_clock())))
                self.assertTrue(self.service.poll_lessons())
                self.assertEqual(self.store.state.children['children'][0]['growth'][1], count + 1)
                self.assertEqual(self.d.poll(), [])

    def test_appearance_rebuild_uses_current_sample_and_cancels_old_move(self):
        self.flush(self.queue())
        self.now += 1
        self.sample['position'] = (1800, 1000, 100, 0)
        self.flush(self.d.poll())
        self.now += 1
        self.sample['position'] = (2200, 1000, 100, 0)
        stale, = self.d.poll()
        draft = copy.deepcopy(self.store.state)
        draft.children['children'][0]['name'] = '新名字'
        self.store._commit(draft)
        self.send(stale)
        self.silence()
        rebuilt = self.d.poll()
        self.assertEqual([p.kind for p in rebuilt], ['leave', 'spawn', 'link'])
        self.assertEqual(rebuilt[1].companion.npc.x, 1800)
        self.assertEqual(rebuilt[1].companion.npc.name, '新名字')
        self.assertIsNone(self.m.child_companion)
        self.send(rebuilt[0])
        self.assertEqual(self.receive(), rebuilt[0])
        self.send(rebuilt[1])
        self.silence()
        spawn, link = self.d.pending
        self.assertEqual(spawn.companion.npc.x, 2200)
        self.flush([spawn, link])
        self.assertEqual(self.m.child_companion.npc.name, '新名字')
        self.assertEqual(self.m.child_companion.npc.x, 2200)

    def test_pending_packets_cancel_on_scope_or_connection_change(self):
        for field in ('map', 'scene', 'instance', 'actor', 'nonce', 'connection', 'store', 'ready'):
            with self.subTest(field=field):
                self.d.reset()
                before = (self.c.npcs.map_id, self.c.npcs.scene, self.c.instance_id, self.c.role['actor_id'],
                          self.c.session_nonce, self.c.connection, self.c.active, self.c.scene_ready)
                stale = self.queue()
                if field == 'map': self.c.npcs.map_id += 1
                elif field == 'scene': self.c.npcs.scene += 1
                elif field == 'instance': self.c.instance_id += 1
                elif field == 'actor': self.c.role['actor_id'] += 1
                elif field == 'nonce': self.c.session_nonce += 'new'
                elif field == 'connection': self.c.connection = self.sockets()[0]
                elif field == 'store': self.c.active = (None, None, SimpleNamespace(store=object()))
                else: self.c.scene_ready = False
                for packet in stale:
                    self.send(packet)
                    self.silence()
                self.assertIsNone(self.m.child_companion)
                self.assertEqual(self.d.pending, [])
                (self.c.npcs.map_id, self.c.npcs.scene, self.c.instance_id, self.c.role['actor_id'],
                 self.c.session_nonce, self.c.connection, self.c.active, self.c.scene_ready) = before

    def test_death_practice_removal_or_travel_cancels_before_send(self):
        for field in ('death', 'practice', 'abandon', 'skill', 'travel'):
            with self.subTest(field=field):
                self.d.reset()
                saved = copy.deepcopy(self.store.state)
                self.flush(self.queue())
                self.now += 1
                self.sample['position'] = (2000, 1000, 100, 0)
                move, = self.d.poll()
                draft = copy.deepcopy(saved)
                if field == 'death': draft.powers[0] = (0, 100)
                elif field == 'practice': draft.children['practice'] = 0
                elif field == 'abandon': draft.children['children'] = []
                elif field == 'skill': self.c.profile['_literal_book_skills'] = []
                else: draft.travel['pending'] = {'fixture': True}
                self.store.state = draft
                self.send(move)
                self.silence()
                self.assertIsNone(self.m.child_companion)
                self.flush(self.d.poll())
                self.store.state = saved
                self.c.profile['_literal_book_skills'] = [child.SPELL]
                self.sample['position'] = (1000, 1000, 100, 0)

    def test_missing_terrain_defers_and_wrong_socket_does_not_commit(self):
        queued = self.queue()
        sample, self.sample = self.sample, None
        self.send(queued[0])
        self.silence()
        self.assertIsNone(self.d.sent)
        self.sample = sample
        wrong, _ = self.sockets()
        self.assertTrue(self.d.send(wrong, queued[0]))
        self.assertIsNone(self.d.sent)
        self.flush(queued)
        self.assertIsNotNone(self.m.child_companion)

    def test_pending_spawn_uses_sample_recovered_at_current_position(self):
        spawn, = self.queue()[:1]
        sample, self.sample = self.sample, None
        self.send(spawn)
        self.silence()

        self.sample = dict(position=(2400, 1000, 100, 0))
        self.send(spawn)
        self.silence()
        self.assertIsNot(self.d.pending[0], spawn)
        self.flush(list(self.d.pending))
        self.assertEqual(self.d.sent.npc.x, 2400)
        self.sample = sample

    def test_hide_or_rebuild_after_partial_spawn_never_links_stale_appearance(self):
        spawn, old_link = self.queue()
        self.flush([spawn])
        draft = copy.deepcopy(self.store.state)
        draft.children['children'][0]['name'] = '改名师妹'
        self.store._commit(draft)
        self.send(old_link)
        self.silence()
        replacement = self.d.poll()
        self.assertEqual([p.kind for p in replacement], ['leave', 'spawn', 'link'])
        self.flush(replacement[:2])
        cleanup = child.clear(self.m)
        self.assertEqual([p.kind for p in cleanup], ['leave'])
        self.send(replacement[-1])
        self.silence()
        self.flush(cleanup)
        self.assertIsNone(self.m.child_companion)
        self.assertIsNone(self.d.registered)

    def test_sendall_failure_discards_queue_until_new_connection(self):
        saved = self.path.read_bytes()
        for kind in ('spawn', 'link', 'move', 'leave', 'unlink'):
            with self.subTest(kind=kind):
                broken = SimpleNamespace(sendall=Mock())
                self.c.connection = broken
                self.d.reset()
                packets = self.queue()
                if kind != 'spawn':
                    self.d.send(broken, packets[0])
                if kind not in ('spawn', 'link'):
                    self.d.send(broken, packets[1])
                if kind == 'move':
                    self.now += 1
                    self.sample['position'] = (2000, 1000, 100, 0)
                    packets = self.d.poll()
                elif kind in ('leave', 'unlink'):
                    packets = child.clear(self.m)
                    if kind == 'unlink': self.d.send(broken, packets[0])
                packet = next(p for p in packets if p.kind == kind)
                broken.sendall.side_effect = OSError('partial send')
                with self.assertRaises(OSError): self.d.send(broken, packet)
                self.assertIsNone(self.m.child_companion)
                self.assertEqual(self.d.poll(), [])
                self.assertTrue(self.d.send(broken, packet))
                self.assertEqual(self.path.read_bytes(), saved)
                self.sample['position'] = (1000, 1000, 100, 0)
        self.c.connection = self.connection
        self.flush(self.queue())
        self.assertIsNotNone(self.m.child_companion)


if __name__ == '__main__':
    unittest.main()
