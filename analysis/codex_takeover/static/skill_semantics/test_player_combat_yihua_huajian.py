"""花间酌原输入、双连接受击及受方 Store 的回归。"""
import unittest
from unittest.mock import patch

from static.skill_semantics import test_player_combat_session as fixture


ROOT = 20012001


class HuajianPlayerTests(unittest.TestCase):
    def setUp(self):
        self.x = fixture.PlayerCombatSessionTests()
        self.x.setUp(careers=(0, 9))
        self.addCleanup(self.x.doCleanups)
        self.x.duel()
        self.x.a.call(lambda: self.x.a.c.world_mobs.rng.seed(42))
        self.x.b.call(lambda: self.x.b.e._career_tick_cursor.update(next_at=float('inf')))

    def statuses(self):
        return self.x.b.state()['entry']['career_semantics']['9']['statuses']

    def guard(self):
        x = self.x
        raw = fixture.skill_request(ROOT, 70, 0, actor=x.b.e.actor, direction=0.)
        x.b.dispatch(raw)
        x.b.pump()
        self.assertTrue(x.b.e.last_result['accepted'], x.b.e.last_result)
        self.assertIn('huajian', self.statuses())
        x.flush(2)

    def cast(self, flow=71):
        x = self.x
        raw = fixture.skill_request(fixture.ROOT, flow, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        x.a.pump()
        return raw

    def job(self):
        jobs = list(self.x.service.transfers.jobs.values())
        self.assertEqual(len(jobs), 1, (self.x.a.e.last_result, self.x.a.events[-10:]))
        return jobs[0]

    def control(self):
        return self.x.a.state()['entry']['status'].get('player_control_layers', {}).get('huanding')

    def test_actual_guard_immunizes_one_player_hit_and_huanding_two_seconds(self):
        x = self.x
        self.guard()
        before = x.b.state()
        raw = self.cast()
        x.flush(5)
        job = self.job()
        self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'], job.ack)
        self.assertEqual(job.ack.value['plan']['damage'], 0)
        self.assertEqual(x.b.state()['hp'], before['hp'])
        self.assertNotIn('huajian', self.statuses())
        row = self.control()
        self.assertIsNotNone(row)
        self.assertEqual((row['control'], row['source'], row['source_actor']), ('huanding', ROOT, x.b.e.actor))
        self.assertAlmostEqual(row['until'] - x.now, 2.)
        from native_player_combat_control import controlled
        self.assertTrue(x.a.call(lambda: controlled(x.a.e, state=x.a.e.state, scope=x.a.e.scope, now=x.now)))
        x.a.dispatch(raw)
        x.flush(3)
        self.assertEqual(x.b.state()['hp'], before['hp'])
        self.assertEqual(self.control(), row)
        self.assertEqual(len(x.service.transfers.jobs), 1)
        x.advance(1.999)
        self.assertTrue(x.a.call(lambda: controlled(x.a.e, state=x.a.e.state, scope=x.a.e.scope, now=x.now)))
        x.advance(.002)
        self.assertFalse(x.a.call(lambda: controlled(x.a.e, state=x.a.e.state, scope=x.a.e.scope, now=x.now)))
        self.assertFalse(x.a.call(lambda: hasattr(x.a.e, '_player_yihua_huajian_control')))

    def test_guard_expired_before_player_hit_does_not_cancel_damage(self):
        x = self.x
        self.guard()
        x.advance(.81)
        before = x.b.state()['hp'][0]
        self.cast()
        x.flush(5)
        job = self.job()
        self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'], job.ack)
        self.assertGreater(job.ack.value['plan']['damage'], 0)
        self.assertLess(x.b.state()['hp'][0], before)
        self.assertIsNone(self.control())

    def test_target_store_failure_preserves_guard_then_retries_once(self):
        x = self.x
        self.guard()
        before = x.b.state()
        self.cast()
        commit = x.b.store._commit
        writes = []

        def fail_once(draft):
            writes.append(draft)
            if len(writes) == 1:
                raise OSError('Huajian player receiver Store failure')
            return commit(draft)

        with patch.object(x.b.store, '_commit', side_effect=fail_once):
            x.b.pump()
            job = self.job()
            self.assertFalse(job.target_committed)
            failed = x.b.state()
            self.assertEqual((failed['file'], failed['hp']), (before['file'], before['hp']))
            self.assertIn('huajian', self.statuses())
            self.assertIsNone(self.control())
            x.advance(.3)
            x.flush(3)
        job = self.job()
        self.assertEqual(len(writes), 2)
        self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'], job.ack)
        self.assertEqual(x.b.state()['hp'], before['hp'])
        self.assertNotIn('huajian', self.statuses())
        self.assertIsNotNone(self.control())


if __name__ == '__main__':
    unittest.main()
