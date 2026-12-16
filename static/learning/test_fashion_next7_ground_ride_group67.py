"""地面载具直调入口仅 group67 阻塞与精确到期的真实 Store 回归。"""
import copy
import unittest
from unittest.mock import patch

import test_fashion_next6_cross_groups_totals as totals
from cooldown_protocol import CooldownRow
from native_skill_cooldowns import binding


class GroundRideGroup67Tests(unittest.TestCase):
    start = totals.SharedGroupTotalTests.start
    sample = totals.SharedGroupTotalTests.sample
    wear = totals.SharedGroupTotalTests.wear
    cast = totals.SharedGroupTotalTests.cast

    def test_group67_alone_blocks_until_exact_expiry_then_same_flow_commits(self):
        self.start(totals.fixture.shangwan.ROOT)
        self.wear(5780)
        self.m.poll()
        actor, spell, flow = self.owner, 20201573, 2
        self.assertEqual([(g['id'], int(g['duration_ms'])) for g in binding(spell)['groups']],
                         [(0, 1500), (67, 1500)])
        self.m.cooldowns[(actor, 67)] = 101.5
        self.now = 101.4375
        self.sample()
        disk = self.store.path.read_bytes()
        stored = copy.deepcopy(self.store.state)
        before = copy.deepcopy(self.e.state)
        entry_scope, entry_serial = self.e.scope, self.e.serial
        serial, seen = self.m.serial, copy.deepcopy(self.m.seen)
        sent = len(self.sent)

        with patch.object(self.store, '_commit', wraps=self.store._commit) as writer:
            out = self.cast(spell, flow)
        writer.assert_not_called()
        self.assertIn(0x17d, map(totals.fixture.spatial.fixture.op, out))
        self.assertIn('共享冷却', self.events[-1][1]['reason'])
        self.assertFalse({0x15f, 0xda3, 0x4269}.intersection(map(totals.fixture.spatial.fixture.op, out)))
        self.assertEqual(self.store.path.read_bytes(), disk)
        self.assertEqual(self.store.state, stored)
        self.assertEqual(self.e.state, before)
        self.assertEqual((self.e.scope, self.e.serial), (entry_scope, entry_serial))
        self.assertEqual(self.m.serial, serial)
        self.assertEqual(self.m.seen, seen)
        self.assertEqual(self.m.groups, {})
        self.assertIsNone(self.m.pending)
        self.assertEqual(self.m.cooldowns, {(actor, 67): 101.5})
        self.assertEqual(self.m.shared_group_records, {})
        self.assertIsNone(self.m.performance_gcd)
        self.assertEqual(len(self.sent), sent)

        self.now = 101.5
        self.sample()
        original_commit = self.store._commit

        def commit_before_install(state):
            self.assertEqual(self.e.state, before)
            self.assertEqual(self.m.groups, {})
            self.assertEqual(self.m.cooldowns, {(actor, 67): 101.5})
            self.assertEqual(self.m.shared_group_records, {})
            self.assertIsNone(self.m.performance_gcd)
            return original_commit(state)

        with patch.object(self.store, '_commit', side_effect=commit_before_install) as writer:
            out = self.cast(spell, flow)
            deadlines = copy.deepcopy(self.m.cooldowns)
            self.assertEqual(self.cast(spell, flow), [])
        writer.assert_called_once()
        self.assertNotIn(0x17d, map(totals.fixture.spatial.fixture.op, out))
        self.assertIn(0x15f, map(totals.fixture.spatial.fixture.op, out))
        self.assertIn(0xda3, map(totals.fixture.spatial.fixture.op, out))
        own = self.e.state['buffs'][str(actor)]
        self.assertIn('11017', own)
        self.assertIn('401909', own)
        self.assertEqual([r for r in totals.fixture.rows(out) if r.type == 0],
                         [CooldownRow(0, 0, 1500, 1500), CooldownRow(0, 67, 1500, 1500)])
        self.assertEqual(self.m.cooldowns[(actor, 0)], 103.)
        self.assertEqual(self.m.cooldowns[(actor, 67)], 103.)
        self.assertEqual(self.m.cooldowns, deadlines)
        self.assertEqual(self.m.shared_group_records, {(actor, 67): (103., 1500)})
        self.assertEqual(self.m.performance_gcd, (actor, 103., 1500))
        self.assertEqual([r for r in totals.fixture.rows(self.m.sync_cooldown()) if r.type == 0],
                         [CooldownRow(0, 0, 1500, 1500), CooldownRow(0, 67, 1500, 1500)])
        self.now = 101.625
        self.assertEqual([r for r in totals.fixture.rows(self.m.sync_cooldown()) if r.type == 0],
                         [CooldownRow(0, 0, 1375, 1500), CooldownRow(0, 67, 1375, 1500)])
        self.now = 102.9375
        self.assertEqual([r for r in totals.fixture.rows(self.m.sync_cooldown()) if r.type == 0],
                         [CooldownRow(0, 0, 63, 1500), CooldownRow(0, 67, 63, 1500)])
        self.now = 103.
        self.assertEqual([r for r in totals.fixture.rows(self.m.sync_cooldown()) if r.type == 0], [])


if __name__ == '__main__':
    unittest.main()
