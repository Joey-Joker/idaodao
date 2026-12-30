"""溟泉石母三源的原分支、使用约束与本地递增概率，不操作角色存档。"""
import copy
import hashlib
import json
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import Mock, call, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import gift_offline_stone_rules as stone
import offline_gift_probability as probability
from gift_catalog import reward_grants

SOURCES = {19231: 19301, 19232: 19302, 19724: 19303}
KEYS = {19231: '65003', 19232: '65004', 19724: '65005'}
LIFETIME = ('expire_type', 'expire_duration', 'expire_type2', 'expire_duration2',
            'expire_cron', 'expire_cron2', 'count_limit_id')


class Phase28StoneRulesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
        items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
        policies = json.loads((ROOT / stone.POLICY_SOURCE).read_bytes())
        required = {*SOURCES, *SOURCES.values()}
        cls.rows = {str(tid): source[str(tid)] for tid in SOURCES}
        cls.items = {str(tid): items[str(tid)] for tid in required}
        cls.policies = {str(tid): policies[str(tid)] for tid in required}
        cls.catalog = dict(items={'999999999': dict(marker='preserved')},
                           unsupported={str(tid): dict(reason='before') for tid in SOURCES})
        cls.catalog['unsupported']['999999998'] = dict(reason='unrelated')
        stone.apply_rules(cls.catalog)
        cls.rules = {tid: cls.catalog['items'][str(tid)] for tid in SOURCES}

    def build_fixture(self, *, rows=None, policies=None, rebind_policy_hash=True):
        rows = self.rows if rows is None else rows
        policies = self.policies if policies is None else policies
        encode = lambda value: json.dumps(value, ensure_ascii=False).encode('utf8')
        policy_raw = encode(policies)
        documents = {
            ROOT / 'static/gifts/item_gift_rows.json': encode(dict(items=rows)),
            ROOT / 'static/mall/item_catalog.json': encode(dict(items=self.items)),
            ROOT / stone.POLICY_SOURCE: policy_raw,
        }
        original_read = Path.read_bytes
        def read(path):
            return documents[path] if path in documents else original_read(path)
        expected_sha = hashlib.sha256(policy_raw).hexdigest() if rebind_policy_hash else stone.POLICY_SHA256
        catalog = dict(items={}, unsupported={str(tid): dict(reason='before') for tid in SOURCES})
        # 语义反例显式绑定其合成输入摘要，确保走字段校验；不更改磁盘资源。
        with patch.object(Path, 'read_bytes', new=read), patch.object(stone, 'POLICY_SHA256', expected_sha):
            stone.apply_rules(catalog)
        return catalog

    def check_draw(self, source, *, misses, hits=0, roll, rare):
        rule = self.rules[source]
        choice, = [choice for choice in rule['progressive_choices'] if choice['rare'] == rare]
        forced = misses == 19
        random = Mock(side_effect=[0] if forced else [roll, 0])
        progress = {rule['progress_key']: [misses, hits]}
        planned, outcomes, wallets = probability.draw(rule, 1, progress, random)
        grant, = choice['grants']
        self.assertEqual(planned, [(grant, 1)])
        self.assertEqual((grant['template_id'], grant['count'], grant['bound'], grant['binding']),
                         (SOURCES[source], 5 if rare else 1, None, 0))
        self.assertEqual(wallets, [])
        self.assertEqual(outcomes, [dict(choice_id=choice['choice_id'], rare=rare,
                                         guaranteed=forced, probability_bp=500 * (misses + 1))])
        self.assertEqual(progress, {rule['progress_key']: [0, min(65535, hits + 1)]
                                   if rare else [misses + 1, hits]})
        expected_calls = [] if forced else [call(10000)]
        self.assertEqual(random.call_args_list, [*expected_calls, call(choice['weight'])])
        return progress

    def test_builder_exact_three_sources_and_counter_keys_preserves_other_entries(self):
        self.assertEqual(stone.SOURCES, SOURCES)
        self.assertEqual(set(self.catalog['items']), {'999999999', *(str(tid) for tid in SOURCES)})
        self.assertEqual(self.catalog['items']['999999999'], dict(marker='preserved'))
        self.assertEqual(self.catalog['unsupported'], {'999999998': dict(reason='unrelated')})
        for source, rule in self.rules.items():
            with self.subTest(source=source):
                self.assertEqual(rule['id'], source)
                self.assertEqual(rule['mode'], probability.MODE)
                self.assertEqual(rule['progress_key'], KEYS[source])
                self.assertEqual(probability.COUNTER_KEYS[source], KEYS[source])
                self.assertIn(source, probability.ENABLED)
        self.assertEqual(len(set(KEYS.values())), 3)

    def test_source_metadata_binding_and_original_use_limits_are_preserved(self):
        for source, rule in self.rules.items():
            with self.subTest(source=source):
                row = self.rows[str(source)]
                self.assertEqual(rule['name'], row['name'])
                self.assertEqual(rule['script'], row['other_effect'])
                self.assertEqual((rule['min_level'], rule['max_level'], rule['batch_max'],
                                  rule['cooldown_ms'], rule['binding']), (120, 0, 1, 0, 0))
                self.assertEqual((row['min_level'], row['max_level'], row['batch_max'],
                                  row['cooldown'], row['use_num'], row['condition']), (120, 0, 1, 0, 1, ''))
                self.assertEqual((row['sex'], row['careers']), ([1, 2, 3], [-1]))

    def test_original_two_branches_counts_and_reward_binding_are_exact(self):
        for source, target in SOURCES.items():
            with self.subTest(source=source):
                row, rule = self.rows[str(source)], self.rules[source]
                self.assertEqual(re.findall(r'AddGoods\((\d+),(\d+)\)', row['other_effect']),
                                 [(str(target), '5'), (str(target), '1')])
                choices = rule['progressive_choices']
                self.assertEqual(len(choices), 2)
                self.assertEqual({choice['rare'] for choice in choices}, {False, True})
                self.assertEqual(len({choice['choice_id'] for choice in choices}), 2)
                for choice in choices:
                    self.assertIs(type(choice['choice_id']), int)
                    self.assertIs(type(choice['weight']), int)
                    self.assertGreater(choice['weight'], 0)
                    self.assertIs(type(choice['rare']), bool)
                    self.assertEqual(choice['wallets'], [])
                    self.assertEqual(choice['grants'], [dict(template_id=target,
                        count=5 if choice['rare'] else 1, bound=None, binding=0)])
                self.assertEqual(rule['grants'], [])
                self.assertEqual(rule['wallet_grants'], [])
                self.assertEqual(reward_grants(rule), [grant for choice in choices for grant in choice['grants']])
                for tid in (source, target):
                    self.assertEqual(self.policies[str(tid)]['binding'], 0)
                    self.assertFalse(any(self.policies[str(tid)][field] for field in LIFETIME))

    def test_builder_rejects_each_source_or_reward_lifetime_and_count_limit(self):
        for tid in (*SOURCES, *SOURCES.values()):
            for field in LIFETIME:
                with self.subTest(item=tid, field=field):
                    policies = copy.deepcopy(self.policies)
                    policies[str(tid)][field] = [1] if field in ('expire_cron', 'expire_cron2') else 1
                    with self.assertRaisesRegex(ValueError, 'lifetime or use limit'):
                        self.build_fixture(policies=policies)

    def test_builder_rejects_binding_drift_in_any_source_or_reward(self):
        for tid in (*SOURCES, *SOURCES.values()):
            for binding in (1, 2):
                with self.subTest(item=tid, binding=binding):
                    policies = copy.deepcopy(self.policies)
                    policies[str(tid)]['binding'] = binding
                    with self.assertRaisesRegex(ValueError, 'binding'):
                        self.build_fixture(policies=policies)

    def test_builder_authenticates_policy_bytes_before_enabling_rules(self):
        with self.assertRaisesRegex(ValueError, 'policy evidence changed'):
            self.build_fixture(rebind_policy_hash=False)

    def test_builder_rejects_changed_branch_target_count_or_original_script(self):
        for source, target in SOURCES.items():
            script = self.rows[str(source)]['other_effect']
            for changed in (script.replace(f'AddGoods({target},5)', f'AddGoods({target},6)'),
                            script.replace(f'AddGoods({target},1)', 'AddGoods(19399,1)'),
                            script.replace('LuaRandomInt(100)', 'LuaRandomInt(101)')):
                with self.subTest(source=source, changed=changed):
                    rows = copy.deepcopy(self.rows)
                    rows[str(source)]['other_effect'] = changed
                    with self.assertRaisesRegex(ValueError, 'original stone script'):
                        self.build_fixture(rows=rows)

    def test_builder_rejects_changed_level_batch_cooldown_or_active_open(self):
        for source in SOURCES:
            for field, value in (('min_level', 119), ('max_level', 150), ('batch_max', 2),
                                 ('cooldown', 1), ('active_open', 1)):
                with self.subTest(source=source, field=field):
                    rows = copy.deepcopy(self.rows)
                    rows[str(source)][field] = value
                    with self.assertRaisesRegex(ValueError, 'use limits'):
                        self.build_fixture(rows=rows)

    def test_first_draw_five_percent_boundary_and_original_quantities(self):
        for source in SOURCES:
            for roll, rare in ((499, True), (500, False)):
                with self.subTest(source=source, roll=roll):
                    self.check_draw(source, misses=0, roll=roll, rare=rare)

    def test_nineteenth_draw_ninety_five_percent_boundary(self):
        for source in SOURCES:
            for roll, rare in ((9499, True), (9500, False)):
                with self.subTest(source=source, roll=roll):
                    self.check_draw(source, misses=18, hits=7, roll=roll, rare=rare)

    def test_twentieth_skips_chance_roll_and_hit_restarts_at_five_percent(self):
        for source in SOURCES:
            with self.subTest(source=source):
                progress = self.check_draw(source, misses=19, hits=11, roll=None, rare=True)
                self.assertEqual(progress[KEYS[source]], [0, 12])
                random = Mock(side_effect=[500, 0])
                planned, outcomes, wallets = probability.draw(self.rules[source], 1, progress, random)
                self.assertEqual([(g['template_id'], g['count'], count) for g, count in planned],
                                 [(SOURCES[source], 1, 1)])
                self.assertEqual((outcomes[0]['rare'], outcomes[0]['probability_bp'],
                                  outcomes[0]['guaranteed']), (False, 500, False))
                self.assertEqual(progress[KEYS[source]], [1, 12])
                self.assertEqual(wallets, [])
                self.assertEqual(random.call_args_list, [call(10000), call(1)])

    def test_three_sources_update_only_their_own_progress(self):
        progress = {'65003': [19, 2], '65004': [0, 3], '65005': [18, 4]}
        for source, rolls, expected in (
                (19231, [0], {'65003': [0, 3], '65004': [0, 3], '65005': [18, 4]}),
                (19232, [500, 0], {'65003': [0, 3], '65004': [1, 3], '65005': [18, 4]}),
                (19724, [9500, 0], {'65003': [0, 3], '65004': [1, 3], '65005': [19, 4]})):
            with self.subTest(source=source):
                probability.draw(self.rules[source], 1, progress, Mock(side_effect=rolls))
                self.assertEqual(progress, expected)

    def test_twenty_single_uses_keep_nineteen_ones_then_one_five(self):
        for source in SOURCES:
            with self.subTest(source=source):
                progress, amounts = {}, []
                for number in range(1, 21):
                    random = Mock(side_effect=[0] if number == 20 else [9999, 0])
                    planned, outcomes, wallets = probability.draw(self.rules[source], 1, progress, random)
                    (grant, multiplier), = planned
                    self.assertEqual((grant['template_id'], multiplier), (SOURCES[source], 1))
                    amounts.append(grant['count'])
                    self.assertEqual(outcomes[0]['guaranteed'], number == 20)
                    self.assertEqual(wallets, [])
                    self.assertEqual(random.call_args_list, [call(1)] if number == 20
                                     else [call(10000), call(1)])
                self.assertEqual(amounts, [1] * 19 + [5])
                self.assertEqual(sum(amounts), 24)
                self.assertEqual(progress, {KEYS[source]: [0, 1]})


if __name__ == '__main__':
    unittest.main()
