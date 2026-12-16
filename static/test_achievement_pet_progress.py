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
import identity_hunting_pet_catalog as pet_catalog
import identity_hunting_pet_protocol as wire
import identity_pet_propagation as breeding
import identity_pet_propagation_catalog as breeding_catalog
from identity_state import MAX_HISTORY
from identity_transaction import IdentityTransaction
from native_identity_pet_propagation import initial_state, _generation
from native_purchase_store import ItemPolicy, PurchaseError, PurchaseStore


class PetAchievementProgressTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory(prefix='achievement-pet-history-')
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'purchase.json'
        self.actor, self.now = 123, 10000000
        self.role = dict(career=5, level=130)
        self.store = PurchaseStore(self.path, self.actor, {}, wall_clock=lambda: self.now)
        self.blank = deepcopy(self.store.state)
        self.mall = SimpleNamespace(actor=self.actor, store=self.store, _restore=lambda: None)
        self.transaction = IdentityTransaction(self.mall, 'pet-history', schedule=())

    def seed(self, history, counters, activity=None):
        state = deepcopy(self.blank)
        if counters is not None:
            ensure(state)['counters'].update(counters)
        state.identity['history'] = deepcopy(history)
        if activity is not None:
            state.identity['activities']['pet_propagation'] = deepcopy(activity)
        # 写入合法旧档，避免把旧回执当成本次新增玩法事件。
        self.path.write_bytes(self.store._serialize(state))
        self.store = PurchaseStore(self.path, self.actor, {}, wall_clock=lambda: self.now)
        self.mall.store = self.store

    def learning_history(self, count):
        return {
            f'id_{index:064x}': dict(
                operation='pet_learn_skill', command=dict(rid=index, skill_id=10061),
                response=[wire.learn_reply(index, 10061).hex()])
            for index in range(1, count + 1)
        }

    def learning_arguments(self):
        command = dict(rid=9999, skill_id=10061)
        plan = dict(expected_identity=deepcopy(self.store.state.identity),
                    identity=deepcopy(self.store.state.identity),
                    response=[wire.learn_reply(command['rid'], command['skill_id'])])
        return 'pet_learn_skill', command, b'new-pet-skill', plan, self.now

    def twin_ticket(self, index, complete):
        parents = []
        for gender, pet_id in enumerate((30101001, 30101002)):
            resource = pet_catalog.row(pet_id)['original']
            age = int(resource['iLifeTime']) * (int(resource['iChildPercent']) + 2) // 100
            parents.append(dict(
                rid=index * 2 + gender + 1, type_id=pet_id, gender=gender,
                propagate_count=0, birth_time=self.now - age, frozen_time=self.now,
                status_mask=0, purity_value=700))
        owned = {str(parent['rid']): parent for parent in parents}
        for attempt in range(1000):
            token = f'id_{index * 1000 + attempt:064x}'
            quote = breeding.quote_breed(
                owned, parents[0]['rid'], parents[1]['rid'], now=self.now,
                self_propagation=True, free_bag_slots=2, silver_balance=10000,
                token=token, actor=self.actor)
            if len(quote['outputs']) == 2:
                break
        else:
            self.fail('未找到原始繁殖规则可验证的双生回执')
        ticket = dict(
            actor=self.actor, parents=parents, token=token, created_at=self.now,
            status='complete' if complete else 'pending',
            completed_at=self.now if complete else 0,
            completion_receipt=token if complete else '',
            outputs=quote['outputs'] if complete else [], policy=breeding.POLICY,
            source_sha256=breeding_catalog.SOURCE_SHA256, pet_source_sha256=pet_catalog.SOURCE_SHA)
        return _generation(self.actor, parents), ticket, quote

    def assert_progress(self, expected):
        cold = PurchaseStore(self.path, self.actor, self.store.policies, wall_clock=lambda: self.now)
        data = catalog()
        achievement_ids = {'780': '339', '781': '340', '786': '345'}
        for phase, state in (('current', self.store.state), ('cold', cold.state)):
            conditions = Conditions(state, self.role)
            for requirement_id, value in expected.items():
                with self.subTest(phase=phase, requirement=requirement_id):
                    self.assertEqual(conditions.value(data['requirements'][requirement_id]), value)
                    self.assertEqual(conditions.eligible(
                        data['definitions'][achievement_ids[requirement_id]], self.now), value > 0)
        self.assertEqual(cold.state.identity['history'], self.store.state.identity['history'])
        return cold

    def assert_committed_progress(self, arguments, expected):
        previous_history = deepcopy(self.store.state.identity['history'])
        response, committed = self.transaction.commit(*arguments)
        self.assertTrue(committed)
        history = self.store.state.identity['history']
        self.assertEqual(len(history), len(previous_history) + 1)
        self.assertEqual({key: history[key] for key in previous_history}, previous_history)
        saved = self.path.read_bytes()
        self.assertEqual(self.transaction.commit(*arguments), (response, False))
        self.assertEqual(self.path.read_bytes(), saved)
        cold = self.assert_progress(expected)
        mall = SimpleNamespace(actor=self.actor, store=cold, _restore=lambda: None)
        transaction = IdentityTransaction(mall, 'pet-history', schedule=())
        self.assertEqual(transaction.commit(*arguments), (response, False))
        self.assertEqual(self.path.read_bytes(), saved)

    def test_learning_progress_and_eligibility_survive_new_event_replay_and_cold_load(self):
        for count, counters, expected in ((0, None, 1), (0, {'273': 3}, 1),
                                        (3, None, 4), (3, {'273': 3}, 4),
                                        (3, {'273': 3, '786': 1}, 4), (3, {'786': 9}, 10)):
            with self.subTest(history_count=count, counters=counters):
                self.seed(self.learning_history(count), counters)
                self.assert_progress({'786': expected - 1})
                self.assert_committed_progress(self.learning_arguments(), {'786': expected})

    def test_twins_progress_and_eligibility_survive_new_event_replay_and_cold_load(self):
        for count, counters, expected in ((0, None, 1), (0, {'273': 3}, 1),
                                        (2, None, 3), (2, {'273': 3}, 3),
                                        (2, {'780': 1, '781': 1}, 3),
                                        (2, {'780': 9, '781': 9}, 10)):
            with self.subTest(history_count=count, counters=counters):
                activity = initial_state(self.actor)
                history = {}
                for index in range(1, count + 1):
                    key, ticket, quote = self.twin_ticket(index, True)
                    activity['tickets'][key] = ticket
                    history[ticket['completion_receipt']] = dict(
                        operation='pet_propagate', command=dict(male_rid=ticket['parents'][0]['rid'],
                                                               female_rid=ticket['parents'][1]['rid']),
                        response=[wire.prop_reply().hex(), wire.prop_outputs(quote['outputs']).hex()])
                key, ticket, quote = self.twin_ticket(count + 1, False)
                activity['tickets'][key] = ticket
                self.seed(history, counters, activity)
                self.assert_progress({'780': expected - 1, '781': expected - 1})
                identity = deepcopy(self.store.state.identity)
                raw = b'new-twin-settlement'
                completed = identity['activities']['pet_propagation']['tickets'][key]
                completed.update(status='complete', completed_at=self.now, outputs=quote['outputs'],
                                 completion_receipt=self.transaction.token('pet_propagate', raw))
                command = dict(male_rid=ticket['parents'][0]['rid'],
                               female_rid=ticket['parents'][1]['rid'])
                for grant in quote['cage_grants']:
                    self.store.policies[grant['template_id']] = ItemPolicy('normal', allowed_flags=(1,))
                plan = dict(expected_identity=deepcopy(self.store.state.identity), identity=identity,
                            pet_cages=quote['cage_grants'],
                            response=[wire.prop_reply(), wire.prop_outputs(quote['outputs'])])
                arguments = 'pet_propagate', command, raw, plan, self.now
                self.assert_committed_progress(arguments, {'780': expected, '781': expected})

    def test_failed_learning_keeps_old_history_and_retry_counts_once(self):
        self.seed(self.learning_history(3), {'273': 3})
        arguments = self.learning_arguments()
        before, saved = deepcopy(self.store.state), self.path.read_bytes()
        with patch('native_purchase_store.os.replace', side_effect=OSError('pet disk')):
            with self.assertRaisesRegex(OSError, 'pet disk'):
                self.transaction.commit(*arguments)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertIsNone(self.transaction.previous(*arguments[:3]))
        self.assert_progress({'786': 3})
        self.assert_committed_progress(arguments, {'786': 4})

    def test_history_limit_rejects_new_work_without_pruning_or_blocking_replay(self):
        self.seed(self.learning_history(MAX_HISTORY - 1), None)
        self.assert_progress({'786': MAX_HISTORY - 1})
        arguments = self.learning_arguments()
        self.assert_committed_progress(arguments, {'786': MAX_HISTORY})
        history = deepcopy(self.store.state.identity['history'])
        saved = self.path.read_bytes()
        newer = list(self.learning_arguments())
        newer[2] = b'another-pet-skill'
        with self.assertRaisesRegex(PurchaseError, 'Identity receipts full'):
            self.transaction.commit(*newer)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.store.state.identity['history'], history)
        self.assertEqual(len(self.store.state.identity['history']), MAX_HISTORY)
        self.assert_progress({'786': MAX_HISTORY})


if __name__ == '__main__':
    unittest.main()
