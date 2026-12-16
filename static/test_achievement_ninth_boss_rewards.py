import copy
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import achievement_catalog
import achievement_state
import achievement_progress
import native_achievements
import world_experience_state
from native_world_mob_runtime import WorldMobRuntime


class NinthBossRewardTests(unittest.TestCase):
    def test_type87_rewards_and_current_world_resource_are_authoritative(self):
        achievements = json.loads((ROOT / 'static/achievements/catalog.json').read_bytes())
        world = json.loads((ROOT / 'static/world_mobs/catalog.json').read_bytes())
        expected = [(15001 + i, 10105801 + i, 11064 + i) for i in range(29)]
        actual = []
        for aid, template, reward in expected:
            definition = achievements['definitions'][str(aid)]
            requirement = achievements['requirements'][str(definition['dwAchvReqId1'])]
            self.assertEqual(requirement['eAchvReqType'], 87)
            self.assertEqual(requirement['iAchvReqParam1'], template)
            self.assertEqual(definition['eAchvRewardType1'], 3)
            self.assertEqual(definition['iAchvRewardParamA1'], reward)
            actual.append((aid, template, reward))

        points = {point['template_id'] for scene in world['maps'].values()
                  for point in scene['points']}
        excluded = {row['template_id'] for scene in world['maps'].values()
                    for row in scene['excluded']}
        templates = {template for _, template, _ in expected}
        self.assertEqual(actual, expected)
        self.assertTrue(templates.isdisjoint(points))
        self.assertEqual(templates, templates & excluded)

    def test_verified_world_death_persists_type87_and_publish_receipt(self):
        actor = 73
        target = (2 << 48) | 101
        template = 10105801
        store_state = NS(
            achievements=achievement_state.initial(),
            world_experience=world_experience_state.initial(),
            story_opening={'quest': 0},
            travel={'instance': None},
            wardrobe_achievements={},
            gongli_achievements={},
            sailing_achievements={},
        )
        store = NS(state=store_state)
        mall = NS(actor=actor, store=store)
        coordinator = NS(
            active=[None, None, mall],
            scene_ready=True,
            npcs=NS(scene='ninth-scene'),
            travel=NS(location={'map_id': 10001}),
            world_experience=object(),
        )
        owner = object.__new__(WorldMobRuntime)
        owner.c = coordinator
        owner.resource = {'definitions': {}}
        owner.scene = 'ninth-scene'
        owner.map_id = 10001
        owner.family_scope = None
        owner.drunk_scope = None
        owner.manor_guard_side = None
        owner.league_instance = None
        owner.manor_instance = None
        owner.story_instance = None
        owner.xiaoye_scope = None
        owner.feitian_scope = None
        owner.haihe_scope = None
        owner.family_drunk = None
        definition = {
            'native_verified': True,
            'spawn_allowed': True,
            'attributes': {'nExperience': '5'},
        }
        point = {
            'point_id': '1',
            'definition_key': 'boss',
            'template_id': template,
        }
        owner.points = {'1': point}
        owner.definitions = {'boss': definition}
        owner.entries = {'1': {'actor': target, 'generation': 1}}
        before = {
            'alive': True, 'hp': (5, 5), 'actor': target, 'generation': 1,
            'template_id': template, 'point_id': '1',
        }
        after = copy.deepcopy(before)
        after.update(alive=False, hp=(0, 5))
        owner.state = {
            'mobs': {target: before},
            'deaths': [],
        }
        world = {
            'owner': actor, 'map_id': 10001, 'scene': 'ninth-scene',
            'mobs': {target: after},
            'deaths': [f'ninth-scene:{target}:1'],
        }

        proposed = copy.deepcopy(store_state)
        self.assertTrue(world_experience_state.capture(owner, proposed, world))
        self.assertEqual(proposed.achievements['counters']['15001'], 1)
        self.assertEqual(proposed.world_experience['pending'][0]['template'], template)
        self.assertEqual(proposed.world_experience['seen']['1'], 1)

        store.state = proposed
        world_experience_state.require_captured(owner, world)

    def test_type87_counter_refreshes_achievement_ready_qualification(self):
        data = achievement_catalog.catalog()
        state = NS(
            achievements=achievement_state.initial(),
            wardrobe_achievements={},
            gongli_achievements={},
            sailing_achievements={},
        )
        state.achievements['counters']['15001'] = 1
        definition = copy.deepcopy(data['definitions']['15001'])
        definition['terms'] = ((15001, 1),)
        reduced = {
            'definitions': {'15001': definition},
            'requirements': {'15001': data['requirements']['15001']},
        }
        with patch.object(achievement_progress, 'catalog', return_value=reduced):
            conditions = achievement_progress.Conditions(state, {'career': 1})
            self.assertTrue(conditions.eligible(definition, 0))
            self.assertIn(15001, conditions.ready(0))

    def test_kind3_claim_rejects_atomically_without_success_receipt(self):
        with self.subTest('temporary store'):
            with __import__('tempfile').TemporaryDirectory() as root:
                state = NS(
                    achievements=achievement_state.initial(),
                    wardrobe_achievements={},
                    gongli_achievements={},
                    sailing_achievements={},
                    wallets={},
                )
                store = NS(
                    state=state, path=Path(root) / 'role.json',
                    wall_clock=lambda: 1800000000,
                    assert_current_save=lambda: None,
                )
                store.commits = 0
                store._commit = lambda draft: setattr(store, 'commits', store.commits + 1)
                store._restore = lambda: None
                mall = NS(actor=73, store=store)
                events = []
                conditions = NS(
                    completed={},
                    eligible=lambda row, stamp: row['dwAchvId'] == 15001,
                )
                with patch.object(native_achievements, 'decode_completion', return_value=(15001,)), \
                        patch.object(native_achievements, 'Conditions', return_value=conditions):
                    packets = native_achievements.handle_completion(
                        mall, {'career': 1}, lambda *args, **kwargs: events.append((args, kwargs)),
                        native_achievements.COMPLETE_REQ, b'',
                    )

                self.assertTrue(packets)
                self.assertEqual(store.commits, 0)
                self.assertEqual(store.state.achievements['completed'], {})
                self.assertFalse(any(args and args[0] == 'achievement_completed' for args, _ in events))
                self.assertTrue(any(args and args[0] == 'achievement_rejected' for args, _ in events))


if __name__ == '__main__':
    unittest.main()
