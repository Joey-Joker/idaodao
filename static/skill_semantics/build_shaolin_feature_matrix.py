"""Deterministic source/feature manifest; never touches characters or game."""
from pathlib import Path
import hashlib
import json
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
import native_shaolin_mechanics as s

CONTRACT='static/skill_semantics/shaolin_description_contract_20261202.json'
WUSHENG_WUQU_SUPPLEMENT='static/skill_semantics/shaolin_wusheng_wuqu_supplemental_contract_20261125.json'
SUPPLEMENTS=(
 'static/skill_semantics/shaolin_followup_settlement_supplemental_contract_20261123.json',
 'static/skill_semantics/shaolin_npc_control_supplemental_contract_20261123.json',
 'static/skill_semantics/shaolin_bodhi_supplemental_contract_20261123.json',
 WUSHENG_WUQU_SUPPLEMENT,
 'static/skill_semantics/shaolin_stance_supplemental_contract_20261123.json',
 'static/skill_semantics/shaolin_air_supplemental_contract_20261123.json',
 'static/skill_semantics/shaolin_remaining_entry_supplemental_contract_20261123.json',
 'static/skill_semantics/shaolin_bodhi_window_supplemental_contract_20261123.json',)
CONTRACT_SUPERSEDED={
 'static.skill_semantics.test_shaolin_description_contract.ShaolinDescriptionTests.test_wusheng_wuqu_actual_cd_reduces2seconds_once_and_failed_store_preserves_retry':dict(
  feature='knack.60002',
  replacement_test='static.skill_semantics.test_shaolin_description_contract.ShaolinDescriptionTests.test_wusheng_wuqu_actual_cd_reduces5seconds_once_and_failed_store_preserves_retry',
  previous_cd_reduction_ms=2000,current_cd_reduction_ms=5000,
  reason='60002/11013013 complete long tooltip takes priority over KnackCfg short text; both the long tooltip and original CD field require a 5000 ms reduction.',
  evidence_report=WUSHENG_WUQU_SUPPLEMENT)}
