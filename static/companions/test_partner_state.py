import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import native_partner_catalog as catalog
import partner_state


class PartnerStateTests(unittest.TestCase):
    def test_partner_and_skill_id_limits_match_resource_tables(self):
        partner_ids = set(catalog.partners())
        skill_ids = {int(row['id']) for row in catalog.tables()['skills']}
        self.assertEqual(partner_ids, set(range(1, partner_state.MAX_PARTNERS + 1)))
        self.assertEqual(skill_ids, set(range(1, partner_state.MAX_PARTNER_SKILLS + 1)))

        state = partner_state.initial()
        state['owned'] = {'11': partner_state.new_partner()}
        state['battle_array'] = [11, 0, 0, 0, 0, 0, 0]
        state['skills'] = {'11': [44]}
        partner_state.validate(state)

    def test_partner_and_skill_ids_reject_values_outside_resource_tables(self):
        state = partner_state.initial()
        state['owned'] = {'12': partner_state.new_partner()}
        with self.assertRaisesRegex(ValueError, 'owned partner id'):
            partner_state.validate(state)

        state = partner_state.initial()
        state['skills'] = {'1': [45]}
        with self.assertRaisesRegex(ValueError, 'skills'):
            partner_state.validate(state)

        state = partner_state.initial()
        state['skills'] = {'11': [18]}
        with self.assertRaisesRegex(ValueError, 'invalid partner state skill'):
            partner_state.validate(state)

    def test_equipment_template_must_exist_in_resource_table(self):
        state = partner_state.initial()
        state['owned'] = {'11': partner_state.new_partner()}
        state['equipment'] = [dict(id=1, template_id=next(iter(catalog.equipment())),
                                   partner_id=11, slot=0, quality=0)]
        partner_state.validate(state)

        state = partner_state.initial()
        state['equipment'] = [dict(id=1, template_id=999999, partner_id=11, slot=0, quality=0)]
        with self.assertRaisesRegex(ValueError, 'unknown partner equipment template'):
            partner_state.validate(state)

    def test_dispatch_must_have_a_partner(self):
        state = partner_state.initial()
        state['dispatches']['1001'] = dict(partner_ids=[], started_at=100,
                                           ready_at=200, claimed=0)

        with self.assertRaisesRegex(ValueError, 'requires at least one partner'):
            partner_state.validate(state)

    def test_formation_has_seven_slots_and_requires_unlocked_partners(self):
        state = partner_state.initial()
        state['battle_array'][0] = 1
        with self.assertRaisesRegex(ValueError, 'locked partner'):
            partner_state.validate(state)
        state['owned']['1'] = partner_state.new_partner()
        partner_state.validate(state)
        state['infight'] = 2
        with self.assertRaisesRegex(ValueError, 'locked partner'):
            partner_state.validate(state)
        state['infight'] = 1
        state['battle_array'].append(0)
        with self.assertRaisesRegex(ValueError, 'battle_array'):
            partner_state.validate(state)

    def test_advancement_uses_resource_tuple_and_advanced_partner_config(self):
        state = partner_state.initial()
        state['owned']['1'] = partner_state.new_partner()
        state['owned']['1'].update(adv_level=6, adv_progress=1)
        with self.assertRaisesRegex(ValueError, 'advancement tuple'):
            partner_state.validate(state)
        state['owned']['1']['advanced'] = 1
        partner_state.validate(state)
        state['owned']['1'].update(adv_level=2, adv_progress=0)
        with self.assertRaisesRegex(ValueError, 'advancement tuple'):
            partner_state.validate(state)

    def test_friendly_state_respects_current_partner_favor_cap(self):
        stages = catalog.favor_stages()
        for advanced, table in ((0, catalog.partners()), (1, catalog.advanced_partners())):
            partner_id = 1
            resource = table[partner_id]
            group = int(resource['favor_set_id'])
            cap = max(int(row['stage_down']) for (stage_group, _), row in stages.items()
                      if stage_group == group)
            progression = partner_state.new_partner()
            progression['advanced'] = advanced
            if advanced:
                cfg = int(resource['levelupcfg'])
                level, progress = next((level, progress) for (levelupcfg, level, progress)
                                       in sorted(catalog.advancement_rows()) if levelupcfg == cfg)
                progression.update(adv_level=level, adv_progress=progress)
            progression['friendly'] = cap
            state = partner_state.initial()
            state['owned'] = {str(partner_id): progression}
            partner_state.validate(state)

            progression['friendly'] = cap + 1
            with self.assertRaisesRegex(ValueError, 'friendly'):
                partner_state.validate(state)

    def test_v51_migration_preserves_scalar_progress_and_does_not_mutate_source(self):
        legacy = dict(owned={'1': dict(level=10, exp=55, adv_level=2,
                                    adv_progress=3, favor_exp=0)},
                      battle_array=[1], infight_array=[1], active_acupoints={},
                      skills={}, equipment=[], dispatches={}, operations={})
        state = partner_state.migrate(legacy, 51)
        self.assertEqual(state['battle_array'], [1, 0, 0, 0, 0, 0, 0])
        self.assertEqual(state['infight'], 1)
        self.assertEqual((state['owned']['1']['adv_level'], state['owned']['1']['adv_progress']), (2, 3))
        self.assertIn('favor_exp', legacy['owned']['1'])
        self.assertEqual(legacy['battle_array'], [1])
        legacy['active_acupoints'] = {'1': [17]}
        with self.assertRaisesRegex(ValueError, 'no verified scalar mapping'):
            partner_state.migrate(legacy, 51)

    def test_v252_migration_adds_empty_promotion_quest_state(self):
        legacy = partner_state.initial()
        legacy['owned']['1'] = partner_state.new_partner()
        legacy.pop('promotion_quests')
        original = copy.deepcopy(legacy)

        migrated = partner_state.migrate(legacy, 252)

        self.assertEqual(migrated['promotion_quests'], {})
        self.assertEqual(legacy, original)

    def test_v253_migration_preserves_forge_guarantees_when_adding_quest_state(self):
        legacy = partner_state.initial()
        legacy['owned']['1'] = partner_state.new_partner()
        legacy.pop('promotion_quests')
        legacy['forge_guarantees'] = {'2': [1, 2]}
        original = copy.deepcopy(legacy)

        migrated = partner_state.migrate(legacy, 253)

        self.assertEqual(migrated['promotion_quests'], {})
        self.assertEqual(migrated['forge_guarantees'], {'2': [1, 2]})
        self.assertEqual(legacy, original)

    def test_promotion_quest_rewards_must_follow_stage_order(self):
        state = partner_state.initial()
        state['owned']['1'] = partner_state.new_partner()
        state['promotion_quests']['1'] = dict(accepted_at=1, video_watched=1, reward_mask=2)
        with self.assertRaisesRegex(ValueError, 'reward order'):
            partner_state.validate(state)

    def test_legacy_migration_rejects_malformed_owned_records_as_validation_errors(self):
        legacy = dict(owned=[], battle_array=[], infight_array=[], active_acupoints={},
                      skills={}, equipment=[], dispatches={}, operations={})
        with self.assertRaisesRegex(ValueError, 'owned partner map'):
            partner_state.migrate(legacy, 51)

        legacy['owned'] = {'1': None}
        with self.assertRaisesRegex(ValueError, 'legacy partner progression'):
            partner_state.migrate(legacy, 51)


if __name__ == '__main__':
    unittest.main()
