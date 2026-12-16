"""冲盈和光破军已命中后的范围击飞，允许原期限内恢复暂缺的可见性。"""
import unittest
from unittest.mock import patch

from native_player_combat_control import _lives
from static.skill_semantics import test_player_combat_session as session
from static.skill_semantics import test_zhenwu_heguang_pojun_player_control as control
from static.skill_semantics.player_chongying_20261117.test_player_chongying import arm_request


class HeguangControlLifecycleTests(unittest.TestCase):
    def prepare(self):
        f = control.HeguangPojunPlayerControlTests()
        self.addCleanup(f.doCleanups)
        f.setUp()
        x = f.x
        session.start_xiaoye(x)
        x.a.call(lambda: x.a.effect.powers.update({10: (3, 3)}))
        x.a.dispatch(arm_request(1199, 0, x.a.e.actor))
        x.advance(.2)
        with patch('native_player_combat_heguang_pojun_control.poll', return_value=()):
            x.cast(1200)
            x.flush(8)
        first, = f.jobs()
        self.assertTrue(first.target_committed and first.ack.accepted and first.ack.value['hit'])
        pending = self.pending(x)
        self.assertEqual(len(pending), 1)
        self.assertFalse(self.live(x))
        return x, next(iter(pending.values()))

    def pending(self, x):
        return x.b.call(lambda: dict(x.service.relations.heguang_pojun_controls.get(
            x.b.c.player_combat.lease.token, {})))

    def live(self, x):
        return x.b.call(lambda: {row['control']: row for _, row in
            _lives(x.b.e, x.b.e.state, x.b.e.scope, x.now)})

    def delivered(self, x, pulse):
        x.flush(3)
        live = self.live(x)
        self.assertIn('knockup', live)
        self.assertEqual(live['knockup']['source_event'], pulse.event)
        self.assertFalse(self.pending(x))
        hp = x.b.state()['hp']
        x.flush(3)
        self.assertEqual(self.live(x), live)
        self.assertEqual(x.b.state()['hp'], hp)

    def test_normal_pending_control_delivers_once(self):
        self.delivered(*self.prepare())

    def test_missing_receiver_sample_keeps_control_until_visibility_recovers(self):
        x, pulse = self.prepare()
        hp = x.b.state()['hp']
        with patch.object(x.b.c.world_mobs, '_sample', return_value=None):
            x.b.pump()
        self.assertEqual(self.pending(x), {pulse.event: pulse})
        self.assertFalse(self.live(x))
        x.b.call(x.b.sample)
        self.delivered(x, pulse)
        self.assertEqual(x.b.state()['hp'], hp)

    def test_missing_source_sample_keeps_control_until_visibility_recovers(self):
        x, pulse = self.prepare()
        with patch.object(x.a.c.world_mobs, '_sample', return_value=None):
            x.a.pump()
            x.b.pump()
        self.assertEqual(self.pending(x), {pulse.event: pulse})
        self.assertFalse(self.live(x))
        x.a.call(x.a.sample)
        self.delivered(x, pulse)

    def test_expired_control_is_not_replayed_after_samples_return(self):
        x, pulse = self.prepare()
        with patch.object(x.b.c.world_mobs, '_sample', return_value=None):
            x.b.pump()
            x.now = pulse.deadline + .01
            x.b.pump()
        x.b.call(x.b.sample)
        for _ in range(4):
            x.b.pump()
        self.assertFalse(self.pending(x))
        self.assertFalse(self.live(x))

    def test_source_disconnect_removes_pending_control(self):
        x, pulse = self.prepare()
        x.a.close()
        for _ in range(3):
            x.b.pump()
        self.assertFalse(self.pending(x))
        self.assertFalse(self.live(x))

    def test_source_scene_change_removes_pending_control(self):
        from native_travel_catalog import route
        x, pulse = self.prepare()
        x.a.call(lambda: x.a.c.transfer_scene(route(39)['location'], prepare=False))
        x.flush(3)
        self.assertFalse(self.pending(x))
        self.assertFalse(self.live(x))


if __name__ == '__main__':
    unittest.main()
