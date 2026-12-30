"""两款砭石礼包：原52分支混绑合同、8061票及真实注册边界。"""
from collections import Counter
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
import hashlib
import json
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'static')]

import gift_cached_random_rules as cached
from gift_catalog import reward_grants


ROW_SOURCE = ROOT / 'static/gifts/item_gift_rows.json'
ITEM_SOURCE = ROOT / 'static/mall/item_catalog.json'
POOL_SOURCE = ROOT / 'static/gifts/npc401_resources_20261112/NpcDropTableClient_Retail_rows.json'
POLICY_SOURCE = ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json'
SOURCE_HASHES = {
    ROW_SOURCE: '3adb31ff46a573ebd31a2341408ae21130dd1ea571ea85e428a9730db9078499',
    ITEM_SOURCE: '8946b743bca4f2c961280e6173aa76569cd978492da041b565a8a23fec6fc73b',
    POOL_SOURCE: 'e98448250de5a5c0d88446aa57678c65a316c835d015514f45f16603360b5a13',
    POLICY_SOURCE: '6f69074d4048c6ef7c943f82fdd612d6e25d9fd9c684cb256e715fd070792bbb',
}
# 从原NpcDropTableClient的9722/9723逐项取值，独立于生产注册常量。
TARGETS = (
    110103, 110602, 110203, 110702, 110303, 110802, 110403, 110902,
    110503, 120602, 110601, 120702, 120703, 110701, 120803, 120802,
    110801, 120903, 120902, 110901, 121002, 121003, 120103, 130602,
    120203, 130702, 120303, 130802, 120403, 130902, 120503, 131002,
    131102, 120601, 131202, 120701, 120801, 120901, 121001, 130103,
    130203, 130303, 130403, 130503, 130601, 130701, 130801, 130901,
    131001, 131101, 131201, 140102,
)
UNBOUND = {120703, 120803, 120903, 121003}
BOXES = {1001049: (9722, 4013), 1001050: (9723, 4048)}
WEIGHTS = {
    1001049: (39, 100, 39, 100, 39, 100, 39, 100,
              39, 100, 39, 100, 1, 39, 1, 100,
              39, 1, 100, 39, 100, 1, 39, 100,
              39, 100, 39, 100, 39, 100, 39, 100,
              100, 39, 100, 39, 39, 39, 39, 39,
              39, 39, 39, 39, 39, 39, 39, 39,
              39, 39, 39, 1200),
    1001050: (26, 125, 26, 125, 26, 125, 26, 125,
              26, 125, 26, 125, 1, 26, 1, 125,
              26, 1, 125, 26, 125, 1, 26, 125,
              26, 125, 26, 125, 26, 125, 26, 125,
              125, 26, 125, 26, 26, 26, 26, 26,
              26, 26, 26, 26, 26, 26, 26, 26,
              26, 26, 64, 1200),
}
OLD_SOURCES = (1000724, 1000725, 2490098, 1801200, 1001234, 2490380,
               2490554, 2490592, 2490615, 2490712, 2490868, 2490871,
               1001450, 2490509, 2490395, 2490560, 2490396, 2490561,
               88302, 1801057, 1801058, 2460008, 2490542, 2490667, 2490757)
USE_CONTRACT = dict(
    min_level=1, max_level=0, sex=[1, 2, 3], careers=[-1], active_open=0, use_num=1,
    condition='', other_batch_effect='', client_effect='', preprocess=0, skill=0, quest=0,
    extra_type=0, extra_param=0, batch_max=1, multi_select=0, choose_num=0, use_rewards=[],
    gift_drop_ctrl=0, reward_id=0, cost_item=0, cost_item_id=0, cost_item_counts=[], cooldown=200,
)
EXPECTED_GRANTS = [dict(template_id=tid, count=1, bound=tid not in UNBOUND, binding=0)
                   for tid in TARGETS]
EXPECTED_GROUPS = {tid: dict(parcel_index=0, group_index=0,
    probability=dict(numerator=1, denominator=1), rounds=1, total_weight=total, choices=[
        dict(index=index, weight=weight, grants=[deepcopy(grant)])
        for index, (grant, weight) in enumerate(zip(EXPECTED_GRANTS, WEIGHTS[tid]))])
    for tid, (_, total) in BOXES.items()}


