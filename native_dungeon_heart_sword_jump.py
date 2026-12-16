"""潜堂跳劈原定义、1024打断提案及明确的离线抛物线。"""
from functools import lru_cache
from pathlib import Path
import hashlib,json

CORE=Path(__file__).resolve().parent


@lru_cache(maxsize=1)
def resources():
    raw=(CORE/'static/dungeons/heart_sword/guard_guai_jump.json').read_bytes()
    if hashlib.sha256(raw).hexdigest()!='abc928d2c4afd9c8bff40f2e8af83f70a1b98422bd4a73ca868e2929dd79f200':
        raise ValueError('潜堂3034原动作与1024回调来源变化')
    data=json.loads(raw)
    for row in data['inputs'].values():
        if hashlib.sha256((CORE/row['path']).read_bytes()).hexdigest()!=row['sha256']:
            raise ValueError('潜堂3034原始资源变化')
    return data


def attack():
    d=resources();f=d['logical']['fields'];own,_,target=d['normal_strike']
    a=own['atoms'];b=target['atoms'];curve,=a['m_vecCurveBeheaviorSet'];receiving,=b['m_vecCurveBeheaviorSet']
    binding,combo=a['m_vecBuffBehaviorSet'];knockdown,suppression=b['m_vecBuffBehaviorSet']
    stage=dict(skill_id=3034,behavior_id=f['m_nBehaviorID'],cast_ms=f['m_fCastLength'],
        minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],
        target_height=f['m_nSelectHeight'],shape=dict(modelType=f['m_eSelectModelType'],
            range=f['m_fSelectRange'],width=f['m_fSelectWide'],angle=f['m_fSelectAngle'],
            height=f['m_nSelectHeight'],distanceOffset=f['m_fSelectDistanceOffset'],
            directionOffset=f['m_fSelectDirectionOffset']),
        launch=dict(cast_routine=3,hit_routine=256,self_motion_usage=2,
            self_motion=(dict(left=curve['m_fLeftTime'],time=curve['m_fTime'],length=curve['m_fLength']),),
            self_arc=curve,self_bind_ms=round(binding['m_fTime']*1000),combo_ms=round(combo['m_fTime']*1000),
            target_curves=(receiving,),distance=receiving['m_fLength'],hitup=None,
            buffs=((knockdown['m_nBuffID'],round(knockdown['m_fTime']*1000)),),
            delayed_buffs=((suppression['m_nBuffID'],suppression['m_fLeftTime'],round(suppression['m_fTime']*1000)),),
            policy='LOCAL ground endpoints and parabolic self height; original defender curve and delayed Buff; one logical damage commit'))
    return dict(skill_id=3034,behavior_id=f['m_nBehaviorID'],cast_ms=0,
        minimum_range=f['m_nNeedsDistanceMin'],maximum_range=f['m_nNeedsDistanceMax'],
        target_height=f['m_nSelectHeight'],cooldown_ms=f['m_fCDLength'],launch=dict(stages=(stage,)),
        source_kind='original_MST_B_D_jump_LOCAL_ground_and_vertical_motion')


def curve_height(curve,elapsed):
    # 原正高度路径还依赖端点、地形及缩放；此式只定义当前离线纵向轨迹。
    t=max(0,min(1,(elapsed-curve['m_fLeftTime'])/curve['m_fTime']))
    return 4*curve['m_fHeight']*t*(1-t)


def interrupts(buff,*,target_is_player,protected):
    # 原1024 BuffInFunc的后缀条件：保留1011的NPC限制与类别10例外。
    return (buff['categories'][0]==1 or buff['id'] in(1009,2171)
        or not target_is_player and buff['id']==1011)and not protected


@lru_cache(maxsize=1)
def interrupt_resources():
    raw=(CORE/'static/dungeons/heart_sword/guard_guai_jump_interrupts.json').read_bytes()
    if hashlib.sha256(raw).hexdigest()!='274663b68b49c7a314a97fc332b135049429aeea872ebd7cf9852c8338003a7e':
        raise ValueError('潜堂1024中断事件类别来源变化')
    data=json.loads(raw)
    for path,ref in data['inputs'].items():
        if hashlib.sha256((CORE/path).read_bytes()).hexdigest()!=ref['sha256']:
            raise ValueError('潜堂1024中断事件原始资源变化')
    return data


def propose_buff_in(entry,state,target,row):
    owner=getattr(entry,'_dungeon_control_owner',None)
    if owner is None:return
    from native_dungeon_heart_sword import HeartSword
    m=owner.document_mechanics
    if type(m)is not HeartSword or not m.active():return
    job=m.launch.jobs.get(target)
    if job is None or job.get('combo_serial')is None:return
    now=entry.clock()
    if now>=job['combo_until']:return
    if not interrupts(row,target_is_player=target==entry.actor,protected=False):return
    from native_entry_conditions import evaluate,OFFLINE_WINDOW_POLICY
    from native_dungeon_heart_sword_cangwu import condition_state
    projected=condition_state(entry,state,target,now)
    definitions=interrupt_resources()['rows'];records={}
    for key,buff in projected['buffs'].get(str(target),{}).items():
        original=definitions.get(str(buff['id']))
        if original is not None and (buff.get('definition_captured')is not True
            or buff.get('extra_categories_captured')is not True):
            f=original['fields'];fixed=[f['Category'+str(i)]for i in range(1,5)]
            buff=dict(buff,categories=fixed,effective_categories=fixed+f['CategoryArray'],
                definition_captured=True,extra_categories_captured=True)
        records[key]=buff
    cells=resources()['buffs']['1024']['row']['fields']['BuffInFunc']['commands'][0]['mCondition']
    condition,=(c for c in cells if c['mName']=='IsHaveBuff')
    checked=evaluate([p['mValue']for p in condition['mParams']],
        dict(buffs={str(target):records}),dict(target=target),event_source=row['source'],now=now,
        remaining_ms_policy=OFFLINE_WINDOW_POLICY)
    if checked['value']is None:
        raise ValueError('心剑1024类别10保护资料不完整: '+json.dumps(checked['diagnostics'],ensure_ascii=False))
    if checked['value']is False:
        state['status'].setdefault('heart_sword_combo_interrupts',{})[str(target)]=(m.token,job['combo_serial'])
