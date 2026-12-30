"""汇总原文与逐项审计，不把测试通过或来源冻结写成客户端验收。"""
from pathlib import Path
import argparse
import copy,datetime,hashlib,json

ROOT=Path(__file__).resolve().parents[2];HERE=Path(__file__).parent
INVENTORY=HERE/'school_description_audit_20261107.json'
REGRESSION=HERE/'school_description_current_regression_20261116.json'
HISTORICAL_REGRESSION=HERE/'school_description_current_regression_20261108.json'
SUPPLEMENT=HERE/'wanxiang_ranqing_current_regression_20261108.json'
FUSION_REGRESSION=HERE/'zhenwu_fusion_current_regression_20261108.json'
TAIBAI_FUSION_REGRESSION=HERE/'taibai_fusion_current_regression_20261108.json'
SHENWEI_FUSION_REGRESSION=HERE/'shenwei_fusion_current_regression_20261108.json'
GAIBANG_FUSION_REGRESSION=HERE/'gaibang_fusion_current_regression_20261108.json'
TANGMEN_FUSION_REGRESSION=HERE/'tangmen_fusion_current_regression_20261108.json'
WUDU_FUSION_REGRESSION=HERE/'wudu_fusion_current_regression_20261108.json'
SHAOLIN_FUSION_REGRESSION=HERE/'shaolin_fusion_current_regression_20261108.json'
TIANXIANG_FUSION_REGRESSION=HERE/'tianxiang_fusion_current_regression_20261108.json'
SHENDAO_FUSION_REGRESSION=HERE/'shendao_fusion_current_regression_20261108.json'
YIHUA_FUSION_REGRESSION=HERE/'yihua_fusion_current_regression_20261108.json'
CONGLONG_FUSION_REGRESSION=HERE/'conglong_fusion_current_regression_20261108.json'
XUEYI_FUSION_REGRESSION=HERE/'xueyi_fusion_current_regression_20261108.json'
CHANGSHENG_FUSION_REGRESSION=HERE/'changsheng_fusion_current_regression_20261108.json'
WANXIANG_FUSION_REGRESSION=HERE/'wanxiang_fusion_current_regression_20261108.json'
FUSIONS=HERE/'fusion_description_inventory_20261108.json'
REPORTS={
 1:('taibai_description_contract_20261108.json','roots','knack_options','root','result','local_policies','boundaries'),
 2:('shenwei_description_contract_20261108.json','roots','knacks','id','status','local','remaining'),
 3:('gaibang_description_contract_20261108.json','roots','knacks','skill_id','actual','local_rules','remaining'),
 4:('tangmen_current_description_contract.json','roots','knack_options','root','result','local_policies','boundaries'),
 5:('wudu_description_contract_20261108.json','roots','knacks','skill_id','implementation','local','remaining'),
 6:('shaolin_description_contract_20261108.json','roots','knacks','skill_id','actual','local_rules','remaining'),
 7:('tianxiang_current_description_contract.json','roots','knack_options','root','result','local_policies','boundaries'),
 8:('shendao_description_contract_20261108.json','roots','knacks','skill_id','implementation','local','remaining'),
 9:('yihua_description_contract_20261108.json','roots','knacks','skill_id','implementation','local','remaining'),
 10:('conglong_description_contract_20261108.json','roots','knacks','skill_id','actual','local_rules','remaining'),
 11:('xueyi_description_contract_20261108.json','roots','knacks','skill_id','actual','local_rules','remaining'),
 12:('changsheng_current_description_contract.json','roots','knack_options','root','result','local_policies','boundaries'),
 13:('wanxiang_description_contract_20261108.json','roots','knacks','skill_id','implementation','local','remaining'),
}
CURRENT_REPORTS={
 1:('taibai_description_contract_current_20261127.json','roots','knack_options','root','group','result','local_policies','boundaries'),
 2:('shenwei_description_contract_20261127.json','roots','knacks','id','group','status','local','remaining'),
 3:('gaibang_description_contract_20261122.json','roots','knacks','skill_id','group','actual','local_rules','remaining'),
 6:('shaolin_description_contract_20261122.json','roots','knacks','root_skill_id','decorator_group_id','actual','local_rules','remaining'),
 8:('shendao_description_contract_20261122.json','roots','knacks','skill_id','group','implementation','local','remaining'),
}
MATRIX_SOURCES={
 0:('zhenwu_feature_matrix.json','root',('decorator_group',)),
 1:('taibai_feature_matrix.json','root',('group',)),
 2:('shenwei_description_contract_20261127.json','id',('group',)),
 3:('gaibang_description_contract_20261122.json','skill_id',('group',)),
 4:('tangmen_feature_matrix.json','root',('group',)),
 5:('wudu_full_feature_matrix.json','root',('deco_group',)),
 6:('shaolin_full_feature_matrix.json','root_skill_id',('decorator_group_id',)),
 7:('tianxiang_full_feature_matrix.json','root_skill_id',('decorator_group_id',)),
 8:('shendao_description_contract_20261122.json','skill_id',('group',)),
 9:('yihua_feature_matrix.json','root',('group',)),
 10:('conglong_full_feature_matrix.json','root_skill_id',('decorator_group_id',)),
 11:('xueyi_feature_matrix.json','root',('group',)),
 12:('changsheng_feature_matrix.json','root',('group',)),
 13:('wanxiang_full_feature_matrix.json','root_skill_id',('decorator_group_id',)),
}
ZHENWU_KNACKS={
 18112100:'原蓄劲减0.3秒；首击对每个实际命中目标压制，保留原单目标击倒。',
 18112200:'原前向剑气/真实目标聚拢与地形回包、同Store提交；客户端运动表现未验。',
 18112300:'按门派长提示移除固定1.2倍增伤；原物理18112301对18112401施加DF_CASTLENGTH +1000ms，保留四秒五跳，18112302保留500ms蓄劲。人数增伤仅复用明确LOCAL破军档位，零或一个玩家为1倍；移动波实际命中与原字段由对应定向用例覆盖，本轮执行范围另见独立验证报告。',
 18102100:'至少一层阳时增加8%内功攻击。',
 18102200:'至少一层阳时增加8个百分点会心率。',
 18102300:'至少一层阳时增加3%内功防御。基础每层阳仍增加5%外功防御。',
 18105100:'真实命中产生3秒无法格挡，原NPC格挡消费者与到期已验。',
 18105200:'驱影命中真实霸体目标后授权无迹追加；仍受同次目标和驱影生命周期约束。',
 18105300:'真实饮血选择性移除破定、20秒必格挡；敌对玩家控制生产入口仍缺。',
 18114100:'原气血倍率1.15倍。无迹实际付款后2.5秒内普通18103001与原冲盈18104001微明生灭本体射程均增加200cm；冲盈首段450cm、后续650cm，各次输入重查租约，到期后的新输入恢复原距。已付款阶段在受方Store重试期间保留原增距，300cm高度限制及影击射程不变。',
 18114200:'现有目标中心500cm范围结算已验；对已确认非玩家目标按明确LOCAL 2倍气血伤害结算，玩家保持基础伤害、未知目标分类延后。原18114200字段72未恢复倍率，客户端表现待验。',
 18114300:'按长提示保留更远击飞与精英终结，移除短文案衍生的额外15%增伤；NPC与玩家常规伤害保持原倍率1，精英在LOCAL20%门槛沿用原饮血操作及强制会心、不可格挡。精英终结由native_career_drinking_owner.LOCAL_REWARDS[0]=(10,50,False)按明确LOCAL规则结算：实际击杀后恢复施法者最大气血10%、增加50杀意；这不是原服数值，且独立于低血量伤害门槛。test_zhenwu_drinking_finisher_contract.py::ZhenwuDrinkingFinisherContractTests含8项历史专项用例，不表示本轮重跑。另有明确LOCAL 600cm地形确认击退；原服更远击飞距离与客户端实际到达待验。',
 18108100:'追加驱影九段，首段实际命中击倒，第五次发动获得一层阳。',
 18108200:'追加驱影六段逐击对非玩家气血伤害翻倍，玩家及定力按基础结算。',
 18108300:'已按长提示接入前方区域及同步剑气：普通驱影一道、冲盈九道为明确LOCAL段数；两种形态均不叠加普通第五段返阳，仅在同波至少两个不同玩家真实命中提交后获得一层阳。按逐波确认的玩家命中与NPC命中应用明确LOCAL人数增伤，冲盈主击LOCAL击飞2秒。未挂起冲盈时战外阳衰减LOCAL为600秒/层、战斗内60秒/层；冲盈挂起清除衰减计时，消费后重新计时且不补扣挂起时间。历史五项双连接回归保留为旧证据，本轮定向验证见独立结果报告；原服人数档位、冲盈距离倍率及客户端演出/到达待验。',
 18109501:'已验各诀要均可提前成阵。武曲按描述将守中定力恢复速度提升33%；沿明确标注的LOCAL基础每秒10%规则，整数定力池每个实际tick由10增至13，专测已通过。',
 18109601:'蓄力期间对原范围内真实非玩家结算道法首击20%伤害；原18109611水平半径800cm、高度独立300cm，伤害比例仍为LOCAL。',
 18109701:'真实同队同图同实例/层级范围内接收者，每秒在自身Store回10%定力；原18109621水平半径800cm、高度独立300cm，原服回复公式仍待核；离队/断线/提前或自然成阵停止，不补历史tick。',
}

