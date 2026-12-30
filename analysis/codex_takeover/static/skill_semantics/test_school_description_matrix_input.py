"""总报告从各职业当前矩阵取证，不能被旧摘要覆盖。"""
import ast
import copy
import json
from pathlib import Path
import unittest

from static.skill_semantics import build_school_description_current as builder


class SchoolDescriptionMatrixInputTests(unittest.TestCase):
 def test_historical_coverage_keeps_exact_partial_and_unverified_statuses(self):
  exact='static.dungeons.test_dungeon_runtime.RuntimeTests.test_before_leave_alive_preserves_wall_until_committed_transfer'
  mapped=builder.historical_test_evidence(
   'static.dungeons.test_dungeon_runtime.RuntimeTests.test_before_leave_alive_is_no_write_no_packets_and_keeps_movement',
   {exact})
  self.assertEqual(mapped['status'],'equivalent_replacement')
  self.assertEqual(mapped['current_tests'],[exact])
  self.assertFalse(mapped['old_test_rerun'])
  missing=builder.historical_test_evidence('old.module.Cases.test_unknown',set())
  self.assertEqual(missing['status'],'unverified')
  self.assertEqual(missing['current_tests'],[])
  partial=builder.historical_test_evidence(
   'static.skill_semantics.test_conglong_mechanics.ConglongTests.test_hualong_armor_and_taotie_multiplayer_armor_need_real_player_count',
   {'static.skill_semantics.test_conglong_mechanics.ConglongTests.test_hualong_requires_actual_schedule_armor_and_taotie_real_player_count'})
  self.assertEqual(partial['status'],'unverified')

 def test_all_current_school_root_and_knack_ids_match_original_inventory(self):
  inventory=json.loads(builder.INVENTORY.read_bytes())
  careers={row['career']:row for row in inventory['careers']}
  for cid,(filename,root_key,knack_keys) in builder.MATRIX_SOURCES.items():
   with self.subTest(career=cid,filename=filename):
    matrix=json.loads((builder.HERE/filename).read_bytes())
    roots,knacks=builder.matrix_index(matrix,root_key,knack_keys)
    self.assertEqual(set(roots),{row['skill_id']for row in careers[cid]['roots']})
    self.assertEqual(set(knacks),{row['group']for row in careers[cid]['knacks']})

 def test_nested_features_are_copied_with_current_boundaries(self):
  matrix=json.loads((builder.HERE/'zhenwu_feature_matrix.json').read_bytes())
  original=matrix['roots'][0]
  saved=copy.deepcopy(original)
  record=builder.matrix_evidence(original)
  self.assertEqual(record['features'],original['features'])
  record['features'][0]['remaining']='edited report'
  self.assertEqual(original,saved)
  _,knacks=builder.matrix_index(matrix,'root',('decorator_group',))
  pojun=builder.matrix_evidence(knacks[18108300])
  self.assertEqual(pojun['implementation'],'partial_offline')
  self.assertFalse(pojun['live_validated'])
  self.assertIn('181538',pojun['remaining'])

 def test_build_does_not_restore_legacy_zhenwu_knack_summaries(self):
  tree=ast.parse(Path(builder.__file__).read_text(encoding='utf-8-sig'))
  build=next(node for node in tree.body if isinstance(node,ast.FunctionDef)and node.name=='build')
  self.assertFalse(any(isinstance(node,ast.Name)and node.id=='ZHENWU_KNACKS'for node in ast.walk(build)))

 def test_school_regression_includes_shaolin_routed_shenbing_tests(self):
  path=builder.HERE/'verify_school_description_current.py'
  tree=ast.parse(path.read_text(encoding='utf-8-sig'))
  modules={node.value for node in ast.walk(tree)if isinstance(node,ast.Constant)
           and isinstance(node.value,str)}
  self.assertTrue({'static.shenbing.test_shenbing_routed_hits',
                   'static.skill_semantics.test_native_air_fact',
                   'static.skill_semantics.test_public_zhenwu_array_session'}.issubset(modules))

 def test_school_regression_selects_new_changsheng_and_conglong_player_evidence(self):
  verifier=(builder.HERE/'verify_school_description_current.py').read_text(encoding='utf-8-sig')
  self.assertIn("HERE.glob('test_player_combat_conglong_*.py')",verifier)
  self.assertIn("HERE.glob('test_player_combat_changsheng_*.py')",verifier)
  self.assertIn("if career==0:modules.update('static.skill_semantics.'+p.stem for p in HERE.glob('test_player_combat_*.py'))",verifier)
  self.assertIn("if career==12:modules.update('static.skill_semantics.'+p.stem for p in HERE.glob('test_player_combat_changsheng_*.py'))",verifier)
  for name in ('test_player_combat_public_combat.py','test_player_combat_changsheng_high.py',
               'test_player_combat_changsheng_high_receiver.py'):
   self.assertTrue((builder.HERE/name).is_file(),name)

 def test_school_regression_snapshots_legacy_skill_audit_input(self):
  path=builder.HERE/'verify_school_description_current.py'
  tree=ast.parse(path.read_text(encoding='utf-8-sig'))
  snapshot=next(node for node in ast.walk(tree)if isinstance(node,ast.FunctionDef)and node.name=='snapshot')
  self.assertTrue(any(isinstance(call,ast.Call)and isinstance(call.func,ast.Attribute)
   and isinstance(call.func.value,ast.Name)and call.func.value.id=='paths'and call.func.attr=='update'
   and any(isinstance(node,ast.BinOp)and isinstance(node.op,ast.Div)
    and isinstance(node.right,ast.Constant)and node.right.value=='school_description_audit_20261107.json'
    for node in ast.walk(call))for call in ast.walk(snapshot)))

 def test_taibai_current_output_can_be_separated_from_frozen_selector(self):
  contract=ast.parse((builder.HERE/'build_taibai_current_contract.py').read_text(encoding='utf-8-sig'))
  output=next(node for node in ast.walk(contract)if isinstance(node,ast.Call)
   and isinstance(node.func,ast.Attribute)and node.func.attr=='add_argument'
   and node.args and isinstance(node.args[0],ast.Constant)and node.args[0].value=='--output')
  default=next(item.value for item in output.keywords if item.arg=='default')
  self.assertEqual(ast.unparse(default),"HERE / 'taibai_description_contract_20261108.json'")
  self.assertTrue(any(isinstance(node,ast.Assign)and any(isinstance(target,ast.Name)and target.id=='path'for target in node.targets)
   and ast.unparse(node.value)=='args.output.resolve()'for node in contract.body))
  verifier=(builder.HERE/'verify_school_description_current.py').read_text(encoding='utf-8-sig')
  self.assertIn("1:['taibai_description_contract_20261108.json'",verifier)
  tree=ast.parse(Path(builder.__file__).read_text(encoding='utf-8-sig'))
  build=next(node for node in tree.body if isinstance(node,ast.FunctionDef)and node.name=='build')
  self.assertIn('taibai_contract',[arg.arg for arg in build.args.args])


if __name__=='__main__':unittest.main()
