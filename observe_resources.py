"""Read loaded skill/item tables from exactly one live owned offline session."""
import datetime
import json
from pathlib import Path
import time
import frida
import offline_prototype as owned

HERE=Path(__file__).resolve().parent
matches=[]
for path in owned.RUNS.glob('*.json'):
    # Scene sidecars are not owned-process identity records.
    if len(path.stem)!=32 or any(c not in '0123456789abcdef' for c in path.stem):continue
    record=owned.load_record(path)
    if record.get('state')!='running' or not record.get('game'):continue
    handle=owned.owned_handle(record['game'])
    if handle:
        owned.close(handle)
        matches.append((path,record))
if len(matches)!=1:raise RuntimeError('Expected one live owned game session')
path,record=matches[0]
if owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise RuntimeError('Client build changed')
target=HERE/'static/feature_resources'/('runtime_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S'))
target.mkdir()
mall_probe=(HERE/'mall_probe.flag').exists()
(target/'identity.json').write_text(json.dumps({'session':str(path),'game':record['game'],'read_only':not (HERE/'weapon_force_probe.flag').exists()},indent=2),encoding='utf-8')
source=(HERE/'static/skills/read_skill_resources.js').read_text(encoding='utf-8')
source+='''
let resourceAttempts=0;
function captureSkillResources() {
 try {send({kind:'skill_resource_snapshot',snapshot:readSkillResourceSnapshot(Process.getModuleByName('WuXia_Client_dx12.exe').base)});}
 catch(e) {if(++resourceAttempts<30)setTimeout(captureSkillResources,2000);else send({kind:'skill_resource_error',error:String(e)});}
}
setTimeout(captureSkillResources,1000);
'''
source+='\n'+(HERE/'static/items/read_item_resources.js').read_text(encoding='utf-8')
source+='\n'+(HERE/'static/feature_resources/read_attribute_caches.js').read_text(encoding='utf-8')
source+='\n'+(HERE/'static/items/read_weapon_resources.js').read_text(encoding='utf-8')
source+='\n'+(HERE/'static/items/read_equipped_state.js').read_text(encoding='utf-8')
equipment_trace=(HERE/'equipment_refresh_trace.flag').exists()
geometry_trace=(HERE/'weapon_geometry_trace.flag').exists()
if equipment_trace:
    source=(HERE/'static/items/read_equipped_state.js').read_text(encoding='utf-8')
    source+='\n'+(HERE/'static/items/trace_equipment_refresh_minimal.js').read_text(encoding='utf-8')
    source+='\n'+(HERE/'static/items/trace_equipment_component_gate.js').read_text(encoding='utf-8')
if geometry_trace:
    source=(HERE/'static/items/read_equipped_state.js').read_text(encoding='utf-8')
    source+='\n'+(HERE/'static/skills/read_skill_weapon_behavior.js').read_text(encoding='utf-8')
    source+='\n'+(HERE/'static/items/read_weapon_gfs_index.js').read_text(encoding='utf-8')
    source+='\n'+(HERE/'static/items/trace_weapon_battle_posture.js').read_text(encoding='utf-8')
if (HERE/'career_resources.flag').exists():
    ids=json.loads((HERE/'static/careers/career_skill_ids.json').read_text(encoding='utf-8'))
    equipment=json.loads((HERE/'static/careers/equipment_profiles.json').read_text(encoding='utf-8'))
    ids=sorted(set(ids).union(*(p['newbie_skills'] for p in equipment['profiles'].values())))
    source=(HERE/'static/careers/read_all_career_skills.js').read_text(encoding='utf-8')
    source+='\nsend({kind:"career_skill_snapshot",snapshot:readAllCareerSkillSnapshot(Process.getModuleByName("WuXia_Client_dx12.exe").base,'+json.dumps(ids)+')});'
    source+='\n'+(HERE/'static/careers/read_career_equipment.js').read_text(encoding='utf-8')
if (HERE/'weapon_force_probe.flag').exists():
    source=(HERE/'static/items/trace_weapon_force_load_once.js').read_text(encoding='utf-8')
