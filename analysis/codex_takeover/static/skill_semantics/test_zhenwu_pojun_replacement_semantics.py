"""剑气破军换招入口：按实际命中结算人数、范围击飞和珑铸收益。"""
import unittest
from dataclasses import replace
from unittest.mock import patch

from static.skill_semantics.test_zhenwu_heguang_pojun_player_area import HeguangPojunPlayerAreaTests
from static.skill_semantics.test_player_combat_guixuan import GuixuanPublicWarTests
from static.skill_semantics.player_chongying_20261117.test_player_chongying import arm_request
from static.world_mobs.test_world_mob_runtime import request


class PojunReplacementSemanticsTests(unittest.TestCase):
    def setUp(self):
        self.area = HeguangPojunPlayerAreaTests()
        self.area.setUp()
        self.addCleanup(self.area.doCleanups)
        self.x = self.area.x
        x = self.x
        self.wall, guilds = x.declare_public_war()
        self.roles = [x.a.role, x.b.role]
        self.near = GuixuanPublicWarTests.member(self, x.b.e.actor + 1, x.b, guilds[1], 160)
        self.far = GuixuanPublicWarTests.member(self, x.b.e.actor + 2, x.b, guilds[1], 700)
        self.ally = GuixuanPublicWarTests.member(self, x.b.e.actor + 3, x.a, guilds[0], 120)
        self.extra = (self.near, self.far, self.ally)
        for owner in self.extra:
            self.area.helper.set_target_health(owner)
        x.flush(4, extra=self.extra)
        x.a.call(lambda: x.a.effect.powers.update({3: (20, 100), 9: (10, 100), 10: (3, 3)}))
        x.a.dispatch(arm_request(7100, 0, x.a.e.actor))
        x.flush(3, extra=self.extra)
        x.advance(.2, extra=self.extra)

    def test_original_replacement_first_hit_controls_only_nearby_enemies_once(self):
        x = self.x
        owners = (x.b, *self.extra)
        before = {o.e.actor: o.state()['hp'] for o in owners}
        raw = request(18108005, 7101, 0, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        x.flush(16, extra=self.extra)
        jobs = [j for j in x.service.transfers.jobs.values()
                if j.request.key.startswith('heguang-area:7101:') and not j.request.payload.get('pojun_probe')]
        self.assertEqual({j.request.target.actor for j in jobs}, {x.b.e.actor, self.near.e.actor, self.far.e.actor})
        for job in jobs:
            self.assertTrue(job.target_committed and job.status == 'settled' and job.ack.value['hit'])
            self.assertEqual(job.request.payload['source']['facts']['target_player_count'], 3)
            self.assertAlmostEqual(job.request.payload['source']['career']['damage_factor'], 1.2)
        controlled = {o.e.actor for o in owners if o.state()['entry']['status'].get(
            'player_control_layers', {}).get('knockup', {}).get('source_event', '').startswith('heguang-pojun-first:')}
        self.assertEqual(controlled, {x.b.e.actor, self.near.e.actor})
        for owner in (x.b, self.near, self.far):
            self.assertLess(owner.state()['hp'][0], before[owner.e.actor][0])
        self.assertEqual(self.ally.state()['hp'], before[self.ally.e.actor])
        self.assertEqual(x.a.state()['powers'][9], (20, 100))
        self.assertEqual(x.a.state()['powers'][3], (35, 100))
        self.assertEqual(x.a.state()['powers'][10], (0, 3))
        saved = [(o.state()['hp'], o.state()['entry']['status']) for o in owners]
        x.a.dispatch(raw)
        x.flush(4, extra=self.extra)
        self.assertEqual([(o.state()['hp'], o.state()['entry']['status']) for o in owners], saved)
        self.assertEqual(x.a.state()['powers'][3], (35, 100))

    def test_evaded_replacement_contact_never_adds_damage_count_or_hit_rewards(self):
        from native_player_combat_damage import quote as original_quote

        x = self.x
        evaded = {x.b.e.actor, self.far.e.actor}
        before = {o.e.actor: o.state()['hp'] for o in (x.b, self.far)}

        def quote(*args, **kwargs):
            target = args[4]
            if target.actor_id in evaded:
                target = replace(target, stats=replace(target.stats, evasion_rate=1000))
                args = (*args[:4], target, *args[5:])
                with patch('native_dungeon_damage._roll', return_value=.999):
                    return original_quote(*args, **kwargs)
            return original_quote(*args, **kwargs)

        with patch('native_player_combat_damage.quote', side_effect=quote):
            x.a.dispatch(request(18108005, 7101, 0, actor=x.a.e.actor, direction=0.))
            x.flush(16, extra=self.extra)
        jobs = [j for j in x.service.transfers.jobs.values()
                if j.request.key.startswith('heguang-area:7101:') and not j.request.payload.get('pojun_probe')]
        self.assertEqual(len(jobs), 1)
        job = jobs[0]
        self.assertEqual(job.request.target.actor, self.near.e.actor)
        self.assertTrue(job.target_committed and job.ack.value['hit'])
        self.assertEqual(job.request.payload['source']['facts']['target_player_count'], 1)
        self.assertEqual(job.request.payload['source']['career']['damage_factor'], 1.)
        self.assertEqual({o.e.actor: o.state()['hp'] for o in (x.b, self.far)}, before)
        self.assertEqual(x.a.state()['powers'][9], (20, 100))
        self.assertEqual(x.a.state()['powers'][3], (25, 100))
        self.assertEqual(x.a.state()['powers'][10], (0, 3))


if __name__ == '__main__':
    unittest.main()
