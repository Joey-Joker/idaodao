"""Original 15F target/path codec for an explicitly reconstructed pursuit.

Native 3BEFEF0 reserves caster/cooperator indices0/1, then targets2+.
DT_DASH171040 requires a path; its authored distance80 is NOT a rush length.
The caller supplies genuine sampled wire endpoints. This codec selects no
enemy, invents no coordinate conversion, applies no damage and writes no state.
"""
from dataclasses import dataclass
import math
import struct
from native_dungeon_packets import _cast_layout, _unit
from skill_protocol import build_cast_visual_probe, response
from skill_movement_protocol import MovePoint, with_move_path
from skill_cast_routines import START, DEFAULT


@dataclass(frozen=True)
class PursuitPlan:
    packet: bytes
    actor: int
    target: int
    flow: int
    scene: str
    start_wire: tuple
    end_wire: tuple
    distance: float
    policy: str

    def __post_init__(self):
        if type(self.scene) is not str or not 0 < len(self.scene) <= 256:
            raise ValueError('Pursuit scene')
        if (type(self.distance) not in (int,float) or not math.isfinite(self.distance)
                or not 0 <= self.distance <= 3800):
            raise ValueError('Pursuit described maximum38m distance')
        if type(self.policy) is not str or not self.policy:
            raise ValueError('Explicit pursuit policy')
        start = _point(self.start_wire); end = _point(self.end_wire)
        expected = build_pursuit_visual(self.actor,self.target,self.flow,start,end)
        if type(self.packet) is not bytes or self.packet != expected:
            raise ValueError('Pursuit packet/identity/path mismatch')
        object.__setattr__(self,'start_wire',start)
        object.__setattr__(self,'end_wire',end)


def _point(value):
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        raise ValueError('Sampled wire XYZ/layer required')
    for v in value[:3]:
        if type(v) is not int or not 0 <= v < 2**24:
            raise ValueError('Pursuit coordinate outside native path24')
    if type(value[3]) is not int or not 0 <= value[3] <= 255:
        raise ValueError('Pursuit layer')
    return tuple(value)


def build_pursuit_visual(actor, target, flow, start_wire, end_wire):
    """One17104201 DEFAULT, real enemy target2 and own-caster path0.

    Endpoint is the target's authoritative area at acceptance, not a client
    selected position or a fabricated fixed80-unit dash. No hit/event37.
    """
    _unit(actor, 1); _unit(target, 2)
    start = _point(start_wire); end = _point(end_wire)
    if start[3] != end[3]:
        raise ValueError('Cross-layer pursuit')
    direction = math.atan2(end[1]-start[1], end[0]-start[0])
    packet = build_cast_visual_probe(17104201, actor, flow,
        routine=START | DEFAULT, caster_direction=direction)
    packet = with_move_path(packet, [MovePoint(*start), MovePoint(*end)], direction)
    # Add the first ordinary target, preserving caster/cooperator indices and
    # all direction/path event indices. Target-array position0 is actorindex2.
    body = packet[12:32] + b'\x01' + struct.pack('>Q', target) + packet[33:]
    result = response(0x15f, body)
    targets, _, _, tags = _cast_layout(result)
    if targets != [target] or tags != [36, 31]:
        raise ValueError('Pursuit generated layout')
    return result
