"""Read-only22-owner/27-physical evidence refresh;never opens wire gate.

Keeps v1 unchanged. Recorded passing executions are distinguished from AST
references,source drift,isolated ownership tests and still-missing producers.
"""
from pathlib import Path
import ast,copy,hashlib,json
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'static/skill_semantics'
LEGACY=OUT/'description_wire_closure_audit.json';RULES=OUT/'description_override_evidence.json'
COMBAT=OUT/'description_wire_combat_handoff.json';COND=OUT/'current_conditional_closure_evidence.json'
TEST='static/skill_semantics/test_description_wire_combat_closure.py'

# Exact existing functions in the source-qualified recorded23-test execution.
TESTS={
 'gaibang.pishan_qisha_current':['test_actual_gaibang_pishan_qisha_crit50_whole_owned_phase_immunity_io_and_end'],
 'gaibang.lixian_pojun_current':['test_actual_lixian_pojun_both_real_inputs_have_drinking_owner_and_cd_minus15_once','test_lixian_pojun_actual_low_hp_both_inputs_get2x_and_guaranteed_crit_high_hp_does_not'],
 'shendao.yingji_wuqu_current':['test_actual_yingji_wuqu_following_duan_hold_half_once_preserves_original_gcd','test_actual_expiry_or_non_wuqu_does_not_grant_following_duan_speed','test_true_duan_cast_store_failure_does_not_consume_link_or_shorten_original_cooldown'],
 'shendao.yingji_qisha_current':['test_real_yingji_qisha_exact25percent_quote_not_old_npc50percent','test_yingji_qisha_real_public_normal_npc_uses_same25percent_consumer'],
 'shendao.yingji_pojun_current':['test_real_yingji_pojun_hits_reduce_kuang_cd_once_miss_and_io_do_not'],
 'shendao.xiao_qisha_current':['test_actual_xiao_qisha_next_attack_forcecrit_once_then_expires','test_actual_xiao_next_crit_phase_failure_preserves_lease_then_consumes_same_raw_once'],
 'shendao.kuang_qisha_current':['test_actual_kuang_qisha_charge_precast_behavior_only_and_three_bodies_superarmor_x3'],
 'restore_original_field:19113202:68':['test_actual_kuang_qisha_charge_precast_behavior_only_and_three_bodies_superarmor_x3'],
 'shendao.tianjiang_qisha_current':[],
 'shendao.zhuo_wuqu_current':['test_actual_zhuo_wuqu_clean_cast_keeps50_cost_and_reports_unknown_native_status_categories','test_isolated_owned_negative_cleanse_preserves_positive_and_foreign_and_unknown_native'],
 'shendao.zhuo_qisha_current':['test_real_one_member_team_zhuo_qisha_critdamage_point1_for30sec_cost50_cd28','test_actual_zhuo_qisha_failed_cast_does_not_spend50_or_install_team_critdamage','test_actual_zhuo_qisha_keeps_base_blind_and_no_old_nonplayer_x4'],
 'shendao.canghai_qisha_current':['test_canghai_qisha_unknown_flaw_producer_never_grants_unconditional_old20'],
 'shendao.canghai_pojun_current':['test_actual_canghai_pojun_two_public_hits_pull_and_stat_speed5percent_same_store','test_actual_multi_hit_pull_io_does_not_move_or_boost_then_original_tick_restores_speed_on_expiry']}

def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def ref(path):return dict(path=str(path.relative_to(ROOT)),sha256=digest(path))
def functions(path):
 tree=ast.parse(path.read_text('utf8'))
 return {n.name:n.lineno for n in ast.walk(tree)if isinstance(n,ast.FunctionDef)and n.name.startswith('test_')}
def tests(path,names,**extra):
 p=ROOT/path;known=functions(p)
 if not set(names)<=set(known):raise ValueError('Recorded test name missing: '+str(set(names)-set(known)))
 return [dict(path=path,sha256=digest(p),test=n,line=known[n],**extra)for n in names]
