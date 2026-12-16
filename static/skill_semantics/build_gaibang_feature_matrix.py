"""Emit a pointer to the current audited contract; the candidate catalog below is historical only."""
import ast
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import native_gaibang_mechanics as g

# feature | actual owner | remaining authenticated renderer/fact boundary
BASE={
g.LONGYIN:[('three_inputs_original_sequence','existing','real input_segment/combo_id'),('each_real_input_hit_force25','new','confirmed input hit; no extra automatic leaf gain'),('suppress_first2_knockback3','new','CC immunity/terrain checks'),('full_force_cost100_pull_damage1.5','new','original full-pool root gate narrow override; suppress duplicate original costs/modifiers')],
g.LIXIAN:[('airborne_or_unlaunchable_rebound','new','known target_can_airborne and original motion owner'),('initial_hit_force10','new','actual initial hit once'),('one_followup_within15sec','new','original permission; preserve initialCD, no third bypass'),('suppressed_use','new','cleanse and original admission owner'),('full_force1.5_npc_total3_disorder','new','pre-cost full snapshot; target player fact; no duplicate PreCast'),('followup_original_missing_leaf','local','reuse authorized root coefficient; Wuqu400ms, Qisha3hits total1 root')],
g.NUSAO:[('authored_seven_stages','existing','actual authorized ordinal1..7'),('each_stage_technique_gain','local','10JI once per actual stage, not per target'),('first3_armor_damage_reduction20','new','incoming same active sequence; end/interruption clears guard')],
g.PISHAN:[('original_grab_damage_dingli','existing','original selection/roll/grab/motion owner'),('nonfull_hit_technique50','new','once accepted cast'),('full_tech_extra_half_hit_area_knockdown','new','authorized leaf13102501, existing area quote'),('drinking_le20_double_crit','new','known targetHP and effect_owners.drinking'),('elite_drinking_kill_heal_xp_cdreset','local','real killed+elite; heal10percent XP50'),('superarmor_target_damage2','new','known target_superarmor'),('longzhu_area18percent','new','authenticated earned root')],
g.JIANGHU:[('first_dingli20percent_2plus2_layers30sec','new','original Dingli3, not HP'),('zuiyi10_landrunken_benlei_if_corelearned','new','existing drunk sequence owner'),('jiujin_each_external_attack2percent_block2percent_cap10','new','temporary exact external component, not full damage multiplier'),('one_spray_after_drink','new','single extra30sec preserves initialCD'),('spray_large_dingli_and_hit_debuff','local','Dingli50, hit-15percent3sec; known actual spray target')],
g.DAOTI:[('original_backflip','existing','terrain motion owner'),('cleanse_full_dingli','new','original control immunity/admission and pool3'),('retreat_mostdamage_controlimmune','local','90percent reduction .8sec; interrupted cleanup'),('speed100percent7sec_huwei_link','new','owned temporary movement renderer'),('neixi120','new','native Neixi mapping unresolved; never substitute MP or Dingli'),('longzhu_force25_speedextra25','new','authenticated earned root')],
g.BAILIE:[('base_area_sequence','existing','original phase owner'),('completehit_technique50','new','actual complete_hit True, not one area hit'),('fulltech_extra_airborne_damage100percent','new','original extra13115201 and pre-cost full snapshot; no duplicate raw leaf addition'),('castarmor','local','1.6sec fallback, actual end/interruption removes')],
g.ZHUIFENG:[('original1500cm_lowair_motion','existing','original terrain/target checks'),('hit_knockdown_force50','new','actual hit once')],
g.ZUIYIN:[('sixplus6_drunk_layers30sec','new','no direct HP heal invented'),('fill_li_ji_full_effect_free15sec','new','original marker131100 lease15000ms overrides old5000'),('parry_while_drinking','local','real hit/counterable/attacker/distance<=500cm, .8sec window'),('parry_actual_hit_cdminus8_then3_cap26','new','actual count summary, not incoming attack itself'),('single_second_within15sec','new','original permission/CD kept; no refill or restack'),('second_cleanses_suppression_airborne_moretargetdamage','local','actual target_count; +10percent extra target, missing counter row reuses Huwei coefficient')],
g.PASSIVE:[('li9_ji10_original_max100','new','resource owner suppresses old universal+10/+10 and duplicate fullpool CostExtra'),('next_marked_skill_consumes_full100_once','new','accepted cast snapshot before original guard; drunkfree does not consume')],
g.XP:[('xp500_original_authored_area','existing','GaibangXP and original entry family own cost/damage; do not charge again')],
g.BENLEI:[('original3inputs_and_drunkvariant','existing','actual combo_id, input groups [[181],[182,184],[183,185]]'),('true_third_hit_technique50_huweireset','new','positive final leaf13118501, not zero13118301')],
g.HUWEI:[('base_quote_authored_normal_and_jifeng','existing','normal13122001 versus already enhanced13120101'),('hit_force25','new','actual hit once'),('down_air_sprint_eagle_damage_plus100_airborne','new','normal leaf only x2; enhanced leaf delegated to avoid double; unknown variant diagnoses'),('longzhu_crit14points','new','authenticated earned root')],
}
FORMS={
13103010:[('followup_shorter_charge_disorder','local','400ms fallback, raw group -400 unit unproved')],
13103020:[('followup_repeated_hits_longcontrol','local','3 finite hits; each1/3 root, real control renderer')],
13103030:[('drinking_enabled_initial_and_followup','new','explicit drinking ownership and targetHP'),('uncontrolled_cdminus15_initialonly','new','controlled False; extra never subtracts twice')],
13108100:[('second_press_immediate_original_last_hit','new','single13108701, cancel original pending and finite own-hold bypass')],
13108200:[('fullchannel_armor_dr20','new','actual active7stage sequence; cleanup')],
13108300:[('slow','local','-30percent3sec'),('drunk_target_burn','local','real target_drunk; 10percent actual hit x3sec, refresh not stack')],
13102110:[('knockeddown_tieshankao','local','exact known down target; leaf13102501 source reused'),('hit_cdminus5','new','once per accepted cast')],
13102120:[('crit_plus50points','new','currenttips .5 vs raw conditional .2 conflict; explicit effect owner prevents double'),('castarmor','new','native control renderer')],
13102130:[('drinking_area_fill_li_ji','new','actual drinking hit, fresh registry area quotes'),('allcareer_cdminus10','new','learned exact roots once, original alias consumer')],
13112100:[('reading_minus300ms','new','contract literal currenttips versus raw -500ms; unprojected1000 ->700, not500-300'),('spray_slow','local','-30percent3sec')],
13112200:[('sprayed_target_incoming_damage_dingli_plus10percent','local','multipliers1.1, missingduration uses30sec')],
13112300:[('target_hit_debuff20sec_self_hitplus10','new','target hit amount local-15percent; self+.1 originaltips'),('original_actual_hitcount_cd_thresholds','new','exact13112300 Logic ModifyCD >=1..5 on real spray summary; not Huwei')],
13115100:[('armor_fulltech_frontairborne','new','existing original extra stage'),('exact_single_target_DoDamage','new','source Fist .74/32/param3.7, existing calculator, no guessed fixedHP')],
13115200:[('followup_withoutfull','new','extra13115201 plus original gate/Buff131212 stage coordination'),('fulltech_critplus50','new','pre-cost full snapshot; eventowner avoids duplicate originalPreCast')],
13115300:[('full_extra_single_target_damage2','new','additional_hit True and actual target_count1')],
13110001:[('parry_hit_lixian_rangeplus700','local','actual parry hit, missingduration15sec')],
13110101:[('parry_boss_blockminus20points','local','each actual boss hit, missingduration15sec')],
13110201:[('parry_area_plus100percent','new','request before areaquote, exact raw range operand500'),('hit_atleast3_sprint','local','actual parry batch count>=3, speed100percent7sec')],
}

