import sys
import unittest
import json
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'static' / 'companions'))
import extract_companion_combat as extractor
import extract_partner_ai_skills as skill_extractor

HERE = Path(__file__).resolve().parent


class CompanionCombatExtractorTests(unittest.TestCase):
    def test_ai_state_serialization_retains_nested_conditions_and_actions(self):
        ai = ET.fromstring('''<m_vecFightAI>
          <astStates><astStates iId="12" iPriority="1">
            <stCondSet><vecGroups><vecGroups iSuccTimes="0">
              <vecItems><vecItems iType="28" iOp="3"><vecParams><vecParams v="301" /></vecParams></vecItems></vecItems>
            </vecGroups></vecGroups></stCondSet>
            <stActSet><vecMutualExclusiveGroups>
              <vecMutualExclusiveGroups iId="1201" iPriority="25">
                <vecItems><vecItems iType="1" iDelayMS="0">
                  <vecParams><vecParams v="301" /></vecParams>
                  <stTarget iType="2" iFilterTemplateId="3" />
                </vecItems></vecItems>
              </vecMutualExclusiveGroups>
            </vecMutualExclusiveGroups></stActSet>
          </astStates></astStates>
        </m_vecFightAI>''')
        state = ai.find('./astStates/astStates')

        tree = extractor.serialize_node(state)
        actions = extractor.extract_actions(ai)

        self.assertEqual(tree['children'][0]['tag'], 'stCondSet')
        self.assertEqual(tree['children'][0]['children'][0]['children'][0]['children'][0]
                         ['children'][0]['attributes']['iType'], '28')
        self.assertEqual(actions, [dict(state_id=12, group_id=1201, group_priority=25,
                                        action_type=1, delay_ms=0, params=[301],
                                        target={'iType': '2', 'iFilterTemplateId': '3'})])

    def test_saved_original_partner_ai_trees_retain_conditions_actions_and_sources(self):
        evidence = json.loads((HERE / 'companion_combat_sources_20261123.json').read_text(encoding='utf-8'))
        skill_lookup = json.loads((HERE / 'companion_skill_lookup_20261123.json').read_text(encoding='utf-8'))
        ai_ids = {str(row['ai']) for row in evidence['partner_npcs'].values()}
        self.assertEqual(set(evidence['partner_ai']), ai_ids)
        self.assertEqual(len(evidence['partner_npcs']), 17)
        self.assertEqual(len(evidence['partner_ai']), 16)
        for ai in evidence['partner_ai'].values():
            self.assertTrue(ai['states'])
            self.assertTrue(all(state['children'] for state in ai['states']))
            self.assertTrue(ai['actions'])
            self.assertTrue(all(action['action_type'] == 1 for action in ai['actions']))
        for ai_id in ('20211003', '20211017'):
            self.assertEqual(evidence['partner_ai'][ai_id]['source'],
                             skill_lookup['partner_ai'][ai_id]['source'])

    def test_partner_ai_skill_resource_closure_marks_only_unresolved_roots(self):
        skills = json.loads((HERE / 'partner_ai_skill_resources_20261124.json').read_text(encoding='utf-8'))
        roots = {skill for rows in skills['action_roots_by_ai'].values() for skill in rows}
        available = set(map(int, skills['skills']))
        self.assertEqual(len(roots), 137)
        self.assertEqual(roots - available, set())
        self.assertEqual(skills['unresolved_action_roots'], [])
        self.assertEqual(skills['unresolved_dependency_ids'], [])
        self.assertIn('Data.Table.SkillLogical.SkillLogical_PartnerEquip', skills['source']['tables'])
        for skill in (26454001, 26454003, 26454005):
            row = skills['skills'][str(skill)]
            self.assertEqual(row['source_table'], 'Data.Table.SkillLogical.SkillLogical_PartnerEquip')
            self.assertEqual(row['fields']['m_nBehaviorID'], 20212222)
            self.assertEqual(row['fields']['m_nNeedsDistanceMax'], 650)
            self.assertEqual(row['fields']['m_fCDLength'], 60000.0)
            self.assertEqual(row['fields']['m_kSubSkillsArray'], [])
        for row in skills['skills'].values():
            fields = row['fields']
            dependencies = [*fields['m_kSubSkillsArray'],
                            *skill_extractor.literal_cast_skills(fields['LogicFunc'])]
            for dependency in dependencies:
                self.assertIn(str(dependency), skills['skills'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
