"""Read-only startup import/compile evidence plus explicit release source SHA.

No client start, role selection, source or role-save edits. Writes only the
named release manifest; runtime extra-category capture is intentionally a
post-start/pre-first-role immutable data binding,not source hot reload.
"""
from pathlib import Path
import hashlib,importlib,json,py_compile,sys,tempfile,time
HERE=Path(__file__).resolve().parent
MODULES=('offline_prototype','career_session','native_gameplay','native_dungeon_runtime',
'native_world_mob_runtime','native_growth_profile','native_entry_skills','native_entry_runtime',
'native_entry_effects','native_entry_world','native_entry_motion','native_entry_landing','native_mana_restore','native_skill_facts',
'native_career_enhancements','native_common_skills','native_jump_cleanup','native_first_jump','native_jump_request','native_zhenwu_self_request','native_mount_status','native_wudu_xp_area','native_roll_completion',
'native_basic_attacks','native_basic_attack_precast','native_basic_attack_motion','native_entry_owned_authority','native_offline_learning','native_fusion','fusion_protocol',
'native_basic_attack_damage','native_basic_attack_hit_effects',
'gm_core','gm_online_level','gm_level_protocol','gm_levels','gm_features',
'native_skill_test_control','run_skill_autotest','native_autoselect_selection','read_extra_buff_categories','native_buff_extra_categories',
'native_shared_buff_resources','native_wudu_chuanfeng','common_motion_protocol','native_local_server')
# The final all-career route replay exercises these deferred adapters. Import
# them explicitly so ordinary role-less startup cannot omit their sources.
MODULES+=('mall_period_policy','native_mall_catalog','native_travel_catalog','native_travel',
'native_instance_catalog','native_instances','fashion_protocol','equipment_state',
'native_wudu_tracking','wudu_pursuit_protocol','native_wudu_dungeon','native_entry_buff_drivers',
'native_zhenwu_window','native_skillbar_store','camp_protocol','native_puppet_protocol',
'native_zhenwu_shadow','native_zhenwu_dungeon','native_skill_motion','skill_direction_protocol',
'native_skill_books','skill_book_state','native_special_jump',
'native_knack_effects','native_gaibang_xp')
# These transaction adapters are otherwise imported only after role selection.
MODULES+=('native_shenbing','native_shenbing_fx','native_shenbing_rewards')
# Selected callbacks, owned shields and the Store22/legacy21 codec have deferred dependencies
# even when startup has not selected a role. Freeze their exact cold closure.
MODULES+=('native_knack_semantics','native_selected_skill_gates','native_entry_precast',
'native_entry_conditions','native_bianfu_entry','native_wudu_bianfu','native_bianfu_effects',
'native_combat_effect_pipeline','native_shenbing_advanced_qls','native_all_dungeon_attacks','native_dungeon_voice')
MODULES+=('equipment_growth_protocol','native_equipment_growth','fumo_protocol','native_fumo',
'native_fumo_client_bridge','native_fumo_entry_bridge','langwen_protocol','native_langwen','langwen_advanced_protocol',
'langwen_advanced','native_langwen_quality','read_langwen_quality_resources','canpian_protocol','native_canpian',
'canpian_random_policy','xinfa_fragment_item','identity_craft_unlocks')
MODULES+=('identity_craft_catalog','identity_crafting','identity_reset')
MODULES+=('native_zhenpai_combat','native_zhenpai_recast','native_mount_speed_resources','native_mount_flight')
MODULES+=('native_dungeon_barrier','native_dungeon_zhaoyunbi','native_dungeon_zongjing','native_dungeon_tengyuan','native_dungeon_control','native_dungeon_mechanics','npc_terrain',)
MODULES+=('fashion_weather_skills','tiankonghe_protocol','weather_skill_text_compile')
MODULES+=('fashion_youyu_cast','fashion_youyu_groups','fashion_speed_skills')

