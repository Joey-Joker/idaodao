"""44904 本体前方范围经过实际施法、受方提交及公共宣战阵营过滤。"""
import copy
import unittest

from native_player_combat_skills import HEGUANG
from static.skill_semantics import test_player_combat_heguang_driver as fixture
from static.skill_semantics import test_player_combat_session as session
from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
from static.world_mobs.test_world_mob_runtime import request


class HeguangPojunPlayerAreaTests(unittest.TestCase):
    def setUp(self):
        x=self.x=session.PlayerCombatSessionTests()
        x.setUp()
        self.addCleanup(x.doCleanups)
        helper=self.helper=fixture.HeguangDriverTests()
        helper.x=x
        select_knack(x,44904,18108300)

        def prepare_source():
            profile=copy.deepcopy(x.a.c.profile)
            profile['fight'][37]=100000
            packets=x.a.c.sync_shenbing_profile(profile)
            x.a.effect.powers.update({9:(70,100),10:(0,3)})
            return packets

        for packet in x.a.call(prepare_source):
            x.a.send(packet)
        helper.set_target_health(x.b)
        x.flush(2)

    def jobs(self):
        return [job for job in self.x.service.transfers.jobs.values()
                if job.request.key.startswith('heguang-area:1200:') and not job.request.payload.get('pojun_probe')]

    def assert_hit(self,job):
        self.assertTrue(job.ack.accepted,job.ack.error)
        self.assertTrue(job.target_committed)
        self.assertTrue(job.ack.value['hit'])
        self.assertEqual(job.request.payload['source']['facts']['area_geometry']['shape'],
                         'LOCAL_Heguang_Pojun_forward_rectangle')

    def test_selected_duel_peer_receives_the_actual_pojun_body_hit(self):
        x=self.x
        x.duel()
        raw,_=x.cast(1200)
        x.flush(10)
        jobs=self.jobs()
        self.assertEqual(len(jobs),1)
        job=jobs[0]
        self.assert_hit(job)
        self.assertEqual(x.b.state()['hp'][0],job.ack.value['plan']['new_hp'][0])
        self.assertLess(x.b.state()['hp'][0],800000)
        self.assertEqual(x.a.state()['powers'][10],(0,3))
        after=x.b.state()['hp']
        x.a.dispatch(raw)
        x.flush(3)
        self.assertEqual(len(self.jobs()),1)
        self.assertEqual(x.b.state()['hp'],after)

    def test_unselected_duel_body_hits_far_corner_of_forward_rectangle(self):
        x = self.x
        x.duel()
        x.b.x, x.b.y = x.a.x + 2000, x.a.y + 301
        x.b.call(x.b.sample)
        x.flush(3)
        before = x.b.state()['hp'][0]
        x.a.dispatch(request(HEGUANG, 1199, 0, actor=x.a.e.actor, direction=0.))
        x.flush(5)
        self.assertTrue(x.a.call(lambda: x.a.e.last_result['accepted']))
        self.assertFalse(x.service.transfers.jobs)
        self.assertEqual(x.b.state()['hp'][0], before)
        x.advance(16.)
        x.b.y -= 1
        x.b.call(x.b.sample)
        x.flush(3)
        x.a.dispatch(request(HEGUANG, 1200, 0, actor=x.a.e.actor, direction=0.))
        x.flush(5)
        job, = self.jobs()
        self.assert_hit(job)
        self.assertGreater(before - x.b.state()['hp'][0], 0)

    def test_unselected_public_cast_hits_two_enemies_and_excludes_ally_and_outside(self):
        from static.skill_semantics.test_player_combat_guixuan import GuixuanPublicWarTests

        x=self.x
        self.wall,guilds=x.declare_public_war()
        self.roles=[x.a.role,x.b.role]
        rival=GuixuanPublicWarTests.member(self,x.b.e.actor+1,x.b,guilds[1],160)
        outside=GuixuanPublicWarTests.member(self,x.b.e.actor+2,x.b,guilds[1],180)
        ally=GuixuanPublicWarTests.member(self,x.b.e.actor+3,x.a,guilds[0],120)
        outside.x=x.a.x+2001
        outside.call(outside.sample)
        extra=(rival,outside,ally)
        for owner in extra:
            self.helper.set_target_health(owner)
        x.flush(4,extra=extra)
        before={owner.e.actor:owner.state()['hp'] for owner in (x.b,*extra)}

        raw=request(HEGUANG,1200,0,actor=x.a.e.actor,direction=0.)
        x.a.dispatch(raw)
        x.flush(12,extra=extra)

        jobs=self.jobs()
        self.assertEqual({job.request.target.actor for job in jobs},{x.b.e.actor,rival.e.actor})
        self.assertEqual(len(jobs),2)
        for job in jobs:
            self.assert_hit(job)
        for owner in (x.b,rival):
            self.assertLess(owner.state()['hp'][0],before[owner.e.actor][0])
        for owner in (outside,ally):
            self.assertEqual(owner.state()['hp'],before[owner.e.actor])
        self.assertEqual(x.a.state()['powers'][10],(0,3))
        after=tuple(owner.state()['hp'] for owner in (x.b,*extra))
        x.a.dispatch(raw)
        x.flush(4,extra=extra)
        self.assertEqual(len(self.jobs()),2)
        self.assertEqual(tuple(owner.state()['hp'] for owner in (x.b,*extra)),after)


if __name__=='__main__':
    unittest.main()
