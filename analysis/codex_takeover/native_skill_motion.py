"""Audited own-caster rush path, using actual client movement samples."""
import math
from skill_movement_protocol import MovePoint,with_move_path

# Exact runtime161030 DT_RUSH1700 resource; Taibai is human-verified.
# Other resources can rotate/reverse inside the Dash event itself, even if
# the top-level skill direction offset is zero. They require separate audit.
RUSH_DISTANCE={16103001:1700}
# Five-poisons basic-attack first branch has eight signed type3 segments.
# Preserve their native total (including real small retreat segments).
PATH_DISTANCE={**RUSH_DISTANCE,17100001:82.81644439697266,17105001:630,
               18101001:232.10400390625,16105001:87.13580322265625,
               18102201:-300}
PATH_PACKET_SKILL={17100001:17100101,18101001:18101101}

def apply_rush_path(packets,spell,direction,movement,*,profile=None):
    if spell not in PATH_DISTANCE:return packets,None
    from native_knack_effects import base_motion_overridden
    if base_motion_overridden(profile,spell):return packets,None
    if movement is None or not movement.sampled:
        raise ValueError('rush requires a native ground-position sample')
    x,y,z,layer=movement.position
    distance=PATH_DISTANCE[spell]
    end=MovePoint(round(x+math.cos(direction)*distance),round(y+math.sin(direction)*distance),z,layer)
    start=MovePoint(x,y,z,layer)
    packet_skill=PATH_PACKET_SKILL.get(spell,spell)
    matched=[int.from_bytes(p[12:16],'big')==packet_skill for p in packets]
    if not any(matched):raise ValueError('audited movement behavior packet absent')
    result=[with_move_path(p,[start,end],direction) if yes else p for p,yes in zip(packets,matched)]
    # Subsequent casts start at the issued endpoint; the next actual MOVE/STOP
    # sample replaces this prediction. This position is never saved as a spawn.
    movement.position=(end.x,end.y,end.z,end.layer)
    return result,dict(start=[x,y,z,layer],end=[end.x,end.y,end.z,end.layer],distance=distance)
