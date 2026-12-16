"""将已捕获的门派原文逐项绑定到实际测试结果；不改写原始证据。"""
from pathlib import Path
import argparse,datetime,hashlib,json,sys,unittest

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from static.skill_semantics.verify_tangmen_current import FILES,ids,unique_suite
from static.skill_semantics.build_tangmen_feature_matrix import PLAN,ROOTS,KNACK,bound_knack_description

revalidation=json.loads((ROOT/PLAN).read_text(encoding='utf8'))

DEDICATED_SCHEMA='tangmen-current-description-regression-v1'

def current_regression(source,modules,expected_tests,source_paths):
 unified=source['schema']=='all-school-current-description-unique-regression-v1'
 if unified:
  assert len(source['modules'])==len(set(source['modules'])),'Regression module selectors must be unique'
  assert set(modules)<=set(source['modules']),('Missing regression modules',sorted(set(modules)-set(source['modules'])))
  assert all(source[key]for key in('successful','source_stable','selection_reports_stable','real_character_unchanged'))
  assert not source['changed_sources']and source['source_before']==source['source_after']
  actual=source['test_ids'];count=source['tests'];before=source['source_before'];after=source['source_after']
  assert count==len(actual)==len(set(actual)),'Regression test IDs must be complete and unique'
 else:
  assert source['schema']==DEDICATED_SCHEMA,('Unsupported regression schema',source['schema'])
  assert len(source['modules'])==len(set(source['modules'])),'Regression module selectors must be unique'
  assert set(modules)<=set(source['modules']),('Missing regression modules',sorted(set(modules)-set(source['modules'])))
  assert source['successful']and not source['changed_during_run']
  actual=source['tests'];count=source['testsRun'];before=source['source_sha256_before'];after=source['source_sha256_after']
  assert count==source['unique_tests']==len(actual)==len(set(actual)), 'Regression test IDs must be complete and unique'
 assert not source['failures']and not source['errors']and not source['skipped']
 assert not source.get('unexpected_successes',[])
 assert len(expected_tests)==len(set(expected_tests))
 assert set(expected_tests)<=set(actual),('Missing current verifier tests',sorted(set(expected_tests)-set(actual)))
 assert before==after,'Regression source hashes changed during the run'
 assert set(source_paths)<=set(after),('Missing verifier source hashes',sorted(set(source_paths)-set(after)))
 for path,digest in after.items():assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==digest,('Source changed',path)
 if not unified:return source
 selected=sorted(set(expected_tests))
 return dict(command=source.get('command','actual shared regression;literal command not recorded'),modules=modules,
  testsRun=len(selected),unique_tests=len(selected),tests=selected,successful=True,failures=[],errors=[],skipped=[],seconds=source['seconds'],
  changed_during_run=source['changed_sources'],source_sha256_before=before,source_sha256_after=after)

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--regression',type=Path,default=HERE/'tangmen_current_regression.json',help='Dedicated career or full shared regression JSON')
run_path=parser.parse_args().regression.resolve();run_bytes=run_path.read_bytes();regression_source=json.loads(run_bytes)
started=regression_source.get('started_at')or regression_source.get('generated_at')
assert started and datetime.datetime.fromisoformat(started.replace('Z','+00:00'))>=datetime.datetime.fromisoformat(revalidation['regression']['rerun_after_utc'].replace('Z','+00:00')),('Historical regression is not current evidence',started)
unified=regression_source['schema']=='all-school-current-description-unique-regression-v1'
modules=revalidation['regression']['selectors']
names=modules
loader=unittest.TestLoader();suite=loader.loadTestsFromNames(names);assert not loader.errors,loader.errors
suite,_=unique_suite(suite)
expected_tests=ids(suite);assert expected_tests and len(expected_tests)==len(set(expected_tests))
assert set(expected_tests)==set(revalidation['regression']['test_ids']),'Revalidation plan must match current loader IDs'
regression=current_regression(regression_source,modules,expected_tests,sorted(set(FILES+revalidation['regression']['source_paths'])))
career=json.loads((ROOT/'static/careers/career_skill_profiles.json').read_text(encoding='utf8'))['careers'][4]
descriptions={row['id']:row for row in json.loads((ROOT/'static/skills/description_lua_audit.json').read_text(encoding='utf8'))['rows']}
catalog=json.loads((ROOT/'static/knack/catalog.json').read_text(encoding='utf8'))
decos=json.loads((ROOT/'static/knack/deco_groups.json').read_text(encoding='utf8'))
tails=json.loads((HERE/'knack_tail_material.json').read_text(encoding='utf8'))['rows']
audit={row['knack_id']:row for row in revalidation['knack_audit']}
tests=set(regression['tests'])

