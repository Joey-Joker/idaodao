"""驱影使用原始影子动作；伤害仍由已提交的玩家施放结算。"""
import math
from skill_protocol import build_cast_visual_probe
from native_zhenwu_shadow import shadow_actor_id
from native_zhenwu_target_visuals import aim_packet,orbit_points
from native_puppet_protocol import build_puppet_turn
from skill_movement_protocol import MovePoint,build_move_event
from common_motion_protocol import append_events

def heguang_path(e,active,target,flow,*,approach,targets=None):
    origin=active['shadow_wire'];point=target.wire
    angle=math.atan2(origin[1]-point[1],origin[0]-point[0])
    # 原181081 Dash距目标-300；181082 Dash距目标-100、转角50度。
    # 已存在的影子沿协议路径接近/换位，不依赖仅播放Dash来改变实体位置。
    radius=300 if approach else 100
    if not approach:angle+=math.radians(50)
    end=(round(point[0]+math.cos(angle)*radius),round(point[1]+math.sin(angle)*radius),point[2],point[3])
    direction=math.atan2(point[1]-end[1],point[0]-end[0])
    raw=build_cast_visual_probe(18108101 if approach else 18108201,e.actor,flow,routine=0x101,caster_direction=direction)
    raw=append_events(raw,[build_move_event([MovePoint(*origin),MovePoint(*end)],direction,target_index=1)])
    raw=aim_packet(raw,direction,tuple(t.actor for t in targets) if targets is not None else (target.actor,),cooperator=True)
    active['shadow_wire']=end
    active['shadow_position']=(end[0],end[1],target.physical[2],end[3])
    return [build_puppet_turn(shadow_actor_id(e.actor),direction),raw]

def heguang_start(e,active,target,flow):
    return heguang_path(e,active,target,flow,approach=True)

# 原始驱影 Logic：180106 -> 18105101；180107 -> 18108101 -> 18108201。
# 资源留存：static/skills/a352e2b7a20141829ac91cfd3a3407e3_driver_resources_164755.jsonl
def stage_packets(e,active,job,targets):
    parent=active['window'].paid.root;direction=active['direction'];flow=job['wire_flow']
    if parent==18108001 and targets:return heguang_path(e,active,targets[0],flow,approach=False,targets=targets)
    if targets and parent!=18101001:
        origin=active['shadow_wire'];point=targets[0].wire
        direction=math.atan2(point[1]-origin[1],point[0]-origin[0])
    if parent==18103001:
        # 微明接管后，原来的剩余段由已存在的影子发出。
        raw=build_cast_visual_probe(job['spec'].row['id'],shadow_actor_id(e.actor),flow,
            routine=0x101,caster_direction=direction)
        if targets:
            from skill_movement_protocol import MovePoint,with_move_path
            xy=orbit_points(origin,point,turn=True)
            points=[MovePoint(round(x),round(y),round(origin[2]if i==0 else point[2]),point[3])for i,(x,y)in enumerate(xy)]
            raw=with_move_path(raw,points,direction)
            end=points[-1];active['shadow_wire']=(end.x,end.y,end.z,end.layer)
            active['shadow_position']=(end.x,end.y,targets[0].physical[2],end.layer)
            direction=math.atan2(point[1]-end.y,point[0]-end.x)
    else:
        skill=18101501 if parent==18101001 else 18105101 if parent==18105001 else 18108201
        routine=0x100 if parent==18101001 else 0x21 if parent==18105001 else 0x101
        raw=build_cast_visual_probe(skill,e.actor,flow,routine=routine,caster_direction=direction)
    raw=aim_packet(raw,direction,tuple(t.actor for t in targets),cooperator=parent!=18103001)
    return [raw]
