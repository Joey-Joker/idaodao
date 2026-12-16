"""Build equipment effects and legacy town-weapon compatibility from original rows."""
from pathlib import Path
import hashlib,json,re,struct,sys,xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
CAPTURE='66c2dd3a51a647f380f1c5746368e820'
sys.path.insert(0,str(HERE.parents[1]))


def hidden_weapon_decorators(captured):
    """按原暗器修饰阶序接线，交叉核对旧八阶采集和两份原表。"""
    from static.shenbing.parse_deco_binary_headers import Reader
    source_dir=HERE.parent/'shenbing'
    inventory=json.loads((source_dir/'deco_binary_inventory.json').read_bytes())
    ids=[*range(251021131,251021137),*range(251022001,251022015)]
    rows={};sources=[]
    for index in (1,3):
        source=inventory['binary_records'][index]
        path=source_dir/source['slice_file'];raw=path.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=source['sha256']:
            raise ValueError('Original hidden-weapon decorator slice changed')
        sources.append(dict(path=path.relative_to(HERE.parents[1]).as_posix(),sha256=source['sha256']))
        for sid in ids:
            marker=b'\x1f\0'+struct.pack('<II',sid,sid)
            if raw.count(marker)!=1:raise ValueError('Ambiguous hidden-weapon decorator '+str(sid))
            start=raw.index(marker)+2;reader=Reader(raw,start)
            row=dict(id=reader.number(),group_id=reader.number(),source_categories=reader.integers(),
                priority=reader.number(),fields=reader.integers(),type=reader.number(),scope=reader.number(),
                level_group_ids=reader.strings(),level_group_tip_ids=reader.strings(),skill_categories=reader.integers())
            numeric=struct.unpack_from('<fffffif',raw,reader.offset)
            row.update(zip(('cast_length','life_damage_value','life_damage_factor','life_damage_param',
                'cast_group_param','select_method','select_range'),numeric))
            if (reader.offset-start!=60 or row['fields']!=[4,5,6]or row['type']!=1
                or row['scope']!=0 or row['level_group_ids']!=['2101001']):
                raise ValueError('Unreviewed hidden-weapon damage decorator')
            # 其余固定字段及空回调逐字节等同已采集的一阶原记录。
            anchor=raw.index(b'\x1f\0'+struct.pack('<II',ids[0],ids[0]))+2
            if raw[start+8:start+64]!=raw[anchor+8:anchor+64]or raw[start+76:start+145]!=raw[anchor+76:anchor+145]:
                raise ValueError('Hidden-weapon decorator contains additional effects')
            row['binary_hex']=raw[start:start+145].hex()
            if str(sid)in rows and rows[str(sid)]!=row:
                raise ValueError('Original hidden-weapon split copies differ')
            rows[str(sid)]=row
            if str(sid)in captured:
                for key in ('id','group_id','source_categories','priority','fields','type','scope',
                    'level_group_ids','skill_categories','cast_length','life_damage_value','life_damage_factor','life_damage_param'):
                    if captured[str(sid)][key]!=row[key]:raise ValueError('Hidden-weapon native capture mismatch '+key)
    return dict(zip(map(str,range(1,21)),ids)),rows,sources


