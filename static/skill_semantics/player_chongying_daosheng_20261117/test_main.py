"""冲盈道生实际双Coordinator原入口、付费、范围与受方压制。"""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics.player_daosheng_20261117 import test_main as fixture
from static.skill_semantics.player_chongying_20261117.test_player_chongying import arm_request,CHONGYING
from static.world_mobs.test_world_mob_runtime import request
from native_player_combat_skills import DAOSHENG
from native_player_combat_daosheng import RECEIPT
import native_player_combat_control as control


class ChongyingDaoshengTests(unittest.TestCase):
    def setUp(self):
        self.x=fixture.PlayerDaoshengTests();self.x.setUp();self.addCleanup(self.x.doCleanups)
        self.x.target_hp(80000)

    def ready(self,distance,armed=True):
        x=self.x;x.b.call(lambda:setattr(x.b,'x',10000+distance));x.b.call(x.b.sample)
        x.b.call(lambda:x.b.effect.powers.update({3:(10000,10000)}))
        x.flush(2);x.duel()
        if armed:
            x.a.dispatch(arm_request(1001,0,x.a.e.actor));x.flush(2)
            self.assertTrue(x.a.call(lambda:x.a.c.world_mobs.casts[(CHONGYING,1001)]['charged']))
            x.advance(.2)

    def verify_hit(self,distance):
        x=self.x;self.ready(distance);before=x.a.state();raw=x.cast(1002)
        self.assertEqual(len(x.service.transfers.jobs),0)
        job=x.settle(1002);plan=job.ack.value['plan'];facts=job.request.payload['source']['facts']
        self.assertTrue(facts['zhenwu_empowered_daosheng']);self.assertEqual(len(facts['daosheng_sequence_sha256']),64)
        self.assertEqual(facts['distance'],distance)
        self.assertGreater(plan['new_dingli'][0],0);self.assertTrue(plan['hits'][0]['hit'])
        self.assertTrue(x.b.call(lambda:control.controlled(x.b.e,state=x.b.e.state,scope=x.b.e.scope,now=x.now)))
        row=x.b.state()['entry']['status']['career_controls'][str(x.b.e.actor)]
        self.assertEqual(row['control'],'suppression');self.assertEqual(row['until'],plan['quoted_at']+2)
        self.assertNotIn('1004',x.b.state()['entry'].get('buffs',{}).get(str(x.b.e.actor),{}))
        self.assertEqual(x.a.state()['powers'][10][0],before['powers'][10][0]-3)
        self.assertEqual(x.a.state()['powers'][9][0],before['powers'][9][0]+10)
        self.assertNotIn('chongying_armed',x.a.state()['entry']['career_semantics']['0']['statuses'])
        self.assertEqual(x.a.call(lambda:x.a.e.stage_row(DAOSHENG,DAOSHENG)['selection']['distanceMax']),2000)
        self.assertEqual(job.request.payload['source']['caster']['skill_catalog']['nodes'][str(DAOSHENG)]['selection']['distanceMax'],2500)
        after=x.a.state();x.a.dispatch(raw);x.flush(2)
        self.assertEqual(x.a.state()['powers'],after['powers']);self.assertEqual(len(x.service.transfers.jobs),1)

    def test_2300cm_paid_single_hit_suppresses_unbroken_target(self):self.verify_hit(2300)
    def test_exact_2500cm_uses_same_paid_range_through_receiver(self):self.verify_hit(2500)

    def test_2501cm_rejected_before_three_yang_payment(self):
        x=self.x;self.ready(2501);before=x.a.state()
        x.a.dispatch(request(DAOSHENG,1003,x.b.e.actor,actor=x.a.e.actor,direction=0.));x.flush(2)
        self.assertNotIn((DAOSHENG,1003),x.a.call(lambda:x.a.c.world_mobs.casts))
        self.assertTrue(any(k=='player_combat_preflight_rejected'and v['spell']==DAOSHENG
            and '范围'in v['reason']for k,v in x.a.events))
        self.assertEqual(x.a.state()['powers'],before['powers']);self.assertEqual(x.a.state()['cooldowns'],before['cooldowns'])
        self.assertIn('chongying_armed',x.a.state()['entry']['career_semantics']['0']['statuses'])
        self.assertFalse(x.service.transfers.jobs)

    def test_ordinary_2001cm_rejected_without_payment(self):
        x=self.x;self.ready(2001,False);before=x.a.state()
        x.a.dispatch(request(DAOSHENG,1004,x.b.e.actor,actor=x.a.e.actor,direction=0.));x.flush(2)
        self.assertNotIn((DAOSHENG,1004),x.a.call(lambda:x.a.c.world_mobs.casts))
        self.assertTrue(any(k=='player_combat_preflight_rejected'and v['spell']==DAOSHENG
            and '范围'in v['reason']for k,v in x.a.events))
        self.assertEqual(x.a.state()['powers'],before['powers']);self.assertFalse(x.service.transfers.jobs)

    def test_slow_store_retains_paid_empowerment_and_starts_full_control_after_install(self):
        x=self.x;self.ready(2300);before=x.a.state();x.cast(1005)
        for _ in range(10):
            x.ground();x.a.pump()
            if x.service.transfers.jobs:break
        self.assertEqual(len(x.service.transfers.jobs),1)
        job=next(iter(x.service.transfers.jobs.values()));original=x.b.store._commit
        def slow(draft):
            result=original(draft)
            if job.status=='target_committing'and not job.target_committed:x.now+=6.1
            return result
        with patch.object(x.b.store,'_commit',side_effect=slow):x.b.pump()
        installed_at=x.now
        for owner in(x.a,x.b):owner.call(owner.sample)
        x.flush(3)
        self.assertEqual(job.status,'settled');self.assertTrue(job.ack.accepted)
        row=x.b.state()['entry']['status']['career_controls'][str(x.b.e.actor)]
        self.assertEqual(row['until'],installed_at+2)
        self.assertGreater(job.ack.value['plan']['new_dingli'][0],0)
        self.assertEqual(x.a.state()['powers'][10][0],before['powers'][10][0]-3)
        self.assertEqual(x.a.state()['powers'][9][0],before['powers'][9][0]+10)
        x.advance(1.9)
        self.assertTrue(x.b.call(lambda:control.controlled(x.b.e,state=x.b.e.state,scope=x.b.e.scope,now=x.now)))
        x.advance(.11)
        self.assertFalse(x.b.call(lambda:control.controlled(x.b.e,state=x.b.e.state,scope=x.b.e.scope,now=x.now)))

    def test_actual_miss_keeps_paid_cost_but_no_suppression_or_yin(self):
        x=self.x
        def lower():
            profile=copy.deepcopy(x.a.c.profile);profile['fight'][37]=0
            return x.a.c.sync_shenbing_profile(profile)
        for packet in x.a.call(lower):x.a.send(packet)
        self.ready(2300);x.a.call(lambda:x.a.c.world_mobs.rng.seed(23));before=x.a.state()
        x.cast(1006);job=x.settle(1006)
        self.assertFalse(job.ack.value['plan']['hits'][0]['hit'])
        self.assertEqual(x.a.state()['powers'][10][0],before['powers'][10][0]-3)
        self.assertEqual(x.a.state()['powers'][9],before['powers'][9])
        self.assertFalse(x.b.call(lambda:control.controlled(x.b.e,state=x.b.e.state,scope=x.b.e.scope,now=x.now)))

    def test_paid_liyuan_prevents_empowered_suppression_and_drinking_stays_bound(self):
        x=self.x;x.target_hp(20000);self.ready(2300)
        x.b.dispatch(request(18106001,1007,0,actor=x.b.e.actor,direction=0.));x.flush(3)
        self.assertTrue(x.b.call(lambda:x.b.e.last_result['accepted']));before=x.a.state()
        x.cast(1008);job=x.settle(1008);plan=job.ack.value['plan']
        self.assertTrue(plan['hits'][0]['hit']);self.assertEqual(plan['damage'],0)
        self.assertTrue(plan[RECEIPT]['triggered']);self.assertTrue(plan['hits'][0]['critical'])
        self.assertTrue(job.ack.value['target_facts']['target_control_immune'])
        self.assertFalse(x.b.call(lambda:control.controlled(x.b.e,state=x.b.e.state,scope=x.b.e.scope,now=x.now)))
        self.assertEqual(x.a.state()['powers'][9][0],before['powers'][9][0]+10)


if __name__=='__main__':unittest.main()