D='ShaolinDescriptionTests.';A='ShaolinAreaTests.';T='ShaolinTeamTests.';P='ArrayProductionTests.'
# Each scope is limited to assertions in the already recorded contract run.
ENTRY_GROUPS=(
 (('basic.chain','basic.area'),'Three actual Sanmei inputs complete original stages, damage forward targets once per stage and exclude a rear target.',
  (A+'test_basic_original_entry_hits_each_front_area_target_once_per_phase',)),
 (('basic.zen',),'Actual three-input hits grant third-hit zen once; private hit Store failure preserves the reward before retry. The zero-HP-damage third-stage case is rule evidence only.',
  (A+'test_basic_three_real_inputs_front_area_grants10_once_and_cd2_2_3',D+'test_private_basic_cd_once_and_failed_hit_store_retries_without_reward_duplication')),
 (('basic.cd',),'Actual three-input hit receipts reduce Bodhi cooldown by 2/2/3 seconds; a first-stage NPC attack clipped to zero HP damage still reduces cooldown by two seconds. Private hit Store failure preserves the reward before retry.',
  (A+'test_basic_three_real_inputs_front_area_grants10_once_and_cd2_2_3',D+'test_private_basic_cd_once_and_failed_hit_store_retries_without_reward_duplication',D+'test_basic_landed_npc_hit_reduces_bodhi_cooldown_when_hp_damage_is_clipped')),
 (('stance.gates',),'An empty local stance namespace recovers the active original 110100 Buff before gating Nu and Ya roots through actual Entry.',
  ('ShaolinTests.test_stance_gate_and_explicit_counters_do_not_toggle_wrongly',D+'test_initial_stance_gate_uses_live_native_buff_when_namespace_is_empty')),
 (('bodhi.followup','knack.59104'),'破军首段命中选定目标和邻怪，二段只伤选定目标。普通二段保留五秒窗口。',
  (A+'test_bodhi_pojun_only_first_input_has_actual_multiple_targets',D+'test_bodhi_actual_entry_followup_window_closes_at_five_seconds')),
 (('bodhi.elite',),'Actual second Bodhi kills a registered elite, heals LOCAL 30 percent and resets cooldown; its low-HP hit is critical.',
  (D+'test_bodhi_second_actual_drinking_and_registered_elite_kill_heals30_and_resets',)),
 (('dash.area','knack.59902','knack.59903','knack.59904'),'实际金刚七杀命中两怪只减一次寂灭11秒，武曲单怪无加成或击飞，破军对两怪不增伤且均击飞。',
  (A+'test_jingang_actual_target_circle_and_forms_use_real_target_count',)),
 (('dash.longzhu',),'Actual Jingang accepts 1900 cm, damages the target with the explicit LOCAL donor and rejects 1901 cm.',
  (D+'test_jingang_actual1900_hit_local_numeric_and_outside_rejected',)),
 (('luohan.second',),'Actual followup retains original 11009201, LOCAL 600 ms charge, HP/determination damage, knockdown and first cooldown; failed Store preserves the followup before retry.',
  (D+'test_luohan_second_original_leaf_charged_break_damage_and_single_cooldown',D+'test_failed_second_cast_preserves_window_cost_and_store_then_retries')),
 (('luohan.area','knack.59704'),'Actual second Luohan damages both registered forward NPCs with LOCAL 1.1 Pojun damage and installs knockdown on both.',
  (A+'test_luohan_second_front_multi_count_pojun_and_knockdown',)),
 (('king.cd',),'Actual King after Ash reduces the Ash deadline by 11 seconds once; the issued initial hold is LOCAL 600 ms.',
  (A+'test_king_multiple_actual_npc_hits_reduce_ash11_once',)),
 (('mirror.cleanse','hear.cleanse'),'Actual NPC damage produces broken determination; failed Store preserves it, successful Mirror or Hear clears it without refilling determination. Other native control categories remain unverified.',
  (D+'test_mirror_and_hear_clear_actual_npc_break_and_failed_cast_keeps_source',)),
 (('mirror.retreat','mirror.stance'),'Actual Mirror changes Nu to Ya, prevents ordinary NPC HP damage and installs the retained retreat path; damage resumes after expiry. Client physical arrival remains unverified.',
  (D+'test_mirror_real_retreat_and_incoming_immunity_expires',)),
 (('hear.knockback',),'Private and two-connection shared NPC paths use four-point terrain checks; rejected terrain retains control without movement. Shared movement broadcasts only after the target owner Store succeeds; retry commits once. Native animation is unverified.',
  (D+'test_hear_control_and10zen_without_unmentioned_hp_damage',D+'test_hear_refused_ground_retains_control_and_does_not_move',
   'ShaolinSharedKnockbackTests.test_hear_shared_npc_moves_only_after_one_target_store_and_retry',
   'ShaolinSharedKnockbackTests.test_hear_shared_ground_rejection_commits_control_without_fake_motion')),
 (('hear.zen','hear.stance'),'Actual Hear grants 10 scene-transient zen and installs Nu after successful Store only; failure and replay preserve resources and namespace.',
  (D+'test_custom0_waits_for_actual_store_commit_and_retries_once',D+'test_hear_control_and10zen_without_unmentioned_hp_damage')),
 (('array.periodic',),'An actually paid Array quotes registered NPCs in one Store and a finite six-pulse LOCAL schedule; retry, expiry, layer and target-CAS boundaries are recorded.',
  (P+'test_real_paid_field_positive_numeric_only_two_targets_single_store',P+'test_six_due_pulses_expiry_no_backlog_and_no_hidden_issue',
   P+'test_tick_io_failure_no_hp_rng_budget_or_resource_then_retry_once',P+'test_actual_circle_layer_empty_and_target_cas_reject')),
 (('ash.chain','ferry.chain'),'The existing manual-group test includes both Shaolin roots: every real input owns original stage groups, positive damage, one cooldown and a finite input budget.',
  ('ManualGroupsTests.test_each_actual_input_owns_exact_original_group_and_first_server_cd',)),
 (('ash.longzhu','knack.59502'),'Actual Ash entrance reaches 1200 cm or Wuqu 1400 cm; later close strikes retain 200 cm.',
  (D+'test_current_longzhu_ash_normal1200_wuqu1400_near_children200',)),
 (('wusheng.stats',),'Actual Wusheng applies base external attack once, restores it on expiry and emits/restores movement speed through its existing owner.',
  (D+'test_wusheng_actual_attack_lease_applied_once_and_expires',
   'CareerSpeedTests.test_real_wusheng_cast_sends600_then_existing_entry_tick_restores500_once',T+'test_recipient_speed_uses_own_actual_roles_baseline_and_leave_restores')),
 (('wusheng.once',),'Actual Shaolin team recipient consumes one Luohan followup empowerment; leaving revokes it before the actual quote.',
  (T+'test_real_recipient_luohan_consumes_empower_once_and_leaving_revokes_it',)),
 (('wusheng.zen',),'Actual recipient ticks grant periodic zen once without backlog; failed recipient Store preserves the tick before retry.',
  (T+'test_shaolin_actual_tick_zen_once_no_backlog_and_empower_once',T+'test_recipient_zen_failed_store_does_not_consume_tick_then_retries')),
 (('xp.damage','xp.stance'),'Actual XP spends 500 once, retains five actions and three damage stages, prevents angry drain during the paid sequence and restores drain after cancellation.',
  (D+'test_xp_owns_three_original_damage_phases_five_actions_and_one500_cost',D+'test_xp_cancel_ends_no_drain_at_next_tick')),
 (('passive.defense',),'Actual NPC incoming pre-quote applies 1.05 external defense and tenacity in Nu.',
  (D+'test_actual_angry_stance_projects5percent_defense_and_tenacity_before_npc_quote',)),
 (('knack.59102','knack.59103'),'武曲两段均可击飞，七杀只有一段，对非玩家伤害翻倍。',
  (D+'test_bodhi_qisha_one_npc_double_hit_and_wuqu_second_launches',D+'test_bodhi_wuqu_first_actual_entry_launches_target')),
 (('knack.59302',),'Actual paid solo Array uses four terrain samples and one Store for knockback; multiple targets or refused terrain create no movement.',
  (P+'test_wuqu_solo_real_four_ground_samples_one_store_move_and_no_repeat',
   P+'test_wuqu_multiple_targets_no_push_and_failed_ground_keeps_original_damage',P+'test_private_wuqu_real_ground_install_keeps_single_original_hp_store')),
 (('knack.59303',),'七杀非玩家阵伤1.5倍。目标在10米命中并被拉至身前，10.01米未受伤。',
  (P+'test_qisha_only_array_multiplier_not_basic_selected_knack',P+'test_qisha_ten_meter_damage_and_pull_to_current_facing')),
 (('knack.59304',),'3秒破军法阵无主动阵伤。副本首领来袭在0、0.5秒受到反弹，0.499秒和3秒时未反弹。',
  (D+'test_array_pojun_reflects_actual_boss_hits_half_second_apart_for_three_seconds',P+'test_qisha_only_array_multiplier_not_basic_selected_knack', 'ShaolinTests.test_array_pojun_reflect_range_and_cadence_shared_by_attackers')),
 (('knack.59703',),'罗汉七杀真实一段，对霸体怪四倍。目标圆5米的邻怪受伤，5.01米未受伤，二按无伤害。',
  ('ShaolinTests.test_luohan_qisha_single_stage_and_fourfold_only_for_armored_npc',A+'test_luohan_qisha_armored_npc_quadruple_one_stage_target_circle')),
 (('knack.60003','knack.60004'),'Actual self and recipient quotes apply the selected NPC-damage or attack scalar; invalid range/layer/party/expiry and failed source Store revoke or prevent the aura.',
  (D+'test_wusheng_actual_attack_lease_applied_once_and_expires',T+'test_real_nonshaolin_recipient_has_shared_base_and_selected_knack',
   T+'test_leave_stale_layer_distance_and_expiry_have_no_aura_damage',T+'test_source_failed_store_never_publishes',
   T+'test_source_leaves_between_real_damage_quote_and_finish_rolls_back_hit')),
)
ENTRY_EVIDENCE={feature:(scope,names)for features,scope,names in ENTRY_GROUPS for feature in features}
PARTIAL_EVIDENCE={
 'bodhi.execute':('Actual low-HP second hit is critical and kills; exact 2x comparison remains pure-rule evidence.',
  (D+'test_bodhi_second_actual_drinking_and_registered_elite_kill_heals30_and_resets',)),
 'bodhi.enhance':('Actual Entry hold divides by LOCAL 1.2; enhanced HP damage is not compared.',
  (D+'test_bodhi_real_enhanced_basic_has_shorter_hold_same_single_damage',)),
 'dash.damage':('Actual Jingang uses LOCAL Bodhi donor coefficients and causes HP loss; original independent HP coefficients remain missing.',
  (D+'test_jingang_actual1900_hit_local_numeric_and_outside_rejected',)),
 'king.armor':('Actual Entry has a LOCAL 600 ms hold; immunity is a pure proposal, not native incoming-control production evidence.',
  (A+'test_king_multiple_actual_npc_hits_reduce_ash11_once',)),
 'king.damage':('Actual King quotes consume Wusheng attack modifiers; exact original HP/determination coefficients are not asserted.',
  (D+'test_wusheng_actual_attack_lease_applied_once_and_expires',)),
 'king.area':('Actual Entry with nearby NPCs checks one cooldown reduction, not the complete damaged-target set.',
  (A+'test_king_multiple_actual_npc_hits_reduce_ash11_once',)),
}

