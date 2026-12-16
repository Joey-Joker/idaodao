"""Join Conglong description clauses to the current audit and scoped evidence."""
from pathlib import Path
import argparse
import hashlib
import json
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
import native_conglong_mechanics as g
from native_career_mechanic_dispatch import module
from native_conglong_fusion import POLICY as FUSION_POLICY

CONTRACT='static/skill_semantics/conglong_description_contract_20261108.json'
PULAO_VALIDATION_PLAN='static/skill_semantics/conglong_pulao11_validation_plan_20261126.json'
DESCRIPTION='static.skill_semantics.test_conglong_description_contract.'
FUSION_TEST='static.skill_semantics.test_conglong_fusion_contract.ConglongFusionTests.'
TEAM_TEST='static.skill_semantics.test_conglong_team_source.ConglongTeamTests.'
FUSION_HITS=FUSION_TEST+'test_both_real_entries_eight_blades_paid_once_and_each_positive_blade_gains_one'
PUBLIC=DESCRIPTION+'ConglongPublicDescriptionTests.'
PLAYER_TAOTIE=('static.skill_semantics.test_player_combat_conglong_taotie.'
 'ConglongTaotiePlayerTests.test_front_area_hits_only_players_in_range_and_uses_actual_hit_count')
PLAYER_BAXIA='static.skill_semantics.test_player_combat_conglong_baxia.BaxiaPlayerTests.'
PLAYER_PULAO='static.skill_semantics.test_player_combat_conglong_taotie.ConglongTaotiePlayerTests.'
HUALONG_PLAYER_EVIDENCE='static/skill_semantics/conglong_hualong_player_evidence.json'
HUALONG_PLAYER_TEST=('static.skill_semantics.test_player_combat_conglong_hualong.'
 'ConglongHualongPlayerGeometryTests.test_real_public_war_hualong_pojun_commits_two_player_hits_and_bonus')
HUALONG_QISHA_PLAYER_TEST=('static.skill_semantics.test_player_combat_conglong_hualong.'
 'ConglongHualongPlayerGeometryTests.test_real_qisha_rejects_selected_player_and_front_cast_excludes_nearby_duel_player')
HUALONG_QISHA_MIXED_REPORT='static/skill_semantics/conglong_hualong_mixed_area_20261123.json'
HUALONG_QISHA_MIXED_TEST=('static.skill_semantics.test_player_combat_conglong_mixed_area.'
 'ConglongMixedAreaTests.test_qisha_front_cast_hits_two_real_spawned_npcs_and_excludes_duel_player')
HUALONG_REVALIDATION_SCHEMA='conglong-hualong-fixture-revalidation-v1'
HUALONG_SOURCE_PATHS=(
 'native_conglong_fusion.py','native_conglong_mechanics.py',
 'native_player_combat_conglong_hualong.py','native_player_combat_phase.py',
 'native_player_combat_service.py','native_player_combat_relation.py','native_player_combat_transfer.py',
 'native_career_area_owner.py','native_career_description_selection.py','native_career_phase_bridge.py',
 'native_career_sequence.py','native_career_mechanic_state.py','native_entry_world.py','native_entry_skills.py',
 'native_world_mob_runtime.py','native_dungeon_damage.py','npc_terrain.py',
 'static/skill_semantics/test_player_combat_conglong_mixed_area.py',
 'static/skill_semantics/test_player_combat_session.py','static/world_mobs/test_world_mob_runtime.py',
 'static/skills/description_lua_audit.json')
