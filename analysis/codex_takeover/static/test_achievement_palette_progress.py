import sys
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from achievement_catalog import catalog
from achievement_events import record_changes
from achievement_progress import Conditions
from achievement_state import initial
from native_purchase_store import State


class PaletteAchievementProgressTests(unittest.TestCase):
    def setUp(self):
        self.state = State([], {0: (100, 100), 1: (100, 100)}, {}, {}, {})
        self.requirement = catalog()['requirements']['30322']
        self.achievement = catalog()['definitions']['37675']
        self.role = dict(career=5, level=130)

    def test_saved_palette_board_restores_only_its_matching_requirement(self):
        self.state.achievements['counters'] = {'999': 1}
        self.state.fashion_palettes = {1102: 1103}
        conditions = Conditions(self.state, self.role)
        self.assertEqual(conditions.value(self.requirement), 0)
        self.assertFalse(conditions.eligible(self.achievement, 0))

        self.state.fashion_palettes = {1103: 1102}
        conditions = Conditions(self.state, self.role)
        self.assertEqual(conditions.value(self.requirement), 1)
        self.assertTrue(conditions.eligible(self.achievement, 0))

    def test_saved_achievement_progress_survives_palette_decomposition(self):
        self.state.achievements['counters'] = {'30322': 2}
        self.state.fashion_palettes = {}
        self.assertEqual(Conditions(self.state, self.role).value(self.requirement), 2)

    def test_legacy_palette_is_recorded_before_decomposition_with_other_progress(self):
        self.state.achievements = initial()
        self.state.achievements['login_days'] = 3
        self.state.achievements['counters']['30269'] = 1
        self.state.fashion_palettes = {1103: 1102, 1104: 1102}
        proposed = deepcopy(self.state)
        proposed.fashion_palettes.clear()
        store = SimpleNamespace(state=self.state, wall_clock=lambda: 1000)

        record_changes(self.state, proposed, store)

        self.assertEqual(proposed.achievements['counters']['30322'], 1)
        self.assertEqual(Conditions(proposed, self.role).value(self.requirement), 1)
        self.assertTrue(Conditions(proposed, self.role).eligible(self.achievement, 0))

        saved = deepcopy(proposed.achievements)
        record_changes(proposed, proposed, store)
        self.assertEqual(proposed.achievements, saved)

        baseline = deepcopy(self.state)
        baseline.achievements['counters']['30322'] = 2
        removed = deepcopy(baseline)
        removed.fashion_palettes.clear()
        record_changes(baseline, removed, store)
        self.assertEqual(removed.achievements['counters']['30322'], 2)


if __name__ == '__main__':
    unittest.main()
