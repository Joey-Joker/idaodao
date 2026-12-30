"""三款神兵福袋：原始权重、独立附加奖和精确注册边界。"""
from collections import Counter
from copy import deepcopy
from pathlib import Path
from unittest.mock import Mock, call
import hashlib
import json
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from static import test_phase31_cached_rules as phase31
import gift_cached_random_rules as cached
from gift_catalog import reward_grants


BOXES = {
    2490554: (9900, 8439, phase31.BAG, (450,) * 15 + (160,) * 6 + (85,) * 6 + (73,) * 3),
    2490592: (9906, 5634, phase31.BAG, (263,) * 15 + (160,) * 6 + (85,) * 6 + (73,) * 3),
    2490615: (9912, 5637, phase31.BAG + (1081201, 1081202, 1081203),
              (263,) * 15 + (145,) * 6 + (80,) * 6 + (57,) * 6),
}
EXPECTED_GROUPS = {tid: [phase31.expected_group(0, targets, weights)]
                   for tid, (_, _, targets, weights) in BOXES.items()}
EXPECTED_GROUPS[2490554].append(phase31.expected_group(
    1, (1082001,), (1,), count=50,
    probability=(phase31.BONUS_NUMERATOR, phase31.BONUS_DENOMINATOR)))


class Phase32CachedRuleTests(unittest.TestCase):
    assert_registration_rejects = phase31.CachedRuleTests.assert_registration_rejects

    @classmethod
    def setUpClass(cls):
        rows = json.loads(phase31.ROW_SOURCE.read_bytes())['items']
        items = json.loads((phase31.ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
        policies = json.loads(phase31.POLICY_SOURCE.read_bytes())
        pool_ids = {definition[0] for definition in BOXES.values()}
        pools = {pool['m_nId']: pool for pool in json.loads(phase31.POOL_SOURCE.read_bytes())
                 if pool['m_nId'] in pool_ids}
        keys = set(map(str, BOXES)) | {str(node['m_nItemId'])
            for pool in pools.values() for parcel in pool['m_vecNpcDropParcels']
            for group in parcel['m_vecNpcDropItemGroups'] for node in group['m_vecNpcDropItems']}
        cls.rows = {tid: deepcopy(rows[str(tid)]) for tid in BOXES}
        cls.policies = {key: deepcopy(policies[key]) for key in keys}
        local_items = {key: deepcopy(items[key]) for key in keys}
        cls.rules = {tid: phase31.compile_fixture(deepcopy(cls.rows[tid]), deepcopy(local_items),
                                                  deepcopy(cls.policies), deepcopy(pools[pool_id]))
                     for tid, (pool_id, _, _, _) in BOXES.items()}

    def test_exact_resources_use_limits_rewards_and_real_registration(self):
        for path, digest in phase31.SOURCE_HASHES.items():
            with self.subTest(resource=path.name):
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)
        document = dict(items={}, unsupported={str(tid): dict(reason='pending') for tid in BOXES})
        cached.apply_cached_rules(document)
        for tid, (pool_id, total, targets, weights) in BOXES.items():
            with self.subTest(source=tid):
                row, rule = self.rows[tid], self.rules[tid]
                self.assertEqual({key: row[key] for key in phase31.USE_CONTRACT}, phase31.USE_CONTRACT)
                self.assertEqual((row['id'], row['other_effect'], row['cooldown']),
                                 (tid, f'LuaActorUseRandomBox({pool_id})', 200))
                self.assertEqual((rule['id'], rule['mode'], rule['min_level'], rule['max_level'],
                                  rule['binding'], rule['batch_max'], rule['cooldown_ms']),
                                 (tid, 'native_cached_random', 1, 0, 2, 1, 200))
                self.assertEqual((rule['script'], rule['grants'], rule['wallet_grants']),
                                 (row['other_effect'], [], []))
                self.assertEqual((len(targets), len(weights), sum(weights)),
                                 (33 if tid == 2490615 else 30, len(targets), total))
                self.assertEqual(rule['cached_pools'], [dict(pool_id=pool_id, groups=EXPECTED_GROUPS[tid])])
                self.assertEqual(reward_grants(rule), [grant for group in EXPECTED_GROUPS[tid]
                    for choice in group['choices'] for grant in choice['grants']])
                self.assertNotIn('progress_key', rule)
                self.assertNotIn('progressive_choices', rule)
                self.assertNotIn(str(tid), document['unsupported'])
                self.assertEqual(document['items'].get(str(tid)), rule)
        for key, policy in self.policies.items():
            with self.subTest(template_id=key):
                self.assertEqual({field: policy[field] for field in cached.LIFETIME},
                                 dict.fromkeys(cached.LIFETIME, 0))
                self.assertEqual((policy['expire_cron'], policy['expire_cron2']), ([], []))
                self.assertEqual(policy['binding'], 2 if int(key) in BOXES else 0)

    def test_all_main_pool_tickets_preserve_exact_thirty_or_thirty_three_branches(self):
        visited = 0
        for tid, (pool_id, total, targets, weights) in BOXES.items():
            occurrences = Counter()
            lower = 0
            original = deepcopy(self.rules[tid])
            for index, (target, weight) in enumerate(zip(targets, weights)):
                for ticket in range(lower, lower + weight):
                    with self.subTest(source=tid, branch=index, ticket=ticket):
                        values = (ticket, phase31.BONUS_NUMERATOR) if tid == 2490554 else (ticket,)
                        random = Mock(side_effect=values)
                        self.assertEqual(cached.draw_cached(self.rules[tid], random, include_wallets=True), (
                            [(dict(template_id=target, count=1, bound=True, binding=0), 1)],
                            [dict(pool_id=pool_id, parcel_index=0, group_index=0, item_index=index)], []))
                        calls = [call(total)]
                        if tid == 2490554:
                            calls.append(call(phase31.BONUS_DENOMINATOR))
                        self.assertEqual(random.call_args_list, calls)
                        occurrences[index] += 1
                        visited += 1
                lower += weight
            self.assertEqual(lower, total)
            self.assertEqual(occurrences, Counter(dict(enumerate(weights))))
            self.assertEqual(self.rules[tid], original)
        self.assertEqual(visited, 19710)

    def test_9900_independent_bonus_hit_and_miss_edges_for_all_main_branches(self):
        _, total, targets, weights = BOXES[2490554]
        lower = 0
        original = deepcopy(self.rules[2490554])
        for index, (target, weight) in enumerate(zip(targets, weights)):
            for ticket in (lower, lower + weight - 1):
                for gate, hit in ((0, True), (phase31.BONUS_NUMERATOR - 1, True),
                                  (phase31.BONUS_NUMERATOR, False), (phase31.BONUS_DENOMINATOR - 1, False)):
                    with self.subTest(branch=index, ticket=ticket, gate=gate):
                        random = Mock(side_effect=(ticket, gate, 0) if hit else (ticket, gate))
                        planned = [(dict(template_id=target, count=1, bound=True, binding=0), 1)]
                        outcomes = [dict(pool_id=9900, parcel_index=0, group_index=0, item_index=index)]
                        calls = [call(total), call(phase31.BONUS_DENOMINATOR)]
                        if hit:
                            planned.append((dict(template_id=1082001, count=50, bound=True, binding=0), 1))
                            outcomes.append(dict(pool_id=9900, parcel_index=0, group_index=1, item_index=0))
                            calls.append(call(1))
                        self.assertEqual(cached.draw_cached(self.rules[2490554], random, include_wallets=True),
                                         (planned, outcomes, []))
                        self.assertEqual(random.call_args_list, calls)
            lower += weight
        self.assertEqual(lower, total)
        self.assertEqual(self.rules[2490554], original)

    def test_snapshot_sha_drift_is_rejected_only_at_real_registration_boundary(self):
        for path, message in ((phase31.POOL_SOURCE, 'Original client box pool evidence changed'),
                              (phase31.POLICY_SOURCE, 'Original client box item policy evidence changed')):
            with self.subTest(resource=path.name):
                error, document = self.assert_registration_rejects(path, path.read_bytes() + b'\n')
                self.assertEqual(str(error), message)
                self.assertTrue(set(map(str, BOXES)).isdisjoint(document['items']))

    def test_exact_source_contract_drift_is_rejected_at_real_registration_boundary(self):
        original = json.loads(phase31.ROW_SOURCE.read_bytes())
        for tid, (pool_id, _, _, _) in BOXES.items():
            changes = (dict(min_level=2), dict(max_level=150), dict(batch_max=2),
                       dict(cooldown=201), dict(active_open=1),
                       dict(other_effect=f'LuaActorUseRandomBox({pool_id + 1})'))
            for change in changes:
                with self.subTest(source=tid, change=change):
                    document = dict(original, items=original['items'].copy())
                    row = document['items'][str(tid)] = deepcopy(original['items'][str(tid)])
                    row.update(change)
                    error, registered = self.assert_registration_rejects(
                        phase31.ROW_SOURCE, json.dumps(document, ensure_ascii=False).encode('utf-8'))
                    self.assertEqual(str(error), f'Original client box use limits changed: {tid}')
                    self.assertNotIn(str(tid), registered['items'])
        self.assertEqual(original, json.loads(phase31.ROW_SOURCE.read_bytes()))


if __name__ == '__main__':
    unittest.main()
