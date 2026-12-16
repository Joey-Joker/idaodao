"""归玄势沉：实际命中结清后、受方安装前的霸体和来源生命周期。"""
import unittest
from unittest.mock import patch

from native_player_combat_control import _immune_lease, _lives, superarmor
from native_player_combat_skills import DAFA
from static.skill_semantics import test_player_combat_guixuan as guixuan
from static.skill_semantics import test_player_combat_session as session
from static.world_mobs.test_world_mob_runtime import request


class GuixuanKnockdownLifecycleTests(unittest.TestCase):
    def pending_hit(self):
        f = guixuan.GuixuanTests()
        self.addCleanup(f.doCleanups)
        f.prepare()
        x = f.x
        session.start_xiaoye(x)
        before = x.b.state()['hp'][0]
        raw = request(guixuan.ROOT, 1890, 0, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        for _ in range(30):
            x.now += .1
            for owner in (x.a, x.b):
                owner.call(owner.sample)
            x.a.pump()
            x.b.pump()
            x.a.pump()
            pending = x.b.call(lambda: dict(x.service.relations.guixuan_knockdowns.get(
                x.b.c.player_combat.lease.token, {})))
            if pending:
                break
        self.assertEqual(len(pending), 1, x.a.events[-12:])
        token, until = next(iter(pending.items()))
        job = x.service.transfers.jobs[token]
        self.assertEqual(job.status, 'settled')
        self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'])
        self.assertFalse(job.ack.value['target_facts']['target_control_immune'])
        self.assertLess(x.b.state()['hp'][0], before)
        self.assertNotIn('knockdown', self.live(x))
        return x, job, until

    def live(self, x):
        return x.b.call(lambda: {row['control']: row for _, row in
            _lives(x.b.e, x.b.e.state, x.b.e.scope, x.now)})

    def assert_drained(self, x):
        self.assertFalse(x.b.call(lambda: x.service.relations.guixuan_knockdowns.get(
            x.b.c.player_combat.lease.token)))

    def test_current_enemy_installs_original_hit_once(self):
        x, job, until = self.pending_hit()
        hp = x.b.state()['hp']
        x.b.pump()
        control = self.live(x)['knockdown']
        self.assertEqual(control['source_event'], job.request.token)
        self.assertEqual(control['until'], until)
        self.assert_drained(x)
        x.b.pump()
        self.assertEqual(self.live(x)['knockdown'], control)
        self.assertEqual(x.b.state()['hp'], hp)

    def test_source_disconnect_discards_pending_knockdown(self):
        x, job, until = self.pending_hit()
        hp = x.b.state()['hp']
        x.a.close()
        self.assertLess(x.now, until)
        x.b.pump()
        self.assertNotIn('knockdown', self.live(x))
        self.assert_drained(x)
        self.assertEqual(x.b.state()['hp'], hp)
        self.assertTrue(job.target_committed)

    def test_source_scene_change_discards_pending_knockdown(self):
        from native_travel_catalog import route
        x, job, until = self.pending_hit()
        hp = x.b.state()['hp']
        x.a.call(lambda: x.a.c.transfer_scene(route(39)['location'], prepare=False))
        self.assertLess(x.now, until)
        x.b.pump()
        self.assertNotIn('knockdown', self.live(x))
        self.assert_drained(x)
        self.assertEqual(x.b.state()['hp'], hp)
        self.assertTrue(job.target_committed)

    def test_expired_pending_knockdown_does_not_restart_duration(self):
        x, job, until = self.pending_hit()
        hp = x.b.state()['hp']
        x.now = until
        x.b.call(x.b.sample)
        x.b.pump()
        self.assertNotIn('knockdown', self.live(x))
        self.assert_drained(x)
        self.assertEqual(x.b.state()['hp'], hp)
        self.assertTrue(job.target_committed)

    def test_missing_sample_waits_then_uses_original_deadline(self):
        x, job, until = self.pending_hit()
        with patch.object(x.b.c.player_combat.host, '_sample', return_value=None):
            x.b.pump()
        pending = x.b.call(lambda: x.service.relations.guixuan_knockdowns[
            x.b.c.player_combat.lease.token])
        self.assertEqual(pending, {job.request.token: until})
        x.now += .1
        x.b.call(x.b.sample)
        x.b.pump()
        self.assertEqual(self.live(x)['knockdown']['until'], until)
        self.assert_drained(x)

    def test_real_counter_armor_discards_pending_knockdown(self):
        x, job, until = self.pending_hit()
        # 仅延后本条控制的消费，让真实上善反击先完成；命中与霸体仍走原入口。
        with patch('native_player_combat_zhenwu_area.poll_guixuan_knockdown', return_value=()):
            x.b.dispatch(request(18110001, 1891, 0, actor=x.b.e.actor, direction=0.))
            x.flush(2)
            x.a.dispatch(request(DAFA, 1892, x.b.e.actor, actor=x.a.e.actor, direction=0.))
            x.advance(.1)
            x.flush(7)
        self.assertTrue(x.b.call(lambda: superarmor(x.b.e, x.b.e.state, x.b.e.scope, x.now)))
        self.assertFalse(x.b.call(lambda: _immune_lease(x.b.e, x.b.e.state, x.b.e.scope, x.now)))
        armor = x.b.state()['entry']['buffs'][str(x.b.e.actor)]['1023']
        self.assertLess(x.now, min(until, armor['until']))
        hp = x.b.state()['hp']
        x.b.pump()
        self.assertNotIn('knockdown', self.live(x))
        self.assert_drained(x)
        self.assertEqual(x.b.state()['hp'], hp)
        self.assertTrue(job.target_committed)
        x.now = max(until, armor['until']) + .01
        x.b.call(x.b.sample)
        x.b.pump()
        self.assertFalse(x.b.call(lambda: superarmor(x.b.e, x.b.e.state, x.b.e.scope, x.now)))
        self.assertNotIn('knockdown', self.live(x))
        self.assert_drained(x)


if __name__ == '__main__':
    unittest.main()