def matched(*parts):
 out=[]
 for part in parts:
  selected=sorted(t for t in tests if part in t)
  assert selected,('No executed test matches',part)
  out.extend(selected)
 return sorted(set(out))

def rule_test(prefix):
 selected=sorted(t for t in tests if '.test_tangmen_mechanics.TangmenMechanicsTests.test_'+prefix in t)
 assert len(selected)==1,('Expected one recorded Tangmen rule test',prefix,selected)
 return selected[0]

roots={
14101001:dict(result='保留三个实际输入阶段14101101/14101201/14101301；形神首段原根合击。控鹤首击前接傀儡输入后仍结算第一式，且可按原时限继续第二式。',
 consumers=['native_career_manual_groups.py','native_career_tangmen_owned_channel.py','native_tangmen_followups.py','native_career_internal_injury.py'],
 tests=['test_star_rain_first_original_phase','test_konghe_xingyu_settled_first_stage','test_konghe_first_xingyu_after_coattack_ack'],
 boundaries=['低空云体的原生IsAir/动画未经当前客户端验收。','合击首段仅对玩家施加1层内伤：规则测试已覆盖玩家/非玩家分支，当前生产路由回归仅有NPC目标，未声称PvP验收。']),
14103001:dict(result='4秒原租约、0.6秒节奏及6个实际伤害阶段；再次施放原地面确认后后跳并结算1.5倍终结击；每个实际命中+5机巧，含傀儡与合击，未命中不回复。',
 consumers=['native_tangmen_mechanics.py','native_career_tangmen_channels.py','native_career_tangmen_owned_channel.py','native_tangmen_followups.py'],
 tests=['test_baoyu_six_real_body','test_baoyu_second_actual_input','test_baoyu_each_actual_hit','test_baoyu_store_failure','test_baoyu_miss_has','test_shape_baoyu_each'],
 boundaries=['缺失原伤害叶时采用明确LOCAL原乳燕正数值叶，不继承乳燕额外加成。','低空施放、跃起/后跳画面未客户端验收；迟到轮询不补发错过的时刻。']),
14122001:dict(result='实际安置傀儡朝主人方向矩形筛选公共目标，20个0.5秒阶段各收10机巧；减速20%持续2秒进入实际NPC速度计算；二次施放沿原地面/移动证明传到傀儡，后续25秒调息。',
 consumers=['native_career_tangmen_channels.py','native_career_puppet_request.py','native_career_motion_owner.py'],
 tests=['test_qianji_twenty_half_second','test_public_qianji_real_half_second','test_qianji_insufficient_later','test_qianji_actual_npc_movement','test_qianji_counter_teleport'],
 boundaries=['每阶段费用10、减速20%/2秒、原值缺失时的数值叶及矩形宽度是LOCAL。']),
14108001:dict(result='仅非战斗可切换展示；真实原实体raw2显示、raw0收回，发送确认后更新displayed/cosmetic_hidden；入战由同一Tick事务收回，隐藏后可再次安置。',
 consumers=['native_career_puppet_owner.py','native_career_puppet_request.py','native_career_tick_owner.py','native_tangmen_followups.py'],
 tests=['test_display_real_toggle','test_display_entering_combat','test_display_failed_store'],
 boundaries=['raw2/raw0是已留存协议的LOCAL生命周期消费者，不宣称恢复未捕获的原生展示枚举或动画。','原描述所述NPC唐倪的性别切换服务没有在本轮技能战斗回归中验收。']),
14109001:dict(result='20秒或3次合击，使用回复40机巧并重置暴雨；四暗器均由真实原施放、原傀儡、同Store安置及发送确认驱动首阶段合击，每实际目标一次。',
 consumers=['native_tangmen_followups.py','native_career_puppet_bridge.py','native_career_action_owner.py'],
 tests=['test_shape_twenty_seconds','test_shape_four_dark_roots','test_shape_no_ack','test_shape_failed_cast_store','test_shape_failed_hit_store','test_shape_source_nonce'],
 boundaries=['合击重新安置到原主人采样地面，是LOCAL落点选择；原合击缺失数值采用本次真实技能正数值叶。']),
14110001:dict(result='按原22米地面证明安置；发送确认后在原起终点走廊内对原代次目标各结算一次，普通DEFAULT不重复单目标扣血。',
 consumers=['native_career_puppet_bridge.py','native_career_puppet_request.py','native_tangmen_followups.py','native_career_tangmen_channels.py'],
 tests=['test_qianhun_acknowledged_path','test_qianhun_unconfirmed_transport','test_no_guessed_position'],
 boundaries=['路径半径200cm与平截端点是LOCAL碰撞规则；发送确认不等同客户端物理到达ACK。']),
14111001:dict(result='保留2秒解控与免疫；武曲清真实破定来源；七杀通过原运动Owner请求立即后撤，不再转移暴雨或追加伤害；旧破军自动爆仍未对齐长提示。',
 consumers=['native_tangmen_mechanics.py','native_career_incoming.py','native_career_self_conditions.py','native_career_tangmen_owned_channel.py','native_tangmen_followups.py','native_career_motion_bridge.py','native_career_motion_owner.py'],
 tests=['test_substitute_two_seconds','test_substitute_wuqu_clears_actual','test_real_qisha_substitute_uses141323','test_real_qisha_substitute_ground_store_failure','test_substitute_pojun_actual_two','test_substitute_automatic_first_tick_failure'],
 boundaries=['此根original_detailed为空；保留original_description中的###摘要，不补造详细原文。','七杀物理行ChangeSkillBehavior141323已确认，原位移曲线/距离未捕获；沿现有LOCAL300cm地面后撤，运动发包不宣称客户端到达。','破军要求周围10米多名敌对玩家时移速提高2秒，旧自动爆回归不能证明。','隐匿模型、替身可见性与免疫画面未客户端验收。']),
 14112001:dict(result='普通困百骸禁锢5秒；七杀仅非玩家、忽略霸体且不困缚，仅自身对原目标代次伤害×1.3。超过30米或使用傀儡/合击技提前结束；普通结束只清自有控制，七杀结束不改目标控制；武曲倒地、旧破军扩散持续伤害仍有长提示差异。',
 consumers=['native_tangmen_mechanics.py','native_career_tangmen_channels.py','native_career_effects.py','native_career_tick_owner.py','native_tangmen_bind_shared.py','native_tangmen_followups.py','native_player_combat_tangmen_bind.py'],
 tests=['test_bind_actual_cast','test_bind_real_tether_break','test_binding_cancels','test_bind_wuqu_natural','test_bind_pojun_spreads_and_damages','test_bind_pojun_actual_tick','test_qisha_immune_npc','test_binding_tangmen_quote_and_actual_hp_apply_one_factor','test_successful_qisha_never_amplifies_teammate'],
 boundaries=['附近半径600cm、未给出时长的倒地2秒、破军每秒原乳燕正数值叶×0.2为LOCAL。']),
14113001:dict(result='原安置中心两阶段真实结算；霸体目标×1.44；第二段整批无命中含空目标与全miss回复5，Store失败与重放不重复；正常收回、破军保留安置。',
 consumers=['native_career_tangmen_channels.py','native_career_puppet_owner.py','native_tangmen_followups.py'],
 tests=['test_explosion_two_actual','test_explosion_superarmor','test_explosion_second_empty_actual','test_explosion_second_all_miss','test_explosion_second_empty_batch_store','test_explosion_recall_sent'],
 boundaries=['缺失第二段时序采用LOCAL普通0.3秒/武曲0.15秒，自动来源受已有Tick最小0.25秒粒度约束；同原根数值与动画不是新恢复的原生第二段。']),
14114001:dict(result='选中目标实际三击总倍率2.5；武曲会心+25%、第三击令乳燕ready；七杀保留施放冷却，实际命中非玩家后重置，原输入移动/位置变化取消剩余击；破军×1.5及饮血补满机巧、重置两技能；原饮血20%双倍/必会心与精英奖励保持唯一消费者。',
 consumers=['native_career_tangmen_channels.py','native_career_tangmen_owned_channel.py','native_career_drinking_owner.py'],
 tests=['test_fenghua_three_actual_hits','test_fenghua_qisha_keeps_cast_cooldown_until_actual_npc_hit','test_fenghua_qisha_movement_before_first_hit_preserves_cast_cooldown','test_fenghua_qisha_movement_after','test_public_owned_fenghua_drinking','test_delegated_reward_requires_actual_elite'],
 boundaries=['三击分配0.5/1/1、间隔0.25秒沿原根动画为LOCAL。','精英奖励沿已有LOCAL最大气血10%及50杀意，只对已证明精英击杀，不伪造目标类型。']),
14119001:dict(result='原22米前向矩形宽度LOCAL600×1.09=654cm；实际单体×2.2、多体×1.2；7秒强化一次并同轮询发击、会心+50%与击飞；武曲准备缩至6秒并保留根强化击飞；七杀实际命中非玩家后同次施放准备减3秒一次；破军要求强化命中多个实际目标，每个不同目标恢复6机巧、最多30。',
 consumers=['native_tangmen_mechanics.py','native_career_tangmen_channels.py','native_career_tangmen_owned_channel.py'],
 tests=['test_ruyan_single_bonus','test_ruyan_width_includes327','test_ruyan_generation_change','test_ruyan_enhanced_actual_default','test_ruyan_wuqu_six','test_ruyan_qisha_hit','test_ruyan_pojun_six'],
 boundaries=['未捕获的原基础宽度采用LOCAL600cm，非官方碰撞宽度恢复。']),
14124001:dict(result='四种暗器的原付费阶段可在傀儡新输入后继续，包括首个DEFAULT之前；星雨原手动下一式仍以真实结算回执和原期限放行，普通非傀儡新输入按原规则取消。',
 consumers=['native_career_tangmen_owned_channel.py','native_career_manual_groups.py'],
 tests=['test_konghe_puppet_cast_before_first','test_konghe_keeps_fenghua','test_konghe_failed_puppet','test_konghe_xingyu_settled_first','test_konghe_queued_unsettled','test_real_new_puppet_cast','test_source_expiry_and_nonce'],
 boundaries=['保持已付费有限预算与原输入窗口；不授予未学习子技能。']),
14400001:dict(result='保留原万点繁星6阶段，其中4个正伤害叶；实际扣500杀意、原范围选择、重复不会额外扣费。',
 consumers=['native_career_sequence.py','native_entry_runtime.py','native_entry_world.py'],
 tests=['test_xp_original_six_phases_and_fee500'],boundaries=['本轮验证原输入与结算，键盘~绑定和客户端表现未验收。'])}

