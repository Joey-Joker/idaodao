"""云台三落通过原输入、真实连接与临时Store验证范围及命中奖励。"""
import copy
import unittest
from unittest.mock import patch

from native_taibai_mechanics import YUNTAI, HUIFENG
from native_player_combat_skills import LEAVES
from static.skill_semantics import test_player_combat_session as session
from static.skill_semantics import test_player_combat_guixuan as guild
from static.skill_semantics.test_player_combat_heguang_driver import HeguangDriverTests
from static.skill_semantics.player_wuji_20261117.test_area import WujiAreaTests
from static.world_mobs.test_world_mob_runtime import request


class YuntaiPlayerTests(unittest.TestCase):
    def setUp(self):
        self.x = x = session.PlayerCombatSessionTests()
        x.setUp(careers=(1, 0))
        self.addCleanup(x.doCleanups)
        self.deadline = x.now + 60

        def ready():
            profile = copy.deepcopy(x.a.c.profile)
            profile['fight'][37] = 100000
            packets = x.a.c.sync_shenbing_profile(profile)
            x.a.effect.powers[9] = (0, 5)
            x.a.c.world_mobs.cooldowns[HUIFENG] = self.deadline
            return packets

        for packet in x.a.call(ready):
            x.a.send(packet)
        HeguangDriverTests().set_target_health(x.b)
        x.flush(2)

    def jobs(self, flow):
        return [job for job in self.x.service.transfers.jobs.values()
                if job.request.key.startswith(f'taibai-yuntai:{flow}:')]

    def cast(self, flow, *, extra=(), target=None):
        x = self.x
        raw = request(YUNTAI, flow, x.b.e.actor if target is None else target,
                      actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        result = x.a.call(lambda: x.a.e.last_result)
        self.assertEqual((result.get('accepted'), result.get('spell'), result.get('flow')),
                         (True, YUNTAI, flow), (result, x.a.events[-6:]))
        x.advance(.9, extra=extra)
        x.flush(8, extra=extra)
        return raw

    def test_three_actual_inputs_apply_original_leaves_cooldown_and_final_sword_once(self):
        x = self.x
        x.duel()
        for index, reduction in enumerate((1, 2, 4)):
            raw = self.cast(4610 + index)
            job, = self.jobs(4610 + index)
            self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'], job)
            self.assertEqual(job.ack.value['plan']['skill_id'], LEAVES[YUNTAI][index])
            self.assertEqual(job.request.payload['source']['facts']['input_segment'], index + 1)
            self.assertEqual(x.a.state()['cooldowns'][HUIFENG], self.deadline - reduction)
            self.assertEqual(x.a.state()['powers'][9], (int(index == 2), 5))
            before = x.b.state()['hp'], x.a.state()['powers'][9], x.a.state()['cooldowns'][HUIFENG]
            x.a.dispatch(raw)
            x.flush(3)
            self.assertEqual((x.b.state()['hp'], x.a.state()['powers'][9], x.a.state()['cooldowns'][HUIFENG]), before)

    def test_slow_source_payments_keep_all_three_player_inputs(self):
        x = self.x
        x.duel()
        commit = x.a.store._commit

        def refresh(owner):
            owner.sample()
            self.assertTrue(owner.c.fashion_youyu.publish_current())

        for index, delay in enumerate((3.25, 3.25, 0.)):
            def slow_save(draft):
                # 前两式在同一回复内分别保存付款和首击。只给付款加延迟。
                if save.call_count == 1 and delay:
                    x.now += delay
                    x.b.call(lambda: refresh(x.b))
                    refresh(x.a)
                return commit(draft)

            flow = 4664 + index
            raw = request(YUNTAI, flow, x.b.e.actor, actor=x.a.e.actor, direction=0.)
            with patch.object(x.a.store, '_commit', side_effect=slow_save) as save:
                x.a.dispatch(raw)
            self.assertEqual(save.call_count, (2, 2, 1)[index])
            own = x.a.state()['entry']['buffs'][str(x.a.e.actor)]
            self.assertAlmostEqual(own['1002']['until'], x.now+(0.8, 0.8, 1.18)[index])
            accepted = x.a.call(lambda: x.a.e.last_result)
            self.assertEqual((accepted.get('accepted'), accepted.get('flow')), (True, flow), accepted)
            x.advance(.9)
            x.flush(8)
            job, = self.jobs(flow)
            self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'])
            self.assertEqual(job.ack.value['plan']['skill_id'], LEAVES[YUNTAI][index])
            self.assertEqual(x.a.state()['cooldowns'][HUIFENG], self.deadline - (1, 2, 4)[index])
            self.assertEqual(x.a.state()['powers'][9], (int(index == 2), 5))

    def test_final_receiver_save_retry_grants_rewards_after_commit(self):
        x = self.x
        x.duel()
        self.cast(4620)
        self.cast(4621)
        before = x.b.state()['hp'], x.b.store.path.read_bytes()
        with patch.object(x.b.store, '_commit', side_effect=OSError('云台第三式受方写盘暂缓')):
            self.cast(4622)
            job, = self.jobs(4622)
            self.assertFalse(job.target_committed)
            self.assertEqual((x.b.state()['hp'], x.b.store.path.read_bytes()), before)
            self.assertEqual(x.a.state()['cooldowns'][HUIFENG], self.deadline - 2)
            self.assertEqual(x.a.state()['powers'][9], (0, 5))
        x.advance(.26)
        x.flush(8)
        self.assertTrue(job.target_committed and job.ack.accepted)
        self.assertEqual(x.a.state()['cooldowns'][HUIFENG], self.deadline - 4)
        self.assertEqual(x.a.state()['powers'][9], (1, 5))

    def test_final_miss_grants_no_cooldown_or_sword(self):
        x = self.x
        x.duel()
        self.cast(4630)
        self.cast(4631)
        x.b.x = x.a.x + 1000
        x.b.call(x.b.sample)
        x.flush(2)
        before = x.b.state()['hp']
        self.cast(4632)
        self.assertEqual(self.jobs(4632), [])
        self.assertEqual(x.b.state()['hp'], before)
        self.assertEqual(x.a.state()['cooldowns'][HUIFENG], self.deadline - 2)
        self.assertEqual(x.a.state()['powers'][9], (0, 5))

    def test_public_two_players_and_npc_share_each_input_reward(self):
        x = self.x
        self.wall, guilds = x.declare_public_war()
        self.roles = [x.a.role, x.b.role]
        rival = guild.GuixuanPublicWarTests.member(self, x.b.e.actor + 1, x.b, guilds[1], 160)
        HeguangDriverTests().set_target_health(rival)
        extra = (rival,)
        area = WujiAreaTests()
        area.x = x
        mob, = area.spawn(((x.a.x + 250, 3000),), hp=50000).values()
        x.flush(3, extra=extra)
        x.a.call(lambda: x.a.c.world_mobs.cooldowns.update({HUIFENG: self.deadline}))
        for index, reduction in enumerate((1, 2, 4)):
            before = x.a.state()['mobs']['mobs'][mob]['hp'][0]
            self.cast(4640 + index, extra=extra, target=0)
            jobs = self.jobs(4640 + index)
            self.assertEqual({j.request.target.actor for j in jobs}, {x.b.e.actor, rival.e.actor})
            self.assertTrue(all(j.target_committed and j.ack.accepted and j.ack.value['hit'] for j in jobs))
            self.assertLess(x.a.state()['mobs']['mobs'][mob]['hp'][0], before)
            self.assertEqual(x.a.state()['cooldowns'][HUIFENG], self.deadline - reduction)
            self.assertEqual(x.a.state()['powers'][9], (int(index == 2), 5))

    def test_first_original_rectangle_excludes_rear_and_expired_combo_restarts(self):
        x = self.x
        x.duel()
        x.b.x = x.a.x - 100
        x.b.call(x.b.sample)
        x.flush(2)
        self.cast(4650)
        self.assertEqual(self.jobs(4650), [])
        self.assertEqual(x.a.state()['cooldowns'][HUIFENG], self.deadline)
        x.advance(3.1)
        x.b.x = x.a.x + 300
        x.b.call(x.b.sample)
        x.flush(2)
        self.cast(4651)
        job, = self.jobs(4651)
        self.assertEqual(job.ack.value['plan']['skill_id'], 16105101)
        self.assertEqual(x.a.state()['cooldowns'][HUIFENG], self.deadline - 1)
        self.assertEqual(x.a.state()['powers'][9], (0, 5))

    def test_committed_receiver_disconnect_preserves_delayed_source_reward_once(self):
        x = self.x
        x.duel()
        self.cast(4660)
        self.cast(4661)
        raw = request(YUNTAI, 4662, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        for _ in range(10):
            x.advance(.1)
            jobs = self.jobs(4662)
            if jobs and jobs[0].target_committed:
                break
        job, = self.jobs(4662)
        self.assertTrue(job.target_committed)
        self.assertEqual(x.a.state()['powers'][9], (0, 5))
        self.assertEqual(x.a.state()['cooldowns'][HUIFENG], self.deadline - 2)
        path = x.b.store.path
        saved = path.read_bytes()
        x.b.close()
        x.now += 2
        for packet in x.a.call(x.a.c.player_combat.poll):
            x.a.send(packet)
        self.assertEqual(job.status, 'settled')
        self.assertEqual(path.read_bytes(), saved)
        self.assertEqual(x.a.state()['cooldowns'][HUIFENG], self.deadline - 4)
        self.assertEqual(x.a.state()['powers'][9], (1, 5))
        state = x.a.state()
        self.assertEqual(x.a.call(x.a.c.player_combat.poll), [])
        self.assertEqual(x.a.state(), state)


if __name__ == '__main__':
    unittest.main()

