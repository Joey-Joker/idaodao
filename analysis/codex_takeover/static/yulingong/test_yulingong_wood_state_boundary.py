"""Persistence boundary regression for authored wood capture score updates."""
import copy
import unittest
from types import SimpleNamespace as NS

from native_dungeon_runtime import actor_id
from native_yulingong import battle_rows, prepare_death
from static.yulingong.test_yulingong_rewards import wood_context
from travel_state import instance as validate_instance


def captured_context(*templates):
    context = wood_context()
    context.update(phase='active', dead=[])
    challenge = context['yulingong']
    challenge['wave'] = 0
    challenge['wood'] = dict(phase='capture', score=0, rings=5, captured=[],
                             baby_buffs=0, reward_tier=None)
    rows = battle_rows(context)
    proposed = NS(travel={'instance': context}, wallets={}, achievements={})
    for template in templates:
        row = next(row for row in rows if row['template_id'] == template)
        prepare_death(proposed, rows, actor_id(context['id'], row['boss_id']), root=341015)
    return proposed.travel['instance'], rows


class YulingongWoodStateBoundaryTests(unittest.TestCase):
    def test_persisted_score_and_baby_count_match_captured_templates(self):
        saved, _ = captured_context(2692001, 2692002)
        wood = saved['yulingong']['wood']
        self.assertEqual((wood['score'], wood['baby_buffs']), (23, 1))
        validate_instance(saved, source_version=255)

        for field, invalid in (('score', 24), ('baby_buffs', 0), ('baby_buffs', 2)):
            with self.subTest(field=field, invalid=invalid):
                corrupted = copy.deepcopy(saved)
                corrupted['yulingong']['wood'][field] = invalid
                with self.assertRaisesRegex(ValueError, '震木事件状态错误'):
                    validate_instance(corrupted, source_version=255)

        tree_only, _ = captured_context(2692001)
        tree_only['yulingong']['wood']['baby_buffs'] = 1
        with self.assertRaisesRegex(ValueError, '震木事件状态错误'):
            validate_instance(tree_only, source_version=255)

    def test_captured_actors_must_map_to_capture_slots(self):
        saved, rows = captured_context(2692001)
        wood = saved['yulingong']['wood']
        tree_actor = wood['captured'][0]
        boss_row = next(row for row in rows if row['template_id'] == 2692003)
        boss_actor = actor_id(saved['id'], boss_row['boss_id'])
        corrupted = copy.deepcopy(saved)
        corrupted['dead'].remove(tree_actor)
        corrupted['dead'].append(boss_actor)
        corrupted['yulingong']['wood']['captured'] = [boss_actor]
        with self.assertRaisesRegex(ValueError, '震木事件状态错误'):
            validate_instance(corrupted, source_version=255)

    def test_terminal_phase_and_boss_actor_match_the_authored_boss_slot(self):
        saved, rows = captured_context(2692001)
        challenge = saved['yulingong']
        challenge['wood']['phase'] = 'boss'
        challenge['wave'] = 1
        proposed = NS(travel={'instance': saved}, wallets={}, achievements={})
        boss_row = next(row for row in rows if row['template_id'] == 2692003)
        prepare_death(proposed, rows, actor_id(saved['id'], boss_row['boss_id']), now=1700000000)
        completed = proposed.travel['instance']
        validate_instance(completed, source_version=257)

        wrong_phase = copy.deepcopy(completed)
        wrong_phase['phase'] = 'active'
        with self.assertRaises(ValueError):
            validate_instance(wrong_phase, source_version=257)

        wrong_boss = copy.deepcopy(completed)
        wrong_boss['yulingong']['wood']['boss_actor'] = wrong_boss['yulingong']['wood']['captured'][0]
        with self.assertRaisesRegex(ValueError, '震木事件状态错误'):
            validate_instance(wrong_boss, source_version=257)

    def test_timeout_terminal_state_and_missed_ring_remain_valid(self):
        saved, _ = captured_context()
        saved['yulingong']['wood']['rings'] = 4
        validate_instance(saved, source_version=255)

        saved['phase'] = 'complete'
        saved['yulingong']['wood']['phase'] = 'failed'
        validate_instance(saved, source_version=255)


if __name__ == '__main__':
    unittest.main()
