"""真实Coordinator/Store/socket：已回包享乐超时清理及同flow重试。"""
from pathlib import Path
import sys
import unittest

CORE = Path(__file__).resolve().parent
sys.path[:0] = [str(CORE), str(CORE / 'static'), str(CORE / 'static/learning')]

from static.learning import test_fashion_couch_public_visibility as visibility
import fashion_couch as couch

operation = visibility.operation


class CouchSessionLifecycleTests(unittest.TestCase):
    def test_ready_reply_timeout_then_same_flow_retry_on_real_sockets(self):
        f = visibility.CouchPublicVisibilityTests()
        self.addCleanup(f.doCleanups)
        f.setUp()
        a, b, _, owner, bed, group, _ = f.couch_connections()
        f.pump(b)
        _, sit, _, _ = f.sit(a, bed)
        f.pump(a, sit)
        f.pump(b)
        f.now += 10
        f.sample(a)
        f.sample(b, x=10010)
        f.pump(a)
        f.pump(b)
        manager = a.c.fashion_summons
        request = f.request_action(a, couch.DANCE, flow=3)
        self.assertEqual(a.c.handle_request(0x172, request), [])
        job = manager.pending
        f.answer_height(a, job['ticket'])
        self.assertIn(job['ticket'], a.terrain.waiting)
        self.assertIn(job['ticket'], a.terrain.results)
        query = next(e['payload'] for e in reversed(a.sent)
                     if e['type'] == 'npc_height_query' and e['payload']['request_id'] == job['ticket'])
        late = dict(query, kind='npc_height_result', points=[dict(p, ok=True, wire_z=1500, physical_z=3000, z_factor=2)
                                                           for p in query['points']])
        f.now = job['deadline']
        f.sample(a)
        f.sample(b, x=10010)
        denied = f.pump(a)
        self.assertEqual(sum(operation(p) == 0x17d for p in denied), 1)
        self.assertIsNone(manager.pending)
        self.assertNotIn(job['ticket'], a.terrain.waiting)
        self.assertNotIn(job['ticket'], a.terrain.results)
        self.assertFalse(a.terrain.receive(late))
        self.assertNotIn('height_ticket', group['couch'])
        self.assertNotIn('show', group['couch'])
        self.assertNotIn((owner, couch.DANCE), manager.cooldowns)
        self.assertNotIn(job['key'], manager.seen)
        self.assertFalse(any(operation(p) == 0x58d for p in [*denied, *f.pump(b)]))
        self.assertEqual(a.c.handle_request(0x172, request), [])
        retry = manager.pending
        self.assertNotEqual(job['ticket'], retry['ticket'])
        f.answer_height(a, retry['ticket'])
        delivered = f.pump(a)
        observed = f.pump(b)
        self.assertEqual(sum(operation(p) == 0x58d for p in delivered), 2)
        self.assertEqual(sum(operation(p) == 0x58d for p in observed), 2)
        self.assertEqual(len(group['couch']['show'][0]), 2)
        self.assertEqual(group['couch']['show'][1], f.now + 43)
        self.assertEqual(manager.cooldowns[(owner, couch.DANCE)], f.now + 45)
        self.assertTrue(manager.seen[job['key']])
        self.assertNotIn('height_ticket', group['couch'])
        self.assertNotIn(retry['ticket'], a.terrain.waiting)
        self.assertNotIn(retry['ticket'], a.terrain.results)
        self.assertIsNone(manager.pending)


if __name__ == '__main__':
    unittest.main(verbosity=2)
