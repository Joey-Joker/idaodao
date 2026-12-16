"""A current-source regression is valid only when tested sources stayed fixed."""
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from static.skill_semantics.verify_changsheng_current import FILES, MODULES, successful


class ChangshengVerifierTests(unittest.TestCase):
    def test_source_change_invalidates_green_suite(self):
        self.assertFalse(successful(True,['native_entry_skills.py']))

    def test_stable_passing_suite_remains_green(self):
        self.assertTrue(successful(True,[]))
        self.assertFalse(successful(False,[]))

    def test_high_and_core_pojun_player_paths_are_selected_and_fingerprinted(self):
        for module in ('test_player_combat_changsheng_high',
                       'test_player_combat_changsheng_high_receiver',
                       'test_player_combat_changsheng_high_source_retry',
                       'test_player_combat_changsheng_pojun',
                       'test_player_combat_public_combat'):
            self.assertIn(module, MODULES)
            self.assertIn('static/skill_semantics/' + module + '.py', FILES)
        for source in ('native_player_combat_changsheng_high.py',
                       'native_player_combat_changsheng_pojun.py',
                       'native_player_combat_skills.py',
                       'native_player_combat_relation.py',
                       'native_player_combat_transfer.py',
                       'native_player_combat_damage.py',
                       'native_player_combat_receiver.py',
                       'native_career_public_combat.py',
                       'native_career_mechanic_state.py'):
            self.assertIn(source, FILES)


if __name__=='__main__':unittest.main()
