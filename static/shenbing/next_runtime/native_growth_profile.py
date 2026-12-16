"""Fresh offline character composition from original growth resources.

The server stacking algorithm is absent. Local policy: add original level
additional rows, then Shenbing expressions, then current cultivation flats;
convert each primary delta once using the original career coefficients.
"""
import copy,json,time
from decimal import Decimal,localcontext
from dataclasses import asdict
from pathlib import Path
from functools import lru_cache
from native_attribute_units import wire_precision
from additional_attributes import normalize,level_primary_source,normalize_node_attributes
from native_shenbing_profile import compose_profile as shenbing_profile,resources,PRIMES

ROOT=Path(__file__).resolve().parent/'static'

def derived(profile,primary):
    _,_,_,table,_,careers=resources();result=[Decimal(0)]*169
    career=careers[profile['id']]
    for i,name in enumerate(PRIMES):
        for key,coefficient in table['coefficients_by_career'][career][name].items():
            definition=table['attribute_definitions'].get('E_RES_'+key.upper())
            if not coefficient or Decimal(str(coefficient))==0:continue
            if definition is None:raise ValueError('Missing original primary derivation')
            index=int(definition['Id'])-1
            result[index]+=Decimal(str(primary[i]))*Decimal(str(coefficient))/wire_precision(index,definition['m_fPrecision'])
    return result

def apply_sources(base,sources):
    result=copy.deepcopy(base);p=[Decimal(0)]*6;f=[Decimal(0)]*169;score=Decimal(0);pve=Decimal(0)
    for row in sources:
        for i,v in enumerate(row['primary']):p[i]+=Decimal(str(v))
        for i,v in enumerate(row['fight']):f[i]+=Decimal(str(v))
        score+=Decimal(str(row.get('explicit_rating',0)))
        pve+=Decimal(str(row.get('explicit_pve_rating',0)))
    d=derived(base,p)
    original=list(base.get('primary_cache',base['primary']))+[0]*8
    result['primary']=[int(Decimal(original[i])+p[i]) for i in range(6)]
    result['primary_cache']=[*result['primary'],original[6]+int(score),original[7]+int(pve)]
    result['fight']=[int(Decimal(v)+f[i]+d[i]) for i,v in enumerate(base['fight'])]
    if any(not -2**31<=v<2**31 for v in [*result['primary_cache'],*result['fight']]):raise ValueError('Growth attribute overflow')
    result['powers'][0]=result['fight'][0];result['powers'][1]=result['fight'][1]
    return result

def cultivation_sources(progress,equipped=()):
    import xinfa_attributes,jingmai_catalog,jingmai_gems,native_jingwei_catalog
    sources=[];xinfa=progress.get('xinfa',{});jingmai=progress.get('jingmai',{})
    for source in xinfa_attributes.sources(xinfa,jingmai)['sources']:
        weight=source['weight']
        if 'attr_id' in source:sources.append(normalize(source['attr_id'],scale=weight,source_kind='xinfa_'+source['source']))
        elif 'raw_attributes' in source:sources.append(normalize_node_attributes(source['raw_attributes'],scale=weight,source_key='xinfa_nodes:'+str(source['slot'])))
        else:
            p=source['primary'];sources.append(dict(primary=[int(Decimal(str(v))*Decimal(weight)) for v in p[:6]],fight=[0]*169,explicit_rating=int(Decimal(str(p[6]))*Decimal(weight))))
    sources.append(normalize_node_attributes(jingmai_catalog.attributes(jingmai),source_key='jingmai_nodes'))
    sources.append(normalize_node_attributes(jingmai_gems.attributes(jingmai),source_key='jingmai_gems'))
    for aid in native_jingwei_catalog.base_skills(progress.get('jingwei',{})):
        sources.append(normalize(aid,source_kind='jingwei_piece'))
    from native_lingshi_catalog import tables,validate_template_item
    entries={int(r['iEntryId']):r for r in tables()['LingshiEntryTable']}
    for item in equipped:
        extension=getattr(item,'lingshi',None)
        if extension is None:continue
        validate_template_item(item.template_id,extension)
        sources.append(normalize(extension['main_attr'],scale=1+extension['refine']/1000,source_kind='lingshi_main'))
        for entry in extension['entries']:
            sources.append(normalize(int(entries[entry['id']]['iAttrId']),scale=1+entry['refine']/1000,source_kind='lingshi_entry'))
    from lingshi_features import feature_effect_ids
    for aid in feature_effect_ids(progress.get('lingshi',{}),[asdict(item) for item in equipped]):
        sources.append(normalize(aid,source_kind='lingshi_feature'))
    return sources