def entries(rows):
    return [dict(feature=a,logic_owner=b,proposal_status='implemented_pure_proposal'if b!='existing'else'delegated_existing_owner',
        runtime_status='requires_shared_owner_integration_and_acceptance',remaining_boundary=c)for a,b,c in rows]

def main():
    source=Path(__file__).with_name('gaibang_description_contract_20261202.json')
    audit=json.loads(source.read_bytes())
    assert audit['schema']=='gaibang-current-description-contract-v1'
    assert audit['date']=='2026-12-02' and len(audit['roots'])==13 and len(audit['knacks'])==18
    assert audit['validation']['passed'] and audit['goal_complete'] is False
    reference=dict(path='static/skill_semantics/gaibang_description_contract_20261202.json',
        schema=audit['schema'],date=audit['date'],sha256=hashlib.sha256(source.read_bytes()).hexdigest())
    data=dict(schema='gaibang-feature-matrix-pointer-v1',career=3,
        status='superseded_by_current_description_contract',superseded=True,
        source_of_truth=reference,root_count=len(audit['roots']),form_count=len(audit['knacks']),
        current_validation=dict(tests=audit['validation']['tests'],passed=audit['validation']['passed'],
            source_stable=audit['validation']['source_stable']),
        completion=dict(goal_complete=audit['goal_complete'],real_character_modified=audit['real_character_modified'],
            release_freeze_updated=audit['release_freeze_updated'],remaining=audit['remaining']),
        legacy_snapshot=dict(date='2026-11-03',status='stale_candidate_only',test_count=61,
            note='Historical isolated candidate count; not current validation and not live acceptance.'))
    path=Path(__file__).with_name('gaibang_feature_matrix.json')
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    receipt=dict(schema='gaibang-mechanic-ready-pointer-v1',status=data['status'],
        source_of_truth=reference,current_validation=data['current_validation'],matrix='gaibang_feature_matrix.json')
    Path(__file__).with_name('gaibang_mechanic_ready.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(data,ensure_ascii=False))
if __name__=='__main__':main()
