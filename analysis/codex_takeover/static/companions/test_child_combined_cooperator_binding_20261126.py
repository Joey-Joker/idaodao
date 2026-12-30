"""Regression for resource-declared type-28 stage cooperator packets."""
import json
import struct
import unittest
from pathlib import Path

from child_combined_combat import entrances, stage_bindings
from child_skill_books import combined_book
import test_child_combined_runtime_20261125 as runtime_fixture
from static.world_mobs import test_world_mob_runtime as world


HERE = Path(__file__).resolve().parent
SKILLS = json.loads((HERE / 'companion_skill_lookup_20261123.json').read_bytes())['skills']
PARTNER_SKILLS = {int(skill) for skill in json.loads(
    (HERE / 'partner_selected_decorator_categories_20261126' / 'evidence.json').read_bytes()
)['skills']}


class CombinedCooperatorBindingTests(unittest.TestCase):
    setUp = runtime_fixture.ChildCombinedRuntimeTests.setUp
    tearDown = runtime_fixture.ChildCombinedRuntimeTests.tearDown
    fresh = runtime_fixture.ChildCombinedRuntimeTests.fresh
    login = runtime_fixture.ChildCombinedRuntimeTests.login
    select = runtime_fixture.ChildCombinedRuntimeTests.select
    enter_world = runtime_fixture.ChildCombinedRuntimeTests.enter_world
    combat_clock = runtime_fixture.ChildCombinedRuntimeTests.combat_clock
    call = runtime_fixture.ChildCombinedRuntimeTests.call
    cast = runtime_fixture.ChildCombinedRuntimeTests.cast
    open_combined = runtime_fixture.ChildCombinedRuntimeTests.open_combined

    def test_recovered_entry_behavior_and_stage_closures_match(self):
        self.assertEqual(len(entrances()), 560)
        self.assertEqual(len(stage_bindings()), 3000)
        cooperator_types = {spell: int(SKILLS[str(spell)]['fields']['m_eCooperatorType'])
                            for root in entrances()
                            for spell in SKILLS[str(root)]['fields']['m_kSubSkillsArray']}
        self.assertEqual(len(cooperator_types), 3000)
        type28 = {spell for spell, value in cooperator_types.items() if value == 28}
        self.assertEqual(len(type28), 120)

        behavior_ids = {str(fields['m_nBehaviorID'])
                        for spell in entrances()
                        for subskill in SKILLS[str(spell)]['fields']['m_kSubSkillsArray']
                        for fields in (SKILLS[str(subskill)]['fields'],)
                        if fields['m_nBehaviorID']}
        behaviors = json.loads((HERE / 'child_combined_schedule_20261126.json').read_bytes())['behaviors']
        self.assertEqual(len(behavior_ids), 74)
        self.assertEqual(behavior_ids, set(behaviors))
        self.assertTrue(all(SKILLS[str(spell)]['fields']['m_nBehaviorID'] for spell in type28))

    def test_partner_skill_closure_has_no_id_overlap_with_combined_resources(self):
        self.assertEqual(len(PARTNER_SKILLS), 342)
        roots = set(entrances())
        stages = set(stage_bindings())
        behavior_ids = {int(SKILLS[str(spell)]['fields']['m_nBehaviorID'])
                        for spell in stages
                        if int(SKILLS[str(spell)]['fields']['m_nBehaviorID'])}
        self.assertFalse(PARTNER_SKILLS & roots)
        self.assertFalse(PARTNER_SKILLS & stages)
        self.assertFalse(PARTNER_SKILLS & behavior_ids)

    def _assert_type28_stage_packet_omits_cooperator_rid(self, career):
        group = combined_book()['book']['career_skills'][str(career)]
        root = next(spell for spell, (_, skill_group, level) in entrances().items()
                    if skill_group == group and level == 1)
        stage_skills = SKILLS[str(root)]['fields']['m_kSubSkillsArray']
        type28 = [spell for spell in stage_skills
                  if int(SKILLS[str(spell)]['fields']['m_eCooperatorType']) == 28]
        self.assertEqual(len(type28), 1)
        cooperator_stage = stage_bindings()[type28[0]][1]

        self.open_combined(career=career)
        root_packets = self.cast(root)
        root_ack = next(packet for packet in root_packets if world.op(packet) == 0x15f)
        self.assertEqual(struct.unpack_from('>Q', root_ack, 24)[0], 0)
        for stage in range(1, cooperator_stage):
            spell = next(spell for spell in stage_skills
                         if stage_bindings()[spell][1] == stage)
            packets = self.cast(spell)
            self.assertEqual(list(map(world.op, packets)), [0x15f])
            self.assertEqual(struct.unpack_from('>Q', packets[0], 24)[0], 0)

        packets = self.cast(type28[0])
        self.assertEqual(list(map(world.op, packets)), [0x15f])
        self.assertEqual(struct.unpack_from('>Q', packets[0], 24)[0], 0)
        self.assertEqual(struct.unpack_from('>Q', packets[0], 33)[0], self.target)
        self.assertEqual(self.session.children.combined_combat_stage['stage'], cooperator_stage + 1)

    def test_tianxiang_type28_stage_packet_omits_cooperator_rid(self):
        self._assert_type28_stage_packet_omits_cooperator_rid(7)

    def test_shendao_type28_stage_packet_omits_cooperator_rid(self):
        self._assert_type28_stage_packet_omits_cooperator_rid(8)

    def test_yihua_type28_stage_packet_omits_cooperator_rid(self):
        self._assert_type28_stage_packet_omits_cooperator_rid(9)


if __name__ == '__main__':
    unittest.main(verbosity=2)
