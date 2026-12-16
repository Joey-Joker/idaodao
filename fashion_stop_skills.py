"""原自有姿态的停止回调，阶段由现有 Entry 事务签发。"""
from dataclasses import dataclass

import fashion_held_props as held

_SEAL=object()
CANCEL=20182906
PROP_STOPS = {
    20182636: (20182637, (400430, 400431, 400432)),
    20182659: (20182660, (400485, 400486, 400487)),
    20182815: (20182816, (400652,)),
}


def callback_id(frame):
    """只接原取消事件触发的一条自身CastSkill，不接受其他回调语义。"""
    cells=lambda values:[(op['operation_name'],[a['value']for a in op['arguments']])for op in values]
    if cells(frame['conditions'])!=[('IsEventSkillAttrib',['ID',str(CANCEL)])]:return None
    ops=cells(frame['operations'])
    if len(ops)!=1 or ops[0][0]!='CastSkill':return None
    v=ops[0][1]
    if len(v)!=5 or v[:2]!=['EventSource','EventSource']or v[3:]!=['0','0']or not v[2].isdigit():return None
    from literal_skill_books import material
    sid=int(v[2]);row=material()['rows'].get(sid)
    if(row is None or row['words'][15]!=0x100 or row['selection']['method']!=5
        or row['selection']['identity']!=4 or not row['behaviorID']or row['costMP']or row['cdLength']
        or row['subSkills']['values']):return None
    return sid


@dataclass(frozen=True)
class Source:
    seal:object
    controller:object
    scope:tuple
    generation:int
    flow:int
    anchor:int
    producer:int
    buff:int
    serial:int
    skill:int
    row_sha256:str
    followup:tuple[int,str]|None
    def __deepcopy__(self,memo):return self


def prepare(controller,plan,context,before):
    if plan['spell']!=CANCEL:return
    from literal_skill_books import buff_material
    from native_common_skills import _event_predicate
    from native_entry_skills import duration
    matches=[]
    for buff in before.get('buffs',{}).get(str(controller.actor),{}).values():
        if(not buff.get('literal_book_source')or buff.get('source')!=controller.actor
            or buff['until']<=controller.clock()):continue
        anchor=buff.get('literal_book_anchor',buff['literal_book_source'])
        if anchor not in controller.profile.get('_literal_book_skills',()):continue
        for frame in buff_material()[buff['id']]['functions']['SkillOutFunc']['frames']:
            sid=callback_id(frame)
            if sid is not None and _event_predicate(controller,frame['conditions'],controller.row(CANCEL),before,context):
                matches.append((buff,anchor,sid))
    if not matches:return
    if len(matches)!=1:raise ValueError('Original cosmetic single stop callback required')
    buff,anchor,sid=matches[0];row=controller.stage_row(CANCEL,sid)
    if not row.get('literal_book_source'):raise ValueError('Original learned cosmetic stop closure unavailable')
    returning=sid==held.RETURN and buff['id']==held.BUTTERFLIES
    if sid==held.RETURN and buff['id']==held.WINDMILL:
        active=plan['state']['buffs'].get(str(controller.actor),{})
        if str(buff['id']) not in active:return
        raise ValueError('Original windmill stop did not clear its own pose')
    ctx=dict(context,literal_book_root=anchor)
    controller.check(row,plan['state'],ctx)
    for frame in row['functions']['PreCastFunc']['frames']:
        if(controller.condition(frame['conditions'],plan['state'],ctx)
            and any(op['operation_name']=='BlockEvent'for op in frame['operations'])):
            raise ValueError('original_cosmetic_stop_PreCastFunc_blocked')
    # PreCast属于开始站起的同一事务；1002原五秒绑定不能推迟到站起结束。
    casts,costs=controller.operations(row,'PreCastFunc',plan['state'],ctx,plan['packets'])
    if casts:raise ValueError('Original cosmetic nested stop PreCast unavailable')
    plan['costs'].update(costs)
    hold,delay=duration(row)
    plan['stages']=[dict(skill=sid,row=row,hold=hold,delay=delay,behavior=row['behaviorID'],
        override=None,open_routine=0x21 if delay else 0x101,default_routine=0x101,strike_type=0)]
    followup=None
    if returning:
        operations=row['functions']['LogicFunc']['frames'][0]['operations']
        values=[arg['value'] for arg in operations[0]['arguments']]
        if not held.return_step(sid,'LogicFunc',values):
            raise ValueError('Original butterfly return callback changed')
        terminal=controller.stage_row(CANCEL,held.CLEAR)
        plan['stages'][0]['hold']=int(values[3])/1000
        plan['stages'].append(dict(skill=held.CLEAR,row=terminal,hold=0,delay=0,
            behavior=terminal['behaviorID'],override=None,open_routine=0x101,default_routine=0x101,strike_type=0))
        followup=(held.CLEAR,terminal['raw_sha256'])
    plan['literal_book_anchor']=anchor
    plan['literal_stop_source']=Source(_SEAL,controller,tuple(plan['scope']),plan['generation'],plan['flow'],
        anchor,buff['literal_book_source'],buff['id'],buff['serial'],sid,row['raw_sha256'],followup)


