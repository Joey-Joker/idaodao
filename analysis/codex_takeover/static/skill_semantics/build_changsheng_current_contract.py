"""绑定长生原说明、当前生产消费者、已执行测试和未完成效果。"""
from pathlib import Path
import argparse,datetime,hashlib,json,sys
ROOT=Path(__file__).resolve().parents[2];HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))
import native_changsheng_mechanics as cs
from static.skill_semantics.run_changsheng_burst_pojun_supplemental import PLAYER_TESTS as burst_player_tests, RULE_TESTS as burst_rule_tests, SOURCES as burst_sources
from static.skill_semantics.build_changsheng_feature_matrix import BURST_SEQUENCE_RULE_TESTS

matrix=json.loads((HERE/'changsheng_feature_matrix.json').read_text('utf8'))
supplement_path=HERE/'changsheng_blood_pojun_supplemental_regression_20261123.json'
supplement=json.loads(supplement_path.read_text('utf8'))
supplement_tests=[
 'static.skill_semantics.test_player_combat_changsheng_blood.ChangshengBloodPlayerTests.'+name
 for name in ('test_paid_second_player_kill_grants_fifty_once_after_ack',
  'test_normal_second_player_kill_grants_only_stage_fengyi',
  'test_fengling_first_player_kill_does_not_grant_pojun_reward',
  'test_receiver_store_retry_does_not_install_control_or_reward_early',
  'test_source_prepare_failure_retains_actual_kill_ack_and_rewards_once')]
assert supplement['schema']=='changsheng-blood-pojun-supplemental-regression-v1'
assert (supplement['root'],supplement['knack_group'])==(cs.BLOOD,11311100)
assert supplement['description']=='祭仙风魄重伤玩家目标时，将会增加50点凤仪。'
assert supplement['tests']==supplement_tests and supplement['tests_run']==len(supplement_tests)
assert supplement['successful'] and supplement['source_stable']
assert supplement['source_sha256_before']==supplement['source_sha256_after']
assert not supplement['failure_count'] and not supplement['error_count']
for source,digest in supplement['source_sha256_after'].items():
 assert hashlib.sha256((ROOT/source).read_bytes()).hexdigest()==digest,('Supplement source changed',source)
burst_supplement_path=HERE/'changsheng_burst_pojun_supplemental_regression_20261123.json'
burst_supplement=json.loads(burst_supplement_path.read_text('utf8'))
burst_supplement_tests=burst_player_tests+burst_rule_tests
assert burst_supplement['schema']=='changsheng-burst-pojun-supplemental-regression-v1'
assert (burst_supplement['root'],burst_supplement['knack_group'])==(cs.BURST,11312100)
assert burst_supplement['description']=='惊尘寰释放过程中获得霸体效果，并在命中多名玩家目标时获得额外凤仪值'
assert burst_supplement['tests']==burst_supplement_tests
assert burst_supplement['player_tests']==burst_player_tests and burst_supplement['rule_tests']==burst_rule_tests
assert burst_supplement['tests_run']==len(burst_supplement_tests)
assert burst_supplement['successful'] and burst_supplement['test_suite_successful']
assert burst_supplement['source_stable'] and not burst_supplement['changed_sources']
assert set(burst_supplement['source_sha256_before'])==set(burst_sources), 'Incomplete burst supplement source manifest'
assert set(burst_supplement['source_sha256_after'])==set(burst_sources), 'Incomplete burst supplement source manifest'
assert burst_supplement['source_sha256_before']==burst_supplement['source_sha256_after']
assert not burst_supplement['failure_count'] and not burst_supplement['error_count'] and not burst_supplement['skipped']
for source,digest in burst_supplement['source_sha256_after'].items():
 assert hashlib.sha256((ROOT/source).read_bytes()).hexdigest()==digest,('Burst supplement source changed',source)
guard_supplement_path=HERE/'changsheng_guard_counter_supplemental_20261124.json'
guard_supplement=json.loads(guard_supplement_path.read_text('utf8'))
guard_supplement_tests=[
 'static.skill_semantics.test_player_combat_changsheng_followups.ChangshengFollowupPlayerTests.test_guard_counter_reuses_learned_qiwu_source_on_receiver',
 'static.skill_semantics.test_player_combat_changsheng_followups.ChangshengFollowupPlayerTests.test_guard_counter_receiver_store_failure_retries_consumed_window_once']