CURRENT_SOURCE_SCOPE={
 'npc_control':'话本NPC已有真实HitControl、受控门禁、保护条件和同Store付费解控；部分时长/位移采用明确LOCAL规则，原服控制回调尚未恢复。',
 'player_combat':'原579可见性、4650/4652离线切磋及受方独立Store与ACK已覆盖真武普通和光的受方伤害；微明逐次输入、驱影接续余段及命中和未命中分支已有专项。受方状态重报、原期限重试、固定源点与等待期间视图发布各有验证。全门派玩家技能、控制、轻功、多目标人数和资源转移尚未完整覆盖。',
 'shared_npc':'龙首山10906/504306谢晋首片已接唯一队长NPC权威、双人原入口/Store/socket与原AI承伤；五条仇恨已有实际选敌受击测试，提交中退休等最终边界仍在收尾。LOCAL掉落归唯一队长个人journal，不扩称全职业共享战斗或全话本完成。',
}
REMAINING_CORRECTIONS={
 2:{0:'背水1.2、贯甲七杀再施展5、猛虎七杀LOCAL5已有共享谢晋实际施放、仇恨选敌与真实受伤验证；范围限龙首山10906/504306首领1，其他共享NPC及最终事务边界仍待验证。',
    2:'控制免疫租约及延期已接真实HitControl/Store与付费解控；原服压制/浮空/破定清除仍无完整原始状态来源覆盖。'},
 5:{1:'话本NPC已有LOCAL入伤控制、保护条件和付费解控生产路径；真人受方HP已有真武和光切磋首片，但五毒玩家技能、控制及资源转移尚未接入，玩家条款不能称端到端完成。'},
 6:{1:'NPC已有LOCAL控制副作用及付费解控；原服控制回调和敌对玩家入站生产者仍缺，现有消费者不能代替原服/PvP验收。'},
 10:{1:'NPC已有LOCAL控制副作用及免控/解控路径；原服回调和敌对玩家入口仍缺，多人玩家霸体/七杀队伍PvP伤害尚未端到端验证。'},
 11:{1:'NPC已有LOCAL控制副作用生产路径；原服控制回调、NPC轻功及敌对玩家施法/轻功仍缺，封轻功、多人条款和重伤刷新不能冒称全部端到端完成。'},
}
SKILL_BOUNDARY_CORRECTIONS={
 (1,16112001):{0:'燕回七杀LOCAL减半已有共享谢晋真实普攻竞争、原燕回施放、NPC原15F选敌及另一成员实际承伤验证；其他多人NPC和最终事务边界未由本首片覆盖。'},
 (12,11150901):{0:'饮琼露七杀LOCAL减半已有共享谢晋真实普攻竞争、原饮琼露施放、NPC原15F选敌及另一成员实际承伤验证；其他多人NPC和最终事务边界未由本首片覆盖。'},
 (12,11151601):{0:'原连续伤害子行未捕获，LOCAL四次原栖梧系数、前方500cm半圆；凤灵控制提升按授权补为末段命中后LOCAL击飞1秒，保留武曲破定压制和既有更长控制。原服增强类型/量与客户端表现未恢复。'},
}
OPEN_EVIDENCE_CORRECTIONS={
 (1,'燕回七杀仇恨'):'共享谢晋首片已由真实燕回施放修改唯一NPC仇恨，随后原NPC攻击目标与实际承伤者切换；范围和剩余事务验证见shared_xiejin_implementation_20261116.md，不扩称所有多人NPC完成。',
 (12,'饮琼露七杀仇恨'):'共享谢晋首片已由真实饮琼露施放修改唯一NPC仇恨，随后原NPC攻击目标与实际承伤者切换；范围和剩余事务验证见shared_xiejin_implementation_20261116.md，不扩称所有多人NPC完成。',
 (12,'凤灵织绮云基础控制增强'):'按授权补为末段实际命中后LOCAL击飞1秒；未命中/免疫不安装，原武曲破定压制及更长控制保留。8项生产Entry专项通过，期间公共phase bridge变化如实单列；见changsheng_high_control_regression.json。原服类型/量和客户端表现仍未恢复。',
}
CURRENT_FUSION_REMAINING=[
 '28个融合变体的21/7统计仅说明已接离线路径；移花七杀、雪衣两种和万象两种仍为部分进展，所有门派保留玩家/客户端未验边界。',
 '真武普通和光的离线切磋受方伤害与ACK、微明逐次输入与驱影接续余段已有专项；各融合变体仍保留各自玩家与客户端边界。',
 '话本NPC已接LOCAL HitControl与保护/付费解控；共享谢晋首片仇恨消费者已落地且仍在最终事务验证。原服控制回调、部分负面状态原始来源及其他多人NPC技能仍未恢复。',
 '自身及多队友镜像普通范围、雪衣妹妹指令/共击/自主未满与翼杀、丐帮满技劈山及唐门四暗器首段形神合追加已有结算验证；暴雨独立后五段与普通星雨手动镜像续段已有专项通过，风花/控鹤移交等独立暗器接续仍在补齐，不扩称全部组合完成。',
 '原技能动作、低空施放、原AI、碰撞和客户端物理到达未验收；明确LOCAL规则不冒充原服恢复。',
]

