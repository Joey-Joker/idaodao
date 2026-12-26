"""Regression tests for Peacock Feather Cuiyu Guanhong (淬羽贯虹 202663011 -> 202664011)."""
import os
import struct
import unittest
from types import SimpleNamespace

from cooldown_protocol import CooldownRow, decode_cooldown
from native_shenbing_active import GROUP as TARGET_GROUP, dispatch_request, project
from native_shenbing_ground import GROUP as GROUND_GROUP, GroundCast
from static.combat import audit_normal_skill_routes as audit
from static.world_mobs.test_world_mob_runtime import request as _build_cast_request


def _cast_packet(actor, spell, flow, target=0, direction=0.0):
    return _build_cast_request(spell, flow, target, actor=actor, direction=direction)


class TestCuiyuGuanhong(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        audit.fixture.RuntimeTests.setUpClass()

    def setUp(self):
        self._old_fast = os.environ.get('TD_FAST_MOVEMENT')
        os.environ['TD_FAST_MOVEMENT'] = '1'

    def tearDown(self):
        if self._old_fast is None:
            os.environ.pop('TD_FAST_MOVEMENT', None)
        else:
            os.environ['TD_FAST_MOVEMENT'] = self._old_fast

    def _make_case(self, *, level=32, height=None, grounded=True, is_air=False, cd_override=None):
        root = 202664011 if level == 32 else 202663011
        ground_root = 20266401 if level == 32 else 20266301
        progress = dict(rows={13: dict(level=level, zhiliao={}, zhuhun=1)}, qls_enabled=0, last_toggle=0)
        profile = audit.load_profiles(130)[1]  # 太白
        if level >= 28:
            profile['_shenbing_skills'] = [ground_root, root]
            profile['skills'] = [*profile['skills'], ground_root, root]
            profile = project(profile, progress)
        case = audit.RouteCase(profile)
        self.addCleanup(case.close)
        case.c.dungeon = case.r
        case.c.skill_facts = SimpleNamespace(
            height=lambda *_: height,
            grounded=lambda *_: grounded,
        )
        # Ensure sample carries native_air matching is_air
        latest = getattr(case.f.terrain, 'latest_player', None)
        if latest is not None:
            ts, sample = latest
            sample['native_air'] = {'known': True, 'value': is_air}
            case.f.terrain.latest_player = (ts, sample)
        case.store.state.shenbing = progress
        if cd_override is not None:
            case.store.state.travel.setdefault('skill_cd_overrides', {})['peacock'] = cd_override
        ground = GroundCast(case.c, case.f.terrain, case.emit, clock=case.clock)
        case.c.shenbing_ground = ground
        return case, ground

    def _dispatch_via_session(self, case, raw):
        def normal(mid, packet):
            pre = case.r.preflight(mid, packet)
            if pre is not None:
                return pre
            out = case.skills.handle_request(mid, packet)
            return case.r.accepted(out or [])
        return dispatch_request(case.c, 0x172, raw, normal)

    def test_01_rank5_group_id_202663011_routes_to_202664011_even_when_height_missing_or_sloped(self):
        for label, height in (('moving_height_none', None), ('sloped_floor_15cm', 15.0), ('flat_ground_0', 0.0)):
            with self.subTest(case=label):
                case, ground = self._make_case(level=32, height=height, grounded=True, is_air=False)
                boss = case.r.boss
                hp_before = boss['hp'][0]
                raw = _cast_packet(case.skills.actor, TARGET_GROUP, 108, target=boss['actor'])

                out = self._dispatch_via_session(case, raw)
                entry = case.skills.entry_skills
                self.assertTrue(entry.last_result['accepted'], entry.last_result)
                self.assertEqual(entry.last_result['spell'], 202664011)

                # No 0x17D cast failure; root 0x15F ack matches clicked 202663011
                self.assertFalse(any(int.from_bytes(p[4:8], 'big') == 0x17D for p in out))
                acks = [p for p in out if int.from_bytes(p[4:8], 'big') == 0x15F]
                self.assertTrue(acks)
                self.assertEqual(int.from_bytes(acks[0][12:16], 'big'), TARGET_GROUP)

                # Cooldown packet covers all 4 shared IDs including 202663011 & 202664011
                cd_pkt, = [p for p in out if int.from_bytes(p[4:8], 'big') == 0x4269]
                self.assertEqual(
                    decode_cooldown(cd_pkt)[1],
                    [CooldownRow(1, sid, 300000, 300000) for sid in (GROUND_GROUP, 20266401, TARGET_GROUP, 202664011)],
                )

                # Next poll fires child 202664022 and deals real boss damage
                case.clock.advance(0.05)
                hit_pkts = case.r.accepted(case.skills.poll_replies())
                self.assertLess(boss['hp'][0], hp_before)
                child_visuals = [
                    int.from_bytes(p[12:16], 'big')
                    for p in hit_pkts
                    if int.from_bytes(p[4:8], 'big') == 0x15F
                ]
                self.assertIn(202664022, child_visuals)
                self.assertEqual(ground.cooldowns[entry.actor], case.r.cooldowns[202664011])

    def test_02_gm_cd_override_zero_and_thirty_seconds_work_for_cuiyu_guanhong(self):
        case, ground = self._make_case(level=32, height=None, cd_override=0)
        boss = case.r.boss
        entry = case.skills.entry_skills

        # Cast #1 with GM CD = 0 -> immediate 0ms cooldown, NO 300s lock
        out1 = self._dispatch_via_session(case, _cast_packet(entry.actor, TARGET_GROUP, 201, target=boss['actor']))
        self.assertTrue(entry.last_result['accepted'], entry.last_result)
        cd_pkt, = [p for p in out1 if int.from_bytes(p[4:8], 'big') == 0x4269]
        self.assertEqual(
            decode_cooldown(cd_pkt)[1],
            [CooldownRow(1, sid, 0, 300000) for sid in (GROUND_GROUP, 20266401, TARGET_GROUP, 202664011)],
        )
        self.assertNotIn(entry.actor, ground.cooldowns)
        self.assertNotIn(202664011, case.r.cooldowns)
        self.assertNotIn(('shenbing-active-group', 120), case.r.cooldowns)

        # Drain first hit and wait past its 0.8s action hold, then cast #2 with 30s GM override succeeds!
        case.clock.advance(0.05)
        case.r.accepted(case.skills.poll_replies())
        case.clock.advance(0.85)
        case.store.state.travel['skill_cd_overrides']['peacock'] = 30
        out2 = self._dispatch_via_session(case, _cast_packet(entry.actor, TARGET_GROUP, 202, target=boss['actor']))
        self.assertTrue(entry.last_result['accepted'], entry.last_result)
        cd_pkt2, = [p for p in out2 if int.from_bytes(p[4:8], 'big') == 0x4269]
        self.assertEqual(
            decode_cooldown(cd_pkt2)[1],
            [CooldownRow(1, sid, 30000, 30000) for sid in (GROUND_GROUP, 20266401, TARGET_GROUP, 202664011)],
        )

        # GM reset to 0 clears both shenbing_ground AND dungeon active cooldowns
        case.store.state.travel['skill_cd_overrides']['peacock'] = 0
        clear_pkts = ground.apply_cd_override(entry.actor)
        self.assertTrue(clear_pkts)
        self.assertNotIn(entry.actor, ground.cooldowns)
        self.assertNotIn(202664011, case.r.cooldowns)
        self.assertNotIn(('shenbing-active-group', 120), case.r.cooldowns)

    def test_03_failure_rewrites_0x17d_back_to_clicked_202663011_and_unowned_rejects(self):
        # Missing target while owning rank 5 -> 0x17D must name clicked 202663011
        case, _ = self._make_case(level=32, height=0.0)
        entry = case.skills.entry_skills
        # Force cooldown rejection on rank 5 via clicked 202663011
        case.c.shenbing_ground.cooldowns[entry.actor] = case.clock() + 50.0
        out = self._dispatch_via_session(case, _cast_packet(entry.actor, TARGET_GROUP, 301, target=case.r.boss['actor']))
        fails = [p for p in out if int.from_bytes(p[4:8], 'big') == 0x17D]
        self.assertEqual(len(fails), 1)
        self.assertEqual(int.from_bytes(fails[0][12:16], 'big'), TARGET_GROUP)

        # Level 27 (unowned) cannot bypass via 202663011
        case27, _ = self._make_case(level=27, height=0.0)
        out27 = self._dispatch_via_session(case27, _cast_packet(case27.skills.actor, TARGET_GROUP, 302, target=case27.r.boss['actor']))
        self.assertTrue(any(int.from_bytes(p[4:8], 'big') == 0x17D for p in out27))


if __name__ == '__main__':
    unittest.main()