assert guard_supplement['schema']=='changsheng-guard-counter-supplemental-regression-v1'
assert guard_supplement['root']==cs.GUARD and guard_supplement['tests']==guard_supplement_tests
assert guard_supplement['tests_run']==len(guard_supplement_tests) and guard_supplement['successful']
assert guard_supplement['source_stable'] and not guard_supplement['changed_sources']
assert guard_supplement['source_sha256_before']==guard_supplement['source_sha256_after']
assert not guard_supplement['failures'] and not guard_supplement['errors'] and not guard_supplement['skipped']
for source,digest in guard_supplement['source_sha256_after'].items():
 assert hashlib.sha256((ROOT/source).read_bytes()).hexdigest()==digest,('Guard supplement source changed',source)
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--regression',type=Path,default=HERE/'changsheng_current_regression.json',help='长生专用回归或当前全门派统一回归JSON')
run_path=parser.parse_args().regression.resolve();source_run=json.loads(run_path.read_text('utf8'))
run=source_run;unified=run['schema']=='all-school-current-description-unique-regression-v1'
if unified:
 from static.skill_semantics.verify_changsheng_current import EXTRA_TESTS,MODULES
 modules=['static.skill_semantics.'+name for name in MODULES]
 assert set(modules)<=set(run['modules']),('Missing ChangSheng regression modules',sorted(set(modules)-set(run['modules'])))
 assert all(run[key]for key in('successful','source_stable','selection_reports_stable','real_character_unchanged'))
 assert not run['changed_sources']and run['source_before']==run['source_after']
 assert not run['failures']and not run['errors']and not run['skipped']
 assert run['tests']==len(run['test_ids'])==len(set(run['test_ids']))
 selected=sorted(t for t in run['test_ids']if any(t.startswith(name+'.')for name in modules)or t in EXTRA_TESTS)
 assert all(any(t.startswith(name+'.')for t in selected)for name in modules)
 assert all(test in selected for test in EXTRA_TESTS),('Missing ChangSheng extra regression tests',sorted(set(EXTRA_TESTS)-set(selected)))
 run=dict(command='actual shared regression referenced below;literal command not recorded in source report',
  testsRun=len(selected),unique_tests=len(selected),tests=selected,successful=True,skipped=[],seconds=run['seconds'],
  changed_during_run=run['changed_sources'],source_sha256_before=run['source_before'],source_sha256_after=run['source_after'])
else:assert run['schema']=='changsheng-current-description-regression-v1',('Unsupported regression schema',run['schema'])
assert run['successful']and not run['changed_during_run']
assert run['testsRun']==run['unique_tests']and not run['skipped']
for path,digest in run['source_sha256_after'].items():assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==digest,('Source changed',path)
assert matrix['local_rules']==cs.LOCAL_RULES, 'Regenerate current ChangSheng LOCAL rules before contract'
for path,digest in matrix['sources'].items():assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==digest,('Matrix source changed',path)
tests=set(run['tests'])
def match(*parts):
 result=[]
 for part in parts:
  found=sorted(t for t in tests if part in t);assert found,('No executed test',part);result.extend(found)
 return sorted(set(result))

