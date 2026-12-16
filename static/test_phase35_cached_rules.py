"""七款质料礼盒：原合同、1500票值及精确注册边界。"""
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
from static import test_phase34_cached_rules as phase34
import gift_cached_random_rules as cached
from gift_catalog import reward_grants


BOXES = {
    88302: (217, 30, 0, (1080801, 1080802, 1080803), (1,) * 3, '随机质料宝箱'),
    1801057: (9953, 1, 200, (1081001, 1081002, 1081003), (1,) * 3, '随机木叶飞刀质料*1'),
    1801058: (9954, 1, 200, (1081201, 1081202, 1081203), (1,) * 3, '随机黑刀质料*1'),
    2460008: (9952, 1, 200, (1081201, 1081202, 1081203), (10,) * 3, '随机黑刀质料礼盒'),
    2490542: (9895, 1, 200, (1081101, 1081102, 1081103), (10,) * 3, '随机蔷薇剑质料礼盒'),
    2490667: (9919, 1, 200, phase31.BAG[15:] + (1081201, 1081202, 1081203),
              (100,) * 12 + (50,) * 3 + (25,) * 3, '随机紫色质料礼'),
    2490757: (9894, 1, 200, phase34.GOLD_BOUND, (2,) * 3, '随机孔雀翎质料礼盒'),
}
SCRIPTS = {tid: f'LuaActorUseRandomBox({pool_id})' + (';' if tid in (1801057, 1801058) else '')
           for tid, (pool_id, _, _, _, _, _) in BOXES.items()}
TOTALS = {88302: 3, 1801057: 3, 1801058: 3, 2460008: 30,
          2490542: 30, 2490667: 1425, 2490757: 6}
EXPECTED_GROUPS = {tid: [phase31.expected_group(0, targets, weights)]
                   for tid, (_, _, _, targets, weights, _) in BOXES.items()}
for choice in EXPECTED_GROUPS[2490757][0]['choices']:
    choice['grants'][0]['binding'] = 2
ITEM_SOURCE = phase31.ROOT / 'static/mall/item_catalog.json'
ITEM_SHA256 = '8946b743bca4f2c961280e6173aa76569cd978492da041b565a8a23fec6fc73b'


