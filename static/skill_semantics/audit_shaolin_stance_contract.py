"""Run the narrow real Entry/Tick Shaolin stance contract as separate evidence."""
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

TESTS=(
 'static.skill_semantics.test_shaolin_stance_entry_contract.ShaolinStanceEntryTests.test_stance_entry_fee_toggle_failed_store_retry_and_duplicate',
 'static.skill_semantics.test_shaolin_stance_entry_contract.ShaolinStanceEntryTests.test_stance_actual_tick_battle_out_of_battle_no_backlog_and_zero_returns_ya',
 'static.skill_semantics.test_shaolin_stance_entry_contract.ShaolinStanceEntryTests.test_stance_actual_tick_store_failure_preserves_due_before_retry',
 'static.skill_semantics.test_shaolin_stance_entry_contract.ShaolinStanceEntryTests.test_bodhi_actual_first_adds_ten_once_and_followup_does_not_repeat',
 'static.skill_semantics.test_shaolin_stance_entry_contract.ShaolinStanceEntryTests.test_luohan_and_wusheng_actual_entry_commit_nu_without_toggle_or_extra_fee',
 'static.skill_semantics.test_shaolin_stance_entry_contract.ShaolinStanceEntryTests.test_luohan_actual_first_knockback_terrain_and_superarmor_keep_one_damage',
 'static.shenbing.test_shenbing_routed_hits.RoutedGodTests.test_shaolin_bodhi_actual_entry_commits_independent_rose_ledger_once',
 'static.shenbing.test_shenbing_routed_hits.RoutedGodTests.test_shaolin_bodhi_public_heal_failed_store_then_same_flow_retry_once',
 'static.shenbing.test_shenbing_routed_hits.RoutedGodTests.test_shaolin_bodhi_elite_finish_retries_with_independent_rose_receipt',
 'static.skill_semantics.test_shaolin_stance_entry_contract.ShaolinStanceEntryTests.test_bodhi_shenbing_actual_heal_failed_store_retry_and_replay',
)
FEATURES={
 'stance.toggle':dict(tests=[TESTS[0]],verified_scope='Actual STANCE Entry spends the explicit LOCAL 10 zen only when entering Nu, installs/removes original Buff 110100 with the owned stance, rejects duplicate accepted input, and commits no second fee when returning to Ya. A failed Store preserves state, resources, cooldown and saved bytes before a one-commit retry.'),
 'stance.battle':dict(tests=[TESTS[1]],verified_scope='Actual Entry/Tick gives the explicit LOCAL one-zen combat tick, drains the explicit LOCAL ten zen out of combat, processes one due tick without catch-up backlog, and commits through the original Store.'),
 'stance.drain':dict(tests=[TESTS[1],TESTS[2]],verified_scope='Actual Nu Tick drains the explicit LOCAL two zen once per due tick, returns to Ya at zero and removes Buff 110100. A failed Store preserves the due tick for one successful retry without duplicating resources or saved state.'),
 'bodhi.first':dict(tests=[TESTS[3]],verified_scope='Actual first Bodhi Entry grants ten scene-transient zen once; duplicate input and the real follow-up do not grant the reward again or charge the cooldown twice.'),
 'luohan.stance':dict(tests=[TESTS[4]],verified_scope='Actual Luohan root Entry installs the Nu stance and original Buff 110100 from either prior stance without toggling back or charging extra zen; failed Store rolls back and same-flow replay does not commit again.'),
 'wusheng.stance':dict(tests=[TESTS[4]],verified_scope='Actual Wusheng root Entry installs the Nu stance and original Buff 110100 from either prior stance without toggling back or charging extra zen; failed Store rolls back and same-flow replay does not commit again.'),
 'luohan.first':dict(tests=[TESTS[5]],verified_scope='Actual first Luohan Entry retains original leaf 11009101 and one LOCAL damage hit; non-armor targets receive knockback only after terrain approval, terrain rejection prevents motion, and super-armor prevents control while preserving the original hit. Same-flow replay does not repeat damage, movement or cooldown.'),
 'shenbing.delegate':dict(tests=list(TESTS[6:]),verified_scope='Actual public and private Shaolin Bodhi Entry use the independent Shenbing Rose receipt. Failed Entry Store preserves HP, cooldowns, semantic state, Rose serial and saved bytes before a single retry; replay commits nothing. On the public two-stage path, the second cast advances its receipt during Rose ICD, then an actual registered ET_ELITE kill heals the explicit LOCAL 30 percent and refreshes Bodhi cooldown. Failed hit Store preserves the pending elite reward and saved bytes; the owner retry commits it once without duplicating the Rose receipt or healing. The private follow-up and subsequent stance transition preserve the independent Rose ledger.'),
}

def snapshot():
 paths=source_audit.snapshot()
 for path in (Path(__file__),ROOT/'static/skill_semantics/test_shaolin_stance_entry_contract.py',
  ROOT/'static/shenbing/test_shenbing_routed_hits.py'):
  paths[path.relative_to(ROOT).as_posix()]=hashlib.sha256(path.read_bytes()).hexdigest()
 return paths

def main():
 before=snapshot();loader=unittest.TestLoader()
 suite=unittest.TestSuite(loader.loadTestsFromName(test)for test in TESTS)
 output=io.StringIO();started=time.monotonic()
 result=unittest.TextTestRunner(stream=output,verbosity=2).run(suite)
 after=snapshot();changed={p:dict(before=before.get(p),after=after.get(p))
  for p in sorted(set(before)|set(after))if before.get(p)!=after.get(p)}
 report=dict(schema='shaolin-stance-supplemental-contract-v1',date='2026-11-23',career=6,
  scope='Actual STANCE Entry and original Entry Tick owner assertions; separate supplemental run, not part of the historical263-test contract.',
  validation=dict(tests=result.testsRun,seconds=round(time.monotonic()-started,3),
   passed=result.wasSuccessful(),source_stable=not changed,source_changes=changed,
   unique_test_ids=TESTS,output=output.getvalue()),
  features=FEATURES,source_before=before,source_after=after,
  historical_contract_overwritten=False,live_validated=False,real_character_modified=False)
 path=Path(__file__).with_name('shaolin_stance_supplemental_contract_20261123.json')
 path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 print(json.dumps({k:v for k,v in report['validation'].items()if k not in('unique_test_ids','output')},ensure_ascii=False),flush=True)
 print(output.getvalue(),flush=True)
 if not result.wasSuccessful():raise SystemExit(1)

if __name__=='__main__':main()
