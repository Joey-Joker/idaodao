"""空间动作取消后释放本次查询，不占用共享空间查询额度。"""
from pathlib import Path
import copy, struct, sys, unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE / 'static/learning'), str(CORE / 'static')]
from career_profiles import load_profiles
from native_entry_skills import EntrySkills
from native_fashion_spatial_cast import SpatialCast
from npc_terrain import TerrainBridge


class SpatialCancellationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profile = load_profiles(130)[5]

    def start(self):
        self.now = 100.
        self.sequence = 0
        self.owner = 281475032260659
        self.sent = []
        self.terrain = TerrainBridge(clock=lambda: self.now)
        self.terrain.bind(self.sent.append)
        profile = copy.deepcopy(self.profile)
        profile['_literal_book_skills'] = [20200709]
        self.e = EntrySkills(self.owner, profile, clock=lambda: self.now)
        self.store = SimpleNamespace(state=SimpleNamespace(powers=[(100, 280)], travel={'pending': None}),
            _commit=Mock())
        self.c = SimpleNamespace(scene_ready=True, role={'actor_id': self.owner}, profile=profile,
            npcs=SimpleNamespace(scene='a' * 32, map_id=10001), instance_id=0,
            active=[SimpleNamespace(entry_skills=self.e), None, SimpleNamespace(store=self.store)],
            _handle_request=Mock(return_value=[b'checked_cast']))
        self.s = SpatialCast(self.c, self.terrain, lambda *args, **kw: None, clock=lambda: self.now)
        self.terrain.activate(self.c.npcs.scene, self.owner, self.c.npcs.map_id)
        self.sample()

    def sample(self):
        self.sequence += 1
        self.assertTrue(self.terrain.receive(dict(kind='npc_player_sample', scene=self.c.npcs.scene,
            actor=str(self.owner), map_id=self.c.npcs.map_id, position=[10000, 20000, 1500, 0],
            physical_position=[10000, 20000, 3000], z_factor=2, placement_sequence=self.sequence,
            native_status=dict(water=dict(known=True, value=False, status_enum=24, reason='test', nodes=0, bytes=10),
                battle=dict(known=True, value=False, actor_state=0, reason='test', bytes=298)))))

    def queue(self, flow=1):
        body = struct.pack('>IIHBffQB', 20200709, 20200709, flow, 3, 0., 0., 0, 0)
        packet = struct.pack('>IIIIQI', 28 + len(body), 0x172, 0, flow, self.owner, 0x172) + body
        self.assertEqual(self.s.handle(0x172, packet), [])
        self.assertIsNotNone(self.s.pending)

    def answer(self):
        query = dict(self.sent[-1]['payload'])
        self.sample()
        self.assertTrue(self.terrain.receive(dict(query, kind='fashion_placement_result',
            known=True, cylinder_ok=True, summon_ok=None, sample_sequence=self.sequence)))

    def test_cancel_releases_waiting_and_completed_queries_and_rejects_late_result(self):
        for completed in (False, True):
            with self.subTest(completed=completed):
                self.start()
                self.queue(flow=1 + completed)
                ticket = self.s.pending['ticket']
                query = dict(self.sent[-1]['payload'])
                if completed:
                    self.answer()
                self.e.cancel('other_accepted_cast')
                with patch.object(self.store, '_commit', wraps=self.store._commit) as writer:
                    self.assertEqual(self.s.poll(), [])
                self.assertFalse(writer.called)
                self.assertIsNone(self.s.pending)
                self.assertNotIn(ticket, self.s.placement.waiting)
                self.assertNotIn(ticket, self.s.placement.results)
                self.assertFalse(self.terrain.receive(dict(query, kind='fashion_placement_result',
                    known=False, cylinder_ok=None, summon_ok=None, reason='late cancelled query')))

    def test_clear_releases_only_owned_query_and_preserves_other_result(self):
        for completed in (False, True):
            with self.subTest(completed=completed):
                self.start()
                self.queue(flow=1 + completed)
                ticket = self.s.pending['ticket']
                if completed:
                    self.answer()
                bridge = self.s.placement
                other = bridge.request(self.c.npcs.scene, self.owner, self.c.npcs.map_id,
                    20200709, [10000., 20000., 3000.])
                payload = dict(self.sent[-1]['payload'], kind='fashion_placement_result',
                    known=False, cylinder_ok=None, summon_ok=None, reason='independent query')
                self.assertTrue(self.terrain.receive(payload))
                self.assertEqual(self.s.clear(), [])
                self.assertEqual(self.s.clear(), [])
                self.assertNotIn(ticket, bridge.waiting)
                self.assertNotIn(ticket, bridge.results)
                self.assertIn(other, bridge.waiting)
                self.assertEqual(bridge.take(other), payload)

    def test_seventeen_cancelled_actions_do_not_exhaust_shared_query_capacity(self):
        self.start()
        for flow in range(1, 18):
            self.queue(flow=flow)
            self.e.cancel('other_accepted_cast')
            self.assertEqual(self.s.poll(), [])
        self.queue(flow=18)
        self.answer()
        out = self.s.poll()
        self.assertEqual(out, [b'checked_cast'])
        self.c._handle_request.assert_called_once()
        self.assertTrue(self.c._handle_request.call_args.kwargs['spatial']['cylinder_ok'])
        self.assertEqual(self.s.placement.waiting, {})
        self.assertEqual(self.s.placement.results, {})

    def test_scene_or_sender_invalidation_releases_completed_query(self):
        for mode in ('scene', 'sender'):
            with self.subTest(mode=mode):
                self.start()
                self.queue(flow=1 if mode == 'scene' else 2)
                self.answer()
                ticket = self.s.pending['ticket']
                sender = self.terrain.sender
                if mode == 'scene':
                    self.c.scene_ready = False
                else:
                    self.terrain.bind([].append)
                self.assertEqual(self.s.poll(), [])
                self.assertNotIn(ticket, self.s.placement.waiting)
                self.assertNotIn(ticket, self.s.placement.results)
                self.c.scene_ready = True
                if mode == 'sender':
                    self.terrain.bind(sender)
                self.sample()


if __name__ == '__main__':
    unittest.main()
