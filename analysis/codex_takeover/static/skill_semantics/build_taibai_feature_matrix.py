"""Join Taibai roots/forms to current production evidence and explicit gaps."""
from datetime import datetime
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
import native_taibai_mechanics as t


BASE={
 t.TIANFENG:[('five_original_stages','existing_sequence_and_motion_owner','phase ordinal/original permission'),
             ('suppression_then_final_airborne','new_control_request','owner immunity/Boss/control renderer'),
             ('complete_sequence_sword1','new_owned_once_state','actual ordinal5 or sequence_complete; combo_id across inputs'),
             ('empowered_total2_and_cd1_1_1_1_2.5','new_before_damage_proposal','actual phase quote/CD renderer')],
 t.WUHEN:[('counter3sec_and_sword1_each','new_owned_status_incoming_proposal','fresh distance/counterable/attacker/actual hit; incoming cancel renderer'),
          ('counter_while_suppressed','new_cleanse_request','existing suppression admission and control renderer'),
          ('consume_empower_four_named_roots','new_cast_lease_state','same accepted cast/sequence scope')],
 t.CANGLONG:[('base_motion_dingli_area','existing_motion_damage_and_receiver_control_owners','original motion, area and defender states'),
             ('wind_range500_for3sec','new_confirmed_hit_status','range renderer before admitted Fenglei'),
             ('yuluo_stage2_factor1.5_for1sec','new_confirmed_hit_status_and_modifier','same owned phase before quote'),
             ('owned_longzhu_speed50_for5sec','new_conditional_action','authenticated earned Longzhu roots, speed renderer')],
 t.YUNTAI:[('original_three_segments','existing_basic_combo_owner','true segment ordinal/sequence identity'),
           ('third_hit_sword1','new_once_state','confirmed third hit'),
           ('huifeng_cd_minus1_1_2','new_once_per_segment_cd_actions','CD renderer; multi-target does not duplicate')],
 t.FEIYAN:[('spend_all_sword_2_3_4_6_11_hits','new_resource_proposal_and_bounded_sequence_request','schedule original authorized actual phases; no new hidden skill permission'),
           ('cd_minus1sec_each_sword','new_cd_action','accepted root CD renderer'),
           ('same_target_repeat25percent','new_per_target_phase_attempt_state','install before_damage namespace only after successful phase transaction, including miss'),
           ('wuhen_each_phase_area','new_area_sequence_flag','quote every actual eligible area target through existing owner'),
           ('owned_longzhu_finish_dingli12','new_conditional_action','earned Longzhu fact, actual last phase, Dingli renderer')],
 t.FENGLEI:[('base_pass_through','existing_motion_damage_owner','Ground-checked pass-through and original 1002 movement restraint on both actors'),
            ('cast_sword1','new_resource_proposal','after actual admission, no duplicate existing cost/gain'),
            ('wuhen_range500_pressure2_fast_chain','new_cast_state_and_requests','Verified range and control, local x0.5 for action hold and outgoing group zero'),
            ('target_hp_le20_damage2_and_forcecrit','new_or_delegate_ownership_checked_modifier','Original 20/24/30 percent gates, active group 151110 exclusion, critical on hit only'),
            ('elite_execute_heal_xp_cd','new_once_per_actual_target_proposal','Elite kill independent of HP threshold, local heal 10 percent and XP 50')],
 t.HUIFENG:[('base_dingli_area','existing_damage_area_owner','actual phase and eligible targets'),
            ('cast_sword1','new_resource_proposal','accepted root once'),
            ('owned_longzhu_defense410_each6sec','new_conditional_action','owned Longzhu and temporary stat renderer')],
 t.POXUE:[('base_damage','existing_quote_owner','exact authorized row'),
          ('slow30_disable_qinggong_control3sec','new_target_status_request','target status renderer with immunity checks'),
          ('player_external_defense_minus10percent15sec','new_target_stat_request','explicit target_is_player, temporary stats'),
          ('wuhen_fill_sword_seal4sec','new_cast_pool_and_control_request','exact committed empowerment, owner seal renderer')],
 t.YULUO:[('two_original_phases_base_dingli','existing_sequence_damage_owner','original child selection dimensions and offset'),
          ('cast_sword1','existing_cost_operation_owner','archived first cast CostExtraFunc; same store as payment'),
          ('stage2_single_target_factor1.5','new_before_damage_modifier','actual target_count, not selected-RID boolean'),
          ('canglong_stage2_extra1.5','new_status_multiplier','true one-second hit-created window'),
          ('owned_longzhu_target_hit_minus15percent4sec','new_conditional_action','owned Longzhu, target stat renderer')],
 t.YANXIA:[('all_other_taibai_cd_reset','new_learned_root_cd_actions','CD renderer including known aliased native CD IDs'),
           ('neixi_restore240','new_resource_restore_request','UNRESOLVED native Neixi mapping; never substitutes MP or Dingli3')],
 t.YANHUI:[('original_backstep','existing_motion_owner','terrain/physical backend path'),
           ('suppression_airborne_dingli_cleanse','new_control_cleanse_request','original control-status admission/removal renderer'),
           ('spend_all_sword','new_resource_proposal','accepted cast once, unless selected Wuqu')],
 t.PASSIVE:[('external_attack_plus2percent_each_sword','new_temporary_exact_component_request','external component only, no saved profile change'),
            ('crit_plus1percent_each_sword','new_probability_modifier','actual current sword; shared event crit cap policy')],
 t.XP:[('owned_xp_cost_and_multi_area_damage','existing_entry_and_xp_owner','do not repeat costs or grant extra XP/children')],
}

for cloud_root in t.CLOUD_BODY_ROOTS:
 BASE[cloud_root].append(('cloud_body_verified_low_air','new_original_air_and_ground_proof_gate','原表300厘米，客户端位移待验' if cloud_root==t.CANGLONG else '本地250厘米，客户端位移待验'))

