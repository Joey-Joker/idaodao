"""原自选钱包数据、编译边界及既有目录保持；不修改角色。"""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import json
import struct
import unittest
from unittest.mock import patch

from gift_catalog import load_catalog
import select_gift_catalog as selects

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127'
STAGE = OUT / 'phase208_wallet_choice_install_20261205'
read = lambda p: json.loads(Path(p).read_bytes())
canonical = lambda v: json.dumps(v, ensure_ascii=False, sort_keys=True)


class OriginalChoiceResources(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.baseline = read(STAGE / 'baseline.json')
        cls.source = read(selects.WALLET_SOURCE)
        cls.resources = cls.source['resources']
        cls.items = read(ROOT / 'static/mall/item_catalog.json')['items']
        cls.rows = read(ROOT / 'static/gifts/item_gift_rows.json')['items']
        cls.rules = load_catalog()

    def test_all7046_prior_rules_and_all_pending_except_two_preserved(self):
        b = self.baseline
        self.assertEqual((len(self.rules['items']), len(self.rules['unsupported'])), (7048, 900))
        self.assertEqual(set(self.rules['items']) - b['prior_rule_sha256'].keys(), {'2460139', '3000384'})
        self.assertEqual(self.rules['unsupported'], {k: v for k, v in b['prior_unsupported'].items()
                                                    if k not in ('2460139', '3000384')})
        for key, expected in b['prior_rule_sha256'].items():
            self.assertEqual(sha256(canonical(self.rules['items'][key]).encode()).hexdigest(), expected, key)
        proposal = read(OUT / 'phase205_primary_title_local_policy_proposal_20261205.json')
        self.assertTrue(set(proposal['per_source']).isdisjoint(self.rules['items']))
        self.assertTrue({'2410011', '2410012', '2410014', '1801151'} <= self.rules['unsupported'].keys())

    def test_six_original_options_and_full200_money_limit_rows(self):
        resources = self.resources
        expected = {
            '1803490': ([1000929], [1], [1], [], []),
            '1803491': ([], [], [], [1], [2500000]),
            '1803492': ([150020], [3], [1], [], []),
            '1803493': ([180901], [40], [1], [], []),
            '1902344': ([], [], [], [1], [100]),
            '1902345': ([3330203], [1], [1], [], []),
        }
        self.assertEqual(set(resources['rewards']), set(expected))
        for key, arrays in expected.items():
            reward = resources['rewards'][key]
            self.assertEqual(tuple(reward[k] for k in ('item_ids', 'item_counts', 'item_bind',
                                                       'money_types', 'money_counts')), arrays)
        audit = read(ROOT / 'static/mall/original_resource_audit_20261111.json')
        self.assertEqual(resources['money_limits'], [dict(level=row['level'], bag_max_bound=row['bag_max_bound'])
                                                    for row in audit['money_limits']])
        self.assertEqual([row['level'] for row in resources['money_limits']], list(range(1, 201)))
        for row in audit['money_limits']:
            self.assertEqual(struct.unpack_from('<q', bytes.fromhex(row['raw_hex']), 0x10)[0], 500000000000)
            self.assertEqual(row['bag_max_bound'], 500000000000)
        for key, original in self.source['source_rows'].items():
            self.assertEqual(original, self.rows[key])
            rule = self.rules['items'][key]
            self.assertEqual(rule['batch_max'], {'2460139': 999, '3000384': 99}[key])
            self.assertEqual(rule['cooldown_ms'], 500)
            self.assertEqual(rule['wallet_capacity_checks'], [dict(currency='bound_silver', required=0,
                             maximum=500000000000, min_level=1, max_level=200)])
            self.assertEqual([c['reward_id'] for c in rule['choices']], original['use_rewards'])
            for index, reward_id in enumerate(original['use_rewards']):
                arrays = expected[str(reward_id)]
                choice = rule['choices'][index]
                self.assertEqual(choice['index'], index)
                self.assertEqual([(g['template_id'], g['count'], g['bound']) for g in choice['grants']],
                                 [(tid, count, True) for tid, count in zip(arrays[0], arrays[1])])
                self.assertEqual(choice.get('wallet_grants', []),
                                 [dict(currency='bound_silver', count=n) for n in arrays[4]])

    def test_invalid_wallet_arrays_types_counts_and_other_effects_rejected(self):
        cases = 0
        for key, reward_id in (('2460139', '1803491'), ('3000384', '1902344')):
            row = self.source['source_rows'][key]
            mutations = [('money_types', None), ('money_counts', None), ('money_counts', []),
                         ('money_types', [1, 1]), ('money_types', [True]), ('money_types', [6]),
                         ('money_types', [0]), ('money_types', [1.0])]
            mutations += [('money_counts', [value]) for value in (True, 0, -1, 1.0, 2**31)]
            mutations += [('xiuwei', 1), ('title_ids', [1]), ('achievement_ids', [1]),
                          ('friendly_value', 1), ('mentor_points', 1), ('score_types', [1]),
                          ('force_points', [1]), ('tongxin_exp', 1)]
            for field, value in mutations:
                with self.subTest(source=key, field=field, value=value):
                    changed = deepcopy(self.resources)
                    changed['rewards'][reward_id][field] = value
                    with self.assertRaises(ValueError):
                        selects.compile_select(row, self.items, changed, wallet_rewards=True)
                    cases += 1
            for field in ('money_types', 'money_counts'):
                changed = deepcopy(self.resources)
                del changed['rewards'][reward_id][field]
                with self.assertRaisesRegex(ValueError, 'incomplete_common_reward'):
                    selects.compile_select(row, self.items, changed, wallet_rewards=True)
                cases += 1
            changed = deepcopy(self.resources)
            changed['rewards'][reward_id]['money_types'] = []
            changed['rewards'][reward_id]['money_counts'] = []
            with self.assertRaisesRegex(ValueError, 'empty_choice_reward'):
                selects.compile_select(row, self.items, changed, wallet_rewards=True)
            cases += 1
        self.assertEqual(cases, 48)
        print('PHASE208_INVALID_COMMON_REWARD_CASES', cases)

    def test_choice2_side_effects_unknown_money_and_invalid_limits_stay_rejected(self):
        for key, row in self.source['source_rows'].items():
            with self.assertRaisesRegex(ValueError, 'non_physical_reward_effect'):
                selects.compile_select(row, self.items, self.resources)
            for field, value in [('choose_num', 2), ('use_num', 2), ('multi_select', 0),
                                 ('condition', 'return false'), ('skill', 1), ('cost_item', 1)]:
                with self.subTest(source=key, field=field):
                    changed = dict(row, **{field: value})
                    with self.assertRaises(ValueError):
                        selects.compile_select(changed, self.items, self.resources, wallet_rewards=True)
            for levels in (self.resources['money_limits'][:-1], self.resources['money_limits'][::-1]):
                with self.assertRaisesRegex(ValueError, 'unsupported_original_bound_silver_limits'):
                    selects.compile_select(row, self.items, dict(self.resources, money_limits=levels), wallet_rewards=True)
        original = self.rows['1801151']
        self.assertEqual(original['choose_num'], 2)
        with self.assertRaisesRegex(ValueError, 'unsupported_choice_or_consumption_count'):
            selects.compile_select(original, self.items, self.resources, wallet_rewards=True)

    def test_required_resource_checksum_detects_real_reward_change(self):
        original_read = Path.read_bytes
        raw = selects.WALLET_SOURCE.read_bytes()
        changed = raw.replace(b'2500000', b'2500001', 1)
        self.assertNotEqual(raw, changed)
        with patch.object(Path, 'read_bytes', lambda p: changed if p == selects.WALLET_SOURCE else original_read(p)):
            with self.assertRaisesRegex(ValueError, 'Original self-choice wallet resources changed'):
                selects.load_catalog()


if __name__ == '__main__':
    unittest.main()
