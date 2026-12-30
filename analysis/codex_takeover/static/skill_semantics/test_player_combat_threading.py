"""玩家事务的普通玩法不占用全局锁；长操作只停留在所属socket线程。"""
import concurrent.futures,copy,threading,unittest
from static.skill_semantics import test_player_combat_transfer as fixture


class PlayerCombatThreadingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixture.PlayerTransferTests.setUpClass()

    def setUp(self):
        self.f=fixture.PlayerTransferTests()
        self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.a=self.f.a;self.b=self.f.b

    @staticmethod
    def enqueue(peer,callback):
        future=concurrent.futures.Future();peer.tasks.put((callback,future));return future

    def test_long_callback_does_not_block_another_actual_owner(self):
        entered=threading.Event();release=threading.Event();threads=[]
        def long_callback():
            threads.append(threading.get_ident());entered.set()
            if not release.wait(5):raise AssertionError('长操作未得到测试释放')
            return 'first complete'
        first=self.enqueue(self.a,lambda:self.a.owner.run_gameplay(long_callback))
        try:
            self.assertTrue(entered.wait(2),'第一角色未进入自身线程的普通操作')
            second=self.enqueue(self.b,lambda:self.b.owner.run_gameplay(lambda:(threading.get_ident(),'second complete')))
            self.assertEqual(second.result(timeout=2),(self.b.lease.owner_thread,'second complete'))
            self.assertFalse(first.done(),'第二角色只能在第一角色结束后执行')
        finally:release.set()
        self.assertEqual(first.result(timeout=2),'first complete')
        self.assertEqual(threads,[self.a.lease.owner_thread])
        self.assertNotEqual(self.a.lease.owner_thread,self.b.lease.owner_thread)

    def test_other_owner_can_enqueue_hit_during_callback_then_receiver_requotes(self):
        entered=threading.Event();release=threading.Event()
        def long_callback():
            entered.set()
            if not release.wait(5):raise AssertionError('受方普通操作未得到测试释放')
            draft=copy.deepcopy(self.a.store.state);draft.powers[0]=(80,100)
            self.a.store._commit(draft);self.a.powers[0]=(80,100)
        first=self.enqueue(self.a,lambda:self.a.owner.run_gameplay(long_callback))
        try:
            self.assertTrue(entered.wait(2),'受方未进入普通操作')
            outgoing=self.enqueue(self.b,lambda:self.b.owner.submit('phase:while_busy',self.a.lease,
                dict(root=18108001,damage=7),deadline=self.f.now+1))
            token=outgoing.result(timeout=2)
            self.assertEqual(self.f.transfers.jobs[token].status,'pending')
            self.assertFalse(first.done())
        finally:release.set()
        first.result(timeout=2)
        self.a.send();self.b.send()
        self.assertEqual(self.a.view()['powers'][0],(73,100))
        self.assertEqual(self.b.view()['powers'][9],(10,100))
        self.assertEqual(self.f.transfers.jobs[token].status,'settled')


if __name__=='__main__':unittest.main()
