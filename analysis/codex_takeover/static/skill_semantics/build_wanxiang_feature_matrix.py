"""Join Wanxiang roots and canonical knack forms to current production evidence."""
from pathlib import Path
import hashlib,json,sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
import native_wanxiang_mechanics as w
from native_knack_semantics import resources
PLAYER_COUNTER_MODULE='static.skill_semantics.test_wanxiang_player_counter_production.WanxiangPlayerCounterTests.'
PLAYER_COUNTER_TESTS=[PLAYER_COUNTER_MODULE+name for name in(
 'test_paid_successful_block_counter_applies_once_and_counts_settled_player',
 'test_original_receiver_store_failure_has_no_counter_until_retry',
 'test_counter_target_store_failure_retries_same_request_once',
 'test_unpaid_guard_cannot_produce_free_counter',
 'test_actual_miss_does_not_counter_or_grant_shenyun',
 'test_pojun_real_contact_scales_only_the_confirmed_player',
 'test_pojun_real_battlefield_counter_scales_from_two_settled_player_contacts',
 'test_rear_attack_does_not_trigger_guard_counter',
 'test_expired_guard_does_not_trigger_counter')]
PLAYER_ROUTE_BOUNDARY_TESTS=[PLAYER_COUNTER_MODULE+
 'test_fourth_guard_success_routes_auto_guizhen_through_settled_player_contact']
PLAYER_PAID_FIFTH_TEST=('static.skill_semantics.test_wanxiang_player_counter_production.'
 'WanxiangPaidManualFifthTests.test_fourth_guard_then_paid_manual_fifth_uses_new_cast_and_settles_once')
QISHA_TARGET_TEST=('static.skill_semantics.test_wanxiang_guard_qisha_target_boundary.'
 'WanxiangQishaTargetSelectionTests.test_canonical_nonplayer_only_form_selects_npc_from_mixed_roster')
QISHA_NPC_PRODUCTION_TESTS=[
 'static.skill_semantics.test_wanxiang_original_core_knacks.OriginalCoreKnackTests.'+name
 for name in ('test_guard_qisha_actual_npc_direct_area_spends_all_points_monotonically',
              'test_guard_qisha_failed_store_does_not_spend_or_damage')]
QISHA_TARGET_TESTS=[QISHA_TARGET_TEST,*QISHA_NPC_PRODUCTION_TESTS]
CORE_QISHA_NPC_DAMAGE_TEST=(
 'static.skill_semantics.test_wanxiang_original_core_knacks.OriginalCoreKnackTests.'
 'test_core_qisha_actual_npc_damage_multiplier_through_entry')
SOURCE_PATHS=['native_wanxiang_mechanics.py','native_career_mechanic_state.py','native_entry_skills.py',
 'native_knack_semantics.py','native_career_enhancements.py','static/knack/deco_groups.json',
 'static/skill_semantics/career_contract_inventory.json','static/skill_semantics/test_wanxiang_mechanics.py',
 'native_wanxiang_original_attack_knacks.py','native_wanxiang_original_core_knacks.py','native_wanxiang_liuyun.py',
 'native_career_knack_text.py','static/skill_semantics/test_wanxiang_original_attack_knacks.py',
 'native_player_combat_wanxiang_counter.py','native_player_combat_skills.py',
 'native_player_combat_relation.py','native_player_combat_service.py',
 'native_player_combat_incoming.py','native_player_combat_damage.py',
 'native_player_combat_heguang.py','native_player_combat_receiver.py',
 'native_player_combat_transfer.py','native_player_combat_phase.py',
 'native_player_combat_control.py','native_player_combat_wanxiang_pojun.py',
 'native_wanxiang_player_guard.py','native_wanxiang_guard_counter.py',
 'native_career_sequence.py','native_career_incoming.py','family_league.py',
 'native_raid_team.py','static/skill_semantics/test_player_combat_session.py',
 'static/skill_semantics/test_wanxiang_player_counter_production.py',
 'static/skill_semantics/test_wanxiang_original_core_knacks.py',
 'static/skill_semantics/test_wanxiang_guard_qisha_target_boundary.py']
ATTACK_EVIDENCE_PATH='static/skill_semantics/wanxiang_current_specialist_evidence.json'
def source_snapshot():
 return {p:dict(bytes=(ROOT/p).stat().st_size,sha256=hashlib.sha256((ROOT/p).read_bytes()).hexdigest())for p in SOURCE_PATHS}