@lru_cache(maxsize=1)
def heart_metadata():
    return json.loads((ROOT/'xinfa/skill_metadata_runtime.json').read_text(encoding='utf-8'))['rows']

def compose_profile(base,state,*,cultivation=None,shenbing=None,equipped=None,identity=None,music_now_ms=None):
    if base.get('_growth_composed') or base.get('_shenbing_composed'):raise ValueError('Growth composition requires fresh career profile')
    progress=state.cultivation if cultivation is None else cultivation
    weapon=state.shenbing if shenbing is None else shenbing
    level=level_primary_source(base['id'],base['level'])
    enhanced=apply_sources(base,[level]);profile=shenbing_profile(enhanced,weapon)
    worn=state.equipped if equipped is None else equipped
    sources=cultivation_sources(progress,worn)
    from equipment_attributes import sources as equipment_sources
    from equipment_state import active_container
    sources.extend(equipment_sources(worn,base['id'],base['level'],active_container=active_container(progress.get('equipment',{}))))
    identity_progress=getattr(state,'identity',{}) if identity is None else identity
    identity_core=identity_progress.get('core',{})
    identity_mods=None;rating_sources=list(sources)
    if any(r.get('talents') for r in identity_core.get('identities',())):
        from identity_effects import compose_sources
        identity_mods=compose_sources(identity_core)
        sources.extend(identity_mods['sources']);rating_sources.extend(identity_mods['rating_sources'])
    # Completed solo performances are temporary role leases. Project them into
    # this profile once; they never become permanent growth/rating input.
    music_gain=identity_progress.get('activities',{}).get('music_local_gain')
    if music_gain:
        from identity_music_local_gain import for_scene
        now_ms=int(time.time()*1000) if music_now_ms is None else music_now_ms
        music=for_scene(music_gain,actor=music_gain['actor'],scene='profile-composition',now_ms=now_ms)
        sources.extend(music['sources'])
    profile=apply_sources(profile,sources)
    from xinfa_skills import equipped_skills
    learned=equipped_skills(progress.get('xinfa',{}))
    if learned or identity_mods:
        from native_skill_entries import entries_for_skills
        _,effects,*_=resources()
        rows=[*profile['resources']['rows'],*heart_metadata()]
        identity_skills=identity_mods['skills'] if identity_mods else []
        if identity_skills:
            from identity_effects import metadata_rows,resources as identity_resources
            rows.extend(metadata_rows(identity_skills))
            effects={**effects,**identity_resources()['skills']}
        entries=entries_for_skills([*profile['skills'],*learned,*identity_skills],effect_skills=effects,career_resources={'rows':rows})
        profile['skills']=[e.skill_id for e in entries];profile['skill_entries']=[asdict(e) for e in entries]
        profile['resources']=dict(profile['resources'],rows=rows)
    profile['_growth_composed']=True
    profile['_growth_policy']='level-additional_then-shenbing_then-cultivation_primary-once-v1'
    profile['_growth_sources']=[dict(source_key=r.get('source_key'),row_id=r.get('row_id'),unresolved=r.get('unresolved_nonzero',[])) for r in [level,*sources]]
    # Skill decorators are distinct from learned skills and appearance FX.
    #1B8 replaces the full set; retain base sources and add owned hearts only.
    from native_longzhu import catalog as longzhu_catalog,records as longzhu_records
    from deco_protocol import merge_deco_ids
    hearts=longzhu_catalog().effects(longzhu_records(progress.get('longzhu',{}),base['id']),base['id'])
    if any(row['attr_ids'] for row in hearts):raise ValueError('Unresolved Longzhu stat source')
    from knack_state import active_deco_ids
    from native_knack_effects import expand_groups
    knack_groups=active_deco_ids(progress.get('knack',{}),base['id'],base['level'])
    knack=expand_groups(knack_groups)
    identity_deco=()
    if identity_core.get('identities'):
        from identity_effects import deco_ids
        identity_deco=deco_ids(identity_core)
    profile['deco_ids']=list(merge_deco_ids(base.get('deco_ids',()),*[row['deco_ids'] for row in hearts],knack,identity_deco))
    profile['_identity_deco_ids']=list(identity_deco)
    profile['_identity_active_skills']=identity_mods['active_pending'] if identity_mods else []
    profile['_knack_deco_ids']=knack
    profile['_knack_deco_groups']=knack_groups
    profile['_longzhu_effects']=hearts
    # Score only the original eligible Shenbing operations; combat effects
    # marked NotAffectZhanli remain in gameplay but never enter score inputs.
    scored=apply_sources(shenbing_profile(enhanced,weapon,rating_only=True),rating_sources)
    from native_ratings import make_basis,add_source
    profile['_rating_basis']=add_source(make_basis([0]*6,[0]*169),name='level-and-current-growth',primary=scored['primary'],
        fight=scored['fight'],gongli=scored['primary_cache'][6],zhanli=scored['primary_cache'][7])
    from native_ratings import ratings,apply_ratings
    # Numeric effects follow only committed, currently selected decorators.
    # This derives skill rows once; character statistics and learning remain
    # owned by their original composition paths.
    from native_career_enhancements import enhance_profile
    from native_offline_learning import decorate_profile
    from native_fusion import compose_profile as fusion_profile
    from skill_book_state import unlocked as book_unlocks
    learned=decorate_profile(enhance_profile(apply_ratings(profile,ratings(profile))),
                             known_unlocks=book_unlocks(getattr(state,'skill_books',{}),profile['id']))
    from native_shenbing_entry import profile_decorators
    from native_shenbing_active import project as project_shenbing_active
    return project_shenbing_active(profile_decorators(fusion_profile(learned,progress.get('fusion',{})),weapon),weapon)

