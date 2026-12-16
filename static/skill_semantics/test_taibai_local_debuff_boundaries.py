"""太白减益在慢保存、第二次命中、重放及实际消费路径的边界。"""
import copy
import unittest
from unittest.mock import patch

import native_taibai_mechanics as tb
from native_career_target_conditions import npc_speed, restrictions
from native_dungeon_damage import player_from_profile
from native_taibai_player_poxue import tag as defense_tag
from native_taibai_player_poxue_effects import tag as condition_tag
from static.skill_semantics import audit_description_forms as audit
from static.skill_semantics.test_taibai_local_debuff_lifetime import (
    LocalTaibaiDebuffLifetimeTests, PlayerTaibaiDebuffLifetimeTests)
from static.skill_semantics.test_taibai_poxue_walk import PrivatePoxueWalkTests
from static.skill_semantics import test_taibai_current_area as public


class LocalDebuffBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        LocalTaibaiDebuffLifetimeTests.setUpClass()

    def delayed_hit(self, root, delay=.8):
        h = LocalTaibaiDebuffLifetimeTests()
        self.addCleanup(h.doCleanups)
        return h, *h.delayed_hit(root, delay)

    def test_poxue_new_lifetime_controls_real_walk_until_exact_expiry(self):
        h, f, r, e, lease, _ = self.delayed_hit(tb.POXUE)
        actor = r.boss['actor']
        f.clock.advance(lease['until'] - f.clock() - .3)
        self.assertEqual(npc_speed(r, e, actor, 300), 210)
        self.assertTrue(restrictions(e, actor)['deny_qinggong'])
        walker = PrivatePoxueWalkTests()
        walker.walk(f, e, answer=True)
        self.assertIsNotNone(r.boss['step'])
        self.assertLessEqual(r.boss['step']['end_at'], lease['until'])
        f.clock.advance(lease['until'] - f.clock())
        self.assertEqual(npc_speed(r, e, actor, 300), 300)
        self.assertFalse(restrictions(e, actor)['deny_control_output'])

    def test_rain_late_actual_npc_attack_uses_reduced_accuracy_then_expires(self):
        h, f, r, e, lease, base = self.delayed_hit(tb.YULUO)
        f.clock.advance(lease['until'] - f.clock() - .3)
        rates = []
        original = r._npc

        def record(*args, **kwargs):
            result = original(*args, **kwargs)
            rates.append(result.stats.hit_rate)
            return result

        hp = r.store.state.powers[0][0]
        with patch.object(r, '_npc', side_effect=record):
            r.rng.seed(1)
            r._attack(f.f.terrain.point)
        self.assertTrue(rates)
        self.assertTrue(all(abs(rate - (base - .15)) < 1e-7 for rate in rates))
        self.assertLess(r.store.state.powers[0][0], hp)
        f.clock.advance(lease['until'] - f.clock())
        self.assertEqual(r._npc().stats.hit_rate, base)

    def test_npc_failed_save_and_replay_do_not_install_or_extend_debuff(self):
        for root, seconds in ((tb.POXUE, 3), (tb.YULUO, 4)):
            with self.subTest(root=root):
                h = LocalTaibaiDebuffLifetimeTests()
                self.addCleanup(h.doCleanups)
                f, r, e = h.ready()
                audit.route(f, root, 6690)
                self.assertTrue(e.last_result['accepted'])
                raw = f.skills.poll_replies()
                before = copy.deepcopy((r.boss, e.state))
                disk = f.store.path.read_bytes()
                with patch.object(f.store, '_commit', side_effect=OSError('太白减益保存失败')) as write:
                    self.assertEqual(r.accepted(raw), [])
                    write.assert_called_once()
                self.assertEqual((r.boss, e.state), before)
                self.assertEqual(f.store.path.read_bytes(), disk)
                exceptions = [v for k, v in f.events if k == 'career_description_phase_exception']
                self.assertEqual(len(exceptions), 1)
                self.assertTrue(exceptions[0]['retry'] and exceptions[0]['store_unchanged'])
                f.clock.advance(.8)
                hp = r.boss['hp'][0]
                committed = []
                commit = f.store._commit

                def record(draft):
                    commit(draft)
                    if draft.travel['instance']['hp'][str(r.boss['actor'])][0] < hp:
                        committed.append(f.clock())

                with patch.object(f.store, '_commit', side_effect=record):
                    for _ in range(800):
                        h.step(f)
                        if not e.pending and not f.skills.pending:
                            break
                self.assertFalse(e.pending or f.skills.pending)
                self.assertEqual([v for k, v in f.events if k == 'career_description_phase_exception'], exceptions)
                self.assertEqual(len(committed), 1)
                ledger = 'career_target_conditions' if root == tb.POXUE else 'career_effect_leases'
                lease, = e.state['status'][ledger].values()
                self.assertAlmostEqual(lease['until'], committed[0] + seconds)
                before = copy.deepcopy((r.boss, e.state))
                f.clock.advance(.2)
                self.assertEqual(r.accepted(raw), [])
                self.assertEqual((r.boss, e.state), before)
                self.doCleanups()