spec={
 cs.BASIC:('三个真实输入保留11150002/03/04；凤灵每次姿态的一次无·烬劫使用原末式×2并进入专用普攻PreCast，之后恢复普通输入。',
  ['test_actual_basic_three','test_actual_one_wujin','test_actual_core_and_wujin_store'],
  ['test_basic_actual3inputs','test_fengling_basic_one_wujin'],
  ['原无·烬劫11151202数值及动作未捕获；当前末式×2是明确LOCAL替代。']),
 cs.FIVE:('五个真实输入保留11150102..06，真实命中压制；凤灵伤害×1.5、定力modifier×1.5进入同一实际报价。幻袭沿独立的原残余阶段owner继续。',
  ['test_actual_basic_three','test_actual_fengling_damage','test_actual_remaining_four_owned_stages'],
  ['test_five_real5inputs','test_fengling_five_damage'],
  ['云体低空及客户端涅·六境完整表现未验收。']),
 cs.RUSH:('原破定范围命中；命中后3秒开放一次栖梧后续，两个实际输入不重开CD，凤灵原射程+300cm实际可命中基础范围外目标。',
  ['test_actual_right_blood_and_rush','test_actual_fengling_range'],['test_rush_hit5_qiwu_once'],
  ['后续数值源未捕获，当前复用已学栖梧原系数；低空表现未验收。']),
 cs.BURST:('原进入/主体/末段三阶段，两段正伤；凤灵主体原范围+500/宽+200，末段+600/宽+400；七杀NPC伤害严格×2且真人目标不套NPC倍率；破军霸体绑定真实序列末段，真人多目标奖励按两阶段实际命中去重结算。',
  ['test_burst_qisha_real_both','test_actual_fengling_range','test_actual_burst_wuqu_consumes','test_actual_high_and_burst','test_base_and_qisha_deal_same_damage_to_a_player']+burst_player_tests,
  ['test_burst_wuqu_airborne','test_burst_pojun_armor']+burst_rule_tests+BURST_SEQUENCE_RULE_TESTS,
  ['武曲浮空命中及普通态单真人压制已接入受方owner并覆盖切磋/帮战；凤灵态不触发该单人条件。破军额外凤仪已由两阶段去重真人命中回执结算。']),
 cs.RIGHT:('两个实际输入不重启CD；凤灵增距300cm并击飞真实目标；武曲定力modifier×1.3、七杀NPC伤害×1.5，抑制旧装饰器数值叠加。',
  ['test_actual_right_blood_and_rush','test_actual_fengling_range','test_actual_fengling_right_airborne','test_actual_current_numeric_knacks'],
  ['test_right_two_inputs','test_right_all3_forms'],
  ['原第二式11150703未捕获，当前复用已学第一式；破军已在公共帮派宣战中按两名实际命中的敌对玩家回执增加额外凤仪，其他PvP模式与客户端表现未验收。']),
 cs.ESCAPE:('真实后撤、3秒祭仙风一段窗口；凤灵定力回满；武曲清除真实NPC攻击产生的破定状态并击飞，破军0.8秒减伤90%；所有形态抑制旧版未描述攻击伤害。',
  ['test_actual_fengling_escape','test_actual_escape_all_knacks','test_actual_escape_pojun','test_actual_npc_positive_dp_to_zero_and_cs_wuqu','test_cs_cast_store_io'],
  ['test_escape_base_backstep','test_escape_fengling_restores','test_escape_wuqu_airborne'],
  ['七杀仇恨降低已在10906谢晋共享首领双玩家流程按真实已提交气血损失减半，并由NPC选敌消费者实际切换目标；通用副本/地图/PvP仍开放。',
   '武曲破定有真实自受击来源；通用玩家压制/击飞自控及低空动画链尚未完整验收。']),
 cs.GUARD:('实际3秒格挡来袭伤害，普通成功+1凤仪；成功后后撤300cm、+10凤仪、1秒免控lease；凤灵后撤后3秒可反击一次，实际500cm范围正伤及1.5秒免控lease。',
  ['test_actual_guard_blocks_and_retreat'],['test_guard_original3sec','test_guard_unknown_far','test_fengling_guard_retreat_counter'],
  ['反击原伤害源未捕获，LOCAL使用已学栖梧系数；当前NPC反制分类为原普通非穿透攻击，不能据此宣称完整PvP招式分类已恢复。']),
 cs.BLOOD:('两个真实原阶段，不重开CD；20%以下沿唯一饮血owner双倍必会心；实际精英终结回复LOCAL10%气血、50杀意并刷新；凤灵伤害/定力modifier×1.25、增距700cm并压制。双连接公共帮战中，已付款凤灵第二式按LOCAL映射为魄，破军真实玩家击杀ACK后+50凤仪且重放不重复；受方Store失败不提前伤害、控制或奖励，重试只结算一次。七杀第二式真实命中在受方安装4秒禁轻功，普通技能不受影响、到期恢复，重放不延长。',
  ['test_actual_right_blood_and_rush','test_actual_blood_elite_execute','test_actual_fengling_damage','test_actual_fengling_range','test_actual_fengling_right_airborne','test_actual_blood_qisha_second',
   'test_paid_second_player_kill_grants_fifty_once_after_ack','test_normal_second_player_kill_grants_only_stage_fengyi','test_fengling_first_player_kill_does_not_grant_pojun_reward',
   'test_fengling_nonlethal_first_hit_suppresses_for_one_second_without_reward','test_fengling_first_hit_respects_receiver_immunity','test_receiver_store_retry_does_not_install_control_or_reward_early',
   'test_source_prepare_failure_retains_actual_kill_ack_and_rewards_once',
   'test_qisha_second_hit_denies_lightness_then_expires_without_blocking_ordinary_skills','test_qisha_receiver_store_failure_retries_disorder_once_without_replay_extension'],
  ['test_blood_drinking20','test_blood_two_original','test_blood_pojun_only'],
  ['原文魄分支当前按已付款凤灵第二式映射为LOCAL，凤灵压制1秒亦为LOCAL；真实玩家击杀奖励、受方Store失败重试及七杀禁轻功已验证双连接公共帮战，其他PvP模式和客户端表现未验收。']),
 cs.CORE:('原2700ms蓄力结束才激活并耗尽当时凤仪；持续时长按施放时凤仪；凤灵进入周围击飞、两有效根CD各减7秒；一次空间结界实际阻断NPC移动/攻击/格挡且不重开CD；原260002唯一速度Buff；翻滚打断不再晚激活。',
  ['test_actual_core_charge','test_actual_core_reduces','test_actual_core_current_wuqu','test_actual_space_seal','test_actual_common_roll_cancels','test_actual_fengling_installs_original_speed','test_actual_core_and_wujin_store',
   'test_core_clears_actual_player_suppression','test_core_real_charge',
   'test_core_real_charge','test_core_multiplayer_and_wujin','test_core_and_wujin_seven_players','test_core_control_immunity','test_core_out_of_range','test_core_receiver_store_failure','test_wujin_committed_ack_survives'],
  ['test_original_fengling_speed100','test_space_field_one_use','test_core_pojun_multiplayer'],
  ['基础凤灵5秒+每凤仪0.15秒、空间500cm/3秒是LOCAL；原文“大部分武学”的PvP例外分类未恢复。',
   '客户端御剑移动和物理到达ACK未验收；原Buff+100/+100已挂载，不额外发送重复速度加成。',
   '破军真实真人多目标凤仪已在双连接公共帮战验证；真实玩家压制下的施放已核实会清除压制，并且仅在成功Store后提交；其他PvP模式和客户端接受仍开放。']),
 cs.HIGH:('四段实际连续正伤，施放霸体持续至真实末段；凤灵伤害及定力modifier各×1.5，实际增距500cm；凤灵真实末段每个命中目标一次LOCAL击飞1秒，保留既有有效压制；武曲普通态压制全部命中目标、凤灵只压制实际破定目标；七杀NPC×1.5。双连接公共帮战按各波独立真人命中回执结算破军加伤与减CD；末波须等待所有受方ACK后结束施放者免控，受方Store及源方准备失败均可重试且不重复命中/奖励。',
  ['test_actual_high_and_burst','test_actual_fengling_damage','test_actual_fengling_range','test_actual_fengling_right_airborne','test_actual_high_phase_store','test_high_qisha_real_whole',
   'test_actual_all_knacks_fengling_only_final','test_actual_broken_wuqu_preserves','test_actual_existing_suppression_without_wuqu','test_actual_space_seal_keeps_block',
   'test_actual_miss_and_immune_never','test_actual_final_store_failure','test_actual_final_control_stops','test_actual_public_final_controls',
   'test_four_paid_phases_probe_and_apply_on_single_duel_target','test_pojun_uses_distinct_hits_for_each_wave_damage_and_cooldown',
   'test_fengling_last_wave_installs_knockup_and_closes_channel_immunity','test_receiver_store_failure_retries_without_consuming_contact_or_reward',
   'test_committed_receiver_ack_survives_source_prepare_failure_without_replay',
   'test_normal_wuqu_installs_suppression_on_each_actual_hit','test_fengling_unbroken_wuqu_only_installs_final_knockup',
   'test_fengling_broken_final_keeps_independent_knockup_and_suppression','test_receiver_control_immunity_resists_every_high_effect',
   'test_final_wave_waits_for_every_receiver_ack_before_ending_immunity',
   'test_positive_player_ack_keeps_fengyi_in_combat_until_lease_expires','test_contact_and_failed_receiver_store_do_not_start_combat_lease'],
  ['test_high_base_armor','test_high_wuqu_normal','test_high_qisha50'],
  ['原连续伤害子行未捕获，LOCAL四次原栖梧系数、前方500cm半圆；凤灵基础控制原类型/时长不可得，末段每目标击飞1秒是明确LOCAL规则，不声称恢复原服控制或客户端浮空动画验收。',
    'HIGH专项、受方ACK/重试及公共战斗租约测试已由当前长生 verifier 选择；仅在稳定的全门派统一报告中通过后，合同才记录为本轮验证。其他PvP模式与客户端表现仍未验收。']),
 cs.SUPPORT:('普通态原前方矩形现在能真实命中；凤灵伤害×2、定力modifier×1.5，范围+200cm/宽+200cm进入实际选敌与报价。',
  ['test_actual_fengling_damage','test_actual_fengling_range'],['test_support_and_xp_original'],
  ['原矩阵没有技能名称，不编造名称；残影辅助视觉表现未验收。']),
 cs.XP:('500杀意一次支付，四个原阶段实际正伤；凤灵×1.25伤害进入实际报价。',
  ['test_actual_fengling_damage'],['test_support_and_xp_original'],
  ['客户端~快捷键与四段动作表现未验收。']),
 cs.SHADOW:('实际五秒影实体、原性别配置与地面确认、30米回归；真实五连剩余预算交影继续，可第三次返回接回剩余招式；Store/发送失败不伪造实体、不重复阶段。',
  ['test_actual_native_cs_gender','test_original_five_seconds','test_actual_ordinary_return','test_return_outside_original_thirty','test_actual_remaining_four_owned_stages','test_real_third_input_retake','test_public_real_entity_handoff','test_retake_cast_and_phase_store'],
  ['test_shadow_transfer_original','test_shadow_retake_current'],
  ['本轮验证实际服务器包与同源地面fixture，未获得客户端物理到达ACK或低空视觉验收。']),
 cs.PASSIVE:('真实成长组合将五项主属性求均值显示，保留第六项和原等价战斗转化；实际原命中进入战斗后每秒+1凤仪，非战斗每秒-10。',
  ['test_actual_final_compose_displays','test_native_equal_columns','test_actual_native515_cache','test_actual_peace_loses_ten'],
  ['test_passive_combat1','test_primary_balance_same_source'],[])}

