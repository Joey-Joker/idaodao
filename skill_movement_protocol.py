"""Native scene and cast path codecs; coordinates are already in wire units.

Caller owns authoritative start/end and collision policy. This module never
chooses an endpoint or infers movement distance from a skill ID.
"""
from dataclasses import dataclass
import math
import struct

@dataclass(frozen=True)
class MovePoint:
    x:int
    y:int
    z:int
    layer:int=0

@dataclass(frozen=True)
class MoveSegment:
    type:int=0
    blocked:int=0
    parameter:int=0

def _uint(value,bits):
    if not isinstance(value,int) or not 0<=value<(1<<bits):
        raise ValueError(f'expected uint{bits}: {value!r}')
    return value

def build_big_jump_path(actor_id, points, direction, *, move_type, direction_sync):
    """Build scene opcode 0x14 using the native decoder at 0x3BE2380.

    Points are signed XYZ and a layer byte. Direction is in radians
    (the native receiver converts it to degrees at 0x2F508D0).
    """
    points = tuple(points)
    if not 1 <= len(points) <= 20:
        raise ValueError('big jump requires 1..20 path points')
    if not math.isfinite(direction):
        raise ValueError('direction must be finite radians')
    body = struct.pack('>QBB', _uint(actor_id, 64), _uint(move_type, 8), len(points))
    body += b''.join(struct.pack('>iiiB', point.x, point.y, point.z, _uint(point.layer, 8))
                     for point in points)
    body += struct.pack('>Bf', _uint(direction_sync, 8), direction)
    return struct.pack('>III', 12 + len(body), 0x14, 0x14) + body

def build_move_event(points, direction, *, target_index=0, segments=None):
    """Event31 schema3bea670/3bea7c0, with per-point segment descriptors.

    Angles are radians. Consumer2cc5fd4 divides u16 angle by10000.
    Negative angles are wrapped, never negated or reversed.
    """
    points=list(points)
    if not 2<=len(points)<=17:raise ValueError('movement requires2..17 path points')
    if not isinstance(direction,(int,float)) or not math.isfinite(direction):
        raise ValueError('direction must be finite radians')
    if segments is None:segments=[MoveSegment() for _ in points]
    segments=list(segments)
    if len(segments)!=len(points):raise ValueError('native descriptor count must equal point count')
    heading=int((direction%(2*math.pi))*10000)
    result=struct.pack('>BBHB',31,_uint(target_index,8),heading,len(points))
    for point in points:
        result+=b''.join(_uint(v,24).to_bytes(3,'big') for v in (point.x,point.y,point.z))
        result+=bytes([_uint(point.layer,8)])
    for seg in segments:
        if seg.type not in (0,1,2):raise ValueError('unverified native segment type')
        if seg.blocked not in (0,1):raise ValueError('blocked must be0/1')
        result+=bytes([seg.type,seg.blocked])
        if seg.type==1:result+=struct.pack('>H',_uint(seg.parameter,16))
        elif seg.parameter:raise ValueError('parameter only exists for type1')
    return result

def with_move_path(packet,points,direction,*,segments=None):
    """Append event31 to our exact minimal or direction-enriched cast reply."""
    if len(packet)<46 or struct.unpack_from('>III',packet)!=(len(packet),0x15f,0x15f):
        raise ValueError('invalid15f envelope')
    if packet[32]!=0:raise ValueError('only caster-only visual packets supported')
    if not ((len(packet)==46 and packet[37]==0) or
            (len(packet)==53 and packet[37]==1 and packet[38:40]==b'\x24\0') or
            (len(packet)==60 and packet[37]==2 and packet[38:40]==b'\x24\0' and packet[45:47]==b'\x24\1')):
        raise ValueError('unknown existing15f event layout')
    event=build_move_event(points,direction,segments=segments)
    result=bytearray(packet[:-8]+event+packet[-8:])
    result[37]+=1
    struct.pack_into('>I',result,0,len(result))
    return bytes(result)
