from pathlib import Path
import math
import sys
import unittest

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE / 'static/learning')]

import test_fashion_next5_summons_gcd as boundary
from cooldown_protocol import CooldownRow


class SharedGroupSyncTests(unittest.TestCase):
    start = boundary.RemainingSummonGcdTests.start
    sample = boundary.RemainingSummonGcdTests.sample
    request = boundary.RemainingSummonGcdTests.request
    begin = boundary.RemainingSummonGcdTests.begin
    settle = boundary.RemainingSummonGcdTests.settle
    rows = boundary.RemainingSummonGcdTests.rows

    def test_mixed_sheyue_profile_emits_one_yulun_group9_with_original_total(self):
        self.start(20182846)
        self.coordinator.profile['_literal_book_skills'].append(20162610)
        self.begin()
        self.settle()
        self.now += .125
        remaining = math.ceil((100.7 - self.now) * 1000)
        self.assertEqual([row for row in self.rows(self.manager.sync_cooldown()) if row.type == 0],
                         [CooldownRow(0, 0, 475, 600), CooldownRow(0, 9, remaining, 700)])

    def test_later_sheyue_group9_keeps_its_own_total_and_deadline(self):
        self.start(20182846)
        self.coordinator.profile['_literal_book_skills'].append(20162610)
        self.begin()
        self.settle()
        self.manager.cooldowns[self.actor, 9] = 101.
        self.now += .125
        rows = self.rows(self.manager.sync_cooldown())
        self.assertEqual([row for row in rows if (row.type, row.id) == (0, 9)],
                         [CooldownRow(0, 9, 875, 1000)])

    def test_sheyue_group9_without_summon_record_preserves_native_sync(self):
        self.start(20162610)
        self.manager.cooldowns[self.actor, 9] = 101.
        self.now += .125
        self.assertEqual([row for row in self.rows(self.manager.sync_cooldown()) if (row.type, row.id) == (0, 9)],
                         [CooldownRow(0, 9, 875, 1000)])


if __name__ == '__main__':
    unittest.main()
