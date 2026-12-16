"""真实角色会话在多次取消空间动作后仍能完成下一次原动作。"""
import unittest
import test_fashion_spatial_cast as spatial


class SpatialSessionCancellationTests(unittest.TestCase):
    start = spatial.SpatialTests.start
    sample = spatial.SpatialTests.sample
    queue = spatial.SpatialTests.queue
    answer = spatial.SpatialTests.answer

    def test_cancelled_queries_release_capacity_before_next_real_cast(self):
        self.start()
        before = self.store.path.read_bytes()
        for flow in range(1, 18):
            self.queue(flow=flow)
            self.e.cancel('other_accepted_cast')
            self.assertEqual(self.s.poll(), [])
        self.assertEqual(self.s.placement.waiting, {})
        self.assertEqual(self.s.placement.results, {})
        self.assertEqual(self.store.path.read_bytes(), before)
        self.queue(flow=18)
        self.answer()
        out = self.s.poll()
        out += self.c.accepted_combat(self.c.active[0].poll_replies())
        self.assertTrue(self.e.last_result['accepted'], self.e.last_result)
        self.assertIn(0x15f, map(spatial.fixture.op, out))
        self.assertIn((20200709, 18), self.e.seen)
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertIsNone(self.s.pending)
        self.assertEqual(self.s.placement.waiting, {})
        self.assertEqual(self.s.placement.results, {})


if __name__ == '__main__':
    unittest.main()
