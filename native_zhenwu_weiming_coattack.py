"""NPC settlement for the original delayed Chongying Weiming CastSkill edges."""
from dataclasses import dataclass,replace
import copy,math

from native_dungeon_damage import damage_row
from native_player_combat_weiming import NATIVE
from native_player_combat_skills import WEIMING
from native_career_mechanic_state import profile_fingerprint

KEY='zhenwu_weiming_coattacks'
POLICY='original Weiming CastSkill rows and callback delays; LOCAL 18104201 immediate post-commit trigger'
# SkillLogicalZW: child ID, callback delay in ms, reach, raw damage words.
EDGES={
    18104101:(18114101,1300,0,(8,5,1044129635,1047212348,0)),
    # LOCAL: the original row has no callback; trigger after commit with the child's exact fields.
    18104201:(18114201,0,450,(8,6,1048818988,1050976887,0)),
    18104301:(18114301,0,450,(8,6,1051285158,1054059599,0)),
    18104401:(18114401,400,450,(8,6,1055600956,1058209477,0)),
    18104501:(18114501,1000,600,(8,9,1060136173,1063026216,0)),
}


@dataclass(frozen=True)
class Source:
    sequence:object
    target:int
    target_generation:int
    skill:int
    due:float
    until:float


def schedule(phase,state,primary):
    issued=phase.issued
    if issued['root']!=WEIMING or primary is None or primary['killed'] or phase.facts.get('target_is_player'):
        return
    seq=issued['career_sequence'].sequence
    if seq.plan['original_manual_chain'].get(NATIVE) is not True:return
    stage=seq.plan['stages'][issued['ordinal']-1]
    edge=EDGES.get(stage['wire_skill'])
    if edge is None:return
    skill,delay,_,_=edge
    e=phase.controller
    target=phase.facts['target']
    if not target or target!=primary['target']:raise ValueError('微明影击缺少本体选中目标')
    event=f'tick:weiming-coattack:{seq.plan["generation"]}:{seq.plan["flow"]}:{skill}'
    source=Source(seq,target,phase.facts['target_generation'],skill,phase.facts['now']+delay/1000,issued['expires'])
    caps=e.__dict__.setdefault('_weiming_coattack_sources',{})
    for key,previous in tuple(caps.items()):
        if previous.sequence.scope!=phase.scope or previous.until<=e.clock():del caps[key]
    jobs=state['status'].setdefault(KEY,{})
    jobs[event]=source.due
    caps[event]=source


def due(e,now):
    jobs=(e.state or {}).get('status',{}).get(KEY,{})
    return next((key for key,at in jobs.items() if at<=now+1e-6),None)


def _bound(e,key,scope,now):
    c=e.__dict__.get('_weiming_coattack_sources',{}).get(key)
    if c is None:raise ValueError('微明影击的已付款本体来源已回收')
    stage,edge=owned_stage(e,c,scope,now)
    return c,stage,edge


def owned_stage(e,c,scope,now):
    from native_career_sequence import _payload
    seq=c.sequence
    if (seq.controller is not e or seq.scope!=scope or e.scope!=scope or now>=c.until
        or seq.profile_sha256!=profile_fingerprint(e.profile) or seq.payload_sha256!=_payload(seq)
        or seq.token not in e._career_sequence_receipts or not e.handles(WEIMING)):
        raise ValueError('微明影击的已付款本体来源失效')
    stages=[s for s in seq.plan['stages'] if s.get('wire_skill') in EDGES and EDGES[s['wire_skill']][0]==c.skill]
    stage,=stages
    shadow=e._career_cast_owner.c.shadow
    if not shadow or not shadow.created or shadow.owner!=e.actor or shadow.bindings[0][:2]!=(0,stage['weiming_shadow'][0]):
        raise ValueError('微明影击的原傀儡槽 0 已失效')
    return stage,EDGES[stage['wire_skill']]


def prepare_tick(e,state,facts,registry,shared_event):
    key=due(e,facts['now'])
    if key is None or shared_event is not None and shared_event[0]!=key:return []
    del state['status'][KEY][key]
    from native_career_target_registry import selected
    try:
        cap,stage,edge=_bound(e,key,facts['scope'],facts['now'])
        target=selected(registry,cap.target)
    except ValueError:
        return []
    actor,origin=stage['weiming_shadow']
    reach=edge[2]
    distance=math.dist(target.physical[:3],origin[:3])
    if (target.generation!=cap.target_generation or target.physical[3]!=origin[3]
        or abs(target.physical[2]-origin[2])>300 or reach and distance>reach
        or cap.skill!=18114101 and e.members(state,target.actor,'ID',161140,facts['now'])):
        return []
    return [dict(kind='followup_damage',source_root=WEIMING,target=target.actor,empower_receipt=key,
                 weiming_coattack=key,original_numeric_leaf=cap.skill,damage_source_actor=actor,
                 coattack_origin=origin,coattack_reach=reach or max(1,math.ceil(distance)),
                 coefficient_policy=POLICY,trigger_recursive=False)]