def source_manifest_hash(snapshot):
 return hashlib.sha256(json.dumps(snapshot,sort_keys=True,separators=(',',':')).encode()).hexdigest()
PLAYER_COUNTER_BOUNDARIES=[
 '双连接切磋普通已付款守势、真实格挡及受方Store/settled ACK链路已有专项报告；其他PvP模式和客户端表现未验收。',
 '破军真人专项已验证两个敌对真人分别完成接触与应用结算、倍率1.1；其他PvP模式、更高人数和客户端表现仍开放，旧纯helper证据不能替代。',
 '四神韵自动归真和手动付款第五式均已验证来源绑定真人接触/伤害结算；原生控制动画仍开放。七杀按原文仅命中非玩家，混合目标规则及NPC生产路径已有专项，不作为真人伤害开放项。']
def build():
 c=next(x for x in json.loads((ROOT/'static/skill_semantics/career_contract_inventory.json').read_text('utf8'))['careers']if x['career_id']==13)
 current=json.loads((ROOT/'static/skill_semantics/wanxiang_description_contract_20261108.json').read_text('utf8'))
 current_roots={r['skill_id']:r for r in current['roots']}
 current_knacks={r['knack_id']:r for r in current['knacks']}
 observations=current['observations']
 root_observations={o['root']:o for o in observations if o['group'] is None}
 knack_observations={o['group']:o for o in observations if o['group'] is not None}
 material=resources();forms=[]
 for original in c['all_knack_options']:
  x=dict(original);gid=x['decorator_group_id'];rows=[]
  for did in material['catalog']['groups'][str(gid)]:
   d=material['catalog']['definitions'][str(did)];tail=material['tails'][str(did)]
   rows.append(dict(physical_row=did,fields=d['fields'],operation_type=d['type'],
    targets=d['level_group_ids'],numeric_prefix=d['numeric_prefix'],
    decoded_tail=tail,sources=d['sources']))
  prior_status='partial_original_material_only'if gid in w.KNOWN_KNACK_SCALARS else'pending_placeholder_and_missing_original_payload'
  evidence=current_knacks[x['knack_id']];observation=knack_observations[gid]
  assert observation['accepted']['accepted'] and observation['composed'] and not observation['phase_exceptions'] and not observation['phase_rejections']
  x.update(status='production_description_scope_verified_with_explicit_native_gaps',
   prior_physical_material_status=prior_status,live_verified=False,full_effect_implemented=False,
   original_native_effect_complete=False,placeholder_text_is_not_effect=True,
   current_description_implementation=evidence['implementation'],
   current_description_contract_audit=evidence['audit_state'],
   production_observation=observation,production_observation_scope='form_cast',
   production_regression_suites=current['validation']['recorded_regression']['suites'],
   physical_material=rows,verified_scalar_subset=w.KNOWN_KNACK_SCALARS.get(gid,()),
   existing_sole_owners=['native_knack_semantics','native_career_enhancements','native_entry_precast'],
   pure_candidate_test='static/skill_semantics/test_wanxiang_mechanics.py; pure evaluator tests are not the production route proof')
  x['description_original']=evidence['description']
  x['placeholder_description']=evidence['placeholder_description']
  x['canonical_description_source']=evidence['canonical_source']
  if x['knack_id'] in (63102,63204,63502,63604):
   x['status']='player_condition_rules_verified_production_player_source_open'
  elif x['knack_id'] in (63104,63304,63404,63504):
   x['status']='offline_production_subset_verified_multiplayer_conditions_open'
  if x['knack_id']==63404:
   x.update(status='reported_player_counter_two_settled_contacts_and_paid_manual_fifth_verified',
    independent_player_production_tests=[PLAYER_COUNTER_TESTS[5],PLAYER_COUNTER_TESTS[6]],
    independent_player_verified_scope='历史离线战场联赛报告：两个敌对真人分别完成接触与应用settled ACK，计数2并按当时LOCAL规则倍率1.1；另有手动付款第五式闭环专项报告，当前源码稳定性未复核。',
    independent_player_remaining_boundaries=PLAYER_COUNTER_BOUNDARIES,
    independent_player_evidence_status='historical_multiplayer_subtest_report;current_source_stability_unverified')
   x.update(independent_paid_fifth_player_test=PLAYER_PAID_FIFTH_TEST,
    independent_paid_fifth_verified_scope='历史专项报告：真实第四次成功格挡后新付款ROOT Cast的身份、付款证明及generation绑定，真人接触与应用各一次、settled ACK命中、正伤害、真人压制控制提交且同flow重放不重复结算；当前源码稳定性未复核。',
    independent_paid_fifth_evidence_status='historical_offline_paid_cast_report_source_stability_unverified_native_animation_open')
  if x['knack_id']==63603:
   x.update(independent_npc_damage_test=CORE_QISHA_NPC_DAMAGE_TEST,
    independent_npc_damage_verified_scope='历史报告：Entry与临时Store对照中，乾坤七杀有效期内破军势NPC伤害为无七杀对照的1.15倍；当前源码稳定性未复核，未覆盖玩家减伤与客户端表现。')
  forms.append(x)
 fs=w.feature_matrix()
 for f in fs:
  audit=current_roots[f['root']];observation=root_observations[f['root']]
  assert observation['accepted']['accepted'] and observation['composed'] and not observation['phase_exceptions'] and not observation['phase_rejections']
  f['prior_candidate_status']=f['status']
  f['status']='root_cast_observed_individual_effect_open'
  f['production_consumers']=audit['consumer'];f['production_implementation']=audit['implementation']
  f['production_observation']=observation
  f['production_observation_scope']='root_cast'
  f['production_regression_suites']=current['validation']['recorded_regression']['suites']
  f['runtime_verified']=False
  if f['feature'] in ('zong.air','guan.air'):
   f['status']='low_air_rule_present_native_client_acceptance_open'
  elif f['feature']=='ranqing.rank':
   f['status']='local_paid_fuxin_rank_production_verified_native_rank_encoding_open'
  elif f['feature'] in ('yong.control','nijun.cleanse','nijun.launch','dun.retreat','moyun.retreat','dash.rush','zong.healing'):
   f['status']='offline_server_subset_verified_native_air_motion_or_player_control_open'
  if f['feature'] in ('guard.start','guard.counter','guard.shenyun'):
   f.update(status='reported_offline_player_guard_subset_verified_full_feature_and_client_open',
    independent_player_production_tests=PLAYER_COUNTER_TESTS,
    independent_player_verified_scope='历史双Coordinator、独立socket owner及临时Store报告：已付款守势反击、真实接触/伤害settled ACK后神韵只增一次；破军双目标结算命中并按LOCAL倍率1.1；未付款、落空、背后、过期拒绝，Store失败重试及重放幂等。当前源码稳定性未复核。',
    independent_player_remaining_boundaries=PLAYER_COUNTER_BOUNDARIES,
    independent_player_evidence_status='historical_multiplayer_subtest_report;current_source_stability_unverified',
    player_runtime_subset_verified=True)
  if f['feature']=='guard.guizhen':
   f.update(independent_player_boundary_tests=PLAYER_ROUTE_BOUNDARY_TESTS,
    independent_player_boundary_scope='第四次成功格挡先按原回执结算反击，再由同一原受方依据回执派生归真第五段；第五段实际对真实玩家完成接触与伤害settled ACK。该证据不覆盖手动付款第五式原始施放映射。',
    independent_player_boundary_status='historical_auto_guizhen_and_manual_paid_fifth_player_route_reports_source_stability_unverified_native_animation_open')
   f.update(independent_paid_fifth_player_test=PLAYER_PAID_FIFTH_TEST,
    independent_paid_fifth_status='historical_paid_manual_fifth_player_route_report_source_stability_unverified_native_animation_open')
  f['test']='static/skill_semantics/test_wanxiang_mechanics.py'
 sources=source_snapshot()
 attack_evidence_path=ROOT/ATTACK_EVIDENCE_PATH
 attack_evidence=json.loads(attack_evidence_path.read_text('utf8'))if attack_evidence_path.exists()else None
 attack_evidence_current=bool(attack_evidence and attack_evidence.get('result')=='passed'
  and attack_evidence.get('source_stable')is True
  and attack_evidence.get('source_manifest_before_sha256')==attack_evidence.get('source_manifest_after_sha256')
  and attack_evidence.get('source_manifest_after_sha256')==source_manifest_hash(sources)
  and attack_evidence.get('source_hashes')==sources
  and attack_evidence.get('test_count')==len(attack_evidence.get('test_ids',())))
 legacy_source_mismatches=[]
 for row in current.get('sources',[]):
  path=row['path'];expected=row['sha256']
  actual=hashlib.sha256((ROOT/path).read_bytes()).hexdigest()if (ROOT/path).is_file()else None
  if actual!=expected:legacy_source_mismatches.append(path)
 contract_fingerprint_status='matches'if not legacy_source_mismatches else 'stale'
 qisha_evidence=dict(description='七杀：可以直接原地施放四象归真，伤害范围扩大，但仅会命中非玩家目标。施放时会清空神韵，消耗越多神韵造成的伤害越高。',
  tests=QISHA_TARGET_TESTS,test_count=len(QISHA_TARGET_TESTS),
  result='historical_report_passed',source_stable=False,
  source_manifest_before_sha256=None,
  source_manifest_after_sha256=None,source_count=len(sources),
  source_behavior='native_wanxiang_original_core_knacks._targets(d, 800, players=False) selects non-player targets only',
  verified_scope='Historical report: mixed player/NPC offline roster proposed the NPC only; original NPC tests reported direct-area damage, monotonic all-point spend, and Store-failure rollback. Current source stability was not rechecked.',
  test_execution='historical targeted source tests were reported passed; current source stability is not asserted; no player-damage route or client animation is claimed',
  player_damage_route_claimed=False,client_validated=False,
  source_paths=['native_wanxiang_original_core_knacks.py','static/skill_semantics/test_wanxiang_guard_qisha_target_boundary.py','static/skill_semantics/test_wanxiang_original_core_knacks.py'])
 core_qisha_damage_evidence=dict(
  description='墨点乾坤·七杀：持续期间自身对非玩家目标伤害提高15%，对玩家目标伤害降低100%。',
  tests=[CORE_QISHA_NPC_DAMAGE_TEST],test_count=1,result='historical_report_passed',
  verified_scope='Historical report: real Entry casts compared the same NPC Pojun route with and without the active Core Qisha lease; damage ratio was 1.15. Current source stability was not rechecked.',
  test_execution='historical focused offline production-entry run using temporary Stores was reported passed; current source stability is not asserted; player damage and client presentation are not claimed',
  source_stable=False,source_manifest_before_sha256=None,
  source_manifest_after_sha256=None,source_count=len(sources),
  player_damage_route_claimed=False,client_validated=False,
  source_paths=['native_wanxiang_original_core_knacks.py','static/skill_semantics/test_wanxiang_original_core_knacks.py'])
 stable_player_test=dict(test=PLAYER_COUNTER_TESTS[6],result='historical_report_passed',source_stable=False,
  source_manifest_before_sha256=None,
  source_manifest_after_sha256=None,
  source_count=len(sources),elapsed_seconds=49.139,elapsed_scope='historical_focused_six_test_run',
  scope='offline_family_league_two_enemy_players;two_contact_and_two_apply_jobs_settled;LOCAL_pojun_multiplier_1.1;not_live_game_client',
  tests_run=[PLAYER_COUNTER_TESTS[6],PLAYER_PAID_FIFTH_TEST,*QISHA_TARGET_TESTS,CORE_QISHA_NPC_DAMAGE_TEST])
 return dict(schema='wanxiang-full-description-feature-matrix-v1',career=13,name=c['name'],
  status=('CURRENT_DESCRIPTION_CONTRACT_SOURCE_FINGERPRINTS_MATCH'if contract_fingerprint_status=='matches'else'CONTRACT_SOURCE_FINGERPRINT_STALE')+';'+('CURRENT_ORIGINAL_ATTACK_SUITE_SOURCE_STABLE'if attack_evidence_current else'ORIGINAL_ATTACK_SUITE_CURRENT_SOURCE_REVALIDATION_REQUIRED')+';NATIVE_PVP_CLIENT_GAPS_OPEN',root_count=len(c['skills']),
  current_form_count=len(forms),feature_count=len(fs),new_pure_feature_count=sum(x['owner']=='new'for x in fs),
  pure_candidate_tests_passed=86,no_game_operations=True,no_real_store=True,
  independent_player_production_evidence=dict(
   tests=PLAYER_COUNTER_TESTS,test_count=len(PLAYER_COUNTER_TESTS),
   boundary_tests=PLAYER_ROUTE_BOUNDARY_TESTS,boundary_test_count=len(PLAYER_ROUTE_BOUNDARY_TESTS),
   boundary_evidence_scope='fourth_guard_automatic_guizhen_and_new_manual_paid_fifth_cast_are_source_bound_and_settled',
   evidence_scope='independent_actual_paid_player_guard_route;not_historical_contract_or_helper_only',
   test_execution='matrix generator does not run tests;the 34-test run and focused multiplayer/Qisha tests are historical reports without current source-stability proof;see independent_original_attack_current_regression for the separately recorded scoped suite and its current source-stability check',
   reported_suite_test_count=34,reported_suite_seconds=96.086,
   source_provenance='sources contains current build-time hashes;historical multiplayer reports are not asserted stable against them',
   source_stable_multiplayer_test=stable_player_test,
   source_stable_current_regression_verified=False,live_validated=False,
   remaining_boundaries=PLAYER_COUNTER_BOUNDARIES),
  independent_qisha_nonplayer_target_evidence=qisha_evidence,
  independent_core_qisha_npc_damage_evidence=core_qisha_damage_evidence,
  independent_original_attack_current_regression=dict(
   path=ATTACK_EVIDENCE_PATH,evidence=attack_evidence if attack_evidence_current else None,
   result=attack_evidence.get('result')if attack_evidence else 'not_run',
   current_source_stable=attack_evidence_current,
   note='Fresh original Wanxiang attack-knack focused suite; valid only while the full source_hashes map matches current sources.'),
  independent_paid_manual_fifth_evidence=dict(test=PLAYER_PAID_FIFTH_TEST,
   status='historical_offline_paid_cast_report_source_stability_unverified_native_animation_open',
   test_execution='historical targeted real two-Coordinator production test report; current source stability is not asserted; does not run the full matrix suite',
   verified_scope='Historical report: fourth successful guard; new actual paid ROOT Cast identity and generation; contact and apply settled ACK; positive damage; suppression control; same-flow replay does not repeat settlement. Current source stability was not rechecked.',
   elapsed_seconds=49.139,elapsed_scope='focused_six_test_run',
   live_validated=False,source_stable_current_regression_verified=False,
   source_manifest_before_sha256=None,
   source_manifest_after_sha256=None,source_count=len(sources)),
  current_description_contract=dict(path='static/skill_semantics/wanxiang_description_contract_20261108.json',
   schema=current['schema'],date=current['date'],
   sha256=hashlib.sha256((ROOT/'static/skill_semantics/wanxiang_description_contract_20261108.json').read_bytes()).hexdigest(),
   evidence_scope='recorded_contract_regressions;generator_does_not_run_tests',
   typed_observations=current['validation']['typed_observations'],admitted=current['validation']['admitted'],
   recorded_regression_tests=current['validation']['recorded_regression']['tests'],
   recorded_regression_success=current['validation']['recorded_regression']['success'],
   supplemental_regression_tests=current['validation']['current_supplemental_regression']['tests'],
   source_fingerprint_status=contract_fingerprint_status,
   source_fingerprint_mismatches=legacy_source_mismatches,
   remaining=current['remaining']),
  roots=[{k:x[k]for k in('root_skill_id','name','symbol','description_original','description_source','is_runtime_learned_root')}for x in c['skills']],
  features=fs,forms=forms,local_policy=w.POLICY_VALUES,
  sources=sources,
  original_literals=dict(stance_buff=150011,wenmo_wire_index=9,shenyun_wire_index=10,shenyun_cap=4,
   basic_each_phase_wenmo=10,pojun_hit_wenmo=25,guard_strong_window_seconds=1,
   guard_counter_range_cm=2500,guard_counter_hit_shenyun=1,guard_liuyun_second_seconds=10,
   zong_rush_cm=1800,zong_hit_wenmo_cost=50,zong_damage_multiplier=1.2,zong_healing_cd_ms=10000,
   qian_wenmo_cost=50,qian_core_wenmo_cost=100,qian_damage_add=.2,qian_core_damage_add=.4,
   liuyun_first_interval=.25,liuyun_first_hit_wenmo=3,liuyun_second_hit_wenmo=20,
   liuyun_core_damage_add=.2,nijun_armor_seconds=1,guan_blood_threshold_percent=20,
   guan_blood_multiplier=2,core_seconds=25,core_initial_wenmo=50,core_initial_shenyun=1,
   core_tick_wenmo=2,core_armor_seconds=2,diantai_cost=15,qinran_seconds=1800,
   diantai_fuxin_extra_heal_cap=.2,qinran_low_hp_threshold=.5,qinran_enhanced_healing_received_multiplier=1.3,
   ranqing_seconds=20,ranqing_tick_seconds=1,ranqing_cost=10,ranqing_fuxin_cap=.5,
   ranqing_higher_rank_extension_seconds=1,biluo_cost=20,biluo_fuxin_cap=.5,
   biluo_enhanced_low_hp_heal_multiplier=1.5,channel_nonplayer_damage_multiplier=.5,
   ward_stages=4,ward_shield_seconds=30,ward_initial_shield_seconds=5,ward_cost=30,
   ward_fuxin_cap=.5,moyun_speed_seconds=10,xumo_seconds=5,xumo_total_wenmo_cap=100,
   xumo_min_mana_cost=25,xumo_min_wenmo=5,xumo_max_mana_cost=100,xumo_max_wenmo=20,
   fuxin_consume_all=True,fuxin_enhanced_requires=4,dash_rush_cm=1500),
  actions=['revoke_owned_effects','stance','interrupt_channel','movement','cooldown_set',
   'cleanse','stat_lease','control_area','entry_branch','followup_damage','party_mark_replace',
   'require_party_mark_claim','heal_target','shield_visual','shield_target','delegate',
   'attack_shape','control','counter_attack','cooldown','periodic_area_damage'],
  modifiers=['allow_low_airborne','allow_while_suppressed','allow_while_launched',
   'replace_builtin_heal','replace_builtin_ward','damage_multiplier','determination_multiplier',
   'force_crit','immune_control','incoming_damage_multiplier','force_block','incoming_damage_override'],
  sole_owner_rules=[
   'Original actor costs/XP500/coefficients/basicandYong phaseordering/God/Shenbing remain soleexistingowners.',
   'Paid_costs9 trusted samecast receipt offsets newdescription cost;WARDoriginalCostExtra30 mustnotchargeagain.',
   'OldEntryWARDward_until8s/dingli20% mitigation conflictswith currentfourfinite shields;replace_builtin_ward1 requires removingthat narrowoldhandler,notrunningparallel.',
   'Selectedoriginalphysical scalar/tail/precast overlays already own63302/63304 knownsubset.No doubleapplication or guessedfield72payload.'],
  integration_invariants=[
   'Allphases purePlan fromdetachedstate;aggregateall HP/powers9/10/partyrecipient/shieldchanges withoneexistingauthorityStore before namespaceinstall/actions. PurchaseStore inventory schema doesnotaccept9/10.',
   '150011 originalcombat/healing gate. STANCE onlyprovedbattleFalse. ZONGexplicithealing branchmustbypassonlyits incompatibleold150011rootgate;allothers retainoriginalgates. HealZONG10sCD/armor/nocost/passthrough targetcollision.',
   'QIAN50or100 consumesatcast,boost20%or40%(not1.44) andShenyun1or2. ZONG20%boostquotedbefore_damage,onlytruehit actuallyspends50/grants1.No whiffcharge/pregrant.',
   'GUARDneeds actualenemyattacker/generation/frontalorblockproof;1sstrong onlymanualstart. Counterflyingink25m actualhit matchingreceipt/actor/gen grantsShenyun. Fourthblock autoGuiZhen andone3smanual rootbranch,not arbitraryhiddenC2S.',
   'GUARDGuiZhen noShenyuncost because currenttextdoesnotstateit;LOCALfallback Pojun2x,originalGuizhenchildrowabsent.Nativepose/model pending.10sLiuyunsecondtoken mustbypassrootCD once withdetermination2xLOCAL.',
   'Liuyun0.25s scheduler replacesoldgenericcontinuousschedule;actualeachdamagehit3wenmo wholeAOEonce,second20once. Secondrootinput cancelsfirstschedule andpreservesrootCD/fees. GUANfirsttruehit opens3ssecond leasewithtargetgenCAS.',
   'Party/friend facts explicitactor/hp/alive/scope/generation/distance. no party/friend proof=no recipient. DianTai requiresparty_id;party_mark_replace atomically evictsoldcasterclaim. Subsequentqinran_claim mustmatchsource/party/target/gen/positiveclaim_serial;require_party_mark_claim validatedagainbeforecommit.',
   'Heal_target expectedHP/generation mustaggregate/clamp recipientCAS beforeoneStore. Existinghigher-rank ownRanqingextends exactly1s/oneheal tick;enhancedbelow50%flushremaining immediately,notwaitclock. Owner shouldevaluate tick rightafter HPchanges foralreadyactiveenhancedHOT.',
   'BILUO4sLOCALchannelallows onlyspecialDianTai/Ranqingwithoutcancel:extra single20%or group10%LOCAL andno secondbasefee/markrewrite.Otheracceptedskill cancelsBILUO/WARD/XUMO timers.',
   'WARD self shieldcapacity exclusivelycareer13namespace;shield_visual nosecondabsorptionpool. Externalshield_target needsrecipientserverregistry. Initial20%maxHP5sLOCAL plusfour5%maxHP30sLOCAL,enhancedinstantallfour,source/scopedtagunique.',
   'Incoming_damage_override alreadyincludes本次NPC50%减伤andfinitepoolabsorption;do notmultiplyratioagain. PreserveHP0 andneverhealresurrect. Shieldcapacity changes onlyafteractualStore,evenwhenfinaldamage0mustcommit effectCAS once.',
   'XUMOperactual1stick choosesmin20/floor(Mana/5)/missingwenmo,requires>=5,charges5Manaeachwenmo,total100max/5s.No backlog,0HPcancels.Buff/property originalMana/innerstrength nativebinding mustremainownerfact.',
   'Originalcontrols down/launch/suppress/behindtarget nativeanimations notproved. Rendereruses trustedregistry/generation/terrain andno_second_displacement,serveractionlock isnot nativeanimation acceptance.',
   '18诀要使用当前描述契约的规范原文；原field72材料缺失仍保留，原63302/63304部分字段覆盖不等于完整原服回调恢复。'],
  remaining_gaps=[
   '普通已付款墨演四象守势反击的真人HP/ACK及神韵链路已有独立专项报告；其余敌对玩家HP、浮空和人数等条件仍按各技能边界开放，不以旧helper证据冒充生产。'
   if gap=='敌对玩家真实HP/浮空/人数等生产来源缺失；相关PvP诀要目前条件公式和NPC负例，未冒充PvP端到端。'else gap
   for gap in current['remaining']]+PLAYER_COUNTER_BOUNDARIES+[
   '原诀要field72载荷及部分9/45/73运算仍未知；已验证的离线消费者和LOCAL规则不等于恢复原服字段。'])
