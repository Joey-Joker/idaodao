"""无迹单目标源连接关闭，仅已提交且接受的命中ACK安装一次收益。"""
from dataclasses import replace
import unittest
from unittest.mock import patch
from static.skill_semantics.player_wuji_20261117.test_main import PlayerWujiTests
from static.skill_semantics.player_wuji_20261117.test_boundaries import WujiBoundaries
from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
from static.skill_semantics.test_player_combat_weiming_driver import PlayerWeimingDriverTests as Driver


class WujiSourceCloseTests(unittest.TestCase):
    def setUp(self):
        self.w=PlayerWujiTests();self.w.setUp();self.addCleanup(self.w.doCleanups);self.x=self.w.x
        select_knack(self.x,44703,18114200)

    def test_source_close_settles_committed_single_target_hit_and_ten_yin_once(self):
        x=self.x;self.w.ready();yin=x.a.state()['powers'][9][0];job=WujiBoundaries.submitted(self)
        hp=x.b.state()['hp'];Driver.player_poll(x,x.b)
        self.assertTrue(job.target_committed);self.assertEqual(job.status,'acknowledged')
        self.assertTrue(job.ack.accepted and job.ack.value['hit'],job.ack)
        plan=job.ack.value['plan']
        self.assertEqual(plan['skill_id'],18115201);self.assertEqual(len(plan['hits']),1)
        self.assertGreater(plan['damage'],0);self.assertEqual(hp[0]-x.b.state()['hp'][0],plan['damage'])
        self.assertEqual(x.a.state()['powers'][9][0],yin)
        saved=x.b.state()['file'];effect=x.a.effect
        owner,tx=x.a.call(lambda:(x.a.c.player_combat,x.a.c.player_combat.tx))
        x.a.call(x.a.c.close)
        self.assertTrue(owner.closed);self.assertTrue(tx.closed)
        self.assertEqual(job.status,'settled');self.assertEqual(effect.powers[9][0],yin+10)
        self.assertEqual(x.b.state()['file'],saved)
        x.a.call(lambda:owner.close('disconnect'));x.a.call(tx.close)
        x.a.close();Driver.player_poll(x,x.b)
        self.assertEqual(job.status,'settled');self.assertIsNone(tx.active)
        self.assertEqual(effect.powers[9][0],yin+10);self.assertEqual(x.b.state()['file'],saved)

    def test_source_close_before_receiver_commit_cancels_single_target_without_damage_or_yin(self):
        x=self.x;self.w.ready();yin=x.a.state()['powers'][9][0];job=WujiBoundaries.submitted(self)
        self.assertEqual(job.status,'pending');self.assertFalse(job.target_committed);self.assertIsNone(job.ack)
        before=x.b.state();effect=x.a.effect
        owner,tx=x.a.call(lambda:(x.a.c.player_combat,x.a.c.player_combat.tx))
        x.a.call(x.a.c.close)
        self.assertTrue(owner.closed);self.assertTrue(tx.closed)
        self.assertEqual(job.status,'closed');self.assertFalse(job.target_committed);self.assertIsNone(job.ack)
        self.assertEqual(effect.powers[9][0],yin)
        x.a.call(lambda:owner.close('disconnect'));x.a.call(tx.close)
        Driver.player_poll(x,x.b);x.a.close()
        self.assertEqual(job.status,'closed');self.assertIsNone(tx.active)
        self.assertEqual(x.b.state()['hp'],before['hp']);self.assertEqual(x.b.state()['file'],before['file'])
        self.assertEqual(effect.powers[9][0],yin);self.assertFalse(job.target_committed)

    def test_source_close_after_receiver_rejection_does_not_turn_ack_into_yin(self):
        x=self.x;self.w.ready();yin=x.a.state()['powers'][9][0];job=WujiBoundaries.submitted(self)
        source=job.request.payload['source']['caster'];selection=source['skill_catalog']['nodes']['18115201']['selection']
        x.b.x=int(source['position'][0]+selection['distanceMax'])+1;x.b.call(x.b.sample)
        before=x.b.state();Driver.player_poll(x,x.b)
        self.assertEqual(job.status,'acknowledged');self.assertFalse(job.target_committed);self.assertFalse(job.ack.accepted)
        self.assertIn('超出本段范围',job.ack.error);self.assertEqual(x.a.state()['powers'][9][0],yin)
        effect=x.a.effect
        owner,tx=x.a.call(lambda:(x.a.c.player_combat,x.a.c.player_combat.tx))
        x.a.call(x.a.c.close)
        self.assertTrue(owner.closed);self.assertTrue(tx.closed)
        self.assertEqual(job.status,'closed');self.assertEqual(effect.powers[9][0],yin)
        x.a.call(lambda:owner.close('disconnect'));x.a.call(tx.close)
        x.a.close();Driver.player_poll(x,x.b)
        self.assertEqual(job.status,'closed');self.assertIsNone(tx.active)
        self.assertEqual(x.b.state()['hp'],before['hp']);self.assertEqual(x.b.state()['file'],before['file'])
        self.assertEqual(effect.powers[9][0],yin)

    def test_source_close_settles_committed_single_target_miss_without_yin(self):
        x=self.x;self.w.ready();yin=x.a.state()['powers'][9][0]
        x.a.call(lambda:x.a.c.world_mobs.rng.seed(2));job=WujiBoundaries.submitted(self);before=x.b.state()
        original=x.b.e.modify_combatant
        def evade(combatant,**kw):
            combatant=original(combatant,**kw)
            return replace(combatant,stats=replace(combatant.stats,evasion_rate=100))
        with patch.object(x.b.e,'modify_combatant',side_effect=evade):Driver.player_poll(x,x.b)
        self.assertTrue(job.target_committed);self.assertEqual(job.status,'acknowledged')
        self.assertTrue(job.ack.accepted,job.ack);self.assertFalse(job.ack.value['hit'])
        self.assertEqual(len(job.ack.value['plan']['hits']),1);self.assertEqual(job.ack.value['plan']['damage'],0)
        self.assertEqual(x.b.state()['hp'],before['hp']);self.assertEqual(x.a.state()['powers'][9][0],yin)
        saved=x.b.state()['file'];effect=x.a.effect
        owner,tx=x.a.call(lambda:(x.a.c.player_combat,x.a.c.player_combat.tx))
        x.a.call(x.a.c.close)
        self.assertTrue(owner.closed);self.assertTrue(tx.closed)
        self.assertEqual(job.status,'settled');self.assertEqual(effect.powers[9][0],yin)
        x.a.call(lambda:owner.close('disconnect'));x.a.call(tx.close)
        x.a.close();Driver.player_poll(x,x.b)
        self.assertEqual(job.status,'settled');self.assertIsNone(tx.active)
        self.assertEqual(effect.powers[9][0],yin);self.assertEqual(x.b.state()['hp'],before['hp'])
        self.assertEqual(x.b.state()['file'],saved)


if __name__=='__main__':unittest.main()
