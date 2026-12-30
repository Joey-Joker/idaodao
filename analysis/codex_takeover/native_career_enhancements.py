"""Selected-only original Knack scalar adapter and pure combo material access.

This module has no timers, game packets, persistence, resource gains or state
engine. Its arithmetic/order is an explicit offline reconstruction; original
fixed numeric operands, field enums and source rows are retained separately.
"""
from pathlib import Path
from functools import lru_cache
import copy,hashlib,json,math,struct

PATH=Path(__file__).resolve().parent/'static/combat/career_enhancement_resources.json'
POLICY='offline-selected-knack-original-scalar-v1'
FIELD_PREFIX={1:'cast_length',4:'life_damage_value',5:'life_damage_factor',6:'life_damage_param',
              23:'cast_group_param',30:'select_method',36:'select_range'}

@lru_cache(maxsize=1)
def resources():
    data=json.loads(PATH.read_text('utf8'))
    if data.get('schema')!='original-career-enhancement-materials-v1'or len(data['definitions'])!=325:raise ValueError('Invalid original enhancement material')
    return data

def source_check():
    root=Path(__file__).resolve().parent
    for path,stamp in resources()['sources'].items():
        raw=(root/path).read_bytes()
        if len(raw)!=stamp['bytes']or hashlib.sha256(raw).hexdigest()!=stamp['sha256']:raise ValueError('Enhancement original source changed '+path)
    return True

def selected_plan(profile,skill_id):
    """Requires composed committed decorator IDs; never supplies a choice."""
    data=resources();groups=profile.get('_knack_deco_groups',[]);career=profile['id'];decos=data['knack']
    if type(groups)not in(list,tuple)or len(groups)!=len(set(groups)):raise ValueError('Invalid selected Knack groups')
    row=next((r for r in profile['resources']['rows']if r['id']==skill_id),None)
    if row is None:raise ValueError('Skill absent from current profile')
    group=str(row['group_at8']);ops=[];unsupported=[];behavior=[];ids=[]
    committed=set(profile.get('deco_ids',[]))
    for gid in groups:
        if type(gid)is not int or str(gid)not in decos['groups']:raise ValueError('Unknown selected Knack group')
        meta=decos['server_meta'][str(gid)]
        if meta['career']!=career:raise ValueError('Selected Knack belongs to another career')
        expanded=decos['groups'][str(gid)]
        if not set(expanded)<=committed:raise ValueError('Selected Knack not in composed committed decorator set')
        if meta.get('behavior_override')and group in meta['target_skill_groups']:behavior.append(copy.deepcopy(meta['behavior_override']))
        for did in expanded:
            d=decos['definitions'][str(did)]
            if d['scope']!=0 or group not in d['level_group_ids']:continue
            ids.append(did)
            for field in d['fields']:
                if field in FIELD_PREFIX and d['type']in(0,1,2):
                    ops.append(dict(row_id=did,group_id=gid,priority=d['priority'],field=field,
                        prefix_name=FIELD_PREFIX[field],operation=('add','multiply','replace')[d['type']],
                        value=d['numeric_prefix'][FIELD_PREFIX[field]],sources=d['sources']))
                else:unsupported.append(dict(row_id=did,field=field,type=d['type'],reason='Original scalar/trailing callback not decoded by this adapter'))
    ops.sort(key=lambda r:(r['priority'],r['row_id'],r['field']))
    if ops and profile.get('_description_semantics_enabled')is True:
        from native_career_description_overrides import filter_scalar_operations
        ops=filter_scalar_operations(profile,row,ops)['operations']
    from legacy_longzhu_effects import scalar_operations as legacy_operations
    legacy=legacy_operations(profile,row)
    ops=sorted([*ops,*legacy],key=lambda r:(r['priority'],r['row_id'],r['field']))
    ids.extend(op['row_id']for op in legacy)
    return dict(policy=POLICY,skill_id=skill_id,physical_row_ids=sorted(set(ids)),scalar_operations=ops,
        unsupported_fields=unsupported,behavior_overrides=behavior,
        unapplied_scalar_fields=sorted({op['field']for op in ops if op['field']==23}),
        differences=['Offline arithmetic: ADD base+operand, MUL base*operand, REPLACE operand; priority/physical-ID ascending.',
            'Only explicit current selected Knack groups are applied. Remaining original fields/callbacks remain unsupported.',
            'Nonnegative scalar clamp and integer truncation are offline bounds; no original server rounding claim.'])

