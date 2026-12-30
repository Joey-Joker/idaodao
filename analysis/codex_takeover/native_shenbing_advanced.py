"""Source-bound Shenbing skill decorators for the existing offline calculator.

Recovered scalar, PreCast and category effects are executable here. Unknown
effects fail closed; native1B8 alone is not counted as server execution.
"""
from pathlib import Path
from functools import lru_cache
import copy,json,math,struct
from deco_protocol import merge_deco_ids
from native_shenbing_catalog import default_catalog

ROOT=Path(__file__).resolve().parent
POLICY='offline-shenbing-original-decorators-v1'
DAMAGE_FIELDS={4:('m_nLifeDamageValue','life_damage_value'),
               5:('m_fLifeDamageFactor','life_damage_factor'),
               6:('m_fLifeDamageParam','life_damage_param')}
DAMAGE_IDS=frozenset((251021137,251021138,251021139,251021140))

class AdvancedRejected(ValueError):pass

@lru_cache(maxsize=1)
def resources():
    data=json.loads((ROOT/'static/shenbing/advanced_effect_catalog.json').read_bytes())
    if data.get('schema')!='original-shenbing-advanced-effects-v1':raise AdvancedRejected('original_decorator_catalog_required')
    return data['resources']

def _ids(values):
    if not isinstance(values,(tuple,list))or len(values)>256:raise AdvancedRejected('decorator_count')
    if any(type(v)is not int or not 0<v<2**31 for v in values)or len(set(values))!=len(values):raise AdvancedRejected('decorator_IDs')
    return tuple(values)

def owned_decorators(progress,*,base=(),catalog=None):
    """Current-level links, not cumulative old ranks; retain other real sources."""
    catalog=catalog or default_catalog();catalog._validate_known_progress(progress)
    ids=[]
    for sid,row in progress['rows'].items():
        ids.extend(catalog.levels[sid,row['level']].get('m_nSkillDecoIdArray',()))
        for zid,child in row['zhiliao'].items():
            ids.extend(catalog.child_levels[zid,child['level']].get('m_nSkillDecoIdArray',()))
    return merge_deco_ids(base,ids)

def supported(deco_ids):
    """Capabilities of this module, not client display support or future intent."""
    return set(_ids(deco_ids))<=DAMAGE_IDS

def capability_report(deco_ids,*,allow_original_empty=False,penetration_policy=None):
    """Describe required execution paths without treating source gaps as zero."""
    paths={'damage_multiplier':'damage','cast_length':'entry',
           'append_precast':'entry','append_categories':'entry'}
    report={}
    for sid in _ids(deco_ids):
        row=resources().get(str(sid));kind=row.get('effect_kind')if row else 'unknown'
        is_empty=kind=='empty_original_precast'
        supported=kind in paths or is_empty and allow_original_empty
        entry=dict(kind=kind,supported=supported,path=paths.get(kind),
            complete_original_client_rule=kind in paths or is_empty,
            original_server_execution_recovered=False,
            executable_source_callback_or_scalar=kind in paths,
            explicit_empty_policy=is_empty and bool(allow_original_empty))
        if kind=='penetration_without_client_dispatch':
            from native_shenbing_advanced_penetration import capability
            local=capability(penetration_policy)
            entry.update(supported=local['local_targeting_executable'],path='local_targeting'if local['local_targeting_executable']else None,
                local_reconstruction=local)
        if is_empty:entry['effect']='no_original_client_change; no invented missing server callback'
        report[sid]=entry
    return report

def entry_behavior_override(row,overrides):
    """Resolve only audited Shenbing append order; retain unrelated conflict guard.

    Native370A010 appends frames and Common's original operation adapter writes
    the selected behavior in order. At rank32,121 and123 intentionally overlap
    while mounted. The higher appended123 wins. Do not globally relax Entry's
    guard for unrelated source callbacks.
    """
    if not isinstance(overrides,(list,tuple))or any(type(v)is not int or v<=0 for v in overrides):
        raise AdvancedRejected('invalid_original_behavior_overrides')
    if not overrides:return None
    if len(set(overrides))==1:return overrides[0]
    tag=row.get('_shenbing_semantics',{})
    if tag.get('policy')!=POLICY or not {251021121,251021123}<=set(tag.get('applied',())):
        raise AdvancedRejected('Original mutually active behavior overrides')
    # Exact captured rank32 choices, with121 before123. This cannot authorize
    # any other conflicting career/native operation.
    if tuple(overrides)not in((2101201,2101313),(2101301,2101314)):
        raise AdvancedRejected('unreviewed_shenbing_behavior_conflict')
    return overrides[-1]

