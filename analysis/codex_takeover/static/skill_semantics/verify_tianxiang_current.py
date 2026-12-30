"""记录天香当前描述的真实生产路由与临时Store回归。"""
from pathlib import Path
import datetime,hashlib,io,json,sys,time,unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
MODULES=[
 'test_tianxiang_current_description','test_tianxiang_team_source','test_tianxiang_mechanics','test_tianxiang_feature_matrix',
 'test_player_combat_tianxiang_curtain','test_player_combat_tianxiang_threshold',
 'test_tianxiang_layer_owner','test_career_tianxiang_explosions','test_career_tianxiang_mark_channel',
 'test_career_umbrella_channel','test_career_bound_selectors','test_career_speed_owner','test_career_team_effects',
 'test_career_cast_bridge','test_career_action_owner','test_career_tick_owner','test_career_drinking_owner',
 'test_career_target_conditions','test_career_sequence_immunity']
PRODUCTION=[
 'native_tianxiang_mechanics.py','native_tianxiang_current_source.py','native_tianxiang_team_source.py',
 'native_tianxiang_layer_owner.py','native_career_tianxiang_explosions.py','native_career_tianxiang_mark_channel.py',
 'native_career_umbrella_source.py','native_career_cast_bridge.py','native_career_sequence.py',
 'native_career_action_owner.py','native_career_effects.py','native_career_tick_owner.py',
 'native_entry_skills.py','native_career_team_effects.py','native_career_entity_runtime.py',
 'native_career_mechanic_facts.py','native_career_phase_bridge.py','native_career_incoming.py',
 'native_career_described_motion.py','native_career_motion_bridge.py','native_career_target_motion_bridge.py',
 'native_career_motion_owner.py','native_career_speed_owner.py','native_career_speed_runtime.py',
 'native_career_target_conditions.py','native_career_target_registry.py','native_career_owner_facts.py',
 'native_career_drinking_owner.py','native_entry_runtime.py','native_entry_world.py','native_career_sequence_immunity.py',
 'native_player_combat_relation.py','native_player_combat_service.py','native_player_combat_tianxiang_curtain.py',
 'native_player_combat_tianxiang_threshold.py','native_player_combat_control.py','native_player_combat_receiver.py',
 'native_player_combat_transfer.py','native_player_combat_incoming.py','native_player_combat_damage.py',
 'native_player_combat_skills.py','native_taibai_player_poxue_effects.py','native_career_state_patch.py','native_raid_team.py',
 'native_purchase_store.py']
FILES=PRODUCTION+['static/skill_semantics/'+m+'.py'for m in MODULES]+[
 'static/skill_semantics/test_player_combat_session.py','static/test_career_session_integration.py',
 'static/skill_semantics/verify_tianxiang_current.py',
 'static/skill_semantics/build_tianxiang_feature_matrix.py',
 'static/careers/all_motion_candidate_plan.json','static/careers/staged_cast_candidates.json']
def hashes():return {name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest()for name in FILES}
def ids(suite):
 return [t.id()for item in suite for t in([item]if isinstance(item,unittest.TestCase)else [])]+[t for item in suite if not isinstance(item,unittest.TestCase)for t in ids(item)]

if __name__=='__main__':
 before=hashes();started=datetime.datetime.now(datetime.timezone.utc).isoformat();timer=time.monotonic()
 names=['static.skill_semantics.'+m for m in MODULES];suite=unittest.defaultTestLoader.loadTestsFromNames(names);tests=ids(suite)
 stream=io.StringIO();result=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite);after=hashes()
 out=dict(schema='tianxiang-current-description-regression-v1',started_at=started,seconds=time.monotonic()-timer,
  command='E:/Python315/python.exe -B static/skill_semantics/verify_tianxiang_current.py',modules=names,
  testsRun=result.testsRun,unique_tests=len(set(tests)),tests=tests,successful=result.wasSuccessful(),
  failures=[dict(test=t.id(),traceback=trace)for t,trace in result.failures],
  errors=[dict(test=t.id(),traceback=trace)for t,trace in result.errors],skipped=[(t.id(),why)for t,why in result.skipped],
  source_sha256_before=before,source_sha256_after=after,changed_during_run=[p for p in FILES if before[p]!=after[p]],
  environment='actual production Entry/phase/tick/incoming owners;temporary Stores;socketpair real Registry peers;no live client or real save')
 path=ROOT/'static/skill_semantics/tianxiang_current_regression.json';path.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 path.with_suffix('.log').write_text(stream.getvalue(),encoding='utf8')
 print(json.dumps({k:out[k]for k in('testsRun','unique_tests','successful','seconds','changed_during_run')},ensure_ascii=False))
 if not result.wasSuccessful():print(stream.getvalue()[-20000:])
 raise SystemExit(0 if result.wasSuccessful()else 1)