def apply_scalar(base,operations,field):
    if type(base)not in(int,float)or not math.isfinite(base):raise ValueError('Invalid scalar baseline')
    value=base
    for op in operations:
        if op['field']!=field:continue
        n=op['value']
        if type(n)not in(int,float)or not math.isfinite(n):raise ValueError('Invalid original scalar operand')
        if op['operation']=='add':value+=n
        elif op['operation']=='multiply':value*=n
        elif op['operation']=='replace':value=n
        else:raise ValueError('Unsupported scalar operation')
    if not math.isfinite(value)or abs(value)>2**31-1:raise ValueError('Derived scalar native bound')
    return max(0,value)

def _apply_row_operations(row,ops):
    f32=lambda w:struct.unpack('<f',struct.pack('<I',w&0xffffffff))[0]
    word=lambda v:struct.unpack('<I',struct.pack('<f',v))[0]
    for field,index in((1,23),(4,25),(5,26),(6,27)):
        if not any(op['field']==field for op in ops):continue
        base=struct.unpack('<i',struct.pack('<I',row['words'][index]&0xffffffff))[0]if field==4 else f32(row['words'][index])
        value=apply_scalar(base,ops,field)
        row['words'][index]=int(value)&0xffffffff if field==4 else word(value)
    for field,key in((30,'method'),(36,'range')):
        if any(op['field']==field for op in ops):
            value=apply_scalar(row['selection'][key],ops,field)
            row['selection'][key]=int(value)if field==30 else value
    return row

def enhance_profile(profile):
    """Pure idempotent row copy after owned selection composition.

    Changes only derived scalar words and selection. Original raw_hex/hash,
    learned/script permissions, passive IDs and all primary/fight stats stay
    intact. Switching a page restores retained base rows before recomputing.
    """
    out=copy.deepcopy(profile);old=out.pop('_career_enhancement',{})
    bases=old.get('original_rows',{})
    restored=[]
    for r in out['resources']['rows']:
        row=copy.deepcopy(bases.get(str(r['id']),r))
        if '_knack_semantics'in row:row=copy.deepcopy(row['_knack_semantics']['original_row'])
        restored.append(row)
    out['resources']['rows']=restored
    original={};plans=[]
    for r in out['resources']['rows']:
        plan=selected_plan(out,r['id']);ops=plan['scalar_operations']
        if not ops:continue
        original[str(r['id'])]=copy.deepcopy(r);plans.append(plan)
        _apply_row_operations(r,ops)
        r['_derived_knack_policy']=POLICY
    out['_career_enhancement']=dict(policy=POLICY,selected_groups=list(out.get('_knack_deco_groups',[])),
        original_rows=original,plans=plans,source_sha256=hashlib.sha256(PATH.read_bytes()).hexdigest())
    from native_knack_semantics import overlay
    out['resources']['rows']=[overlay(out,row)for row in out['resources']['rows']]
    return out

