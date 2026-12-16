"""啄君眸武曲长提示的真实玩家入口、距离边界和解压制。"""
import copy
import unittest
from unittest.mock import patch

from static.skill_semantics import test_shendao_zhuo_players as players
from static.world_mobs.test_world_mob_runtime import request
from native_player_combat_shendao_zhuo import ROOT
from skill_support import build_cast_failure


class ZhuoWuquTests(unittest.TestCase):
    setUp = players.ZhuoPlayerTests.setUp
    cast = players.ZhuoPlayerTests.cast

    def select_knack(self, group, daoyi=0):
        from native_career_enhancements import enhance_profile
        from native_knack_effects import expand_groups

        a = self.x.a
        def select():
            profile = copy.deepcopy(a.c.profile)
            old = expand_groups(profile['_knack_deco_groups'])
            profile['_knack_deco_groups'] = [group]
            profile['deco_ids'] = sorted(set(profile['deco_ids']) - set(old) | set(expand_groups([group])))
            if '_shenbing_entry' in profile:
                profile['_shenbing_entry']['union'] = list(profile['deco_ids'])
            profile = enhance_profile(profile)
            a.c.profile = profile
            a.c.active[0].update_profile(profile)
            a.effect.powers[9] = (daoyi, 100)
        a.call(select)
        self.x.flush(2)

    def test_zero_daoyi_at_ten_meters_and_fifty_cost_one_centimeter_beyond(self):
        x = self.x
        a, b = x.a, x.b
        self.select_knack(19112100)
        for index, (distance, daoyi, expected) in enumerate(((1000, 0, 0), (1001, 50, 0), (2500, 100, 50))):
            with self.subTest(distance=distance):
                b.x, b.y = a.x + distance, a.y
                b.call(b.sample)
                a.call(lambda: a.effect.powers.update({9: (daoyi, 100)}))
                x.flush(2)
                at = x.now
                _, job = self.cast(6300 + index)
                self.assertTrue(job.ack.value['hit'])
                self.assertEqual(a.state()['powers'][9][0], expected)
                self.assertAlmostEqual(a.state()['cooldowns'][ROOT], at + 28)
                x.advance(29)
        b.x = a.x + 1001
        b.call(b.sample)
        a.call(lambda: a.effect.powers.update({9: (49, 100)}))
        x.flush(2)
        before = a.state()
        packets = a.dispatch(request(ROOT, 6303, b.e.actor, actor=a.e.actor))
        self.assertIn(build_cast_failure(ROOT, 6303), packets)
        self.assertEqual(a.state()['powers'][9], before['powers'][9])
        self.assertEqual(a.state()['cooldowns'], before['cooldowns'])

    def test_free_cast_save_failure_retry_and_replay(self):
        x = self.x
        a, b = x.a, x.b
        self.select_knack(19112100)
        raw = request(ROOT, 6310, b.e.actor, actor=a.e.actor)
        before = b.state()['hp']
        with patch.object(a.store, '_commit', side_effect=OSError('武曲免费起手存档失败')) as save:
            a.dispatch(raw)
            x.flush(2)
            save.assert_called()
            self.assertEqual(a.state()['powers'][9][0], 0)
            self.assertEqual(b.state()['hp'], before)
        a.dispatch(raw)
        x.advance(.9)
        x.flush(5)
        after = b.state()['hp']
        self.assertLess(after[0], before[0], a.events[-12:])
        a.dispatch(raw)
        x.advance(.2)
        x.flush(3)
        self.assertEqual(b.state()['hp'], after)
        self.assertEqual(a.state()['powers'][9][0], 0)

    def test_real_daosheng_suppression_clears_with_zero_daoyi_after_store_retry(self):
        import native_player_combat_control as control

        x = self.x
        a, b = x.a, x.b
        self.select_knack(19112100)
        a.call(lambda: a.effect.powers.update({3: (1, 110)}))
        b.dispatch(request(18105001, 6320, a.e.actor, actor=b.e.actor, direction=0.))
        from types import SimpleNamespace
        from static.skill_semantics.test_player_combat_weiming import PlayerWeimingTests
        for _ in range(20):
            PlayerWeimingTests.ground(SimpleNamespace(a=b, assertTrue=self.assertTrue))
            x.flush(3)
            jobs = [job for job in x.service.transfers.jobs.values() if job.request.key.startswith('player:18105001:6320:')]
            if jobs and jobs[-1].status == 'settled':
                self.assertTrue(jobs[-1].ack.accepted, jobs[-1].ack)
                break
            x.advance(.1)
        def live():
            return a.call(lambda: {row['control']: copy.deepcopy(row)
                                  for _, row in control._lives(a.e, a.e.state, a.e.scope, x.now)})
        before = live()
        self.assertIn('suppression', before, b.events[-12:])
        raw = request(ROOT, 6321, b.e.actor, actor=a.e.actor)
        with patch.object(a.store, '_commit', side_effect=OSError('武曲解压制存档失败')) as save:
            a.dispatch(raw)
            x.flush(2)
            save.assert_called()
            self.assertEqual(live(), before)
        a.dispatch(raw)
        x.flush(3)
        self.assertTrue(a.call(lambda: a.e.last_result['accepted']), a.events[-12:])
        self.assertNotIn('suppression', live())
        self.assertEqual(a.state()['powers'][9][0], 0)
        x.advance(.9)
        x.flush(5)
        jobs = [job for job in x.service.transfers.jobs.values() if job.request.key.startswith(f'player:{ROOT}:6321:')]
        self.assertEqual(len(jobs), 1)
        self.assertTrue(jobs[0].ack.accepted)


if __name__ == '__main__':
    unittest.main()
