"""Request-local Entry row projection cache behavior."""
from pathlib import Path
import copy
import pickle
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from career_profiles import load_profiles
from native_entry_skills import EntrySkills
from static.combat.audit_normal_skill_routes import RouteCase, fixture

ROOT = 18108001
FLOW = 2
ROW_WITH_EQUIPMENT_DECORATOR = 2101001
EQUIPMENT_DECORATOR = 251021131


class AbortPlan(Exception):
    pass


class EntryRowProjectionScopeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.RuntimeTests.setUpClass()
        cls.profile = copy.deepcopy(load_profiles(130)[0])
        cls.profile['_description_semantics_enabled'] = True

    def make_case(self):
        return RouteCase(self.profile)

    def cast_request(self, case, flow):
        inner = fixture.request(ROOT, flow, case.r.boss['actor'])
        self.assertIsNone(case.r.preflight(0x172, inner))
        return case.skills.handle_request(0x172, inner)

    def issued_phase(self):
        from static.skill_semantics.test_career_driver_parent import DriverParentTests
        fixture_case = DriverParentTests()
        fixture_case.profile = self.profile
        self.addCleanup(fixture_case.doCleanups)
        case, owner, entry = fixture_case.ready()
        case.route(18105001, 3200)
        packet = next(raw for raw in case.skills.poll_replies()
                      if (phase := entry.authorize(raw)) and phase['kind'] == 'default')
        return case, owner, entry, packet

    def test_real_phase_retry_uses_one_signature_per_attempt(self):
        case, owner, entry, packet = self.issued_phase()
        original_dumps, original_row = pickle.dumps, entry.row
        profile_dumps = scoped_calls = row_depth = 0

        def observed_row(sid):
            nonlocal scoped_calls, row_depth
            scoped = bool(entry._row_projection_scopes)
            if scoped:
                scoped_calls += 1
                row_depth += 1
            try:
                return original_row(sid)
            finally:
                if scoped:
                    row_depth -= 1

        def observed_dumps(value, *args, **kwargs):
            nonlocal profile_dumps
            if row_depth and value is entry.profile:
                profile_dumps += 1
            return original_dumps(value, *args, **kwargs)

        hp = owner.boss['hp'][0]
        with patch.object(entry, 'row', new=observed_row), patch.object(
            pickle, 'dumps', new=observed_dumps
        ):
            with patch.object(owner.store, '_commit', side_effect=OSError('phase retry')):
                self.assertEqual(owner.accepted([packet]), [])
            self.assertEqual(owner.boss['hp'][0], hp)
            self.assertEqual(profile_dumps, 1)
            self.assertEqual(entry._row_projection_scopes, [])
            case.clock.advance(.31)
            self.assertTrue(owner.accepted(case.skills.poll_replies()))
            self.assertEqual(profile_dumps, 2)
            self.assertGreaterEqual(scoped_calls, 4)
        self.assertLess(owner.boss['hp'][0], hp)
        self.assertEqual(entry._row_projection_scopes, [])
        self.assertEqual(len([v for name, v in case.events if name == 'dungeon_player_hit']), 1)
        after = copy.deepcopy((owner.boss, owner.store.state, owner.rng.getstate()))
        self.assertEqual(owner.accepted([packet]), [])
        self.assertEqual((owner.boss, owner.store.state, owner.rng.getstate()), after)

    def test_independent_phases_refresh_in_place_profile_changes(self):
        from native_career_phase_guard import invoke
        case, owner, entry, packet = self.issued_phase()
        sid = 18105001
        profile_row = next(row for row in entry.profile['resources']['rows'] if row['id'] == sid)
        expected = profile_row['costMP']
        original_dumps = pickle.dumps
        profile_dumps = 0

        def observed_dumps(value, *args, **kwargs):
            nonlocal profile_dumps
            if value is entry.profile:
                profile_dumps += 1
            return original_dumps(value, *args, **kwargs)

        def callback(owner, packet):
            self.assertEqual(len(entry._row_projection_scopes), 1)
            self.assertEqual(entry.row(sid)['costMP'], expected)
            self.assertEqual(entry.row(sid)['costMP'], expected)
            return []

        with patch.object(pickle, 'dumps', new=observed_dumps):
            invoke(owner, entry, packet, callback)
            profile_row['costMP'] += 10
            expected = profile_row['costMP']
            invoke(owner, entry, packet, callback)
        self.assertEqual(profile_dumps, 2)
        self.assertEqual(entry._row_projection_scopes, [])

    def test_nested_phase_update_and_exception_restore_parent_scope(self):
        from native_career_phase_guard import invoke
        case, owner, entry, packet = self.issued_phase()
        sid = 18105001

        def nested(owner, packet):
            self.assertEqual(len(entry._row_projection_scopes), 2)
            self.assertEqual(entry.row(sid)['selection']['distanceMax'], 12345)
            raise AbortPlan()

        def callback(owner, packet):
            parent_scope = entry._row_projection_scopes[-1]
            entry.row(sid)
            updated = copy.deepcopy(entry.profile)
            row = next(row for row in updated['resources']['rows'] if row['id'] == sid)
            row['selection']['distanceMax'] = 12345
            entry.update_profile(updated)
            self.assertEqual(entry.row(sid)['selection']['distanceMax'], 12345)
            with self.assertRaises(AbortPlan):
                invoke(owner, entry, packet, nested)
            self.assertEqual(len(entry._row_projection_scopes), 1)
            self.assertIs(entry._row_projection_scopes[-1], parent_scope)
            self.assertEqual(entry.row(sid)['selection']['distanceMax'], 12345)
            raise AbortPlan()

        with self.assertRaises(AbortPlan):
            invoke(owner, entry, packet, callback)
        self.assertEqual(entry._row_projection_scopes, [])

    def test_real_cast_reuses_signature_only_inside_each_request(self):
        case = self.make_case()
        self.addCleanup(case.close)
        entry = case.skills.entry_skills
        profile = entry.profile
        original_dumps = pickle.dumps
        profile_dumps = 0
        row_depth = 0
        scoped_row_calls = 0
        original_row = entry.row

        def observed_row(sid):
            nonlocal row_depth, scoped_row_calls
            scoped = bool(entry._row_projection_scopes)
            if scoped:
                scoped_row_calls += 1
                row_depth += 1
            try:
                return original_row(sid)
            finally:
                if scoped:
                    row_depth -= 1

        def observed_dumps(value, *args, **kwargs):
            nonlocal profile_dumps
            if row_depth and value is profile:
                profile_dumps += 1
            return original_dumps(value, *args, **kwargs)

        with patch.object(entry, 'row', new=observed_row), patch.object(
            pickle, 'dumps', new=observed_dumps
        ):
            self.cast_request(case, FLOW)
            self.assertTrue(entry.last_result['accepted'])
            self.assertGreaterEqual(scoped_row_calls, 3)
            self.assertEqual(profile_dumps, 1)
            self.assertEqual(entry._row_projection_scopes, [])

            root_row = next(row for row in profile['resources']['rows'] if row['id'] == ROOT)
            root_row['costMP'] += 10

            def next_request_plan(spell, flow, direction, context):
                self.assertEqual(entry.row(ROOT)['costMP'], root_row['costMP'])
                self.assertEqual(entry.row(ROOT)['costMP'], root_row['costMP'])
                raise AbortPlan()

            with patch.object(entry, 'plan', new=next_request_plan):
                with self.assertRaises(AbortPlan):
                    entry.handle_entry(ROOT, FLOW + 1, 0.0, case.r.boss['actor'])
            self.assertGreaterEqual(scoped_row_calls, 6)
            self.assertEqual(profile_dumps, 2)
            self.assertEqual(entry._row_projection_scopes, [])

    def test_skill_equipment_and_profile_updates_are_visible_inside_request(self):
        case = self.make_case()
        self.addCleanup(case.close)
        entry = case.skills.entry_skills
        original_dumps = pickle.dumps
        profile_dumps = 0
        row_depth = 0
        profile = entry.profile
        source_row = copy.deepcopy(entry.rows[ROW_WITH_EQUIPMENT_DECORATOR])
        entry.rows[ROW_WITH_EQUIPMENT_DECORATOR] = source_row
        expected_damage = source_row['words'][25] + 2
        observed = {}

        def observed_row(sid):
            nonlocal row_depth
            row_depth += 1
            try:
                return original_row(sid)
            finally:
                row_depth -= 1

        def original_row(sid):
            return EntrySkills.row(entry, sid)

        def observed_dumps(value, *args, **kwargs):
            nonlocal profile_dumps
            if row_depth and value is entry.profile:
                profile_dumps += 1
            return original_dumps(value, *args, **kwargs)

        def update_during_plan(spell, flow, direction, context):
            before = entry.row(ROW_WITH_EQUIPMENT_DECORATOR)
            entry.rows[ROW_WITH_EQUIPMENT_DECORATOR]['words'][25] = expected_damage
            changed_skill = entry.row(ROW_WITH_EQUIPMENT_DECORATOR)
            self.assertEqual(changed_skill['words'][25], expected_damage)
            self.assertNotEqual(before['words'][25], changed_skill['words'][25])

            equipped = entry.profile
            equipped['_equipment_decorators'] = [EQUIPMENT_DECORATOR]
            entry.update_profile(equipped)
            equipment_row = entry.row(ROW_WITH_EQUIPMENT_DECORATOR)
            self.assertNotEqual(equipment_row['words'][25:28],
                                entry.rows[ROW_WITH_EQUIPMENT_DECORATOR]['words'][25:28])
            observed['equipment'] = equipment_row['words'][25:28]

            updated = copy.deepcopy(entry.profile)
            profile_row = next(row for row in updated['resources']['rows'] if row['id'] == 18105001)
            profile_row['selection']['distanceMax'] = 12345
            entry.update_profile(updated)
            changed_profile = entry.row(18105001)
            self.assertEqual(changed_profile['selection']['distanceMax'], 12345)
            observed['profile_range'] = changed_profile['selection']['distanceMax']
            raise AbortPlan()

        with patch.object(entry, 'row', new=observed_row), patch.object(
            entry, 'plan', new=update_during_plan
        ), patch.object(pickle, 'dumps', new=observed_dumps):
            with self.assertRaises(AbortPlan):
                self.cast_request(case, FLOW)

        self.assertEqual(observed['profile_range'], 12345)
        self.assertEqual(profile_dumps, 3)
        self.assertEqual(entry._row_projection_scopes, [])
        self.assertIsNot(entry.profile, profile)

        refreshed = copy.deepcopy(entry.profile)
        row = next(row for row in refreshed['resources']['rows'] if row['id'] == 18105001)
        row['selection']['distanceMax'] = 23456
        case.c.profile = refreshed
        case.skills.update_profile(refreshed)
        self.assertEqual(entry.row(18105001)['selection']['distanceMax'], 23456)


if __name__ == '__main__':
    unittest.main()
