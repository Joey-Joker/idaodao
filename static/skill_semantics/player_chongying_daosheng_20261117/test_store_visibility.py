"""真实写盘暂停时源方原姿态过期；已付款道生事务必须保持至原提交完成。"""
import concurrent.futures,threading,unittest
from unittest.mock import patch
from static.skill_semantics.player_chongying_daosheng_20261117 import test_main as fixture


class StoreVisibilityTests(unittest.TestCase):
    def setUp(self):
        self.base=fixture.ChongyingDaoshengTests();self.base.setUp();self.addCleanup(self.base.doCleanups)

    def verify(self,armed):
        x=self.base.x;self.base.ready(2300 if armed else 100,armed);before=x.a.state();x.cast(1010)
        for _ in range(10):
            x.ground();x.a.pump()
            if x.service.transfers.jobs:break
        self.assertEqual(len(x.service.transfers.jobs),1);job=next(iter(x.service.transfers.jobs.values()))
        entered=threading.Event();release=threading.Event();original=x.b.store._commit
        def blocked(draft):
            entered.set()
            if not release.wait(30):raise AssertionError('test Store release timed out')
            return original(draft)
        with patch.object(x.b.store,'_commit',side_effect=blocked),concurrent.futures.ThreadPoolExecutor(max_workers=1)as pool:
            target=pool.submit(x.b.pump)
            try:
                self.assertTrue(entered.wait(15));x.now+=1.2;x.a.pump()
                self.assertEqual(job.status,'target_committing')
                self.assertNotIn(x.a.c.player_combat.lease.token,x.peers.views)
                retained=bool(x.service.relations.duels)
            finally:release.set()
            target.result(timeout=30)
        self.assertTrue(retained,'写盘中源姿态过期不应撤销已付款切磋')
        for owner in(x.a,x.b):owner.call(owner.sample)
        x.flush(4)
        self.assertEqual(job.status,'settled');self.assertTrue(job.ack.accepted)
        self.assertEqual(x.a.state()['powers'][9][0],before['powers'][9][0]+10)
        self.assertEqual(x.a.state()['powers'][10][0],before['powers'][10][0]-(3 if armed else 0))
        self.assertEqual(len(x.service.transfers.jobs),1)

    def test_paid_empowered_commit_survives_original_source_view_retirement(self):self.verify(True)
    def test_paid_ordinary_commit_survives_original_source_view_retirement(self):self.verify(False)


if __name__=='__main__':unittest.main()
