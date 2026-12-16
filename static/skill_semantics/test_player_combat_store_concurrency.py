"""原切磋写盘等待只占自身连接；三真实Coordinator与完整原技能回包。"""
import concurrent.futures,copy,threading,unittest
from unittest.mock import patch
from static.skill_semantics import test_player_combat_session as fixture
from static.skill_semantics.test_youyu_coordinator_concurrency import submit,send_packets,request
from native_role_store import save_roles
from static.skill_semantics import test_player_combat_transfer as transfers
from native_player_combat_transfer import UncommittedStoreError


class PlayerStoreConcurrencyTests(unittest.TestCase):
    def setUp(self):
        self.f=fixture.PlayerCombatSessionTests();self.addCleanup(self.f.doCleanups);self.f.setUp()
        self.a,self.b=self.f.a,self.f.b
        role=dict(self.a.role,actor_id=self.a.role['actor_id']+20,name='第三人并发验证')
        save_roles(self.f.f.root/'offline_roles.json',[self.a.role,self.b.role,role])
        self.c=fixture.ConnectionOwner(self.f,role,10200);self.addCleanup(self.c.close)
        self.c.pump();self.f.duel();self.c.call(self.c.sample);self.c.pump()

    def test_paid_liyuan_protects_party_member_health_and_dingli_against_real_duel_foe(self):
        owner, defender, attacker = self.c, self.b, self.a
        team = owner.c.team
        owner.call(lambda: team.registry.create(team.lease))
        invite = owner.call(lambda: team.invite(defender.e.actor))
        defender.call(lambda: defender.c.team.answer(invite, True))
        attacker.x = owner.x-700
        self.f.advance(.1)
        owner.dispatch(request(owner,18106001,748))
        self.assertTrue(owner.call(lambda: owner.e.last_result['accepted']))
        owner.pump()
        before = defender.state()
        self.f.cast();self.f.flush(4)
        job, = self.f.service.transfers.jobs.values()
        self.assertTrue(job.target_committed,job.ack)
        self.assertTrue(job.ack.value['hit'])
        plan = job.ack.value['plan']
        self.assertTrue(plan['liyuan_prevent_dingli_damage'])
        self.assertEqual((plan['damage'],plan['dingli_damage']),(0,0))
        after = defender.state()
        self.assertEqual(after['hp'],before['hp'])
        self.assertEqual(after['powers'][3],before['powers'][3])

    def test_receiver_store_wait_does_not_block_third_original_skill_or_publish_early(self):
        self.f.cast();self.a.pump();before=self.b.state();entered=threading.Event();release=threading.Event()
        original=self.b.store._commit;observed={};second=None
        def paused(draft):
            observed['lock_owned']=self.f.registry.lock._is_owned()
            observed['thread']=threading.get_ident();entered.set()
            if not release.wait(10):raise AssertionError('真实受方Store未得到释放')
            return original(draft)
        with patch.object(self.b.store,'_commit',paused):
            first=submit(self.b,lambda:send_packets(self.b,self.b.c.iter_replies()))
            try:
                self.assertTrue(entered.wait(5),'和光未进入实际受方Store')
                self.assertFalse(observed['lock_owned'],'受方Store仍持有全局Registry锁')
                self.assertEqual(observed['thread'],self.b.thread.ident)
                second=submit(self.c,lambda:send_packets(self.c,self.c.replay.respond(request(self.c,18110001,749))))
                frames=second.result(timeout=3)
                self.assertTrue(any(p[4:8]==bytes.fromhex('0000015f')for p in frames))
                self.assertTrue(self.c.call(lambda:self.c.e.last_result['accepted']))
                self.assertFalse(first.done())
                self.assertEqual(self.a.state()['powers'][9][0],20)
                self.assertEqual(self.b.store.path.read_bytes(),before['file'])
                with self.f.registry.lock:
                    job=next(iter(self.f.service.transfers.jobs.values()))
                    self.assertEqual(job.status,'target_committing');self.assertFalse(job.target_committed)
                    self.assertIsNone(job.ack)
            finally:
                release.set();first.result(timeout=10)
                if second is not None:second.result(timeout=10)
        self.f.flush(3)
        self.assertLess(self.b.state()['hp'][0],before['hp'][0])
        self.assertEqual(self.a.state()['powers'][9][0],30)
        self.assertEqual(job.status,'settled')

    def test_source_disconnect_waits_without_blocking_third_skill_then_target_keeps_committed_hp(self):
        self.f.cast();self.a.pump();before=self.b.state();entered=threading.Event();release=threading.Event();closing=threading.Event()
        original=self.b.store._commit
        def paused(draft):
            entered.set()
            if not release.wait(10):raise AssertionError('真实受方Store未释放')
            return original(draft)
        with patch.object(self.b.store,'_commit',paused):
            first=submit(self.b,lambda:send_packets(self.b,self.b.c.iter_replies()))
            self.assertTrue(entered.wait(5))
            with self.f.registry.lock:job=next(iter(self.f.service.transfers.jobs.values()));wait=job.target_finished.wait
            def waiting(timeout):closing.set();return wait(timeout)
            with patch.object(job.target_finished,'wait',waiting):
                close=submit(self.a,lambda:self.a.c.close(release_connection=False))
                try:
                    self.assertTrue(closing.wait(3));self.assertFalse(close.done())
                    frames=self.c.dispatch(request(self.c,18110001,750))
                    self.assertTrue(any(p[4:8]==bytes.fromhex('0000015f')for p in frames))
                    self.assertFalse(first.done());self.assertIsNone(job.ack)
                finally:release.set()
                first.result(timeout=10);close.result(timeout=10)
        after=self.b.state();self.assertLess(after['hp'][0],before['hp'][0])
        self.assertTrue(job.target_committed);self.assertTrue(job.ack.accepted)
        self.b.pump();self.assertEqual(self.b.state()['hp'],after['hp'])
        self.assertFalse(self.f.service.relations.duels)

    def test_started_real_store_crosses_original_deadline_without_false_rejection(self):
        self.f.cast();self.a.pump();before=self.b.state();entered=threading.Event();release=threading.Event()
        original=self.b.store._commit
        def paused(draft):
            entered.set()
            if not release.wait(10):raise AssertionError('真实受方Store未释放')
            return original(draft)
        with patch.object(self.b.store,'_commit',paused):
            first=submit(self.b,lambda:send_packets(self.b,self.b.c.iter_replies()))
            try:
                self.assertTrue(entered.wait(5))
                with self.f.registry.lock:job=next(iter(self.f.service.transfers.jobs.values()))
                request_before=copy.deepcopy(job.request)
                self.f.now=job.request.deadline+1
                self.a.call(self.a.sample);self.c.call(self.c.sample)
                self.a.pump();self.c.pump()
                self.assertEqual(job.status,'target_committing');self.assertIsNone(job.ack)
                self.assertEqual(job.request,request_before);self.assertTrue(self.f.service.relations.duels)
            finally:release.set();first.result(timeout=10)
        self.b.call(self.b.sample);self.f.flush(3)
        self.assertEqual(job.status,'settled');self.assertTrue(job.ack.accepted)
        self.assertLess(self.b.state()['hp'][0],before['hp'][0]);self.assertEqual(self.a.state()['powers'][9][0],30)


class TransferStoreLifecycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):transfers.PlayerTransferTests.setUpClass()

    def setUp(self):
        self.f=transfers.PlayerTransferTests();self.addCleanup(self.f.doCleanups);self.f.setUp()
        self.a,self.b=self.f.a,self.f.b
        self.c=transfers.Peer(self.f,0x1000000000103);self.addCleanup(self.c.close)

    @staticmethod
    def enqueue(peer,callback):
        future=concurrent.futures.Future();peer.tasks.put((callback,future));return future

    def test_original_deadline_during_started_store_cannot_reject_committing_hit(self):
        token=self.a.submit(self.b);job=self.f.transfers.jobs[token]
        entered=threading.Event();release=threading.Event();original=self.b.store._commit
        def paused(draft):
            entered.set()
            if not release.wait(10):raise AssertionError('受方Store未释放')
            return original(draft)
        with patch.object(self.b.store,'_commit',paused):
            pending=self.enqueue(self.b,self.b.owner.poll)
            try:
                self.assertTrue(entered.wait(3));self.f.now=job.request.deadline+1
                self.assertEqual(self.a.poll(),())
                self.assertEqual(job.status,'target_committing');self.assertIsNone(job.ack)
                self.assertEqual(self.c.call(lambda:self.c.owner.run_gameplay(lambda:'第三人完成')),'第三人完成')
                self.assertFalse(pending.done())
            finally:release.set()
            frames=pending.result(timeout=5)
        self.b.send(frames);self.a.send()
        self.assertEqual(job.status,'settled');self.assertTrue(job.ack.accepted)
        self.assertEqual(self.b.view()['powers'][0],(93,100));self.assertEqual(self.a.view()['powers'][9],(10,100))

    def close_during_store(self,*,fail=False,install_fault=False,store_fault=False):
        token=self.a.submit(self.b);job=self.f.transfers.jobs[token]
        entered=threading.Event();release=threading.Event();closing=threading.Event()
        original=self.b.store._commit;before=self.b.store.path.read_bytes();self.b.target_install_failure=install_fault
        def paused(draft):
            entered.set()
            if not release.wait(10):raise AssertionError('受方Store未释放')
            if fail:raise OSError('受方未提交失败')
            result=original(draft)
            if store_fault:raise OSError('受方Store完成后失败')
            return result
        with patch.object(self.b.store,'_commit',paused):
            pending=self.enqueue(self.b,self.b.owner.poll)
            self.assertTrue(entered.wait(3));event=job.target_finished;wait=event.wait
            def waiting(timeout):closing.set();return wait(timeout)
            with patch.object(event,'wait',waiting):
                close=self.enqueue(self.a,self.a.owner.close)
                try:
                    self.assertTrue(closing.wait(3));self.assertFalse(close.done())
                    self.assertEqual(self.c.call(lambda:self.c.owner.run_gameplay(lambda:17)),17)
                    self.assertFalse(pending.done());self.assertEqual(self.b.store.path.read_bytes(),before)
                finally:release.set()
                if fail:
                    with self.assertRaises(UncommittedStoreError):pending.result(timeout=5)
                elif install_fault or store_fault:
                    with self.assertRaises(transfers.CommittedTransferError):pending.result(timeout=5)
                else:self.b.send(pending.result(timeout=5))
                close.result(timeout=5)
        self.assertTrue(self.a.owner.closed);self.assertTrue(event.is_set())
        if fail:
            self.assertEqual(self.b.store.path.read_bytes(),before);self.assertFalse(job.target_committed)
            self.assertEqual(self.b.poll(),());self.assertNotIn(token,self.f.transfers.jobs)
        elif install_fault or store_fault:
            self.assertEqual(self.b.store.state.powers[0],(93,100));self.assertTrue(job.target_committed)
            self.assertEqual(job.status,'target_fault');self.assertIn(token,self.f.transfers.jobs)
            with self.assertRaises(transfers.CommittedTransferError):self.b.poll()
        else:
            self.assertEqual(self.b.store.state.powers[0],(93,100));self.assertTrue(job.target_committed)
            self.assertEqual(job.status,'settled');self.assertEqual(self.b.poll(),())
            self.assertEqual(self.a.view()['powers'][9],(10,100))
            self.assertEqual([kind for kind,_ in self.a.events].count('source_install'),1)
            self.assertNotIn(token,self.f.transfers.jobs)

    def test_source_close_waits_only_for_started_receiver_commit(self):self.close_during_store()
    def test_source_close_after_failed_receiver_store_never_retries_cancelled_job(self):self.close_during_store(fail=True)
    def test_source_close_preserves_receiver_post_store_fault_without_replay(self):self.close_during_store(install_fault=True)
    def test_source_close_preserves_committed_store_exception_without_replay(self):self.close_during_store(store_fault=True)


if __name__=='__main__':unittest.main()
