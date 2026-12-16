"""燕回后撤的原定身和单一出招限制，按后撤成功记录计时。"""
import unittest
from unittest.mock import patch

from native_buff_protocol import build_buff_add, build_buff_remove
from native_common_skills import quote_skill_out
from native_skill_cooldowns import binding
from native_taibai_mechanics import YANHUI
from static.skill_semantics import test_taibai_current_description as private
from static.skill_semantics import test_taibai_yanhui_evade as duel
from static.skill_semantics import test_taibai_self_cast as shared
from static.skill_semantics import test_shendao_cloud_body as terrain


def markers(state, actor):
    return {int(k): v for k, v in state['buffs'].get(str(actor), {}).items() if k in ('1002', '161300')}


def added(actor, buff, row):
    return build_buff_add(actor, buff, actor, row['serial'], 900 if buff == 1002 else 200,
                          statuses=((12, 1),) if buff == 1002 else ())


class RetreatTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        private.CurrentDescriptionTests.setUpClass()

    def prepare(self, groups):
        g = private.CurrentDescriptionTests()
        self.addCleanup(g.doCleanups)
        f, e = g.ready(groups, sword=5)
        paid = g.cast(f, e, YANHUI, 8770)
        self.assertFalse(markers(e.state, e.actor))
        self.assertTrue(f.f.terrain.calls)
        f.clock.advance(.55)
        terrain.ShendaoCloudBodyTests.ground(g, f)
        raw = f.skills.poll_replies()
        self.assertFalse(markers(e.state, e.actor))
        return f, e, paid, raw

    def check_start(self, f, e, paid, sent):
        self.assertTrue(e.state['status']['career_motion_issued']['motion_issued'])
        rows = markers(e.state, e.actor)
        self.assertEqual(set(rows), {1002, 161300})
        for buff, row in rows.items():
            self.assertEqual((row['source'], row['career_effect_source']), (e.actor, YANHUI))
            self.assertAlmostEqual(row['until']-f.clock(), .9 if buff == 1002 else .2)
            packet = added(e.actor, buff, row)
            self.assertNotIn(packet, paid)
            self.assertEqual(sent.count(packet), 1)
        return rows

    def test_retreat_actor_states_all_forms_begin_at_recorded_motion(self):
        for groups, sword, cd in (((), 0, 28), ((16112100,), 2, 28), ((16112200,), 0, 28), ((16112300,), 0, 8)):
            with self.subTest(groups=groups):
                f, e, paid, raw = self.prepare(groups)
                rows = self.check_start(f, e, paid, f.r.accepted(raw))
                self.assertEqual(f.effect.powers[9], (sword, 5))
                self.assertAlmostEqual(f.r.cooldowns[binding(YANHUI)['cd_id']], 100+cd)
                replay = f.r.accepted(raw)
                self.assertEqual(markers(e.state, e.actor), rows)
                for buff, row in rows.items():
                    self.assertNotIn(added(e.actor, buff, row), replay)
                self.doCleanups()

    def test_retreat_actor_only_blocks_original_jump_event_before_200ms(self):
        f, e, paid, raw = self.prepare(())
        rows = self.check_start(f, e, paid, f.r.accepted(raw))
        f.clock.now = rows[161300]['until']-.001
        context = dict(scope=e.scope, now=f.clock())
        self.assertFalse(e.handles(1101010))
        with self.assertRaisesRegex(ValueError, 'original_owned_Buff_SkillOut_blocked'):
            quote_skill_out(e, 1101010, context)
        for skill in (1105013, 1105002, YANHUI):
            self.assertIsNotNone(quote_skill_out(e, skill, context))
        f.clock.now = rows[161300]['until']
        self.assertIsNotNone(quote_skill_out(e, 1101010, dict(scope=e.scope, now=f.clock())))
        for buff in (161300, 1002):
            f.clock.now = rows[buff]['until']
            sent = f.r.accepted(f.skills.poll_replies())
            self.assertEqual(sent.count(build_buff_remove(e.actor, buff, rows[buff]['serial'])), 1)
            self.assertEqual(set(markers(e.state, e.actor)), {1002} if buff == 161300 else set())

    def test_retreat_actor_failed_record_then_slow_retry_grants_once(self):
        f, e, paid, raw = self.prepare((16112100,))
        with patch.object(f.store, '_commit', side_effect=OSError('暂缓后撤阶段记录')) as fail:
            self.assertEqual(f.r.accepted(raw), [])
        self.assertEqual(fail.call_count, 1)
        self.assertFalse(markers(e.state, e.actor))
        self.assertEqual(f.effect.powers[9], (2, 5))
        f.clock.advance(.31)
        retry = f.skills.poll_replies()
        original = f.store._commit

        def slow(draft):
            f.clock.advance(1.3)
            original(draft)

        with patch.object(f.store, '_commit', side_effect=slow) as save:
            sent = f.r.accepted(retry)
        self.assertEqual(save.call_count, 1)
        rows = self.check_start(f, e, paid, sent)
        self.assertEqual(f.effect.powers[9], (2, 5))
        self.assertEqual(f.r.cooldowns[binding(YANHUI)['cd_id']], 128)
        f.r.accepted(retry)
        self.assertEqual(markers(e.state, e.actor), rows)


