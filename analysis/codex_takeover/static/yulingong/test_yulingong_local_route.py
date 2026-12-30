"""原始关卡资源与本地铸造胜利、超时和奖励提交的交界回归。"""
import copy
import unittest

from native_dungeon_runtime import actor_id
from native_purchase_store import State
from native_yulingong import battle_rows, prepare_death, prepare_victory
from yulingong_catalog import node_at, resources
import yulingong_fire as fire
from yulingong_state import initial


def challenge(node_pos, *, training=False):
    node = node_at(1, 1, node_pos)
    plane = int(node['PlaneId'])
    state = State([], {0: (100, 100)}, {}, {}, {})
    state.travel['yulingong'] = initial(1000)
    state.travel['instance'] = dict(
        id=10000 + node_pos, map_id=plane, plane_id=plane, created=1000,
        phase='active', hp={}, dead=[], casts=[],
        yulingong=dict(level=1, camp_pos=1, node_pos=node_pos, node_id=int(node['Id']),
                       training=training, double_drop=0, wave=0,
                       fire=fire.initial(plane, 1000)))
    return state


class YulingongLocalRouteTests(unittest.TestCase):
    def test_three_fire_maps_require_forging_after_all_enemies_die(self):
        for position in (1, 2, 3):
            with self.subTest(position=position):
                state = challenge(position)
                ctx = state.travel['instance']
                rows = battle_rows(ctx)
                for row in rows:
                    prepare_death(state, rows, actor_id(ctx['id'], row['boss_id']), now=1000)
                self.assertEqual(ctx['phase'], 'active')
                self.assertNotIn(int(node_at(1, 1, position)['Id']),
                                 state.travel['yulingong']['cleared_nodes'])
                self.assertNotIn('dungeons', state.travel)
                fire.action(state, 'start', 1000)
                for _ in range(5):
                    while ctx['yulingong']['fire']['temp'] < fire.FORGE_TEMP:
                        fire.action(state, 'heat', 1000)
                    fire.action(state, 'forge', 1000)
                prepare_victory(state, rows, now=1000)
                self.assertEqual(ctx['phase'], 'complete')
                self.assertTrue(fire.won(ctx))
                node_id = int(node_at(1, 1, position)['Id'])
                self.assertEqual(state.travel['yulingong']['cleared_nodes'], [node_id])
                self.assertEqual(state.travel['yulingong']['forge_total_score'],
                                 int(resources()['node_catalog'][str(node_id)]['FirstPassForgeScore']))
                before = copy.deepcopy(state)
                prepare_victory(state, rows, now=1001)
                self.assertEqual(state, before)

    def test_fire_boss_at_deadline_cannot_award_a_victory(self):
        state = challenge(4)
        ctx = state.travel['instance']
        rows = battle_rows(ctx)
        self.assertEqual(len(rows), 1)
        row = rows[0]
        prepare_death(state, rows, actor_id(ctx['id'], row['boss_id']), now=1600)
        self.assertEqual(ctx['phase'], 'complete')
        self.assertEqual(ctx['yulingong']['fire']['phase'], 'failed')
        self.assertFalse(fire.won(ctx))
        self.assertEqual(state.travel['yulingong']['cleared_nodes'], [])
        self.assertEqual(state.travel['yulingong']['forge_total_score'], 0)
        self.assertNotIn('dungeons', state.travel)

    def test_fire_boss_before_deadline_awards_once(self):
        state = challenge(4)
        ctx = state.travel['instance']
        rows = battle_rows(ctx)
        row = rows[0]
        prepare_death(state, rows, actor_id(ctx['id'], row['boss_id']), now=1599)
        self.assertTrue(fire.won(ctx))
        self.assertEqual(ctx['phase'], 'complete')
        before = copy.deepcopy(state)
        prepare_victory(state, rows, now=1599)
        self.assertEqual(state, before)


if __name__ == '__main__':
    unittest.main()
