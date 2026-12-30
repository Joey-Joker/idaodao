"""Record real Entry proposal evidence for the five Shaolin Air roots."""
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

TEST='static.skill_semantics.test_shaolin_air_entry_contract.ShaolinAirEntryTests.test_five_air_roots_use_only_guarded_native_fact_and_replay_once'
ROOT_NAMES={
 'dash.air':'Jingang Po Zhang',
 'luohan.air':'Luohan Fu Mo',
 'mirror.air':'Jinghua Dujue',
 'ash.air':'Jiemie Chenjie',
 'ferry.air':'Du E',
}
FEATURES={feature:dict(tests=[TEST],verified_scope=(
 f"The authenticated Entry transaction for {name} consumes only the identity-guarded original IsAir fact: "
 'Air=true adds allow_low_airborne; known false and unknown do not. The test uses synthetic actor/map/scene-matched source samples, '
 'captures the committed proposal, and confirms replaying the same flow leaves Store, resources, cooldowns and Entry state unchanged. '
 'This does not establish live-client Air sampling or low-altitude thresholds.'
 ))for feature,name in ROOT_NAMES.items()}


def snapshot():
 paths=source_audit.snapshot()
 for path in (Path(__file__),ROOT/'native_air_fact.py',ROOT/'native_career_mechanic_facts.py',
  ROOT/'native_shaolin_mechanics.py',ROOT/'native_entry_runtime.py',
  ROOT/'static/skill_semantics/test_shaolin_air_entry_contract.py',
  ROOT/'static/skill_semantics/build_shaolin_feature_matrix.py',
  ROOT/'static/skill_semantics/test_current_feature_matrix_status.py'):
  paths[path.relative_to(ROOT).as_posix()]=hashlib.sha256(path.read_bytes()).hexdigest()
 return paths


def main():
 before=snapshot();suite=unittest.TestLoader().loadTestsFromName(TEST)
 output=io.StringIO();started=time.monotonic()
 result=unittest.TextTestRunner(stream=output,verbosity=2).run(suite)
 after=snapshot();changed={p:dict(before=before.get(p),after=after.get(p))
  for p in sorted(set(before)|set(after))if before.get(p)!=after.get(p)}
 report=dict(schema='shaolin-air-entry-supplemental-contract-v1',date='2026-11-23',career=6,
  scope='Actual authenticated Entry planning and Store replay assertions with synthetic identity-matched original IsAir samples; separate supplemental run, not part of the historical263-test contract.',
  validation=dict(tests=result.testsRun,seconds=round(time.monotonic()-started,3),
   passed=result.wasSuccessful(),source_stable=not changed,source_changes=changed,
   unique_test_ids=[TEST],output=output.getvalue()),
  features=FEATURES,source_before=before,source_after=after,
  historical_contract_overwritten=False,live_validated=False,real_character_modified=False)
 path=Path(__file__).with_name('shaolin_air_supplemental_contract_20261123.json')
 path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 print(json.dumps({k:v for k,v in report['validation'].items()if k not in('unique_test_ids','output')},ensure_ascii=False),flush=True)
 print(output.getvalue(),flush=True)
 if not result.wasSuccessful()or changed:raise SystemExit(1)


if __name__=='__main__':main()
