import copy
import struct
import sys
from types import SimpleNamespace
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from achievement_catalog import catalog
from achievement_progress import Conditions
from identity_fishing_protocol import reward_notice
from native_achievements import Achievements
from native_identity import Identity
from native_items import build_update
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore, State
import test_native_identity_fishing as fishing_fixtures


class FishingAchievementProgressTests(unittest.TestCase):
    def setUp(self):
        self.state = State([], {0: (100, 100), 1: (100, 100)}, {}, {}, {})
        self.state.achievements['counters'] = {'1672': 1, '1668': 1000}
        self.state.identity['activities']['fishing'] = dict(
            version=1, session={}, completed=3, successes=3, total_weight=1600)
        receipts = (
            ('fish_' + 'a' * 32 + '_25603', 0x6403, 6),
            ('fish_' + 'b' * 32 + '_25603', 0x6403, 6),
            ('fish_' + 'c' * 32 + '_25603', 0x6403, 39),
            ('craft_make', 0x6403, 6),
            ('fish_' + 'd' * 32 + '_370', 0x172, 6),
        )
        for index, (operation, mid, fish_id) in enumerate(receipts, 1):
            token = 'id_' + f'{index:064x}'
            self.state.identity['history'][token] = dict(
                operation=operation,
                command=dict(action='pull_finish' if mid == 0x6403 else 'cast', mid=mid),
                response=[reward_notice(0, fish_id, 20).hex()])

    def test_legacy_fishing_progress_projects_from_saved_activity_and_receipts(self):
        requirements = catalog()['requirements']
        conditions = Conditions(self.state, dict(career=5, level=150))

        self.assertEqual(conditions.value(requirements['1672']), 2)
        self.assertEqual(conditions.value(requirements['1673']), 1)
        self.assertEqual(conditions.value(requirements['1668']), 1600)
        values = conditions.values()
        self.assertEqual(values[1672], 2)
        self.assertEqual(values[1673], 1)
        self.assertEqual(values[1668], 1600)
        self.assertTrue(conditions.eligible(catalog()['definitions']['21178'], 0))
        self.assertTrue(conditions.eligible(catalog()['definitions']['21188'], 0))
        ready = conditions.ready(0)
        self.assertIn(1672, ready)
        self.assertIn(1668, ready)
        self.assertEqual(self.state.achievements['counters'], {'1672': 1, '1668': 1000})

    def test_legacy_fishing_progress_is_sent_in_native_achievement_sync(self):
        store = SimpleNamespace(actor=123, state=self.state, wall_clock=lambda: 1000)
        coordinator = SimpleNamespace(
            scene_ready=True,
            cultivation=SimpleNamespace(_condition_state_sent=True),
            active=[None, None, SimpleNamespace(store=store)],
            role=dict(career=5, level=150, model='00000000'),
            profile=dict(_ratings=dict(gongli=0, zhanli=0), fight=[0] * 169),
            social=SimpleNamespace(achievement_family_context=lambda: (0, (False, False))),
            fitting_lottery=SimpleNamespace(
                shop=SimpleNamespace(completed_achievements=lambda: {})))
        packets = Achievements(coordinator, lambda *args, **kwargs: None).sync(force=True)

        values = {}
        refreshed = set()
        for packet in packets:
            mid = int.from_bytes(packet[4:8], 'big')
            if mid == 0x1d6c:
                requirement_id = int.from_bytes(packet[12:16], 'big')
                width = 8 if int.from_bytes(packet[16:20], 'big') else 4
                values[requirement_id] = int.from_bytes(packet[20:20 + width], 'big')
            elif mid == 0x1d79:
                count = int.from_bytes(packet[12:16], 'big', signed=True)
                refreshed.update(int.from_bytes(packet[16 + index * 4:20 + index * 4], 'big')
                                 for index in range(count))

        self.assertEqual(values[1672], 2)
        self.assertEqual(values[1668], 1600)
        self.assertTrue({1672, 1668}.issubset(refreshed))


class FishingAchievementTransactionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policies = MallCatalog().policies

    def setUp(self):
        fishing_fixtures.NativeFishingTests.setUp(self)

    def pulling(self, flow, *, primary_failure=False):
        draws = []

        def draw(bound):
            draws.append(bound)
            if len(draws) == 1:
                return 640
            return bound - 1 if primary_failure and bound == 100 else 0

        self.identity.fishing.runtime.draw = draw
        _, packets = fishing_fixtures.NativeFishingTests.cast(self, flow)
        self.assertIn(0x6409, [int.from_bytes(p[4:8], 'big') for p in packets])
        self.now = self.identity.fishing.state['session']['bite_at']
        self.assertIn(0x640b, [int.from_bytes(p[4:8], 'big')
                              for p in self.identity.poll_replies()])
        raw = fishing_fixtures.request(0x6401, bytes(4), flow + 1)
        packets = self.identity.handle_request(0x6401, raw)
        self.assertEqual(packets[0][-4:], bytes(4))
        self.now += 1
        fish = self.identity.fishing.runtime.c.fish(
            self.identity.fishing.state['session']['fish_id'])
        force = 0 if primary_failure else int(fish['nStandardForce'])
        return fishing_fixtures.request(0x6403, struct.pack('>i', force), flow + 2)

    def assert_progress(self, state, count, weight):
        conditions = Conditions(state, dict(career=5, level=130))
        self.assertEqual(conditions.value(catalog()['requirements']['1672']), count)
        self.assertEqual(conditions.value(catalog()['requirements']['1668']), weight)

    def cold_store(self):
        return PurchaseStore(self.path, fishing_fixtures.ACTOR, self.policies,
                             wall_clock=lambda: 1000, mono_clock=lambda: 100)

    def test_finish_failure_retry_and_changed_flow_replay_keep_actual_progress_once(self):
        raw = self.pulling(10)
        before = copy.deepcopy(self.mall.store.state)
        saved = self.path.read_bytes()
        with patch('native_purchase_store.os.replace', side_effect=OSError('disk unavailable')):
            with self.assertRaises(OSError):
                self.identity.handle_request(0x6403, raw)
        self.assertEqual(self.mall.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assert_progress(self.cold_store().state, 0, 0)

        packets = self.identity.handle_request(0x6403, raw)
        self.assertEqual(sum(int.from_bytes(p[4:8], 'big') == 0x640d for p in packets), 1)
        fishing = self.identity.fishing.state
        self.assertEqual(fishing['session']['caught_fish_id'], 6)
        weight = fishing['session']['caught_weight']
        self.assertEqual(fishing['total_weight'], weight)
        self.assertEqual(sum(item.fish_weight * item.count
                             for item in self.mall.store.state.items), weight)
        self.assert_progress(self.mall.store.state, 1, weight)
        saved = self.path.read_bytes()

        for _ in range(2):
            packets = self.identity.handle_request(0x6403, raw)
            self.assertEqual(sum(int.from_bytes(p[4:8], 'big') == 0x640d for p in packets), 1)
            self.assert_progress(self.mall.store.state, 1, weight)
            self.assertEqual(self.path.read_bytes(), saved)
        changed_flow = fishing_fixtures.request(0x6403, raw[28:], 99)
        packets = self.identity.handle_request(0x6403, changed_flow)
        self.assertNotIn(0x640d, [int.from_bytes(p[4:8], 'big') for p in packets])
        self.assertEqual(self.path.read_bytes(), saved)
        self.assert_progress(self.cold_store().state, 1, weight)

        self.mall.store = self.cold_store()
        self.mall.snapshot = lambda: build_update(self.mall.store.state.items)
        self.c.session_nonce = 'fishing-cold-session'
        self.identity = Identity(self.c, lambda *args, **kwargs: None, clock=lambda: self.now)
        saved = self.path.read_bytes()
        packets = self.identity.handle_request(0x6403, raw)
        self.assertNotIn(0x640d, [int.from_bytes(p[4:8], 'big') for p in packets])
        self.assertEqual(self.path.read_bytes(), saved)
        self.assert_progress(self.cold_store().state, 1, weight)

    def assert_legacy_catch_survives_next_round(self, old_count):
        for flow in (10, 20):
            self.identity.handle_request(0x6403, self.pulling(flow))
        legacy = copy.deepcopy(self.mall.store.state)
        history = copy.deepcopy(legacy.identity['history'])
        weight = legacy.identity['activities']['fishing']['total_weight']
        self.assertEqual(sum(item.fish_weight * item.count for item in legacy.items), weight)
        for key in ('1672', '1668'):
            legacy.achievements['counters'].pop(key)
        legacy.achievements['login_days'] = 7
        if old_count is not None:
            legacy.achievements['counters'].update(
                {'1672': old_count, '1668': weight * old_count})
        expected_count = max(2, old_count or 0)
        expected_weight = max(weight, weight * (old_count or 0))
        self.mall.store._commit(legacy)
        self.assert_progress(self.cold_store().state, expected_count, expected_weight)
        self.assertEqual(self.cold_store().state.identity['history'], history)

        raw = self.pulling(30)
        self.identity.handle_request(0x6403, raw)
        caught_weight = self.identity.fishing.state['session']['caught_weight']
        self.assert_progress(self.mall.store.state, expected_count + 1,
                             expected_weight + caught_weight)
        saved = self.path.read_bytes()
        self.identity.handle_request(0x6403, raw)
        self.assertEqual(self.path.read_bytes(), saved)
        loaded = self.cold_store().state
        self.assert_progress(loaded, expected_count + 1, expected_weight + caught_weight)
        self.assertEqual(loaded.identity['activities']['fishing']['total_weight'],
                         sum(item.fish_weight * item.count for item in loaded.items))
        self.assertEqual(loaded.achievements['login_days'], 7)
        self.assertTrue(history.items() <= loaded.identity['history'].items())

    def test_missing_legacy_counters_recover_after_another_catch_and_cold_load(self):
        self.assert_legacy_catch_survives_next_round(None)

    def test_lower_legacy_counters_do_not_lose_preserved_catches_or_weight(self):
        self.assert_legacy_catch_survives_next_round(1)

    def test_higher_legacy_counters_keep_their_floor_and_count_only_one_new_catch(self):
        self.assert_legacy_catch_survives_next_round(9)

    def test_failed_primary_catch_records_the_actual_fallback_and_its_weight(self):
        raw = self.pulling(10, primary_failure=True)
        packets = self.identity.handle_request(0x6403, raw)
        fishing = self.identity.fishing.state
        session = fishing['session']
        self.assertFalse(session['primary_success'])
        self.assertNotEqual(session['caught_fish_id'], 6)
        reward = next(p for p in packets if int.from_bytes(p[4:8], 'big') == 0x640d)
        self.assertEqual(int.from_bytes(reward[16:20], 'big'), session['caught_fish_id'])
        weight = session['caught_weight']
        self.assertEqual(int.from_bytes(reward[20:24], 'big'), weight)
        self.assertEqual(sum(item.fish_weight * item.count
                             for item in self.mall.store.state.items), weight)
        self.assertEqual(fishing['total_weight'], weight)
        self.assertEqual((fishing['completed'], fishing['successes']), (1, 0))
        self.assert_progress(self.mall.store.state, 0, weight)
        saved = self.path.read_bytes()
        self.identity.handle_request(0x6403, raw)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assert_progress(self.cold_store().state, 0, weight)


if __name__ == '__main__':
    unittest.main()
