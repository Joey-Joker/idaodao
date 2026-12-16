"""当前切磋成就语义与存档约束；只使用内存状态和临时存档。"""
from copy import deepcopy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(CORE), str(CORE / 'static/mall'), str(CORE / 'static/identity')]

from achievement_catalog import catalog, referenced_requirement_ids
from achievement_events import record_player_duel_result
from achievement_progress import Conditions
from achievement_state import ensure, initial, validate
from native_purchase_store import PurchaseStore, State


class AchievementDuelEventContractTests(unittest.TestCase):
    def setUp(self):
        self.state = State([], {0: (100, 100), 1: (100, 100)}, {}, {}, {})
        self.role = dict(career=5, level=150)

    def test_original_requirement_types_targets_and_unused_time_row(self):
        data = catalog()
        for rid, kind, count_type in ((8, 33, 0), (253, 34, 2), (5, 35, 0),
                                      (6, 36, 0), (254, 39, 1)):
            with self.subTest(requirement=rid):
                row = data['requirements'][str(rid)]
                self.assertEqual((row['eAchvReqType'], row['eCountType']), (kind, count_type))
                self.assertEqual(row['eTimeType'], 0)
                self.assertEqual(row['achvReqCondition'], '')
                self.assertEqual([row[f'iAchvReqParam{i}'] for i in range(1, 7)], [0] * 6)
                self.assertIn(rid, referenced_requirement_ids())
        for aid, terms in ((201, ((8, 1),)), (2217, ((8, 10),)),
                           (2218, ((8, 120),)), (202, ((253, 1),)),
                           (203, ((5, 3),)), (204, ((6, 3),)), (205, ((254, 30),))):
            with self.subTest(achievement=aid):
                self.assertEqual(data['definitions'][str(aid)]['terms'], terms)
        self.assertEqual(data['requirements']['7']['iAchvReqParam1'], 30)
        self.assertNotIn(7, referenced_requirement_ids())

    def test_win_loss_sequence_resets_current_streaks_without_erasing_totals(self):
        for _ in range(3):
            record_player_duel_result(self.state, True)
        self.assertTrue(Conditions(self.state, self.role).term(5, 3))
        record_player_duel_result(self.state, False)
        self.assertEqual(self.state.achievements['counters'],
                         {'8': 3, '5': 0, '6': 1, '253': 1})
        self.assertFalse(Conditions(self.state, self.role).term(5, 3))
        for _ in range(2):
            record_player_duel_result(self.state, False)
        self.assertTrue(Conditions(self.state, self.role).term(6, 3))
        record_player_duel_result(self.state, True)
        self.assertEqual(self.state.achievements['counters'],
                         {'8': 4, '5': 1, '6': 0, '253': 3})

    def test_loss_also_satisfies_native_thirty_second_condition(self):
        record_player_duel_result(self.state, False, 30)
        conditions = Conditions(self.state, self.role)
        self.assertTrue(conditions.term(253, 1))
        self.assertTrue(conditions.term(254, 30))
        self.assertNotIn('8', self.state.achievements['counters'])
        self.assertNotIn('7', self.state.achievements['counters'])

    def test_elapsed_seconds_round_up_at_exact_thirty_second_boundary(self):
        for elapsed, expected, ready in ((30.001, 31, False), (30, 30, True)):
            with self.subTest(elapsed=elapsed):
                record_player_duel_result(self.state, True, elapsed)
                self.assertEqual(self.state.achievements['counters']['254'], expected)
                self.assertEqual(Conditions(self.state, self.role).term(254, 30), ready)

    def test_fastest_time_is_minimum_and_missing_time_does_not_replace_it(self):
        record_player_duel_result(self.state, True)
        self.assertNotIn('254', self.state.achievements['counters'])
        for won, elapsed, expected in ((False, 40, 40), (True, 60, 40),
                                       (True, None, 40), (False, 0.2, 1),
                                       (True, 0, 1)):
            with self.subTest(won=won, elapsed=elapsed):
                record_player_duel_result(self.state, won, elapsed)
                self.assertEqual(self.state.achievements['counters']['254'], expected)

    def test_recording_copies_progress_and_preserves_completed_achievements(self):
        progress = ensure(self.state)
        progress['completed']['203'] = 1000
        progress['counters'].update({'5': 3, '8': 3, '6': 0, '254': 20})
        previous = deepcopy(progress)
        record_player_duel_result(self.state, False, 60)
        self.assertEqual(progress, previous)
        self.assertIsNot(self.state.achievements, progress)
        self.assertEqual(self.state.achievements['completed'], {'203': 1000})
        self.assertEqual(self.state.achievements['counters']['5'], 0)
        self.assertEqual(self.state.achievements['counters']['254'], 20)

    def test_schema_accepts_empty_progress_and_rejects_missing_or_extra_fields(self):
        validate({})
        validate(initial())
        progress = initial()
        del progress['titles']
        with self.assertRaisesRegex(ValueError, '成就存档字段错误'):
            validate(progress)
        progress = initial()
        progress['extra'] = {}
        with self.assertRaisesRegex(ValueError, '成就存档字段错误'):
            validate(progress)

    def test_counter_capacity_is_original_ids_with_unsigned_64_bit_values(self):
        progress = initial()
        progress['counters'] = dict.fromkeys(catalog()['requirements'], 0)
        self.assertEqual(len(progress['counters']), 15311)
        validate(progress)
        progress['counters']['extra'] = 0
        with self.assertRaisesRegex(ValueError, '成就存档记录数量错误：counters'):
            validate(progress)
        for value in (0, 2**64 - 1, -1, 2**64, True):
            with self.subTest(value=value):
                progress = initial()
                progress['counters']['8'] = value
                if type(value) is int and 0 <= value < 2**64:
                    validate(progress)
                else:
                    with self.assertRaisesRegex(ValueError, '成就存档记录错误：counters'):
                        validate(progress)

    def test_existing_experience_receipt_limit_rejects_overflow_without_pruning(self):
        progress = initial()
        progress['experience_receipts'] = {
            f'{i:032x}.' + 'a' * 64: [201] for i in range(4096)
        }
        validate(progress)
        receipts = deepcopy(progress['experience_receipts'])
        progress['experience_receipts'][f'{4096:032x}.' + 'a' * 64] = [201]
        with self.assertRaisesRegex(ValueError, '成就阅历回执数量错误'):
            validate(progress)
        self.assertEqual(len(progress['experience_receipts']), 4097)
        self.assertTrue(receipts.items() <= progress['experience_receipts'].items())

    def test_current_loader_preserves_achievement_fields_from_version_248(self):
        with TemporaryDirectory(prefix='achievement-duel-contract-') as folder:
            path = Path(folder) / 'fixture.json'
            store = PurchaseStore(path, 73, {})
            proposed = deepcopy(store.state)
            progress = ensure(proposed)
            progress['completed']['201'] = 1000
            progress['experience_receipts']['a' * 32 + '.' + 'b' * 64] = [201]
            progress['last_login_day'], progress['login_days'] = 20261125, 2
            record_player_duel_result(proposed, True, 30)
            store._commit(proposed)
            expected = deepcopy(store.state.achievements)
            document = json.loads(path.read_bytes())
            document['version'] = 248
            path.write_text(json.dumps(document, ensure_ascii=False), encoding='utf-8')
            cold = PurchaseStore(path, 73, {})
            self.assertEqual(cold.state.achievements, expected)
            cold._commit(deepcopy(cold.state))
            self.assertEqual(PurchaseStore(path, 73, {}).state.achievements, expected)

    def test_failed_save_keeps_committed_streak_and_retry_applies_loss_once(self):
        with TemporaryDirectory(prefix='achievement-duel-contract-') as folder:
            path = Path(folder) / 'fixture.json'
            store = PurchaseStore(path, 73, {})
            proposed = deepcopy(store.state)
            for _ in range(2):
                record_player_duel_result(proposed, True, 45)
            store._commit(proposed)
            before, raw = deepcopy(store.state), path.read_bytes()
            proposed = deepcopy(store.state)
            record_player_duel_result(proposed, False, 25)
            with patch('native_purchase_store._replace_purchase_bytes',
                       side_effect=OSError('duel contract write failed')):
                with self.assertRaisesRegex(OSError, 'duel contract write failed'):
                    store._commit(proposed)
            self.assertEqual(store.state, before)
            self.assertEqual(path.read_bytes(), raw)
            store._commit(proposed)
            cold = PurchaseStore(path, 73, {})
            self.assertEqual(cold.state.achievements['counters'],
                             {'8': 2, '5': 0, '6': 1, '253': 1, '254': 25})


if __name__ == '__main__':
    unittest.main()
