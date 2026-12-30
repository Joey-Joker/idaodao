"""成就投影审计；只用内存状态和临时档，不接触角色工作档。

运行：E:/Python315/python.exe -B -m unittest static.test_achievement_projection_audit_20261128 -v
"""
from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(CORE), str(CORE / 'static'), str(CORE / 'static' / 'identity')]

from achievement_catalog import catalog
from achievement_progress import Conditions, completed, levels, totals
import identity_hunting_pet_protocol as pet_wire
from identity_transaction import IdentityTransaction
from native_achievements import initial_packets
from native_purchase_store import PurchaseError, PurchaseStore, State


ROLE = dict(actor_id=73, career=5, level=130, model='00000000')
NOW = 1795838400


class AchievementProjectionAuditTests(unittest.TestCase):
    def setUp(self):
        self.state = State([], {0: (100, 100), 1: (100, 100)}, {}, {}, {})

    def test_completed_views_deduplicate_points_and_preserve_timestamp_priority(self):
        state = self.state
        state.wardrobe_achievements = {101: 11, 102: 12}
        state.gongli_achievements = {102: 22, 103: 23}
        state.sailing_achievements = {103: 33, 104: 34}
        state.achievements = dict(completed={'104': 44, '105': 45})
        other = {101: 1, 106: 6}
        before, other_before = deepcopy(state), other.copy()

        self.assertEqual(completed(state, other),
                         {101: 11, 102: 22, 103: 33, 104: 44, 105: 45, 106: 6})
        definitions = catalog()['definitions']
        rows = [definitions[str(aid)] for aid in range(101, 107)]
        self.assertEqual(totals(state, other),
                         (sum(row['dwAchvPoint'] for row in rows),
                          sum(row['iAchvScore'] for row in rows)))
        self.assertEqual(Conditions(state, ROLE, other=other).value(
            catalog()['requirements']['413']), totals(state, other)[0])
        ranks = levels(state, other)
        self.assertEqual([rank[2] for rank in ranks],
                         [sum(row['dwAchvPoint'] for row in rows
                              if row['eAchvLineType'] == line) for line in range(4)])
        self.assertEqual(state, before)
        self.assertEqual(other, other_before)

    def test_external_completion_points_match_type13_and_initial_packet(self):
        # other是当前角色已存进度的补充完成视图，与本角色记录合并去重。
        self.state.achievements = dict(completed={'101': NOW})
        for other, expected in ((None, 25), ({}, 25), ({101: NOW - 1}, 25),
                                ({101: NOW - 1, 102: NOW}, 50)):
            with self.subTest(other=other):
                before, other_before = deepcopy(self.state), deepcopy(other)
                values = {}
                packets = initial_packets(self.state, ROLE, other=other, now=NOW,
                                          condition_values=values)
                initial = next(packet for packet in packets
                               if int.from_bytes(packet[4:8], 'big') == 0x1d6b)
                self.assertEqual(int.from_bytes(initial[12:16], 'big'), expected)
                self.assertEqual(Conditions(self.state, ROLE, other=other).value(
                    catalog()['requirements']['413']), expected)
                self.assertEqual(values[413], expected)
                self.assertEqual(self.state, before)
                self.assertEqual(other, other_before)

    def test_receipt_lower_bound_keeps_higher_counter_and_projection_is_readonly(self):
        self.state.identity['history'] = {
            'first': dict(operation='treasure_single', command=dict(count=3)),
            'second': dict(operation='treasure_single', command=dict(count=4)),
            'scan': dict(operation='treasure_scan', command=dict(count=100)),
        }
        requirements = catalog()['requirements']
        for saved, expected in ((None, 7), (2, 7), (7, 7), (20, 20)):
            with self.subTest(saved=saved):
                self.state.achievements = dict(counters={} if saved is None else {'269': saved})
                before = deepcopy(self.state)
                conditions = Conditions(self.state, ROLE)
                self.assertEqual(conditions.value(requirements['269']), expected)
                self.assertEqual(conditions.value(requirements['21034']), 7)
                self.assertEqual(conditions.value(requirements['269']), expected)
                self.assertEqual(self.state, before)

    def test_conditional_and_timed_rows_do_not_infer_unqualified_events(self):
        self.state.identity['history'] = {
            'dig': dict(operation='treasure_single', command=dict(count=20))}
        self.state.achievements = dict(counters={'269': 9})
        base = catalog()['requirements']['269']
        before = deepcopy(self.state)
        self.assertEqual(Conditions(self.state, ROLE).value(base), 20)
        conditional = dict(base, achvReqCondition='audit_condition')
        self.assertEqual(Conditions(self.state, ROLE).value(conditional), 9)
        self.assertIsNone(Conditions(self.state, ROLE).value(dict(base, eTimeType=1)))
        self.assertEqual(self.state, before)


