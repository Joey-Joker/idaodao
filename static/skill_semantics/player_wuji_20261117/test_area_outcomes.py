"""无迹七杀真实单目标的命中、拒绝、死亡与受方提交边界。"""
from dataclasses import replace
import unittest
from unittest.mock import patch
from static.skill_semantics.player_wuji_20261117.test_main import PlayerWujiTests,ROOT
from static.skill_semantics.player_wuji_20261117.test_boundaries import WujiBoundaries
from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
from static.skill_semantics.test_player_combat_weiming_driver import PlayerWeimingDriverTests as Driver
from static.world_mobs.test_world_mob_runtime import request
from native_player_combat_transfer import CommittedTransferError
import native_player_combat_receiver as receiver


class WujiAreaOutcomeTests(unittest.TestCase):
    def setUp(self):
        self.w=PlayerWujiTests();self.w.setUp();self.addCleanup(self.w.doCleanups);self.x=self.w.x
        select_knack(self.x,44703,18114200)

    def test_single_target_zero_damage_hit_returns_ten_yin_only_after_ack_once(self):
        x=self.x;self.w.ready();yin=x.a.state()['powers'][9][0]
        job=WujiBoundaries.submitted(self)
        x.b.dispatch(request(18106001,1360,0,actor=x.b.e.actor,direction=0.))
        self.assertTrue(x.b.call(lambda:x.b.c.world_mobs.casts[(18106001,1360)]['charged']),x.b.events[-8:])
        hp=x.b.state()['hp'];self.assertEqual(x.a.state()['powers'][9][0],yin)
        Driver.player_poll(x,x.b)
        self.assertTrue(job.target_committed);self.assertEqual(job.status,'acknowledged')
        self.assertTrue(job.ack.accepted and job.ack.value['hit'],job.ack)
        plan=job.ack.value['plan']
        self.assertEqual(plan['skill_id'],18115201);self.assertEqual(len(plan['hits']),1)
        self.assertTrue(plan['hits'][0]['hit']);self.assertEqual(plan['damage'],0)
        self.assertEqual(x.b.state()['hp'],hp);self.assertEqual(x.a.state()['powers'][9][0],yin)
        Driver.player_poll(x,x.a)
        self.assertEqual(job.status,'settled');self.assertEqual(x.a.state()['powers'][9][0],yin+10)
        saved=x.a.state()['powers'],x.b.state()['hp'],x.b.state()['file']
        Driver.player_poll(x,x.b);Driver.player_poll(x,x.a)
        x.a.dispatch(request(ROOT,1300,x.b.e.actor,actor=x.a.e.actor,direction=0.));x.flush(2)
        self.assertEqual((x.a.state()['powers'],x.b.state()['hp'],x.b.state()['file']),saved)
        self.assertEqual(self.w.jobs(),[job])

    def test_single_target_miss_store_retry_preserves_hp_and_awards_no_yin(self):
        x=self.x;self.w.ready();yin=x.a.state()['powers'][9][0]
        x.a.call(lambda:x.a.c.world_mobs.rng.seed(2));job=WujiBoundaries.submitted(self);before=x.b.state()
        original=x.b.e.modify_combatant
        def evade(combatant,**kw):
            combatant=original(combatant,**kw)
            return replace(combatant,stats=replace(combatant.stats,evasion_rate=100))
        prepare=receiver.prepare;proposals=[]
        def quoted(*args,**kwargs):
            draft=prepare(*args,**kwargs);proposals.append(draft.store)
            return draft
        with patch.object(receiver,'prepare',side_effect=quoted),patch.object(x.b.store,'_commit',wraps=x.b.store._commit)as commit:
            with patch.object(x.b.e,'modify_combatant',side_effect=evade):
                with patch.object(x.b.store,'_commit',side_effect=OSError('单体无迹未命中受方Store失败'))as failed_commit:
                    Driver.player_poll(x,x.b)
                    failed_commit.assert_called_once()
                self.assertEqual(job.status,'pending');self.assertEqual(commit.call_count,0)
                self.assertFalse(job.target_committed);self.assertIsNone(job.ack)
                self.assertEqual(x.b.state()['file'],before['file']);self.assertEqual(x.b.state()['hp'],before['hp'])
                self.assertEqual(x.a.state()['powers'][9][0],yin)
                x.now+=.26
                for owner in(x.a,x.b):owner.call(owner.sample)
                Driver.player_poll(x,x.b)
            self.assertTrue(job.target_committed);self.assertEqual(job.status,'acknowledged')
            self.assertTrue(job.ack.accepted,job.ack);self.assertFalse(job.ack.value['hit'])
            self.assertEqual(len(job.ack.value['plan']['hits']),1)
            self.assertEqual(job.ack.value['plan']['damage'],0)
            self.assertEqual(x.b.state()['hp'],before['hp']);self.assertEqual(x.a.state()['powers'][9][0],yin)
            Driver.player_poll(x,x.a)
            self.assertEqual(job.status,'settled');self.assertEqual(x.a.state()['powers'][9][0],yin)
            saved=x.a.state()['powers'],x.b.state()['hp'],x.b.state()['file']
            Driver.player_poll(x,x.b);Driver.player_poll(x,x.a)
            self.assertEqual((x.a.state()['powers'],x.b.state()['hp'],x.b.state()['file']),saved)
            self.assertEqual(self.w.jobs(),[job])
            self.assertEqual(sum(any(call.args[0]is proposed for proposed in proposals)
                for call in commit.call_args_list),1)
        # 全会话轮询还会提交普通职业tick，单独核对重放不改变战斗结果。
        x.a.dispatch(request(ROOT,1300,x.b.e.actor,actor=x.a.e.actor,direction=0.));x.flush(2)
        self.assertEqual((x.a.state()['powers'],x.b.state()['hp'],x.b.state()['file']),saved)
        self.assertEqual(self.w.jobs(),[job])

    def test_receiver_requotes_outside_original_single_target_range_and_rejects_without_yin(self):
        x=self.x;self.w.ready();yin=x.a.state()['powers'][9][0];job=WujiBoundaries.submitted(self)
        source=job.request.payload['source']['caster'];selection=source['skill_catalog']['nodes']['18115201']['selection']
        x.b.x=int(source['position'][0]+selection['distanceMax'])+1;x.b.call(x.b.sample)
        before=x.b.state()
        with patch.object(x.b.store,'_commit',wraps=x.b.store._commit)as commit:
            Driver.player_poll(x,x.b);self.assertEqual(commit.call_count,0)
        self.assertEqual(job.status,'acknowledged');self.assertFalse(job.target_committed)
        self.assertFalse(job.ack.accepted);self.assertIn('超出本段范围',job.ack.error)
        self.assertEqual(x.b.state()['file'],before['file']);self.assertEqual(x.b.state()['hp'],before['hp'])
        self.assertEqual(x.a.state()['powers'][9][0],yin)
        Driver.player_poll(x,x.a)
        self.assertEqual(job.status,'settled');self.assertEqual(x.a.state()['powers'][9][0],yin)
        saved=x.a.state()['powers'],x.b.state()['hp'],x.b.state()['file']
        Driver.player_poll(x,x.b);Driver.player_poll(x,x.a)
        self.assertEqual((x.a.state()['powers'],x.b.state()['hp'],x.b.state()['file']),saved)
        self.assertEqual(self.w.jobs(),[job])

    def test_public_war_lethal_single_target_ack_after_receiver_disconnect_rewards_once(self):
        x=self.x;x.declare_public_war();x.cast(1101);self.assertTrue(x.settle(1101).ack.accepted)
        self.w.d.driver(target=0);self.assertTrue(self.w.d.finish().ack.accepted)
        x.target_hp(1,1000000);yin=x.a.state()['powers'][9][0];job=WujiBoundaries.submitted(self)
        Driver.player_poll(x,x.b)
        self.assertTrue(job.target_committed);self.assertEqual(job.status,'acknowledged')
        self.assertTrue(job.ack.accepted and job.ack.value['hit'],job.ack)
        plan=job.ack.value['plan']
        self.assertEqual(plan['receiver_policy'],'family free war');self.assertEqual(plan['skill_id'],18115201)
        self.assertEqual(len(plan['hits']),1);self.assertEqual(tuple(plan['expected_hp']),(1,1000000))
        self.assertTrue(plan['killed']);self.assertFalse(plan['duel_defeat']);self.assertTrue(job.ack.value['defeat'])
        self.assertEqual(plan['damage'],1);self.assertEqual(x.b.state()['hp'][0],0)
        self.assertEqual(x.a.state()['powers'][9][0],yin)
        path=x.b.store.path;saved=path.read_bytes();x.b.close();x.now+=6
        Driver.player_poll(x,x.a)
        self.assertEqual(job.status,'settled');self.assertEqual(x.a.state()['powers'][9][0],yin+10)
        after=x.a.state();Driver.player_poll(x,x.a)
        self.assertEqual(x.a.state(),after);self.assertEqual(path.read_bytes(),saved)
        self.assertEqual(self.w.jobs(),[job])

    def test_receiver_post_store_install_fault_retains_single_hit_and_never_requotes(self):
        x=self.x;self.w.ready();yin=x.a.state()['powers'][9][0];job=WujiBoundaries.submitted(self)
        before=x.b.state()
        with patch.object(x.b.store,'_commit',wraps=x.b.store._commit)as commit,patch.object(receiver,'prepare',wraps=receiver.prepare)as quote:
            with patch.object(receiver.pipeline,'committed',side_effect=RuntimeError('单体无迹受方Store后安装故障')):
                with self.assertRaisesRegex(CommittedTransferError,'单体无迹受方Store后安装故障'):
                    Driver.player_poll(x,x.b)
            self.assertTrue(job.target_committed);self.assertEqual(job.status,'target_fault');self.assertIsNone(job.ack)
            self.assertLess(x.b.state()['hp'][0],before['hp'][0]);saved=x.b.state()['file']
            self.assertNotEqual(saved,before['file']);self.assertEqual(x.a.state()['powers'][9][0],yin)
            with self.assertRaisesRegex(CommittedTransferError,'禁止重放'):Driver.player_poll(x,x.b)
            with self.assertRaisesRegex(CommittedTransferError,'禁止重放'):Driver.player_poll(x,x.a)
            self.assertEqual(commit.call_count,1);self.assertEqual(quote.call_count,1)
        self.assertEqual(x.b.state()['file'],saved);self.assertEqual(x.a.state()['powers'][9][0],yin)
        self.assertEqual(self.w.jobs(),[job])


if __name__=='__main__':unittest.main()
