"""临时档验证：帮派领取与照片快照不能替代盟会俸禄或心像来源。"""
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


BLOCKED_ACCESSES = []


def audit(event, args):
    blocked = None
    if event == 'import' and args[0].split('.')[0] == 'current_listen_static':
        blocked = args[0]
    elif event == 'open' and isinstance(args[0], (str, bytes, os.PathLike)):
        path = Path(os.fsdecode(args[0]))
        if path.suffix.lower() in {'.exe', '.dll', '.bin', '.dat'}:
            blocked = str(path)
    if blocked is not None:
        BLOCKED_ACCESSES.append(blocked)
        raise PermissionError('SOURCE_AUDIT_BLOCKED: ' + blocked)


sys.addaudithook(audit)

from achievement_catalog import catalog
from achievement_progress import Conditions
import family_health
from family_salary_rewards import salary
from native_island_effigy import apply_rules, unlock
from native_items import NormalItem
from native_purchase_store import ItemPolicy, PurchaseStore
from native_role_store import save_roles
from native_social import NativeSocial, SocialError
from role_appearance_store import store_path


class SalaryMindSourceAuditTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='achievement_salary_mind_')
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.actor = 281475032260657
        self.role = dict(actor_id=self.actor, name='审计角色', model=bytes(264).hex(),
                         career=5, level=150, map_id=10001, map_x=0, map_y=0, create_time=1)
        save_roles(root / 'offline_roles.json', [self.role])
        config = salary(self.role['level'])
        rewards = {config['nItemID3'], config['nHealthRewardItemID'], 20251034}
        rewards.update(template for tier in family_health.rules()['tiers']
                       for template, _ in tier['salary_items'])
        self.policies = {template: ItemPolicy('normal', 9999, allowed_flags=(0, 1))
                         for template in rewards | {2002063}}
        self.store = PurchaseStore(store_path(root, self.actor), self.actor, self.policies,
                                   initial_items=[NormalItem(2002063, 1000, 2, 0, flags=1)],
                                   initial_wallets=dict(bound_silver=1000000, silver=200000, points=25),
                                   wall_clock=lambda: 1800000000)
        mall = SimpleNamespace(store=self.store, actor=self.actor, nonce='salary-mind-audit',
                               snapshot_packets=lambda state=None: [])
        self.social = NativeSocial(mall, self.role, lambda *args, **kwargs: None)
        self.social.join_alliance(self.actor, 5)
        self.social.create_family(self.actor, dict(name='审计帮派', word='审', logo=1, npc=0),
                                  request_key='a' * 64)
        self.requirements = catalog()['requirements']

    def cold(self):
        return PurchaseStore(self.store.path, self.actor, self.policies, wall_clock=lambda: 1800000000)

    def conditions(self, store):
        return Conditions(store.state, self.role)

    def tearDown(self):
        self.assertEqual(BLOCKED_ACCESSES, [])

    def test_own_family_salary_success_replay_and_cold_load_do_not_claim_alliance_salary(self):
        self.assertEqual(self.store.state.social['alliance_id'], 5)
        self.social.claim_salary()
        saved = self.store.path.read_bytes()
        self.assertEqual(json.loads(saved)['actor_id'], self.actor)
        cold = self.cold()
        self.assertGreater(cold.state.social['salary_day'], 0)
        family = f"{cold.state.social['family_id']:016x}"
        self.assertGreater(cold.state.social['salary_contributions'][family], 0)
        self.assertEqual(cold.state.items, self.store.state.items)
        self.assertEqual(cold.state.wallets, self.store.state.wallets)
        self.assertEqual(self.conditions(cold).value(self.requirements['366']), 1)
        self.assertIsNone(self.conditions(cold).value(self.requirements['726']))
        with self.assertRaisesRegex(SocialError, '今日已领取帮派俸禄'):
            self.social.claim_salary()
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertIsNone(self.conditions(self.store).value(self.requirements['726']))

    def test_failed_family_salary_commit_then_retry_does_not_create_alliance_receipt(self):
        saved = self.store.path.read_bytes()
        before = deepcopy(self.store.state)
        with patch('native_purchase_store._replace_purchase_bytes',
                   side_effect=OSError('salary source audit save failed')):
            with self.assertRaisesRegex(OSError, 'salary source audit save failed'):
                self.social.claim_salary()
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.conditions(self.cold()).value(self.requirements['366']), 0)
        self.assertIsNone(self.conditions(self.cold()).value(self.requirements['726']))
        self.social.claim_salary()
        cold = self.cold()
        self.assertEqual(self.conditions(cold).value(self.requirements['366']), 1)
        self.assertIsNone(self.conditions(cold).value(self.requirements['726']))

    def test_persisted_photo_ids_do_not_prove_mind_unlock_collection_or_upgrade(self):
        requirements = [row for row in self.requirements.values()
                        if row['eAchvReqType'] in (355, 356)]
        self.assertEqual({row['eAchvReqType'] for row in requirements}, {355, 356})
        ids = {row['iAchvReqParam2'] for row in requirements if row['iAchvReqParam2']}
        snapshots = {str(rid): dict(key='source-audit-photo', shown=1) for rid in ids}
        draft = deepcopy(self.store.state)
        draft.charm = dict(progress=[], levels={}, pins={}, snapshots=snapshots)
        self.store._commit(draft)
        saved = self.store.path.read_bytes()
        cold = self.cold()
        self.assertEqual(cold.state.charm['snapshots'], snapshots)
        conditions = self.conditions(cold)
        for requirement in requirements:
            with self.subTest(requirement=requirement['dwAchvReqId']):
                expected = None if requirement['eAchvReqType'] == 355 else 0
                self.assertEqual(conditions.value(requirement), expected)
        self.assertEqual(self.store.path.read_bytes(), saved)

    def test_mind_unlock_counts_recover_from_saved_facts_without_writing(self):
        rules = dict(items={}, unsupported={})
        apply_rules(rules)
        draft = deepcopy(self.store.state)
        unlock(draft, rules['items']['10530038']['effigy'])
        unlock(draft, rules['items']['10530060']['effigy'])
        self.store._commit(draft)

        saved = self.cold().state
        self.assertEqual(saved.effigy['unlocked'], [[0, 2], [3, 1]])
        for key in ('7847', '7849', '7871'):
            self.assertEqual(saved.achievements['counters'].pop(key), 1)

        higher = deepcopy(saved)
        higher.achievements['counters']['7847'] = 5
        legacy = deepcopy(higher)
        legacy.effigy = {}
        legacy.achievements['counters']['7872'] = 0

        recovered = {'7847': 1, '7848': None, '7849': 1, '7871': 1, '7872': None}
        for label, state, expected in (
            ('uncached_unlocks', saved, recovered),
            ('higher_cached_count', higher, recovered | {'7847': 5}),
            ('legacy_without_unlocks', legacy, {'7847': 5, '7848': None, '7849': None, '7871': None, '7872': 0}),
        ):
            with self.subTest(save=label):
                serialized = self.store._serialize(state)
                self.store.path.write_bytes(serialized)
                with patch('native_purchase_store._replace_purchase_bytes') as write:
                    cold = self.cold()
                    conditions = self.conditions(cold)
                    actual = {key: conditions.value(self.requirements[key]) for key in expected}
                write.assert_not_called()
                self.assertEqual(cold.state.achievements['counters'], state.achievements['counters'])
                self.assertEqual(self.store.path.read_bytes(), serialized)
                self.assertEqual(actual, expected)