knacks={
14119100:('强化准备由7秒减1秒至6秒；保留根技能强化命中击飞，武曲不另加单目标或破定条件。',['test_ruyan_wuqu_six_seconds_preserves_root_enhanced_launch','test_ruyan_wuqu_initial_ready_boundary_is_six_seconds_without_accumulating_charges','test_ruyan_parallel_wuqu_preserves_root_launch_for_each_actual_hit']),
14119200:('普通及强化乳燕实际命中非玩家后准备减3秒，同一原施放只减一次；玩家、未知目标类型和未命中不减。',['test_ruyan_qisha_hit_reduces_timer_once_not_once_per_aoe_target','test_ruyan_qisha_player_or_unknown_hit_does_not_consume_nonplayer_reduction','test_ruyan_qisha_actual_ordinary_and_enhanced_area_hit_reduce_ready_once','test_ruyan_qisha_actual_misses_leave_ordinary_and_enhanced_ready_time_unchanged','test_ruyan_qisha_store_failure_retry_and_replay_reduce_ready_three_seconds_once']),
14119300:('强化乳燕命中多个实际目标时，每个不同命中目标恢复6机巧、最多30；普通乳燕、仅一个实际命中或全未命中均不恢复。',['test_ruyan_pojun_six_per_unique_target_caps_thirty','test_ruyan_pojun_requires_enhanced_multiple_actual_hits','test_ruyan_pojun_actual_enhanced_targets_restore6_and_misses_restore_none','test_ruyan_pojun_single_actual_target_restores_no_resource','test_ruyan_pojun_two_candidates_with_only_one_actual_hit_restore_none','test_ruyan_pojun_store_failure_retry_and_replay_restore_each_actual_target_once']),
14114100:('会心+25%，已有原事件会心由同一消费者应用一次；第三击令乳燕ready；长提示不另加伤害×1.25。',['test_fenghua_wuqu_crit_third_hit_readiness_and_pojun_drinking_refill','test_fenghua_wuqu_native_crit_owner_prevents_duplicate_bonus','test_fenghua_three_actual_hits_total2point5_and_wuqu_third_readies_ruyan']),
14114200:('保留施放冷却，实际命中非玩家后重置；玩家、未知目标类型和未命中不重置；施放前及连击中实际移动均拒绝/取消伤害。',['test_fenghua_qisha_npc_hit_resets_cd_and_forbids_unknown_or_actual_movement','test_fenghua_qisha_each_npc_phase_resets_once_and_player_or_unknown_never_resets','test_fenghua_qisha_keeps_cast_cooldown_until_actual_npc_hit','test_fenghua_qisha_miss_does_not_reset_cooldown','test_fenghua_qisha_failed_hit_store_preserves_cooldown_then_retry_resets_once','test_fenghua_qisha_movement_before_first_hit_preserves_cast_cooldown','test_fenghua_qisha_movement_after_first_impact_cancels_remaining_channel']),
14114300:('×1.5；实际饮血命中补满机巧、清星雨与形神CD。',['test_public_owned_fenghua_drinking']),
14113100:('费用-20，第二段提前并实际击飞。',['test_explosion_wuqu_second','test_automatic_wuqu_reduced']),
14113200:('实际单目标×2，原范围与命中数量规则。',['test_explosion_qisha_single']),
14113300:('保留安置，第二段每个实际目标乳燕准备-2秒。',['test_explosion_pojun_keeps','test_automatic_pojun_keeps']),
14112100:('沿原完整deco减CD3秒；自然与提前结束均倒地LOCAL2秒。',['test_bind_wuqu_cd_delegated','test_bind_wuqu_natural']),
14112200:('仅明确非玩家目标接受七杀，不产生困缚且不受控制免疫阻断；同施术者、同原目标代次、有效期内伤害×1.3；普通、融合与衍生路径共用资格；不发布或消费共享易伤；真人入口拒绝七杀，旧真人租约不再放大NPC来袭伤害。',['test_qisha_rejects_players','test_qisha_immune_npc','test_qisha_damage_requires_original','test_qisha_fusion_damage','test_qisha_derived_damage','test_successful_qisha_never_amplifies_teammate','test_qisha_rejects_player_before_transfer','test_failed_source_store_leaves_no_bonus','test_encounter_generation_change_makes_committed_lease_stale','test_npc_attack_ignores_legacy_player_qisha_lease','test_failed_target_store_retries_without_legacy_qisha_bonus']),
14112300:('1秒后扩散原邻近敌人；原代次每秒持续伤害，结束清全部自有禁锢。',['test_bind_pojun_spreads_and_damages','test_bind_pojun_actual_tick']),
14111100:('原34秒CD-2秒；清真实破定来源，维持当前0定力。',['test_substitute_wuqu_clears_actual','test_substitute_wuqu_store_failure','test_substitute_empty_pool']),
14111200:('自替身使用后立即向原运动Owner发后撤请求，原行为141323与地面Store接点保留；距离缺失沿LOCAL300cm。42903不再转移暴雨或额外×3，不提供43003资格。',['test_substitute_qisha_interrupts_body','test_substitute_qisha_preserves_baoyu_qisha','test_real_qisha_substitute_uses141323','test_real_qisha_substitute_ground_store_failure','test_qisha_substitute_stops_body_channel','test_real_substitute_qisha_cancels_remaining_body_channel','test_queued_old_body_packet_is_rejected_after_qisha_substitute']),
14111300:('非控制时CD-15到19秒；2秒结束后自动两段爆，同原来源同Store。',['test_substitute_wuqu_and_pojun','test_substitute_pojun_actual_two','test_substitute_automatic_first_tick_failure']),
14201421:('CD15；一次真实来袭免伤免控后傀儡接替；实际攻击者压制1.5秒及2层LOCAL内伤。',['test_actual_incoming_wuqu_store_transfers','test_baoyu_wuqu_blocks_one']),
14201423:('长提示要求真实傀儡替代主人释放六段而非12段；非玩家×3，玩家原倍率；42903资格独立；不授予缺失14405005。',['test_baoyu_selected_qisha_six_real_puppet_phases_triple_npc_damage','test_baoyu_qisha_store_failure_retries_same_puppet_phase_once','test_qisha_cast_is_puppet_only_without_substitute_bonus_or_child_permission','test_qisha_triples_npc_damage_and_keeps_player_base_multiplier','test_qisha_rejects_body_unproved_attack_and_changed_puppet','test_substitute_selection_does_not_supply_baoyu_qisha_qualification','test_qisha_puppet_skill_releases_existing_puppet_binding','test_missing_child_filter_preserves_physical_callbacks_and_gcd_operands']),
14201424:('六个阶段由原傀儡中心结算，不额外主人伤害；长提示的命中玩家人数增伤仍未闭合。',['test_baoyu_selected_pojun_six_actual'])}

