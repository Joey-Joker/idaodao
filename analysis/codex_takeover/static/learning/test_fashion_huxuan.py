"""胡旋原动作书及临时舞毕的真实公开场景施放。"""
from pathlib import Path
import copy
import sys
import unittest

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE / 'static'), str(CORE / 'static/learning')]

from fashion_huxuan import ROOT, FINISH, OUTRO, POSE
from fashion_temporary_skills import grants
from literal_skill_books import in_status
from native_buff_protocol import build_buff_add, build_buff_remove
from native_travel_catalog import route
from skill_protocol import build_cast_visual_probe
import test_fashion_spatial_cast as fixture


class HuxuanTests(unittest.TestCase):
    def start(self, gender=0):
        self.f = fixture.SpatialTests()
        self.addCleanup(self.f.doCleanups)
        self.f.start(ROOT, gender=gender)
        self.e = self.f.e
        self.actor = self.f.owner

    def poll(self):
        return self.f.c.accepted_combat(self.f.c.active[0].poll_replies())

    def cast(self, skill, flow, *, battle=False):
        self.f.sample(battle=battle)
        packets = self.f.c.handle_request(0x172, fixture.request(skill, flow, actor=self.actor))
        return packets + self.poll()

    def test_book_opens_dance_and_original_finish_releases_its_pose(self):
        self.start()
        self.assertIn(ROOT, self.f.c.profile['_literal_book_skills'])
        self.assertNotIn(FINISH, self.f.c.profile['skills'])
        self.assertFalse(self.e.handles(FINISH))
        self.assertFalse(self.e.handles(20201319))
        refused = self.cast(ROOT, 69, battle=True)
        self.assertTrue(any(fixture.fixture.op(p) == 0x17d for p in refused))
        self.assertNotIn(ROOT, self.f.c.world_mobs.cooldowns)

        opened = self.cast(ROOT, 70)
        self.assertTrue(self.e.last_result['accepted'], self.e.last_result)
        pose = self.e.state['buffs'][str(self.actor)][str(POSE)]
        self.assertEqual((pose['source'], pose['original_lifetime_literal'], pose['until']), (self.actor, 0, 155.15))
        self.assertIn(build_buff_add(self.actor, POSE, self.actor, pose['serial'], 0,
            statuses=((12, 1), (54, 1)), run_forever=True), opened)
        self.assertIn(build_cast_visual_probe(ROOT, self.actor, 70, routine=0x101, caster_direction=0.), opened)
        self.assertEqual(grants(self.e, self.e.state), {FINISH: {ROOT}})
        self.assertTrue(in_status(self.e, self.e.state, 'StatusInteraction'))
        self.assertTrue(self.e.handles(FINISH))
        self.assertFalse(self.e.handles(20201319))

        self.f.now = 102.
        finished = self.cast(FINISH, 71)
        self.assertTrue(self.e.last_result['accepted'], self.e.last_result)
        rows = self.e.state['buffs'][str(self.actor)]
        outro = rows[str(OUTRO)]
        self.assertEqual(rows[str(POSE)]['serial'], pose['serial'])
        self.assertEqual((outro['until'], rows[str(POSE)]['until']), (111.2, 111.2))
        self.assertIn(build_buff_add(self.actor, OUTRO, self.actor, outro['serial'], 9200), finished)
        self.assertIn(build_cast_visual_probe(FINISH, self.actor, 71, routine=0x101, caster_direction=0.), finished)
        self.assertEqual(self.f.c.world_mobs.cooldowns[FINISH], 103.)

        self.f.now = 105.
        before = copy.deepcopy(self.e.state['buffs'])
        refused = self.cast(FINISH, 72)
        self.assertTrue(any(fixture.fixture.op(p) == 0x17d for p in refused))
        self.assertEqual(self.e.last_result['reason'], 'original_NeedsStatusFunc_blocked')
        self.assertEqual(self.e.state['buffs'], before)
        self.assertEqual(self.f.c.world_mobs.cooldowns[FINISH], 103.)
        self.f.now = 111.2
        cleared = self.poll()
        for row in (pose, outro):
            self.assertIn(build_buff_remove(self.actor, row['id'], row['serial']), cleared)
        self.assertFalse(self.e.handles(FINISH))
        self.assertFalse(in_status(self.e, self.e.state, 'StatusBind'))

    def test_unfinished_dance_expires_and_scene_clear_only_retires_current_instance(self):
        self.start(gender=1)
        self.cast(ROOT, 70)
        old = self.e.state['buffs'][str(self.actor)][str(POSE)]
        self.f.now = old['until'] - .001
        self.assertEqual(self.poll(), [])
        self.assertTrue(self.e.handles(FINISH))
        self.f.now = old['until']
        self.assertIn(build_buff_remove(self.actor, POSE, old['serial']), self.poll())
        self.assertFalse(self.e.handles(FINISH))

        self.cast(ROOT, 71)
        current = self.e.state['buffs'][str(self.actor)][str(POSE)]
        self.assertNotEqual(current['serial'], old['serial'])
        self.f.c.transfer_scene(route(39)['location'], prepare=False)
        cleared = self.f.c.scene_cleanup
        self.assertIn(build_buff_remove(self.actor, POSE, current['serial']), cleared)
        self.assertNotIn(build_buff_remove(self.actor, POSE, old['serial']), cleared)
        self.assertFalse(self.e.handles(FINISH))

    def test_finish_just_before_natural_end_keeps_its_full_outro(self):
        self.start(gender=2)
        self.cast(ROOT, 70)
        pose = self.e.state['buffs'][str(self.actor)][str(POSE)]
        previous_end = pose['until']
        self.f.now = previous_end - .001
        self.cast(FINISH, 71)
        self.assertTrue(self.e.last_result['accepted'], self.e.last_result)
        rows = self.e.state['buffs'][str(self.actor)]
        self.assertEqual(rows[str(POSE)]['until'], rows[str(OUTRO)]['until'])
        self.assertAlmostEqual(rows[str(OUTRO)]['until'] - self.f.now, 9.2)
        self.f.now = previous_end
        self.assertNotIn(build_buff_remove(self.actor, POSE, pose['serial']), self.poll())
