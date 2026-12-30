"""六款随机质料礼盒：完整原奖励、票值和真实注册边界。"""
from collections import Counter
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
import hashlib
import json
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from static import test_phase31_cached_rules as phase31
import gift_cached_random_rules as cached
from gift_catalog import reward_grants


GOLD_BOUND = (1410012, 1410013, 1410014)
BOXES = {
    1001450: (9951, 6, (1081301, 1081302, 1081303), (2,) * 3, '随机金色质料礼盒'),
    2490509: (9894, 6, GOLD_BOUND, (2,) * 3, '随机金色质料礼盒'),
    2490395: (9886, 780, phase31.BAG[15:], (100,) * 6 + (25,) * 6 + (10,) * 3, '随机紫色质料礼盒'),
    2490560: (9901, 1689, phase31.BAG[15:], (160,) * 6 + (85,) * 6 + (73,) * 3, '随机紫色质料礼盒'),
    2490396: (9887, 6750, phase31.HUMAN, (450,) * 15, '随机蓝色质料礼盒'),
    2490561: (9902, 6750, phase31.HUMAN, (450,) * 15, '随机蓝色质料礼盒'),
}
EXPECTED_GROUPS = {tid: [phase31.expected_group(0, targets, weights)]
                   for tid, (_, _, targets, weights, _) in BOXES.items()}
for choice in EXPECTED_GROUPS[2490509][0]['choices']:
    choice['grants'][0]['binding'] = 2


class Phase34CachedRuleTests(unittest.TestCase):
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
                     for tid, (pool_id, _, _, _, _) in BOXES.items()}

    def assert_registration_rejects(self, source, raw):
        read_bytes = Path.read_bytes
        intercepted = []
        document = dict(items={}, unsupported={})
        with TemporaryDirectory(prefix='phase34-cached-rules-') as directory:
            snapshot = Path(directory) / 'changed-evidence.bin'
            snapshot.write_bytes(raw)

            def read(path):
                if path == source:
                    intercepted.append(path)
                    return read_bytes(snapshot)
                return read_bytes(path)

            with patch.object(Path, 'read_bytes', read):
                with self.assertRaises(ValueError) as error:
                    cached.apply_cached_rules(document)
        self.assertEqual(intercepted, [source])
        return error.exception, document

    def test_exact_six_sources_policies_single_groups_and_real_registration(self):
        for path, digest in phase31.SOURCE_HASHES.items():
            with self.subTest(resource=path.name):
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)
        document = dict(items={}, unsupported={str(tid): dict(reason='pending') for tid in BOXES})
        cached.apply_cached_rules(document)
        for tid, (pool_id, total, targets, weights, name) in BOXES.items():
            with self.subTest(source=tid):
                row, rule = self.rows[tid], self.rules[tid]
                self.assertEqual({key: row[key] for key in phase31.USE_CONTRACT}, phase31.USE_CONTRACT)
                self.assertEqual((row['id'], row['name'], row['other_effect'], row['cooldown']),
                                 (tid, name, f'LuaActorUseRandomBox({pool_id})', 200))
                self.assertEqual((rule['id'], rule['name'], rule['mode'], rule['min_level'], rule['max_level'],
                                  rule['binding'], rule['batch_max'], rule['cooldown_ms']),
                                 (tid, name, 'native_cached_random', 1, 0, 2, 1, 200))
                self.assertEqual((rule['script'], rule['grants'], rule['wallet_grants']),
                                 (row['other_effect'], [], []))
                self.assertEqual((len(targets), len(weights), sum(weights)),
                                 (3 if tid in (1001450, 2490509) else 15, len(targets), total))
                self.assertEqual(rule['cached_pools'], [dict(pool_id=pool_id, groups=EXPECTED_GROUPS[tid])])
                self.assertEqual(reward_grants(rule), [grant for choice in EXPECTED_GROUPS[tid][0]['choices']
                                                     for grant in choice['grants']])
                self.assertNotIn('progress_key', rule)
                self.assertNotIn('progressive_choices', rule)
                self.assertNotIn(str(tid), document['unsupported'])
                self.assertEqual(document['items'].get(str(tid)), rule)
        for key, policy in self.policies.items():
            with self.subTest(template_id=key):
                self.assertEqual({field: policy[field] for field in cached.LIFETIME},
                                 dict.fromkeys(cached.LIFETIME, 0))
                self.assertEqual((policy['expire_cron'], policy['expire_cron2']), ([], []))
                self.assertEqual(policy['binding'], 2 if int(key) in (*BOXES, *GOLD_BOUND) else 0)

    def test_all_15981_tickets_preserve_complete_original_weighted_rewards(self):
        visited = 0
        for tid, (pool_id, total, targets, weights, _) in BOXES.items():
            occurrences = Counter()
            lower = 0
            original = deepcopy(self.rules[tid])
            for index, (target, weight) in enumerate(zip(targets, weights)):
                for ticket in range(lower, lower + weight):
                    with self.subTest(source=tid, branch=index, ticket=ticket):
                        random = Mock(return_value=ticket)
                        grant = dict(template_id=target, count=1, bound=True,
                                     binding=2 if target in GOLD_BOUND else 0)
                        self.assertEqual(cached.draw_cached(self.rules[tid], random, include_wallets=True), (
                            [(grant, 1)],
                            [dict(pool_id=pool_id, parcel_index=0, group_index=0, item_index=index)], []))
                        random.assert_called_once_with(total)
                        occurrences[index] += 1
                        visited += 1
                lower += weight
            self.assertEqual(lower, total)
            self.assertEqual(occurrences, Counter(dict(enumerate(weights))))
            self.assertEqual(self.rules[tid], original)
        self.assertEqual(visited, 15981)

    def test_snapshot_sha_drift_rejects_at_real_registration_boundary(self):
        for path, message in ((phase31.POOL_SOURCE, 'Original client box pool evidence changed'),
                              (phase31.POLICY_SOURCE, 'Original client box item policy evidence changed')):
            with self.subTest(resource=path.name):
                error, document = self.assert_registration_rejects(path, path.read_bytes() + b'\n')
                self.assertEqual(str(error), message)
                self.assertTrue(set(map(str, BOXES)).isdisjoint(document['items']))

    def test_exact_source_contract_drift_rejects_at_real_registration_boundary(self):
        original = json.loads(phase31.ROW_SOURCE.read_bytes())
        for tid, (pool_id, _, _, _, _) in BOXES.items():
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