def validate_phase(controller,phase,row,state,context):
    source=phase['literal_stop_source']
    if(type(source)is not Source or source.seal is not _SEAL or source.controller is not controller
        or phase['root']!=CANCEL
        or phase['kind']!='default'or phase.get('done')or not any(p is phase for p in controller.issued.values())
        or controller.generation!=source.generation or phase['generation']!=source.generation
        or phase['flow']!=source.flow or tuple(context['scope'])!=source.scope or controller.scope!=source.scope
        or source.anchor not in controller.profile.get('_literal_book_skills',())):
        raise ValueError('Original cosmetic stop phase source changed')
    ordinal=phase['ordinal']
    expected=(source.skill,source.row_sha256) if ordinal==1 else source.followup if ordinal==2 else None
    if phase['skill']!=row['id'] or expected!=(row['id'],row['raw_sha256']):
        raise ValueError('Original cosmetic stop phase row changed')
    if ordinal==2 and not any(p.get('literal_stop_source') is source and p['ordinal']==1
            and p.get('literal_stop_committed') for p in controller.issued.values()):
        raise ValueError('Original cosmetic stop callback not committed')
    buff=state.get('buffs',{}).get(str(controller.actor),{}).get(str(source.buff))
    if(buff is None or buff['serial']!=source.serial or buff['until']<=controller.clock()
        or buff.get('source')!=controller.actor or buff.get('literal_book_source')!=source.producer
        or buff.get('literal_book_anchor',source.producer)!=source.anchor):
        raise ValueError('Original cosmetic stop pose instance changed')
    from literal_skill_books import buff_material
    if not any(callback_id(f)==source.skill for f in buff_material()[source.buff]['functions']['SkillOutFunc']['frames']):
        raise ValueError('Original cosmetic stop callback changed')


def publish_prop_stop(owner, packets):
    """转发本次收势动作，在状态移除后刷新旁观姿态。"""
    controller = owner.entry
    for packet in packets:
        if (len(packet) == 32 and packet[4:8] == b'\0\0\x01\x62'
                and int.from_bytes(packet[12:20], 'big') == controller.actor
                and int.from_bytes(packet[28:32], 'big') == held.BUTTERFLIES):
            # 蝴蝶儿飞的第二段只有状态移除消息。
            owner.publish_current()
            continue
        if packet[4:8] != b'\0\0\x01\x5f':
            continue
        phase = controller.authorize(packet)
        if phase is None or phase['root'] != CANCEL:
            continue
        source = phase.get('literal_stop_source')
        if source is None or source.scope != controller.scope:
            continue
        butterfly = source.anchor == held.ROOT and source.buff == held.BUTTERFLIES
        if butterfly:
            stops = held.RETURN, (held.BUTTERFLIES,)
        elif source.anchor == held.ROOT:
            stops = held.FOLD_UMBRELLA, held.UMBRELLAS
        else:
            stops = PROP_STOPS.get(source.anchor)
        if stops is None:
            continue
        stop, buffs = stops
        if phase['skill'] != stop or source.skill != stop or source.buff not in buffs:
            continue
        committed = phase.get('literal_stop_committed')
        routine = packet[35:37]
        cue = (committed and routine == b'\x01\x01' if butterfly
               else phase['kind'] == 'open' and routine == b'\0\x21')
        if cue:
            if phase.get('prop_stop_published'):
                continue
            phase['prop_stop_published'] = True
            if owner.publish_current():
                owner.tx.manager.peers.prop_stop(owner.tx.lease, source, packet)
        elif committed:
            owner.publish_current()


def finish_umbrella(controller, phase, state, packets):
    source = phase['literal_stop_source']
    if source.skill != held.FOLD_UMBRELLA or source.buff not in held.UMBRELLAS:
        return
    # 破云的原结束行为收伞，SkillLogical 不清该伞的状态。
    # DEFAULT 到达原 4.5 秒施放终点时，离线状态同时移除同一实例。
    row = state['buffs'][str(controller.actor)].pop(str(source.buff))
    from native_buff_protocol import build_buff_remove
    packets.append(build_buff_remove(controller.actor, source.buff, row['serial']))
