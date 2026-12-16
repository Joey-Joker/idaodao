"""交叠破军阵控制的真实断线、到期与霸体交付边界。"""
import unittest

from native_player_combat_control import _lives
from native_zhenwu_fusion import FIELD, POJUN
from static.skill_semantics import test_player_combat_zhenwu_fusion as fusion
from static.skill_semantics import test_zhenwu_pojun_control_overlap as overlap
from static.world_mobs.test_world_mob_runtime import request


class PojunControlLifecycleTests(unittest.TestCase):
    def prepare(self, **kwargs):
        f = overlap.PojunControlOverlapTests()
        self.addCleanup(f.doCleanups)
        return f.prepare_overlap(**kwargs)

    def pending(self, x):
        return x.a.call(lambda: tuple(x.service.relations.pojun_controls.get(
            x.a.c.player_combat.lease.token, {}).values()))

    def live(self, x):
        return x.a.call(lambda: {row['control']: row for _, row in
            _lives(x.a.e, x.a.e.state, x.a.e.scope, x.now)})

    def test_closing_finished_caster_keeps_other_field_suppression(self):
        x, second = self.prepare()
        self.assertEqual(len(self.pending(x)), 2)
        x.b.close()
        self.assertEqual([pulse.source.actor for pulse in self.pending(x)], [second.e.actor])
        for _ in range(4):
            x.a.pump()
            second.pump()
        live = self.live(x)
        self.assertNotIn('knockup', live)
        self.assertEqual(live['suppression']['source_actor'], second.e.actor)

    def test_closing_active_caster_keeps_other_field_knockup(self):
        x, second = self.prepare()
        self.assertEqual(len(self.pending(x)), 2)
        second.close()
        self.assertEqual([pulse.source.actor for pulse in self.pending(x)], [x.b.e.actor])
        x.flush(4)
        live = self.live(x)
        self.assertNotIn('suppression', live)
        self.assertEqual(live['knockup']['source_actor'], x.b.e.actor)

    def test_receiver_disconnect_removes_both_pending_controls(self):
        x, second = self.prepare()
        self.assertEqual(len(self.pending(x)), 2)
        token = x.a.c.player_combat.lease.token
        x.a.close()
        self.assertFalse(x.b.call(lambda: any(pulse.target.token == token
            for pending in x.service.relations.pojun_controls.values() for pulse in pending.values())))

    def test_expired_first_pulse_does_not_block_valid_finish_knockup(self):
        x, second = self.prepare(reverse=True)
        pulses = {pulse.control: pulse for pulse in self.pending(x)}
        x.now = pulses['suppression'].deadline + .01
        self.assertLess(x.now, pulses['knockup'].deadline)
        x.a.call(x.a.sample)
        for _ in range(4):
            x.a.pump()
        live = self.live(x)
        self.assertNotIn('suppression', live)
        self.assertEqual(live['knockup']['source_actor'], x.b.e.actor)
        self.assertFalse(self.pending(x))

    def test_expired_pending_controls_do_not_replay(self):
        x, second = self.prepare()
        x.now = max(pulse.deadline for pulse in self.pending(x)) + .01
        x.a.call(x.a.sample)
        for _ in range(4):
            x.a.pump()
        self.assertFalse(self.live(x))
        self.assertFalse(self.pending(x))

    def test_real_fusion_armor_discards_both_pending_controls(self):
        x, second = self.prepare(target_fusion=True)
        self.assertEqual(len(self.pending(x)), 2)
        x.flush(4, extra=(second,))
        self.assertIn(FIELD, x.a.state()['entry']['career_semantics']['0']['statuses'])
        self.assertFalse(self.live(x))
        self.assertFalse(self.pending(x))
        x.now = x.a.state()['entry']['career_semantics']['0']['statuses'][FIELD]['until'] + .01
        x.a.call(x.a.sample)
        for _ in range(4):
            x.a.pump()
        self.assertFalse(self.live(x))

    def test_duel_scene_change_removes_queued_finish(self):
        from native_travel_catalog import route
        f = fusion.ZhenwuFusionPlayerTests()
        self.addCleanup(f.doCleanups)
        x = f.merge(14)
        x.b.dispatch(request(POJUN, 1853, 0, actor=x.b.e.actor, direction=0.))
        x.advance(.31)
        x.flush(4)
        end = x.b.state()['entry']['career_semantics']['0']['statuses'][FIELD]['until']
        x.advance(end - x.now - .1)
        x.flush(4)
        x.now = end + .01
        for owner in (x.a, x.b):
            owner.call(owner.sample)
        for _ in range(4):
            x.b.pump()
        self.assertTrue(any(pulse.control == 'knockup' for pulse in self.pending(x)))
        x.b.call(lambda: x.b.c.transfer_scene(route(39)['location'], prepare=False))
        self.assertFalse(self.pending(x))
        x.a.pump()
        self.assertFalse(x.service.relations.duels)
        self.assertNotIn('knockup', self.live(x))


if __name__ == '__main__':
    unittest.main()
