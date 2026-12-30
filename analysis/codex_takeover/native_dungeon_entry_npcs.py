"""Exact offline dungeon entrance NPC policy, preserving original native types.

The original58D factory accepts resource NPC types1/2/3/4 and the interaction
path uses camp actions and original function resources, rather than type==1.
This replaces only an early offline service filter for the listed entrances.
It does not bypass arbitrary NPC/quest conditions or change client resources.
"""
from pathlib import Path
from functools import lru_cache
import copy,hashlib,json

HERE=Path(__file__).resolve().parent
RESOURCE=HERE/'static/dungeons/all_entry_world_resources.json'
ENTRY_TEMPLATES=(10105543,10112038,10114160,10140272,10160122,10907005,10907020,10908001,
    20021298,20110039,20111512,20111528,20112157,20181002,20184432,20185139,20185140,20185200,
    20188402,20251641,20252450,20254200,20255500,20256200,20257999,20259001,20260511,20901251)
HIDDEN_ENTRY=10140272
HIDDEN_EXPRESSION='return qs.IsQuestAccepted(17159)'

@lru_cache(maxsize=1)
def _data():
    data=json.loads(RESOURCE.read_text(encoding='utf-8'))
    if (data.get('schema')!='tianya-all-original-dungeon-entry-world-resources' or data.get('version')!=1
            or set(map(int,data['native_definitions']))!=set(ENTRY_TEMPLATES)):
        raise ValueError('Complete original28-entry native definitions required')
    return data

def entry_definition_policy(definition,map_id,instance_id):
    """None for unrelated NPCs; exact scoped decision for original entrances.

    Caller keeps ordinary legacy service checks for None. A false decision for
    a listed entrance must not fall back to generic permissive spawning.
    Physical height, current scene ownership and talk distance remain external.
    """
    template=definition.get('id') if isinstance(definition,dict) else None
    if type(template)is not int or template not in ENTRY_TEMPLATES:return None
    data=_data();expected=data['native_definitions'][str(template)];reasons=[]
    if type(map_id)is not int or type(instance_id)is not int:reasons.append('original_world_instance_integers_required')
    if any(definition.get(field)!=expected.get(field) for field in ('id','type','avatar_id','selectable','hide_condition')):
        reasons.append('original_native_definition_changed')
    if expected['type'] not in (1,2,3,4) or not expected.get('avatar_id') or not expected.get('selectable'):
        reasons.append('unsupported_original_resource_shape')
    choices=[row for row in data['candidates'] if row['map_id']==map_id and row['npc']['instance_id']==instance_id
        and row['npc']['template_id']==template]
    if len(choices)!=1:reasons.append('missing_or_nonunique_original_entry_point')
    else:
        chosen=choices[0]
        reasons.extend(r for r in chosen['blocking_reasons'] if r!='native_definition_is_not_an_unconditional_selectable_service_NPC')
        binding=chosen['npc'].get('bound_designer')
        if not binding or binding['status']!='exact_original_path_hash_match' or binding['map_id']!=map_id:
            reasons.append('original_world_asset_point_not_verified')
    hidden=expected.get('hide_condition') or ''
    hide_override=template==HIDDEN_ENTRY and hidden==HIDDEN_EXPRESSION
    if hidden and not hide_override:reasons.append('unmodeled_original_hide_predicate')
    return dict(allowed_spawn=not reasons,template_id=template,native_type=expected['type'],world_map_id=map_id,
        instance_id=instance_id,blockers=sorted(set(reasons)),
        policy='original_template_and_type_at_exact_original_entry_point',
        original_type_unchanged=True,client_hide_expression_unchanged=True,
        offline_server_hide_filter_override=hide_override,
        hide_override_scope='only original TuJiaoJiao dungeon entrance; no story system; user-authorized offline display rule' if hide_override else None,
        interaction_policy='original camp-action TALK plus original NpcFuncEntry; own scene/visibility/distance required',
        source=data['native_definition_sources'][str(template)])

