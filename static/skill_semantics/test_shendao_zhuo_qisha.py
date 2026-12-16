"""啄君眸七杀长提示的实际玩家消耗、调息和受方事务。"""
import unittest
from unittest.mock import patch

from static.skill_semantics import test_shendao_zhuo_wuqu as wuqu
from static.world_mobs.test_world_mob_runtime import request
from native_player_combat_shendao_zhuo import ROOT, tag
from skill_support import build_cast_failure


class ZhuoQishaTests(unittest.TestCase):
    setUp = wuqu.ZhuoWuquTests.setUp
    cast = wuqu.ZhuoWuquTests.cast
    select_knack = wuqu.ZhuoWuquTests.select_knack

    def test_zero_daoyi_at_max_range_cd13_and_player_base_damage(self):
        x = self.x
        a, b = x.a, x.b
        self.select_knack(19112200)
        b.x, b.y = a.x + 2500, a.y
        b.call(b.sample)
        x.flush(2)
        at = x.now
        _, job = self.cast(6340)
        self.assertTrue(job.ack.value['hit'])
        self.assertEqual(job.request.payload['source']['career']['damage_factor'], 1)
        self.assertEqual(a.state()['powers'][9][0], 0)
        self.assertAlmostEqual(a.state()['cooldowns'][ROOT], at + 13)
        self.assertNotIn('zhuo_team', a.state()['entry']['career_semantics']['8']['statuses'])
        self.assertNotIn(tag(b.e.actor), b.state()['entry']['status'].get('career_effect_leases', {}))
        self.assertIsNone(b.call(lambda: getattr(b.e, '_player_shendao_zhuo_blind', None)))
        x.advance(at + 12.99 - x.now)
        raw = request(ROOT, 6341, b.e.actor, actor=a.e.actor)
        self.assertIn(build_cast_failure(ROOT, 6341), a.dispatch(raw))
        x.advance(.02)
        before = a.state()['powers'][9]
        a.dispatch(request(ROOT, 6342, b.e.actor, actor=a.e.actor))
        self.assertTrue(a.call(lambda: a.e.last_result['accepted']), a.events[-12:])
        self.assertEqual(a.state()['powers'][9], before)
        self.assertAlmostEqual(a.state()['cooldowns'][ROOT], x.now + 13)
        x.advance(.9)
        x.flush(5)
        jobs = [job for job in x.service.transfers.jobs.values()
                if job.request.key.startswith(f'player:{ROOT}:6342:')]
        self.assertEqual(len(jobs), 1)
        self.assertTrue(jobs[0].ack.accepted)

    def test_free_cast_source_and_receiver_save_failure_retry_and_replay(self):
        x = self.x
        a, b = x.a, x.b
        self.select_knack(19112200)
        raw = request(ROOT, 6350, b.e.actor, actor=a.e.actor)
        before = b.state()['hp']
        cooldowns = a.state()['cooldowns']
        with patch.object(a.store, '_commit', side_effect=OSError('七杀源方存档失败')) as save:
            a.dispatch(raw)
            x.flush(2)
            save.assert_called()
            self.assertEqual(b.state()['hp'], before)
            self.assertEqual(a.state()['cooldowns'], cooldowns)
        a.dispatch(raw)
        with patch.object(b.store, '_commit', side_effect=OSError('七杀受方存档失败')) as save:
            x.advance(.9)
            x.flush(5)
            save.assert_called()
            self.assertEqual(b.state()['hp'], before)
        x.advance(.3)
        x.flush(6)
        after = b.state()['hp']
        self.assertLess(after[0], before[0], a.events[-12:])
        self.assertNotIn(tag(b.e.actor), b.state()['entry']['status'].get('career_effect_leases', {}))
        self.assertIsNone(b.call(lambda: getattr(b.e, '_player_shendao_zhuo_blind', None)))
        a.dispatch(raw)
        x.advance(.2)
        x.flush(3)
        self.assertEqual(b.state()['hp'], after)
        self.assertEqual(a.state()['powers'][9][0], 0)


if __name__ == '__main__':
    unittest.main()
