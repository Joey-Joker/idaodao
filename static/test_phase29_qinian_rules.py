"""祈年福袋原权重、空奖、编译拒绝及大批逐抽/合并契约。"""
from collections import Counter
from copy import deepcopy
from pathlib import Path
from unittest.mock import Mock, call, patch
import json
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gift_catalog import load_catalog, reward_grants
import gift_weighted_rules as weighted
import native_purchase_store as purchase_store


ROOT = Path(__file__).resolve().parents[1]
GIFT = 2491497
TARGETS = (2491498, 2491499, 2491500, 2491501)
BRANCHES = (
    (0, 119, 11241, 1906313, 2491498),
    (120, 154, 11242, 1906314, 2491499),
    (155, 157, 11243, 1906315, 2491500),
    (158, 158, 11244, 1906316, 2491501),
    (159, 999, 11245, 1904387, None),
)


def grant_quantities(planned):
    totals = Counter()
    for grant, quantity in planned:
        totals[json.dumps(grant, sort_keys=True)] += quantity
    return totals


class QinianRuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
        items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
        original = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())
        recovered = json.loads((ROOT / 'static/mall/general_item_resources_20261112/'
                                'all_item_policies_39654.json').read_bytes())
        cls.row = deepcopy(rows[str(GIFT)])
        cls.items = {str(tid): deepcopy(items[str(tid)]) for tid in (GIFT, *TARGETS)}
        control = next(control for control in original['controls'] if control['id'] == 1146)
        drops = {drop['id']: drop for drop in original['drops']}
        selected = [drops[drop_id] for drop_id in control['drop_ids']]
        cls.audit = deepcopy(dict(
            controls=[control], drops=selected,
            rewards={str(drop['reward_id']): original['rewards'][str(drop['reward_id'])]
                     for drop in selected},
            item_policies={str(GIFT): recovered[str(GIFT)],
                           **{str(tid): original['item_policies'][str(tid)] for tid in TARGETS}},
        ))
        cls.rule = weighted.compile_weighted(deepcopy(cls.row), deepcopy(cls.items), deepcopy(cls.audit))

    def fixture(self):
        return deepcopy(self.row), deepcopy(self.items), deepcopy(self.audit)

    def test_rule_matches_original_script_five_weights_fixed_reward_and_binding(self):
        self.assertEqual(self.row['other_effect'],
                         'AddGoods(2491498,1*GetItemBatchUseCount(),true);'
                         'for i=1,GetItemBatchUseCount() do ItemGiftDropReward(1146) end')
        self.assertEqual(self.rule['script'], self.row['other_effect'])
        self.assertEqual((self.rule['mode'], self.rule['batch_max'], self.rule['binding'],
                          self.rule['cooldown_ms']), ('native_weighted_normal', 999, 2, 500))
        self.assertEqual(self.rule['grants'], [dict(template_id=2491498, count=1, bound=True,
                                                   batch_scaled=True, binding=2)])
        self.assertEqual(self.rule['wallet_grants'], [])
        pool, = self.rule['weighted_draws']
        self.assertEqual((pool['control_id'], pool['batch_scaled'], pool['total_weight']), (1146, True, 1000))
        self.assertEqual([choice['drop_id'] for choice in pool['choices']], list(range(11241, 11246)))
        self.assertEqual([choice['reward_id'] for choice in pool['choices']],
                         [1906313, 1906314, 1906315, 1906316, 1904387])
        self.assertEqual([choice['weight'] for choice in pool['choices']], [120, 35, 3, 1, 841])
        self.assertEqual([choice['grants'] for choice in pool['choices']],
                         [[dict(template_id=tid, count=1, bound=True, binding=2)] for tid in TARGETS] + [[]])
        self.assertEqual({grant['template_id'] for grant in reward_grants(self.rule)}, set(TARGETS))

    def test_runtime_catalog_registers_exact_compiled_rule(self):
        catalog = load_catalog()
        self.assertIsNone(catalog['unsupported'].get(str(GIFT)))
        self.assertEqual(catalog['items'].get(str(GIFT)), self.rule)

    def test_original_source_and_all_rewards_have_known_binding_and_no_lifetime_or_limit(self):
        for tid in (GIFT, *TARGETS):
            with self.subTest(template_id=tid):
                policy = self.audit['item_policies'][str(tid)]
                self.assertEqual(policy['binding'], 2)
                self.assertEqual({field: policy[field] for field in weighted.LIFETIME},
                                 dict.fromkeys(weighted.LIFETIME, 0))
        self.assertEqual((self.row['condition'], self.row['active_open'], self.row['sex'],
                          self.row['careers']), ('', 0, [1, 2, 3], [-1]))

    def test_all_five_weight_interval_boundaries_include_empty_result(self):
        fixed, = self.rule['grants']
        for lower, upper, drop_id, reward_id, target in BRANCHES:
            for ticket in sorted({lower, upper}):
                with self.subTest(drop=drop_id, ticket=ticket):
                    random = Mock(return_value=ticket)
                    progress = {}
                    planned, outcomes = weighted.draw_weighted(self.rule, 1, progress, random)
                    random.assert_called_once_with(1000)
                    expected = [(fixed, 1)]
                    if target is not None:
                        expected.append((dict(template_id=target, count=1, bound=True, binding=2), 1))
                    self.assertEqual(planned, expected)
                    self.assertEqual(outcomes, [dict(control_id=1146, drop_id=drop_id, reward_id=reward_id)])
                    self.assertEqual(progress, {})

    def test_999_mixed_draws_keep_every_outcome_and_exact_grant_semantics(self):
        tickets = [0, 119, 120, 154, 155, 157, 158, 159, 999] * 111
        random = Mock(side_effect=tickets)
        progress = {}
        planned, outcomes = weighted.draw_weighted(self.rule, 999, progress, random)
        fixed, = self.rule['grants']
        original_plan = [(fixed, 999)]
        expected_outcomes = []
        for ticket in tickets:
            _, _, drop_id, reward_id, target = next(branch for branch in BRANCHES
                                                   if branch[0] <= ticket <= branch[1])
            expected_outcomes.append(dict(control_id=1146, drop_id=drop_id, reward_id=reward_id))
            if target is not None:
                original_plan.append((dict(template_id=target, count=1, bound=True, binding=2), 1))
        self.assertEqual(random.call_args_list, [call(1000)] * 999)
        self.assertEqual(outcomes, expected_outcomes)
        self.assertEqual(grant_quantities(planned), grant_quantities(original_plan))
        totals = Counter()
        for grant, quantity in planned:
            totals[grant['template_id']] += grant['count'] * quantity
        self.assertEqual(totals, Counter({2491498: 1221, 2491499: 222, 2491500: 222, 2491501: 111}))
        self.assertLessEqual(len(planned), purchase_store.MAX_LINES)
        self.assertLess(len(planned), len(original_plan))
        self.assertEqual(progress, {})

    def test_999_empty_draws_still_give_all_fixed_rewards_and_record_each_empty(self):
        random = Mock(return_value=999)
        planned, outcomes = weighted.draw_weighted(self.rule, 999, {}, random)
        self.assertEqual(planned, [(self.rule['grants'][0], 999)])
        self.assertEqual(outcomes, [dict(control_id=1146, drop_id=11245, reward_id=1904387)] * 999)
        self.assertEqual(random.call_args_list, [call(1000)] * 999)

    def test_small_batches_including_over_350_keep_original_line_order(self):
        first = self.rule['weighted_draws'][0]['choices'][0]['grants'][0]
        for batch in sorted({1, 3, 350, 351, purchase_store.MAX_LINES - 1}):
            with self.subTest(batch=batch):
                random = Mock(return_value=0)
                planned, outcomes = weighted.draw_weighted(self.rule, batch, {}, random)
                self.assertEqual(planned, [(self.rule['grants'][0], batch)] + [(first, 1)] * batch)
                self.assertEqual(len(outcomes), batch)
                self.assertEqual(random.call_args_list, [call(1000)] * batch)

    def test_first_over_limit_plan_merges_without_changing_grants_or_outcomes(self):
        batch = purchase_store.MAX_LINES
        first = self.rule['weighted_draws'][0]['choices'][0]['grants'][0]
        planned, outcomes = weighted.draw_weighted(self.rule, batch, {}, lambda total: 0)
        original = [(self.rule['grants'][0], batch)] + [(first, 1)] * batch
        self.assertLessEqual(len(planned), purchase_store.MAX_LINES)
        self.assertLess(len(planned), len(original))
        self.assertEqual(grant_quantities(planned), grant_quantities(original))
        self.assertEqual(outcomes, [dict(control_id=1146, drop_id=11241, reward_id=1906313)] * batch)

    def test_configured_350_line_boundary_merges_only_above_limit(self):
        first = self.rule['weighted_draws'][0]['choices'][0]['grants'][0]
        with patch.object(purchase_store, 'MAX_LINES', 350):
            for batch in (349, 350):
                with self.subTest(batch=batch):
                    planned, outcomes = weighted.draw_weighted(self.rule, batch, {}, lambda total: 0)
                    original = [(self.rule['grants'][0], batch)] + [(first, 1)] * batch
                    self.assertEqual(grant_quantities(planned), grant_quantities(original))
                    self.assertEqual(len(outcomes), batch)
                    if batch == 349:
                        self.assertEqual(planned, original)
                    else:
                        self.assertLessEqual(len(planned), 350)
                        self.assertLess(len(planned), len(original))

    def test_large_merge_does_not_mutate_rule_or_change_later_small_request(self):
        rule = deepcopy(self.rule)
        before = deepcopy(rule)
        first = rule['weighted_draws'][0]['choices'][0]['grants'][0]
        for _ in range(2):
            planned, outcomes = weighted.draw_weighted(rule, 999, {}, lambda total: 0)
            self.assertEqual(grant_quantities(planned),
                             grant_quantities([(rule['grants'][0], 999), (first, 999)]))
            self.assertEqual(len(outcomes), 999)
            self.assertEqual(rule, before)
        planned, _ = weighted.draw_weighted(rule, 2, {}, lambda total: 0)
        self.assertEqual(planned, [(rule['grants'][0], 2), (first, 1), (first, 1)])
        self.assertEqual(rule, before)

    def test_compile_rejects_every_source_and_reward_lifetime_or_limit_in_isolated_copy(self):
        for tid in (GIFT, *TARGETS):
            for field in weighted.LIFETIME:
                with self.subTest(template_id=tid, field=field):
                    row, items, audit = self.fixture()
                    audit['item_policies'][str(tid)][field] = 1
                    with self.assertRaisesRegex(ValueError, 'weighted_reward_lifetime_or_limit'):
                        weighted.compile_weighted(row, items, audit)
        self.assertEqual(weighted.compile_weighted(*self.fixture()), self.rule)

    def test_compile_rejects_unknown_source_and_reward_bindings_in_isolated_copy(self):
        for tid in (GIFT, *TARGETS):
            for binding in (None, 3):
                with self.subTest(template_id=tid, binding=binding):
                    row, items, audit = self.fixture()
                    audit['item_policies'][str(tid)]['binding'] = binding
                    with self.assertRaisesRegex(ValueError, 'unknown_.*binding'):
                        weighted.compile_weighted(row, items, audit)
        self.assertEqual(weighted.compile_weighted(*self.fixture()), self.rule)

    def test_compile_rejects_additional_script_condition_or_cost_in_isolated_copy(self):
        for change in (dict(condition='return HasVIP()'), dict(cost_item=1), dict(skill=1),
                       dict(other_effect=self.row['other_effect'] + ';UnknownGiftEffect()')):
            with self.subTest(change=change):
                row, items, audit = self.fixture()
                row.update(change)
                with self.assertRaises(ValueError):
                    weighted.compile_weighted(row, items, audit)
        self.assertEqual(weighted.compile_weighted(*self.fixture()), self.rule)

    def test_compile_rejects_special_or_invalid_drop_including_empty_in_isolated_copy(self):
        changes = [('type', 1), ('prob', 0), ('prob', -1),
                   *((field, [1] if field in ('limit_level_intervals', 'limit_reward_ids') else 1)
                     for field in weighted.SPECIAL_DROP)]
        for index in (0, 4):
            for field, value in changes:
                with self.subTest(drop_index=index, field=field, value=value):
                    row, items, audit = self.fixture()
                    audit['drops'][index][field] = value
                    with self.assertRaises(ValueError):
                        weighted.compile_weighted(row, items, audit)
        self.assertEqual(weighted.compile_weighted(*self.fixture()), self.rule)

    def test_compile_rejects_hidden_reward_effect_even_on_empty_branch_in_isolated_copy(self):
        for reward_id in (1906313, 1904387):
            with self.subTest(reward_id=reward_id):
                row, items, audit = self.fixture()
                audit['rewards'][str(reward_id)]['money_types'] = [13]
                audit['rewards'][str(reward_id)]['money_counts'] = [1]
                with self.assertRaisesRegex(ValueError, 'unrecovered_common_reward_effect'):
                    weighted.compile_weighted(row, items, audit)
        self.assertEqual(weighted.compile_weighted(*self.fixture()), self.rule)


if __name__ == '__main__':
    unittest.main()