def remaining(kind,clause,*,blocks_full=True):return dict(kind=kind,clause=clause,blocks_full_current_contract=blocks_full)

REMAIN={
 'gaibang.lixian_pojun_current':[remaining('missing_actual_condition_producer','Real C2S controlled-negative30s CD consumer is tested with an isolated captured foreign1004 record fixture;actual NPC/native foreign-control producer is still unproved')],
 'shendao.yingji_wuqu_current':[remaining('native_visual_gap','Only original server phase hold*.5 is owned;native animation playback-rate protocol is unrecovered')],
 'shendao.kuang_qisha_current':[remaining('native_fact_producer_gap','Superarmor positive test uses an explicit declared registered-NPC owner flag;not a native Buff/category observation or recovered original enemy armor producer',blocks_full=False)],
 'shendao.tianjiang_qisha_current':[remaining('explicit_local_numeric_geometry','Current direct counter uses actual learned Yingji numeric coefficient and bounded LOCAL500 selector;original counter callback/geometry is not claimed recovered',blocks_full=False)],
 'shendao.zhuo_wuqu_current':[remaining('missing_actual_condition_producer','Actual cast cost50 and isolated source-qualified captured control records through real C2S/oneStore/native162 consumer are tested;no current original NPC-produced foreign debuff is established'),remaining('native_source_gap','Only exact foreign Bind1004/AirHold1071/Soar11014 are source-qualified consumers;all other native negative categories remain unknown and all-negative cleanse is not complete')],
 'shendao.zhuo_qisha_current':[remaining('native_visual_gap','Blind is an actual NPC server attack/action lock;native blackout/targeting visual is unverified'),remaining('unsupported_recipient','Only actual one-member SoloTeam/self receives critdamage+.1;other real party recipients are not implemented')],
 'shendao.canghai_qisha_current':[remaining('blocked_missing_original_producer','No source-qualified original three-stack target flaw producer;do not add stacks per arbitrary hit or grant unconditional1.2.Only unknown-fact negative branch is production-tested')],
 'shendao.canghai_pojun_current':[remaining('native_visual_gap','Actual grounded NPC path and server stat/speed leases are verified;original native control animation and native arrival are not claimed',blocks_full=False),remaining('assertion_not_yet_explicit','Named two-target test preserves actual stance;an explicit accepted root-CD assertion against old90seconds is not present in that test',blocks_full=False)],
 'changsheng.escape_wuqu_current':[remaining('native_source_gap','LOCAL source-qualified actual NPC positive-DP-to-zero state and exact Wuqu clearing are production verified without changing DP;original native broken-status Buff/category mapping is still unrecovered'),remaining('native_visual_gap','Airborne is a server control lock/Stop;native hostile airborne animation is unverified')],
 'changsheng.blood_qisha_current':[remaining('unsupported_consumer_context','Actual second-form condition ledger/4s expiry/IO is proven;real hostile-player lightness consumer/PVP writer is absent',blocks_full=False)]}
PARTIAL={
 'gaibang.lixian_pojun_current':'both_real_cast_consumers_verified_foreign_control_producer_unrecovered',
 'shendao.yingji_wuqu_current':'offline_timing_verified_native_animation_rate_unrecovered',
 'shendao.zhuo_wuqu_current':'actual_known_native_record_consumers_verified_original_npc_producer_and_other_categories_unrecovered',
 'changsheng.escape_wuqu_current':'actual_hostile_lock_and_local_self_break_state_clear_verified_native_mapping_unrecovered',
 'shendao.canghai_qisha_current':'blocked_positive_flaw_producer_unknown_negative_branch_only'}

