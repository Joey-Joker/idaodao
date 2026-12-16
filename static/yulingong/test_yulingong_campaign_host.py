"""宿主草稿事务与赛季回执；不把内存结算测试当作真实技能通关。"""
import copy
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock

from native_purchase_store import State, PurchaseStore
from native_yulingong import Yulingong, prepare_cycle, prepare_failure, prepare_result
from yulingong_catalog import campaign_nodes, master_node_ids, node_at, resources
from yulingong_state import initial
from yulingong_growth import add_exp
from static.yulingong.test_yulingong_local_protocol import camps_from_query


NOW = 1795878000


def state():
    value = State([], {0: (100, 100)}, {}, {}, {})
    value.travel['yulingong'] = initial(NOW)
    value.wallets['native_money_27'] = 5000
    return value


def context(value, node_id, *, route=1, training=False):
    node = resources()['node_catalog'][str(node_id)]
    scene = resources()['maps'][str(route)][node['PlaneId']]
    slots = resources()['level_nodes'][str(route)]
    index = slots.index(node_id)
    value.travel['instance'] = dict(id=90000 + node_id, phase='complete',
        plane_id=scene['plane_id'], map_id=scene['activity_map_id'], created=NOW,
        yulingong=dict(level=route, camp_pos=index // 5 + 1, node_pos=index % 5 + 1,
                       node_id=node_id, training=training, double_drop=0, wave=0))


