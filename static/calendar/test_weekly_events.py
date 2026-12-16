"""真实身份事务的每周统计：同次保存、重送和磁盘失败回滚。"""
import copy
from datetime import datetime, timezone, timedelta
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from identity_transaction import IdentityTransaction
from native_purchase_store import PurchaseStore, ItemPolicy
from native_items import NormalItem, response
from weekly_calendar_events import record_identity, fish_templates, escort_statistics
from identity_fishing_runtime import POLICY, initial_state as fishing_initial

NOW = int(datetime(2026, 11, 11, 20, 0, tzinfo=timezone(timedelta(hours=8))).timestamp())


class WeeklyEventsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'role.json'
        self.actor = 281475032260659
        self.policies = {1: ItemPolicy('normal', 100, allowed_flags=(0, 1)),
                         fish_templates()[1]: ItemPolicy('normal', 100, allowed_flags=(0, 1))}
        self.store = PurchaseStore(self.path, self.actor, self.policies,
                                   initial_wallets={'bound_silver': 100}, wall_clock=lambda: NOW)
        self.store._commit(self.store.state)
        self.mall = SimpleNamespace(store=self.store, _restore=lambda: None)
        self.tx = IdentityTransaction(self.mall, 'weekly-events-owned-test', schedule=())

    def plan(self):
        return dict(expected_identity=copy.deepcopy(self.store.state.identity),
                    identity=copy.deepcopy(self.store.state.identity), weekly_level=150,
                    costs={'bound_silver': 1}, grants=[dict(template_id=1, amount=1, flags=0)],
                    response=[response(0x7dcc, bytes(4))])

    def fishing_session(self, phase='completed'):
        return dict(policy=POLICY, phase=phase, consumed=True, server_session='a' * 32,
                    actor_id=self.actor, scene_id='weekly-test', map_id=10011, region_id=1,
                    refresh_id=1, target=[1, 2, 3], rod_id=4024004, bait_id=0,
                    group_plane=0, plane_bypass=False, started_at=NOW-5, last_time=NOW,
                    fish_id=1, fallback_fish_id=1, fish_weight=10, fallback_weight=10,
                    success_ticket=0, take_bonus=0, upper_cost=100, bite_at=NOW-4,
                    pull_deadline=NOW+10, caught_fish_id=1, caught_weight=10)

    def test_committed_operations_count_exactly_once_and_reload(self):
        for index, (operation, command, stat, amount) in enumerate((
            ('cook', {'recipe_id': 2}, '4281', 1),
            ('arrest_finish', {'id': 'owned-arrest'}, '4282', 1),
            ('treasure_single', {'count': 3}, '4278', 3),
            ('assassination_success', {'id': 'owned-target'}, '7093', 1),
        )):
            plan = self.plan()
            request = f'actual-{index}'.encode()
            first, committed = self.tx.commit(operation, command, request, plan, NOW)
            self.assertTrue(committed)
            self.assertEqual(self.store.state.weekly_calendar['statistics'][stat], amount)
            saved = self.path.read_bytes()
            repeated, committed = self.tx.commit(operation, command, request, plan, NOW+1)
            self.assertFalse(committed)
            self.assertEqual(first, repeated)
            self.assertEqual(self.path.read_bytes(), saved)
        progress = self.store.state.weekly_calendar
        self.assertEqual(progress['statistics'], {'4281': 1, '4282': 1, '4278': 3, '7093': 1})
        self.assertEqual((progress['experience'], progress['claimed'], progress['rewards']), (0, [], []))
        self.assertEqual(self.store.state.wallets['bound_silver'], 96)
        self.assertEqual(sum(item.count for item in self.store.state.items), 4)
        loaded = PurchaseStore(self.path, self.actor, self.policies, wall_clock=lambda: NOW)
        self.assertEqual(loaded.state, self.store.state)

    def test_medal_challenge_progress_commits_once_with_identity_action(self):
        now = datetime(2026, 11, 19, 8, 40, tzinfo=timezone(timedelta(hours=8))).timestamp()
        self.store.wall_clock = lambda: now
        before = copy.deepcopy(self.store.state)
        saved = self.path.read_bytes()
        plan = self.plan()
        request = b'arrest-completes-medal-challenge'

        with patch('native_purchase_store.os.replace', side_effect=OSError('test disk unavailable')):
            with self.assertRaises(OSError):
                self.tx.commit('arrest_finish', {'id': 'owned-arrest'}, request, plan, now)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertIsNone(self.tx.previous('arrest_finish', {'id': 'owned-arrest'}, request))

        self.assertTrue(self.tx.commit('arrest_finish', {'id': 'owned-arrest'}, request, plan, now)[1])
        self.assertEqual(self.store.state.medal_challenges, {'6041': 2, '6080': 2})
        saved = self.path.read_bytes()
        self.assertFalse(self.tx.commit('arrest_finish', {'id': 'owned-arrest'}, request, plan, now + 1)[1])
        self.assertEqual(self.path.read_bytes(), saved)
        loaded = PurchaseStore(self.path, self.actor, self.policies, wall_clock=lambda: now)
        self.assertEqual(loaded.state.medal_challenges, self.store.state.medal_challenges)

    def test_disk_failure_rolls_back_weekly_wallet_item_and_receipt_then_retry(self):
        plan = self.plan()
        before = copy.deepcopy(self.store.state)
        saved = self.path.read_bytes()
        with patch('native_purchase_store.os.replace', side_effect=OSError('test disk unavailable')):
            with self.assertRaises(OSError):
                self.tx.commit('cook', {}, b'disk-failure', plan, NOW)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertIsNone(self.tx.previous('cook', {}, b'disk-failure'))
        self.assertTrue(self.tx.commit('cook', {}, b'disk-failure', plan, NOW)[1])
        self.assertEqual(self.store.state.weekly_calendar['statistics'], {'4281': 1})

    def test_real_fish_delta_requires_completed_phase_and_delivered_fish(self):
        before = copy.deepcopy(self.store.state)
        before.identity['activities']['fishing'] = fishing_initial()
        proposed = copy.deepcopy(before)
        fishing = proposed.identity['activities']['fishing']
        fishing.update(completed=1, successes=1, total_weight=10, session=self.fishing_session())
        self.assertEqual(record_identity(proposed, before, 'fish_completed', {}, 150, NOW), {})
        proposed.items.append(NormalItem(fish_templates()[1], 12345, 1, 32, fish_weight=10))
        # The persisted state transition, not the operation name, proves a catch.
        self.assertEqual(record_identity(proposed, before, 'unrelated_name', {}, 150, NOW), {7500: 1})
        self.assertEqual(proposed.weekly_calendar['statistics'], {'7500': 1})
        cancelled = copy.deepcopy(proposed)
        cancelled.weekly_calendar = copy.deepcopy(before.weekly_calendar)
        cancelled.identity['activities']['fishing']['session']['phase'] = 'cancelled'
        self.assertEqual(record_identity(cancelled, before, 'fish_completed', {}, 150, NOW), {})

    def test_weighted_fish_and_weekly_progress_commit_atomically(self):
        original = copy.deepcopy(self.store.state)
        original.identity['activities']['fishing'] = fishing_initial()
        self.store._commit(original)
        plan = self.plan()
        plan['identity']['activities']['fishing'].update(completed=1, successes=1, total_weight=10,
                                                       session=self.fishing_session())
        plan['grants'] = [dict(template_id=fish_templates()[1], amount=1, flags=0, fish_weight=10)]
        saved = self.path.read_bytes()
        with patch('native_purchase_store.os.replace', side_effect=OSError('test disk unavailable')):
            with self.assertRaises(OSError):
                self.tx.commit('anything', {}, b'catch-once', plan, NOW)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.store.state, original)
        self.assertTrue(self.tx.commit('anything', {}, b'catch-once', plan, NOW)[1])
        self.assertEqual(self.store.state.weekly_calendar['statistics'], {'7500': 1})
        self.assertEqual(self.store.state.identity['activities']['fishing']['completed'], 1)
        self.assertEqual(self.store.state.items[0].fish_weight, 10)
        saved = self.path.read_bytes()
        self.assertFalse(self.tx.commit('anything', {}, b'catch-once', plan, NOW+1)[1])
        self.assertEqual(self.path.read_bytes(), saved)

    def test_failure_cancel_purchase_and_unrelated_operations_do_not_count(self):
        for operation in ('assassination_failure', 'fish_completed', 'merchant_buy', 'escort_finish', 'arrest_cancel'):
            before = copy.deepcopy(self.store.state)
            proposed = copy.deepcopy(before)
            self.assertEqual(record_identity(proposed, before, operation, {}, 150, NOW), {})
            self.assertEqual(proposed.weekly_calendar, before.weekly_calendar)

    def test_safe_escort_requires_actual_completion_transition_and_known_route(self):
        self.assertEqual(len(escort_statistics()), 12)
        before = copy.deepcopy(self.store.state)
        active = dict(id='owned-escort', route_key='10012:1000013:90115:1')
        before.identity['activities']['contracts'] = dict(escort=dict(active=active, completed={}))
        proposed = copy.deepcopy(before)
        escort = proposed.identity['activities']['contracts']['escort']
        escort.update(active={}, completed={'owned-escort': NOW})
        self.assertEqual(record_identity(proposed, before, 'escort_finish', {'id': 'owned-escort'}, 150, NOW), {4276: 1, 4177: 1})
        self.assertEqual(proposed.weekly_calendar['statistics'], {'4276': 1, '4177': 1})
        for case in ('cancel', 'not_finished', 'wrong_id', 'already_completed', 'non_safe'):
            original = copy.deepcopy(before)
            changed = copy.deepcopy(proposed)
            changed.weekly_calendar = copy.deepcopy(before.weekly_calendar)
            old = original.identity['activities']['contracts']['escort']
            new = changed.identity['activities']['contracts']['escort']
            command = {'id': 'owned-escort'}
            if case == 'cancel': new['completed'] = {}
            if case == 'not_finished': new['active'] = copy.deepcopy(active)
            if case == 'wrong_id': command['id'] = 'another-escort'
            if case == 'already_completed': old['completed']['owned-escort'] = NOW - 1
            if case == 'non_safe': old['active']['route_key'] = '10012:1000014:90115:1'
            with self.subTest(case=case):
                self.assertEqual(record_identity(changed, original, 'escort_finish', command, 150, NOW), {})
                self.assertEqual(changed.weekly_calendar, before.weekly_calendar)

    def test_safe_default_counter_does_not_inherit_legacy_accumulated_value(self):
        before = copy.deepcopy(self.store.state)
        from weekly_calendar_events import record
        record(before, 4276, 9, 150, NOW)
        before.identity['activities']['contracts'] = dict(escort=dict(
            active=dict(id='new-escort', route_key='10012:1000013:90115:1'), completed={}))
        proposed = copy.deepcopy(before)
        proposed.identity['activities']['contracts']['escort'].update(active={}, completed={'new-escort': NOW})
        record_identity(proposed, before, 'escort_finish', {'id': 'new-escort'}, 150, NOW)
        self.assertEqual(proposed.weekly_calendar['statistics'], {'4276': 10, '4177': 1})


if __name__ == '__main__':
    unittest.main()
