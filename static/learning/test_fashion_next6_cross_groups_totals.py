"""group67原1500ms子入口及最后实际提交记录的真实Store回归。"""
import copy
import unittest
from unittest.mock import patch
import test_fashion_next6_cross_groups as fixture
from cooldown_protocol import CooldownRow
from native_skill_cooldowns import binding


class SharedGroupTotalTests(unittest.TestCase):
    start = fixture.CrossGroupSessionTests.start
    sample = fixture.CrossGroupSessionTests.sample
    wear = fixture.CrossGroupSessionTests.wear
    cast = fixture.CrossGroupSessionTests.cast

    def test_real_1500ms_child_replaces_root_record_without_sync_shadow(self):
        self.start(fixture.shangwan.ROOT)
        self.wear(2572)
        self.assertIn(CooldownRow(0, 67, 1000, 1000), fixture.rows(self.cast(fixture.shangwan.ROOT)))
        self.now = 101.
        self.sample()
        self.wear(5780)
        self.assertEqual([(g['id'], int(g['duration_ms'])) for g in binding(20201573)['groups']],
                         [(0, 1500), (67, 1500)])
        with patch.object(self.store, '_commit', wraps=self.store._commit) as writer:
            out = self.cast(20201573, 2)
        writer.assert_called_once()
        self.assertNotIn(0x17d, map(fixture.spatial.fixture.op, out))
        self.assertEqual([r for r in fixture.rows(out) if r.type == 0],
                         [CooldownRow(0, 0, 1500, 1500), CooldownRow(0, 67, 1500, 1500)])
        self.assertEqual(self.m.cooldowns[(self.owner, 67)], 102.5)
        self.assertEqual(self.m.shared_group_records[(self.owner, 67)], (102.5, 1500))
        self.assertEqual(self.m.performance_gcd, (self.owner, 102.5, 1500))
        deadlines = copy.deepcopy(self.m.cooldowns)
        self.assertEqual(self.cast(20201573, 2), [])
        self.assertEqual(self.m.cooldowns, deadlines)
        self.now += .125
        self.assertEqual([r for r in fixture.rows(self.m.sync_cooldown()) if r.type == 0],
                         [CooldownRow(0, 0, 1375, 1500), CooldownRow(0, 67, 1375, 1500)])
        self.m.clear()
        self.assertEqual(self.m.cooldowns, deadlines)
        self.assertEqual([r for r in fixture.rows(self.m.sync_cooldown()) if r.type == 0],
                         [CooldownRow(0, 0, 1375, 1500), CooldownRow(0, 67, 1375, 1500)])


if __name__ == '__main__':
    unittest.main()
