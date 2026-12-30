"""Rebuild full15-root/18-Knack matrix; no game or role data access."""
from pathlib import Path
import ast
import hashlib
import json
import sys

CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
import native_wudu_mechanics as w


def build():
    source=CORE/'static/skill_semantics/career_contract_inventory.json'
    career=next(r for r in json.loads(source.read_text('utf8'))['careers']if r['career_id']==5)
    catalog=CORE/'static/knack/catalog.json'
    options=[r for r in json.loads(catalog.read_text('utf8'))['tables']['KnackCfgTable']
             if r.get('eCareer')==5 and r.get('bIsKnackPoint')is False]
    assert len(career['skills'])==15 and len(options)==18
    assert {r['root_skill_id']for r in career['skills']}==set(w.ROOTS)-w.fusion.ROOTS
    features=w.feature_matrix()
    baohun_tests='static.skill_semantics.test_wudu_player_vulnerability.WuduBaohunPlayerTests.'
    for row in features:
        if row['feature_id']=='baohun.area':
            tests=[baohun_tests+name for name in (
                'test_normal_baohun_selected_circle_boundary_and_roll_soul',
                'test_baohun_pojun_unselected_461_misses_and_roll_hits_from_departure_without_soul',
                'test_baohun_roll_target_leaves_radius_before_damage_commit',
                'test_baohun_pojun_league_hits_each_nearby_opponent_and_only_once',
                'test_baohun_selected_ally_in_league_casts_at_enemy_only')]
            row.update(status='offline_verified_production',production_tests=tests,production_test_count=len(tests),
                verified_scope=['切磋及联赛按施放者位置和原460厘米半径选敌，翻滚二段以离开的位置为圆心。受方提交时再次校验位置。'])
        if row['feature_id']=='baohun.soul':
            tests=[baohun_tests+name for name in (
                'test_normal_baohun_selected_circle_boundary_and_roll_soul',
                'test_baohun_normal_second_full_shield_and_failed_receiver_save',
                'test_baohun_pojun_unselected_461_misses_and_roll_hits_from_departure_without_soul')]
            row.update(status='offline_verified_production',production_tests=tests,production_test_count=len(tests),
                verified_scope=['普通主动翻滚二段真命中植蛊，护盾全额吸收仍植入。保存失败重试只生效一次。破军二段不植蛊。'])
        if row['feature_id']=='knack.50803':
            row.update(description='七杀：噬魂蛊持续期间敌人受到的所有伤害提高5%',status='partial',
                actual_runtime_status='shared_npc_duel_and_league_third_player_verified_client_open',
                shared_npc_runtime_verified=True,live_validated=False,
                verified_scope=[
                    '真实双连接共享NPC受方Store提交易伤租约，与施蛊者本人发布的实际Tracking魂标相交；没有额外Store写入。',
                    '施蛊者及另一攻击者只应用一次1.05；第三方真实技能报价倍率与最终NPC扣血一致。',
                    '神隐主动消费、到期、来源Tracker清理撤销易伤；共享神隐魂爆击杀与重放已覆盖。',
                    '受方保存失败时易伤未生效。重试沿用原期限，重放不会续期或重复扣血。',
                    '双连接切磋验证植蛊后5%易伤，帮派对战第三名玩家攻击带蛊敌人时可获得该加成。帮派战结束或来源连接失效后易伤解除。'],
                local_stacking_policy='LOCAL同名噬魂七杀只取一份5%，多个来源不相乘；多来源连接用例未验。',
                production_tests=['static.skill_semantics.test_wudu_soul_shared.WuduSoulSharedTests.'+name for name in(
                    'test_actual_implant_exposes_vulnerability_to_another_attacker',
                    'test_target_store_failure_retries_original_lease_and_replay_does_not_renew',
                    'test_expiry_revokes_vulnerability_for_both_actual_attackers',
                    'test_actual_shenyin_consumes_shared_mark_and_revokes_other_attacker',
                    'test_lethal_shared_shenyin_commits_death_before_tracking_cleanup',
                    'test_source_tracker_cleanup_revokes_committed_target_lease')],
                production_test_count=6,
                remaining_boundaries=[
                    '客户端视觉、实机交互未验收。',
                    '多个五毒来源同名不叠加是明确标注的LOCAL规则，未运行多来源连接用例。',
                    '离场和目标代次变更有读取校验，本轮未增加真实换场或重置用例。'],
                runtime_gap='共享NPC、切磋及帮派第三方攻击已验证。客户端表现、多个五毒同时植蛊及换场仍待核实。')
            shared_tree=ast.parse((CORE/'static/skill_semantics/test_wudu_soul_shared.py').read_text('utf8'))
            shared_class=next(n for n in shared_tree.body if isinstance(n,ast.ClassDef) and n.name=='WuduSoulSharedTests')
            actual_tests={n.name for n in shared_class.body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')}
            recorded_tests={test_id.rsplit('.',1)[1]for test_id in row['production_tests']}
            assert recorded_tests<=actual_tests and len(recorded_tests)==row['production_test_count'], \
                '50803 shared test evidence names missing or duplicated cases'
            row['production_tests'].extend('static.skill_semantics.test_wudu_player_vulnerability.WuduPlayerVulnerabilityTests.'+name for name in (
                'test_committed_real_hit_applies_one_five_percent_lease_then_expires',
                'test_receiver_store_failure_does_not_install_mark_and_retry_commits_once',
                'test_phoenix_final_phase_commits_soul_mark_and_50803_vulnerability'))
            row['production_tests'].extend('static.skill_semantics.test_wudu_structured_battlefield_lifetime_20261126.WuduStructuredBattlefieldLifetimeTests.'+name for name in (
                'test_live_league_third_player_hit_keeps_bonus_without_source_pose_but_rejects_new_source_hit',
                'test_league_end_drops_unexpired_mark_without_polling_source_or_writing_world',
                'test_retired_source_binding_unpublishes_identity_and_cannot_keep_old_bonus'))
            row['production_test_count']=len(row['production_tests'])
        if row['feature_id']=='soul.shaqi':
            row.update(status='offline_verified_production',
                actual_runtime_status='real_entry_and_tracking_soul_damage_final_multiplier_tick_speed_owner_verified_client_buff_visual_open',
                test='static.skill_semantics.test_wudu_description_contract.WuduDescriptionTests.test_shaqi_actual_primary_damage_is_one_point_one_times_under_same_rng',
                production_tests=[
                    'static.skill_semantics.test_wudu_description_contract.WuduDescriptionTests.test_shaqi_real_role_speed_and_external_factor_are_single_and_condition_bound',
                    'static.skill_semantics.test_wudu_description_contract.WuduDescriptionTests.test_shaqi_actual_primary_damage_is_one_point_one_times_under_same_rng',
                    'static.skill_semantics.test_wudu_description_contract.WuduDescriptionTests.test_shaqi_actual_tracking_soul_damage_is_one_point_one_times_once'],
                production_test_count=3,
                verified_scope=[
                    'Actual career tick installs a source-owned 1.2 movement-speed lease only while in combat with full Shenshi; the 1.1 damage bonus is consumed in the final damage multiplier.',
                    'The live role-speed owner emits 600 from a 500 baseline and restores 500 after Shenshi leaves full.',
                    'Same-skill, same-target and same-RNG actual quote comparisons verify 1.1 final damage for both primary Entry hits and Tracking-owned soul_damage; the external attack stat is not multiplied, preventing double application.'],
                remaining_boundaries=['Native conditional Buff 171087 visual and client display remain unverified.'],
                runtime_gap='Real primary and Tracking damage quotes plus tick/speed owner behavior verified; native client Buff visual remains open.')
        elif row['feature_id']=='knack.50404':
            tests=['static.skill_semantics.test_wudu_description_contract.WuduDescriptionTests.'+name for name in (
                'test_feique_pojun_free_cast_and_thirty_second_cooldown_at_both_entries',
                'test_feique_pojun_selected_ground_both_entries_original_cast_and_cylinder',
                'test_feique_pojun_invalid_point_airborne_and_scene_cancel_remain_unpaid',
                'test_feique_pojun_payment_failure_retries_original_form_once',
                'test_feique_pojun_npc_hurt_time_and_immunity_at_selected_ground',
                'test_feique_pojun_equipped_native_replacement_sent_once_and_revoked',
                'test_pojun_stealth_uses_original_ten_second_marker_and_disables_blind_bat',
                'test_pojun_stealth_survives_real_damage_and_breaks_on_accepted_attack',
                'test_pojun_shadow_uses_original_single_selected_target_in_public_map',
                'test_pojun_shadow_requires_live_marker_and_seven_metre_reach',
                'test_pojun_shadow_failed_store_preserves_stealth_for_same_request',
                'test_baohun_pojun_takes_damage_without_retreat_or_soul_and_armor_expires',
                'test_baohun_pojun_manual_roll_issues_original_second_without_soul',
                'test_baohun_pojun_second_action_armor_expires_and_accepted_cast_interrupts',
                'test_feique_actual_single_qisha_and_pojun_damage_counts')]
            tests.extend('static.skill_semantics.test_career_feique_landing.LandingTests.'+name for name in (
                'test_pojun_hits_two_npcs_without_player_count_bonus','test_pojun_one_npc_miss_does_not_activate_base_form_single_bonus'))
            tests.append('static.skill_semantics.test_wudu_soul_shared.WuduFeiqueSharedTests.test_feique_pojun_selected_ground_stuns_shared_boss_once')
            tests.extend('static.skill_semantics.test_wudu_shadow_duel.'+name for name in (
                'ShadowDuelTests.test_impact_hp_threshold_retry_and_defense_expiry',
                'ShadowDuelTests.test_wrong_form_range_and_fresh_target_checked_before_damage',
                'ShadowDuelTests.test_full_shield_absorption_plants_soul_and_refreshes_phoenix_once',
                'ShadowLeagueTests.test_league_ally_excluded_and_leaving_guild_revokes_defense'))
            tests.extend(baohun_tests+name for name in (
                'test_baohun_pojun_unselected_461_misses_and_roll_hits_from_departure_without_soul',
                'test_baohun_pojun_league_hits_each_nearby_opponent_and_only_once'))
            tests.extend('static.skill_semantics.test_wudu_feique_player_area.FeiquePlayerTests.'+name for name in (
                'test_duel_at_outer_ground_boundary_and_no_multiple_player_reward',
                'test_duel_one_centimeter_outside_ground_circle',
                'test_duel_one_player_and_one_monster_only_reduce_three_seconds',
                'test_league_two_enemy_hits_reset_baohun_once_and_grant_five_seconds_of_armor',
                'test_three_distinct_players_reduce_both_cooldowns_nine_seconds',
                'test_four_distinct_players_cap_both_cooldowns_at_ten_seconds',
                'test_five_distinct_players_keep_the_ten_second_cap',
                'test_full_shield_counts_once_only_after_receiver_save'))
            row.update(status='partial',actual_runtime_status='ground_cast_player_damage_stun_cooldowns_armor_and_baohun_pojun_verified',
                test=tests[0],production_tests=tests,production_test_count=len(tests),
                verified_scope=['破军原受方832动作GeneralHurt持续2秒，本地NPC受击硬直对齐此时段，霸体、免控和未命中不受控。双连接组队话本同步首领受伤和控制截止时间。原17104404在公共地图与副本使用点选位置，25米施放，半径6米、上下3米，原施放810毫秒。选诀下发171245替换招，重复请求只受理一次。','破军在公共地图与副本零蜃气和满蜃气皆可施放，施放无消耗。30秒时恢复，技能回包与调息截止时间一致。',
                    '本地切磋与帮战按选点结算敌对玩家。本人离选点25米时可命中远边界6米处的玩家。每名实际命中的敌方玩家给飞雀和百鬼各减3秒，最多10秒。每人3秒来自玩家补充。两人起重置爆魂诀并获得5秒霸体。缩短调息的回包保留30秒及90秒的总时长。',
                    '怪物命中数不计入飞雀的玩家人数加成。破军百鬼潜行调息90秒、持续10秒，受击保留潜行，盲蝠诀关闭。',
                    '原影刺·破军替换招和普攻入口均结算为单体锁定。7米可命中，7.01米保留潜行，保存失败后可重试。','双连接切磋验证影刺按命中时的玩家气血结算。20%及以下额外100%伤害，命中刷新凤凰决杀、植蛊、降低外防10%达15秒。护盾完全吸收伤害时，命中仍能减防、植蛊并刷新凤凰决杀。帮派对战排除友方，离开交战帮派后减防失效。','破军爆魂诀首段和主动翻滚二段使用原动作及伤害系数。发动期间承伤、免控，受击保留原位置，二段不植蛊。本地二段免控按原17101209施放者动作持续1秒，接出其他武功后解除。双连接切磋和三连接联赛均验证破军两段按4.6米圈选敌，首段锁定一人仍可对圈内两名敌人各结算一次。'],
                remaining_boundaries=['飞雀的2秒硬直取自原受方动作。原服逻辑控制时长与客户端落点表现仍待实测。逐人增伤沿用本地系数（每多一人加20%、最高两倍），原数值待核。爆魂诀的原版前冲距离和客户端到达表现尚待实测。'])
        elif row['feature_id']=='knack.50604':
            tests=[
                'static.skill_semantics.test_wudu_description_contract.WuduDescriptionTests.test_kuang_pojun_actual_drinking_hits_neighbours_and_attack_expires_at_twenty_seconds',
                'static.skill_semantics.test_wudu_description_contract.WuduDescriptionTests.test_kuang_pojun_external_attack_changes_actual_damage_and_preserves_critical_rolls',
                'static.skill_semantics.test_wudu_description_contract.WuduDescriptionTests.test_kuang_pojun_drinking_threshold_and_refresh_without_stacking',
                'static.skill_semantics.test_wudu_description_contract.WuduDescriptionTests.test_kuang_pojun_uses_original_extended_drinking_and_target_exclusion',
                'static.skill_semantics.test_wudu_description_contract.WuduDescriptionTests.test_kuang_pojun_area_store_failure_keeps_all_targets_and_retries_once',
                'static.skill_semantics.test_wudu_player_vulnerability.KuangfengPojunDuelTests.test_drinking_at_impact_commits_attack_buff_once_after_receiver_retry',
                'static.skill_semantics.test_wudu_structured_battlefield_lifetime_20261126.WuduPojunLeagueTests.test_pojun_drinking_in_league_with_one_enemy_keeps_ally_hp_and_boosts_source',
            ]
            row.update(status='partial',actual_runtime_status='npc_area_and_timed_external_attack_verified_player_secondary_open',
                test=tests[1],production_tests=tests,production_test_count=len(tests),
                verified_scope=[
                    '原长说明要求饮血后外功提高10%，持续20秒。普通、神兵扩展门槛和目标排除条件均从原饮血结算读取。',
                    '公共地图同次命中和邻敌伤害一起提交。再次饮血刷新期限。后续攻击沿用原会心判定。',
                    '本地双连接切磋与只有一个敌方的帮派联赛验证主击结算和来源角色外功加成。'],
                remaining_boundaries=['战场上对额外敌方玩家的范围结算尚未接入。原范围半径及次目标伤害系数尚无确证。客户端增益图标尚未验收。'],
                runtime_gap='NPC范围使用本地500厘米及主击实扣伤害。')
        elif row['feature_id']=='knack.50802':
            row.update(status='offline_verified_production',
                actual_runtime_status='actual_soul_activation_damage_and_nonarmor_debuff_verified_client_visual_open',
                test='static/skill_semantics/test_wudu_description_contract.py::WuduDescriptionTests.test_soul_wuqu_actual_activation_doubles_and_five_second_debuff_excludes_armor',
                production_tests=['static.skill_semantics.test_wudu_description_contract.WuduDescriptionTests.test_soul_wuqu_actual_activation_doubles_and_five_second_debuff_excludes_armor'],
                production_test_count=1,
                verified_scope=[
                    'Actual Shenyiyuwushuang activation doubles the owned soul explosion damage.',
                    'The target deals 30% less damage for five seconds unless it has super armor; expiry removes the modifier.'],
                remaining_boundaries=['Native Buff/debuff visuals and client display remain unverified.'],
                runtime_gap='Actual activation, quote and armor exclusion verified; native client visuals remain open.')
        elif row['feature_id']=='knack.50804':
            row.update(status='offline_verified_production',
                actual_runtime_status='actual_owned_mark_explosion_area_and_infection_verified_client_visual_open',
                test='static/skill_semantics/test_wudu_description_contract.py::WuduDescriptionTests.test_soul_pojun_actual_burst_damages_nearby_and_infects_unmarked_once',
                production_tests=['static.skill_semantics.test_wudu_description_contract.WuduDescriptionTests.test_soul_pojun_actual_burst_damages_nearby_and_infects_unmarked_once'],
                production_test_count=1,
                verified_scope=[
                    'Actual Pojun burst damages nearby eligible targets and implants only targets without this caster-owned soul mark.',
                    'The real owner Store is committed once for the area burst and infection.'],
                remaining_boundaries=['Native area and infection visuals, exact original radius and client display remain unverified.'],
                runtime_gap='Actual area damage, owned-mark exclusion and infection verified; original radius and client visuals remain open.')
        elif row['feature_id']=='soul.restore_bonus':
            row['test']='static/skill_semantics/test_wudu_mechanics.py::WuduTests.test_boss_or_player_extra_recovery_is_passed_to_the_tracking_owner'
            row['production_tests']=[
                'static.skill_semantics.test_career_wudu_tracking.TrackingTests.test_player_target_type_gets_local_head_player_soul_recovery',
                'static.skill_semantics.test_wudu_description_contract.WuduDescriptionTests.test_soul_head_recovers_more_than_normal_npc_from_same_settler']
        elif row['feature_id']=='knack.51003':
            row.update(status='partial',
                actual_runtime_status='real_entry_DA3_speed_projection_cancel_expiry_retry_profile_restore_verified_full_threat_parity_and_client_movement_open',
                test='static/skill_semantics/test_bianfu_speed_projection.py::BianfuSpeedProjectionTests.test_actual_qisha_publishes_walk_bonus_once_and_cancel_preserves_it_until_expiry',
                production_tests=[
                    'static.skill_semantics.test_bianfu_entry_integration.BianfuPublicEntryTests.test_qisha_threat_reaches_twenty_metres_and_excludes_the_next_centimetre',
                    'static/skill_semantics/test_bianfu_local_bridge.LocalBridgeWorldTests.test_qisha_preparation_clones_original_buff_allocator_and_never_double_multiplies_speed',
                    'static/skill_semantics/test_bianfu_local_bridge.LocalBridgeWorldTests.test_qisha_real_store_failure_installs_no_buff_threat_serial_or_duplicate_reward',
                    'static/skill_semantics/test_bianfu_speed_projection.BianfuSpeedProjectionTests.test_actual_qisha_publishes_walk_bonus_once_and_cancel_preserves_it_until_expiry',
                    'static/skill_semantics/test_bianfu_speed_projection.BianfuSpeedProjectionTests.test_speed_expiry_boundary_and_failed_restore_retry_through_real_entry_poll',
                    'static.skill_semantics.test_bianfu_speed_projection.BianfuSpeedProjectionTests.test_death_restores_cached_speed_without_healing_or_returning_resources',
                    'static.skill_semantics.test_bianfu_speed_projection.BianfuSpeedProjectionTests.test_death_store_failure_preserves_owned_speed_until_successful_retry',
                    'static/skill_semantics/test_bianfu_speed_projection.BianfuSpeedProjectionTests.test_knack_switch_restores_actual_scene_speed_and_removes_qisha_buff',
                    'static.skill_semantics.test_bianfu_speed_boundaries.BianfuSpeedBoundaryTests.test_qisha_expiry_keeps_real_full_mirage_shaqi_speed_and_back_contribution',
                    'static.skill_semantics.test_bianfu_speed_boundaries.BianfuSpeedBoundaryTests.test_shaqi_condition_loss_keeps_qisha_walk_bonus_and_restores_only_back',
                    'static.skill_semantics.test_bianfu_speed_boundaries.BianfuSpeedBoundaryTests.test_scene_reset_does_not_send_old_speed_to_new_scene',
                    'static.skill_semantics.test_bianfu_speed_boundaries.BianfuSpeedBoundaryTests.test_qisha_expiry_restores_speed_while_real_basic_pending_and_moving',
                    'static/skill_semantics/test_bianfu_entry_integration.BianfuPublicEntryTests.test_actual_qisha_cancel_controls_and_profile_change_removes_remaining_speed',
                    'static/skill_semantics/test_bianfu_entry_integration.BianfuPublicEntryTests.test_source_control_unknown_never_invents_qisha_cooldown_reduction',
                    'static.combat.test_bianfu_semantics.BianfuTests.test_qisha_reduces_cd_only_when_not_controlled'],
                production_test_count=15,
                verified_scope=[
                    '原诀要19005200以自身为目标施放17103201，命中同层2000厘米处的敌人并降低仇恨，2001厘米处仇恨保持原值。',
                    'Actual typed Entry projects native171214 SpeedWalk x1.5 from the exact Roles DA3 baseline, preserves backward speed, and does not multiply the already projected speed twice.',
                    'The original owner poll restores that exact baseline at the five-second LOCAL deadline in the same Store transaction; Store failure preserves the Buff/projection and the next poll retries once.',
                    'Death removes the owned speed marker and native Buff, restores only the cached original DA3 baseline in the same Store transaction, does not revive or refund resources, and retries unchanged after a Store failure.',
                    'Canceling the shield leaves the five-second speed active; switching the selected Knack removes the owned Buff and restores the baseline.',
                    'Expiry and condition loss recompute composite speed while preserving a separately owned full-Shenshi speed lease; scene reset does not send an old-scene packet, and expiry remains serviceable during a pending basic phase and observed movement.',
                    'The real temporary World owner transaction applies the explicit LOCAL 0.5 threat multiplier once and a failed Store installs neither Buff nor threat.',
                    'The existing Bianfu cooldown owner reduces its cooldown by5 seconds only when the source says the caster is not controlled; unknown control state does not receive an invented reduction.'],
                remaining_boundaries=[
                    'The speed lease and the threat multiplier are explicit LOCAL rules. The physical long description only names the threat effect.',
                    'Native client movement response and complete multiplayer enemy threat/retargeting parity are not verified.'],
                runtime_gap='The owned Buff and actual Entry-to-DA3 speed lifecycle are offline verified; live movement response and full multiplayer threat behavior remain open.')
        elif row['feature_id']=='knack.51004':
            row.update(status='offline_verified_production',
                description=next(option['szKnackTips']for option in options if option['iKnackID']==51004),
                actual_runtime_status='actual_owner_poll_periodic_drain_literal_heal_threshold_and_store_retry_verified_live_client_open',
                test='static/skill_semantics/test_bianfu_entry_integration.py::BianfuPublicEntryTests.test_actual_pojun_poll_debits_once_and_failed_store_is_retryable',
                production_tests=[
                    'static/skill_semantics/test_bianfu_entry_integration.BianfuPublicEntryTests.test_actual_pojun_poll_debits_once_and_failed_store_is_retryable',
                    'static/skill_semantics/test_bianfu_local_bridge.LocalBridgeWorldTests.test_pojun_first_tick_at_one_second_and_elapsed_gap_cannot_burst',
                    'static/skill_semantics/test_bianfu_local_bridge.LocalBridgeWorldTests.test_fifth_tick_real_io_failure_preserves_hp_resource_due_and_retry_once',
                    'static/skill_semantics/test_bianfu_entry_integration.BianfuPublicEntryTests.test_expiry_removes_shield_without_wuqu_refund_or_control',
                    'static/skill_semantics/test_bianfu_local_effects.LocalBianfuEffectsTests.test_policy_separates_native_source_and_local_relationships'],
                production_test_count=5,
                verified_scope=[
                    'The actual public Entry poll spends Shenshi once per accepted one-second tick, heals2% maximum HP at the described cumulative10% spend threshold, expires its recovery Buff, and retries a failed fifth-tick Store without duplicate drain or heal.',
                    'The visible Knack description supplies the cumulative10%-spent to2%-HP relationship; the offline policy explicitly supplies the otherwise-unspecified per-second drain rate as LOCAL2% of opening maximum Shenshi.'],
                remaining_boundaries=[
                    'The captured native171091 recovery Buff has no executable callback; its periodic behavior is the offline owner policy.',
                    'The visible description omits the numeric per-second Shenshi drain rate, so LOCAL2% of opening maximum per accepted tick remains an explicit approximation.',
                    'Native client recovery Buff visuals and live client behavior remain unverified.'],
                runtime_gap='Actual offline owner periodic drain, literal cumulative healing, expiry, and Store retry are verified; drain rate is explicitly LOCAL and native client behavior remains open.')
        elif row['feature_id']=='black.area':
            row.update(status='offline_verified_production',actual_runtime_status='public_frontal_rectangle_verified',
                production_tests=['static.skill_semantics.test_wudu_description_contract.WuduDescriptionTests.test_black_ordinary_and_three_knacks_rectangle_edges_at_impact'],
                production_test_count=1,runtime_gap='七杀的替换宽度使用本地400厘米，原行未恢复该数值。')
        elif row['feature_id']=='knack.50203':
            row.update(status='offline_verified_production',actual_runtime_status='npc_damage_and_absence_of_periodic_damage_verified',
                production_tests=['static.skill_semantics.test_wudu_description_contract.WuduDescriptionTests.test_black_qisha_deals_twenty_percent_more_to_each_npc_without_later_ticks',
                                  'static.skill_semantics.test_career_periodic_owner.PeriodicOwnerTests.test_wudu_black_legacy_records_clear_without_periodic_damage',
                                  'static.skill_semantics.test_career_image_periodic.RemotePeriodicTests.test_wudu_black_remote_primary_never_creates_periodic_request',
                                  'static.skill_semantics.test_wudu_black_duel.BlackMistDuelTests.test_ordinary_and_qisha_equal_player_damage_with_one_receiver_knockdown'],
                production_test_count=4,runtime_gap='已核实本地双连接单挑与怪物结算。客户端动画仍待实机验收。')
        elif row['feature_id']=='knack.50204':
            row.update(status='partially_verified',actual_runtime_status='stationary_npc_and_one_player_verified',
                production_tests=['static.skill_semantics.test_wudu_description_contract.WuduDescriptionTests.test_black_stationary_forms_use_original_windup_and_only_qisha_boosts_npc_damage',
                                  'static.skill_semantics.test_wudu_black_duel.BlackMistDuelTests.test_pojun_requires_broken_dingli_and_keeps_the_original_cast_time'],
                production_test_count=2,runtime_gap='已去除目录短说明的固定增伤、额外前摇和无条件击倒。长说明的多人倍率及战场结算尚待核实。')
        elif row['feature_id']=='knack.50402':
            row.update(status='offline_verified_production',actual_runtime_status='original_landing_radius_and_hit_knockup_verified',
                production_tests=['static.skill_semantics.test_career_feique_landing.LandingTests.test_wuqu_original_radius_reaches_six_metres_and_knocks_up_only_on_hit',
                                  'static.skill_semantics.test_career_feique_landing.LandingTests.test_production_public_poll_wuqu_hits_at_six_metres_and_misses_one_centimetre_farther',
                                  'static.skill_semantics.test_wudu_description_contract.WuduDescriptionTests.test_feique_wuqu_private_landing_respects_original_radius'],
                production_test_count=3,runtime_gap='普通及武曲落地原半径600厘米；武曲击飞动画待实机验收。')
        elif row['feature_id']=='knack.50403':
            row.update(status='offline_verified_production',actual_runtime_status='public_npc_single_and_multi_target_damage_verified',
                production_tests=['static.skill_semantics.test_wudu_description_contract.WuduDescriptionTests.test_feique_actual_single_qisha_and_pojun_damage_counts'],
                production_test_count=1,runtime_gap='客户端实机与玩家受方仍待验收。')
        elif row['owner']=='new':
            row['test']='static/skill_semantics/test_wudu_mechanics.py::WuduTests.test_feature_'+row['feature_id'].replace('.','_')
        elif row['owner']=='native_bianfu_local_bridge':
            raise AssertionError('Unscoped Bianfu feature needs explicit owner evidence')
        elif row['owner']=='native_wudu_dungeon_policy_pending':
            row['status']='policy_gap_not_implemented'
            row['test']='static/skill_semantics/test_wudu_mechanics.py::WuduTests.test_boss_or_player_extra_recovery_is_passed_to_the_tracking_owner'
        else:row['test']='existing owner suites; not counted as new pure-mechanic implementation'
    roots=[dict(root=r['root_skill_id'],name=r['name'],description_original=r['description_original'],
                features=[f['feature_id']for f in features if f['root']==r['root_skill_id']])for r in career['skills']]
    from static.skill_semantics.physical_knack_descriptions import physical_description
    decorators=json.loads((CORE/'static/knack/deco_groups.json').read_bytes())
    tails=json.loads((CORE/'static/skill_semantics/knack_tail_material.json').read_bytes())['rows']
    forms=[]
    for r in options:
        feature='knack.'+str(r['iKnackID']);matched=[f for f in features if f['feature_id']==feature]
        assert len(matched)==1
        forms.append(dict(knack_id=r['iKnackID'],deco_group=r['iSkillDecoID'],name=r['szKnackName'],
                          description_original=r['szKnackTips'],feature=feature,status=matched[0]['status'],
                          **physical_description(r,decorators,tails)))
        if r['iKnackID'] in (50404,50604,51003):matched[0]['description']=forms[-1]['original_detailed']
    tree=ast.parse((CORE/'native_wudu_mechanics.py').read_text('utf8'));actions=set();modifiers=set()
    for n in ast.walk(tree):
        if not isinstance(n,ast.Call):continue
        if isinstance(n.func,ast.Attribute)and n.func.attr in('action','modify')and n.args and isinstance(n.args[0],ast.Constant):
            (actions if n.func.attr=='action'else modifiers).add(n.args[0].value)
        elif isinstance(n.func,ast.Name)and n.func.id=='_source_action'and len(n.args)>2 and isinstance(n.args[2],ast.Constant):actions.add(n.args[2].value)
    paths=['static/skill_semantics/test_wudu_shadow_duel.py','native_wudu_advanced.py','native_dungeon_damage.py','native_wudu_blood_area.py','native_career_drinking_owner.py','native_career_phase_bridge.py',
           'static/skill_semantics/test_wudu_structured_battlefield_lifetime_20261126.py',
           'static/skill_semantics/test_wudu_player_vulnerability.py','native_wudu_mechanics.py','native_wudu_dungeon.py','native_career_mechanic_state.py',
           'native_wudu_soul_shared.py','native_career_wudu_tracking.py','native_career_effects.py',
           'native_career_target_conditions.py','native_longshou_party.py','native_longshou_party_combat.py',
           'native_career_incoming.py','static/skill_semantics/test_wudu_mechanics.py',
           'static/skill_semantics/test_career_wudu_tracking.py',
           'static/skill_semantics/test_wudu_description_contract.py',
           'static/skill_semantics/test_wudu_soul_shared.py','native_career_tick_owner.py',
           'native_career_speed_owner.py','native_career_damage_modifiers.py',
           'native_career_action_owner.py',
           'native_wudu_description_source.py','native_career_periodic_owner.py',
           'static/skill_semantics/test_career_periodic_owner.py','static/skill_semantics/test_career_image_periodic.py',
           'static/skill_semantics/wudu_black_original_20261127.json','static/skill_semantics/test_wudu_black_duel.py',
            'static/skill_semantics/wudu_feique_pojun_original_20261127.json','native_world_mob_runtime.py',
             'native_wudu_feique_ground.py','static/skill_semantics/test_wudu_feique_player_area.py','native_entry_world.py','native_player_combat_transfer.py','native_skill_event_modifiers.py','native_career_primary_batch.py',
            'native_basic_attack_motion.py','native_wudu_fusion.py','native_career_wudu_baohun.py',
           'native_player_combat_zhenwu_area.py','native_player_combat_wudu_soul.py','native_skill_facts.py','native_career_motion_owner.py',
           'static/skill_semantics/test_player_combat_session.py','static/skill_semantics/test_career_motion_rebase.py',
           'native_player_combat_skills.py','native_player_combat_wudu.py','native_player_combat_phase.py',
           'native_player_combat_control.py','native_player_combat_relation.py','native_player_combat_receiver.py',
           'native_player_combat_damage.py','native_player_combat_service.py','native_player_combat_incoming.py',
           'native_player_combat_heguang.py','native_gameplay.py','native_career_feique_landing.py',
           'native_dungeon_runtime.py','native_career_dedicated_bridge.py','world_mob_targeting.py',
           'static/skill_semantics/test_career_feique_landing.py',
           'native_wudu_bianfu.py','native_bianfu_effects.py','native_bianfu_entry.py',
           'native_bianfu_local_bridge.py','native_career_speed_runtime.py','native_entry_skills.py',
           'static/combat/test_bianfu_semantics.py',
           'static/skill_semantics/test_bianfu_local_effects.py',
            'static/skill_semantics/test_bianfu_speed_projection.py',
            'static/skill_semantics/test_bianfu_speed_boundaries.py',
           'static/skill_semantics/test_bianfu_entry_integration.py',
           'static/skill_semantics/test_bianfu_local_bridge.py',
           'static/skill_semantics/test_wudu_fusion_contract.py',
           'static/skill_semantics/test_wudu_bianfu_matrix.py',
           'static/skill_semantics/build_wudu_feature_matrix.py',
           'static/skills/description_lua_audit.json','static/knack/catalog.json',
           'static/knack/deco_groups.json','static/skill_semantics/knack_tail_material.json',
           'static/skill_semantics/physical_knack_descriptions.py',
           'static/skill_semantics/career_contract_inventory.json']
    return dict(schema='full-wudu-description-feature-matrix-v1',career=5,
        source_status='pure-feature-matrix-with-scoped-shared-npc-production-evidence-not-live-tested',
        candidate_flags_scope='Legacy candidate flags describe the pure evaluator/generator only; scoped production integration evidence is recorded per feature, not a full-career completion claim.',
        principal_roots=15,current_knack_forms=18,
        feature_count=len(features),new_pure_feature_cases=sum(r['owner']=='new'for r in features),
        pure_suite_tests=80,pure_suite_elapsed_seconds=1.936,
        runtime_executed_by_this_candidate=False,real_store_writes=False,production_source_edits=False,
        existing_owner_source_edits=False,source_sha256={r:hashlib.sha256((CORE/r).read_bytes()).hexdigest()for r in paths},
        roots=roots,knack_forms=forms,features=features,local_policy=w.POLICY_VALUES,
        required_action_adapters=sorted(actions),required_modifier_adapters=sorted(modifiers),
        delegation_contract=dict(Tracking='actual actor/scope owned mark ->prepare_consume ->same Store with damage/resources ->commit_consume and cancel expiry; no20% credit here',
            Bianfu='retain sole shield/CD/custom0/35% owner; bianfu_operation=open alone enables proposed retreat/immunity',
            Chuanfeng='sole existing successful-hit/fast-roll resource owner',XP='sole existing500 threshold/cost and authoritative area owner',
            Feique='sole existing50% entry charge and900ms landing owner; whiff quote requires actual paid_costs receipt',
            Drinking='existing_effects=wudu_blood_execute avoids doubled base projection; source-bound force_crit uses the career damage modifier path'),
        remaining=[
            'Every new pure effect needs its matching trusted owner action/modifier adapter and end-to-end route tests.',
            'Original hidden/control animation mapping and safe ground pull/retreat remain owner responsibilities, not arbitrary client grants.',
            'Five-second stealth and three real-entry awareness extensions are covered by test_wudu_description_contract.py; client stealth visuals and live PvP qinggong lock remain unverified.',
            'Legacy Entry.apply_transition broad20% recovery must be replaced by the unique Tracking consumption receipt.',
            'Ordinary soul settlement uses LOCAL20%; verified head or signed player uses LOCAL30%; original recovery values remain unknown and unknown target class earns no bonus.',
            'Soul/bleed source actions must be quoted with original target scope/generation, cost receipt and one Store; no independent DOT timer or early namespace install.',
            'Data rows, action plans and unit passes do not establish native visual/runtime completion.'])


if __name__=='__main__':
    result=build();path=CORE/'static/skill_semantics/wudu_full_feature_matrix.json'
    path.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({k:result[k]for k in('principal_roots','current_knack_forms','feature_count','new_pure_feature_cases','pure_suite_tests')},ensure_ascii=False))
