import copy
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import gm_core
from native_purchase_store import PurchaseError
from static.companions import test_partner_official_promotion_20261126 as fixtures


class OfficialPromotionCommandTests(unittest.TestCase):
    setUp = fixtures.OfficialPromotionTests.setUp
    request = fixtures.OfficialPromotionTests.request
    video_click = fixtures.OfficialPromotionTests.video_click
    material_count = fixtures.OfficialPromotionTests.material_count
    rows = fixtures.OfficialPromotionTests.rows
    reload = fixtures.OfficialPromotionTests.reload

    def attach(self, store):
        fixtures.OfficialPromotionTests.attach(self, store)
        self.mall = self.session.active[2]
        self.mall.catalog = SimpleNamespace(policies=fixtures.POLICIES)
        self.mall.items = SimpleNamespace(bag=SimpleNamespace(
            effect_handler=SimpleNamespace(powers={})))

    def command(self, pid=1, request_id='a'*32):
        return gm_core.execute(self.mall, dict(action='complete_partner_story', partner_id=pid),
                               request_id, role=self.role)

    def test_six_explicit_commands_complete_story_without_granting_rewards(self):
        for pid, (event_id, _) in fixtures.EVENTS.items():
            with self.subTest(partner=pid):
                self.video_click(pid)
                self.assertEqual(self.material_count(pid), 2)
                request_id = f'{pid:032x}'
                result, packets = self.command(pid, request_id)
                self.assertEqual(result['event_id'], event_id)
                self.assertEqual(packets, [])
                self.assertEqual(self.material_count(pid), 2)
                self.assertEqual(self.store.state.partners['promotion_quests'][str(pid)]
                                 ['completed_event_id'], event_id)
                self.assertIn(request_id, self.store.state.gm_history)
                saved = self.path.read_bytes()
                self.assertEqual(self.command(pid, request_id)[0], result)
                self.assertEqual(self.path.read_bytes(), saved)
                self.assertEqual(self.request(pid, 2)[0], 0)
                self.assertEqual(self.material_count(pid), 3)
        self.reload()
        self.assertEqual(len(self.store.state.gm_history), 6)

    def test_command_rejects_wrong_context_and_missing_prerequisites(self):
        before = self.path.read_bytes()
        with self.assertRaises(PurchaseError):
            self.command()
        with self.assertRaises(ValueError):
            gm_core.execute(self.mall, dict(action='complete_partner_story', partner_id=1),
                            'a'*32, role=dict(self.role, actor_id=self.role['actor_id']+1))
        with self.assertRaises(ValueError):
            gm_core.validate_command(dict(action='complete_partner_story', partner_id=3),
                                     fixtures.POLICIES)
        with self.assertRaises(ValueError):
            gm_core.validate_command(dict(action='complete_partner_story', partner_id=1,
                                          event_id=14065), fixtures.POLICIES)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.store.state.gm_history, {})

    def test_event_and_receipt_roll_back_together_then_same_request_retries(self):
        self.video_click(1)
        before, state = self.path.read_bytes(), copy.deepcopy(self.store.state)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            with self.assertRaisesRegex(OSError, 'disk full'):
                self.command()
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.store.state, state)
        self.reload()
        self.command()
        self.assertIn('a'*32, self.store.state.gm_history)
        self.assertEqual(self.material_count(1), 2)

    def test_persisted_request_identity_cannot_be_reused_for_another_partner(self):
        self.video_click(1)
        self.video_click(2)
        self.command()
        self.reload()
        before = self.path.read_bytes()
        with self.assertRaisesRegex(ValueError, '请求编号'):
            self.command(2)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertNotIn('completed_event_id', self.store.state.partners['promotion_quests']['2'])

    def test_command_bus_uses_authoritative_role_and_isolates_actor(self):
        self.video_click(1)
        bus = gm_core.CommandBus(Path(self.tmp.name) / 'commands.sqlite3')
        request_id = bus.submit(self.role['actor_id'], dict(action='complete_partner_story', partner_id=1))
        with patch('gm_core.snapshot', return_value=dict(actor_id=str(self.role['actor_id']))):
            bus.process(self.mall, dict(self.role, actor_id=self.role['actor_id']+1), {}, False)
            self.assertEqual(len(bus.pending(self.role['actor_id'])), 1)
            bus.process(self.mall, self.role, {}, False)
        self.assertEqual(bus.get(request_id)['state'], 'applied')
        self.assertEqual(self.material_count(1), 2)
        self.assertIn(request_id, self.store.state.gm_history)

    def test_live_bridge_sends_complete_current_quest_snapshot_after_command(self):
        self.video_click(1)
        bridge = gm_core.LiveGM(self.mall, self.role, {}, lambda *a, **k: None)
        bridge.coordinator = self.session
        request_id = bridge.bus.submit(self.role['actor_id'],
                                      dict(action='complete_partner_story', partner_id=1))
        with patch('gm_core.snapshot', return_value=dict(actor_id=str(self.role['actor_id']))):
            packets = bridge.poll()
        self.assertEqual(bridge.bus.get(request_id)['state'], 'applied')
        self.assertEqual(len(packets), 1)
        self.assertEqual(packets[0], self.session.calendar.force_quick.snapshot(self.store.state))
        self.assertEqual(self.material_count(1), 2)


if __name__ == '__main__':
    unittest.main(verbosity=2)
