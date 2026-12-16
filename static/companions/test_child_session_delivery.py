import copy
import socket
import struct
from types import SimpleNamespace
import unittest

import test_partner_session_delivery as fixture
from test_child_protocol import child as child_fixture
from native_local_server import LocalServer
from npc_protocol import NpcSpawn
import fashion_child_companion as child


class ChildSessionDeliveryTests(unittest.TestCase):
    setUp = fixture.PartnerSessionDeliveryTests.setUp
    tearDown = fixture.PartnerSessionDeliveryTests.tearDown
    fresh = fixture.PartnerSessionDeliveryTests.fresh
    login = fixture.PartnerSessionDeliveryTests.login
    select = fixture.PartnerSessionDeliveryTests.select

    def test_coordinator_routes_child_packets_and_revokes_rebind_logout(self):
        session = self.session
        self.select(session, session.roles.roles[0])
        store = session.active[2].store
        draft = copy.deepcopy(store.state)
        pupil = child_fixture()
        pupil['fashion']['sets'] = [[0]*35 for _ in range(30)]
        draft.children['children'] = [pupil]
        draft.children['practice'] = pupil['index']
        store._commit(draft)
        saved = store.path.read_bytes()
        session.profile['_literal_book_skills'] = [child.SPELL]
        sender, receiver = socket.socketpair()
        self.addCleanup(sender.close)
        self.addCleanup(receiver.close)
        receiver.settimeout(.02)
        session.bind_connection(sender)
        session.scene_ready = True
        manager = session.fashion_summons
        manager.terrain = SimpleNamespace(player_sample=lambda *a: dict(position=(1000, 1000, 100, 0)))
        delivery = manager.child_delivery

        def queue():
            delivery.bind()
            owner = session.role['actor_id']
            npc = NpcSpawn((2 << 48) | 456, child.TEMPLATE, 1000, 1000, 100,
                           name=pupil['name'], level=20, hp=(700, 700), camp=14, nature=3)
            target = child.Companion(manager._scope(), pupil['rid'], npc.actor, npc, child._appearance(pupil))
            return delivery.set_target(target, child.build_spawn(npc, pupil, owner, session.profile['id'],
                session.profile['_role_gender'], session.role['name']))

        def send(packet):
            LocalServer._send_response(None, sender, packet, session)

        def receive():
            def read(size):
                result = bytearray()
                while len(result) < size:
                    part = receiver.recv(size-len(result))
                    self.assertTrue(part)
                    result.extend(part)
                return bytes(result)
            return read(struct.unpack('<I', read(4))[0])

        spawn, link = queue()
        send(spawn)
        self.assertEqual(receive(), spawn)
        self.assertIsNone(manager.child_companion)
        session.bind_connection(sender)
        send(link)
        with self.assertRaises(socket.timeout): receiver.recv(1)
        self.assertIsNone(manager.child_companion)
        for packet in queue():
            send(packet)
            self.assertEqual(receive(), packet)
        self.assertIsNotNone(manager.child_companion)
        cleanup = child.clear(manager)
        session.close()
        for packet in cleanup:
            send(packet)
            with self.assertRaises(socket.timeout): receiver.recv(1)
        self.assertIsNone(manager.child_companion)
        self.assertIsNone(delivery.sent)
        self.assertEqual(store.path.read_bytes(), saved)


if __name__ == '__main__':
    unittest.main()
