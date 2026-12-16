"""三款原缓存礼盒：精确奖励、独立概率和实际注册边界。"""
from collections import Counter
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, call, patch
import hashlib
import json
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gift_catalog import load_catalog, reward_grants
import gift_cached_random_rules as cached


ROOT = Path(__file__).resolve().parents[1]
ROW_SOURCE = ROOT / 'static/gifts/item_gift_rows.json'
POOL_SOURCE = ROOT / 'static/gifts/npc401_resources_20261112/NpcDropTableClient_Retail_rows.json'
POLICY_SOURCE = ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json'
SOURCE_HASHES = {
    ROW_SOURCE: '3adb31ff46a573ebd31a2341408ae21130dd1ea571ea85e428a9730db9078499',
    POOL_SOURCE: 'e98448250de5a5c0d88446aa57678c65a316c835d015514f45f16603360b5a13',
    POLICY_SOURCE: '6f69074d4048c6ef7c943f82fdd612d6e25d9fd9c684cb256e715fd070792bbb',
}
SOURCES = {1801200: (9980, 0), 1001234: (30074, 200), 2490380: (9883, 200)}
SHIMEI = (1084401, 1084402, 1084403)
HUMAN = (1080101, 1080102, 1080103, 1080201, 1080202, 1080203,
         1080301, 1080302, 1080303, 1080401, 1080402, 1080403,
         1080501, 1080502, 1080503)
BAG = HUMAN + (1080601, 1080602, 1080603, 1080701, 1080702, 1080703,
               1080801, 1080802, 1080803, 1080901, 1080902, 1080903,
               1081101, 1081102, 1081103)
BAG_WEIGHTS = (450,) * 15 + (100,) * 6 + (25,) * 6 + (10,) * 3
BONUS_NUMERATOR = 13421773
BONUS_DENOMINATOR = 134217728
USE_CONTRACT = dict(
    min_level=1, max_level=0, sex=[1, 2, 3], careers=[-1], active_open=0, use_num=1,
    condition='', other_batch_effect='', client_effect='', preprocess=0, skill=0, quest=0,
    extra_type=0, extra_param=0, batch_max=1, multi_select=0, choose_num=0, use_rewards=[],
    gift_drop_ctrl=0, reward_id=0, cost_item=0, cost_item_id=0, cost_item_counts=[],
)


def expected_group(index, targets, weights, *, count=1, probability=(1, 1)):
    return dict(parcel_index=0, group_index=index,
                probability=dict(numerator=probability[0], denominator=probability[1]),
                rounds=1, total_weight=sum(weights), choices=[
                    dict(index=i, weight=weight, grants=[
                        dict(template_id=tid, count=count, bound=True, binding=0)])
                    for i, (tid, weight) in enumerate(zip(targets, weights))])


EXPECTED_GROUPS = {
    1801200: [expected_group(0, SHIMEI, (1,) * 3)],
    1001234: [expected_group(0, HUMAN, (1,) * 15)],
    2490380: [expected_group(0, BAG, BAG_WEIGHTS),
              expected_group(1, (1082001,), (1,), count=50,
                             probability=(BONUS_NUMERATOR, BONUS_DENOMINATOR))],
}


def compile_fixture(row, items, policies, pool):
    audit = dict(item_policies=policies, npc_drop_client=dict(matches=[]))
    return cached.compile_cached(row, items, audit, decoded_pools={pool['m_nId']: pool})


class CachedRuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rows = json.loads(ROW_SOURCE.read_bytes())['items']
        items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
        policies = json.loads(POLICY_SOURCE.read_bytes())
        pool_ids = {pool_id for pool_id, _ in SOURCES.values()}
        cls.pools = {pool['m_nId']: pool for pool in json.loads(POOL_SOURCE.read_bytes())
                     if pool['m_nId'] in pool_ids}
        keys = set(map(str, SOURCES)) | {str(node['m_nItemId'])
            for pool in cls.pools.values() for parcel in pool['m_vecNpcDropParcels']
            for group in parcel['m_vecNpcDropItemGroups'] for node in group['m_vecNpcDropItems']}
        cls.rows = {tid: deepcopy(rows[str(tid)]) for tid in SOURCES}
        cls.items = {key: deepcopy(items[key]) for key in keys}
        cls.policies = {key: deepcopy(policies[key]) for key in keys}
        cls.rules = {tid: compile_fixture(deepcopy(cls.rows[tid]), deepcopy(cls.items),
                                          deepcopy(cls.policies), deepcopy(cls.pools[pool_id]))
                     for tid, (pool_id, _) in SOURCES.items()}

    def fixture(self, tid):
        pool_id, _ = SOURCES[tid]
        return deepcopy(self.rows[tid]), deepcopy(self.items), deepcopy(self.policies), deepcopy(self.pools[pool_id])

    def assert_registration_rejects(self, source, raw):
        read_bytes = Path.read_bytes
        intercepted = []
        document = dict(items={}, unsupported={})
        with TemporaryDirectory(prefix='phase31-cached-rules-') as directory:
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

    def test_original_resource_hashes_match_candidate_evidence(self):
        for path, digest in SOURCE_HASHES.items():
            with self.subTest(resource=path.name):
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)

    def test_source_rows_keep_complete_original_use_contract(self):
        for tid, (pool_id, cooldown) in SOURCES.items():
            with self.subTest(source=tid):
                row = self.rows[tid]
                self.assertEqual({key: row[key] for key in USE_CONTRACT}, USE_CONTRACT)
                self.assertEqual((row['id'], row['other_effect'], row['cooldown']),
                                 (tid, f'LuaActorUseRandomBox({pool_id})', cooldown))
                self.assertEqual(self.policies[str(tid)]['binding'], 2)

    def test_compiled_sources_keep_limits_binding_and_native_mode(self):
        for tid, (_, cooldown) in SOURCES.items():
            with self.subTest(source=tid):
                rule = self.rules[tid]
                self.assertEqual((rule['id'], rule['mode'], rule['min_level'], rule['max_level'],
                                  rule['binding'], rule['batch_max'], rule['cooldown_ms']),
                                 (tid, 'native_cached_random', 1, 0, 2, 1, cooldown))
                self.assertEqual(rule['script'], self.rows[tid]['other_effect'])
                self.assertEqual((rule['grants'], rule['wallet_grants']), ([], []))
                self.assertNotIn('progress_key', rule)
                self.assertNotIn('progressive_choices', rule)

    def test_every_compiled_group_reward_count_weight_and_binding_is_exact(self):
        for tid, (pool_id, _) in SOURCES.items():
            with self.subTest(source=tid):
                self.assertEqual(self.rules[tid]['cached_pools'],
                                 [dict(pool_id=pool_id, groups=EXPECTED_GROUPS[tid])])
                expected = [grant for group in EXPECTED_GROUPS[tid]
                            for choice in group['choices'] for grant in choice['grants']]
                self.assertEqual(list(reward_grants(self.rules[tid])), expected)

    def test_catalog_registers_all_three_complete_rules(self):
        catalog = load_catalog()
        for tid in SOURCES:
            with self.subTest(source=tid):
                self.assertNotIn(str(tid), catalog['unsupported'])
                self.assertEqual(catalog['items'].get(str(tid)), self.rules[tid])

    def test_all_three_and_fifteen_equal_weight_tickets(self):
        for tid, targets in ((1801200, SHIMEI), (1001234, HUMAN)):
            pool_id, _ = SOURCES[tid]
            for ticket, target in enumerate(targets):
                with self.subTest(source=tid, ticket=ticket):
                    random = Mock(return_value=ticket)
                    result = cached.draw_cached(self.rules[tid], random, include_wallets=True)
                    self.assertEqual(result, (
                        [(dict(template_id=target, count=1, bound=True, binding=0), 1)],
                        [dict(pool_id=pool_id, parcel_index=0, group_index=0, item_index=ticket)], []))
                    random.assert_called_once_with(len(targets))

    def test_bag_all_7530_weighted_tickets_and_all_thirty_branch_counts(self):
        occurrences = Counter()
        lower = 0
        for index, (target, weight) in enumerate(zip(BAG, BAG_WEIGHTS)):
            for ticket in range(lower, lower + weight):
                with self.subTest(branch=index, ticket=ticket):
                    random = Mock(side_effect=(ticket, BONUS_NUMERATOR))
                    result = cached.draw_cached(self.rules[2490380], random, include_wallets=True)
                    self.assertEqual(result, (
                        [(dict(template_id=target, count=1, bound=True, binding=0), 1)],
                        [dict(pool_id=9883, parcel_index=0, group_index=0, item_index=index)], []))
                    self.assertEqual(random.call_args_list, [call(7530), call(BONUS_DENOMINATOR)])
                    occurrences[index] += 1
            lower += weight
        self.assertEqual(lower, 7530)
        self.assertEqual(occurrences, Counter(dict(enumerate(BAG_WEIGHTS))))

    def test_bag_bonus_probability_boundaries_are_independent_for_every_main_branch(self):
        lower = 0
        for index, (target, weight) in enumerate(zip(BAG, BAG_WEIGHTS)):
            for main_ticket in (lower, lower + weight - 1):
                for gate, hit in ((0, True), (BONUS_NUMERATOR - 1, True),
                                  (BONUS_NUMERATOR, False), (BONUS_DENOMINATOR - 1, False)):
                    with self.subTest(branch=index, main_ticket=main_ticket, gate=gate):
                        random = Mock(side_effect=(main_ticket, gate, 0) if hit else (main_ticket, gate))
                        planned = [(dict(template_id=target, count=1, bound=True, binding=0), 1)]
                        outcomes = [dict(pool_id=9883, parcel_index=0, group_index=0, item_index=index)]
                        calls = [call(7530), call(BONUS_DENOMINATOR)]
                        if hit:
                            planned.append((dict(template_id=1082001, count=50, bound=True, binding=0), 1))
                            outcomes.append(dict(pool_id=9883, parcel_index=0, group_index=1, item_index=0))
                            calls.append(call(1))
                        self.assertEqual(cached.draw_cached(self.rules[2490380], random, include_wallets=True),
                                         (planned, outcomes, []))
                        self.assertEqual(random.call_args_list, calls)
            lower += weight
        self.assertEqual(lower, 7530)

    def test_source_and_all_rewards_have_zero_lifetime_and_count_limits(self):
        for key, policy in self.policies.items():
            with self.subTest(template_id=key):
                self.assertEqual({field: policy[field] for field in cached.LIFETIME},
                                 dict.fromkeys(cached.LIFETIME, 0))
                self.assertEqual((policy['expire_cron'], policy['expire_cron2']), ([], []))
                self.assertEqual(policy['binding'], 2 if int(key) in SOURCES else 0)

    def test_lifetime_and_count_limit_drift_fails_closed_in_independent_fixture(self):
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

    def test_real_activity_group_and_node_controls_fail_closed(self):
        for tid in SOURCES:
            for field, value in (('m_iActivityArray', [1]), ('is_limitplay', 1),
                                 ('m_training_nodrop', True), ('m_bNeedCheckPickCondion', True)):
                with self.subTest(source=tid, pool_control=field):
                    row, items, policies, pool = self.fixture(tid)
                    pool[field] = value
                    with self.assertRaises(ValueError):
                        compile_fixture(row, items, policies, pool)
            for index in range(len(EXPECTED_GROUPS[tid])):
                for level, field in (('group', 'm_nDropCtrlId'), ('group', 'm_nItemListId'),
                                     ('group', 'm_iBoundSvrLevel'), ('group', 'm_iBoundSealLevel'),
                                     ('node', 'm_nIndepDropCtrlId'), ('node', 'm_nExtCount'),
                                     ('node', 'm_nValueLevelMin'), ('node', 'm_nValueLevelMax')):
                    with self.subTest(source=tid, group=index, level=level, field=field):
                        row, items, policies, pool = self.fixture(tid)
                        group = pool['m_vecNpcDropParcels'][0]['m_vecNpcDropItemGroups'][index]
                        target = group if level == 'group' else group['m_vecNpcDropItems'][0]
                        target[field] = 1
                        with self.assertRaises(ValueError):
                            compile_fixture(row, items, policies, pool)
            self.assertEqual(compile_fixture(*self.fixture(tid)), self.rules[tid])

    def test_additional_script_condition_cost_and_consumption_fail_closed(self):
        for tid in SOURCES:
            changes = (dict(other_effect=self.rows[tid]['other_effect'] + ';UnknownGiftEffect()'),
                       dict(condition='return HasVIP()'), dict(other_batch_effect='UnknownBatchEffect()'),
                       dict(client_effect='UnknownClientEffect()'), dict(cost_item=1), dict(skill=1),
                       dict(extra_type=1), dict(use_num=2))
            for change in changes:
                with self.subTest(source=tid, change=change):
                    row, items, policies, pool = self.fixture(tid)
                    row.update(change)
                    with self.assertRaises(ValueError):
                        compile_fixture(row, items, policies, pool)
            self.assertEqual(compile_fixture(*self.fixture(tid)), self.rules[tid])

    def test_generic_compiler_preserves_legal_source_parameters(self):
        for tid, (_, cooldown) in SOURCES.items():
            for field, output, value in (('min_level', 'min_level', 2), ('max_level', 'max_level', 150),
                                         ('cooldown', 'cooldown_ms', cooldown + 1)):
                with self.subTest(source=tid, field=field):
                    row, items, policies, pool = self.fixture(tid)
                    row[field] = value
                    self.assertEqual(compile_fixture(row, items, policies, pool)[output], value)
            for binding in (0, 1):
                with self.subTest(source=tid, binding=binding):
                    row, items, policies, pool = self.fixture(tid)
                    policies[str(tid)]['binding'] = binding
                    self.assertEqual(compile_fixture(row, items, policies, pool)['binding'], binding)

    def test_snapshot_byte_drift_rejects_at_real_registration_sha_boundary(self):
        for path, message in ((POOL_SOURCE, 'Original client box pool evidence changed'),
                              (POLICY_SOURCE, 'Original client box item policy evidence changed')):
            with self.subTest(resource=path.name):
                error, document = self.assert_registration_rejects(path, path.read_bytes() + b'\n')
                self.assertEqual(str(error), message)
                self.assertTrue(set(map(str, SOURCES)).isdisjoint(document['items']))

    def test_source_binding_drift_rejects_at_real_registration_policy_boundary(self):
        original = json.loads(POLICY_SOURCE.read_bytes())
        for tid in SOURCES:
            for binding in (0, 1):
                with self.subTest(source=tid, binding=binding):
                    document = original.copy()
                    policy = document[str(tid)] = deepcopy(original[str(tid)])
                    policy['binding'] = binding
                    error, registered = self.assert_registration_rejects(
                        POLICY_SOURCE, json.dumps(document, ensure_ascii=False).encode('utf-8'))
                    self.assertEqual(str(error), 'Original client box item policy evidence changed')
                    self.assertNotIn(str(tid), registered['items'])
        self.assertEqual(original, json.loads(POLICY_SOURCE.read_bytes()))

    def test_exact_source_contract_drift_rejects_at_real_registration_boundary(self):
        original = json.loads(ROW_SOURCE.read_bytes())
        for tid, (pool_id, cooldown) in SOURCES.items():
            changes = (dict(min_level=2), dict(max_level=150), dict(batch_max=2),
                       dict(cooldown=cooldown + 1), dict(active_open=1),
                       dict(other_effect=f'LuaActorUseRandomBox({pool_id + 1})'))
            for change in changes:
                with self.subTest(source=tid, change=change):
                    document = dict(original, items=original['items'].copy())
                    row = document['items'][str(tid)] = deepcopy(original['items'][str(tid)])
                    row.update(change)
                    error, registered = self.assert_registration_rejects(
                        ROW_SOURCE, json.dumps(document, ensure_ascii=False).encode('utf-8'))
                    self.assertEqual(str(error), f'Original client box use limits changed: {tid}')
                    self.assertNotIn(str(tid), registered['items'])
        self.assertEqual(original, json.loads(ROW_SOURCE.read_bytes()))

    def test_drawing_does_not_mutate_rule_or_create_progress_state(self):
        for tid in SOURCES:
            with self.subTest(source=tid):
                rule = deepcopy(self.rules[tid])
                original = deepcopy(rule)
                values = (0, BONUS_NUMERATOR - 1, 0) if tid == 2490380 else (0,)
                first = cached.draw_cached(rule, Mock(side_effect=values), include_wallets=True)
                second = cached.draw_cached(rule, Mock(side_effect=values), include_wallets=True)
                self.assertEqual(first, second)
                self.assertEqual(rule, original)


if __name__ == '__main__':
    unittest.main()