def enhance_entry_leaf(profile,entry,child):
    """Pure offline root-scalar projection onto an already authorized leaf row.

    Original selection does not establish original parent->child inheritance.
    This policy is explicit; exact same physical row/field is never applied
    again if the composed profile already applied it directly to the leaf.
    No learned permission, callback, attack grant or dispatch is produced.
    """
    if type(entry)is not int or entry not in profile['skills']:raise ValueError('Learned root entry required')
    if type(child)is int:
        child=next((r for r in profile['resources']['rows']if r['id']==child),None)
    if type(child)is not dict or type(child.get('id'))is not int:raise ValueError('Original authorized leaf row required')
    row=copy.deepcopy(child);prior=row.pop('_entry_inherited_scalar',None)
    if prior:row=copy.deepcopy(prior['original_row'])
    if row['id']==entry:return row
    plan=selected_plan(profile,entry);rootops=[op for op in plan['scalar_operations']if op['field']in(1,4,5,6,30,36)]
    if not rootops:return row
    if profile.get('_knack_deco_groups')and '_career_enhancement'not in profile:raise ValueError('Selected scalar profile must be composed before leaf projection')
    index={r['id']:r for r in profile['resources']['rows']};seen=set();pending=[entry]
    while pending:
        sid=pending.pop()
        if sid in seen:continue
        seen.add(sid)
        if len(seen)>2048:raise ValueError('Original entry closure bound')
        pending.extend(index.get(sid,{}).get('subSkills',{}).get('values',[]))
        material=resources()['definitions'].get(str(sid),{})
        for f in material.get('functions',{}).get('LogicFunc',{}).get('frames',[]):
            for op in f['operations']:
                a=op['arguments']
                if op['name']=='CastSkill'and len(a)>2 and a[2].isdigit():pending.append(int(a[2]))
    if row['id']not in seen:raise ValueError('Leaf absent from original declared/compiled entry closure')
    applied={(op['row_id'],op['field'])for p in profile['_career_enhancement']['plans']if p['skill_id']==row['id']for op in p['scalar_operations']}
    inherit=[op for op in rootops if(op['row_id'],op['field'])not in applied]
    if not inherit:return row
    original=copy.deepcopy(row);_apply_row_operations(row,inherit)
    row['_entry_inherited_scalar']=dict(policy='offline-selected-entry-scalar-to-authorized-leaf-v1',entry=entry,
        operations=copy.deepcopy(inherit),original_row=original,
        differences=['Original same-row/field direct child projection deduplicated.',
            'Root-to-leaf inheritance is offline policy, not a recovered native formula.'])
    return row

def skill_material(skill_id):
    data=resources();row=data['definitions'].get(str(skill_id))
    if row is None:raise ValueError('No captured full entry conditions for skill')
    return copy.deepcopy(dict(row=row,timing=data['behavior_timings'].get(str(row['behavior']),[]),
        motion=data['motion_metadata'].get(str(row['behavior'])),
        actions=[r for r in data['conditional_actions']if r['skill']==skill_id]))

def buff_material(buff_id):
    data=resources()
    from native_shared_buff_resources import material
    out=material(buff_id)
    if out['definition']is None and str(buff_id)in data['buff_definitions']:
        out['definition']=copy.deepcopy(data['buff_definitions'][str(buff_id)]);out['definition_captured']=True
        out['definition_source_kind']='previous_original_enhancement_capture'
    else:out['definition_source_kind']='shared_complete_original_capture'if out['definition']is not None else'uncaptured'
    out['original_addbuff_calls']=copy.deepcopy(data['addbuff_literals'].get(str(buff_id),[]))+out['original_addbuff_calls']
    return out

def combo_plan(profile,entry):
    """Original group/SN association, no state transitions or skill grants."""
    combo=resources()['numbered_combos'].get(str(entry))
    if not combo or combo['career']!=profile['id']or entry not in profile['skills']:raise ValueError('No learned numbered combo for this career')
    return copy.deepcopy(combo)

def combo_window(profile,skill_id,*,default_ms=2000,maximum_ms=5000):
    """Pure declared offline window; never mistakes its value for animation.

    Native CastGroupParam numeric unit/terminal sentinel semantics are unknown.
    Finite positive values up to maximum_ms are interpreted as milliseconds by
    this offline policy. Zero/negative/large sentinels use the explicit default.
    Original selected CastGroupParam numeric decorators are included exactly.
    """
    if type(default_ms)is not int or type(maximum_ms)is not int or not 1<=default_ms<=maximum_ms<=10000:raise ValueError('Bounded offline combo window required')
    row=resources()['definitions'].get(str(skill_id))
    if not row or row['group']['type']!=2:raise ValueError('No original numbered COMBO row')
    plan=selected_plan(profile,skill_id);raw=row['group']['parameter']
    effective=apply_scalar(raw,plan['scalar_operations'],23)
    valid=0<effective<=maximum_ms
    return dict(milliseconds=effective if valid else default_ms,original_parameter=raw,decorated_parameter=effective,
        used_default=not valid,policy='offline-original-combo-parameter-as-bounded-ms-v1',
        original_unit_proved=False,animation_duration=False)
