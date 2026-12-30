import unittest
from types import SimpleNamespace
from unittest.mock import patch

from native_fybattle_combat import Combat
from native_fybattle_skill_resources import effect_resources, resources
from native_purchase_store import PurchaseError
from native_taibai_mechanics import FENGLEI, HUIFENG
from skill_support import build_cast_failure
from static.world_mobs.test_world_mob_runtime import request


class FybattleSkillDispatchTests(unittest.TestCase):
    def setUp(self):
        self.actor = 101
        row = {'id': FENGLEI}
        profile = {'resources': {'rows': [row]}}
        service = SimpleNamespace(c=SimpleNamespace(profile=profile),
                                  backend=SimpleNamespace(store=SimpleNamespace(actor=self.actor)))
        self.combat = Combat(service)

    def test_career_input_does_not_consult_event_skill_tables(self):
        before = resources.cache_info(), effect_resources.cache_info()
        for skill_id in (FENGLEI, HUIFENG, 18101001):
            with self.subTest(skill_id=skill_id):
                self.assertIsNone(self.combat.handle_request(0x172, request(skill_id, 1, 0, self.actor)))
        self.assertEqual((resources.cache_info(), effect_resources.cache_info()), before)

    def test_active_fybattle_buff_still_checks_ordinary_cast(self):
        raw = request(FENGLEI, 2, 0, self.actor)
        buffs = {'1': {'id': 12}}
        before = resources.cache_info(), effect_resources.cache_info()
        with patch.object(self.combat, 'active_buffs', return_value=buffs), \
                patch.object(self.combat, '_outgoing', side_effect=PurchaseError('本次原控制禁止施放')) as outgoing:
            self.assertEqual(self.combat.guard_request(0x172, raw), [build_cast_failure(FENGLEI, 2)])
        outgoing.assert_called_once_with({'buffs': buffs}, {'id': FENGLEI})
        self.assertEqual((resources.cache_info(), effect_resources.cache_info()), before)

    def test_all_event_and_temporary_skill_ids_still_reach_owner_check(self):
        skills = set(map(int, resources()['rows']))
        skills.update(map(int, effect_resources()['temporary_skill_rows']))
        for skill_id in sorted(skills):
            with self.subTest(skill_id=skill_id):
                with self.assertRaisesRegex(ValueError, 'foreign fybattle skill owner'):
                    self.combat.handle_request(0x172, request(skill_id, 3, 0, self.actor + 1))
        unmapped = next(skill_id for skill_id in range(min(skills), max(skills)) if skill_id not in skills)
        self.assertIsNone(self.combat.handle_request(0x172, request(unmapped, 3, 0, self.actor + 1)))


if __name__ == '__main__':
    unittest.main()
