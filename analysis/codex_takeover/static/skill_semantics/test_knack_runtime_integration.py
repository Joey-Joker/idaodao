"""Selected original gates/CD through real Skills and owned authorities.

Temporary Store fixtures only; no live process, native reads or user saves.
"""
from pathlib import Path
import copy
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'static/combat')]
import audit_normal_skill_routes as a
from career_profiles import load_profiles
from native_career_enhancements import enhance_profile
from native_dungeon_damage import skill_metadata
from native_entry_runtime import _metadata
from native_entry_skills import EntrySkills
import native_knack_semantics as n
from native_selected_skill_gates import check as selected_check


class KnackRuntimeIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profiles = load_profiles(130)
        a.fixture.RuntimeTests.setUpClass()

    def selected(self, did):
        data = n.resources()['catalog']
        gid = data['definitions'][str(did)]['group_id']
        career = data['server_meta'][str(gid)]['career']
        profile = copy.deepcopy(self.profiles[career])
        profile.update(_knack_deco_groups=[gid], deco_ids=data['groups'][str(gid)])
        return enhance_profile(profile)

    def case(self, profile):
        case = a.RouteCase(profile)
        self.addCleanup(case.close)
        return case

    def test_real_taibai_cd_known_5000_and_single_application(self):
        p = self.selected(16108100)
        row = next(r for r in p['resources']['rows'] if r['id'] == 16108001)
        self.assertIs(type(row['cdLength']), int)
        self.assertEqual(skill_metadata(16108001, p)['cooldown_ms'], 5000)
        self.assertTrue(skill_metadata(16108001, p)['cooldown_known'])
        self.assertEqual(enhance_profile(p), p)

    def test_real_shaolin_add_applied_once_and_switch_restores(self):
        p = self.selected(11013013)
        self.assertEqual(skill_metadata(11013002, p)['cooldown_ms'], 55000)
        self.assertEqual(skill_metadata(11013002, enhance_profile(p))['cooldown_ms'], 55000)
        p['_knack_deco_groups'] = []
        p['deco_ids'] = []
        restored = enhance_profile(p)
        self.assertEqual(skill_metadata(11013002, restored)['cooldown_ms'], 60000)

    def test_actual_entry_and_generic_metadata_share_wudu_effective_cd(self):
        p = self.selected(17110101)
        c = self.case(p)
        e = c.skills.entry_skills
        self.assertTrue(e.handles(17110001))
        self.assertEqual(_metadata(e, 17110001)[1], 52000)
        self.assertEqual(skill_metadata(17110001, c.profile)['cooldown_ms'], 52000)
        self.assertEqual(e.row(17110001)['cdLength'], 52000)
        self.assertEqual(e.row(17110001)['cdLength'], 52000)

    def test_taibai_real_normal_typed_cd_boundary_and_rejection_atomic(self):
        c = self.case(self.selected(16108100))
        sid = 16108001
        before = c.clock()
        c.route(sid, 11)
        c.drain()
        key = c.r._cd_key(sid)
        self.assertEqual(c.r.cooldowns[key], before + 5)
        self.assertTrue(c.r.casts[(sid, 11)]['charged'])
        c.clock.advance(c.r.cooldowns[key] - .001 - c.clock())
        disk = c.store.path.read_bytes()
        hp = c.r.boss['hp']
        powers = copy.deepcopy(c.effect.powers)
        c.route(sid, 12)
        self.assertEqual(c.store.path.read_bytes(), disk)
        self.assertEqual(c.effect.powers, powers)
        self.assertEqual(c.r.boss['hp'], hp)
        self.assertTrue(any(k == 'dungeon_cast_rejected' and v.get('flow') == 12 and v['reason'] == 'cooldown'
                            for k, v in c.events))
        c.clock.advance(.0010001)
        c.route(sid, 13)
        c.drain()
        self.assertTrue(c.r.casts[(sid, 13)]['accepted'])
        self.assertTrue(c.r.casts[(sid, 13)]['charged'])

    def test_shaolin_real_normal_55000_not_free_and_no_double_add(self):
        c = self.case(self.selected(11013013))
        start = c.clock()
        c.route(11013002, 21)
        c.drain()
        self.assertEqual(c.r.cooldowns[c.r._cd_key(11013002)], start + 55)
        disk = c.store.path.read_bytes()
        c.route(11013002, 22)
        self.assertEqual(c.store.path.read_bytes(), disk)
        self.assertTrue(any(k == 'dungeon_cast_rejected' and v.get('flow') == 22 and v['reason'] == 'cooldown'
                            for k, v in c.events))

    def test_real_wanxiang_precast_replacement_executes_in_entry_plan(self):
        c = self.case(self.selected(11413301))
        e = c.skills.entry_skills
        context = e.authority('snapshot', dict(spell=11160301, flow=30, target=c.r.boss['actor']))
        plan = e.plan(11160301, 30, 0, context)
        self.assertEqual(plan['stages'][0]['override'], 11160308)
        unselected = self.case(self.profiles[13])
        plain = unselected.skills.entry_skills
        context = plain.authority('snapshot', dict(spell=11160301, flow=30, target=unselected.r.boss['actor']))
        self.assertNotEqual(plain.plan(11160301, 30, 0, context)['stages'][0]['override'], 11160308)

    def test_actual_tang_selected_gate_uses_private_owned_snapshot_and_blocks(self):
        c = self.case(self.selected(14201423))
        e = c.skills.entry_skills
        self.assertFalse(e.handles(14103001))
        raw = a.fixture.request(14103001, 41, c.r.boss['actor'])
        self.assertIsNone(c.r.preflight(0x172, raw))
        disk = c.store.path.read_bytes()
        with self.assertRaisesRegex(ValueError, 'NeedsStatusFunc_blocked'):
            selected_check(c.skills, 14103001, 41, c.r.boss['actor'])
        self.assertEqual(c.store.path.read_bytes(), disk)
        self.assertIsNone(e.state)

    def test_actual_tang_gate_with_short_owned_category_uses_check_without_mutation(self):
        c = self.case(self.selected(14201423))
        e = c.skills.entry_skills
        scope = (e.actor, a.MAP, c.c.npcs.scene, c.r.instance)
        e.scope = scope
        e.state = e.fresh_state(scope)
        e.state['windows'][f'{e.actor}:category:9'] = c.clock() + 1
        original = copy.deepcopy(e.state)
        disk = c.store.path.read_bytes()
        result = selected_check(c.skills, 14103001, 42, c.r.boss['actor'])
        self.assertTrue(result['checked'])
        self.assertEqual(result['scope'], scope)
        self.assertEqual(e.state, original)
        self.assertEqual(c.store.path.read_bytes(), disk)
        c.clock.advance(1.01)
        with self.assertRaisesRegex(ValueError, 'NeedsStatusFunc_blocked'):
            selected_check(c.skills, 14103001, 43, c.r.boss['actor'])

    def test_tang_normal_typed_gate_rejects_then_accepts_owned_window(self):
        c = self.case(self.selected(14201423))
        e = c.skills.entry_skills
        disk = c.store.path.read_bytes()
        powers = copy.deepcopy(c.effect.powers)
        denied = c.route(14103001, 61)
        self.assertTrue(any(int.from_bytes(p[4:8], 'big') == 0x17d for p in denied))
        self.assertFalse(any(int.from_bytes(p[4:8], 'big') == 0x15f for p in denied))
        self.assertEqual(c.store.path.read_bytes(), disk)
        self.assertEqual(c.effect.powers, powers)
        scope = (e.actor, a.MAP, c.c.npcs.scene, c.r.instance)
        e.scope = scope
        e.state = e.fresh_state(scope)
        e.state['windows'][f'{e.actor}:category:9'] = c.clock() + 2
        allowed = c.route(14103001, 62)
        self.assertTrue(any(int.from_bytes(p[4:8], 'big') == 0x15f for p in allowed))
        c.drain()
        self.assertTrue(c.r.casts[(14103001, 62)]['accepted'])
        self.assertTrue(c.r.casts[(14103001, 62)]['charged'])

    def test_no_selected_gate_has_no_snapshot_or_side_effect(self):
        c = self.case(self.profiles[4])
        with patch.object(c.skills.entry_skills, 'authority', side_effect=AssertionError('must not sample')):
            self.assertIsNone(selected_check(c.skills, 14103001, 1, c.r.boss['actor']))

    def test_unknown_decorator_operator_remains_diagnostic(self):
        p = self.selected(11001008)
        row = next(r for r in p['resources']['rows'] if r['id'] == 11001800)
        self.assertIn(72, {r['field'] for r in row['_knack_semantics']['unsupported']})
        self.assertFalse(row['_knack_semantics']['applied'])

    def test_missing_target_rage_never_uses_source_pool(self):
        c = self.case(self.selected(14201423))
        profile = c.skills.profile
        row = next(r for r in profile['resources']['rows'] if r['id'] == 14103001)
        frame = row['functions']['NeedsStatusFunc']['frames'][0]
        frame['conditions'] = [dict(operation_name='MatchRes', arguments=[dict(flag=1, value=v)
            for v in ('EventTarget', 'Rage', '>', '20', 'Percent')])]
        with self.assertRaisesRegex(ValueError, 'target_resource_unavailable'):
            selected_check(c.skills, 14103001, 45, c.r.boss['actor'])

    def test_owned_target_life_reads_actual_boss_hp_not_low_source_hp(self):
        c = self.case(self.selected(14201423))
        row = next(r for r in c.skills.profile['resources']['rows'] if r['id'] == 14103001)
        row['functions']['NeedsStatusFunc']['frames'] = [dict(index=0,
            _knack_source=dict(row_id=14201423, group_id=14201423, field=62, frame_index=0),
            conditions=[dict(operation_name='MatchRes', arguments=[dict(flag=1, value=v)
                for v in ('EventTarget', 'Life', '>', '20', 'Percent')])],
            operations=[dict(operation_name='BlockEvent', arguments=[dict(flag=1,value='All')])])]
        proposal = copy.deepcopy(c.store.state)
        proposal.powers[0] = (1, proposal.powers[0][1])
        c.store._commit(proposal)
        c.effect.powers[0] = proposal.powers[0]
        with self.assertRaisesRegex(ValueError, 'NeedsStatusFunc_blocked'):
            selected_check(c.skills, 14103001, 46, c.r.boss['actor'])


class OwnedPublicSelectedGateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from static.combat.test_entry_owned_authority import OwnedEntryTests
        cls.fixture = OwnedEntryTests
        OwnedEntryTests.setUpClass()
        cls.profiles = load_profiles(130)

    def case(self):
        f = self.fixture('test_scoped_snapshot_uses_exact_preflight_owner_then_restores')
        f.setUp()
        self.addCleanup(f.doCleanups)
        data = n.resources()['catalog']
        gid = data['definitions']['14201423']['group_id']
        p = copy.deepcopy(self.profiles[4])
        p.update(_knack_deco_groups=[gid], deco_ids=data['groups'][str(gid)])
        p = enhance_profile(p)
        f.c.profile = p
        f.c.role['career'] = 4
        f.skills.update_profile(p)
        return f

    def test_real_public_owner_observe_actual_flow_checks_gate_no_io(self):
        from native_entry_owned_authority import owned_entry_request
        f = self.case()
        raw = f.preflight(sid=14103001, flow=51)
        disk = f.f.path.read_bytes()
        with owned_entry_request(f.c, f.owner, raw):
            with self.assertRaisesRegex(ValueError, 'NeedsStatusFunc_blocked'):
                selected_check(f.skills, 14103001, 51, f.target)
        self.assertEqual(f.f.path.read_bytes(), disk)
        self.assertIsNone(f.skills.entry_skills.state)

    def test_public_observe_foreign_flow_spell_target_rejected(self):
        from native_entry_owned_authority import owned_entry_request, dispatch_owned_entry_authority, OwnedEntryRejected
        f = self.case()
        raw = f.preflight(sid=14103001, flow=52)
        with owned_entry_request(f.c, f.owner, raw):
            for delta in (dict(flow=999), dict(spell=14111001), dict(target=f.target + 1)):
                request = dict(spell=14103001, flow=52, target=f.target, observe_only=True)
                request.update(delta)
                with self.subTest(delta=delta), self.assertRaises(OwnedEntryRejected):
                    dispatch_owned_entry_authority(f.c, 'snapshot', request)


if __name__ == '__main__':
    unittest.main()