items=[]
for row in career['principal_skills']:
 sid=row['skill_id'];spec=roots[sid];desc=descriptions[sid]
 items.append(dict(root=sid,name=row['name'],original_description=desc['tips'],
  original_detailed=desc['detailed'],result=spec['result'],consumers=spec['consumers'],
  executed_tests=matched(*spec['tests']),rule_tests=sorted({rule_test(t)for _,_,t in ROOTS[sid]}),
  boundaries=spec['boundaries'],client_validated=False,description_alignment_complete=False,
  result_scope='recorded_implementation_behavior;not_full_description_alignment'))
options=[]
for row in catalog['tables']['KnackCfgTable']:
 if row['eCareer']!=4 or row['bIsKnackPoint']:continue
 kid=row['iKnackID'];group=row['iSkillDecoID'];result,parts=knacks[group];review=audit[kid]
 options.append(dict(knack_id=kid,group=group,name=row['szKnackName'],
  original_description=row['szKnackTips'],physical_ids=decos['groups'][str(group)],result=result,
  executed_tests=matched(*parts),rule_test=rule_test(KNACK[kid][1]),client_validated=False,
  description_status=review['status'],description_alignment_complete=False,description_review=review['findings'],
  result_scope='recorded_implementation_behavior;not_physical_description_alignment',
  **bound_knack_description(row,decos,tails)))
