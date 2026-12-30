"""Read-only deferred career source closure;never starts or selects a role.

The unified freezer invokes this before collecting sys.modules. Naming
families cover source-specific helpers otherwise imported only at real hits.
This inventories code/evidence;it is not gameplay or release approval.
"""
from pathlib import Path
import importlib

ROOT=Path(__file__).resolve().parent
FAMILIES=('native_career_*.py','native_*_mechanics.py','native_wanxiang_*.py',
 'native_player_combat_*.py','native_longshou_party*.py',
 'native_xueyi_*.py','native_*_missing_source.py','native_taibai_return*.py',
 'native_zhenwu_guixuan*.py','native_gaibang_fusion.py','native_tangmen_fusion.py','native_wudu_fusion.py','native_shaolin_fusion.py','native_tianxiang_fusion.py','native_tianxiang_follow_motion.py','native_shendao_fusion.py','native_yihua_fusion.py','native_conglong_fusion.py','native_changsheng_fusion*.py')
EXPLICIT=('native_shenwei_fusion','native_taibai_fusion','native_zhenwu_fusion','native_zhenwu_driver_visuals','native_zhenwu_visual_resources','native_zhenwu_array_damage','native_zhenwu_weiming_coattack','native_player_combat_weiming_shadow','native_raid_team','native_raid_team_protocol','native_raid_actor_protocol','fashion_youyu_peers','native_player_pk_regions','native_buff_protocol','native_gaibang_jianghu','native_gaibang_zuiyin','native_changsheng_primary_balance',
  'career_session','native_family_npc_combat','native_resource_tick_receipt','native_social','native_family','native_purchase_store','native_identity_contracts','native_identity_treasure','native_identity_assassination',
 'native_skill_target_point','native_roll_ground','identity_ui_compat_hooks','native_wudu_parasite_owner',
 'native_shaolin_array_owner','native_changsheng_five_source','native_changsheng_shadow_owner','native_changsheng_shadow_chain','native_yihua_dayin_owner',
 'native_yihua_wuyun_charge','native_yihua_return_owner','native_shenwei_description_source','native_shenwei_team_source',
 'native_wudu_description_source','native_wudu_baohun_incoming','native_wudu_blood_area','native_bianfu_local_bridge',
 'native_tangmen_followups','native_tangmen_owned_image','native_tangmen_dark_image','native_shaolin_description_source','native_shaolin_team_source',
 'native_shendao_description_source','native_shendao_team_source','native_shendao_fenghuo_owner',
 'native_conglong_description_source','native_conglong_team_source','native_yihua_description_source','native_yihua_team_source',
 'native_tianxiang_current_source','native_tianxiang_team_source','native_tianxiang_layer_owner',
 'native_zhenwu_target_visuals','native_changsheng_current_source','native_taibai_current_source','native_taibai_yanhui',
 'native_dungeon_reference','native_dungeon_units','native_dungeon_longshou','native_dungeon_tornado','native_dungeon_hazard','native_dungeon_control','native_dungeon_xinniang','native_dungeon_mechanics','native_dungeon_cangwu','native_dungeon_portal','dungeon_rule_descriptions','native_dungeon_duyunsong','native_dungeon_failure','native_dungeon_mafangling','native_dungeon_murongying','native_dungeon_xiaosiwu','native_dungeon_jiangshan','native_dungeon_speed','native_dungeon_bailuzhou','native_dungeon_healing','native_dungeon_tangqingrong','native_dungeon_xiaodaoren','native_dungeon_gongsunjian','native_dungeon_yaoshi','native_dungeon_yaoshi_lifesteal','native_dungeon_shilouyun','native_dungeon_hewang','native_dungeon_jumorenou','native_dungeon_baixiaosheng','native_dungeon_qinmo','native_dungeon_lanfengyue','native_dungeon_anuan','native_dungeon_hanyingying','native_dungeon_luxiaojia','native_dungeon_chunyumodi','native_dungeon_yeer','native_dungeon_puppet_xiaosiwu','native_dungeon_mingyuexin','native_dungeon_yekai','native_dungeon_liyutang','native_dungeon_donghai_input','native_dungeon_incoming_source','native_dungeon_yezhiqiu','native_dungeon_quwuyi','native_dungeon_tangqingfeng','native_dungeon_guibuyang','native_dungeon_guibuyin','native_dungeon_conglonghuang','native_dungeon_shenguhong','native_dungeon_situyin','native_dungeon_tangxuanling','native_dungeon_tangxuanling_motion','native_dungeon_jiuchi','native_dungeon_jiuchi_combat','native_dungeon_jiuchi_motion','native_dungeon_shichenzhou','native_dungeon_jiaowang','native_dungeon_jiaowang_combat','native_dungeon_jiaowang_player_control','native_dungeon_jiaowang_motion','native_dungeon_combat','native_dungeon_conglongyu','native_dungeon_conglongyu_combat','native_dungeon_sisters','native_dungeon_sisters_combat','native_dungeon_heloumingyue','native_dungeon_heloumingyue_combat','native_dungeon_heloumingyue_source')