def expanded_world_catalog(*,verify_sources=True):
    """WorldNpcs.catalog-compatible resources with24 current original entrances.

    Production WorldNpcs must use entry_definition_policy instead of its old
    unconditional type1 filter. This function alone does not modify that code.
    Merge using build_all_entry_world.merge_world_catalog before scene_ready.
    """
    from static.dungeons.build_all_entry_world import load_world_catalog
    worlds=load_world_catalog(verify_sources=verify_sources);data=_data()
    for candidate in data['candidates']:
        row=candidate['npc'];template=row['template_id'];mid=candidate['map_id']
        definition=data['native_definitions'][str(template)]
        decision=entry_definition_policy(definition,mid,row['instance_id'])
        if not decision['allowed_spawn']:continue
        manifest,functions=worlds[mid]
        if not any(p['instance_id']==row['instance_id'] for p in manifest['npcs']):manifest['npcs'].append(copy.deepcopy(row))
        manifest['definitions'][str(template)]=copy.deepcopy(definition)
        manifest['excluded']=[r for r in manifest['excluded'] if r['template_id']!=template or r['instance_id']!=row['instance_id']]
        manifest.setdefault('offline_entry_policy',[]).append(decision)
    return worlds

def merge_expanded_world_catalog(existing,*,verify_sources=True):
    """Detached24-point merge, preserving existing shops and original menus."""
    from static.dungeons.build_all_entry_world import merge_world_catalog
    extra=expanded_world_catalog(verify_sources=verify_sources)
    for mid,(manifest,_) in extra.items():
        if mid not in existing:continue
        old={r['instance_id']:r for r in existing[mid][0]['npcs']}
        for row in manifest['npcs']:
            previous=old.get(row['instance_id'])
            if previous is None:continue
            before=previous.get('bound_designer');after=row.get('bound_designer')
            if before and after and any(before.get(field)!=after.get(field) for field in
                    ('map_id','root_dir','config_subdir','original_designer_path','path_hash','sha256')):
                raise ValueError('Conflicting original entry point source')
    return merge_world_catalog(existing,extra)

if __name__=='__main__':
    data=_data();worlds=expanded_world_catalog()
    catalog=json.loads((HERE/'static/dungeons/all_entry_catalog.json').read_text(encoding='utf-8'))
    loaded={r['template_id'] for manifest,_ in worlds.values() for r in manifest['npcs']}
    covered={mid for route in catalog['npc_routes'] if route['npc_template_id'] in loaded for mid in route['target_map_matches']}
    visible=[e['map_id'] for e in catalog['entries'] if e['scope']['in_latest_UI']]
    policies=[]
    for template in ENTRY_TEMPLATES:
        original=data['native_definitions'][str(template)]
        points=[r for r in data['candidates'] if r['npc']['template_id']==template]
        policies.append(dict(template_id=template,native_type=original['type'],name=original['name'],
            original_definition=copy.deepcopy(original),
            points=[entry_definition_policy(original,r['map_id'],r['npc']['instance_id']) for r in points],
            gap='no_retained_original_point' if not points else None))
    result=dict(schema='tianya-exact-offline-dungeon-entry-npc-policy',version=1,
        source_resource='static/dungeons/all_entry_world_resources.json',
        source_resource_sha256=hashlib.sha256(RESOURCE.read_bytes()).hexdigest(),
        evidence=dict(factory='static/dungeons/entry_npc_factory_interact_native.txt',
            interaction='static/dungeons/entry_npc_interaction_gates_native.txt',
            spawn='static/dungeons/entry_npc_types_native.txt'),
        summary=dict(whitelisted_templates=len(ENTRY_TEMPLATES),spawnable_points=sum(len(m['npcs']) for m,_ in worlds.values()),
            worlds=len(worlds),latest_UI_maps_with_exact_spawnable_NPC=sum(mid in covered for mid in visible),
            latest_UI_maps_without_NPC_route=[mid for mid in visible if mid not in covered]),
        policies=policies,worlds={str(mid):dict(manifest=m,functions=f) for mid,(m,f) in worlds.items()},
        integration='Use entry_definition_policy in WorldNpcs selection, preserving all resource types. Merge expanded_world_catalog before scene_ready; no global type or condition bypass.')
    (HERE/'static/dungeons/expanded_entry_npc_resources.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result['summary'],ensure_ascii=False))
