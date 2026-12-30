"""真武目标动作与原始准备阶段；伤害与位移仍走原事务。"""
import math,struct
from native_dungeon_damage import damage_row
from native_career_target_registry import bind,selected

TARGETED=frozenset((18103001,18105001,18108001,18114001))

def adapt(e,plan,context):
    if e.profile['id']!=0:return plan
    if plan['spell']==18114001:
        from native_career_sequence import _stage
        if [s['skill']for s in plan['stages']]!=[18115201]:raise ValueError('无迹原始伤害分支已改变')
        # 18115101/181059负责追空动画，18115201/181259提供位移曲线和伤害。
        lead=_stage(e,18114001,18115101);lead['hold']=0
        plan['stages'].insert(0,lead)
        if context.get('target_is_player')is True:
            import copy
            from native_player_combat_wuji import FLAG
            plan[FLAG]=copy.deepcopy(context[FLAG])
    if plan['spell']==18112101:
        # 原始SD_SELF：锁定施放当时身体朝向，后续剑墙和选区使用同一值。
        if context.get('original_native_facing_origin')=='original-owned-actor-direction-read-only':
            plan['direction']=context['original_native_facing_radians']
    return plan

def aim_packet(packet,direction,targets=(),*,cooperator=False):
    """在现有动作、路径事件之后设置朝向，并保留后续命中索引。"""
    from native_career_motion_owner import _events
    events=[v for v in _events(packet)if not(v[0]==36 and(v[1]==0 or cooperator and v[1]==1))]
    events.append(struct.pack('>BBfB',36,0,direction,1))
    if cooperator:events.append(struct.pack('>BBfB',36,1,direction,1))
    out=bytearray(packet[:38]+b''.join(events)+packet[-8:]);out[37]=len(events)
    struct.pack_into('>I',out,0,len(out));out=bytes(out)
    if targets:
        if out[32]:raise ValueError('目标绑定必须早于伤害反馈')
        out=bytearray(out[:32]+bytes([len(targets)])+b''.join(struct.pack('>Q',a)for a in targets)+out[33:])
        struct.pack_into('>I',out,0,len(out));out=bytes(out)
    return out

def phase_visual(e,phase,packet,context):
    if e.profile['id']!=0 or e.profile.get('_description_semantics_enabled')is not True:return packet
    root=phase['root'];owner=e._career_cast_owner
    if root==18109501 and phase['kind']=='default' and phase['career_sequence'].sequence.recast:
        # Only the outgoing action uses the original follow-up ID. Entry receipts retain the paid root.
        from native_career_daquying_request import SHOUZHONG_SECOND
        return packet[:12]+SHOUZHONG_SECOND.to_bytes(4,'big')+packet[16:]
    if root==18112101:
        if phase['kind']=='root':return packet
        direction=phase['career_sequence'].sequence.plan['direction']
        if phase['kind']=='default'and phase['skill']==18112201 and phase['ordinal']==2:
            # 三个原生剑墙行为均有槽位1的400cm Dash；武曲另有-400视觉调整。
            # 只给首次施放补影子路径，持续伤害不重播，也不移动玩家。
            from common_motion_protocol import append_events
            from skill_movement_protocol import MovePoint,build_move_event
            origin=e.pending['plan']['_career_cast'].original_context['wire_position']
            end=(round(origin[0]+400*math.cos(direction)),round(origin[1]+400*math.sin(direction)),*origin[2:])
            packet=append_events(packet,[build_move_event([MovePoint(*origin),MovePoint(*end)],direction,target_index=1)])
        return aim_packet(packet,direction,cooperator=True)
    if root not in TARGETED or phase['kind']=='root':return packet
    target=context.get('target');targets=()
    direction=owner.casts[(root,phase['flow'])]['request']['caster_direction']
    from native_player_combat_heguang import pojun_area_phase
    if target and not pojun_area_phase(e,phase):
        actual=selected(bind(owner,e,context),target);origin=context['position']
        from native_career_motion_owner import _events
        for ev in _events(packet):
            if ev[0]==31 and ev[1]==0:
                at=5+(ev[4]-1)*10
                origin=(int.from_bytes(ev[at:at+3],'big'),int.from_bytes(ev[at+3:at+6],'big'))
        direction=math.atan2(actual.physical[1]-origin[1],actual.physical[0]-origin[0]);targets=(target,)
    return aim_packet(packet,direction,targets)

def phase_packets(e,phase,packets,*,motion=None):
    job=motion.proposal.job if motion is not None else None
    feature=job.action.get('feature') if job is not None else None
    if feature in ('daquying.second','shangshan.pursuit'):
        bound=job.authority
        second=bound.cast_plan.get('ack_spell')
        if feature=='shangshan.pursuit':
            from native_career_daquying_request import SHANGSHAN_PURSUIT
            second=SHANGSHAN_PURSUIT
        if second is not None:
            # HP feedback verifies the paid root. Project the acknowledged skill only on the outgoing DEFAULT.
            identity=struct.pack('>IIQ',0x15f,bound.root,e.actor)
            alias=second.to_bytes(4,'big')
            for i,packet in enumerate(packets):
                if packet[8:24]!=identity:continue
                offset=33+8*packet[32]
                flow,routine=struct.unpack_from('>HH',packet,offset)
                if flow==bound.flow and routine in (0x100,0x101):
                    packet=packet[:12]+alias+packet[16:]
                    if feature=='shangshan.pursuit' and not packet[32]:
                        packet=aim_packet(packet,job.direction,(job.target.actor,))
                    packets[i]=packet
    if(e.profile['id']!=0 or e.profile.get('_description_semantics_enabled')is not True
        or phase['root']!=18112101 or phase['kind']=='root' or phase['ordinal']>2):return packets
    # 剑墙挂在槽位1；技能方向事件不写actor-data朝向。先同步原生转向，
    # 再发送本阶段的行为方向，沿用普攻驱影已使用的同一协议。
    from native_puppet_protocol import build_puppet_turn
    from native_zhenwu_shadow import shadow_actor_id
    direction=phase['career_sequence'].sequence.plan['direction']
    return [build_puppet_turn(shadow_actor_id(e.actor,1),direction),*packets]

def shangshan_counter_hit(plan,flow,caster_position,target_position):
    from native_player_combat_skills import SHANGSHAN_COUNTER
    from native_dungeon_packets import append_damage_feedback
    from skill_protocol import build_cast_visual_probe

    dx=target_position[0]-caster_position[0]
    dy=target_position[1]-caster_position[1]
    direction=math.atan2(dy,dx) if dx or dy else None
    packet=build_cast_visual_probe(SHANGSHAN_COUNTER,plan['caster'],flow,routine=0x101,
                                  caster_direction=direction,target=plan['target'])
    return append_damage_feedback(packet,[damage_row(plan['target'],plan)])


def orbit_points(origin,target,*,turn,reach=300):
    """本地绕身路径：限定原技能攻击距离，每个后续输入转过四分之一圈。"""
    dx,dy=origin[0]-target[0],origin[1]-target[1]
    angle=math.atan2(dy,dx);radius=math.hypot(dx,dy)
    delta=math.pi/2 if turn else 0
    points=[origin[:2]]
    for i in range(1,4):
        step=i/3;r=radius+(reach-radius)*step;a=angle+delta*step
        points.append((target[0]+math.cos(a)*r,target[1]+math.sin(a)*r))
    return points
