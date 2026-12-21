"""Pure all-map safe direct attack catalog; no packets, game state or save writes."""
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math,struct
from native_dungeon_damage import catalog_from_profile,quote_npc_attack as _quote,DamageRejected,_raw_node,_reach
from native_dungeon_shewang import attack_options as shewang_options

PATH=Path(__file__).resolve().parent/'static/combat/all_dungeon_npc_skills.json'
POLICY='offline-all-resolved-direct-npc-attacks-v1'

@lru_cache(maxsize=1)
def catalog():
    d=json.loads(PATH.read_bytes())
    if d.get('schema')!='all-original-dungeon-npc-skill-capture' or d.get('policy')!=POLICY or d.get('version')!=1 or not d.get('complete_requested'):raise ValueError('unsupported_all_npc_skills')
    return d

@lru_cache(maxsize=1)
def _members():return {(r['map_id'],r['boss_id']):r for r in catalog()['recommendations']}

@lru_cache(maxsize=1)
def damage_catalog():
    data=catalog_from_profile(catalog())
    data['source']=dict(read_only=True,sha256=hashlib.sha256(PATH.read_bytes()).hexdigest(),original_raw_sources=copy.deepcopy(catalog()['sources']))
    return data

def recommendation(map_id,boss_id):
    if type(map_id) is not int or type(boss_id) is not int:raise ValueError('invalid_encounter_identity')
    try:return copy.deepcopy(_members()[(map_id,boss_id)])
    except KeyError:raise ValueError('unsupported_encounter') from None

def choices(map_id,boss_id,*,allow_fallback=True):
    row=recommendation(map_id,boss_id)
    if row['safe_direct_attacks']:return row['safe_direct_attacks']
    return [row['offline_fallback']] if allow_fallback and row['offline_fallback'] else []

@lru_cache(maxsize=1)
def _rows():
    return {row['id']:row for row in catalog()['resources']['rows']}

@lru_cache(maxsize=None)
def windup(skill):
    row=_rows()[skill]
    ms=struct.unpack_from('<f',bytes.fromhex(row['raw_hex']),0x5c)[0] if row['words'][21]==2 else 0
    return ms if math.isfinite(ms) and 0<ms<=15000 else 0

@lru_cache(maxsize=None)
def _geometry(skill):
    from world_mob_targeting import decode_geometry
    return decode_geometry(_rows()[skill]['raw_hex'])

def windup_shape(skill):
    g=_geometry(skill)
    if (g['method'] in (2,5) and g['modelType'] in (2,3,4) and not g['refPoint']
        and g['direction'] in (0,1) and not g['directionParam'] and not g['directionOffset']
        and math.isfinite(g['distanceOffset']) and math.isfinite(g['range']) and g['range']>0):
        return g
    return None

def inside_windup(skill, origin, target, direction):
    """Center-point collision for original horizontal shapes with a fixed aim."""
    g=windup_shape(skill)
    return g is None or inside_npc_shape(g,origin,target,direction)

def inside_npc_shape(g, origin, target, direction):
    model=g['modelType']
    if origin[3]!=target[3] or g['height']>0 and abs(origin[2]-target[2])>g['height']:
        return False
    direction+=math.radians(g.get('directionOffset',0))
    dx,dy=target[0]-origin[0],target[1]-origin[1]
    cosine,sine=math.cos(direction),math.sin(direction)
    forward=dx*cosine+dy*sine-g['distanceOffset']
    sideways=dy*cosine-dx*sine
    if model==4 and g['width']>0:
        return 0<=forward<=g['range'] and abs(sideways)<=g['width']/2
    radius=math.hypot(forward,sideways)
    if radius>g['range']:
        return False
    if model==8:return radius>=g['width']
    return model!=3 or g['angle']<=0 or abs(math.degrees(math.atan2(sideways,forward)))<=g['angle']/2