class RetreatConnectedTests(unittest.TestCase):
    def test_retreat_actor_wuqu_airborne_evade_survives_both_expirations(self):
        g = duel.YanhuiEvadeTests()
        self.addCleanup(g.doCleanups)
        g.setUp()
        raw = g.retreat(flow=8771)
        x, b = g.x, g.x.b
        rows = markers(b.state()['entry'], b.e.actor)
        self.assertEqual(set(rows), {1002, 161300})
        self.assertAlmostEqual(rows[1002]['until']-rows[161300]['until'], .7)
        b.dispatch(raw)
        x.flush(2)
        self.assertEqual(markers(b.state()['entry'], b.e.actor), rows)
        x.advance(1.1)
        self.assertFalse(markers(b.state()['entry'], b.e.actor))
        self.assertIsNotNone(g.marker())
        self.assertFalse(g.attack(8772)['hits'][0]['hit'])

    def test_retreat_actor_shared_stale_selection_only_marks_caster(self):
        g = shared.SharedSelfCastTests()
        self.addCleanup(g.doCleanups)
        g.setUp()
        g.place(other_layer=False)
        raw = g.cast(YANHUI, target=g.actor+123456, flow=8773)
        g.advance(.1)
        g.flush(3)
        state = g.b.dungeon_state()['entry']
        self.assertTrue(state['status']['career_motion_issued']['motion_issued'])
        rows = markers(state, g.b.e.actor)
        self.assertEqual(set(rows), {1002, 161300})
        self.assertFalse(markers(state, g.actor))
        self.assertFalse(markers(g.a.dungeon_state()['entry'], g.a.e.actor))
        g.record(g.b, g.b.dispatch(raw))
        g.flush(3)
        for buff, row in rows.items():
            self.assertEqual(g.sent[g.b.e.actor].count(added(g.b.e.actor, buff, row)), 1)

    def pending_approach(self, moved):
        from native_career_motion_bridge import ATTR
        g = duel.YanhuiEvadeTests()
        self.addCleanup(g.doCleanups)
        g.setUp()
        g.retreat(airborne=False, flow=8774)
        x = g.x
        rows = markers(x.b.state()['entry'], x.b.e.actor)
        before = x.b.state()['hp']
        raw = x.cast(8775)
        x.flush()
        bridge = x.a.call(lambda: getattr(x.a.e, ATTR))
        job, = x.a.call(lambda: list(bridge.service.jobs.values()))
        self.assertEqual(job.authority.root, 18105001)
        self.assertEqual(job.target.actor, x.b.e.actor)
        self.assertLess(x.now, rows[161300]['until'])
        x.now = rows[161300]['until'] + .01
        if moved:
            x.b.x += 100
        x.a.call(x.a.sample)
        x.b.call(x.b.sample)
        x.b.pump()
        x.b.pump()
        self.assertEqual(set(markers(x.b.state()['entry'], x.b.e.actor)), {1002})
        x.ground()
        x.flush(2)
        return x, bridge, raw, before

    def test_retreat_actor_expired_jump_allows_same_position_approach_once(self):
        x, bridge, raw, before = self.pending_approach(False)
        hit, = x.settle(8775).ack.value['plan']['hits']
        self.assertFalse(hit['hit'])
        self.assertEqual(x.b.state()['hp'], before)
        self.assertFalse(bridge.failures)
        count = len(x.service.transfers.jobs)
        x.a.dispatch(raw)
        x.flush(2)
        self.assertEqual(len(x.service.transfers.jobs), count)

    def test_retreat_actor_expired_jump_cannot_reuse_old_endpoint(self):
        x, bridge, _, before = self.pending_approach(True)
        self.assertIn('目标连接、资源或落点改变', bridge.failures[-1]['error'])
        self.assertFalse(x.service.transfers.jobs)
        self.assertEqual(x.b.state()['hp'], before)
