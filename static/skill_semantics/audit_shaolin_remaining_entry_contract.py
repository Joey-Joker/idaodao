"""Run the narrow outstanding Shaolin Entry, quote and motion checks."""
from pathlib import Path
import hashlib
import io
import json
import sys
import time
import unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))

PREFIX='static.skill_semantics.test_shaolin_remaining_entry_contract.'
TESTS=(
 'static.skill_semantics.test_shaolin_description_contract.ShaolinDescriptionTests.test_jingang_actual1900_hit_local_numeric_and_outside_rejected',
 PREFIX+'ShaolinRemainingAreaTests.test_luohan_wuqu_only_actual_single_second_hit_gains_twenty_percent',
 PREFIX+'ShaolinRemainingAreaTests.test_ash_qisha_actual_first_and_manual_followup_each_gain_thirty_percent',
 PREFIX+'ShaolinRemainingAreaTests.test_ash_pojun_actual_registered_kill_resets_jingang_cooldown_once',
 PREFIX+'ShaolinRemainingAreaTests.test_ash_rush_uses_paid_original_target_motion_once',
 PREFIX+'ShaolinRemainingAreaTests.test_king_actual_circle_retains_original_hp_and_determination_words',
 PREFIX+'ShaolinRemainingPrivateTests.test_king_actual_entry_installs_only_the_short_control_armor_lease',
 PREFIX+'ShaolinRemainingPrivateTests.test_array_actual_entry_protection_requires_owner_inside_the_paid_field',
 PREFIX+'ShaolinRemainingPrivateTests.test_passive_actual_quote_consumes_ya_hit_and_nu_crit_at_live_zen',
)
SOURCES=(
 'native_shaolin_mechanics.py','native_shaolin_description_source.py',
 'native_career_manual_groups.py','native_career_motion_owner.py',
 'native_career_described_motion.py','native_career_motion_bridge.py',
 'static/skill_semantics/test_shaolin_remaining_entry_contract.py',
 'static/skill_semantics/test_shaolin_description_contract.py',
 'static/skill_semantics/test_original_manual_groups.py',
 'static/skill_semantics/test_career_described_motion.py',
 'static/skill_semantics/audit_shaolin_remaining_entry_contract.py',
)
FEATURES={
 'dash.damage':dict(tests=[TESTS[0]],verified_scope='Actual paid Jingang at its LOCAL 1900cm reach commits damage through the original DungeonRuntime/Store; 1901cm is rejected. Original numeric coefficients remain absent and use the explicitly labeled Bodhi donor.'),
 'king.damage':dict(tests=[TESTS[5]],verified_scope='Actual paid King damage leaf 11006201 hits the registered target circle and retains the original HP and determination coefficient words.'),
 'king.area':dict(tests=[TESTS[5]],verified_scope='Actual paid King quotes original 11006201 once for each registered target inside its original 500cm circle and excludes a target 900cm from the source.'),
 'king.armor':dict(tests=[TESTS[6]],verified_scope='Actual King Entry commits a 600ms owned status; the source-scoped ordinary-control proposal is immune during the lease and does not reduce incoming damage. Native client control acceptance remains unverified.'),
 'array.protection':dict(tests=[TESTS[7]],verified_scope='An actually paid Array Entry owns the protection center; the incoming proposal applies ordinary damage/control protection at that same-layer center and neither outside 500cm nor on another layer. Native incoming consumer integration remains open.'),
 'ash.rush':dict(tests=[TESTS[4]],verified_scope='The actual paid Ash Cast preserves the zero-behavior marker as ordinal one, routes one 150cm-stop target rush through original authored behavior 11008001 at ordinal two, and commits through the existing grounded motion owner.'),
 'passive.scaling':dict(tests=[TESTS[8]],verified_scope='Actual basic/King NPC damage quotes consume current saved zen: Ya adds hit by 10% of missing zen; Nu adds critical chance by 10% of current zen. Both endpoints and midpoint are checked.'),
 'knack.59503':dict(tests=[TESTS[2]],verified_scope='Actual Ash NPC damage quotes across its first authored strike and each separately paid manual followup use the selected 1.3 damage factor; unselected form stays at 1.0.'),
 'knack.59504':dict(tests=[TESTS[3]],verified_scope='An actual registered Ash kill commits the original NPC death and consumes one Ash kill receipt that resets King cooldown.'),
 'knack.59702':dict(tests=[TESTS[1]],verified_scope='Actual second Luohan 11009201 receives 1.2 only at one actual target; its first input and the two-target second input stay at 1.0, without recasting cooldown.'),
}

def snapshot():
 return {name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest()for name in SOURCES}

def main():
 before=snapshot();loader=unittest.TestLoader()
 suite=unittest.TestSuite(loader.loadTestsFromName(test)for test in TESTS)
 output=io.StringIO();started=time.monotonic()
 result=unittest.TextTestRunner(stream=output,verbosity=2).run(suite)
 after=snapshot();changed={p:dict(before=before.get(p),after=after.get(p))
  for p in sorted(set(before)|set(after))if before.get(p)!=after.get(p)}
 report=dict(schema='shaolin-remaining-entry-supplemental-v1',date='2026-11-23',career=6,
  scope='Narrow actual Entry, NPC quote, manual input and grounded motion checks. This is separate from the historical263-test contract.',
  validation=dict(tests=result.testsRun,seconds=round(time.monotonic()-started,3),
   passed=result.wasSuccessful(),source_stable=not changed,source_changes=changed,
   unique_test_ids=TESTS,output=output.getvalue()),
  features=FEATURES,source_before=before,source_after=after,
  historical_contract_overwritten=False,live_validated=False,real_character_modified=False)
 path=Path(__file__).with_name('shaolin_remaining_entry_supplemental_contract_20261123.json')
 path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 print(json.dumps({k:v for k,v in report['validation'].items()if k not in('unique_test_ids','output')},ensure_ascii=False),flush=True)
 print(output.getvalue(),flush=True)
 if not result.wasSuccessful()or changed:raise SystemExit(1)

if __name__=='__main__':main()
