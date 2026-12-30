"""羽林宫据点事件随真实胜利草稿原子落盘，节点 ID 不充当事件码。"""
import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from achievement_catalog import catalog
from achievement_progress import Conditions
from dungeon_journal import reward_key
from native_dungeon_runtime import actor_id
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from native_yulingong import battle_rows, prepare_death, prepare_victory
from yulingong_catalog import node_at, scene, wood_event
import yulingong_fire as fire


ACTOR = 0x1000000001234
NOW = 1700000000


class YulingongOutpostAchievementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policies = MallCatalog().policies
        cls.requirement = catalog()['requirements']['19103']
        cls.type212_ids = {str(row['dwAchvReqId'])
                           for row in catalog()['requirements'].values()
                           if row['eAchvReqType'] == 212}

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'role.json'
        self.store = self.open_store()

    def open_store(self):
        return PurchaseStore(self.path, ACTOR, self.policies,
                             wall_clock=lambda: NOW, mono_clock=lambda: 100)

    def proposal(self, camp=2, position=1, *, training=False, instance=123, route=1):
        node = node_at(route, camp, position)
        target = scene(route, node['PlaneId'])
        challenge = dict(level=route, camp_pos=camp, node_pos=position,
                         node_id=int(node['Id']), training=training,
                         double_drop=0, wave=0)
        if wood_event(target['plane_id']) is not None:
            challenge['wave'] = 1
            challenge['wood'] = dict(phase='boss', score=0, rings=5, captured=[],
                                     baby_buffs=0, reward_tier=None)
        if target['activity_map_id'] in fire.TIME_LIMITS:
            challenge['fire'] = fire.initial(target['activity_map_id'], NOW)
        context = dict(id=instance, map_id=target['activity_map_id'],
                       plane_id=target['plane_id'], created=NOW, phase='active',
                       session='outpost-achievement-test', hp={}, dead=[], casts=[],
                       origin=dict(map_id=10012, x=1, y=2, z=3, layer=0, direction=0),
                       location=dict(map_id=target['activity_map_id'], **target['entry']),
                       yulingong=challenge)
        proposed = copy.deepcopy(self.store.state)
        proposed.travel['instance'] = context
        return proposed, battle_rows(context)

    def defeat(self, proposed, rows):
        context = proposed.travel['instance']
        for row in rows:
            prepare_death(proposed, rows, actor_id(context['id'], row['boss_id']), now=NOW)

    def assert_events(self, state, count=None, *, commanders=()):
        counters = state.achievements.get('counters', {})
        actual = {key: counters[key] for key in self.type212_ids if key in counters}
        expected = {} if count is None else {'19103': count}
        expected.update(dict.fromkeys(commanders, 1))
        self.assertEqual(actual, expected)
        self.assertEqual(Conditions(state, dict(career=0, level=150)).value(self.requirement),
                         count)

    def test_different_authored_outposts_commit_event_code_and_replay_once(self):
        self.assertEqual((self.requirement['eAchvReqType'],
                          self.requirement['iAchvReqParam1']), (212, 42001102))
        for count, camp in enumerate((2, 3), 1):
            with self.subTest(camp=camp):
                proposed, rows = self.proposal(camp, instance=123 + camp)
                context = proposed.travel['instance']
                node_id = context['yulingong']['node_id']
                self.assertEqual(node_id, {2: 5, 3: 9}[camp])
                self.assertEqual(node_at(1, camp, 1)['strImg'], 'YLG_JuDian')
                self.store._commit(proposed)
                proposed = copy.deepcopy(self.store.state)
                self.defeat(proposed, rows)
                self.assertEqual(proposed.travel['instance']['phase'], 'complete')
                self.assert_events(self.store.state, count - 1 if count > 1 else None)
                self.assert_events(proposed, count)
                self.store._commit(proposed)
                self.store = self.open_store()
                self.assert_events(self.store.state, count)
                self.assertIn(node_id, self.store.state.travel['yulingong']['cleared_nodes'])
                key = reward_key(f'yulingong:{context["id"]}:{node_id}')
                self.assertEqual(self.store.state.travel['dungeons']['pending'][key]['boss_id'],
                                 node_id)
                replay = copy.deepcopy(self.store.state)
                prepare_victory(replay, rows, now=NOW)
                self.store._commit(replay)
                self.assert_events(self.open_store().state, count)

    def test_failed_store_write_retries_one_victory_with_rewards_and_event(self):
        active, rows = self.proposal()
        self.store._commit(active)
        before = copy.deepcopy(self.store.state)
        saved = self.path.read_bytes()
        proposed = copy.deepcopy(self.store.state)
        self.defeat(proposed, rows)
        with patch('native_purchase_store._replace_purchase_bytes',
                   side_effect=OSError('outpost victory write failed')):
            with self.assertRaisesRegex(OSError, 'outpost victory write failed'):
                self.store._commit(proposed)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assert_events(self.open_store().state)
        self.assertNotIn('dungeons', self.open_store().state.travel)
        self.store._commit(proposed)
        reopened = self.open_store()
        self.assert_events(reopened.state, 1)
        self.assertEqual(reopened.state.travel['yulingong']['cleared_nodes'], [5])
        self.assertIn(reward_key('yulingong:123:5'),
                      reopened.state.travel['dungeons']['pending'])
        replay = copy.deepcopy(reopened.state)
        prepare_victory(replay, rows, now=NOW)
        reopened._commit(replay)
        self.assert_events(self.open_store().state, 1)

    def test_unfinished_outpost_does_not_commit_an_event(self):
        proposed, rows = self.proposal()
        prepare_death(proposed, rows, actor_id(123, rows[0]['boss_id']), now=NOW)
        prepare_victory(proposed, rows, now=NOW)
        self.assertEqual(proposed.travel['instance']['phase'], 'active')
        self.store._commit(proposed)
        self.assert_events(self.open_store().state)

    def test_old_outpost_clear_recovers_entry_and_generic_win_after_exit(self):
        proposed, rows = self.proposal()
        self.defeat(proposed, rows)
        self.store._commit(proposed)
        legacy = self.open_store().state
        del legacy.achievements['counters']['19103']
        legacy.travel['instance'] = None
        del legacy.travel['yulingong']['local']
        legacy.travel['yulingong']['cleared_nodes'].extend((17, 21, 999999))
        saved = self.store._serialize(legacy)
        self.path.write_bytes(saved)

        role = dict(career=0, level=150)
        progress = Conditions(self.open_store().state, role)
        requirements = catalog()['requirements']
        self.assertEqual([progress.value(requirements[key])
                          for key in ('19102', '19103', '19107', '19118')],
                         [1, 1, None, None])
        self.assertEqual(self.path.read_bytes(), saved)

    def test_training_victory_does_not_commit_an_event(self):
        proposed, rows = self.proposal(training=True)
        self.defeat(proposed, rows)
        self.assertEqual(proposed.travel['instance']['phase'], 'complete')
        self.store._commit(proposed)
        self.assert_events(self.open_store().state)
        self.assertNotIn('dungeons', self.store.state.travel)

    def test_unwon_and_timed_out_fire_outpost_do_not_commit_an_event(self):
        proposed, rows = self.proposal(camp=1)
        self.defeat(proposed, rows)
        self.assertFalse(fire.won(proposed.travel['instance']))
        self.assertEqual(proposed.travel['instance']['phase'], 'active')
        self.store._commit(proposed)
        self.assert_events(self.open_store().state)
        proposed = copy.deepcopy(self.store.state)
        fire.action(proposed, 'start', NOW)
        self.assertTrue(fire.tick(proposed, NOW + fire.TIME_LIMITS[43001]))
        prepare_victory(proposed, rows, now=NOW + fire.TIME_LIMITS[43001])
        self.assertEqual(proposed.travel['instance']['yulingong']['fire']['phase'], 'failed')
        self.store._commit(proposed)
        self.assert_events(self.open_store().state)

    def test_wood_boss_victory_is_excluded_even_with_outpost_resource_marker(self):
        proposed, rows = self.proposal(camp=5)
        self.assertEqual(node_at(1, 5, 1)['strImg'], 'YLG_JuDian')
        self.store._commit(proposed)
        proposed = copy.deepcopy(self.store.state)
        boss = next(row for row in rows if row['template_id'] == 2692003)
        prepare_death(proposed, rows, actor_id(123, boss['boss_id']), now=NOW)
        self.assertEqual(proposed.travel['instance']['yulingong']['wood']['phase'], 'complete')
        self.store._commit(proposed)
        self.assert_events(self.open_store().state)
        self.assertEqual(self.store.state.travel['yulingong']['cleared_nodes'], [17])

    def test_small_and_final_commanders_do_not_count_as_outposts(self):
        cases = ((1, 2, 4, 'YLG_S_Boss', '19108'), (6, 2, 4, 'YLG_S_Boss', '19119'),
                 (1, 6, 5, 'YLG_B_Boss', '19112'), (10, 6, 5, 'YLG_B_Boss', '19146'),
                 (3, 6, 5, 'YLG_B_Boss', None), (6, 6, 5, 'YLG_B_Boss', None))
        commanders = []
        for index, (route, camp, position, marker, requirement) in enumerate(cases, 200):
            with self.subTest(route=route, marker=marker):
                proposed, rows = self.proposal(camp, position, instance=index, route=route)
                self.assertEqual(node_at(route, camp, position)['strImg'], marker)
                self.defeat(proposed, rows)
                self.assertEqual(proposed.travel['instance']['phase'], 'complete')
                self.store._commit(proposed)
                if requirement is not None:
                    commanders.append(requirement)
                self.assert_events(self.open_store().state, commanders=commanders)


if __name__ == '__main__':
    unittest.main()
