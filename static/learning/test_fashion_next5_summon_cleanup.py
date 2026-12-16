"""真实召唤请求结束后，不保留高度或空间查询票据。"""
import unittest
from unittest.mock import patch
import test_fashion_panda_summons as panda


class SummonQueryCleanupTests(unittest.TestCase):
    case = panda.PandaSummonTests.case
    error = panda.PandaSummonTests.error
    start = panda.PandaSummonTests.start
    sample = panda.PandaSummonTests.sample
    queue = panda.PandaSummonTests.queue
    height = panda.PandaSummonTests.height
    space = panda.PandaSummonTests.space

    @classmethod
    def setUpClass(cls):
        panda.PandaSummonTests.setUpClass()
        cls.catalog = panda.PandaSummonTests.catalog
        cls.profiles = panda.PandaSummonTests.profiles

    def prepare(self, phase):
        self.start()
        self.queue()
        job = self.m.pending
        height = job['ticket']
        if phase != 'height_waiting':
            self.height()
        if phase.startswith('space'):
            self.assertEqual(self.m.poll(), [])
            if phase == 'space_ready':
                self.space()
        return job, height, job.get('space')

    def assert_released(self, height, space):
        self.assertIsNone(self.m.pending)
        self.assertNotIn(height, self.terrain.waiting)
        self.assertNotIn(height, self.terrain.results)
        if space is not None:
            self.assertNotIn(space, self.m.placement.waiting)
            self.assertNotIn(space, self.m.placement.results)
        self.assertIsNone(self.m.group)
        self.assertEqual(self.m.cooldowns, {})

    def test_scope_change_releases_height_and_space_in_both_response_states(self):
        for phase in ('height_waiting', 'height_ready', 'space_waiting', 'space_ready'):
            with self.subTest(phase=phase):
                job, height, space = self.prepare(phase)
                self.c.scene_ready = False
                with patch.object(self.store, '_commit', wraps=self.store._commit) as writer:
                    self.m.poll()
                self.assertFalse(writer.called)
                self.assert_released(height, space)

    def test_explicit_clear_releases_height_and_space_in_both_response_states(self):
        for phase in ('height_waiting', 'height_ready', 'space_waiting', 'space_ready'):
            with self.subTest(phase=phase):
                job, height, space = self.prepare(phase)
                self.m.clear()
                self.assert_released(height, space)

    def test_terminal_timeout_or_death_releases_unconsumed_queries(self):
        for phase in ('height_ready', 'space_ready'):
            for mode in ('timeout', 'death'):
                with self.subTest(phase=phase, mode=mode):
                    job, height, space = self.prepare(phase)
                    if mode == 'timeout':
                        self.now = job['deadline']
                        self.sample()
                    else:
                        self.store.state.powers[0] = (0, 280)
                    with patch.object(self.store, '_commit', wraps=self.store._commit) as writer:
                        self.m.poll()
                    self.assertFalse(writer.called)
                    self.assert_released(height, space)

    def test_clear_preserves_other_queries_and_same_flow_can_retry(self):
        job, height, space = self.prepare('space_ready')
        own_query = next(row['payload'] for row in reversed(self.sent)
            if row['type'] == 'fashion_placement_query')
        other_height = self.terrain.request(panda.SCENE, panda.ACTOR, 10001,
            [dict(key='other', x=10000, y=20000)], 3000)
        self.height()
        other_space = self.m.placement.request(panda.SCENE, panda.ACTOR, 10001,
            panda.ROOT, [10000., 20000., 3000.])
        self.space()
        self.m.clear()
        self.assert_released(height, space)
        self.assertIn(other_height, self.terrain.waiting)
        self.assertIn(other_height, self.terrain.results)
        self.assertIn(other_space, self.m.placement.waiting)
        self.assertIn(other_space, self.m.placement.results)
        self.assertFalse(self.terrain.receive(dict(own_query, kind='fashion_placement_result',
            known=True, cylinder_ok=True, summon_ok=True)))
        self.terrain.cancel_height(other_height)
        self.m.placement.cancel(other_space)
        self.queue()
        self.height()
        self.assertEqual(self.m.poll(), [])
        self.space()
        out = self.m.poll()
        self.assertIsNotNone(self.m.group)
        self.assertIn(0x58d, [int.from_bytes(packet[4:8], 'big') for packet in out])
        self.assertIn((panda.ACTOR, panda.ROOT), self.m.cooldowns)


if __name__ == '__main__':
    unittest.main()
