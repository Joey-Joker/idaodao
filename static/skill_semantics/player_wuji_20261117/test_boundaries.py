"""无迹原资格与当前受方报价；真实Coordinator/临时Store。"""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics.player_wuji_20261117.test_main import PlayerWujiTests,ROOT
from static.skill_semantics.player_daosheng_driver_20261117.test_qisha import QishaTests
from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
from static.world_mobs.test_world_mob_runtime import request
from static.skill_semantics.test_player_combat_weiming_driver import PlayerWeimingDriverTests


class WujiBoundaries(unittest.TestCase):
    def setUp(self):
        self.w=PlayerWujiTests();self.w.setUp();self.addCleanup(self.w.doCleanups);self.x=self.w.x

    def rejected(self,flow=1310):
        x=self.x;before=x.a.state()
        x.a.dispatch(request(ROOT,flow,x.b.e.actor,actor=x.a.e.actor,direction=0.))
        self.assertIsNot(x.a.call(lambda:x.a.c.world_mobs.casts.get((ROOT,flow),{}).get('charged')),True)
        self.assertEqual(x.a.state()['powers'],before['powers']);self.assertEqual(x.a.state()['file'],before['file'])
        self.assertFalse(self.w.jobs())

    def submitted(self):
        self.w.cast()
        x=self.x
        for _ in range(20):
            x.ground();x.a.pump()
            if self.w.jobs():return self.w.jobs()[-1]
            x.now+=.1
            for owner in(x.a,x.b):owner.call(owner.sample)
        self.fail(x.a.events[-8:])

    def test_grounded_target_rejected_before_payment(self):
        self.x.duel();self.rejected()

    def test_expired_knockup_rejected_before_payment(self):
        self.w.ready();self.x.advance(2.01);self.rejected()

    def test_paid_cast_keeps_qualification_after_knockup_expires(self):
        self.w.ready();x=self.x;self.w.cast();until=x.now+2.01
        relation=x.a.call(lambda:x.a.c.player_combat.relation_for(x.b.e.actor))
        while x.now<until:
            x.now=min(until,x.now+.4)
            for owner in(x.a,x.b):
                owner.call(owner.sample)
                self.assertTrue(owner.call(lambda owner=owner:owner.c.fashion_youyu.publish_current()))
        self.assertIn(relation.duel,x.service.relations.duels)
        job=self.w.finish();self.assertTrue(job.ack.accepted,job.ack)
        self.assertLess(job.request.payload['source']['facts']['player_wuji_admission']['until'],x.now)

    def test_miss_no_yin_and_store_failure_does_not_install_reward(self):
        x=self.x;self.w.ready()
        def low_accuracy():
            profile=copy.deepcopy(x.a.c.profile);profile['fight'][37]=0
            return x.a.c.sync_shenbing_profile(profile)
        for packet in x.a.call(low_accuracy):x.a.send(packet)
        x.flush(2);x.a.call(lambda:x.a.c.world_mobs.rng.seed(23))
        before=x.a.state()['powers'][9][0];job=self.submitted();target=x.b.state()
        with patch.object(x.b.store,'_commit',side_effect=OSError('无迹临时Store失败')):
            PlayerWeimingDriverTests.player_poll(x,x.b)
        self.assertFalse(job.target_committed);self.assertIsNone(job.ack)
        self.assertEqual(x.b.state()['file'],target['file']);self.assertEqual(x.a.state()['powers'][9][0],before)
        x.now+=.26
        for owner in(x.a,x.b):owner.call(owner.sample)
        PlayerWeimingDriverTests.player_poll(x,x.b)
        PlayerWeimingDriverTests.player_poll(x,x.a)
        self.assertEqual(job.status,'settled');self.assertTrue(job.ack.accepted)
        self.assertFalse(job.ack.value['hit']);self.assertEqual(x.a.state()['powers'][9][0],before)

    def test_wuqu_original_hp_scalars_apply_once_to_actual_second_stage(self):
        from native_dungeon_damage import _raw_node
        select_knack(self.x,44702,18114100);self.w.ready();self.w.cast();job=self.w.finish()
        self.assertTrue(job.ack.accepted)
        self.assertEqual(job.ack.value['source_modifiers']['dingli_factor'],1.)
        raw=self.x.a.call(lambda:self.x.a.e.profile['_career_enhancement']['original_rows']['18115201'])
        base=_raw_node(raw)['fields']
        actual=job.ack.value['plan']['hits'][0]['original_fields']
        self.assertEqual(actual['m_nLifeDamageValue'],int(base['m_nLifeDamageValue']*1.149999976158142))
        for key in ('m_fLifeDamageFactor','m_fLifeDamageParam'):
            self.assertAlmostEqual(actual[key],base[key]*1.149999976158142,places=6)

    def test_pojun_player_keeps_original_damage_at_elite_finisher_gate(self):
        x=self.x;select_knack(x,44704,18114300);self.w.ready();x.target_hp(200000,1000000);x.flush(2)
        self.w.cast();job=self.w.finish();self.assertTrue(job.ack.accepted,job.ack)
        hit,=job.ack.value['plan']['hits']
        base=job.request.payload['source']['caster']['skill_catalog']['nodes']['18115201']['fields']
        self.assertEqual(hit['original_fields'],base)
        self.assertFalse(job.ack.value['plan']['player_wuji_drinking']['qualified'])
        self.assertEqual(job.ack.value['source_modifiers']['damage_factor'],1.)

    def test_pojun_player_keeps_original_damage_above_finisher_threshold(self):
        x=self.x;select_knack(x,44704,18114300);self.w.ready();x.target_hp(200001,1000000);x.flush(2)
        self.w.cast();job=self.w.finish();self.assertTrue(job.ack.accepted,job.ack)
        self.assertFalse(job.ack.value['plan']['player_wuji_drinking']['qualified'])
        self.assertEqual(job.ack.value['source_modifiers']['damage_factor'],1.)


