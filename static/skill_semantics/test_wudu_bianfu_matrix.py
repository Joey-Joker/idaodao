"""Keep Bianfu matrix status tied to exact visible text and real test IDs."""
import ast
import hashlib
import json
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent


class WuduBianfuMatrixTests(unittest.TestCase):
    def test_all_root_and_knack_description_inputs_match_current_contract_sources(self):
        matrix=json.loads((HERE/'wudu_full_feature_matrix.json').read_text('utf8'))
        inventory=json.loads((HERE/'career_contract_inventory.json').read_text('utf8'))
        contract=json.loads((HERE/'wudu_description_contract_20261108.json').read_text('utf8'))
        catalog=json.loads((ROOT/'static/knack/catalog.json').read_text('utf8'))['tables']['KnackCfgTable']
        career=next(row for row in inventory['careers']if row['career_id']==5)
        source_roots={row['skill_id']:row['description']for row in contract['roots']}
        current_roots={row['root_skill_id']:row for row in career['skills']}
        self.assertEqual((len(matrix['roots']),len(matrix['knack_forms']),matrix['feature_count']),(15,18,73))
        for row in matrix['roots']:
            source=row['description_original'].split('###',1)[0]
            self.assertEqual(source,source_roots[row['root']])
            self.assertEqual(source,current_roots[row['root']]['description_original'].split('###',1)[0])
        current_forms={row['iSkillDecoID']:row['szKnackTips']for row in catalog
                       if row.get('eCareer')==5 and row.get('bIsKnackPoint')is False}
        contract_forms={row['group']:row for row in contract['knacks']}
        for row in matrix['knack_forms']:
            self.assertEqual(row['description_original'],current_forms[row['deco_group']])
            form=contract_forms[row['deco_group']]
            self.assertEqual(row['description_original'],form['catalog_description'])
            self.assertEqual(row['original_detailed'],form['description'])
            self.assertEqual(row['physical_description_rows'],form['physical_description_rows'])

    def test_qisha_and_pojun_rows_match_catalog_text_and_executable_evidence(self):
        matrix=json.loads((HERE/'wudu_full_feature_matrix.json').read_text('utf8'))
        catalog=json.loads((ROOT/'static/knack/catalog.json').read_text('utf8'))['tables']['KnackCfgTable']
        catalog_rows={row['iKnackID']:row for row in catalog if row.get('iKnackID')in(51003,51004)}
        rows={row['feature_id']:row for row in matrix['features']if row['feature_id']in('knack.51003','knack.51004')}
        self.assertEqual(set(rows),{'knack.51003','knack.51004'})
        self.assertEqual(rows['knack.51003']['status'],'partial')
        self.assertEqual(rows['knack.51004']['status'],'offline_verified_production')
        self.assertIn('explicit LOCAL',rows['knack.51003']['remaining_boundaries'][0])
        self.assertTrue(any('LOCAL2%'in item for item in rows['knack.51004']['remaining_boundaries']))
        for feature_id,knack_id in(('knack.51003',51003),('knack.51004',51004)):
            row=rows[feature_id]
            game_tip=next(f['original_detailed'] for f in matrix['knack_forms'] if f['knack_id']==knack_id)
            self.assertEqual(row['description'],game_tip if knack_id==51003 else catalog_rows[knack_id]['szKnackTips'])
            self.assertEqual(row['production_test_count'],len(row['production_tests']))
            self.assertTrue(row['production_tests'])
            for test_id in row['production_tests']:
                module,klass,method=test_id.rsplit('.',2)
                path=ROOT/Path(*module.split('.')).with_suffix('.py')
                tree=ast.parse(path.read_text('utf8'))
                cls=next(node for node in tree.body if isinstance(node,ast.ClassDef)and node.name==klass)
                self.assertIn(method,[node.name for node in cls.body if isinstance(node,ast.FunctionDef)],test_id)
        qisha=rows['knack.51003']
        self.assertEqual(qisha['status'],'partial')
        self.assertIn('DA3_speed_projection',qisha['actual_runtime_status'])
        self.assertEqual(qisha['production_test_count'],15)
        self.assertTrue(any('same Store transaction' in item for item in qisha['verified_scope']))

    def test_bianfu_source_and_evidence_hashes_are_current(self):
        matrix=json.loads((HERE/'wudu_full_feature_matrix.json').read_text('utf8'))
        expected=(
            'native_wudu_bianfu.py','native_bianfu_effects.py','native_bianfu_entry.py',
            'native_bianfu_local_bridge.py','native_career_speed_runtime.py','native_entry_skills.py',
            'static/combat/test_bianfu_semantics.py',
            'static/skill_semantics/test_bianfu_local_effects.py',
            'static/skill_semantics/test_bianfu_speed_projection.py',
            'static/skill_semantics/test_bianfu_speed_boundaries.py',
            'static/skill_semantics/test_bianfu_entry_integration.py',
            'static/skill_semantics/test_bianfu_local_bridge.py',
            'static/skill_semantics/test_wudu_fusion_contract.py',
            'static/skill_semantics/test_wudu_bianfu_matrix.py')
        for path in expected:
            self.assertEqual(matrix['source_sha256'][path],hashlib.sha256((ROOT/path).read_bytes()).hexdigest(),path)


if __name__=='__main__':unittest.main(verbosity=2)