def _aimed_engagement(option):
    stage=option.get('stages')
    skill=stage[0]['skill_id'] if stage else option['skill_id']
    g=windup_shape(skill) if windup(skill) else None
    if g is None:return option
    model=g['modelType']
    low=g['distanceOffset'] if model==4 or model==3 and g['angle']>0 else g['distanceOffset']-g['range']
    low=max(option['minimum_range'],low)
    high=min(option['maximum_range'],g['distanceOffset']+g['range'])
    return dict(option,minimum_range=low,maximum_range=high) if low<=high else option

@lru_cache(maxsize=1)
def _sequences():
    rows=_rows()
    sequences={}
    for skill,root in rows.items():
        children=root['subSkills']['values']
        if not 2<=len(children)<=12 or root['logicFunction']!='0x0' or root['preCastFunction']!='0x0':
            continue
        if struct.unpack_from('<I',bytes.fromhex(root['raw_hex']),0x78)[0]!=10:
            continue
        stages=[]
        for ordinal,child in enumerate(children,1):
            row=rows.get(child)
            if (row is None or not row['behaviorID'] or row['logicFunction']!='0x0'
                or row['preCastFunction']!='0x0' or row['selection']['identity']!=0
                or row['words'][21] not in (0,2)):
                break
            raw=bytes.fromhex(row['raw_hex'])
            if struct.unpack_from('<I',raw,0x78)[0]!=11 or struct.unpack_from('<II',raw,0x98)!=(skill,ordinal):
                break
            cast_ms=struct.unpack_from('<f',raw,0x5c)[0] if row['words'][21]==2 else 0
            if not math.isfinite(cast_ms) or not 0<=cast_ms<=15000:
                break
            fields=_raw_node(row)['fields']
            positive=fields['m_eLifeDamageType']>0 and any(fields[key]>0 for key in (
                'm_nLifeDamageValue','m_fLifeDamageFactor','m_fGongLiDamageFactor'))
            stages.append(dict(skill_id=child,cast_ms=cast_ms,damaging=positive))
        if len(stages)!=len(children) or not any(stage['damaging'] for stage in stages):
            continue
        try:minimum,maximum=_reach(_raw_node(root),[dict(node=_raw_node(rows[children[0]]))])
        except DamageRejected:continue
        sequences[skill]=dict(skill_id=skill,minimum_range=minimum,maximum_range=maximum,
            cooldown_ms=root['cdLength'],stages=tuple(stages),source_kind='original_numbered_npc_sequence')
    return sequences