class WujiQishaTests(unittest.TestCase):
    def setUp(self):
        self.q=QishaTests();self.q.setUp();self.addCleanup(self.q.doCleanups)
        self.q.wanxiang();self.x=self.q.x
        self.w=PlayerWujiTests();self.w.x=self.x;self.w.d=self.q.d

    def ready(self):
        self.q.d.body();self.q.cast_target(11161101);job=self.q.shadow()
        x=self.x;until=x.a.call(lambda:x.a.c.fashion_summons.cooldowns[(x.a.e.actor,0)])
        x.advance(max(0.,until-x.now)+.01)
        return job

    def test_actual_armor_hit_allows_wuji_without_knockup(self):
        self.ready();self.w.cast();job=self.w.finish();self.assertTrue(job.ack.accepted,job.ack)
        self.assertEqual(job.request.payload['source']['facts']['player_wuji_admission']['reason'],'qisha')

    def test_xiaoye_daosheng_qisha_armor_hit_allows_original_wuji(self):
        from static.skill_semantics.test_player_combat_session import start_xiaoye

        start_xiaoye(self.x)
        self.check_battlefield_armor_hit()

    def test_league_daosheng_qisha_armor_hit_allows_original_wuji(self):
        import family_league as league
        from static.skill_semantics.test_player_combat_session import PlayerCombatSessionTests

        x = self.x
        ally, week, wall, _, _, _ = PlayerCombatSessionTests.prepare_league(x)
        wall[0] = week + league.FIRST_START
        x.a.call(lambda: x.a.effect.powers.update({9: (70, 100), 10: (0, 3)}))
        x.flush(3, extra=(ally,))
        hit = self.check_battlefield_armor_hit()
        self.assertEqual(hit.ack.value['plan']['receiver_policy'], 'family league')

    def check_battlefield_armor_hit(self):
        x=self.x
        x.cast(1101)
        self.assertTrue(x.settle(1101).ack.accepted)
        self.q.cast_target(11161101)
        shadow=self.q.shadow()
        self.assertTrue(shadow.ack.value['target_facts']['target_super_armor'])
        self.assertEqual(self.q.eligible()['target'],x.b.e.actor)
        until=x.a.call(lambda:x.a.c.fashion_summons.cooldowns[(x.a.e.actor,0)])
        x.advance(max(0.,until-x.now)+.01)
        before=x.a.state()['powers'][9][0]
        x.a.dispatch(request(ROOT,1311,x.b.e.actor,actor=x.a.e.actor,direction=0.))
        x.flush(2)
        self.assertTrue(x.a.call(lambda:x.a.c.world_mobs.casts.get((ROOT,1311),{}).get('charged')),x.a.events[-8:])
        hit=self.w.finish()
        self.assertTrue(hit.target_committed and hit.ack.accepted and hit.ack.value['hit'],hit.ack)
        self.assertEqual(hit.request.payload['source']['facts']['player_wuji_admission']['source_event'],shadow.request.token)
        self.assertEqual(x.a.state()['powers'][9][0],before+10)
        return hit

    def test_expired_qisha_rejects_new_cast(self):
        self.ready();self.x.advance(5.01);WujiBoundaries.rejected(self)


if __name__=='__main__':unittest.main()
