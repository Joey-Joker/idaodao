"""Full14 roots/18 forms ChangSheng contract to executable proposal mapping."""
import ast
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import native_changsheng_mechanics as m
from static.skill_semantics.run_changsheng_burst_pojun_supplemental import PLAYER_TESTS as BURST_PLAYER_TESTS, RULE_TESTS as BURST_RULE_TESTS, SOURCES as BURST_SOURCES
BURST_SEQUENCE_RULE_TESTS=['static.skill_semantics.test_career_sequence_immunity.SequenceImmunityTests.'+name for name in (
 'test_burst_paid_final_authority_keeps_immunity_after_original_cutoff',
 'test_burst_cutoff_extension_rejects_unpaid_or_unauthorized_phase')]
BASE={
m.BASIC:[('three_original_inputs','existing','issued segment11150002..04 and original coefficients'),('normal_hit_each_fengyi2','new','true segment once, no AOE duplicate'),('fengling_one_wujin','local','one per stance; missing11151202 uses known11150004 factor2; no hidden permission')],
m.FIVE:[('five_original_inputs_lowair_suppression','existing_and_new','original group11150102..06 plus control renderer'),('normal_hit_each_fengyi5','new','real input/combo_id, not timestamps'),('fengling_nie_liujing_damage_dingli','local','each1.5, explicit single boost owner; original visual permission retained')],
m.RUSH:[('original_break_dingli_area_lowair','existing','exact base coefficients and motion owner'),('hit_one_qiwu_followup','local','3sec extra root lease; missing followupsource reuses owned root, no re-opening on extra'),('normal_hit_fengyi5','new','initial hit once; no free followup gain invented'),('fengling_range','local','plus300cm, explicit range owner')],
m.BURST:[('original_enter_body_final','existing','11150402 zero enter, positive03/04 source'),('normal_hit_each_fengyi1','new','only actual positive damage stage mapped, not enter'),('fengling_range_increase','new','exact original stage03 range+500,width+200;04 range+600,width+400, no duplicate PreCast; player PvP uses original rectangle')],
m.RIGHT:[('two_break_dingli_area_stages','local','first11150702 source known, second11150703 uncaptured reuses same root coefficient'),('normal_each_hit_fengyi2','new','two admitted rootflows and actualhit'),('fengling_range_and_control','local','range300cm and airborne1sec, owner checks immunities')],
m.ESCAPE:[('backstep_controlcleanse_lowair','existing_and_new','original physical path and exact controladmission'),('fengling_clearbreak_full_dingli','new','original pool3, not MP'),('after_use3sec_blood_first','new','one first11151402 only, original rootCD preserved; does not freely open second')],
m.GUARD:[('block3sec','new','true incoming hit/counterable/distance/attacker, zero damage control needs true controlfact'),('normal_success_each_fengyi1','new','one actual incoming receipt, duplicate rejected'),('choose_retreat_fengyi10_armor1sec','local','retreat opportunity1sec, root ownCD kept, original motion owner'),('fengling_retreat_counter3sec_armor1point5','production','two-stage retreat window is consumed by the paid counter request; source damage uses the learned11150301 row;LOCAL500cm radius and1.5sec immunity, no hidden grant')],
m.BLOOD:[('two_original_inputs','new','original11151402/03; finite second3sec preserves initialCD'),('drinking_hp20_damage2_forcecrit','new','real targetHP and explicit original/drinking owner'),('elite_drinking_kill_heal_xp_reset','local','actual elite+killed+drinking, heal10percent/XP50 missing original amounts'),('normal_each_stage_fengyi1','new','once real stage, not per AOEtarget'),('fengling_damage_dingli_controls_range','local_and_original','damage1.25/dingli1.25 local; source RangeMax+700 exact; LOCAL one-second suppression has a real public family-war receiver path, respects receiver immunity and commits only after successful Store; other PvP modes and client acceptance remain open')],
m.CORE:[('original_charge2700ms_and_chargearmor','new','captured CommonCastLength2700, not old visual bound guesses'),('charge_completion_consumes_current_fengyi','new','atomic due settlement every event; clock first reaches original activation time then poolconsumed'),('duration_increases_initial_fengyi','local','base5sec+0.15sec each initialpoint, not claimed original duration'),('activation_nearby_airborne','new','fresh owned registry and native immunity check'),('fengling_宇_one_spacefield','local','one root ownlease,3sec500cm, deniesmovement/block/ordinaryattack, escape exceptions require real renderer'),('宙_minus7_other_two_effective_roots','new','FIVE/BURST once; exact enhanced11150201/11150501 aliases same native timers once'),('swordflight_speed','new','exact Buff260002 SpeedWalk/SpeedBack Add100, property single owner'),('suppressed_use','new','specific clearcontrol, no general gate bypass')],
m.HIGH:[('continuous_high_damage_armor','local','four source ids referenced oldDeco but uncapturedrows; knownRUSH coefficient each,2sec immunity'),('normal_each_stage_fengyi2','new','issued ordinal receipt, no per-target multiplication'),('fengling_damage_dingli_control_range','local','damage1.5/dingli1.5/range500cm; original control type/duration unavailable, LOCAL final actual hit knocks each target up once for1sec; preserves active suppression/space-seal and independent Wuqu broken-target condition'),('pojun_multi_hit_bonus_and_cd','production_candidate','four paid waves count distinct confirmed enemy-player hits independently for damage and cooldown; current HIGH tests cover the runtime path; unified report evidence pending'),('final_wave_ack_immunity_lifecycle','production_candidate','receiver control installs only after Store; source channel immunity closes after all receiver ACKs; source retry preserves committed ACK without duplicate hit/reward; standalone lifecycle report recorded; unified report pending')],
m.SUPPORT:[('original_low_damage_source','existing','zero enter11151802 and positive03 not additional fake attack'),('normal_hit_fengyi2','new','actual phase once'),('fengling_shadowassistance_damage_dingli_range','local_and_original','damage2/dingli1.5 local; originalSelectRange+200,width+200, native owned puppet assistance required')],
m.XP:[('original500cost_and4phases','existing','original11151902..05 coefficients, no second charge'),('normal_each_hit_fengyi2','new','actual issued phase once'),('fengling_damage_increase','local','1.25 explicit boostowner, authored behavior changes stay original')],
m.SHADOW:[('original_shadow5sec','new','exact260007/2600085000ms literals, actual owned puppetrequired'),('second_return_within3000cm','new','own same-scope lease, fresh 3Dphysicalposition/terrain; precise original260007 statusguard override'),('phantom_takes_remaining_five_combo','new','fresh originalowner_actor/scope/flow/gen/target/nextordinal token, no new rootcost or replay alreadyhit phase'),('extend_to_sequence_end_and_single_retake','new','fresh actualshadowpose+advancing shadowsequencetoken, no return to stale initial pose'),('original_puppet_semantics','existing_qualified','original CooperatorPuppet,RangeMax6000,GCD0/9 zero and GroupCD74 Replace20000 evidence; native sequence owner must implement, not fake hidden cast')],
m.PASSIVE:[('five_primary_average_display','new','pure balanced_primary before integer wire truncation; keep6thRenjin and original unroundedtotal'),('five_equal_fight_conversion','existing','actual AC_CHANGSHENG12-column maps identical; native_growth_profile.derived already does it, no second fightgain'),('combat_each_sec_fengyi_plus1','new','known combatstate and elapsed whole seconds'),('peace_each_sec_minus10','new','known noncombat, fractionaltime retained, unknown/transition no retroactivecatchup')],
}
FORMS={
11312300:[('airborne_extra_suppression','production','actual receiver-side airborne check; duel and battlefield hit receipts'),('normal_singleplayer_extra_suppression','production','normal form plus one real player; duel immediate and battlefield post-sequence control')],
11312200:[('npc_damage_total2','new','current literal2, old+170percent not stacked')],
11312100:[('castarmor','production','同次已付款原序列的霸体在最后default阶段仍正式授权且未到该阶段期限时续持；所有末段真人ACK安装后清理同次施放霸体；伪造序列、非末段、异次施放、阶段到期及未获Entry身份授权均不能续持；纯规则受方owner到期仅移除长生标记，其他PvP模式和客户端接受仍未验证'),('multipleplayers_extra_fengyi','production','真实公共帮派战两段受方ACK按不同敌对玩家去重；每额外玩家恢复5凤仪、最多25是明确离线数值规则；7名不同敌对目标全命中后验证封顶；重复命中同一目标不重复计数；其他敌对模式和客户端接受仍未验证')],
11313300:[('dingli_plus30percent','new','current1.3, old1.5 not stacked')],
11313200:[('npc_damage_plus50percent','new','1.5, currentno old perhitburstCDminus2 promise')],
11313100:[('multipleplayers_extra_fengyi','production','public family-war two distinct actual enemy-player hit receipts grant2 base plus5 extra Fengyi; per-extra5 and max25 are LOCAL; paid two-input identity and receiver Store retry neighbors verified; other PvP modes, above-two-player cap and client acceptance remain open')],
11315300:[('nearairborne_and_clearbreak','new','currentprose; no old15pointsgain/2secaromor added')],
11315200:[('instant_nearby_threatreduce','local','missing amount50percent, actual registry threatened source only')],
11315100:[('evade_mostattacks','local','.8sec90percent reduction, no fictional immunity')],
11311300:[('npc_large_damage','local','currentWuqu largeamount missing uses3; oldWuqu4secdisorder belongscurrentQisha prose instead')],
11311200:[('second_trueqi_disorder4sec','production','current option text says Qisha with a legacy Wuqu label; actual second-stage public family-war player hit installs a four-second receiver lightness denial; ordinary skills remain available and expiry restores lightness; Store failure retries without early install and replay never extends expiry; legacy CD reduction remains excluded; other PvP modes and client acceptance remain open')],
11311100:[('po_player_actualkill_fengyi50','production','LOCAL maps only the paid Fengling second phase to Po; actual public family-war player kill ACK grants50 once; first phase and normal stance excluded; receiver Store failure commits neither damage/control nor reward early; source prepare failure retains the committed kill ACK; retry and replay reward once; other PvP modes and client acceptance remain open')],
11316300:[('over60_cdreduce_up_to10sec','local_interpolation','currentmax10, local250ms perpoint61..100; oldmax5 not stacked')],
11316200:[('fixed_fengling15sec','new','no initialpoint duration effect'),('normal_npc_damageplus30percent','new','current凤仪normalstate, no oldFengling15/playerdamage0/shadowonly/CDminus30')],
11316100:[('core_and_wujin_multipleplayers_restore_fengyi','production','原始knack/catalog.json的szKnackTips：沐火归灵和无·烬劫在命中多名玩家目标时额外恢复凤仪值；每额外一名实际命中敌对真人+5、最多25为明确LOCAL数值规则，双目标与七名目标封顶、免控及范围排除、Store和ACK重放已覆盖'),('core_multipleplayers_more_damage','description_gap','SetDecoTips提到沐火归灵多人增伤，但当前确认的11151101实际受方路径仅击飞、不伤害；原始伤害阶段与基础伤害来源缺失，不因“增伤”文字虚构攻击，留待补齐原始来源'),('wujin_multipleplayers_more_damage','production','SetDecoTips提到无·烬劫多人命中伤害提升、人数越多伤害越高，但未给倍率；明确LOCAL每额外实际命中敌对真人+10%、最多+50%，只对已付款11150004原伤害阶段结算，接触ACK确认范围内实际命中后复用同目标同阶段')],
11314300:[('broken_target_extra_suppress','production','actual Fengling receiver requires known broken dingli; independent final knockup and suppression respect immunity'),('normal_alltargets_extra_suppress','production','normal form suppresses each actual receiver hit; Store failure retries once')],
11314200:[('npc_damageplus50percent','new','current1.5, old2 not stacked')],
11314100:[('multipleplayers_more_damage','production','LOCAL10percent per extra actual player cap50percent; each paid wave probes distinct confirmed hits before the same damage quote'),('multipleplayers_cdreduce','production','LOCAL1sec per extra player max5 total; actual receiver ACKs settle once and preserve committed ACKs across source retry')],
}
PLAYER_TEST_REFERENCES={
11312100:BURST_PLAYER_TESTS,
11316100:['static.skill_semantics.test_player_combat_changsheng_pojun.ChangshengCorePojunTests.'+name for name in (
 'test_core_real_charge_applies_native_knockup_without_damage',
 'test_core_clears_actual_player_suppression_only_after_source_store_and_replay_once',
 'test_core_multiplayer_and_wujin_award_only_distinct_successful_acks',
 'test_second_target_failures_preserve_first_ack_and_award_bonus_once',
 'test_core_and_wujin_seven_players_hit_real_bonus_caps',
 'test_core_control_immunity_is_not_counted_for_pojun_bonus',
 'test_core_out_of_range_player_is_not_enqueued_or_counted',
 'test_core_receiver_store_failure_retries_knockup_and_replay_once',
 'test_wujin_committed_ack_survives_source_prepare_failure_and_replay_once')],
11314100:['static.skill_semantics.test_player_combat_changsheng_high.ChangshengHighPlayerTests.'+name for name in (
 'test_pojun_uses_distinct_hits_for_each_wave_damage_and_cooldown',
 'test_receiver_store_failure_retries_without_consuming_contact_or_reward')],
11314300:['static.skill_semantics.test_player_combat_changsheng_high_receiver.ChangshengHighReceiverTests.'+name for name in (
 'test_normal_wuqu_installs_suppression_on_each_actual_hit',
 'test_fengling_broken_final_keeps_independent_knockup_and_suppression',
 'test_receiver_control_immunity_resists_every_high_effect')],
11313100:['static.skill_semantics.test_player_combat_changsheng_right.ChangshengRightPlayerTests.'+name for name in (
 'test_pojun_counts_only_actual_distinct_opponent_hits',
 'test_two_paid_inputs_keep_root_and_each_grant_two_fengyi_once',
 'test_receiver_store_failure_does_not_pay_source_or_apply_control')],
11311100:['static.skill_semantics.test_player_combat_changsheng_blood.ChangshengBloodPlayerTests.'+name for name in (
 'test_paid_second_player_kill_grants_fifty_once_after_ack',
 'test_normal_second_player_kill_grants_only_stage_fengyi',
 'test_fengling_first_player_kill_does_not_grant_pojun_reward',
 'test_receiver_store_retry_does_not_install_control_or_reward_early',
 'test_source_prepare_failure_retains_actual_kill_ack_and_rewards_once')],
11311200:['static.skill_semantics.test_player_combat_changsheng_blood.ChangshengBloodPlayerTests.'+name for name in (
 'test_qisha_second_hit_denies_lightness_then_expires_without_blocking_ordinary_skills',
 'test_qisha_receiver_store_failure_retries_disorder_once_without_replay_extension')],
}
def entries(rows):return[dict(feature=f,logic_owner=o,
 proposal_status='production_integrated'if o=='production'else'delegated_existing_owner'if o.startswith('existing')else'unimplemented_original_damage_source'if o=='description_gap'else'implemented_pure_proposal',
 runtime_status='verified_real_player_receiver_path'if o=='production'else'open_missing_base_damage_source'if o=='description_gap'else'requires_authenticated_shared_owner_integration_and_acceptance',
 remaining_boundary=b)for f,o,b in rows]
