"""道生驱影原窗口、MISS、Store、迟到ACK与目录边界。"""
import concurrent.futures,copy,threading,unittest
from unittest.mock import patch
from static.skill_semantics.player_daosheng_driver_20261117.test_main import DaoshengDriverTests
from static.skill_semantics.player_daosheng_20261117.test_boundaries import DaoshengBoundaryTests
from static.skill_semantics.test_player_combat_weiming_driver import PlayerWeimingDriverTests
from static.skill_semantics.test_player_combat_session import ConnectionOwner
from static.world_mobs.test_world_mob_runtime import request
from native_player_combat_skills import DRIVER
import native_player_combat_control as control


class DriverBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.d=DaoshengDriverTests();self.d.setUp();self.addCleanup(self.d.doCleanups);self.x=self.d.x

    def rejected(self,flow=1300,target=None):
        x=self.x;before=x.a.state()
        x.a.dispatch(request(DRIVER,flow,x.b.e.actor if target is None else target,actor=x.a.e.actor,direction=0.))
        self.assertIsNot(x.a.call(lambda:x.a.c.world_mobs.casts.get((DRIVER,flow),{}).get('charged')),True)
        self.assertEqual(x.a.state()['powers'],before['powers']);self.assertFalse(self.d.jobs())

    def submitted(self):
        self.d.driver();self.x.a.pump();jobs=self.d.jobs()
        self.assertEqual(len(jobs),1);self.assertEqual(jobs[0].status,'pending');return jobs[0]

    def poll(self,owner):PlayerWeimingDriverTests.player_poll(self.x,owner)

    def live(self):
        x=self.x
        return x.b.call(lambda:{r['control']:r for _,r in control._lives(x.b.e,x.b.e.state,x.b.e.scope,x.now)})

    def test_body_without_ack_rejects_and_tampered_ack_cannot_grant_window(self):
        x=self.x;x.duel();DaoshengBoundaryTests.submitted(self,1301);self.rejected()
        x.settle(1301);job=next(iter(x.service.transfers.jobs.values()))
        old=job.ack.value['plan']['damage'];job.ack.value['plan']['damage']+=1
        try:
            from native_career_driver_parent import can_cast
            self.assertFalse(x.a.call(lambda:can_cast(x.a.e)))
        finally:job.ack.value['plan']['damage']=old

    def test_forty_nine_yin_and_changed_target_never_pay(self):
        x=self.x;x.a.call(lambda:x.a.effect.powers.update({9:(39,100)}));self.d.body()
        self.assertEqual(x.a.state()['powers'][9][0],49);self.rejected()
        x.a.call(lambda:x.a.effect.powers.update({9:(80,100)}));self.rejected(1302,x.a.e.actor)

    def test_exact_fifty_yin_pays_to_zero_and_drinking_is_not_repeated(self):
        x=self.x;x.a.call(lambda:x.a.effect.powers.update({9:(40,100)}));self.d.body()
        x.target_hp(100000,1000000);job=self.submitted();self.d.finish()
        from native_player_combat_daosheng import RECEIPT
        self.assertEqual(x.a.state()['powers'][9][0],0)
        self.assertNotIn(RECEIPT,job.ack.value['plan']);self.assertEqual(len(job.ack.value['plan']['hits']),1)
        self.assertLess(job.ack.value['plan']['hits'][0]['crit_chance'],1.)

    def test_expired_window_rejects_new_payment(self):
        self.d.body();self.x.advance(2.01);self.rejected()

    def test_same_generation_cancel_rejects_new_payment(self):
        self.d.body();x=self.x;generation=x.a.call(lambda:x.a.e.generation)
        x.a.call(lambda:x.a.e.cancel('other_accepted_cast'))
        self.assertEqual(x.a.call(lambda:x.a.e.generation),generation);self.rejected()

    def test_reconnected_target_cannot_reuse_old_body_window(self):
        self.d.body();x=self.x;previous=x.b;previous.close()
        x.b=ConnectionOwner(x,previous.role,previous.x);x.addCleanup(x.b.close);x.flush(2)
        self.assertIsNot(x.b.e,previous.e);self.rejected()

    def test_real_missed_body_still_opens_window_but_missed_shadow_has_no_yang_or_control(self):
        x=self.x
        def low_accuracy():
            profile=copy.deepcopy(x.a.c.profile);profile['fight'][37]=0
            return x.a.c.sync_shenbing_profile(profile)
        for packet in x.a.call(low_accuracy):x.a.send(packet)
        x.a.call(lambda:x.a.c.world_mobs.rng.seed(23));body=self.d.body()
        self.assertFalse(body.ack.value['hit']);x.a.call(lambda:x.a.c.world_mobs.rng.seed(23))
        self.d.driver();job=self.d.finish();self.assertTrue(job.ack.accepted);self.assertFalse(job.ack.value['hit'])
        self.assertEqual(job.ack.value['plan']['damage'],0);self.assertEqual(x.a.state()['powers'][10][0],0)
        self.assertEqual(self.live(),{})

    def test_receiver_store_failure_then_one_commit_and_one_reward(self):
        self.d.body();x=self.x;job=self.submitted();before=x.b.state()
        with patch.object(x.b.store,'_commit',side_effect=OSError('道生驱影临时Store失败')):
            self.poll(x.b);self.poll(x.a)
        self.assertFalse(job.target_committed);self.assertIsNone(job.ack)
        self.assertEqual(x.b.state()['file'],before['file']);self.assertEqual(self.live(),{})
        self.assertEqual(x.a.state()['powers'][10][0],0)
        with patch.object(x.b.store,'_commit',wraps=x.b.store._commit)as writer:
            x.advance(.26);self.d.finish();self.assertEqual(writer.call_count,1)
        self.assertTrue(job.target_committed);self.assertEqual(x.a.state()['powers'][10][0],1)
        self.assertIn('knockup',self.live())

    def test_target_leaves_original_range_negative_ack_without_reward(self):
        self.d.body();x=self.x;job=self.submitted();before=x.b.state()['hp']
        x.b.x+=3000;x.b.call(x.b.sample);x.flush(3)
        self.assertEqual(job.status,'settled');self.assertFalse(job.ack.accepted)
        self.assertFalse(job.target_committed);self.assertEqual(x.b.state()['hp'],before)
        self.assertEqual(x.a.state()['powers'][10][0],0);self.assertEqual(self.live(),{})

    def test_empowered_parent_retains_twenty_five_meter_catalog_for_shadow(self):
        self.d.body(True);x=self.x;x.b.x=x.a.x+2500;x.b.call(x.b.sample);x.flush(2)
        self.d.driver();job=self.d.finish();self.assertTrue(job.ack.accepted,job.ack)
        node=job.request.payload['source']['caster']['skill_catalog']['nodes']['18105001']
        self.assertEqual(node['selection']['distanceMax'],2500)
        self.assertTrue(job.ack.value['hit']);self.assertEqual(job.ack.value['source_modifiers']['damage_factor'],.5)

    def test_late_body_ack_never_restarts_original_two_second_window(self):
        x=self.x;x.duel();DaoshengBoundaryTests.submitted(self,1303)
        job=next(iter(x.service.transfers.jobs.values()));self.poll(x.b)
        self.assertTrue(job.target_committed);x.now+=2.01
        for owner in(x.a,x.b):owner.call(owner.sample)
        self.poll(x.a);self.assertEqual(job.status,'settled');self.rejected()

    def test_committed_hit_late_ack_after_disconnect_rewards_once(self):
        self.d.body();x=self.x;job=self.submitted();self.poll(x.b)
        self.assertTrue(job.target_committed);self.assertEqual(x.a.state()['powers'][10][0],0)
        path=x.b.store.path;saved=path.read_bytes();x.b.close();x.now+=6;self.poll(x.a)
        self.assertEqual(job.status,'settled');self.assertEqual(x.a.state()['powers'][10][0],1)
        state=x.a.state();self.poll(x.a);self.assertEqual(x.a.state(),state);self.assertEqual(path.read_bytes(),saved)

    def test_slow_receiver_store_keeps_original_transaction_and_full_control_duration(self):
        self.d.body();x=self.x;job=self.submitted();entered=threading.Event();release=threading.Event()
        original=x.b.store._commit
        def blocked(draft):
            entered.set()
            if not release.wait(30):raise AssertionError('道生驱影测试释放Store超时')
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
        self.assertTrue(retained)
        for owner in(x.a,x.b):owner.call(owner.sample)
        x.flush(3);self.assertEqual(job.status,'settled');self.assertTrue(job.ack.accepted)
        self.assertAlmostEqual(self.live()['knockup']['until']-x.now,2.)
        self.assertEqual(x.a.state()['powers'][10][0],1)


if __name__=='__main__':unittest.main()