forms={
11311100:('双连接公共帮战中，已付款凤灵第二式按LOCAL映射为魄，真实玩家击杀ACK后+50凤仪；首式及普通态不触发该奖励。受方Store失败不提前提交，源方准备失败保留真实击杀ACK，重试与重放只奖励一次；其他PvP模式和客户端表现未验收。',
 ['test_paid_second_player_kill_grants_fifty_once_after_ack','test_normal_second_player_kill_grants_only_stage_fengyi','test_fengling_first_player_kill_does_not_grant_pojun_reward','test_receiver_store_retry_does_not_install_control_or_reward_early','test_source_prepare_failure_retains_actual_kill_ack_and_rewards_once'],
 ['test_blood_pojun_only'],'public_family_war_player_kill_ack_and_store_retry_verified_local_branch_other_modes_open'),
11311200:('按选项七杀的原文字执行第二式4秒紊乱，原文字写“武曲”保留原样；双连接公共帮战真实第二式命中在受方安装4秒禁轻功，首式不安装，普通技能不受影响、到期恢复；Store失败可重试且重放不延长。不继承旧CD-6；其他PvP模式和客户端表现未验收。',
 ['test_actual_blood_qisha_second','test_qisha_second_hit_denies_lightness_then_expires_without_blocking_ordinary_skills','test_qisha_receiver_store_failure_retries_disorder_once_without_replay_extension'],
 ['test_blood_qisha_current'],'npc_and_public_family_war_player_receiver_verified_other_modes_open'),
11311300:('NPC伤害LOCAL×3进入真实报价，抑制旧武曲效果。',['test_actual_current_numeric_knacks','test_blood_wuqu_real_primary'],['test_blood_wuqu_current'],'npc_consumer_verified'),
11312100:('霸体绑定整个实际序列；固定时限后，仅在同次已付款原序列的最后default阶段仍由Entry正式授权且未过期时续持，所有末段真人ACK安装后清理；伪造序列、非末段、异次施放及阶段过期均不能续持。真人目标跨两段按不同玩家命中回执每额外一人+5、上限25为LOCAL规则，七名实际玩家目标两段命中验证封顶；纯规则另验证受方owner负责时到期仅移除长生状态。',
 ['test_actual_high_and_burst']+burst_player_tests,
 ['test_burst_pojun_armor']+burst_rule_tests+BURST_SEQUENCE_RULE_TESTS,'player_and_npc_consumer_verified_local_values'),
11312200:('真实两个原伤害阶段NPC总倍率×2，不叠旧+170%。',['test_burst_qisha_real_both'],['test_burst_qisha_current'],'npc_consumer_verified'),
11312300:('真人浮空命中由受方检查后压制；普通态单真人目标在切磋即时结算、帮战两段命中后补压制；多人目标与受方控制免疫不触发。',['test_actual_burst_wuqu_consumes','test_wuqu_suppresses_single_duel_player','test_wuqu_suppresses_airborne_duel_player','test_wuqu_suppresses_one_battlefield_player','test_wuqu_does_not_suppress_multiple_battlefield_players','test_wuqu_suppression_is_resisted_by_receiver_immunity'],['test_burst_wuqu_airborne'],'player_and_npc_consumer_verified'),
11313100:('公共帮派宣战中，掠瑶台按已付款原两式逐目标受方提交，只有实际命中的不同敌对玩家计入凤仪人数。两名玩家实际承伤后，普通态每式基础2点加额外5点凤仪，共7点；每额外一人+5、上限25仍是明确LOCAL规则。相邻测试验证两次输入分别归属已付款分支，受方Store失败不提前发放资源或安装凤灵控制，重试后原请求重放不重复。其他PvP模式、超过两名玩家的上限与客户端表现未验收。',
 ['static.skill_semantics.test_player_combat_changsheng_right.ChangshengRightPlayerTests.test_pojun_counts_only_actual_distinct_opponent_hits','static.skill_semantics.test_player_combat_changsheng_right.ChangshengRightPlayerTests.test_two_paid_inputs_keep_root_and_each_grant_two_fengyi_once','static.skill_semantics.test_player_combat_changsheng_right.ChangshengRightPlayerTests.test_receiver_store_failure_does_not_pay_source_or_apply_control'],
 ['test_right_all3_forms'],'public_family_war_two_player_receiver_and_neighbor_store_retry_verified_local_values_other_modes_open'),
11313200:('实际NPC伤害×1.5。',['test_actual_current_numeric_knacks'],['test_right_all3_forms'],'npc_consumer_verified'),
11313300:('实际定力modifier×1.3，生命伤害保持，不叠旧×1.5。',['test_right_wuqu_real_dingli','test_actual_current_numeric_knacks'],['test_right_all3_forms'],'npc_consumer_verified'),
11314100:('双连接公共帮战中，四波分别按实际确认命中的不同敌对玩家结算增伤与减CD；每额外一人加伤10%上限50%、累计每额外一人减1秒CD上限5秒仍为明确LOCAL规则。受方Store和源方准备失败不提前或重复奖励。',['test_pojun_uses_distinct_hits_for_each_wave_damage_and_cooldown','test_receiver_store_failure_retries_without_consuming_contact_or_reward','test_committed_receiver_ack_survives_source_prepare_failure_without_replay'],['test_high_qisha50'],'public_family_war_player_receiver_verified_local_values_other_modes_open'),
11314200:('实际四段NPC伤害×1.5，不叠旧×2。',['test_high_qisha_real_whole','test_actual_current_numeric_knacks'],['test_high_qisha50'],'npc_consumer_verified'),
11314300:('实际普通态所有命中目标压制；凤灵仅实际破定目标压制，末波击飞与压制独立并存且服从受方免疫。',['test_actual_fengling_right_airborne','test_normal_wuqu_installs_suppression_on_each_actual_hit','test_fengling_unbroken_wuqu_only_installs_final_knockup','test_fengling_broken_final_keeps_independent_knockup_and_suppression','test_receiver_control_immunity_resists_every_high_effect'],['test_high_wuqu_normal'],'npc_and_public_family_war_player_receiver_verified_other_modes_open'),
11315100:('实际NPC来袭在LOCAL0.8秒内减伤90%，结束后恢复。',['test_actual_escape_pojun'],['test_escape_qisha_threat'],'npc_consumer_verified'),
11315200:('谢晋共享首领路径按真实已提交气血损失将施放者既有仇恨减半并驱动NPC选敌；通用副本/地图/PvP消费者仍开放。',['test_original_yinqionglu_halves_actual_committed_threat'],['test_escape_qisha_threat'],'shared_xiejin_threat_verified_general_consumers_open'),
11315300:('真实周围击飞与真实NPC破定来源清除；不授予旧15凤仪/2秒霸体，不结算未描述攻击伤害。',['test_actual_npc_positive_dp_to_zero_and_cs_wuqu','test_actual_escape_all_knacks','test_escape_wuqu_real_nearby'],['test_escape_wuqu_airborne'],'npc_consumer_verified'),
11316100:('双连接公共帮战中，沐火归灵以成功生效的击飞ACK、无·烬劫以已付款11150004的实际命中ACK，按不同敌对真人去重计数；每额外一人恢复5凤仪、最多25为明确LOCAL规则。诀要伤害描述没有倍率，依用户确认使用明确LOCAL规则：每额外一名实际命中敌对真人伤害+10%，最多+50%；无·烬劫在接触ACK后按原第三式结算伤害。免控和范围外目标排除，受方Store失败、源方准备失败重试及重放不重复计数；其他PvP模式和客户端表现未验收。',
 ['test_core_real_charge','test_core_clears_actual_player_suppression','test_core_multiplayer_and_wujin','test_second_target_failures','test_core_and_wujin_seven_players','test_core_control_immunity','test_core_out_of_range','test_core_receiver_store_failure','test_wujin_committed_ack_survives'],
 ['test_core_pojun_multiplayer'],'public_family_war_player_ack_local_values_and_retry_verified_other_modes_open'),
11316200:('实际任意初始凤仪固定15秒，普通态NPC伤害×1.3，原80秒CD。',['test_actual_core_current_wuqu','test_core_qisha_real_normal_npc','test_actual_current_numeric_knacks'],['test_core_qisha_current_normal'],'npc_consumer_verified'),
11316300:('实际60点不减、100点减10秒；61..100每点250ms为LOCAL插值。',['test_core_wuqu_actual_current_cost','test_actual_core_current_wuqu'],['test_core_wuqu_over60'],'npc_consumer_verified')}

