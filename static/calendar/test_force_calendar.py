"""原势力分配、过期、存档和189C；只使用临时角色。"""
import copy
from datetime import datetime, timedelta, timezone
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
from native_purchase_store import PurchaseStore, PurchaseError
from native_force_calendar import ForceCalendar
from native_activity_calendar import ActivityCalendar
from force_calendar_protocol import build_tasks
import force_calendar_state as f

ACTOR = 281475032260659
DAY = 86400
THURSDAY = int(datetime(2026, 11, 12, 10, tzinfo=timezone(timedelta(hours=8))).timestamp())


class ForceCalendarTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.now = THURSDAY
        self.path = Path(self.temp.name) / 'role.json'
        self.store = PurchaseStore(self.path, ACTOR, {}, initial_wallets={'silver': 123}, wall_clock=lambda: self.now)
        self.mall = SimpleNamespace(store=self.store, actor=ACTOR)
        self.role = dict(level=150)
        self.events = []
        self.service = ForceCalendar(self.mall, self.role, lambda name, **row: self.events.append((name, row)), clock=lambda: self.now)

    def prepare(self, level=150):
        return f.prepare(self.store.state, ACTOR, level, self.now)

    def test_original_thursday_groups_and_separate_guaranteed_quota(self):
        progress = self.prepare()
        data = f.catalog()
        ordinary = [int(tid) for tid in progress['tasks'] if not data['groups'][str(data['tasks'][tid]['group'])]['guaranteed']]
        self.assertEqual(len(ordinary), 3)
        self.assertTrue(all(data['tasks'][str(tid)]['group'] == 14 for tid in ordinary))
        self.assertEqual(set(progress['tasks']) - set(map(str, ordinary)), {'4', '5', '6'})
        self.assertNotIn('207', progress['tasks'])
        self.assertEqual(self.store.state.wallets, {'silver': 123})
        self.assertEqual(self.store.state.actor_experience, {})
        for tid in ordinary:
            self.assertEqual(progress['tasks'][str(tid)]['expires'], THURSDAY + 3 * DAY)

    def test_all_weekdays_match_original_groups_and_disabled_group_never_drawn(self):
        data = f.catalog()
        for offset in range(7):
            with self.subTest(offset=offset):
                state = SimpleNamespace(force_calendar=f.initial())
                now = THURSDAY + offset * DAY
                progress = f.prepare(state, ACTOR, 150, now)
                weekday = datetime.fromtimestamp(now, timezone(timedelta(hours=8))).isoweekday()
                for tid in progress['tasks']:
                    group = data['groups'][str(data['tasks'][tid]['group'])]
                    self.assertIn(weekday, group['weekdays'])
                    self.assertEqual(group['probability'], 100)
                    self.assertNotEqual(data['tasks'][tid]['group'], 23)
                ordinary = [tid for tid in progress['tasks'] if not data['groups'][str(data['tasks'][tid]['group'])]['guaranteed']]
                self.assertEqual(len(ordinary), 3)

    def test_relogin_stable_and_different_roles_have_independent_draws(self):
        self.service.initial()
        saved = self.path.read_bytes()
        progress = copy.deepcopy(self.store.state.force_calendar)
        loaded = PurchaseStore(self.path, ACTOR, {})
        other = ForceCalendar(SimpleNamespace(store=loaded, actor=ACTOR), self.role, lambda *a, **k: None, clock=lambda: self.now)
        self.assertEqual(other.initial(), self.service.initial())
        self.assertEqual(loaded.state.force_calendar, progress)
        self.assertEqual(self.path.read_bytes(), saved)
        choices = set()
        for actor in range(ACTOR, ACTOR + 12):
            state = SimpleNamespace(force_calendar=f.initial())
            choices.add(tuple(sorted(f.prepare(state, actor, 150, self.now)['tasks'])))
        self.assertGreater(len(choices), 1)

    def test_level_change_fills_slots_without_regranting_completed_assignments(self):
        before = copy.deepcopy(self.prepare(71))
        self.assertNotIn('6', before['tasks'])
        del self.store.state.force_calendar['tasks']['4']
        progress = self.prepare(85)
        self.assertIn('6', progress['tasks'])
        self.assertNotIn('4', progress['tasks'])
        self.assertEqual(len(progress['allocations'][str(THURSDAY)]), len(before['allocations'][str(THURSDAY)]) + 1)
        f.validate(progress)

    def test_ten_am_rollover_preserves_three_day_tasks_and_retires_daily_entries(self):
        self.now = THURSDAY - 1
        old = copy.deepcopy(self.prepare())
        self.now += 1
        progress = self.prepare()
        for tid, row in old['tasks'].items():
            if row['expires'] > THURSDAY:
                self.assertEqual(progress['tasks'][tid], row)
            elif tid in progress['tasks']:
                self.assertEqual(progress['tasks'][tid]['period'], THURSDAY)
        self.assertIn(str(THURSDAY - DAY), progress['allocations'])
        self.assertIn(str(THURSDAY), progress['allocations'])

    def test_offline_refresh_matches_daily_refresh_and_expires_at_exact_boundary(self):
        self.prepare()
        cold = copy.deepcopy(self.store.state)
        for _ in range(11):
            self.now += DAY
            self.prepare()
        expected = copy.deepcopy(self.store.state.force_calendar)
        actual = f.prepare(cold, ACTOR, 150, self.now)
        self.assertEqual(actual, expected)
        self.assertEqual(len(actual['allocations']), 7)
        self.assertTrue(all(row['expires'] > self.now for row in actual['tasks'].values()))
        with self.assertRaises(ValueError):
            f.prepare(cold, ACTOR, 150, self.now - DAY)

    def test_native_decoder_uses_separate_arrays_and_exact_expiries(self):
        packet = self.service.initial()[0]
        progress = self.store.state.force_calendar
        cpu = CPU(packet[12:])
        self.assertEqual(cpu.run(0x3ab5310), (0, len(packet) - 12))
        rows = sorted((int(tid), row['expires']) for tid, row in progress['tasks'].items())
        self.assertEqual(cpu.read(OUTPUT, 4), THURSDAY + DAY)
        self.assertEqual(cpu.read(OUTPUT + 4, 4), len(rows))
        for index, (tid, expiry) in enumerate(rows):
            self.assertEqual(cpu.read(OUTPUT + 8 + index * 4, 4), tid)
            self.assertEqual(cpu.read(OUTPUT + 0xa8 + index * 4, 4), expiry)
        self.assertEqual(cpu.bytes(OUTPUT + 0x14c, 4), bytes(4))
        self.assertEqual(len(packet) - 12, 16 + 8 * len(rows))
        with self.assertRaises(ValueError):
            build_tasks(THURSDAY, [(4, THURSDAY)] * 41)

    def test_failed_save_has_no_assigned_packet_or_partial_state_then_recovers(self):
        before = copy.deepcopy(self.store.state)
        with patch('native_purchase_store.legacy.atomic_replace', side_effect=OSError('test assignment write failure')):
            packets = self.service.initial()
        self.assertTrue(all(int.from_bytes(p[4:8], 'big') != 0x189c for p in packets))
        self.assertEqual(self.store.state, before)
        self.assertFalse(self.path.exists())
        self.assertEqual(self.service.poll_replies(), [])
        self.now += 1
        packets = self.service.poll_replies()
        self.assertEqual(int.from_bytes(packets[0][4:8], 'big'), 0x189c)
        self.assertTrue(self.path.exists())

    def test_schema42_read_migration_is_not_a_write_and_corrupt_assignment_rejected(self):
        self.service.initial()
        doc = json.loads(self.path.read_bytes())
        doc['version'] = 42; del doc['social']
        del doc['force_calendar']
        del doc['actor_activity']
        del doc['force_completion']
        del doc['renown']; del doc['force_ordinary']
        for field in ('partners', 'children', 'story_opening'):
            del doc[field]
        self.path.write_text(json.dumps(doc), encoding='utf-8')
        saved = self.path.read_bytes()
        loaded = PurchaseStore(self.path, ACTOR, {})
        self.assertEqual(loaded.state.force_calendar, f.initial())
        self.assertEqual(self.path.read_bytes(), saved)
        bad = copy.deepcopy(self.store.state.force_calendar)
        bad['allocations'][str(THURSDAY)] = [207]
        bad['tasks'] = {'207': dict(period=THURSDAY, expires=THURSDAY + 3 * DAY)}
        with self.assertRaisesRegex(ValueError, '投放星期'):
            f.validate(bad)
        self.store.state.force_calendar = bad
        with self.assertRaises(PurchaseError):
            self.store._commit(self.store.state)

    def test_activity_calendar_initial_and_online_refresh_use_bound_service(self):
        empty = SimpleNamespace(initial=lambda: [], poll_replies=lambda: [])
        calendar = ActivityCalendar(self.temp.name, ACTOR, lambda *a, **k: None,
                                    daily=empty, weekly=empty, force=self.service)
        self.assertEqual([int.from_bytes(p[4:8], 'big') for p in calendar.initial()], [0x189c, 0x189d])
        self.assertEqual(calendar.poll_replies(), [])
        self.now += DAY
        self.assertEqual([int.from_bytes(p[4:8], 'big') for p in calendar.poll_replies()], [0x189c, 0x189d])

    def test_other_calendar_commit_after_force_failure_still_publishes_assignment_list(self):
        from native_force_quick import ForceQuick
        with patch('native_purchase_store.legacy.atomic_replace', side_effect=OSError('test first force save failure')):
            self.service.initial()
        self.now += 1
        coordinator = SimpleNamespace(scene_ready=True, travel=SimpleNamespace(location={'map_id': 10009}))
        quick = ForceQuick(coordinator, self.mall, self.role, 'a'*32, lambda *a, **k: None, clock=lambda: self.now)
        quick.initial()
        self.assertTrue(self.store.state.force_calendar['tasks'])
        packets = self.service.poll_replies()
        self.assertIn(0x189c, [int.from_bytes(p[4:8], 'big') for p in packets])


if __name__ == '__main__':
    unittest.main()
