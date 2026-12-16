"""随机师妹金色心法残页：原池两票、零冷却和源范围注册边界。"""
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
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
SOURCE_ID = 1801033
POOL_ID = 9950
TARGETS = (1084401, 1084402)
OLD_SOURCES = (1000724, 1000725, 2490098, 1801200, 1001234, 2490380,
               2490554, 2490592, 2490615, 2490712, 2490868, 2490871,
               1001450, 2490509, 2490395, 2490560, 2490396, 2490561,
               88302, 1801057, 1801058, 2460008, 2490542, 2490667, 2490757,
               1001049, 1001050, 1000723, 1000812)
MIXED_SOURCES = (1001049, 1001050)
UNBOUND_REWARDS = {120703, 120803, 120903, 121003}
USE_CONTRACT = dict(
    min_level=1, max_level=0, sex=[1, 2, 3], careers=[-1], active_open=0, use_num=1,
    condition='', other_batch_effect='', client_effect='', preprocess=0, skill=0, quest=0,
    extra_type=0, extra_param=0, batch_max=1, multi_select=0, choose_num=0, use_rewards=[],
    gift_drop_ctrl=0, reward_id=0, cost_item=0, cost_item_id=0, cost_item_counts=[], cooldown=0,
)
EXPECTED_GRANTS = [dict(template_id=tid, count=1, bound=True, binding=0) for tid in TARGETS]
EXPECTED_GROUP = dict(parcel_index=0, group_index=0,
    probability=dict(numerator=1, denominator=1), rounds=1, total_weight=2, choices=[
        dict(index=index, weight=1, grants=[deepcopy(grant)])
        for index, grant in enumerate(EXPECTED_GRANTS)])
EXPECTED_RULE = dict(
    id=SOURCE_ID, name='随机师妹金色心法残页', min_level=1, max_level=0, binding=2, cooldown_ms=0,
    script='LuaActorUseRandomBox(9950)', grants=[], mode='native_cached_random', wallet_grants=[],
    cached_pools=[dict(pool_id=POOL_ID, groups=[EXPECTED_GROUP])], batch_max=1,
    policy='Offline complete normal cached groups: independent configured group probabilities and '
           'weighted rounds. Use explicit cached reward binding; unknown conditional binding, '
           'independent-drop controls and other effects stay disabled.',
)


