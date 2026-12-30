"""原时装姿态速度增减量，复用当前角色场景的DA3事务。"""
import copy
import fashion_carry as carry
from fashion_buxiu import owns_buff as owns_buxiu_buff
from fashion_lieai import LINGRUN
from fashion_splash import SPEED_ROOTS as SPLASH_SPEED_ROOTS
from fashion_target_transforms import owns_transform
from fashion_follow_variants import BY_JOIN

YOUYU_CAUSES='youyu_speed_causes'
YOUYU_SPEED_SOURCES={402010:LINGRUN,**SPLASH_SPEED_ROOTS,
                     **{buff: variant.join for variant in BY_JOIN.values()
                        for buff in (variant.follower_pose,variant.leader_pose)}}
def sources(controller,state,*,scope=None):
    from literal_skill_books import buff_material
    from fashion_sheyue import ROOT as SHEYUE
    from fashion_sheyue_flight import LAUNCH_LOCK
    from fashion_shangwan import TRAIN_JOIN, TRAIN_MOVEMENT
    learned=controller.profile.get('_literal_book_skills',())
    if state is None:return []
    rows=state.get('buffs',{}).get(str(controller.actor),{})
    result=[]
    for row in rows.values():
        if not row.get('literal_book_source'):continue
        anchor=row.get('literal_book_anchor',row['literal_book_source'])
        if row['until']<=controller.clock():continue
        carrying=carry.LINK in row and row['id'] in carry.CARRIERS
        train=row['id'] in TRAIN_MOVEMENT and anchor==row['literal_book_source']==TRAIN_JOIN
        cannon_passenger=(row.get('sheyue_passenger_flight') is True and row['id']==LAUNCH_LOCK
                           and anchor==SHEYUE and row['source']==controller.actor)
        if row['id']in YOUYU_SPEED_SOURCES:
            cause=state.get('status',{}).get(YOUYU_CAUSES,{}).get(str(row['id']))
            if(not cause or cause['entry']!=id(controller)or cause['scope']!=(controller.scope if scope is None else scope)
               or cause['skill']!=YOUYU_SPEED_SOURCES[row['id']] or cause['buff']!=row):continue
        elif not (carrying or train or cannon_passenger or owns_transform(row) or owns_buxiu_buff(row)) and (row.get('source')!=controller.actor or anchor not in learned):continue
        modifiers={}
        for frame in buff_material()[row['id']]['functions']['PersistFunc']['frames']:
            for op in frame['operations']:
                if op['operation_name']!='ModifyProperty':continue
                prop,mode,amount=[a['value']for a in op['arguments']]
                conditions=frame['conditions']
                unconditional_carry=(carrying and len(conditions)==1 and conditions[0]['operation_name']=='None'
                                     and not conditions[0]['arguments'])
                if mode!='Add' or conditions and not unconditional_carry:
                    raise ValueError('Unsupported original cosmetic speed operation')
                if carrying and prop=='SpeedSoar':
                    # DA3类型11的步速写入原起飞也会读取的+C64。抱情两项均减395，只结算一次。
                    modifiers['speed_soar_add']=int(amount)
                    continue
                key={'SpeedWalk':'speed_walk_add','SpeedBack':'speed_back_add'}[prop]
                modifiers[key]=modifiers.get(key,0)+int(amount)
        if modifiers:
            result.append(dict(lease=f'literal_buff:{row["id"]}:{row["serial"]}',kind='literal_book_buff',
                source_root=anchor,buff=row['id'],buff_row=copy.deepcopy(row),until=row['until'],modifiers=modifiers))
    return result


def stage(controller,state,context,packets):
    """与原施法同时发布；职业描述事务已有自己的速度合成。"""
    from native_career_speed_owner import KEY,prepare,validate,merge_state
    previous=(controller.state or{}).get('status',{}).get(KEY,{})
    if not previous.get('literal_buffs')and not sources(controller,state,scope=context['scope']):return state
    owner=getattr(controller,'_career_cast_owner',None)
    if owner is None:raise ValueError('Current role cosmetic speed owner unavailable')
    projection=prepare(owner,controller,state,context)
    if projection is None:raise ValueError('Current role cosmetic speed transaction unavailable')
    validate(projection)
    result=merge_state(projection,state);packets.extend(projection.packets)
    return result
