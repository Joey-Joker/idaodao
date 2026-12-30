"""心剑四张混沌地图的成就投影诊断。只使用临时角色存档。"""

from copy import deepcopy
from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / 'static'))

from achievement_catalog import catalog
from achievement_progress import Conditions
from dungeon_journal import death, journal
from native_all_dungeon_content import content
from native_purchase_store import PurchaseStore
import heart_sword_content as heart

ACTOR = (1 << 48) | 73
ROLE = dict(career=5, level=130, model='00000000')
LAYER_REQUIREMENTS = tuple(
    row for row in catalog()['requirements'].values()
    if 7701 <= row['dwAchvReqId'] <= 7719
)


class HeartSwordAchievementDiagnosticTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'role.json'

    def store(self):
        return PurchaseStore(
            self.path, ACTOR, {},
            initial_powers={0: (100, 100), 1: (100, 100)},
            wall_clock=lambda: 1015, mono_clock=lambda: 100,
        )

    def record_generic_journal_clear(self, map_id):
        store = self.store()
        rows = content(map_id)['bosses']
        for index, row in enumerate(rows):
            proposed = deepcopy(store.state)
            death(
                proposed, map_id, map_id, row['boss_id'], [],
                final=index == len(rows) - 1, started_at=1000, now=1015,
            )
            store._commit(proposed)
        return store

    def test_current_plan_has_no_original_realm_layer_or_season_identity(self):
        plan = heart.plan(42, ROLE['level'])
        self.assertEqual(plan['level'], ROLE['level'])
        self.assertEqual(set(plan), {'version', 'level', 'bosses', 'weather'})
        self.assertEqual(tuple(heart.MAPS), (10190, 10191, 10192, 10193))

    def test_generic_journal_clear_does_not_infer_heart_sword_layers(self):
        for map_id in heart.MAPS:
            with self.subTest(map_id=map_id):
                store = self.record_generic_journal_clear(map_id)
                saved = store.state
                self.assertEqual(journal(saved)['records'][str(map_id)]['clears'], 1)
                values = Conditions(saved, ROLE)
                self.assertTrue(all(not values.value(row) for row in LAYER_REQUIREMENTS))


if __name__ == '__main__':
    unittest.main()