out=dict(schema='tangmen-current-description-contract-v1',career=4,
 generated_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),root_count=len(items),knack_count=len(options),
 conclusion='13根18诀要已绑定物理长描述与实际回归索引；已记录实现行为回归不代表全部长提示对齐，详见逐项差异。',
 description_alignment_complete=False,description_revalidation_plan=PLAN,
 roots=items,knack_options=options,client_validated=False,live_game_or_real_save_touched=False,
 local_policies={
  'numeric_sources':'暴雨/千机缺失数值采用原乳燕唯一正数值叶，不执行其callback、不继承其被动加成；形神复制当前根正数值叶。',
  'ruyan_collision':'原2200cm、LOCAL基础宽600cm×1.09=654cm；主人实际采样位置+施放面向；中心点/同层/3D距离。',
  'qianji_collision':'LOCAL1400×600cm，从原傀儡朝主人方向；无方向长度时沿原施放方向。',
  'path_collision':'LOCAL200cm半径、平截端点、真实已确认起终点3D走廊；原22m地面证明。',
  'bind_dot':'原乳燕正数值叶×0.2，每1s一次；附近600cm，未知时长倒地2s。',
  'fenghua':'三段原根×0.5/1/1，合计当前描述2.5；LOCAL间隔0.25s，同原动画。',
  'explosion':'两段同原根；普通第二段0.3s、武曲0.15s；基础费用40，武曲-20；自动爆受原Tick最小0.25s限制。',
  'qianji_cost_slow':'每阶段10机巧；减速20%/2s进入实际NPC速度消费者。',
  'jiqiao_restore':'已存在LOCAL25机巧/2s，不为迟到轮询补发历史周期。',
  'internal_injury':'已有批准LOCAL每层-5%内攻、最多5层、10s；不制造未捕获Buff编号。',
  'drinking_reward':'沿已有LOCAL精英击杀最大HP10%与50杀意，仅实际elite事实。',
  'shape_reposition':'原主人实际地面采样作为LOCAL重新安置点；发送前不标为已到达。',
  'puppet_state':'raw2/raw0为已留存原包；语义位置状态由原sendall成功后LOCAL生命周期确认，不是客户端物理ACK。',
  'manual_input':'保留原星雨3个实际输入、已存在LOCAL3s窗口、原源/已提交阶段回执，不把三输入合为一次。'},
 verification=dict(path=run_path.relative_to(ROOT).as_posix(),
  log=run_path.with_suffix('.log').relative_to(ROOT).as_posix()if not unified else None,command=regression['command'],
  testsRun=regression['testsRun'],unique_tests=regression['unique_tests'],successful=regression['successful'],
  seconds=regression['seconds'],failures=len(regression['failures']),errors=len(regression['errors']),
  skipped=len(regression['skipped']),changed_during_run=regression['changed_during_run']),
 regression_evidence=dict(sha256=hashlib.sha256(run_bytes).hexdigest(),
  selection='complete current verifier test IDs from shared regression'if unified else'whole dedicated regression',
  total_run_tests=regression_source['tests']if unified else regression_source['testsRun'],
  seconds_scope='whole shared regression;not measured subset time'if unified else'whole dedicated regression'),
 source_sha256=regression['source_sha256_after'],boundaries=[
  '测试为真实生产路由fixture、临时Store及socketpair；未操作实时客户端、真实存档或在线服务。',
  '目录摘要不覆盖物理绑定长提示；有差异的诀要保持描述对齐未完成，旧规则测试即使通过也不能关闭该差异。',
  '回归先按测试ID去重；独立报告与统一报告均要求完整唯一的当前选择集，且无失败、错误、跳过或来源变化。',
  '本文件替代旧feature_matrix中的proposal/deferred实现状态；旧文件仅作为原文、旧规则测试与来源索引保留。'])
assert(len(items),len(options))==(13,18)
target=HERE/'tangmen_current_description_contract.json'
target.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
print(str(target));print(json.dumps(out['verification'],ensure_ascii=False))
