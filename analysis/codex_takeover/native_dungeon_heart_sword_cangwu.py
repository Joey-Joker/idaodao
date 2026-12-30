"""苍梧原连招：分别保留CHANT和DEFAULT自身动作。"""
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json
CORE=Path(__file__).resolve().parent


@lru_cache(maxsize=1)
def resources():
    path=CORE/'static/dungeons/heart_sword/repair_20261206/cangwu_remaining_source/source.json'
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!='faebd6251820e3c1fc4fd5ffd1d51e7d9eed2cd89683981c0a3bdfdc034ab17e':
        raise ValueError('苍梧原四段动作来源变化')
    d=json.loads(raw)
    for ref in d['inputs'].values():
        if hashlib.sha256((CORE/ref['path']).read_bytes()).hexdigest()!=ref['sha256']:
            raise ValueError('苍梧原四段输入资源变化')
    return d


def attack(root_id=79504):
    d=resources();root=d['logical'][str(root_id)]['fields'];stages=[]
    for sid in root['m_kSubSkillsArray']:
        f=d['logical'][str(sid)]['fields'];cases=d['behavior'][str(sid)]['cases']
        own=[c for c in cases if c['role']=='mAttackerInfos'and c['strike']==0]
        target,=(c['atoms']for c in cases if c['role']=='mDefenderInfos'and c['strike']==0)
        motion=[];usage=None;binding=0;bind_usage=None;warnings=[]
        for c in own:
            a=c['atoms'];curves=a.get('m_vecCurveBeheaviorSet',());moves=a.get('m_vecMoveBehaviorSet',())
            if curves or moves:
                if usage is not None or any(v['m_bDynamicCurve']or v['m_fHeight']for v in curves):
                    raise ValueError('苍梧79504自身动作不再是单一usage水平路径')
                usage=c['usage']
                motion.extend(dict(left=v['m_fLeftTime'],time=v['m_fTime'],length=v['m_fLength'])for v in curves)
                motion.extend(dict(left=v['m_fLeftTime'],time=v['m_fTime'],length=v['m_fDis'])for v in moves)
            for b in a.get('m_vecBuffBehaviorSet',()):
                if b['m_nBuffID']!=1002 or b['m_fLeftTime']:raise ValueError('苍梧79504自身Buff契约变化')
                binding=round(b['m_fTime']*1000);bind_usage=c['usage']
            warnings.extend(copy.deepcopy(a.get('m_vecShowAttackAreaSet',())))
        curves=copy.deepcopy(target.get('m_vecCurveBeheaviorSet',()))
        hitups=target.get('m_vecHitUpBehaviorSet',());hitup=copy.deepcopy(hitups[0])if hitups else None
        buffs=tuple((b['m_nBuffID'],round(b['m_fTime']*1000))for b in target['m_vecBuffBehaviorSet'])
        if hitup is not None:
            buffs+=((1001,round((hitup['m_fFloatingTime']+hitup['m_fFallingTime'])*.9*1000)),
                (1004,round(hitup['m_fFloatingTime']*1000)))
        rule=dict(self_motion=tuple(motion),self_motion_usage=usage,
            motion_at_hit=usage==1,self_bind_ms=binding,self_bind_at_hit=bind_usage==1,
            cast_routine=3,hit_routine=256,target_curves=tuple(curves),
            distance=sum(v['m_fLength']for v in curves)+(hitup['m_fDistance']if hitup else 0),hitup=hitup,buffs=buffs,
            damage_atoms=tuple(copy.deepcopy(target['m_kDamageBehaviorSet'])),warnings=tuple(warnings),
            policy='LOCAL separate CHANT and DEFAULT; own DEFAULT motion/binding starts after committed hit or miss; '
                'signed terrain paths; next child after own motion; zero-delta HitUp decorator durations; one logical hit per child')
        stages.append(dict(skill_id=sid,behavior_id=f['m_nBehaviorID'],cast_ms=f['m_fCastLength'],
            minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],target_height=f['m_nSelectHeight'],
            group_sn=f['m_nCastGroupSN'],group_param=f['m_fCastGroupParam'],
            shape=dict(modelType=f['m_eSelectModelType'],range=f['m_fSelectRange'],width=f['m_fSelectWide'],
                angle=f['m_fSelectAngle'],height=f['m_nSelectHeight'],distanceOffset=f['m_fSelectDistanceOffset'],
                directionOffset=f['m_fSelectDirectionOffset']),launch=rule))
    return dict(skill_id=root_id,cast_ms=0,minimum_range=root['m_nNeedsDistanceMin'],maximum_range=root['m_nNeedsDistanceMax'],
        target_height=root['m_nSelectHeight'],cooldown_ms=root['m_fCDLength'],launch=dict(stages=tuple(stages)),
        source_kind=f'original_TeamHB_CWC_cangwu_{root_id}_LOCAL_phase_motion_schedule')


@lru_cache(maxsize=1)
def chain_resources():
    raw=(CORE/'static/dungeons/heart_sword/repair_20261206/cangwu_chain_source/source.json').read_bytes()
    if hashlib.sha256(raw).hexdigest()!='79222243f6453f352f148a3fcef6db424168be6d66bc85f31c41a2a3193fac63':
        raise ValueError('苍梧79512原连招来源变化')
    d=json.loads(raw)
    for path,ref in d['inputs'].items():
        if hashlib.sha256((CORE/path).read_bytes()).hexdigest()!=ref['sha256']:
            raise ValueError('苍梧79512原始输入变化')
    resources()
    return d