class CampaignHostTests(unittest.TestCase):
    def setUp(self):
        self.store = NS(state=state(), assert_current_save=Mock(),
                        inventory_guids=PurchaseStore.inventory_guids)
        self.store._commit = Mock(side_effect=lambda draft: setattr(self.store, 'state', copy.deepcopy(draft)))
        self.mall = NS(store=self.store, _restore=Mock(), money=lambda: b'money',
                       snapshot_packets=lambda: [])
        self.c = NS(active=(None, None, self.mall), scene_ready=True,
                    role={'actor_id': 123}, profile={'primary': [0] * 6,
                        'fight': [400000] + [0] * 168, '_ratings': {'zhanli': 999999}})
        self.host = Yulingong(self.c, Mock(), wall_clock=lambda: NOW,
            prepare_profile=lambda draft: (copy.deepcopy(self.c.profile), draft.powers))

    def command(self, operation):
        return dict(action='yulingong_season', operation=operation, season_id=6)

    def test_query_initializes_observed_actual_rating_and_is_then_noop(self):
        self.host._snapshot(1)
        season = self.store.state.travel['yulingong']['local']['season']
        self.assertEqual(season['observed'], {'highest_level': 0, 'highest_zhanli': 40000})
        self.assertEqual(self.store._commit.call_count, 1)
        self.host._snapshot(1)
        self.assertEqual(self.store._commit.call_count, 1)

    def test_settle_freezes_actual_history_and_retry_does_not_commit(self):
        self.store.state.travel['yulingong']['cleared_nodes'] = master_node_ids(1)
        result, packets = self.host.gm_season(self.command('settle'), 'a' * 32)
        self.assertTrue(packets)
        frozen = copy.deepcopy(self.store.state.travel['yulingong']['local']['season']['settled'])
        self.assertEqual((frozen['highest_level'], frozen['highest_zhanli']), (1, 40000))
        before = copy.deepcopy(self.store.state)
        replay, _ = self.host.gm_season(self.command('settle'), 'a' * 32)
        self.assertEqual(replay, result)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.store._commit.call_count, 1)
        self.c.profile['fight'][0] = 900000
        self.host.gm_season(self.command('settle'), 'b' * 32)
        season = self.store.state.travel['yulingong']['local']['season']
        self.assertEqual(season['settled'], frozen)
        self.assertEqual(season['observed']['highest_zhanli'], 90000)

    def test_observation_ignores_global_cache_and_retains_highest_actual_composition(self):
        self.host._snapshot(1)
        self.c.profile['_ratings']['zhanli'] = 2000000
        self.c.profile['fight'][0] = 450000
        self.host._snapshot(1)
        observed = self.store.state.travel['yulingong']['local']['season']['observed']
        self.assertEqual(observed['highest_zhanli'], 45000)
        self.c.profile['fight'][0] = 300000
        self.host._snapshot(1)
        self.assertEqual(self.store.state.travel['yulingong']['local']['season']['observed'], observed)

    def test_stale_season_and_reused_id_leave_state_unchanged(self):
        before = copy.deepcopy(self.store.state)
        with self.assertRaises(ValueError):
            self.host.gm_season(dict(self.command('settle'), season_id=5), 'c' * 32)
        self.assertEqual(self.store.state, before)
        self.host.gm_season(self.command('settle'), 'c' * 32)
        before = copy.deepcopy(self.store.state)
        with self.assertRaisesRegex(ValueError, '请求编号'):
            self.host.gm_season(self.command('claim'), 'c' * 32)
        self.assertEqual(self.store.state, before)

    def test_both_rewards_and_receipts_commit_once_and_disk_failure_is_retryable(self):
        self.store.state.travel['yulingong']['cleared_nodes'] = master_node_ids(1)
        self.host.gm_season(self.command('settle'), '1' * 32)
        before = copy.deepcopy(self.store.state)
        commit = self.store._commit.side_effect
        self.store._commit.side_effect = OSError('season disk failure')
        with self.assertRaisesRegex(OSError, 'season disk failure'):
            self.host.gm_season(self.command('claim'), '2' * 32)
        self.assertEqual(self.store.state, before)
        self.store._commit.side_effect = commit
        for index, operation in enumerate(('claim', 'inherit'), 2):
            result, _ = self.host.gm_season(self.command(operation), str(index) * 32)
            after = copy.deepcopy(self.store.state)
            self.assertEqual(self.host.gm_season(self.command(operation), str(index) * 32)[0], result)
            self.assertEqual(self.store.state, after)
            with self.assertRaisesRegex(ValueError, '已领取'):
                self.host.gm_season(self.command(operation), str(index + 4) * 32)
            self.assertEqual(self.store.state, after)
        self.assertEqual(set(self.store.state.travel['yulingong']['local']['season']['claims']),
                         {'claim', 'inherit'})

    def test_boss_failures_are_single_instance_and_training_free(self):
        value = state()
        _, boss, _ = campaign_nodes(1)
        context(value, boss)
        prepare_failure(value, now=NOW)
        before = copy.deepcopy(value)
        prepare_failure(value, now=NOW + 1)
        self.assertEqual(value, before)
        self.assertEqual(value.travel['yulingong']['local']['cycles']['1']['boss_failures'], {str(boss): 1})
        self.assertNotIn('growth', value.travel['yulingong']['local'])
        context(value, boss, training=True)
        prepare_failure(value, now=NOW)
        self.assertEqual(value.travel['instance']['yulingong']['cycle_result'], 'training')
        self.assertEqual(value.travel['yulingong']['local']['cycles']['1']['boss_failures'], {str(boss): 1})

    def test_victory_exp_round_progress_and_duplicate_result(self):
        value = state()
        context(value, 5)
        prepare_result(value, won=True, now=NOW)
        local = value.travel['yulingong']['local']
        self.assertEqual(local['cycles']['1']['cleared_nodes'], [5])
        self.assertEqual(local['growth']['exp'], 10)
        before = copy.deepcopy(value)
        prepare_result(value, won=True, now=NOW)
        self.assertEqual(value, before)

    def test_current_round_reset_preserves_historical_unlock_and_smelter(self):
        value = state()
        value.travel['yulingong']['cleared_nodes'] = list(range(1, 22))
        local = prepare_cycle(value, 1, now=NOW)
        local['forge']['roll'] = 17
        local['cycles']['1']['pending_round'] = True
        prepare_cycle(value, 1, now=NOW, can_reset=False)
        self.assertTrue(local['cycles']['1']['pending_round'])
        prepare_cycle(value, 1, now=NOW, can_reset=True)
        self.assertEqual(local['cycles']['1']['cleared_nodes'], [])
        self.assertEqual(local['forge']['roll'], 17)
        self.assertEqual(value.travel['yulingong']['cleared_nodes'], list(range(1, 22)))

    def test_growth_talent_host_receipt_is_atomic_and_idempotent(self):
        add_exp(self.store.state, 10000)
        command = dict(action='yulingong_growth', operation='unlock', talent_id=1)
        result, _ = self.host.gm_growth(command, 'd' * 32)
        before = copy.deepcopy(self.store.state)
        self.assertEqual(self.host.gm_growth(command, 'd' * 32)[0], result)
        self.assertEqual(self.store.state, before)

    def test_final_configuration_and_score_project_into_actual_query(self):
        self.store.state.travel['yulingong']['cleared_nodes'] = master_node_ids(10)
        node = campaign_nodes(11)[0][0]
        command = dict(action='yulingong_final', operation='configure', route_id=11,
                       node_id=node, affix_ids=[], boss_value=50)
        self.host.gm_final(command, 'e' * 32)
        before = copy.deepcopy(self.store.state)
        self.host.gm_final(command, 'e' * 32)
        self.assertEqual(self.store.state, before)
        _, camps, _ = camps_from_query(self.host._snapshot(11))
        projected = camps[0]['astNode_arr'][0]
        self.assertEqual(projected['iFinal_boss_affix_value'], 50)
        self.assertEqual(projected['iFinal_affix_highest_score'], 0)

    def test_gear_exchange_plan_selection_and_protected_decompose(self):
        command = dict(action='yulingong_gear', operation='exchange', kind='card', count=1)
        result, _ = self.host.gm_gear(command, 'f' * 32)
        self.assertEqual(len(result['outcome']['created_guids']), 1)
        before = copy.deepcopy(self.store.state)
        self.host.gm_gear(command, 'f' * 32)
        self.assertEqual(self.store.state, before)
        self.host.gm_plans(dict(action='yulingong_plans', operation='save',
            plan_slot=1, slots=None, name='常用'), '9' * 32)
        self.host.gm_plans(dict(action='yulingong_plans', operation='load', plan_slot=1), '8' * 32)
        self.assertEqual(self.store.state.travel['yulingong']['local']['plans']['selected'], 1)
        item = self.store.state.items[-1]
        before = copy.deepcopy(self.store.state)
        with self.assertRaises(ValueError):
            self.host.gm_gear(dict(action='yulingong_gear', operation='decompose',
                item_guid=str(item.guid), bag_pos=item.position), '7' * 32)
        self.assertEqual(self.store.state, before)


if __name__ == '__main__':
    unittest.main()