# Code consumers and missing original producers are distinct from deliberately
# postponed live rendering. A later restart cannot create a missing consumer.
PARTIAL_BOUNDARIES={
 'gaibang.lixian_pojun_current':dict(consumer='Both actual inputs use real drinking/CD consumer;captured foreign control record fixture through actual C2S preserves30s versus clean15s',missing_producer_or_route='Actual original NPC/native foreign-control producer is absent;isolated record injection is not producer proof',live_only=False),
 'shendao.yingji_wuqu_current':dict(consumer='Real following DUAN DEFAULT stage holds*.5,once source lease,unchanged original delay/GCD,IO retry',missing_producer_or_route='No native animation playback-rate field/notification consumer;hold scheduling is implemented,not proof of client animation speed',live_only=False),
 'shendao.zhuo_wuqu_current':dict(consumer='Real cast fee50;captured foreign control records1004/1071/11014 are exact source/serial/layer/scope consumers;actual C2S/Store/native162 tested with isolated records and IO',missing_producer_or_route='No current original NPC foreign-negative Buff producer;unknown other categories intentionally preserved.20003032 selfcharge and160030 protection cannot be deleted from flags/category alone',live_only=False),
 'changsheng.escape_wuqu_current':dict(consumer='Real nearby NPC action lock/ordinary immunity;actual NPC positive-DP-to-zero sameStore state producer and exact Wuqu clear consumer without resource minting,including IO/death/retry and bounded-generic-history eviction',missing_producer_or_route='LOCAL server break state is executable;original native self-break Buff/category mapping and native hostile airborne animation consumer remain unrecovered',live_only=False),
 'shendao.canghai_qisha_current':dict(consumer='Unknown missing flaw fact rejects bonus in actual path',missing_producer_or_route='Original three-stack target flaw producer and actual positive threshold-consumption chain absent;not an automatic per-hit stack rule',live_only=False)}

