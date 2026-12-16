"""无迹真实资格、连接生命周期和受方Store/ACK边界。"""
import concurrent.futures,copy,threading,unittest
from unittest.mock import patch
from static.skill_semantics.player_wuji_20261117 import test_boundaries as fixture
from static.skill_semantics.test_player_combat_weiming_driver import PlayerWeimingDriverTests as Driver
from static.skill_semantics.test_player_combat_session import ConnectionOwner
from static.world_mobs.test_world_mob_runtime import request


class WujiLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.b=fixture.WujiBoundaries();self.b.setUp();self.addCleanup(self.b.doCleanups)
        self.x=self.b.x;self.w=self.b.w

    def poll(self,owner):Driver.player_poll(self.x,owner)

    def test_bare_1004_buff_does_not_grant_actual_knockup(self):
        x=self.x;x.duel();Driver.buff(x,x.b,1004)
        self.assertNotIn('player_knockup',x.b.call(lambda:x.casts.snapshots[x.b.c.player_combat.lease.token].context))
        self.b.rejected()

    def test_paid_cast_cannot_switch_to_reconnected_target(self):
        x=self.x;self.w.ready();self.w.cast();before=x.a.state()['powers']
        old=x.b;old.close();x.b=ConnectionOwner(x,old.role,old.x);x.addCleanup(x.b.close)
        x.flush(2);self.assertIsNot(x.b.e,old.e)
        for _ in range(4):x.ground();x.flush();x.advance(.1)
        self.assertFalse(self.w.jobs());self.assertEqual(x.a.state()['powers'][9],before[9])

    def test_committed_hit_late_ack_after_disconnect_rewards_once(self):
        x=self.x;self.w.ready();before=x.a.state()['powers'][9][0];job=self.b.submitted()
        self.poll(x.b);self.assertTrue(job.target_committed);self.assertEqual(x.a.state()['powers'][9][0],before)
        saved=x.b.store.path.read_bytes();path=x.b.store.path;x.b.close();x.now+=6
        self.poll(x.a);self.assertEqual(job.status,'settled');self.assertEqual(x.a.state()['powers'][9][0],before+10)
        state=x.a.state();self.poll(x.a);self.assertEqual(x.a.state(),state);self.assertEqual(path.read_bytes(),saved)

    def test_slow_store_source_pose_retirement_keeps_committed_hit(self):
        x=self.x;self.w.ready();before=x.a.state()['powers'][9][0];job=self.b.submitted()
        entered=threading.Event();release=threading.Event();original=x.b.store._commit
        def blocked(draft):
            entered.set()
            if not release.wait(30):raise AssertionError('无迹测试释放Store超时')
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
        x.flush(3);self.assertEqual(job.status,'settled');self.assertTrue(job.ack.accepted,job.ack)
        self.assertEqual(x.a.state()['powers'][9][0],before+10)

    def test_1001cm_target_rejected_before_payment(self):
        x=self.x;self.w.ready();x.b.x=x.a.x+1001;x.b.call(x.b.sample);x.flush(2);self.b.rejected()

    def test_pending_pursuit_target_movement_does_not_use_old_ground(self):
        x=self.x;self.w.ready();self.w.cast();x.a.pump();before=x.a.state()['powers'][9]
        self.assertTrue(x.a.call(lambda:bool(x.a.e._career_motion_bridge.rows)))
        until=x.now+1.1
        while x.now<until:
            x.now=min(until,x.now+.4)
            for owner in(x.a,x.b):
                owner.call(owner.sample);owner.call(lambda owner=owner:owner.c.fashion_youyu.publish_current())
        x.b.x+=50;x.b.call(x.b.sample);x.b.call(lambda:x.b.c.fashion_youyu.publish_current())
        x.ground();x.flush(3)
        self.assertFalse(self.w.jobs());self.assertEqual(x.a.state()['powers'][9],before)
        failures=x.a.call(lambda:x.a.e._career_motion_bridge.failures)
        self.assertTrue(any('落点改变'in f['error']for f in failures),failures)

    def test_paid_pursuit_cannot_cross_duel_finish(self):
        x=self.x;self.w.ready();self.w.cast();before=x.a.state()['powers'][9]
        x.a.call(lambda:x.service.relations.finish(x.a.c.player_combat.lease))
        x.ground();x.flush(3)
        self.assertFalse(self.w.jobs());self.assertEqual(x.a.state()['powers'][9],before)

    def test_real_xp_tick_and_expired_knockup_preserve_pending_pursuit(self):
        x=self.x;self.w.ready();self.w.cast();x.a.pump()
        original=x.a.call(lambda:next(iter(x.a.e._career_motion_bridge.service.jobs.values())))
        before=x.a.state()['powers'][4][0];until=x.now+2.01
        while x.now<until:
            x.now=min(until,x.now+.4)
            for owner in(x.a,x.b):
                owner.call(owner.sample);owner.call(lambda owner=owner:owner.c.fashion_youyu.publish_current())
            for packet in x.a.call(lambda:x.a.c.active[1].power4.poll()):x.a.send(packet)
        self.assertGreater(x.a.state()['powers'][4][0],before)
        job=self.w.finish();self.assertTrue(job.ack.accepted,job.ack)
        self.assertEqual(x.a.call(lambda:x.a.e._career_motion_bridge.failures),[])
        rebased=x.a.call(lambda:x.a.e._career_motion_bridge.service.rebased[id(original)][1])
        self.assertEqual(rebased.commit_deadline,original.commit_deadline)

    def test_unreceipted_resource_write_does_not_rebase_expired_pursuit(self):
        x=self.x;self.w.ready();self.w.cast();x.a.pump();until=x.now+1.1
        original=x.a.call(lambda:next(iter(x.a.e._career_motion_bridge.service.jobs.values())))
        old=original.target.relation
        grants=x.a.call(lambda:set(old.service.grants))
        phase_relation={k:v for k,v in original.authority.phase.items()if k=='player_motion_relation'}
        while x.now<until:
            x.now=min(until,x.now+.4)
            for owner in(x.a,x.b):
                owner.call(owner.sample);owner.call(lambda owner=owner:owner.c.fashion_youyu.publish_current())
        def change():
            draft=copy.deepcopy(x.a.store.state);cur,mx=draft.powers[4];draft.powers[4]=(cur+1,mx)
            x.a.store._commit(draft);x.a.effect.powers[4]=draft.powers[4]
        x.a.call(change);before=x.a.state()['powers'][9];hp=x.b.state()['hp']
        x.ground();x.flush(3)
        self.assertFalse(self.w.jobs());self.assertEqual(x.a.state()['powers'][9],before)
        self.assertEqual(x.b.state()['hp'],hp)
        failures=x.a.call(lambda:x.a.e._career_motion_bridge.failures)
        self.assertTrue(any(f['error']=='Original motion controller/Store changed'for f in failures),failures)
        self.assertTrue(x.a.call(lambda:old.service.grants.get(old.token)is old))
        self.assertTrue(x.a.call(lambda:x.a.c.player_combat.relations.get(x.b.e.actor)is old))
        self.assertEqual(x.a.call(lambda:set(old.service.grants)),grants)
        self.assertEqual({k:v for k,v in original.authority.phase.items()if k=='player_motion_relation'},phase_relation)

    def test_paid_pursuit_target_liyuan_zero_damage_hit_still_gains_yin(self):
        x=self.x;self.w.ready();self.w.cast();before=x.a.state()['powers'][9][0]
        x.b.dispatch(request(18106001,1320,0,actor=x.b.e.actor,direction=0.))
        self.assertTrue(x.b.call(lambda:x.b.c.world_mobs.casts.get((18106001,1320),{}).get('charged')),x.b.events[-8:])
        job=self.w.finish();self.assertTrue(job.ack.accepted,job.ack)
        self.assertTrue(job.ack.value['hit']);self.assertEqual(job.ack.value['plan']['damage'],0)
        self.assertEqual(x.a.state()['powers'][9][0],before+10)

    def test_unowned_longzhu_lease_cannot_rebase_paid_pursuit(self):
        from native_career_effects import POLICY as EFFECTS_POLICY
        x=self.x;self.w.ready();self.w.cast();x.a.pump()
        def forge():
            state=copy.deepcopy(x.a.e.state)
            state.setdefault('status',{}).setdefault('career_effect_leases',{})[
                str(x.a.e.actor)+':zhenwu.longzhu.external_defense']=dict(
                    target=x.a.e.actor,until=x.now+6,source=18106001,scope=x.a.e.scope,generation=None,
                    modifiers={'external_defense_multiplier':.91},kind='stats',
                    policy=EFFECTS_POLICY)
            x.a.e.state=state
        x.a.call(forge);x.ground();x.flush(3)
        self.assertFalse(self.w.jobs())
        self.assertTrue(x.a.call(lambda:x.a.e._career_motion_bridge.failures))


class WujiQishaLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.q=fixture.WujiQishaTests();self.q.setUp();self.addCleanup(self.q.doCleanups)
        self.x=self.q.x;self.w=self.q.w

    def test_committed_qisha_ack_survives_disconnect_without_new_eligibility(self):
        x=self.x;self.q.q.d.body();self.q.q.cast_target(11161101)
        self.q.q.d.driver();x.a.pump();job=self.q.q.d.jobs()[0]
        Driver.player_poll(x,x.b);self.assertTrue(job.target_committed)
        old=x.b;old.close();x.now+=6;Driver.player_poll(x,x.a)
        self.assertEqual(job.status,'settled');self.assertEqual(x.a.state()['powers'][10][0],1)
        self.assertLess(self.q.q.eligible()['until'],x.now)
        x.b=ConnectionOwner(x,old.role,old.x);x.addCleanup(x.b.close);x.flush(2)
        fixture.WujiBoundaries.rejected(self)

    def test_tampered_committed_qisha_ack_cannot_admit_wuji(self):
        job=self.q.ready();old=job.ack.value['target_facts']['target_super_armor']
        job.ack.value['target_facts']['target_super_armor']=False
        try:fixture.WujiBoundaries.rejected(self)
        finally:job.ack.value['target_facts']['target_super_armor']=old


if __name__=='__main__':unittest.main()
