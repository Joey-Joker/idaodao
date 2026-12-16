"""记录少林普通控制真实入站专项；不覆盖历史全门派结果。"""
from pathlib import Path
import hashlib,io,json,sys,time,unittest
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
PREFIX='static.skill_semantics.test_shaolin_npc_control_contract.ShaolinNpcControlTests.'
NAMES=(
 'test_paid_king_and_array_stop_actual_ordinary_water_control',
 'test_failed_payment_never_grants_ordinary_control_protection',
 'test_failed_incoming_store_preserves_paid_lease_and_retry',
 'test_king_expiry_and_array_outside_do_not_stop_actual_water',
 'test_jiangshan_special_suppression_is_not_ordinary_control',
)
TESTS=tuple(PREFIX+name for name in NAMES)+tuple('static.dungeons.test_document_control.ControlTests.'+name for name in(
 'test_committed_knee_blocks_three_stage_jumps_but_allows_ground_skill',
 'test_failed_knee_store_does_not_install_status_or_consume_hit',
 'test_unknown_air_state_never_silently_grants_shock_immunity',
 'test_water_waits_for_ground_then_sends_player_target_path_in_same_hit',
 'test_cliff_or_denied_ground_keeps_damage_and_stagger_without_fake_path',
 'test_water_failed_store_keeps_ground_ticket_and_no_stagger_before_retry',
))
SOURCES=(
 'native_career_incoming.py','native_dungeon_control.py','native_shaolin_mechanics.py',
 'native_dungeon_runtime.py','native_dungeon_jiangshan.py','native_career_counter_owner.py',
 'native_purchase_store.py','static/skill_semantics/test_shaolin_npc_control_contract.py',
 'static/skill_semantics/audit_shaolin_npc_control_contract.py',
 'static/dungeons/test_document_control.py','static/dungeons/test_jiangshan_career.py',
)
FEATURES={
 'king.armor':dict(tests=[PREFIX+name for name in NAMES],verified_scope='Actual paid 600ms King armor prevents the existing ordinary WATER66611 HitControl while retaining HP damage. Expiry, rejected payment and failed incoming Store/retry are checked. Authenticated Jiangshan technique suppression remains effective. Classification is an explicit LOCAL exact map/boss/skill rule shared with the existing dungeon control consumer; unknown/scripted controls are not ordinary. Client animation and enemy-player production remain unverified.'),
 'array.protection':dict(tests=[PREFIX+name for name in NAMES],verified_scope='Actual paid Array prevents ordinary WATER66611 damage and HitControl while inside its owned field; moving outside 500cm restores actual damage/control. Rejected payment and failed incoming Store/retry preserve state and commit once after retry. Authenticated Jiangshan technique suppression remains effective. Same-layer boundary remains separately recorded in the Entry proposal supplemental. Enemy-player production and native animation remain unverified.'),
}
def snapshot():return {name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest()for name in SOURCES}
def main():
 before=snapshot();loader=unittest.TestLoader();suite=unittest.TestSuite(loader.loadTestsFromName(t)for t in TESTS)
 output=io.StringIO();start=time.monotonic();result=unittest.TextTestRunner(stream=output,verbosity=2).run(suite);after=snapshot()
 changed={p:dict(before=before[p],after=after[p])for p in before if before[p]!=after[p]}
 report=dict(schema='shaolin-npc-control-supplemental-v1',date='2026-11-23',career=6,
  scope='Actual paid Shaolin protection, complete NPC hit quote and original durable HitControl consumer. Exact LOCAL ordinary classification; separate from historical broad runs.',
  validation=dict(tests=result.testsRun,seconds=round(time.monotonic()-start,3),passed=result.wasSuccessful(),source_stable=not changed,source_changes=changed,unique_test_ids=TESTS,output=output.getvalue()),
  features=FEATURES,source_before=before,source_after=after,historical_contract_overwritten=False,live_validated=False,real_character_modified=False)
 Path(__file__).with_name('shaolin_npc_control_supplemental_contract_20261123.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 print(output.getvalue());print(json.dumps({k:v for k,v in report['validation'].items()if k not in('unique_test_ids','output')},ensure_ascii=False))
 if not result.wasSuccessful()or changed:raise SystemExit(1)
if __name__=='__main__':main()
