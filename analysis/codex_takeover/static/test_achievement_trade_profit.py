import unittest

from achievement_catalog import catalog
from achievement_progress import Conditions
from native_purchase_store import State


class TradeProfitAchievementTests(unittest.TestCase):
    def test_global_island_profit_unlocks_trade_profit_achievement(self):
        state = State([], {0: (100, 100), 1: (100, 100)}, {}, {}, {})
        role = dict(career=5, level=150)
        requirement = catalog()['requirements']['10084']
        achievement = catalog()['definitions']['19036']

        conditions = Conditions(state, role)
        self.assertEqual(conditions.value(requirement), 0)
        self.assertNotIn(10084, conditions.values())
        self.assertFalse(conditions.term(10084, 50000))
        self.assertFalse(conditions.eligible(achievement, 0))

        state.island_profit = dict(total=50000, weekly=10000, updated=1700000000)
        conditions = Conditions(state, role)
        self.assertEqual(conditions.value(requirement), 50000)
        self.assertEqual(conditions.values()[10084], 50000)
        self.assertTrue(conditions.term(10084, 50000))
        self.assertTrue(conditions.eligible(achievement, 0))
        self.assertIn(10084, conditions.ready(0))


if __name__ == '__main__':
    unittest.main()
