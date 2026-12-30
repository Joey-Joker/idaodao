"""道生已付款本体ACK之后的一次驱影：实际socket与临时受方Store。"""
import unittest
from static.skill_semantics.player_daosheng_20261117 import test_main as fixture
from static.skill_semantics.player_chongying_20261117.test_player_chongying import arm_request
from static.skill_semantics.test_player_combat_session import start_xiaoye
from static.skill_semantics.test_player_combat_weiming_driver import PlayerWeimingDriverTests
from native_player_combat_skills import DAOSHENG,DRIVER
import native_player_combat_control as control


class DaoshengDriverTests(unittest.TestCase):
    def setUp(self):
        self.x=fixture.PlayerDaoshengTests();self.x.setUp();self.addCleanup(self.x.doCleanups)
        x=self.x;x.target_hp(800000,1000000)
        x.a.call(lambda:x.a.effect.powers.update({9:(70,100),10:(0,3)}))
        x.b.call(lambda:x.b.effect.powers.update({3:(10000,10000)}))

    def body(self,armed=False):
        x=self.x;x.duel()
        if armed:
            x.a.call(lambda:x.a.effect.powers.update({10:(3,3)}))
            x.a.dispatch(arm_request(1100,0,x.a.e.actor));x.flush(2)
        x.cast(1101);return x.settle(1101)

    def driver(self,flow=1102,target=None):return PlayerWeimingDriverTests.driver(self.x,flow,target)
    def jobs(self):return PlayerWeimingDriverTests.driver_jobs(self.x)

    def finish(self):
        x=self.x
        for _ in range(12):
            x.advance(.2);x.flush()
            jobs=self.jobs()
            if jobs and jobs[-1].status=='settled':return jobs[-1]
        self.fail(([(j.status,j.ack)for j in self.jobs()],x.a.events[-8:]))

    def verify(self,armed=False):
        x=self.x;body=self.body(armed);before=x.a.state();raw,_=self.driver(target=0)
        self.assertEqual(x.a.state()['powers'][9][0],before['powers'][9][0]-50)
        job=self.finish();self.assertTrue(job.ack.accepted);plan=job.ack.value['plan']
        self.assertEqual(len(self.jobs()),1);self.assertEqual(plan['skill_id'],DAOSHENG)
        self.assertEqual(job.request.payload['driver']['parent'],DAOSHENG)
        self.assertTrue(plan['hits'][0]['hit']);self.assertEqual(job.ack.value['source_modifiers']['damage_factor'],.5)
        self.assertEqual(job.request.payload['source']['caster']['attack_source_actor'],0)
        self.assertEqual(x.a.state()['powers'][10][0],before['powers'][10][0]+1)
        self.assertEqual(x.a.state()['powers'][9][0],before['powers'][9][0]-50)
        def lives():return {r['control']:r for _,r in control._lives(x.b.e,x.b.e.state,x.b.e.scope,x.now)}
        self.assertIn('knockup',x.b.call(lives))
        self.assertEqual(x.b.state()['entry']['buffs'][str(x.b.e.actor)]['1004']['source'],x.a.e.actor)
        self.assertEqual(x.b.call(lives)['knockup']['source'],DRIVER)
        if armed:self.assertIn('suppression',x.b.call(lives))
        before_repeat=(x.a.state()['powers'],x.b.state()['hp']);x.a.dispatch(raw);x.flush(3)
        self.assertEqual((x.a.state()['powers'],x.b.state()['hp']),before_repeat);self.assertEqual(len(self.jobs()),1)

    def test_ordinary_parent_one_half_hit_once_yang_and_receiver_knockup(self):self.verify()
    def test_empowered_parent_preserves_suppression_and_adds_knockup(self):self.verify(True)

    def test_xiaoye_daosheng_and_driver_share_enemy_damage_settlement(self):
        x = self.x
        start_xiaoye(x)
        hp_before = x.b.state()['hp'][0]
        x.cast(1101)
        body = x.settle(1101)
        self.assertTrue(body.ack.accepted)
        hp_after_body = x.b.state()['hp'][0]
        self.assertLess(hp_after_body, hp_before)
        self.driver(target=0)
        job = self.finish()
        self.assertTrue(job.ack.accepted, job.ack)
        self.assertEqual(job.request.payload['driver']['parent'], DAOSHENG)
        hp_after_driver = x.b.state()['hp'][0]
        self.assertLess(hp_after_driver, hp_after_body)
        self.assertEqual(x.a.call(lambda: x.a.c.social.xiaoye_final_rank().factions[0].total), hp_before - hp_after_driver)


if __name__=='__main__':unittest.main()