FORMS={
 16108100:[('cooldown_minus1sec','existing_original_scalar_tail','武曲保留原20毫秒读条，调息由6000毫秒缩短到5000毫秒')],
 16108200:[('non_player_damage_total2','new_before_damage_modifier','NPC damage factor 2, player factor 1'),('only_non_player_hits_reduce_feiyan_1s','new_once_per_cast_cd_action','one or more NPC hits and zero committed player hits')],
 16108300:[('multiple_player_hits_cd_minus1_each_max5','new_once_per_cast_cd_action','at least two committed player hits per cast')],
 16113100:[('earlier_second_segment','new_original_gcd_request','source16113100 groups0/9 lengths600/500'),('second_exactly_one_player_sword_plus1','new_once_resource_gain','second stage, exactly one committed player hit including mixed groups')],
 16113200:[('second_damage_plus35percent','existing_scalar_or_new_fallback','phase_scalar_groups/profile plans prevent double1.35')],
 16113300:[('stage2_any_count_factor1.5','new_before_damage_modifier','real ordinal2'),('original_range_additions','existing_original_scalar_selection','400cm for stage one and 200cm for stage two from the original decorators'),('first_multi_player_armor','new_conditional_request','true player count>1; local2sec'),('second_player_count_damage','new_count_modifier','true player count; local+10percent each additional player')],
 16107100:[('range_plus200cm','existing_original_tail_distanceMax','preserve source declaration once'),('broken_target_suppression','new_conditional_control_request','confirmed broken target; local two seconds')],
 16107200:[('superarmor_hit_one_extra_within7sec','new_finite_recast_state','known superarmor and real hit; extra hit cannot reopen window'),('npc_sword_momentum_stack30','new_confirmed_hit_state','Buff 160003 stacks up to 30 on confirmed NPC hits before expiry, local 30 seconds'),('30stack_large_hit','new_consumed_cast_modifier','Buff 160003 restricts the bonus to non-player targets, local x3 damage')],
 16107300:[('execute_area','new_area_quote_request','real drinking hit, every owned target independently validated; local500cm'),('execute_fill_sword_reset_wuhen_yanhui','new_once_resource_cd_proposal','does not require kill; no duplicate underlying drinking')],
 16103100:[('dingli_damage_plus50percent','new_before_damage_modifier','one conditional modifier on the actual NPC hit'),('hit_cd_minus2sec','new_once_cd_action','confirmed hit once per cast'),('original_shorter_gcd','new_original_gcd_request','groups0/9 lengths400/300, no guessed wire IDs')],
 16103200:[('npc_hit_reset_fenglei','new_conditional_cd_action','known target_is_player=False')],
 16103300:[('damage_total3','existing_scalar_or_new_fallback','prove actual phase projection; no root/child double multiplier'),('return_to_saved_origin','new_exact_behavior_and_return_requests','source16103301 behavior161030/ST_TYPE1; terrain owner validates saved origin; local.8s fallback')],
 16112100:[('retain_up_to_two_sword','new_resource_proposal','min(current sword, 2)'),('evade_until_landing_or_attack','new_owned_incoming_hit_override','issued retreat movement before first Air, then observed flight until landing or a successful attack')],
 16112200:[('nearby_threat_reduce','new_request','local-50percent, owner enemy registry')],
 16112300:[('uncontrolled_cd_minus20sec','new_conditional_cd_action','known controlled=False; unknown does not grant')],
 16122100:[('20sec_single_extra_counter_1_5sec_without_empowerment','new_finite_recast_state','actual recast at 19.9s, cutoff at 20s, 1.5s counter only; original CD preserved'),('extra_cannot_remove_suppression','new_admission_check','controlled fact required')],
 16122200:[('empowered_tianfeng_boss_total4','new_conditional_modifier','known Boss; total4 replaces base2, not8')],
 16122300:[('empowered_feiyan_control_immune','new_sequence_scoped_request','finite cast lease/end/reset cleanup'),('double_hit_count','new_bounded_sequence_request','only original authorized phases, no client hidden permission'),('repeat_same_target10percent','new_per_target_phase_state','same accepted cast and actual phase ordinal')],
}


def entries(spec):
    return [dict(feature=feature,logic_owner=owner,
                 proposal_status='implemented_in_new_pure_module'if owner.startswith('new_')else'delegated_to_existing_source_owner',
                 actual_runtime_status='requires_shared_owner_integration_and_manual_acceptance',
                 remaining_boundary=boundary)for feature,owner,boundary in spec]


CURRENT_CONTRACT=Path(__file__).with_name('taibai_description_contract_current_20261127.json')


