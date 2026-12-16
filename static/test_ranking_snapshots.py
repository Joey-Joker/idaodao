from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Event
from unittest.mock import MagicMock, Mock, call, patch
import json
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import native_ranking_snapshots as snapshots
from native_inventory_store import SaveError
from native_ranking_catalog import catalog

BEIJING = timezone(timedelta(hours=8))
ACTOR = 0x10000034FA034
ACTOR_KEY = str(ACTOR)
ACTOR_DATA = {'level': 90, 'career': 3, 'instance': '000102ff'}
METADATA = {'career': 3, 'duration': 42, 'finish_time': 1_800_000_000}


def beijing_midnight(year, month, day):
    return int(datetime(year, month, day, tzinfo=BEIJING).timestamp())


MONDAY = beijing_midnight(2026, 11, 2)
WEEK = 7 * 86400


def captured(boards, score=1234):
    return ({board: [[ACTOR, score, dict(METADATA)]] for board in boards},
            {ACTOR_KEY: dict(ACTOR_DATA)})


class RankingSnapshotsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'offline_ranking_snapshots.json'

    def test_first_advance_only_records_tracking(self):
        store = snapshots.RankingSnapshots(self.path)
        capture = Mock(side_effect=AssertionError('initial tracking cannot settle history'))

        store.advance((158,), MONDAY + 3 * 86400 + 12 * 3600, capture)

        self.assertEqual(store.doc['tracking'], {'158': MONDAY})
        self.assertEqual(store.doc['builds'], [])
        self.assertEqual(json.loads(self.path.read_text(encoding='utf-8')), store.doc)
        capture.assert_not_called()

    def test_adjacent_week_freezes_rows_and_actor_data(self):
        store = snapshots.RankingSnapshots(self.path)
        store.advance((158,), MONDAY, Mock())
        rows, actors = captured((158,), score=4321)
        capture = Mock(return_value=(rows, actors))
        boundary = MONDAY + WEEK

        store.advance((158,), boundary, capture)

        capture.assert_called_once_with(boundary, (158,))
        rows[158][0][1] = 0
        rows[158][0][2]['duration'] = 0
        actors[ACTOR_KEY]['level'] = 1
        actors[ACTOR_KEY]['career'] = 0
        actors[ACTOR_KEY]['instance'] = 'ff00'
        build, = store.history(158)
        self.assertEqual(build['time'], boundary)
        self.assertEqual(build['boards']['158'], [[ACTOR, 4321, METADATA]])
        self.assertEqual(build['actors'], {ACTOR_KEY: ACTOR_DATA})
        self.assertEqual(snapshots.RankingSnapshots(self.path).history(158), (build,))

    def test_same_time_board_append_preserves_frozen_actors_and_adds_new_actor(self):
        store = snapshots.RankingSnapshots(self.path)
        store.advance((158, 159), MONDAY, Mock())
        boundary = MONDAY + WEEK
        store.advance((158,), boundary, Mock(return_value=captured((158,))))
        frozen = deepcopy(store.latest(158))
        new_actor = ACTOR + 1
        new_data = dict(level=120, career=4, instance='010203')
        rows = {159: [[ACTOR, 2345, {}], [new_actor, 1234, {}]]}
        actors = {ACTOR_KEY: dict(level=91, career=5, instance='ffff'),
                  str(new_actor): dict(new_data)}
        capture = Mock(return_value=(rows, actors))

        store.advance((159,), boundary, capture)

        capture.assert_called_once_with(boundary, (159,))
        build, = store.doc['builds']
        self.assertEqual(build['time'], boundary)
        self.assertEqual(build['boards']['158'], frozen['boards']['158'])
        self.assertEqual(build['boards']['159'], rows[159])
        self.assertEqual(build['actors'], {ACTOR_KEY: ACTOR_DATA, str(new_actor): new_data})
        actors[str(new_actor)].update(level=1, career=0, instance='ff00')
        self.assertEqual(build['actors'][str(new_actor)], new_data)
        self.assertEqual(snapshots.RankingSnapshots(self.path).doc, store.doc)

    def test_failed_same_time_board_append_preserves_existing_build_and_can_retry(self):
        store = snapshots.RankingSnapshots(self.path)
        store.advance((158, 159), MONDAY, Mock())
        boundary = MONDAY + WEEK
        store.advance((158,), boundary, Mock(return_value=captured((158,))))
        old_build = store.latest(158)
        before_doc = deepcopy(store.doc)
        before_digest = store.digest
        before_file = self.path.read_bytes()
        new_actor = ACTOR + 1
        new_data = dict(level=120, career=4, instance='010203')
        capture = Mock(return_value=(
            {159: [[ACTOR, 2345, {}], [new_actor, 1234, {}]]},
            {ACTOR_KEY: dict(level=91, career=5, instance='ffff'), str(new_actor): new_data}))

        with patch.object(snapshots, 'atomic_replace', side_effect=OSError('disk full')):
            with self.assertRaisesRegex(OSError, 'disk full'):
                store.advance((159,), boundary, capture)

        self.assertIs(store.latest(158), old_build)
        self.assertEqual(old_build, before_doc['builds'][0])
        self.assertEqual(store.doc, before_doc)
        self.assertEqual(store.digest, before_digest)
        self.assertEqual(self.path.read_bytes(), before_file)
        self.assertEqual(list(self.path.parent.glob('*.tmp')), [])
        self.assertEqual(snapshots.RankingSnapshots(self.path).doc, before_doc)

        store.advance((159,), boundary, capture)

        self.assertEqual(capture.call_args_list, [call(boundary, (159,))] * 2)
        self.assertEqual(old_build, before_doc['builds'][0])
        self.assertEqual(store.latest(158)['actors'],
                         {ACTOR_KEY: ACTOR_DATA, str(new_actor): new_data})
        self.assertEqual(snapshots.RankingSnapshots(self.path).doc, store.doc)

    def test_same_time_and_restart_do_not_settle_twice(self):
        store = snapshots.RankingSnapshots(self.path)
        store.advance((158,), MONDAY, Mock())
        boundary = MONDAY + WEEK
        capture = Mock(side_effect=lambda stamp, boards: captured(boards, score=stamp))
        store.advance((158,), boundary, capture)
        store.advance((158,), boundary, capture)

        restarted = snapshots.RankingSnapshots(self.path)
        restarted.advance((158,), boundary, capture)
        restarted.advance((158,), boundary + 86400, capture)

        capture.assert_called_once_with(boundary, (158,))
        self.assertEqual(len(restarted.history(158)), 1)

    def test_skipped_weeks_do_not_create_unobserved_history(self):
        store = snapshots.RankingSnapshots(self.path)
        store.advance((158,), MONDAY, Mock())
        capture = Mock(side_effect=lambda stamp, boards: captured(boards, score=stamp))
        observed = MONDAY + 3 * WEEK

        store.advance((158,), observed, capture)

        capture.assert_not_called()
        self.assertEqual(store.doc['tracking']['158'], observed)
        self.assertEqual(store.history(158), ())

        next_boundary = observed + WEEK
        store.advance((158,), next_boundary, capture)
        capture.assert_called_once_with(next_boundary, (158,))
        self.assertEqual([build['time'] for build in store.history(158)], [next_boundary])

    def test_backward_cycle_raises_without_changing_memory_or_file(self):
        store = snapshots.RankingSnapshots(self.path)
        store.advance((158,), MONDAY + WEEK, Mock())
        before_doc = deepcopy(store.doc)
        before_file = self.path.read_bytes()

        with self.assertRaisesRegex(ValueError, '早于已保存排行周期'):
            store.advance((158,), MONDAY, Mock())

        self.assertEqual(store.doc, before_doc)
        self.assertEqual(self.path.read_bytes(), before_file)

    def test_daily_and_weekly_boards_settle_at_their_own_boundaries(self):
        store = snapshots.RankingSnapshots(self.path)
        boards = (62, 64, 158)
        store.advance(boards, MONDAY, Mock())
        capture = Mock(side_effect=lambda stamp, due_boards: captured(due_boards, score=stamp))

        tuesday = MONDAY + 86400
        store.advance(boards, tuesday, capture)
        next_monday = MONDAY + WEEK
        store.advance(boards, next_monday, capture)

        self.assertEqual(capture.call_args_list, [
            call(tuesday, (62, 64)), call(next_monday, (158,)),
        ])
        self.assertEqual([build['time'] for build in store.history(62)], [tuesday])
        self.assertEqual([build['time'] for build in store.history(64)], [tuesday])
        self.assertEqual([build['time'] for build in store.history(158)], [next_monday])
        self.assertEqual(store.doc['tracking'], {str(board): next_monday for board in boards})

    def test_late_daily_and_weekly_observation_does_not_backdate_history(self):
        store = snapshots.RankingSnapshots(self.path)
        boards = (158, 64, 62)
        sunday = MONDAY + 6 * 86400
        store.advance(boards, sunday, Mock())
        capture = Mock(side_effect=AssertionError('late observations cannot settle history'))
        next_monday = MONDAY + WEEK

        store.advance(boards, next_monday + 3600, capture)

        capture.assert_not_called()
        self.assertEqual(store.doc['tracking'], {str(board): next_monday for board in boards})
        self.assertEqual(store.doc['builds'], [])
        for board in boards:
            self.assertEqual(store.history(board), ())
        self.assertEqual(snapshots.RankingSnapshots(self.path).doc, store.doc)

    def test_missed_boundary_keeps_history_without_exposing_it_as_current_settlement(self):
        store = snapshots.RankingSnapshots(self.path)
        boards = (62, 158)
        store.advance(boards, MONDAY + 6 * 86400, Mock())
        boundary = MONDAY + WEEK
        capture = Mock(side_effect=lambda stamp, group: captured(group))
        store.advance(boards, boundary, capture)
        for board in boards:
            with self.subTest(board=board):
                self.assertEqual(store.settled(board, boundary), store.latest(board))
                length = WEEK if board == 158 else 86400
                # 即使读取前的advance仍在等待锁，也不能继续使用旧结算。
                self.assertIsNone(store.settled(board, boundary + length + 1))
                store.advance((board,), boundary + length + 1, capture)
                self.assertIsNone(store.settled(board, boundary + length + 1))
                self.assertEqual([build['time'] for build in store.history(board)], [boundary])
                reloaded = snapshots.RankingSnapshots(self.path)
                self.assertIsNone(reloaded.settled(board, boundary + length + 1))
                self.assertEqual(reloaded.history(board), store.history(board))

    def test_daily_and_weekly_due_together_share_one_capture_and_build(self):
        store = snapshots.RankingSnapshots(self.path)
        boards = (158, 64, 62)
        store.advance(boards, MONDAY + 6 * 86400, Mock())
        capture = Mock(side_effect=lambda stamp, due_boards: captured(due_boards))
        next_monday = MONDAY + WEEK

        store.advance(boards, next_monday, capture)

        capture.assert_called_once_with(next_monday, (62, 64, 158))
        build, = store.doc['builds']
        self.assertEqual(build['time'], next_monday)
        self.assertEqual(set(build['boards']), {'62', '64', '158'})

    def test_keeps_at_most_twelve_versions_per_board(self):
        store = snapshots.RankingSnapshots(self.path)
        boards = (62, 64, 158)
        store.advance(boards, MONDAY, Mock())
        capture = Mock(side_effect=lambda stamp, boards: captured(boards, score=stamp))

        for day in range(1, 13 * 7 + 1):
            store.advance(boards, MONDAY + day * 86400, capture)

        for board in boards:
            with self.subTest(board=board):
                step = WEEK if board == 158 else 86400
                expected = [MONDAY + 13 * WEEK - index * step for index in range(12)]
                self.assertEqual([build['time'] for build in store.history(board)], expected)
        self.assertGreater(len(store.doc['builds']), 12)
        self.assertTrue(all(build['boards'] for build in store.doc['builds']))
        self.assertEqual(snapshots.RankingSnapshots(self.path).doc, store.doc)

    def test_atomic_replace_failure_preserves_state_and_can_retry(self):
        store = snapshots.RankingSnapshots(self.path)
        store.advance((158,), MONDAY, Mock())
        before_doc = deepcopy(store.doc)
        before_digest = store.digest
        before_file = self.path.read_bytes()
        boundary = MONDAY + WEEK
        capture = Mock(side_effect=lambda stamp, boards: captured(boards, score=stamp))

        with patch.object(snapshots, 'atomic_replace', side_effect=OSError('disk full')):
            with self.assertRaisesRegex(OSError, 'disk full'):
                store.advance((158,), boundary, capture)

        self.assertEqual(store.doc, before_doc)
        self.assertEqual(store.digest, before_digest)
        self.assertEqual(self.path.read_bytes(), before_file)
        self.assertEqual(store.history(158), ())
        self.assertEqual(list(self.path.parent.glob('*.tmp')), [])

        store.advance((158,), boundary, capture)
        self.assertEqual(capture.call_args_list, [call(boundary, (158,))] * 2)
        self.assertEqual([build['time'] for build in store.history(158)], [boundary])
        self.assertEqual(snapshots.RankingSnapshots(self.path).doc, store.doc)

    def test_stale_instance_cannot_overwrite_newer_snapshot(self):
        writer = snapshots.RankingSnapshots(self.path)
        writer.advance((158,), MONDAY, Mock())
        stale = snapshots.RankingSnapshots(self.path)
        boundary = MONDAY + WEEK
        capture = Mock(side_effect=lambda stamp, boards: captured(boards, score=stamp))

        writer.advance((158,), boundary, capture)
        newer_file = self.path.read_bytes()
        stale_doc = deepcopy(stale.doc)
        stale_digest = stale.digest

        with self.assertRaisesRegex(ValueError, '已由其他服务修改'):
            stale.advance((158,), boundary, capture)

        self.assertEqual(stale.doc, stale_doc)
        self.assertEqual(stale.digest, stale_digest)
        self.assertEqual(self.path.read_bytes(), newer_file)
        self.assertEqual(len(snapshots.RankingSnapshots(self.path).history(158)), 1)

    def test_concurrent_first_snapshots_for_returns_one_writable_instance(self):
        root = Path(self.temp.name)
        constructor_started = Event()
        second_attempt = Event()
        release_constructor = Event()
        original_constructor = snapshots.RankingSnapshots
        original_guard = snapshots.purchase_save_guard

        def enter_guard():
            if constructor_started.is_set():
                second_attempt.set()
            return original_guard.__enter__()

        def construct(path):
            if constructor_started.is_set():
                second_attempt.set()
            constructor_started.set()
            if not release_constructor.wait(timeout=5):
                raise TimeoutError('snapshot constructor was not released')
            return original_constructor(path)

        guard = MagicMock()
        guard.__enter__.side_effect = enter_guard
        guard.__exit__.side_effect = original_guard.__exit__
        with patch.object(snapshots, 'purchase_save_guard', guard), \
                patch.object(snapshots, 'RankingSnapshots', side_effect=construct) as constructor, \
                ThreadPoolExecutor(max_workers=2) as pool:
            first_future = pool.submit(snapshots.snapshots_for, root)
            try:
                self.assertTrue(constructor_started.wait(timeout=5))
                second_future = pool.submit(snapshots.snapshots_for, root)
                self.assertTrue(second_attempt.wait(timeout=5))
            finally:
                release_constructor.set()
            first = first_future.result(timeout=5)
            second = second_future.result(timeout=5)

        self.assertIs(first, second)
        constructor.assert_called_once_with(self.path)
        self.assertIs(snapshots.snapshots_for(Path(self.temp.name)), first)
        first.advance((158,), MONDAY, Mock())
        capture = Mock(side_effect=lambda stamp, boards: captured(boards))
        second.advance((158,), MONDAY + WEEK, capture)
        capture.assert_called_once_with(MONDAY + WEEK, (158,))
        self.assertEqual(len(first.history(158)), 1)
        self.assertEqual(original_constructor(self.path).doc, first.doc)

    def test_unknown_weekdays_zero_and_seven_do_not_auto_settle(self):
        eligible = dict(catalog()[158])
        for weekday in ('0', '7'):
            with self.subTest(weekday=weekday), tempfile.TemporaryDirectory() as directory:
                config = dict(eligible, iRefreshWeekDay=weekday)
                store = snapshots.RankingSnapshots(Path(directory) / 'snapshots.json')
                capture = Mock(side_effect=AssertionError('unknown weekly weekday cannot settle'))

                with patch.object(snapshots, 'catalog', return_value={158: config}):
                    self.assertIsNone(snapshots.period(158, MONDAY))
                    store.advance((158,), MONDAY, capture)
                    store.advance((158,), MONDAY + WEEK, capture)
                    store.advance((158,), MONDAY + 2 * WEEK, capture)

                self.assertEqual(store.doc['tracking'], {})
                self.assertEqual(store.doc['builds'], [])
                self.assertFalse(store.path.exists())
                capture.assert_not_called()


class RankingSnapshotsFileTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'offline_ranking_snapshots.json'
        self.boundary = MONDAY + WEEK
        self.boards = (62, 64, 158)
        rows, actors = captured(self.boards)
        self.doc = {
            'schema': snapshots.SCHEMA, 'version': 1,
            'tracking': {str(board): self.boundary for board in self.boards},
            'builds': [{'time': self.boundary,
                        'boards': {str(board): rows[board] for board in self.boards},
                        'actors': actors}],
        }

    def test_duplicate_json_keys_are_rejected_at_every_object_level(self):
        raw = json.dumps(self.doc, separators=(',', ':'))
        build = self.doc['builds'][0]
        duplicate_members = {
            'root': '"version":1',
            'tracking': f'"158":{self.boundary}',
            'build': f'"time":{self.boundary}',
            'boards': '"158":' + json.dumps(build['boards']['158'], separators=(',', ':')),
            'actors': f'"{ACTOR_KEY}":' + json.dumps(ACTOR_DATA, separators=(',', ':')),
            'actor_data': '"level":90',
            'metadata': '"duration":42',
        }
        for level, member in duplicate_members.items():
            with self.subTest(level=level):
                self.assertIn(member, raw)
                invalid = raw.replace(member, member + ',' + member, 1).encode('utf-8')
                self.path.write_bytes(invalid)
                with self.assertRaisesRegex(SaveError, 'Duplicate JSON key:'):
                    snapshots.RankingSnapshots(self.path)
                self.assertEqual(self.path.read_bytes(), invalid)

    def test_build_time_after_any_corresponding_tracking_is_rejected(self):
        for lagging_board in self.boards:
            with self.subTest(board=lagging_board):
                doc = deepcopy(self.doc)
                for board in self.boards:
                    length = WEEK if board == 158 else 86400
                    doc['tracking'][str(board)] = self.boundary + length
                length = WEEK if lagging_board == 158 else 86400
                doc['tracking'][str(lagging_board)] = self.boundary - length
                self.path.write_text(json.dumps(doc), encoding='utf-8')

                with self.assertRaisesRegex(ValueError, '结算时间晚于已保存排行周期'):
                    snapshots.RankingSnapshots(self.path)

    def test_build_time_equal_to_or_before_tracking_is_accepted(self):
        for cycles in (0, 1):
            with self.subTest(cycles=cycles):
                doc = deepcopy(self.doc)
                for board in self.boards:
                    length = WEEK if board == 158 else 86400
                    doc['tracking'][str(board)] = self.boundary + cycles * length
                self.path.write_text(json.dumps(doc), encoding='utf-8')

                self.assertEqual(snapshots.RankingSnapshots(self.path).doc, doc)


if __name__ == '__main__':
    unittest.main()