# 历史ID与当前覆盖关系按证据分类；替代测试不计作旧用例重跑。
TEST_REPLACEMENTS={
 'static.skill_semantics.test_gaibang_drunk_source_boundary.DrunkSourceBoundaryTests.test_real_self_drink_and_spray_do_not_fake_target_drunk_for_nusao_burn':dict(
  status='contract_superseded',current_tests=[
   'static.skill_semantics.test_gaibang_drunk_source_boundary.DrunkSourceBoundaryTests.test_self_drink_and_jianghu_first_input_do_not_mark_enemy',
   'static.skill_semantics.test_gaibang_drunk_source_boundary.DrunkSourceBoundaryTests.test_real_spray_then_nusao_hits_without_creating_periodic_source'],
  reason='按描述补齐LOCAL真实喷酒目标醉酒来源；分开验证自身饮酒不伪造目标醉酒，以及真实喷酒后怒扫直接命中且不产生灼烧。新行为替代旧缺口预期，不称旧用例等价重跑。'),
 'static.skill_semantics.test_conglong_mechanics.ConglongTests.test_hualong_armor_and_taotie_multiplayer_armor_need_real_player_count':dict(
  status='contract_superseded',current_tests=[
   'static.skill_semantics.test_conglong_mechanics.ConglongTests.test_hualong_requires_actual_schedule_armor_and_taotie_real_player_count',
   'static.skill_semantics.test_conglong_fusion_contract.ConglongFusionTests.test_paid_pojun_armor_entire_live_sequence_then_finish_or_other_cast'],
  reason='描述所需霸体由已付款的真实施放序列提供；裸incoming不得立即授予霸体，实际序列租约由独立测试覆盖。按新契约分拆，不称旧用例等价重跑。'),
 'static.dungeons.test_dungeon_runtime.RuntimeTests.test_before_leave_alive_is_no_write_no_packets_and_keeps_movement':dict(
  status='equivalent_replacement',current_tests=[
   'static.dungeons.test_dungeon_runtime.RuntimeTests.test_before_leave_alive_preserves_wall_until_committed_transfer'],
  current_test='static.dungeons.test_dungeon_runtime.RuntimeTests.test_before_leave_alive_preserves_wall_until_committed_transfer',
  reason='话本退出准备阶段不写盘、不重置移动且保留地图墙；成功提交后的transfer_scene才移除墙，失败退出不能提前清墙。'),
 'static.dungeons.test_dungeon_runtime.RuntimeTests.test_phase_sixty_thirty_events_unlock_and_action_intervals':dict(
  status='unverified',current_tests=[
   'static.dungeons.test_dungeon_runtime.RuntimeTests.test_document_single_phase_does_not_accelerate_at_old_generic_thresholds',
   'static.dungeons.test_dungeon_runtime.RuntimeTests.test_phase_action_candidate_sets_progressively_unlock_original_skills'],
  current_test='static.dungeons.test_dungeon_runtime.RuntimeTests.test_document_single_phase_does_not_accelerate_at_old_generic_thresholds',
  reason='历史报告仅保留ID，未找到旧断言源码；当前测试验证现行话本文档的单阶段血线不加速和技能解锁。无法比较旧断言，历史等价关系保持未核实。'),
 "static.skill_semantics.test_career_counter_motion_production.CounterMotionProductionTests.test_new_actual_player_cast_revokes_pending_backstep_without_old_damage":dict(
  status="unverified",current_tests=[],
  reason="已定位历史测试体，但尚未逐项核实旧后撤撤销、伤害和当前断言的覆盖关系；保留未核实缺口，不按名称推断等价。"),
 "static.skill_semantics.test_career_description_selection.DescriptionSelectionTests.test_guixuan_pojun_fifth_tick_and_twenty_percent_damage_once":dict(
  status="unverified",current_tests=["static.skill_semantics.test_career_description_selection.DescriptionSelectionTests.test_guixuan_pojun_same_npc_in_each_moving_wave_commits_five_hits_once","static.skill_semantics.test_zhenwu_mechanics.ZhenwuMechanicsTests.test_guixuan_pojun_damage_uses_only_authorized_local_player_tiers","static.skill_semantics.test_zhenwu_mechanics.ZhenwuMechanicsTests.test_guixuan_pojun_preserves_physical_charge_and_extended_duration"],
  reason="当前契约移除固定1.2倍，保留物理+1000ms形成四秒五跳，人数增伤仅用明确LOCAL档位。对应当前测试分别检查移动波真实命中、人数档位和物理字段；旧测试体尚未逐项比较，历史等价关系仍未核实，不计旧用例重跑。"),
 "static.skill_semantics.test_wudu_mechanics.WuduTests.test_boss_or_player_extra_recovery_is_only_an_explicit_tracking_owner_policy_gap":dict(
  status="unverified",current_tests=[],
  reason="旧ID记录的是额外恢复尚缺owner的历史预期；尚未核实旧测试体与当前恢复路径的全部断言，保持未核实而非视作已补齐。"),
 "static.skill_semantics.test_zhenwu_array_counter.ArrayCounterTests.test_without_suppression_or_outside_array_no_immediate_area_counter":dict(
  status="contract_superseded",current_tests=["static.skill_semantics.test_zhenwu_array_counter.ArrayCounterTests.test_inside_array_controls_nearby_even_without_existing_suppression","static.skill_semantics.test_zhenwu_array_counter.ArrayCounterTests.test_outside_array_does_not_counter_or_clear_existing_suppression"],
  reason="旧断言要求未受压制时阵内也不能反击；当前按描述分拆为阵内可控制附近敌人、阵外拒绝且不清自身压制。契约改变，不计旧断言等价覆盖。"),
 "static.skill_semantics.test_zhenwu_fusion_contract.FusionContractTests.test_another_cast_ends_field_in_same_transaction":dict(
  status="contract_superseded",current_tests=["static.skill_semantics.test_zhenwu_fusion_contract.FusionContractTests.test_shouzhong_opener_is_blocked_without_ending_field"],
  reason="旧断言允许维护期守中结束领域；当前恢复原SkillOut禁用，拒绝时状态、资源与文件不变，领域结束后才可施放。不是等价替代。"),
 "static.skill_semantics.test_zhenwu_heguang_contract.HeguangContractTests.test_actual_misses_cancel_same_target_bonus_but_five_launches_still_award_yang":dict(
  status="contract_superseded",current_tests=["static.skill_semantics.test_zhenwu_heguang_contract.HeguangContractTests.test_actual_first_miss_keeps_yang_at_fifth_launch_without_late_knockdown","static.skill_semantics.test_zhenwu_heguang_contract.HeguangContractTests.test_fifth_launch_awards_yang_except_ordinary_pojun_single_wave"],
  reason="旧同目标全命中奖励已按长提示更正；基础、武曲和七杀按第五次发动获阳，破军普通及冲盈均排除该奖励，仅同波多个玩家真实命中返阳；首击未中不补发击倒。"),
 "static.skill_semantics.test_zhenwu_heguang_contract.HeguangContractTests.test_actual_random_split_targets_never_qualify_for_same_target_knacks":dict(
  status="contract_superseded",current_tests=["static.skill_semantics.test_zhenwu_heguang_contract.HeguangContractTests.test_public_qisha_applies_double_hp_to_each_randomly_selected_npc"],
  reason="旧测试以同目标全命中作为额外定力门槛；当前七杀按长提示对每次实际随机选中的非玩家目标结算双倍气血伤害，不再沿用该定力奖励。"),
 "static.skill_semantics.test_zhenwu_heguang_contract.HeguangContractTests.test_qisha_sixth_hit_doubles_actual_dingli_without_extra_hp_and_clamps_at_zero":dict(
  status="contract_superseded",current_tests=["static.skill_semantics.test_zhenwu_heguang_contract.HeguangContractTests.test_qisha_doubles_every_npc_shadow_hp_quote_without_changing_dingli"],
  reason="旧第六击增加六次总定力的规则与长提示冲突；当前逐段对照气血伤害两倍、定力不变并核对实际池变化。"),
 "static.skill_semantics.test_zhenwu_heguang_contract.HeguangContractTests.test_qisha_sixth_store_failure_rolls_back_and_retry_applies_bonus_once":dict(
  status="contract_superseded",current_tests=["static.skill_semantics.test_zhenwu_heguang_contract.HeguangContractTests.test_qisha_sixth_store_failure_retries_only_its_real_damage_quote"],
  reason="保留第六段Store失败时NPC、RNG、状态、资源和文件回滚及重放不重复断言；旧额外定力已取消，重试仅结算当前气血伤害，属于契约更正。"),
 "static.skill_semantics.test_zhenwu_heguang_contract.HeguangContractTests.test_real_five_six_nine_launches_award_once_at_five_and_wuqu_is_faster":dict(
  status="contract_superseded",current_tests=["static.skill_semantics.test_zhenwu_heguang_contract.HeguangContractTests.test_fifth_launch_awards_yang_except_ordinary_pojun_single_wave"],
  reason="旧武曲五段且加速、普通破军九段按门派长提示更正为武曲九段且保留基础0.8秒、普通破军一道；第五次发动获阳只用于基础、武曲和七杀，破军普通及冲盈均不叠加此奖励。"),
 "static.skill_semantics.test_zhenwu_heguang_contract.HeguangContractTests.test_wuqu_all_five_hits_same_target_knock_down_only_at_five":dict(
  status="contract_superseded",current_tests=["static.skill_semantics.test_zhenwu_heguang_contract.HeguangContractTests.test_wuqu_first_slash_knocks_down_then_finishes_nine"],
  reason="旧第五击全命中才击倒按长提示更正；当前首击击倒并完成九次真实追加，旧断言不计等价覆盖。"),
 "static.skill_semantics.test_zhenwu_longzhu_contract.LongzhuContractTests.test_only_heguang_shadow_restores_parent_longzhu_dingli":dict(
  status="unverified",current_tests=["static.skill_semantics.test_zhenwu_longzhu_contract.LongzhuContractTests.test_drivers_do_not_inherit_or_refresh_parent_longzhu_effects","static.skill_semantics.test_zhenwu_longzhu_contract.LongzhuContractTests.test_heguang_each_real_empowered_wave_restores_five_and_normal_hit_clamps"],
  reason="现存历史快照及部署备份未找到该旧测试体；当前分别检查和光追加恢复定力与本体逐波恢复。原冲盈微明NPC影击另由真实命中提交刷新自身9个百分点命中率、持续2秒，不归入手动驱影不继承租约的旧断言。不能仅凭旧ID判定完整等价，保留未核实。"),
 "static.skill_semantics.test_zhenwu_mechanics.ZhenwuMechanicsTests.test_array_pojun_only_restores_real_alive_inside_team_members":dict(
  status="partially_covered",current_tests=["static.skill_semantics.test_career_team_effects.TeamEffectTests.test_shouzhong_pojun_restores_dingli_across_raid_subteams","static.skill_semantics.test_career_team_effects.TeamEffectTests.test_shouzhong_pojun_uses_original_geometry_with_caster_outside","static.skill_semantics.test_career_team_effects.TeamEffectTests.test_pojun_tick_uses_actual_recipient_pool_once_and_no_reentry_double","static.skill_semantics.test_career_team_effects.TeamEffectTests.test_failed_tick_store_keeps_dingli_and_receipt_then_retry_once"],
  reason="当前覆盖真实团队接收者Store、800cm及独立300cm高度、单次tick和失败重试；旧合成roster的非队友排除、400cm边界及owner比较交换action未逐项等价保留，不能计完整替代。"),
 "static.skill_semantics.test_zhenwu_mechanics.ZhenwuMechanicsTests.test_array_qisha_disables_dingli_and_requests_explicit_local_circle":dict(
  status="contract_superseded",current_tests=["static.skill_semantics.test_zhenwu_mechanics.ZhenwuMechanicsTests.test_array_qisha_disables_dingli_and_requests_original_damage_range"],
  reason="半径由旧LOCAL400cm更正为原技能800cm；仍验证道法根系数乘0.2、定力伤害为零及同一守中cast归属，几何契约已变化。"),
 "static.skill_semantics.test_zhenwu_mechanics.ZhenwuMechanicsTests.test_driver_defers_to_existing_shadow_and_only_real_fifth_heguang_hit_gains_one_yang":dict(
  status="contract_superseded",current_tests=["static.skill_semantics.test_zhenwu_mechanics.ZhenwuMechanicsTests.test_heguang_shadow_imparts_dingli_and_leaves_yang_to_launch_owner","static.skill_semantics.test_zhenwu_heguang_contract.HeguangContractTests.test_fifth_launch_awards_yang_except_ordinary_pojun_single_wave"],
  reason="旧第五个命中事件授阳改由真实发动owner处理基础、武曲和七杀；破军普通及冲盈排除普通第五段奖励，仅同波多个玩家真实命中提交返阳。和光逐击恢复5定力保持独立。"),
 "static.skill_semantics.test_zhenwu_mechanics.ZhenwuMechanicsTests.test_heguang_current_three_knack_forms_have_distinct_owned_chain_effects":dict(
  status="contract_superseded",current_tests=["static.skill_semantics.test_zhenwu_mechanics.ZhenwuMechanicsTests.test_heguang_wuqu_nine_and_qisha_bonus_only_on_npc_shadows"],
  reason="旧武曲/七杀/破军5/6/9段及额外定力规则已更正；当前验证9/6/普通1段、冲盈破军九段，以及七杀仅对确认NPC气血伤害乘2。"),
 "static.skill_semantics.test_zhenwu_passive_contract.ZhenwuPassiveContractTests.test_zhixiang_qisha_adds_five_percentage_points_to_actual_critical_chance":dict(
  status="contract_superseded",current_tests=["static.skill_semantics.test_zhenwu_passive_contract.ZhenwuPassiveContractTests.test_zhixiang_qisha_adds_eight_percentage_points_from_one_yang"],
  reason="门派长提示为至少一层阳时增加8个百分点会心率；替代旧5%断言，并验证零阳不生效、多层不重复叠加。"),
 "static.skill_semantics.test_zhenwu_support_effect_contract.SupportEffectContractTests.test_actual_pojun_drinking_recovers_broken_dingli_and_blocks_for_twenty_seconds":dict(
  status="contract_superseded",current_tests=["static.skill_semantics.test_zhenwu_support_effect_contract.SupportEffectContractTests.test_actual_pojun_drinking_keeps_empty_pool_and_blocks_for_twenty_seconds","static.skill_semantics.test_zhenwu_drinking_finisher_contract.ZhenwuDrinkingFinisherContractTests.test_pojun_drinking_clears_actual_npc_break_without_granting_dingli"],
  reason="旧测试把空定力池加至1点当作解除破定；当前区分空池与真实破定凭证，饮血只清真实破定不赠定力，并保留20秒必格挡边界验证。"),
 "static.skill_semantics.test_zhenwu_target_presentation.TargetPresentationTests.test_heguang_without_target_uses_cast_heading_and_original_range":dict(
  status="contract_superseded",current_tests=["static.skill_semantics.test_zhenwu_target_presentation.TargetPresentationTests.test_heguang_without_target_does_not_commit_normal_cast"],
  reason="旧普通和光允许无目标按朝向投射；当前普通施放要求真实目标，无目标无cast、pending或写盘。破军区域分支不充作普通和光旧行为等价证据。"),
 "static.skill_semantics.test_zhenwu_target_presentation.TargetPresentationTests.test_wuqu_five_fast_slashes_after_separate_approach_then_knockdown":dict(
  status="contract_superseded",current_tests=["static.skill_semantics.test_zhenwu_target_presentation.TargetPresentationTests.test_heguang_driver_counts_use_original_approach_and_first_knockdown"],
  reason="保留原独立接近及逐段真实包验证；旧武曲五段/0.4秒/末击击倒更正为九段/0.8秒/首击击倒，普通破军为一道同步剑气。"),
 "static.skill_semantics.test_zhenwu_wuji_contract.WujiContractTests.test_pojun_above_threshold_has_only_fifteen_percent_damage_bonus":dict(
  status="contract_superseded",current_tests=["static.skill_semantics.test_zhenwu_wuji_contract.WujiContractTests.test_pojun_above_finisher_threshold_keeps_original_damage"],
  reason="旧1.15倍率来自短文案，与当前长提示的更远击飞和终结精英契约不符；当前门槛以上保留原倍率1、不强制会心、不选饮血门槛及空操作。倍率断言已改变，不计等价替代或旧用例重跑。"),
 "static.skill_semantics.test_zhenwu_wuji_contract.WujiContractTests.test_pojun_above_threshold_uses_unmodified_original_damage":dict(
  status="unverified",current_tests=["static.skill_semantics.test_zhenwu_wuji_contract.WujiContractTests.test_pojun_above_finisher_threshold_keeps_original_damage"],
  reason="现存历史快照及部署备份未找到该旧测试体；当前按长提示保留门槛以上原伤害倍率1，不能仅凭旧名称判断全部断言等价，历史关系保持未核实。"),
 "static.skill_semantics.test_zhenwu_wuji_contract.WujiContractTests.test_pojun_damage_is_fifteen_percent_above_finisher_threshold":dict(
  status="contract_superseded",current_tests=["static.skill_semantics.test_zhenwu_wuji_contract.WujiContractTests.test_pojun_above_finisher_threshold_keeps_original_damage"],
  reason="按门派长提示取消短文案衍生的额外15%增伤；当前保留原倍率1，旧测试ID只作历史记录，不代表重跑。"),
 "static.skill_semantics.player_wuji_20261117.test_boundaries.WujiBoundaries.test_pojun_player_damage_bonus_is_independent_of_elite_finisher_gate":dict(
  status="contract_superseded",current_tests=["static.skill_semantics.player_wuji_20261117.test_boundaries.WujiBoundaries.test_pojun_player_keeps_original_damage_at_elite_finisher_gate"],
  reason="玩家在精英终结血量门槛处保留原倍率1且不触发精英饮血，移除旧额外15%倍率；契约更正不计旧用例等价重跑。"),
 "static.skill_semantics.player_wuji_20261117.test_boundaries.WujiBoundaries.test_pojun_player_damage_bonus_applies_above_finisher_threshold":dict(
  status="contract_superseded",current_tests=["static.skill_semantics.player_wuji_20261117.test_boundaries.WujiBoundaries.test_pojun_player_keeps_original_damage_above_finisher_threshold"],
  reason="玩家在精英终结血量门槛以上保留原倍率1且不触发精英饮血，移除旧额外15%倍率；契约更正不计旧用例等价重跑。"),
 "static.skill_semantics.test_zhenwu_wuji_contract.WujiContractTests.test_pojun_exact_twenty_percent_is_double_and_critical_despite_block":dict(
  status="contract_superseded",current_tests=["static.skill_semantics.test_zhenwu_wuji_contract.WujiContractTests.test_pojun_elite_at_local_twenty_percent_gate_keeps_finisher_damage","static.skill_semantics.test_zhenwu_wuji_contract.WujiContractTests.test_pojun_public_normal_npc_uses_original_damage_below_threshold"],
  reason="旧断言未区分目标种类；当前精英在明确LOCAL20%门槛保留原强制会心、不可格挡及TotalDamage Mul 1操作，无额外15%增伤，普通NPC不触发精英终结契约。"),
 "static.skill_semantics.test_zhenwu_wuji_contract.WujiContractTests.test_pojun_public_entry_uses_current_drinking":dict(
  status="contract_superseded",current_tests=["static.skill_semantics.test_zhenwu_wuji_contract.WujiContractTests.test_pojun_public_normal_npc_uses_original_damage_below_threshold"],
  reason="同一public普通NPC低血量fixture旧要求强制会心；按终结精英描述更正为普通目标无饮血强制会心或饮血操作。"),
 "static.skill_semantics.test_zhenwu_wuji_contract.WujiContractTests.test_wuqu_increases_actual_dingli_damage_by_twenty_five_percent":dict(
  status="contract_superseded",current_tests=["static.skill_semantics.test_zhenwu_wuji_contract.WujiContractTests.test_wuqu_restores_original_hp_scalars_and_no_direct_dingli_multiplier","static.skill_semantics.test_zhenwu_wuji_contract.WujiContractTests.test_wuqu_extends_paid_weiming_reach_by_two_metres_for_two_point_five_seconds"],
  reason="旧定力乘1.25、气血不变按门派长提示及原字段更正为气血乘1.15、无额外定力倍率。付款后普通18103001及冲盈18104001微明本体射程增加200cm持续2.5秒；原冲盈增距由独立WujiRangeRowsTests和WujiRangeOriginalEntryTests覆盖，不扩称旧用例重跑。"),
}


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def historical_test_evidence(old,current_ids):
 replacement=TEST_REPLACEMENTS.get(old)
 if replacement is None:
  return dict(status='unverified',current_tests=[],
   reason='旧测试ID未在当前唯一测试集中执行，且没有经过源码核实的替代映射。',old_test_rerun=False)
 current_tests=replacement.get('current_tests',[replacement.get('current_test')])
 current_tests=[test for test in current_tests if test]
 present=[test for test in current_tests if test in current_ids]
 if len(present)!=len(current_tests):
  return dict(status='unverified',current_tests=present,
   reason='记录的当前证据未全部出现在本次实际唯一测试集中；'+replacement['reason'],old_test_rerun=False)
 return dict(replacement,status=replacement['status'],current_tests=present,old_test_rerun=False)