SCOPED_TESTS={
 'kirin.resource': ('offline_entry_path_verified',
  [DESCRIPTION+'ConglongDescriptionTests.test_kirin_five_actual_inputs_grant15_and_basic_three_hits10_reset_wolf']),
 'basic.resource': ('offline_entry_path_verified',
  [DESCRIPTION+'ConglongDescriptionTests.test_kirin_five_actual_inputs_grant15_and_basic_three_hits10_reset_wolf']),
 'basic.wolf_reset': ('offline_entry_path_verified',
  [DESCRIPTION+'ConglongDescriptionTests.test_kirin_five_actual_inputs_grant15_and_basic_three_hits10_reset_wolf']),
 'basic.area': ('partial_offline_npc_area_hp_damage_verified',
  [PUBLIC+'test_basic_three_original_inputs_hit_current_front_area_per_child']),
 'han.cleanse': ('partial_offline_npc_break_cleanse_verified',
  [DESCRIPTION+'ConglongDescriptionTests.test_two_escape_roots_clear_actual_npc_break_and_no_unmentioned_guihe_damage']),
 'han.wuchen': ('offline_entry_path_verified',
  [DESCRIPTION+'ConglongDescriptionTests.test_han_real_entry_outputs_wuchen_for_exactly_1point5_seconds']),
 'xp.damage': ('offline_entry_path_verified',
  [DESCRIPTION+'ConglongDescriptionTests.test_xp_four_original_actions_three_actual_hits_and500cost']),
 'xuan.chain': ('offline_entry_path_verified',
  [DESCRIPTION+'ConglongDescriptionTests.test_real_four_xuan_inputs_positive_fourth_and_feihong_minus2']),
 'xuan.resource': ('offline_entry_path_verified',
  [DESCRIPTION+'ConglongDescriptionTests.test_real_four_xuan_inputs_positive_fourth_and_feihong_minus2']),
 'xuan.longzhu': ('offline_entry_path_verified',
  [DESCRIPTION+'ConglongDescriptionTests.test_real_four_xuan_inputs_positive_fourth_and_feihong_minus2']),
 'xuan.execute': ('partial_offline_execute_critical_verified',
  [DESCRIPTION+'ConglongDescriptionTests.test_actual_elite_execute_is_critical_heals30_grants50longmang50xp_and_resets']),
 'xuan.elite': ('offline_entry_path_verified',
  [DESCRIPTION+'ConglongDescriptionTests.test_actual_elite_execute_is_critical_heals30_grants50longmang50xp_and_resets']),
 'baxia.area': ('partial_offline_npc_and_player_area_hp_damage_verified',
  [PUBLIC+'test_actual_front_areas_two_targets_pojun1point1_and_only_first_longzhu',
   PLAYER_BAXIA+'test_wuqu_outside_front_rectangle_preserves_single_hit']),
 'baxia.instant': ('offline_entry_path_verified',
  [DESCRIPTION+'ConglongDescriptionTests.test_instant_three_roots_remove_real_charge_pay30_once_and_buff_damage']),
 'baxia.longzhu': ('offline_entry_path_verified',
  [DESCRIPTION+'ConglongDescriptionTests.test_baxia_and_taotie_current_range_plus100_only_first_slash']),
 'pulao.area': ('partial_offline_npc_and_player_area_hp_damage_verified',
  [PUBLIC+'test_pulao_retains_original_selected600_circle_at2500_and_front',
   PLAYER_PULAO+'test_pulao_killing_selected_player_keeps_original_area']),
 'pulao.instant': ('offline_entry_path_verified',
  [DESCRIPTION+'ConglongDescriptionTests.test_instant_three_roots_remove_real_charge_pay30_once_and_buff_damage']),
 'tiger.longzhu': ('offline_entry_path_verified',
  [DESCRIPTION+'ConglongDescriptionTests.test_tiger_actual_total_attack_flat10percent_and_short_does_not_inherit_it']),
 'taotie.area': ('partial_offline_npc_and_player_area_hp_damage_verified',
  [PUBLIC+'test_actual_front_areas_two_targets_pojun1point1_and_only_first_longzhu',PLAYER_TAOTIE]),
 'taotie.instant': ('offline_entry_path_verified',
  [DESCRIPTION+'ConglongDescriptionTests.test_instant_three_roots_remove_real_charge_pay30_once_and_buff_damage']),
 'taotie.second': ('offline_entry_path_verified',
  [DESCRIPTION+'ConglongDescriptionTests.test_baxia_and_taotie_current_range_plus100_only_first_slash']),
 'taotie.longzhu': ('offline_entry_path_verified',
  [DESCRIPTION+'ConglongDescriptionTests.test_baxia_and_taotie_current_range_plus100_only_first_slash']),
 'wolf.target': ('offline_entry_path_verified',
  [PUBLIC+'test_wolf_anchor700_circle_edge1200_hits_both_and701_anchor_rejected']),
 'wolf.resource': ('offline_entry_path_verified',
  [DESCRIPTION+'ConglongDescriptionTests.test_wolf_current10_resource_once_and_failed_store_has_no_gain']),
 'knack.60302': ('partial_offline_npc_hp_and_dingli_damage_verified',
  [PUBLIC+'test_wolf_wuqu_actual_npc_damage_changes_dingli_only']),
 'wolf.longzhu': ('offline_entry_path_verified',
  [DESCRIPTION+'ConglongDescriptionTests.test_wolf_current10_resource_once_and_failed_store_has_no_gain']),
 'guihe.cleanse': ('partial_offline_npc_break_cleanse_verified',
  [DESCRIPTION+'ConglongDescriptionTests.test_two_escape_roots_clear_actual_npc_break_and_no_unmentioned_guihe_damage']),
 'guihe.retreat': ('partial_offline_retreat_npc_damage_immunity_verified',
  [DESCRIPTION+'ConglongDescriptionTests.test_guihe_real_retreat_immunity_then_expiry_allows_damage']),
 'feihong.wuchen': ('partial_offline_npc_attack_immunity_and_skill_exit_verified',
  [DESCRIPTION+'ConglongDescriptionTests.test_wuchen_real_incoming_zero_and_skill_removes_immunity_restore_speed_lease']),
 'feihong.restore': ('offline_entry_path_verified',
  [DESCRIPTION+'ConglongDescriptionTests.test_actual_wuchen10_per_second_plus_passive_and8second_expiry']),
 'passive.restore': ('offline_entry_path_verified',
  [DESCRIPTION+'ConglongDescriptionTests.test_actual_wuchen10_per_second_plus_passive_and8second_expiry']),
 'guard.stance': ('partial_offline_one_npc_block_verified',
  [DESCRIPTION+'ConglongDescriptionTests.test_guard_real_npc_block_and_counter1000_store_rollback']),
 'guard.counter': ('offline_entry_path_verified',
  [DESCRIPTION+'ConglongDescriptionTests.test_guard_real_npc_block_and_counter1000_store_rollback']),
 'guard.resource': ('partial_offline_per_block_resource_verified',
  [DESCRIPTION+'ConglongDescriptionTests.test_guard_real_npc_block_and_counter1000_store_rollback']),
 'hualong.qisha': ('partial_offline_npc_and_duel_mixed_area_verified_client_open',
  [FUSION_HITS,FUSION_TEST+'test_actual_short_stab_mark_grows_per_fusion_blade_without_creating_mark',
   HUALONG_QISHA_PLAYER_TEST,HUALONG_QISHA_MIXED_TEST]),
 'hualong.pojun': ('partial_offline_npc_and_public_player_path_verified_qisha_open',
  [FUSION_HITS,FUSION_TEST+'test_paid_pojun_armor_entire_live_sequence_then_finish_or_other_cast',
   HUALONG_PLAYER_TEST]),
 'knack.60704': ('offline_npc_and_player_area_and_each_hit_resource_verified',
  [PUBLIC+'test_actual_front_areas_two_targets_pojun1point1_and_only_first_longzhu',
   PLAYER_TAOTIE,
   'static.skill_semantics.test_player_combat_conglong_taotie.ConglongTaotiePlayerTests.test_pojun_each_stage_restores25_once_for_three_actual_players']),
 'knack.60303': ('offline_entry_path_verified',
  [PUBLIC+'test_wolf_qisha_two_npcs_gain_five_once_after_successful_area_retry']),
 'knack.60304': ('partial_offline_two_npc_targets_cd_reduction_verified',
  [PUBLIC+'test_wolf_anchor700_circle_edge1200_hits_both_and701_anchor_rejected']),
 'knack.60502': ('offline_entry_path_verified',
  [DESCRIPTION+'ConglongDescriptionTests.test_current_real_knack_scalar_overlay_damage_factors',
   PLAYER_BAXIA+'test_wuqu_single_shenwei_rage_with_store_retry',
   PLAYER_BAXIA+'test_wuqu_two_shenwei_keep_rage_and_lose_single_target_bonus',
   PLAYER_BAXIA+'test_wuqu_shenwei_with_npc_keeps_rage']),
 'knack.60503': ('partial_offline_npc_and_player_damage_verified_client_motion_open',
  [DESCRIPTION+'ConglongDescriptionTests.test_current_real_knack_scalar_overlay_damage_factors',
   PLAYER_BAXIA+'test_qisha_player_uses_player_damage']),
 'knack.60504': ('offline_player_reward_and_npc_player_count_verified',
  [PUBLIC+'test_actual_front_areas_two_targets_pojun1point1_and_only_first_longzhu',
   PLAYER_BAXIA+'test_pojun_two_players_and_npc_restore50_once',
   PLAYER_BAXIA+'test_pojun_one_player_and_npc_get_no_reward']),
 'knack.60702': ('offline_entry_path_verified',
  [DESCRIPTION+'ConglongDescriptionTests.test_current_real_knack_scalar_overlay_damage_factors']),
 'knack.60703': ('offline_entry_path_verified',
  [DESCRIPTION+'ConglongDescriptionTests.test_current_real_knack_scalar_overlay_damage_factors']),
 'knack.60903': ('offline_entry_path_verified',
  [DESCRIPTION+'ConglongDescriptionTests.test_tiger_actual_total_attack_flat10percent_and_short_does_not_inherit_it',
   DESCRIPTION+'ConglongDescriptionTests.test_actual_long_blades_build20_then_short_giant_consumes_and_replants']),
 'knack.60903_shared': ('offline_entry_path_verified',
  [DESCRIPTION+'ConglongDescriptionTests.test_xuan_stab_shares_tiger_qisha_and_han_has_no_second_stab',
   DESCRIPTION+'ConglongDescriptionTests.test_actual_long_blades_build20_then_short_giant_consumes_and_replants']),
 'knack.60904': ('partial_offline_two_npc_targets_cd_reduction_verified',
  [PUBLIC+'test_actual_front_areas_two_targets_pojun1point1_and_only_first_longzhu']),
 'knack.61102': ('offline_entry_path_verified',
  ['static.skill_semantics.test_conglong_61102_description.Conglong61102DescriptionTests.test_original_cd_and_runtime_overlay_apply_minus3000_once',
   'static.skill_semantics.test_conglong_61102_description.Conglong61102DescriptionTests.test_wuqu_does_not_add_single_or_multiple_target_damage']),

 'knack.61104': ('offline_player_reward_and_cooldown_verified',
  [PUBLIC+'test_pulao_retains_original_selected600_circle_at2500_and_front',
   PLAYER_PULAO+'test_pulao_two_enemy_players_restore50_and_reduce20_once',
   PLAYER_PULAO+'test_pulao_second_player_commit_expires_without_reward']),
 'knack.61202': ('partial_offline_public_cooldown_deadline_and_wire_verified',
  [PUBLIC+'test_feihong_wuqu_commits_67second_deadline_and_wire_once_after_store_retry']),
 'knack.61203': ('offline_team_and_nonplayer_damage_quote_verified_pvp_bonus_removed',
  [TEAM_TEST+'test_qisha_twenty_seconds_do_not_grant_wuchen_immunity_and_no_pvp_source',
   TEAM_TEST+'test_teammate_qisha_actual_npc_quote_is1point2_and_survives_attacking',
   TEAM_TEST+'test_teammate_qisha_does_not_amplify_a_real_player_combat_quote']),
 'knack.61204': ('offline_team_consumer_verified',
  [TEAM_TEST+'test_real_other_career_ward_and_successful_skill_exits_without_reentry']),
}

