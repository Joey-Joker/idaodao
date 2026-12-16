"""演武模式的真实战斗运行器与临时存档回归，不操作游戏进程。"""
import copy
import math
import random
import struct
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE / 'static' / 'dungeons')]

from native_yanwu_runtime import YanwuRuntime, ROLL_SKILL, RETURN_SKILL, ROLL_SECONDS
from skill_protocol import build_cast_visual_probe
from static.dungeons import test_dungeon_runtime as fixture
import dungeon_journal


def opcode(packet):
    return int.from_bytes(packet[4:8], 'big')


class YanwuModeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.RuntimeTests.setUpClass()

    def setUp(self):
        self.f = fixture.RuntimeTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.c = self.f.c
        self.clock = self.f.clock
        self.terrain = self.f.terrain
        self.store = self.f.store
        self.c.npcs.scene = 'yanwu-mode-test'
        self.c.npcs.map_id = 11610
        self.c.npcs.by_actor = {}
        self.c.role = dict(actor_id=fixture.ACTOR, level=130, career=5)
        location = dict(map_id=11610, x=295223, y=166671, z=10, layer=0, direction=0.)
        self.c.travel = SimpleNamespace(location=location)
        self.terrain.point = (295318, 166682, 1000, 0)
        proposed = copy.deepcopy(self.store.state)
        proposed.travel['instance'].update(plane_id=410220, map_id=11610, location=location,
            origin=dict(map_id=10012, x=294306, y=170479, z=10, layer=0, direction=0.),
            hp={}, dead=[], casts=[])
        self.store._commit(proposed)
        self.rt = YanwuRuntime(self.c, self.terrain,
            lambda kind, **values: self.f.events.append((kind, values)),
            clock=self.clock, rng=random.Random(0), supported_maps={10940, 11610},
            reward_provider=lambda *args: [dict(template=150246, count=4, bound=True)])
        self.c.dungeon = self.rt
        self.rt.scene_loaded(11610)

    def spawn(self, mode=1):
        packets = list(self.rt.select_yanwu_mode(mode))
        self.assertIsNone(self.rt.boss)
        packets.extend(self.rt.poll_replies())
        self.assertIsNone(self.rt.boss)
        self.assertIsNotNone(self.rt.pending_height)
        self.terrain.complete()
        packets.extend(self.rt.poll_replies())
        self.assertIsNotNone(self.rt.boss)
        return packets

    def cast(self, flow, *, target=None, spell=17106001):
        target = self.rt.boss['actor'] if target is None else target
        raw = fixture.request(spell, flow, target)
        preflight = self.rt.preflight(0x172, raw)
        if preflight is not None:
            return preflight
        return self.rt.accepted([build_cast_visual_probe(spell, fixture.ACTOR, flow, routine=0x101)])

    def set_hp(self, hp):
        boss = self.rt.boss
        proposed = copy.deepcopy(self.store.state)
        proposed.travel['instance']['hp'][str(boss['actor'])] = [hp, boss['hp'][1]]
        self.store._commit(proposed)
        boss['hp'] = (hp, boss['hp'][1])

    def complete_motion(self, *, scene=None, ok=True, missing=False, height=1000):
        job = self.rt.yanwu_motion
        self.assertIsNotNone(job)
        points = [dict(point, ok=ok, wire_z=10, physical_z=height) for point in job['points']]
        if missing:
            points.pop()
        self.terrain.results[job['id']] = dict(
            scene=self.rt.scene if scene is None else scene, points=points)

    def begin_combo_return(self):
        self.clock.advance(20)
        self.spawn(2)
        self.cast(90)
        self.rt.poll_replies()
        self.complete_motion()
        self.rt.poll_replies()
        self.clock.advance(1.01)
        self.rt.poll_replies()
        self.complete_motion()
        self.rt.poll_replies()
        self.clock.advance(ROLL_SECONDS + .01)
        packets = self.rt.poll_replies()
        self.assertIsNotNone(self.rt.yanwu_returning)
        self.assertIsNone(self.rt.boss)
        return packets

    def test_statistics_event_is_sent_after_complete_event_and_membership(self):
        packets = self.rt.scene_loaded(11610)
        ops = [opcode(packet) for packet in packets]
        self.assertLess(ops.index(0x138b), ops.index(0x1391))
        self.assertLess(ops.index(0x1391), ops.index(0x138d))
        full = packets[ops.index(0x138b)]
        self.assertEqual(len(full), 9436)
        self.assertEqual(struct.unpack_from('>iiI', full, 12),
                         (0, 410220, self.rt.context['created']))
        self.assertEqual(struct.unpack_from('>Qi', packets[ops.index(0x1391)], 12),
                         (fixture.ACTOR, 410220))
        self.assertEqual(struct.unpack_from('>iii4Q', packets[ops.index(0x138d)], 12),
                         (1, 410220, 667497, 0, 0, 0, 0))

    def test_scene_waits_for_mode_selection_and_measured_ground(self):
        self.assertTrue(self.rt.active())
        self.assertIsNone(self.rt.boss)
        self.assertEqual(self.rt.poll_replies(), [])
        self.assertEqual(self.terrain.calls, [])
        self.rt.select_yanwu_mode(1)
        self.terrain.have_sample = False
        self.assertEqual(self.rt.poll_replies(), [])
        self.assertEqual(self.terrain.calls, [])
        self.terrain.have_sample = True
        self.rt.poll_replies()
        self.terrain.complete(scene='previous-scene')
        self.rt.poll_replies()
        self.assertIsNone(self.rt.boss)

    def test_all_three_modes_keep_original_templates_hp_and_dingli(self):
        for mode, template, maximum, dingli, point in (
            (1, 10112320, 30000000, 100, 3),
            (3, 10112322, 50000000, 999999, 5),
            (2, 10112321, 50000000, 100, 4),
        ):
            with self.subTest(mode=mode):
                packets = self.spawn(mode)
                boss = self.rt.boss
                self.assertEqual(boss['row']['template_id'], template)
                self.assertEqual(boss['row']['boss_id'], point)
                self.assertEqual(boss['hp'], (maximum, maximum))
                self.assertEqual(boss['dingli'], (dingli, dingli))
                self.assertEqual((boss['wire'][2], boss['physical'][2]), (10, 1000))
                self.assertIn(0x58d, [opcode(packet) for packet in packets])
                self.assertEqual(self.rt.context['hp'][str(boss['actor'])], [maximum, maximum])
                born = [packet for packet in packets if opcode(packet) == 0x15f
                        and int.from_bytes(packet[12:16], 'big') == RETURN_SKILL]
                self.assertEqual(len(born), 1)
                self.assertEqual(int.from_bytes(born[0][16:24], 'big'), boss['actor'])
                self.assertEqual((born[0][45], born[0][49]), (31, 2))
                positions = []
                for start in (50, 60):
                    positions.append(tuple(int.from_bytes(born[0][start+i:start+i+3], 'big')
                                           for i in (0, 3, 6)) + (born[0][start+9],))
                self.assertEqual(positions, [boss['wire'], boss['wire']])

    def test_original_target_rank_and_control_rules_follow_each_mode(self):
        from native_career_effects import prepare
        from native_career_owner_facts import augment
        from native_career_target_registry import bind

        skills = self.bind_real_skills()
        entry = skills.entry_skills
        predicate = dict(operation_name='IsNPCType',
                         arguments=[dict(value='EventTarget'), dict(value='Boss')])
        for mode in (1, 2, 3):
            with self.subTest(mode=mode):
                self.spawn(mode)
                boss = self.rt.boss
                context = entry.authority('snapshot', dict(spell=17102001, flow=85,
                    target=boss['actor']))
                state = entry.fresh_state(context['scope'])
                self.assertIs(context['target_is_boss'], mode == 3)
                self.assertEqual(entry.condition([predicate], state, context), mode == 3)
                with patch.dict(entry.profile, _description_semantics_enabled=True):
                    facts = augment(self.rt, entry, dict(context, root=17102001, flow=85))
                self.assertIs(facts['target_is_elite'], mode != 3)
                self.assertIs(facts['target_is_boss'], mode == 3)
                self.assertIs(facts['target_control_immune'], mode == 3)
                effect = prepare(entry, [dict(kind='control', control='bind', seconds=2,
                    target=boss['actor'], source_root=17102001)], state, context,
                    registry=bind(self.rt, entry, context))
                controls = effect.state['status']['career_controls']
                self.assertEqual(str(boss['actor']) in controls, mode != 3)
                self.assertEqual(any(row['kind'] == 'control_resisted'
                                     for row in effect.applied), mode == 3)

    def test_mode_switch_removes_old_target_and_discards_old_casts(self):
        self.spawn(1)
        old = self.rt.boss
        raw = fixture.request(17106001, 21, old['actor'])
        self.assertIsNone(self.rt.preflight(0x172, raw))
        self.assertIn((17106001, 21), self.rt.casts)
        self.f.skill.pending = [b'old-pending-phase']
        self.f.skill.seen = {(17106001, 21)}
        packets = self.rt.select_yanwu_mode(3)
        self.assertIn(0x597, [opcode(packet) for packet in packets])
        self.assertIsNone(self.rt.boss)
        self.assertEqual(self.rt.casts, {})
        self.assertEqual(self.f.skill.pending, [])
        self.assertFalse(self.f.skill.seen)
        self.assertEqual(self.rt.context['hp'], {})
        self.assertEqual(self.rt.context['dead'], [])
        self.assertEqual(self.rt.context['casts'], [])
        self.rt.poll_replies()
        self.terrain.complete()
        self.rt.poll_replies()
        self.assertNotEqual(self.rt.boss['actor'], old['actor'])
        before = copy.deepcopy(self.rt.boss)
        self.rt.accepted([build_cast_visual_probe(17106001, fixture.ACTOR, 21, routine=0x101)])
        self.assertEqual(self.rt.boss, before)

    def test_normal_accepted_hit_changes_only_training_target_and_is_idempotent(self):
        self.spawn(1)
        before = copy.deepcopy(self.store.state)
        hp = self.rt.boss['hp'][0]
        packets = self.cast(30)
        self.assertLess(self.rt.boss['hp'][0], hp)
        self.assertIn(0xda3, [opcode(packet) for packet in packets])
        self.assertEqual(self.rt.context['hp'][str(self.rt.boss['actor'])], list(self.rt.boss['hp']))
        saved = self.store.path.read_bytes()
        after = copy.deepcopy(self.rt.boss)
        self.assertEqual(self.cast(30), [])
        self.assertEqual(self.rt.boss, after)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual((self.store.state.items, self.store.state.wallets), (before.items, before.wallets))

    def bind_real_skills(self):
        from native_gameplay import Skills
        from native_item_effects import ItemEffects
        from native_movement_state import MovementState
        from native_entry_runtime import authority

        powers = {i: (value, value) for i, value in enumerate(self.c.profile['powers'])
                  if value > 0 or i in (0, 1, 4)}
        powers.update(self.store.state.powers)
        effect = ItemEffects(fixture.ACTOR, powers, clock=self.clock)
        skills = Skills(CORE / 'player_speed_candidate.dat',
            lambda kind, **values: self.f.events.append((kind, values)),
            profile=self.c.profile, actor=fixture.ACTOR, clock=self.clock,
            movement=MovementState(fixture.ACTOR, self.terrain.point))
        skills.skillbar.root = Path(self.f.tmp.name)
        skills.skillbar.path = Path(self.f.tmp.name) / 'yanwu.skillbar.json'
        skills.bind_power_effect(effect)
        self.c.active[0] = skills
        self.c.active[1].bag.effect_handler = effect
        self.f.mall._restore = lambda: effect.powers.update(self.store.state.powers)
        skills.entry_skills.bind_authority(lambda action, proposal: authority(self.rt, action, proposal))
        return skills

    def test_real_learned_skill_keeps_private_authority_and_hits_on_owned_phase(self):
        skills = self.bind_real_skills()
        self.spawn(1)
        hp = self.rt.boss['hp'][0]
        raw = fixture.request(17102001, 35, self.rt.boss['actor'])
        self.assertIsNone(self.rt.preflight(0x172, raw))
        self.rt.accepted(skills.handle_request(0x172, raw) or [])
        entry = skills.entry_skills
        self.assertTrue(entry.last_result['accepted'], entry.last_result)
        self.assertEqual(entry.scope[1:], (11610, self.c.npcs.scene, self.rt.instance))
        self.assertEqual(self.rt.boss['hp'][0], hp)
        for _ in range(64):
            if entry.pending is None:
                break
            self.clock.advance(max(0, entry.pending['next_at'] - self.clock()) + .0001)
            self.rt.accepted(skills.poll_replies())
        self.assertIsNone(entry.pending)
        self.assertLess(self.rt.boss['hp'][0], hp)
        self.assertEqual(self.rt.context['hp'][str(self.rt.boss['actor'])], list(self.rt.boss['hp']))

    def test_level150_zhenwu_real_entry_and_owned_phase_damage_training_target(self):
        from career_profiles import load_profiles
        from native_power4 import aligned_pair

        self.c.profile = copy.deepcopy(load_profiles(150)[0])
        self.c.profile['_description_semantics_enabled'] = True
        self.c.role.update(level=150, career=0)
        self.c.npcs.scene = 'b' * 32
        self.rt.scene_loaded(11610)
        state = copy.deepcopy(self.store.state)
        state.powers = {i: (self.c.profile['powers'][i], self.c.profile['powers'][i])
                        for i in (0, 1)}
        state.powers[4] = aligned_pair(self.c.profile)
        self.store._commit(state)
        skills = self.bind_real_skills()
        self.spawn(1)
        hp = self.rt.boss['hp'][0]
        root = 18108001
        self.assertIn(root, self.c.profile['skills'])
        raw = fixture.request(root, 37, self.rt.boss['actor'])
        self.assertIsNone(self.rt.preflight(0x172, raw))
        self.rt.accepted(skills.handle_request(0x172, raw) or [])
        entry = skills.entry_skills
        self.assertTrue(entry.last_result['accepted'], entry.last_result)
        self.assertEqual(entry.scope[1:], (11610, self.c.npcs.scene, self.rt.instance))
        for _ in range(64):
            if entry.pending is None:
                break
            self.clock.advance(max(0, entry.pending['next_at'] - self.clock()) + .0001)
            self.rt.accepted(skills.poll_replies())
        self.assertIsNone(entry.pending)
        self.assertLess(self.rt.boss['hp'][0], hp, self.f.events[-10:])
        self.assertEqual(self.rt.context['hp'][str(self.rt.boss['actor'])], list(self.rt.boss['hp']))
        before = self.store.path.read_bytes()
        self.assertEqual(self.rt.preflight(0x172, raw), [])
        self.assertEqual(self.store.path.read_bytes(), before)

    def test_mode_switch_revokes_pending_real_entry_and_old_issued_phase(self):
        skills = self.bind_real_skills()
        self.spawn(1)
        raw = fixture.request(17102001, 36, self.rt.boss['actor'])
        self.assertIsNone(self.rt.preflight(0x172, raw))
        packets = skills.handle_request(0x172, raw) or []
        self.rt.accepted(packets)
        entry = skills.entry_skills
        self.assertIsNotNone(entry.pending)
        issued = list(entry.issued)
        cooldowns = copy.deepcopy(self.rt.cooldowns)
        self.rt.select_yanwu_mode(2)
        self.assertIsNone(entry.pending)
        self.assertTrue(all(entry.authorize(packet) is None for packet in issued))
        self.assertEqual(self.rt.cooldowns, cooldowns)
        self.rt.poll_replies()
        self.terrain.complete()
        self.rt.poll_replies()
        hp = self.rt.boss['hp']
        self.clock.advance(2)
        self.rt.accepted(skills.poll_replies())
        self.assertEqual(self.rt.boss['hp'], hp)

    def test_service_or_stale_selected_target_cannot_receive_training_damage(self):
        self.spawn(1)
        before = copy.deepcopy(self.rt.boss)
        self.cast(40, target=0x2000000000123)
        self.assertEqual(self.rt.boss, before)
        self.c.npcs.scene = 'later-scene'
        self.assertFalse(self.rt.active())
        self.rt.accepted([build_cast_visual_probe(17106001, fixture.ACTOR, 40, routine=0x101)])
        self.assertEqual(self.rt.boss, before)

    def test_dummy_never_uses_boss_attack_or_chase(self):
        self.spawn(1)
        old = self.rt.boss['physical']
        powers = copy.deepcopy(self.store.state.powers)
        self.rt.boss.update(aggro=True, next_attack=0)
        with patch.object(self.rt, '_attack', side_effect=AssertionError('training dummy attacked')):
            with patch.object(self.rt, '_walk', side_effect=AssertionError('training dummy chased')):
                self.clock.advance(10)
                self.rt.poll_replies()
        self.assertEqual(self.rt.boss['physical'], old)
        self.assertEqual(self.store.state.powers, powers)

    def test_combo_hit_rolls_on_valid_ground_and_restores_hp_dingli(self):
        self.spawn(2)
        boss = self.rt.boss
        self.rt.poll_replies()
        self.assertIsNone(self.rt.yanwu_motion)
        self.cast(80)
        self.assertTrue(boss['aggro'])
        self.assertLess(boss['hp'][0], boss['hp'][1])
        boss['dingli'] = (5, boss['dingli'][1])
        before = copy.deepcopy(boss)
        self.rt.poll_replies()
        self.assertEqual(boss, before)
        self.complete_motion()
        packets = self.rt.poll_replies()
        self.assertEqual(struct.unpack_from('>I', packets[0], 12)[0], ROLL_SKILL)
        self.assertEqual(boss['hp'], (50000000, 50000000))
        self.assertEqual(boss['dingli'], (100, 100))
        self.assertEqual(self.rt.context['hp'][str(boss['actor'])], [50000000, 50000000])
        self.assertAlmostEqual(math.dist(before['physical'][:2], boss['physical'][:2]),
                               700, delta=1)
        self.assertEqual(boss['yanwu_rolls'], 1)
        self.clock.advance(.99)
        self.rt.poll_replies()
        self.assertIsNone(self.rt.yanwu_motion)
        self.clock.advance(.02)
        self.rt.poll_replies()
        self.assertIsNotNone(self.rt.yanwu_motion)

    def test_combo_control_blocks_query_and_cancels_ready_roll(self):
        skills = self.bind_real_skills()
        self.spawn(2)
        boss = self.rt.boss
        entry = skills.entry_skills
        scope = (fixture.ACTOR, 11610, self.rt.scene, self.rt.instance)
        entry.scope = scope
        entry.state = entry.fresh_state(scope)
        entry.state['status'].update(control_actor=boss['actor'], control_until=self.clock() + 2)
        boss['aggro'] = True
        self.rt.poll_replies()
        self.assertIsNone(self.rt.yanwu_motion)
        self.clock.advance(2.01)
        self.rt.poll_replies()
        self.assertIsNotNone(self.rt.yanwu_motion)
        self.complete_motion()
        entry.state['status']['control_until'] = self.clock() + 2
        before = copy.deepcopy(boss)
        self.rt.poll_replies()
        self.assertIsNone(self.rt.yanwu_motion)
        self.assertEqual(boss, before)
        self.clock.advance(2.01)
        self.rt.poll_replies()
        self.complete_motion()
        self.rt.poll_replies()
        self.assertEqual(boss['yanwu_rolls'], 1)

    def test_combo_partial_foreign_failed_and_steep_terrain_do_not_move(self):
        for failure in ('missing', 'failed', 'foreign', 'steep', 'timeout'):
            with self.subTest(failure=failure):
                self.spawn(2)
                boss = self.rt.boss
                boss['aggro'] = True
                self.rt.poll_replies()
                before = (boss['wire'], boss['physical'], boss['hp'], boss['dingli'])
                saved = self.store.path.read_bytes()
                if failure == 'timeout':
                    self.clock.advance(2.01)
                else:
                    self.complete_motion(missing=failure == 'missing', ok=failure != 'failed',
                                         scene='other-scene' if failure == 'foreign' else None,
                                         height=1201 if failure == 'steep' else 1000)
                packets = self.rt._yanwu_motion_ready(None)
                self.assertEqual(packets, [])
                self.assertEqual((boss['wire'], boss['physical'], boss['hp'], boss['dingli']), before)
                self.assertEqual(boss['yanwu_rolls'], 0)
                self.assertEqual(self.store.path.read_bytes(), saved)
                self.assertIsNone(self.rt.yanwu_motion)

    def test_combo_roll_save_failure_leaves_position_hp_counter_and_file_unchanged(self):
        self.spawn(2)
        self.set_hp(100)
        self.rt.boss['aggro'] = True
        self.rt.poll_replies()
        self.complete_motion()
        before = copy.deepcopy(self.rt.boss)
        saved = self.store.path.read_bytes()
        flow = self.rt.flow
        with patch.object(self.store, '_commit', side_effect=OSError('test roll save failure')):
            with self.assertRaises(OSError):
                self.rt._yanwu_motion_ready(None)
        self.assertEqual(self.rt.boss, before)
        self.assertEqual(self.rt.flow, flow)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.rt.poll_replies()
        self.complete_motion()
        self.rt.poll_replies()
        self.assertEqual(self.rt.boss['yanwu_rolls'], 1)

    def test_combo_two_rolls_protect_then_return_once_and_reselection_restarts(self):
        from native_buff_protocol import build_buff_add, build_buff_remove

        packets = self.begin_combo_return()
        state = self.rt.yanwu_returning
        boss = state['boss']
        actor = boss['actor']
        for buff, serial in ((1015, 10), (1016, 11)):
            self.assertIn(build_buff_add(actor, buff, actor, serial, 3000), packets)
        self.assertIn(build_buff_add(actor, 1299144, actor, 12, 0, run_forever=True), packets)
        self.assertTrue(any('连招错失良机' in text for text in fixture.notices(packets)))
        before = copy.deepcopy(boss)
        saved = self.store.path.read_bytes()
        rejected = self.rt.preflight(0x172, fixture.request(17106001, 91, actor))
        self.assertTrue(rejected)
        self.rt.accepted([build_cast_visual_probe(17106001, fixture.ACTOR, 90, routine=0x101)])
        self.assertEqual(boss, before)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.clock.now = state['started'] + 1.99
        self.rt.poll_replies()
        self.assertIsNone(self.rt.yanwu_motion)
        self.clock.advance(.02)
        self.rt.poll_replies()
        self.assertEqual(self.rt.yanwu_motion['kind'], 'return')
        self.complete_motion()
        packets = self.rt.poll_replies()
        self.assertEqual(struct.unpack_from('>I', packets[0], 12)[0], RETURN_SKILL)
        self.assertEqual(boss['wire'][:2], (295223, 166681))
        self.clock.now = max(state['started'] + 3, state['arrived_at']) - .001
        self.rt.poll_replies()
        self.assertIsNone(self.rt.boss)
        self.clock.advance(.002)
        packets = self.rt.poll_replies()
        self.assertIs(self.rt.boss, boss)
        self.assertIsNone(self.rt.yanwu_returning)
        self.assertTrue(boss['yanwu_finished'])
        for buff, serial in ((1015, 10), (1016, 11)):
            self.assertIn(build_buff_remove(actor, buff, serial), packets)
        self.assertNotIn(build_buff_remove(actor, 1299144, 12), packets)
        self.clock.advance(20)
        self.terrain.point = boss['physical']
        self.cast(92)
        self.assertLess(boss['hp'][0], boss['hp'][1])
        self.rt.poll_replies()
        self.assertIsNone(self.rt.yanwu_motion)
        self.spawn(2)
        self.assertNotEqual(self.rt.boss['actor'], actor)
        self.assertFalse(self.rt.boss['yanwu_finished'])
        self.rt.boss['aggro'] = True
        self.rt.poll_replies()
        self.assertIsNotNone(self.rt.yanwu_motion)

    def test_combo_roll_window_expires_after_control_gap(self):
        self.spawn(2)
        self.rt.boss['aggro'] = True
        for interval in (0, 1.51):
            self.clock.advance(interval)
            self.rt.poll_replies()
            self.complete_motion()
            self.rt.poll_replies()
            self.assertEqual(self.rt.boss['yanwu_rolls'], 1)
        self.assertIsNone(self.rt.yanwu_returning)

    def test_combo_long_return_fits_native_path_and_waits_for_delayed_ground(self):
        self.begin_combo_return()
        returning = self.rt.yanwu_returning
        boss = returning['boss']
        x, y, z, layer = boss['wire']
        boss['wire'] = (x + 5000, y, z, layer)
        x, y, z, layer = boss['physical']
        boss['physical'] = (x + 5000, y, z, layer)
        self.clock.now = returning['started'] + 2.01
        self.rt.poll_replies()
        self.assertEqual(len(self.rt.yanwu_motion['points']), 16)
        self.complete_motion(ok=False)
        self.assertEqual(self.rt._yanwu_motion_ready(None), [])
        self.assertIs(self.rt.yanwu_returning, returning)
        self.clock.now = returning['started'] + 3.1
        self.rt.poll_replies()
        self.assertIsNone(self.rt.boss)
        self.assertTrue(self.rt.preflight(0x172, fixture.request(17106001, 93, boss['actor'])))
        self.complete_motion()
        packets = self.rt.poll_replies()
        cast = next(packet for packet in packets if opcode(packet) == 0x15f)
        self.assertEqual(cast[49], 17)
        self.assertEqual(boss['wire'][:2], (295223, 166681))
        self.clock.now = returning['arrived_at'] - .001
        self.rt.poll_replies()
        self.assertIsNone(self.rt.boss)
        self.clock.advance(.002)
        self.rt.poll_replies()
        self.assertIs(self.rt.boss, boss)

    def test_mode_switch_and_scene_exit_cancel_roll_and_protected_return(self):
        for phase in ('roll', 'return'):
            with self.subTest(phase=phase):
                if phase == 'return':
                    self.begin_combo_return()
                    old = self.rt.yanwu_returning['boss']['actor']
                else:
                    self.spawn(2)
                    old = self.rt.boss['actor']
                    self.rt.boss['aggro'] = True
                    self.rt.poll_replies()
                    self.complete_motion()
                packets = self.rt.select_yanwu_mode(1)
                self.assertIn(0x597, [opcode(packet) for packet in packets])
                self.assertIsNone(self.rt.yanwu_motion)
                self.assertIsNone(self.rt.yanwu_returning)
                self.rt.poll_replies()
                self.terrain.complete()
                self.rt.poll_replies()
                self.assertNotEqual(self.rt.boss['actor'], old)
                self.assertEqual(self.rt.boss['row']['template_id'], 10112320)
        self.begin_combo_return()
        self.rt.scene_loaded(10012)
        self.assertIsNone(self.rt.yanwu_motion)
        self.assertIsNone(self.rt.yanwu_returning)
        self.assertIsNone(self.rt.boss)

    def test_kill_has_no_rewards_or_records_and_respawns_same_training_mode(self):
        self.spawn(3)
        self.set_hp(1)
        before = copy.deepcopy(self.store.state)
        packets = self.cast(50)
        self.assertEqual(self.rt.boss['hp'][0], 0)
        self.assertIn(0x533, [opcode(packet) for packet in packets])
        self.assertEqual(self.store.state.travel.get('dungeons', dungeon_journal.empty()),
                         before.travel.get('dungeons', dungeon_journal.empty()))
        cooldowns = copy.deepcopy(self.rt.cooldowns)
        powers = copy.deepcopy(self.store.state.powers)
        self.clock.now = self.rt.next_stage + .01
        packets = self.rt.poll_replies()
        if self.rt.pending_height:
            self.terrain.complete()
            packets.extend(self.rt.poll_replies())
        self.assertIsNotNone(self.rt.boss)
        self.assertEqual(self.rt.boss['row']['template_id'], 10112322)
        self.assertEqual(self.rt.boss['hp'], (50000000, 50000000))
        self.assertEqual(self.rt.next_stage, 0)
        self.assertEqual(self.rt.context['phase'], 'active')
        self.assertEqual(self.rt.context['dead'], [])
        self.assertEqual(self.rt.cooldowns, cooldowns)
        self.assertEqual(self.store.state.powers, powers)
        self.assertEqual((self.store.state.items, self.store.state.wallets), (before.items, before.wallets))
        self.assertFalse(fixture.notices(packets))

    def test_mode_commit_failure_keeps_old_target_casts_and_saved_state(self):
        self.spawn(1)
        self.rt.preflight(0x172, fixture.request(17106001, 61, self.rt.boss['actor']))
        before = self.store.state
        saved = self.store.path.read_bytes()
        boss = self.rt.boss
        casts = copy.deepcopy(self.rt.casts)
        with patch.object(self.store, '_commit', side_effect=OSError('test mode save failure')):
            with self.assertRaises(OSError):
                self.rt.select_yanwu_mode(2)
        self.assertIs(self.store.state, before)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertIs(self.rt.boss, boss)
        self.assertEqual(self.rt.casts, casts)

    def test_native_mode_requests_bind_inside_npc_and_retries_commit_once(self):
        from native_instances import Instances
        from native_world_npcs import WorldNpcs, npc_actor_id
        from native_yanwu import Yanwu
        from npc_terrain import TerrainBridge
        from static.yanwu.test_entry import populate_npc

        sent = []
        terrain = TerrainBridge(self.clock)
        terrain.bind(sent.append)
        self.c.npcs = WorldNpcs(self.c.role, terrain, lambda *args, **kwargs: None, clock=self.clock)
        self.c.npcs.scene_ready(11610)
        populate_npc(self.c.npcs, terrain, sent, fixture.ACTOR, map_id=11610, instance_id=2)
        self.rt.scene_loaded(11610)
        self.c.session_nonce = 'yanwu-mode-requests'
        self.c.instances = Instances(self.f.mall, self.c.role, self.c.travel, self.c.npcs,
                                    self.c.session_nonce, lambda *args, **kwargs: None)
        handler = Yanwu(self.c, lambda *args, **kwargs: None)
        inside = npc_actor_id(11610, 2)

        def action(npc, function, tick):
            body = struct.pack('>QiI', npc, function, 0)
            return struct.pack('>IIIIQI', 28 + len(body), 0x151a, 0, tick, fixture.ACTOR, 0x151a) + body

        before = copy.deepcopy(self.store.state)
        wrong = action(npc_actor_id(10012, 4998), 1011231900, 70)
        rejected = handler.handle_request(0x151a, wrong)
        self.assertEqual(opcode(rejected[0]), 0x1519)
        self.assertEqual(struct.unpack_from('>i', rejected[0], 12)[0], -1)
        self.assertEqual(self.store.state, before)
        for tick, function, template in ((71, 1011231900, 10112320),
                                         (72, 1011231901, 10112322),
                                         (73, 1011231902, 10112321)):
            with self.subTest(function=function):
                raw = action(inside, function, tick)
                with patch.object(self.rt, 'select_yanwu_mode', wraps=self.rt.select_yanwu_mode) as selected:
                    packets = handler.handle_request(0x151a, raw)
                    self.assertTrue(all(type(packet) is bytes for packet in packets))
                    self.assertEqual([opcode(packet) for packet in packets[:2]], [0x1519, 0xcef])
                    self.assertEqual(struct.unpack_from('>i', packets[0], 12)[0], 0)
                    self.assertEqual(self.rt.rows[0]['template_id'], template)
                    self.assertEqual(handler.handle_request(0x151a, raw), [])
                    self.assertEqual(selected.call_count, 1)
        raw = action(inside, 1011231900, 74)
        saved = self.store.path.read_bytes()
        with patch.object(self.store, '_commit', side_effect=OSError('test request save failure')):
            with self.assertRaises(OSError):
                handler.handle_request(0x151a, raw)
        self.assertEqual(self.store.path.read_bytes(), saved)
        retried = handler.handle_request(0x151a, raw)
        self.assertEqual(struct.unpack_from('>i', retried[0], 12)[0], 0)
        self.assertEqual(self.rt.rows[0]['template_id'], 10112320)

    def test_hit_commit_failure_does_not_change_hp_or_award_anything(self):
        self.spawn(1)
        before = self.store.state
        saved = self.store.path.read_bytes()
        boss = copy.deepcopy(self.rt.boss)
        with patch.object(self.store, '_commit', side_effect=OSError('test hit save failure')):
            with self.assertRaises(OSError):
                self.cast(62)
        self.assertIs(self.store.state, before)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.rt.boss, boss)


if __name__ == '__main__':
    unittest.main()