# 本批阿筑动作及其实际引用的延迟依赖。
EXPLICIT+=(
 'achievement_events',
 'achievement_progress',
 'child_fashion',
 'fitting_lottery_shop',
 'native_action_boundary',
 'native_action_observation',
 'native_azhu_actions',
 'native_azhu_npc_step',
 'native_azhu_paid_cast',
 'native_azhu_scheduler',
 'native_azhu_shared_admission',
 'native_azhu_shared_damage',
 'native_azhu_team_history',
 'native_children_background_action',
 'native_cultivation_expiry_action',
 'native_cultivation_expiry_profile',
 'native_dungeon_azhu',
 'native_dungeon_azhu_combat',
 'native_dungeon_azhu_exit',
 'native_dungeon_azhu_gold',
 'native_dungeon_azhu_portal',
 'native_dungeon_azhu_state',
 'native_dungeon_azhu_window',
 'native_entry_action_phase',
 'native_entry_bianfu_action',
 'native_entry_channel_cleanup',
 'native_entry_dedicated_action',
 'native_entry_driver_action',
 'native_entry_expiry_action',
 'native_entry_feique_action',
 'native_entry_fenghuo_action',
 'native_entry_gaibang_action',
 'native_entry_image_action',
 'native_entry_retry_action',
 'native_entry_self_motion_action',
 'native_entry_sequence_action',
 'native_entry_summon_action',
 'native_entry_target_action',
 'native_entry_town_action',
 'native_entry_umbrella_action',
 'native_entry_xueyi_command_action',
 'native_fashion_expiry_action',
 'native_fashion_mount',
 'native_head_print',
 'native_inventory_action',
 'native_mall_action',
 'native_normal_event_bridge',
 'native_sister_scheduler',
 'native_recovery_medicine_action',
 'native_skill_facts_action',
 'native_skills_pending_action',
 'native_tangmen_boundary',
 'native_tangmen_scheduler',
 'native_target_motion_action',
 'native_travel_action',
 'npc_position_history',
)
DATA=('static/dungeons/reference_mechanics/catalog.json','static/dungeons/reference_mechanics/auxiliaries.json','static/dungeons/reference_mechanics/xinniang.json',
 'static/dungeons/reference_mechanics/chenfeng.json',
 'static/dungeons/reference_mechanics/duyunsong.json',
 'static/dungeons/reference_mechanics/mafangling.json',
 'static/dungeons/reference_mechanics/murongying.json',
 'static/dungeons/reference_mechanics/xiaosiwu.json',
 'static/dungeons/reference_mechanics/jiangshan.json',
 'static/dungeons/reference_mechanics/bailuzhou.json',
 'static/dungeons/reference_mechanics/tangqingrong.json',
 'static/dungeons/reference_mechanics/xiaodaoren.json',
 'static/dungeons/reference_mechanics/gongsunjian.json',
 'static/dungeons/reference_mechanics/yaoshi.json',
 'static/dungeons/reference_mechanics/shilouyun.json',
 'static/dungeons/reference_mechanics/hewang.json',
 'static/dungeons/reference_mechanics/jumorenou.json',
 'static/dungeons/reference_mechanics/baixiaosheng.json',
 'static/dungeons/reference_mechanics/qinmo.json',
 'static/dungeons/reference_mechanics/lanfengyue.json',
 'static/dungeons/reference_mechanics/anuan.json',
 'static/dungeons/reference_mechanics/hanyingying.json',
 'static/dungeons/reference_mechanics/luxiaojia.json',
 'static/dungeons/reference_mechanics/chunyumodi.json',
 'static/dungeons/reference_mechanics/yeer.json',
 'static/dungeons/reference_mechanics/puppet_xiaosiwu.json',
 'static/dungeons/reference_mechanics/mingyuexin.json',
 'static/dungeons/reference_mechanics/yekai.json',
 'static/dungeons/reference_mechanics/liyutang.json',
 'static/dungeons/reference_mechanics/yezhiqiu.json',
 'static/dungeons/reference_mechanics/quwuyi.json',
 'static/dungeons/reference_mechanics/tangqingfeng.json',
 'static/dungeons/reference_mechanics/guibuyang.json',
 'static/dungeons/reference_mechanics/guibuyin.json',
 'static/dungeons/reference_mechanics/conglonghuang.json',
 'static/dungeons/reference_mechanics/shenguhong.json',
 'static/dungeons/reference_mechanics/situyin.json',
 'static/dungeons/reference_mechanics/tangxuanling.json',
 'static/dungeons/reference_mechanics/jiuchi.json',
 'static/dungeons/reference_mechanics/shichenzhou.json',
 'static/dungeons/reference_mechanics/jiaowang.json',
 'static/dungeons/reference_mechanics/conglongyu.json',
 'static/dungeons/reference_mechanics/sisters.json',
 'static/dungeons/reference_mechanics/heloumingyue.json',
 'static/dungeons/reference_mechanics/azhu.json',
 'static/skills/a352e2b7a20141829ac91cfd3a3407e3_driver_resources_164755.jsonl',
 'static/careers/66c2dd3a51a647f380f1c5746368e820_zhenwu_visual_resources_20261107_135524_082933.jsonl',
 'native_lua_source_processors.js','identity_ui_compat_hooks.js',
 'static/skill_semantics/description_override_evidence.json',
 'static/skill_semantics/conglong_xuan_qisha_original.json',
 'static/skill_semantics/original_knack_text_contracts.json',
 'static/skill_semantics/description_local_policy_current.json',
 'static/skill_semantics/player_pk_maincity_regions_20261119.json',
 'static/knack/support_Common_169412251.bin',
 'static/feature_resources/runtime_20261029_082307/skills.json',
 'static/world_mobs/targeting_resources.json',
 'static/careers/all_motion_candidate_plan.json',
 'static/careers/career_skill_profiles.json','static/careers/career_runtime_profiles.json',
 'static/careers/QSPuppetConfig_1.xml','static/skills/description_lua_audit.json',
 'static/identity/identity_ui_compat_audit.json',
 'static/skill_semantics/original_manual_groups_evidence.json',
 'static/skill_semantics/yihua_wuyun_charge_owner_contract.json',
 'static/skill_semantics/yihua_wuyun_production_execution.json',
 'static/skill_semantics/neixi_resource_evidence.json',
 'static/skill_semantics/neixi_restore_handoff.json',
 'static/skill_semantics/yihua_dayin_owner_contract.json',
 'static/skill_semantics/image_subject_rebind_contract.json',
 'static/skill_semantics/yihua_dayin_production_execution.json',
 'static/skill_semantics/changsheng_shadow_runtime_evidence.json',
 'static/skill_semantics/native_debuff_flag_contract.json',
 'static/skill_semantics/shendao_flaw_user_rule.json',
 'static/skill_semantics/bianfu_dynamic_request_native_evidence.json',
 'static/skill_semantics/changsheng_shadow_original_sources/npc_2301.original.xml',
 'static/skill_semantics/changsheng_shadow_original_sources/npc_2302.original.xml',
 'static/skill_semantics/changsheng_shadow_original_sources/npc_2303.original.xml',
 'static/skill_semantics/changsheng_shadow_original_sources/avatar_170040042.original.xml',
 'static/skill_semantics/changsheng_shadow_original_sources/avatar_170040043.original.xml',
 'static/skill_semantics/changsheng_shadow_original_sources/avatar_170040044.original.xml')


