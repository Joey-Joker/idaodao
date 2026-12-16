"""第九轮羽林宫成就证据边界：成功事务、持久字段与领奖链。"""
import copy
import tempfile
import unittest
from pathlib import Path

from achievement_catalog import catalog
from achievement_progress import Conditions
from dungeon_journal import claim, reward_key
from native_dungeon_runtime import actor_id
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore, State
from native_yulingong import battle_rows, prepare_death
from static.test_native_shenbing import ACTOR, POLICIES, TestMall
from yulingong_state import initial, progress, validate


ROOT = Path(__file__).resolve().parents[1]


class YulingongNinthEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = catalog()
        cls.requirements = [row for row in data['requirements'].values()
                            if row['eAchvReqType'] in (399, 400)]
        cls.requirement_ids = {row['dwAchvReqId'] for row in cls.requirements}
        cls.definitions = [row for row in data['definitions'].values()
                           if any(rid in cls.requirement_ids for rid, _ in row['terms'])]

    def assert_growth_without_season_yufu(self, state):
        conditions = Conditions(state, dict(career=0, level=150))
        growth = progress(state.travel)['local']['growth']
        self.assertEqual(growth['level'], 1)
        self.assertGreater(growth['exp'], 0)
        for row in self.requirements:
            expected = int(growth['level'] >= row['iAchvReqParam1']) if row['eAchvReqType'] == 399 else None
            self.assertEqual(conditions.value(row), expected)
        self.assertEqual({row['strAchvName'] for row in self.definitions
                          if conditions.eligible(row, 1700000000)}, {'【羽林宫】东陵等级达到1级'})
        self.assertFalse(self.requirement_ids.intersection(
            int(key) for key in state.achievements.get('counters', {})))

    def test_persistent_contract_has_no_growth_level_or_season_yufu_state(self):
        value = initial(1700000000)
        self.assertEqual(set(value), {'stamina', 'stamina_at', 'cleared_nodes',
                                      'forge_total_score'})
        validate(value)
        self.assertNotIn('level', value)
        self.assertNotIn('season', value)
        self.assertNotIn('yufu', value)

    def test_real_victory_projects_growth_and_generic_reward_does_not_credit_season_yufu(self):
        with tempfile.TemporaryDirectory() as directory:
            policies = dict(MallCatalog().policies)
            policies.update(POLICIES)
            mall = TestMall(Path(directory) / 'role.json', policies=policies)
            mall.store.wall_clock = lambda: 1700000000
            proposed = copy.deepcopy(mall.store.state)
            context = dict(
                id=123, map_id=43001, plane_id=43001,
                origin=dict(map_id=10012, x=1, y=2, z=3, layer=0, direction=0),
                location=dict(map_id=43001, x=1, y=2, z=3, layer=0, direction=0),
                created=1700000000, phase='active', session='ylg-ninth-test',
                hp={}, dead=[], casts=[],
                yulingong=dict(level=1, camp_pos=1, node_pos=1, node_id=1,
                               training=False, double_drop=0, wave=0),
            )
            proposed.travel['instance'] = context
            rows = battle_rows(context)
            for row in rows:
                prepare_death(proposed, rows, actor_id(context['id'], row['boss_id']),
                              now=1700000000)
            self.assertEqual(context['phase'], 'complete')

            mall.store._commit(proposed)
            state = mall.store.state
            self.assertEqual(progress(state.travel)['cleared_nodes'], [1])
            self.assertEqual(progress(state.travel)['forge_total_score'], 10)
            key = reward_key('yulingong:123:1')
            self.assertIn(key, state.travel['dungeons']['pending'])
            self.assert_growth_without_season_yufu(state)

            self.assertEqual(len(claim(mall.store, only=key)), 1)
            reopened = PurchaseStore(Path(directory) / 'role.json', ACTOR, policies,
                                     wall_clock=lambda: 1700000000,
                                     mono_clock=lambda: 100)
            self.assertIn(key, reopened.state.travel['dungeons']['delivered'])
            self.assertEqual(progress(reopened.state.travel)['cleared_nodes'], [1])
            self.assert_growth_without_season_yufu(reopened.state)

    def test_success_event_and_reward_chain_are_separate_from_achievement_projection(self):
        runtime = (ROOT / 'tianbofu_dungeon.py').read_text('utf8')
        reward = (ROOT / 'native_yulingong_reward.py').read_text('utf8')
        self.assertIn("self.emit('yulingong_battle_finished'", runtime)
        self.assertIn('dungeon_journal.enqueue', reward)
        self.assertIn('dungeon_journal.claim', reward)


if __name__ == '__main__':
    unittest.main()
