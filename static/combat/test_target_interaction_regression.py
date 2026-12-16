"""小怪边界选取、当前姿态和延迟命中的独立回归。"""
from pathlib import Path
import copy
import math
import sys
import unittest
from dataclasses import replace

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static.combat import test_world_mob_combat as fixtures
from career_profiles import load_profiles
from native_dungeon_damage import catalog_from_profile
from native_wudu_advanced import enhance_profile
from world_mob_combat import (WorldCombatRejected, apply_batch_quote,
                              quote_selected_cast, quote_target_batch)
from world_mob_targeting import FEIQUE, FEIQUE_DAMAGE, LINGSE, resolve_targets


class TargetInteractionRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = catalog_from_profile(enhance_profile(load_profiles(130)[5]))

    def request(self, skill=LINGSE, *, direction=0, selected=0):
        return fixtures.request(spell_id=skill, selected_target_id=selected,
                                target_type=3, target_raw='', caster_direction=direction)

    def caster(self):
        return replace(fixtures.player(), learned_skills=(LINGSE, FEIQUE, FEIQUE_DAMAGE))

    def selection(self, mobs, request, *, locks=None):
        landing = request['spell_id'] == FEIQUE
        return resolve_targets(
            fixtures.CTX, self.caster(), request, mobs,
            accepted_spell=FEIQUE_DAMAGE if landing else LINGSE,
            phase='landing' if landing else 'accepted', self_buffs={171041} if landing else (),
            generation_map=locks)

    def batch(self, mobs, request, selection):
        return quote_target_batch(fixtures.CTX, self.caster(), request, mobs,
                                  selection=selection, cast_serial=1, rng=lambda: .5,
                                  catalog_data=self.catalog)

    def test_feique_surface_matches_damage_reach_at_non_axis_angles(self):
        for angle in (.1, .5):
            with self.subTest(angle=angle):
                position = (600 * math.cos(angle), 600 * math.sin(angle), 0, 0)
                mobs = {fixtures.M: fixtures.mob(physical_position=position)}
                self.assertEqual(math.dist(self.caster().position[:3], position[:3]), 600)
                direct = quote_selected_cast(
                    fixtures.CTX, self.caster(), self.request(FEIQUE_DAMAGE, selected=fixtures.M),
                    mobs, accepted_spell=FEIQUE_DAMAGE, cast_serial=2, target_generation=1,
                    rng=lambda: .5, catalog_data=self.catalog)
                chosen = self.selection(mobs, self.request(FEIQUE))
                self.assertEqual([target['actor'] for target in chosen['targets']], [direct['target']])
                batch = self.batch(mobs, self.request(FEIQUE), chosen)
                after, _ = apply_batch_quote(fixtures.state(mobs=mobs), batch)
                self.assertLess(after['mobs'][fixtures.M]['hp'][0], mobs[fixtures.M]['hp'][0])

    def test_lingse_scalar_surface_matches_damage_reach(self):
        for angle in (.1, 3):
            with self.subTest(angle=angle):
                position = (1400 * math.cos(angle), 1400 * math.sin(angle), 0, 0)
                mobs = {fixtures.M: fixtures.mob(physical_position=position)}
                request = self.request(direction=angle)
                chosen = self.selection(mobs, request)
                self.assertEqual([target['actor'] for target in chosen['targets']], [fixtures.M])
                self.assertGreater(self.batch(mobs, request, chosen)['quotes'][0]['damage_plan']['damage'], 0)

    def test_lingse_rear_boundary_survives_camera_rotation(self):
        for direction, position in (
                (0, (0, 200, 0, 0)), (math.pi / 2, (-200, 0, 0, 0)),
                (math.pi, (0, -200, 0, 0)), (3 * math.pi / 2, (200, 0, 0, 0))):
            with self.subTest(direction=direction):
                mobs = {fixtures.M: fixtures.mob(physical_position=position)}
                request = self.request(direction=direction)
                chosen = self.selection(mobs, request)
                self.assertEqual([target['actor'] for target in chosen['targets']], [fixtures.M])
                self.assertEqual(self.batch(mobs, request, chosen)['quotes'][0]['target'], fixtures.M)

    def test_lingse_lateral_boundary_survives_camera_rotation(self):
        for direction in (.5, 4):
            for lateral in (-200, 200):
                with self.subTest(direction=direction, lateral=lateral):
                    position = (500 * math.cos(direction) - lateral * math.sin(direction),
                                500 * math.sin(direction) + lateral * math.cos(direction), 0, 0)
                    mobs = {fixtures.M: fixtures.mob(physical_position=position)}
                    chosen = self.selection(mobs, self.request(direction=direction))
                    self.assertEqual([target['actor'] for target in chosen['targets']], [fixtures.M])

    def test_rounding_correction_does_not_widen_rectangle_or_scalar_reach(self):
        for direction in (0, .5, 4):
            for forward, lateral in ((-1e-6, 0), (500, 200 + 1e-6),
                                      (500, -200 - 1e-6), (1400 + 1e-6, 0)):
                with self.subTest(direction=direction, forward=forward, lateral=lateral):
                    position = (forward * math.cos(direction) - lateral * math.sin(direction),
                                forward * math.sin(direction) + lateral * math.cos(direction), 0, 0)
                    mobs = {fixtures.M: fixtures.mob(physical_position=position)}
                    self.assertEqual(self.selection(mobs, self.request(direction=direction))['targets'], [])
        for position in ((math.nextafter(600., math.inf), 0, 0, 0),
                         (0, 0, math.nextafter(600., math.inf), 0), (0, 0, 0, 1)):
            with self.subTest(position=position):
                mobs = {fixtures.M: fixtures.mob(physical_position=position)}
                self.assertEqual(self.selection(mobs, self.request(FEIQUE))['targets'], [])

    def test_landing_uses_current_position_and_ignores_changed_ui_selection(self):
        mobs = {fixtures.M: fixtures.mob(physical_position=(100, 0, 0, 0)),
                fixtures.N: fixtures.mob(fixtures.N, physical_position=(700, 0, 0, 0))}
        locks = {actor: row['generation'] for actor, row in mobs.items()}
        request = self.request(FEIQUE, selected=fixtures.M)
        mobs[fixtures.M]['physical_position'] = (700, 0, 0, 0)
        mobs[fixtures.N]['physical_position'] = (100, 0, 0, 0)
        chosen = self.selection(mobs, request, locks=locks)
        self.assertEqual([target['actor'] for target in chosen['targets']], [fixtures.N])
        request['selected_target_id'] = fixtures.N + 99
        before = fixtures.state(mobs=mobs)
        after, _ = apply_batch_quote(before, self.batch(mobs, request, chosen))
        self.assertEqual(after['mobs'][fixtures.M], before['mobs'][fixtures.M])
        self.assertLess(after['mobs'][fixtures.N]['hp'][0], before['mobs'][fixtures.N]['hp'][0])
        self.assertEqual(len(after['receipts']), 1)

    def test_landing_does_not_acquire_respawn_or_newly_joined_mob(self):
        mobs = {fixtures.M: fixtures.mob(generation=2), fixtures.N: fixtures.mob(fixtures.N),
                fixtures.N + 1: fixtures.mob(fixtures.N + 1)}
        chosen = self.selection(mobs, self.request(FEIQUE), locks={fixtures.M: 1, fixtures.N: 1})
        self.assertEqual([target['actor'] for target in chosen['targets']], [fixtures.N])
        self.assertEqual({row['actor']: row['reason'] for row in chosen['excluded']}, {
            fixtures.M: 'stale_spawn_generation', fixtures.N + 1: 'not_in_cast_generation_lock'})

    def test_movement_between_selection_and_quote_rejects_without_damage(self):
        mobs = {fixtures.M: fixtures.mob()}
        request = self.request()
        chosen = self.selection(mobs, request)
        mobs[fixtures.M]['physical_position'] = (1500, 0, 0, 0)
        before = copy.deepcopy(mobs)
        with self.assertRaisesRegex(WorldCombatRejected, 'stale_area_target'):
            self.batch(mobs, request, chosen)
        self.assertEqual(mobs, before)


if __name__ == '__main__':
    unittest.main()
