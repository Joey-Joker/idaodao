"""只运行四项唐门诀要的规则和真实入口回归，保留实际结果。"""
from pathlib import Path
import datetime,hashlib,json,sys,time,unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
PREFIX='static.skill_semantics.'
KNACK_TESTS={
 '42103':[PREFIX+'test_tangmen_knack_production.TangmenKnackProductionTests.test_ruyan_qisha_actual_ordinary_and_enhanced_area_hit_reduce_ready_once'],
 '42104':[PREFIX+'test_tangmen_knack_production.TangmenKnackProductionTests.test_ruyan_pojun_actual_enhanced_targets_restore6_and_misses_restore_none'],
 '42503':[PREFIX+'test_tangmen_knack_production.TangmenKnackProductionTests.test_explosion_qisha_actual_single_target_doubles_both_phases_only'],
 '42703':[PREFIX+'test_tangmen_current_description_contract.TangmenCurrentPublicTests.test_bind_qisha_damage_does_not_follow_a_replaced_target',
          PREFIX+'test_tangmen_bind_player.TangmenBindPlayerTests.test_actual_bound_player_receives_one_qisha_multiplier_from_tangmen']
  +[PREFIX+'test_tangmen_bind_shared.TangmenBindSharedTests.'+name for name in (
   'test_successful_bind_amplifies_teammate_quote_and_actual_hp_once',
   'test_binding_tangmen_quote_and_actual_hp_apply_one_factor',
   'test_explicit_control_immunity_never_installs_shared_vulnerability',
   'test_bind_expires_at_recorded_deadline',
   'test_source_leaving_team_revokes_unexpired_lease',
   'test_source_disconnect_revokes_unexpired_lease',
   'test_target_store_failure_retries_bound_lease_and_replay_does_not_renew',
   'test_encounter_generation_change_makes_committed_lease_stale')]
  +[PREFIX+'test_tangmen_bind_npc_incoming.TangmenBindNpcIncomingTests.'+name for name in (
   'test_npc_attack_applies_qisha_to_real_target_hp_once',
   'test_failed_target_store_retries_once_without_double_damage')]}
RULES=[PREFIX+'test_tangmen_mechanics.TangmenMechanicsTests.'+name for name in (
 'test_ruyan_qisha_hit_reduces_timer_once_not_once_per_aoe_target',
 'test_ruyan_pojun_six_per_unique_target_caps_thirty',
 'test_explosion_qisha_single_damage_requires_actual_accepted_puppet_lease',
 'test_bind_qisha_increases_actual_bound_target_damage_thirty_percent')]
FILES=['native_tangmen_mechanics.py','native_career_tangmen_channels.py',
 'native_career_tangmen_owned_channel.py','native_tangmen_followups.py',
 'native_career_phase_bridge.py','native_career_action_owner.py',
 'native_career_damage_modifiers.py','native_career_target_registry.py',
 'native_tangmen_bind_shared.py','native_career_target_conditions.py',
 'native_longshou_party.py','native_longshou_party_combat.py','native_dungeon_runtime.py',
 'native_player_combat_tangmen_bind.py','native_entry_skills.py',
 'native_career_effects.py',
 'static/skill_semantics/test_tangmen_bind_shared.py',
 'static/skill_semantics/test_tangmen_bind_npc_incoming.py',
 'static/skill_semantics/test_tangmen_bind_player.py',
 'static/skill_semantics/test_tangmen_knack_production.py',
 'static/skill_semantics/test_tangmen_current_description_contract.py',
 'static/skill_semantics/test_tangmen_mechanics.py',
 'static/skill_semantics/verify_tangmen_knack_production.py']

if __name__=='__main__':
 tests=[name for names in KNACK_TESTS.values()for name in names]+RULES
 before={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest()for name in FILES}
 start=time.monotonic();result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromNames(tests))
 after={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest()for name in FILES}
 report=dict(schema='tangmen-targeted-knack-production-regression-v1',
  generated_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
  command='python -B static/skill_semantics/verify_tangmen_knack_production.py',
  tests=tests,tests_run=result.testsRun,knack_tests=KNACK_TESTS,
  successful=result.wasSuccessful()and result.testsRun==len(tests)and before==after,
  failures=[dict(test=t.id(),traceback=trace)for t,trace in result.failures],
  errors=[dict(test=t.id(),traceback=trace)for t,trace in result.errors],
  seconds=time.monotonic()-start,source_before=before,source_after=after,
  scope='真实生产请求、共享NPC实扣血、真人切磋原技能施放与真人受方报价实扣、临时Store；不含客户端验收')
 (ROOT/'static/skill_semantics/tangmen_knack_production_regression.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 raise SystemExit(0 if report['successful']else 1)
