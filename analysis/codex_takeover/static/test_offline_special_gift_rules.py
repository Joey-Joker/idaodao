"""本地递增礼包规则：核对原奖励、绑定和下游三分支，不读写角色档。"""
from collections import Counter
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from gift_catalog import load_catalog, reward_grants
from gift_decoded_cached_rules import compile_pool
from gift_simple_rules import bound_silver_capacity

MODE = 'offline_progressive_pity'
SOURCES = {2491252: '65000', 2491253: '65001', 1801419: '65002'}
NPC_POOLS = {2491252: 30324, 2491253: 30325}
FIXED = {2491252: [(3000383, 2)], 2491253: [(1801578, 1)], 1801419: []}
SILVER = {2491252: 1000000, 2491253: 1500000, 1801419: 0}


class OfflineSpecialGiftRulesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load_catalog()
        cls.rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
        cls.items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
        cls.audit = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())
        cls.policies = cls.audit['item_policies']
        cls.pools = {
            row['m_nId']: row
            for row in json.loads((ROOT / 'static/gifts/npc401_resources_20261112/NpcDropTableClient_Retail_rows.json').read_bytes())
        }
        cls.rules = {tid: cls.catalog['items'][str(tid)] for tid in SOURCES}

    def test_exact_enabled_sources_and_independent_progress_keys(self):
        self.assertEqual(
            {row['id'] for row in self.catalog['items'].values() if row.get('mode') == MODE},
            set(SOURCES) | {19231, 19232, 19724, 2491234},
        )
        for tid, progress_key in SOURCES.items():
            with self.subTest(source=tid):
                rule = self.rules[tid]
                self.assertEqual(rule['id'], tid)
                self.assertEqual(rule['mode'], MODE)
                self.assertEqual(rule['progress_key'], progress_key)
                self.assertNotIn(str(tid), self.catalog['unsupported'])

    def test_source_metadata_binding_and_original_batch_limits(self):
        for tid, rule in self.rules.items():
            with self.subTest(source=tid):
                source = self.rows[str(tid)]
                self.assertEqual(rule['name'], source['name'])
                self.assertEqual(rule['script'], source['other_effect'])
                self.assertEqual(rule['min_level'], source['min_level'])
                self.assertEqual(rule['max_level'], source['max_level'])
                self.assertEqual(rule['cooldown_ms'], round(source['cooldown']))
                self.assertEqual(rule['binding'], self.policies[str(tid)]['binding'])
                self.assertEqual(rule['binding'], 2)
                self.assertEqual(rule['batch_max'], 1 if tid == 1801419 else 99)
                self.assertEqual(rule['batch_max'], source['batch_max'])

    def test_fixed_items_are_retained_per_box_with_original_binding(self):
        for tid, rule in self.rules.items():
            with self.subTest(source=tid):
                expected = [
                    dict(template_id=target, count=count, bound=True,
                         binding=self.policies[str(target)]['binding'])
                    for target, count in FIXED[tid]
                ]
                self.assertEqual(rule['grants'], expected)

    def test_fixed_wallet_rewards_are_retained_per_box(self):
        for tid, rule in self.rules.items():
            with self.subTest(source=tid):
                actual = [(row['currency'], row['count']) for row in rule['wallet_grants']]
                expected = [('bound_silver', SILVER[tid])] if SILVER[tid] else []
                self.assertEqual(actual, expected)
                if SILVER[tid]:
                    self.assertIn(
                        f'LuaAddActorMoney(1,{SILVER[tid]}*GetItemBatchUseCount(),true)',
                        self.rows[str(tid)]['other_effect'],
                    )

    def test_fixed_silver_retains_wallet_capacity_check(self):
        expected = bound_silver_capacity(self.audit['money_limits'])
        for tid in NPC_POOLS:
            with self.subTest(source=tid):
                self.assertEqual(self.rules[tid]['wallet_capacity_checks'], [expected])

    def test_each_progressive_pool_has_unique_ids_and_both_positive_partitions(self):
        for tid, rule in self.rules.items():
            with self.subTest(source=tid):
                choices = rule['progressive_choices']
                self.assertTrue(choices)
                ids = [choice['choice_id'] for choice in choices]
                self.assertEqual(len(ids), len(set(ids)))
                self.assertTrue(all(type(choice_id) is int for choice_id in ids))
                for choice in choices:
                    self.assertIs(type(choice['weight']), int)
                    self.assertGreater(choice['weight'], 0)
                    self.assertIs(type(choice['rare']), bool)
                    self.assertTrue(choice['grants'] or choice['wallets'])
                self.assertEqual({choice['rare'] for choice in choices}, {False, True})

    def test_special_offer_pool_rewards_weights_and_partitions_match_resources(self):
        for tid, pool_id in NPC_POOLS.items():
            with self.subTest(source=tid, pool=pool_id):
                self.assertIn(
                    f'LuaActorUseRandomBox({pool_id},true,GetItemBatchUseCount())',
                    self.rows[str(tid)]['other_effect'],
                )
                pool = self.pools[pool_id]
                expected = Counter()
                for parcel in pool['m_vecNpcDropParcels']:
                    for group in parcel['m_vecNpcDropItemGroups']:
                        for node in group['m_vecNpcDropItems']:
                            target = node['m_nItemId']
                            self.assertEqual(node['m_enType'], 0)
                            bound = bool(pool['m_bBound'] or parcel['m_bBound']
                                         or group['m_bBound'] or node['m_bBound'])
                            expected[(target, node['m_nCount'], bound,
                                      self.policies[str(target)]['binding'],
                                      node['m_nWeight'], bool(node['m_nIndepDropCtrlId']))] += 1
                actual = Counter()
                for choice in self.rules[tid]['progressive_choices']:
                    self.assertEqual(choice['wallets'], [])
                    grant, = choice['grants']
                    actual[(grant['template_id'], grant['count'], grant['bound'],
                            grant['binding'], choice['weight'], choice['rare'])] += 1
                self.assertEqual(actual, expected)

    def test_zanhua_primary_control_retains_all_reward_branches(self):
        control, = [row for row in self.audit['controls'] if row['id'] == 1010]
        self.assertEqual(control['drop_ids'], list(range(10155, 10162)))
        drops = {row['id']: row for row in self.audit['drops']}
        expected = Counter()
        for drop_id in control['drop_ids']:
            drop = drops[drop_id]
            reward = self.audit['rewards'][str(drop['reward_id'])]
            target, = reward['item_ids']
            count, = reward['item_counts']
            bound, = reward['item_bind']
            expected[(target, count, bool(bound), self.policies[str(target)]['binding'],
                      drop['prob'], drop['type'] == 3)] += 1
        actual = Counter()
        for choice in self.rules[1801419]['progressive_choices']:
            self.assertEqual(choice['wallets'], [])
            grant, = choice['grants']
            actual[(grant['template_id'], grant['count'], grant['bound'],
                    grant['binding'], choice['weight'], choice['rare'])] += 1
        self.assertEqual(actual, expected)

    def test_zanhua_secondary_pool_is_not_lost_or_replaced_by_primary_pool(self):
        self.assertEqual(
            self.rows['1801419']['other_effect'],
            'ItemGiftDropReward(1010);LuaActorUseRandomBox(30288)',
        )
        expected = compile_pool(self.pools[30288], self.items, self.policies)
        self.assertEqual(self.rules[1801419]['cached_pools'], [expected])

    def test_reward_discovery_includes_fixed_progressive_and_cached_grants(self):
        for tid, rule in self.rules.items():
            with self.subTest(source=tid):
                expected = [*rule['grants']]
                for choice in rule['progressive_choices']:
                    expected.extend(choice['grants'])
                for pool in rule.get('cached_pools', []):
                    for group in pool['groups']:
                        for choice in group['choices']:
                            expected.extend(choice['grants'])
                signature = lambda grant: (grant['template_id'], grant['count'], grant['bound'], grant['binding'])
                self.assertEqual(Counter(map(signature, reward_grants(rule))), Counter(map(signature, expected)))

    def test_collector_downstream_box_keeps_exact_three_bound_outcomes(self):
        self.assertTrue(any(
            grant['template_id'] == 2491102
            for choice in self.rules[2491253]['progressive_choices']
            for grant in choice['grants']
        ))
        rule = self.catalog['items']['2491102']
        self.assertNotIn('2491102', self.catalog['unsupported'])
        self.assertEqual(rule['mode'], 'offline_equal_choice')
        self.assertEqual(rule['script'], self.rows['2491102']['other_effect'])
        self.assertEqual(rule['binding'], self.policies['2491102']['binding'])
        self.assertEqual(rule['binding'], 2)
        self.assertEqual(rule['batch_max'], 1)
        self.assertEqual(rule.get('grants', []), [])
        expected = Counter((target, 1, True, self.policies[str(target)]['binding'])
                           for target in (20200964, 20200965, 20200966))
        actual = Counter()
        for choice in rule['random_choices']:
            grant, = choice
            actual[(grant['template_id'], grant['count'], grant['bound'], grant['binding'])] += 1
        self.assertEqual(actual, expected)
        self.assertNotIn('progress_key', rule)


if __name__ == '__main__':
    unittest.main(verbosity=2)
