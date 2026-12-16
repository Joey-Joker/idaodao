"""神兵福袋末三源与七源家族：原权重、独立六项奖励和注册边界。"""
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
from static import test_phase32_cached_rules as phase32
import gift_cached_random_rules as cached
from gift_catalog import load_catalog, reward_grants


TARGETS_36 = phase31.BAG + (1081201, 1081202, 1081203, 1081001, 1081002, 1081003)
BOUND_TEMPLATES = (1801183, 1801184, 1801185)
BOXES = {
    2490712: (9925, 5808, TARGETS_36, (263,) * 15 + (145,) * 6 + (80,) * 6 + (57,) * 9),
    2490868: (9963, 375, TARGETS_36, (13,) * 15 + (10,) * 15 + (5,) * 6),
    2490871: (9968, 585, phase31.BAG[15:] + (1081201, 1081202, 1081203) + BOUND_TEMPLATES,
              (35,) * 15 + (12,) * 3 + (8,) * 3),
}
BONUS_TARGETS = (1081501, 1081502, 1081503, 1081601, 1081602, 1081603)
BONUS_NUMERATOR = 5368709
BONUS_DENOMINATOR = 268435456
EXPECTED_GROUPS = {tid: [phase31.expected_group(0, targets, weights)]
                   for tid, (_, _, targets, weights) in BOXES.items()}
for choice in EXPECTED_GROUPS[2490871][0]['choices'][-3:]:
    choice['grants'][0]['binding'] = 2
EXPECTED_GROUPS[2490871].append(phase31.expected_group(
    1, BONUS_TARGETS, (2,) * 6, probability=(BONUS_NUMERATOR, BONUS_DENOMINATOR)))
FAMILY_POOLS = {2490380: 9883, 2490554: 9900, 2490592: 9906, 2490615: 9912,
                2490712: 9925, 2490868: 9963, 2490871: 9968}
FAMILY_GROUPS = {2490380: phase31.EXPECTED_GROUPS[2490380],
                 **phase32.EXPECTED_GROUPS, **EXPECTED_GROUPS}


def expected_grant(template_id):
    return dict(template_id=template_id, count=1, bound=True,
                binding=2 if template_id in BOUND_TEMPLATES else 0)


