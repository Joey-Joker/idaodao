"""PlayerTarget motion CAS stays on the real duel relation/ snapshot."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from native_career_motion_owner import _target_static
from native_player_combat_targets import PlayerTarget


class PlayerMotionTargetTests(unittest.TestCase):
    def target(self):
        return PlayerTarget(
            registry=object(), relation=object(), snapshot=object(), actor=(1 << 48) + 2,
            generation=7, before={'hp': (100, 100)},
            physical=(100, 200, 300, 0), wire=(100, 200, 30, 0))

    def test_player_target_uses_relation_validator_without_npc_node(self):
        target = self.target()
        with patch('native_career_motion_owner.validate_target', return_value=True) as validate:
            self.assertTrue(_target_static(target))
        validate.assert_called_once_with(target)

    def test_player_target_invalid_relation_rejects_without_node_lookup(self):
        target = self.target()
        with patch('native_career_motion_owner.validate_target', side_effect=ValueError('relation retired')):
            with self.assertRaises(ValueError):
                _target_static(target)

    def test_npc_target_keeps_existing_node_cas(self):
        node = {'actor': 9}
        self.assertTrue(_target_static(type('NpcTarget', (), {'node': node, 'before': node})()))
        self.assertFalse(_target_static(type('NpcTarget', (), {'node': node, 'before': {}})()))


if __name__ == '__main__':
    unittest.main()
