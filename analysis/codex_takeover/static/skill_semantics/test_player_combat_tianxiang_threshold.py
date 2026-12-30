"""君须怜我真实双连接、完整原来袭与受方 Store 的回归。"""
import copy
import unittest
from unittest.mock import patch

from native_tianxiang_mechanics import PASSIVE
from native_player_combat_control import airborne
from static.skill_semantics import test_player_combat_session as fixture


class ThresholdTests(unittest.TestCase):
    def setUp(self):
        self.x = fixture.PlayerCombatSessionTests()
        self.x.setUp(careers=(0, 7))
        self.addCleanup(self.x.doCleanups)
        self.x.duel()
        self.x.a.call(lambda: self.x.a.c.world_mobs.rng.seed(42))

        def low_hp():
            b = self.x.b
            self.assertIn(PASSIVE, b.e.profile['skills'])
            b.e._career_tick_cursor['next_at'] = float('inf')
            draft = copy.deepcopy(b.store.state)
            draft.powers[0] = (1, draft.powers[0][1])
            b.store._commit(draft)
            b.effect.powers[0] = draft.powers[0]
            b.effect.powers[9] = (20, b.effect.powers[9][1])
            self.assertTrue(b.c.fashion_youyu.publish_current())
        self.x.b.call(low_hp)
        self.x.flush(2)

    def cast(self, flow=71):
        x = self.x
        raw = fixture.skill_request(fixture.ROOT, flow, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        x.a.pump()
        return raw

    def job(self):
        jobs = list(self.x.service.transfers.jobs.values())
        self.assertEqual(len(jobs), 1, self.x.a.events[-10:])
        return jobs[0]

    def receiver_poll(self):
        for packet in self.x.b.call(lambda: self.x.b.c.player_combat.poll()):
            self.x.b.send(packet)

    def statuses(self):
        return self.x.b.state()['entry']['career_semantics']['7']['statuses']

    def control(self):
        return self.x.a.state()['entry']['status'].get('player_control_layers', {}).get('knockup')

    def test_trigger_store_installs_immunity_xiang_and_attacker_knockup_once(self):
        x = self.x
        before = x.b.state()
        raw = self.cast()
        x.flush(5)
        job = self.job()
        self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'], job.ack)
        self.assertEqual(job.ack.value['plan']['damage'], 0)
        self.assertEqual(x.b.state()['hp'], before['hp'])
        self.assertEqual(x.b.state()['powers'][9][0], before['powers'][9][0] + 10)
        statuses = self.statuses()
        self.assertAlmostEqual(statuses['passive_immunity']['until'] - x.now, 3.)
        self.assertAlmostEqual(statuses['passive_lock']['until'] - x.now, 65.)
        row = self.control()
        self.assertIsNotNone(row, (x.a.events[-8:], x.service.tianxiang_thresholds))
        self.assertEqual((row['source'], row['source_actor'], row['source_flow']), (PASSIVE, x.b.e.actor, 71))
        self.assertIn('LOCAL', row['offline_rule'])
        self.assertAlmostEqual(row['until'] - x.now, 2.)
        self.assertTrue(x.a.call(lambda: airborne(x.a.e, state=x.a.e.state, scope=x.a.e.scope, now=x.now)))
        self.assertEqual(x.a.state()['entry']['buffs'][str(x.a.e.actor)]['1004']['source'], x.b.e.actor)
        unchanged = x.b.state()
        x.a.dispatch(raw)
        x.flush(3)
        self.assertEqual(x.b.state()['hp'], unchanged['hp'])
        self.assertEqual(x.b.state()['powers'][9], unchanged['powers'][9])
        self.assertEqual(self.control(), row)
        self.assertEqual(len(x.service.transfers.jobs), 1)
        x.advance(2.01)
        self.assertFalse(x.a.call(lambda: airborne(x.a.e, state=x.a.e.state, scope=x.a.e.scope, now=x.now)))

    def test_receiver_store_failure_has_no_immunity_or_pulse_then_retries_once(self):
        x = self.x
        before = x.b.state()
        self.cast()
        with patch.object(x.b.store, '_commit', side_effect=OSError('threshold Store before replace')) as save:
            self.receiver_poll()
            save.assert_called_once()
        failed = x.b.state()
        self.assertEqual((failed['file'], failed['hp'], failed['powers']),
                         (before['file'], before['hp'], before['powers']))
        self.assertNotIn('passive_immunity', self.statuses())
        self.assertFalse(x.service.tianxiang_thresholds)
        self.assertIsNone(self.control())
        self.assertFalse(self.job().target_committed)
        x.advance(.3)
        x.flush(5)
        job = self.job()
        self.assertTrue(job.target_committed and job.ack.accepted, job.ack)
        self.assertEqual(x.b.state()['hp'], before['hp'])
        self.assertEqual(x.b.state()['powers'][9][0], before['powers'][9][0] + 10)
        self.assertIsNotNone(self.control())

    def test_attacker_outside_area_does_not_receive_threshold_control(self):
        x = self.x
        x.a.x = x.b.x - 600
        x.a.call(x.a.sample)
        x.flush(2)
        self.cast()
        x.flush(5)
        self.assertTrue(self.job().ack.accepted, self.job().ack)
        self.assertIn('passive_immunity', self.statuses())
        self.assertIsNone(self.control())

    def test_above_threshold_keeps_original_damage_without_passive_or_control(self):
        x = self.x
        def restore_hp():
            draft = copy.deepcopy(x.b.store.state)
            draft.powers[0] = (draft.powers[0][1], draft.powers[0][1])
            x.b.store._commit(draft)
            x.b.effect.powers[0] = draft.powers[0]
            self.assertTrue(x.b.c.fashion_youyu.publish_current())
        x.b.call(restore_hp)
        x.flush(2)
        before = x.b.state()['hp'][0]
        self.cast()
        x.flush(5)
        job = self.job()
        self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'], job.ack)
        self.assertGreater(job.ack.value['plan']['damage'], 0)
        self.assertLess(x.b.state()['hp'][0], before)
        self.assertNotIn('passive_immunity', self.statuses())
        self.assertIsNone(self.control())

    def test_committed_threshold_cannot_cross_finished_duel(self):
        x = self.x
        self.cast()
        self.receiver_poll()
        self.assertTrue(self.job().target_committed)
        self.assertTrue(x.service.tianxiang_thresholds)
        x.a.call(lambda: x.a.c.player_combat.manager.relations.finish(x.a.c.player_combat.lease, 'test finished'))
        x.flush(4)
        self.assertIsNone(self.control())
        self.assertFalse(x.service.tianxiang_thresholds)

    def test_existing_superarmor_resists_knockup_without_consuming_target_immunity(self):
        x = self.x
        def armor():
            from native_career_effects import prepare, install
            entry = x.a.e
            context = x.a.c.fashion_youyu.tx.context()
            context.update(now=x.now, root=fixture.ROOT, flow=70)
            proposal = prepare(entry, [dict(kind='superarmor_request', source_root=fixture.ROOT,
                                           target=entry.actor, seconds=10)], entry.state, context)
            install(proposal)
            self.assertTrue(x.a.c.fashion_youyu.publish_current())
        x.a.call(armor)
        x.flush(2)
        self.cast()
        x.flush(5)
        job = self.job()
        self.assertTrue(job.target_committed and job.ack.accepted, job.ack)
        self.assertEqual(job.ack.value['plan']['damage'], 0)
        self.assertIn('passive_immunity', self.statuses())
        self.assertIsNone(self.control())
        self.assertNotIn('1004', x.a.state()['entry']['buffs'].get(str(x.a.e.actor), {}))


if __name__ == '__main__':
    unittest.main()