def verify_hualong_run(report,required_tests):
 """消费实际运行报告；玩家索引汇总5项，混合报告包含第6项，可多跑。

 两份报告均须带本schema、run_id/command、executed_test_ids/tests_run、
 successful/failures/errors/skipped/output、fixture_only、
 real_character_store_access='not_accessed'及source_stable/source_hashes_before/after。
 source快照覆盖HUALONG_SOURCE_PATHS和全部实际执行测试模块；不读取角色存档。
 """
 assert report['schema']==HUALONG_REVALIDATION_SCHEMA
 assert report['run_id']and report['command']
 tests=report['executed_test_ids']
 assert set(required_tests)<=set(tests)
 assert report['tests_run']==len(tests)==len(set(tests))
 assert report['successful']and not report['failures']and not report['errors']and not report['skipped']
 assert report['output'].strip()
 assert report['fixture_only']is True and report['real_character_store_access']=='not_accessed'
 assert report['source_stable']and report['source_hashes_before']==report['source_hashes_after']
 sources=report['source_hashes_after']
 required_sources=set(HUALONG_SOURCE_PATHS)|{test.rsplit('.',2)[0].replace('.','/')+'.py'for test in tests}
 assert required_sources<=set(sources)
 for path,digest in sources.items():
  assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==digest,path


