"""扇舞动作书在实际离线角色上的四段引导与原限制回调。"""
import copy
import unittest
from unittest.mock import patch

import test_fashion_spatial_cast as spatial
from fashion_fan_skills import ROOT, STAGES, LOCK
from native_buff_protocol import build_buff_add, build_buff_remove


class FanDanceTests(unittest.TestCase):
    def start(self):
        self.scene = spatial.SpatialTests()
        self.addCleanup(self.scene.doCleanups)
        self.scene.start(ROOT)
        self.controller = self.scene.e
        self.actor = self.scene.owner
        self.coordinator = self.scene.c
        self.store = self.scene.store
        self.coordinator.handle_request(0x172, spatial.request(ROOT, actor=self.actor))
        self.assertTrue(self.controller.last_result['accepted'], self.controller.last_result)

    def poll_at(self, elapsed):
        self.scene.now = 100. + elapsed
        self.scene.sample()
        return self.coordinator.accepted_combat(self.coordinator.active[0].poll_replies())

    def own(self):
        return self.controller.state['buffs'].get(str(self.actor), {})

    @staticmethod
    def defaults(packets):
        return [int.from_bytes(p[12:16], 'big') for p in packets if spatial.fixture.op(p) == 0x15f]

    def test_four_original_stages_and_expiry(self):
        self.start()
        self.assertEqual(self.own(), {})
        self.assertTrue(all(not self.controller.handles(stage) for stage in STAGES))
        old = None
        for time, stage, lifetime in zip((0., 10., 20., 30.), STAGES, (12000, 12000, 12000, 9500)):
            with self.subTest(stage=stage):
                if time:
                    self.assertEqual(self.defaults(self.poll_at(time - .001)), [])
                out = self.poll_at(time)
                self.assertEqual(self.defaults(out), [stage])
                own = self.own()
                lock = own[str(LOCK)]
                self.assertEqual(lock['literal_book_source'], stage)
                self.assertIn(build_buff_add(self.actor, LOCK, self.actor, lock['serial'], lifetime,
                                             statuses=((29, 1),)), out)
                self.assertAlmostEqual(lock['until'] - self.scene.now, lifetime / 1000)
                if old is not None:
                    self.assertIn(build_buff_remove(self.actor, LOCK, old), out)
                old = lock['serial']
                self.assertEqual(own['400256']['literal_book_source'], STAGES[0])
        out = self.poll_at(39.5)
        self.assertIn(build_buff_remove(self.actor, LOCK, old), out)
        self.assertIn('400256', self.own())
        self.assertEqual(self.defaults(self.poll_at(40.)), [])
        self.assertEqual(self.own(), {})

    def test_control_interrupts_unless_original_category_ten_is_active(self):
        for protected in (False, True):
            with self.subTest(protected=protected):
                self.start()
                self.poll_at(0.)
                e = self.controller
                lock = self.own()[str(LOCK)]
                draft = copy.deepcopy(e.state)
                packets = []
                if protected:
                    e.add_buff(draft, self.actor, 20928, 15000, packets)
                e.add_buff(draft, self.actor, 1004, 3000, packets, source=self.actor + 1)
                cancelled = build_buff_remove(self.actor, LOCK, lock['serial'])
                self.assertEqual(cancelled in packets, not protected)
                self.assertEqual(self.own()[str(LOCK)], lock)
                e.state = draft
                self.assertEqual(self.defaults(self.poll_at(10.)), [STAGES[1]] if protected else [])
                if not protected:
                    self.assertIsNone(e.pending)

    def test_failed_first_phase_retries_without_installing_or_shortening_gap(self):
        self.start()
        e = self.controller
        issued = self.coordinator.active[0].poll_replies()
        original_state = copy.deepcopy(e.state)
        original_serial = e.serial
        original_file = self.store.path.read_bytes()
        with patch.object(self.store, '_commit', side_effect=OSError('temporary write failure')):
            self.assertEqual(self.coordinator.accepted_combat(issued), [])
        self.assertEqual(e.state, original_state)
        self.assertEqual(e.serial, original_serial)
        self.assertEqual(self.store.path.read_bytes(), original_file)
        self.assertEqual(self.defaults(self.poll_at(.25)), [STAGES[0]])
        self.assertEqual(self.defaults(self.poll_at(10.)), [])
        self.assertEqual(self.defaults(self.poll_at(10.25)), [STAGES[1]])


if __name__ == '__main__':
    unittest.main()