def source_mismatches(sources,root=ROOT):
 return [dict(path=relative,expected_sha256=expected,actual_sha256=sha(root/relative))
  for relative,expected in sources.items()if sha(root/relative)!=expected]
def require_current_sources(sources,root=ROOT,excluded=()):
 excluded={Path(path).resolve()for path in excluded}
 changed=[item['path']for item in source_mismatches(sources,root)
  if (root/item['path']).resolve()not in excluded]
 if changed:raise ValueError('已验证整合/补充回归后源码已改变: '+repr(changed))
def release_source_status(release,root=ROOT):
 mismatches=source_mismatches(release['sources'],root)
 return dict(current=not mismatches,mismatched_sources=mismatches)
def matrix_index(matrix,root_key,knack_keys):
 roots={row[root_key]:row for row in matrix.get('roots',[])}
 knack_rows=matrix.get('forms',matrix.get('knack_forms',matrix.get('knack_options',matrix.get('knacks',[]))))
 knacks={next(row[key]for key in knack_keys if key in row):row for row in knack_rows}
 if len(roots)!=len(matrix.get('roots',[]))or len(knacks)!=len(knack_rows):
  raise ValueError('当前矩阵技能ID重复或缺少映射键')
 return roots,knacks
def matrix_evidence(row):
 keys=('root','root_skill_id','group','knack_id','deco_group','decorator_group','decorator_group_id',
  'name','original_description','detailed','description_original','martial_tooltip',
  'production_result','actual','implementation','actual_runtime_status','status','feature','features',
  'behavior_test','production_tests','test','remaining','remaining_boundaries','boundary',
  'live_validated','owner_materialization_required')
 return {key:copy.deepcopy(row[key])for key in keys if key in row}