roots=[]
for row in matrix['roots']:
 result,production,rules,boundaries=spec[row['root']]
 roots.append(dict(root=row['root'],name=row['name'],original_description=row['description_original'],
  description_source='static/skill_semantics/changsheng_feature_matrix.json; original captured current skill prose retained',
  feature_names=[f['feature']for f in row['features']],result=result,
  executed_production_tests=match(*production),executed_rule_tests=match(*rules),boundaries=boundaries,client_validated=False))
guard_root=next(row for row in roots if row['root']==cs.GUARD)
guard_root['result']+='双连接真实受方验证了完整凤灵格挡链：成功格挡、再按格挡后撤、再次按格挡触发真人伤害；窗口在付款时消耗后仍按同一签名施放记录核验，受方Store失败可重试且重放不重复伤害。LOCAL复用已学栖梧系数和500cm范围；客户端表现及NPC反制招式分类仍开放。'
guard_root['executed_production_tests']=sorted(set(guard_root['executed_production_tests'])|set(guard_supplement_tests))
guard_root['supplemental_player_evidence_ref']='static/skill_semantics/changsheng_guard_counter_supplemental_20261124.json'
blood_root=next(row for row in roots if row['root']==cs.BLOOD)
blood_root['result']+='祭仙风·破军已付款凤灵第二式映射为魄的LOCAL规则，在双连接公共帮战真人击杀ACK后确实增加50凤仪；首式/普通姿态不奖励，Store失败重试与重放只提交一次。'
blood_root['executed_production_tests']=sorted(set(blood_root['executed_production_tests'])|set(supplement_tests))
blood_root['boundaries']=[boundary for boundary in blood_root['boundaries']
 if '破军祭仙风魄玩家终结+50凤仪仅规则验证' not in boundary]