if (HERE/'career_direction_probe.flag').exists():
    source=(HERE/'static/careers/read_all_career_skills.js').read_text(encoding='utf-8')
    source+='''
const directionRows=readAllCareerSkillSnapshot(Process.getModuleByName('WuXia_Client_dx12.exe').base,[16103001]).rows;
send({kind:'career_direction_snapshot',rows:directionRows.map(r=>({id:r.id,behavior:r.behaviorID,direction:ptr(r.definition).add(0xc8).readS32(),offset:ptr(r.definition).add(0xcc).readFloat()}))});
'''
feature_trace=(HERE/'feature_trace.flag').exists()
if (HERE/'taibai_dash_probe.flag').exists():
    source=(HERE/'static/careers/read_taibai_dash.js').read_text(encoding='utf-8')
if (HERE/'career_rush_probe.flag').exists():
    source=(HERE/'static/careers/read_career_rush.js').read_text(encoding='utf-8')
if mall_probe:
    source='\n'.join((HERE/p).read_text(encoding='utf-8') for p in (
        'static/mall/read_commodity_catalog.js','static/mall/read_item_catalog.js','static/mall/trace_open_mall.js'))
if (HERE/'mall_registry_probe.flag').exists():
    source='\n'.join((HERE/p).read_text(encoding='utf-8') for p in (
        'static/mall/read_commodity_catalog.js','static/mall/read_mall_ui_registry.js'))
if (HERE/'wudu_motion_probe.flag').exists():
    source=(HERE/'static/careers/read_wudu_motion.js').read_text(encoding='utf-8')
if (HERE/'wudu_phases_probe.flag').exists():
    source=(HERE/'static/careers/read_wudu_phases.js').read_text(encoding='utf-8')
    source+='\n'+(HERE/'static/careers/read_wudu_weapon_state.js').read_text(encoding='utf-8')
if (HERE/'wudu_weapon_watch.flag').exists():
    source=(HERE/'static/careers/observe_wudu_weapon_state.js').read_text(encoding='utf-8').replace('count>=120','count>=750').replace('durationMs:12000','durationMs:75000')
if (HERE/'career_cast_phases.flag').exists():
    source=(HERE/'static/careers/read_career_cast_phases.js').read_text(encoding='utf-8')
if (HERE/'career_full_motion.flag').exists():
    source=(HERE/'static/careers/read_all_career_motion.js').read_text(encoding='utf-8')
animation_watch=(HERE/'wudu_animation_watch.flag').exists()
precast_probe=(HERE/'zhenwu_precast_probe.flag').exists()
if precast_probe:
    source=(HERE/'static/careers/read_all_career_skills.js').read_text(encoding='utf-8')
    source+='\n'+(HERE/'static/careers/read_zhenwu_precast.js').read_text(encoding='utf-8')
    source+='\n'+(HERE/'static/careers/read_zhenwu_buff_resources.js').read_text(encoding='utf-8')
    source+='\n'+(HERE/'static/careers/read_zhenwu_shadow_behaviors.js').read_text(encoding='utf-8')
if animation_watch:
    source=(HERE/'static/careers/read_avatar_network.js').read_text(encoding='utf-8')
    source+='\n'+(HERE/'static/careers/trace_wudu_animation_start.js').read_text(encoding='utf-8')
direction_watch=(HERE/'zhenwu_direction_trace.flag').exists()
if direction_watch:
    source=(HERE/'static/careers/trace_zhenwu_direction.js').read_text(encoding='utf-8')
if (HERE/'gift_resources_probe.flag').exists():
    source=(HERE/'static/items/read_gift_resources.js').read_text(encoding='utf-8')
if (HERE/'market_catalog_probe.flag').exists():
    market_ids=json.loads((HERE/'static/market/market_shop_ids.json').read_text(encoding='utf-8'))
    source='globalThis.NPC_SHOP_IDS='+json.dumps(market_ids)+';\n'+(HERE/'static/npc/read_npc_shop_catalog.js').read_text(encoding='utf-8')
if (HERE/'market_metadata_probe.flag').exists():
    market_ids=json.loads((HERE/'static/market/market_shop_ids.json').read_text(encoding='utf-8'))
    source='globalThis.MARKET_SHOP_IDS='+json.dumps(market_ids)+';\n'+(HERE/'static/market/read_market_shop_definitions.js').read_text(encoding='utf-8')
market_crash_watch=(HERE/'market_crash_watch.flag').exists()
if market_crash_watch:
    source=(HERE/'static/market/watch_market_exception.js').read_text(encoding='utf-8')