def reference(path):return dict(path=path.relative_to(ROOT).as_posix(),sha256=sha(path))


def build(regression_path=REGRESSION,taibai_contract=None):
 regression_path=Path(regression_path).resolve()
 regression=json.loads(regression_path.read_bytes())
 if regression.get('external_inputs_stable') is not True:
  raise ValueError('当前整合回归未验证外部输入稳定（要求 external_inputs_stable=true）')
 if not all(regression[k]for k in('successful','source_stable','selection_reports_stable','real_character_unchanged'))or regression['skipped']or regression['failures']or regression['errors']:
  raise ValueError('不能发布未通过或不稳定的当前整合回归')
 run_date=datetime.datetime.fromisoformat(regression['started_at']).date().isoformat()
 run_stamp=run_date.replace('-','')
 inventory_path=HERE/f'school_description_audit_{run_stamp}.json'
 summary_path=HERE/f'school_description_current_summary_{run_stamp}.json'
 progress_snapshot=HERE/f'school_description_progress_current_{run_stamp}.md'
 existing=[p.name for p in(inventory_path,summary_path,progress_snapshot)if p.exists()]
 if existing:raise ValueError('保留已存在的日期快照，不覆盖: '+repr(existing))
 supplement=json.loads(SUPPLEMENT.read_bytes())
 if not all(supplement[k]for k in('successful','source_stable','real_character_unchanged'))or supplement['skipped']:
  raise ValueError('染青补充回归未通过或不稳定')
 fusion_regression=json.loads(FUSION_REGRESSION.read_bytes())
 if not all(fusion_regression[k]for k in('successful','source_stable','real_character_unchanged'))or fusion_regression['skipped']:
  raise ValueError('真武融合补充回归未通过或不稳定')
 taibai_fusion=json.loads(TAIBAI_FUSION_REGRESSION.read_bytes())
 if not all(taibai_fusion[k]for k in('successful','source_stable','real_character_unchanged'))or taibai_fusion['skipped']:
  raise ValueError('太白融合补充回归未通过或不稳定')
 shenwei_fusion=json.loads(SHENWEI_FUSION_REGRESSION.read_bytes())
 if not all(shenwei_fusion[k]for k in('successful','source_stable','real_character_unchanged'))or shenwei_fusion['skipped']:
  raise ValueError('神威融合补充回归未通过或不稳定')
 gaibang_fusion=json.loads(GAIBANG_FUSION_REGRESSION.read_bytes())
 if not all(gaibang_fusion[k]for k in('successful','source_stable','real_character_unchanged'))or gaibang_fusion['skipped']:
  raise ValueError('丐帮融合补充回归未通过或不稳定')
 tangmen_fusion=json.loads(TANGMEN_FUSION_REGRESSION.read_bytes())
 if not all(tangmen_fusion[k]for k in('successful','source_stable','real_character_unchanged'))or tangmen_fusion['skipped']:
  raise ValueError('唐门融合补充回归未通过或不稳定')
 wudu_fusion=json.loads(WUDU_FUSION_REGRESSION.read_bytes())
 if not all(wudu_fusion[k]for k in('successful','source_stable','real_character_unchanged'))or wudu_fusion['skipped']:
  raise ValueError('五毒融合补充回归未通过或不稳定')
 shaolin_fusion=json.loads(SHAOLIN_FUSION_REGRESSION.read_bytes())
 if not all(shaolin_fusion[k]for k in('successful','source_stable','real_character_unchanged'))or shaolin_fusion['skipped']:
  raise ValueError('少林融合补充回归未通过或不稳定')
 tianxiang_fusion=json.loads(TIANXIANG_FUSION_REGRESSION.read_bytes())
 if not all(tianxiang_fusion[k]for k in('successful','source_stable','real_character_unchanged'))or tianxiang_fusion['skipped']:
  raise ValueError('天香融合补充回归未通过或不稳定')
 shendao_fusion=json.loads(SHENDAO_FUSION_REGRESSION.read_bytes())
 if not all(shendao_fusion[k]for k in('successful','source_stable','real_character_unchanged'))or shendao_fusion['skipped']:
  raise ValueError('神刀融合补充回归未通过或不稳定')
 yihua_fusion=json.loads(YIHUA_FUSION_REGRESSION.read_bytes())
 if not all(yihua_fusion[k]for k in('successful','source_stable','real_character_unchanged'))or yihua_fusion['skipped']:
  raise ValueError('移花融合补充回归未通过或不稳定')
 conglong_fusion=json.loads(CONGLONG_FUSION_REGRESSION.read_bytes())
 if not all(conglong_fusion[k]for k in('successful','source_stable','real_character_unchanged'))or conglong_fusion['skipped']:
  raise ValueError('从龙融合补充回归未通过或不稳定')
 xueyi_fusion=json.loads(XUEYI_FUSION_REGRESSION.read_bytes())
 if not all(xueyi_fusion[k]for k in('successful','source_stable','real_character_unchanged'))or xueyi_fusion['skipped']:
  raise ValueError('雪衣融合补充回归未通过或不稳定')
 changsheng_fusion=json.loads(CHANGSHENG_FUSION_REGRESSION.read_bytes())
 if not all(changsheng_fusion[k]for k in('successful','source_stable','real_character_unchanged'))or changsheng_fusion['skipped']:
  raise ValueError('长生融合补充回归未通过或不稳定')
 wanxiang_fusion=json.loads(WANXIANG_FUSION_REGRESSION.read_bytes())
 if not all(wanxiang_fusion[k]for k in('successful','source_stable','real_character_unchanged'))or wanxiang_fusion['skipped']:
  raise ValueError('万象融合补充回归未通过或不稳定')
 session_path=HERE/'shenwei_dingli_session_current_regression_20261108.json'
 session_regression=json.loads(session_path.read_bytes())
 if not all(session_regression[k]for k in('successful','source_stable','real_character_unchanged'))or session_regression['skipped']:
  raise ValueError('神威定力登录与属性同步补充回归未通过')
 team_image_path=HERE/'yihua_team_image_current_regression_20261108.json'
 team_image_regression=json.loads(team_image_path.read_bytes())
 if not all(team_image_regression[k]for k in('successful','source_stable','real_character_unchanged'))or team_image_regression['skipped']:
  raise ValueError('移花队友镜像交付共享回归未通过')
 team_damage_path=HERE/'yihua_team_damage_current_regression_20261108.json'
 team_damage_regression=json.loads(team_damage_path.read_bytes())
 if not all(team_damage_regression[k]for k in('successful','source_stable','real_character_unchanged'))or team_damage_regression['skipped']:
  raise ValueError('移花队友镜像主伤害事务共享回归未通过')
 prior_ref=team_damage_regression['prior_affected_regression'];prior_path=ROOT/prior_ref['path']
 if sha(prior_path)!=prior_ref['sha256']:raise ValueError('前868项回归证据已改变')
 prior_damage=json.loads(prior_path.read_bytes())
 mixed_ref=team_damage_regression['prior_mixed_area_regression'];mixed_path=ROOT/mixed_ref['path']
 if sha(mixed_path)!=mixed_ref['sha256']:raise ValueError('前552项混合范围证据已变化')
 mixed_regression=json.loads(mixed_path.read_bytes())
 if not all(mixed_regression[k]for k in('successful','source_stable','real_character_unchanged'))or mixed_regression['skipped']:
  raise ValueError('前552项混合范围共享回归不成功')
 if(prior_damage['failures']or len(prior_damage['errors'])!=1 or prior_damage['errors'][0]['test']!=prior_ref['failed_test']
  or prior_ref['failed_test']not in set(team_damage_regression['test_ids'])|set(mixed_regression['test_ids'])or not prior_damage['source_stable']
  or not prior_damage['real_character_unchanged']or prior_damage['skipped']):raise ValueError('旧失败项未被最终成功回归覆盖')
 current_ids=set(regression['test_ids'])
 if len(current_ids)!=regression['tests']:raise ValueError('当前测试清单与实际执行数量不一致')
 history={}
 def cover_history(path):
  key=path.relative_to(ROOT).as_posix()
  if key in history:return
  report=json.loads(path.read_bytes())
  historical_ids=set(report['test_ids']);missing=historical_ids-current_ids;replaced={}
  for old in sorted(missing):
   replaced[old]=historical_test_evidence(old,current_ids)
  history[key]=dict(reference(path),role='historical',tests=report['tests'],
   directly_rerun_test_ids=len(historical_ids&current_ids),replaced_contract_tests=replaced,
   historical_test_count=len(historical_ids),historical_missing_test_ids=sorted(missing),
   historical_open_test_ids=sorted(old for old,row in replaced.items()
    if row['status'] in ('partially_covered','unverified')),
   historical_status_counts={status:sum(row['status']==status for row in replaced.values())
    for status in('equivalent_replacement','contract_superseded','partially_covered','unverified')},
   successful=report['successful'],remaining=report.get('remaining',[]))
  for name in('prior_full_regression','prior_affected_regression','prior_mixed_area_regression'):
   if name not in report:continue
   prior=report[name];prior_path=ROOT/prior['path']
   if sha(prior_path)!=prior['sha256']:raise ValueError('历史回归引用已改变: '+prior['path'])
   cover_history(prior_path)
  if 'historical_full_regression'in report:cover_history(ROOT/report['historical_full_regression'])
 for path in(HISTORICAL_REGRESSION,SUPPLEMENT,FUSION_REGRESSION,TAIBAI_FUSION_REGRESSION,
  SHENWEI_FUSION_REGRESSION,GAIBANG_FUSION_REGRESSION,TANGMEN_FUSION_REGRESSION,WUDU_FUSION_REGRESSION,
  SHAOLIN_FUSION_REGRESSION,TIANXIANG_FUSION_REGRESSION,SHENDAO_FUSION_REGRESSION,YIHUA_FUSION_REGRESSION,
  CONGLONG_FUSION_REGRESSION,XUEYI_FUSION_REGRESSION,CHANGSHENG_FUSION_REGRESSION,WANXIANG_FUSION_REGRESSION,
  session_path,team_image_path,team_damage_path):cover_history(path)
 changed_inputs=[path for path,digest in regression['selection_reports'].items()if sha(ROOT/path)!=digest]
 if changed_inputs:raise ValueError('当前回归选择依据已改变: '+repr(changed_inputs))
 # 旧报告只保留执行历史；当前实现必须匹配这次实际完整执行的来源指纹。
 verified=copy.deepcopy(regression['source_after'])
 policy_path='static/skill_semantics/description_local_policy_current.json'
 if policy_path not in verified:raise ValueError('当前整合回归未记录LOCAL规则来源指纹')
 # 本生成器只写审计产物；自身修复不能要求旧测试提前记录未来指纹。
 # 所有运行时代码仍须逐项符合实际通过的回归指纹。
 require_current_sources(verified,ROOT,excluded=(Path(__file__),))
 freeze=ROOT/'static/learning/skills_release_freeze.json';release=json.loads(freeze.read_bytes())
 release_status=release_source_status(release)
 data=json.loads(INVENTORY.read_bytes())
 fusions=json.loads(FUSIONS.read_bytes())
 if fusions['count']!=28 or not fusions['real_character_unchanged']:raise ValueError('文心融合扩展清单不完整')
 for path,digest in fusions['source_sha256'].items():
  immutable=path in('static/learning/fusion_catalog.json','static/learning/WenxinSpellMergeTable_rows.json',
   'static/skills/description_lua_audit.json')
  expected=digest if immutable else verified[path]
  if sha(ROOT/path)!=expected:raise ValueError('融合原文/映射或已验证实现来源改变: '+path)
 sources={};historical_contracts={};matrix_sources={};count_roots=count_knacks=0
 for cid,(matrix_name,root_key,knack_keys) in MATRIX_SOURCES.items():
  matrix_path=HERE/matrix_name;matrix=json.loads(matrix_path.read_bytes())
  matrix_sources[str(cid)]=reference(matrix_path)
  matrix_roots,matrix_knacks=matrix_index(matrix,root_key,knack_keys)
  career=next(item for item in data['careers']if item['career']==cid)
  expected_roots={row['skill_id']for row in career['roots']}
  expected_knacks={row['group']for row in career['knacks']}
  if set(matrix_roots)!=expected_roots or set(matrix_knacks)!=expected_knacks:
   raise ValueError('当前矩阵与门派技能ID清单不一致: '+str(cid))
  for row in career['roots']:
   row['current_matrix_evidence']=dict(source=matrix_sources[str(cid)],record=matrix_evidence(matrix_roots[row['skill_id']]))
  for row in career['knacks']:
   record=matrix_knacks[row['group']]
   row['current_matrix_evidence']=dict(source=matrix_sources[str(cid)],record=matrix_evidence(record))
   if cid==0:
    row['current_implementation']=('当前矩阵状态：'+str(record.get('implementation',record.get('actual_runtime_status','未分级')))+
     '；当前描述与逐项边界见对应矩阵记录。')
 for career in data['careers']:
  cid=career['career'];career['audit_state']='audited_with_open_boundaries'
  if cid==0:
   for row in career['roots']:
    row['historical_verified']=copy.deepcopy(row['verified'])
    row['current_implementation']='当前逐项实现、实际入口证据及未验边界见 current_matrix_evidence.record.features。'
   career['remaining']=['话本NPC已有真实HitControl、受控门禁和同Store付费解控；部分控制时长/位移采用LOCAL规则，原服控制回调尚未恢复。',CURRENT_SOURCE_SCOPE['player_combat']+' 内伤反转租约夹具不等于PvP。','客户端画面、空中施放与物理到达尚未验收。']
  else:
   filename,root_rows,knack_rows,root_key,result_key,rules_key,bounds_key=REPORTS[cid]
   knack_key='group'
   if cid in CURRENT_REPORTS:
    legacy=HERE/filename
    historical_contracts[str(cid)]=reference(legacy)
    filename,root_rows,knack_rows,root_key,knack_key,result_key,rules_key,bounds_key=CURRENT_REPORTS[cid]
   path=Path(taibai_contract).resolve()if cid==1 and taibai_contract is not None else HERE/filename
   report=json.loads(path.read_bytes());sources[str(cid)]=reference(path)
   for dest_key,source_rows,key in(('roots',root_rows,root_key),('knacks',knack_rows,knack_key)):
    mapped={r[key]:r for r in report[source_rows]};dest_id='skill_id'if dest_key=='roots'else'group'
    if set(mapped)!={r[dest_id]for r in career[dest_key]}:raise ValueError('门派逐条ID不一致: '+str(cid)+' '+dest_key)
    for row in career[dest_key]:
     record=mapped[row[dest_id]]
     row['current_implementation']=record[result_key]
     row['current_audit_record']={k:copy.deepcopy(v)for k,v in record.items()if k!='audit_state'}
     row['current_audit_source']=reference(path)
     corrections=SKILL_BOUNDARY_CORRECTIONS.get((cid,row[dest_id]),{})if dest_key=='roots'else{}
     if corrections:
      row['historical_boundaries']=copy.deepcopy(row['current_audit_record']['boundaries'])
      for index,current in corrections.items():row['current_audit_record']['boundaries'][index]=current
   career['local_rules']=report[rules_key]
   historical_bounds=json.loads(legacy.read_bytes())[bounds_key]if cid in CURRENT_REPORTS else report[bounds_key]
   career['historical_remaining']=copy.deepcopy(historical_bounds)
   career['remaining']=copy.deepcopy(report[bounds_key])
   if cid not in CURRENT_REPORTS:
    for index,current in REMAINING_CORRECTIONS.get(cid,{}).items():career['remaining'][index]=current
   if cid==3:
    counter_report=HERE/'gaibang_player_counter_area_validation_20261123.json'
    career['counter_area_validation']=reference(counter_report)
    career['remaining'].append('离线真人破军格反已验证三名合格目标成功受控后触发LOCAL疾跑、入站Store失败重试和防重放；客户端动作与原服范围和时长待核。')
   career['remaining_by_skill']={str(row['skill_id']if kind=='roots'else row['group']):row['current_audit_record']['boundaries']
    for kind in('roots','knacks')for row in career[kind]if row['current_audit_record'].get('boundaries')}
   if cid==2:
    career['remaining_by_skill'].update({str(r['group']):r['remaining']for r in report['knacks']if r['remaining']})
   if 'open_evidence'in report:
    career['historical_open_evidence']=copy.deepcopy(report['open_evidence'])
    career['open_evidence']=copy.deepcopy(report['open_evidence'])
    for evidence in career['open_evidence']:
     current=OPEN_EVIDENCE_CORRECTIONS.get((cid,evidence['effect']))
     if current:evidence['finding']=current
    career['evidence_files']=list(dict.fromkeys([*career.get('evidence_files',()),path.relative_to(ROOT).as_posix(),*([legacy.relative_to(ROOT).as_posix()]if cid in CURRENT_REPORTS else [])]))
  career['current_source_scope']=copy.deepcopy(CURRENT_SOURCE_SCOPE)
  for row in(*career['roots'],*career['knacks']):row['audit_state']='audited_with_open_boundaries'
  modules=regression['career_modules'][str(cid)]
  selected=[t for t in regression['test_ids']if any(t.startswith(m+'.')for m in modules)]
  career['current_validation']=dict(report=reference(regression_path),tests_in_shared_current_run=len(selected),
   actual_test_ids=selected,source_stable_at_execution=True,client_validated=False,
   meaning='本门派所引用模块已纳入统一去重回归；各门派共享测试不可相加，也不证明缺失的实际生产来源。')
  count_roots+=len(career['roots']);count_knacks+=len(career['knacks'])
 if(count_roots,count_knacks)!=(208,252):raise ValueError('全门派原始清单数量不一致')
 data['status_definition']['audited_with_open_boundaries']='本轮原文和实现已逐条审计；明确LOCAL规则与尚未闭合的生产/客户端项目均保留，不表示所有技能已完整验收。'
 data.update(last_updated=datetime.datetime.now().astimezone().isoformat(),goal_complete=False,client_validated=False,
  yihua_team_damage_regression=reference(team_damage_path),
  yihua_team_image_regression=reference(team_image_path),
  shenwei_dingli_session_regression=reference(session_path),
  current_regression=reference(regression_path),supplemental_regression=reference(SUPPLEMENT),current_contracts=sources,
  fusion_regression=reference(FUSION_REGRESSION),
  taibai_fusion_regression=reference(TAIBAI_FUSION_REGRESSION),
  shenwei_fusion_regression=reference(SHENWEI_FUSION_REGRESSION),
  gaibang_fusion_regression=reference(GAIBANG_FUSION_REGRESSION),
  tangmen_fusion_regression=reference(TANGMEN_FUSION_REGRESSION),
  wudu_fusion_regression=reference(WUDU_FUSION_REGRESSION),
  shaolin_fusion_regression=reference(SHAOLIN_FUSION_REGRESSION),
  tianxiang_fusion_regression=reference(TIANXIANG_FUSION_REGRESSION),
  shendao_fusion_regression=reference(SHENDAO_FUSION_REGRESSION),
  yihua_fusion_regression=reference(YIHUA_FUSION_REGRESSION),
  conglong_fusion_regression=reference(CONGLONG_FUSION_REGRESSION),
  xueyi_fusion_regression=reference(XUEYI_FUSION_REGRESSION),
  changsheng_fusion_regression=reference(CHANGSHENG_FUSION_REGRESSION),
  wanxiang_fusion_regression=reference(WANXIANG_FUSION_REGRESSION),
  fusion_variants=dict(count=28,status='21_offline_variants_repaired_with_open_boundaries_7_pending',inventory=reference(FUSIONS),
   audited_variants=sorted(fusion_regression['audited_variants']+taibai_fusion['audited_variants']+shenwei_fusion['audited_variants']+gaibang_fusion['audited_variants']+tangmen_fusion['audited_variants']+wudu_fusion['audited_variants']+shaolin_fusion['audited_variants']+tianxiang_fusion['audited_variants']+shendao_fusion['audited_variants']+conglong_fusion['audited_variants']+changsheng_fusion['audited_variants']),
   partial_variants=yihua_fusion['partial_variants']+xueyi_fusion['partial_variants']+changsheng_fusion['partial_variants']+wanxiang_fusion['partial_variants'],
   remaining=copy.deepcopy(CURRENT_FUSION_REMAINING),historical_remaining_location='historical_regressions[*].remaining'),
  current_source_scope=copy.deepcopy(CURRENT_SOURCE_SCOPE),current_matrices=matrix_sources,historical_regressions=history,
  historical_results_policy=f'旧2573项基线、各门派融合、共享回归及失败记录均保留为历史证据；逐一核对{run_stamp}实际整合回归中的原测试ID，已替换契约单独记录原ID、新ID和原因，不称旧用例重新执行；当前源码仅采用本次回归指纹。',historical_contracts=historical_contracts)
 inventory_path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 summary=dict(schema='all-school-description-current-audit-v1',created_at=data['last_updated'],generator=reference(Path(__file__)),
  yihua_team_damage_regression=reference(team_damage_path),yihua_team_damage_tests=team_damage_regression['tests'],
  yihua_team_damage_prior_regression=team_damage_regression.get('prior_affected_regression'),
  yihua_team_damage_prior_mixed_regression=team_damage_regression['prior_mixed_area_regression'],
  yihua_team_image_regression=reference(team_image_path),yihua_team_image_tests=team_image_regression['tests'],
  shenwei_dingli_session_regression=reference(session_path),shenwei_dingli_session_tests=session_regression['tests'],
  counts=data['counts'],inventory=reference(inventory_path),historical_inventory=reference(INVENTORY),contracts=sources,historical_contracts=historical_contracts,regression=reference(regression_path),
  unique_tests=regression['tests'],seconds=regression['seconds'],successful=True,source_stable=True,
  supplemental_regression=reference(SUPPLEMENT),supplemental_tests=supplement['tests'],
  fusion_regression=reference(FUSION_REGRESSION),fusion_regression_tests=fusion_regression['tests'],
  taibai_fusion_regression=reference(TAIBAI_FUSION_REGRESSION),taibai_fusion_regression_tests=taibai_fusion['tests'],
  shenwei_fusion_regression=reference(SHENWEI_FUSION_REGRESSION),shenwei_fusion_regression_tests=shenwei_fusion['tests'],
  gaibang_fusion_regression=reference(GAIBANG_FUSION_REGRESSION),gaibang_fusion_regression_tests=gaibang_fusion['tests'],
  tangmen_fusion_regression=reference(TANGMEN_FUSION_REGRESSION),tangmen_fusion_regression_tests=tangmen_fusion['tests'],
  wudu_fusion_regression=reference(WUDU_FUSION_REGRESSION),wudu_fusion_regression_tests=wudu_fusion['tests'],
  wudu_fusion_prior_full_regression=wudu_fusion.get('prior_full_regression'),
  shaolin_fusion_regression=reference(SHAOLIN_FUSION_REGRESSION),shaolin_fusion_regression_tests=shaolin_fusion['tests'],
  shaolin_fusion_prior_full_regression=shaolin_fusion.get('prior_full_regression'),
  tianxiang_fusion_regression=reference(TIANXIANG_FUSION_REGRESSION),tianxiang_fusion_regression_tests=tianxiang_fusion['tests'],
  tianxiang_fusion_prior_full_regression=tianxiang_fusion.get('prior_full_regression'),
  shendao_fusion_regression=reference(SHENDAO_FUSION_REGRESSION),shendao_fusion_regression_tests=shendao_fusion['tests'],
  shendao_fusion_prior_full_regression=shendao_fusion.get('prior_full_regression'),
  yihua_fusion_regression=reference(YIHUA_FUSION_REGRESSION),yihua_fusion_regression_tests=yihua_fusion['tests'],
  conglong_fusion_regression=reference(CONGLONG_FUSION_REGRESSION),conglong_fusion_regression_tests=conglong_fusion['tests'],
  xueyi_fusion_regression=reference(XUEYI_FUSION_REGRESSION),xueyi_fusion_regression_tests=xueyi_fusion['tests'],
  changsheng_fusion_regression=reference(CHANGSHENG_FUSION_REGRESSION),changsheng_fusion_regression_tests=changsheng_fusion['tests'],
  changsheng_fusion_prior_full_regression=changsheng_fusion.get('prior_full_regression'),
  wanxiang_fusion_regression=reference(WANXIANG_FUSION_REGRESSION),wanxiang_fusion_regression_tests=wanxiang_fusion['tests'],
  fusion_variants=data['fusion_variants'],publication_policy_verification=reference(wire_path),
  current_source_scope=copy.deepcopy(CURRENT_SOURCE_SCOPE),historical_regressions=history,
  regression_scope=f'{run_date}单次14门派基础、融合和当前新增测试的去重整合；所引用历史测试ID逐一核对，契约替代显式列明实际新用例。仅证明这些实际受测路径，不表示全部技能条款已完成。',
  real_character_unchanged=True,client_validated=False,goal_complete=False,
  remaining={str(c['career']):dict(name=c['name'],items=c['remaining'],current_source_scope=c['current_source_scope'],
   skill_items=c.get('remaining_by_skill',{}),open_evidence=c.get('open_evidence',{}))for c in data['careers']})
 path=summary_path
 summary['release_freeze']=reference(freeze)
 summary['release_current']=release_status['current']
 summary['release_mismatched_sources']=release_status['mismatched_sources']
 summary['release_compiled_modules']=release['compiled']
 path.write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 progress=ROOT/'SCHOOL_SKILL_AUDIT_CURRENT.md'
 lines=[f'# 门派武功描述审计（{run_date}）','',
  '14门派、208个基础技能、252条诀要均有逐项审计记录；另有28个文心交融变体。整体任务仍在进行，不能称全部技能效果已经完成。','',
  f'当前统一回归：{regression["tests"]}项不同测试全部通过，用时{regression["seconds"]}秒，运行期间源码、选择依据及外部输入稳定，真实角色存档未改变。当前源码以这次实际回归的指纹为准。',
  f'已保留{len(history)}份历史报告的直接重跑ID；其中累计{sum(len(row["historical_missing_test_ids"]) for row in history.values())}条未直接重跑记录、{len({test for row in history.values() for test in row["historical_missing_test_ids"]})}个不同旧测试ID。等价替代、契约修正、部分覆盖和未核实关系逐项标明；部分及未核实项不计为完整覆盖或旧测试再次通过。',
  (f'发布冻结与当前来源匹配，冻结清单记载{release["compiled"]}个Python模块完成冷导入/编译检查。'if release_status['current']else
   f'旧发布冻结与当前来源不匹配，共{len(release_status["mismatched_sources"])}条来源失配；本报告依据本次稳定离线回归生成，release_current=false，不构成当前发布验收。失配路径见本报告JSON的release_mismatched_sources。')+
   '未以离线测试或发送回执代替客户端按键、画面和物理到达验收。','',
  '当前真武修复包括驱影段数与命中条件、冲盈连段、动愈成阵/伤害/队友回定、离渊队友保护、内伤反转、饮血和珑铸实际属性。道生一剑真实终结精英时，独立于低血饮血门槛恢复气血和杀意并刷新调息；缺失原服奖励数值采用LOCAL最大气血10%、杀意50。',
  CURRENT_SOURCE_SCOPE['npc_control']+CURRENT_SOURCE_SCOPE['player_combat'],
  CURRENT_SOURCE_SCOPE['shared_npc'],
  '各门派已实现的离线路径涵盖连招与手动输入、条件伤害/定力、资源与调息、真实范围与地形、引导中断/到期、队友治疗/护盾和Store失败回滚。雪衣按本安装姐妹/光影版本审计，错误旧文案和原始物理文本均保留。',
  '缺失原服数值按用户授权使用明确标注的LOCAL规则。技能按下后延迟的新增目标仍须依据请求、调度和发包测量独立验收；不能仅凭本次功能回归宣称延迟已改善。','',
  '| 门派 | 基础技能 | 诀要 | 当前逐项证据 |','| --- | ---: | ---: | --- |']
 for c in data['careers']:
  evidence=sources[str(c['career'])]['path'].split('/')[-1]if c['career']else inventory_path.name
  lines.append(f'| {c["name"]} | {len(c["roots"])} | {len(c["knacks"])} | `static/skill_semantics/{evidence}` |')
 lines+=['','尚未闭合的实质项目：',
  '- 真实敌对玩家伤害、控制、轻功、多目标人数与资源转移；已有玩家可见性和快照不等于这些战斗路径完成。',
  '- 原服NPC控制回调、部分负面状态原始来源和共享谢晋范围外的多人NPC路径。已有真实仇恨选敌、LOCAL话本控制与解控的证据按实际范围保留。',
  '- 28个融合变体中，19种已接NPC结算、天香2种已接真实队伍离线结算；其余7种仍待逐效果闭合，其中移花七杀、雪衣两种和万象两种为部分进展。21/7统计不代表所有条款已验收。',
  '- 独立召唤物、引导和附加攻击的完整覆盖；各门派具体剩余条款保留在汇总JSON，历史来源说明应结合本轮修复记录阅读。',
  '- 长生控制的原服语义、移花内力种类、万象染青等级等未恢复来源。',
  '- 客户端动画、低空施放、碰撞、实际物理到达和按键响应延迟。','',
  f'当前完整记录：`{inventory_path.relative_to(ROOT).as_posix()}`。',
  f'当前整合回归：`{regression_path.relative_to(ROOT).as_posix()}`及同名`.log`。',
  f'当前逐门派剩余项目与来源索引：`{path.relative_to(ROOT).as_posix()}`。',
  '历史报告索引：当前JSON的`historical_regressions`，包含旧2573项基线、染青、十四门派融合、神威定力登录、移花镜像及其旧失败记录。',
  '融合原文清单：`static/skill_semantics/fusion_description_inventory_20261108.json`。',
  '明确离线规则：`static/skill_semantics/description_local_policy_current.json`。',
  '发布来源：`static/learning/skills_release_freeze.json`。','']
 progress_snapshot.write_text('\n'.join(lines),encoding='utf8')
 progress.write_text('\n'.join(lines),encoding='utf8')
 print(json.dumps(dict(roots=count_roots,knacks=count_knacks,unique_tests=regression['tests'],goal_complete=False),ensure_ascii=False))
 return summary


if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--regression',type=Path,default=REGRESSION,
  help='已通过的当前整合回归JSON；省略时使用原固定报告')
 parser.add_argument('--taibai-contract',type=Path,help='Separate current Taibai contract; preserve the frozen selector input')
 args=parser.parse_args()
 build(args.regression,args.taibai_contract)
