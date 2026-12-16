"""真实Coordinator/Store与原空间桥的group9/67跨路由回归。"""
from pathlib import Path
import copy
import sys
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE / 'static'), str(CORE / 'static/learning')]
import test_fashion_spatial_cast as spatial
import test_fashion_shangwan as ride
import fashion_shangwan as shangwan
from cooldown_protocol import CooldownRow, decode_cooldown
from native_skill_cooldowns import binding

LANYUE, YULUN, LOTUS = 20162407, 20182846, 20200716


def rows(packets):
    return [row for p in packets if spatial.fixture.op(p) == 0x4269 for row in decode_cooldown(p)[1]]


class CrossGroupSessionTests(unittest.TestCase):
    sample = spatial.SpatialTests.sample
    queue = spatial.SpatialTests.queue
    answer = spatial.SpatialTests.answer
    finish = spatial.SpatialTests.finish
    wear = ride.ShangwanTests.wear

    def start(self, root, *others):
        spatial.SpatialTests.start(self, root, gender=1, additional_spells=others)
        self.m = self.c.fashion_summons
        self.m.clock = lambda: self.now
        self.events = []
        self.m.emit = lambda name, **data: self.events.append((name, data))

    def cast(self, spell, flow=1):
        return self.c.handle_request(0x172, spatial.request(spell, flow, actor=self.owner))

    def summon(self, spell, flow=1):
        self.assertEqual(self.cast(spell, flow), [])
        self.assertIsNotNone(self.m.pending)
        self.sample()
        q = next(v['payload'] for v in reversed(self.sent) if v['type'] == 'fashion_placement_query')
        self.assertTrue(self.terrain.receive(dict(q, kind='fashion_placement_result', known=True,
            cylinder_ok=True, summon_ok=None, sample_sequence=self.sequence)))
        return self.m.poll()

    def test_original_target_groups_and_durations(self):
        for spell, expected in ((LANYUE, [(0, 600), (9, 700)]),
                                (YULUN, [(0, 600), (9, 700)]),
                                (shangwan.ROOT, [(0, 1000), (67, 1000)]),
                                (LOTUS, [(0, 1000), (67, 1000)])):
            with self.subTest(spell=spell):
                self.assertEqual([(g['id'], int(g['duration_ms'])) for g in binding(spell)['groups']], expected)

    def test_yulun_group9_blocks_lanyue_after_group0_expires(self):
        self.start(LANYUE, YULUN)
        self.assertIn(CooldownRow(0, 9, 700, 700), rows(self.summon(YULUN)))
        self.m.clear_group(YULUN)
        self.now = self.m.cooldowns[(self.owner, 9)] - .0625
        self.sample()
        self.queue(LANYUE, 2)
        self.answer()
        with patch.object(self.store, '_commit', wraps=self.store._commit) as writer:
            out = self.s.poll()
        self.assertIn(0x17d, map(spatial.fixture.op, out))
        self.assertFalse(self.e.last_result['accepted'], self.e.last_result)
        self.assertIn('共享冷却', self.e.last_result['reason'])
        writer.assert_not_called()

    def test_lanyue_commits_group9_and_blocks_yulun(self):
        self.start(LANYUE, YULUN)
        self.queue(LANYUE)
        out = self.finish()
        self.assertTrue(self.e.last_result['accepted'], self.e.last_result)
        self.assertIn(CooldownRow(0, 9, 700, 700), rows(out))
        self.assertEqual(self.m.cooldowns[(self.owner, 9)], 100.7)
        self.now = self.m.cooldowns[(self.owner, 9)] - .0625
        self.sample()
        self.assertIn(0x17d, map(spatial.fixture.op, self.cast(YULUN, 2)))
        self.assertIsNone(self.m.pending)
        self.assertEqual([r for r in rows(self.m.sync_cooldown()) if (r.type, r.id) == (0, 9)],
                         [CooldownRow(0, 9, 63, 700)])

    def test_lotus_group67_blocks_equipped_shangwan_before_store(self):
        self.start(shangwan.ROOT, LOTUS)
        self.wear(2572)
        self.assertIn(CooldownRow(0, 67, 1000, 1000), rows(self.summon(LOTUS)))
        self.sample()
        disk = self.store.path.read_bytes()
        with patch.object(self.store, '_commit', wraps=self.store._commit) as writer:
            out = self.cast(shangwan.ROOT, 2)
        self.assertIn(0x17d, map(spatial.fixture.op, out))
        writer.assert_not_called()
        self.assertEqual(self.store.path.read_bytes(), disk)
        self.assertNotIn(shangwan.ROOT, self.m.groups)

    def test_shangwan_installs_unified_group67_and_blocks_lotus(self):
        self.start(shangwan.ROOT, LOTUS)
        self.wear(2572)
        with patch.object(self.store, '_commit', wraps=self.store._commit) as writer:
            out = self.cast(shangwan.ROOT)
        writer.assert_called_once()
        self.assertIn(CooldownRow(0, 67, 1000, 1000), rows(out))
        self.assertIn(shangwan.ROOT, self.m.groups)
        self.sample()
        self.assertIn(0x17d, map(spatial.fixture.op, self.cast(LOTUS, 2)))
        self.assertIsNone(self.m.pending)
        self.assertEqual(self.m.cooldowns.get((self.owner, 67)), 101.)
        self.assertEqual(self.m.cooldowns.get((self.owner, 0)), 101.)

    def test_queued_lotus_rechecks_shangwan_commit(self):
        self.start(shangwan.ROOT, LOTUS)
        self.wear(2572)
        self.assertEqual(self.cast(LOTUS), [])
        self.assertIsNotNone(self.m.pending)
        self.assertIn(0x15f, map(spatial.fixture.op, self.cast(shangwan.ROOT, 2)))
        self.sample()
        q = next(v['payload'] for v in reversed(self.sent) if v['type'] == 'fashion_placement_query')
        self.assertTrue(self.terrain.receive(dict(q, kind='fashion_placement_result', known=True,
            cylinder_ok=True, summon_ok=None, sample_sequence=self.sequence)))
        with patch.object(self.store, '_commit', wraps=self.store._commit) as writer:
            out = self.m.poll()
        self.assertIn(0x17d, map(spatial.fixture.op, out))
        writer.assert_not_called()
        self.assertNotIn(LOTUS, self.m.groups)
        self.assertIn('冷却', self.events[-1][1]['reason'])

    def test_shangwan_store_failure_does_not_install_and_retry_is_once(self):
        self.start(shangwan.ROOT, LOTUS)
        self.wear(2572)
        disk, before = self.store.path.read_bytes(), copy.deepcopy(self.m.cooldowns)
        with patch.object(self.store, '_commit', side_effect=OSError('next6 cross store refused')) as writer:
            self.assertIn(0x17d, map(spatial.fixture.op, self.cast(shangwan.ROOT)))
        writer.assert_called_once()
        self.assertEqual(self.m.cooldowns, before)
        self.assertEqual(self.store.path.read_bytes(), disk)
        self.assertNotIn(shangwan.ROOT, self.m.groups)
        with patch.object(self.store, '_commit', wraps=self.store._commit) as writer:
            out = self.cast(shangwan.ROOT)
            committed = copy.deepcopy(self.m.cooldowns)
            self.assertEqual(self.cast(shangwan.ROOT), [])
        writer.assert_called_once()
        self.assertEqual(self.m.cooldowns, committed)
        self.assertEqual(committed.get((self.owner, 67)), 101.)
        self.assertEqual(rows(out), [CooldownRow(0, 0, 1000, 1000), CooldownRow(0, 67, 1000, 1000)])

    def test_shangwan_sync_has_one_actual_record_per_shared_group(self):
        self.start(shangwan.ROOT, LOTUS)
        self.wear(2572)
        self.cast(shangwan.ROOT)
        self.now += .125
        self.assertEqual([r for r in rows(self.m.sync_cooldown()) if r.type == 0],
                         [CooldownRow(0, 0, 875, 1000), CooldownRow(0, 67, 875, 1000)])
        self.assertEqual(self.m.shared_group_records.get((self.owner, 67)), (101., 1000))
        self.assertEqual(self.m.performance_gcd, (self.owner, 101., 1000))
        self.now = 101.
        self.assertEqual([r for r in rows(self.m.sync_cooldown()) if r.type == 0], [])

    def test_lanyue_rechecks_group9_between_plan_and_commit(self):
        self.start(LANYUE)
        self.queue(LANYUE)
        self.answer()
        plan = self.e.plan

        def concurrent_group(*args, **kwargs):
            result = plan(*args, **kwargs)
            self.m.cooldowns[(self.owner, 9)] = 101.
            return result

        with patch.object(self.e, 'plan', side_effect=concurrent_group), \
             patch.object(self.store, '_commit', wraps=self.store._commit) as writer:
            out = self.s.poll()
        self.assertIn(0x17d, map(spatial.fixture.op, out))
        self.assertIn('共享冷却', self.e.last_result['reason'])
        self.assertEqual(self.m.cooldowns, {(self.owner, 9): 101.})
        self.assertEqual(self.m.shared_group_records, {})
        writer.assert_not_called()

    def test_group67_without_group0_blocks_snowball_before_queue(self):
        self.start(shangwan.ROOT)
        self.wear(shangwan.SNOWBALL_FASHION)
        # 只置真实统一账本的group67，隔离group0和子技能自身CD门禁。
        self.m.cooldowns[(self.owner, 67)] = 101.
        sent = len(self.sent)
        with patch.object(self.store, '_commit', wraps=self.store._commit) as writer:
            out = self.cast(shangwan.ROOT)
        self.assertIn(0x17d, map(spatial.fixture.op, out))
        self.assertIsNone(self.m.pending)
        self.assertEqual(len(self.sent), sent)
        writer.assert_not_called()

    def test_snowball_rechecks_original_root_group67_before_store(self):
        self.start(shangwan.ROOT)
        self.wear(shangwan.SNOWBALL_FASHION)
        self.assertNotIn(0x17d, map(spatial.fixture.op, self.cast(shangwan.ROOT)))
        self.assertIsNotNone(self.m.pending)
        self.m.cooldowns[(self.owner, 67)] = 101.
        self.answer()
        with patch.object(self.store, '_commit', wraps=self.store._commit) as writer:
            out = self.m.poll()
        self.assertIn(0x17d, map(spatial.fixture.op, out))
        self.assertIn('共享冷却', self.events[-1][1]['reason'])
        self.assertIsNone(self.m.pending)
        writer.assert_not_called()
        self.assertEqual(self.m.cooldowns, {(self.owner, 67): 101.})

    def test_book_glider_uses_its_actual_group67_at_store_acceptance(self):
        self.start(20201242, LOTUS)
        with patch.object(self.store, '_commit', wraps=self.store._commit) as writer:
            out = self.cast(20201242)
        writer.assert_called_once()
        self.assertIn(CooldownRow(0, 67, 1000, 1000), rows(out))
        self.assertEqual(self.m.cooldowns[(self.owner, 67)], 101.)
        self.assertIn(0x17d, map(spatial.fixture.op, self.cast(LOTUS, 2)))
        self.assertIsNone(self.m.pending)

    def test_ground_root_keeps_group0_and67_and_exact_deadline_allows_lotus(self):
        self.start(shangwan.ROOT, LOTUS)
        self.wear(shangwan.TEETERBOARD_ID)
        with patch.object(self.store, '_commit', wraps=self.store._commit) as writer:
            out = self.cast(shangwan.ROOT)
        writer.assert_called_once()
        self.assertEqual([r for r in rows(out) if r.type == 0],
                         [CooldownRow(0, 0, 1000, 1000), CooldownRow(0, 67, 1000, 1000)])
        self.assertEqual(self.m.cooldowns[(self.owner, 67)], 101.)
        self.now = 101.
        self.sample()
        self.assertIn(CooldownRow(0, 67, 1000, 1000), rows(self.summon(LOTUS, 2)))
        self.assertEqual(self.m.shared_group_records[(self.owner, 67)], (102., 1000))
        self.assertEqual([r for r in rows(self.m.sync_cooldown()) if r.type == 0],
                         [CooldownRow(0, 0, 1000, 1000), CooldownRow(0, 67, 1000, 1000)])

    def test_other_group_and_other_actor_do_not_block_shangwan(self):
        for key_kind in ('other_group', 'other_actor'):
            with self.subTest(key_kind=key_kind):
                self.start(shangwan.ROOT)
                self.wear(2572)
                key = (self.owner, 9) if key_kind == 'other_group' else (self.owner + 1, 67)
                self.m.cooldowns[key] = 110.
                with patch.object(self.store, '_commit', wraps=self.store._commit) as writer:
                    out = self.cast(shangwan.ROOT)
                writer.assert_called_once()
                self.assertIn(CooldownRow(0, 67, 1000, 1000), rows(out))
                self.assertEqual(self.m.cooldowns[key], 110.)


if __name__ == '__main__':
    unittest.main()