def main(contract_path=CURRENT_CONTRACT):
    path=ROOT/'static/skill_semantics/career_contract_inventory.json'
    d=json.loads(path.read_bytes());career=next(c for c in d['careers']if c['career_id']==1)
    contract_path=Path(contract_path).resolve()
    contract=json.loads(contract_path.read_text('utf8'))
    contract_roots={r['root']:r for r in contract['roots']}
    contract_forms={r['group']:r for r in contract['knack_options']}
    skills=[];forms={}
    for skill in career['skills']:
        sid=skill['root_skill_id'];evidence=contract_roots[sid]
        assert evidence['executed_production_tests']
        production_tests=list(evidence['executed_production_tests'])
        tianfeng_original=evidence.get('supplemental_verification',{}).get('tianfeng_original_chain_control')
        tianfeng_groups=evidence.get('supplemental_verification',{}).get('tianfeng_public_groups')
        if sid==t.TIANFENG and tianfeng_original is None:
            production_tests.append('static.skill_semantics.test_taibai_current_description.CurrentDescriptionTests.test_actual_empowered_tianfeng_releases_without_contact_still_reduce_feiyan')
        root_boundaries=list(evidence['boundaries'])
        features=entries(BASE[sid])
        for feature in features:
            feature.pop('remaining_boundary')
            feature.update(actual_runtime_status='offline_production_evidence_recorded',
                           production_tests=production_tests,
                           remaining_boundaries=evidence['boundaries'])
            if feature['feature'] in ('original_three_segments','two_original_phases_base_dingli'):
                feature.update(evidence['supplemental_verification']['input_defender']['features'][feature['feature']])
                if sid==t.YUNTAI:
                    feature['production_tests']=sorted(set(feature['production_tests']+evidence['supplemental_verification']['jianlv_area']['test_ids']))
                    feature['remaining_boundaries']=evidence['boundaries']
                continue
            if sid==t.FENGLEI and feature['feature']=='wuhen_range500_pressure2_fast_chain':
                feature.update(evidence['supplemental_verification']['fenglei_chain']['features'][feature['feature']])
                feature['production_tests']=sorted(set(feature['production_tests']+evidence['supplemental_verification']['qisha_cast']['test_ids']))
                continue
            if sid==t.FENGLEI and feature['feature'] in ('target_hp_le20_damage2_and_forcecrit','elite_execute_heal_xp_cd'):
                feature.update(evidence['supplemental_verification']['fenglei_drinking']['features'][feature['feature']])
                continue
            if sid==t.HUIFENG and feature['feature']=='base_dingli_area':
                feature['actual_runtime_status']='npc_duel_public_shared_offset_circle_actor_and_monster_states_verified_client_open'
            if sid==t.TIANFENG:
                feature['actual_runtime_status']='npc_duel_public_war_original_manual_inputs_verified_client_open'
                if tianfeng_original and feature['feature']=='five_original_stages':
                    feature['actual_runtime_status']='npc_duel_original_manual_continuation_verified_client_open'
                    feature['remaining_boundaries']=([tianfeng_groups['boundary']] if tianfeng_groups
                                                    else tianfeng_original['boundaries'][1:])
                if tianfeng_original and feature['feature']=='suppression_then_final_airborne':
                    feature['actual_runtime_status']='npc_duel_shared_original_defender_statuses_verified_client_open'
                    feature['remaining_boundaries']=tianfeng_original['boundaries'][:1]
            if feature['feature']=='player_external_defense_minus10percent15sec':
                feature['actual_runtime_status']='duel_and_public_guildwar_followup_defense_consumer_verified_client_open'
                feature['production_tests']=production_tests
                feature['remaining_boundaries']=['双连接切磋受方Store及公共帮战第三方后续攻击外防消费已覆盖；其他PvP模式和客户端外防表现未验收。']
            elif feature['feature']=='counter_while_suppressed':
                feature['actual_runtime_status']='supported_control_consumers_verified_player_source_open'
            elif feature['feature']=='slow30_disable_qinggong_control3sec':
                feature['actual_runtime_status']='npc_and_duel_player_speed_lightness_control_output_verified_client_open'
                feature['remaining_boundaries']=['双连接切磋减速包、轻功拒绝与到期恢复、禁控制但保留伤害已覆盖；其他PvP模式及客户端实际移动、轻功和控制动作未验收。']
            elif feature['feature']=='wuhen_fill_sword_seal4sec':
                feature['actual_runtime_status']='npc_and_duel_player_seal_consumer_verified_client_open'
                feature['remaining_boundaries']=['双连接切磋封穴阻止施放和移动、免疫抵抗已覆盖；其他PvP模式及客户端控制动作未验收。']
            elif sid==t.CANGLONG:
                feature['actual_runtime_status']='npc_duel_public_war_original_area_hit_effects_verified_client_open'
                if (feature['feature']=='base_motion_dingli_area'
                    and 'canglong_defender' in evidence['supplemental_verification']):
                    feature['actual_runtime_status']='npc_public_shared_and_duel_geometry_and_control_verified_client_open'
            elif sid==t.FEIYAN:
                feature['actual_runtime_status']='npc_duel_public_war_feiyan_sequence_verified_client_open'
            elif sid==t.XP:
                feature['actual_runtime_status']='npc_duel_public_war_xiaoye_league_xp_sequence_verified_client_open'
            elif 'low_air' in feature['feature']:
                feature['actual_runtime_status']='server_production_verified_low_air_client_open'
            if feature['feature']=='cloud_body_verified_low_air':
                feature['actual_runtime_status']=('npc_and_duel_verified_original300_client_open' if sid==t.CANGLONG
                                                  else 'npc_and_duel_verified_local250_client_open')
                feature['production_tests']=evidence['supplemental_verification']['air_limits']['height_tests']
                feature['remaining_boundaries']=[b for b in evidence['boundaries'] if b.startswith(('低空上限250厘米','苍龙出水的原离地上限'))]
            elif feature['feature']=='base_pass_through':
                feature.update(evidence['supplemental_verification']['fenglei_bind']['features'][feature['feature']])
                feature['production_tests']=sorted(set(feature['production_tests']+evidence['supplemental_verification']['qisha_cast']['test_ids']))
        result=evidence['result']
        skills.append(dict(root=sid,name=skill['name'],description_original=skill['description_original'],
                           production_result=result,production_tests=production_tests,
                           remaining_boundaries=root_boundaries,features=features,
                           supplemental_verification=evidence.get('supplemental_verification',{})))
        for key,value in skill.items():
            if 'knack'in key and isinstance(value,list):
                for option in value:forms[option['decorator_group_id']]=option
    for option in d['unbound_knack_options']:
        if option['career']==1:forms[option['decorator_group_id']]=option
    assert len(skills)==13 and len(forms)==18 and set(forms)==set(FORMS)
    options=[]
    for gid,option in sorted(forms.items()):
        evidence=contract_forms[gid]
        assert evidence['executed_production_tests']
        production_tests=list(evidence['executed_production_tests'])
        features=entries(FORMS[gid])
        runtime_status=evidence['status']
        remaining_boundaries=evidence.get('boundaries') or []
        if gid==16113300:
            runtime_status='duel_and_public_player_hit_range_damage_and_armor_verified_client_open'
            remaining_boundaries=evidence['boundaries']
        for feature in features:
            feature.pop('remaining_boundary')
            if gid==16107300:
                feature.update(evidence['supplemental_verification']['fenglei_drinking']['features'][feature['feature']])
                feature['production_tests']=sorted(set(feature['production_tests']+evidence['supplemental_verification']['feiyan_fenglei']['test_ids']))
                continue
            if gid==16107200:
                feature.update(actual_runtime_status=runtime_status,
                               **evidence['supplemental_verification']['jianshi']['features'][feature['feature']])
                if feature['feature']=='superarmor_hit_one_extra_within7sec':
                    feature['production_tests']=sorted(set(feature['production_tests']+evidence['supplemental_verification']['qisha_cast']['test_ids']))
                continue
            if feature['feature']=='retain_up_to_two_sword':
                feature.update(actual_runtime_status='npc_and_duel_consumer_verified',production_tests=production_tests,
                               remaining_boundaries=[])
                continue
            if feature['feature']=='evade_until_landing_or_attack':
                feature.update(actual_runtime_status=runtime_status,
                               production_tests=sorted(set(evidence['supplemental_verification']['yanhui_evade']['test_ids']+
                                                           evidence['supplemental_verification']['yanhui_launch']['test_ids']+
                                                           evidence['supplemental_verification']['yanhui_actor']['evade_test_ids']+
                                                           evidence['supplemental_verification']['yanhui_tag']['test_ids'])),
                               remaining_boundaries=evidence['boundaries'])
                continue
            if (feature['feature']=='return_to_saved_origin'
                and (prefetch:=evidence.get('supplemental_verification',{}).get('canglong_pojun_return_preparation'))):
                feature.update(actual_runtime_status='npc_public_shared_and_duel_return_preparation_verified_client_open',
                    production_tests=sorted(set(production_tests+prefetch['test_ids'])),
                    remaining_boundaries=remaining_boundaries)
                continue
            if feature['feature']=='original_shorter_gcd':
                feature.update(actual_runtime_status='public_and_dungeon_followup_gcd_verified_client_open',
                    production_tests=[test for test in production_tests if 'canglong_shared_group' in test or
                                      'canglong_failed_payment' in test or 'canglong_wuqu_releases' in test],
                    remaining_boundaries=['公共地图和话本的受理时点已核对。客户端从按键到动作切换的时间待实测。'])
                continue
            feature.update(actual_runtime_status=runtime_status,
                           production_tests=production_tests,
                           remaining_boundaries=remaining_boundaries)
        options.append(dict(group=gid,option_id=option.get('knack_id'),name=option['name'],
            description_original=evidence['original_description'],description_source=evidence['description_source'],
            legacy_short_description=option['description_original'],actual_runtime_status=runtime_status,
            production_tests=production_tests,features=features,
            behavior_source_evidence=evidence.get('behavior_source_evidence'),
            buff_and_decorator_source_evidence=evidence.get('buff_and_decorator_source_evidence'),
            supplemental_verification=evidence.get('supplemental_verification',{})))
    source_files=['native_career_action_owner.py','native_player_combat_fenglei_area.py','native_taibai_fenglei_mixed.py','static/skill_semantics/test_player_combat_fenglei_lifecycle.py','static/skill_semantics/test_player_combat_fenglei_mixed.py','static/skill_semantics/test_player_combat_taibai_wuhen_control.py','static/skill_semantics/test_player_combat_taibai_yanhui.py','static/skill_semantics/test_player_combat_taibai_yanhui_knacks.py','native_skill_facts.py','native_career_motion_owner.py','native_first_jump.py','static/skill_semantics/test_taibai_cloud_body.py','static/skill_semantics/test_shendao_cloud_body.py','static/skill_semantics/test_gaibang_cloud_body.py','static/skill_semantics/test_native_air_fact.py','static/skill_semantics/test_player_combat_taibai_xp.py','static/skill_semantics/test_player_combat_session.py','native_taibai_player_feiyan.py','native_entry_world.py','native_career_description_selection.py','native_career_primary_batch.py','native_career_phase_bridge.py','native_career_effects.py','native_career_sequence_immunity.py','static/skill_semantics/test_player_combat_taibai_feiyan.py','native_taibai_player_tianfeng.py','native_career_tick_owner.py','static/skill_semantics/test_player_combat_taibai_canglong.py','native_player_combat_weiming.py','native_career_manual_groups.py','native_player_combat_service.py',
                  'static/skill_semantics/test_player_combat_taibai_tianfeng.py','native_taibai_mechanics.py','native_career_mechanic_state.py',
                  'static/skill_semantics/test_taibai_mechanics.py',
                  'static/skill_semantics/test_player_combat_taibai_area.py','static/skill_semantics/test_player_combat_taibai_huifeng.py',
                  'static/skill_semantics/test_player_combat_taibai_ordinary_area.py',
                  'static/skill_semantics/test_player_combat_taibai_rain_longzhu.py',
                  'native_career_incoming.py',
                  'static/skill_semantics/test_player_combat_taibai_yuntai.py',
                  'static/skill_semantics/test_player_combat_taibai_rain_many.py',
                  'static/skill_semantics/knack_tail_material.json',
                  'static/skill_semantics/test_taibai_current_description.py',
                  'native_taibai_player_fenglei.py','native_taibai_fenglei_motion.py','native_player_combat_incoming.py','native_player_combat_receiver.py',
                  'static/skill_semantics/test_taibai_fenglei_motion.py',
                  'static/skill_semantics/test_school_single_motion.py',
                  'static/skill_semantics/audit_school_single_motion_source.py',
                  'static/skill_semantics/test_taibai_fenglei_walk.py',
                  'static/skill_semantics/audit_taibai_fenglei_behavior_source.py',
                  'static/skill_semantics/audit_taibai_yanhui_buff_source.py',
                  'static/story_xueyi_tutorial_buff_resolution.py',
                  'static/skill_semantics/taibai_yanhui_buff_recheck_20261212.json',
                  'static/skill_semantics/audit_taibai_yanhui_decorator_source.py',
                  'static/skill_semantics/test_player_combat_taibai_fenglei.py',
                  'native_taibai_player_poxue.py',
                  'native_taibai_player_poxue_effects.py',
                  'native_player_combat_skills.py','native_player_combat_damage.py','native_player_combat_control.py',
                  'native_player_combat_phase.py','native_player_combat_heguang_pojun_control.py',
                  'native_player_combat_taibai_area.py','native_player_combat_relation.py','native_player_combat_zhenwu_area.py',
                  'native_player_combat_transfer.py',
                  'static/skill_semantics/test_player_combat_taibai_poxue.py',
                  'static/skill_semantics/verify_taibai_current.py',
                  'static/skill_semantics/build_taibai_current_contract.py',
                  'static/skill_semantics/build_taibai_feature_matrix.py',
                  'static/skill_semantics/career_contract_inventory.json']
    source_files+=['native_taibai_yanhui.py','native_career_damage_modifiers.py','native_dungeon_damage.py',
                  'native_action_observation.py','static/careers/all_motion_candidate_plan.json',
                  'tmp/taibai_yanhui_behavior_complete_20261205.json',
                  'static/skill_semantics/test_taibai_yanhui_launch.py',
                  'native_azhu_party_history.py',
                  'native_career_mechanic_dispatch.py',
                  'native_career_sequence.py',
                  'native_career_speed_owner.py',
                  'npc_position_history.py',
                  'static/dungeons/reference_mechanics/azhu_integration_20261125/test_azhu_party_paid_cast.py',
                  'static/dungeons/reference_mechanics/azhu_integration_20261125/test_azhu_shared_member_damage.py',
                  'static/skill_semantics/taibai_hit_windows_verified_20261212.json',
                  'native_career_area_owner.py',
                  'native_career_phase_sources.py',
                  'native_entry_self_motion_action.py',
                  'static/skill_semantics/taibai_huifeng_area_source_20261212.json',
                  'static/skill_semantics/taibai_huifeng_area_verified_20261212.json',
                  'native_career_owner_facts.py',
                  'native_player_combat_targets.py',
                  'static/skill_semantics/taibai_jianshi_source_20261212.json',
                  'static/skill_semantics/taibai_jianshi_verified_20261212.json',
                  'native_career_drinking_owner.py',
                  'native_career_guard_owner.py',
                  'native_player_combat_drinking.py',
                  'native_player_combat_heguang.py',
                  'native_shenbing_passive_damage.py',
                  'native_shenbing_passives.py',
                  'static/shenbing/catalog.json',
                  'static/shenbing/passive_catalog.json',
                  'static/shenbing/test_passive_damage.py',
                  'static/skill_semantics/taibai_fenglei_drinking_source_20261212.json',
                  'static/skill_semantics/taibai_fenglei_drinking_verified_20261212.json',
                  'native_skill_cooldowns.py',
                  'native_fashion_summons.py',
                  'cooldown_protocol.py',
                  'native_taibai_fusion.py',
                  'static/skill_semantics/taibai_fenglei_chain_source_20261212.json',
                  'static/skill_semantics/taibai_fenglei_chain_verified_20261212.json',
                  'native_zhenwu_visual_resources.py',
                  'static/skill_semantics/taibai_fenglei_bind_source_20261212.json',
                  'static/skill_semantics/taibai_fenglei_bind_verified_20261212.json',
                  'static/skill_semantics/taibai_rain_yuntai_actor_source_20261212.json',
                  'static/skill_semantics/taibai_rain_yuntai_actor_verified_20261212.json',
                  'static/skill_semantics/taibai_input_defender_verified_20261212.json',
                  'static/skill_semantics/taibai_huifeng_states_source_20261212.json',
                  'static/skill_semantics/taibai_huifeng_states_verified_20261212.json',
                  'native_common_skills.py',
                  'static/skill_semantics/test_player_combat_weiming.py',
                  'static/skill_semantics/taibai_wuhen_escape_source_20261212.json',
                  'static/skill_semantics/taibai_wuhen_escape_verified_20261212.json',
                  'native_career_target_conditions.py',
                  'static/skill_semantics/test_taibai_local_debuff_boundaries.py',
                  'static/skill_semantics/test_taibai_fusion_contract.py',
                  'static/skill_semantics/test_taibai_poxue_walk.py',
                  'static/dungeons/reference_mechanics/azhu_integration_20261125/test_azhu_taibai_poxue.py',
                  'static/skill_semantics/taibai_poxue_states_source_20261212.json',
                  'static/skill_semantics/taibai_poxue_states_verified_20261212.json',
                  'static/skill_semantics/taibai_yanhui_actor_source_20261212.json',
                  'static/skill_semantics/taibai_yanhui_actor_verified_20261212.json',
                  'native_career_neixi_restore.py',
                  'static/shenbing/fight_property_map.json',
                  'static/skill_semantics/test_career_damage_modifiers.py',
                  'static/skill_semantics/taibai_sword_reset_source_20261212.json',
                  'static/skill_semantics/taibai_sword_reset_verified_20261212.json',
                  'static/skill_semantics/test_tianxiang_air_entry.py',
                  'static/skill_semantics/taibai_air_limits_source_20261212.json',
                  'static/skill_semantics/taibai_air_limits_verified_20261212.json',
                  'native_player_combat_driver.py',
                  'native_career_driver_parent.py',
                  'native_player_combat_weiming_shadow.py',
                  'static/skill_semantics/test_player_combat_weiming_driver.py',
                  'static/skill_semantics/player_chongying_weiming_20261117/test_chongying_weiming.py',
                  'static/skill_semantics/taibai_wuhen_driver_source_20261212.json',
                  'static/skill_semantics/taibai_wuhen_driver_verified_20261212.json',
                  'native_zhenpai_combat.py',
                  'native_zhenpai_recast.py',
                  'native_equipment_effects.py',
                  'static/equipment/weapon_effects.json',
                  'static/skill_semantics/taibai_yanhui_tag_source_20261212.json',
                  'static/skill_semantics/taibai_yanhui_tag_verified_20261212.json',
                  'native_player_combat_heguang_driver_area.py',
                  'static/skill_semantics/test_player_combat_heguang_driver.py',
                  'static/skill_semantics/test_player_combat_dafa.py',
                  'static/skill_semantics/taibai_feiyan_driver_source_20261212.json',
                  'static/skill_semantics/taibai_feiyan_driver_verified_20261212.json',
                  'static/skill_semantics/taibai_feiyan_fenglei_source_20261212.json',
                  'static/skill_semantics/taibai_feiyan_fenglei_verified_20261212.json',
                  'world_mob_targeting.py',
                  'static/skill_semantics/taibai_jianlv_area_source_20261212.json',
                  'static/skill_semantics/taibai_yuntai_area_source_20261212.json',
                  'static/skill_semantics/taibai_jianlv_area_verified_20261212.json',
                  'native_dungeon_units.py',
                  'native_azhu_party_receiver.py',
                  'native_changsheng_mechanics.py',
                  'native_leizang_shared.py',
                  'static/skill_semantics/taibai_qisha_cast_source_20261212.json',
                  'static/skill_semantics/taibai_qisha_cast_verified_20261212.json',
                  'static/skill_semantics/test_taibai_target_charge.py',
                  'static/dungeons/reference_mechanics/azhu_integration_20261125/test_azhu_taibai_yanhui.py',
                  'static/skill_semantics/test_taibai_jianlv_area.py',
                  'static/skill_semantics/test_taibai_yuntai_area.py',
                  'static/skill_semantics/test_taibai_feiyan_fenglei.py',
                  'static/skill_semantics/test_taibai_feiyan_driver.py',
                  'static/skill_semantics/test_taibai_yanhui_tag.py',
                  'static/skill_semantics/test_taibai_wuhen_driver.py',
                  'static/skill_semantics/test_taibai_air_limits.py',
                  'static/skill_semantics/test_taibai_sword_reset.py',
                  'native_player_combat_wuji.py',
                  'native_player_combat_daosheng.py',
                  'static/skill_semantics/player_daosheng_20261117/test_main.py',
                  'static/skill_semantics/player_wuji_20261117/test_boundaries.py',
                  'static/skill_semantics/player_wuji_20261117/test_main.py',
                  'static/skill_semantics/test_taibai_yanhui_actor.py',
                  'static/skill_semantics/test_taibai_poxue_states.py',
                  'static/skill_semantics/test_taibai_wuhen_escape.py',
                  'static/skill_semantics/test_taibai_huifeng_states.py',
                  'native_family_npc_combat.py',
                  'static/skill_semantics/test_taibai_input_defender.py',
                  'native_growth_profile.py',
                  'static/skill_semantics/test_taibai_rain_yuntai_actor.py',
                  'static/skill_semantics/test_taibai_fenglei_bind.py',
                  'static/skill_semantics/test_career_drinking_owner.py',
                  'static/skill_semantics/test_drinking_catalog_copy_contract.py',
                  'static/skill_semantics/test_taibai_fenglei_drinking.py',
                  'static/skill_semantics/test_longshou_party_combat.py',
                  'static/skill_semantics/test_career_area_owner.py',
                  'static/skill_semantics/test_career_motion_bridge.py',
                  'static/skill_semantics/test_career_motion_owner.py',
                  'static/skill_semantics/test_career_motion_rebase.py',
                  'static/skill_semantics/test_taibai_huifeng_contract.py',
                  'static/skill_semantics/test_taibai_longzhu_support_contract.py',
                  'static/skill_semantics/test_player_combat_transfer.py',
                  'static/skill_semantics/test_taibai_contact_floor.py',
                  'static/skill_semantics/test_taibai_hit_windows.py',
                  'static/test_npc_position_history.py',
                  'static/skill_semantics/taibai_yanhui_launch_verified_20261212.json',
                  'npc_terrain.py','native_air_fact.py','native_entry_runtime.py','native_career_mechanic_facts.py',
                  'static/skill_semantics/test_taibai_yanhui_evade.py',
                  'static/skill_semantics/taibai_yanhui_evade_verified_20261208.json']
    source_files+=['native_longshou_party_combat.py','static/skill_semantics/test_taibai_qisha_scope.py',
                  'static/skill_semantics/taibai_qisha_scope_verified_20261209.json']
    source_files+=['native_taibai_current_source.py','native_dungeon_runtime.py','native_entry_motion.py',
                  'static/skill_semantics/test_taibai_self_cast.py','static/skill_semantics/test_longshou_party_entry.py',
                  'static/skill_semantics/taibai_self_cast_verified_20261209.json',
                  'native_career_missing_damage.py','static/skill_semantics/test_career_missing_damage.py',
                  'static/skill_semantics/test_taibai_current_area.py',
                  'native_shenwumen_bamen_party.py','native_dungeon_shenwumen_bamen.py',
                  'native_player_combat_relation.py','native_longshou_party_incoming.py',
                  'static/skill_semantics/test_taibai_feiyan_actor_states.py',
                  'static/skill_semantics/taibai_feiyan_actor_source_20261212.json',
                  'static/skill_semantics/test_taibai_feiyan_defender_states.py',
                  'static/skill_semantics/taibai_feiyan_defender_source_20261212.json',
                  'native_shared_buff_resources.py','native_azhu_shared_damage.py',
                  'static/dungeons/reference_mechanics/azhu_integration_20261125/test_azhu_feiyan_followup.py',
                  'static/skill_semantics/test_taibai_contact_shared.py',
                  'native_taibai_return_owner.py','static/skill_semantics/test_taibai_return_owner.py',
                  'static/skill_semantics/taibai_yuluo_area_source_20261212.json','native_entry_skills.py',
                  'static/skill_semantics/taibai_tianfeng_target_gate_source_20261212.json','native_career_entry_resources.py',
                  'static/skill_semantics/test_taibai_startup_timing.py']
    source_files+=['native_azhu_actions.py','native_azhu_scheduler.py','native_entry_action_phase.py','native_azhu_party_service.py',
                  'native_career_target_registry.py','native_career_action_read.py','native_career_motion_bridge.py',
                  'static/skill_semantics/test_career_neixi_production.py',
                  'native_action_boundary.py','native_local_server.py','career_session.py',
                  'native_career_tangmen_channels.py','native_entry_image_action.py',
                  'native_career_image_area.py','native_career_image_transfer.py',
                  'native_career_image_remote.py','native_career_image_self_area.py','native_career_release.py',
                  'native_azhu_team_history.py','native_azhu_shared_admission.py',
                  'native_dungeon_azhu_window.py','native_azhu_party_timeline.py','native_bianfu_local_bridge.py',
                  'native_career_event_read.py',
                  'static/skill_semantics/test_zhenwu_liyuan_finish_store_deadline.py',
                  'static/dungeons/reference_mechanics/azhu_integration_20261125/test_entry_image_boundary.py',
                  'static/dungeons/reference_mechanics/azhu_integration_20261125/test_azhu_taibai_image_history.py',
                  'static/skill_semantics/test_career_image_area.py','static/skill_semantics/test_career_image_auto_area.py',
                  'static/skill_semantics/test_taibai_stream_reply.py',
                  'fashion_youyu_effects.py',
                  'native_conglong_targetability.py',
                  'static/skills/description_lua_audit.json',
                  'static/skill_semantics/test_youyu_snapshot_profile_copy.py',
                  'static/skill_semantics/test_player_combat_incoming.py',
                  'static/skill_semantics/test_player_combat_relation.py',
                  'static/skill_semantics/test_player_combat_conglong_taotie.py',
                  'static/skill_semantics/test_player_combat_tianxiang_threshold.py',
                  'static/skill_semantics/taibai_player_selection_verified_20261212.json',
                  'fashion_youyu_cast.py',
                  'fashion_youyu_peers.py',
                  'native_career_cast_bridge.py',
                  'native_knack_semantics.py',
                  'native_purchase_store.py',
                  'static/skill_semantics/test_player_combat_requote_contract.py',
                  'static/skill_semantics/test_player_combat_requote_lifetime.py',
                  'static/dungeons/reference_mechanics/azhu_integration_20261125/test_azhu_paid_startup.py',
                  'static/dungeons/reference_mechanics/azhu_integration_20261125/test_fixture.py',
                  'static/dungeons/reference_mechanics/azhu_integration_20261125/test_scheduler_boundary.py',
                  'static/dungeons/reference_mechanics/azhu_integration_20261125/test_npc_scheduler_boundary.py',
                  'static/dungeons/reference_mechanics/azhu_integration_20261125/test_tangmen_scheduler.py',
                  'static/dungeons/reference_mechanics/azhu_integration_20261125/test_entry_self_motion_boundary.py',
                  'static/dungeons/reference_mechanics/azhu_integration_20261125/test_entry_sequence_boundary.py']
    open_boundaries=list(dict.fromkeys(
        [b for row in contract['roots'] for b in row['boundaries']]+[
         '真实玩家压制/击飞来源与其他多玩家诀要消费者尚未完整验收；已闭合的破穴减速/封穴和雨落云飞破军真实多人路径按对应矩阵行记录。',
         '原生低空、动画、飞燕客户端case及客户端物理到达尚未现场验收。']))
    result=dict(schema='taibai-full-description-feature-matrix-v1',created=datetime.now().astimezone().isoformat(),
        career=1,root_count=13,form_count=18,status='current_description_contract_aligned;offline_production_scope_tested;client_and_pvp_boundaries_open',
        live_process_access=False,real_store_writes=False,shared_source_edits='canglong_defender_verification' in contract,
        literal_original_rules_preferred=True,local_rules=t.LOCAL_RULES|dict(air_height_limits_cm=t.AIR_HEIGHT_LIMITS_CM,cloud_body_policy='苍龙出水离地上限300厘米，燕回朝阳600厘米，均来自原技能表。天峰、飞燕和风雷沿用本地一段跳250厘米。客户端动作和实际到达未验收。'),
        unknown_facts_never_default_true=True,
        sources={f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest()for f in source_files},
        tests=dict(count=contract['verification']['testsRun'],seconds=contract['verification']['seconds'],
                   passed=contract['verification']['successful'],path=contract['regression'],
                   seconds_scope=contract['regression_evidence']['seconds_scope'],pure_isolated_state_only=False),
        current_description_contract=dict(path=contract_path.relative_to(ROOT).as_posix(),
            sha256=hashlib.sha256(contract_path.read_bytes()).hexdigest(),
            schema=contract['schema'],
            evidence_scope='recorded_contract_regressions;generator_does_not_run_tests',
            feature_count=contract['feature_count'],npc_mainline_regression_complete=contract['npc_mainline_regression_complete'],
            full_career_complete=contract['full_career_complete'],consumers=contract['consumers'],open_boundaries=open_boundaries),
        roots=skills,forms=options,
        unresolved_shared_boundaries=open_boundaries)
    if 'local_control_commit_verification' in contract:
        result['local_control_commit_verification']=contract['local_control_commit_verification']
    if 'local_debuff_lifetime_verification' in contract:
        result['local_debuff_lifetime_verification']=contract['local_debuff_lifetime_verification']
    if 'slow_profile_verification' in contract:
        result['slow_profile_verification']=contract['slow_profile_verification']
    if 'slow_ground_verification' in contract:
        result['slow_ground_verification']=contract['slow_ground_verification']
    if 'shared_debuff_verification' in contract:
        result['shared_debuff_verification']=contract['shared_debuff_verification']
    if 'shared_control_verification' in contract:
        result['shared_control_verification']=contract['shared_control_verification']
    if 'contact_verification' in contract:
        result['contact_verification']=contract['contact_verification']
    if 'single_motion_verification' in contract:
        result['single_motion_verification']=contract['single_motion_verification']
    if 'yanhui_evade_verification' in contract:
        result['yanhui_evade_verification']=contract['yanhui_evade_verification']
    if 'qisha_scope_verification' in contract:
        result['qisha_scope_verification']=contract['qisha_scope_verification']
    if 'self_cast_verification' in contract:
        result['self_cast_verification']=contract['self_cast_verification']
    if 'yuluo_original_selection_verification' in contract:
        result['yuluo_original_selection_verification']=contract['yuluo_original_selection_verification']
    if 'canglong_original_area_verification' in contract:
        result['canglong_original_area_verification']=contract['canglong_original_area_verification']
    if 'canglong_attacker_bind_verification' in contract:
        result['canglong_attacker_bind_verification']=contract['canglong_attacker_bind_verification']
    if 'canglong_defender_verification' in contract:
        result['canglong_defender_verification']=contract['canglong_defender_verification']
    if 'canglong_shared_forward_verification' in contract:
        result['canglong_shared_forward_verification']=contract['canglong_shared_forward_verification']
    if 'canglong_shared_motion_recovery_verification' in contract:
        result['canglong_shared_motion_recovery_verification']=contract['canglong_shared_motion_recovery_verification']
    if 'canglong_pojun_return_preparation_verification' in contract:
        result['canglong_pojun_return_preparation_verification']=contract['canglong_pojun_return_preparation_verification']
    if 'tianfeng_original_chain_control_verification' in contract:
        result['tianfeng_original_chain_control_verification']=contract['tianfeng_original_chain_control_verification']
    if 'tianfeng_public_groups_verification' in contract:
        result['tianfeng_public_groups_verification']=contract['tianfeng_public_groups_verification']
    if 'tianfeng_shared_defender_receipt_verification' in contract:
        result['tianfeng_shared_defender_receipt_verification']=contract['tianfeng_shared_defender_receipt_verification']
    if 'tianfeng_fifth_eagle_verification' in contract:
        result['tianfeng_fifth_eagle_verification']=contract['tianfeng_fifth_eagle_verification']
    if 'tianfeng_original_actor_states_verification' in contract:
        result['tianfeng_original_actor_states_verification']=contract['tianfeng_original_actor_states_verification']
    if 'tianfeng_paid_stage_same_reply_verification' in contract:
        result['tianfeng_paid_stage_same_reply_verification']=contract['tianfeng_paid_stage_same_reply_verification']
    if 'tianfeng_target_gate_verification' in contract:
        result['tianfeng_target_gate_verification']=contract['tianfeng_target_gate_verification']
    if 'feiyan_first_deadline_shared_dingli_verification' in contract:
        result['feiyan_first_deadline_shared_dingli_verification']=contract['feiyan_first_deadline_shared_dingli_verification']
    for key in ('feiyan_bamen_gate_verification','feiyan_actor_buffs_source_evidence','feiyan_actor_states_verification',
                'feiyan_defender_states_verification','feiyan_alternate_trigger_source_evidence','paid_startup_verification',
                'wuhen_history_verification','image_history_verification','yanhui_launch_verification','player_selection_verification','hit_windows_verification','huifeng_area_verification','jianshi_verification','fenglei_drinking_verification','fenglei_chain_verification','fenglei_bind_verification','rain_yuntai_actor_verification','input_defender_verification','huifeng_states_verification','wuhen_escape_verification','poxue_states_verification','yanhui_actor_verification','sword_reset_verification','air_limits_verification','wuhen_driver_verification','yanhui_tag_verification','feiyan_driver_verification','feiyan_fenglei_verification','jianlv_area_verification','qisha_cast_verification'):
        if key in contract:result[key]=contract[key]
    target=Path(__file__).with_name('taibai_feature_matrix.json')
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    lines=['# 太白技能矩阵当前状态','',
        f'太白13个根技能、18个诀要，共{contract["feature_count"]}项描述效果。各项列出实际验证范围。',
        '原始规则模块与测试仍保留为来源；不再把已闭合消费者标成待接入。','',
        '[回风原选区与苍龙前冲复核](taibai_huifeng_area_20261212.md)','',
        '[风雷七杀剑势复核](taibai_jianshi_20261212.md)','',
        '[风雷饮血与破军追加复核](taibai_fenglei_drinking_20261212.md)','',
        '[无痕强化风雷的接续时点](taibai_fenglei_chain_20261212.md)','',
        '[风雷一剑施放与受击定身](taibai_fenglei_bind_20261212.md)','',
        '[雨落与云台的施放者状态](taibai_rain_yuntai_actor_20261212.md)','',
        '[雨落与云台的受击方状态](taibai_input_defender_20261212.md)','',
        '[回风落雁施放与受击状态](taibai_huifeng_states_20261212.md)','',
        '[无痕剑意的脱离标记与微明生灭](taibai_wuhen_escape_20261212.md)','',
        '[破穴指诀命中状态与封穴计时](taibai_poxue_states_20261212.md)','',
        '[燕回朝阳后撤与跳跃限制](taibai_yanhui_actor_20261212.md)','',
        '[烟霞满天和不霖再山](taibai_sword_reset_20261212.md)','',
        '[苍龙、燕回离地高度与破军返身](taibai_air_limits_20261212.md)','',
        '[无痕剑意与微明驱影的先后判定](taibai_wuhen_driver_20261212.md)','',
        '[燕回武曲规避与目标状态161140](taibai_yanhui_tag_20261212.md)','',
        '[飞燕逐月对单体选中与范围驱影的判定](taibai_feiyan_driver_20261212.md)','',
        '[飞燕逐月逐击选敌、高差与破军群攻](taibai_feiyan_fenglei_20261212.md)','',
        '[剑履山河与云台三落的逐段范围和命中奖励](taibai_jianlv_area_20261212.md)','',
        '[燕回七杀施放时的仇恨范围与三招对怪验距](taibai_qisha_cast_20261212.md)','',
        '[燕回原表四条状态复核](taibai_yanhui_buff_recheck_20261212.json)','',
        '[苍龙与风雷命中计时复核](taibai_hit_windows_20261212.md)','',
        '[太白选敌与起手耗时复核](taibai_player_selection_20261212.md)','',
        '| 技能 | 当前生产结果 | 剩余边界 |','| --- | --- | --- |']
    for row in skills:
        lines.append('| '+row['name']+' | '+row['production_result']+' | '+'；'.join(row['remaining_boundaries'])+' |')
    lines+=['','未闭合项：','',*['- '+b for b in open_boundaries],
        '',f'证据：`{contract_path.name}`；矩阵中的 production_tests 为该契约留存的回归索引，生成器本身不重跑生产测试。','']
    target.with_suffix('.md').write_text('\n'.join(lines),encoding='utf8')
    print(json.dumps(dict(roots=len(skills),forms=len(options),features=sum(len(r['features'])for r in skills+options),path=str(target)),ensure_ascii=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--contract',type=Path,default=CURRENT_CONTRACT)
    main(parser.parse_args().contract)