# 雷藏公共机制、共享受方及真实received/退场/领取依赖。
EXPLICIT+=(
 'native_dungeon_leizang',
 'native_dungeon_leizang_final',
 'native_leizang_shared',
 'native_leizang_shared_final',
 'native_dungeon_leizang_offline_attacks',
 'native_leizang_offline_shared',
 'native_leizang_seals',
 'native_leizang_seals_shared',
 'native_leizang_stacks',
 'native_leizang_stacks_read',
 'native_leizang_stacks_shared',
 'native_leizang_stacks_state',
)
DATA+=(
 'static/dungeons/reference_mechanics/build_leizang.py',
 'static/dungeons/reference_mechanics/leizang.json',
 'static/dungeons/reference_mechanics/leizang_sources.json',
 'items_candidate.manifest.json',
 'static/companions/companion_combat_sources_20261123.json',
 'static/mall/fashion_resources/fashion_candy_original_actions.json',
 'static/mall/fashion_resources/fashion_dance_mat_original_actions.json',
 'static/mall/fashion_resources/fashion_drum_original_actions.json',
 'static/mall/fashion_resources/fashion_moon_bow_original_actions.json',
 'static/mall/fashion_resources/fashion_moon_pavilion_original.json',
 'static/mall/fashion_resources/fashion_moon_sphere_original_actions.json',
 'static/mall/fashion_resources/fashion_multi_duet_original.json',
 'static/mall/fashion_resources/fashion_multi_solo_original.json',
 'static/mall/fashion_resources/fashion_picnic_original_actions.json',
 'static/mall/fashion_resources/fashion_small_ensemble_original.json',
 'static/mall/fashion_resources/fashion_star_sphere_original_actions.json',
 'static/mall/fashion_resources/fashion_swing_original.json',
 'static/mall/fashion_resources/fashion_zengyou_original.json',
 'static/mall/fashion_resources/teeterboard_competitive_original.json',
 'static/mall/fashion_resources/teeterboard_leisure_original.json',
 'static/mall/sumeru_dresser_interaction_original_20261120.json',
 'static/skill_semantics/xueyi_sister_ai_1167602657.xml',
 'static/skill_semantics/xueyi_sister_original_config.xml',
 'static/skill_semantics/xueyi_sister_original_row.xml',
)

