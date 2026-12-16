"""野怪群体结算开销与缺失位置采样时的死亡、刷新回归；仅使用内存状态。"""
import copy
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

import world_mob_combat as combat
from native_world_mob_runtime import CORPSE_SECONDS, WorldMobRuntime
from static.combat import test_world_mob_combat as fixture


class BatchInteractionRegressionTests(unittest.TestCase):
    def batch(self, count=32):
        state = fixture.state(mobs={fixture.M+i: fixture.mob(fixture.M+i) for i in range(count)})
        state['receipts'] = [f'prior:{i}' for i in range(512)]
        state['deaths'] = [f'dead:{i}' for i in range(512)]
        quotes = [combat.quote_selected_cast(
            fixture.CTX, fixture.player(), fixture.request(selected_target_id=actor), state['mobs'],
            accepted_spell=100, cast_serial=600, target_generation=1,
            receipts=state['receipts'], rng=lambda: .5, catalog_data=fixture.data())
            for actor in state['mobs']]
        return state, dict(context=fixture.CTX, receipt=quotes[0]['receipt'], quotes=quotes)

    def test_full_visible_batch_copies_world_once_and_returns_detached_state(self):
        state, batch = self.batch()
        before = copy.deepcopy(state)
        copier = Mock(wraps=copy.deepcopy)
        with patch.object(combat, 'copy', NS(deepcopy=copier)):
            after, deaths = combat.apply_batch_quote(state, batch)
        self.assertEqual(copier.call_count, 1)
        self.assertEqual(state, before)
        self.assertEqual(deaths, [])
        self.assertEqual(after['receipts'], [*before['receipts'], batch['receipt']])
        self.assertTrue(all(row['hp'] == (40, 100) for row in after['mobs'].values()))
        after['mobs'][fixture.M]['original_definition']['attributes']['nLevel'] = '99'
        self.assertEqual(state, before)
        with self.assertRaisesRegex(combat.WorldCombatRejected, 'duplicate_cast'):
            combat.apply_batch_quote(after, batch)

    def test_late_stale_target_rolls_back_all_earlier_targets(self):
        state, batch = self.batch()
        last = batch['quotes'][-1]['target']
        state['mobs'][last]['generation'] += 1
        before = copy.deepcopy(state)
        with self.assertRaisesRegex(combat.WorldCombatRejected, 'stale_spawn_generation'):
            combat.apply_batch_quote(state, batch)
        self.assertEqual(state, before)


class MobLifecycleRegressionTests(unittest.TestCase):
    def setUp(self):
        self.now = 100.
        self.sample = None
        self.terrain = NS(
            player_sample=lambda *args: self.sample,
            request=Mock(return_value='ground'), take=Mock(return_value=None))
        store = NS(state=NS(travel={'instance': None}, story_opening={}), wall_clock=lambda: 1000.)
        coordinator = NS(
            active=[NS(entry_skills=None), None, NS(actor=fixture.P, store=store)],
            scene_ready=True, npcs=NS(scene='lifecycle-scene'),
            travel=NS(location={'map_id': 90001}))
        self.rt = WorldMobRuntime(coordinator, self.terrain, lambda *args, **kwargs: None,
                                  catalog=NS(), clock=lambda: self.now)
        self.rt.scene = 'lifecycle-scene'
        self.rt.map_id = 90001
        definition = dict(hp=100, attributes={'nMAX_DINGLI': '10'}, name='回归野怪',
                          level=1, camp=1, nature=3,
                          original_definition=fixture.mob()['original_definition'])
        point = dict(point_id=1, definition_key='original', template_id=77,
                     x=25, y=0, z=0, layer=0, heading_radians=0., respawn_seconds=15)
        self.rt.resource = {'definitions': {'original': definition}, 'points': [point]}
        self.rt.definitions = self.rt.resource['definitions']
        self.rt.points = {'1': point}
        self.entry = self.rt._entry('1')
        self.old_actor = self.entry['actor']
        self.entry.update(hp=(0, 100), dingli=(0, 10), alive=False,
                          dead_at=100., respawn_at=115.)
        mob = dict(fixture.mob(self.old_actor), **self.entry)
        mob.update(map_id=90001, scene=self.rt.scene, point_id='1', wire_position=(25, 0, 0, 0))
        self.rt.state = dict(map_id=90001, scene=self.rt.scene, owner=fixture.P,
                             mobs={self.old_actor: mob}, receipts=[], deaths=[])
        self.rt.visible = {self.old_actor}
        self.rt.heights = {'1': dict(physical_z=0, wire_z=0)}

    def test_corpse_removal_deadline_does_not_wait_for_player_sample(self):
        self.now = 100. + CORPSE_SECONDS - .001
        self.assertEqual(self.rt.poll_replies(), [])
        self.now = 100. + CORPSE_SECONDS
        packets = self.rt.poll_replies()
        self.assertEqual([int.from_bytes(p[4:8], 'big') for p in packets], [0x597])
        self.assertNotIn(self.old_actor, self.rt.visible)
        self.assertNotIn(self.old_actor, self.rt.state['mobs'])
        self.assertFalse(self.entry['alive'])
        self.assertEqual(self.entry['generation'], 1)
        self.assertEqual(self.rt.poll_replies(), [])

    def test_respawn_advances_without_sample_and_spawns_once_when_sample_returns(self):
        self.now = 114.999
        self.rt.poll_replies()
        self.assertFalse(self.entry['alive'])
        self.now = 115.
        packets = self.rt.poll_replies()
        self.assertNotIn(0x58d, [int.from_bytes(p[4:8], 'big') for p in packets])
        self.assertTrue(self.entry['alive'])
        self.assertEqual(self.entry['generation'], 2)
        self.assertNotEqual(self.entry['actor'], self.old_actor)
        self.assertEqual((self.entry['hp'], self.entry['dingli']), ((100, 100), (10, 10)))
        self.assertFalse(self.rt.visible)
        self.sample = dict(physical_position=(0, 0, 0), position=(0, 0, 0, 0), z_factor=1)
        packets = self.rt.poll_replies()
        self.assertEqual([int.from_bytes(p[4:8], 'big') for p in packets], [0x58d, 0xda3])
        self.assertEqual(self.rt.visible, {self.entry['actor']})
        self.assertEqual(self.rt.poll_replies(), [])
        self.terrain.request.assert_not_called()

    def test_no_respawn_setting_stays_dead_without_sample(self):
        self.rt.points['1']['respawn_seconds'] = None
        self.entry['respawn_at'] = None
        self.now = 1000.
        self.rt.poll_replies()
        self.assertFalse(self.entry['alive'])
        self.assertEqual(self.entry['generation'], 1)
        self.assertNotIn(self.old_actor, self.rt.visible)


if __name__ == '__main__':
    unittest.main()
