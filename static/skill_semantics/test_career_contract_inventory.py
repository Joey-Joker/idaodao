"""Inventory fidelity checks; no live game, no role store and no runtime imports."""
from pathlib import Path
import hashlib
import json
import unittest

HERE = Path(__file__).resolve().parents[2]
PATH = HERE / 'static/skill_semantics/career_contract_inventory.json'


class InventoryFidelity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inventory = json.loads(PATH.read_text('utf8'))
        cls.principal = json.loads((HERE / 'static/careers/career_skill_profiles.json').read_text('utf8'))
        cls.original_knack = json.loads((HERE / 'static/knack/catalog.json').read_text('utf8'))
        cls.decorators = json.loads((HERE / 'static/knack/deco_groups.json').read_text('utf8'))
        cls.desc = {r['id']: r for r in json.loads((HERE / 'static/skills/description_lua_audit.json').read_text('utf8'))['rows']}

    def test_all_principal_roots_and_descriptions_are_preserved_exactly(self):
        observed = {c['career_id']: c for c in self.inventory['careers']}
        self.assertEqual(len(observed), 14)
        self.assertEqual(sum(len(c['skills']) for c in observed.values()), 208)
        for original in self.principal['careers']:
            skills = {s['root_skill_id']: s for s in observed[original['career_id']]['skills']}
            self.assertEqual(set(skills), {s['skill_id'] for s in original['principal_skills']})
            for sid, skill in skills.items(): self.assertEqual(skill['description_original'], self.desc[sid]['tips'])

    def test_every_original_selectable_variant_retains_its_text(self):
        original = {r['iKnackID']: r for r in self.original_knack['tables']['KnackCfgTable'] if not r['bIsKnackPoint']}
        observed = {r['knack_id']: r for c in self.inventory['careers'] for r in c['all_knack_options']}
        self.assertEqual(len(observed), 252)
        self.assertEqual(set(observed), set(original))
        for kid, row in original.items():
            self.assertEqual(observed[kid]['description_original'], row.get('szKnackTips', ''))
            self.assertEqual(observed[kid]['decorator_group_id'], row['iSkillDecoID'])
            self.assertEqual(observed[kid]['form'], row['szKnackUIName'])

    def test_binding_claims_are_only_exact_original_groups(self):
        for career in self.inventory['careers']:
            for skill in career['skills']:
                for row in skill['knack_forms']:
                    original = self.decorators['server_meta'][str(row['decorator_group_id'])]
                    self.assertEqual(original['career'], career['career_id'])
                    self.assertTrue(set(row['matched_original_skill_groups']) <= set(original['target_skill_groups']))
                    self.assertTrue(row['matched_original_skill_groups'])
                    self.assertEqual(row['physical_decorator_ids'], self.decorators['groups'][str(row['decorator_group_id'])])

    def test_unresolved_binding_is_not_discarded_or_claimed_as_effect(self):
        unbound = {r['knack_id'] for r in self.inventory['unbound_knack_options']}
        observed = {r['knack_id'] for c in self.inventory['careers'] for r in c['all_knack_options'] if r['root_binding_count'] == 0}
        self.assertEqual(unbound, observed)
        self.assertEqual(len(unbound), 55)

    def test_placeholder_forms_remain_explicit_unknowns(self):
        placeholders = [(c['career_id'], r) for c in self.inventory['careers'] for r in c['all_knack_options'] if r['text_contract']['placeholder_or_empty']]
        self.assertEqual(len(placeholders), 18)
        self.assertTrue(all(cid == 13 and '效果描述' in r['description_original'] for cid, r in placeholders))

    def test_conflicting_original_text_is_flagged_without_silent_rewrite(self):
        options = {r['knack_id']: r for c in self.inventory['careers'] for r in c['all_knack_options']}
        self.assertIn(60304, options[61504]['description_quality_review']['identical_text_in_other_career_options'])
        self.assertTrue(options[62503]['description_quality_review']['leading_form_label_mismatch'])
        self.assertTrue(options[62503]['description_original'].startswith('武曲：'))

    def test_bat_night_retains_recast_and_fifteen_second_contract(self):
        row = next(s for c in self.inventory['careers'] for s in c['skills'] if s['root_skill_id'] == 17103001)
        text = row['text_contract']['plain_text']
        self.assertIn('金蝉护体', text)
        self.assertIn('15秒', text)
        self.assertIn('recast_or_followup', row['text_contract']['review_questions'])
        self.assertIn('shield_defense_counter', row['text_contract']['review_questions'])
        self.assertIn('control', row['text_contract']['review_questions'])

    def test_offline_inventory_never_claims_live_implementation_verification(self):
        self.assertTrue(self.inventory['no_live_operations'])
        self.assertFalse(self.inventory['real_store_writes'])
        self.assertEqual(self.inventory['summary']['end_to_end_contracts_verified_by_this_inventory'], 0)
        for career in self.inventory['careers']:
            for row in career['skills']:
                self.assertEqual(row['coverage_status'], 'description_contract_not_yet_verified_end_to_end')

    def test_recorded_source_hashes_identify_the_inspected_bytes(self):
        for rel, row in self.inventory['sources'].items():
            self.assertEqual(row['sha256'], hashlib.sha256((HERE / rel).read_bytes()).hexdigest(), rel)


if __name__ == '__main__': unittest.main()