class Phase35CachedRuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original_rows = json.loads(phase31.ROW_SOURCE.read_bytes())
        items = json.loads(ITEM_SOURCE.read_bytes())['items']
        policies = json.loads(phase31.POLICY_SOURCE.read_bytes())
        sources = set(BOXES) | set(phase34.BOXES)
        pool_ids = {definition[0] for definition in (*BOXES.values(), *phase34.BOXES.values())}
        cls.pools = {pool['m_nId']: pool for pool in json.loads(phase31.POOL_SOURCE.read_bytes())
                     if pool['m_nId'] in pool_ids}
        keys = set(map(str, sources)) | {str(node['m_nItemId'])
            for pool in cls.pools.values() for parcel in pool['m_vecNpcDropParcels']
            for group in parcel['m_vecNpcDropItemGroups'] for node in group['m_vecNpcDropItems']}
        cls.rows = {tid: deepcopy(cls.original_rows['items'][str(tid)]) for tid in sources}
        cls.policies = {key: deepcopy(policies[key]) for key in keys}
        local_items = {key: deepcopy(items[key]) for key in keys}
        cls.rules = {tid: phase31.compile_fixture(deepcopy(row), deepcopy(local_items),
            deepcopy(cls.policies), deepcopy(cls.pools[int(cached.RANDOM.fullmatch(row['other_effect'])[1])]))
            for tid, row in cls.rows.items()}
        cls.registered = dict(items={}, unsupported={str(tid): dict(reason='pending') for tid in sources})
        cached.apply_cached_rules(cls.registered)

    def assert_registration_rejects(self, source, raw, message):
        read_bytes = Path.read_bytes
        intercepted = []
        document = dict(items={}, unsupported={})
        with TemporaryDirectory(prefix='phase35-cached-rules-') as directory:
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
        self.assertEqual(str(error.exception), message)
        return document

    def assert_row_change_rejected(self, tid, change):
        document = dict(self.original_rows, items=self.original_rows['items'].copy())
        row = document['items'][str(tid)] = deepcopy(self.original_rows['items'][str(tid)])
        row.update(change)
        registered = self.assert_registration_rejects(phase31.ROW_SOURCE,
            json.dumps(document, ensure_ascii=False).encode('utf-8'),
            f'Original client box use limits changed: {tid}')
        self.assertNotIn(str(tid), registered['items'])

    def test_exact_seven_source_contracts_original_nodes_and_registration(self):
        for path, digest in {**phase31.SOURCE_HASHES, ITEM_SOURCE: ITEM_SHA256}.items():
            with self.subTest(resource=path.name):
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)
        for tid, (pool_id, min_level, cooldown, targets, weights, name) in BOXES.items():
            with self.subTest(source=tid):
                row, rule = self.rows[tid], self.rules[tid]
                contract = dict(phase31.USE_CONTRACT, min_level=min_level)
                self.assertEqual({key: row[key] for key in contract}, contract)
                self.assertEqual((row['id'], row['name'], row['other_effect'], row['cooldown']),
                                 (tid, name, SCRIPTS[tid], cooldown))
                self.assertEqual((rule['id'], rule['name'], rule['mode'], rule['min_level'],
                                  rule['max_level'], rule['binding'], rule['batch_max'], rule['cooldown_ms']),
                                 (tid, name, 'native_cached_random', min_level, 0, 2, 1, cooldown))
                self.assertEqual((rule['script'], rule['grants'], rule['wallet_grants']),
                                 (SCRIPTS[tid], [], []))
                self.assertEqual(rule['cached_pools'], [dict(pool_id=pool_id, groups=EXPECTED_GROUPS[tid])])
                self.assertEqual((len(targets), len(weights), sum(weights)),
                                 (18 if tid == 2490667 else 3, len(targets), TOTALS[tid]))
                parcels = self.pools[pool_id]['m_vecNpcDropParcels']
                self.assertEqual(len(parcels), 1)
                groups = parcels[0]['m_vecNpcDropItemGroups']
                self.assertEqual(len(groups), 1)
                self.assertEqual([(node['m_nItemId'], node['m_nCount'], node['m_nWeight'], node['m_bBound'])
                                  for node in groups[0]['m_vecNpcDropItems']],
                                 [(target, 1, weight, True) for target, weight in zip(targets, weights)])
                self.assertEqual(reward_grants(rule), [choice['grants'][0]
                                 for choice in EXPECTED_GROUPS[tid][0]['choices']])
                self.assertNotIn('progress_key', rule)
                self.assertNotIn('progressive_choices', rule)
                self.assertEqual(self.registered['items'].get(str(tid)), rule)
                self.assertNotIn(str(tid), self.registered['unsupported'])
        for key, policy in self.policies.items():
            with self.subTest(template_id=key):
                self.assertEqual({field: policy[field] for field in cached.LIFETIME},
                                 dict.fromkeys(cached.LIFETIME, 0))
                self.assertEqual((policy['expire_cron'], policy['expire_cron2']), ([], []))
                self.assertEqual(policy['binding'],
                                 2 if int(key) in (*BOXES, *phase34.BOXES, *phase34.GOLD_BOUND) else 0)

    def test_all_1500_tickets_keep_original_counts_weights_binding_and_outcomes(self):
        visited = 0
        for tid, (pool_id, _, _, targets, weights, _) in BOXES.items():
            total = TOTALS[tid]
            original = deepcopy(self.rules[tid])
            occurrences = Counter()
            lower = 0
            for index, (target, weight) in enumerate(zip(targets, weights)):
                for ticket in range(lower, lower + weight):
                    with self.subTest(source=tid, branch=index, ticket=ticket):
                        random = Mock(return_value=ticket)
                        grant = dict(template_id=target, count=1, bound=True,
                                     binding=2 if target in phase34.GOLD_BOUND else 0)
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
        self.assertEqual(visited, 1500)

    def test_level_30_zero_cooldown_and_exact_semicolon_contract_drift_rejects(self):
        for level in (1, 29, 31):
            with self.subTest(source=88302, min_level=level):
                self.assert_row_change_rejected(88302, dict(min_level=level))
        for tid in BOXES:
            script = SCRIPTS[tid]
            changed = script[:-1] if tid in (1801057, 1801058) else script + ';'
            with self.subTest(source=tid, script=changed):
                self.assert_row_change_rejected(tid, dict(other_effect=changed))

    def test_source_limits_and_script_target_drift_reject_at_registration(self):
        for tid, (pool_id, min_level, cooldown, _, _, _) in BOXES.items():
            changes = [dict(max_level=150), dict(batch_max=2), dict(cooldown=cooldown + 1),
                       dict(active_open=1), dict(other_effect=SCRIPTS[tid].replace(str(pool_id), str(pool_id + 1)))]
            if tid != 88302:
                changes.append(dict(min_level=min_level + 1))
            for change in changes:
                with self.subTest(source=tid, change=change):
                    self.assert_row_change_rejected(tid, change)
        self.assertEqual(self.original_rows, json.loads(phase31.ROW_SOURCE.read_bytes()))

    def test_snapshot_sha_drift_rejects_at_real_registration_boundary(self):
        for path, message in ((phase31.POOL_SOURCE, 'Original client box pool evidence changed'),
                              (phase31.POLICY_SOURCE, 'Original client box item policy evidence changed')):
            with self.subTest(resource=path.name):
                document = self.assert_registration_rejects(path, path.read_bytes() + b'\n', message)
                self.assertTrue(set(map(str, BOXES)).isdisjoint(document['items']))

    def test_six_previous_sources_keep_phase34_rules_and_registration(self):
        self.assertEqual(set(phase34.BOXES), {1001450, 2490509, 2490395, 2490560, 2490396, 2490561})
        for tid, (pool_id, total, targets, weights, name) in phase34.BOXES.items():
            with self.subTest(source=tid):
                rule = self.registered['items'][str(tid)]
                self.assertEqual(rule, self.rules[tid])
                self.assertEqual((rule['id'], rule['name'], rule['mode'], rule['min_level'],
                                  rule['max_level'], rule['binding'], rule['batch_max'], rule['cooldown_ms']),
                                 (tid, name, 'native_cached_random', 1, 0, 2, 1, 200))
                self.assertEqual((rule['script'], rule['grants'], rule['wallet_grants']),
                                 (f'LuaActorUseRandomBox({pool_id})', [], []))
                self.assertEqual(rule['cached_pools'],
                                 [dict(pool_id=pool_id, groups=phase34.EXPECTED_GROUPS[tid])])
                self.assertEqual((len(targets), sum(weights)), (len(weights), total))
                self.assertNotIn('progress_key', rule)
                self.assertNotIn('progressive_choices', rule)
                self.assertNotIn(str(tid), self.registered['unsupported'])


if __name__ == '__main__':
    unittest.main()
