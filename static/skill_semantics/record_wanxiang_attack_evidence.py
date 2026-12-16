"""Run and source-bind the focused Wanxiang original attack-knack suite."""
from datetime import datetime, timezone
from pathlib import Path
import json,sys,time,unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from static.skill_semantics.build_wanxiang_feature_matrix import (
 ATTACK_EVIDENCE_PATH,source_manifest_hash,source_snapshot)
from static.skill_semantics import test_wanxiang_original_attack_knacks as tests

def cases(suite):
 for case in suite:
  if isinstance(case,unittest.TestSuite):yield from cases(case)
  else:yield case

def main():
 before=source_snapshot();suite=unittest.defaultTestLoader.loadTestsFromModule(tests)
 test_ids=[case.id()for case in cases(suite)]
 started=time.monotonic();result=unittest.TextTestRunner(verbosity=2).run(suite);elapsed=time.monotonic()-started
 after=source_snapshot();record=dict(
  schema='wanxiang-focused-source-bound-regression-v1',
  recorded_at=datetime.now(timezone.utc).isoformat(),
  suite='static.skill_semantics.test_wanxiang_original_attack_knacks',
  test_ids=test_ids,test_count=result.testsRun,
  result='passed'if result.wasSuccessful()else'failed',elapsed_seconds=round(elapsed,3),
  source_manifest_before_sha256=source_manifest_hash(before),
  source_manifest_after_sha256=source_manifest_hash(after),
  source_stable=before==after,source_hashes=after)
 target=ROOT/ATTACK_EVIDENCE_PATH
 target.write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n','utf8')
 print(json.dumps({k:record[k]for k in('suite','test_count','result','elapsed_seconds','source_stable','source_manifest_before_sha256','source_manifest_after_sha256')},ensure_ascii=False))
 return 0 if result.wasSuccessful()else 1

if __name__=='__main__':raise SystemExit(main())
