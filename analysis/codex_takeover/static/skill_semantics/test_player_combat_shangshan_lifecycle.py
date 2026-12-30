"""上善追打受方保存期间的真实双连接生命周期。"""
import concurrent.futures
import threading
import unittest
from unittest.mock import patch

from static.skill_semantics import test_player_combat_shangshan as fixture
from static.world_mobs.test_world_mob_runtime import request


class ShangshanPursuitLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixture.ShangshanTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.x = self.fixture.x

    def submit(self):
        x = self.x
        self.fixture.ranged(distance=600)
        raw = request(18110201, 1280, x.a.e.actor, actor=x.b.e.actor, direction=3.14)
        x.b.dispatch(raw)
        x.flush(2)
        fixture.answer_pursuit_ground(self, x.b)
        for _ in range(4):
            x.b.pump()
            if len(x.service.transfers.jobs) == 2:
                break
        _, job = x.service.transfers.jobs.values()
        self.assertEqual(job.status, 'pending')
        return raw, job

    def test_slow_target_save_keeps_duel_and_settles_pursuit_once(self):
        x = self.x
        raw, job = self.submit()
        before_hp = x.a.state()['hp'][0]
        duel = x.service.relations.members[x.b.c.player_combat.lease.token]
        entered = threading.Event()
        release = threading.Event()
        commit = x.a.store._commit

        def slow(draft):
            if job.status == 'target_committing':
                entered.set()
                if not release.wait(30):
                    raise AssertionError('上善测试释放受方存档超时')
            return commit(draft)

        with patch.object(x.a.store, '_commit', side_effect=slow), concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            receiver = pool.submit(x.a.pump)
            try:
                self.assertTrue(entered.wait(15))
                x.now += 1.2
                x.b.pump()
                self.assertEqual(job.status, 'target_committing')
                self.assertNotIn(x.b.c.player_combat.lease.token, x.peers.views)
                retained = duel in x.service.relations.duels
            finally:
                release.set()
            receiver.result(timeout=30)
        self.assertTrue(retained, '受方正在提交的上善追打因源方姿态过期而取消切磋')
        for owner in (x.a, x.b):
            owner.call(owner.sample)
        x.flush(4)
        self.assertEqual(job.status, 'settled')
        self.assertTrue(job.target_committed and job.ack.accepted, job.ack)
        self.assertEqual(x.a.state()['hp'][0], before_hp - job.ack.value['plan']['damage'])
        self.assertIn(duel, x.service.relations.duels)
        self.assertEqual(x.b.state()['powers'][3], (10000, 10000))
        health = x.a.state()['hp']
        x.b.dispatch(raw)
        x.flush(3)
        self.assertEqual(x.a.state()['hp'], health)
        self.assertEqual(len(x.service.transfers.jobs), 2)

    def test_closed_duel_before_target_commit_rejects_pursuit(self):
        x = self.x
        _, job = self.submit()
        before = x.a.state()['hp']
        x.b.call(lambda: x.service.relations.finish(x.b.c.player_combat.lease))
        x.flush(4)
        self.assertEqual(job.status, 'settled')
        self.assertFalse(job.target_committed)
        self.assertFalse(job.ack.accepted)
        self.assertEqual(x.a.state()['hp'], before)
        self.assertFalse(x.service.relations.duels)

    def test_committed_pursuit_after_target_disconnect_settles_once(self):
        x = self.x
        _, job = self.submit()
        x.a.pump()
        self.assertTrue(job.target_committed and job.ack.accepted)
        path = x.a.store.path
        saved = path.read_bytes()
        x.a.close()
        x.now += 2
        for packet in x.b.call(x.b.c.player_combat.poll):
            x.b.send(packet)
        self.assertEqual(job.status, 'settled')
        state = x.b.state()
        self.assertEqual(x.b.call(x.b.c.player_combat.poll), [])
        self.assertEqual(x.b.state(), state)
        self.assertEqual(path.read_bytes(), saved)
        self.assertFalse(x.service.relations.duels)


if __name__ == '__main__':
    unittest.main()
