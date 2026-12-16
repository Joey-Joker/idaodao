"""三款原缓存礼盒：完整票值、明确绑定、使用约束和漂移拒绝。"""
from collections import Counter
from copy import deepcopy
from pathlib import Path
from unittest.mock import Mock, patch
import json
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gift_catalog import load_catalog, reward_grants
import gift_cached_random_rules as cached


ROOT = Path(__file__).resolve().parents[1]
DECODED_SOURCE = ROOT / 'static/gifts/npc401_resources_20261112/NpcDropTableClient_Retail_rows.json'
POLICY_SOURCE = ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json'
ROW_SOURCE = ROOT / 'static/gifts/item_gift_rows.json'
SOURCES = {1000724: (9517, 200), 1000725: (9518, 200), 2490098: (9782, 50)}
BLUE = (110103, 110203, 110303, 110403, 110503, 110601, 110701, 110801, 110901,
        120103, 120203, 120303, 120403, 120503, 120601, 120701, 120801, 120901, 121001,
        130103, 130203, 130303, 130403, 130503, 130601, 130701, 130801, 130901, 131001, 131101, 131201)
PURPLE = (110602, 110702, 110802, 110902, 120602, 120702, 120802, 120902, 121002,
          130602, 130702, 130802, 130902, 131002, 131102, 131202)
DYE = ((2490091, 1, 81), (2490091, 3, 200), (2490091, 5, 44),
       (2490092, 1, 60), (2490094, 1, 10), (2490093, 1, 5))


def compile_fixture(row, items, policies, pool):
    audit = dict(item_policies=policies, npc_drop_client=dict(matches=[]))
    return cached.compile_cached(row, items, audit, decoded_pools={pool['m_nId']: pool})


class CachedRuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
        all_items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
        all_policies = json.loads(POLICY_SOURCE.read_bytes())
        pool_ids = {definition[0] for definition in SOURCES.values()}
        cls.pools = {pool['m_nId']: pool for pool in json.loads(DECODED_SOURCE.read_bytes())
                     if pool['m_nId'] in pool_ids}
        targets = {str(node['m_nItemId']) for pool in cls.pools.values()
                   for parcel in pool['m_vecNpcDropParcels']
                   for group in parcel['m_vecNpcDropItemGroups'] for node in group['m_vecNpcDropItems']}
        keys = targets | set(map(str, SOURCES))
        cls.rows = {tid: deepcopy(rows[str(tid)]) for tid in SOURCES}
        cls.items = {key: deepcopy(all_items[key]) for key in keys}
        cls.policies = {key: deepcopy(all_policies[key]) for key in keys}
        cls.rules = {tid: compile_fixture(deepcopy(cls.rows[tid]), deepcopy(cls.items),
                                          deepcopy(cls.policies), deepcopy(cls.pools[pool_id]))
                     for tid, (pool_id, _) in SOURCES.items()}

    def fixture(self, tid):
        pool_id, _ = SOURCES[tid]
        return deepcopy(self.rows[tid]), deepcopy(self.items), deepcopy(self.policies), deepcopy(self.pools[pool_id])

    def assert_registration_rejects(self, source, document, message):
        raw = json.dumps(document, ensure_ascii=False).encode('utf-8')
        read_bytes = Path.read_bytes
        intercepted = []

        def read(path):
            if path == source:
                intercepted.append(path)
                return raw
            return read_bytes(path)

        with patch.object(Path, 'read_bytes', read):
            with self.assertRaisesRegex(ValueError, message):
                cached.apply_cached_rules(dict(items={}, unsupported={}))
        self.assertEqual(intercepted, [source])

    def test_complete_sources_keep_minimum_batch_cooldown_and_native_mode(self):
        for tid, (pool_id, cooldown) in SOURCES.items():
            with self.subTest(source=tid):
                row, rule = self.rows[tid], self.rules[tid]
                self.assertEqual(row['other_effect'], f'LuaActorUseRandomBox({pool_id})')
                self.assertEqual(rule['script'], row['other_effect'])
                self.assertEqual((rule['mode'], rule['min_level'], rule['max_level'],
                                  rule['batch_max'], rule['cooldown_ms'], rule['binding']),
                                 ('native_cached_random', 1, 0, 1, cooldown, 2))
                self.assertEqual((rule['grants'], rule['wallet_grants']), ([], []))
                self.assertNotIn('progress_key', rule)
                self.assertNotIn('progressive_choices', rule)
                pool, = rule['cached_pools']
                self.assertEqual(pool['pool_id'], pool_id)
                group, = pool['groups']
                self.assertEqual((group['parcel_index'], group['group_index'], group['rounds'], group['probability']),
                                 (0, 0, 1, dict(numerator=1, denominator=1)))

    def test_catalog_registers_all_three_complete_rules(self):
        catalog = load_catalog()
        for tid in SOURCES:
            with self.subTest(source=tid):
                self.assertIsNone(catalog['unsupported'].get(str(tid)))
                self.assertEqual(catalog['items'].get(str(tid)), self.rules[tid])

    def test_blue_and_purple_keep_all_original_equal_weight_choices(self):
        for tid, targets in ((1000724, BLUE), (1000725, PURPLE)):
            with self.subTest(source=tid):
                group, = self.rules[tid]['cached_pools'][0]['groups']
                self.assertEqual((group['total_weight'], len(group['choices'])), (len(targets), len(targets)))
                self.assertEqual(group['choices'], [dict(
                    index=index, weight=1, grants=[dict(template_id=target, count=1, bound=True, binding=0)])
                    for index, target in enumerate(targets)])
                self.assertEqual({g['template_id'] for g in reward_grants(self.rules[tid])}, set(targets))

    def test_dye_preserves_six_weights_three_counts_and_other_three_rewards(self):
        group, = self.rules[2490098]['cached_pools'][0]['groups']
        self.assertEqual(group['total_weight'], 400)
        self.assertEqual(group['choices'], [dict(index=index, weight=weight, grants=[dict(
            template_id=target, count=count, bound=True, binding=2 if target in (2490091, 2490092) else 0)])
            for index, (target, count, weight) in enumerate(DYE)])

    def test_every_blue_and_purple_ticket_maps_to_exact_original_item(self):
        for tid, targets in ((1000724, BLUE), (1000725, PURPLE)):
            pool_id, _ = SOURCES[tid]
            for ticket, target in enumerate(targets):
                with self.subTest(source=tid, ticket=ticket):
                    random = Mock(return_value=ticket)
                    planned, outcomes, wallets = cached.draw_cached(self.rules[tid], random, include_wallets=True)
                    random.assert_called_once_with(len(targets))
                    self.assertEqual(planned, [(dict(template_id=target, count=1, bound=True, binding=0), 1)])
                    self.assertEqual(outcomes, [dict(pool_id=pool_id, parcel_index=0, group_index=0, item_index=ticket)])
                    self.assertEqual(wallets, [])

    def test_all_400_dye_tickets_include_every_branch_boundary_and_exact_quantity(self):
        occurrences, totals = Counter(), Counter()
        lower = 0
        for index, (target, count, weight) in enumerate(DYE):
            for ticket in range(lower, lower + weight):
                with self.subTest(branch=index, ticket=ticket):
                    random = Mock(return_value=ticket)
                    planned, outcomes, wallets = cached.draw_cached(self.rules[2490098], random, include_wallets=True)
                    random.assert_called_once_with(400)
                    self.assertEqual(planned, [(dict(template_id=target, count=count, bound=True,
                                                     binding=2 if target in (2490091, 2490092) else 0), 1)])
                    self.assertEqual(outcomes, [dict(pool_id=9782, parcel_index=0, group_index=0, item_index=index)])
                    self.assertEqual(wallets, [])
                    occurrences[index] += 1
                    totals[target] += count
            lower += weight
        self.assertEqual(lower, 400)
        self.assertEqual(occurrences, Counter(dict(enumerate((81, 200, 44, 60, 10, 5)))))
        self.assertEqual(totals, Counter({2490091: 901, 2490092: 60, 2490094: 10, 2490093: 5}))

    def test_source_and_every_possible_reward_have_zero_lifetimes_and_use_limits(self):
        for key, policy in self.policies.items():
            with self.subTest(template_id=key):
                self.assertEqual({field: policy[field] for field in cached.LIFETIME},
                                 dict.fromkeys(cached.LIFETIME, 0))
        for tid in SOURCES:
            self.assertEqual(self.policies[str(tid)]['binding'], 2)
            self.assertTrue(all(grant['bound'] is True for grant in reward_grants(self.rules[tid])))

    def test_source_and_reward_lifetime_or_use_limit_drift_is_rejected_in_deep_copy(self):
        for tid in SOURCES:
            targets = {str(tid), *(str(grant['template_id']) for grant in reward_grants(self.rules[tid]))}
            for key in sorted(targets):
                for field in cached.LIFETIME:
                    with self.subTest(source=tid, target=key, field=field):
                        row, items, policies, pool = self.fixture(tid)
                        policies[key][field] = 1
                        with self.assertRaises(ValueError):
                            compile_fixture(row, items, policies, pool)
            self.assertEqual(compile_fixture(*self.fixture(tid)), self.rules[tid])

    def test_hidden_activity_and_independent_controls_reject_in_deep_copy(self):
        changes = (
            ('pool', 'm_iActivityArray', [1]), ('pool', 'is_limitplay', 1),
            ('pool', 'm_training_nodrop', True), ('pool', 'm_bNeedCheckPickCondion', True),
            ('group', 'm_nDropCtrlId', 528), ('group', 'm_nItemListId', 1),
            ('group', 'm_iBoundSvrLevel', 1), ('group', 'm_iBoundSealLevel', 1),
            ('group', 'm_bPracticePlayDeco', True),
            ('node', 'm_nIndepDropCtrlId', 528), ('node', 'm_nExtCount', 1),
            ('node', 'm_nValueLevelMin', 1), ('node', 'm_nValueLevelMax', 1),
        )
        for tid in SOURCES:
            for level, field, value in changes:
                with self.subTest(source=tid, level=level, field=field):
                    row, items, policies, pool = self.fixture(tid)
                    group = pool['m_vecNpcDropParcels'][0]['m_vecNpcDropItemGroups'][0]
                    target = {'pool': pool, 'group': group, 'node': group['m_vecNpcDropItems'][0]}[level]
                    target[field] = value
                    with self.assertRaises(ValueError):
                        compile_fixture(row, items, policies, pool)
            self.assertEqual(compile_fixture(*self.fixture(tid)), self.rules[tid])

    def test_additional_script_condition_and_cost_reject_in_deep_copy(self):
        for tid in SOURCES:
            changes = (dict(other_effect=self.rows[tid]['other_effect'] + ';UnknownGiftEffect()'),
                       dict(condition='return HasVIP()'), dict(cost_item=1), dict(skill=1),
                       dict(other_batch_effect='UnknownBatchEffect()'), dict(use_num=2))
            for change in changes:
                with self.subTest(source=tid, change=change):
                    row, items, policies, pool = self.fixture(tid)
                    row.update(change)
                    with self.assertRaises(ValueError):
                        compile_fixture(row, items, policies, pool)
            self.assertEqual(compile_fixture(*self.fixture(tid)), self.rules[tid])

    def test_pool_snapshot_metadata_drift_rejects_at_registration_sha_boundary(self):
        original = json.loads(DECODED_SOURCE.read_bytes())
        for tid in SOURCES:
            pool_id, _ = SOURCES[tid]
            index = next(index for index, pool in enumerate(original) if pool['m_nId'] == pool_id)
            for level in ('pool', 'parcel', 'group', 'node'):
                with self.subTest(source=tid, level=level):
                    document = original.copy()
                    pool = document[index] = deepcopy(original[index])
                    parcel = pool['m_vecNpcDropParcels'][0]
                    group = parcel['m_vecNpcDropItemGroups'][0]
                    target = dict(pool=pool, parcel=parcel, group=group,
                                  node=group['m_vecNpcDropItems'][0])[level]
                    target['phase30_snapshot_metadata'] = 0
                    self.assert_registration_rejects(DECODED_SOURCE, document,
                                                     '^Original client box pool evidence changed$')
        self.assertEqual(original, json.loads(DECODED_SOURCE.read_bytes()))

    def test_source_policy_drift_rejects_at_registration_sha_boundary(self):
        original = json.loads(POLICY_SOURCE.read_bytes())
        for tid in SOURCES:
            for binding in (0, 1):
                with self.subTest(source=tid, compiler_binding=binding):
                    row, items, policies, pool = self.fixture(tid)
                    policies[str(tid)]['binding'] = binding
                    self.assertEqual(compile_fixture(row, items, policies, pool)['binding'], binding)
            changes = (('binding', 0), ('binding', 1), ('binding', None), ('binding', 3),
                       ('id', tid + 1), ('kind', 'equipment'))
            for field, value in changes:
                with self.subTest(source=tid, field=field, value=value):
                    document = original.copy()
                    policy = document[str(tid)] = deepcopy(original[str(tid)])
                    policy[field] = value
                    self.assert_registration_rejects(POLICY_SOURCE, document,
                                                     '^Original client box item policy evidence changed$')
        self.assertEqual(original, json.loads(POLICY_SOURCE.read_bytes()))

    def test_exact_source_contract_drift_rejects_at_registration_boundary(self):
        original = json.loads(ROW_SOURCE.read_bytes())
        for tid, (pool_id, cooldown) in SOURCES.items():
            for field, output, value in (('min_level', 'min_level', 2), ('max_level', 'max_level', 150),
                                         ('cooldown', 'cooldown_ms', cooldown + 1)):
                with self.subTest(source=tid, compiler_field=field):
                    row, items, policies, pool = self.fixture(tid)
                    row[field] = value
                    self.assertEqual(compile_fixture(row, items, policies, pool)[output], value)
            changes = (dict(min_level=2), dict(max_level=150), dict(batch_max=2),
                       dict(cooldown=cooldown + 1), dict(active_open=1),
                       dict(other_effect=f'LuaActorUseRandomBox({pool_id + 1})'))
            for change in changes:
                with self.subTest(source=tid, change=change):
                    document = dict(original, items=original['items'].copy())
                    row = document['items'][str(tid)] = deepcopy(original['items'][str(tid)])
                    row.update(change)
                    self.assert_registration_rejects(ROW_SOURCE, document,
                                                     f'^Original client box use limits changed: {tid}$')
        self.assertEqual(original, json.loads(ROW_SOURCE.read_bytes()))

    def test_drawing_does_not_mutate_rules_or_advance_any_pity_state(self):
        for tid in SOURCES:
            with self.subTest(source=tid):
                rule = deepcopy(self.rules[tid])
                before = deepcopy(rule)
                first = cached.draw_cached(rule, lambda stop: 0, include_wallets=True)
                second = cached.draw_cached(rule, lambda stop: 0, include_wallets=True)
                self.assertEqual(first, second)
                self.assertEqual(rule, before)


if __name__ == '__main__':
    unittest.main()
