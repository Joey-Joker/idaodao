"""61900出生动作的可回归离线投影；空间规则明确标为LOCAL。"""
import struct
from skill_movement_protocol import MovePoint,with_move_path
from skill_protocol import build_cast_visual_probe
import heart_sword_content as content


def _append_event(packet,event_id,payload=b''):
    if struct.unpack_from('>III',packet)!=(len(packet),0x15f,0x15f) or packet[32]!=0:
        raise ValueError('birth motion requires a caster-only 15F packet')
    count=packet[37]
    if count==255:raise ValueError('birth motion event count overflow')
    result=bytearray(packet[:-8]+bytes((event_id,))+payload+packet[-8:])
    result[37]=count+1
    struct.pack_into('>I',result,0,len(result))
    return bytes(result)


def prepare_jump(node,flow,direction):
    source=content.birth_motion_resources();motion=source['motions']['jump']
    x,y,z,layer=node['wire'];apex=z+source['local_policy']['height_cm']
    points=(MovePoint(x,y,z,layer),MovePoint(x,y,apex,layer),MovePoint(x,y,z,layer))
    packet=build_cast_visual_probe(motion['skill_id'],node['actor'],flow,routine=0x101,
        caster_direction=direction)
    packet=with_move_path(packet,points,direction)
    return _append_event(packet,54)


def prepare_smash(node,flow,direction):
    motion=content.birth_motion_resources()['motions']['smash']
    packet=build_cast_visual_probe(motion['skill_id'],node['actor'],flow,routine=0x101,
        caster_direction=direction)
    return _append_event(packet,47,b'\0')


def start(node,now,direction):
    source=content.birth_motion_resources();jump=source['motions']['jump'];local=source['local_policy']
    duration=jump['left']+jump['time']
    origin,wire=node['physical'],node['wire']
    node['step']=dict(path=[origin,origin],wires=[wire,wire],times=[0.,duration],
        begin=now,end_at=now+duration,
        self_arc=dict(m_fLeftTime=jump['left'],m_fTime=jump['time'],m_fHeight=local['height_cm']))
    return dict(phase='jump',begin=now,jump_end=now+duration,
        smash_at=now+duration+local['smash_after_jump_ms']/1000,
        smash_end=None,direction=direction)
