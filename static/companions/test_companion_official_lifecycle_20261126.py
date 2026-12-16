"""师妹/伙伴生命周期定向回归；仅使用临时存档和本地 socketpair。"""
import copy
from pathlib import Path
import socket
import struct
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'static'))

import fashion_child_companion as child
import test_partner_session_delivery as session_fixture
import test_child_delivery_race_20261125 as race_fixture
from test_child_protocol import child as child_fixture
from native_local_server import LocalServer
from native_purchase_store import PurchaseStore
from npc_protocol import NpcSpawn


class ChildSessionLifecycleTests(unittest.TestCase):
    fresh = session_fixture.PartnerSessionDeliveryTests.fresh
    login = session_fixture.PartnerSessionDeliveryTests.login
    select = session_fixture.PartnerSessionDeliveryTests.select
    tearDown = session_fixture.PartnerSessionDeliveryTests.tearDown

    def setUp(self):
        session_fixture.PartnerSessionDeliveryTests.setUp(self)
        session = self.session
        self.select(session, session.roles.roles[0])
        self.store = session.active[2].store
        pupil = child_fixture()
        pupil['fashion']['sets'] = [[0] * 35 for _ in range(30)]
        pupil['lesson'] = dict(start=0, cy=[], wy=[], cy_master=0, wy_master=0)
        draft = copy.deepcopy(self.store.state)
        draft.children['children'] = [pupil]
        draft.children['practice'] = pupil['index']
        self.store._commit(draft)
        session.profile['_literal_book_skills'] = [child.SPELL]
        self.sender, self.receiver = socket.socketpair()
        self.addCleanup(self.sender.close)
        self.addCleanup(self.receiver.close)
        self.receiver.settimeout(.02)
        session.bind_connection(self.sender)
        session.scene_ready = True
        self.manager = session.fashion_summons
        self.sample = dict(position=(1000, 1000, 100, 0))
        self.manager.terrain = SimpleNamespace(player_sample=lambda *args: self.sample)
        self.delivery = self.manager.child_delivery
        self.delivery.bind()
        npc = NpcSpawn((2 << 48) | 726, child.TEMPLATE, 1000, 1000, 100,
                       name=pupil['name'], level=20, hp=(700, 700), camp=14, nature=3)
        target = child.Companion(self.manager._scope(), pupil['rid'], npc.actor, npc,
                                 child._appearance(pupil))
        self.queued = self.delivery.set_target(target, child.build_spawn(
            npc, pupil, session.role['actor_id'], session.profile['id'],
            session.profile['_role_gender'], session.role['name']))

    def send(self, packet):
        LocalServer._send_response(None, self.sender, packet, self.session)

    def receive(self):
        def read(size):
            data = bytearray()
            while len(data) < size:
                part = self.receiver.recv(size - len(data))
                self.assertTrue(part)
                data.extend(part)
            return bytes(data)
        return read(struct.unpack('<I', read(4))[0])

    def flush(self, packets):
        for packet in packets:
            self.send(packet)
            self.assertEqual(self.receive(), packet)

    def supersede_save(self):
        cold = PurchaseStore(self.store.path, self.session.role['actor_id'], self.store.policies,
                             wall_clock=self.store.wall_clock)
        draft = copy.deepcopy(cold.state)
        draft.children['practice'] = 0
        cold._commit(draft)
        return cold.path.read_bytes()

    def check_superseded(self, delivered):
        self.flush(self.queued[:delivered])
        saved = self.supersede_save()
        stale = self.queued[delivered:]
        for packet in stale:
            self.send(packet)
            with self.assertRaises(socket.timeout):
                self.receiver.recv(1)
        cleanup = self.delivery.poll()
        self.assertEqual([p.kind for p in cleanup],
                         ([], ['leave'], ['leave', 'unlink'])[delivered])
        self.assertIsNone(self.manager.child_companion)
        self.flush(cleanup)
        self.assertEqual(self.delivery.poll(), [])
        self.assertIsNone(self.delivery.sent)
        self.assertIsNone(self.delivery.registered)
        self.assertEqual(self.store.path.read_bytes(), saved)

    def test_superseded_save_cancels_unsent_spawn(self):
        self.check_superseded(0)

    def test_superseded_save_retires_partial_spawn_without_linking(self):
        self.check_superseded(1)

    def test_superseded_save_retires_delivered_child(self):
        self.check_superseded(2)

    def test_superseded_save_cancels_pending_follow_before_send(self):
        self.flush(self.queued)
        self.manager.clock = lambda: 10**12
        self.sample['position'] = (1800, 1000, 100, 0)
        move, = self.delivery.poll()
        self.assertEqual(move.kind, 'move')
        saved = self.supersede_save()
        self.send(move)
        with self.assertRaises(socket.timeout):
            self.receiver.recv(1)
        cleanup = self.delivery.poll()
        self.assertEqual([p.kind for p in cleanup], ['leave', 'unlink'])
        self.flush(cleanup)
        self.assertIsNone(self.manager.child_companion)
        self.assertEqual(self.store.path.read_bytes(), saved)

    def test_superseded_during_spawn_write_retires_actual_delivery(self):
        paused = race_fixture.PausedChildSocket(self.sender)
        self.session.bind_connection(paused)
        self.sender = paused
        self.delivery.bind()
        queued = self.delivery.set_target(self.queued[0].companion, self.queued[0])
        paused.pause = True
        with ThreadPoolExecutor(max_workers=1) as executor:
            sending = executor.submit(self.send, queued[0])
            try:
                self.assertTrue(paused.started.wait(5))
                saved = self.supersede_save()
            finally:
                paused.resume.set()
            sending.result(timeout=5)
        self.assertEqual(self.receive(), queued[0])
        self.assertIsNone(self.manager.child_companion)
        cleanup = self.delivery.poll()
        self.assertEqual([p.kind for p in cleanup], ['leave'])
        paused.pause = False
        self.flush(cleanup)
        self.send(queued[1])
        with self.assertRaises(socket.timeout):
            self.receiver.recv(1)
        self.assertEqual(self.store.path.read_bytes(), saved)

    def test_unreadable_save_cancels_spawn_and_allows_fresh_summon_after_recovery(self):
        saved = self.store.path.read_bytes()
        with patch.object(self.store, 'assert_current_save', side_effect=OSError('save unavailable')):
            for packet in self.queued:
                self.send(packet)
                with self.assertRaises(socket.timeout):
                    self.receiver.recv(1)
            self.assertEqual(self.delivery.poll(), [])
            self.assertIsNone(self.manager.child_companion)
        self.assertEqual(self.store.path.read_bytes(), saved)
        fresh = self.delivery.set_target(self.queued[0].companion, self.queued[0])
        self.flush(fresh)
        self.assertIs(self.manager.child_companion, fresh[-1].companion)
        self.assertEqual(self.store.path.read_bytes(), saved)

    def test_delivered_child_death_cleans_queue_without_save_write(self):
        self.flush(self.queued)
        saved = self.store.path.read_bytes()
        self.store.state.powers[0] = (0, self.store.state.powers[0][1])
        cleanup = self.delivery.poll()
        self.assertEqual([p.kind for p in cleanup], ['leave', 'unlink'])
        self.flush(cleanup)
        self.assertIsNone(self.manager.child_companion)
        self.assertEqual(self.delivery.poll(), [])
        self.assertEqual(self.store.path.read_bytes(), saved)


if __name__ == '__main__':
    unittest.main(verbosity=2)
