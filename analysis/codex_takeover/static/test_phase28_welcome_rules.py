"""迎宾礼原资源编译与用户授权递增概率；只使用内存状态。"""
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, call

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gift_offline_welcome_rules as welcome
import offline_gift_probability as probability


class WelcomeRuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = welcome.ROOT
        cls.row = json.loads((root / 'static/gifts/item_gift_rows.json').read_bytes())['items']['2491234']
        all_items = json.loads((root / 'static/mall/item_catalog.json').read_bytes())['items']
        audit = json.loads((root / 'static/mall/original_resource_audit_20261111.json').read_bytes())
        cls.items = {str(tid): all_items[str(tid)] for tid in welcome.REQUIRED}
        cls.policies = {str(tid): audit['item_policies'][str(tid)] for tid in welcome.REQUIRED}
        cls.money_limits = audit['money_limits']
        pools = json.loads((root /
            'static/gifts/npc401_resources_20261112/NpcDropTableClient_Retail_rows.json').read_bytes())
        cls.pool = next(pool for pool in pools if pool['m_nId'] == 30304)

    def make_rule(self, **changes):
        args = dict(row=self.row, pool=self.pool, items=self.items,
                    policies=self.policies, money_limits=self.money_limits)
        args.update(changes)
        return welcome.compile_welcome(**args)

    def draw(self, rule, progress, rolls):
        rng = Mock(side_effect=[ticket for upper, ticket in rolls])
        result = probability.draw(rule, 1, progress, rng)
        self.assertEqual(rng.call_args_list, [call(upper) for upper, ticket in rolls])
        return result

    def test_fixed_rewards_limits_capacities_and_input_immutability(self):
        before = copy.deepcopy((self.row, self.pool, self.items, self.policies, self.money_limits))
        rule = self.make_rule()
        self.assertEqual((rule['id'], rule['name'], rule['mode'], rule['progress_key']),
                         (2491234, '灵琳阁迎宾礼(新)', 'offline_progressive_pity', '65006'))
        self.assertEqual((rule['min_level'], rule['max_level'], rule['binding'],
                          rule['batch_max'], rule['cooldown_ms']), (1, 0, 2, 1, 200))
        self.assertEqual(rule['script'], self.row['other_effect'])
        self.assertEqual(rule['grants'], [
            dict(template_id=10701029, count=20, bound=True, binding=0),
            dict(template_id=2490057, count=1, bound=True, binding=2)])
        self.assertEqual(rule['wallet_grants'], [
            dict(currency='bound_silver', count=500000),
            dict(currency='langwen_smelt_points', count=50)])
        self.assertEqual(rule['wallet_capacity_checks'], [
            dict(currency='bound_silver', required=0, maximum=500000000000, min_level=1, max_level=200),
            dict(currency='langwen_smelt_points', required=0, maximum=10000000, min_level=1, max_level=200)])
        self.assertEqual((self.row, self.pool, self.items, self.policies, self.money_limits), before)

    def test_explicit_rare_partition_and_original_binding_with_unknown_seal(self):
        rule = self.make_rule()
        self.assertEqual(self.pool['m_iBoundSealLevel'], 79763672)
        choices = rule['progressive_choices']
        self.assertEqual(choices, [
            dict(choice_id=0, weight=200, rare=False, wallets=[],
                 grants=[dict(template_id=2490908, count=1, bound=True, binding=2)]),
            dict(choice_id=1, weight=5, rare=True, wallets=[],
                 grants=[dict(template_id=2460146, count=1, bound=False, binding=2)]),
            dict(choice_id=2, weight=600, rare=False, wallets=[],
                 grants=[dict(template_id=40103050, count=1, bound=True, binding=0)])])
        # All three original independent controls are nonzero; only the
        # explicitly authorized item is rare in the local policy.
        self.assertEqual([node[4] for node in welcome.NODES], [324, 325, 326])
        self.assertNotIn('condition', rule)
        self.assertNotIn('cached_pools', rule)

    def test_overlay_changes_only_welcome_entry(self):
        keep_rule, keep_pending = dict(id=99), dict(reason='keep')
        catalog = dict(items={'99': keep_rule},
                       unsupported={'2491234': dict(reason='pending'), '99': keep_pending})
        welcome.apply_rules(catalog)
        self.assertEqual(catalog['items']['2491234'], self.make_rule())
        self.assertEqual(set(catalog['items']), {'99', '2491234'})
        self.assertEqual(catalog['unsupported'], {'99': keep_pending})
        self.assertIs(catalog['items']['99'], keep_rule)
        self.assertIs(catalog['unsupported']['99'], keep_pending)

    def test_changed_source_script_limits_or_extra_effects_are_rejected(self):
        changes = (('other_effect', self.row['other_effect'].replace('500000', '500001')),
                   ('id', 2491252), ('min_level', 2), ('max_level', 120),
                   ('batch_max', 2), ('cooldown', 0), ('active_open', 1),
                   ('condition', 'return false'), ('extra_type', 1), ('use_num', 2))
        for field, value in changes:
            with self.subTest(field=field):
                with self.assertRaises(ValueError):
                    self.make_rule(row=dict(self.row, **{field: value}))

    def test_changed_pool_structure_controls_and_node_contract_are_rejected(self):
        changes = (('pool', 'm_nId', 30324), ('pool', 'm_iActivityArray', [81]),
                   ('pool', 'is_limitplay', 1), ('pool', 'm_vecNpcDropParcels', []),
                   ('parcel', 'm_nEntityID', 1), ('parcel', 'm_fPosibility', 0.5),
                   ('group', 'm_fPosibility', 1), ('group', 'm_nRound', 2),
                   ('group', 'm_nDropCtrlId', 1), ('group', 'm_vecNpcDropItems', []),
                   ('node', 'm_nWeight', 201), ('node', 'm_nIndepDropCtrlId', 999),
                   ('node', 'm_nCount', 2), ('node', 'm_bBound', False),
                   ('node', 'm_nExtCount', 1), ('node', 'm_enType', 2))
        for level, field, value in changes:
            with self.subTest(level=level, field=field):
                pool = copy.deepcopy(self.pool)
                parcel = pool['m_vecNpcDropParcels'][0]
                group = parcel['m_vecNpcDropItemGroups'][0]
                node = group['m_vecNpcDropItems'][0]
                dict(pool=pool, parcel=parcel, group=group, node=node)[level][field] = value
                with self.assertRaises(ValueError):
                    self.make_rule(pool=pool)

    def test_all_six_templates_require_zero_lifetime_and_use_limit(self):
        self.assertEqual(set(welcome.REQUIRED), {2491234, 10701029, 2490057, 2490908, 2460146, 40103050})
        for tid in welcome.REQUIRED:
            for field in welcome.LIFETIME:
                with self.subTest(template_id=tid, field=field):
                    policies = copy.deepcopy(self.policies)
                    policies[str(tid)][field] = 1
                    with self.assertRaisesRegex(ValueError, 'lifetime or use limit'):
                        self.make_rule(policies=policies)

    def test_binding_uses_real_template_and_each_original_parent_flag(self):
        policies = copy.deepcopy(self.policies)
        policies['2460146']['binding'] = 0
        with self.assertRaisesRegex(ValueError, 'Unrecovered welcome reward binding'):
            self.make_rule(policies=policies)
        for level in ('pool', 'parcel', 'group'):
            with self.subTest(level=level):
                pool = copy.deepcopy(self.pool)
                parcel = pool['m_vecNpcDropParcels'][0]
                group = parcel['m_vecNpcDropItemGroups'][0]
                dict(pool=pool, parcel=parcel, group=group)[level]['m_bBound'] = True
                rare = self.make_rule(pool=pool, policies=policies)['progressive_choices'][1]['grants'][0]
                self.assertEqual(rare, dict(template_id=2460146, count=1, bound=True, binding=0))
        policies['2491234']['binding'] = 0
        with self.assertRaisesRegex(ValueError, 'source binding'):
            self.make_rule(policies=policies)

    def test_weight_boundaries_preserve_200_to_600_and_rare_weight_five(self):
        rule = self.make_rule()
        for ticket, expected in ((0, 2490908), (199, 2490908),
                                 (200, 40103050), (799, 40103050)):
            with self.subTest(ticket=ticket):
                progress = {}
                planned, outcomes, wallets = self.draw(rule, progress, [(10000, 9999), (800, ticket)])
                self.assertEqual(planned[:2], [(grant, 1) for grant in rule['grants']])
                self.assertEqual((len(planned), planned[2][0]['template_id'], planned[2][1]), (3, expected, 1))
                self.assertFalse(outcomes[0]['rare'])
                self.assertEqual(progress, {'65006': [1, 0]})
                self.assertEqual(wallets, [])
        for ticket in (0, 4):
            with self.subTest(rare_ticket=ticket):
                planned, outcomes, wallets = self.draw(rule, {}, [(10000, 499), (5, ticket)])
                self.assertEqual(planned[2][0], dict(template_id=2460146, count=1, bound=False, binding=2))
                self.assertEqual(outcomes[0]['choice_id'], 1)
                self.assertTrue(outcomes[0]['rare'])
                self.assertEqual(wallets, [])

    def test_single_openings_increase_reset_and_preserve_other_sources(self):
        rule = self.make_rule()
        progress = {'65006': [4, 7], '65000': [19, 2], '10635': [9, 1]}
        steps = (([(10000, 2500), (800, 0)], 2500, False, [5, 7]),
                 ([(10000, 2999), (5, 4)], 3000, True, [0, 8]),
                 ([(10000, 500), (800, 799)], 500, False, [1, 8]))
        for rolls, chance, rare, counter in steps:
            planned, outcomes, _ = self.draw(rule, progress, rolls)
            self.assertEqual(len(planned), 3)
            self.assertEqual((outcomes[0]['probability_bp'], outcomes[0]['rare']), (chance, rare))
            self.assertEqual(progress, {'65006': counter, '65000': [19, 2], '10635': [9, 1]})

    def test_twentieth_single_opening_forces_one_rare_without_chance_rng(self):
        rule, progress = self.make_rule(), {}
        outcomes = []
        for opening in range(1, 21):
            rolls = [(10000, 9999), (800, 799)] if opening < 20 else [(5, 4)]
            planned, result, wallets = self.draw(rule, progress, rolls)
            outcomes.extend(result)
            self.assertEqual(len(planned), 3)
            self.assertEqual(planned[2][0]['template_id'], 40103050 if opening < 20 else 2460146)
            self.assertEqual(wallets, [])
        self.assertEqual(progress, {'65006': [0, 1]})
        self.assertEqual([row['probability_bp'] for row in outcomes], list(range(500, 10001, 500)))
        self.assertEqual([row['rare'] for row in outcomes], [False] * 19 + [True])
        self.assertEqual([row['guaranteed'] for row in outcomes], [False] * 19 + [True])


if __name__ == '__main__':
    unittest.main()