if feature_trace:
    source+='\n'+(HERE/'static/feature_resources/trace_feature_acceptance.js').read_text(encoding='utf-8')
    source+='\n'+(HERE/'static/items/trace_bag_landing.js').read_text(encoding='utf-8')
    source+='\n'+(HERE/'static/skills/trace_skill_ui.js').read_text(encoding='utf-8')
    source+='\n'+(HERE/'static/items/trace_ui_binding.js').read_text(encoding='utf-8')
    source+='\n'+(HERE/'static/skills/trace_skill_cast.js').read_text(encoding='utf-8')
    source+='\n'+(HERE/'static/items/trace_weapon_display.js').read_text(encoding='utf-8')
if (HERE/'skill_description_probe.flag').exists():
    ids=json.loads((HERE/'static/careers/career_skill_ids.json').read_text(encoding='utf-8'))
    source='globalThis.DESCRIPTION_SKILL_IDS='+json.dumps(ids)+';\n'+(HERE/'static/skills/read_skill_descriptions.js').read_text(encoding='utf-8')

if (HERE/'skill_description_trace.flag').exists():
    source=(HERE/'static/skills/trace_skill_descriptions.js').read_text(encoding='utf-8')

done=set()
if (HERE/'gift_tables_probe.flag').exists():
    # Single pure table read; overrides unrelated diagnostics, never hooks UI.
    rules=json.loads((HERE/'static/gifts/offline_equal_catalog.json').read_text(encoding='utf-8'))['rules']
    ids={int(key) for key in rules}
    ids.update(grant['template_id'] for rule in rules.values() for choice in rule['random_choices'] for grant in choice)
    ids.update((4017403,4017406,4017424,4017427))
    source='globalThis.GIFT_ITEM_IDS='+json.dumps(sorted(ids))+';\n'+(HERE/'static/gifts/read_loaded_gift_tables.js').read_text(encoding='utf-8')
if (HERE/'equipment_catalog_probe.flag').exists():
    source=(HERE/'static/equipment/read_equipment_catalog.js').read_text(encoding='utf-8')
if (HERE/'equipment_sets_probe.flag').exists():
    source=(HERE/'static/equipment/read_equipment_sets.js').read_text(encoding='utf-8')
if (HERE/'world_mob_resources_probe.flag').exists():
    source=(HERE/'static/world_mobs/read_combined_world_mob_resources.js').read_text(encoding='utf-8')
if (HERE/'world_mob_additional_probe.flag').exists():
    source=(HERE/'static/world_mobs/read_additional_world_mob_resources.js').read_text(encoding='utf-8')
if (HERE/'world_mob_diagnostics_probe.flag').exists():
    records=[json.loads(line) for line in path.with_suffix('.server.jsonl').read_text(encoding='utf8').splitlines()]
    dead={str(r['actor']) for r in records if r.get('kind')=='world_mob_hit' and r.get('killed')}
    spawned={str(r['actor']):r for r in records if r.get('kind')=='world_mob_spawned'}
    actors=[key for key in reversed(spawned) if key not in dead][:12]
    source=(HERE/'static/careers/read_all_career_skills.js').read_text(encoding='utf8')
    source+='\n'+(HERE/'static/combat/read_world_mob_targeting.js').read_text(encoding='utf8')
    source+='\ntry {send(readWorldMobTargetingResources(Process.getModuleByName("WuXia_Client_dx12.exe").base));} catch(e){send({kind:"world_mob_targeting_error",error:String(e)});}'
    source+='\nglobalThis.NPC_HEAD_RIDS='+json.dumps(actors)+';\n'
    source+=(HERE/'static/world_mobs/read_mob_name_gate.js').read_text(encoding='utf8')
    source+='\nsend({kind:"world_mob_diagnostics_done"});'
if (HERE/'bag_overflow_probe.flag').exists():
    source='globalThis.BAG_SORT_ACTOR="281475032260659";\n'+(HERE/'static/items/read_bag_sort_state.js').read_text(encoding='utf8')
bag_overflow_trace=(HERE/'bag_overflow_trace.flag').exists()
if bag_overflow_trace:
    source='globalThis.BAG_SORT_ACTOR="281475032260659";\n'+(HERE/'static/items/trace_bag_overflow_origin.js').read_text(encoding='utf8')

