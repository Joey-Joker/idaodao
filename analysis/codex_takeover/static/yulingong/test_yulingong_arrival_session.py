"""真实临时会话中，入场确认写盘失败的重试与掉线边界。"""
import copy
import json
import struct
import unittest
from unittest.mock import patch

from static.yulingong import test_yulingong_session as session_fixture
import native_purchase_store as purchase_store
import travel_state
import yulingong_protocol as wire
from yulingong_state import progress
from yulingong_catalog import node_at


class YulingongArrivalSessionTests(unittest.TestCase):
    def setUp(self):
        self.game = session_fixture.YulingongSessionTests()
        self.addCleanup(self.game.doCleanups)
        self.game.setUp()
        self.c = self.game.c
        self.origin = copy.deepcopy(self.c.travel.location)
        self.game.load(self.c, self.origin['map_id'])
        self.store = self.c.active[2].store
        self.wallets = copy.deepcopy(self.store.state.wallets)
        self.stamina = progress(self.store.state.travel)['stamina']

    def reserve_entry(self, camp):
        raw = self.game.req(wire.CHALLENGE, struct.pack('>4iB', 1, camp - 1, 0, 0, 0))
        packets = self.c.handle_request(wire.CHALLENGE, raw)
        self.assertIn(wire.CHALLENGE_REPLY,
                      [session_fixture.all65_fixture.f.op(packet) for packet in packets])
        context = copy.deepcopy(self.store.state.travel['instance'])
        self.assertEqual(context['phase'], 'loading')
        self.assertEqual(self.store.state.wallets, self.wallets)
        self.assertEqual(progress(self.store.state.travel)['stamina'], self.stamina - 20)
        self.assertEqual(self.store.state.travel['pending']['yulingong_stamina'], 20)
        raw_load = self.game.req(0xD47, struct.pack('>III', context['map_id'], 0, 0))
        return context, self.store.state.travel['pending']['token'], raw_load

    def fail_arrival(self, context, token, raw_load):
        failed = []
        replace_bytes = purchase_store._replace_purchase_bytes

        def fail_confirmation(path, data):
            if path == self.store.path:
                document = json.loads(data)
                candidate = document['travel']['instance']
                if (candidate and candidate['id'] == context['id']
                        and candidate['phase'] == 'active'
                        and candidate['yulingong'].get('fixed_reward_claimed') is True
                        and document['travel']['pending'] is None):
                    failed.append((document, copy.deepcopy(self.store.state), path.read_bytes()))
                    raise OSError('arrival session write failure')
            return replace_bytes(path, data)

        with patch.object(purchase_store, '_replace_purchase_bytes', side_effect=fail_confirmation):
            with self.assertRaisesRegex(OSError, 'arrival session write failure'):
                self.c.handle_request(0xD47, raw_load)
        self.assertEqual(len(failed), 1)
        candidate, before, before_bytes = failed[0]
        self.assertEqual(candidate['wallets'].get('native_money_27', 0),
                         self.wallets.get('native_money_27', 0) + 200)
        self.assertEqual(candidate['travel']['history'][token], 'complete')
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.store.path.read_bytes(), before_bytes)
        self.assertEqual(self.store.state.travel['instance']['phase'], 'loading')
        self.assertNotIn('fixed_reward_claimed', self.store.state.travel['instance']['yulingong'])
        self.assertEqual(self.store.state.travel['pending']['token'], token)
        self.assertEqual(self.store.state.wallets, self.wallets)
        self.assertEqual(progress(self.store.state.travel)['stamina'], self.stamina - 20)

    def test_failed_arrival_same_frame_retry_pays_once_and_survives_relog(self):
        context, token, raw_load = self.reserve_entry(camp=1)
        self.fail_arrival(context, token, raw_load)
        packets = self.c.handle_request(0xD47, raw_load)
        self.assertIn(self.c.active[2].money(), packets)
        self.assertEqual(self.store.state.travel['instance']['phase'], 'active')
        self.assertTrue(self.store.state.travel['instance']['yulingong']['fixed_reward_claimed'])
        self.assertIsNone(self.store.state.travel['pending'])
        self.assertEqual(self.store.state.travel['history'][token], 'complete')
        paid_wallets = copy.deepcopy(self.wallets)
        paid_wallets['native_money_27'] = paid_wallets.get('native_money_27', 0) + 200
        self.assertEqual(self.store.state.wallets, paid_wallets)
        self.assertEqual(progress(self.store.state.travel)['stamina'], self.stamina - 20)
        self.c.handle_request(0xD47, raw_load)
        self.assertEqual(self.store.state.wallets, paid_wallets)
        self.assertEqual(progress(self.store.state.travel)['stamina'], self.stamina - 20)

        self.c, scene = self.game.relog(self.c)
        self.assertEqual((scene['map_id'], scene['instance']), (context['map_id'], context['id']))
        self.game.load(self.c, context['map_id'])
        restored = self.c.active[2].store.state
        self.assertEqual(restored.wallets, paid_wallets)
        self.assertEqual(progress(restored.travel)['stamina'], self.stamina - 20)
        self.assertTrue(restored.travel['instance']['yulingong']['fixed_reward_claimed'])
        self.assertEqual(restored.travel['history'][token], 'complete')
        persisted = json.loads(self.c.active[2].store.path.read_bytes())
        self.assertEqual(persisted['wallets'], paid_wallets)
        self.assertTrue(persisted['travel']['instance']['yulingong']['fixed_reward_claimed'])

    def test_failed_wood_arrival_disconnect_refunds_without_reward(self):
        context, token, raw_load = self.reserve_entry(camp=5)
        self.fail_arrival(context, token, raw_load)
        self.c, scene = self.game.relog(self.c)
        self.assertEqual((scene['map_id'], scene['instance']), (self.origin['map_id'], 0))
        store = self.c.active[2].store
        self.assertIsNone(store.state.travel['instance'])
        self.assertIsNone(store.state.travel['pending'])
        self.assertEqual(store.state.travel['history'][token], 'refunded')
        self.assertEqual(progress(store.state.travel)['stamina'], self.stamina)
        self.assertEqual(store.state.wallets, self.wallets)
        before, saved = copy.deepcopy(store.state), store.path.read_bytes()
        self.assertEqual(self.c.handle_request(0xD47, raw_load), [])
        self.assertEqual(store.state, before)
        self.assertEqual(store.path.read_bytes(), saved)
        self.game.load(self.c, self.origin['map_id'])
        self.assertEqual(store.state.wallets, self.wallets)
        self.assertEqual(progress(store.state.travel)['stamina'], self.stamina)
        persisted = json.loads(store.path.read_bytes())
        self.assertIsNone(persisted['travel']['instance'])
        self.assertEqual(persisted['travel']['history'][token], 'refunded')
        self.assertEqual(persisted['wallets'], self.wallets)

    def test_pending_yulingong_stamina_must_match_node_tili(self):
        self.reserve_entry(camp=1)
        legitimate = copy.deepcopy(self.store.state.travel)
        source_version = json.loads(self.store.path.read_bytes())['version']
        challenge = legitimate['instance']['yulingong']
        node = node_at(challenge['level'], challenge['camp_pos'], challenge['node_pos'])
        node_tili = int(node['Tili'])
        self.assertEqual(legitimate['pending']['yulingong_stamina'], node_tili)

        travel_state.validate(
            legitimate, actor=self.store.actor,
            player_hp=self.store.state.powers[0][0],
            source_version=source_version)

        tampered = copy.deepcopy(legitimate)
        tampered['pending']['yulingong_stamina'] = 1 if node_tili != 1 else node_tili + 1
        self.assertNotEqual(tampered['pending']['yulingong_stamina'], node_tili)
        with self.assertRaises(ValueError):
            travel_state.validate(
                tampered, actor=self.store.actor,
                player_hp=self.store.state.powers[0][0],
                source_version=source_version)


if __name__ == '__main__':
    unittest.main()
