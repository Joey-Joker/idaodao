"""技能连按与打断回归；仅使用隔离 Store 和原始 typed172 路径。"""
import copy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))
from static.combat import audit_normal_skill_routes as private
from static.combat import test_entry_world as public
import native_career_cast_bridge as bridge


class ReleaseInteractionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        private.fixture.RuntimeTests.setUpClass()
        cls.profiles = private.load_profiles(130)

    def case(self, career=5):
        profile = copy.deepcopy(self.profiles[career])
        profile['_description_semantics_enabled'] = True
        case = private.RouteCase(profile)
        self.addCleanup(case.close)
        position = case.f.terrain.point
        case.r.boss['physical'] = (position[0] + 100, *position[1:])
        return case

    def consume_basic(self, case):
        e = case.skills.entry_skills
        for _ in range(8):
            case.clock.now = max(case.clock(), e.pending['next_at']) + .00001
            issued = case.skills.poll_replies()
            case.r.accepted(issued)
            if any(p['kind'] == 'default' and p.get('done') for p in e.issued.values()):
                return issued
        self.fail('原始普攻阶段未被消费')

    def test_busy_repeats_skip_description_work_and_preserve_paid_cast(self):
        c = self.case()
        e = c.skills.entry_skills
        c.route(17100001, 1)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        pending = e.pending
        before = copy.deepcopy((e.state, e.issued, e.serial, e.generation,
                                c.store.state, c.r.rng.getstate(), c.effect.powers,
                                c.r.cooldowns, c.movement.position))
        disk = c.store.path.read_bytes()
        with patch.object(bridge, 'augment', wraps=bridge.augment) as facts:
            for flow in range(2, 12):
                c.route(17100001, flow)
                self.assertEqual(e.last_result['reason'], 'offline_action_hold')
            self.assertEqual(facts.call_count, 0, '忙状态输入不应重建描述与费用草稿')
        self.assertIs(e.pending, pending)
        self.assertEqual((e.state, e.issued, e.serial, e.generation, c.store.state,
                          c.r.rng.getstate(), c.effect.powers, c.r.cooldowns,
                          c.movement.position), before)
        self.assertEqual(c.store.path.read_bytes(), disk)
        self.consume_basic(c)
        self.assertEqual(len([v for k, v in c.events if k == 'dungeon_player_hit']), 1)

    def test_issued_unconsumed_basic_cannot_be_replaced_even_after_hold(self):
        c = self.case()
        e = c.skills.entry_skills
        c.route(17100001, 20)
        issued = c.skills.poll_replies()
        self.assertTrue(issued)
        pending = e.pending
        c.clock.now = pending['next_at'] + .00001
        with patch.object(bridge, 'augment', wraps=bridge.augment) as facts:
            c.route(17100001, 21)
            self.assertEqual(e.last_result['reason'], 'offline_action_hold')
            self.assertEqual(facts.call_count, 0)
        self.assertIs(e.pending, pending)
        c.r.accepted(issued)
        self.assertEqual(len([v for k, v in c.events if k == 'dungeon_player_hit']), 1)
        c.route(17100001, 22)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        self.assertEqual(e.pending['plan']['stages'][0]['skill'], 17100201)

    def test_consumed_basic_continues_inside_fallback_hold_and_deduplicates_hit(self):
        c = self.case()
        e = c.skills.entry_skills
        c.route(17100001, 30)
        old = self.consume_basic(c)
        self.assertLess(c.clock(), e.pending['next_at'])
        c.route(17100001, 31)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        self.assertEqual(e.pending['plan']['stages'][0]['skill'], 17100201)
        c.r.accepted(old)
        self.consume_basic(c)
        hits = [v for k, v in c.events if k == 'dungeon_player_hit']
        self.assertEqual([v['resolved'] for v in hits], [17100101, 17100201])

    def test_interrupt_revokes_issued_basic_and_new_input_restarts_first_segment(self):
        c = self.case()
        e = c.skills.entry_skills
        c.route(17100001, 40)
        old = c.skills.poll_replies()
        self.assertTrue(old)
        hp = c.r.boss['hp']
        e.cancel('release_regression_interrupt')
        c.route(17100001, 41)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        self.assertEqual(e.pending['plan']['stages'][0]['skill'], 17100101)
        c.r.accepted(old)
        self.assertEqual(c.r.boss['hp'], hp)
        self.consume_basic(c)
        self.assertEqual(len([v for k, v in c.events if k == 'dungeon_player_hit']), 1)

    def test_failed_payment_keeps_consumed_basic_cursor_retryable(self):
        c = self.case()
        e = c.skills.entry_skills
        c.route(17100001, 50)
        self.consume_basic(c)
        pending = e.pending
        before = copy.deepcopy((e.state, e.generation, e.serial, c.store.state,
                                c.r.rng.getstate(), c.r.cooldowns))
        disk = c.store.path.read_bytes()
        with patch.object(c.store, '_commit', side_effect=OSError('isolated payment failure')):
            c.route(17100001, 51)
        self.assertFalse(e.last_result['accepted'])
        self.assertIs(e.pending, pending)
        self.assertEqual((e.state, e.generation, e.serial, c.store.state,
                          c.r.rng.getstate(), c.r.cooldowns), before)
        self.assertEqual(c.store.path.read_bytes(), disk)
        c.route(17100001, 52)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        self.assertEqual(e.pending['plan']['stages'][0]['skill'], 17100201)

    def test_public_busy_repeats_skip_description_work(self):
        public.WorldEntryTests.setUpClass()
        f = public.WorldEntryTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        e = f.skills.entry_skills
        e.profile['_description_semantics_enabled'] = True
        e._refresh_resources()
        f.route(17100001, 60)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        pending = e.pending
        with patch.object(bridge, 'augment', wraps=bridge.augment) as facts:
            f.route(17100001, 61)
            self.assertEqual(e.last_result['reason'], 'offline_action_hold')
            self.assertEqual(facts.call_count, 0)
        self.assertIs(e.pending, pending)

    def test_roll_repeat_is_never_held(self):
        from native_offline_learning import decorate_profile
        for spell in (1107001, 1107005, 1107006, 1107007, 1107008):
            with self.subTest(spell=spell):
                case = private.RouteCase(decorate_profile(copy.deepcopy(self.profiles[5])))
                self.addCleanup(case.close)
                case.f.terrain.wire_z = 500
                sample = case.f.terrain.player_sample
                case.f.terrain.player_sample = (lambda base: lambda *a: dict(base(*a), z_factor=2))(sample)
                e = case.skills.entry_skills
                case.route(spell, 300)
                self.assertTrue(e.last_result.get('accepted'), e.last_result)
                # 同一翻滚紧随其后仍可受理，不再抛 offline_action_hold。
                bridge.check_release_hold(e, case.r, spell)

    def test_qinggong_roots_are_never_held(self):
        for spell in (1101700, 1101800, 1103200, 1106001):
            with self.subTest(spell=spell):
                c = self.case(5)
                e = c.skills.entry_skills
                e.pending = dict(plan=dict(spell=spell, stages=[], flow=1), index=0, mode='open',
                                 next_at=c.clock() + 5, valid=True)
                bridge.check_release_hold(e, c.r, spell)

    def test_shenwei_authored_recast_still_accepts_next_stage(self):
        c = self.case(2)
        e = c.skills.entry_skills
        c.route(15301001, 70)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        cooldowns = dict(c.r.cooldowns)
        c.clock.advance(.1)
        c.route(15301001, 71)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        self.assertEqual(e.pending['plan']['stages'][0]['skill'], e.row(15301001)['subSkills']['values'][1])
        self.assertEqual(c.r.cooldowns, cooldowns)

    def test_tangmen_unissued_repeat_keeps_first_paid_attack(self):
        c = self.case(4)
        e = c.skills.entry_skills
        c.route(14119001, 80)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        pending = e.pending
        c.route(14119001, 81)
        self.assertEqual(e.last_result['reason'], 'offline_action_hold')
        self.assertIs(e.pending, pending)
        c.r.accepted(c.skills.poll_replies())
        hits = [v for k, v in c.events if k == 'dungeon_player_hit']
        self.assertEqual(len(hits), 1)
        self.assertTrue(any(p.get('done') and p['flow'] == 80 for p in e.issued.values()))

    def test_tangmen_release_uses_consumed_phase_instead_of_elapsed_fallback(self):
        c = self.case(4)
        e = c.skills.entry_skills
        c.route(14119001, 90)
        issued = c.skills.poll_replies()
        self.assertTrue(issued)
        with self.assertRaisesRegex(ValueError, 'offline_action_hold'):
            bridge.check_release_hold(e, c.r, 14119001)
        c.r.accepted(issued)
        self.assertLess(c.clock(), e.pending['next_at'])
        bridge.check_release_hold(e, c.r, 14119001)
        phase = next(p for p in e.issued.values() if p['kind'] == 'default')
        phase['valid'] = False
        with self.assertRaisesRegex(ValueError, 'offline_action_hold'):
            bridge.check_release_hold(e, c.r, 14119001)

    def test_actual_private_authority_accepts_consumed_tangmen_repeat(self):
        c = self.case(4)
        e = c.skills.entry_skills
        c.route(14119001, 100)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        c.r.accepted(c.skills.poll_replies())
        self.assertLess(c.clock(), e.pending['next_at'])
        c.route(14119001, 101)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        c.r.accepted(c.skills.poll_replies())
        self.assertEqual(len([v for k, v in c.events if k == 'dungeon_player_hit']), 2)

    def test_actual_public_authority_accepts_consumed_tangmen_repeat(self):
        from native_entry_world import authority
        from native_gameplay import Skills
        from native_item_effects import ItemEffects
        public.WorldEntryTests.setUpClass()
        f = public.WorldEntryTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        f.c.npcs.scene = '4' * 32
        f.f.spawn()
        profile = copy.deepcopy(self.profiles[4])
        profile['_description_semantics_enabled'] = True
        f.c.profile = profile
        powers = {i: (v, v) for i, v in enumerate(profile['powers']) if v > 0 or i in (0, 1, 4)}
        powers.update(f.f.store.state.powers)
        effect = ItemEffects(f.w.mall.actor, powers, clock=f.f.clock)
        f.c.active[1].bag.effect_handler = effect
        skills = Skills(CORE / 'player_speed_candidate.dat',
                        lambda event, **values: f.events.append((event, values)),
                        profile=profile, actor=f.w.mall.actor, clock=f.f.clock,
                        movement=f.skills.movement)
        skills.skillbar.root = Path(f.f.tmp.name)
        skills.skillbar.path = Path(f.f.tmp.name) / 'release.skillbar.json'
        skills.bind_power_effect(effect)
        f.skills = f.c.active[0] = skills
        e = skills.entry_skills
        e.bind_authority(lambda action, proposal: authority(f.w, action, proposal))
        sample = f.w._sample()
        x, y, z = sample['physical_position']
        layer = sample['position'][3]
        for index, mob in enumerate(f.w.state['mobs'].values()):
            mob['hp'] = f.w.entries[mob['point_id']]['hp'] = (700000, 700000)
            mob['original_definition'] = copy.deepcopy(mob['original_definition'])
            mob['original_definition']['attributes']['nMAX_HP'] = 700000
            mob['physical_position'] = (x + 100, y + index * 50, z, layer)
            mob['wire_position'] = (x + 100, y + index * 50, z / 2, layer)
        f.route(14119001, 110)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        f.w.accepted(skills.poll_replies())
        self.assertLess(f.f.clock(), e.pending['next_at'])
        count = len([v for k, v in f.events if k == 'world_mob_hit'])
        self.assertGreater(count, 0)
        f.route(14119001, 111)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        f.w.accepted(skills.poll_replies())
        self.assertEqual(len([v for k, v in f.events if k == 'world_mob_hit']), 2 * count)


if __name__ == '__main__':
    unittest.main()
