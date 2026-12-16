"""云台三落的前方矩形、前移圆形及命中后的回风调息和剑意。"""
import unittest
from unittest.mock import patch

from native_taibai_mechanics import HUIFENG, YUNTAI
from static.skill_semantics import test_player_combat_taibai_yuntai as duel
from static.skill_semantics import test_taibai_current_description as private
from static.world_mobs.test_world_mob_runtime import request


class YuntaiAreaTests(unittest.TestCase):
    def setUp(self):
        self.case = duel.YuntaiPlayerTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.x = self.case.x
        self.x.duel()

    def test_corner_and_both_arcs_apply_one_one_two_and_one_sword(self):
        x = self.x
        for index, (dx, dy) in enumerate(((600, 200), (550, 0), (800, 0))):
            x.b.x, x.b.y = x.a.x+dx, x.a.y+dy
            x.b.call(x.b.sample)
            x.flush(3)
            before = x.b.state()['hp'][0]
            flow = 6860+index
            raw = self.case.cast(flow)
            job, = self.case.jobs(flow)
            self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'])
            self.assertEqual(job.ack.value['plan']['skill_id'], (16105101, 16105201, 16105301)[index])
            self.assertEqual(x.b.state()['hp'][0], before-job.ack.value['plan']['damage'])
            self.assertEqual(x.a.state()['cooldowns'][HUIFENG], self.case.deadline-(1, 2, 4)[index])
            self.assertEqual(x.a.state()['powers'][9], (int(index == 2), 5))
            saved = x.b.state()['hp'], x.a.state()['cooldowns'][HUIFENG], x.a.state()['powers'][9]
            x.a.dispatch(raw)
            x.flush(3)
            self.assertEqual((x.b.state()['hp'], x.a.state()['cooldowns'][HUIFENG], x.a.state()['powers'][9]), saved)

    def test_far_third_hit_after_two_misses_waits_for_receiver_commit(self):
        x = self.x
        x.b.x = x.a.x+800
        x.b.call(x.b.sample)
        x.flush(3)
        for flow in (6864, 6865):
            self.case.cast(flow, target=0)
            self.assertFalse(self.case.jobs(flow))
        before = x.b.state()['hp'][0]
        with patch.object(x.b.store, '_commit', side_effect=OSError('云台三式远侧受方暂缓保存')):
            x.a.dispatch(request(YUNTAI, 6866, 0, actor=x.a.e.actor, direction=0.))
            x.advance(.5)
            x.flush(5)
            pending, = self.case.jobs(6866)
            self.assertFalse(pending.target_committed)
            self.assertEqual(x.b.state()['hp'][0], before)
            self.assertEqual(x.a.state()['cooldowns'][HUIFENG], self.case.deadline)
            self.assertEqual(x.a.state()['powers'][9], (0, 5))
        x.advance(.26)
        x.flush(6)
        hit, = self.case.jobs(6866)
        self.assertTrue(hit.target_committed and hit.ack.value['hit'])
        self.assertEqual(x.a.state()['cooldowns'][HUIFENG], self.case.deadline-2)
        self.assertEqual(x.a.state()['powers'][9], (1, 5))
        self.assertEqual(x.b.state()['hp'][0], before-hit.ack.value['plan']['damage'])


class YuntaiInstanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        private.CurrentDescriptionTests.setUpClass()

    def sequence(self, positions, hits):
        case = private.CurrentDescriptionTests()
        self.addCleanup(case.doCleanups)
        f, entry = case.ready()
        f.r.cooldowns[HUIFENG] = 130
        x, y, z, layer = f.f.terrain.point
        f.f.terrain.wire_z = z//2
        remaining = 130
        expected = []
        for index, (dx, dy, dz) in enumerate(positions):
            f.r.boss['physical'] = (x+dx, y+dy, z+dz, layer)
            f.r.boss['wire'] = (x+dx, y+dy, (z+dz)//2, layer)
            case.cast(f, entry, YUNTAI, index+1)
            case.pump(f, .9)
            if hits[index]:
                expected.append((16105101, 16105201, 16105301)[index])
                remaining -= (1, 1, 2)[index]
            self.assertEqual([v['resolved'] for v in case.hits(f, YUNTAI)], expected)
            self.assertEqual(f.r.cooldowns[HUIFENG], remaining)
            self.assertEqual(f.effect.powers[9], (int(index == 2 and hits[index]), 5))
        self.assertFalse([v for k, v in f.events if k == 'career_description_phase_exception'])

    def test_front_edges_keep_vertical_limit_independent_of_horizontal_extent(self):
        self.sequence(((600, -200, 300), (550, 0, -300), (800, 0, 300)), (True, True, True))

    def test_one_centimeter_beyond_the_edges_misses_all_three_inputs(self):
        self.sequence(((600, 201, 0), (551, 0, 0), (801, 0, 0)), (False, False, False))

    def test_high_targets_and_overlapping_inputs_recheck_each_stage(self):
        for height, hits in ((302, (False, False, False)), (0, (True, True, True))):
            with self.subTest(height=height):
                self.sequence([(550, 0, height)]*3, hits)
                self.doCleanups()

    def test_side_of_each_shifted_circle_is_inclusive(self):
        for extra in (0, 1):
            with self.subTest(extra=extra):
                self.sequence(((0, 200+extra, 0), (200, 350+extra, 0), (350, 450+extra, 0)), (not extra,)*3)
                self.doCleanups()