class Phase38CachedRuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original_rows = json.loads(ROW_SOURCE.read_bytes())
        items = json.loads(ITEM_SOURCE.read_bytes())['items']
        policies = json.loads(POLICY_SOURCE.read_bytes())
        pools = {pool['m_nId']: pool for pool in json.loads(POOL_SOURCE.read_bytes())}
        cls.pool = deepcopy(pools[POOL_ID])
        cls.row = deepcopy(cls.original_rows['items'][str(SOURCE_ID)])
        cls.policies = {str(tid): deepcopy(policies[str(tid)]) for tid in (SOURCE_ID, *TARGETS)}
        cls.rules = {}
        for tid in (SOURCE_ID, *OLD_SOURCES):
            row = deepcopy(cls.original_rows['items'][str(tid)])
            pool_id = int(row['other_effect'].removeprefix('LuaActorUseRandomBox(')
                          .removesuffix(';').removesuffix(')'))
            pool = deepcopy(pools[pool_id])
            keys = {str(tid), *(str(node['m_nItemId']) for parcel in pool['m_vecNpcDropParcels']
                               for group in parcel['m_vecNpcDropItemGroups']
                               for node in group['m_vecNpcDropItems'])}
            cls.rules[tid] = cached.compile_cached(row,
                {key: deepcopy(items[key]) for key in keys},
                dict(item_policies={key: deepcopy(policies[key]) for key in keys},
                     npc_drop_client=dict(matches=[])), decoded_pools={pool_id: pool})
        cls.registered = dict(items={}, unsupported={str(SOURCE_ID): dict(reason='pending')})
        cached.apply_cached_rules(cls.registered)

    def assert_read_change_rejected(self, source, raw, message):
        read_bytes = Path.read_bytes
        observed = []
        document = dict(items={}, unsupported={str(SOURCE_ID): dict(reason='pending')})

        def read(path):
            if path == source:
                observed.append(path)
                return raw
            return read_bytes(path)

        with patch.object(Path, 'read_bytes', read):
            with self.assertRaises(ValueError) as error:
                cached.apply_cached_rules(document)
        self.assertEqual(observed, [source])
        self.assertEqual(str(error.exception), message)
        self.assertNotIn(str(SOURCE_ID), document['items'])
        self.assertEqual(document['unsupported'][str(SOURCE_ID)], dict(reason='pending'))
        return document

    def test_original_sha_exact_source_contract_and_two_bound_nodes(self):
        for path, digest in SOURCE_HASHES.items():
            with self.subTest(resource=path.name):
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)
        self.assertEqual({key: self.row[key] for key in USE_CONTRACT}, USE_CONTRACT)
        self.assertEqual((self.row['id'], self.row['name'], self.row['other_effect']),
                         (SOURCE_ID, '随机师妹金色心法残页', 'LuaActorUseRandomBox(9950)'))
        self.assertEqual((self.pool['m_nId'], self.pool['m_bBound']), (POOL_ID, False))
        parcel, = self.pool['m_vecNpcDropParcels']
        self.assertEqual((parcel['m_fPosibility'], parcel['m_bBound']), (1.0, False))
        group, = parcel['m_vecNpcDropItemGroups']
        self.assertEqual((group['m_fPosibility'], group['m_nRound'], group['m_bBound']),
                         (1.0, 1, True))
        self.assertEqual([(node['m_nId'], node['m_nItemId'], node['m_nCount'],
                           node['m_nWeight'], node['m_bBound'])
                          for node in group['m_vecNpcDropItems']],
                         [(index, target, 1, 1, True) for index, target in enumerate(TARGETS)])
        for key, policy in self.policies.items():
            with self.subTest(template_id=key):
                self.assertEqual(policy['binding'], 2 if int(key) == SOURCE_ID else 0)
                self.assertEqual({field: policy[field] for field in cached.LIFETIME},
                                 dict.fromkeys(cached.LIFETIME, 0))
                self.assertEqual((policy['expire_cron'], policy['expire_cron2']), ([], []))

    def test_complete_registration_equals_direct_original_compile_and_preserves_old_rules(self):
        self.assertEqual(self.rules[SOURCE_ID], EXPECTED_RULE)
        self.assertEqual(self.registered['items'][str(SOURCE_ID)], self.rules[SOURCE_ID])
        self.assertEqual(reward_grants(self.rules[SOURCE_ID]), EXPECTED_GRANTS)
        self.assertNotIn(str(SOURCE_ID), self.registered['unsupported'])
        self.assertEqual(len(OLD_SOURCES), 29)
        for tid in OLD_SOURCES:
            with self.subTest(previous_source=tid):
                rule = self.rules[tid]
                self.assertEqual(self.registered['items'][str(tid)], rule)
                self.assertEqual(rule['binding'], 0 if tid == 1000812 else 2)
                self.assertEqual(rule['min_level'], 30 if tid == 88302 else 10 if tid == 1000812 else 1)
                self.assertEqual(rule['cooldown_ms'], 0 if tid in (1801200, 88302)
                                 else 50 if tid == 2490098 else 200)
                self.assertEqual(rule['batch_max'], 1)
                self.assertEqual(rule['script'].endswith(';'), tid in (1801057, 1801058))
                self.assertEqual({grant['template_id'] for grant in reward_grants(rule)
                                  if grant['bound'] is False},
                                 UNBOUND_REWARDS if tid in MIXED_SOURCES else set())

    def test_both_equal_weight_tickets_keep_exact_binding_outcomes_and_rule_immutable(self):
        rule = self.rules[SOURCE_ID]
        original = deepcopy(rule)
        for ticket, grant in enumerate(EXPECTED_GRANTS):
            with self.subTest(ticket=ticket, reward=grant['template_id']):
                random = Mock(return_value=ticket)
                self.assertEqual(cached.draw_cached(rule, random, include_wallets=True), (
                    [(grant, 1)],
                    [dict(pool_id=POOL_ID, parcel_index=0, group_index=0, item_index=ticket)], []))
                random.assert_called_once_with(2)
        self.assertEqual(rule, original)

    def test_registration_binding_and_group_rejections_remain_source_scoped(self):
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
                field, value = current['field'], current['value']
                group = rule['cached_pools'][0]['groups'][0]
                if field == 'source_binding':
                    rule['binding'] = value
                elif field == 'groups':
                    rule['cached_pools'][0]['groups'].append(deepcopy(group))
                elif field in ('probability', 'rounds'):
                    group[field] = value
                elif field == 'weight':
                    group['choices'][current['index']][field] = value
                else:
                    group['choices'][current['index']]['grants'][0][field] = value
            return rule

        cases = [(SOURCE_ID, index, field, value) for index in range(2)
                 for field, value in (('bound', False), ('weight', 2))]
        cases.extend((SOURCE_ID, 0, 'source_binding', value) for value in (0, 1))
        cases.extend((SOURCE_ID, 0, field, value) for field, value in
                     (('probability', dict(numerator=1, denominator=2)), ('rounds', 2), ('groups', 2)))
        for tid in OLD_SOURCES:
            binding = 0 if tid == 1000812 else 2
            cases.extend((tid, 0, 'source_binding', value) for value in (0, 1, 2) if value != binding)
            if tid not in MIXED_SOURCES:
                cases.append((tid, 0, 'bound', False))
        for tid in MIXED_SOURCES:
            choices = self.rules[tid]['cached_pools'][0]['groups'][0]['choices']
            indices = [0, *(index for index, choice in enumerate(choices)
                            if choice['grants'][0]['template_id'] in UNBOUND_REWARDS)]
            cases.extend((tid, index, 'bound', not choices[index]['grants'][0]['bound'])
                         for index in indices)
            cases.extend((tid, 0, 'binding', value) for value in (1, 2))
        self.assertEqual(len(cases), 108)
        reads = lru_cache(maxsize=None)(Path.read_bytes)
        loads = lru_cache(maxsize=None)(json.loads)
        with patch.object(Path, 'read_bytes', reads), patch.object(json, 'loads', loads), \
                patch.object(cached, 'compile_cached', compile_mutant):
            for tid, index, field, value in cases:
                with self.subTest(source=tid, branch=index, field=field, value=value):
                    current.update(source=tid, index=index, field=field, value=value)
                    observed.clear()
                    document = dict(items={}, unsupported={str(tid): dict(reason='pending')})
                    with self.assertRaises(ValueError) as error:
                        cached.apply_cached_rules(document)
                    self.assertEqual(observed, [tid])
                    message = (f'Original Bianshi box mixed-binding rewards changed: {tid}'
                               if tid in MIXED_SOURCES and field != 'source_binding'
                               else f'Original client box rewards changed: {tid}')
                    self.assertEqual(str(error.exception), message)
                    self.assertNotIn(str(tid), document['items'])
                    self.assertEqual(document['unsupported'][str(tid)], dict(reason='pending'))
        for tid in (SOURCE_ID, *OLD_SOURCES):
            self.assertEqual(compiled[tid], self.rules[tid])

    def test_zero_cooldown_and_exact_script_drift_rejects_without_widening_old_limits(self):
        cases = [(SOURCE_ID, change) for change in (
            dict(min_level=0), dict(min_level=2), dict(max_level=150),
            dict(batch_max=0), dict(batch_max=2), dict(cooldown=-1), dict(cooldown=1),
            dict(cooldown=200), dict(active_open=1),
            dict(other_effect='LuaActorUseRandomBox(9950);'),
            dict(other_effect='LuaActorUseRandomBox(9980)'))]
        cases.extend((tid, change) for tid, change in (
            (1000723, dict(min_level=10)), (1000812, dict(min_level=1)),
            (88302, dict(min_level=1)), (1801200, dict(cooldown=200)),
            (2460008, dict(cooldown=0)),
            (1801057, dict(other_effect='LuaActorUseRandomBox(9953)')),
            (1801058, dict(other_effect='LuaActorUseRandomBox(9954)'))))
        self.assertEqual(len(cases), 18)
        for tid, change in cases:
            with self.subTest(source=tid, change=change):
                document = dict(self.original_rows, items=self.original_rows['items'].copy())
                row = document['items'][str(tid)] = deepcopy(self.original_rows['items'][str(tid)])
                row.update(change)
                registered = self.assert_read_change_rejected(ROW_SOURCE,
                    json.dumps(document, ensure_ascii=False).encode('utf-8'),
                    f'Original client box use limits changed: {tid}')
                self.assertNotIn(str(tid), registered['items'])
        self.assertEqual(self.original_rows, json.loads(ROW_SOURCE.read_bytes()))

    def test_original_evidence_sha_drift_rejects_at_real_registration_boundary(self):
        for source, message in ((POOL_SOURCE, 'Original client box pool evidence changed'),
                                (POLICY_SOURCE, 'Original client box item policy evidence changed')):
            with self.subTest(resource=source.name):
                registered = self.assert_read_change_rejected(source, source.read_bytes() + b'\n', message)
                self.assertTrue(set(map(str, (SOURCE_ID, *OLD_SOURCES))).isdisjoint(registered['items']))


if __name__ == '__main__':
    unittest.main()