def entry_categories(row,*,fixed=False):
    """Broad Category includes the native+10 vector; Category1..4 remain fixed slots."""
    if 'fixed_categories' in row:
        base=tuple(row['fixed_categories'])
        if len(base)!=4:raise AdvancedRejected('original_skill_categories_required')
    else:
        words=row.get('words',())
        if len(words)<15:raise AdvancedRejected('original_entry_row_required')
        base=tuple(words[11:15])
    extra=tuple(row.get('additional_categories',()))
    if not fixed and row.get('id')in(20201200,20201204):
        from fashion_youyu_categories import additional
        extra=additional(row)
    if not fixed:
        from fashion_source_categories import additional
        original=additional(row)
        if original is not None:
            extra=original
            for sid in row.get('_shenbing_semantics',{}).get('applied',()):
                deco=resources()[str(sid)]
                if deco['effect_kind']=='append_categories':extra+=tuple(deco['appended_categories'])
    if any(type(v)is not int or v<0 for v in base+extra):raise AdvancedRejected('original_skill_categories_required')
    return base if fixed else tuple(dict.fromkeys(base+extra))

def matches(row,skill_group,skill_categories=()):
    if type(skill_group)is not int or skill_group<1:raise AdvancedRejected('original_skill_group_required')
    if any(type(v)is not int or v<0 for v in skill_categories):raise AdvancedRejected('original_skill_categories_required')
    if row['scope']==0:
        groups=row['level_group_ids']
        if any(not isinstance(v,str)or not v.isdecimal()for v in groups):raise AdvancedRejected('decorator_group_definition')
        return str(skill_group)in groups
    if row['scope']==1:
        # 370B12C..152 reads row+78, NOT the +48 LevelGroupID string list.
        return bool(set(row['skill_categories'])&set(skill_categories))
    raise AdvancedRejected('decorator_scope')

def _f32(value):
    if type(value)not in(int,float)or not math.isfinite(value):raise AdvancedRejected('invalid_decorator_scalar')
    try:out=struct.unpack('<f',struct.pack('<f',value))[0]
    except (OverflowError,struct.error)as error:raise AdvancedRejected('decorator_scalar_overflow')from error
    if not math.isfinite(out):raise AdvancedRejected('decorator_scalar_overflow')
    return out

def decorate_node(node,deco_ids,*,skill_group,skill_categories=(),policy=POLICY,data=None):
    """Return detached original damage fields with exact current-rank multipliers.

    Caller resolves group/categories from the SAME original SkillData record,
    and feeds the returned node into native_dungeon_damage.quote_attack before
    HP/CAS/rewards. This does not multiply final damage again after defense.
    Current offline policy keeps f32 fractional coefficients until the existing
    calculator's final truncation; it does not claim the missing server order.
    """
    if policy!=POLICY:raise AdvancedRejected('unsupported_policy')
    ids=_ids(deco_ids);definitions=resources()if data is None else data
    if type(node)is not dict or type(node.get('fields'))is not dict:raise AdvancedRejected('original_damage_node_required')
    if node.get('_shenbing_decorated'):raise AdvancedRejected('fresh_damage_node_required')
    output=copy.deepcopy(node);applied=[];irrelevant=[]
    for sid in ids:
        row=definitions.get(str(sid))
        if row is None or row.get('id')!=sid:raise AdvancedRejected('unknown_original_decorator_'+str(sid))
        if not matches(row,skill_group,skill_categories):irrelevant.append(sid);continue
        if sid not in DAMAGE_IDS or row['type']!=1 or set(row['fields'])!=set(DAMAGE_FIELDS):
            raise AdvancedRejected('unimplemented_decorator_'+str(sid))
        for field in row['fields']:
            key,literal=DAMAGE_FIELDS[field]
            if key not in output['fields']:raise AdvancedRejected('original_damage_field_missing_'+key)
            current=output['fields'][key];factor=row[literal]
            if type(current)not in(int,float)or current<0:raise AdvancedRejected('invalid_original_damage_coefficient')
            if type(factor)not in(int,float)or factor<0:raise AdvancedRejected('invalid_original_decorator_multiplier')
            value=_f32(_f32(current)*_f32(factor))
            if field==4:
                # Original3709EC1..ED5 converts signed int->f32, multiplies,
                # cvttss2si back to signed int. Factors/params remain f32.
                if not -2**31<=value<2**31:raise AdvancedRejected('decorated_flat_damage_overflow')
                value=int(value)
            output['fields'][key]=value
        applied.append(sid)
    output['_shenbing_decorated']=dict(policy=policy,applied=applied,irrelevant=irrelevant,
        original_group=skill_group,original_categories=list(skill_categories))
    return output

