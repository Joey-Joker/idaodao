"""14 original root descriptions +18 exact current Knack descriptions/IDs."""
from pathlib import Path
import ast,json,hashlib,sys
CORE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(CORE))
from static.skill_semantics.physical_knack_descriptions import physical_description
# feature,status,behavior test prefix,boundary
ROOTS={
20001001:[('five_actual_original_phases/target/low_air','legacy','wuyun_five','Only authenticated learned root permits exact owner phases;no synthetic extra hits.'),
 ('third_charge_fourth_damage_11tiers','offline_local_damage_proxy_verified','wuyun_five','The actual accepted third-to-fourth input interval drives the explicitly authorized LOCAL 11-tier monotone damage proxy;no input-count charge, native Mul claim, Buff20003032 emission, or Mingyu10 conflation. Original server arithmetic, held-key duration, charge animation and stack UI remain unverified.'),
 ('fifth_phase_final_hit_suppression1s','offline_local_control_transaction_verified','wuyun_five','The original description says to suppress the target but gives no duration or explicit phase;LOCAL final-fifth-hit1s applies to actual private/public NPC, shared-team NPC and the receiving duel player owner only after Store commits. Five authenticated player inputs preserve the first zero-damage stage and the fourth charge quote. A real miss or registered target control immunity rejects suppression;failed Store leaves no lock and the actual poll retry installs once. Shared NPC retries delayed beyond one second start a full one-second lock at target commit, and newly acquired target immunity preserves damage without installing a source-side control copy. Receiver casting is blocked until expiry and replay cannot renew the lock. Other PvP modes and client suppression animation remain unverified.')],
20002001:[('cast_yuling10','conditional_proposal','huasha_ten','Explicit old resource owner gain flag required;atomic new gain only if old owner transferred.'),
 ('mingyu10_consume_once/final4x/suppress1.5','proposal','mingyu_ten','Logical own-source scene Mingyu,not invented raw Buff ID. Actual native Buff synchronization owner remains required.'),
 ('drinking20percent_double_crit','legacy','huasha_three','Original drinking quote retained;no double multiplication.'),
 ('actual_drinking_elite_kill_reset/heal','proposal+legacy','huasha_three','Learned root CD reset intent;unknown large HP recovery stays original/approved reward owner.')],
20003001:[('behind_target_image/pull/continuous350cm','proposal+legacy','dayin_native','Actual original image identity/pose/model/ground/pull/damage owner only;no fabricated coordinates. Missing lifetime explicitly LOCAL5s.'),
 ('selected_longzhu_last_hit90percent_gain10','offline_production_transaction_verified','dayin_native','Current slot4 heart29401/skill group20003001/behavior90401 only. LOCAL last-pulse rule: this one-second pulse is final when its next due pulse is at or beyond the actual delivered image expiry; only a real positive hit consumes one original staged-RNG roll, success<0.9 adds10 to pool9, capped at its current maximum in the same Store-gated Tick. No hit/no roll; failed Store leaves RNG/resource unchanged and retry quotes once.')],
20004001:[('original_forward_dash/large_dingli/low_air','legacy','taxue_seven','Original forward motion proof required;no direction/ground substitute.'),
 ('return7s_within30m_same_layer','offline_production_transaction_verified','taxue_seven','Fresh current pose and verified original return owner;destination is exact captured origin.'),
 ('hit_caiyu_combo','offline_production_transaction_verified','taxue_real','Original description omits the combo multiplier and lease; the existing owner applies an explicitly LOCAL 1.5x bonus for 7s after a real Taxue hit, only against the same target. Entry behavior is covered; original server values and client presentation remain unverified.')],
20005001:[('three_original_area_phases','legacy','taxue_real','Retain actual original phase/quote owner.'),
 ('third_actual_stage_reset_shuyu','offline_production_transaction_verified','taxue_real','Only actual child20005301,once per cast;no ordinal guessed from input count.')],
20006001:[('fixed_original_backstep','legacy','guiqu_original','Requires actual native backward motion token;distance unchanged.'),
 ('area_huanding2s_radius400cm','proposal','guiqu_original','Actual scoped hostile roster and known control immunity required.'),
 ('suppression_admission/motion_immunity','proposal','guiqu_original','Actual motion active and same token/nonpiercing facts;2s LOCAL max lease is not blanket immunity.')],
20007001:[('actual_hit_yuling30','conditional_proposal','shuyu_three','Once per cast,not each area target;explicit legacy gain transfer.'),
 ('prior_dayin_actual_image_follow','proposal+legacy','dayin_native','Original cast-matching own image and actual target;path/continuous damage stays image owner.'),
 ('single_target_extra100','proposal','shuyu_three','Actual exact integer target_count1;respect existing-applied feature list.'),
 ('selected_longzhu_width9/RNG20percent_jieyuCDminus2.5','deferred_selected_rank','shuyu_three','Exact selected grade and RNG owner not unconditionally applied.')],
20009001:[('20s_team_gradual_critdamage_max70','proposal','tiandi_twenty','LOCAL linear0..70% over20s because only maximum/gradual specified;actual within2500cm scoped team roster. Team owner applies source-owned expiry.'),
 ('one_second_stage_area/self_team_armor2s','proposal+legacy','tiandi_twenty','No refresh:unique second used flag preserves original20s end. Actual per-ally phase/geometry owner required.'),
 ('controlled_first_cleanse_only','proposal','tiandi_first','Controlled true clears suppression and grants no other first-stage effect;unknown controlled rejects.'),
 ('controlled_second_cleanse','proposal','tiandi_twenty','Requires active previous first stage and one unused second stage.')],
20011001:[('target_binding','proposal','rumeng_three','LOCAL baseline3s,actual nonboss;unknown never broadens permission. Native control/status renderer required.')],
20012001:[('charged_once_guard_current_hit','proposal','huajian_one','LOCAL0.8s bound;actual charge owner admission and actual still-charging required;only nonpiercing current damage.'),
 ('counter_attacker_huanding2s','proposal','huajian_one','Actual attacker and control immunity;consume guard after first admitted hit,not refresh.')],
20013001:[('target_suppress1s/player_defenseminus10_15s','proposal','jieyu_one','Actual player/immunity facts;source-owned debuff renderer.'),
 ('actual_enemy_image5s/player_combo_inheritance','proposal+legacy','jieyu_one','Image model/actor/subject/original combo remains actual image owner. Parent root/flow/generation source token required.'),
 ('self_team_damage_only/reflection100percent','proposal','mirror_damage','Actual damage receipt and original mirror identity,verified scoped team only;dedup receipt,derived damage cannot recurse.'),
 ('image_expiry/replacement/reset','proposal','jieyu_one','Actual known image removed once;renderer must enforce TTL even if actual identity callback never arrives.')],
20014001:[('XP_cost_original_multiphase_area','legacy','flute_toggle','Do not duplicate old XP cost or grant hidden phases.')],
20015003:[('flute_walk_toggle','proposal+legacy','flute_toggle','Own scene logical toggle;original animation/movement mode renderer required;scene reset clears.')],
20010001:[('chance_absorb/level_dependent_types','offline_local_player_transfer_verified','mingyu_absorption','LOCAL rank-one rule on supported real Wuyun player hits: positive HP damage, one staged-RNG 20% roll, transfer one target Custom0/power9 unit to source power9, then add one logical Mingyu layer after the target commits and ACKs. This resource mapping, chance and amount are offline rules; original per-rank types, NPC target-resource owner, other player attack roots, and native Buff renderer remain unverified.'),
 ('Mingyu10_own_source_cap/scene_lifetime','proposal','mingyu_absorption','Cap10 from Huasha/Rumeng text;scene lifetime LOCAL. Raw Buff ID and native layer wire owner required;20003032 forbidden conflation.')],
}
KNACK={
57102:('single_suppression1s','shuyu_three','Exact original1s.'),57103:('boss_damage25percent','shuyu_three','Actual boss only.'),57104:('count_scaling_cap50percent','shuyu_three','LOCAL10% per extra actual target,capped50%;unknown count no bonus.'),
57302:('dingli_damage10percent','dayin_three','Dingli field,not HP damage.'),57303:('boss_hit_CD_reduction','dayin_three','LOCAL1000ms once/cast;original amount absent.'),57304:('multi_resilience_minus20_10s','dayin_three','Actual count>1;source-owned resilience stat,not crit or defense substitute.'),
57502:('broken_target_extra_control','huasha_three','LOCAL2s suppression;original kind/duration absent.'),57503:('boss20percent_noCD','huasha_three','Actual boss+verified RNG receipt<.2;reset learned root once.'),57504:('drinking_kill_inner_restore100percent','huasha_three','Actual drinking kill only,atomic mana pair bounded max.'),
57702:('return7s','taxue_seven','Current root already describes7s;retained base and explicit branch metadata,no duplicate movement.'),57703:('CD_minus2s','taxue_qisha','Original selected overlay remains owner;do not double subtract.'),57704:('automatic_return_after7s','taxue_qisha','Fresh original return geometry at observed due time;LOCAL5s grace then discard,no fabricated teleport.'),
57902:('charge_superarmor','tiandi_three','Actual native charging fact only;no damage immunity.'),57903:('boss_damage_plus10percent_during20s','tiandi_three','Bound physical row 20009220 grants 10% boss damage during the active status. Critical chance follows the original damage roll.'),57904:('second_armor3s_with_nearby_ally','tiandi_three','Physical row 20009230 checks the party within 25m at recast. Base armor lasts 2s alone and Pojun grants 3s to the caster and eligible allies.'),
58302:('binding_extra1s','rumeng_three','LOCAL baseline3+original1=4s.'),58303:('boss_once_high_damage_no_binding','rumeng_three','LOCAL2x factor because high amount absent;actual admitted original phase owner.'),58304:('actual_path_bind/within25m_ally_Mingyu10','rumeng_three','Actual owner path membership,actual alive scoped teammate within2500cm;logical layers10 once cast,no charge11 alias.')}
def main():
    sources={}
    def read(name):
        raw=(CORE/name).read_bytes();sources[name]=dict(sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw));return json.loads(raw)
    career=read('static/careers/career_skill_profiles.json')['careers'][9]
    descriptions={r['id']:r for r in read('static/skills/description_lua_audit.json')['rows']}
    options=[r for r in read('static/knack/catalog.json')['tables']['KnackCfgTable']if r['eCareer']==9 and not r['bIsKnackPoint']]
    decos=read('static/knack/deco_groups.json')
    tails=read('static/skill_semantics/knack_tail_material.json')['rows']
    tests={n.name for n in ast.walk(ast.parse((CORE/'static/skill_semantics/test_yihua_mechanics.py').read_text('utf8')))if isinstance(n,ast.FunctionDef)and n.name.startswith('test_')}
    def test(prefix):
        matches=[t for t in tests if t.startswith('test_'+prefix)];assert len(matches)==1,(prefix,matches)
        return 'test_yihua_mechanics.py::YihuaMechanicsTests::'+matches[0]
    roots=[]
    for s in career['principal_skills']:
        sid=s['skill_id'];features=[dict(feature=f,implementation=status,
            behavior_test=('test_yihua_dayin_owner.py::DayinProductionTests::test_longzhu_last_positive_pulse_gains_yuling_once_after_store_retry' if f=='selected_longzhu_last_hit90percent_gain10' else
                'test_yihua_wuyun_charge.py::WuyunChargeTests::test_real_earliest_and_long_input_intervals_freeze_reachable_tiers_and_only_one_multiplier' if f=='third_charge_fourth_damage_11tiers' else
                'test_yihua_wuyun_charge.py::WuyunChargeTests::test_wuyun_suppression_is_only_installed_by_the_actual_damaging_fifth_phase' if f=='fifth_phase_final_hit_suppression1s' else test(t)),
            boundary=boundary,live_validated=False,owner_materialization_required=status not in ('offline_production_transaction_verified','offline_local_damage_proxy_verified','offline_local_control_transaction_verified'))for f,status,t,boundary in ROOTS[sid]]
        if sid==20001001:
            suppression=next(f for f in features if f['feature']=='fifth_phase_final_hit_suppression1s')
            suppression['production_tests']=[
                'test_player_combat_yihua_wuyun.py::WuyunPlayerTests::test_five_real_inputs_ack_then_final_receiver_suppression',
                'test_player_combat_yihua_wuyun.py::WuyunPlayerTests::test_final_suppression_blocks_receiver_cast_then_expires_and_cannot_replay',
                'test_player_combat_yihua_wuyun.py::WuyunPlayerTests::test_final_miss_neither_damages_nor_suppresses',
                'test_player_combat_yihua_wuyun.py::WuyunPlayerTests::test_final_hit_respects_receiver_control_immunity',
                'test_player_combat_yihua_wuyun.py::WuyunPlayerTests::test_final_store_failure_keeps_hp_and_control_then_commits_once_on_retry',
                'test_yihua_wuyun_shared.py::WuyunSharedTests::test_fifth_shared_target_store_failure_retries_then_replay_is_idempotent',
                'test_yihua_wuyun_shared.py::WuyunSharedTests::test_shared_receiver_new_immunity_before_commit_rejects_only_suppression']
        if sid==20004001:
            returning=next(f for f in features if f['feature']=='return7s_within30m_same_layer')
            returning['production_tests']=[
                'test_yihua_description_contract.py::YihuaDescriptionTests::test_actual_taxue_has_hit_and_grounded_forward_then_manual_return',
                'test_yihua_description_contract.py::YihuaDescriptionTests::test_actual_taxue_return_over_thirty_meters_is_rejected_without_consuming_anchor']
            combo=next(f for f in features if f['feature']=='hit_caiyu_combo')
            combo['production_tests']=[
                'test_yihua_description_contract.py::YihuaDescriptionTests::test_actual_caiyu_third_resets_shuyu_and_taxue_hit_empowers']
        if sid==20005001:
            reset=next(f for f in features if f['feature']=='third_actual_stage_reset_shuyu')
            reset['production_tests']=[
                'test_yihua_description_contract.py::YihuaDescriptionTests::test_actual_caiyu_third_resets_shuyu_and_taxue_hit_empowers',
                'test_yihua_description_contract.py::YihuaDescriptionTests::test_actual_caiyu_third_miss_does_not_reset_shuyu',
                'test_yihua_description_contract.py::YihuaDescriptionTests::test_actual_caiyu_third_store_failure_retries_and_replay_resets_once']
        if sid==20012001:
            for feature in features:
                feature['production_tests']=[
                    'test_player_combat_yihua_huajian.py::HuajianPlayerTests::test_actual_guard_immunizes_one_player_hit_and_huanding_two_seconds',
                    'test_player_combat_yihua_huajian.py::HuajianPlayerTests::test_guard_expired_before_player_hit_does_not_cancel_damage',
                    'test_player_combat_yihua_huajian.py::HuajianPlayerTests::test_target_store_failure_preserves_guard_then_retries_once']
                feature['implementation']='offline_production_transaction_verified'
        if sid==20010001:
            absorption=next(f for f in features if f['feature']=='chance_absorb/level_dependent_types')
            absorption['production_tests']=[
                'test_player_combat_yihua_wuyun.py::WuyunPlayerTests::test_mingyu_local_transfer_retries_and_replays_once',
                'test_player_combat_yihua_wuyun.py::WuyunPlayerTests::test_mingyu_local_transfer_skips_empty_target_pool',
                'test_player_combat_yihua_wuyun.py::WuyunPlayerTests::test_mingyu_local_transfer_skips_full_source_pool',
                'test_player_combat_yihua_wuyun.py::WuyunPlayerTests::test_mingyu_local_transfer_records_failed_local_roll',
                'test_player_combat_yihua_wuyun.py::WuyunPlayerTests::test_mingyu_unavailable_pool_keeps_wuyun_player_hit']
        verified_statuses=('offline_production_transaction_verified',
                           'offline_local_damage_proxy_verified',
                           'offline_local_control_transaction_verified')
        for feature in features:
            feature['owner_materialization_required']=feature['implementation'] not in verified_statuses
        roots.append(dict(root=sid,name=s['name'],original_description=descriptions[sid]['tips'],original_detailed=descriptions[sid]['detailed'],original_definition=s['definition'],features=features))
    knacks=[]
    for k in options:
        feature,t,boundary=KNACK[k['iKnackID']];g=str(k['iSkillDecoID'])
        implementation='offline_production_transaction_verified' if k['iKnackID']==57103 else 'pure_proposal+explicit_original_owner_delegation'
        row=dict(knack_id=k['iKnackID'],name=k['szKnackName'],original_description=k['szKnackTips'],group=int(g),physical_ids=decos['groups'][g],server_meta=decos['server_meta'][g],feature=feature,behavior_test=test(t),boundary=boundary,implementation=implementation,live_validated=False)
        if k['iKnackID']==57103:
            row['production_tests']=['test_yihua_description_contract.py::YihuaDescriptionTests::test_actual_shuyu_qisha_boosts_registered_boss_only']
        if k['iKnackID']==57104:
            row['production_tests']=[
                'test_yihua_description_contract.py::YihuaPublicTests::test_actual_shuyu_pojun_counts_zero_damage_confirmed_hit',
                'test_yihua_description_contract.py::YihuaDescriptionTests::test_shuyu_pojun_excludes_misses_and_caps_extra_damage']
        row.update(physical_description(k,decos,tails))
        if k['iKnackID']==57903:
            row.update(implementation='offline_boss_and_normal_damage_verified',
                       production_tests=['test_yihua_description_contract.py::YihuaDescriptionTests::test_actual_tiandi_qisha_adds_ten_percent_only_against_boss'])
        if k['iKnackID']==57904:
            row.update(implementation='offline_solo_and_connected_party_armor_verified',
                       production_tests=['test_yihua_description_contract.py::YihuaDescriptionTests::test_actual_tiandi_second_damage_and_local_armor',
                                         'test_yihua_description_contract.py::YihuaTeamTests::test_actual_late_tiandi_second_armor_outlives_initial20s'])
        knacks.append(row)
    source=(CORE/'native_yihua_mechanics.py').read_text('utf8');tree=ast.parse(source)
    kinds=sorted({n.args[0].value for n in ast.walk(tree)if isinstance(n,ast.Call)and isinstance(n.func,ast.Attribute)and n.func.attr=='action'and n.args and isinstance(n.args[0],ast.Constant)})
    mods=sorted({n.args[2].value for n in ast.walk(tree)if isinstance(n,ast.Call)and isinstance(n.func,ast.Name)and n.func.id=='_mod'and len(n.args)>2 and isinstance(n.args[2],ast.Constant)})
    for name in ('native_yihua_mechanics.py','native_career_primary_batch.py','native_yihua_wuyun_charge.py','native_changsheng_five_source.py','native_career_manual_groups.py','native_career_sequence.py','native_career_cast_bridge.py','native_career_mechanic_state.py','native_career_owner_facts.py','native_player_combat_targets.py','native_player_combat_phase.py','native_player_combat_receiver.py','native_player_combat_service.py','static/skill_semantics/test_yihua_mechanics.py','static/skill_semantics/test_yihua_wuyun_charge.py','native_skill_buff_layers.py'):
        raw=(CORE/name).read_bytes();sources[name]=dict(sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw))
    integration_tests=('test_yihua_description_contract.py::YihuaDescriptionTests','test_player_combat_yihua_huajian.py::HuajianPlayerTests','test_yihua_wuyun_charge.py::WuyunChargeTests::test_actual_three_inputs_hold_then_fourth_original_target_quote_and_fifth_no_charge','test_yihua_wuyun_charge.py::WuyunChargeTests::test_real_earliest_and_long_input_intervals_freeze_reachable_tiers_and_only_one_multiplier','test_yihua_dayin_owner.py::DayinProductionTests','test_player_combat_yihua_wuyun.py::WuyunPlayerTests','test_yihua_wuyun_shared.py::WuyunSharedTests::test_fifth_shared_target_store_failure_retries_then_replay_is_idempotent','test_yihua_wuyun_shared.py::WuyunSharedTests::test_shared_receiver_new_immunity_before_commit_rejects_only_suppression')
    for reference in integration_tests:
        name=reference.split('::',1)[0];raw=(CORE/'static/skill_semantics'/name).read_bytes()
        sources['static/skill_semantics/'+name]=dict(sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw))
    for name in ('static/skill_semantics/physical_knack_descriptions.py','static/skill_semantics/test_player_combat_session.py',
                 'static/skill_semantics/test_longshou_party_entry.py',
                 'native_longshou_party_combat.py'):
        raw=(CORE/name).read_bytes();sources[name]=dict(sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw))
    for name in ('native_player_combat_yihua_wuyun.py','native_player_combat_control.py',
                 'native_player_combat_skills.py','native_player_combat_damage.py',
                 'native_player_combat_yihua_huajian.py','native_player_combat_incoming.py',
                 'native_career_incoming.py',
                 'native_career_effects.py','native_longshou_party_combat.py',
                 'static/skill_semantics/test_player_combat_yihua_wuyun.py',
                 'static/skill_semantics/test_player_combat_yihua_huajian.py',
                 'static/skill_semantics/test_yihua_wuyun_shared.py'):
        raw=(CORE/name).read_bytes();sources[name]=dict(sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw))
    result=dict(schema='yihua14-root18-knack-full-feature-matrix-v1',career=9,root_count=len(roots),knack_count=len(knacks),feature_rows=sum(len(r['features'])for r in roots)+18,status='PARTIAL_OFFLINE_ENTRY_OWNER_PROOFS_NATIVE_CLIENT_UNVERIFIED',roots=roots,knack_options=knacks,sources=sources,action_kinds=kinds,modifier_fields=mods,
      integration_evidence=dict(route='Original typed cast through the composed Entry and temporary Store; selected Yihua description cases, the five-phase Wuyun LOCAL charge owner, and the native Dayin image/transport owner.',tests=list(integration_tests),live_validated=False),
      required_facts=dict(common=['exact scope','powers','now','authenticated root/phase/flow/generation/ordinal/event_id','accepted or actual hit/damage facts'],
        motion=['pose_verified','forward_motion_owner_verified','return_motion_owner_verified','original backstep_motion_token','motion_active'],
        images=['actual image actor distinct from owner/subject','identity_verified','pose_fresh','source_actor','exact scope','image_kind dayin|mirror','subject','parent_cast root:generation:flow','alive','actual position/layer'],
        teams=['team_roster_verified','team entries actor/scope/team_verified/alive/position','hostile_roster_verified and hostile entries scoped/hostile_verified/alive/control_immune'],
        mirror_damage=['mirror_hit actual impact','damage_proven=true','derived_damage=false','actual_damage positive integer','damage_source_actor','damage_event_token unique original damage receipt'],
        resources=['legacy_yuling_gain_applied explicit bool','Mingyu LOCAL receipt binds Request/source/target/skill/rank/roll and both power9 before/after pairs','rank-one real Wuyun player hits only; target Custom0/power9 minus one and source power9 plus one are installed by their own owners after receiver commit/ACK; NPC target-resource remains unavailable'],
        RNG=['owner verified rng_event_token/rng_roll_verified and unit-interval rng_roll;do not reuse unproved synthetic random values','renderer should supply separate receipt per feature'],
        controls=['target/attacker control immunity actual bool','actual boss/player/broken-Dingli/drinking/killed/elite facts','huajian charge admission and actual charging','nonpiercing damage/control facts']),
      renderer_contracts=dict(career_layers='Logical Mingyu own-source0..10;buff_id null is intentional. Bind only a proved original/native owner mapping. Never reinterpret charge11 Buff20003032.',
        mingyu_absorption='LOCAL rank-one Wuyun player route: verified positive damage consumes one source-staged RNG draw; success<0.2 transfers one target Custom0/power9 unit into source power9 and adds one logical layer after receiver commit/ACK. The 20% chance, one-unit amount and Custom0 mapping are offline rules. Other attack roots and NPC resource owners, higher-rank resource types and native layer renderer remain open.',
        owned_reflected_damage='Source owns ally membership,actual mirror identity/lifetime and target alive/scope.100% actual receipt amount.derived_damage=true prevents recursion;dedup original_event globally as well as plan.',
        team_modifier='Source-owned exact initial targets and20s expiry;crit_damage_add max0.7 with explicit LOCAL linear formula. No team state write without owner validation/CAS.',
        remove_owned_image='Only exact image/source actor;enforce native5s TTL even if registration callback absent. Do not remove subject or another actor image.',
        control='Source-owned native status,known immunity;use resilience_multiplier/physical_defense_multiplier as correct stat fields,not HP multipliers.',
        delegate_mechanic='Existing native animation/phase/quote/path/image/XP/selected-rank owner remains sole. No hidden skill learning or object creation.'),
      boundaries=['No live game startup or client control. Selected tests execute original typed casts through the composed Entry and temporary Store; Dayin tests exercise its owner transport.',
        'This partial offline evidence does not close every row: proposal/deferred tags and their named native-owner, original-value, and live-client gaps remain authoritative.',
        'Raw 20002001/20007001/20010001/20013001 full callbacks absent in current325 captured rows;prefix/tips preserved,missing parameters marked LOCAL.',
        '20010001 is verified only for rank-one supported Wuyun player hits using the explicit LOCAL Custom0/power9 mapping. NPC facts expose only HP/Dingli, other Yihua player attack roots are not routed through this feature, and original higher-rank resource types, chance/amount and native Mingyu Buff display are unverified.',
        'Other Longzhu selected ranks/probabilities remain deferred;never grant an unselected grade. Wuyun actual accepted-input elapsed has a tested LOCAL damage proxy, while original held-key timing and client charge animation/stack UI remain unverified.',
        'State/powers must CAS validate and commit atomically;discard whole plan on IO failure. Reset namespace on scene/profile/death.',
        'Original damage/phases/RNG-source/movement/visual/control/team effects still need owner renderer and real offline verification.'])
    assert len(roots)==14 and len(knacks)==18
    (CORE/'static/skill_semantics/yihua_feature_matrix.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({k:result[k]for k in('root_count','knack_count','feature_rows','action_kinds','modifier_fields')},ensure_ascii=False));return result
if __name__=='__main__':main()
