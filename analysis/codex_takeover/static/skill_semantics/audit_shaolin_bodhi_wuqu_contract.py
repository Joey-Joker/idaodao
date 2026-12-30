"""Re-run recorded Shaolin Bodhi and Wusheng Wuqu Entry evidence."""
from pathlib import Path
import hashlib
import io
import json
import sys
import time
import unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from static.skill_semantics import audit_shaolin_description_contract as source_audit

CONTRACTS=(
 ('shaolin_bodhi_supplemental_contract_20261123.json',(
  'static.skill_semantics.test_shaolin_description_contract.ShaolinDescriptionTests.test_bodhi_real_enhanced_basic_has_shorter_hold_same_single_damage',
  'static.skill_semantics.test_shaolin_description_contract.ShaolinDescriptionTests.test_bodhi_second_actual20percent_execute_doubles_quote_and_forces_critical',
  'static.skill_semantics.test_shaolin_description_contract.ShaolinDescriptionTests.test_bodhi_qisha_one_npc_double_hit_and_wuqu_second_launches',
  'static.skill_semantics.test_shaolin_description_contract.ShaolinDescriptionTests.test_bodhi_wuqu_first_actual_entry_launches_target',)),
 ('shaolin_wusheng_wuqu_supplemental_contract_20261123.json',(
  'static.skill_semantics.test_shaolin_description_contract.ShaolinDescriptionTests.test_wusheng_wuqu_actual_cd_reduces5seconds_once_and_failed_store_preserves_retry',)),)


def snapshot():
 paths=source_audit.snapshot()
 path=Path(__file__)
 paths[path.relative_to(ROOT).as_posix()]=hashlib.sha256(path.read_bytes()).hexdigest()
 return paths


def main():
 failed=False
 for filename,tests in CONTRACTS:
  before=snapshot();loader=unittest.TestLoader()
  suite=unittest.TestSuite(loader.loadTestsFromName(test)for test in tests)
  output=io.StringIO();started=time.monotonic()
  result=unittest.TextTestRunner(stream=output,verbosity=2).run(suite)
  after=snapshot()
  changed={path:dict(before=before.get(path),after=after.get(path))
   for path in sorted(set(before)|set(after))if before.get(path)!=after.get(path)}
  report_path=Path(__file__).with_name(filename)
  report=json.loads(report_path.read_text('utf8'))
  if filename=='shaolin_bodhi_supplemental_contract_20261123.json':
   first='static.skill_semantics.test_shaolin_description_contract.ShaolinDescriptionTests.test_bodhi_wuqu_first_actual_entry_launches_target'
   second='static.skill_semantics.test_shaolin_description_contract.ShaolinDescriptionTests.test_bodhi_qisha_one_npc_double_hit_and_wuqu_second_launches'
   report['scope']='Supplemental actual Entry assertions for Bodhi enhancement, execute, Wuqu knockup and Qisha first-hit damage.'
   report['features']['knack.59102']=dict(tests=[first,second],verified_scope='With Wuqu selected, each actual Bodhi input damages and launches its NPC target; first-input launch is now covered through real Entry and target control installation.')
   report['features']['knack.59103']=dict(tests=[second],verified_scope='The single Qisha stage uses a 2x damage factor against an NPC. A second input during cooldown causes no further damage.')
  report['validation'].update(tests=result.testsRun,seconds=round(time.monotonic()-started,3),
   passed=result.wasSuccessful(),source_stable=not changed,source_changes=changed,
   unique_test_ids=tests,output=output.getvalue())
  report['source_before']=before;report['source_after']=after
  report_path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
  print(filename,json.dumps({k:v for k,v in report['validation'].items()
   if k not in('unique_test_ids','output')},ensure_ascii=False),flush=True)
  print(output.getvalue(),flush=True)
  failed|=not result.wasSuccessful()or bool(changed)
 if failed:raise SystemExit(1)


if __name__=='__main__':main()