# 郝厨子本人投食、饥饿与狂暴资料。
EXPLICIT+=('native_dungeon_haochuzi',)
EXPLICIT+=('native_haochuzi_shared',)
DATA+=('static/dungeons/haochuzi.json',)
DATA+=('static/dungeons/shenwumen_bamen.json',)

EXPLICIT+=('native_dungeon_miaotianwang','native_miaotianwang_shared')
EXPLICIT+=('native_shenwumen_bamen_party',)
DATA+=('static/dungeons/shenwumen_miaotianwang.json',)

def closure_paths():
 paths={p.resolve()for pattern in FAMILIES for p in ROOT.glob(pattern)}
 paths.update(ROOT/(name+'.py')for name in EXPLICIT)
 for path in sorted(paths):
  if not path.is_relative_to(ROOT)or path.parent!=ROOT or not path.is_file():raise ValueError('Career closure must be a retained local module')
  module=importlib.import_module(path.stem)
  if Path(module.__file__).resolve()!=path:raise ValueError('Career closure imported a different module')
 from native_career_enhancements import resources,source_check
 from native_zhenwu_visual_resources import CAPTURE,resources as visual_resources
 visual_resources();paths.add(ROOT/CAPTURE);paths.add(ROOT/'native_zhenwu_visual_resources.py')
 from native_zhenwu_shouzhong_swords import SOURCE as sword_source, _rows as sword_rows
 sword_rows();paths.add(ROOT/sword_source);paths.add(ROOT/'native_zhenwu_shouzhong_swords.py')
 from native_player_pk_regions import maincity_regions
 maincity_regions()
 source_check()
 paths.update((ROOT/p).resolve()for p in resources()['sources'])
 from native_career_description_overrides import _evidence
 evidence=_evidence();paths.update((ROOT/r['path']).resolve()for r in evidence['source_files'])
 from native_career_knack_text import rows
 paths.update((ROOT/r['render_source']['path']).resolve()for r in rows())
 paths.update(ROOT/p for p in DATA)
 from native_career_description_wire import PUBLICATION_ENABLED
 if PUBLICATION_ENABLED:
  from native_career_wire_replacements import contract,CONTRACT
  publication=contract() # A stale/missing actual execution blocks freezing.
  paths.add(CONTRACT)
  paths.update((ROOT/p).resolve()for p in publication['source_sha256'])
 if any(not p.is_relative_to(ROOT)or not p.is_file()for p in paths):raise ValueError('Missing or foreign retained career evidence')
 return tuple(sorted(p.relative_to(ROOT).as_posix()for p in paths))

# 多人阿筑的本人历史与机关来源。
EXPLICIT += ('native_azhu_party_gold', 'native_azhu_party_hazards', 'native_azhu_party_history', 'native_azhu_party_receiver', 'native_azhu_party_service', 'native_azhu_party_timeline', 'native_azhu_party_yanwu')

# 仙鹤村前置流程、营地截止及原资料。
EXPLICIT += ('native_dungeon_xianhe', 'native_xianhe_preparation')
DATA += ('static/dungeons/juezhi_xianhe.json', 'static/dungeons/juezhi_xianhe_preparation.json')

# 绝智傀儡首层同场生命周期及文档规则。
EXPLICIT += ('native_dungeon_juezhi', 'native_dungeon_juezhi_combat','native_dungeon_juezhi_combo','native_juezhi_event_read')
DATA += ('static/dungeons/juezhi_puppets.json','static/dungeons/juezhi_combo.json')