blood_root['boundaries'].append('祭仙风·破军实际击杀奖励及受方/施放方Store重试已由独立稳定双连接公共帮战专项验证；魄映射仍为LOCAL，其他PvP模式和客户端表现未验收。')
burst_root=next(row for row in roots if row['root']==cs.BURST)
burst_root['supplemental_evidence_ref']='static/skill_semantics/changsheng_burst_pojun_supplemental_regression_20261123.json'
options=[]
for row in matrix['forms']:
 result,production,rules,status=forms[row['group']]
 options.append(dict(group=row['group'],name=row['name'],original_description=row['description_original'],
  feature_names=[f['feature']for f in row['features']],result=result,status=status,
  executed_production_tests=match(*production)if production else[],executed_rule_tests=match(*rules),client_validated=False))
pojun=next(row for row in options if row['group']==11311100)
pojun['result']='按明确LOCAL规则映射已付款凤灵第二式为魄，双连接公共帮战真人击杀ACK后增加50凤仪；首式及普通姿态不触发。受方Store失败不提前提交，施放方准备失败保留真实击杀ACK，重试与重放只奖励一次。其他PvP模式和客户端表现未验收。'
pojun['status']='offline_public_family_war_player_kill_ack_and_store_retry_verified_local_branch_other_pvp_open'
pojun['executed_production_tests']=sorted(set(pojun['executed_production_tests'])|set(supplement_tests))
pojun['supplemental_evidence_ref']='static/skill_semantics/changsheng_blood_pojun_supplemental_regression_20261123.json'
burst_option=next(row for row in options if row['group']==11312100)
burst_option['supplemental_evidence_ref']='static/skill_semantics/changsheng_burst_pojun_supplemental_regression_20261123.json'
assert len(roots)==14 and len(options)==18
assert sum(len(r['feature_names'])for r in roots+options)==81
out=dict(schema='changsheng-current-description-contract-v1',generated_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),career=12,
 conclusion='14根18诀要81项效果已逐项审计；当前描述生产路径回归415项通过，凤灵织绮云末段控制及格挡反击真人受方已按明确LOCAL规则接入。无·烬劫真人多人增伤已按LOCAL规则补齐；沐火归灵·破军仍缺基础伤害来源，部分PvP消费者与客户端表现仍开放，不能称全部效果已验收。',
 root_count=14,knack_count=18,feature_count=81,roots=roots,knack_options=options,
 independent_player_supplemental_evidence=[dict(root=cs.BLOOD,knack_group=11311100,
  description=supplement['description'],report='static/skill_semantics/changsheng_blood_pojun_supplemental_regression_20261123.json',
  runner='static/skill_semantics/run_changsheng_blood_pojun_supplemental.py',tests=supplement['tests'],
  tests_run=supplement['tests_run'],successful=supplement['successful'],source_stable=supplement['source_stable'],
  source_sha256_before=supplement['source_sha256_before'],source_sha256_after=supplement['source_sha256_after'],
  scope=supplement['scope'],verified=supplement['verified'],boundaries=supplement['boundaries'],client_validated=False),
  dict(root=cs.BURST,knack_group=11312100,description=burst_supplement['description'],
   report='static/skill_semantics/changsheng_burst_pojun_supplemental_regression_20261123.json',
   runner='static/skill_semantics/run_changsheng_burst_pojun_supplemental.py',tests=burst_supplement['tests'],
   player_tests=burst_supplement['player_tests'],rule_tests=burst_supplement['rule_tests'],
   tests_run=burst_supplement['tests_run'],successful=burst_supplement['successful'],
   source_stable=burst_supplement['source_stable'],changed_sources=burst_supplement['changed_sources'],
   source_sha256_before=burst_supplement['source_sha256_before'],source_sha256_after=burst_supplement['source_sha256_after'],
   scope=burst_supplement['scope'],verified=burst_supplement['verified'],boundaries=burst_supplement['boundaries'],
   client_validated=False),
  dict(root=cs.GUARD,description=guard_supplement['description'],
   report='static/skill_semantics/changsheng_guard_counter_supplemental_20261124.json',
   runner='static/skill_semantics/run_changsheng_guard_counter_supplemental.py',
   tests=guard_supplement['tests'],tests_run=guard_supplement['tests_run'],
   successful=guard_supplement['successful'],source_stable=guard_supplement['source_stable'],
   changed_sources=guard_supplement['changed_sources'],
   source_sha256_before=guard_supplement['source_sha256_before'],source_sha256_after=guard_supplement['source_sha256_after'],
   scope=guard_supplement['scope'],verified=guard_supplement['verified'],boundaries=guard_supplement['boundaries'],
   client_validated=False)],
 consumers=[p for p in run['source_sha256_after']if p.startswith('native_')],
 local_policies=cs.LOCAL_RULES|dict(fengling_blood_range_add=700,fengling_support_range_add=200,fengling_support_width_add=200,
  burst_range='original captured callbacks11150403 +500cm/+200width;11150404 +600cm/+400width',
  core_pojun_damage='LOCAL 10% per extra confirmed hostile player hit; 50% additive cap after the original Wujin 2x stage multiplier',
  high_source='four actual stages of learned11150301;LOCAL500cm forward semicircle;fengling+500cm',
  high_control='original control type/duration unavailable;LOCAL paid Fengling final actual hit knocks each target up once for1sec;active same-generation suppression/space-seal retained;Wuqu suppression condition unchanged',
  blood_po_branch='LOCAL paid Fengling second blood phase maps to Po;only actual player kill ACK grants50;first phase and normal stance excluded',
  blood_control='LOCAL Fengling blood uses the existing one-second receiver suppression lease;receiver immunity respected',
  guard_counter='one learned11150301 coefficient;LOCAL500cm radius',
  determination='倍率作用于现有dingli modifier；原计算还使用before_dingli生命伤害，不宣称最终定力伤害只等于该倍率',
  escape='current utility support projection zeroes obsolete damage coefficient without modifying captured raw row',
  movement='actual original movement packets and fixture ground responses;no client physical arrival ACK'),
 open_evidence=[dict(effect='饮琼露七杀仇恨',producer='native_changsheng_mechanics.py:_cast threat_modifier percent=-50',
  inspected_consumers=['native_career_effects.py','native_career_action_owner.py','native_dungeon_runtime.py','native_entry_runtime.py','native_entry_world.py'],
  finding='谢晋共享首领路径已有实际数值仇恨与NPC选敌消费者：同层且距NPC不超过LOCAL1000cm时，按真实已提交气血损失将施放者既有仇恨减半；定向生产测试已验证NPC改选与实际承伤者切换。通用副本/地图/PvP仍未闭合，不把清除aggro冒充降低仇恨。',
  production_evidence=['static.skill_semantics.test_longshou_party_combat.ChangshengThreatTests.test_original_yinqionglu_halves_actual_committed_threat']),
  dict(effect='凤灵织绮云基础控制增强',finding='原描述只说提升控制，原类型和时长仍无资源证据；已采用明确LOCAL末段真实命中每目标击飞1秒，保留既有压制及独立武曲条件；未声称原服恢复或客户端浮空动画验收。'),
  dict(effect='惊尘寰·武曲真人压制',finding='浮空真人命中与普通态单真人目标压制已接入专属受方消费者，并由切磋/帮战生产回归验证；多人目标不触发，受方免疫生效。其他玩家效果按各自根技能、诀要与消费者单独验收，不从这一专属路径外推。',production_evidence=['static.skill_semantics.test_player_combat_changsheng_burst.ChangshengBurstPlayerTests.test_wuqu_suppresses_single_duel_player_after_confirmed_hit','static.skill_semantics.test_player_combat_changsheng_burst.ChangshengBurstPlayerTests.test_wuqu_suppresses_one_battlefield_player_after_both_hits']),
  dict(effect='祭仙风·破军真人魄终结',finding='已付款凤灵第二式按明确LOCAL映射为魄；双连接公共帮战真实击杀ACK后+50凤仪，首式及普通态不奖励。受方Store失败不提前提交气血、控制或奖励；源方准备失败保留已提交击杀ACK，重试与重放只奖励一次。其他PvP模式和客户端表现未验收。',
   production_evidence=match('test_paid_second_player_kill_grants_fifty_once_after_ack','test_normal_second_player_kill_grants_only_stage_fengyi','test_fengling_first_player_kill_does_not_grant_pojun_reward','test_receiver_store_retry_does_not_install_control_or_reward_early','test_source_prepare_failure_retains_actual_kill_ack_and_rewards_once')),
  dict(effect='祭仙风·七杀真人真气紊乱',finding='双连接公共帮战真实第二式命中在受方安装4秒禁轻功，首式不安装；普通技能不受影响，到期恢复；受方Store失败可重试，重放不延长。原文字中的旧“武曲”标签保留，其他PvP模式和客户端表现未验收。',
   production_evidence=match('test_qisha_second_hit_denies_lightness_then_expires_without_blocking_ordinary_skills','test_qisha_receiver_store_failure_retries_disorder_once_without_replay_extension'))],
 verification={k:run[k]for k in('command','testsRun','unique_tests','successful','seconds','changed_during_run','source_sha256_before','source_sha256_after')},
 regression=run_path.relative_to(ROOT).as_posix(),regression_log=run_path.with_suffix('.log').relative_to(ROOT).as_posix(),
 regression_evidence=dict(sha256=hashlib.sha256(run_path.read_bytes()).hexdigest(),
  selection='executed ChangSheng verifier module subset of shared run'if unified else'whole ChangSheng dedicated run',
  total_run_tests=source_run['tests']if unified else source_run['testsRun'],
  seconds_scope='whole shared regression;not measured subset time'if unified else'whole ChangSheng dedicated run'),
 live_game_or_real_save_touched=False,client_validated=False,
 boundaries=['真实生产Entry/phase/tick/incoming和临时Store/原NPC地面fixture测试，不是在线客户端实测。',
  '本合同区分生产验证、纯规则测试和未实现消费者；未把冷入口accepted/delegate当效果完成。',
  '原始矩阵只保留文字和捕获来源，本合同单独描述当前修复。'])
path=HERE/'changsheng_current_description_contract.json';path.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
print(path);print(json.dumps({k:out['verification'][k]for k in('testsRun','unique_tests','successful','changed_during_run')},ensure_ascii=False))