def decorate_entry_row(row,deco_ids,*,policy=POLICY,allow_original_empty=False):
    """Overlay original scalar words/PreCast/category vector on an Entry row.

    Preserve immutable original raw_hex/hash and mark all derived words. This
    follows the existing Knack adapter convention. Scalar words drive actual
    damage/delay; original PreCast frames use Entry's shared predicate/Buff
    ledger and behavior override, never a new timer/permission authority.
    """
    if policy!=POLICY:raise AdvancedRejected('unsupported_policy')
    if type(row)is not dict or len(row.get('words',()))<32:raise AdvancedRejected('original_entry_row_required')
    if row.get('_shenbing_semantics'):raise AdvancedRejected('fresh_entry_row_required')
    definitions=resources();ids=_ids(deco_ids);out=copy.deepcopy(row);w=out['words']
    from fashion_source_categories import additional as original_categories
    original_extra=original_categories(row)
    if original_extra is not None:out['additional_categories']=list(original_extra)
    group=row.get('group_at8',w[2]);categories=list(w[11:15])+list(out.get('additional_categories',()))
    applied=[];empty=[]
    for sid in ids:
        d=definitions.get(str(sid))
        if d is None:raise AdvancedRejected('unknown_original_decorator_'+str(sid))
        if not matches(d,group,categories):continue
        kind=d['effect_kind']
        if kind=='damage_multiplier':
            source=dict(fields={key:(struct.unpack('<i',struct.pack('<I',w[index]))[0]if field==4 else struct.unpack('<f',struct.pack('<I',w[index]))[0])
                for field,(key,index)in {4:('m_nLifeDamageValue',25),5:('m_fLifeDamageFactor',26),6:('m_fLifeDamageParam',27)}.items()})
            modified=decorate_node(source,[sid],skill_group=group,policy=policy)['fields']
            for field,(key,index)in {4:('m_nLifeDamageValue',25),5:('m_fLifeDamageFactor',26),6:('m_fLifeDamageParam',27)}.items():
                value=modified[key];w[index]=(value&0xffffffff)if field==4 else struct.unpack('<I',struct.pack('<f',value))[0]
        elif kind=='cast_length':
            if d['fields']!=[1]or d['type']!=0:raise AdvancedRejected('unreviewed_cast_length_decorator')
            original=struct.unpack('<f',struct.pack('<I',w[23]))[0]
            value=max(0.,_f32(original+d['cast_length']))
            w[23]=struct.unpack('<I',struct.pack('<f',value))[0]
        elif kind=='append_precast':
            if d['fields']!=[68]or d['type']!=3:raise AdvancedRejected('unreviewed_precast_decorator')
            target=out['functions'].setdefault('PreCastFunc',dict(null=True,frames=[]))
            target['frames'].extend(copy.deepcopy(d['functions']['PreCast']['frames']));target['null']=not bool(target['frames'])
        elif kind=='append_categories':
            if d['fields']!=[79]or d['type']!=3:raise AdvancedRejected('unreviewed_category_decorator')
            # Native Category1..4 remain fixed; +140 appends to +10 vector.
            out['additional_categories']=list(dict.fromkeys([*out.get('additional_categories',()),*d['appended_categories']]))
            categories=list(w[11:15])+out['additional_categories']
        elif kind=='empty_original_precast'and allow_original_empty:
            empty.append(sid)
        else:raise AdvancedRejected('unimplemented_decorator_'+str(sid))
        applied.append(sid)
    out['_shenbing_semantics']=dict(policy=policy,applied=applied,empty_original_callbacks=empty,
        original_row=copy.deepcopy(row),cast_length_unit='original_ms',
        category_note='additional_categories is a vector; never overwrite Category1..4 slots')
    return out

def decorate_catalog(catalog,deco_ids,*,metadata,policy=POLICY,data=None):
    """Decorate known metadata nodes; require metadata for every catalog node.

    Metadata is {skillID:{group_id, categories}} from audited current SkillData.
    Refusing missing metadata avoids silently skipping a potentially matched
    child in a multi-skill damage graph. Shared input catalog is never mutated.
    """
    if type(catalog)is not dict or type(catalog.get('nodes'))is not dict or type(metadata)is not dict:
        raise AdvancedRejected('original_catalog_and_metadata_required')
    output=copy.deepcopy(catalog)
    for key,node in catalog['nodes'].items():
        info=metadata.get(key,metadata.get(int(key)))
        if type(info)is not dict:raise AdvancedRejected('original_skill_metadata_missing_'+str(key))
        output['nodes'][key]=decorate_node(node,deco_ids,skill_group=info['group_id'],
            skill_categories=info.get('categories',()),policy=policy,data=data)
    return output