def main():
    read=lambda name:json.loads((HERE/name).read_bytes())
    stamp=lambda name:dict(path='static/equipment/'+name,sha256=hashlib.sha256((HERE/name).read_bytes()).hexdigest())
    original=read(CAPTURE+'_weapon_resources.json')['conditions']
    skills=read(CAPTURE+'_weapon_skills.json')['conditions']
    if not skills['capture_complete']:raise ValueError('Incomplete town skill capture')
    catalog=read('catalog.json')['items']
    weapons={k:r for k,r in original['items'].items()if any(p in (0,1,2)for p in catalog[k]['positions'])}
    effects={k:{f:r[f]for f in ('spells','decorators','condition_spells','condition_types','condition_params')}for k,r in weapons.items()
        if any(r[f]for f in ('spells','decorators','condition_spells'))}
    def xml(name):return ET.fromstring(re.sub(rb'\s+\[[^\]]+\]="[^"]*"',b'',(HERE/name).read_bytes()))
    bases={(int(r.get('nGroup')),int(r.get('nLevel'))):r for r in xml('ZhenPaiBaseTable.xml').iter()if r.get('nId')}
    legacy={}
    for r in xml('ZhenPaiFenliTable.xml').iter():
        if r.get('nId')is None:continue
        tid=r.get('nEquipId');group=int(r.get('nCuilianGroup'));level=int(r.get('nCuilianLevel'))
        if tid not in weapons:continue
        b=bases[group,level];cuixing=r.get('nIsCuixing')=='TRUE'
        legacy[tid]=dict(group=group,level=level,position=int(b.get('nEquipPos')),cuixing=cuixing,
            decorator=int(b.get('nCuixingSkillDeco','0'))if cuixing else 0)
    groups=[]
    for r in xml('ZhenPaiGroupTable.xml').iter():
        if r.get('nId')is None or r.get('nSkillGroup')!='2500400':continue
        if r.get('nLevelType')!='E_SKILL_LEVEL_TYPE_LOW':raise ValueError('Town weapon level rule changed')
        groups.append(dict(groups=[int(v.get('v'))for v in r.findall('./nZhenPaiGroupArray/nZhenPaiGroupArray')],
            count=int(r.get('nZhenPaiGroupNum')),skill_group=2500400))
    rows={str(r['id']):r for r in skills['skills']['rows']}
    supported_effect_items={tid:r for tid,r in effects.items()if tid in legacy and legacy[tid]['position']==2}
    decorators={str(r['id']):r for r in skills['decorators']}
    hidden_ranks,hidden_rows,hidden_sources=hidden_weapon_decorators(decorators)
    for tid,effect in supported_effect_items.items():
        if set(effect['decorators'])!={251021122,hidden_ranks[str(legacy[tid]['level'])]}:
            raise ValueError('Legacy hidden-weapon rank binding changed')
    for r in supported_effect_items.values():
        for sid in r['spells']:
            if rows[str(sid)]['words'][15]!=65536 or any(fn['frames']for fn in rows[str(sid)]['functions'].values()):
                raise ValueError('Unreviewed town hidden-weapon passive')
        for did in r['decorators']:
            deco=decorators[str(did)]
            if deco['fields']==[4,5,6]and deco['type']==1:continue
            if deco['fields']!=[68]or deco['type']!=3:raise ValueError('Unreviewed weapon decorator')
            for fr in deco['functions']['PreCast']['frames']:
                if any(o['operation_name']not in ('ChangeSkillBehavior','AddBuff')for o in fr['operations']):raise ValueError('Unreviewed weapon callback')
    decorators.update({sid:row for sid,row in hidden_rows.items()if sid not in decorators})
    rank_skills={str(r['byte_at28']):r['id']for r in rows.values()if r['group_at8']==2500400}
    sets=read('sets.json')['sets'];set_overrides={}
    for tid in legacy:
        declared=catalog[tid]['set_id']
        if not declared:continue
        matches=[int(k)for k,r in sets.items()if any(int(tid)in part['item_ids']for part in r['members'][1:])]
        if declared not in matches:
            if len(matches)!=1:raise ValueError('Ambiguous original weapon set membership '+tid)
            set_overrides[tid]=dict(declared=declared,effective=matches[0])
    data=dict(version=1,sources=[stamp(CAPTURE+'_weapon_resources.json'),stamp(CAPTURE+'_weapon_skills.json'),
        *[stamp(n)for n in ('ZhenPaiBaseTable.xml','ZhenPaiFenliTable.xml','ZhenPaiGroupTable.xml','sets.json','catalog.json')],*hidden_sources],
        equipment=supported_effect_items,legacy=legacy,groups=groups,rank_skills=rank_skills,set_overrides=set_overrides,decorators=decorators,
        hidden_weapon_ranks=hidden_ranks,
        hidden_weapon_binding='1-8阶按旧暗器原分离等级核对；9-20阶按同目标原修饰系列的记录顺序接入离线淬炼。倍率读取原表；旧装备与淬炼采用最高阶。',
        rows=rows,buffs={str(r['id']):r for r in skills['buffs']['rows']},
        cooldowns={str(r['id']):r for r in skills['cooldowns']['rows']},
        policy='Active worn legacy equipment and saved refinement progress. Hidden weapon uses the highest source rank and one original decorator pair.')
    (HERE/'weapon_effects.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')
    audit=dict(ordinary_items=len(original['items']),weapons=len(weapons),weapons_with_spells=sum(bool(r['spells'])for r in weapons.values()),
        weapons_with_decorators=sum(bool(r['decorators'])for r in weapons.values()),weapons_with_conditional_spells=sum(bool(r['condition_spells'])for r in weapons.values()),
        legacy_weapons=len(legacy),town_groups=len(groups),town_skill_ranks=len(rank_skills),
        missing_avatars=[dict(id=r['id'],name=r['name'])for r in weapons.values()if not any(r['avatar'].values())],
        set_overrides=set_overrides,sources=data['sources'])
    (HERE/'weapon_audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf8')
    print({k:v for k,v in audit.items()if k not in ('sources','missing_avatars')});print('missing avatars',len(audit['missing_avatars']))


if __name__=='__main__':main()
