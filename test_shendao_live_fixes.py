"""Isolated live-mode (TD_FAST_MOVEMENT=1) verification for all 6 Shendao fixes + Fenghuo crash."""
import copy
import os
import struct
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from static.skill_semantics import test_shendao_description_contract as contract_fixture
from native_career_motion_owner import _events
from native_mana_restore import DaoyiRestore
import native_shendao_fenghuo_owner as fenghuo_owner


def _parse_15f_packets(packets):
    out = []
    for p in packets:
        if len(p) >= 46 and int.from_bytes(p[4:8], 'big') == 0x15f:
            sid = int.from_bytes(p[12:16], 'big')
            ntgt = p[32]
            off = 33 + 8 * ntgt
            flow, routine = struct.unpack_from('>HH', p, off)
            cnt = p[off + 4]
            blk = p[off + 5:-8]
            out.append(dict(skill=sid, targets=ntgt, flow=flow, routine=routine, event_count=cnt, events=blk, raw=p))
    return out


class ShendaoLiveFixesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        contract_fixture.ShendaoDescriptionTests.setUpClass()

    def _ready_private(self, forms=()):
        h = contract_fixture.ShendaoDescriptionTests()
        self.addCleanup(h.doCleanups)
        f, e = h.ready(forms)
        return h, f, e

    def _ready_public(self, count=2, forms=()):
        h = contract_fixture.ShendaoDescriptionTests()
        self.addCleanup(h.doCleanups)
        f, e = h.public(count, forms=forms)
        f.skills.movement.sampled = True
        return h, f, e

    def test_1_langzi_live_gcd_and_three_stage_cadence(self):
        with patch.dict(os.environ, {'TD_FAST_MOVEMENT': '1'}):
            h, f, e = self._ready_private()
            from native_entry_runtime import shared_entry_binding
            from native_skill_cooldowns import binding as cd_binding
            # Stage 1 -> 500ms, Stage 2 -> 700ms, Stage 3 -> 600ms
            scope = (e.actor, f.c.npcs.map_id, f.c.npcs.scene, f.r.instance)
            expected = [(19107101, 500), (19107201, 700), (19107301, 600)]
            for idx, (child, g0_ms) in enumerate(expected):
                ctx = dict(scope=scope, now=f.clock())
                b = shared_entry_binding(f.r, e, cd_binding(19107001), ctx)
                self.assertEqual(b['id'], child)
                self.assertEqual(next(g['duration_ms'] for g in b['groups'] if g['id'] == 0), g0_ms)
                h.cast(f, e, 19107001, 6100 + idx)
                self.assertEqual(e.pending['plan']['stages'][0]['skill'], child)
                self.assertAlmostEqual(e.pending['plan']['stages'][0]['hold'], g0_ms / 1000.0, places=3)
                h.full_pump(f, g0_ms / 1000.0 + 0.05)

    def test_2_kuangfengdao_live_no_dead_charge_has_bar_and_no_restart(self):
        with patch.dict(os.environ, {'TD_FAST_MOVEMENT': '1'}):
            h, f, e = self._ready_private()
            # Move boss out of range so empty-air ticks verify animation suppression cleanly
            x, y, z, l = f.f.terrain.point
            f.r.boss['physical'] = (x + 2500, y, z, l)
            h.cast(f, e, 19108001, 6200, target=0)
            plan = e.pending['plan']
            self.assertEqual(plan['stages'][0]['skill'], 19108101)
            self.assertEqual(plan['stages'][0]['delay'], 0)
            self.assertEqual(plan['stages'][0]['open_routine'], 0x101)
            self.assertIn('_shendao_channel_bar', plan)
            self.assertEqual(plan['_shendao_channel_bar']['skill'], 19108201)
            packets = h.full_pump(f, 2.2)
            p15f = _parse_15f_packets(packets)
            # Must emit channel bar opener (0x0003 with event2), single 0x101 body start, and 0x0400 FINISH
            bar_opens = [p for p in p15f if p['skill'] == 19108201 and p['routine'] == 0x0003]
            self.assertEqual(len(bar_opens), 1)
            self.assertIn(struct.pack('>Bi', 2, 1000), bar_opens[0]['events'])
            body_starts = [p for p in p15f if p['skill'] == 19108201 and p['routine'] == 0x0101]
            self.assertEqual(len(body_starts), 1, '19108201 must not restart 0x101 on every 0.2s tick')
            bar_finishes = [p for p in p15f if p['skill'] == 19108201 and p['routine'] == 0x0400]
            self.assertEqual(len(bar_finishes), 1)
            end_slashes = [p for p in p15f if p['skill'] == 19108301 and p['routine'] == 0x0101]
            self.assertEqual(len(end_slashes), 1)

    def test_3_fenghuo_live_progress_bar_no_restart_and_owns_owner_check(self):
        with patch.dict(os.environ, {'TD_FAST_MOVEMENT': '1'}):
            h, f, e = self._ready_private()
            f.effect.powers[9] = (0, 100)
            x, y, z, l = f.f.terrain.point
            f.r.boss['physical'] = (x + 2500, y, z, l)
            h.cast(f, e, 19130001, 6300, target=0)
            packets = h.full_pump(f, 3.6)
            p15f = _parse_15f_packets(packets)
            bar_opens = [p for p in p15f if p['skill'] == 19130201 and p['routine'] == 0x0003]
            self.assertEqual(len(bar_opens), 1)
            self.assertIn(struct.pack('>Bi', 2, 3000), bar_opens[0]['events'])
            body_starts = [p for p in p15f if p['skill'] == 19130201 and p['routine'] == 0x0101]
            self.assertEqual(len(body_starts), 1, '19130201 must not restart 0x101 8 times')
            bar_finishes = [p for p in p15f if p['skill'] == 19130201 and p['routine'] == 0x0400]
            self.assertEqual(len(bar_finishes), 1)
            # Still grants all 8 * 10 = 80 DaoYi
            self.assertEqual(f.effect.powers[9], (80, 100))

    def test_3b_fenghuo_owns_rejects_foreign_inactive_runtime(self):
        with patch.dict(os.environ, {'TD_FAST_MOVEMENT': '1'}):
            h, f, e = self._ready_public(2)
            f.effect.powers[9] = (60, 100)
            h.public_cast(f, e, 19130001, 6310)
            h.public_pump(f, 0.25)
            h.public_cast(f, e, 19120001, 6311)
            f.f.clock.now += 0.4
            polled = fenghuo_owner.poll(e)
            self.assertEqual(len(polled), 1)
            raw = polled[0]
            # Real world owner owns it; a foreign inactive runtime sharing the same coordinator must NOT own it!
            self.assertTrue(fenghuo_owner.owns(f.w, raw))
            fake_dungeon = type('FakeDungeon', (), {'c': f.w.c})()
            self.assertFalse(fenghuo_owner.owns(fake_dungeon, raw))
            # Finish remaining ticks cleanly
            h.public_pump(f, 3.2)
            self.assertEqual(e._shendao_fenghuo_owner.done, set(range(1, 11)))

    def test_4_canghai_live_immediate_activation_no_charge_freeze(self):
        with patch.dict(os.environ, {'TD_FAST_MOVEMENT': '1'}):
            h, f, e = self._ready_private()
            f.effect.powers[9] = (0, 100)
            h.cast(f, e, 19030001, 6400)
            # Activated IMMEDIATELY on cast without 1000ms canghai_pending wait!
            sd = e.state['career_semantics']['8']['statuses']
            self.assertIn('canghai', sd)
            self.assertNotIn('canghai_pending', sd)
            self.assertEqual(e.pending['plan']['stages'][0]['delay'], 0)
            self.assertEqual(e.pending['plan']['stages'][0]['open_routine'], 0x101)
            self.assertEqual(f.effect.powers[9], (20, 100))
            self.assertIn('19150002', e.state['buffs'][str(e.actor)])

    def test_5_daoyi_out_of_combat_auto_restore(self):
        with patch.dict(os.environ, {'TD_FAST_MOVEMENT': '1'}):
            h, f, e = self._ready_private()
            f.effect.powers[9] = (20, 100)
            scope = dict(actor=f.store.actor, map_id=f.c.npcs.map_id, scene=f.c.npcs.scene, instance=f.r.instance)
            combat_flag = [False]
            restore = DaoyiRestore(
                f.store, f.effect, lambda: e.profile,
                lambda: scope, lambda: e,
                lambda: combat_flag[0], f.emit, clock=f.clock,
            )
            # First poll seeds timer; +3s out of combat -> +30 DaoYi (50/100)
            self.assertEqual(restore.poll(), [])
            f.clock.advance(1.0)
            pkts = restore.poll()
            self.assertEqual(len(pkts), 1)
            self.assertEqual(f.effect.powers[9], (30, 100))
            # Enter combat -> pauses out-of-combat restore
            combat_flag[0] = True
            f.clock.advance(1.0)
            self.assertEqual(restore.poll(), [])
            self.assertEqual(f.effect.powers[9], (30, 100))
            # Leave combat -> resumes +10/s cleanly up to 100
            combat_flag[0] = False
            restore.poll()
            for _ in range(8):
                f.clock.advance(1.0)
                restore.poll()
            self.assertEqual(f.effect.powers[9], (100, 100))

    def test_6_talang_live_single_group_two_point_full_15m_path(self):
        with patch.dict(os.environ, {'TD_FAST_MOVEMENT': '1'}):
            h, f, e = self._ready_private()
            # Move boss out of 15m path so 0x15f stays pure caster-only for _events inspection
            x, y, z, l = f.f.terrain.point
            f.r.boss['physical'] = (x + 2500, y, z, l)
            h.cast(f, e, 19106001, 6600, target=0)
            packets = h.full_pump(f, 0.3)
            ev31_pkts = [p for p in _parse_15f_packets(packets) if p['skill'] == 19106001 and p['routine'] == 0x101]
            self.assertEqual(len(ev31_pkts), 1)
            evs = _events(ev31_pkts[0]['raw'])
            move_evs = [ev for ev in evs if ev[0] == 31]
            self.assertEqual(len(move_evs), 1)
            ev31 = move_evs[0]
            # Single Dash group must receive exact 2-point (start, 15m end) path!
            self.assertEqual(ev31[4], 2)
            x0 = int.from_bytes(ev31[5:8], 'big')
            x1 = int.from_bytes(ev31[15:18], 'big')
            self.assertEqual(x1 - x0, 1500)

    def test_7_shendao_xp_stages_attach_forward_ev31_and_aligned_holds(self):
        from native_basic_attack_motion import prepare as prepare_basic
        from skill_behavior_protocol import with_behavior
        from skill_direction_protocol import build_directed_cast_visual

        with patch.dict(os.environ, {'TD_FAST_MOVEMENT': '1'}):
            h, f, e = self._ready_private()
            # Move boss out of XP AoE so 0x15f packets remain caster-only for event parsing
            x, y, z, l = f.f.terrain.point
            f.r.boss['physical'] = (x + 5000, y, z, l)
            # Grant enough XP (power 4)
            f.effect.powers[4] = (1000, 1000)
            f.f.store.state.powers[4] = (1000, 1000)
            h.cast(f, e, 19140001, 6700, target=0)
            packets = h.full_pump(f, 3.2)
            by_skill = {}
            for p in _parse_15f_packets(packets):
                if p['skill'] in (19140002, 19140003, 19140004) and p['routine'] == 0x101:
                    by_skill[p['skill']] = p['raw']
            self.assertEqual(set(by_skill), {19140002, 19140003, 19140004})
            expected_dx = {19140002: 134, 19140003: 448, 19140004: 984}
            for sid, exp_dx in expected_dx.items():
                evs = _events(by_skill[sid])
                move_evs = [ev for ev in evs if ev[0] == 31]
                self.assertEqual(len(move_evs), 1, f'sid={sid} missing ev31')
                ev31 = move_evs[0]
                self.assertEqual(ev31[4], 2)
                x0 = int.from_bytes(ev31[5:8], 'big')
                x1 = int.from_bytes(ev31[15:18], 'big')
                self.assertEqual(x1 - x0, exp_dx, f'sid={sid} dx={x1-x0} != {exp_dx}')

            # Also verify prepare_basic handles event59 (Longzhu/behavior override) + drifted context cleanly
            f.clock.advance(25.0)
            f.effect.powers[4] = (1000, 1000)
            f.f.store.state.powers[4] = (1000, 1000)
            h.cast(f, e, 19140001, 6701, target=0)
            pkt59 = with_behavior(
                build_directed_cast_visual(19140004, e.actor, 6701, routine=0x101, direction=0.0),
                19140003,
            )
            fake_phase = dict(root=19140001, skill=19140004, flow=6701, kind='default',
                              valid=True, generation=e.generation, done=False)
            e.issued = {pkt59: fake_phase}
            orig_auth = e.authorize
            e.authorize = lambda p: fake_phase if p == pkt59 else orig_auth(p)
            try:
                job = prepare_basic(f.r, pkt59, fake_phase,
                                    dict(scope=e.scope, position=(x + 999, y, z, l)))
            finally:
                e.authorize = orig_auth
            self.assertIsNotNone(job)
            evs59 = _events(job['packet'])
            self.assertEqual([ev[0] for ev in evs59], [36, 59, 58, 31])

    def test_8_career_flight_export_path_auto_descend_ev46_and_touchdown_cleanup(self):
        import native_career_flight as ncf
        import native_entry_landing as nel
        from skill_direction_protocol import build_directed_cast_visual

        # Default (offline contract) must NOT alter geometry
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop('TD_FAST_MOVEMENT', None)
            g_off = ncf.geometry(dict(operation='ExportPath', arguments=['2', '0'], career_flight_stage=2),
                                 career=8, root=1200110)
            self.assertNotIn('keep_altitude', g_off)
            self.assertNotIn('descend_args', g_off)

        # Live mode attaches exact Slide descend_args for every stage
        with patch.dict(os.environ, {'TD_FAST_MOVEMENT': '1'}):
            g2 = ncf.geometry(dict(operation='ExportPath', arguments=['2', '0'], career_flight_stage=2),
                              career=8, root=1200110)
            self.assertTrue(g2['keep_altitude'])
            self.assertEqual(g2['descend_args'],
                             dict(start_time=0, gravity=1000, speed_factor=1.0, velocity=0, velocity_max=10000))
            g4 = ncf.geometry(dict(operation='ExportPath', arguments=['4', '0'], career_flight_stage=4),
                              career=8, root=1200130)
            self.assertEqual(g4['descend_args'],
                             dict(start_time=0, gravity=500, speed_factor=1.3, velocity=0, velocity_max=100000))

            h, f, e = self._ready_private()
            scope = (e.actor, f.r.context['map_id'], f.r.c.npcs.scene, f.r.context['id'])
            e.scope = scope
            e.state = e.fresh_state(scope)
            e.state['status']['career_flight_active'] = 2
            e.state['status']['career_flight_started_at'] = f.clock()
            tpl = build_directed_cast_visual(1200111, e.actor, 6800, routine=0x101, direction=0.5)
            phase = dict(root=1200110, flow=6800)
            nel.arm(f.r, phase, dict(scope=e.scope, geometry=g2, direction=0.5, packet=tpl))

            air_state = dict(known=True, value=True, flags=0x40002, forced=0, extra=0,
                             touchdown_ready=False, policy='original-owned-air-fields-read-only')
            pos = [263412.0, 192524.0, 3500.0]

            def fake_sample(scene, actor, map_id, *, fresh=True):
                return dict(scene=scene, actor=str(actor), map_id=map_id,
                            position=[round(pos[0]), round(pos[1]), round(pos[2] / 2), 0],
                            physical_position=list(pos), z_factor=2, native_air=dict(air_state))

            f.r.entry_sample = fake_sample
            # While ExportPath is actively flying (touchdown_ready=False), no event 46 yet
            self.assertEqual(nel.poll(f.r), [])
            f.clock.advance(1.0)
            pos[2] = 4583.0
            self.assertEqual(nel.poll(f.r), [])

            # ExportPath finishes -> flags=0x40004 (touchdown_ready=True), stationary for >=0.20s
            air_state.update(flags=0x40004, touchdown_ready=True)
            self.assertEqual(nel.poll(f.r), [])
            f.clock.advance(0.25)
            descend_pkts = nel.poll(f.r)
            self.assertEqual(len(descend_pkts), 1)
            evs = _events(descend_pkts[0])
            self.assertEqual([ev[0] for ev in evs], [36, 46])

            # Client enters 0x40003 Slide/Glide and smoothly descends over 6 seconds -> deadline extends
            air_state.update(flags=0x40003, touchdown_ready=False)
            for _ in range(6):
                f.clock.advance(1.0)
                pos[2] -= 400.0
                self.assertEqual(nel.poll(f.r), [])
            # Touchdown -> air.value becomes False -> cleanup clears career_flight_active!
            air_state.update(flags=0, value=False, touchdown_ready=False)
            f.clock.advance(0.5)
            nel.poll(f.r)
            self.assertIsNone(f.r._air_landing)
            self.assertNotIn('career_flight_active', e.state['status'])

    def test_9_career_flight_export_path_smash_fallback_and_deadline_cleanup(self):
        import native_career_flight as ncf
        import native_entry_landing as nel
        from skill_direction_protocol import build_directed_cast_visual

        with patch.dict(os.environ, {'TD_FAST_MOVEMENT': '1'}):
            h, f, e = self._ready_private()
            scope = (e.actor, f.r.context['map_id'], f.r.c.npcs.scene, f.r.context['id'])
            e.scope = scope
            e.state = e.fresh_state(scope)
            e.state['status']['career_flight_active'] = 2
            g2 = ncf.geometry(dict(operation='ExportPath', arguments=['2', '0'], career_flight_stage=2),
                              career=8, root=1200110)
            tpl = build_directed_cast_visual(1200111, e.actor, 6801, routine=0x101, direction=0.5)
            nel.arm(f.r, dict(root=1200110, flow=6801), dict(scope=e.scope, geometry=g2, direction=0.5, packet=tpl))

            air_state = dict(known=True, value=True, flags=0x40004, forced=0, extra=0,
                             touchdown_ready=True, policy='original-owned-air-fields-read-only')
            pos = [263412.0, 192524.0, 4583.0]

            def fake_sample(scene, actor, map_id, *, fresh=True):
                return dict(scene=scene, actor=str(actor), map_id=map_id,
                            position=[round(pos[0]), round(pos[1]), round(pos[2] / 2), 0],
                            physical_position=list(pos), z_factor=2, native_air=dict(air_state))

            f.r.entry_sample = fake_sample
            # Trigger event 46 after 1.2s + 0.4s still
            self.assertEqual(nel.poll(f.r), [])
            f.clock.advance(1.65)
            pkts = nel.poll(f.r)
            self.assertEqual(len(pkts), 1)
            self.assertEqual([ev[0] for ev in _events(pkts[0])], [36, 46])

            # Simulate client ignoring event 46 (stays frozen in 0x40004 at z=4583 for >0.5s)
            f.clock.advance(0.6)
            # Terrain query requested on first fallback poll, answered on next poll -> emits ev47 + ev31!
            class _FakeTerrain:
                def request(self, scene, actor, map_id, pts, wz):
                    self._q = (scene, pts[0])
                    return 'tk-1'
                def take(self, ticket):
                    scene, q = self._q
                    return dict(scene=scene, points=[dict(key=q['key'], ok=True, x=q['x'], y=q['y'],
                                                          wire_z=1010, physical_z=2020.0, z_factor=2)])
            f.r.terrain = _FakeTerrain()
            self.assertEqual(nel.poll(f.r), [])
            fb_pkts = nel.poll(f.r)
            self.assertEqual(len(fb_pkts), 1)
            self.assertEqual([ev[0] for ev in _events(fb_pkts[0])], [36, 47, 31])

            # If deadline expires without touchdown, career_flight_active must still be cleaned up (no permanent lock)
            f.clock.advance(30.0)
            nel.poll(f.r)
            self.assertIsNone(f.r._air_landing)
            self.assertNotIn('career_flight_active', e.state['status'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
