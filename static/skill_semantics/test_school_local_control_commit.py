"""真武控制保存期间的原截止与NPC实际停止位置。"""
import copy
import unittest
from unittest.mock import patch

from static.skill_semantics import test_zhenwu_control_channel as controls
from native_dungeon_units import position


class LocalControlCommitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        controls.ControlChannelTests.setUpClass()
        cls.profiles = controls.ControlChannelTests.profiles

    ready = controls.ControlChannelTests.ready
    cast = controls.ControlChannelTests.cast

    def delayed_liyuan(self, delay, *, private=True):
        f, w, e = self.ready(private=private)
        if private:
            node = w.boss
            start = node['physical']
            wire = node['wire']
            node['step'] = dict(start=start, end=(start[0]+200, *start[1:]),
                wire_start=wire, wire_end=(wire[0]+200, *wire[1:]),
                begin=e.clock(), end_at=e.clock()+10)
        else:
            origin = tuple(f.f.terrain.pos)
            node = w.state['mobs'][sorted(w.state['mobs'])[0]]
            node['physical_position'] = (origin[0]+100, *origin[1:])
        before = copy.deepcopy(node)
        commit = w.store._commit
        committed = []

        def slow(draft):
            if not committed:
                if private:
                    f.clock.advance(delay)
                else:
                    f.f.clock.now += delay
                commit(draft)
                committed.append(e.clock())
            else:
                commit(draft)

        with patch.object(w.store, '_commit', side_effect=slow):
            packets = self.cast(f, w, e, 18106001, 6701)
        self.assertEqual(len(committed), 1)
        self.assertFalse([v for k, v in f.events if k == 'career_description_phase_exception'])
        node = w.boss if private else w.state['mobs'][before['actor']]
        return f, w, e, before, node, packets

    def test_live_control_stops_private_npc_at_commit_position(self):
        f, w, e, before, node, packets = self.delayed_liyuan(.8)
        expected = position(before, e.clock())
        self.assertTrue(e.controlled(node['actor']))
        self.assertIsNone(node['step'])
        self.assertEqual((node['physical'], node['wire']), expected)

    def test_expired_control_keeps_private_npc_walk_and_emits_no_stop(self):
        f, w, e, before, node, packets = self.delayed_liyuan(5)
        self.assertFalse(e.controlled(node['actor']))
        self.assertEqual(node['step'], before['step'])
        self.assertEqual(position(node, e.clock()), position(before, e.clock()))
        stops = [p for p in packets if int.from_bytes(p[4:8], 'big') == 7
                 and int.from_bytes(p[12:20], 'big') == node['actor']]
        self.assertEqual(stops, [])

    def test_expired_control_emits_no_world_npc_stop(self):
        f, w, e, before, node, packets = self.delayed_liyuan(5, private=False)
        self.assertFalse(e.controlled(node['actor']))
        stops = [p for p in packets if int.from_bytes(p[4:8], 'big') == 7
                 and int.from_bytes(p[12:20], 'big') == node['actor']]
        self.assertEqual(stops, [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
