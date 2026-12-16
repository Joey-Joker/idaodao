"""织绮云受方已落盘后，源方准备失败保留原ACK并只结算一次。"""
import copy
import unittest
from unittest.mock import patch

from native_player_combat_changsheng_high import KEY, ROOT


class ChangshengHighSourceRetryTests(unittest.TestCase):
    def test_committed_receiver_ack_survives_source_prepare_failure_without_replay(self):
        from static.world_mobs.test_world_mob_runtime import request
        from static.skill_semantics.test_player_combat_changsheng_high import ChangshengHighPlayerTests

        fixture = ChangshengHighPlayerTests()
        self.addCleanup(fixture.doCleanups)
        x = fixture.setup_combat(group=11314100)
        x.duel()
        before_target = x.b.state()
        raw = request(ROOT, 1971, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        self.assertTrue(x.a.call(lambda: x.a.e.last_result.get('accepted')), x.a.events[-12:])

        job = None
        for _ in range(160):
            token = x.a.call(lambda: x.a.c.player_combat.tx.active)
            if token is not None:
                candidate = x.service.transfers.jobs[token]
                if candidate.request.payload.get('pojun_apply') is not None:
                    job = candidate
                    break
            x.advance(.2)
        self.assertIsNotNone(job, x.a.events[-20:])
        if job.status == 'pending':
            for packet in x.b.call(lambda: x.b.c.player_combat.poll()):
                x.b.send(packet)
        self.assertEqual(job.status, 'acknowledged')
        self.assertTrue(job.target_committed and job.ack.accepted)
        self.assertGreater(job.ack.value['plan']['damage'], 0)
        target = x.b.state()
        self.assertLess(target['hp'][0], before_target['hp'][0])
        service = x.a.c.player_combat
        wave = x.a.call(lambda: service.changsheng_high)
        source_before = x.a.state()
        self.assertEqual(source_before['powers'][9][0], 0)
        ack_before = copy.deepcopy(job.ack)

        with patch.object(service.tx, 'prepare_source', side_effect=OSError('temporary HIGH source prepare failure')):
            for _ in range(2):
                with self.assertRaisesRegex(OSError, 'HIGH source prepare failure'):
                    x.a.call(service.tx.poll)
                self.assertEqual(job.status, 'acknowledged')
                self.assertEqual(job.ack, ack_before)
                self.assertEqual(x.a.state(), source_before)
                self.assertEqual(x.b.state(), target)
                self.assertIs(x.a.call(lambda: service.changsheng_high), wave)
                self.assertEqual(x.a.call(lambda: service.tx.active), job.request.token)

        for packet in x.a.call(service.tx.poll):
            x.a.send(packet)
        self.assertEqual(job.status, 'settled')
        self.assertEqual(x.b.state(), target)
        self.assertEqual(x.a.state()['powers'][9][0], 2)
        self.assertEqual(x.a.call(lambda: len(service.changsheng_high.targets)), 0)
        self.assertIsNone(x.a.call(lambda: service.tx.active))

        for _ in range(160):
            x.advance(.2)
            if x.a.call(lambda: x.a.c.world_mobs.casts[(ROOT, 1971)].get('hit')):
                break
        self.assertTrue(x.a.call(lambda: x.a.c.world_mobs.casts[(ROOT, 1971)].get('hit')), x.a.events[-20:])
        jobs = [x.service.transfers.jobs[token] for key, (_, token) in service.tx.history.items()
                if key.startswith(f'{KEY}1971:')]
        self.assertEqual(len(jobs), 8)
        self.assertTrue(all(item.status == 'settled' and item.ack.accepted for item in jobs))
        after_source, after_target = x.a.state(), x.b.state()
        self.assertGreaterEqual(after_source['powers'][9][0], 8)
        with patch.object(service.tx, 'prepare_source', wraps=service.tx.prepare_source) as repeated:
            x.a.dispatch(raw)
            x.flush(3)
            self.assertEqual(repeated.call_count, 0)
        self.assertEqual((x.a.state()['powers'], x.a.state()['entry']),
                         (after_source['powers'], after_source['entry']))
        self.assertEqual(x.b.state(), after_target)


if __name__ == '__main__':
    unittest.main()