def message(data,binary):
    payload=data.get('payload',{})
    kind=payload.get('kind')
    if kind=='career_skill_snapshot':
        (HERE/'static/careers/career_runtime.json').write_text(json.dumps(payload['snapshot'],ensure_ascii=False),encoding='utf-8')
        done.update(('skills','items'))
    if kind=='skill_resource_snapshot':
        (target/'skills.json').write_text(json.dumps(payload['snapshot'],ensure_ascii=False),encoding='utf-8')
        done.add('skills')
    else:
        with (target/'items.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(data,ensure_ascii=False)+'\n')
        if kind=='native_item_resource_done':done.add('items')
        if kind=='equipment_catalog_done':done.update(('skills','items'))
        if kind=='equipment_set_snapshot':done.update(('skills','items'))
        if kind=='world_mob_combined_done':done.update(('skills','items'))
        if kind=='world_mob_diagnostics_done':done.update(('skills','items'))
        if kind in ('bag_sort_native_snapshot','bag_sort_native_snapshot_error'):done.update(('skills','items'))
        if kind=='bag_overflow_trace_done':done.update(('skills','items'))
        if kind in ('skill_description_snapshot','skill_description_trace_done'):done.update(('skills','items'))
        if kind=='career_direction_snapshot':done.update(('skills','items'))
        if kind=='taibai_dash_snapshot':done.update(('skills','items'))
        if kind=='career_rush_scan_done':done.update(('skills','items'))
        if kind=='mall_commodity_done':done.update(('skills','items'))
        if kind=='wudu_motion_scan_done':done.update(('skills','items'))
        if kind=='wudu_weapon_probe_done':done.update(('skills','items'))
        if kind=='wudu_weapon_state_observe_done':done.update(('skills','items'))
        if kind=='career_cast_phase_scan_done':done.update(('skills','items'))
        if kind=='career_motion_scan_done':done.update(('skills','items'))
        if kind=='wudu_animation_probe_done':done.update(('skills','items'))
        if kind=='zhenwu_precast_snapshot':done.update(('skills','items'))
        if kind=='zhenwu_direction_probe_done':done.update(('skills','items'))
        if kind=='gift_resource_done':done.update(('skills','items'))
        if kind=='loaded_gift_tables_done':done.update(('skills','items'))
        if kind=='npc_shop_done':done.update(('skills','items'))
        if kind=='market_shop_definitions':done.update(('skills','items'))
        if equipment_trace and kind=='equipment_refresh_minimal_ready':done.update(('skills','items'))
        if geometry_trace and kind in ('weapon_battle_posture_ready','weapon_native_force_load_ready'):done.update(('skills','items'))
if animation_watch or precast_probe or direction_watch:
    # Wait for the real own Wudu selection, rather than asking the user to
    # race a short timer while still loading the character screen.
    log_path=path.with_suffix('.server.jsonl')
    wait_until=time.monotonic()+600
    while time.monotonic()<wait_until:
        if owned.load_record(path).get('state')!='running':
            raise RuntimeError('Owned game session ended before diagnostic role selection')
        if log_path.exists():
            events=[]
            for line in log_path.read_text(encoding='utf-8').splitlines(keepends=True):
                if not line.endswith('\n'):continue
                try:events.append(json.loads(line))
                except json.JSONDecodeError:continue
            selected=[e for e in events if e.get('kind')=='local_role_selected']
            if selected and selected[-1].get('career')==(0 if precast_probe or direction_watch else 5):break
        time.sleep(.5)
    else:raise RuntimeError('No diagnostic role selected within window')
session=frida.get_local_device().attach(record['game']['pid'])
try:
    script=session.create_script(source)
    script.on('message',message)
    script.load()
    until=time.monotonic()+(250 if bag_overflow_trace else 660 if (HERE/'skill_description_trace.flag').exists() else 600 if animation_watch or direction_watch or market_crash_watch else 90)
    minimum=time.monotonic()+(60 if mall_probe else 85 if feature_trace else 12 if equipment_trace or geometry_trace else 0)
    while time.monotonic()<until and (len(done)<2 or time.monotonic()<minimum):
        if market_crash_watch and (HERE/'market_crash_watch.stop').exists():
            done.update(('skills','items'));break
        time.sleep(.25)
finally:session.detach()
print(json.dumps({'output':str(target),'complete':sorted(done)}))
if len(done)!=2:raise RuntimeError('One or more resource snapshots incomplete; inspect output')

