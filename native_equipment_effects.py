"""实穿装备与已保存镇派淬炼共同提供技能和修饰。"""
from functools import lru_cache
from pathlib import Path
import copy,json,struct


@lru_cache(maxsize=1)
def resources():
    data=json.loads((Path(__file__).resolve().parent/'static/equipment/weapon_effects.json').read_bytes())
    if data['version']!=1:raise ValueError('Unsupported equipment effect resource version')
    return data


def validate_effects(row):
    """Validate actual effect vectors before allowing their attribute source."""
    raw=bytes.fromhex(row['raw_hex']);data=resources()['equipment'].get(str(row['id']))
    for name,field,offset in (('nDecoIDArray','decorators',0x428),('nSpellIDArray','spells',0x440),
            ('condition_spells','condition_spells',0x600),('condition_types','condition_types',0x618),('condition_params','condition_params',0x630)):
        begin,end=struct.unpack_from('<QQ',raw,offset)
        if begin==end:continue
        if data is not None and end-begin==4*len(data[field]):continue
        raise ValueError('Unresolved equipment '+name+' for item '+str(row['id']))


def project(profile,equipped,active_container,*,zhenpai=None):
    from equipment_attributes import select_equipment
    from native_skill_entries import entries_for_skills
    data=resources();granted=set();legacy={};decorators=set()
    for item in select_equipment(equipped,active_container):
        effect=data['equipment'].get(str(item.template_id))
        if effect:
            granted.update(effect['spells']);decorators.update(effect['decorators'])
        old=data['legacy'].get(str(item.template_id))
        if old:
            legacy[old['group']]=old
            if old['decorator']:decorators.add(old['decorator'])
    from native_zhenpai import effects as refinement_effects,resources as refinement_resources
    refinement=refinement_effects(zhenpai or {},profile['id'])
    refinement_data=refinement_resources()
    town_skill_ids=set(data['rank_skills'].values())
    granted.update(set(refinement['skills'])-town_skill_ids);decorators.update(refinement['decorators'])
    for r in refinement['rows']:
        # 已激活的部位独立提供镇派等级，旧装备与淬炼同组取最高阶。
        if r['group']not in legacy or r['level']>legacy[r['group']]['level']:legacy[r['group']]=r
    hidden_level=max((r['level']for r in [*legacy.values(),*refinement['rows']]if r['position']==2),default=0)
    if hidden_level:
        # 暗器淬炼继承飞花摘叶修饰，旧装备与淬炼仅采用最高阶。
        hidden_ranks=data['hidden_weapon_ranks']
        decorators.difference_update(hidden_ranks.values())
        decorators.update((251021122,hidden_ranks[str(hidden_level)]))
        hidden_skills=refinement_data['ranks']['122504301']
        granted.difference_update(hidden_skills.values())
        granted.add(hidden_skills[str(hidden_level)])
    town=None
    for rule in data['groups']:
        members=[legacy[g]for g in rule['groups']if g in legacy]
        if len(members)<rule['count']:continue
        rank=min(r['level']for r in members)
        sid=data['rank_skills'][str(rank)]
        if town is None or rank>town['level']:town=dict(id=sid,level=rank,groups=rule['groups'])
    if town:
        granted.difference_update(town_skill_ids)
        granted.add(town['id'])
    out=copy.deepcopy(profile)
    out['_equipment_skills']=sorted(granted)
    out['_equipment_town']=town
    out['_equipment_decorators']=sorted(decorators)
    out['deco_ids']=sorted(set(out.get('deco_ids',()))|decorators)
    if not granted:return out
    rows={r['id']:r for r in out['resources']['rows']}
    for sid in granted:
        source=data['rows']if str(sid)in data['rows']else refinement_data['rows']
        rows[sid]=copy.deepcopy(source[str(sid)])
    if town:
        # The child is a source-declared dependency, never an independently learned root.
        rows.update({int(sid):copy.deepcopy(r)for sid,r in data['rows'].items()if r['depth']>0})
    out['resources']=dict(out['resources'],rows=list(rows.values()))
    entries={e['group_id']:e for e in out['skill_entries']}
    for e in entries_for_skills(granted,career_resources=out['resources']):
        if e.group_id not in entries or e.level>entries[e.group_id]['level']:
            entries[e.group_id]=dict(group_id=e.group_id,level=e.level,skill_id=e.skill_id)
    out['skill_entries']=[entries[g]for g in sorted(entries)]
    out['skills']=[e['skill_id']for e in out['skill_entries']]
    return out


def row_overlay(profile,row):
    """当前装备及暗器淬炼修饰飞花摘叶，共用施法与伤害结算。"""
    from additional_attributes import f32
    selected=[resources()['decorators'][str(d)]for d in profile.get('_equipment_decorators',())]
    selected=[d for d in selected if str(row['group_at8'])in d['level_group_ids']]
    if not selected:return row
    out=copy.deepcopy(row);words=out['words']
    for deco in selected:
        if deco['fields']==[4,5,6]:
            for index,key in ((25,'life_damage_value'),(26,'life_damage_factor'),(27,'life_damage_param')):
                value=struct.unpack('<i'if index==25 else'<f',struct.pack('<I',words[index]))[0]
                value=f32(f32(value)*deco[key])
                words[index]=(int(value)&0xffffffff)if index==25 else struct.unpack('<I',struct.pack('<f',value))[0]
        elif deco['functions']['PreCast']['frames']:
            out['_equipment_precast']=copy.deepcopy(deco['functions']['PreCast'])
    return out


def entry_resources(profile):
    town=profile.get('_equipment_town')
    if town is None:return dict(rows={},entries={})
    sid=town['id']
    if sid not in profile['_equipment_skills']or sid not in profile['skills']:
        raise ValueError('Town weapon skill must match equipped or refined slot sources')
    main_entry=dict(career=profile['id'],name='天焰之灼',mode='support',xp=False)
    entries={sid:main_entry}
    if sid!=2500400:entries[2500400]=dict(main_entry,intrinsic=True)
    from native_zhenpai_recast import entry_resources as recast_resources
    recast=recast_resources(profile)
    return dict(rows={**{int(k):copy.deepcopy(v)for k,v in resources()['rows'].items()},**recast['rows']},
        entries={**entries,**recast['entries']})
