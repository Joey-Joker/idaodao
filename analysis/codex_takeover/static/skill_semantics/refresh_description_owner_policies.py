"""Refresh concrete LOCAL/source boundaries;no client or character writer."""
from pathlib import Path
import hashlib,importlib,json,sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
PATH=Path(__file__).with_name('description_local_policy_current.json')

def refresh():
 data=json.loads(PATH.read_bytes())
 for name,row in data['careers'].items():
  module=importlib.import_module(name)
  row['rules']={key:getattr(module,key)for key in row['rules']}
  row['source_sha256']=hashlib.sha256((ROOT/(name+'.py')).read_bytes()).hexdigest()
 def record(module,evidence,**rules):
  paths=[module+'.py',*evidence]
  return dict(source_sha256=hashlib.sha256((ROOT/paths[0]).read_bytes()).hexdigest(),
   evidence={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest()for p in evidence},rules=rules)
 latest=data.setdefault('latest_owner_evidence',{})
 from native_career_drinking_owner import LOCAL_REWARDS
 latest['native_career_drinking_owner']=record('native_career_drinking_owner',[
  'static/skill_semantics/test_zhenwu_drinking_finisher_contract.py'],human_approved=True,
  zhenwu_daosheng_root=18105001,elite_finisher_independent_of_low_hp_gate=True,
  hp_percent=LOCAL_REWARDS[0][0],xp=LOCAL_REWARDS[0][1],
  low_hp_gate_retained_for_critical_damage_and_wuji=True,
  positive_actual_kill_and_target_lifetime_required=True,same_store_receipt=True,native_client_verified=False)
 from native_career_sister_image import POLICY as SISTER_IMAGE_POLICY
 latest['native_career_sister_image']=record('native_career_sister_image',[
  'native_career_sister_combat.py','native_career_friendly_damage.py','native_xueyi_sister_command.py'],
  policy=SISTER_IMAGE_POLICY,human_approved=True,command_roots=[11141037,11141045],actual_sister_caster=True,
  quote_requires_current_entity_and_remote_image=True,shadow_after_receiver_ack=True,
  inverse_ground_and_actual_f_delivery=True,mirror_facing_from_published_subject_LOCAL=True,
  late_committed_hit_survives_sister_death_without_revive=True,native_teleport_animation_verified=False,
  normal_coattack_owner='native_career_sister_image_coattack',autonomous_owner='native_xueyi_autonomous_image',native_client_verified=False)
 from native_career_sister_image_coattack import POLICY as SISTER_COATTACK_POLICY
 latest['native_career_sister_image_coattack']=record('native_career_sister_image_coattack',[
  'native_career_sister_combat.py','native_career_image_transfer.py','native_career_image_area.py',
  'static/skill_semantics/test_career_sister_image_coattack.py'],
  policy=SISTER_COATTACK_POLICY,human_approved=True,normal_roots=[11141018,11141026],jingang_excluded=True,
  fusion_guard_root=11141032,independent_sister_guard_radius_cm=500,
  actual_sister_caster=True,shared_paid_phase_and_rng=True,source_owned_hp_store=True,
  committed_ack_only_shadow_and_healing=True,cancelled_phase_cannot_publish_uncommitted_hit=True,
  already_committed_child_ack_retained_on_owner_death=True,
  own_image_and_sister_same_career_available=False,autonomous_owner='native_xueyi_autonomous_image',native_client_verified=False)
 from native_xueyi_autonomous_image import POLICY as AUTONOMOUS_IMAGE_POLICY
 latest['native_xueyi_autonomous_image']=record('native_xueyi_autonomous_image',[
  'native_xueyi_autonomous.py','native_career_tick_owner.py','native_career_action_owner.py',
  'native_career_sister_profile.py','native_xueyi_mechanics.py',
  'static/skill_semantics/test_xueyi_autonomous_image.py',
  'static/skill_semantics/xueyi_autonomous_image_regression_20261116.json'],
  policy=AUTONOMOUS_IMAGE_POLICY,human_approved=True,autonomous_weiman_and_wing_remote_images=True,
  actual_sister_caster=True,source_tick_cycle_rng_and_outbox_same_store=True,
  receiver_owned_subject_hp=True,committed_ack_survives_precommit_one_second_deadline=True,
  local_and_remote_reward_once_per_source_key=True,
  profile_change_revokes_uncommitted_requests=True,profile_change_committed_ack_feedback_only=True,
  old_sister_ack_grants_owner_shadow_but_not_new_sister_healing_or_threshold=True,
  native_client_verified=False)
 from native_career_image_self_area import POLICY as OWN_IMAGE_POLICY
 latest['native_career_image_self_area']=record('native_career_image_self_area',[
  'native_career_image_owner.py','native_career_image_damage.py','native_career_image_area.py'],
  policy=OWN_IMAGE_POLICY,human_approved=True,own_actual_delivery_required=True,source_shared_hp_same_store=True,
  original_npc_then_mirror_order=True,reflects_dingli_or_control=False,original_decoder_verified=True,
  single_death_reward_and_public_respawn=True,native_client_verified=False)
 from native_career_image_area import POLICY as IMAGE_AREA_POLICY
 latest['native_career_image_area']=record('native_career_image_area',[
  'native_career_image_transfer.py','native_career_target_registry.py','native_career_area_owner.py'],
  policy=IMAGE_AREA_POLICY,human_approved=True,local_hp_and_remote_request_same_store=True,
  impact_hit_count_from_original_rng=True,remote_fixed_defended_damage=True,
  selected_remote_mirror_plus_local_npcs=True,unselected_multiple_remote_images=True,
  actual_delivery_required_at_cast=True,original_c2s_target_preserved=True,native_client_verified=False)
 from native_career_image_periodic import POLICY as IMAGE_PERIODIC_POLICY
 latest['native_career_image_periodic']=record('native_career_image_periodic',[
  'native_career_periodic_owner.py','native_career_image_transfer.py','native_career_action_owner.py'],
  policy=IMAGE_PERIODIC_POLICY,human_approved=True,primary_source_requires_receiver_committed_ack=True,
  original_interval_seconds=1,source_damage_fraction=.1,second_defense_crit_rng=False,
  source_owned_hp_store=True,periodic_tick_receipt_required=True,
  gaibang_target_drunk_producer='native_gaibang_jianghu LOCAL committed spray lease',native_client_verified=False)
 from native_career_image_followup import POLICY as IMAGE_FOLLOWUP_POLICY
 latest['native_career_image_followup']=record('native_career_image_followup',[
  'native_career_additional_owner.py','native_tangmen_followups.py','native_career_action_owner.py',
  'native_career_image_periodic.py','native_career_image_transfer.py',
  'static/skill_semantics/test_career_image_followup.py',
  'static/skill_semantics/test_tangmen_image_followup.py',
  'static/skill_semantics/career_image_followup_20261116/README.md'],
  policy=IMAGE_FOLLOWUP_POLICY,human_approved=True,
  gaibang_full_technique_original_leaf=13102501,gaibang_multiplier=.5,
  tangmen_original_coattack_roots=[14101001,14103001,14114001,14119001],
  primary_receiver_store_and_original_source_required=True,
  missed_tangmen_primary_allows_independent_puppet_hit=True,
  fixed_defended_result_receiver_hp_rebase=True,second_receiver_rng_or_dingli=False,
  local_area_followups_keep_original_owner=True,
  baoyu_coattack_positive_ack_jiqiao=5,changed_profile_old_reward=False,
  expired_committed_primary_settles_without_new_followup=True,
  feedback_after_attacker_ack_store=True,native_client_verified=False)
 from native_gaibang_jianghu import DRUNK_FEATURE,DRUNK_POLICY
 latest['native_gaibang_jianghu']=record('native_gaibang_jianghu',[
  'native_gaibang_mechanics.py','native_career_mechanic_facts.py',
  'static/skill_semantics/test_gaibang_drunk_source_boundary.py',
  'static/skill_semantics/test_gaibang_drunk_history.py','static/skill_semantics/test_gaibang_drunk_world.py',
  'static/skill_semantics/gaibang_target_drunk_20261116/result.json'],
  human_approved=True,policy=DRUNK_POLICY,feature=DRUNK_FEATURE,
  source='actual paid Jianghu second-input spray utility contact',normal_seconds=3,pojun_seconds=20,
  shared_original_hit_reduction_lease=True,per_target_generation_scope=True,
  same_store_required=True,expired_dead_respawned_target_not_inherited=True,
  nusao_pojun_burn_actual_hp_ticks=3,nusao_pojun_burn_local_damage_fraction=.1,
  original_enemy_buff_or_server_callback_recovered=False,native_client_verified=False)
 from native_career_image_transfer import POLICY as IMAGE_TRANSFER_POLICY
 latest['native_career_image_transfer']=record('native_career_image_transfer',[
  'native_career_image_remote.py','native_career_image_team.py','native_raid_team.py'],
  policy=IMAGE_TRANSFER_POLICY,human_approved=True,original_primary_coefficient=True,
  source_owned_hp_store=True,recipient_owned_hit_effects=True,committed_receipt_survives_team_leave=True,
  receipt_lifetime_after_image_seconds=5,reflects_dingli_or_control=False,
  selected_image_with_local_area_targets=True,unselected_multiple_remote_images=True,
  independent_receipts=True,native_client_verified=False)
 from native_wanxiang_fusion import POLICY,LOCAL_RULES
 latest['native_wanxiang_fusion']=record('native_wanxiang_fusion',[],human_approved=True,
  partial_roots=[11163001,11163101],combat_cooldowns_ms=[60000,60000],healing_cooldown_ms=40000,
  qiankun_seconds=25,combat_wenmo_per_second=2,healing_wenmo_per_second=1,initial_wenmo=50,
  fuxin_maximum_bonus=.2,enhanced_low_hp_bonus=.5,guan_qisha_range_cm=1300,guan_qisha_cd_ms=15000,
  policy=POLICY,**LOCAL_RULES,hostile_player_path_available=False,native_client_verified=False)
 from native_changsheng_fusion import POLICY,LOCAL_RULES
 latest['native_changsheng_fusion']=record('native_changsheng_fusion',[],human_approved=True,
  implemented_roots=[11150405,11150411],original_cooldowns_ms=[18000,18000],qisha_nonplayer_multiplier=2.7,
  nonstance_fengyi_per_positive_phase=1,original_fengling_range_add=[500,600],original_fengling_width_add=[200,400],
  policy=POLICY,**LOCAL_RULES,fusion_puppet_offline_implemented=True,hostile_player_path_available=False,native_client_verified=False)
 from native_changsheng_fusion_puppet import POLICY
 latest['native_changsheng_fusion_puppet']=record('native_changsheng_fusion_puppet',['native_changsheng_shadow_owner.py'],
  policy=POLICY,human_approved=True,configs=[66,70,74],numeric_source_kind='puppet',native_client_verified=False,
  actual_ground_store_sendall_required=True,original_server_puppet_replace_recovered=False)
 from native_xueyi_autonomous import POLICY,LOCAL_RULES,WING_RULES
 latest['native_xueyi_autonomous']=record('native_xueyi_autonomous',[
  'static/skill_semantics/xueyi_sister_ai_1167602657.xml'],human_approved=True,
  policy=POLICY,**LOCAL_RULES,wing_rules=WING_RULES,true_sister_caster=True,owner_hidden_skill_granted=False,
  native_client_verified=False,hostile_player_path_available=False)
 from native_xueyi_fusion import POLICY,LOCAL_RULES
 latest['native_xueyi_fusion']=record('native_xueyi_fusion',[
  'static/skill_semantics/xueyi_fusion_ai_links_20261108.json'],human_approved=True,
  partial_roots=[11144068,11144070],qisha_nonplayer_multiplier=2.8,qisha_rest_seconds=0,pojun_rest_seconds=30,
  pojun_area_damage_multiplier=.5,huameng_root=11141032,
  policy=POLICY,**LOCAL_RULES,autonomous_weiman_offline_implemented=True,original_AI_restored=False,wing_offline_implemented=True,wing_original_identity_verified=False,
  hostile_player_path_available=False,native_client_verified=False)
 from native_conglong_fusion import POLICY,LOCAL_RULES
 latest['native_conglong_fusion']=record('native_conglong_fusion',[],human_approved=True,
  implemented_roots=[11132001,11132005],original_cooldowns_ms=[20000,20000],
  qisha_body=11132003,pojun_body=11132007,body_geometry_width=700,body_geometry_height=300,body_geometry_offset=-50,
  policy=POLICY,**LOCAL_RULES,hostile_player_path_available=False,native_client_verified=False)
 from native_yihua_fusion import POLICY,LOCAL_RULES
 latest['native_yihua_fusion']=record('native_yihua_fusion',[
  'native_yihua_team_source.py','native_career_image_owner.py','native_career_prepare_visual.py'],
  human_approved=True,partial_roots=[20013011],unimplemented_player_root=20013016,
  original_cooldowns_ms=[60000,90000],conflicting_original_total_seconds=26,
  policy=POLICY,**LOCAL_RULES,teammate_mirror_damage_available=False,
  hostile_player_path_available=False,native_client_verified=False)
 from native_shendao_fusion import POLICY,LOCAL_RULES
 latest['native_shendao_fusion']=record('native_shendao_fusion',[],human_approved=True,
  implemented_roots=[19300001,19030510],original_cooldowns_ms=[60000,90000],qisha_daoyi=20,
  qisha_armor_seconds=3.5,team_crit_damage_add=.1,qisha_nonplayer_multiplier=1.2,
  policy=POLICY,**LOCAL_RULES,hostile_player_path_available=False,native_client_verified=False)
 from native_tianxiang_fusion import POLICY,LOCAL_RULES
 latest['native_tianxiang_fusion']=record('native_tianxiang_fusion',['native_tianxiang_follow_motion.py'],
  human_approved=True,implemented_roots=[12121201,12121204],original_cast_range_cm=1800,
  original_cooldowns_ms=[0,0],xiang_per_second=2,pojun_followed_player_multiplier=1.05,
  policy=POLICY,**LOCAL_RULES,hostile_player_path_available=False,native_client_verified=False)
 from native_shaolin_fusion import POLICY,LOCAL_RULES
 latest['native_shaolin_fusion']=record('native_shaolin_fusion',[],human_approved=True,
  implemented_roots=[11001810,11001820],original_cooldowns_ms=[12000,25000],
  ash_cooldown_reduction_ms=11000,resonance_maximum_per_second=1,numeric_leaf=11006201,
  policy=POLICY,**LOCAL_RULES,original_mingwang_identity_verified=False,
  hostile_player_path_available=False,native_client_verified=False)
 from native_wudu_fusion import POLICY,LOCAL_RULES
 latest['native_wudu_fusion']=record('native_wudu_fusion',[],human_approved=True,
  implemented_root=17150001,unimplemented_player_root=17150011,original_cooldowns_ms=[55000,75000],
  enhancement_seconds=15,maximum_stacks=10,stealth_seconds=5,nonplayer_damage_multiplier=1.25,
  shadow_source='one hit sum original17100101/02/03 flat,factor,gongli;original first type/param retained',
  policy=POLICY,**LOCAL_RULES,hostile_player_path_available=False,native_client_verified=False)
 from native_tangmen_fusion import POLICY,LOCAL_RULES
 latest['native_tangmen_fusion']=record('native_tangmen_fusion',[],
  human_approved=True,roots=[14405006,14405009],original_cooldowns_ms=[15000,10000],
  qisha_first_source=14405006,pojun_source=14113001,qisha_superarmor_multiplier=1.44,
  qisha_single_multiplier=2,qisha_star_next_multiplier=2,qisha_star_seconds=10,qisha_periodic_multiplier=3,
  pojun_superarmor_multiplier=1.44,pojun_second_ruyan_seconds_per_actual_hit=2,
  policy=POLICY,**LOCAL_RULES,source_validation='actual puppet socket/terrain/source revision at each original Store',
  original_callbacks_recovered=False,hostile_player_path_available=False,native_client_verified=False)
 from native_gaibang_fusion import POLICY,LOCAL_RULES
 latest['native_gaibang_fusion']=record('native_gaibang_fusion',[],
  human_approved=True,roots=[13130001,13130003],original_cooldowns_ms=[30000,37000],
  hit_force=100,qisha_nonplayer_multiplier=4,qisha_full_force_multiplier=12,
  benlei_cd_ms=[-500,-500,-1000],pojun_uncontrolled_cd_ms=-15000,
  controlled_source='Actual offline NPC HitControl and same-career original Other(Category1/4) consumer;control timing is LOCAL,original server callbacks unresolved',
  policy=POLICY,**LOCAL_RULES,hostile_player_path_available=False,native_client_verified=False)
 from native_shenwei_fusion import POLICY,LOCAL_RULES
 latest['native_shenwei_fusion']=record('native_shenwei_fusion',[],
  human_approved=True,roots=[15322441,15322450],original_cooldowns_ms=[60000,90000],
  qisha_seconds=40,qisha_nonplayer_damage_multiplier=1.2,qisha_incoming_multiplier=.9,
  second_once=True,second_immunity_seconds=4,pojun_actual_npc_landing_seconds=5,
  dragon_rage_discount_percent=5,dragon_hp_cost_percent=1.5,hp_threshold_percent=20,
  pojun_kuanglong_multiplier=1.7,pojun_tiger_range_cm=2500,
  policy=POLICY,**LOCAL_RULES,original_callbacks_recovered=False,
  rage_boundary='七杀阻止实际技能命中回复；破军只禁止自然回复而允许技能回复；当前无独立自然霸气生产者',
  hostile_player_path_available=False,native_client_verified=False)
 from native_shenwei_team_source import POLICY
 latest['native_shenwei_team_source']=record('native_shenwei_team_source',[],
  human_approved=True,policy=POLICY,qisha_seconds=10,cooldown_multiplier=.8,
  source_revalidated_before_payment=True,damage_prohibition='consumer contract;no hostile player producer',
  pojun_team_boundary='等待真实多玩家命中来源；未以NPC数量代替玩家数量')
 from native_taibai_fusion import POLICY,LOCAL_RULES
 latest['native_taibai_fusion']=record('native_taibai_fusion',[],
  human_approved=True,roots=[16130001,16130002],original_cooldowns_ms=[70000,90000],
  qisha_seconds=30,qisha_sword_interval=3,qisha_nonplayer_multiplier=1.1,
  qisha_tianfeng_boss_total_multiplier=5,pojun_guard_seconds=5,pojun_seconds=15,pojun_sword_interval=2,
  original_description_neixi240=True,policy=POLICY,**LOCAL_RULES,
  original_callbacks_recovered=False,hostile_player_path_available=False,native_client_verified=False)
 latest['native_zhenwu_fusion']=record('native_zhenwu_fusion',[
  'static/skill_semantics/zhenwu_daquying_round_pulses_original_20261121.log',
  'static/skill_semantics/zhenwu_daquying_round_pulses_focused_20261121.log',
  'native_career_target_registry.py','native_player_combat_pojun_field.py','native_player_combat_zhenwu_area.py',
  'static/skill_semantics/zhenwu_qisha_second_height_original_20261121.log',
  'static/skill_semantics/zhenwu_qisha_second_height_focused_20261121.log',
  'static/skill_semantics/zhenwu_qisha_second_height_local_final_20261121.log',
  'native_career_motion_owner.py'],
  human_approved=True,roots=[18150001,18150010],original_cooldowns_ms=[28000,40000],
  field_seconds=4,interval_seconds=1,gather_radius_cm=600,pulse_radius_cm=1000,near_control_radius_cm=400,
  pulse_geometry='Original SMT_ROUND horizontal radius and independent height, applied to same-layer NPC selection, player count and receiver checks.',
  qisha_pulse_skill=18150002,qisha_pulse_height_cm=300,qisha_local_coefficient_leaf=18101101,
  qisha_local_pulse_multiplier=.5,pojun_pulse_skill=18150011,pojun_pulse_height_cm=500000,
  qisha_second_total_multiplier=2.7,determination_multiplier=0,
  second_window_seconds=5,qisha_range_cm=2500,qisha_second_height_cm=300,qisha_stop_cm=100,pojun_path_cm=1700,
  qisha_second_height='Original 18150003 height cap applies to physical source and selected target before payment, during the target-bound approach, and before hit selection with the current target pose.',
  pojun_rectangle_length_cm=2000,pojun_rectangle_offset_cm=-200,pojun_width_cm=400,pojun_rectangle_height_cm=300,
  pojun_player_bonus='Original MatchPlayer cumulative tiers; pulse counts in-range opponents; second counts confirmed player contacts',
  termination='到期/移动超过10cm/其他已接描述技能；分离和换配置撤销待执行地形',
  original_pulse_trigger_chain_recovered=False,pojun_hostile_player_path_available=True,native_client_verified=False)
 latest['native_yihua_dayin_owner']=record('native_yihua_dayin_owner',[
  'static/skill_semantics/yihua_dayin_owner_contract.json','static/skill_semantics/yihua_dayin_production_execution.json'],
  original_numeric=20003201,physical_original_binding=[20008010,20008020,20008030],
  original_image_seconds=5,interval_seconds_LOCAL=1,radius_cm=350,
  qisha_existing_LOCAL_first_positive_boss_cd_seconds=-1,
  wuqu_original_dingli_multiplier=1.1,
  pojun_LOCAL_positive_target_minimum=2,pojun_LOCAL_tenacity_factor=.8,pojun_LOCAL_seconds=10,
  tenacity_boundary='Current offline fight40 anti-critical proxy;not original full韧劲 or critical-damage mitigation',
  original_ack_does_not_extend_life=True,unsent_or_pending_has_no_damage=True)
 latest['native_career_image_subject_rebind']=record('native_career_image_subject_rebind',[
  'static/skill_semantics/image_subject_rebind_contract.json',
  'static/skill_semantics/test_career_image_subject_rebind.py'],
  grant='Only exact installed sealed public ActionOwner/PhaseCommit old-world→new-world transition',
  unchanged='Original lifetime,source,target generation,spawn/template,pose/ACK and every other image field',
  pending_ground_target_rebound_to_exact_installed_world=True,
  follow_target_may_differ_from_image_subject=True,expired_query_cache_not_recreated=True,
  committed_follow_target_death_retires_ground_through_original_cleanup=True,
  expiry_death_respawn_have_no_rebind=True,legacy_unsealed_quote_has_no_authority=True)
 latest['native_career_image_owner']=record('native_career_image_owner',[
  'static/skill_semantics/test_yihua_initial_team_poll.py',
  'static/skill_semantics/test_yihua_follow_retirement.py'],
  original_equipment_dataclasses_frozen_with_asdict=True,
  terrain_wire_point_key='sha256(full internal token, point ordinal); original ticket/deadline unchanged',
  sent_image_follow_failure_uses_original_remove_and_transport_ack=True,
  slow_committed_follow_after_expiry_retires_prior_sent_image=True,
  actual_original_store_and_transport_write_required=True,native_client_verified=False)
 latest['native_career_image_follow']=record('native_career_image_follow',[
  'native_yihua_mechanics.py','static/skill_semantics/test_career_image_subject_rebind.py',
  'static/skill_semantics/test_yihua_shuyu_multi_follow.py'],
  human_approved=True,source_root=20007001,
  policy='LOCAL multi-hit follows actual hit on original selected target, otherwise first actual hit in sealed phase order',
  actual_sealed_positive_hit_required=True,single_existing_image=True,
  original_image_identity_and_lifetime_unchanged=True,native_client_verified=False)
 latest['native_changsheng_shadow_owner']=record('native_changsheng_shadow_owner',[
  'static/skill_semantics/changsheng_shadow_runtime_evidence.json',
  'static/skill_semantics/changsheng_shadow_return_input_sources.json'],
  original_templates=list(range(66,78)),original_npcs=[2301,2302,2303],
  original_avatars=[170040042,170040043,170040044],original_seconds=5,
  original_return_distance_cm=3000,local_return_visual='Already-learned same-career11150301 numeric-independent behavior',
  remaining_combo_budget='SameStore transfer;body and shadow cannot spend one remaining input twice',
  input_boundary='11152005..08 proven automatic owner distance-return consumer;public UI alias remains unproved',
  native_actor_render_or_arrival_verified=False)
 latest['native_career_self_conditions']=record('native_career_self_conditions',[
  'static/skill_semantics/self_condition_owner_contract.json'],
  local_break_source='Actual positive NPC Dingli debit >0→0 in original singleStore incoming transaction',
  clear='Exact selected11315300 removes the bound break state;does not mint or restore Dingli',
  raw_zero_is_not_controlled=True,native_broken_buff_mapping_recovered=False)
 latest['native_career_known_self_buffs']=record('native_career_known_self_buffs',[],
  known_original_foreign_statuses=[1004,1071,11014],
  clear_boundary='Exact original source/serial/scope/definition/category/status only;unknown and self charge stay untouched',
  current_original_npc_foreign_buff_producer_verified=False)
 latest['native_career_manual_groups']=record('native_career_manual_groups',[
  'static/skill_semantics/original_manual_groups_evidence.json'],
  rule='Actual separate C2S inputs;original per-root group partition,hold and first cooldown',
  local_cursor_seconds=3,automatic_gb_child=13101901,
  original_zero_utility_stages_preserved=[11112400,20001101],
  current_conglong_final='11118411保留原动作，按本轮授权LOCAL沿同捕获11118401数值；实际4次伤害完成计数',
  special_xueyi='LOCAL two original11141027 numerics/original11142012 armor behavior;no hidden permission or Sister coattack',
  completion='Every real group/phase settles;only actual damaging stages contribute to complete-hit intersection')
 latest['native_yihua_wuyun_charge']=record('native_yihua_wuyun_charge',[
  'static/skill_semantics/yihua_wuyun_charge_owner_contract.json',
  'static/skill_semantics/yihua_wuyun_production_execution.json'],
  original_literals=[.2,.25,.3,.35,.4,.45,.4,.5,.6,.8,1],
  local_elapsed_rule='Actual paid third C2S to fourth C2S monotonic interval;existing3s window/11 tiers',
  local_damage_rule='Fourth only:1+prefix maximum of original literals;raw tier7 .4 preserved, effective .45',
  actual_offline_hold_earliest_elapsed_ms=800,earliest_reachable_tier=3,
  native_server_Mul_or_native_held_input_recovered=False,
  actual_native_charge_buff_emitted=False)
 latest['native_career_neixi_restore']=record('native_career_neixi_restore',[
  'static/skill_semantics/neixi_resource_evidence.json','static/skill_semantics/neixi_restore_handoff.json'],
  original_resource_mapping='Original Mana MatchRes cache128/12C is the DA3 Power1 pair',
  current_description_amounts={'16111001':240,'13106001':120},
  rule='Actual Cast fee first,one clamped Power1 delta in the existing Store and one final SYNC1',
  original_server_gain_callback_recovered=False,
  future_original_gain_or_callback_source_drift_rejected=True)
 latest['native_career_shendao_flaw']=record('native_career_shendao_flaw',[
  'static/skill_semantics/shendao_flaw_user_rule.json'],
  human_approved=True,producer_roots=[19101001,19120001],gain_per_actual_cast_target_hit=1,
  maximum_layers=3,refresh_seconds=15,consumer_root=19108001,consumer_form=19113100,consumed_layers=1,
  original_kernel_hit_required=True,zero_hp_after_absorb_is_still_a_hit=True,
  original_server_producer_recovered=False,native_buff_template_created=False,
  before_quote_bonus='Original Canghai Qisha NPC1.2 only when previously committed layers equal3',
  integrity='Private installed Cast/Phase source+row hash+same Store+target spawn lifetime;JSON counters alone are not authority')
 latest['native_zhenwu_mechanics']=record('native_zhenwu_mechanics',[
  'static/skill_semantics/zhenwu_heguang_description_contract.json',
  'static/skill_semantics/zhenwu_heguang_route_parity_original_20261121.log',
  'static/skill_semantics/zhenwu_heguang_route_parity_callbacks_20261121.log',
  'static/skill_semantics/zhenwu_heguang_route_parity_focused_20261121.log',
  'native_entry_skills.py','native_career_sequence.py',
  'static/skill_semantics/zhenwu_heguang_first_slow_source_20261121.log',
  'static/skill_semantics/zhenwu_heguang_first_slow_duel_final_20261121.log',
  'static/skill_semantics/zhenwu_heguang_first_slow_shared_final_20261121.log','native_dungeon_runtime.py',
  'static/skill_semantics/zhenwu_heguang_original_launch_source_20261121.log',
  'static/skill_semantics/zhenwu_heguang_original_launch_final_20261121.log',
  'static/skill_semantics/zhenwu_heguang_original_launch_shared_current_20261121.log',
  'static/skill_semantics/zhenwu_longzhu_description_contract.json',
  'static/skill_semantics/zhenwu_heguang_shadow_longzhu_original_20261120.log',
  'static/skill_semantics/zhenwu_heguang_shadow_longzhu_shared_focused_20261120.log',
  'static/skill_semantics/zhenwu_chongying_heguang_original_logic_20261120.log',
  'static/skill_semantics/zhenwu_chongying_heguang_impact_range_shared_20261120.log',
  'static/skill_semantics/zhenwu_chongying_heguang_native_route_original_20261120.log',
  'static/skill_semantics/zhenwu_chongying_heguang_native_route_regression_20261120.log',
  'static/skill_semantics/zhenwu_chongying_weiming_range_original_20261120.log',
  'static/skill_semantics/zhenwu_chongying_weiming_range_all_five_20261120.log',
  'static/skill_semantics/zhenwu_chongying_weiming_native_route_original_20261120.log',
  'static/skill_semantics/zhenwu_chongying_weiming_native_route_focused_20261120.log',
  'native_zhenwu_weiming_coattack.py','native_career_phase_bridge.py','native_career_tick_owner.py','native_career_action_owner.py',
  'static/skill_semantics/zhenwu_chongying_weiming_coattack_source_20261120.log',
  'static/skill_semantics/zhenwu_chongying_weiming_coattack_npc_retry_20261120.log',
  'native_player_combat_weiming.py','native_skill_facts.py','native_player_combat_control.py','native_player_combat_heguang.py','native_career_effects.py',
  'static/skill_semantics/zhenwu_native_weiming_cloud_wait_shared_20261121.log',
  'static/skill_semantics/zhenwu_chongying_weiming_final_body_source_20261120.log',
  'static/skill_semantics/zhenwu_chongying_weiming_final_body_npc_current_20261120.log',
  'static/skill_semantics/zhenwu_chongying_weiming_final_body_duel_current_20261120.log',
  'native_zhenwu_visual_resources.py','native_longshou_party_combat.py','native_career_primary_batch.py',
  'static/skill_semantics/zhenwu_weiming_shadow_defender_original_20261121.log',
  'static/skill_semantics/zhenwu_weiming_shadow_defender_focused_20261121.log',
  'static/skill_semantics/zhenwu_weiming_shadow_defender_solo_fixed_20261121.log',
  'static/skill_semantics/zhenwu_weiming_shadow_defender_public_20261121.log',
  'static/skill_semantics/zhenwu_weiming_third_shadow_source_20261121.log',
  'static/skill_semantics/zhenwu_weiming_third_shadow_shared_20261121.log',
  'static/skill_semantics/zhenwu_weiming_third_shadow_duel_20261121.log',
  'native_player_combat_weiming_shadow.py','native_player_combat_relation.py','native_player_combat_receiver.py',
  'native_player_combat_damage.py','native_player_combat_service.py',
  'static/skill_semantics/zhenwu_weiming_player_shadow_focused_20261121.log',
  'static/skill_semantics/zhenwu_weiming_player_shadow_public_current_20261121.log',
  'static/skill_semantics/zhenwu_shangshan_original_pursuit_rows_20261119.log',
  'static/skill_semantics/zhenwu_shangshan_original_pursuit_behaviors_20261119.log'],
  current_menu_longzhu='Daofa/Guixuan/Liyuan hit outer-defense*.91 for 6s with shared refresh. Weiming hit adds .09 accuracy for 2s. Heguang actual main and shadow hits restore 5 Dingli.',
  progression='Current hearts are visual-only;no forged legacy nine-level progression',
  native_heguang_first_slow='Original 181110 defender strike 0 applies 180115 for 2500 ms. Original property expressions set SpeedWalk -60 percent and SpeedBack -45 percent. Both paid inputs use the first committed local hit. Players receive the original instance through the receiver Store and no second DA3 speed multiplier. Shared chase speed is scaled and restored by the actual NPC owner. Later hits never refresh the first status. Live native movement remains unverified.',
  native_heguang_route_parity='Original 18108001 and 18111001 both limit the cast to 1000 cm height difference. Paid impact rows retain a 4000 cm height cap. Both paid routes use original damage fields from 18111401 twice and 18111201 on the final wave. The full 181112 alternate branch is captured, but its selection condition and the independent early trigger remain unknown.',
  local_empowered_heguang='Three waves at 0.8s. The original entry requires 2000 cm and paid impacts use 3000 cm. The local 1-to-2 distance multiplier scales over that impact reach. Last wave doubles Dingli damage and charges three Yang once per paid cast. The default 181112 HitUp, decorator 1 and behavior 5002 apply 1004 for 1200 ms and 1001 for 2430 ms with a committed live hit. Both paid inputs use the same control. A cleanse during the launch also removes its paired down state.',
  native_weiming_cloud_body='A deferred original 18104001 re-enters the same native admission with the original input after terrain proof. The canonical bytes still deduplicate repeated inputs. Timeout reports 18104001 and never installs the unpaid cast.',
  native_weiming_npc_coattacks='Native 18104001 phases 1, 3, 4 and 5 schedule 18114101, 18114301, 18114401 and 18114501 with 1300, 0, 400 and 1000 ms delays. Offline placement uses the paid slot-zero shadow anchor. Fixed reaches are 450, 450 and 600 cm on the final three edges. The first edge uses the original selected target and 300 cm height cap. Damage, source receipt and original leaf publication use the existing NPC tick settlement. The independent second-phase trigger remains open.',
  native_weiming_player_coattacks='The same four callback IDs, delays, raw damage fields and bound slot-zero origin use distinct accepted body receipts. The first delayed shadow remains valid after the second body input. Offline duel reauthorizes the same target and quotes the current receiver pose and Buff 161140. Each shadow uses one receiver Store and its original child damage packet. Third shadow control is 1001 for 2115 ms and 1004 for 1300 ms. Terminal control is 1051 for 813 ms, 1005 for 2500 ms and 1006 for 1069 ms. Third shadow Store retry grants damage and control once. No additional Yang or cooldown is charged. A lethal first shadow commits a public free-war defeat and revive timer once.',
  weiming_final_body_launch='Decorator 4 and behavior 5005 apply 1004 for 1100 ms and 1001 for 2400 ms on 18103501. Native empowered 18104501 uses 1000 and 2000 ms respectively. Both statuses start on committed fifth-body hit against a living nonimmune target. Closing 1004 stops airborne follow-up while 1001 remains active. Original client trajectory remains open.',
  weiming_third_shadow_hitup='Decorator 1 and original behavior 5002 apply 1004 for 1300 ms and 1001 for 2115 ms from the committed 18114301 NPC shadow hit. The original NPC control immunity and SkillOut category paths are used. The same durations are verified on the offline duel receiver.',
  weiming_terminal_shadow_npc_defender='Original 18114501 defender statuses 1051 for 813 ms, 1005 for 2500 ms and 1006 for 1069 ms from actual committed shadow hit on a living NPC. NPC armor is respected. The original 1005 and 1006 SkillOut category consumers are reused. Weapon and defender FallDown presentation remains open.',
  guixuan_wuqu='Restore 18112102 and 18112103 original life scalars once on the exact composed rows. 500ms charge and first-wave suppression remain. Player receiver reconstructs the selected original phase row.',
  guixuan_qisha='Original 18112200 adds 1000ms and a fifth wave. Confirmed NPC super-armor contacts double HP damage and return 10 Yin each. Follow the first living hit NPC by its actual registered generation and same-layer physical position. Lost anchor resumes authored forward direction. An actual paid ordinary NPC Weiming routes to the existing five original Driver shadow stages, retaining the parent cooldown and no Yin debit or separate Driver cast.',
  guixuan_pojun='Original 18112302 restores -300ms charge on both server and wire. Five moving wave centers use the existing offline 499cm spacing. Guixuan control is disabled for this form. First-wave cooldown is reduced by 1000ms per additional confirmed player, max3000. Per-wave damage uses the original short-tooltip 1.20 base and matched Pojun player-count tiers from captured 18150011/12.',
  guixuan_pojun_sources=['https://wuxia.17173.com/content/01312024/224019939.shtml','https://news.17173.com/content/08142025/144801983.shtml'],
  shouzhong_early='All current forms may complete charge early;natural ready closes the recast window',
  shouzhong_self_dingli='Original 18109701 radius800cm/height300cm from array center;LOCAL10percent/1s while charging except Qisha',
  shangshan_counter_geometry='Original 18110401 rejects distance greater than 500cm. Enhanced 18110701 uses 400cm. For unclassified NPC attacks only, the local Shangshan fallback uses the ordinary bound. Registered attack classes take precedence.',
  shangshan_pursuit_geometry='Original 18110201 reach2500cm/height300cm and behavior18110202 target Dash distance100cm;current same-layer three-dimensional reach and ground-confirmed stopping',
  hostile_control_production='Actual offline NPC HitControl,paid skill clearance and incoming immunity consumers exist;control duration is LOCAL,original server callbacks and PVP/hostile lightness remain unresolved',
  native_client_verified=False)
 latest['native_career_phase_sources']=record('native_career_phase_sources',[
  'static/skill_semantics/zhenwu_shangshan_pursuit_damage_original_20261120.log',
  'static/skill_semantics/zhenwu_shangshan_pursuit_buff_callbacks_20261120.log',
  'static/skill_semantics/zhenwu_shangshan_pursuit_category_scan_20261120.log',
  'static/skill_semantics/zhenwu_shangshan_pursuit_attacker_buffs_20261120.log',
  'static/skill_semantics/zhenwu_shangshan_pursuit_self_input_20261120.log',
  'native_entry_runtime.py',
  'native_entry_world.py',
  'native_career_motion_owner.py','native_family_npc_combat.py','native_career_motion_bridge.py',
  'native_player_combat_shangshan_pursuit.py','native_player_combat_service.py','native_player_combat_phase.py','native_player_combat_damage.py',
  'native_player_combat_control.py','native_career_phase_bridge.py','native_career_effects.py','native_longshou_party_combat.py'],
  family_incoming_rebase='Committed original public family incoming receipts rebase the pending phase; retain actor spawn generation and current HP/Dingli',
  skill=18110201,behavior=18110202,execution='Original coefficient fields after target-bound ground confirmation in existing NPC DEFAULT settlement',
  same_original_attacker=True,clipped_path_can_damage=False,
  player_damage_settled=True,player_pursuit='Original incoming actor, installed approach, frozen path endpoint, and current target-owned hit receipt. Moved or clipped target receives no hit.',
  behavior_suppression_buff=1005,behavior_suppression_ms=1600,
  attacker_buffs=[1002,1065],attacker_buff_ms=600,
  attacker_binding='Commit with the emitted DEFAULT on both 18110202 and 181503. Current runtime Buff 1002 supplies StatusBind and blocks voluntary movement. Its captured SkillOutFunc is empty. Paid rolls preserve the original 1002 and 1065 expiry times.',
  shared_qisha_behavior='181503 supplies the same attacker Buffs and applies 1005 to the living NPC in its confirmed primary quotation, including the public primary batch and shared owner paths.',
  suppression_settlement='Control travels with the confirmed hit, with target immunity and independent active control windows. Actual duel, battlefield, solo, shared Xie Jin and league paths verified.',
  fall_down_gameplay_settled=False,native_client_verified=False)
 latest['native_zhenwu_visual_resources']=record('native_zhenwu_visual_resources',[
  'native_career_daquying_request.py',
  'static/skill_semantics/zhenwu_shouzhong_original_callback_refs_20261119.log',
  'static/skill_semantics/zhenwu_shouzhong_original_second_buff_links_20261119.log',
  'static/skill_semantics/zhenwu_shangshan_original_pursuit_buff_behavior_20261119.log'],
  shouzhong_root=18109501,shouzhong_original_second=18109901,
  charge_buff=181501,charge_seconds=10,ready_buff=181503,ready_max_seconds=20,
  source='Original player gates and retained Buff definitions, original AI elapsed-time callbacks, and current player description',
  lifecycle='Caster Buffs follow the committed array; original follow-up validates the same live charge instance; claim/expiry/revocation remove the corresponding serial',
  peer_publication='Publish current owner snapshots after committed Shouzhong and Shangshan status changes in normal combat replies',
  shangshan_original_second=18110201,shangshan_tag_buff=180020,shangshan_replacement_buff=180021,
  shangshan_lifecycle='Actual paid guard and committed incoming receipt own both Buff instances; near replacement3500ms; ranged replacement and tag use the five-second offline window; successful pursuit consumes both',
  original_player_producers_recovered=False,native_client_verified=False)
 latest['native_career_driver_parent']=record('native_career_driver_parent',[
  'static/skill_semantics/zhenwu_dafa_driver_round_edges_original_20261121.log',
  'static/skill_semantics/zhenwu_dafa_driver_round_edges_focused_final_20261121.log','native_career_target_registry.py',
  'native_player_combat_driver.py','native_player_combat_receiver.py'],
  daofa_shadow_skill=18101501,daofa_shadow_radius_cm=400,daofa_shadow_height_cm=300,
  geometry='Original horizontal radius and independent height. Current forward half-circle uses the sealed shadow position and paid direction.',
  validation='NPC selection, player admission, recipient and quotation use the same bounds. Local damage remains fifty percent of the complete Daofa series.',
  native_client_verified=False)
 latest['native_zhenwu_shouzhong_swords']=record('native_zhenwu_shouzhong_swords',[
  'static/skill_semantics/zhenwu_shouzhong_sword_source_20261121.json',
  'static/skill_semantics/zhenwu_shouzhong_description_variants_20261121.log',
  'static/skill_semantics/zhenwu_shouzhong_sword_focused_20261121.log','native_buff_protocol.py',
  'native_player_combat_zhenwu_area.py','native_career_primary_batch.py'],
  root=18109501,knack=18109701,marker=181539,replaced_root=18101001,original_entry=18101601,
  leaves=[18101701,18101801,18101901],stacks=10,duration_seconds=30,
  selection='Original camera-direction rectangle 2000cm long, 600cm wide and 1000cm independent height.',
  consumption='One layer per successfully accepted 18101601 input, including a whiff, following the original Buff tooltip. No early-ready refresh. The two authored presentations in first/third require client comparison.',
  player_count='LOCAL existing Pojun MatchPlayer tiers +10% at two, +30% at three, capped at +150% at eleven or more. Only confirmed authorized player contacts count. Original sword damage tiers remain unverified.',
  native_client_verified=False)
 latest['native_zhenwu_array_damage']=record('native_zhenwu_array_damage',[
  'static/skill_semantics/zhenwu_shouzhong_round_edges_original_20261121.log',
  'static/skill_semantics/zhenwu_shouzhong_round_edges_focused_20261121.log','native_career_target_registry.py',
  'static/skill_semantics/zhenwu_shouzhong_original_pulse_skill_rows_20261119.log',
  'static/skill_semantics/zhenwu_shouzhong_original_pulse_behaviors_20261119.log',
  'static/skill_semantics/zhenwu_shouzhong_status_original_fields_20261121.log',
  'static/skill_semantics/zhenwu_shouzhong_status_callback_owners_20261121.log',
  'static/skill_semantics/zhenwu_shouzhong_martial_tooltip_source_20261121.log'],
  human_approved=True,root=18109501,knack=18109601,original_coefficient_leaf=18101101,
  local_multiplier=.2,local_interval_seconds=1,original_damage_skill=18109611,original_damage_behavior=181098,
  radius_cm=800,height_cm=300,shadow_slot=3,determination_multiplier=0,
  geometry='Original SMT_ROUND horizontal radius with independent height; same physical layer.',
  phase='Charging only;committed cast identity and fixed array origin;actual registered NPCs;no post-ready damage',
  mark_buff=181536,mark_max_layers=1,local_mark_duration_ms=5000,daosheng_hp_multiplier=3,
  mark_timing='A confirmed surviving NPC hit grants or refreshes the target-owned instance. Five seconds follows the existing local short-status policy while native duration remains unverified.',
  daosheng_hp_source='2.1.66.12 publisher maintenance announcement, 2022-02-13, https://wuxia.17173.com/content/02142022/155854702.shtml',
  transaction='Original ActionOwner RNG/damage/death/mark and single Store;failed Store has no early damage or mark')
 latest['native_career_internal_injury']=record('native_career_internal_injury',[],
  human_approved=True,internal_attack_loss_per_layer=.05,maximum_layers=5,refresh_seconds=10,
  reversal_seconds=5,reversal_rule='Remove exact approved injury leases;actual lost mean internal attack becomes additive internal attack',
  actual_producer='Tangmen Baoyu Wuqu real NPC incoming counter can produce two layers on NPC',
  hostile_player_to_zhenwu_producer=False,reversal_validation='Existing injury lease fixture through actual Shouzhong Store,not PVP completion')
 latest['native_career_team_effects']=record('native_career_team_effects',[
  'static/skill_semantics/zhenwu_shouzhong_round_edges_original_20261121.log',
  'static/skill_semantics/zhenwu_shouzhong_round_edges_focused_20261121.log','native_career_target_registry.py',
  'static/skill_semantics/zhenwu_shouzhong_pojun_original_selection_20261119.log'],
  topology='Shared Registry and confirmed membership;equal map/instance with actual physical layer/range;per-connection scene is lifecycle only',
  freshness_seconds=1,liyuan_radius_cm=400,liyuan_seconds=4,liyuan_effect='Actual recipient incoming HP and control immunity;confirmed source revalidated at recipient Store',
  shouzhong_self_selection_skill=18109701,shouzhong_raid_selection_skill=18109621,
  shouzhong_radius_cm=800,shouzhong_height_cm=300,
  shouzhong_geometry='Independent horizontal radius and height at the fixed array center for self, raid selection and recipient commit.',
  shouzhong_pojun='Charging only;recipient restores LOCAL10percent maximum Dingli per source/second;no missed tick replay',
  transactions='Publish committed source on own socket thread;recipient single Store;disconnect/leave/cancel/ready revoke',
  legacy_party_writers='Verified current own member only;other peers never passed to old self-only writers',
  native_rank_one_heguang='18111001 uses the same paid Entry with wire phases 18111101, 18111401, 18111201. The first two offline quotes use original 18111401 coefficients and the final quote uses original 18111201. Original trigger timing and client hotbar replacement remain unverified.',
  empowered_weiming_range='The paid manual series uses 250 cm on the first hit, 450 cm on hits two through five and 300 cm height difference across all five. Current same-layer 3D distance and grounded orbit policy apply.',
  native_rank_one_weiming='18104001 uses the actual paid five-input lease and emits original body IDs 18104101 through 18104501 with bound puppet slot 0. Group 0 GCD and finite CastGroupParam are used as milliseconds. First target clear and later target guard use original Buff 161140. Separate shadow hits settle through the existing NPC and offline duel receiver paths. The native 180102 status publication and client hotbar remain open.',
  native_client_verified=False)
 # 每个门派保存当前明确规则和未闭合项；源码指纹不替代实际回归。
 reports={
  'native_taibai_mechanics':('taibai_description_contract_20261108.json','local_policies','boundaries'),
  'native_shenwei_description_source':('shenwei_description_contract_20261108.json','local','remaining'),
  'native_gaibang_mechanics':('gaibang_description_contract_20261108.json','local_rules','remaining'),
  'native_tangmen_mechanics':('tangmen_current_description_contract.json','local_policies','boundaries'),
  'native_wudu_description_source':('wudu_description_contract_20261108.json','local','remaining'),
  'native_shaolin_description_source':('shaolin_description_contract_20261108.json','local_rules','remaining'),
  'native_tianxiang_current_source':('tianxiang_current_description_contract.json','local_policies','boundaries'),
  'native_shendao_description_source':('shendao_description_contract_20261108.json','local','remaining'),
  'native_yihua_description_source':('yihua_description_contract_20261108.json','local','remaining'),
  'native_conglong_description_source':('conglong_description_contract_20261108.json','local_rules','remaining'),
  'native_xueyi_description_source':('xueyi_description_contract_20261108.json','local_rules','remaining'),
  'native_changsheng_current_source':('changsheng_current_description_contract.json','local_policies','boundaries'),
  'native_wanxiang_description_source':('wanxiang_description_contract_20261108.json','local','remaining'),
 }
 for name,(filename,rules_key,boundaries_key)in reports.items():
  relative='static/skill_semantics/'+filename;report=json.loads((ROOT/relative).read_bytes())
  latest[name]=record(name,[relative],current_description_rules=report[rules_key],
   remaining=report[boundaries_key],native_client_verified=False,actual_regression_required=True)
 from native_career_description_gate import ENABLED
 from native_career_description_wire import PUBLICATION_ENABLED
 data['ordinary_profile_gate']['enabled']=ENABLED
 data['operational_boundary']['description_gate_default']=ENABLED
 data['physical_wire_policy']=dict(publication_enabled=PUBLICATION_ENABLED,
  proposed_production_verified_rows=23,unproved_original_rows_retained=6,
  contract='static/skill_semantics/description_wire_replacement_contract.json',
  original_info_pages_selected_groups_and_committed_ids_unchanged=True,native_client_verified=False)
 data['status']='当前源码的明确离线规则及未闭合项目；实际测试状态以统一回归报告为准，客户端尚未验收。'
 data['current_regression']='static/skill_semantics/school_description_current_regression_20261116.json'
 PATH.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')
 print('Refreshed',len(latest),'source-bound owner policy records;both release gates',ENABLED,PUBLICATION_ENABLED)
 return data

if __name__=='__main__':refresh()
