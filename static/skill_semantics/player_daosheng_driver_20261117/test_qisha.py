"""七杀原诀要、受方实际施法与同次驱影ACK；仅临时角色与Store。"""
import unittest
from static.skill_semantics.player_daosheng_driver_20261117.test_main import DaoshengDriverTests
from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
from static.skill_semantics.test_player_combat_session import ConnectionOwner
from static.world_mobs.test_world_mob_runtime import request
from native_role_store import save_roles
import native_player_combat_control as control


class QishaTests(unittest.TestCase):
    def setUp(self):
        self.d=DaoshengDriverTests();self.d.setUp();self.addCleanup(self.d.doCleanups)
        self.x=self.d.x;select_knack(self.x,44503,18105200)

    def eligible(self):
        x=self.x
        return x.a.state()['entry']['career_semantics']['0']['statuses'].get('wuji_eligible:'+str(x.b.e.actor))

    def cast_target(self,root):
        x=self.x
        x.b.dispatch(request(root,1200,0,actor=x.b.e.actor,direction=0.));x.flush(2)
        self.assertTrue(x.b.call(lambda:x.b.e.last_result['accepted']),x.b.events[-8:])

    def shadow(self):
        self.d.driver();job=self.d.finish();self.assertTrue(job.ack.accepted,job.ack)
        return job

    def test_plain_target_ack_explicitly_false_never_grants_qisha(self):
        self.d.body();job=self.shadow()
        self.assertFalse(job.ack.value['target_facts']['target_super_armor'])
        self.assertIsNone(self.eligible())
        self.assertEqual(self.x.a.state()['powers'][10][0],1)

    def test_liyuan_zero_damage_immune_is_not_superarmor(self):
        self.d.body();x=self.x
        x.a.x=x.b.x-401;x.advance(.01)
        self.cast_target(18106001);job=self.shadow()
        facts=job.ack.value['target_facts']
        self.assertTrue(job.ack.value['hit']);self.assertEqual(job.ack.value['plan']['damage'],0)
        self.assertTrue(facts['target_control_immune']);self.assertFalse(facts['target_super_armor'])
        self.assertIsNone(self.eligible());self.assertEqual(self.x.a.state()['powers'][10][0],1)
        self.assertFalse(x.b.call(lambda:control.controlled(x.b.e,state=x.b.e.state,scope=x.b.e.scope,now=x.now)))

    def wanxiang(self):
        x=self.x;x.b.close()
        role=dict(x.b.role,actor_id=x.b.role['actor_id']+100,career=13,name='七杀霸体验证')
        save_roles(x.f.root/'offline_roles.json',[x.a.role,role])
        x.b=ConnectionOwner(x,role,10100);x.addCleanup(x.b.close)
        x.sent[role['actor_id']]=[];x.flush(2);x.target_hp(800000,1000000)
        x.b.call(lambda:x.b.effect.powers.update({3:(10000,10000)}));x.flush(2)

    def test_paid_wanxiang_core_armor_grants_same_target_five_second_qualification(self):
        self.wanxiang();self.d.body();self.cast_target(11161101)
        x=self.x
        self.assertTrue(any(r['kind']=='superarmor'for r in x.b.state()['entry']['status']['career_effect_leases'].values()))
        self.assertIsNone(self.eligible());job=self.shadow();facts=job.ack.value['target_facts']
        self.assertTrue(facts['target_super_armor']);self.assertTrue(facts['target_control_immune'])
        self.assertEqual(self.eligible()['target'],x.b.e.actor)
        self.assertEqual(self.eligible()['until'],job.ack.value['plan']['quoted_at']+5.)
        self.assertFalse(x.b.call(lambda:control.controlled(x.b.e,state=x.b.e.state,scope=x.b.e.scope,now=x.now)))

    def test_qisha_late_ack_preserves_original_hit_time_without_extending_qualification(self):
        from static.skill_semantics.test_player_combat_weiming_driver import PlayerWeimingDriverTests
        self.wanxiang();self.d.body();self.cast_target(11161101);x=self.x
        self.d.driver();x.a.pump();job=self.d.jobs()[0]
        x.now+=.3
        for owner in(x.a,x.b):owner.call(owner.sample)
        PlayerWeimingDriverTests.player_poll(x,x.b)
        self.assertTrue(job.target_committed);self.assertIsNone(self.eligible())
        quoted=job.ack.value['plan']['quoted_at']
        self.assertGreater(quoted,job.request.payload['source']['facts']['now'])
        x.now+=6
        for owner in(x.a,x.b):owner.call(owner.sample)
        PlayerWeimingDriverTests.player_poll(x,x.a)
        self.assertEqual(job.status,'settled');self.assertEqual(self.eligible()['until'],quoted+5.)
        self.assertLess(self.eligible()['until'],x.now);self.assertEqual(x.a.state()['powers'][10][0],1)


if __name__=='__main__':unittest.main()
