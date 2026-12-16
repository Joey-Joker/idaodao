"""独立活跃银行及原0F3D；只写临时角色，不写周目标经验。"""
import copy
from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE.parent / 'mall')]
from emulate_empty_actor import CPU, OUTPUT
import actor_activity_state as state
from actor_activity_protocol import build_sync
from native_actor_activity import ActorActivity
from native_purchase_store import PurchaseStore, PurchaseError

MIDNIGHT = int(datetime(2026, 11, 12, tzinfo=timezone(timedelta(hours=8))).timestamp())


class ActorActivityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.now = MIDNIGHT + 100
        self.path = Path(self.temp.name) / 'role.json'
        self.store = PurchaseStore(self.path, 281475032260659, {}, initial_wallets={'silver': 123})
        self.mall = SimpleNamespace(store=self.store, actor=self.store.actor)
        self.role = dict(level=150)
        self.service = ActorActivity(self.mall, self.role, lambda *a, **k: None, clock=lambda: self.now)

    def decode(self, packet):
        cpu = CPU(packet[12:])
        self.assertEqual(cpu.run(0x3adfe70), (0, len(packet) - 12))
        return cpu

    def test_original_level_limits_and_new_role_has_no_free_activity(self):
        for level in (1, 40, 41, 50, 51, 60, 61, 70, 71, 79, 80, 200):
            self.assertEqual(state.limits(level), (50000, 15000))
        packet, = self.service.initial()
        cpu = self.decode(packet)
        self.assertEqual(cpu.read(OUTPUT, 4), 0)
        self.assertEqual(cpu.read(OUTPUT + 4, 4), 0)
        self.assertEqual(len(packet) - 12, 46)
        self.assertEqual(self.store.state.actor_activity['day'], MIDNIGHT)

    def test_actual_credit_persists_syncs_once_and_never_changes_weekly_bank(self):
        self.service.initial()
        weekly = copy.deepcopy(self.store.state.weekly_calendar)
        proposed = copy.deepcopy(self.store.state)
        state.credit(proposed, 150, 50, self.now)
        self.store._commit(proposed)
        packet, = self.service.poll_replies()
        cpu = self.decode(packet)
        self.assertEqual(cpu.read(OUTPUT, 4), 50)
        self.assertEqual(cpu.read(OUTPUT + 4, 4), 50)
        self.assertEqual(self.store.state.weekly_calendar, weekly)
        self.assertEqual(self.store.state.actor_experience, {})
        self.assertEqual(self.store.state.wallets, {'silver': 123})
        self.assertEqual(self.service.poll_replies(), [])
        loaded = PurchaseStore(self.path, self.store.actor, {})
        self.assertEqual(loaded.state.actor_activity, self.store.state.actor_activity)

    def test_daily_resets_at_midnight_and_does_not_reset_at_force_ten_am(self):
        self.now = MIDNIGHT - 1
        proposed = copy.deepcopy(self.store.state)
        state.credit(proposed, 150, 100, self.now)
        self.store._commit(proposed)
        self.service.initial()
        self.now += 1
        packet, = self.service.poll_replies()
        cpu = self.decode(packet)
        self.assertEqual((cpu.read(OUTPUT, 4), cpu.read(OUTPUT + 4, 4)), (100, 0))
        self.now += 10 * 3600
        self.assertEqual(self.service.poll_replies(), [])
        with self.assertRaises(ValueError):
            state.prepare(copy.deepcopy(self.store.state), 150, MIDNIGHT - 1)

    def test_original_caps_reject_entire_credit_and_daily_allowance_returns_next_day(self):
        proposed = copy.deepcopy(self.store.state)
        state.credit(proposed, 150, 15000, self.now)
        self.store._commit(proposed)
        saved = self.path.read_bytes()
        with self.assertRaises(ValueError):
            state.credit(copy.deepcopy(self.store.state), 150, 1, self.now)
        self.assertEqual(self.path.read_bytes(), saved)
        later = copy.deepcopy(self.store.state)
        state.credit(later, 150, 15000, self.now + 86400)
        self.assertEqual((later.actor_activity['active'], later.actor_activity['daily']), (30000, 15000))
        later.actor_activity.update(active=50000, daily=0)
        with self.assertRaises(ValueError):
            state.credit(later, 150, 1, self.now + 86400)

    def test_failed_save_never_publishes_zero_or_new_balance_as_saved(self):
        with patch('native_purchase_store.legacy.atomic_replace', side_effect=OSError('test active save failure')):
            packets = self.service.initial()
        self.assertFalse(any(int.from_bytes(p[4:8], 'big') == 0xf3d for p in packets))
        self.assertEqual(self.store.state.actor_activity, state.initial())
        self.assertFalse(self.path.exists())
        self.assertEqual(self.service.poll_replies(), [])
        self.now += 1
        self.assertEqual(int.from_bytes(self.service.poll_replies()[0][4:8], 'big'), 0xf3d)

    def test_schema43_migration_is_read_only_and_bad_activity_cannot_be_saved(self):
        self.service.initial()
        doc = json.loads(self.path.read_bytes())
        doc['version'] = 43; del doc['social']
        del doc['actor_activity']
        del doc['force_completion']
        del doc['renown']; del doc['force_ordinary']
        self.path.write_text(json.dumps(doc), encoding='utf-8')
        saved = self.path.read_bytes()
        loaded = PurchaseStore(self.path, self.store.actor, {})
        self.assertEqual(loaded.state.actor_activity, state.initial())
        self.assertEqual(self.path.read_bytes(), saved)
        bad = copy.deepcopy(self.store.state)
        bad.actor_activity['daily'] = 15001
        with self.assertRaises(PurchaseError):
            self.store._commit(bad)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_full_native_optional_fields_and_history_limit(self):
        packet = build_sync(701, 502, 1731391200, give=303, weekly_last=204, weekly_next=105,
            reward_status=5, history=((20261111, 501), (20261112, 502)), future_date=20261113,
            merge_stage=3, merge_accum=109, merge_updated=1731391300, liveness_updated=1731391400)
        cpu = self.decode(packet)
        for offset, size, expected in ((0, 4, 701), (4, 4, 502), (8, 4, 303), (12, 4, 204),
                (16, 4, 105), (20, 4, 1731391200), (24, 1, 5), (25, 4, 2), (0x1d, 4, 20261111),
                (0x21, 4, 501), (0x9d, 4, 20261113), (0xa1, 1, 3), (0xa2, 4, 109),
                (0xa6, 4, 1731391300), (0xaa, 4, 1731391400)):
            self.assertEqual(cpu.read(OUTPUT + offset, size), expected)
        self.decode(build_sync(0, 0, 0, history=((20261112, 1),) * 16))
        with self.assertRaises(ValueError):
            build_sync(0, 0, 0, history=((20261112, 1),) * 17)


if __name__ == '__main__':
    unittest.main()