def build(*,player_evidence_path=HUALONG_PLAYER_EVIDENCE,mixed_report_path=HUALONG_QISHA_MIXED_REPORT):
 player_evidence_path=(ROOT/player_evidence_path).resolve().relative_to(ROOT).as_posix()
 mixed_report_path=(ROOT/mixed_report_path).resolve().relative_to(ROOT).as_posix()
 inv=json.loads((ROOT/'static/skill_semantics/career_contract_inventory.json').read_text('utf8'))
 c=next(x for x in inv['careers']if x['career_id']==10)
 contract=json.loads((ROOT/CONTRACT).read_text('utf8'))
 pulao_plan=json.loads((ROOT/PULAO_VALIDATION_PLAN).read_bytes())
 assert module(10) is g and set(g.OPTIONAL_ROOTS)<=set(g.ROOTS)
 validation=contract['validation']
 assert contract['career']==10 and validation['passed']and validation['source_stable']
 assert contract['fixture_only']is True and contract['real_character_store_access']=='not_accessed'
 assert not validation['failures']and not validation['errors']and not validation['skipped']
 assert validation['tests']==len(validation['unique_test_ids'])==len(set(validation['unique_test_ids']))
 assert validation['output'].strip()
 assert contract['source_before']==contract['source_after']and not contract['source_changes']
 for path,digest in contract['source_after'].items():
  assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==digest,path
 required_contract_tests={test for name in('baxia.area','pulao.area','knack.60502','knack.60503','knack.60504','knack.61102','knack.61104','knack.60704','knack.61203')for test in SCOPED_TESTS[name][1]}
 required_contract_tests.update(pulao_plan['test_ids'])
 assert required_contract_tests<=set(validation['unique_test_ids'])
 player_evidence=json.loads((ROOT/player_evidence_path).read_text('utf8'))
 hualong_tests={test for name in('hualong.qisha','hualong.pojun')for test in SCOPED_TESTS[name][1]}
 verify_hualong_run(player_evidence,hualong_tests-{HUALONG_QISHA_MIXED_TEST})
 assert player_evidence['status']=='player_path_and_store_retry_verified'
 assert player_evidence['production_path']['test']==HUALONG_PLAYER_TEST
 assert player_evidence['production_path']['result']==dict(tests=1,failures=0,errors=0)
 assert player_evidence['store_failure_retry']['test']==HUALONG_PLAYER_TEST
 assert player_evidence['store_failure_retry']['result']=='PASS'
 qisha_evidence=player_evidence['qisha_player_exclusion']
 assert qisha_evidence['test']==HUALONG_QISHA_PLAYER_TEST and qisha_evidence['result']=='PASS'
 for path,digest in qisha_evidence['source_stability'].items():
  assert player_evidence['source_hashes_after'][path]==digest,path
 mixed_evidence=player_evidence['qisha_mixed_area']
 assert mixed_evidence['test']==HUALONG_QISHA_MIXED_TEST and mixed_evidence['result']=='PASS'
 assert mixed_evidence['report']==mixed_report_path
 mixed_report=json.loads((ROOT/mixed_report_path).read_text('utf8'))
 verify_hualong_run(mixed_report,{HUALONG_QISHA_MIXED_TEST})
 assert mixed_report['test_id']==HUALONG_QISHA_MIXED_TEST
 assert mixed_report['source_hashes_after']==mixed_evidence['source_stability']
 root_audit={x['skill_id']:x for x in contract['roots']}
 form_audit={x['knack_id']:x for x in contract['knacks']}
 assert set(root_audit)=={x['root_skill_id'] for x in c['skills']}
 assert set(form_audit)=={x['knack_id'] for x in c['all_knack_options']}
 lua=json.loads((ROOT/'static/skills/description_lua_audit.json').read_text('utf8'))['rows']
 optional=[{k:x.get(k)for k in('id','name','detailed','simple')}for x in lua if x.get('id')in g.OPTIONAL_ROOTS]
 paths=['native_conglong_mechanics.py','native_career_mechanic_state.py','native_entry_skills.py',
  'native_career_mechanic_dispatch.py','native_career_cast_bridge.py','native_career_phase_bridge.py',
  'native_conglong_fusion.py','native_conglong_team_source.py','native_conglong_description_source.py',CONTRACT,PULAO_VALIDATION_PLAN,
  'static/skill_semantics/test_conglong_description_contract.py','static/skill_semantics/test_conglong_fusion_contract.py',
  'static/skill_semantics/test_player_combat_conglong_taotie.py','static/skill_semantics/test_conglong_team_source.py',
  'static/skill_semantics/test_player_combat_conglong_baxia.py','native_player_combat_zhenwu_area.py','native_player_combat_receiver.py',
  'native_knack_semantics.py','native_career_enhancements.py','static/knack/deco_groups.json',
  'static/skill_semantics/career_contract_inventory.json','static/skills/description_lua_audit.json',
  'static/skill_semantics/knack_tail_material.json','native_dungeon_damage.py',
  'static/skill_semantics/test_conglong_wuchen_description.py',
  'static/skill_semantics/test_conglong_61102_description.py',
  'static/skill_semantics/conglong_xuan_qisha_original.json','static/skill_semantics/test_conglong_mechanics.py',
  'static/skill_semantics/test_conglong_pulao_qisha_longtip_20261126.py',player_evidence_path,
  'native_player_combat_conglong_hualong.py','native_player_combat_phase.py',
  'native_player_combat_transfer.py','static/skill_semantics/test_player_combat_conglong_hualong.py',
  'static/skill_semantics/build_conglong_feature_matrix.py',mixed_report_path,
  'static/skill_semantics/test_player_combat_conglong_mixed_area.py']
 for source in player_evidence['implementation_sources']:
  assert player_evidence['source_hashes_after'][source['path']]==source['sha256'],source['path']
 stamps={p:dict(bytes=len((ROOT/p).read_bytes()),sha256=hashlib.sha256((ROOT/p).read_bytes()).hexdigest())for p in paths}
 fs=g.feature_matrix()
 assert set(SCOPED_TESTS)<={x['feature'] for x in fs}
 for x in fs:
  name=x['feature']
  x['test']='ConglongTests.test_feature_'+name.replace('.','_') if x['owner']=='new' else None
  x['status']='client_low_air_acceptance_open' if name.endswith('.air') else 'current_contract_recorded_effect_coverage_open'
  x['integration_tests']=[]
  if name in SCOPED_TESTS:
   status,tests=SCOPED_TESTS[name]
   x.update(status=status,runtime_verified=not status.startswith('partial_'),integration_tests=tests)
  if name=='knack.61103':
   x.update(status='partial_pulao_control_open',runtime_verified=False,
    integration_tests=pulao_plan['test_ids'])
  if name.startswith('hualong.'):x['local_policy']=FUSION_POLICY
  if name.endswith('.longzhu'):x['description']=x['description'].replace('真资格','当前珑铸')
 roots=[{k:x[k] for k in ('root_skill_id','name','symbol','description_original','description_source','is_runtime_learned_root')}
        for x in c['skills']]
 forms=[dict(x) for x in c['all_knack_options']]
 tails=json.loads((ROOT/'static/skill_semantics/knack_tail_material.json').read_bytes())['rows']
 for row in forms:
  original=tails[str(row['decorator_group_id'])]
  long_tip=original['tail']['tips']
  row['legacy_short_description']=row['description_original']
  row['description_original']=long_tip
  row['description_source']=dict(path='static/skill_semantics/knack_tail_material.json',
   physical_decorator_id=row['decorator_group_id'],field='tail.tips',sources=original['sources'])
 for row in roots+forms:
  evidence=root_audit[row['root_skill_id']] if 'root_skill_id' in row else form_audit[row['knack_id']]
  row['audit_state']=evidence['audit_state']
  row['current_contract_record']=evidence['actual']
 return dict(schema='conglong-full-description-feature-matrix-v1',career=10,name=c['name'],
  status='partial_offline_description_verified_with_open_boundaries',principal_root_count=len(roots),
  description_contract=dict(path=CONTRACT,date=contract['date'],sha256=stamps[CONTRACT]['sha256']),
  pulao_qisha_validation_plan=dict(path=PULAO_VALIDATION_PLAN,status=pulao_plan['status'],
   test_ids=pulao_plan['test_ids'],unresolved_contracts=g.POLICY_VALUES['pulao_qisha_unresolved_original']),
  additional_original_roots=optional,additional_roots_enabled_without_learning=False,
  current_form_count=len(forms),feature_count=len(fs),new_feature_count=sum(x['owner']=='new' for x in fs),
  features_without_linked_integration_test_count=sum(not x['integration_tests'] for x in fs),
  runtime_verified_feature_count=sum(x['runtime_verified'] for x in fs),
  no_game_operations=True,no_real_store=True,features=fs,forms=forms,roots=roots,
  original_literals=dict(kirin_per_phase_longmang=3,kirin_total=15,basic_total_longmang=10,
   basic_third_hit_wolf_reset=True,han_wuchen_seconds=1.5,xuan_hp_threshold_percent=20,
   xuan_extra_damage_percent=100,xuan_elite_longmang=50,xuan_combo_total_longmang=10,
   xuan_longzhu_feihong_cd_ms=-2000,baxia_longzhu_range_cm=100,tiger_longzhu_total_attack_factor=.1,
   taotie_first_longzhu_range_cm=100,taotie_pojun_multiplayer_per_stage_longmang=25,wolf_base_longmang=5,wolf_longzhu_extra=5,
   feihong_fast_seconds=8,guard_counter_range_cm=1000,guard_per_received_hit_longmang=10,guard_gain_cap=30,
   wolf_wuqu_determination_multiplier=1.2,wolf_pojun_han_cd_reduction_cap_ms=5000,
   baxia_wuqu_single_multiplier=1.3,baxia_wuqu_single_shenwei_rage_percent=10,baxia_qisha_nonplayer_multiplier=2,
   baxia_pojun_multiple_players_longmang=50,pulao_pojun_multiple_players_longmang=50,pulao_pojun_multiple_players_cd_reduction_ms=20000,
   taotie_wuqu_single_multiplier=1.2,taotie_qisha_nonplayer_multiplier=1.5,
   tiger_qisha_longwei_threshold=20,tiger_qisha_short_stab_determination=0,
   tiger_pojun_cd_reduction_cap_ms=4000,pulao_wuqu_cd_reduction_ms=3000,
   pulao_qisha_resource_cost=100,pulao_qisha_nonplayer_multiplier=4.,pulao_qisha_player_damage_allowed=False,
   feihong_wuqu_cd_reduction_ms=3000,
   feihong_qisha_aura_seconds=20,feihong_qisha_nonplayer_multiplier=1.2,feihong_pojun_aura_seconds=8,
   hualong_per_real_knife_longmang=1),
  local_policy=g.POLICY_VALUES,sources=stamps,
  player_path_evidence=dict(path=player_evidence_path,status=player_evidence['status'],
   run_id=player_evidence['run_id'],executed_test_ids=player_evidence['executed_test_ids'],tests_run=player_evidence['tests_run'],
   test=HUALONG_PLAYER_TEST,store_failure_retry='verified',live_validated=False,
   qisha_player_exclusion_test=HUALONG_QISHA_PLAYER_TEST,
   qisha_mixed_area_test=HUALONG_QISHA_MIXED_TEST,qisha_mixed_area_report=mixed_report_path,
   qisha_mixed_area_run_id=mixed_report['run_id'],fixture_only=True,real_character_store_access='not_accessed',
   remaining_boundaries=player_evidence['remaining_boundaries']),
  actions=['revoke_owned_effects','attack_shape','control','targeting_lease','stat_lease',
   'revoke_effect_lease','entry_branch','cleanse','movement','control_area','team_aura',
   'counter_attack','cooldown'],
  modifiers=['allow_low_airborne','cast_time_multiplier','allow_while_suppressed',
   'range_add_cm','disable_native_root_motion','damage_multiplier','force_crit',
   'damage_flat_add','determination_multiplier','incoming_damage_multiplier',
   'immune_control','untargetable','force_block'],
  exact_source_findings=[
   '11128001 profile label伪装,retained Lua label飞鸿踏雪;identical core description/ID.61202/03/04 target11128001 so no name guess.',
   '61102/11111024裂蒲牢武曲按原field64/type0/tail.cd_length=-3000减少调息一次，68000→65000；旧短文案单体+30%已移除，独立瞬击1.5倍保持。',
   '61103/11111023绑定裂蒲牢11121001。按长提示，重击总扣100龙芒，仅对非玩家造成4倍伤害，裂蒲牢调息由68秒减为48秒。玄武天绝短刀替换行11118501自身调息8秒。原控制回调待核。',
   '封狼all3 decorators target11126007 absent captured rootclosure/current rows. The LOCAL mapping targets learned11126001; this is not original closure proof.',
   '11119101/11124101/11124201/11126007 absent current captured rows. Short/second actions use explicitLOCAL source-root baseline;never invent nativechild rows or C2S permission.',
   '11132001/11132005 require the corresponding actual fusion selection and replace the learned source root; child stages are not independently learned.',
   'No nativeLongwei/Wuchen/MoWu BuffID or original control animation is synthesized. Server effects do not establish client playback.'],
  required_integration=[
   'Quote ondetached namespace/powers;one existingauthority Store commit before install/packets/movement. Keep all God/Shenbing progress/effects andothernamespace untouched.',
   'Emit cast events per actuallyaccepted source phase. Kirin3per originalfive acceptedphase;XuanLOCAL[2,2,3,3]per originalfour;do not pay15/10 onrootwhile laterphases mightinterrupt. Basicgain onlytruehit perphase once acrosswholeAOE,LOCAL[3,3,4].',
   '普通瞬击沿LOCAL30龙芒/1.5倍，仅适用于霸下、镇饕餮及未选61103的裂蒲牢；paid_costs9只抵扣同次原费用。61103另按总100龙芒重击，保留原前后摇，实际阶段付款凭据使慢DEFAULT仍仅对非玩家乘4；不叠普通瞬击，玩家/未知分类禁伤。',
   '镇饕餮第二斩与虎翼二段长刀刺击使用3秒内原目标与代次的再次施放资格。玄武七杀为独立短刀刺击。封狼斩七杀实际命中非玩家时另加5龙芒，同次施放多目标只加一次。',
   'Longwei sourceactor/scope/targetgeneration20s finite ledger. Only actualtrusted weapon_role long_blade increments;HualongQ originaleveryknife alsoincrements existingmark. No mark=no speculative stacks. At20 onlyactualshorttruehit consumes20/replantsLOCAL1;before_damage onlyquotes5x(noearlyspend).',
   'Knacksingle/many/player/NPC/superarmor facts must beactualwhole strikecounts;unknown never single/NPC/player. PojunCDcap delta is peracceptedcast,not pertarget duplicate.',
   'GUARD incoming requires actualenemy attacker(notself),attack andtrustedfrontalgeometry oractualnativeblocksuccess. force_block+zero damage cancreate committedcounterwindow;onlythen allowsecond within10m.10per actualhit/capped30 perguard.',
   '无尘基础技能与七杀替换态分开：未选七杀时才获得8秒无尘/加速/快回；七杀时应用20秒非玩家伤害+20%自身及团队陌雾，攻击玩家不加成。',
   'Passiveregeneration LOCAL1/s,fastLOCAL10/s for8s no accumulatedbacklog. Existing_effects conglong_phase_resource/wolf_resource/blood_execute/blood_elite/passive_resource/feihong_resource/mowu_qisha onlywhen actualexisting owner receipt suppresses sameeffect.',
   'force_crit=1 must bypass legacy0.8cap;counter fallback TIGER coefficient doesnotchange source_rootGUARD for God/triggers/cooldowns. no recursivecounter or doublefee.',
   'Native motion/control visual mapping staysowner: movement native_motion_if_available + no_second_displacement preventsaddingLOCALrush onalreadycommittednativepath. Same-scope/terrain/generation revalidate. Serveractionlock isnot nativeanimation proof.',
   'Hualong requires the verified fusion choice. Qisha explicit-player rejection and the recorded real Coordinator duel/World mixed area are verified: two original-definition fixture NPCs each receive eight blades while the nearby duel player receives none. Client targeting/input, original server callbacks and other modes remain open. Pojun actual-player count is verified only in the recorded two-player public-war path.'],
  remaining_gaps=contract['remaining']+[
   '61103的原控制回调仍待核。48秒调息的回包与再次施放边界见test_real_default_100_longmang_npc_fourfold_without_instant_stack。',
   '化龙千斩·七杀已验证真人明确选中拒绝，以及真实双Coordinator切磋/World混合范围：两只使用原定义的夹具NPC各受八刀、近处真人不受伤、每刀回芒一次；该证据不证明客户端选敌/输入、原服回调或其他模式。破军按实际玩家命中数增伤仅在已记录公共帮战真人路径验证，其他模式和原服数值未验。',
   '原始化龙千斩多斩回调未恢复；现行采用明确标注的离线8刀规则。',
   'Currentversion nativecontrol down/launch/blockstance pose/short-knifechild mapping unproved;do not report animationpass fromservercontrol intents.',
   '七杀明确按长提示替换无尘为20秒陌雾：自身及队友对非玩家伤害+20%，不保留8秒自身免攻击/加速/快回；队友范围与陌雾数值仍沿明确LOCAL同层3000cm。',
   'Numericmissingcost/gain split/heal/XP/shortdamage/longweigiant/retreatdistance/guardduration/regen rates/moretarget formulaareLOCALpolicy;literaldata takesprioritywhen ownerrecoversit.',
   'PurchaseStore HP/MP schema doesnotpersistresource9. TempStore testvalidatesHPdiskfailure;common authority mustcommitnativeCustom0 withotherresources.',
   ])

if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--hualong-player-evidence',default=HUALONG_PLAYER_EVIDENCE)
 parser.add_argument('--hualong-mixed-report',default=HUALONG_QISHA_MIXED_REPORT)
 args=parser.parse_args()
 data=build(player_evidence_path=args.hualong_player_evidence,mixed_report_path=args.hualong_mixed_report)
 (ROOT/'static/skill_semantics/conglong_full_feature_matrix.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n','utf8')
 print(json.dumps({k:data[k]for k in('principal_root_count','current_form_count','feature_count','runtime_verified_feature_count','status')},ensure_ascii=False))