def lingshi_power(profile,attr_ids):
    """Item score uses the same original career coefficients as character UI."""
    sources=[normalize(aid,source_kind='lingshi_score') for aid in attr_ids]
    return _item_source_power(profile,sources)

def _item_source_power(profile,sources):
    empty=copy.deepcopy(profile);empty['primary']=[0]*6;empty['primary_cache']=[0]*8
    empty['fight']=[0]*169;empty['powers']=[0]*15
    score_profile=apply_sources(empty,sources)
    score_profile['_rating_basis']={'policy':'source-aware-v1','primary':score_profile['primary'],
        'fight':score_profile['fight'],'gongli':score_profile['primary_cache'][6],'zhanli':score_profile['primary_cache'][7]}
    from native_ratings import ratings
    return ratings(score_profile)['gongli']

def lingshi_item_power(profile,template_id,extension):
    from native_lingshi_catalog import validate_template_item,tables
    validate_template_item(template_id,extension)
    entries={int(row['iEntryId']):row for row in tables()['LingshiEntryTable']}
    parts=[(extension['main_attr'],extension['refine'])]
    parts.extend((int(entries[part['id']]['iAttrId']),part['refine']) for part in extension['entries'])
    sources=[normalize(aid,scale=(1000+refine)/1000,source_kind='lingshi_item_score') for aid,refine in parts]
    return _item_source_power(profile,sources)
