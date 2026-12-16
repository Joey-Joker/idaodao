"""真实白鹭公共冷却阻挡公共揽月，并保留揽月原共享组时长。"""
from pathlib import Path
import copy
import sys
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE / 'static'), str(CORE / 'static/learning')]
import test_fashion_next6_cross_groups as cross

WHITE_EGRET = 20182907


class PublicGCDSessionTests(unittest.TestCase):
    sample = cross.CrossGroupSessionTests.sample
    cast = cross.CrossGroupSessionTests.cast
    queue = cross.CrossGroupSessionTests.queue
    answer = cross.CrossGroupSessionTests.answer

    def start(self):
        cross.CrossGroupSessionTests.start(self, cross.LANYUE, WHITE_EGRET)
        self.c.white_egret_summons.clock = lambda: self.now
        self.c.travel.clock = lambda: self.now
        self.assertTrue(self.c.world_mobs.active())
        self.assertIsNone(self.store.state.travel.get('instance'))
        spawned = self.cast(WHITE_EGRET, 60)
        self.assertIn(cross.CooldownRow(0, 0, 1000, 1000), cross.rows(spawned))
        self.assertIsNotNone(self.c.white_egret_summons.group)
        self.assertTrue(self.c.world_mobs.active())
        self.assertIsNone(self.store.state.travel.get('instance'))
        self.assertEqual(self.m.cooldowns, {(self.owner, 0): 101.0})
        self.assertEqual(self.m.performance_gcd, (self.owner, 101.0, 1000))
        self.assertEqual(self.m.shared_group_records, {})
        self.assertNotIn(cross.binding(cross.LANYUE)['cd_id'], self.c.world_mobs.cooldowns)

    def test_original_lanyue_group0_600ms_and_group9_700ms(self):
        self.assertEqual([(g['id'], int(g['duration_ms']))
                          for g in cross.binding(cross.LANYUE)['groups']],
                         [(0, 600), (9, 700)])
        self.assertEqual([(g['id'], int(g['duration_ms']))
                          for g in cross.binding(WHITE_EGRET)['groups']],
                         [(0, 1000)])

    def test_real_egret_group0_blocks_public_lanyue_without_store_or_ledger_changes(self):
        self.start()
        self.now = self.m.cooldowns[(self.owner, 0)] - .0625
        self.sample()
        self.assertEqual([self.m.clock(), self.e.clock(), self.c.dungeon.clock(),
                          self.c.world_mobs.clock()], [self.now] * 4)
        before = copy.deepcopy(self.m.cooldowns)
        shared = copy.deepcopy(self.m.shared_group_records)
        gcd = self.m.performance_gcd
        native = copy.deepcopy(self.c.world_mobs.cooldowns)
        portal = copy.deepcopy(self.c.white_egret_summons.cooldowns)
        disk = self.store.path.read_bytes()
        self.queue(cross.LANYUE, 61)
        self.answer()
        with patch.object(self.store, '_commit', wraps=self.store._commit) as commits:
            rejected = self.s.poll()
        commits.assert_not_called()
        rejected += self.c.accepted_combat(self.c.active[0].poll_replies())
        self.assertFalse(self.e.last_result['accepted'], self.e.last_result)
        self.assertIn('冷却', self.e.last_result['reason'])
        self.assertIn(0x17d, map(cross.spatial.fixture.op, rejected))
        self.assertNotIn(0x15f, map(cross.spatial.fixture.op, rejected))
        self.assertEqual(cross.rows(rejected), [])
        self.assertEqual(self.m.cooldowns, before)
        self.assertEqual(self.m.shared_group_records, shared)
        self.assertEqual(self.m.performance_gcd, gcd)
        self.assertEqual(self.c.world_mobs.cooldowns, native)
        self.assertEqual(self.c.white_egret_summons.cooldowns, portal)
        self.assertEqual(self.store.path.read_bytes(), disk)
        self.assertIsNone(self.s.pending)
        self.assertNotIn((cross.LANYUE, 61), self.e.seen)

    def test_exact_egret_group0_deadline_accepts_and_keeps_original_groups(self):
        self.start()
        self.now = self.m.cooldowns[(self.owner, 0)]
        self.assertEqual(self.now, 101.0)
        self.sample()
        disk = self.store.path.read_bytes()
        self.queue(cross.LANYUE, 61)
        self.answer()
        with patch.object(self.store, '_commit', wraps=self.store._commit) as commits:
            accepted = self.s.poll()
        commits.assert_not_called()
        self.assertEqual(self.store.path.read_bytes(), disk)
        accepted += self.c.accepted_combat(self.c.active[0].poll_replies())
        self.assertTrue(self.e.last_result['accepted'], self.e.last_result)
        self.assertNotIn(0x17d, map(cross.spatial.fixture.op, accepted))
        self.assertIn(0x15f, map(cross.spatial.fixture.op, accepted))
        expected = [cross.CooldownRow(0, 0, 600, 600),
                    cross.CooldownRow(0, 9, 700, 700)]
        self.assertEqual([r for r in cross.rows(accepted) if r.type == 0], expected)
        own_cd = cross.binding(cross.LANYUE)['cd_id']
        self.assertIn(cross.CooldownRow(1, own_cd, 10000, 10000), cross.rows(accepted))
        self.assertEqual(self.c.world_mobs.cooldowns[own_cd], 111.0)
        self.assertEqual(self.m.cooldowns, {(self.owner, 0): 101.6, (self.owner, 9): 101.7})
        self.assertEqual(self.m.performance_gcd, (self.owner, 101.6, 600))
        self.assertEqual(self.m.shared_group_records, {(self.owner, 9): (101.7, 700)})
        self.assertEqual([r for r in cross.rows(self.m.sync_cooldown()) if r.type == 0], expected)
        self.now = self.m.cooldowns[(self.owner, 9)] - .0625
        self.assertGreater(self.now, self.m.cooldowns[(self.owner, 0)])
        self.assertEqual([r for r in cross.rows(self.m.sync_cooldown()) if r.type == 0],
                         [cross.CooldownRow(0, 9, 63, 700)])
        self.now = self.m.cooldowns[(self.owner, 9)]
        self.assertEqual([r for r in cross.rows(self.m.sync_cooldown()) if r.type == 0], [])

    def test_public_lanyue_rechecks_group0_between_plan_and_store(self):
        self.start()
        self.now = self.m.cooldowns[(self.owner, 0)]
        self.sample()
        self.queue(cross.LANYUE, 61)
        self.answer()
        plan = self.e.plan
        deadline = self.now + 1.0

        def concurrent_group0(*args, **kwargs):
            result = plan(*args, **kwargs)
            self.m.cooldowns[(self.owner, 0)] = deadline
            self.m.performance_gcd = (self.owner, deadline, 1000)
            return result

        shared = copy.deepcopy(self.m.shared_group_records)
        native = copy.deepcopy(self.c.world_mobs.cooldowns)
        disk = self.store.path.read_bytes()
        with patch.object(self.e, 'plan', side_effect=concurrent_group0) as plans, \
             patch.object(self.store, '_commit', wraps=self.store._commit) as commits:
            rejected = self.s.poll()
        plans.assert_called_once()
        commits.assert_not_called()
        rejected += self.c.accepted_combat(self.c.active[0].poll_replies())
        self.assertFalse(self.e.last_result['accepted'], self.e.last_result)
        self.assertIn('冷却', self.e.last_result['reason'])
        self.assertIn(0x17d, map(cross.spatial.fixture.op, rejected))
        self.assertEqual(cross.rows(rejected), [])
        self.assertEqual(self.m.cooldowns, {(self.owner, 0): deadline})
        self.assertEqual(self.m.performance_gcd, (self.owner, deadline, 1000))
        self.assertEqual(self.m.shared_group_records, shared)
        self.assertEqual(self.c.world_mobs.cooldowns, native)
        self.assertEqual(self.store.path.read_bytes(), disk)
        self.assertNotIn((cross.LANYUE, 61), self.e.seen)


if __name__ == '__main__':
    unittest.main()