def build():
 old_sha=digest(LEGACY);legacy=json.loads(LEGACY.read_bytes());rules=json.loads(RULES.read_bytes())['rules']
 combat=json.loads(COMBAT.read_bytes());cond=json.loads(COND.read_bytes());oldmap={r['owner']:(i,r)for i,r in enumerate(legacy['owners'])}
 crows={r['owner']:r for r in combat['owners']};qrows={r['owner']:r for r in cond['owners']}
 wanted={o for r in rules for o in r['required_owners']}
 if len(wanted)!=22 or wanted!=set(oldmap)or wanted!=set(crows)|set(qrows)or len(rules)!=27:raise ValueError('Exact22 owner/27physical evidence union changed')
 recorded=[]
 for s in combat['sources']:
  recorded.append(dict(path=s['path'],recorded_sha256=s['sha256'],current_sha256=digest(ROOT/s['path']),matches=digest(ROOT/s['path'])==s['sha256']))
 for r in cond['owners']:
  recorded.append(dict(path=r['module'],recorded_sha256=r['module_sha256'],current_sha256=digest(ROOT/r['module']),matches=digest(ROOT/r['module'])==r['module_sha256']))
 if not all(r['matches']for r in recorded):raise ValueError('Recorded current-owner source changed;do not reuse passing execution claim')
 owner_rows=[]
 for owner in sorted(wanted):
  oldi,old=oldmap[owner];r=crows.get(owner)or qrows[owner]
  if owner in qrows:
   actual=tests(cond['test_file'],r['actual_tests'],basis='Recorded current-source conditional12-test pass;not rerun by this read-only audit')
   tested=[r['result'],*r['actual_tests']]
  else:
   actual=tests(TEST,TESTS[owner],basis='Recorded source-bound23-test combat closure pass;not rerun by this read-only audit')
   tested=[r['actual_boundary']]
  if owner=='shendao.tianjiang_qisha_current':
   counter='static/skill_semantics/test_shendao_direct_counter.py';names=list(functions(ROOT/counter))
   actual+=tests(counter,names,basis='Fresh current five actual Qisha direct-counter production tests;ordinary guard-counter tests are not borrowed as this form proof')
  if owner=='restore_original_field:19113202:68':
   path='static/skill_semantics/test_career_description_wire.py';actual+=tests(path,[n for n in functions(ROOT/path)if'actual_charge'in n],basis='Current-source actual charge-only59/IO wire5 passing evidence')
  if owner=='changsheng.escape_wuqu_current':
   path='static/skill_semantics/test_career_self_conditions.py'
   actual+=tests(path,list(functions(ROOT/path)),basis='Fresh seven actual NPC original DP debit/sameStore/CS Wuqu clear/IO/death/retry/history-eviction tests;LOCAL server state,not native Buff restoration')
   tested.append('Real source-qualified NPC DP>0→0 break state read by exact Wuqu clear consumer;actual DP stays0;generic controlled staysfalse')
  rem=copy.deepcopy(REMAIN.get(owner,[]))
  if owner.startswith(('shendao.','conglong.','changsheng.')):
   rem.append(remaining('unsupported_context','Registered hostile writers in these tests are original NPCs;no actual enemy player/PVP producer or fabricated player-positive completion',blocks_full=False))
  status=PARTIAL.get(owner,'verified_actual_offline_contract_in_declared_supported_context')
  owner_rows.append(dict(owner=owner,career=old['career'],root=old['root'],group=old['group'],physical_rows=old['physical_rows'],
   original_requirement=old['required_production_assertions'],offline_closure=status,
   tested_conditions=tested,actual_test_references=actual,remaining=rem,
   partial_boundary=copy.deepcopy(PARTIAL_BOUNDARIES.get(owner)),
   legacy_source_reference=dict(path=str(LEGACY.relative_to(ROOT)),sha256=old_sha,json_pointer='/owners/'+str(oldi),original_module=old['module'],original_module_sha256=old['module_sha256'],old_source_reference_is_not_new_test_execution=True),
   current_module=ref(ROOT/old['module']),publication_authorized=False,whole_native_contract_complete=False))
  if owner=='changsheng.escape_wuqu_current':owner_rows[-1]['additional_real_consumers']=[ref(ROOT/'native_career_self_conditions.py')]
  if owner in('gaibang.lixian_pojun_current','shendao.zhuo_wuqu_current'):
   path='static/skill_semantics/test_career_known_self_buffs.py'
   selected=[n for n in functions(ROOT/path)if n.startswith('test_isolated_')and(('real_gb'in n)if owner.startswith('gaibang')else('real_sd'in n or'isolated_sd'in n))]
   owner_rows[-1]['isolated_record_to_real_cast_references']=tests(path,selected,basis='Real production C2S/Store consumer with explicitly injected isolated captured record;NOT actual NPC Buff producer/native observation')
   owner_rows[-1]['additional_real_consumers']=[ref(ROOT/'native_career_known_self_buffs.py')]
 byowner={r['owner']:r for r in owner_rows};physical=[]
 for i,r in enumerate(rules):
  collateral=r['wire_collateral_fields']
  if collateral and not(r['row_id']==19113202 and collateral==[68]):raise ValueError('New collateral requires independent exact restoration evidence')
  owners=[byowner[o]for o in r['required_owners']]
  physical.append(dict(row_id=r['row_id'],group=r['group_id'],career=r['career'],root=r['root'],target_groups=r['target_groups'],
   fields=r['fields'],suppressed_conflicting_fields=r['suppressed_fields'],retained_collateral_fields=collateral,
   original_definition_sha256=r['definition_sha256'],original_tail_sha256=r['tail_sha256'],original_source_rows=r['source_rows'],
   rule_reference=dict(path=str(RULES.relative_to(ROOT)),sha256=digest(RULES),json_pointer='/rules/'+str(i),current_contract_sha256=r['current_contract_sha256']),
   required_owners=r['required_owners'],offline_owner_states={o['owner']:o['offline_closure']for o in owners},
   collateral_status='actual_original_charge_only59_once_and_sameStore_IO_retry_verified'if collateral else'no_retained_collateral_fields',
   manual_review_class='holds_unfinished_current_clause'if any(o['owner']in PARTIAL for o in owners)else'offline_supported_context_replacement_and_collateral_evidence_available_for_manual_review',
   publication_authorized=False))
 description=json.loads((ROOT/'static/skills/description_lua_audit.json').read_bytes());base=next(r for r in description['rows']if r['id']==19030001)
 if digest(LEGACY)!=old_sha:raise ValueError('v1 snapshot changed during read-only audit')
 aux=[]
 for path in('static/skill_semantics/test_career_target_conditions.py','static/skill_semantics/test_career_description_wire.py'):
  aux.append(dict(**ref(ROOT/path),tests=list(functions(ROOT/path)),basis='Main-reported current6/5 passes;used to locate real condition/phase-precast consumers,not as completion of unrelated owner names'))
 return dict(schema='description-physical-wire-closure-evidence-audit-v2',publication_enabled=False,publication_authorized=False,client_started=False,old_snapshot_preserved=True,
  summary=dict(required_owners=22,physical_rows=27,groups=21,retained_collateral_rows=1,actual_offline_supported_context_owners=22-len(PARTIAL),partial_or_blocked_owners=len(PARTIAL),
   positive_producer_blocked=['shendao.canghai_qisha_current'],automatic_gate_decision='HELD;this report cannot activate or authorize any physical1B8 filtering'),
  evidence_basis=dict(source_checks=recorded,recorded_combat_execution=combat['current_test_result'],recorded_conditional_execution=cond['regression'],
   fresh_exact_owner_execution=dict(module='static.skill_semantics.test_shendao_direct_counter',tests=5,result='OK',seconds=3.771),
   fresh_self_break_execution=dict(modules=['static.skill_semantics.test_career_self_conditions','static.skill_semantics.test_career_known_self_buffs','static.skill_semantics.test_description_wire_combat_closure'],actual_self_production_tests=7,isolated_native_record_unit_tests=5,isolated_record_to_real_cast_consumer_tests=3,existing_combat_tests=23,total=38,seconds=38.496,result='OK',gb_sd_real_native_producer_verified=False),
   current_audit_reran_all_gameplay_tests=False,limits='AST/test references alone are never passing proof;recorded executions are reused only while listed source SHA remains equal. Conditional/boundary coverage below is narrower than full native gameplay.'),
  source_reports=[ref(p)for p in(LEGACY,RULES,COMBAT,COND,OUT/'career_description_wire_contract.json')],owners=owner_rows,physical_matrix=physical,auxiliary_consumers=aux,
  canghai_flaw_source_boundary=dict(base_skill=19030001,description_source=ref(ROOT/'static/skills/description_lua_audit.json'),current_detailed_text=base['detailed'],
   current_detailed_sha256=hashlib.sha256(base['detailed'].encode()).hexdigest(),contains_flaw_word='破绽'in base['detailed'],
   decision='Current retained base text has no original3-stack flaw producer;different-version external descriptions are not authority. Do not turn unknown into unconditional20% or invent per-hit stacks.'),
  preserved_boundaries=copy.deepcopy({k:legacy[k]for k in('physical_send_boundaries','ui_boundaries','proposed_hooks','common_runtime_paths')}),
  gate_limits=['No PUBLICATION_ENABLED edit or production source edit','No caller-provided owner-name set counts as execution','Native Buff/category,playback/blackout/airborne visuals and actual hostile player/PVP producers remain explicit gaps','Only a later Main-reviewed physical1B8 send boundary may filter IDs;profile.deco_ids,selectedgroups,KNACK INFO1966 pages/choices/group-tail stay canonical'])

if __name__=='__main__':
 result=build();p=OUT/'description_wire_closure_audit_v2.json';p.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 summary=OUT/'description_wire_closure_v2_owners.tsv'
 lines=['owner\toffline_closure\tactual_test_refs\ttested_conditions\tremaining']
 for r in result['owners']:
  clean=lambda value:str(value).replace('\t',' ').replace('\r',' ').replace('\n',' ')
  lines.append('\t'.join(map(clean,(r['owner'],r['offline_closure'],len(r['actual_test_references']),'; '.join(r['tested_conditions']),'; '.join(v['kind']+':'+v['clause']for v in r['remaining'])))))
 summary.write_text('\n'.join(lines)+'\n',encoding='utf8')
 print(json.dumps(dict(**result['summary'],sha256=digest(p)),ensure_ascii=False))