class Phase33CachedRuleTests(unittest.TestCase):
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

    def test_exact_resources_use_limits_nodes_counts_weights_and_binding(self):
        for path, digest in phase31.SOURCE_HASHES.items():
            with self.subTest(resource=path.name):
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)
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
                                 (21 if tid == 2490871 else 36, len(targets), total))
                self.assertEqual(rule['cached_pools'], [dict(pool_id=pool_id, groups=EXPECTED_GROUPS[tid])])
                self.assertEqual(reward_grants(rule), [grant for group in EXPECTED_GROUPS[tid]
                    for choice in group['choices'] for grant in choice['grants']])
                self.assertNotIn('progress_key', rule)
                self.assertNotIn('progressive_choices', rule)
        for key, policy in self.policies.items():
            with self.subTest(template_id=key):
                self.assertEqual({field: policy[field] for field in cached.LIFETIME},
                                 dict.fromkeys(cached.LIFETIME, 0))
                self.assertEqual((policy['expire_cron'], policy['expire_cron2']), ([], []))
                self.assertEqual(policy['binding'], 2 if int(key) in (*BOXES, *BOUND_TEMPLATES) else 0)

    def test_all_6768_main_tickets_preserve_every_original_weighted_branch(self):
        visited = 0
        for tid, (pool_id, total, targets, weights) in BOXES.items():
            lower = 0
            occurrences = Counter()
            original = deepcopy(self.rules[tid])
            for index, (target, weight) in enumerate(zip(targets, weights)):
                for ticket in range(lower, lower + weight):
                    with self.subTest(source=tid, branch=index, ticket=ticket):
                        values = (ticket, BONUS_NUMERATOR) if tid == 2490871 else (ticket,)
                        random = Mock(side_effect=values)
                        self.assertEqual(cached.draw_cached(self.rules[tid], random, include_wallets=True), (
                            [(expected_grant(target), 1)],
                            [dict(pool_id=pool_id, parcel_index=0, group_index=0, item_index=index)], []))
                        calls = [call(total)]
                        if tid == 2490871:
                            calls.append(call(BONUS_DENOMINATOR))
                        self.assertEqual(random.call_args_list, calls)
                        occurrences[index] += 1
                        visited += 1
                lower += weight
            self.assertEqual(lower, total)
            self.assertEqual(occurrences, Counter(dict(enumerate(weights))))
            self.assertEqual(self.rules[tid], original)
        self.assertEqual(visited, 6768)

    def test_9968_independent_chance_edges_and_all_twelve_bonus_tickets(self):
        _, total, targets, weights = BOXES[2490871]
        original = deepcopy(self.rules[2490871])

        def check_draw(index, ticket, gate, bonus_ticket=0):
            hit = gate < BONUS_NUMERATOR
            random = Mock(side_effect=(ticket, gate, bonus_ticket) if hit else (ticket, gate))
            planned = [(expected_grant(targets[index]), 1)]
            outcomes = [dict(pool_id=9968, parcel_index=0, group_index=0, item_index=index)]
            calls = [call(total), call(BONUS_DENOMINATOR)]
            if hit:
                bonus_index = bonus_ticket // 2
                planned.append((expected_grant(BONUS_TARGETS[bonus_index]), 1))
                outcomes.append(dict(pool_id=9968, parcel_index=0, group_index=1, item_index=bonus_index))
                calls.append(call(12))
            result = cached.draw_cached(self.rules[2490871], random, include_wallets=True)
            self.assertEqual(result, (planned, outcomes, []))
            self.assertEqual(random.call_args_list, calls)
            return result

        occurrences = Counter()
        for bonus_ticket in range(12):
            with self.subTest(bonus_ticket=bonus_ticket):
                result = check_draw(20, total - 1, BONUS_NUMERATOR - 1, bonus_ticket)
                occurrences[result[1][1]['item_index']] += 1
        self.assertEqual(occurrences, Counter(dict.fromkeys(range(6), 2)))
        lower = 0
        for index, weight in enumerate(weights):
            for ticket in (lower, lower + weight - 1):
                for gate in (0, BONUS_NUMERATOR - 1, BONUS_NUMERATOR, BONUS_DENOMINATOR - 1):
                    with self.subTest(branch=index, ticket=ticket, gate=gate):
                        check_draw(index, ticket, gate)
            lower += weight
        self.assertEqual(lower, total)
        self.assertEqual(self.rules[2490871], original)

    def test_exact_name_and_pure_script_family_has_seven_supported_complete_catalog_rules(self):
        rows = json.loads(phase31.ROW_SOURCE.read_bytes())['items']
        family = {int(key): int(match[1]) for key, row in rows.items()
                  if row['name'] == '神兵福袋' and (match := cached.RANDOM.fullmatch(row['other_effect']))}
        self.assertEqual(family, FAMILY_POOLS)
        self.assertEqual(len(family), 7)
        catalog = load_catalog()
        for tid, pool_id in family.items():
            with self.subTest(source=tid, pool=pool_id):
                self.assertNotIn(str(tid), catalog['unsupported'])
                rule = catalog['items'][str(tid)]
                self.assertEqual((rule['mode'], rule['min_level'], rule['max_level'],
                                  rule['binding'], rule['batch_max'], rule['cooldown_ms']),
                                 ('native_cached_random', 1, 0, 2, 1, 200))
                self.assertEqual((rule['script'], rule['grants'], rule['wallet_grants']),
                                 (rows[str(tid)]['other_effect'], [], []))
                self.assertEqual(rule['cached_pools'], [dict(pool_id=pool_id, groups=FAMILY_GROUPS[tid])])
                self.assertNotIn('progress_key', rule)
                self.assertNotIn('progressive_choices', rule)

    def test_snapshot_sha_drift_is_rejected_at_real_registration_boundary(self):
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
