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
EXPLICIT=('native_shenwei_fusion','native_taibai_fusion','native_zhenwu_fusion','native_zhenwu_driver_visuals','native_zhenwu_visual_resources','native_zhenwu_array_damage','native_raid_team','native_raid_team_protocol','native_buff_protocol','native_gaibang_jianghu','native_changsheng_primary_balance',
 'career_session','native_resource_tick_receipt','native_identity_contracts','native_identity_treasure','native_identity_assassination',
 'native_skill_target_point','native_roll_ground','identity_ui_compat_hooks','native_wudu_parasite_owner',
 'native_shaolin_array_owner','native_changsheng_five_source','native_changsheng_shadow_owner','native_changsheng_shadow_chain','native_yihua_dayin_owner',
 'native_yihua_wuyun_charge','native_yihua_return_owner','native_shenwei_description_source','native_shenwei_team_source',
 'native_wudu_description_source','native_wudu_baohun_incoming','native_wudu_blood_area','native_bianfu_local_bridge',
 'native_tangmen_followups','native_tangmen_owned_image','native_tangmen_dark_image','native_shaolin_description_source','native_shaolin_team_source',
 'native_shendao_description_source','native_shendao_team_source','native_shendao_fenghuo_owner',
 'native_conglong_description_source','native_conglong_team_source','native_yihua_description_source','native_yihua_team_source',
 'native_tianxiang_current_source','native_tianxiang_team_source','native_tianxiang_layer_owner',
 'native_zhenwu_target_visuals','native_changsheng_current_source','native_taibai_current_source',
 'native_dungeon_reference','native_dungeon_units','native_dungeon_longshou','native_dungeon_tornado','native_dungeon_hazard','native_dungeon_control','native_dungeon_xinniang','native_dungeon_mechanics','native_dungeon_cangwu','native_dungeon_portal','dungeon_rule_descriptions','native_dungeon_duyunsong','native_dungeon_failure','native_dungeon_mafangling','native_dungeon_murongying','native_dungeon_xiaosiwu','native_dungeon_jiangshan','native_dungeon_speed','native_dungeon_bailuzhou','native_dungeon_healing','native_dungeon_tangqingrong','native_dungeon_xiaodaoren','native_dungeon_gongsunjian','native_dungeon_yaoshi','native_dungeon_yaoshi_lifesteal','native_dungeon_shilouyun','native_dungeon_hewang','native_dungeon_jumorenou','native_dungeon_baixiaosheng','native_dungeon_qinmo','native_dungeon_lanfengyue','native_dungeon_anuan','native_dungeon_hanyingying','native_dungeon_luxiaojia','native_dungeon_chunyumodi','native_dungeon_yeer','native_dungeon_puppet_xiaosiwu','native_dungeon_mingyuexin','native_dungeon_yekai','native_dungeon_liyutang','native_dungeon_incoming_source','native_dungeon_yezhiqiu','native_dungeon_quwuyi','native_dungeon_tangqingfeng','native_dungeon_guibuyang','native_dungeon_guibuyin','native_dungeon_conglonghuang','native_dungeon_shenguhong','native_dungeon_situyin','native_dungeon_tangxuanling','native_dungeon_tangxuanling_motion','native_dungeon_jiuchi','native_dungeon_jiuchi_combat','native_dungeon_jiuchi_motion','native_dungeon_shichenzhou','native_dungeon_jiaowang','native_dungeon_jiaowang_combat','native_dungeon_jiaowang_player_control','native_dungeon_jiaowang_motion','native_dungeon_combat','native_dungeon_conglongyu','native_dungeon_conglongyu_combat','native_dungeon_sisters','native_dungeon_sisters_combat','native_dungeon_heloumingyue','native_dungeon_heloumingyue_combat','native_dungeon_heloumingyue_source')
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
 'static/skills/a352e2b7a20141829ac91cfd3a3407e3_driver_resources_164755.jsonl',
 'static/careers/66c2dd3a51a647f380f1c5746368e820_zhenwu_visual_resources_20261107_135524_082933.jsonl',
 'native_lua_source_processors.js','identity_ui_compat_hooks.js',
 'static/skill_semantics/description_override_evidence.json',
 'static/skill_semantics/original_knack_text_contracts.json',
 'static/skill_semantics/description_local_policy_current.json',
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
