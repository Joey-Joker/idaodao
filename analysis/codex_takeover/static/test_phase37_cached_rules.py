"""绿色/全紫砭石礼盒：31原票值及源绑定、等级特例的注册范围。"""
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

from static import test_phase36_cached_rules as phase36
import gift_cached_random_rules as cached
from gift_catalog import reward_grants


ROW_SOURCE = phase36.ROW_SOURCE
ITEM_SOURCE = phase36.ITEM_SOURCE
POOL_SOURCE = phase36.POOL_SOURCE
POLICY_SOURCE = phase36.POLICY_SOURCE
GREEN = (110102, 110202, 110302, 110402, 110502,
         120102, 120202, 120302, 120402, 120502,
         130102, 130202, 130302, 130402, 130502)
PURPLE = (110602, 110702, 110802, 110902, 120602, 120702, 120802, 120902,
          121002, 130602, 130702, 130802, 130902, 131002, 131102, 131202)
BOXES = {
    1000723: (9516, 1, 2, '绿色砭石随机礼包', GREEN),
    1000812: (9342, 10, 0, '全紫砭石礼盒', PURPLE),
}
EXPECTED_GROUPS = {tid: dict(parcel_index=0, group_index=0,
    probability=dict(numerator=1, denominator=1), rounds=1, total_weight=len(targets), choices=[
        dict(index=index, weight=1, grants=[dict(template_id=target, count=1, bound=True, binding=0)])
        for index, target in enumerate(targets)])
    for tid, (_, _, _, _, targets) in BOXES.items()}
OLD_SOURCES = phase36.OLD_SOURCES + tuple(phase36.BOXES)


