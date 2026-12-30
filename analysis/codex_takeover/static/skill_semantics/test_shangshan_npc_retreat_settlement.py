"""NPC金刚碎保存期间的姿态变化不能重放原后撤路径。"""
import unittest
from unittest.mock import patch

from native_dungeon_packets import _cast_layout
from static.skill_semantics.test_career_counter_motion_production import CounterMotionProductionTests


class NpcRetreatSettlementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        CounterMotionProductionTests.setUpClass()
        cls.profiles = CounterMotionProductionTests.profiles

    guard = CounterMotionProductionTests.guard
    pending = CounterMotionProductionTests.pending
    answer = CounterMotionProductionTests.answer

    def test_counter_damage_survives_post_store_drift_without_old_retreat(self):
        for delta in ((120, 0, 0, 0), (0, 0, 200, 0), (0, 0, 0, 1)):
            with self.subTest(delta=delta):
                f, e, job, before, rng, flow = self.pending()
                self.answer(f, job)
                commit = f.store._commit

                def drift(draft):
                    result = commit(draft)
                    f.f.terrain.point = tuple(v + d for v, d in zip(f.f.terrain.point, delta))
                    return result

                with patch.object(f.store, '_commit', side_effect=drift) as writes:
                    packets = f.r._attack(f.f.terrain.point)
                self.assertEqual(writes.call_count, 1)
                self.assertLess(f.r.boss['hp'][0], before[2]['hp'][0])
                self.assertEqual(f.store.state.powers[0], before[1].powers[0])
                self.assertEqual(f.r.flow, flow + 1)
                visuals = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x15f]
                self.assertTrue(any(37 in _cast_layout(p)[3] for p in visuals))
                self.assertFalse(any(31 in _cast_layout(p)[3] for p in visuals))
                self.assertNotIn('career_counter_motion_issued', e.state['status'])

    def test_missing_post_store_pose_keeps_counter_receipt_without_retreat(self):
        f, e, job, before, rng, flow = self.pending()
        self.answer(f, job)
        commit = f.store._commit

        def lose_pose(draft):
            result = commit(draft)
            f.f.terrain.have_sample = False
            return result

        with patch.object(f.store, '_commit', side_effect=lose_pose):
            packets = f.r._attack(f.f.terrain.point)
        self.assertLess(f.r.boss['hp'][0], before[2]['hp'][0])
        self.assertEqual(f.store.state.powers[0], before[1].powers[0])
        self.assertEqual(f.r.flow, flow + 1)
        self.assertNotIn('career_counter_motion_issued', e.state['status'])
        receipts = e.state['status']['career_counter_motion_receipts']
        self.assertEqual(len(receipts), 1)
        self.assertIn(receipts[0], f.store.state.travel['instance']['casts'])
        visuals = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x15f]
        self.assertTrue(any(37 in _cast_layout(p)[3] for p in visuals))
        self.assertFalse(any(31 in _cast_layout(p)[3] for p in visuals))

    def test_small_post_store_drift_rebases_start_and_keeps_grounded_endpoint(self):
        f, e, job, before, rng, flow = self.pending()
        self.answer(f, job)
        commit = f.store._commit

        def drift(draft):
            result = commit(draft)
            x, y, z, layer = f.f.terrain.point
            f.f.terrain.point = (x + 60, y, z, layer)
            return result

        with patch.object(f.store, '_commit', side_effect=drift):
            packets = f.r._attack(f.f.terrain.point)
        visual, = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x15f
                   and 31 in _cast_layout(p)[3]]
        offset = _cast_layout(visual)[1] + 1
        self.assertEqual(visual[offset:offset + 2], bytes((31, 0)))
        xyz = tuple(int.from_bytes(visual[i:i + 3], 'big') for i in range(offset + 5, offset + 14, 3))
        self.assertEqual(xyz, (*f.f.terrain.point[:2], f.f.terrain.wire_z))
        self.assertEqual(e.state['status']['career_counter_motion_issued']['endpoint'],
                         (job.points[-1]['x'], job.points[-1]['y'], 10, job.points[-1]['layer']))
        self.assertLess(f.r.boss['hp'][0], before[2]['hp'][0])
        self.assertIn(37, _cast_layout(visual)[3])
