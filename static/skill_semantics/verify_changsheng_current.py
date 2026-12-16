"""长生当前描述的实际生产路由与临时Store回归记录。"""
from pathlib import Path
import datetime,hashlib,io,json,sys,time,unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
MODULES=[
 'test_changsheng_current_description','test_changsheng_high_control_contract','test_changsheng_mechanics','test_changsheng_shadow_owner',
 'test_changsheng_shadow_chain','test_changsheng_primary_balance_owner','test_career_current_conditional_closure',
 'test_player_combat_changsheng_burst','test_player_combat_changsheng_blood','test_player_combat_changsheng_right',
 'test_player_combat_changsheng_pojun',
 'test_player_combat_changsheng_high','test_player_combat_changsheng_high_receiver',
 'test_player_combat_changsheng_high_source_retry','test_player_combat_public_combat',
 'test_career_missing_selection','test_original_manual_chains','test_career_counter_owner',
 'test_career_sequence_immunity','test_career_cast_bridge','test_career_action_owner','test_career_tick_owner',
 'test_career_target_conditions','test_career_drinking_owner','test_career_self_conditions','test_career_speed_owner',
 'test_career_sequence_hits','test_career_area_owner','test_career_description_selection','test_career_effects']
EXTRA_TESTS=[
 'static.skill_semantics.test_longshou_party_combat.ChangshengThreatTests.test_original_yinqionglu_halves_actual_committed_threat']
PRODUCTION=[
 'native_changsheng_mechanics.py','native_changsheng_current_source.py','native_changsheng_shadow_owner.py',
 'native_player_combat_service.py','native_player_combat_changsheng_burst.py','native_player_combat_changsheng_blood.py',
 'native_player_combat_changsheng_pojun.py','native_player_combat_skills.py','native_player_combat_relation.py',
 'native_player_combat_changsheng_right.py','native_player_combat_changsheng_high.py',
 'native_player_combat_transfer.py','native_player_combat_damage.py','native_player_combat_receiver.py',
 'native_career_public_combat.py','native_career_mechanic_state.py',
 'native_player_combat_phase.py','native_player_combat_control.py','native_career_incoming.py',
 'native_changsheng_shadow_chain.py','native_changsheng_primary_balance.py','native_changsheng_five_source.py',
 'native_career_mechanic_facts.py','native_career_sequence.py','native_career_area_owner.py',
 'native_career_missing_selection.py','native_career_description_selection.py','native_career_sequence_immunity.py',
 'native_career_counter_owner.py','native_career_effects.py','native_career_tick_owner.py','native_entry_skills.py',
 'native_career_release.py','native_career_phase_sources.py','native_career_phase_bridge.py',
 'native_career_cast_bridge.py','native_career_action_owner.py','native_career_incoming.py',
 'native_career_self_conditions.py','native_career_speed_owner.py','native_career_speed_runtime.py',
 'native_career_target_conditions.py','native_career_target_registry.py','native_career_owner_facts.py',
 'native_career_drinking_owner.py','native_entry_runtime.py','native_entry_world.py','native_dungeon_runtime.py',
 'native_basic_attack_precast.py','native_career_phase_guard.py','native_career_described_motion.py',
 'native_career_motion_bridge.py','native_career_motion_owner.py','native_career_entity_runtime.py',
 'native_career_resource_claims.py','native_growth_profile.py']
FILES=PRODUCTION+['static/skill_semantics/'+m+'.py'for m in MODULES]+[
 'static/skill_semantics/test_longshou_party_combat.py',
 'static/skill_semantics/test_verify_changsheng_current.py',
 'static/skill_semantics/verify_changsheng_current.py',
 'static/careers/all_motion_candidate_plan.json','static/careers/staged_cast_candidates.json']

def hashes():return {name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest()for name in FILES}
def ids(suite):
 return [t.id()for item in suite for t in([item]if isinstance(item,unittest.TestCase)else [])]+[t for item in suite if not isinstance(item,unittest.TestCase)for t in ids(item)]

def successful(test_successful,changed_during_run):
 return test_successful and not changed_during_run

if __name__=='__main__':
 before=hashes();started=datetime.datetime.now(datetime.timezone.utc).isoformat();timer=time.monotonic()
 names=['static.skill_semantics.'+m for m in MODULES]+EXTRA_TESTS
 suite=unittest.defaultTestLoader.loadTestsFromNames(names);tests=ids(suite)
 assert len(tests)==len(set(tests)), 'ChangSheng current regression must select each test once'
 stream=io.StringIO();result=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite);after=hashes()
 changed=[p for p in FILES if before[p]!=after[p]]
 passed=successful(result.wasSuccessful(),changed)
 out=dict(schema='changsheng-current-description-regression-v1',started_at=started,seconds=time.monotonic()-timer,
  command='E:/Python315/python.exe -B static/skill_semantics/verify_changsheng_current.py',modules=names,
  testsRun=result.testsRun,unique_tests=len(set(tests)),tests=tests,test_suite_successful=result.wasSuccessful(),
  successful=passed,source_stable=not changed,
  failures=[dict(test=t.id(),traceback=trace)for t,trace in result.failures],
  errors=[dict(test=t.id(),traceback=trace)for t,trace in result.errors],skipped=[(t.id(),why)for t,why in result.skipped],
  source_sha256_before=before,source_sha256_after=after,changed_during_run=changed,
  environment='actual production Entry/phase/tick/incoming owners;temporary Stores;original NPC/shadow/terrain fixture;no live client or real save')
 path=ROOT/'static/skill_semantics/changsheng_current_regression.json';path.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 path.with_suffix('.log').write_text(stream.getvalue(),encoding='utf8')
 print(json.dumps({k:out[k]for k in('testsRun','unique_tests','successful','seconds','changed_during_run')},ensure_ascii=False))
 if not passed:print(stream.getvalue()[-24000:])
 raise SystemExit(0 if passed else 1)
