"""火焰射手原矩形、HitUp与1023；职业抽象控制使用同一已提交保护实例。"""
from functools import lru_cache
from pathlib import Path
import hashlib,json

CORE=Path(__file__).resolve().parent
SOURCE_SHA='f8bb3ae6cbfb512533e31eca1a0c8beaa78657ac13f1e13c0837b91cd621bed3'


@lru_cache(maxsize=1)
def resources():
    raw=(CORE/'static/dungeons/heart_sword/guard_fire_archer_launch.json').read_bytes()
    if hashlib.sha256(raw).hexdigest()!=SOURCE_SHA:
        raise ValueError('火焰射手78916原逻辑与动作来源变化')
    data=json.loads(raw)
    for row in data['inputs'].values():
        if hashlib.sha256((CORE/row['path']).read_bytes()).hexdigest()!=row['sha256']:
            raise ValueError('火焰射手78916原始资源变化')
    from native_dungeon_heart_sword_jump import interrupt_resources
    interrupt_resources()
    return data


def attack():
    d=resources();f=d['logical']['fields'];own,_,target=d['behavior']['cases']
    binding,armor=own['atoms']['m_vecBuffBehaviorSet'];hitup,=target['atoms']['m_vecHitUpBehaviorSet']
    shape=dict(modelType=f['m_eSelectModelType'],range=f['m_fSelectRange'],width=f['m_fSelectWide'],
        angle=f['m_fSelectAngle'],height=f['m_nSelectHeight'],distanceOffset=f['m_fSelectDistanceOffset'],
        directionOffset=f['m_fSelectDirectionOffset'])
    stage=dict(skill_id=78916,behavior_id=f['m_nBehaviorID'],cast_ms=f['m_fCastLength'],
        minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],
        target_height=f['m_nSelectHeight'],shape=shape,
        launch=dict(cast_routine=3,hit_routine=256,self_motion_usage=2,
            self_motion=(),self_bind_ms=round(binding['m_fTime']*1000),armor_ms=round(armor['m_fTime']*1000),
            distance=hitup['m_fDistance'],hitup=hitup,
            buffs=((1001,round((hitup['m_fFloatingTime']+hitup['m_fFallingTime'])*.9*1000)),
                (1004,round(hitup['m_fFloatingTime']*1000))),
            policy='LOCAL stationary windup, signed ground path and zero-delta decorator durations; one logical damage commit'))
    return dict(skill_id=78916,behavior_id=f['m_nBehaviorID'],cast_ms=0,
        minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],
        target_height=f['m_nSelectHeight'],shape=shape,cooldown_ms=f['m_fCDLength'],launch=dict(stages=(stage,)),
        stop_while_cast=bool(f['m_bStopWhileCast']),source_kind='original_fire_archer_LOCAL_stationary_launch')


def armor_instances(node):
    armor=node.get('heart_sword_armor')
    return ()if armor is None else(armor,*armor.get('others',()))


def blocks_control(node,source,now):
    # 1023/1039的外来控制保护共用已提交实例，不改变伤害。
    return any(source!=row['source']and row['at']<=now<row['until']for row in armor_instances(node))


def blocks_buff(entry,target,buff,definition,source,now):
    owner=getattr(entry,'_dungeon_control_owner',None)
    if owner is None:return False
    from native_dungeon_heart_sword import HeartSword
    m=owner.document_mechanics
    if type(m)is not HeartSword or not m.active():return False
    node=m.nodes.get(target)
    if node is None or not blocks_control(node,source,now):return False
    if definition:
        first=definition['categories'][0]
    else:
        if buff in(1039,2094):
            from native_dungeon_heart_sword_cangwu import chain_resources
            original=chain_resources()['buffs'][str(buff)]
        else:
            from native_dungeon_heart_sword_jump import interrupt_resources
            original=interrupt_resources()['rows'].get(str(buff))
        if original is None:raise ValueError('心剑'+str(node['heart_sword_armor']['id'])+'缺少新Buff首类别: '+str(buff))
        first=original['fields']['Category1']
    return first in(1,4,5)