def main(output=None):
    baseline={p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in HERE.glob('role_inventory_*.mall.json')}
    for name in MODULES:importlib.import_module(name)
    from career_session import create_career_handlers
    handlers=create_career_handlers(HERE/'player_speed_candidate.dat',lambda *a,**k:None)
    if len(handlers)!=1 or handlers[0].role is not None:raise ValueError('Ordinary startup imported/selected unexpected role')
    paths=set(json.loads((HERE/'static/learning/joint_probe_freeze.json').read_bytes())['sources'])
    # Pull lazy source-specific owners into the cold import closure before
    # sys.modules is enumerated. Neither function opens a game or role save.
    from native_shenbing_release import closure_paths as shenbing_closure
    from native_career_release import closure_paths as career_closure
    paths.update(shenbing_closure());paths.update(career_closure())
    from xinfa_fragment_item import source_files as fragment_sources
    from identity_craft_unlocks import source_files as craft_sources
    paths.update(fragment_sources());paths.update(craft_sources())
    from weather_skill_text_compile import configuration as weather_text_configuration
    weather_text_configuration()
    paths.update(('static/tiankonghe/TiankongCfgTable.json','static/tiankonghe/TiankongCfgTable.bin',
        'static/skills/description_source_Common_138085541.bin'))
    for weather_path in ('static/tiankonghe/skill_contract.json','static/tiankonghe/skill_descriptions.json'):
        paths.add(weather_path)
        paths.update(ref['path']for ref in json.loads((HERE/weather_path).read_bytes())['sources'])
    from native_mount_speed_resources import resources as mount_resources
    from native_mount_flight import resources as mount_flight_resources
    mount_flight=mount_flight_resources()
    paths.add('static/movement/mount_flight_catalog.json')
    paths.update(mount_flight['catalog']['sources'])
    from native_zhenpai_combat import descriptions as town_descriptions
    from native_zhenpai_recast import material as town_recast_material
    town_descriptions();town_recast_material();mount=mount_resources()
    town_manifest=json.loads((HERE/'static/zhenpai/current_descriptions.json').read_bytes())
    paths.update(('static/zhenpai/current_descriptions.json',town_manifest['source']['path'],
        *[r['path']for r in town_manifest['recast_sources']],
        'static/movement/mount_equipment_catalog.json',mount['source']['path'],
        'static/zhenpai/passive_ui/localized_tooltips.json'))
    paths.update(('static/equipment_growth/1575b50dc9d74bc58c643d8c85062be8_growth_resources.json',
        'static/equipment_growth/1575b50dc9d74bc58c643d8c85062be8_fumo_resources.json',
        'static/equipment_growth/fumo_attribute_coefficients.json',
        'static/equipment_growth/zhuomo_blacklist.json','native_fumo_client_bridge.js',
        'native_fumo_entry_bridge.js','static/equipment_growth/fumo_entry_findings.json',
        'static/equipment_growth/fumo_entry_name_audit.json',
        'static/equipment_growth/UI_Langwen_67147269.bin',
        'static/equipment_growth/UI_Langwen_440721078.bin',
        'static/equipment_growth/langwen_source_inventory.json',
        'static/equipment_growth/langwen_quality_read_request.json',
        'static/dungeons/event_chain/common_logic/Common_53110473.lua'))
    from native_langwen import catalog as langwen_catalog
    langwen_catalog()
    inventory=json.loads((HERE/'static/equipment_growth/langwen_source_inventory.json').read_bytes())
    # The inventory is retained original XML evidence, not runtime role data.
    for record in inventory['references']:
        paths.add('static/equipment_growth/'+record['file'])
    from fashion_held_props import SOURCE as held_props_source, original as load_held_props
    load_held_props()
    paths.add(held_props_source.relative_to(HERE).as_posix())
    from fashion_carry import SOURCE as carry_source, material as carry_material
    carry_material()
    paths.add(carry_source.relative_to(HERE).as_posix())
    from fashion_paired_flight import BUFF_SOURCE as flight_buffs, SOURCE as paired_flight_source
    from fashion_paired_flight import buff_definitions as paired_buffs, original as paired_flight
    paired_flight()
    paired_buffs()
    paths.update(path.relative_to(HERE).as_posix() for path in (paired_flight_source, flight_buffs))
    from native_langwen_quality import BINDING as quality_binding,qualities
    from read_langwen_quality_resources import load_request as quality_request,source_hashes as quality_sources
    paths.update(quality_sources(quality_request()))
    if quality_binding.exists():
        qualities();paths.add(quality_binding.relative_to(HERE).as_posix())
        paths.add(json.loads(quality_binding.read_bytes())['capture'])
    for module in list(sys.modules.values()):
        value=getattr(module,'__file__',None)
        if value:
            p=Path(value).resolve()
            if p.is_relative_to(HERE)and p.suffix=='.py':paths.add(p.relative_to(HERE).as_posix())
    paths.update(('freeze_skill_release.py','static/npc/terrain_bridge.js',
        'fashion_lotus_guests.py','fashion_rest_summon_views.py',
        'fashion_placement_bridge.py','fashion_stop_skills.py','static/npc/fashion_placement_query.js','static/npc/fashion_placement_bridge.js',
        'static/mall/fashion_resources/temporary_leave_native_20261111_v2.json',
        'static/mall/fashion_resources/original_status_table_20261111.xml',
        'static/mall/fashion_resources/peanut_skill_rand_pos_original.xml',
        'static/mall/fashion_resources/fashion_liuli_cancel_original.json',
        'static/mall/fashion_resources/snowball_original.json',
        'static/learning/status_water_reader.js','static/learning/native_water_status_proof.json',
        'static/learning/native_autoselect_proof.json','native_roles.py','native_gameplay.py','career_session.py',
        'static/combat/extra_buff_categories_bound.json',
        'static/combat/shared_buff_resources.json','static/combat/native_buff_category_proof.json',
        'static/combat/shared_buff_resources_fixed215.json',
        'static/combat/extra_buff_category_reader.py','static/combat/career_enhancement_resources.json',
        'static/learning/common_conditions.json','static/learning/common_motion_parameters.json',
        'static/learning/fusion_catalog.json','static/learning/supplementary_catalog.json',
        'static/movement/native_transport_reader_proof.json',
        'static/movement/native_air_reader_proof.json','static/movement/native_jump_full_rows.json',
        'static/dungeons/all_offline_content.json','static/dungeons/battle_voice_catalog.json',
        'static/combat/all_dungeon_npc_skills.json','static/combat/dungeon_npc_skills.json',
        'gm_server.py','gm_ui.js','gm_panel.html'))
    from native_dungeon_tengyuan import resource_files as tengyuan_resources
    paths.update(path.relative_to(HERE).as_posix() for path in tengyuan_resources())
    from native_special_jump import CAPTURE_PATH, alternate_resources
    alternate_resources()
    paths.add(CAPTURE_PATH)
    from native_career_flight import INDEX,BOOK_CAPTURE,HOP_CAPTURE,hop_rows,source_index,resources as flight_resources
    flight=source_index();hop_rows();paths.update((INDEX,BOOK_CAPTURE,HOP_CAPTURE,flight['producer']['path']))
    for career,record in flight['careers'].items():
        flight_resources(int(career));paths.add(record['source']['path'])
    # The book debit must stay bound to the original Lua career map and the
    # exact learning/category prerequisites used by the post-commit profile.
    paths.add('static/gifts/item_gift_rows.json')
    paths.update(('static/shenbing/catalog.json','static/shenbing/reward_catalog.json',
        'static/shenbing/catalog_effects.json','static/shenbing/fight_property_map.json',
        'static/shenbing/attribute_derivation_catalog.json','static/shenbing/original_fight_enum.json',
        'static/careers/career_skill_profiles.json','static/mall/item_catalog.json'))
    paths.update(('static/knack/deco_groups.json','static/knack/catalog.json',
        'static/advanced_skills/regeneration_resources_002231.json',
        'static/advanced_skills/wudu_full_domain_audit.json',
        'static/skills/description_lua_audit.json','static/shenbing/advanced_effect_policy.json'))
    from native_knack_semantics import resources as knack_semantic_resources
    for definition in knack_semantic_resources()['catalog']['definitions'].values():
        for source in definition['sources']:
            path=(HERE/'static/shenbing'/source['slice']).resolve()
            if not path.is_relative_to((HERE/'static/shenbing').resolve())or not path.is_file():
                raise ValueError('Knack binary source outside captured workspace or missing')
            paths.add(path.relative_to(HERE).as_posix())
    from native_offline_learning import catalog as learning_catalog
    paths.update(ref['path']for ref in learning_catalog()['sources'])
    from native_basic_attacks import resources as basic_resources
    basic=basic_resources()
    paths.add('static/combat/basic_attack_entry_resources.json')
    paths.add('static/combat/basic_attack_input_groups.json')
    from native_basic_attack_damage import resources as local_basic_damage
    damage=local_basic_damage();paths.add('static/combat/basic_attack_damage_policy.json')
    paths.update(ref['path']for ref in damage['sources'])
    paths.update(ref['path']for ref in basic['sources'])
    for name,schema in (
        ('basic_attack_later_motion_20261102.json','source-bound-basic-later-motion-20261102-v1'),
        ('basic_attack_shaolin_gaibang_motion_20261102.json','source-bound-shaolin-gaibang-basic-motion-20261102-v1')):
        motion_path=HERE/'static/combat'/name
        motion=json.loads(motion_path.read_bytes())
        if motion.get('schema')!=schema:raise ValueError('Basic motion source schema')
        paths.add(motion_path.relative_to(HERE).as_posix())
        for ref in motion['sources']:
            path=(motion_path.parent/ref['path']).resolve()
            if not path.is_relative_to(motion_path.parent.resolve())or hashlib.sha256(path.read_bytes()).hexdigest()!=ref['sha256']:
                raise ValueError('Basic motion original source changed')
            paths.add(path.relative_to(HERE).as_posix())
    sources={p:hashlib.sha256((HERE/p).read_bytes()).hexdigest()for p in sorted(paths)}
    with tempfile.TemporaryDirectory(prefix='skill-release-compile-')as temporary:
        compiled=0
        for relative in paths:
            if relative.endswith('.py'):
                py_compile.compile(str(HERE/relative),cfile=str(Path(temporary)/(str(compiled)+'.pyc')),doraise=True);compiled+=1
    if baseline!={p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in HERE.glob('role_inventory_*.mall.json')}:
        raise ValueError('Role saves changed during import verification')
    if sources!={p:hashlib.sha256((HERE/p).read_bytes()).hexdigest()for p in sources}:raise ValueError('Source changed during freeze')
    from native_career_description_gate import ENABLED as description_profile_gate
    from native_career_description_wire import PUBLICATION_ENABLED as description_wire_gate
    result=dict(schema='skills-full-repair-release-freeze-v1',created=time.time(),compiled=compiled,
        startup_handler_count=len(handlers),role_selected=False,imports=list(MODULES),sources=sources,
        description_mechanics=dict(normal_profile_enabled=description_profile_gate,physical_wire_publication_enabled=description_wire_gate,
            native_client_verified=False,scope='read-only source freeze;not gameplay completion or startup authorization'),
        real_roles_unchanged=baseline,extra_category_binding=dict(path='static/combat/extra_buff_categories_bound.json',
        phase='after-source-frozen-ordinary-start-before-first-role-activation',immutable=True,
        reader='read_extra_buff_categories.py',ids=215,max_bytes=512*1024,max_seconds=10),
        langwen_quality_binding=dict(path='static/equipment_growth/langwen_quality_binding.json',
        phase='after-source-frozen-ordinary-start-before-first-role-activation',immutable=True,
        reader='read_langwen_quality_resources.py',ids=250,max_bytes=256*1024,max_seconds=10,
        resource_loading=False,native_calls=False))
    target=(Path(output).resolve()if output is not None else HERE/'static/learning/skills_release_freeze.json')
    if not target.is_relative_to((HERE/'static').resolve()):raise ValueError('Release manifest must stay in retained static data')
    raw=json.dumps(result,ensure_ascii=False,indent=2).encode('utf8');target.write_bytes(raw)
    print(json.dumps(dict(path=str(target),compiled=compiled,sources=len(sources),roles=len(baseline),sha256=hashlib.sha256(raw).hexdigest()),ensure_ascii=False))

if __name__=='__main__':main()