class PlayerDebuffBoundaryTests(unittest.TestCase):
    def delayed_hit(self, root, delay=.8, **kwargs):
        h = PlayerTaibaiDebuffLifetimeTests()
        self.addCleanup(h.doCleanups)
        return h.delayed_hit(root, delay, **kwargs)

    def test_poxue_slow_packet_and_lightness_denial_last_full_three_seconds(self):
        from native_career_speed_owner import decode, _baseline
        from static.movement.test_native_jump_cleanup import frame
        from skill_support import build_cast_failure

        h, x, raw, at, leases = self.delayed_hit(tb.POXUE, 3.5)
        actor = x.b.e.actor
        baseline = x.b.call(lambda: decode(_baseline(x.b.e._career_cast_owner, x.b.e, x.b.e.scope)))
        packets = [decode(p) for p in x.sent[actor]
                   if len(p) == 32 and p[4:8] == b'\0\0\x0d\xa3' and p[22] == 11]
        self.assertEqual(packets[-1]['walk'], round(baseline['walk'] * .7))
        until = leases[condition_tag(actor)]['until']
        x.advance(until - x.now - .3)
        x.a.dispatch(raw)
        x.flush(2)
        self.assertEqual(x.b.state()['entry']['status']['career_effect_leases'][condition_tag(actor)]['until'], until)
        self.assertIn(build_cast_failure(1105013, 6691), x.b.dispatch(frame(1105013, actor, 6691)))
        x.advance(until - x.now + .01)
        x.flush(2)
        packets = [decode(p) for p in x.sent[actor]
                   if len(p) == 32 and p[4:8] == b'\0\0\x0d\xa3' and p[22] == 11]
        self.assertEqual(packets[-1]['walk'], baseline['walk'])
        x.b.dispatch(frame(1105013, actor, 6692))
        result = x.b.call(lambda: x.b.e.last_result)
        self.assertEqual((result['accepted'], result['spell'], result['flow']), (True, 1105013, 6692))
        self.assertIn(defense_tag(actor), x.b.state()['entry']['status']['career_effect_leases'])

    def test_empowered_poxue_defense_starts_at_commit_without_ordinary_slow(self):
        h, x, raw, at, leases = self.delayed_hit(tb.POXUE, .8, empowered=True)
        self.assertNotIn(condition_tag(x.b.e.actor), leases)
        self.assertEqual(leases[defense_tag(x.b.e.actor)]['until'], at + 15)
        self.assertEqual(x.b.state()['entry']['status']['career_controls'][str(x.b.e.actor)]['until'], at + 4)

    def test_poxue_save_longer_than_defense_keeps_fifteen_seconds(self):
        self.delayed_hit(tb.POXUE, 15.5)

    def test_poxue_defense_is_still_active_after_old_expiry_and_replay_then_expires(self):
        h, x, raw, at, leases = self.delayed_hit(tb.POXUE)
        tag = defense_tag(x.b.e.actor)
        until = leases[tag]['until']
        base = player_from_profile(x.b.e.profile, x.b.e.actor)
        x.advance(until - x.now - .3)
        x.a.dispatch(raw)
        x.flush(2)
        self.assertEqual(x.b.state()['entry']['status']['career_effect_leases'][tag]['until'], until)
        self.assertAlmostEqual(x.b.call(lambda: x.b.e.modify_combatant(base)).stats.external_defense,
                               base.stats.external_defense * .9)
        x.advance(until - x.now + .01)
        self.assertEqual(x.b.call(lambda: x.b.e.modify_combatant(base)).stats.external_defense,
                         base.stats.external_defense)

    def test_rain_late_player_attack_uses_new_lifetime_then_expires(self):
        import native_player_combat_damage as damage
        from native_player_combat_skills import HEGUANG
        from static.world_mobs.test_world_mob_runtime import request

        h, x, raw, at, leases = self.delayed_hit(tb.YULUO)
        base = player_from_profile(x.b.e.profile, x.b.e.actor).stats.hit_rate
        until = h.lease(x.b)['until']
        x.advance(until - x.now - 1)
        x.flush(2)
        seen = []
        original = damage.quote

        def capture(relation, target, skill, caster, defender, **kwargs):
            if relation.source.actor == x.b.e.actor:
                seen.append((caster.stats.hit_rate, x.now))
            return original(relation, target, skill, caster, defender, **kwargs)

        with patch.object(damage, 'quote', side_effect=capture):
            x.b.dispatch(request(HEGUANG, 6693, x.a.e.actor, actor=x.b.e.actor, direction=3.14159265))
            x.advance(.9)
            x.flush(5)
        self.assertTrue(seen)
        for rate, now in seen:
            self.assertAlmostEqual(rate, base - .15)
            self.assertGreater(now, until - .8)
            self.assertLess(now, until)
        self.assertTrue(any(j.target_committed and j.ack.accepted for j in x.service.transfers.jobs.values()
                            if j.request.source.actor == x.b.e.actor))
        x.a.dispatch(raw)
        x.flush(2)
        self.assertEqual(h.lease(x.b)['until'], until)
        x.advance(until - x.now + .01)
        self.assertEqual(x.b.call(lambda: x.b.e.modify_combatant(
            player_from_profile(x.b.e.profile, x.b.e.actor))).stats.hit_rate, base)

    def test_rain_second_hit_refreshes_from_second_commit_without_stacking(self):
        h, x, _, at, _ = self.delayed_hit(tb.YULUO)
        first = copy.deepcopy(h.lease(x.b))
        hp = x.b.state()['hp'][0]
        committed = []
        commit = x.b.store._commit

        def slow(draft):
            if draft.powers[0][0] < hp and not committed:
                x.now += .8
                commit(draft)
                committed.append(x.now)
            else:
                commit(draft)

        with patch.object(x.b.store, '_commit', side_effect=slow):
            raw = h.settle(6694)
        self.assertEqual(len(committed), 1)
        second = h.lease(x.b)
        self.assertAlmostEqual(second['until'], committed[0] + 4)
        self.assertGreater(second['until'], first['until'])
        base = player_from_profile(x.b.e.profile, x.b.e.actor)
        self.assertAlmostEqual(x.b.call(lambda: x.b.e.modify_combatant(base)).stats.hit_rate, base.stats.hit_rate - .15)
        x.a.dispatch(raw)
        x.advance(.2)
        x.flush(2)
        self.assertEqual(h.lease(x.b), second)


class PublicDebuffLifetimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        public.CurrentAreaTests.setUpClass()

    def test_public_rain_two_targets_get_full_duration_from_one_save(self):
        h = public.CurrentAreaTests()
        self.addCleanup(h.doCleanups)
        f, w, e, _ = h.ready()
        h.cast(f, w, e, tb.YULUO, 6695)
        raw, _, _ = h.issued(f, w, e)
        commit = w.store._commit
        committed = []

        def slow(draft):
            f.f.clock.now += .8
            commit(draft)
            committed.append(f.f.clock.now)

        with patch.object(w.store, '_commit', side_effect=slow):
            w.accepted(raw)
        self.assertEqual(len(committed), 1)
        self.assertEqual(len(h.hits(f, tb.YULUO)), 2)
        for actor in w.state['mobs']:
            lease = e.state['status']['career_effect_leases'][f'{actor}:{tb.YULUO}:longzhu.hit_rate']
            self.assertAlmostEqual(lease['until'], committed[0] + 4)
        before = copy.deepcopy((e.state, w.state))
        f.f.clock.now += .2
        self.assertEqual(w.accepted(raw), [])
        self.assertEqual((e.state, w.state), before)

    def test_public_poxue_conditions_keep_full_duration_and_expire(self):
        h = public.CurrentAreaTests()
        self.addCleanup(h.doCleanups)
        f, w, e, _ = h.ready()
        raw = h.request(f, w, e, tb.POXUE, 6696)
        self.assertFalse(h.hits(f, tb.POXUE))
        commit = w.store._commit
        committed = []

        def slow(draft):
            f.f.clock.now += .8
            commit(draft)
            committed.append(f.f.clock.now)

        with patch.object(w.store, '_commit', side_effect=slow):
            w.accepted(raw)
        self.assertEqual(len(committed), 1)
        self.assertEqual(len(h.hits(f, tb.POXUE)), 1)
        lease, = e.state['status']['career_target_conditions'].values()
        self.assertAlmostEqual(lease['until'], committed[0] + 3)
        f.f.clock.now = lease['until'] - .2
        self.assertEqual(npc_speed(w, e, lease['target'], 300), 210)
        self.assertTrue(restrictions(e, lease['target'])['deny_control_output'])
        f.f.clock.now = lease['until']
        self.assertEqual(npc_speed(w, e, lease['target'], 300), 300)
        self.assertFalse(restrictions(e, lease['target'])['deny_qinggong'])


if __name__ == '__main__':
    unittest.main()
