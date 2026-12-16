"""Exact local sister-version14 roots/18 current Knacks,truthful owner limits."""
from pathlib import Path
import ast,json,hashlib
CORE=Path(__file__).resolve().parents[2]
ROOTS={
11141006:[('present_recall_after35s','proposal+legacy','recall_requires','Actual sister birth timestamp,identity and original RecycleSister owner. Pending recall is5s LOCAL;does not itself erase native actor.'),
 ('exit_rest30s','proposal','recall_requires','Actual semantic presence transition revision+exit owner proof required. A sampled frame counter is not a transition.')],
11141007:[('sister_only_100cm_hold_toggle','proposal+legacy','hold_hands','Actual original sister identity/pose,paired native animation/motion owner;no generic enemy target.')],
11141026:[('original5_phases/coattack/presence_bonus','proposal+legacy','sister_presence','Missing presence damage bonus LOCAL1.2;original actual phase owner remains sole.'),
 ('owner_phase_light5/sister_phase_shadow10','proposal','basic_and','Only actual actor/parent-flow/gen/ordinal receipts. Same root/flow/stage area targets do not multiply grants.'),
 ('superarmor_jingang_two_strikes/light20/no_coattack','proposal+legacy','jingang_is','Actual superarmor bool required. Restore20 from original text even if sister absent;replacement phases must original owner admit.'),
 ('low_air','legacy','jingang_is','Original airborne gate not expanded by this module.')],
11141017:[('light_shadow100_threshold_stats10s','proposal','light100_shadow100','Logical Light/Shadow wire mapping needs actual source proof OR explicit local Custom0-Light/Custom1-Shadow policy. Stat amount LOCAL20%,threshold consumption100 LOCAL because text gives no consume/reset rule.'),
 ('shadow100_next_weiman15s','proposal','light100_shadow100','One next accepted cast within15s;does not strengthen all future casts.'),
 ('sister_exit_before_owner_attack10s/enhance15s','proposal','recall_requires','Only actual exit transition while owner alive;LOCAL20% attack,no repeated missing-frame refresh.'),
 ('owner_hp_below10_sister_sacrifice_max50percent/180s','proposal','rebirth_hp','Actual sister HP/revision and sacrifice owner admission. All sister sacrifice+player heal must one cross-actor CAS transaction;no free player heal on failed sister commit.'),
 ('clear_jiangzhi_cuidu','proposal+legacy','rebirth_hp','Semantic native source/control owner resolves actual IDs;no invented Buff IDs.'),
 ('selected_Longzhu_rebirth_extra5percent','deferred_selected_rank','rebirth_hp','Actual selected Longzhu source/grade owner only;not automatically maximum rank.')],
11141018:[('original3_phases','legacy','basic_and','Native basic attack owner;not repeated-input phase simulation.'),
 ('actual_owner_phase_light2_when_sister_present','proposal','basic_and','Actual source actor,original parent and unique ordinal,not perAOE victim.')],
11141022:[('original_forward_channel_large_dingli','legacy','weiman_actual','Actual original owner controls phases/timing/quote.'),
 ('one_enhanced_damage/last_area','proposal+legacy','light100_shadow100','LOCAL1.5 damage,last range+200cm because numbers absent;only real last_phase. Use already_applied_features to avoid existing owner duplicate.'),
 ('native_channel_control_immunity','proposal','weiman_actual','Actual still-active original channel and matching original cast token;not general immunity.'),
 ('selected_Longzhu_width10percent','deferred_selected_rank','weiman_actual','Actual selected grade/width owner only.')],
11141032:[('block_posture/cadence500ms','proposal+legacy','guard_periodic','LOCAL duration3s;original native phases own actual damage. No synthetic elapsed hits.'),
 ('actual_block_one_recast_within10m','proposal+legacy','guard_periodic','Requires native block_success+active posture;LOCAL50% reduction only if old quote explicitly transferred. One followup,LOCAL control2s.'),
 ('actual_count_scaling_and_extra_light_shadow','proposal','guard_group','LOCAL10% per additional target cap50%;LOCAL5 each pool per target max5,once original phase. Verified pool mapping required.')],
11141034:[('original_forward_dash/large_dingli/low_air','legacy','dash_forms','No new coordinates;existing native_entry_motion/native phase owner.')],
11141037:[('sister_present_rescue_clear_suppression/knockup','proposal+legacy','assist_original','Actual sister-only attack receipt and original movement/phase owner;LOCAL knockup2s.'),
 ('actual_sister_hit_shadow10','proposal','assist_original','Same original actor/parent root/flow/generation;no use on cast-only/unknown-source packets.')],
11141045:[('sister_present_behind_teleport/2s_suppress','proposal+legacy','inverse_two','No fabricated behind-target coordinates;original sister movement owner. Native target immunity required.'),
 ('actual_sister_hit_shadow10','proposal','inverse_two','Original source/phase receipt only.')],
11141047:[('original_hit_launch/drinking20percent_double_crit','proposal+legacy','drinking_elite','LOCAL launch2s;existing drinking quote is sole owner to avoid double damage.'),
 ('actual_hit_light10_when_present','proposal','drinking_elite','Original10 per actual phase,not per target.'),
 ('drinking_elite_ownerHP_XP/ownCD/sister_full_reset','proposal+legacy','drinking_elite','Actual drinking+elite+killed facts;unknown HP/XP reward delegated. Sister HP/revision compare-and-set required for reset.'),
 ('selected_Longzhu_light5','deferred_selected_rank','drinking_elite','Actual selected grade/source resource owner;not unconditional5.')],
11141068:[('missing_only_nonhouse_verified_ground_summon','proposal+legacy','summon_requires','Actual old sister absence/rest,original ground and within2500cm. Does not create synthetic actor/model/derived RID.'),
 ('actual_landing_pull600cm','legacy','summon_wuqu','Existing actual native landing/pull/phases owner,not input cast assumed landed.'),
 ('sister_area_damage_large_reduction','proposal','sister_area','LOCAL incoming multiplier0.2 only actual owned sister target and actual AoE damage fact.')],
11141070:[('original500XP_and_area_phases','legacy','xp_500','Original CostExtra AddXP500 owner retained;no second cost or new hidden phases.')],
11141076:[('original_backstep/clear_control/full_dingli','proposal+legacy','cleanse_restores','Original backward token required;100% Dingli bounded existing pair.'),
 ('motion_only_nonpiercing_immunity','proposal','cleanse_restores','Actual same-token motion_active;LOCAL2s max lease is no blanket post-cast immunity.'),
 ('selected_Longzhu_light10','deferred_selected_rank','cleanse_restores','Existing actual grade/source owner only.')],
}
KNACK={
61502:('Huanxue_option_Fenglang_text_conflict','drinking_elite','conflicting_source_not_reinterpreted','Original name Huanxue but正文 Fenglang. Actual group11241008 targets11141047/48 DF_POSTCAST;retain native event owner,do not invent Dingli20% on contradictory text.'),
61503:('Huanxue_option_short_blade_conflict','drinking_elite','conflicting_source_not_reinterpreted','Original names Huanxue but says Fenglang/nonplayer shortblade. Keep selected original11241007 DF_PENETRATION/POSTCAST owner;no invented Conglong hidden phase.'),
61504:('Huanxue_option_Hanjiao_CD_conflict','drinking_elite','conflicting_source_not_reinterpreted','Original group11241006 targets11141050 penetration,not Hanjiao cooldown. Raw text is preserved;no cross-career cooldown changes.'),
61702:('enhanced_only_single_suppression','weiman_three','proposal','Actual enhanced cast hitting one player;LOCAL2s unknown duration.'),61703:('nonplayer_damage1.5x','weiman_three','proposal','Nonplayer targets gain the 1.5 multiplier on each of the three hits.'),61704:('player_count_damage_scaling','weiman_three','offline_pvp_validated_local_rule','LOCAL offline rule: +10% per additional confirmed player hit, capped at +50%; original text gives no coefficient or cap. No target-count limit or sister-presence gate appears in this PvP description. Three-phase receiver settlement and original hit-roll preservation are covered by isolated league integration; client presentation and live-server values remain unvalidated.'),
61902:('inverse_suppression_plus1','inverse_two','proposal','Original2+1=3s.'),61903:('inverse_no_control_nonplayer_large_damage','inverse_two','proposal','LOCAL total4x on the selected NPC, extra3x on nearby NPCs in 400cm; no control.'),61904:('inverse_no_control_extra_nearby_AOE','inverse_two','conditional_proposal+legacy','Player anchors require the PvP sister command path. An NPC anchor receives only the original single hit.'),
62102:('dash_Dingli_plus50','dash_forms','proposal','Only exact original child111410351 from original decorator target,not all dash/root damage.'),62103:('basic_third_npc_reduces_guard_cd','dash_forms','proposal','Third body strike on NPC reduces guard CD by 4s. The physical form sets guard GCD to 2s. Guard blocks NPC skills only and ordinary blocked damage is prevented without opening a counter.'),62104:('dash_penetration_path_damage_scaling','dash_forms','proposal+legacy','Actual original travel path/target hits;LOCAL10% per additional target cap50%,penetration/geometry stays original owner.'),
62302:('assist_extra_shadow30','assist_original','proposal','Original base10+extra30 on actual sister hit,oncecast.'),62303:('assist_nonplayer_extra200percent','assist_qisha','proposal','Final3x actual sister-only hit;known nonplayer.'),62304:('assist_uncontrolled_CDminus10','assist_qisha','proposal','Original35-10=25s when uncontrolled. A successful guard grants 900cm more reach for 15s.'),
62402:('actual_landing_nearby_knockup','summon_wuqu','proposal','Real landing parent/revision/pose verified,within600cm actual scoped hostile;LOCAL2s.'),
62403:('sister_nonplayer_damage_next_summon','summon_wuqu','proposal','游戏长说明对非玩家增加180%，出生回执后的首击为2.8倍。普通妹妹命中回血、免休整、长鞭与同步化梦已在副本验证。'),
62404:('actual_landing_multiple_players_shadow100','summon_pojun','proposal','普通妹妹范围入伤50%、长鞭与同步化梦已验证。两名不同敌对玩家实际落地命中回100影已测规则层；多人伤害、回血和刷新仍待联测。')}
OFFLINE_VALIDATION={
61704:dict(status='passed_offline_league_integration',tests=[
    'test_player_combat_xueyi_session.py::XueyiPlayerCombatSessionTests::test_pojun_counts_confirmed_hits_retries_receiver_commit_and_ignores_replay',
    'test_player_combat_xueyi_session.py::XueyiPlayerCombatSessionTests::test_three_phases_count_only_actual_hits_and_keep_original_contact_rolls',
    'test_player_combat_xueyi_area.py::XueyiPlayerAreaTests::test_pojun_bonus_uses_actual_player_hits_and_caps_at_fifty_percent',
    'test_player_combat_xueyi_area.py::XueyiPlayerAreaTests::test_apply_facts_count_only_confirmed_contacts'],
    fixture=dict(opposing_players=3,forward_positions_cm=[100,200,300],local_rectangle_length_cm=650),
    observed=['The first fixture confirmed all three opposing player contacts and carried player_target_count=3 into settlement.',
              'A separate three-phase fixture retained the original hit rolls and counted only actual hits in each phase, including mixed hit/miss phases.',
              'All three original damage nodes were retained; target HP loss equalled the sum of acknowledged phase damage.',
              'Receiver Store failure retried without premature resource settlement; replay added no jobs or state changes.'],
    local_rule=dict(multiplier_per_additional_confirmed_player_hit=0.1,maximum_bonus=0.5,
                    target_count_limit=None,
                    formula='1 + min(0.5, 0.1 * (confirmed_player_hits - 1))'),
    client_validated=False,server_callback_validated=True)
}
FUSION_VALIDATION=[dict(target_spell_id=11144070,serial_id=25,
    name='双翼残痕·破军',feature='actual_announced_npc_area_hit_reduces_owned_sister_damage_by_50percent',
    implementation='offline_production_npc_sequence_and_aim_verified',
    test='static.skill_semantics.test_xueyi_fusion_contract.XueyiFusionTests.test_pojun_active_npc_sequence_reduces_area_damage_only_inside_announced_aim',
    verified_scope='The original NPC sequence opens its damaging stage; the actual announced aim determines whether the owned sister is hit, and a confirmed non-single-target hit applies the fusion 0.5 incoming multiplier.',
    remaining_boundaries=['This is fusion root 11144070 only; original summon root 11141068 retains its separate 0.2 multiplier.',
        'Enemy-player incoming attacks and live-client presentation remain unverified.']),
    dict(target_spell_id=11144068,serial_id=12,
    name='双翼残痕·七杀',feature='paid_qisha_autonomous_weiman_and_wing_attack_actual_delivered_teammate_images',
    implementation='offline_production_tick_target_store_ack_verified',
    test='static.skill_semantics.test_xueyi_autonomous_image.AutonomousImageTests.test_original_tick_remote_only_actual_sister_and_three_phase_once_resources',
    production_tests=[
        'static.skill_semantics.test_xueyi_autonomous_image.AutonomousImageTests.test_original_tick_remote_only_actual_sister_and_three_phase_once_resources',
        'static.skill_semantics.test_xueyi_autonomous_image.AutonomousImageTests.test_receiver_and_ack_store_failures_keep_original_once_result',
        'static.skill_semantics.test_xueyi_autonomous_image.AutonomousImageTests.test_local_and_remote_same_source_reward_only_once',
        'static.skill_semantics.test_xueyi_autonomous_image.AutonomousImageTests.test_wing_after_actual_three_swings_keeps_own_cooldown_and_fixed_numeric',
        'static.skill_semantics.test_xueyi_autonomous_image.AutonomousImageTests.test_two_remote_reverse_acks_and_local_hit_share_shadow_and_heal_once'],
    verified_scope='The paid Qisha fusion unlocks the owned sister autonomous Weiman cycle and Wing attack. The original sister Tick uses its original source, phase facts, numeric leaves, RNG and cooldowns; the attack includes actually delivered, currently valid teammate images and commits damage through each image subject owner with a durable ACK. Confirmed local and remote hits share one source reward; receiver/ACK Store failure retries without duplicate damage or resource grants.',
    remaining_boundaries=['The recovered 11144072/11141084 autonomous stage schedule and damage coefficient are not fully exposed by original callback resources; only the captured numeric leaves and retained production timing are claimed.',
        'This is the paid Qisha fusion path (serial 12), not the Pojun fusion path or ordinary sister attacks.',
        'Original client presentation, live-server values and enemy-player behavior remain unverified.'])]