def main():
 inv=json.loads((ROOT/'static/skill_semantics/career_contract_inventory.json').read_bytes());career=next(c for c in inv['careers']if c['career_id']==12)
 roots=[];forms={}
 for r in career['skills']:
  roots.append(dict(root=r['root_skill_id'],name=r['name'],description_original=r['description_original'],features=entries(BASE[r['root_skill_id']])))
  for k,v in r.items():
   if 'knack'in k and isinstance(v,list):
    for f in v:forms[f['decorator_group_id']]=f
 for f in inv['unbound_knack_options']:
  if f['career']==12:forms[f['decorator_group_id']]=f
 assert len(roots)==14 and len(forms)==18 and set(forms)==set(FORMS)
 options=[dict(group=k,name=v['name'],description_original=v['description_original'],features=entries(FORMS[k]))for k,v in sorted(forms.items())]
 burst_root=next(root for root in roots if root['root']==m.BURST)
 burst_root['production_test_references']=BURST_PLAYER_TESTS
 burst_root['rule_test_references']=BURST_RULE_TESTS+BURST_SEQUENCE_RULE_TESTS
 burst_root['evidence_scope']='actual-player ACK tests and separate pure-rule receiver-owner expiry test; execution and source stability require the referenced current regression'
 for option in options:
  if option['group'] in PLAYER_TEST_REFERENCES:
   option['production_test_references']=PLAYER_TEST_REFERENCES[option['group']]
   option['evidence_scope']='exact public family-war player tests; execution and source stability must be verified by the referenced current regression, not this generator'
  if option['group']==11312100:
   option['rule_test_references']=BURST_RULE_TESTS+BURST_SEQUENCE_RULE_TESTS
   option['evidence_scope']=burst_root['evidence_scope']
 guard_supplement_path='static/skill_semantics/changsheng_guard_counter_supplemental_20261124.json'
 guard_supplement=json.loads((ROOT/guard_supplement_path).read_text('utf8'))
 guard_tests=[
  'static.skill_semantics.test_player_combat_changsheng_followups.ChangshengFollowupPlayerTests.test_guard_counter_reuses_learned_qiwu_source_on_receiver',
  'static.skill_semantics.test_player_combat_changsheng_followups.ChangshengFollowupPlayerTests.test_guard_counter_receiver_store_failure_retries_consumed_window_once']
 assert guard_supplement['schema']=='changsheng-guard-counter-supplemental-regression-v1'
 assert guard_supplement['root']==m.GUARD and guard_supplement['tests']==guard_tests
 assert guard_supplement['tests_run']==len(guard_tests) and guard_supplement['successful']
 assert guard_supplement['source_stable'] and guard_supplement['source_sha256_before']==guard_supplement['source_sha256_after']
 assert guard_supplement['failures']==[] and guard_supplement['errors']==[] and guard_supplement['skipped']==[]
 for source,digest in guard_supplement['source_sha256_after'].items():
  assert hashlib.sha256((ROOT/source).read_bytes()).hexdigest()==digest,('Guard supplement source changed',source)
 guard_manifest_sha256=hashlib.sha256(json.dumps(guard_supplement['source_sha256_after'],ensure_ascii=False,
  sort_keys=True,separators=(',',':')).encode('utf8')).hexdigest()
 guard_root=next(root for root in roots if root['root']==m.GUARD)
 guard_root['production_test_references']=guard_tests
 guard_root['evidence_scope']='independently executed, source-stable dual-connection tests cover the paid Fengling retreat-counter chain, real-player damage, receiver Store retry and replay; NPC counter classification and client animation remain open'
 guard_feature=next(feature for feature in guard_root['features'] if feature['feature']=='fengling_retreat_counter3sec_armor1point5')
 guard_feature['remaining_boundary']+='; offline dual-connection player receiver path, Store retry and replay independently verified; original counter coefficient is unavailable'
 supplemental_path='static/skill_semantics/changsheng_blood_pojun_supplemental_regression_20261123.json'
 supplemental=json.loads((ROOT/supplemental_path).read_text('utf8'))
 expected_blood_tests=PLAYER_TEST_REFERENCES[11311100]
 assert supplemental['schema']=='changsheng-blood-pojun-supplemental-regression-v1'
 assert supplemental['root']==m.BLOOD and supplemental['knack_group']==11311100
 assert supplemental['description']=='祭仙风魄重伤玩家目标时，将会增加50点凤仪。'
 assert supplemental['tests']==expected_blood_tests
 assert supplemental['tests_run']==len(expected_blood_tests) and supplemental['successful']
 assert supplemental['source_stable']
 assert supplemental['source_sha256_before']==supplemental['source_sha256_after']
 assert not supplemental['failure_count'] and not supplemental['error_count']
 for source,digest in supplemental['source_sha256_after'].items():
  assert hashlib.sha256((ROOT/source).read_bytes()).hexdigest()==digest,('Blood supplement source changed',source)
 source_manifest_sha256=hashlib.sha256(json.dumps(supplemental['source_sha256_after'],ensure_ascii=False,
  sort_keys=True,separators=(',',':')).encode('utf8')).hexdigest()
 blood=next(option for option in options if option['group']==11311100)
 blood['evidence_scope']='independently executed, source-stable five-test dual-connection public-family-war supplement; other PvP modes and client acceptance remain open'
 blood['supplemental_player_evidence']=dict(report=supplemental_path,
  status='offline_public_family_war_player_kill_ack_and_store_retry_verified_local_branch_other_pvp_open',
  tests=supplemental['tests'],test_count=supplemental['tests_run'],source_stable=supplemental['source_stable'],
  source_count=len(supplemental['source_sha256_after']),source_manifest_sha256=source_manifest_sha256,
  verified=supplemental['verified'],boundaries=supplemental['boundaries'],client_validated=False)
 burst_supplement_path='static/skill_semantics/changsheng_burst_pojun_supplemental_regression_20261123.json'
 burst_supplement=json.loads((ROOT/burst_supplement_path).read_text('utf8'))
 expected_burst_tests=BURST_PLAYER_TESTS+BURST_RULE_TESTS
 assert burst_supplement['schema']=='changsheng-burst-pojun-supplemental-regression-v1'
 assert (burst_supplement['root'],burst_supplement['knack_group'])==(m.BURST,11312100)
 assert burst_supplement['description']=='惊尘寰释放过程中获得霸体效果，并在命中多名玩家目标时获得额外凤仪值'
 assert burst_supplement['tests']==expected_burst_tests
 assert burst_supplement['player_tests']==BURST_PLAYER_TESTS and burst_supplement['rule_tests']==BURST_RULE_TESTS
 assert burst_supplement['tests_run']==len(expected_burst_tests)
 assert burst_supplement['successful'] and burst_supplement['test_suite_successful']
 assert burst_supplement['source_stable'] and not burst_supplement['changed_sources']
 assert set(burst_supplement['source_sha256_before'])==set(BURST_SOURCES), 'Incomplete burst supplement source manifest'
 assert set(burst_supplement['source_sha256_after'])==set(BURST_SOURCES), 'Incomplete burst supplement source manifest'
 assert burst_supplement['source_sha256_before']==burst_supplement['source_sha256_after']
 assert not burst_supplement['failure_count'] and not burst_supplement['error_count'] and not burst_supplement['skipped']
 for source,digest in burst_supplement['source_sha256_after'].items():
  assert hashlib.sha256((ROOT/source).read_bytes()).hexdigest()==digest,('Burst supplement source changed',source)
 burst_manifest_sha256=hashlib.sha256(json.dumps(burst_supplement['source_sha256_after'],ensure_ascii=False,
  sort_keys=True,separators=(',',':')).encode('utf8')).hexdigest()
 burst_option=next(option for option in options if option['group']==11312100)
 burst_option['supplemental_player_evidence']=dict(report=burst_supplement_path,
  status='source_stable_public_family_war_cap_and_sequence_lifecycle_verified_local_values_other_pvp_open',
  tests=burst_supplement['tests'],player_tests=BURST_PLAYER_TESTS,rule_tests=BURST_RULE_TESTS,
  test_count=burst_supplement['tests_run'],source_stable=burst_supplement['source_stable'],
  source_count=len(burst_supplement['source_sha256_after']),source_manifest_sha256=burst_manifest_sha256,
  verified=burst_supplement['verified'],boundaries=burst_supplement['boundaries'],client_validated=False)
 wujin_supplement_path='static/skill_semantics/changsheng_wujin_pojun_supplemental_20261124.json'
 wujin_supplement=json.loads((ROOT/wujin_supplement_path).read_text('utf8'))
 knack_tail=json.loads((ROOT/'static/skill_semantics/knack_tail_material.json').read_text('utf8'))
 wujin_deco_tips=knack_tail['rows']['11316100']['tail']['tips']
 expected_wujin_tests=[
  'static.skill_semantics.test_player_combat_changsheng_pojun.ChangshengCorePojunTests.'+name
  for name in ('test_core_multiplayer_and_wujin_award_only_distinct_successful_acks',
   'test_second_target_failures_preserve_first_ack_and_award_bonus_once',
   'test_core_and_wujin_seven_players_hit_real_bonus_caps',
   'test_wujin_committed_ack_survives_source_prepare_failure_and_replay_once')]
 assert wujin_supplement['schema']=='changsheng-wujin-pojun-damage-supplemental-regression-v1'
 assert (wujin_supplement['root'],wujin_supplement['knack_group'])==(m.BASIC,11316100)
 assert wujin_deco_tips=='破军：沐火归灵和无·烬劫在命中多名玩家目标时伤害提升，命中玩家数量越多伤害越高。'
 assert wujin_supplement['description']==wujin_deco_tips.removeprefix('破军：')
 assert wujin_supplement['tests']==expected_wujin_tests
 assert wujin_supplement['tests_run']==len(expected_wujin_tests)
 assert wujin_supplement['successful'] and wujin_supplement['test_suite_successful']
 assert wujin_supplement['source_stable'] and not wujin_supplement['changed_sources']
 assert wujin_supplement['source_sha256_before']==wujin_supplement['source_sha256_after']
 assert set(wujin_supplement['source_sha256_after'])=={
  'native_changsheng_mechanics.py','native_player_combat_service.py',
  'native_player_combat_changsheng_pojun.py','native_player_combat_phase.py',
  'native_player_combat_damage.py','native_player_combat_transfer.py',
  'native_player_combat_relation.py','native_player_combat_receiver.py',
  'static/skill_semantics/test_player_combat_changsheng_pojun.py',
  'static/skill_semantics/run_changsheng_wujin_pojun_supplemental.py'}
 assert not wujin_supplement['failures'] and not wujin_supplement['errors'] and not wujin_supplement['skipped']
 for source,digest in wujin_supplement['source_sha256_after'].items():
  assert hashlib.sha256((ROOT/source).read_bytes()).hexdigest()==digest,('Wujin supplement source changed',source)
 wujin_manifest_sha256=hashlib.sha256(json.dumps(wujin_supplement['source_sha256_after'],ensure_ascii=False,
  sort_keys=True,separators=(',',':')).encode('utf8')).hexdigest()
 wujin=next(option for option in options if option['group']==11316100)
 wujin['evidence_scope']='独立执行且源码稳定的4项真实双连接公共帮战专项：双目标增伤、七目标封顶、第二受方Store失败重试及源方ACK提交后重试/重放；其他PvP模式与客户端接受仍开放'
 wujin['supplemental_player_evidence']=dict(report=wujin_supplement_path,
  status='offline_public_family_war_actual_hit_damage_cap_and_ack_replay_verified_local_values_other_pvp_open',
  tests=wujin_supplement['tests'],test_count=wujin_supplement['tests_run'],
  source_stable=wujin_supplement['source_stable'],source_count=len(wujin_supplement['source_sha256_after']),
  source_manifest_sha256=wujin_manifest_sha256,verified=wujin_supplement['verified'],
  boundaries=wujin_supplement['boundaries'],client_validated=False)
 tree=ast.parse((ROOT/'native_changsheng_mechanics.py').read_text(encoding='utf8'))
 acts=sorted({c.args[0].value for c in ast.walk(tree)if isinstance(c,ast.Call)and isinstance(c.func,ast.Attribute)and c.func.attr=='action'and c.args and isinstance(c.args[0],ast.Constant)}|{'cooldown'})
 mods=sorted({c.args[0].value for c in ast.walk(tree)if isinstance(c,ast.Call)and isinstance(c.func,ast.Attribute)and c.func.attr=='modify'and c.args and isinstance(c.args[0],ast.Constant)})
 facts=sorted({c.args[1].value for c in ast.walk(tree)if isinstance(c,ast.Call)and isinstance(c.func,ast.Name)and c.func.id in('_fact','_count')and len(c.args)>1 and isinstance(c.args[1],ast.Constant)}|{'position','owned_shadow_position','active_sequence','active_shadow_sequence','primary_attributes','hit','damage','killed','attack_distance','target_powers.0','input_segment','combo_id','last_phase','branch','drinking_triggered','effect_owners.drinking','effect_owners.fengling_boost','effect_owners.fengling_range','effect_owners.missing_damage'})
 files=['native_changsheng_mechanics.py','native_player_combat_changsheng_blood.py','native_player_combat_phase.py','native_player_combat_control.py','native_career_incoming.py','static/skill_semantics/test_player_combat_changsheng_blood.py','static/skill_semantics/test_changsheng_mechanics.py','native_career_mechanic_state.py','static/skill_semantics/career_contract_inventory.json','static/combat/shared_buff_resources.json','static/shenbing/attribute_conversion_resources.json','native_player_combat_service.py','native_player_combat_changsheng_burst.py','static/skill_semantics/test_player_combat_changsheng_burst.py','native_career_tick_owner.py','static/skill_semantics/test_career_tick_owner.py',
        'native_player_combat_changsheng_right.py','native_player_combat_damage.py','static/skill_semantics/test_player_combat_changsheng_right.py',
        'native_player_combat_changsheng_pojun.py','static/skill_semantics/test_player_combat_changsheng_pojun.py',
        'native_player_combat_changsheng_high.py','native_player_combat_transfer.py','native_player_combat_receiver.py','native_career_public_combat.py','native_career_sequence_immunity.py','native_career_effects.py','native_changsheng_current_source.py',
        'static/skill_semantics/test_player_combat_changsheng_high.py','static/skill_semantics/test_player_combat_changsheng_high_receiver.py','static/skill_semantics/test_player_combat_changsheng_high_source_retry.py','static/skill_semantics/test_player_combat_public_combat.py','static/skill_semantics/player_combat_changsheng_high_source_retry_20261123.json','static/skill_semantics/player_combat_changsheng_high_ack_lifecycle_20261123.json',
        'static/skill_semantics/run_changsheng_blood_pojun_supplemental.py',supplemental_path,
        'static/skill_semantics/run_changsheng_burst_pojun_supplemental.py',burst_supplement_path,
        'static/skill_semantics/run_changsheng_wujin_pojun_supplemental.py',wujin_supplement_path,
        'static/skill_semantics/test_changsheng_wujin_pojun_matrix.py',
        guard_supplement_path,'static/skill_semantics/run_changsheng_guard_counter_supplemental.py',
        'static/skill_semantics/test_player_combat_changsheng_followups.py',
        'static/skill_semantics/test_current_feature_matrix_status.py',
        'static/knack/catalog.json','static/skill_semantics/knack_tail_material.json',
        'static/skill_semantics/verify_changsheng_current.py','static/skill_semantics/test_career_sequence_immunity.py',
        'static/skill_semantics/build_changsheng_feature_matrix.py']
 data=dict(schema='changsheng-full-description-feature-matrix-v1',created=datetime.now().astimezone().isoformat(),career=12,root_count=14,form_count=18,
  feature_count=sum(len(r['features'])for r in roots+options),status='mixed_proposal_and_production_evidence',roots=roots,forms=options,
  independent_player_supplemental_evidence=[dict(root=m.BLOOD,knack_group=11311100,
   original_description=supplemental['description'],report=supplemental_path,
   test_runner='static/skill_semantics/run_changsheng_blood_pojun_supplemental.py',
   tests=supplemental['tests'],tests_run=supplemental['tests_run'],
   source_count=len(supplemental['source_sha256_after']),source_manifest_sha256=source_manifest_sha256,
   successful=supplemental['successful'],
   source_stable=supplemental['source_stable'],source_sha256_before=supplemental['source_sha256_before'],
   source_sha256_after=supplemental['source_sha256_after'],scope=supplemental['scope'],
   verified=supplemental['verified'],boundaries=supplemental['boundaries'],client_validated=False),
   dict(root=m.BURST,knack_group=11312100,original_description=burst_supplement['description'],
    report=burst_supplement_path,test_runner='static/skill_semantics/run_changsheng_burst_pojun_supplemental.py',
    tests=burst_supplement['tests'],player_tests=BURST_PLAYER_TESTS,rule_tests=BURST_RULE_TESTS,
    tests_run=burst_supplement['tests_run'],source_count=len(burst_supplement['source_sha256_after']),
    source_manifest_sha256=burst_manifest_sha256,successful=burst_supplement['successful'],
    source_stable=burst_supplement['source_stable'],
    source_sha256_before=burst_supplement['source_sha256_before'],
    source_sha256_after=burst_supplement['source_sha256_after'],scope=burst_supplement['scope'],
    verified=burst_supplement['verified'],boundaries=burst_supplement['boundaries'],client_validated=False),
   dict(root=m.BASIC,knack_group=11316100,
    original_description=wujin_supplement['description'],
    report=wujin_supplement_path,
    test_runner='static/skill_semantics/run_changsheng_wujin_pojun_supplemental.py',
    tests=wujin_supplement['tests'],tests_run=wujin_supplement['tests_run'],
    source_count=len(wujin_supplement['source_sha256_after']),
    source_manifest_sha256=wujin_manifest_sha256,successful=wujin_supplement['successful'],
    source_stable=wujin_supplement['source_stable'],
    source_sha256_before=wujin_supplement['source_sha256_before'],
    source_sha256_after=wujin_supplement['source_sha256_after'],scope=wujin_supplement['scope'],
    verified=wujin_supplement['verified'],boundaries=wujin_supplement['boundaries'],client_validated=False),
   dict(root=m.GUARD,original_description=guard_supplement['description'],report=guard_supplement_path,
    test_runner='static/skill_semantics/run_changsheng_guard_counter_supplemental.py',tests=guard_supplement['tests'],
    tests_run=guard_supplement['tests_run'],source_count=len(guard_supplement['source_sha256_after']),
    source_manifest_sha256=guard_manifest_sha256,successful=guard_supplement['successful'],
    source_stable=guard_supplement['source_stable'],source_sha256_before=guard_supplement['source_sha256_before'],
    source_sha256_after=guard_supplement['source_sha256_after'],scope=guard_supplement['scope'],
    verified=guard_supplement['verified'],boundaries=guard_supplement['boundaries'],client_validated=False)],
  tests=dict(status='not_executed_by_matrix_generator',current_evidence='static/skill_semantics/changsheng_current_description_contract.json verification and referenced actual regression'),local_rules=m.LOCAL_RULES,
  action_kinds=acts,modifier_fields=mods,required_conditional_facts=facts,sources={f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest()for f in files},
  live_process_access=False,real_store_writes=False,shared_source_edits=False,
  original_complex_evidence={'resource':'Custom0/native9 max100; no Yin/Yang secondpool inferred','core_charge_ms':2700,
    'stance_buff':260002,'stance_speed_add':{'SpeedWalk':100,'SpeedBack':100},'shadow_buffs':{'actor':260007,'puppet':260008,'duration_ms':5000},
    'puppet_remaining_sequence':'11150103..06 Group260006 -> CooperatorTypePuppet, RangeMax6000, GCD groups0/9 zero;260006 GroupCD74 Replace20000',
    'balanced_primary':'AC_CHANGSHENG firstfive12 coefficient columns exactly equal, tested native_growth_profile.derived preserves total contribution'},
  remaining_owner_boundaries=['No unsupported action may be ignored and counted complete. Each branch needs actual native/transaction renderer.',
   'Space field skill exceptions/target immunties, owned native puppet placement, fresh puppet pose and remaining issued phase token are mandatory.',
   'Shadow recast requires a narrow override of original260007 statusguard backed by same-scope placement lease; never bypass all NeedsStatus.',
   'Current Qisha core80s needs precedence over old overlay50s at the actual CD writer. No additional old30s reduction.',
   'primary_balance must only derive display from original sourceprimary, never feed averaged integer display back into source or re-add fight.',
   'Uncaptured hidden11151202/11150703/11151602..05 attack rows use declared local knownroot coefficient and do not become learned C2S roots.'])
 folder=Path(__file__).parent;(folder/'changsheng_feature_matrix.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 ready={k:v for k,v in data.items()if k not in('roots','forms')};ready['matrix']='static/skill_semantics/changsheng_feature_matrix.json'
 (folder/'changsheng_mechanic_ready.json').write_text(json.dumps(ready,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 print(json.dumps({k:data[k]for k in('root_count','form_count','feature_count','action_kinds','modifier_fields','required_conditional_facts')},ensure_ascii=False))
if __name__=='__main__':main()
