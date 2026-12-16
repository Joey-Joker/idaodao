"""eighth：真实 Store 的切磋领取与等级恢复边界；只使用临时存档。"""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(CORE), str(CORE / 'static'), str(CORE / 'static/mall'),
                str(CORE / 'static/identity')]

import actor_experience_rewards as rewards
import native_purchase_store as purchases
from achievement_duel_store import JOURNAL_FILE, OUTBOX_FILE, has_pending
from native_purchase_store import PurchaseError, PurchaseStore
from native_role_store import load_roles, save_roles
from role_appearance_store import store_path


class AchievementDuelRecoveryEdgesTests(unittest.TestCase):
    STAMP = 1900000000
    ACTOR = 901
    TOKEN = '8' * 32 + '.' + 'e' * 64

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='eighth_duel_recovery_')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.store = self.open_store()
        self.store._commit(deepcopy(self.store.state))
        self.loser = PurchaseStore(self.root / 'eighth_opponent.json', self.ACTOR + 1, {},
                                   wall_clock=lambda: self.STAMP)
        self.loser._commit(deepcopy(self.loser.state))

    def open_store(self):
        return PurchaseStore(store_path(self.root, self.ACTOR), self.ACTOR, {},
                             wall_clock=lambda: self.STAMP)

    def queue_win(self, event='a'):
        self.loser._commit(deepcopy(self.loser.state), duel_victory=(
            event * 32, self.ACTOR, 30.001, self.store.path.name))

    def files(self):
        return {path.name: path.read_bytes() for path in self.root.iterdir() if path.is_file()}

    def fail_write(self, destination):
        replace = purchases._replace_purchase_bytes

        def fail(path, data):
            if path == destination:
                raise OSError('eighth write failure: ' + path.name)
            return replace(path, data)

        return patch.object(purchases, '_replace_purchase_bytes', side_effect=fail)

    def assert_wins(self, count):
        counters = self.store.state.achievements.get('counters', {})
        self.assertEqual([counters.get(key, 0) for key in ('8', '5', '6', '254')],
                         [count, count, 0, 31 if count else 0])
        self.store.assert_current_save()

    def level_pending(self):
        role = dict(actor_id=self.ACTOR, name='eighth角色', model=bytes(264).hex(),
                    career=5, level=150, map_id=1, map_x=0, map_y=0, create_time=1)
        save_roles(self.root / 'offline_roles.json', [role])
        key = rewards.journal_key(self.ACTOR, 'world', self.TOKEN)
        proposed = deepcopy(self.store.state)
        proposed.actor_experience = dict(level=151, current=17, extra=23, extra_ratio=7)
        proposed.world_experience['history'][self.TOKEN] = 1
        proposed.gm_history[key] = dict(
            command=dict(action='experience_reward', source='world', token=self.TOKEN),
            result=dict(_kind=rewards.KIND, _pending_role_write=True,
                        previous_level=150, level=151, career=5))
        self.store._commit(proposed)
        return role, key

    def assert_level_done(self, key):
        self.assertEqual(load_roles(self.root / 'offline_roles.json')[0]['level'], 151)
        self.assertFalse(self.store.state.gm_history[key]['result']['_pending_role_write'])
        self.assertEqual(self.store.state.world_experience['history'], {self.TOKEN: 1})
        self.assertEqual(self.store.state.actor_experience,
                         dict(level=151, current=17, extra=23, extra_ratio=7))
        self.assert_wins(1)
        self.assertFalse(has_pending(self.root, self.ACTOR, self.store.path.name))
        self.assertEqual(json.loads(self.store.path.read_bytes())['version'], 255)

    def test_eighth_explicit_recovery_keeps_qualification_after_journal_failure(self):
        self.queue_win()
        before, state = self.files(), deepcopy(self.store.state)
        with self.fail_write(self.root / JOURNAL_FILE):
            with self.assertRaisesRegex(OSError, 'eighth write failure'):
                self.store.recover_duel_victories()
        self.assertEqual(self.files(), before)
        self.assertEqual(self.store.state, state)
        self.assertTrue(self.store._duel_recovery_enabled)
        self.assert_wins(0)
        self.store._commit(deepcopy(self.store.state))
        self.assert_wins(1)
        self.assertFalse(has_pending(self.root, self.ACTOR, self.store.path.name))
        settled = self.files()
        self.store.recover_duel_victories()
        self.assertEqual(self.files(), settled)
        self.assertTrue(self.store._duel_recovery_enabled)
        self.assert_wins(1)

    def test_eighth_explicit_recovery_keeps_qualification_after_validation_failure(self):
        self.queue_win()
        before = self.files()
        with patch.object(self.store, '_serialize', side_effect=PurchaseError('eighth validation failure')):
            with self.assertRaisesRegex(PurchaseError, 'eighth validation failure'):
                self.store.recover_duel_victories()
        self.assertEqual(self.files(), before)
        self.assertTrue(self.store._duel_recovery_enabled)
        self.store.assert_current_save()
        self.assert_wins(0)
        self.store.recover_duel_victories()
        self.assert_wins(1)
        settled = self.files()
        self.store.recover_duel_victories()
        self.assertEqual(self.files(), settled)

    def test_eighth_failed_owned_recovery_preserves_qualification(self):
        self.store.recover_duel_victories()
        self.queue_win()
        before = self.files()
        with self.fail_write(self.root / JOURNAL_FILE):
            with self.assertRaises(OSError):
                self.store.recover_duel_victories()
        self.assertEqual(self.files(), before)
        self.assertTrue(self.store._duel_recovery_enabled)
        self.assert_wins(0)
        self.store._commit(deepcopy(self.store.state))
        self.assert_wins(1)

    def test_eighth_failed_replay_preserves_owner_and_durable_win(self):
        self.queue_win()
        with self.fail_write(self.root / OUTBOX_FILE):
            self.store.recover_duel_victories()
            committed = deepcopy(self.store.state)
            with self.assertRaisesRegex(OSError, 'eighth write failure'):
                self.store.recover_duel_victories()
            self.assertEqual(self.store.state, committed)
            self.assertTrue(self.store._duel_recovery_enabled)
        self.store.assert_current_save()
        self.store.recover_duel_victories()
        self.assertEqual(self.store.state, committed)
        self.assert_wins(1)
        self.assertFalse((self.root / JOURNAL_FILE).exists())

    def test_eighth_durable_role_publish_failure_retries_once(self):
        self.queue_win()
        original = self.store.path.read_bytes()
        with self.fail_write(self.store.path):
            self.store.recover_duel_victories()
            self.assertEqual(self.store.path.read_bytes(), original)
            self.assertTrue((self.root / JOURNAL_FILE).exists())
        self.assertTrue(self.store._duel_recovery_enabled)
        self.assert_wins(1)
        self.store.recover_duel_victories()
        settled = self.files()
        self.store.recover_duel_victories()
        self.assertEqual(self.files(), settled)
        self.assert_wins(1)

    def test_eighth_failed_level_role_write_preserves_owner_and_queue(self):
        _, key = self.level_pending()
        self.store.recover_duel_victories()
        self.queue_win()
        before = self.files()
        with patch.object(rewards, 'save_roles', side_effect=OSError('eighth level role failure')):
            with self.assertRaisesRegex(OSError, 'eighth level role failure'):
                rewards.recover_store(self.store)
        self.assertEqual(self.files(), before)
        self.assertTrue(self.store.state.gm_history[key]['result']['_pending_role_write'])
        self.assert_wins(0)
        rewards.recover_store(self.store)
        self.assert_level_done(key)

    def test_eighth_failed_level_journal_retries_without_stale_owner(self):
        _, key = self.level_pending()
        self.store.recover_duel_victories()
        self.queue_win()
        before = self.store.path.read_bytes(), (self.root / OUTBOX_FILE).read_bytes()
        with self.fail_write(self.root / JOURNAL_FILE):
            with self.assertRaisesRegex(OSError, 'eighth write failure'):
                rewards.recover_store(self.store)
        self.assertEqual((self.store.path.read_bytes(), (self.root / OUTBOX_FILE).read_bytes()), before)
        self.assertTrue(self.store.state.gm_history[key]['result']['_pending_role_write'])
        self.assertEqual(load_roles(self.root / 'offline_roles.json')[0]['level'], 151)
        self.assert_wins(0)
        rewards.recover_store(self.store)
        self.assert_level_done(key)
        settled = self.files()
        self.assertIsNone(rewards.recover_store(self.store))
        self.store.recover_duel_victories()
        self.assertEqual(self.files(), settled)

    def test_eighth_durable_level_queue_failure_replays_without_extra_win(self):
        _, key = self.level_pending()
        self.store.recover_duel_victories()
        self.queue_win()
        with self.fail_write(self.root / OUTBOX_FILE):
            rewards.recover_store(self.store)
            self.assertFalse(self.store.state.gm_history[key]['result']['_pending_role_write'])
            with self.assertRaises(OSError):
                self.store.recover_duel_victories()
        self.assert_level_done(key)
        self.assertIsNone(rewards.recover_store(self.store))
        cold = self.open_store()
        self.assertFalse(cold._duel_recovery_enabled)
        self.assertEqual(cold.state, self.store.state)
        settled = self.files()
        cold.recover_duel_victories()
        self.store.recover_duel_victories()
        self.assertEqual(self.files(), settled)
        self.assert_level_done(key)

    def test_eighth_unowned_level_recovery_defers_pending_win(self):
        _, key = self.level_pending()
        self.queue_win()
        queued = (self.root / OUTBOX_FILE).read_bytes()
        rewards.recover_store(self.store)
        self.assertFalse(self.store._duel_recovery_enabled)
        self.assertFalse(self.store.state.gm_history[key]['result']['_pending_role_write'])
        self.assertEqual((self.root / OUTBOX_FILE).read_bytes(), queued)
        self.assert_wins(0)
        self.store.recover_duel_victories()
        self.assert_level_done(key)

    def test_eighth_explicit_duel_recovery_allows_owned_level_retry(self):
        _, key = self.level_pending()
        self.queue_win()
        with self.fail_write(self.root / JOURNAL_FILE):
            with self.assertRaises(OSError):
                self.store.recover_duel_victories()
        self.assertTrue(self.store._duel_recovery_enabled)
        self.assertTrue(has_pending(self.root, self.ACTOR, self.store.path.name))
        self.assert_wins(0)
        rewards.recover_store(self.store)
        self.assert_level_done(key)
        settled = self.files()
        self.store.recover_duel_victories()
        self.assertEqual(self.files(), settled)
        self.assert_level_done(key)


if __name__ == '__main__':
    unittest.main()