class Phase37CachedRuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original_rows = json.loads(ROW_SOURCE.read_bytes())
        items = json.loads(ITEM_SOURCE.read_bytes())['items']
        policies = json.loads(POLICY_SOURCE.read_bytes())
        cls.pools = {pool['m_nId']: pool for pool in json.loads(POOL_SOURCE.read_bytes())
                     if pool['m_nId'] in (9516, 9342)}
        keys = set(map(str, (*BOXES, *GREEN, *PURPLE)))
        cls.rows = {tid: deepcopy(cls.original_rows['items'][str(tid)]) for tid in BOXES}
        cls.policies = {key: deepcopy(policies[key]) for key in keys}
        local_items = {key: deepcopy(items[key]) for key in keys}
        cls.rules = {tid: cached.compile_cached(deepcopy(cls.rows[tid]), deepcopy(local_items),
            dict(item_policies=deepcopy(cls.policies), npc_drop_client=dict(matches=[])),
            decoded_pools={pool_id: deepcopy(cls.pools[pool_id])})
            for tid, (pool_id, _, _, _, _) in BOXES.items()}
        cls.registered = dict(items={}, unsupported={str(tid): dict(reason='pending') for tid in BOXES})
        cached.apply_cached_rules(cls.registered)

    def assert_read_change_rejected(self, source, raw, message):
        read_bytes = Path.read_bytes
        observed = []
        document = dict(items={}, unsupported={})
        with TemporaryDirectory(prefix='phase37-cached-rules-') as directory:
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

    def test_original_resource_sha_source_contracts_and_all_31_nodes(self):
        for path, digest in phase36.SOURCE_HASHES.items():
            with self.subTest(resource=path.name):
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)
        for tid, (pool_id, min_level, binding, name, targets) in BOXES.items():
            with self.subTest(source=tid):
                row = self.rows[tid]
                contract = dict(phase36.USE_CONTRACT, min_level=min_level)
                self.assertEqual({key: row[key] for key in contract}, contract)
                self.assertEqual((row['id'], row['name'], row['other_effect']),
                                 (tid, name, f'LuaActorUseRandomBox({pool_id})'))
                self.assertEqual(self.policies[str(tid)]['binding'], binding)
                self.assertEqual(len(targets), 15 if tid == 1000723 else 16)
                self.assertEqual(len(set(targets)), len(targets))
                parcels = self.pools[pool_id]['m_vecNpcDropParcels']
                self.assertEqual(len(parcels), 1)
                groups = parcels[0]['m_vecNpcDropItemGroups']
                self.assertEqual(len(groups), 1)
                group = groups[0]
                self.assertEqual((group['m_fPosibility'], group['m_nRound'], group['m_bBound']),
                                 (1.0, 1, False))
                self.assertEqual([(node['m_nId'], node['m_nItemId'], node['m_nCount'],
                    node['m_nWeight'], node['m_bBound']) for node in group['m_vecNpcDropItems']],
                    [(index, target, 1, 1, True) for index, target in enumerate(targets)])
        for key, policy in self.policies.items():
            with self.subTest(template_id=key):
                self.assertEqual(policy['binding'], 2 if int(key) == 1000723 else 0)
                self.assertEqual({field: policy[field] for field in cached.LIFETIME},
                                 dict.fromkeys(cached.LIFETIME, 0))
                self.assertEqual((policy['expire_cron'], policy['expire_cron2']), ([], []))

    def test_exact_registration_preserves_two_rules_and_previous_mixed_binding(self):
        for tid, (pool_id, min_level, binding, name, _) in BOXES.items():
            with self.subTest(source=tid):
                rule = self.rules[tid]
                self.assertEqual((rule['id'], rule['name'], rule['mode'], rule['min_level'],
                    rule['max_level'], rule['binding'], rule['batch_max'], rule['cooldown_ms']),
                    (tid, name, 'native_cached_random', min_level, 0, binding, 1, 200))
                self.assertEqual((rule['script'], rule['grants'], rule['wallet_grants']),
                                 (f'LuaActorUseRandomBox({pool_id})', [], []))
                self.assertEqual(rule['cached_pools'], [dict(pool_id=pool_id, groups=[EXPECTED_GROUPS[tid]])])
                self.assertEqual(reward_grants(rule), [choice['grants'][0]
                                 for choice in EXPECTED_GROUPS[tid]['choices']])
                self.assertNotIn('progress_key', rule)
                self.assertNotIn('progressive_choices', rule)
                self.assertEqual(self.registered['items'].get(str(tid)), rule)
                self.assertNotIn(str(tid), self.registered['unsupported'])
        for tid, (pool_id, _) in phase36.BOXES.items():
            with self.subTest(previous_mixed_binding_source=tid):
                rule = self.registered['items'][str(tid)]
                self.assertEqual(rule['binding'], 2)
                self.assertEqual(rule['min_level'], 1)
                self.assertEqual(rule['cached_pools'],
                                 [dict(pool_id=pool_id, groups=[phase36.EXPECTED_GROUPS[tid]])])
                self.assertEqual({grant['template_id'] for grant in reward_grants(rule)
                                  if grant['bound'] is False}, phase36.UNBOUND)

    def test_all_31_tickets_preserve_equal_weights_bound_grants_and_outcomes(self):
        visited = 0
        for tid, (pool_id, _, _, _, targets) in BOXES.items():
            original = deepcopy(self.rules[tid])
            occurrences = Counter()
            for index, target in enumerate(targets):
                with self.subTest(source=tid, ticket=index):
                    random = Mock(return_value=index)
                    grant = dict(template_id=target, count=1, bound=True, binding=0)
                    self.assertEqual(cached.draw_cached(self.rules[tid], random, include_wallets=True), (
                        [(grant, 1)],
                        [dict(pool_id=pool_id, parcel_index=0, group_index=0, item_index=index)], []))
                    random.assert_called_once_with(len(targets))
                    occurrences[index] += 1
                    visited += 1
            self.assertEqual(occurrences, Counter(dict.fromkeys(range(len(targets)), 1)))
            self.assertEqual(self.rules[tid], original)
        self.assertEqual(visited, 31)

    def test_registration_binding_exceptions_remain_source_scoped(self):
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
                if current['field'] == 'source_binding':
                    rule['binding'] = current['value']
                else:
                    grant = rule['cached_pools'][0]['groups'][0]['choices'][current['index']]['grants'][0]
                    grant[current['field']] = current['value']
            return rule

        cases = []
        for tid, (_, _, binding, _, targets) in BOXES.items():
            cases.extend((tid, index, 'bound', False) for index in range(len(targets)))
            cases.extend((tid, 0, 'source_binding', value) for value in (0, 1, 2) if value != binding)
        for tid in OLD_SOURCES:
            cases.extend((tid, 0, 'source_binding', value) for value in (0, 1))
            if tid not in phase36.BOXES:
                cases.append((tid, 0, 'bound', False))
        for tid in phase36.BOXES:
            indices = [0, *(index for index, target in enumerate(phase36.TARGETS)
                             if target in phase36.UNBOUND)]
            cases.extend((tid, index, 'bound', not phase36.EXPECTED_GRANTS[index]['bound'])
                         for index in indices)
            cases.extend((tid, 0, 'binding', value) for value in (1, 2))
        self.assertEqual(len(cases), 128)
        # 只复用未变原快照和编译基线；每一反例均执行真实注册守卫。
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
                               if tid in phase36.BOXES and field != 'source_binding'
                               else f'Original client box rewards changed: {tid}')
                    self.assertEqual(str(error.exception), message)
                    self.assertNotIn(str(tid), document['items'])
        for tid in BOXES:
            self.assertEqual(compiled[tid], self.rules[tid])
        for tid in OLD_SOURCES:
            self.assertEqual(compiled[tid]['binding'], 2)

    def test_exact_min10_and_source_contract_drift_rejects_at_registration(self):
        for tid, (pool_id, _, _, _, _) in BOXES.items():
            changes = [dict(max_level=150), dict(batch_max=2), dict(cooldown=201),
                       dict(active_open=1), dict(other_effect=f'LuaActorUseRandomBox({pool_id});')]
            changes.extend(dict(min_level=level) for level in ((10,) if tid == 1000723 else (1, 9, 11)))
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

    def test_snapshot_sha_drift_rejects_at_real_registration_boundary(self):
        for source, message in ((POOL_SOURCE, 'Original client box pool evidence changed'),
                                (POLICY_SOURCE, 'Original client box item policy evidence changed')):
            with self.subTest(resource=source.name):
                document = self.assert_read_change_rejected(source, source.read_bytes() + b'\n', message)
                self.assertTrue(set(map(str, BOXES)).isdisjoint(document['items']))


if __name__ == '__main__':
    unittest.main()
