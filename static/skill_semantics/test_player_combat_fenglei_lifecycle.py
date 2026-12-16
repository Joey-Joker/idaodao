"""风雷主击及破军追加在真实连接上的提交生命周期。"""
import concurrent.futures
import threading
import unittest
from unittest.mock import patch

from native_taibai_mechanics import FENGLEI
from static.skill_semantics import test_player_combat_fenglei_mixed as mixed
from static.skill_semantics import test_player_combat_session as session
from static.world_mobs.test_world_mob_runtime import request


class FengleiLifecycleTests(unittest.TestCase):
    ready = mixed.FengleiMixedTests.ready
    dispatch = mixed.FengleiMixedTests.dispatch
    jobs = mixed.FengleiMixedTests.jobs
    rewards = mixed.FengleiMixedTests.rewards
    spawn = mixed.FengleiMixedTests.spawn
    lower_npc = mixed.FengleiMixedTests.lower_npc

    def pending(self, kind):
        x = self.ready()
        with patch('native_player_combat_fenglei_area.poll'):
            if kind == 'npc_area':
                npc = self.spawn(((x.a.x+500, 3000),), hp=1000000)['1']
                self.lower_npc(npc, 200000)
                raw = request(FENGLEI, 4410, npc, actor=x.a.e.actor, direction=0.)
                x.a.dispatch(raw)
            else:
                raw = self.dispatch(x, 4410)
            if kind == 'main':
                x.now += .9
                for owner in (x.a, x.b):
                    owner.call(owner.sample)
                x.a.pump()
            else:
                x.advance(.9)
                x.flush(6)
                self.rewards()
        if kind != 'main':
            x.a.pump()
        job, = self.jobs(area=kind != 'main')
        self.assertEqual(job.status, 'pending')
        return x, raw, job

    def slow_save(self, kind, *, expire=False):
        x, raw, job = self.pending(kind)
        before = x.b.state()['hp'][0]
        duel = x.service.relations.members[x.a.c.player_combat.lease.token]
        entered = threading.Event()
        release = threading.Event()
        commit = x.b.store._commit

        def slow(draft):
            if job.status == 'target_committing':
                entered.set()
                if not release.wait(30):
                    raise AssertionError('风雷测试释放受方存档超时')
            return commit(draft)

        with patch.object(x.b.store, '_commit', side_effect=slow), concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            receiver = pool.submit(x.b.pump)
            try:
                self.assertTrue(entered.wait(15))
                x.now = max(x.now+1.2, job.request.deadline+.01) if expire else x.now+1.2
                x.a.pump()
                self.assertEqual(job.status, 'target_committing')
                if not expire:
                    self.assertNotIn(x.a.c.player_combat.lease.token, x.peers.views)
                retained = duel in x.service.relations.duels
            finally:
                release.set()
            receiver.result(timeout=30)
        self.assertTrue(retained, '风雷受方提交期间因源姿态过期撤销切磋')
        for owner in (x.a, x.b):
            owner.call(owner.sample)
        x.b.pump()
        # 只交付本次回执，后续追加另按自己的请求验证。
        for packet in x.a.call(x.a.c.player_combat.poll):
            x.a.send(packet)
        self.assertEqual(job.status, 'settled')
        self.assertTrue(job.target_committed and job.ack.accepted)
        self.assertEqual(x.b.state()['hp'][0], before-job.ack.value['plan']['damage'])
        self.assertIn(duel, x.service.relations.duels)
        self.rewards()
        x.flush(5)
        after = x.b.state()['hp'], x.a.state()['powers'], x.a.state()['cooldowns']
        x.a.dispatch(raw)
        x.flush(3)
        self.assertEqual((x.b.state()['hp'], x.a.state()['powers'], x.a.state()['cooldowns']), after)

    def test_main_slow_save_preserves_duel_and_installs_once(self):
        self.slow_save('main')

    def test_player_area_slow_save_preserves_duel_and_installs_once(self):
        self.slow_save('player_area')

    def test_npc_area_slow_save_preserves_duel_and_installs_once(self):
        self.slow_save('npc_area')

    def test_area_save_started_before_deadline_can_finish_after_expiry(self):
        for kind in ('player_area', 'npc_area'):
            with self.subTest(kind=kind):
                self.slow_save(kind, expire=True)
                self.doCleanups()

    def test_closed_duel_before_commit_rejects_main_and_both_areas(self):
        for kind in ('main', 'player_area', 'npc_area'):
            with self.subTest(kind=kind):
                x, _, job = self.pending(kind)
                before = x.b.state()['hp']
                x.a.call(lambda: x.service.relations.finish(x.a.c.player_combat.lease, 'fixture_end'))
                x.flush(4)
                self.assertEqual(job.status, 'settled')
                self.assertFalse(job.target_committed or job.ack.accepted)
                self.assertEqual(x.b.state()['hp'], before)
                self.assertFalse(x.service.relations.duels)
                if kind == 'main':
                    self.assertEqual(x.a.state()['powers'][9], (1, 5))
                else:
                    self.rewards()
                self.doCleanups()

    def test_committed_main_target_disconnect_preserves_drinking_rewards(self):
        x, _, job = self.pending('main')
        x.b.pump()
        self.assertTrue(job.target_committed and job.ack.accepted)
        path = x.b.store.path
        saved = path.read_bytes()
        x.b.close()
        x.now += 2
        for packet in x.a.call(x.a.c.player_combat.poll):
            x.a.send(packet)
        self.assertEqual(job.status, 'settled')
        self.rewards()
        self.assertFalse(self.jobs(area=True))
        self.assertFalse(x.a.call(lambda: x.a.c.player_combat.fenglei_areas))
        self.assertEqual(path.read_bytes(), saved)

    def test_committed_area_target_disconnect_keeps_exact_ack(self):
        for kind in ('player_area', 'npc_area'):
            with self.subTest(kind=kind):
                x, _, job = self.pending(kind)
                x.b.pump()
                self.assertTrue(job.target_committed and job.ack.accepted)
                path = x.b.store.path
                saved = path.read_bytes()
                x.b.close()
                x.now += 2
                for packet in x.a.call(x.a.c.player_combat.poll):
                    x.a.send(packet)
                self.assertEqual(job.status, 'settled')
                self.rewards()
                state = x.a.state()
                self.assertEqual(x.a.call(x.a.c.player_combat.poll), [])
                self.assertEqual(x.a.state(), state)
                self.assertEqual(path.read_bytes(), saved)
                self.assertFalse(x.service.relations.duels)
                self.doCleanups()

    def test_pending_area_cannot_transfer_to_reconnected_target(self):
        for kind in ('player_area', 'npc_area'):
            with self.subTest(kind=kind):
                x, _, job = self.pending(kind)
                role, position = x.b.role, x.b.x
                old_binding = job.request.target
                x.b.close()
                x.b = session.ConnectionOwner(x, role, position)
                self.addCleanup(x.b.close)
                x.b.pump()
                self.assertNotEqual(x.b.c.player_combat.tx.binding, old_binding)
                before = x.b.state()['hp']
                x.flush(4)
                self.assertEqual(job.status, 'settled')
                self.assertFalse(job.target_committed or job.ack.accepted)
                self.assertEqual(x.b.state()['hp'], before)
                self.assertFalse(x.a.call(lambda: x.a.c.player_combat.fenglei_areas))
                self.rewards()
                self.doCleanups()

    def test_source_disconnect_after_area_commit_settles_once_and_releases_history(self):
        for kind in ('player_area', 'npc_area'):
            with self.subTest(kind=kind):
                x, _, job = self.pending(kind)
                x.b.pump()
                self.assertTrue(job.target_committed and job.ack.accepted)
                before = x.b.state()['hp']
                x.a.close()
                self.assertEqual(job.status, 'settled')
                x.b.pump()
                self.assertEqual(x.b.state()['hp'], before)
                x.b.close()
                self.assertFalse(x.service.transfers.jobs)
                self.assertFalse(x.service.transfers.reserved)
                self.doCleanups()


if __name__ == '__main__':
    unittest.main()
