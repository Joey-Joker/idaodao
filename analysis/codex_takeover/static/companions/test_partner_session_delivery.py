import copy
import socket
import struct
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'static'))
import static.test_career_session_integration as integration
import native_partner_catalog as catalog
import partner_state
import partner_promotion_quests
import quest_protocol
from native_local_server import LocalServer
from native_purchase_store import Offer


class PartnerSessionDeliveryTests(unittest.TestCase):
    setUp = integration.CareerSessionTests.setUp
    tearDown = integration.CareerSessionTests.tearDown
    fresh = integration.CareerSessionTests.fresh
    login = integration.CareerSessionTests.login
    select = integration.CareerSessionTests.select

    def test_career_session_routes_partner_promotion_acceptance(self):
        session = self.session
        role = session.roles.roles[0]
        role['level'] = 107
        self.select(session, role)
        store = session.active[2].store
        partner_id = 1
        progression = partner_state.new_partner()
        progression.update(level=107, friendly=partner_promotion_quests._favor_limit(partner_id))
        draft = copy.deepcopy(store.state)
        draft.partners['owned'][str(partner_id)] = progression
        store._commit(draft)

        quest_id = partner_promotion_quests.PROMOTIONS[partner_id][1][0]
        request = integration.partner_request(
            quest_protocol.ACCEPT_REQ, role['actor_id'], struct.pack('>IB', quest_id, 0))
        packets = session.handle_request(quest_protocol.ACCEPT_REQ, request)

        response = next(packet for packet in packets
                        if int.from_bytes(packet[4:8], 'big') == quest_protocol.ACCEPT_RSP)
        self.assertEqual(struct.unpack_from('>Ii', response, 12), (quest_id, 0))
        self.assertTrue(any(int.from_bytes(packet[4:8], 'big') == quest_protocol.SNAPSHOT
                            and quest_id.to_bytes(4, 'big') in packet for packet in packets))
        self.assertIn(str(partner_id), store.state.partners['promotion_quests'])

    def test_promoted_partner_can_finish_saved_third_promotion_quest(self):
        session = self.session
        role = session.roles.roles[0]
        role['level'] = 107
        self.select(session, role)
        store = session.active[2].store
        partner_id = 1
        progression = partner_state.new_partner()
        base = catalog.partners()[partner_id]
        progression.update(level=107, friendly=partner_promotion_quests._favor_limit(partner_id),
                           advanced=1, adv_level=int(base['advanced_level']),
                           adv_progress=int(base['advanced_acup']))
        rule = partner_promotion_quests.PROMOTE_ROWS[partner_id]
        material_id = int(rule['nCostItemId'])
        draft = copy.deepcopy(store.state)
        draft.partners['owned'][str(partner_id)] = progression
        draft.partners['promotion_quests'][str(partner_id)] = dict(
            accepted_at=int(store.wall_clock()), video_watched=1, reward_mask=3)
        offer = Offer('fixture.promotion-material', material_id, 3, 'points', 0, 1)
        store._offer(offer)
        store._deliver(draft, offer, 1)
        store._commit(draft)

        quest_id = partner_promotion_quests.PROMOTIONS[partner_id][1][2]
        request = integration.partner_request(
            quest_protocol.COMMIT_REQ, role['actor_id'], struct.pack('>IBI', quest_id, 0, 0))
        packets = session.handle_request(quest_protocol.COMMIT_REQ, request)
        response = next(packet for packet in packets
                        if int.from_bytes(packet[4:8], 'big') == quest_protocol.COMMIT_RSP)

        self.assertEqual(struct.unpack_from('>Ii', response, 12), (quest_id, 0))
        self.assertEqual(store.state.partners['promotion_quests'][str(partner_id)]['reward_mask'], 7)

    def test_real_coordinator_routes_delivery_and_cancels_on_rebind_and_logout(self):
        session = self.session
        role = session.roles.roles[0]
        self.select(session, role)
        store = session.active[2].store
        draft = copy.deepcopy(store.state)
        draft.partners['owned']['1'] = partner_state.new_partner()
        draft.partners['skills']['1'] = list(map(int, catalog.partners()[1]['skills'].split(';')))
        draft.partners['infight'] = 1
        store._commit(draft)
        saved = store.path.read_bytes()
        sender, receiver = socket.socketpair()
        self.addCleanup(sender.close)
        self.addCleanup(receiver.close)
        receiver.settimeout(0.05)
        session.bind_connection(sender)
        session.scene_ready = True
        summons = session.partner_summons
        summons.terrain = SimpleNamespace(player_sample=lambda *args: dict(position=(1000, 1000, 100, 0)))

        def send(packet):
            LocalServer._send_response(None, sender, packet, session)

        def receive():
            def read(size):
                data = bytearray()
                while len(data) < size:
                    part = receiver.recv(size - len(data))
                    self.assertTrue(part)
                    data.extend(part)
                return bytes(data)
            return read(struct.unpack('<I', read(4))[0])

        spawn, = summons.poll()
        self.assertEqual(session.partners.npc_rids, {})
        send(spawn)
        self.assertEqual(receive(), spawn)
        actor = summons.entity['actor']
        self.assertEqual(session.partners.npc_rids, {1: actor})
        listed, = summons.poll()
        send(listed)
        self.assertEqual(receive(), session.partners.initial())

        leave, = summons.clear()
        session.bind_connection(sender)
        send(leave)
        with self.assertRaises(socket.timeout):
            receiver.recv(1)
        spawn, = summons.poll()
        send(spawn)
        self.assertEqual(receive(), spawn)
        self.assertNotEqual(summons.entity['actor'], actor)
        listed, = summons.poll()
        session.close()
        send(listed)
        with self.assertRaises(socket.timeout):
            receiver.recv(1)
        self.assertEqual(session.partners.npc_rids, {})
        self.assertIsNone(summons.entity)
        self.assertEqual(store.path.read_bytes(), saved)


if __name__ == '__main__':
    unittest.main()
