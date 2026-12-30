import sys
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from achievement_catalog import catalog
from achievement_progress import Conditions
from achievement_state import ensure
from identity_assassination import initial_state
from identity_assassination_protocol import fight_finish
from identity_transaction import IdentityTransaction
from native_achievements import Achievements, initial_packets
from native_purchase_store import PurchaseStore, State


class AssassinationAchievementProgressTests(unittest.TestCase):
    def setUp(self):
        self.state = State([], {0: (100, 100), 1: (100, 100)}, {}, {}, {})
        self.state.achievements['counters'] = {'273': 3}
        operations = ('assassination_success', 'assassination_success',
                      'assassination_expired', 'assassination_failure')
        self.state.identity['history'] = {
            'id_' + f'{index:064x}': dict(
                operation=operation,
                command={'token': str(index)},
                response=['00000000'])
            for index, operation in enumerate(operations, 1)
        }

    def set_outcomes(self, *outcomes):
        activity = initial_state()
        activity['completed'] = {
            f'contract-{index + 1}': dict(
                at=1000, serial=(index * 37) % 101 + 1, outcome=outcome)
            for index, outcome in enumerate(outcomes)
        }
        self.state.identity['activities']['assassination'] = activity

    def test_consecutive_success_uses_ordered_terminal_receipts(self):
        requirements = catalog()['requirements']
        achievement = catalog()['definitions']['306']
        role = dict(career=5, level=130)
        self.state.achievements['counters']['274'] = 9
        self.assertEqual(Conditions(self.state, role).value(requirements['274']), 9)

        for failure in ('giveup', 'expired', 'context_lost', 'restart'):
            with self.subTest(failure=failure):
                self.set_outcomes('success', 'success', 'success', failure)
                conditions = Conditions(self.state, role)
                self.assertEqual(conditions.value(requirements['274']), 0)
                self.assertFalse(conditions.eligible(achievement, 1000))

        self.set_outcomes('success', 'giveup', 'success', 'success')
        conditions = Conditions(self.state, role)
        self.assertEqual(conditions.value(requirements['274']), 2)
        self.assertFalse(conditions.eligible(achievement, 1000))
        self.set_outcomes('success', 'giveup', 'success', 'success', 'success')
        conditions = Conditions(self.state, role)
        self.assertEqual(conditions.value(requirements['274']), 3)
        self.assertTrue(conditions.eligible(achievement, 1000))

    def test_existing_counter_and_terminal_successes_do_not_add(self):
        role = dict(career=5, level=130)
        requirement = catalog()['requirements']['274']
        with TemporaryDirectory(prefix='assassination-274-') as directory:
            path = Path(directory) / 'purchase.json'
            store = PurchaseStore(path, 123, {}, wall_clock=lambda: 1000)
            draft = deepcopy(store.state)
            ensure(draft)['counters']['274'] = 9
            activity = initial_state()
            activity['completed'] = {
                'z-existing': dict(at=1000, serial=90, outcome='success'),
                'a-existing': dict(at=1000, serial=7, outcome='success'),
            }
            draft.identity['activities']['assassination'] = activity
            # 模拟既有旧档，历史回执不属于本次新增事务。
            path.write_bytes(store._serialize(draft))
            store = PurchaseStore(path, 123, {}, wall_clock=lambda: 1000)
            conditions = Conditions(store.state, role)
            self.assertEqual(conditions.value(requirement), 9)
            self.assertFalse(conditions.eligible(catalog()['definitions']['2222'], 1000))

            store._commit(deepcopy(store.state))
            self.assertEqual(store.state.achievements['counters']['274'], 9)
            draft = deepcopy(store.state)
            draft.identity['activities']['assassination']['completed']['new-success'] = dict(
                at=1000, serial=3, outcome='success')
            store._commit(draft)
            self.assertEqual(store.state.achievements['counters']['274'], 10)
            saved = path.read_bytes()
            store._commit(deepcopy(store.state))
            self.assertEqual(path.read_bytes(), saved)
            cold = PurchaseStore(path, 123, {}, wall_clock=lambda: 1000)
            self.assertEqual(cold.state.achievements['counters']['274'], 10)
            self.assertEqual(Conditions(cold.state, role).value(requirement), 10)

    def test_first_success_preserves_legacy_streak_after_replay_and_cold_load(self):
        role = dict(career=5, level=130)
        requirement = catalog()['requirements']['274']
        achievement = catalog()['definitions']['306']
        with TemporaryDirectory(prefix='assassination-274-') as directory:
            path = Path(directory) / 'purchase.json'
            store = PurchaseStore(path, 123, {}, wall_clock=lambda: 1000)
            draft = deepcopy(store.state)
            ensure(draft)['counters']['274'] = 2
            store._commit(draft)
            self.assertEqual(Conditions(store.state, role).value(requirement), 2)

            mall = SimpleNamespace(store=store, actor=123, _restore=lambda: None)
            transaction = IdentityTransaction(mall, 'legacy-streak', schedule=())
            identity = deepcopy(store.state.identity)
            activity = initial_state()
            activity['completed']['first-success'] = dict(at=1000, serial=99, outcome='success')
            identity['activities']['assassination'] = activity
            command = dict(token='first-success', outcome='success')
            plan = dict(expected_identity=deepcopy(store.state.identity), identity=identity,
                        response=[fight_finish(99, 1)])
            arguments = ('assassination_success', command, b'first-success:success', plan, 1000)
            before = deepcopy(store.state)
            saved = path.read_bytes()
            persisted_digest = store.persisted_sha256
            with patch('native_purchase_store.os.replace', side_effect=OSError('disk')) as replace:
                with self.assertRaisesRegex(OSError, 'disk'):
                    transaction.commit(*arguments)
                replace.assert_called_once()
            self.assertEqual(store.state, before)
            self.assertEqual(path.read_bytes(), saved)
            self.assertEqual(store.persisted_sha256, persisted_digest)
            self.assertIsNone(transaction.previous(*arguments[:3]))
            cold = PurchaseStore(path, 123, {}, wall_clock=lambda: 1000)
            self.assertEqual(cold.state.achievements['counters']['274'], 2)
            self.assertEqual(Conditions(cold.state, role).value(requirement), 2)

            response, committed = transaction.commit(*arguments)
            self.assertTrue(committed)
            self.assertEqual(store.state.achievements['counters']['274'], 3)
            self.assertEqual(len(store.state.identity['activities']['assassination']['completed']), 1)
            self.assertEqual(len(store.state.identity['history']), len(before.identity['history']) + 1)
            phases = {'committed': store.state}
            saved = path.read_bytes()
            self.assertEqual(transaction.commit(*arguments), (response, False))
            self.assertEqual(path.read_bytes(), saved)
            phases['replayed'] = store.state
            phases['cold'] = PurchaseStore(path, 123, {}, wall_clock=lambda: 1000).state

            for phase, state in phases.items():
                with self.subTest(phase=phase):
                    self.assertEqual(state.achievements['counters']['274'], 3)
                    conditions = Conditions(state, role)
                    self.assertEqual(conditions.value(requirement), 3)
                    self.assertTrue(conditions.eligible(achievement, 1000))

    def test_terminal_order_and_failure_replay_survive_cold_load(self):
        role = dict(career=5, level=130)
        requirement = catalog()['requirements']['274']
        with TemporaryDirectory(prefix='assassination-274-') as directory:
            path = Path(directory) / 'purchase.json'
            store = PurchaseStore(path, 123, {}, wall_clock=lambda: 1000)
            mall = SimpleNamespace(store=store, actor=123, _restore=lambda: None)
            transaction = IdentityTransaction(mall, 'ordered-streak', schedule=())
            outcomes = (('q-success', 7, 'success', 1),
                        ('b-success', 90, 'success', 2),
                        ('z-failure', 99, 'giveup', 0),
                        ('m-success', 2, 'success', 1),
                        ('a-success', 5, 'success', 2),
                        ('c-success', 3, 'success', 3))
            for token, serial, outcome, expected in outcomes:
                identity = deepcopy(store.state.identity)
                activity = identity['activities'].setdefault('assassination', initial_state())
                activity['completed'][token] = dict(at=1000, serial=serial, outcome=outcome)
                command = dict(token=token, outcome=outcome)
                plan = dict(expected_identity=deepcopy(store.state.identity), identity=identity,
                            response=[fight_finish(serial, int(outcome == 'success'))])
                arguments = ('assassination_' + outcome, command,
                             (token + ':' + outcome).encode(), plan, 1000)
                response, committed = transaction.commit(*arguments)
                self.assertTrue(committed)
                self.assertEqual(Conditions(store.state, role).value(requirement), expected)
                if outcome == 'giveup':
                    failure_arguments, failure_response = arguments, response

            cold = PurchaseStore(path, 123, {}, wall_clock=lambda: 1000)
            self.assertEqual(list(cold.state.identity['activities']['assassination']['completed']),
                             [token for token, _, _, _ in outcomes])
            self.assertEqual(Conditions(cold.state, role).value(requirement), 3)
            mall.store = cold
            transaction = IdentityTransaction(mall, 'ordered-streak', schedule=())
            saved = path.read_bytes()
            self.assertEqual(transaction.commit(*failure_arguments), (failure_response, False))
            self.assertEqual(path.read_bytes(), saved)
            conditions = Conditions(cold.state, role)
            self.assertEqual(conditions.value(requirement), 3)
            self.assertTrue(conditions.eligible(catalog()['definitions']['306'], 1000))

    def test_only_committed_npc_success_receipts_restore_matching_conditions(self):
        requirements = catalog()['requirements']
        conditions = Conditions(self.state, dict(career=5, level=130))

        self.assertEqual(conditions.value(requirements['273']), 3)
        self.assertEqual(conditions.value(requirements['805']), 2)
        self.assertEqual(conditions.value(requirements['21036']), 2)
        self.assertIsNone(conditions.value(requirements['21035']))
        self.assertTrue(conditions.eligible(catalog()['definitions']['304'], 0))
        self.assertTrue(conditions.eligible(catalog()['definitions']['384'], 0))
        self.assertIn(273, conditions.ready(0))
        self.assertIn(805, conditions.ready(0))
        self.assertEqual(self.state.achievements['counters'], {'273': 3})

    def test_restored_progress_is_sent_in_initial_and_incremental_sync(self):
        role = dict(career=5, level=130, model='00000000')
        self.set_outcomes('success', 'expired', 'success', 'success', 'success')
        initial = next(packet for packet in initial_packets(self.state, role, now=1000)
                       if int.from_bytes(packet[4:8], 'big') == 0x1d6b)
        completed_count = int.from_bytes(initial[20:24], 'big')
        offset = 24 + completed_count * 8
        level_count = int.from_bytes(initial[offset:offset + 4], 'big', signed=True)
        offset += 4 + level_count * 12
        requirement_count = int.from_bytes(initial[offset:offset + 4], 'big')
        offset += 4
        initial_values = {}
        for _ in range(requirement_count):
            requirement_id = int.from_bytes(initial[offset:offset + 4], 'big')
            wide = int.from_bytes(initial[offset + 4:offset + 8], 'big')
            width = 8 if wide else 4
            initial_values[requirement_id] = int.from_bytes(initial[offset + 8:offset + 8 + width], 'big')
            offset += 8 + width

        self.assertEqual(initial_values[273], 3)
        self.assertEqual(initial_values[274], 3)
        self.assertEqual(initial_values[805], 2)
        store = SimpleNamespace(actor=123, state=self.state, wall_clock=lambda: 1000)
        coordinator = SimpleNamespace(
            scene_ready=True,
            cultivation=SimpleNamespace(_condition_state_sent=True),
            active=[None, None, SimpleNamespace(store=store)],
            role=role,
            profile=dict(_ratings=dict(gongli=0, zhanli=0), fight=[0] * 169),
            social=SimpleNamespace(achievement_family_context=lambda: (0, (False, False))),
            fitting_lottery=SimpleNamespace(
                shop=SimpleNamespace(completed_achievements=lambda: {})))
        service = Achievements(coordinator, lambda *args, **kwargs: None)
        packets = service.sync(force=True)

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

        self.assertEqual(values[273], 3)
        self.assertEqual(values[274], 3)
        self.assertEqual(values[805], 2)
        self.assertTrue({273, 274, 805}.issubset(refreshed))

        self.set_outcomes('success', 'expired', 'success', 'success', 'success', 'giveup')
        cleared = [packet for packet in service.sync(force=True)
                   if int.from_bytes(packet[4:8], 'big') == 0x1d6c
                   and int.from_bytes(packet[12:16], 'big') == 274]
        self.assertEqual(len(cleared), 1)
        self.assertEqual(int.from_bytes(cleared[0][20:24], 'big'), 0)
        self.assertNotIn(274, service.ready)


if __name__ == '__main__':
    unittest.main()