class Phase36CachedRuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original_rows = json.loads(ROW_SOURCE.read_bytes())
        items = json.loads(ITEM_SOURCE.read_bytes())['items']
        policies = json.loads(POLICY_SOURCE.read_bytes())
        cls.pools = {pool['m_nId']: pool for pool in json.loads(POOL_SOURCE.read_bytes())
                     if pool['m_nId'] in (9722, 9723)}
        keys = set(map(str, (*BOXES, *TARGETS)))
        cls.rows = {tid: deepcopy(cls.original_rows['items'][str(tid)]) for tid in BOXES}
        cls.policies = {key: deepcopy(policies[key]) for key in keys}
        local_items = {key: deepcopy(items[key]) for key in keys}
        cls.rules = {tid: cached.compile_cached(deepcopy(cls.rows[tid]), deepcopy(local_items),
            dict(item_policies=deepcopy(cls.policies), npc_drop_client=dict(matches=[])),
            decoded_pools={pool_id: deepcopy(cls.pools[pool_id])})
            for tid, (pool_id, _) in BOXES.items()}
        cls.registered = dict(items={}, unsupported={str(tid): dict(reason='pending') for tid in BOXES})
        cached.apply_cached_rules(cls.registered)

    def assert_read_change_rejected(self, source, raw, message):
        read_bytes = Path.read_bytes
        observed = []
        document = dict(items={}, unsupported={})
        with TemporaryDirectory(prefix='phase36-cached-rules-') as directory:
            snapshot = Path(directory) / 'changed-evidence.bin'
            snapshot.write_bytes(raw)

            def read(path):
                if path == source:
                    observed.append(path)
                    return read_bytes(snapshot)
                return read_bytes(path)

            with patch.object(Path, 'read_bytes', read):
                with self.assertRaises(ValueError) as error:
                    cached.apply_cached_rules(document)
        self.assertEqual(observed, [source])
        self.assertEqual(str(error.exception), message)
        return document

    def test_original_resource_sha_source_contracts_and_all_104_nodes(self):
        for path, digest in SOURCE_HASHES.items():
            with self.subTest(resource=path.name):
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)
        self.assertEqual(len(TARGETS), 52)
        self.assertEqual(len(set(TARGETS)), 52)
        for tid, (pool_id, total) in BOXES.items():
            with self.subTest(source=tid):
                row = self.rows[tid]
                self.assertEqual({key: row[key] for key in USE_CONTRACT}, USE_CONTRACT)
                self.assertEqual((row['id'], row['name'], row['other_effect']),
                                 (tid, '随机砭石礼包', f'LuaActorUseRandomBox({pool_id})'))
                self.assertEqual((len(WEIGHTS[tid]), sum(WEIGHTS[tid])), (52, total))
                pool = self.pools[pool_id]
                self.assertEqual(pool['m_nId'], pool_id)
                parcels = pool['m_vecNpcDropParcels']
                self.assertEqual(len(parcels), 1)
                groups = parcels[0]['m_vecNpcDropItemGroups']
                self.assertEqual(len(groups), 1)
                group = groups[0]
                self.assertEqual((group['m_fPosibility'], group['m_nRound']), (1.0, 1))
                nodes = group['m_vecNpcDropItems']
                self.assertEqual(len(nodes), 52)
                self.assertEqual([(node['m_nId'], node['m_nItemId'], node['m_nCount'],
                    node['m_nWeight'], node['m_bBound']) for node in nodes],
                    [(index, target, 1, weight, target not in UNBOUND)
                     for index, (target, weight) in enumerate(zip(TARGETS, WEIGHTS[tid]))])
                self.assertEqual({node['m_nItemId'] for node in nodes if node['m_bBound'] is False}, UNBOUND)
                self.assertEqual(sum(node['m_bBound'] is True for node in nodes), 48)
        for key, policy in self.policies.items():
            with self.subTest(template_id=key):
                self.assertEqual(policy['binding'], 2 if int(key) in BOXES else 0)
                self.assertEqual({field: policy[field] for field in cached.LIFETIME},
                                 dict.fromkeys(cached.LIFETIME, 0))
                self.assertEqual((policy['expire_cron'], policy['expire_cron2']), ([], []))

    def test_real_registration_matches_original_52_branch_rules(self):
        for tid, (pool_id, _) in BOXES.items():
            with self.subTest(source=tid):
                rule = self.rules[tid]
                self.assertEqual((rule['id'], rule['name'], rule['mode'], rule['min_level'],
                    rule['max_level'], rule['binding'], rule['batch_max'], rule['cooldown_ms']),
                    (tid, '随机砭石礼包', 'native_cached_random', 1, 0, 2, 1, 200))
                self.assertEqual((rule['script'], rule['grants'], rule['wallet_grants']),
                                 (f'LuaActorUseRandomBox({pool_id})', [], []))
                self.assertEqual(rule['cached_pools'], [dict(pool_id=pool_id, groups=[EXPECTED_GROUPS[tid]])])
                self.assertEqual(reward_grants(rule), EXPECTED_GRANTS)
                self.assertNotIn('progress_key', rule)
                self.assertNotIn('progressive_choices', rule)
                self.assertEqual(self.registered['items'].get(str(tid)), rule)
                self.assertNotIn(str(tid), self.registered['unsupported'])

    def test_all_8061_weighted_tickets_preserve_exact_grants_and_outcomes(self):
        visited = 0
        branches = 0
        for tid, (pool_id, total) in BOXES.items():
            original = deepcopy(self.rules[tid])
            occurrences = Counter()
            lower = 0
            for index, (grant, weight) in enumerate(zip(EXPECTED_GRANTS, WEIGHTS[tid])):
                for ticket in range(lower, lower + weight):
                    with self.subTest(source=tid, branch=index, ticket=ticket):
                        random = Mock(return_value=ticket)
                        self.assertEqual(cached.draw_cached(self.rules[tid], random, include_wallets=True), (
                            [(grant, 1)],
                            [dict(pool_id=pool_id, parcel_index=0, group_index=0, item_index=index)], []))
                        random.assert_called_once_with(total)
                        occurrences[index] += 1
                        visited += 1
                lower += weight
                branches += 1
            self.assertEqual(lower, total)
            self.assertEqual(occurrences, Counter(dict(enumerate(WEIGHTS[tid]))))
            self.assertEqual(self.rules[tid], original)
        self.assertEqual((visited, branches), (8061, 104))

    def test_registration_rejects_every_node_field_drift_and_old_source_unbound(self):
        compile_original = cached.compile_cached
        compiled = {}
        current = {}
        observed = []

        def compile_mutant(row, *args, **kwargs):
            tid = row['id']
            if tid not in compiled:
                compiled[tid] = compile_original(row, *args, **kwargs)
            rule = deepcopy(compiled[tid])
            if tid == current['source']:
                observed.append(tid)
                field = current['field']
                if field == 'source_binding':
                    rule['binding'] = current['value']
                else:
                    choice = rule['cached_pools'][0]['groups'][0]['choices'][current['index']]
                    target = choice if field == 'weight' else choice['grants'][0]
                    target[field] = current['value']
            return rule

        cases = []
        for tid in BOXES:
            for index, grant in enumerate(EXPECTED_GRANTS):
                changes = [('template_id', TARGETS[(index + 1) % 52]), ('count', 2),
                           ('bound', not grant['bound']), ('binding', 1), ('binding', 2),
                           ('weight', WEIGHTS[tid][index] + 1)]
                cases.extend((tid, index, field, value) for field, value in changes)
            cases.extend((tid, 0, 'source_binding', value) for value in (0, 1))
        cases.extend((tid, 0, 'bound', False) for tid in OLD_SOURCES)
        self.assertEqual(len(cases), 653)
        # 重用同一原快照的读取/解析和未变编译基线，653次均调用真实注册校验。
        reads = lru_cache(maxsize=None)(Path.read_bytes)
        loads = lru_cache(maxsize=None)(json.loads)
        with patch.object(Path, 'read_bytes', reads), patch.object(json, 'loads', loads), \
                patch.object(cached, 'compile_cached', compile_mutant):
            for tid, index, field, value in cases:
                with self.subTest(source=tid, branch=index, field=field, value=value):
                    current.update(source=tid, index=index, field=field, value=value)
                    observed.clear()
                    document = dict(items={}, unsupported={})
                    with self.assertRaises(ValueError) as error:
                        cached.apply_cached_rules(document)
                    self.assertEqual(observed, [tid])
                    message = (f'Original Bianshi box mixed-binding rewards changed: {tid}'
                               if tid in BOXES and field not in ('weight', 'source_binding')
                               else f'Original client box rewards changed: {tid}')
                    self.assertEqual(str(error.exception), message)
                    self.assertNotIn(str(tid), document['items'])
        for tid in BOXES:
            self.assertEqual(compiled[tid], self.rules[tid])
        for tid in OLD_SOURCES:
            self.assertTrue(all(grant['bound'] is True for grant in reward_grants(compiled[tid])))

    def test_source_contract_drift_rejects_at_real_registration_boundary(self):
        for tid, (pool_id, _) in BOXES.items():
            changes = [dict(min_level=2), dict(max_level=150), dict(batch_max=2),
                       dict(cooldown=201), dict(active_open=1),
                       dict(other_effect=f'LuaActorUseRandomBox({pool_id});')]
            for change in changes:
                with self.subTest(source=tid, change=change):
                    document = dict(self.original_rows, items=self.original_rows['items'].copy())
                    row = document['items'][str(tid)] = deepcopy(self.original_rows['items'][str(tid)])
                    row.update(change)
                    registered = self.assert_read_change_rejected(ROW_SOURCE,
                        json.dumps(document, ensure_ascii=False).encode('utf-8'),
                        f'Original client box use limits changed: {tid}')
                    self.assertNotIn(str(tid), registered['items'])
        self.assertEqual(self.original_rows, json.loads(ROW_SOURCE.read_bytes()))

    def test_original_snapshot_sha_drift_rejects_at_real_registration_boundary(self):
        for source, message in ((POOL_SOURCE, 'Original client box pool evidence changed'),
                                (POLICY_SOURCE, 'Original client box item policy evidence changed')):
            with self.subTest(resource=source.name):
                document = self.assert_read_change_rejected(source, source.read_bytes() + b'\n', message)
                self.assertTrue(set(map(str, BOXES)).isdisjoint(document['items']))


if __name__ == '__main__':
    unittest.main()
