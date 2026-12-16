"""本地递增概率核心与原生保底进度兼容性；全部使用内存夹具。"""
from collections import Counter
import copy
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import Mock, call

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import offline_gift_probability as core
import gift_pity_rules as pity


def make_rule(source=2491252):
    choices = [
        (101, 2, False, 1101, True, 2, 3),
        (201, 3, True, 2101, False, 0, 11),
        (102, 3, False, 1102, False, 0, 5),
        (202, 7, True, 2102, True, 2, 13),
    ]
    return dict(
        id=source, mode=core.MODE, progress_key=core.COUNTER_KEYS[source],
        batch_max=99, grants=[], wallet_grants=[],
        progressive_choices=[
            dict(choice_id=cid, weight=weight, rare=rare,
                 grants=[dict(template_id=tid, count=1, bound=bound, binding=binding)],
                 wallets=[dict(currency='score', count=money)])
            for cid, weight, rare, tid, bound, binding, money in choices
        ],
    )


def item_totals(planned):
    result = Counter()
    for grant, multiplier in planned:
        result[grant['template_id']] += grant['count'] * multiplier
    return result


class OfflineGiftProbabilityTests(unittest.TestCase):
    def draw_with(self, rule, batch, progress, rolls):
        rng = Mock(side_effect=[value for upper, value in rolls])
        result = core.draw(rule, batch, progress, rng)
        self.assertEqual(rng.call_args_list, [call(upper) for upper, value in rolls])
        return result

    def test_exact_enabled_source_contract(self):
        self.assertEqual(core.MODE, 'offline_progressive_pity')
        self.assertEqual(core.ENABLED, {2491252, 2491253, 1801419, 19231, 19232, 19724, 2491234})
        self.assertEqual(core.COUNTER_KEYS, {
            2491252: '65000', 2491253: '65001', 1801419: '65002',
            19231: '65003', 19232: '65004', 19724: '65005',
            2491234: '65006',
        })
        self.assertEqual((core.LIMIT, core.BASE_BP, core.STEP_BP), (20, 500, 500))

    def test_every_nonforced_threshold_includes_lower_side_only(self):
        rule = make_rule()
        for misses in range(19):
            threshold = 500 * (misses + 1)
            for hit, ticket in ((True, threshold - 1), (False, threshold)):
                with self.subTest(misses=misses, ticket=ticket):
                    progress = {'65000': [misses, 7], '10635': [9, 2]}
                    planned, outcomes, wallets = self.draw_with(
                        rule, 1, progress, [(10000, ticket), (10 if hit else 5, 0)])
                    self.assertEqual(progress, {
                        '65000': [0, 8] if hit else [misses + 1, 7],
                        '10635': [9, 2],
                    })
                    self.assertEqual(item_totals(planned), {2101 if hit else 1101: 1})
                    self.assertEqual(outcomes, [dict(
                        choice_id=201 if hit else 101, rare=hit,
                        guaranteed=False, probability_bp=threshold)])
                    self.assertEqual(wallets, [dict(currency='score', count=11 if hit else 3)])

    def test_twentieth_draw_forces_rare_without_probability_rng(self):
        progress = {'65000': [19, 7]}
        planned, outcomes, wallets = self.draw_with(
            make_rule(), 1, progress, [(10, 9)])
        self.assertEqual(progress, {'65000': [0, 8]})
        self.assertEqual(item_totals(planned), {2102: 1})
        self.assertEqual(outcomes, [dict(
            choice_id=202, rare=True, guaranteed=True, probability_bp=10000)])
        self.assertEqual(wallets, [dict(currency='score', count=13)])

    def test_twenty_draw_worst_case_has_nineteen_misses_then_one_hit(self):
        progress = {}
        rolls = [(10000, 9999), (5, 0)] * 19 + [(10, 0)]
        planned, outcomes, wallets = self.draw_with(make_rule(), 20, progress, rolls)
        self.assertEqual(progress, {'65000': [0, 1]})
        self.assertEqual(item_totals(planned), {1101: 19, 2101: 1})
        self.assertEqual([row['probability_bp'] for row in outcomes],
                         list(range(500, 10001, 500)))
        self.assertEqual([row['rare'] for row in outcomes], [False] * 19 + [True])
        self.assertEqual([row['guaranteed'] for row in outcomes], [False] * 19 + [True])
        self.assertEqual(sum(row['count'] for row in wallets), 19 * 3 + 11)

    def test_hit_resets_probability_for_next_draw_in_same_batch(self):
        progress = {'65000': [11, 4]}
        planned, outcomes, _ = self.draw_with(
            make_rule(), 2, progress,
            [(10000, 5999), (10, 0), (10000, 500), (5, 0)])
        self.assertEqual(progress, {'65000': [1, 5]})
        self.assertEqual(item_totals(planned), {2101: 1, 1101: 1})
        self.assertEqual([row['probability_bp'] for row in outcomes], [6000, 500])
        self.assertEqual([row['rare'] for row in outcomes], [True, False])

    def test_original_weights_apply_within_selected_partition(self):
        cases = (
            (False, 0, 101), (False, 1, 101),
            (False, 2, 102), (False, 4, 102),
            (True, 0, 201), (True, 2, 201),
            (True, 3, 202), (True, 9, 202),
        )
        rule = make_rule()
        for hit, ticket, choice_id in cases:
            with self.subTest(rare=hit, ticket=ticket):
                selected = next(choice for choice in rule['progressive_choices']
                                if choice['choice_id'] == choice_id)
                planned, outcomes, wallets = self.draw_with(
                    rule, 1, {}, [(10000, 0 if hit else 9999), (10 if hit else 5, ticket)])
                self.assertEqual(planned, [(selected['grants'][0], 1)])
                self.assertEqual(wallets, selected['wallets'])
                self.assertEqual(outcomes[0]['choice_id'], choice_id)
                self.assertEqual(outcomes[0]['rare'], hit)

    def test_three_source_counters_remain_independent(self):
        progress = {
            '65000': [4, 2], '65001': [19, 4],
            '65002': [7, 1], '10635': [9, 2],
        }
        expected = copy.deepcopy(progress)
        steps = (
            (2491252, [(10000, 2499), (10, 0)], [0, 3]),
            (2491253, [(10, 0)], [0, 5]),
            (1801419, [(10000, 4000), (5, 0)], [8, 1]),
            (2491252, [(10000, 500), (5, 0)], [1, 3]),
        )
        for source, rolls, counter in steps:
            with self.subTest(source=source, counter=counter):
                self.draw_with(make_rule(source), 1, progress, rolls)
                expected[core.COUNTER_KEYS[source]] = counter
                self.assertEqual(progress, expected)

    def test_batch_matches_sequential_single_draws(self):
        rule = make_rule()
        batch_progress = {'65000': [18, 2], '65001': [5, 1]}
        single_progress = copy.deepcopy(batch_progress)
        groups = (
            [(10000, 9999), (5, 1)], [(10, 9)],
            [(10000, 0), (10, 3)], [(10000, 9999), (5, 4)],
            [(10000, 499), (10, 2)],
        )
        batch = self.draw_with(rule, 5, batch_progress,
                               [roll for group in groups for roll in group])
        single = ([], [], [])
        for group in groups:
            result = self.draw_with(rule, 1, single_progress, group)
            for combined, rows in zip(single, result):
                combined.extend(rows)
        self.assertEqual(batch, single)
        self.assertEqual(batch_progress, single_progress)
        self.assertEqual(batch_progress, {'65000': [0, 5], '65001': [5, 1]})

    def test_fixed_items_scale_and_choice_rewards_preserve_binding(self):
        rule = make_rule()
        fixed = dict(template_id=3101, count=2, bound=True, binding=2)
        rule['grants'] = [fixed]
        before = copy.deepcopy(rule)
        planned, outcomes, wallets = self.draw_with(
            rule, 3, {}, [(10000, 9999), (5, 0), (10000, 0), (10, 0),
                          (10000, 9999), (5, 2)])
        self.assertEqual(planned, [
            (fixed, 3),
            (rule['progressive_choices'][0]['grants'][0], 1),
            (rule['progressive_choices'][1]['grants'][0], 1),
            (rule['progressive_choices'][2]['grants'][0], 1),
        ])
        self.assertEqual(item_totals(planned), {3101: 6, 1101: 1, 2101: 1, 1102: 1})
        self.assertEqual([row['choice_id'] for row in outcomes], [101, 201, 102])
        self.assertEqual(wallets, [dict(currency='score', count=n) for n in (3, 11, 5)])
        self.assertEqual(rule, before)

    def test_cumulative_hit_counter_saturates_at_uint16(self):
        progress = {'65000': [18, 65534]}
        planned, outcomes, _ = self.draw_with(
            make_rule(), 3, progress, [(10000, 0), (10, 0)] * 3)
        self.assertEqual(progress, {'65000': [0, 65535]})
        self.assertEqual(item_totals(planned), {2101: 3})
        self.assertEqual([row['guaranteed'] for row in outcomes], [False] * 3)

    def test_pity_validate_accepts_all_local_streaks_and_uint16_hits(self):
        for key in ('65000', '65001', '65002'):
            self.assertEqual(pity.LIMITS[key], 20)
            for misses in range(20):
                for hits in (0, 1, 65535):
                    with self.subTest(key=key, misses=misses, hits=hits):
                        progress = {key: [misses, hits], '10635': [59, 2]}
                        before = copy.deepcopy(progress)
                        pity.validate(progress)
                        self.assertEqual(progress, before)

    def test_pity_validate_rejects_twenty_misses_and_out_of_range_counts(self):
        for key in ('65000', '65001', '65002'):
            for counter in ([20, 0], [20, 65535], [-1, 0], [0, -1], [0, 65536]):
                with self.subTest(key=key, counter=counter):
                    progress = {key: counter, '10635': [9, 2]}
                    before = copy.deepcopy(progress)
                    with self.assertRaises(ValueError):
                        pity.validate(progress)
                    self.assertEqual(progress, before)

    def test_native_snapshot_excludes_only_local_keys_and_preserves_drop_counts(self):
        native = {'10635': [9, 2], '10178': [99, 65535]}
        local = {'65000': [0, 0], '65001': [19, 65535], '65002': [11, 7]}
        progress = {**native, **local}
        before = copy.deepcopy(progress)
        pity.validate(progress)
        packet = pity.snapshot(progress)
        self.assertEqual(packet, pity.snapshot(native))
        self.assertEqual(struct.unpack_from('>III', packet),
                         (len(packet), pity.SNAPSHOT, pity.SNAPSHOT))
        self.assertEqual(struct.unpack_from('>ii', packet, 12), (pity.PITY_TYPE, 2))
        self.assertEqual(list(struct.iter_unpack('>HHH', packet[20:])),
                         [(10178, 99, 65535), (10635, 9, 2)])
        empty = pity.snapshot(local)
        self.assertEqual(len(empty), 20)
        self.assertEqual(struct.unpack_from('>ii', empty, 12), (pity.PITY_TYPE, 0))
        self.assertEqual(progress, before)


if __name__ == '__main__':
    unittest.main()
