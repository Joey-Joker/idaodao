"""原切磋实际驱影击飞后无迹；临时Store/真实socket，非客户端验收。"""
import unittest
from static.skill_semantics.player_daosheng_driver_20261117.test_main import DaoshengDriverTests, start_xiaoye
from static.skill_semantics.player_chongying_20261117.test_player_chongying import arm_request
from static.world_mobs.test_world_mob_runtime import request

ROOT=18114001


class PlayerWujiTests(unittest.TestCase):
    def setUp(self):
        self.d=DaoshengDriverTests();self.d.setUp();self.addCleanup(self.d.doCleanups);self.x=self.d.x

    def ready(self):
        self.d.body();self.d.driver();job=self.d.finish()
        until=self.x.a.call(lambda:self.x.a.c.world_mobs.casts[(18105001,1101)]['created']+1.2)
        self.x.advance(max(0.,until-self.x.now))
        return job

    def cast(self,flow=1300):
        x=self.x
        raw=request(ROOT,flow,x.b.e.actor,actor=x.a.e.actor,direction=0.)
        x.a.dispatch(raw)
        self.assertTrue(x.a.call(lambda:x.a.c.world_mobs.casts.get((ROOT,flow),{}).get('charged')),x.a.events[-6:])
        self.assertTrue(x.a.call(lambda:x.a.e.last_result['accepted']),x.a.events[-6:])
        return raw

    def jobs(self):
        return [j for j in self.x.service.transfers.jobs.values() if j.request.key.startswith('player:'+str(ROOT)+':')]

    def finish(self):
        x=self.x
        for _ in range(16):
            x.ground();x.flush();x.advance(.1)
            jobs=self.jobs()
            if jobs and jobs[-1].status=='settled':return jobs[-1]
        self.fail(([(j.status,j.ack)for j in self.jobs()],
            [(k,v)for k,v in x.a.events if v.get('root',v.get('spell'))==ROOT],
            x.a.call(lambda:getattr(x.a.e,'_career_motion_bridge').failures)))

    def test_actual_driver_knockup_allows_lead_then_single_damage_and_ten_yin(self):
        self.ready();x=self.x;before=x.a.state()['powers'][9][0]
        raw=self.cast();self.assertEqual(x.a.state()['powers'][9][0],before)
        job=self.finish();self.assertTrue(job.ack.accepted,job.ack)
        self.assertEqual(len(self.jobs()),1);facts=job.request.payload['source']['facts']
        self.assertEqual((facts['root'],facts['phase'],facts['ordinal']),(ROOT,18115201,2))
        self.assertEqual(job.ack.value['plan']['skill_id'],18115201)
        self.assertEqual(len(job.ack.value['plan']['hits']),1);self.assertTrue(job.ack.value['hit'])
        self.assertEqual(x.a.state()['powers'][9][0],before+10)
        self.assertEqual(x.a.call(lambda:[p['skill']for p in x.a.e.issued.values()if p['root']==ROOT and p['kind']=='default']),[18115101,18115201])
        after=(x.a.state()['powers'],x.b.state()['hp']);x.a.dispatch(raw);x.flush(2)
        self.assertEqual((x.a.state()['powers'],x.b.state()['hp']),after)
        self.assertEqual(len(self.jobs()),1)

    def test_wuqu_real_weiming_receiver_accepts_the_paid_450cm_selection(self):
        from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
        from native_zhenwu_mechanics import WUJI_WEIMING_RANGE_STATUS
        from native_player_combat_weiming import WUJI_RANGE_AT
        x=self.x
        select_knack(x,44702,18114100)
        self.ready()
        self.cast();wuji=self.finish()
        self.assertTrue(wuji.ack.accepted,wuji.ack)
        lease=x.a.state()['entry']['career_semantics']['0']['statuses'][WUJI_WEIMING_RANGE_STATUS]
        x.b.x=x.a.call(lambda:x.a.c.world_mobs._sample()['physical_position'][0])+450
        x.b.call(x.b.sample);x.flush(2)
        hp=x.b.state()['hp'][0]
        raw=request(18103001,1301,x.b.e.actor,actor=x.a.e.actor,direction=0.)
        x.a.dispatch(raw)
        self.assertTrue(x.a.call(lambda:x.a.e.last_result['accepted']),x.a.events[-10:])
        for _ in range(20):
            x.ground();x.flush()
            jobs=[j for j in x.service.transfers.jobs.values() if j.request.key.startswith('player:18103001:')]
            if jobs and jobs[-1].status=='settled':break
            x.advance(.1)
        self.assertTrue(jobs and jobs[-1].status=='settled',(x.a.events[-10:],x.b.events[-10:]))
        job=jobs[-1]
        self.assertTrue(job.ack.accepted,job.ack)
        self.assertTrue(job.target_committed)
        source=job.request.payload['source']
        self.assertLess(source['facts'][WUJI_RANGE_AT],lease['until'])
        self.assertEqual(source['caster']['skill_catalog']['nodes']['18103101']['selection']['distanceMax'],450)
        self.assertLess(x.b.state()['hp'][0],hp)

    def test_armed_chongying_does_not_block_or_empower_an_eligible_wuji(self):
        self.ready();x=self.x
        x.a.call(lambda:x.a.effect.powers.update({10:(3,3)}))
        x.a.dispatch(arm_request(1301,0,x.a.e.actor));x.flush(2)
        self.assertIn('chongying_armed',x.a.state()['entry']['career_semantics']['0']['statuses'])
        until=x.a.call(lambda:x.a.c.fashion_summons.cooldowns[(x.a.e.actor,0)])
        x.advance(max(0,until-x.now)+.01)
        self.cast(1302);job=self.finish();self.assertTrue(job.ack.accepted)
        self.assertEqual(x.a.state()['powers'][10],(3,3))
        self.assertIn('chongying_armed',x.a.state()['entry']['career_semantics']['0']['statuses'])

    def test_xiaoye_actual_driver_knockup_allows_wuji_and_awards_one_yin_gain(self):
        x=self.x
        start_xiaoye(x)
        x.cast(1101)
        self.assertTrue(x.settle(1101).ack.accepted)
        self.d.driver(target=0)
        self.assertTrue(self.d.finish().ack.accepted)

        until=x.a.call(lambda:x.a.c.fashion_summons.cooldowns[(x.a.e.actor,0)])
        x.advance(max(0,until-x.now)+.01)

        before=x.a.state()['powers'][9][0]
        target_hp=x.b.state()['hp'][0]
        rank=x.a.call(lambda:x.a.c.social.xiaoye_final_rank().factions[0].total)
        raw=request(ROOT,1304,x.b.e.actor,actor=x.a.e.actor,direction=0.)
        x.a.dispatch(raw)
        x.flush(2)
        self.assertTrue(x.a.call(lambda:x.a.c.world_mobs.casts.get((ROOT,1304),{}).get('charged')),x.a.events[-8:])
        hit=self.finish()
        self.assertTrue(hit.target_committed and hit.ack.accepted and hit.ack.value['hit'],hit.ack)
        self.assertEqual(hit.ack.value['plan']['skill_id'],18115201)
        self.assertEqual(x.a.state()['powers'][9][0],before+10)
        lost=target_hp-x.b.state()['hp'][0]
        self.assertGreater(lost,0)
        self.assertEqual(x.a.call(lambda:x.a.c.social.xiaoye_final_rank().factions[0].total),rank+lost)
        x.a.dispatch(raw);x.flush(2)
        self.assertEqual(len(self.jobs()),1)
        self.assertEqual(x.a.state()['powers'][9][0],before+10)

    def test_league_driver_knockup_allows_wuji_and_keeps_the_original_score(self):
        import family_league as league
        from static.skill_semantics.test_player_combat_session import PlayerCombatSessionTests

        x = self.x
        ally, week, wall, instance, _, _ = PlayerCombatSessionTests.prepare_league(x)
        wall[0] = week + league.FIRST_START
        x.a.call(lambda: x.a.effect.powers.update({9: (70, 100), 10: (0, 3)}))
        x.flush(3, extra=(ally,))
        initial_hp = x.b.state()['hp'][0]
        ally_hp = ally.state()['hp']
        x.cast(1101)
        self.assertTrue(x.settle(1101).ack.accepted)
        self.d.driver(target=0)
        driver = self.d.finish()
        self.assertTrue(driver.target_committed and driver.ack.accepted)
        floating = x.b.state()['entry']['buffs'][str(x.b.e.actor)]['1004']
        self.assertEqual(floating['source'], x.a.e.actor)
        until = x.a.call(lambda: x.a.c.fashion_summons.cooldowns[(x.a.e.actor, 0)])
        x.advance(max(0, until - x.now) + .01, extra=(ally,))

        before = x.a.state()['powers'][9][0]
        raw = self.cast(1304)
        hit = self.finish()
        self.assertTrue(hit.target_committed and hit.ack.accepted and hit.ack.value['hit'])
        self.assertEqual(hit.ack.value['plan']['skill_id'], 18115201)
        self.assertEqual(x.a.state()['powers'][9][0], before + 10)
        self.assertEqual(ally.state()['hp'], ally_hp)
        score = x.b.call(lambda: x.b.store.state.social['league_hits'][str(instance)]['sources'])
        self.assertEqual(score[f'{x.a.e.actor:016x}'], [initial_hp - x.b.state()['hp'][0], 0])

        x.a.dispatch(raw)
        x.flush(2, extra=(ally,))
        self.assertEqual(len(self.jobs()), 1)
        self.assertEqual(x.a.state()['powers'][9][0], before + 10)


if __name__=='__main__':unittest.main()
