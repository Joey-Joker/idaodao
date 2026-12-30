"""周期纯业务测试：小型内存路线，不扫描地图目录或运行会话。"""
import copy
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import unittest

import yulingong_cycles as cycles
import yulingong_season as season


TZ = timezone(timedelta(hours=8))
MONDAY = int(datetime(2026, 11, 23, 5, tzinfo=TZ).timestamp())
LEADERS = [101, 102, 103, 104, 105]
BOSS = 199
NODES = [*LEADERS, BOSS]


def draft():
    return SimpleNamespace(items=['kept'], wallets={'native_money_27': 123},
        travel={'pending': None, 'instance': None, 'yulingong': {
            'stamina': 321, 'stamina_at': MONDAY, 'cleared_nodes': [101, 102, 201],
            'forge_total_score': 456, 'local': {
                'nodes': {'101': dict(attempts=7, refreshes=3, quality=4, affixes=[1001]),
                          '201': dict(attempts=8, refreshes=4, quality=4, affixes=[1002])},
                'camps': {'1:0': dict(imprints=[[1, 1]], candidates=[], selected=0, spent=100, roll=1),
                          '2:0': dict(imprints=[[6, 1]], candidates=[], selected=0, spent=100, roll=1)},
                'forge': {'pending': {'guid': 77}, 'items': {'77': {'1': 2}}, 'roll': 1},
                'receipts': {'kept': ['packet']}, 'season': season.initial(),
                'cycles': cycles.initial()}}})


