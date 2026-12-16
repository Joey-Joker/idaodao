"""冲盈·和光破军的首个真人命中范围击飞。"""
import unittest

from static.skill_semantics import test_player_combat_guixuan as guixuan_fixture
from static.skill_semantics.player_chongying_20261117.test_player_chongying import arm_request


class HeguangPojunPlayerControlTests(unittest.TestCase):
    def setUp(self):
        from static.skill_semantics.test_zhenwu_heguang_pojun_player_area import HeguangPojunPlayerAreaTests

        self.area = HeguangPojunPlayerAreaTests()
        self.area.setUp()
        self.addCleanup(self.area.doCleanups)
        self.x = self.area.x
        self.helper = self.area.helper

    def jobs(self):
        return [job for job in self.x.service.transfers.jobs.values()
                if job.request.key.startswith('player:18108001:1200:')]

    def test_first_committed_player_hit_knocks_up_nearby_enemies_once(self):
        x = self.x
        self.wall, guilds = x.declare_public_war()
        self.roles = [x.a.role, x.b.role]
        near = guixuan_fixture.GuixuanPublicWarTests.member(
            self, x.b.e.actor + 1, x.b, guilds[1], 160)
        far = guixuan_fixture.GuixuanPublicWarTests.member(
            self, x.b.e.actor + 2, x.b, guilds[1], 700)
        ally = guixuan_fixture.GuixuanPublicWarTests.member(
            self, x.b.e.actor + 3, x.a, guilds[0], 120)
        for owner in (near, far, ally):
            self.helper.set_target_health(owner)
        extra = (near, far, ally)
        x.flush(4, extra=extra)

        x.a.call(lambda: x.a.effect.powers.update({10: (3, 3)}))
        x.a.dispatch(arm_request(1199, 0, x.a.e.actor))
        x.flush(3, extra=extra)
        x.advance(.2, extra=extra)  # 原18109001公共调息200ms。
        before = {owner.e.actor: owner.state()['hp'] for owner in (x.b, *extra)}
        raw, cast_packets = x.cast(1200)
        self.assertTrue(cast_packets, x.a.events[-10:])
        x.flush(8, extra=extra)

        jobs = self.jobs()
        self.assertEqual(len(jobs), 1, x.a.events[-10:])
        first, = jobs
        self.assertTrue(first.target_committed and first.ack.accepted and first.ack.value['hit'])
        self.assertEqual(first.request.target.actor, x.b.e.actor)
        controlled = {
            owner.e.actor for owner in (x.b, *extra)
            if owner.state()['entry']['status'].get('player_control_layers', {}).get('knockup', {}).get('source_event', '')
               .startswith('heguang-pojun-first:')
        }
        self.assertEqual(controlled, {x.b.e.actor, near.e.actor})
        self.assertLess(x.b.state()['hp'][0], before[x.b.e.actor][0])
        for owner in extra:
            self.assertEqual(owner.state()['hp'], before[owner.e.actor])

        first_near_control = near.state()['entry']['status']['player_control_layers']['knockup']
        x.advance(1.7, extra=extra)
        jobs = self.jobs()
        self.assertEqual(len(jobs), 3)
        self.assertTrue(all(job.target_committed and job.ack.value['hit']
                            and job.request.target.actor == x.b.e.actor for job in jobs))
        self.assertEqual(near.state()['entry']['status']['player_control_layers']['knockup'], first_near_control)

        after = tuple(owner.state()['entry']['status'].get('career_controls', {}).get(str(owner.e.actor))
                      for owner in (x.b, near, far, ally))
        x.a.dispatch(raw)
        x.flush(4, extra=extra)
        self.assertEqual(len(self.jobs()), len(jobs))
        self.assertEqual(tuple(owner.state()['entry']['status'].get('career_controls', {}).get(str(owner.e.actor))
                               for owner in (x.b, near, far, ally)), after)


if __name__ == '__main__':
    unittest.main()
