"""刀手阵眼原三段链；Move采样与延迟HitUp采用明确离线排程。"""
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json

CORE=Path(__file__).resolve().parent
SOURCE_SHA='3237471dd937c2e5622708dbbb80c74c0aeb4552a5920e6ef6f01e9666ece1ff'


@lru_cache(maxsize=1)
def resources():
    raw=(CORE/'static/dungeons/heart_sword/guard_blade_eye_combo.json').read_bytes()
    if hashlib.sha256(raw).hexdigest()!=SOURCE_SHA:raise ValueError('刀手阵眼78923原三段来源变化')
    data=json.loads(raw)
    for ref in data['inputs'].values():
        if hashlib.sha256((CORE/ref['path']).read_bytes()).hexdigest()!=ref['sha256']:
            raise ValueError('刀手阵眼78923原始资源变化')
    from native_dungeon_heart_sword_fire import resources as armor_resources
    armor_resources()
    return data


def attack():
    data=resources();root=data['logical']['78923']['fields'];stages=[]
    for sid in root['m_kSubSkillsArray'][1:]:
        f=data['logical'][str(sid)]['fields'];cases=data['behavior'][str(sid)]['cases']
        own,=(c for c in cases if c['role']=='mAttackerInfos'and 'm_vecBuffBehaviorSet'in c['atoms'])
        target,=(c['atoms']for c in cases if c['role']=='mDefenderInfos')
        binding,armor=own['atoms']['m_vecBuffBehaviorSet'];moves=own['atoms'].get('m_vecMoveBehaviorSet',())
        hitups=target.get('m_vecHitUpBehaviorSet',());hitup=hitups[0]if hitups else None
        curves=copy.deepcopy(target.get('m_vecCurveBeheaviorSet',()));buffs=[];delayed=[]
        for b in target.get('m_vecBuffBehaviorSet',()):
            duration=round(b['m_fTime']*1000)
            if b['m_fLeftTime']:delayed.append((b['m_nBuffID'],b['m_fLeftTime'],duration))
            else:buffs.append((b['m_nBuffID'],duration))
        if hitup is not None:
            delayed.extend(((1001,hitup['m_fLeftTime'],round((hitup['m_fFloatingTime']+hitup['m_fFallingTime'])*.9*1000)),
                (1004,hitup['m_fLeftTime'],round(hitup['m_fFloatingTime']*1000))))
        stages.append(dict(skill_id=sid,behavior_id=f['m_nBehaviorID'],cast_ms=f['m_fCastLength'],
            minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],
            target_height=f['m_nSelectHeight'],group_sn=f['m_nCastGroupSN'],group_param=f['m_fCastGroupParam'],
            shape=dict(modelType=f['m_eSelectModelType'],range=f['m_fSelectRange'],width=f['m_fSelectWide'],
                angle=f['m_fSelectAngle'],height=f['m_nSelectHeight'],distanceOffset=f['m_fSelectDistanceOffset'],
                directionOffset=f['m_fSelectDirectionOffset']),
            launch=dict(cast_routine=3,hit_routine=256,motion_at_hit=own['usage']==1,
                self_bind_at_hit=own['usage']==1,armor_at_hit=own['usage']==1,
                self_motion=tuple(dict(left=m['m_fLeftTime'],time=m['m_fTime'],length=m['m_fDis'])for m in moves),
                self_motion_usage=own['usage'],self_bind_ms=round(binding['m_fTime']*1000),armor_ms=round(armor['m_fTime']*1000),
                target_curves=tuple(curves),hitup=copy.deepcopy(hitup),
                distance=sum(c['m_fLength']for c in curves)+(hitup['m_fDistance']if hitup else 0),
                buffs=tuple(buffs),delayed_buffs=tuple(delayed),damage_atoms=tuple(copy.deepcopy(target['m_kDamageBehaviorSet'])),
                policy='LOCAL original-phase signed Move profile; next child after own motion and hit commit; shared ground endpoint for original Curve/HitUp; zero-delta Buff durations; one logical hit')))
    return dict(skill_id=78923,cast_ms=0,minimum_range=root['m_nNeedsDistanceMin'],maximum_range=root['m_nNeedsDistanceMax'],
        target_height=root['m_nSelectHeight'],cooldown_ms=root['m_fCDLength'],
        launch=dict(stages=tuple(stages)),original_prefix=copy.deepcopy(data['prefix']),
        source_kind='original_TeamHB_CWC_blade_group_LOCAL_motion_schedule')