def chain_attack():
    d=chain_resources();root=d['logical']['79512']['fields'];stages=[]
    for sid in root['m_kSubSkillsArray']:
        f=d['logical'][str(sid)]['fields'];cases=d['behavior'][str(sid)]['cases']
        own=[c for c in cases if c['role']=='mAttackerInfos'and c['strike']==0]
        target,=(c['atoms']for c in cases if c['role']=='mDefenderInfos'and c['strike']==0)
        phases={};buffs={};warnings=[]
        for c in own:
            curves=c['atoms'].get('m_vecCurveBeheaviorSet',())
            if any(not v['mEnable']or v['m_bDynamicCurve']for v in curves):
                raise ValueError('苍梧79512不再是非动态启用曲线')
            if curves:phases[c['usage']]=tuple(dict(left=v['m_fLeftTime'],time=v['m_fTime'],
                length=v['m_fLength'],height=v['m_fHeight'])for v in curves)
            for b in c['atoms'].get('m_vecBuffBehaviorSet',()):
                if c['usage']!=2 or b['m_fLeftTime']:raise ValueError('苍梧79512自身Buff不再从CHANT开始')
                buffs[b['m_nBuffID']]=round(b['m_fTime']*1000)
            warnings.extend(copy.deepcopy(c['atoms'].get('m_vecShowAttackAreaSet',())))
        curves=copy.deepcopy(target['m_vecCurveBeheaviorSet'])
        rule=dict(self_phases=phases,self_motion=phases[2],self_motion_usage=2,self_bind_ms=buffs.pop(1002),
            cast_routine=3,hit_routine=256,target_curves=tuple(curves),distance=sum(v['m_fLength']for v in curves),
            hitup=None,buffs=tuple((b['m_nBuffID'],round(b['m_fTime']*1000))for b in target['m_vecBuffBehaviorSet']),
            damage_atoms=tuple(copy.deepcopy(target['m_kDamageBehaviorSet'])),warnings=tuple(warnings),
            policy='LOCAL independent committed CHANT/DEFAULT clocks; signed curves and summed parabolic heights '
                'on a prevalidated spatial terrain grid; next child after own motion; one logical hit per child')
        if 1039 in buffs:rule.update(armor_id=1039,armor_ms=buffs.pop(1039))
        if 2094 in buffs:rule['skill_lock_ms']=buffs.pop(2094)
        if buffs:raise ValueError('苍梧79512未实现的自身Buff: '+str(buffs))
        stages.append(dict(skill_id=sid,behavior_id=f['m_nBehaviorID'],cast_ms=f['m_fCastLength'],
            minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],target_height=f['m_nSelectHeight'],
            group_sn=f['m_nCastGroupSN'],group_param=f['m_fCastGroupParam'],
            shape=dict(modelType=f['m_eSelectModelType'],range=f['m_fSelectRange'],width=f['m_fSelectWide'],
                angle=f['m_fSelectAngle'],height=f['m_nSelectHeight'],distanceOffset=f['m_fSelectDistanceOffset'],
                directionOffset=f['m_fSelectDirectionOffset']),launch=rule))
    return dict(skill_id=79512,cast_ms=0,minimum_range=root['m_nNeedsDistanceMin'],maximum_range=root['m_nNeedsDistanceMax'],
        target_height=root['m_nSelectHeight'],cooldown_ms=root['m_fCDLength'],launch=dict(stages=tuple(stages)),
        source_kind='original_TeamHB_CWC_cangwu_chain_LOCAL_phase_motion_schedule')


def skill_out(node,skill,now,*,accepted=False):
    from native_dungeon_heart_sword_fire import armor_instances
    for armor in armor_instances(node):
        if armor['id']==1039 and armor['at']<=now<armor['until']and 39 in skill['categories']:
            return 'All',armor['until']
    lock=node.get('heart_sword_skill_lock')
    if lock is not None and lock['at']<=now<lock['until']and not accepted:
        first,second,_,_=skill['fixed_categories']
        if second==15:return 'OnlyEffect',0
        if first!=9:return 'All',lock['until']
    return None,0


def condition_state(entry,state,target,now):
    owner=getattr(entry,'_dungeon_control_owner',None)
    if owner is None:return state
    from native_dungeon_heart_sword import HeartSword
    m=owner.document_mechanics
    if type(m)is not HeartSword or not m.active():return state
    node=m.nodes.get(target)
    if node is None:return state
    from native_dungeon_heart_sword_fire import armor_instances
    records={}
    for row in (*armor_instances(node),node.get('heart_sword_skill_lock')):
        if row is None or row['id']not in(1023,1039,2094)or not row['at']<=now<row['until']:continue
        if row['id']==1023:
            from native_dungeon_heart_sword_jump import interrupt_resources
            f=interrupt_resources()['rows']['1023']['fields']
        else:f=chain_resources()['buffs'][str(row['id'])]['fields']
        fixed=[f['Category'+str(i)]for i in range(1,5)]
        records[str(row['id'])]=dict(row,group=f['Group'],layers=1,native=True,categories=fixed,
            effective_categories=fixed+f['CategoryArray'],definition_captured=True,extra_categories_captured=True,
            removable=f['bRemovable'])
    if not records:return state
    # 只读投影：条件读取同一NPC实例，不在职业账本维护第二份生命周期。
    return dict(state,buffs=dict(state['buffs'],**{str(target):dict(state['buffs'].get(str(target),{}),**records)}))