class CycleTests(unittest.TestCase):
    def state(self):
        state = draft()
        self.ensure(state)
        return state

    def ensure(self, state, *, now=MONDAY, can_reset=True, route=1, node_ids=NODES):
        return cycles.ensure_cycle(state, route, now=now, node_ids=node_ids, can_reset=can_reset)

    def row(self, state, route=1):
        return state.travel['yulingong']['local']['cycles'][str(route)]

    def result(self, state, node=BOSS, *, won=False, training=False, instance=1):
        state.travel['instance'] = dict(id=instance, phase='complete', yulingong={
            'level': 1, 'node_id': node, 'training': training})
        return cycles.record_result(state, won=won, boss_id=BOSS, leader_ids=LEADERS)

    def exhaust(self, state):
        for instance in range(3):
            self.result(state, instance=instance + 1)

    def test_initial_is_empty_and_detached(self):
        self.assertEqual(cycles.initial(), {})
        cycles.validate_cycles(cycles.initial())
        first = cycles.initial()
        first['1'] = {}
        self.assertEqual(cycles.initial(), {})

    def test_monday_five_beijing_boundary(self):
        self.assertEqual(cycles.week_start(MONDAY - 1), MONDAY - 604800)
        self.assertEqual(cycles.week_start(MONDAY), MONDAY)
        self.assertEqual(cycles.week_start(MONDAY + 604799), MONDAY)
        self.assertEqual(cycles.week_start(MONDAY + 604800), MONDAY + 604800)
        self.assertEqual(datetime.fromtimestamp(MONDAY, timezone.utc).hour, 21)

    def test_epoch_and_upper_time_limit_have_valid_week_boundaries(self):
        for now in (0, cycles.MAX_TIME):
            with self.subTest(now=now):
                boundary = cycles.week_start(now)
                self.assertLessEqual(boundary, now)
                self.assertLess(now - boundary, 604800)
                self.assertEqual(datetime.fromtimestamp(boundary, TZ).weekday(), 0)
                self.assertEqual(datetime.fromtimestamp(boundary, TZ).hour, 5)

    def test_invalid_time_values(self):
        for now in (-1, True, 1.5, cycles.MAX_TIME + 1):
            with self.subTest(now=now), self.assertRaises(ValueError):
                cycles.week_start(now)

    def test_first_adoption_preserves_historical_progress_and_existing_play(self):
        state = draft()
        before = copy.deepcopy(state)
        result = self.ensure(state, can_reset=False)
        self.assertEqual(result, dict(changed=True, reset=False, deferred=False, id=MONDAY, round=0))
        self.assertEqual(self.row(state)['cleared_nodes'], [101, 102])
        before.travel['yulingong']['local']['cycles'] = copy.deepcopy(
            state.travel['yulingong']['local']['cycles'])
        self.assertEqual(state, before)

    def test_first_adoption_round_nodes_do_not_alias_history(self):
        state = self.state()
        self.row(state)['cleared_nodes'].append(103)
        self.assertEqual(state.travel['yulingong']['cleared_nodes'], [101, 102, 201])

    def test_same_week_is_noop(self):
        state = self.state()
        before = copy.deepcopy(state)
        self.assertFalse(self.ensure(state, now=MONDAY + 100)['changed'])
        self.assertEqual(state, before)

    def test_weekly_reset_occurs_once_even_if_multiple_weeks_elapsed(self):
        state = self.state()
        self.exhaust(state)
        result = self.ensure(state, now=MONDAY + 3 * 604800)
        self.assertTrue(result['reset'])
        self.assertEqual(self.row(state), dict(id=MONDAY + 3 * 604800, round=1,
            cleared_nodes=[], boss_failures={}, leaders_recleared=[], pending_round=False))
        self.assertFalse(self.ensure(state, now=MONDAY + 3 * 604800 + 1)['changed'])

    def test_reset_preserves_wallet_forge_season_history_and_other_route(self):
        state = self.state()
        season.observe(state, 4, 70000)
        season.settle(state, now=MONDAY)
        state.travel['yulingong']['local']['season']['claims']['claim'] = {
            'at': MONDAY + 1, 'reward_id': 9724}
        self.ensure(state, route=2, node_ids=[201, 202])
        before = copy.deepcopy(state)
        self.ensure(state, now=MONDAY + 604800)
        progress = state.travel['yulingong']
        self.assertEqual(progress['cleared_nodes'], before.travel['yulingong']['cleared_nodes'])
        self.assertEqual(progress['forge_total_score'], 456)
        self.assertEqual((progress['stamina'], progress['stamina_at']), (321, MONDAY))
        self.assertEqual(state.wallets, before.wallets)
        self.assertEqual(state.items, before.items)
        for name in ('forge', 'season', 'receipts'):
            self.assertEqual(progress['local'][name], before.travel['yulingong']['local'][name])
        self.assertEqual(self.row(state, 2), self.row(before, 2))
        self.assertNotIn('1:0', progress['local']['camps'])
        self.assertEqual(progress['local']['camps']['2:0'], before.travel['yulingong']['local']['camps']['2:0'])
        self.assertEqual(progress['local']['nodes']['101'],
                         dict(attempts=7, refreshes=0, quality=0, affixes=[]))
        self.assertEqual(progress['local']['nodes']['201'], before.travel['yulingong']['local']['nodes']['201'])

    def test_caller_defers_reset_for_active_travel_or_reward_window(self):
        for context in ({'phase': 'active'}, {'phase': 'loading'},
                        {'phase': 'complete', 'wood_reward_open': True}):
            with self.subTest(context=context):
                state = self.state()
                state.travel['instance'] = context
                before = copy.deepcopy(state)
                result = self.ensure(state, now=MONDAY + 604800, can_reset=False)
                self.assertTrue(result['deferred'])
                self.assertEqual(state, before)
                state.travel['instance'] = None
                self.assertTrue(self.ensure(state, now=MONDAY + 604800)['reset'])

    def test_pending_route_imprint_candidates_are_preserved_until_resolved(self):
        state = self.state()
        state.travel['yulingong']['local']['camps']['1:0']['candidates'] = [[1, 1], [14, 1], [6, 1]]
        before = copy.deepcopy(state)
        self.assertTrue(self.ensure(state, now=MONDAY + 604800)['deferred'])
        self.assertEqual(state, before)
        state.travel['yulingong']['local']['camps']['1:0']['candidates'] = []
        self.assertTrue(self.ensure(state, now=MONDAY + 604800)['reset'])

    def test_other_route_candidates_and_forge_pending_do_not_block(self):
        state = self.state()
        state.travel['yulingong']['local']['camps']['2:0']['candidates'] = [[1, 1]]
        self.assertTrue(self.ensure(state, now=MONDAY + 604800)['reset'])
        self.assertEqual(state.travel['yulingong']['local']['forge']['pending'], {'guid': 77})
        self.assertEqual(state.travel['yulingong']['local']['camps']['2:0']['candidates'], [[1, 1]])

    def test_clock_rollback_does_not_reset_or_move_week_back(self):
        state = self.state()
        before = copy.deepcopy(state)
        self.assertFalse(self.ensure(state, now=MONDAY - 1)['changed'])
        self.assertEqual(state, before)

    def test_boss_win_schedules_same_week_round_reopen(self):
        state = self.state()
        self.result(state, won=True)
        self.assertIn(BOSS, self.row(state)['cleared_nodes'])
        self.assertTrue(self.row(state)['pending_round'])
        with self.assertRaises(ValueError):
            cycles.require_challenge(state, 1, 101, boss_id=BOSS)
        self.assertTrue(self.ensure(state, now=MONDAY + 10)['reset'])
        self.assertEqual(self.row(state)['round'], 1)
        self.assertEqual(self.row(state)['id'], MONDAY)
        self.assertNotIn(BOSS, state.travel['yulingong']['cleared_nodes'])

    def test_boss_win_and_week_rollover_coalesce_into_one_reset(self):
        state = self.state()
        self.result(state, won=True)
        self.ensure(state, now=MONDAY + 604800)
        self.assertEqual(self.row(state)['round'], 1)

    def test_three_formal_failures_and_fourth_admission(self):
        state = self.state()
        for i in range(3):
            cycles.require_challenge(state, 1, BOSS, boss_id=BOSS)
            self.result(state, instance=i + 1)
            self.assertEqual(cycles.challenge_remaining(state, 1, BOSS), 2 - i)
        with self.assertRaises(ValueError):
            cycles.require_challenge(state, 1, BOSS, boss_id=BOSS)
        cycles.require_challenge(state, 1, 101, boss_id=BOSS)
        cycles.validate_cycles(state.travel['yulingong']['local']['cycles'])

    def test_duplicate_result_same_instance_does_not_consume_again(self):
        state = self.state()
        self.result(state)
        before = copy.deepcopy(state)
        self.assertEqual(cycles.record_result(state, won=False, boss_id=BOSS, leader_ids=LEADERS),
                         {'changed': False})
        self.assertEqual(state, before)

    def test_conflicting_result_for_same_instance_is_rejected(self):
        state = self.state()
        self.result(state)
        before = copy.deepcopy(state)
        with self.assertRaises(ValueError):
            cycles.record_result(state, won=True, boss_id=BOSS, leader_ids=LEADERS)
        self.assertEqual(state, before)

    def test_training_and_nonboss_failure_do_not_consume_budget(self):
        state = self.state()
        for won in (False, True):
            self.result(state, won=won, training=True)
            self.assertEqual(state.travel['instance']['yulingong']['cycle_result'], 'training')
        self.result(state, node=101)
        self.assertEqual(cycles.challenge_remaining(state, 1, BOSS), 3)
        self.assertFalse(self.row(state)['pending_round'])
        self.assertEqual(self.row(state)['cleared_nodes'], [101, 102])

    def test_training_can_run_after_exhaustion_without_restoring_budget(self):
        state = self.state()
        self.exhaust(state)
        before = copy.deepcopy(self.row(state))
        self.result(state, node=101, won=True, training=True)
        self.assertEqual(self.row(state), before)

    def test_five_distinct_reclears_restore_budget_only_after_exhaustion(self):
        state = self.state()
        self.result(state, node=101, won=True)
        self.assertEqual(self.row(state)['leaders_recleared'], [])
        self.exhaust(state)
        for i, node in enumerate(LEADERS):
            self.result(state, node=node, won=True, instance=10 + i)
            if i < 4:
                self.assertEqual(cycles.challenge_remaining(state, 1, BOSS), 0)
        self.assertEqual(cycles.challenge_remaining(state, 1, BOSS), 3)
        self.assertEqual(self.row(state)['leaders_recleared'], [])
        cycles.require_challenge(state, 1, BOSS, boss_id=BOSS)

    def test_same_leader_repeated_in_new_instances_is_not_five_leaders(self):
        state = self.state()
        self.exhaust(state)
        for i in range(5):
            self.result(state, node=101, won=True, instance=10 + i)
        self.assertEqual(self.row(state)['leaders_recleared'], [101])
        self.assertEqual(cycles.challenge_remaining(state, 1, BOSS), 0)

    def test_win_updates_round_only_not_historical_first_pass_or_forge(self):
        state = self.state()
        self.result(state, node=103, won=True)
        self.assertEqual(self.row(state)['cleared_nodes'], [101, 102, 103])
        self.assertEqual(state.travel['yulingong']['cleared_nodes'], [101, 102, 201])
        self.assertEqual(state.travel['yulingong']['forge_total_score'], 456)

    def test_round_overflow_is_rejected_without_partial_reset(self):
        state = self.state()
        self.row(state)['round'] = 2**31 - 1
        before = copy.deepcopy(state)
        with self.assertRaises(ValueError):
            self.ensure(state, now=MONDAY + 604800)
        self.assertEqual(state, before)

    def test_invalid_input_is_rejected_before_initialization(self):
        for kwargs in ({'route': True}, {'node_ids': [101, 101]},
                       {'node_ids': []}, {'node_ids': [False]}, {'can_reset': 1}):
            with self.subTest(kwargs=kwargs):
                state = draft()
                before = copy.deepcopy(state)
                with self.assertRaises(ValueError):
                    self.ensure(state, **kwargs)
                self.assertEqual(state, before)

    def test_persistence_validation_rejects_bad_boundaries_counts_and_keys(self):
        good = self.state().travel['yulingong']['local']['cycles']
        mutations = [lambda v: v.update({'01': v.pop('1')}),
                     lambda v: v['1'].update(id=MONDAY + 1),
                     lambda v: v['1'].update(round=True),
                     lambda v: v['1'].update(cleared_nodes=[102, 101]),
                     lambda v: v['1'].update(cleared_nodes=[101, 101]),
                     lambda v: v['1'].update(boss_failures={'199': 4}),
                     lambda v: v['1'].update(boss_failures={'0199': 1}),
                     lambda v: v['1'].update(pending_round=1),
                     lambda v: v['1'].update(extra=1)]
        cycles.validate_cycles(good)
        for mutate in mutations:
            with self.subTest(mutate=mutate):
                value = copy.deepcopy(good)
                mutate(value)
                with self.assertRaises(ValueError):
                    cycles.validate_cycles(value)


if __name__ == '__main__':
    unittest.main()
