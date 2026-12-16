"""单人副本破穴的真实施放与NPC移动段、地形等待边界。"""
import copy
import unittest
from unittest.mock import patch

import native_taibai_mechanics as tb
from static.skill_semantics import test_taibai_current_description as description


class PrivatePoxueWalkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        description.CurrentDescriptionTests.setUpClass()
        cls.profiles = description.CurrentDescriptionTests.profiles

    ready = description.CurrentDescriptionTests.ready
    cast = description.CurrentDescriptionTests.cast
    pump = description.CurrentDescriptionTests.pump

    def walk(self, f, e, *, answer):
        r = f.r
        x, y, z, layer = r.boss['physical']
        destination = (x + 2000, y, z, layer)
        r._walk(r.boss, destination, e, f.clock())
        if answer:
            for q in f.f.terrain.calls:
                if q['id'] not in f.f.terrain.results:
                    f.f.terrain.results[q['id']] = dict(scene=q['scene'], points=[
                        dict(**p, ok=True, physical_z=f.f.terrain.point[2], wire_z=f.f.terrain.wire_z)
                        for p in q['points']])
            r._walk(r.boss, destination, e, f.clock())

    def hit(self, f, e, flow):
        self.cast(f, e, tb.POXUE, flow)
        self.pump(f, .15)
        row, = e.state['status']['career_target_conditions'].values()
        return row['until']

    def test_hit_interrupts_existing_normal_speed_segment(self):
        f, e = self.ready()
        self.walk(f, e, answer=True)
        self.assertIsNotNone(f.r.boss['step'])
        self.hit(f, e, 6410)
        self.assertIsNone(f.r.boss['step'])

    def test_late_slow_segment_finishes_at_condition_expiry(self):
        f, e = self.ready()
        until = self.hit(f, e, 6411)
        f.clock.advance(until - f.clock() - .2)
        self.walk(f, e, answer=True)
        self.assertIsNotNone(f.r.boss['step'])
        self.assertLessEqual(f.r.boss['step']['end_at'], until)

    def test_expiry_replaces_pending_slow_ground_request(self):
        f, e = self.ready()
        until = self.hit(f, e, 6412)
        f.clock.advance(until - f.clock() - .2)
        self.walk(f, e, answer=False)
        slow = copy.deepcopy(f.r.pending_height)
        f.clock.advance(until - f.clock())
        self.walk(f, e, answer=False)
        normal = f.r.pending_height
        self.assertNotEqual(normal['id'], slow['id'])
        self.assertEqual(slow['speed'], int(normal['speed'] * .7))

    def test_hit_cancels_pending_normal_ground_request(self):
        f, e = self.ready()
        self.walk(f, e, answer=False)
        self.assertIsNotNone(f.r.pending_height)
        self.hit(f, e, 6413)
        self.assertIsNone(f.r.pending_height)

    def test_save_failure_preserves_walk_then_retry_and_replay_stop_once(self):
        f, e = self.ready()
        self.walk(f, e, answer=True)
        commit = f.store._commit
        snapshots = []

        def fail_hit(draft):
            if save.call_count == 1:
                return commit(draft)
            raw, = (p for p, phase in e.issued.items() if phase['flow'] == 6414 and phase['kind'] == 'default')
            snapshots.append((raw, copy.deepcopy((f.r.boss, e.state, f.store.state)), f.store.path.read_bytes()))
            raise OSError('破穴移动保存失败')

        with patch.object(f.store, '_commit', side_effect=fail_hit) as save:
            paid = self.cast(f, e, tb.POXUE, 6414)
        self.assertEqual(save.call_count, 2)
        (raw, before, disk), = snapshots
        self.assertNotIn(raw, paid)
        self.assertIsNotNone(f.r.boss['step'])
        self.assertNotIn('taibai_poxue_until', f.r.boss)
        self.assertEqual((f.r.boss, e.state, f.store.state), before)
        self.assertEqual(f.store.path.read_bytes(), disk)
        f.clock.advance(.31)
        retry = f.skills.poll_replies()
        self.assertEqual(retry, [raw])
        self.assertTrue(f.r.accepted(retry))
        self.assertIsNone(f.r.boss['step'])
        self.assertAlmostEqual(f.r.boss['taibai_poxue_until'], f.clock() + 3)
        after = copy.deepcopy((f.r.boss, e.state, f.store.state))
        f.r.accepted(retry)
        self.assertEqual((f.r.boss, e.state, f.store.state), after)


if __name__ == '__main__':
    unittest.main(verbosity=2)
