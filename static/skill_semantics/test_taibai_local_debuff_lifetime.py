"""真实命中保存耗时不占用太白受方减益的描述时长。"""
import unittest
from unittest.mock import patch

import native_taibai_mechanics as tb
from native_career_target_conditions import npc_speed, restrictions
from native_taibai_player_poxue import tag as defense_tag
from native_taibai_player_poxue_effects import tag as condition_tag
from static.skill_semantics.test_taibai_longzhu_support_contract import TaibaiLongzhuSupportTests
from static.skill_semantics.test_player_combat_taibai_poxue import TaibaiPoxuePlayerTests
from static.skill_semantics.test_player_combat_taibai_rain_longzhu import RainLongzhuPlayerTests


class LocalTaibaiDebuffLifetimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        TaibaiLongzhuSupportTests.setUpClass()
        cls.profiles = TaibaiLongzhuSupportTests.profiles

    ready = TaibaiLongzhuSupportTests.ready
    step = TaibaiLongzhuSupportTests.step
    settle = TaibaiLongzhuSupportTests.settle
    cast = TaibaiLongzhuSupportTests.cast

    def delayed_hit(self, root, delay):
        f, r, e = self.ready()
        actor = r.boss['actor']
        hp = r.boss['hp'][0]
        base = r._npc().stats.hit_rate
        committed = []
        commit = f.store._commit

        def slow(draft):
            hit = draft.travel['instance']['hp'][str(actor)][0] < hp
            if hit and not committed:
                f.clock.advance(delay)
                commit(draft)
                committed.append(f.clock())
            else:
                commit(draft)

        with patch.object(f.store, '_commit', side_effect=slow):
            rows, _ = self.cast(f, e, root, 6670)
        self.assertEqual(len(committed), 1)
        self.assertTrue(rows[-1][1]['hits'][0]['hit'])
        self.assertLess(r.boss['hp'][0], hp)
        if root == tb.POXUE:
            lease, = e.state['status']['career_target_conditions'].values()
            self.assertAlmostEqual(lease['until'], committed[0] + 3)
            self.assertEqual(r.boss['taibai_poxue_until'], lease['until'])
            self.assertEqual(npc_speed(r, e, actor, 300), 210)
            self.assertTrue(restrictions(e, actor)['deny_control_output'])
        else:
            lease = e.state['status']['career_effect_leases'][f'{actor}:{root}:longzhu.hit_rate']
            self.assertAlmostEqual(lease['until'], committed[0] + 4)
            self.assertAlmostEqual(r._npc().stats.hit_rate, base - .15)
        return f, r, e, lease, base

    def test_poxue_slow_save_preserves_three_seconds(self):
        self.delayed_hit(tb.POXUE, .8)

    def test_poxue_save_longer_than_three_seconds_keeps_full_effect(self):
        self.delayed_hit(tb.POXUE, 3.5)

    def test_rain_slow_save_preserves_four_seconds(self):
        self.delayed_hit(tb.YULUO, .8)

    def test_rain_save_longer_than_four_seconds_keeps_full_effect(self):
        self.delayed_hit(tb.YULUO, 4.5)


class PlayerTaibaiDebuffLifetimeTests(unittest.TestCase):
    def delayed_hit(self, root, delay, *, empowered=False):
        if root == tb.POXUE:
            h = TaibaiPoxuePlayerTests()
            h.setUp()
            x = h.x
            if empowered:
                h.empower(6689)
        else:
            h = RainLongzhuPlayerTests()
            x = h.prepare()
        self.addCleanup(h.doCleanups)
        hp = x.b.state()['hp'][0]
        commit = x.b.store._commit
        committed = []

        def slow(draft):
            if draft.powers[0][0] < hp and not committed:
                x.now += delay
                commit(draft)
                committed.append(x.now)
            else:
                commit(draft)

        with patch.object(x.b.store, '_commit', side_effect=slow):
            if root == tb.POXUE:
                raw, job = h.cast(6680)
            else:
                raw = h.settle(6680)
                job, = h.f.jobs(root, 6680)
        self.assertEqual(len(committed), 1)
        self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'])
        leases = x.b.state()['entry']['status']['career_effect_leases']
        if root == tb.POXUE:
            self.assertAlmostEqual(leases[defense_tag(x.b.e.actor)]['until'], committed[0] + 15)
            if not empowered:
                self.assertAlmostEqual(leases[condition_tag(x.b.e.actor)]['until'], committed[0] + 3)
        else:
            self.assertAlmostEqual(h.lease(x.b)['until'], committed[0] + 4)
        return h, x, raw, committed[0], leases

    def test_player_poxue_slow_save_preserves_both_durations(self):
        self.delayed_hit(tb.POXUE, .8)

    def test_player_poxue_save_longer_than_slow_preserves_both_effects(self):
        self.delayed_hit(tb.POXUE, 3.5)

    def test_player_rain_slow_save_preserves_four_seconds(self):
        self.delayed_hit(tb.YULUO, .8)

    def test_player_rain_save_longer_than_four_seconds_keeps_full_effect(self):
        self.delayed_hit(tb.YULUO, 4.5)


if __name__ == '__main__':
    unittest.main()