def build():
 inventory=json.loads((ROOT/'static/skill_semantics/career_contract_inventory.json').read_text('utf8'))
 career=next(c for c in inventory['careers']if c['career_id']==6)
 contract=json.loads((ROOT/CONTRACT).read_text('utf8'))
 recorded=set(contract['validation']['unique_test_ids'])
 supplements={path:json.loads((ROOT/path).read_text('utf8'))for path in SUPPLEMENTS}
 supplemental_recorded={path:set(report['validation']['unique_test_ids'])for path,report in supplements.items()}
 if not contract['validation']['passed']or not contract['validation']['source_stable']:raise ValueError('Current Shaolin contract did not pass on stable sources')
 if any(not report['validation']['passed']or not report['validation']['source_stable']for report in supplements.values()):
  raise ValueError('Passed source-stable Shaolin supplemental report required')
 for old_test,replacement in CONTRACT_SUPERSEDED.items():
  report=supplements[replacement['evidence_report']];test=replacement['replacement_test']
  if (old_test in recorded or test not in recorded
   or report['schema']!='shaolin-wusheng-wuqu-supplemental-contract-v1'
   or report['validation']['tests']!=1
   or supplemental_recorded[replacement['evidence_report']]!={test}
   or report['features'][replacement['feature']]['tests']!=[test]):
   raise ValueError('Wusheng 5000 ms replacement requires its own recorded supplemental test')
 active_recorded=recorded-set(CONTRACT_SUPERSEDED)
 def tests(names):
  out=[]
  for name in names:
   found=[test for test in active_recorded if test.endswith('.'+name)]
   if len(found)!=1:raise ValueError('Unique recorded Shaolin test required: '+name)
   out.append(found[0])
  return out
 source_paths=['native_shaolin_mechanics.py','native_career_mechanic_state.py',
  'native_shaolin_description_source.py','native_shaolin_fusion.py','native_shaolin_team_source.py',
  'native_career_cast_bridge.py','native_career_phase_bridge.py','native_career_drinking_owner.py',
  'native_career_sequence.py','native_career_action_owner.py','native_career_mechanic_facts.py',
  'native_air_fact.py','native_purchase_store.py','native_career_incoming.py','native_dungeon_control.py',
  'static/skill_semantics/audit_shaolin_npc_control_contract.py',
  'static/skill_semantics/test_shaolin_npc_control_contract.py',
  'native_entry_skills.py','native_basic_attack_hit_effects.py',
  'native_career_mechanic_dispatch.py','native_career_primary_batch.py',
  'static/skill_semantics/career_contract_inventory.json','static/knack/catalog.json',
  CONTRACT,*SUPPLEMENTS,
  'static/skill_semantics/description_override_evidence.json',
  'static/knack/deco_groups.json','static/combat/career_enhancement_resources.json',
  'native_shaolin_description_source.py','native_entry_runtime.py',
  'native_career_target_motion.py','native_career_target_motion_bridge.py',
  'native_longshou_party.py','native_longshou_party_combat.py',
  'static/skill_semantics/test_shaolin_mechanics.py',
  'static/skill_semantics/audit_shaolin_air_entry_contract.py',
  'static/skill_semantics/test_shaolin_air_entry_contract.py',
  'static/skill_semantics/audit_shaolin_remaining_entry_contract.py',
  'static/skill_semantics/test_shaolin_remaining_entry_contract.py',
  'static/skill_semantics/test_shaolin_description_contract.py',
  'static/skill_semantics/test_shaolin_followup_settlement.py',
  'static/skill_semantics/test_longshou_party_entry.py',
  'native_shaolin_array_owner.py','native_shaolin_team_source.py',
  'native_career_manual_groups.py','native_career_speed_owner.py',
  'static/skill_semantics/test_shaolin_array_owner.py',
  'static/skill_semantics/test_shaolin_team_source.py',
  'static/skill_semantics/test_original_manual_groups.py',
  'static/skill_semantics/test_career_speed_owner.py',
  'static/skill_semantics/test_shaolin_feature_matrix_status.py',
  'static/skill_semantics/build_shaolin_feature_matrix.py',
  'static/skill_semantics/build_description_override_evidence.py',
  'static/skill_semantics/test_description_overrides.py','native_career_description_overrides.py']
 stamps={p:dict(bytes=len((ROOT/p).read_bytes()),sha256=hashlib.sha256((ROOT/p).read_bytes()).hexdigest())for p in source_paths}
 features=s.feature_matrix()
 for row in features:
  name=row['feature']
  row.update(rule_tests=tests(('ShaolinTests.test_feature_'+name.replace('.','_'),))if row['owner']=='new'else[],
   integration_tests=[],production_tests=[],related_tests=[],live_validated=False,
   evidence_status='recorded_contract_only_requires_current_source_revalidation',
   remaining_boundaries=['Enemy-player production coverage is not established by this row.',
    'Native control sources, client input/animation and physical arrival remain unverified.',
    'Unrecovered original operands retain the explicit LOCAL policy; original-server values are not claimed.'])
  row['test']=row['rule_tests'][0].rsplit('.',1)[-1]if row['rule_tests']else'Existing owner; see linked evidence and remaining boundaries'
  if name in ENTRY_EVIDENCE:
   scope,names=ENTRY_EVIDENCE[name];linked=tests(names)
   row.update(status='offline_entry_path_verified',runtime_verified=True,
    integration_tests=names,production_tests=linked,verified_scope=scope,
    evidence_status='recorded_actual_owner_assertions_requires_current_source_revalidation')
  elif name in PARTIAL_EVIDENCE:
   scope,names=PARTIAL_EVIDENCE[name]
   row.update(related_tests=tests(names),partial_evidence_scope=scope,
    evidence_status='partial_actual_owner_assertions_requires_current_source_revalidation')
  else:
   row['verified_scope']='Pure mechanic proposal only; the linked rule test does not establish application by the actual Entry/owner.'if row['rule_tests']else'Existing-owner delegation has not been independently verified for this complete feature.'
  if name in ('knack.59902','knack.59903','knack.59904'):
   row['related_tests']=tests(('ShaolinTests.test_dash_forms_require_actual_players_and_one_cooldown_per_cast',))
  if name=='hear.knockback':
   row['related_tests']=tests(('ShaolinDescriptionTests.test_hear_does_not_control_outside_radius_or_through_super_armor',))
   row['remaining_boundaries'].append('LOCAL radius and terrain are offline NPC evidence, not native collision or player knockback acceptance.')
  if name in('basic.zen','basic.cd'):
   row['related_tests']=tests(('ShaolinTests.test_basic_landed_hit_rewards_survive_zero_hp_damage',))
   row['remaining_boundaries'].append('Zero-HP-damage third-stage zen and second/third-stage cooldown are rule-level evidence; the recorded clipped-damage actual NPC path verifies the first-stage cooldown only.')
  supplement_paths=[path for path,report in supplements.items()if name in report['features']]
  # 历史菩提补证中含已撤销的七杀二段；只链接当前适用的条款。
  if name in ('knack.59102','knack.59103'):
   supplement_paths=[]
  if supplement_paths:
   linked=[];scopes=[]
   for supplement_path in supplement_paths:
    extra=supplements[supplement_path]['features'][name];extra_tests=extra['tests']
    if not extra_tests or not set(extra_tests)<=supplemental_recorded[supplement_path]:
     raise ValueError('Supplemental Shaolin feature requires recorded actual test IDs: '+name)
    linked.extend(extra_tests);scopes.append(extra['verified_scope'])
   if name=='shenbing.delegate':
    row.update(status='offline_entry_path_verified',runtime_verified=True,
     integration_tests=[test.rsplit('.',2)[1]+'.'+test.rsplit('.',1)[1]for test in linked],
     production_tests=linked,verified_scope=extra['verified_scope'],
     delegation_evidence_scope=extra['verified_scope'],test=linked[-1].rsplit('.',1)[1],
     evidence_report=supplement_paths[-1],evidence_reports=supplement_paths,
     evidence_status='recorded_supplemental_actual_owner_assertions_requires_current_source_revalidation')
    continue
   row.update(status='offline_entry_path_verified',runtime_verified=True,
    production_tests=list(dict.fromkeys((*row['production_tests'],*linked))),
    integration_tests=list(dict.fromkeys((*row['integration_tests'],*(test.rsplit('.',2)[1]+'.'+test.rsplit('.',1)[1]for test in linked)))),
    verified_scope=' '.join(dict.fromkeys((row.get('verified_scope',''),*scopes))),
    evidence_report=supplement_paths[-1],evidence_reports=supplement_paths,
    evidence_status='recorded_supplemental_actual_owner_assertions_requires_current_source_revalidation')
   if 'partial_evidence_scope'in row:row['historical_partial_evidence_scope']=row.pop('partial_evidence_scope')
 roots=[]
 for x in career['skills']:
  roots.append({k:x[k]for k in('root_skill_id','name','symbol','description_original','description_source','is_runtime_learned_root')})
 actions=['stance','revoke_owned_effects','entry_branch','cleanse','movement','control_area',
  'stat_lease','team_aura','delegate','attack_shape','control','followup_damage',
  'determination_damage','periodic_area_damage','cooldown']
 modifiers=['allow_low_airborne','allow_while_suppressed','range_add_cm','damage_multiplier',
  'attack_speed_multiplier','force_crit','external_attack_multiplier','speed_multiplier',
  'hit_add','crit_add','incoming_damage_multiplier','immune_control',
  'external_defense_multiplier','tenacity_multiplier']
 entry_tests={test for row in features for field in ('production_tests','related_tests')for test in row[field]
  if test.startswith((
   'static.skill_semantics.test_shaolin_description_contract.ShaolinDescriptionTests.',
   'static.skill_semantics.test_shaolin_description_contract.ShaolinAreaTests.',
   'static.skill_semantics.test_shaolin_description_contract.ShaolinSharedKnockbackTests.'))}
 expected_entry={test for test in active_recorded if test.startswith((
  'static.skill_semantics.test_shaolin_description_contract.ShaolinDescriptionTests.',
  'static.skill_semantics.test_shaolin_description_contract.ShaolinAreaTests.',
  'static.skill_semantics.test_shaolin_description_contract.ShaolinSharedKnockbackTests.'))}
 if entry_tests&recorded!=expected_entry:raise ValueError('Every recorded actual Shaolin Entry/range/shared test must be linked')
 rule_tests={test for row in features for test in row['rule_tests']}
 expected_rules={test for test in recorded if test.startswith('static.skill_semantics.test_shaolin_mechanics.ShaolinTests.test_feature_')}
 if rule_tests!=expected_rules or len(rule_tests)!=62:raise ValueError('All 62 recorded Shaolin effect-rule tests must be linked once')
 linked={test for row in features for field in ('rule_tests','production_tests','related_tests')for test in row[field]}
 if linked&set(CONTRACT_SUPERSEDED):raise ValueError('Superseded Wusheng two-second test cannot remain current evidence')
 if any(replacement['replacement_test']not in linked for replacement in CONTRACT_SUPERSEDED.values()):
  raise ValueError('Recorded Wusheng five-second supplemental test must be linked')
 unlinked=[test for test in active_recorded if test.startswith('static.skill_semantics.test_shaolin_description_contract.')and test not in linked]
 if unlinked:raise ValueError('Unlinked recorded Shaolin production tests: '+repr(sorted(unlinked)))
 changed=[path for path,stamp in contract['source_after'].items()
  if not(ROOT/path).is_file()or hashlib.sha256((ROOT/path).read_bytes()).hexdigest()!=stamp]
 contract_reference=dict(path=CONTRACT,schema=contract['schema'],date=contract['date'],
  sha256=hashlib.sha256((ROOT/CONTRACT).read_bytes()).hexdigest(),
  evidence_scope='generator_does_not_run_tests; row links refer to the recorded contract run only, not a fresh combat regression')
 supplemental_references=[]
 for supplement_path,supplement in supplements.items():
  supplemental_changed=[path for path,stamp in supplement['source_after'].items()
   if not(ROOT/path).is_file()or hashlib.sha256((ROOT/path).read_bytes()).hexdigest()!=stamp]
  supplemental_references.append(dict(path=supplement_path,schema=supplement['schema'],date=supplement['date'],
   sha256=hashlib.sha256((ROOT/supplement_path).read_bytes()).hexdigest(),
   tests=supplement['validation']['tests'],passed=supplement['validation']['passed'],
   source_stable_when_run=supplement['validation']['source_stable'],
   source_changes_since_run=supplemental_changed,unique_test_ids=sorted(supplemental_recorded[supplement_path]),
   evidence_scope='generator_does_not_run_tests; separate supplemental run, not part of the historical263-test contract'))
 return dict(schema='shaolin-full-description-feature-matrix-v1',career=6,name=career['name'],
  status='partial_offline_description_verified_with_open_boundaries',no_game_operations=True,no_real_store=True,
  root_count=len(roots),current_form_count=len(career['all_knack_options']),feature_count=len(features),
  new_feature_count=sum(x['owner']=='new'for x in features),
  new_pure_feature_count=sum(x['owner']=='new'and not x['runtime_verified']for x in features),
  runtime_verified_feature_count=sum(x['runtime_verified']for x in features),roots=roots,
  forms=contract['knacks'],features=features,actions=actions,modifiers=modifiers,
  local_policy=s.POLICY_VALUES,sources=stamps,description_contract=contract_reference,
  supplemental_evidence=supplemental_references,
  recorded_evidence=dict(run_date=contract['date'],tests=contract['validation']['tests'],
   passed=contract['validation']['passed'],source_stable_when_run=contract['validation']['source_stable'],
   source_changes_since_run=changed,rule_effect_tests=len(rule_tests),actual_entry_range_shared_tests=len(entry_tests&recorded),
   contract_superseded=CONTRACT_SUPERSEDED,
   test_execution='not run by matrix generator'),
  original_literal_values=dict(bodhi_window_seconds=5,bodhi_first_zen=10,basic_third_hit_zen=10,
   blood_threshold_percent=20,blood_extra_damage_percent=100,king_ash_cd_reduction_seconds=11,
   hear_zen=10,wusheng_zen_per_second=4,angry_external_defense_percent=5,angry_tenacity_percent=5,
   array_qisha_nonplayer_percent=50,ash_qisha_nonplayer_percent=30,luohan_wuqu_single_percent=20,
   luohan_qisha_super_armor_multiplier=4,
   luohan_qisha_policy='Physical long tooltip: single stage, fourfold damage against super-armored non-player enemies and area damage to nearby non-player targets.',
   dash_qisha_ash_cooldown_seconds=11,dash_wuqu_single_player_percent=30,
   ash_wuqu_range_cm=200,wusheng_wuqu_cd_ms=5000,wusheng_qisha_nonplayer_percent=30,
   wusheng_pojun_party_external_attack_percent=10,dash_longzhu_range_cm=300,ash_longzhu_range_cm=200),
  existing_owner_delegation=[
   'native_entry_skills.apply_transition third basic11001301 hit+10 only; no second grant here',
   'native_basic_attack_hit_effects actual NPC phases11001101/11001201/11001301 CD-2/-2/-3seconds',
   'native_entry_skills original root/child base damage/XP500 cost and cooldown first-cast only',
   'native_entry_runtime keeps Custom0/index9 scene-transient; the actual Store commits before the prepared resource change and Shaolin namespace install, with no guessed persistent field',
   'native_shenbing independent cost/heal/damage/passive ledgers must survive all namespace operations'],
  owner_transaction_evidence=dict(custom0=dict(owner='native_entry_runtime',policy='scene_transient_non_saved',
   test='ShaolinDescriptionTests.test_custom0_waits_for_actual_store_commit_and_retries_once',
   verified='HEAR resource9 and Shaolin namespace remain unchanged after Store failure; retry commits once, then grants +10 once; PurchaseStore save omits resource9.')),
  required_adapters=[
   'Evaluate accepted root cast in pre-cost detached transaction. entry_branch stage2 bypasses rootCD and charges neither root nor actor fees again, consumes only valid5s/3s lease. Commit once then install.',
   'Replace legacy after_cast11010000/11015001 toggle with explicit native110100 set/remove.150011 belongs to11170060 and is never Shaolin.',
   'Real root-authorized second phases only; never accept hidden C2S IDs. Captured runtime lacks11003301/11003401/11009301: safe source-root fallback policy is LOCAL, original animation unverified.',
   'Snapshot exact battle/stance/low-airborne/target bools and HP-before; target_count means whole committed strike set. Never infer nonplayer/elite/superarmor from missing facts.',
   'Attack_shape replaces trusted set rather than adds a second hit. Preserve original coefficient; scripting decorator replacement zeros are not proof of zero damage nor guessed native rows.',
   'stat_lease/team_aura pass trusted party recipients, exact scope and expiration. If already materialized mark existing_effects shaolin_wusheng_stats/qisha/pojun to suppress duplicate quote scalars.',
   'Native passive rows already realized require existing_effects shaolin_passive_scaling/shaolin_passive_defense. God blood damage/heal already realized requires shaolin_blood_execute/shaolin_blood_elite.',
   'Honor force_crit=1 beyond legacy0.8 critical probability cap. Do not multiply a second full offensive damage quote for followup_damage.',
   'Periodic trusted registry500cm/1s/source origin, dead actor/scene/position revalidation; no target discovery or source-root0 recursion. Validate modifiers/actions before Store; execute after one Store success.',
   'Reset cancels own statuses/stat/team/stance leases only; party aura expiration must be owned by caster scope. Keep Shenbing and all other namespace/resource owners.'],
  explicit_remaining_gaps=[
   f'This matrix links {len(rule_tests)} effect-rule assertions and {len(entry_tests&recorded)} actual Entry/range/shared-knockback tests from the recorded {contract["date"]} {contract["validation"]["tests"]}-test run. Separate supplemental reports retain their own Entry, Store, quote and motion evidence. Changed sources are listed per evidence report and need revalidation before a fresh regression is claimed.',
   'No game-client visual/in-process acceptance; offline Entry tests do not establish original-server behavior.',
   'Enemy-player producers/receiver routes and native control sources are not established by NPC Entry evidence.',
   'Luohan Qisha area radius and unspecified splash strength use the local target circle and original first-leaf coefficient.',
   'This version14 roots+18 descriptions do not mention Foyin stacks, a separate shield pool or frontal block/counter. These are not invented from another-era kit.',
   'Client-native launch/knockdown animations, standalone Bodhi assist and second Luohan animations remain unverified; offline NPC position updates do not establish client-native visuals.',
   'Original continuous stance cadence/cost, enhancement duration/strength, healing amount, more-target formula missing: exact values are explicitly LOCAL policy.'])

if __name__=='__main__':
 out=build();path=ROOT/'static/skill_semantics/shaolin_full_feature_matrix.json'
 path.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n','utf8')
 print(json.dumps({k:out[k]for k in('root_count','current_form_count','feature_count','new_pure_feature_count','status')},ensure_ascii=False))