def main():
    sources={}
    def read(name):
        b=(CORE/name).read_bytes();sources[name]=dict(sha256=hashlib.sha256(b).hexdigest(),bytes=len(b));return json.loads(b)
    career=read('static/careers/career_skill_profiles.json')['careers'][11]
    desc={r['id']:r for r in read('static/skills/description_lua_audit.json')['rows']}
    options=[r for r in read('static/knack/catalog.json')['tables']['KnackCfgTable']if r['eCareer']==11 and not r['bIsKnackPoint']]
    deco=read('static/knack/deco_groups.json')
    testfile=CORE/'static/skill_semantics/test_xueyi_mechanics.py'
    tests={n.name for n in ast.walk(ast.parse(testfile.read_text('utf8')))if isinstance(n,ast.FunctionDef)and n.name.startswith('test_')}
    def test(prefix):
        m=[t for t in tests if t.startswith('test_'+prefix)];assert len(m)==1,(prefix,m)
        return 'test_xueyi_mechanics.py::XueyiMechanicsTests::'+m[0]
    roots=[]
    for s in career['principal_skills']:
        sid=s['skill_id'];rows=[dict(feature=f,implementation=status,test=test(t),boundary=lim,owner_materialization_required=True,live_validated=False)for f,status,t,lim in ROOTS[sid]]
        roots.append(dict(root=sid,name=s['name'],original_description=desc[sid]['tips'],original_detailed=desc[sid]['detailed'],original_definition=s['definition'],features=rows))
    knacks=[]
    for k in options:
        f,t,status,lim=KNACK[k['iKnackID']];g=str(k['iSkillDecoID'])
        row=dict(knack_id=k['iKnackID'],name=k['szKnackName'],original_description=k['szKnackTips'],group=int(g),physical_ids=deco['groups'][g],server_meta=deco['server_meta'][g],feature=f,test=test(t),implementation=status,boundary=lim,live_validated=False)
        if k['iKnackID'] in OFFLINE_VALIDATION:row['offline_validation']=OFFLINE_VALIDATION[k['iKnackID']]
        knacks.append(row)
    tree=ast.parse((CORE/'native_xueyi_mechanics.py').read_text('utf8'))
    kinds=sorted({n.args[0].value for n in ast.walk(tree)if isinstance(n,ast.Call)and isinstance(n.func,ast.Attribute)and n.func.attr=='action'and n.args and isinstance(n.args[0],ast.Constant)})
    mods=sorted({n.args[2].value for n in ast.walk(tree)if isinstance(n,ast.Call)and isinstance(n.func,ast.Name)and n.func.id=='_mod'and len(n.args)>2 and isinstance(n.args[2],ast.Constant)})
    for name in ('static/skill_semantics/build_xueyi_feature_matrix.py','native_xueyi_mechanics.py','native_xueyi_fusion.py',
                 'native_career_sister_incoming.py','native_career_mechanic_state.py','static/skill_semantics/test_xueyi_mechanics.py',
                 'native_player_combat_xueyi_area.py','native_player_combat_damage.py','native_player_combat_phase.py',
                 'static/skill_semantics/test_player_combat_xueyi_area.py','static/skill_semantics/test_player_combat_xueyi_session.py',
                 'static/skill_semantics/test_xueyi_fusion_contract.py',
                 'native_xueyi_autonomous.py','native_xueyi_autonomous_image.py',
                 'static/skill_semantics/test_xueyi_autonomous.py','static/skill_semantics/test_xueyi_autonomous_image.py'):
        b=(CORE/name).read_bytes();sources[name]=dict(sha256=hashlib.sha256(b).hexdigest(),bytes=len(b))
    result=dict(schema='xueyi_local_sister_version14root18knack-v1',career=11,root_count=len(roots),knack_count=len(knacks),feature_rows=sum(len(r['features'])for r in roots)+18+len(FUSION_VALIDATION),status='PARTIALLY_INTEGRATED_OFFLINE_NOT_LIVE_VALIDATED',completion=dict(goal_complete=False),roots=roots,knack_options=knacks,fusion_effects=FUSION_VALIDATION,sources=sources,action_kinds=kinds,modifier_fields=mods,
      version_boundary='Current original texts describe sisters Light/Shadow. No soul/butterfly pool,float second-cast,landing mark system appears in these14 roots. Do not transplant newer-version mechanics.',
      resource_contract=dict(original_maxima=career['resource_maxima'],semantic_mapping='Explicit xueyi_resource_mapping owner+scope+distinct indices9/10 and source_verified OR policy offline_explicit_custom0_light_custom1_shadow;do not assert raw semantic mapping proved from matching maxima.',
          threshold='LOCAL consume100 at reached100 to avoid permanent-full refresh;native original reset/spend rule missing.',per_phase='actual root/generation/flow/ordinal+actual owner versus sister actor;event_id must distinguish actual body and sister receipt. Not once perarea victim.'),
      required_facts=dict(sister=['actual actor/owner/exactscope','identity_verified/state_verified/pose_fresh','revision_kind=presence_transition with actual state revision','exists actualbool','summoned_at actualbirth timestamp','aliveHP pair','actualposition/layer'],
        summon=['missing sister','in_house=false','actual rest completion or retained ready_at','actualground proof and requestedposition within2500cm','landing parent root:generation:flow','landing revisiongreaterthan pre-summon','actualpose within20cmrequestedground'],
        exit=['sister_exit_owner_verified and actual transition revision','owner still alive','no inferred exit from an absentmodel frame'],
        hit=['actual hit=true/sourceactor','sister_attack_proven+damage_source_actor+parentroot/flow/gen','real ordinal','actualplayer/superarmor/controlimmunity facts','target_count/player_target_count exactint'],
        protection=['actual motionactive and samebackstep token','actualWeiman channelactive and samecast token','nonpiercing facts','nativeguardactive/blocksuccess;legacyblockapplied explicitlyFalse onlywhen transfer'],
        rebirth=['player currentHP<10%','actualsister HP/max','sacrifice_owner_admitted','crossactorCAS consumes sister before/atomicallywithplayerheal'],
        landing_players=['verified actual landing hit list','distinctactualactors','exactscope','hostile_verified/is_player/actual_landing_hit allTrue','cannot countowner/sister']),
      renderer_contracts=dict(status='Exact source-owned native stat/lifetime owner for sister attack,owner defenses/rage;not damage multiplier substitute for defense fields.',
        sacrifice_owned_sister='Compare expected sister HP and revision,consume native sister,transfer min(currentHP,maxHP//2) to owner in same transaction. Abort entire playerheal/state proposal if actor updatefails. Remove actual Jiangzhi/Cuidu through proved native state owner.',
        restore_owned_sister='Actual expectedHP/revision CAS;restore existing sister maxHP/states/learned skills only,no fabricated model or unlearned child.',
        set_cooldown='Absolute assist25s selectedPojun;do not subtract another10 from an already adjusted cooldown.',
        delegate_mechanic='Actual sister model/actor/pairedhands/summon/recall/behindteleport/phase/selected-deco/private-public/XP owner remains sole;actions do not constitute runtime execution.',
        control='Actual scoped victim and known immunity;source-owned status/removal only.',
        selection_range_add='LOCAL200cm enhanced Weiman lastactual phase only,not all roots/permanent selectionrange.'),
      boundaries=['Offline evidence only. The league integration uses isolated session fixtures; no live client or original server validation.',
        '61502/61503/61504 option texts conflict with original names and decorator targets;kept as conflicting_source_not_reinterpreted. Existing original decorator/event remains owner.',
        '62103 name/target metadata also inconsistent with described dash. Separate explicit feature ownership and already_applied_features required.',
        'Native sister owner/model protocol is not currently supplied by this module. Missing owner is a renderer integration gap,not a working actor.',
        'Same-owner scene/Knack resets retain live180s rebirth/30s rest cooldowns;release of an existing sister starts rest30s. Renderer must persist same-owner clock/cooldowns across saves/relogs,not discard namespace to bypass them.',
        'LOCAL unspecified values include sisterpresence1.2,stats1.2,Weiman1.5/+200cm,guard3s/0.5,group10%cap50/gain5max5,inverseQisha4x,sisterQisha2x,areaIncoming0.2,shortcontrols2s.',
        'Longzhu rank effects remain actual selected source owner;not maximum grade.',
        'Transactionvalidate fullstate/resources/profile/scope;discard all on IOfailure. Reset ownnamespace on scene/profile/death and release actual sister via soleowner.'])
    assert len(roots)==14 and len(knacks)==18
    (CORE/'static/skill_semantics/xueyi_feature_matrix.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({k:result[k]for k in('root_count','knack_count','feature_rows','action_kinds','modifier_fields')},ensure_ascii=False));return result
if __name__=='__main__':main()