if __name__=='__main__':
 data=build();target=ROOT/'static/skill_semantics/wanxiang_full_feature_matrix.json'
 target.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n','utf8')
 lines=['# 万象技能矩阵当前状态','',
  '当前描述合同于'+data['current_description_contract']['date']+'生成，源码指纹状态为'+data['current_description_contract']['source_fingerprint_status']+'（不匹配'+str(len(data['current_description_contract']['source_fingerprint_mismatches']))+'项）；本次观察为39项真实Entry施放。历史回归仍单独标记为历史证据。保留21根、18诀要与68项效果映射供逐项审计。',
  '原始攻击诀要当前源码绑定专项见 `wanxiang_current_specialist_evidence.json`：只有该记录的全量源码清单与矩阵一致时，才认定本轮17项定向测试有效。',
  '18诀要规范原文已恢复；旧占位文本仅保留作原始材料，不再表示没有描述或全部待接入。','',
  '| 诀要 | 当前状态 | 当前离线实现 |','| --- | --- | --- |']
 for row in data['forms']:
  lines.append('| '+row['name']+' | '+row['status']+' | '+row['current_description_implementation']+' |')
 lines+=['','仍未闭合：','',*['- '+b for b in data['remaining_gaps']],
  '','施放观测见 `wanxiang_description_contract_20261108.json`，来源指纹状态见上方。守势、破军双目标、手动第五式及七杀专项仍按其各自报告标记为历史证据，当前生产闭环未在本轮复验。',
  '第四格反自动归真第五段及后续实际付款的手动第五式，均已通过真实玩家接触与伤害结算专项；手动施放由独立新付款Cast和来源generation验证，成功施加LOCAL真人压制且重放不重复结算。',
  '破军真人专项验证两个结算命中目标及倍率1.1；其他PvP模式、更高人数及客户端阶段仍开放。旧纯helper证据不作为该生产闭环的新证据。',
  '乾坤七杀NPC增伤的1.15倍Entry对照为历史离线报告；不覆盖玩家减伤或客户端表现。','']
 target.with_suffix('.md').write_text('\n'.join(lines),'utf8')
 print(json.dumps({k:data[k]for k in('root_count','current_form_count','feature_count','new_pure_feature_count','status')},ensure_ascii=False))