# 挑战绝智十三箭，调度与来源补值逐项标LOCAL。
EXPLICIT += ('native_dungeon_juezhi_arrows',)
DATA += ('static/dungeons/juezhi_arrows.json',)

# 天龙扑月原地形路径与停止恢复。
EXPLICIT += ('native_dungeon_juezhi_dash',)

# 薛无眉三阶段机制及来源资料。
EXPLICIT += ('native_dungeon_xuewumei', 'native_xuewumei_p2', 'native_xuewumei_p3')
DATA += ('static/dungeons/juezhi_xuewumei_p1.json', 'static/dungeons/juezhi_xuewumei_p2.json', 'static/dungeons/juezhi_xuewumei_p3.json')

# 薛无眉保护能量与LOCAL法阵来源资料。
EXPLICIT += ('native_xuewumei_protection',)
DATA += ('static/dungeons/juezhi_xuewumei_protection.json',)

# 魁山裴道士墨染、画符及LOCAL规则来源。
EXPLICIT += ('native_dungeon_peidaoshi', 'native_peidaoshi_p2')
DATA += ('static/dungeons/kuishan_peidaoshi_p1.json', 'static/dungeons/kuishan_peidaoshi_p1_rules.json', 'static/dungeons/kuishan_peidaoshi_p2.json')

# 魁山雪子冲锋、扑击及LOCAL机关规则来源。
EXPLICIT += ('native_dungeon_xuezi',)
DATA += ('static/dungeons/kuishan_xuezi.json', 'static/dungeons/kuishan_xuezi_rules.json')

# 魁山玄甲开场、步兵、骑兵及LOCAL规则来源。
EXPLICIT += ('native_dungeon_xuanjia', 'native_xuanjia_followup')
DATA += ('static/dungeons/kuishan_xuanjia_p1.json', 'static/dungeons/kuishan_xuanjia_followup.json')

# 万梅陆栖梧诗词、花灯、信任及LOCAL规则来源。
EXPLICIT += ('native_dungeon_luxiaofeng',)
DATA += ('static/dungeons/wanmei_luxiaofeng.json', 'static/dungeons/wanmei_luxiaofeng_rules.json')

# 万梅西门吹雪分身、盾与背面危区及LOCAL规则来源。
EXPLICIT += ('native_dungeon_ximen',)
DATA += ('static/dungeons/wanmei_ximen.json',)

# 万梅花满楼双境、玄音、红玉救援及LOCAL规则来源。
EXPLICIT += ('native_dungeon_huamanlou',)
DATA += ('static/dungeons/wanmei_huamanlou.json', 'static/dungeons/wanmei_huamanlou_rules.json')

# 妙月从龙玄编钟、水龙卷、风龙卷及LOCAL规则来源。
EXPLICIT += ('native_dungeon_conglongxuan',)
DATA += ('static/dungeons/miaoyue_conglong.json', 'static/dungeons/miaoyue_conglong_rules.json')

# 妙月容素问花田、花奴、隐香及LOCAL规则来源。
EXPLICIT += ('native_dungeon_rongsuwen',)
DATA += ('static/dungeons/miaoyue_rongsuwen.json', 'static/dungeons/miaoyue_rongsuwen_rules.json')

# 妙月苏夜来穿柱、红圈、蝴蝶及LOCAL规则来源。
EXPLICIT += ('native_dungeon_suyelai',)
DATA += ('static/dungeons/miaoyue_suyelai.json', 'static/dungeons/miaoyue_suyelai_rules.json')

# 天渊李青莲双指标、酒坛、对饮与白鹤及LOCAL规则来源。
EXPLICIT += ('native_dungeon_liqinglian', 'native_dungeon_zhuque')
DATA += ('static/dungeons/tianyuan_liqinglian.json', 'static/dungeons/tianyuan_liqinglian_rules.json')
DATA += ('static/dungeons/tianyuan_zhuque.json', 'static/dungeons/tianyuan_zhuque_rules.json')

# 恶人谷普通及挑战，第二、第三首领。
EXPLICIT += ('native_dungeon_wanchunliu', 'native_dungeon_yannantian')
DATA += ('static/dungeons/erengu_wanchunliu_medicine.json', 'static/dungeons/erengu_yannantian_swords.json')

# 恶人谷第四首领江小鱼，单人悬棺问路。
EXPLICIT += ('native_dungeon_jiangxiaoyu',)
DATA += ('static/dungeons/erengu_jiangxiaoyu_coffin.json',)

# 恶人谷第一首领屠娇娇的刺客伏击。
EXPLICIT += ('native_dungeon_tujiaojiao',)
DATA += ('static/dungeons/erengu_tujiaojiao_assassin.json',)