class AchievementProjectionTransactionAuditTests(unittest.TestCase):
    def setUp(self):
        root = self.enterContext(TemporaryDirectory(prefix='achievement-projection-audit-'))
        self.path = Path(root) / 'role.json'
        self.store = PurchaseStore(self.path, ROLE['actor_id'], {}, wall_clock=lambda: NOW)
        self.store._commit(deepcopy(self.store.state))
        self.mall = SimpleNamespace(actor=ROLE['actor_id'], store=self.store, _restore=lambda: None)
        self.transaction = IdentityTransaction(self.mall, 'projection-audit', schedule=())

    def arguments(self, store=None, *, sequence=1):
        store = self.store if store is None else store
        command = dict(rid=9999, skill_id=10061)
        plan = dict(expected_identity=deepcopy(store.state.identity),
                    identity=deepcopy(store.state.identity),
                    response=[pet_wire.learn_reply(command['rid'], command['skill_id'])])
        return ('pet_learn_skill', command, f'audit-learning-{sequence}'.encode(), plan, NOW)

    def cold(self):
        return PurchaseStore(self.path, ROLE['actor_id'], {}, wall_clock=lambda: NOW)

    def value(self, store):
        return Conditions(store.state, ROLE).value(catalog()['requirements']['786'])

    def test_success_replay_and_cold_load_publish_one_event(self):
        arguments = self.arguments()
        replies, committed = self.transaction.commit(*arguments)
        self.assertTrue(committed)
        self.assertEqual(self.value(self.store), 1)
        before, saved = deepcopy(self.store.state), self.path.read_bytes()
        self.assertEqual(self.transaction.commit(*arguments), (replies, False))
        cold = self.cold()
        self.assertEqual(self.value(cold), 1)
        self.assertEqual(cold.state.identity['history'], before.identity['history'])
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.store.state, before)

    def test_disk_error_is_visible_and_retry_does_not_duplicate_progress(self):
        arguments = self.arguments()
        before, saved = deepcopy(self.store.state), self.path.read_bytes()
        with patch('native_purchase_store.os.replace', side_effect=OSError('projection audit disk')):
            with self.assertRaisesRegex(OSError, 'projection audit disk'):
                self.transaction.commit(*arguments)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.value(self.cold()), 0)
        self.assertIsNone(self.transaction.previous(*arguments[:3]))
        self.assertTrue(self.transaction.commit(*arguments)[1])
        self.assertEqual(self.value(self.cold()), 1)

    def test_stale_store_rejects_receipt_hit_and_miss_before_changing_projection(self):
        arguments = self.arguments()
        self.assertTrue(self.transaction.commit(*arguments)[1])
        fresh = self.cold()
        fresh_mall = SimpleNamespace(actor=ROLE['actor_id'], store=fresh, _restore=lambda: None)
        writer = IdentityTransaction(fresh_mall, 'projection-audit', schedule=())
        self.assertTrue(writer.commit(*self.arguments(fresh, sequence=2))[1])
        before, saved = deepcopy(self.store.state), self.path.read_bytes()
        for attempt in (arguments, self.arguments(sequence=3)):
            with self.subTest(receipt=attempt[2]):
                with self.assertRaises(PurchaseError):
                    self.transaction.previous(*attempt[:3])
                with self.assertRaises(PurchaseError):
                    self.transaction.commit(*attempt)
                self.assertEqual(self.store.state, before)
                self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.value(self.store), 1)
        self.assertEqual(self.value(self.cold()), 2)

    def test_unexpected_guard_error_is_not_converted_to_business_failure(self):
        arguments = self.arguments()
        before, saved = deepcopy(self.store.state), self.path.read_bytes()
        with patch.object(self.store, 'assert_current_save',
                          side_effect=RuntimeError('projection audit guard')):
            with self.assertRaisesRegex(RuntimeError, 'projection audit guard'):
                self.transaction.previous(*arguments[:3])
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)


if __name__ == '__main__':
    unittest.main()
