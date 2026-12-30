"""太白实际控制的移动、保存失败与重复阶段边界。"""
import copy
import unittest
from unittest.mock import patch

from native_dungeon_units import position
import native_taibai_mechanics as tb
from static.skill_semantics import test_taibai_current_description as taibai


class TaibaiLocalControlCommitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        taibai.CurrentDescriptionTests.setUpClass()
        cls.profiles = taibai.CurrentDescriptionTests.profiles

    ready = taibai.CurrentDescriptionTests.ready

    def hit(self, delay, *, failure=False):
        f, e = self.ready()
        r = f.r
        f.route(tb.TIANFENG, 6720)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        start, wire = r.boss['physical'], r.boss['wire']
        r.boss['step'] = dict(start=start, end=(start[0]+100, *start[1:]),
            wire_start=wire, wire_end=(wire[0]+100, *wire[1:]),
            begin=f.clock(), end_at=f.clock()+10)
        before = copy.deepcopy(r.boss)
        raw = f.skills.poll_replies()
        self.assertTrue(raw)
        if failure:
            disk = f.store.path.read_bytes()
            state = copy.deepcopy((e.state, r.boss, r.rng.getstate()))
            with patch.object(f.store, '_commit', side_effect=OSError('天峰控制保存失败')):
                self.assertEqual(r.accepted(raw), [])
            self.assertEqual(f.store.path.read_bytes(), disk)
            self.assertEqual((e.state, r.boss, r.rng.getstate()), state)
            f.clock.advance(.31)
            self.assertEqual(f.skills.poll_replies(), raw)
        commit = f.store._commit
        at = []
        def slow(draft):
            f.clock.advance(delay)
            commit(draft)
            at.append(f.clock())

        with patch.object(f.store, '_commit', side_effect=slow):
            packets = r.accepted(raw)
        self.assertEqual(len(at), 1)
        self.assertLess(r.boss['hp'][0], before['hp'][0])
        errors = [v for k, v in f.events if k == 'career_description_phase_exception']
        self.assertEqual(len(errors), int(failure), errors)
        self.assertTrue(all(v['store_unchanged'] for v in errors))
        saved = copy.deepcopy((e.state, r.boss, f.store.state, r.rng.getstate()))
        self.assertEqual(r.accepted(raw), [])
        self.assertEqual((e.state, r.boss, f.store.state, r.rng.getstate()), saved)
        return f, e, before, packets, at[0]

    def test_live_tianfeng_stops_at_current_position_and_expires(self):
        f, e, before, packets, at = self.hit(.3)
        node = f.r.boss
        self.assertEqual((node['physical'], node['wire']), position(before, at))
        self.assertIsNone(node['step'])
        self.assertTrue(e.controlled(node['actor']))
        until = e.state['status']['career_controls'][str(node['actor'])]['until']
        f.clock.advance(until-f.clock())
        self.assertFalse(e.controlled(node['actor']))

    def test_expired_tianfeng_keeps_walk_and_damage_without_stop(self):
        f, e, before, packets, at = self.hit(2.5)
        self.assertEqual(f.r.boss['step'], before['step'])
        self.assertFalse(e.controlled(f.r.boss['actor']))
        self.assertFalse([p for p in packets if int.from_bytes(p[4:8], 'big') == 7
                          and int.from_bytes(p[12:20], 'big') == f.r.boss['actor']])

    def test_failed_tianfeng_store_retries_current_stop_once(self):
        f, e, before, packets, at = self.hit(.3, failure=True)
        self.assertEqual((f.r.boss['physical'], f.r.boss['wire']), position(before, at))
        self.assertIsNone(f.r.boss['step'])
        stops = [p for p in packets if int.from_bytes(p[4:8], 'big') == 7
                 and int.from_bytes(p[12:20], 'big') == f.r.boss['actor']]
        self.assertEqual(len(stops), 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