def rotation(map_id,boss_id,phase,*,filter_unscripted=False):
    # 傀儡杀场由 KuileiArena 按接近、投食和落圈时机结算，禁用通用反击。
    if map_id==10127 and boss_id in (1,2,3):return []
    row=_members()[(map_id,boss_id)]
    direct=row['safe_direct_attacks']
    recovered=_sequences()
    sequences=[recovered[sid] for sid in row['original_skill_literals'] if sid in recovered]
    from native_dungeon_reference import thresholds
    phases=len(thresholds(map_id,boss_id))+1
    if direct:
        if map_id in (202571,202572):
            from native_dungeon_wanxiangsheng import attack_options as wanxiangsheng_options
            direct=wanxiangsheng_options(map_id,boss_id,direct)
        elif filter_unscripted:
            from dungeon_difficulty import filter_unscripted_rotation
            direct=filter_unscripted_rotation(direct)
        enabled=direct[:max(1,math.ceil(len(direct)*(phase+1)/phases))]
        candidates=enabled+sequences[:math.ceil(len(sequences)*phase/(phases-1))] if phases>1 else enabled+sequences
    else:candidates=sequences or [row['offline_fallback']]
    from native_dungeon_longshou import attack_options
    from native_dungeon_duyunsong import attack_options as duyunsong_options
    from native_dungeon_mafangling import attack_options as mafangling_options
    from native_dungeon_murongying import attack_options as murongying_options
    from native_dungeon_xiaosiwu import attack_options as xiaosiwu_options
    from native_dungeon_jiangshan import attack_options as jiangshan_options
    from native_dungeon_bailuzhou import attack_options as bailuzhou_options
    from native_dungeon_tangqingrong import attack_options as tangqingrong_options
    from native_dungeon_xiaodaoren import attack_options as xiaodaoren_options
    from native_dungeon_gongsunjian import attack_options as gongsunjian_options
    from native_dungeon_yaoshi import attack_options as yaoshi_options
    from native_dungeon_shilouyun import attack_options as shilouyun_options
    options=yaoshi_options(map_id,boss_id,gongsunjian_options(map_id,boss_id,xiaodaoren_options(map_id,boss_id,tangqingrong_options(map_id,boss_id,bailuzhou_options(map_id,boss_id,jiangshan_options(map_id,boss_id,xiaosiwu_options(map_id,boss_id,murongying_options(map_id,boss_id,mafangling_options(map_id,boss_id,duyunsong_options(map_id,boss_id,attack_options(map_id,boss_id,copy.deepcopy([_aimed_engagement(option) for option in candidates]))))))))))))
    from native_dungeon_hewang import attack_options as hewang_options
    from native_dungeon_baixiaosheng import attack_options as baixiaosheng_options
    from native_dungeon_jumorenou import attack_options as jumorenou_options
    from native_dungeon_qinmo import attack_options as qinmo_options
    from native_dungeon_lanfengyue import attack_options as lanfengyue_options
    from native_dungeon_anuan import attack_options as anuan_options
    from native_dungeon_hanyingying import attack_options as hanyingying_options
    from native_dungeon_luxiaojia import attack_options as luxiaojia_options
    from native_dungeon_chunyumodi import attack_options as chunyumodi_options
    options=luxiaojia_options(map_id,boss_id,hanyingying_options(map_id,boss_id,anuan_options(map_id,boss_id,lanfengyue_options(map_id,boss_id,qinmo_options(map_id,boss_id,baixiaosheng_options(map_id,boss_id,jumorenou_options(map_id,boss_id,hewang_options(map_id,boss_id,shilouyun_options(map_id,boss_id,options)))))))))
    from native_dungeon_yeer import attack_options as yeer_options
    from native_dungeon_wanxiangsheng import attack_options as wanxiangsheng_options
    return wanxiangsheng_options(map_id,boss_id,shewang_options(map_id,boss_id,yeer_options(map_id,boss_id,chunyumodi_options(map_id,boss_id,options))))

def choose_attack(map_id,boss_id,distance,*,now=0,cooldowns=None,allow_fallback=True):
    if type(distance) not in (int,float) or not math.isfinite(distance) or distance<0:raise ValueError('invalid_physical_distance')
    if type(now) not in (int,float) or not math.isfinite(now):raise ValueError('invalid_clock')
    cooldowns={} if cooldowns is None else cooldowns
    for row in choices(map_id,boss_id,allow_fallback=allow_fallback):
        if row['minimum_range']<=distance<=row['maximum_range'] and now>=cooldowns.get(row['skill_id'],0):return row
    return None

def quote_npc_attack(map_id,boss_id,skill_id,caster,target,*,policy,rng=None,allow_fallback=True,now=None,incoming=False,incoming_modifiers=None):
    allowed={r['skill_id'] for r in choices(map_id,boss_id,allow_fallback=allow_fallback)}
    for root in _members()[(map_id,boss_id)]['original_skill_literals']:
        sequence=_sequences().get(root)
        if sequence:allowed.update(stage['skill_id'] for stage in sequence['stages'] if stage['damaging'])
    if skill_id not in allowed:raise DamageRejected('unresolved_or_disallowed_npc_attack')
    return _quote(skill_id,caster,target,policy=policy,rng=rng,catalog_data=damage_catalog(),aggregate_combo=False,now=now,incoming=incoming,incoming_modifiers=incoming_modifiers)