def coefficient(e,action,context):
    cap,stage,edge=_bound(e,action['weiming_coattack'],context['scope'],context['now'])
    if (action['target']!=cap.target or action['original_numeric_leaf']!=cap.skill
        or (action['damage_source_actor'],action['coattack_origin'])!=stage['weiming_shadow']):
        raise ValueError('微明影击的原子段、傀儡或选中目标改变')
    from native_dungeon_damage import catalog_from_profile
    catalog=catalog_from_profile(e.profile)
    catalog['nodes'][str(WEIMING)]=coefficient_node(e.row(WEIMING),edge,edge[2] or action['coattack_reach'])
    return WEIMING,None,WEIMING,False,catalog


def coefficient_node(row,edge,reach):
    from native_dungeon_damage import _raw_node
    row['words'][24:29]=edge[3]
    row['selection'].update(refPoint=1,cooperatorType=1,distanceMin=0,distanceMax=reach,heightMax=300)
    node=_raw_node(row)
    node.update(has_logic=False,functions={},declared_subskills=[])
    return node


def caster(action,value):
    return replace(value,position=action['coattack_origin'],attack_source_actor=action['damage_source_actor'])


def hit_effects(primitive,state,target,plan,context):
    if not plan['hits'][0]['hit']:
        return primitive
    from native_career_effects import prepare,_fingerprint
    e=primitive.controller;now=context['now']
    # 珑铸只刷新自身命中租约，不把影击递归送入其他命中增益。
    lease=prepare(e,[dict(kind='stat_lease',source_root=WEIMING,feature='longzhu.hit_rate',
        target=e.actor,seconds=2,modifiers={'hit_rate_add':.09})],state,context,registry=target.registry)
    state['status']['career_effect_leases']=lease.state['status']['career_effect_leases']
    primitive=replace(primitive,state=copy.deepcopy(state),applied=(*primitive.applied,*lease.applied),payload_sha256='')
    primitive=replace(primitive,payload_sha256=_fingerprint(primitive))
    from native_zhenwu_visual_resources import WEIMING_SHADOW_CONTROL,WEIMING_SHADOW_DEFENDER_BUFFS
    buffs=WEIMING_SHADOW_DEFENDER_BUFFS.get(plan['original_numeric_leaf'])
    if buffs is None or plan['killed']:
        return primitive
    before=target.before
    if (before.get('control_immune') is True or before.get('super_armor') is True
        or before.get('superarmor') is True or now<before.get('super_armor_until',0)):
        return primitive
    from native_career_effects import POLICY,TargetPatch
    from native_longshou_party import SharedNpcTarget
    clone=copy.copy(primitive.controller);clone.serial=primitive.after_serial
    packets=[];deadlines={}
    for buff,duration in buffs:
        clone.add_buff(state,target.actor,buff,duration,packets,at=now,native_statuses=((12,1),))
        row=state['buffs'][str(target.actor)][str(buff)]
        row.update(career_effect_source=WEIMING,career_effect_scope=primitive.scope)
        deadlines[str(buff)]=row['until']
    targets={p.target.actor:p for p in primitive.targets}
    previous=targets.get(target.actor)
    changes=copy.deepcopy(previous.changes) if previous is not None else {}
    airborne=deadlines.get('1004')
    if airborne is not None:
        state['status']['career_controls'][str(target.actor)]=dict(control='knockup',until=airborne,
            source=WEIMING,scope=primitive.scope,generation=target.generation,native_animation_verified=False,policy=POLICY)
    if type(target) is SharedNpcTarget:
        control=changes.setdefault('career_shared_control',{})
        control[WEIMING_SHADOW_CONTROL]=deadlines
        if airborne is not None:
            control.update(until=airborne,airborne_until=airborne,bound_until=deadlines['1001'])
    else:
        if target.registry.private and before.get('step'):
            changes.update(physical=target.physical,wire=target.wire)
        if 'step' in before:changes['step']=None
        active={buff:at for buff,at in before.get(WEIMING_SHADOW_CONTROL,{}).items() if now<at}
        changes[WEIMING_SHADOW_CONTROL]={**active,**deadlines}
        if airborne is not None:
            changes['career_control_until']=max(before.get('career_control_until',0),airborne)
            changes['shangshan_bound_until']=max(before.get('shangshan_bound_until',0),deadlines['1001'])
        from native_dungeon_packets import build_npc_stop
        packets.append(build_npc_stop(target.actor,tuple(round(v) for v in target.wire[:3])+(target.wire[3],),0.))
    targets[target.actor]=TargetPatch(target,changes)
    result=replace(primitive,state=copy.deepcopy(state),packets=(*primitive.packets,*packets),
                   targets=tuple(targets[k] for k in sorted(targets)),after_serial=clone.serial,payload_sha256='')
    return replace(result,payload_sha256=_fingerprint(result))


def packets(action):
    from skill_protocol import build_cast_visual_probe
    from native_dungeon_packets import append_damage_feedback,with_cooperator_slot
    out=[]
    for quote in action.quotes:
        plan=quote['damage_plan']
        key=plan.get('weiming_coattack')
        if key is None:continue
        cap=action.controller._weiming_coattack_sources[key]
        packet=build_cast_visual_probe(cap.skill,action.controller.actor,cap.sequence.plan['flow'],
                                      routine=0x101,caster_direction=cap.sequence.plan['direction'],target=cap.target)
        packet=with_cooperator_slot(packet,0)
        if plan['damage']:
            packet=append_damage_feedback(packet,[damage_row(cap.target,plan)])
        out.append(packet)
    return out
