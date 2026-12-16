"""Track own-client native movement samples; never generate movement or echoes.

4 codec393E640: count<=20, count*3922B50 XYZ/layer, pathID, direction-sync,
direction, speed, acceleration, behavior-param. C directly uses3922B50.
The first path point is the reported start; later points are destinations.
Initial scene coordinates remain unsampled until an owned request reports a point.
"""
import math
import struct


def _position(value):
    if not isinstance(value,(tuple,list)) or len(value)!=4:
        raise ValueError('position requires XYZ and layer')
    if any(type(v) is not int or not -(1<<31)<=v<(1<<31) for v in value[:3]):
        raise ValueError('XYZ must fit native signed32 coordinates')
    if type(value[3]) is not int or not 0<=value[3]<=255:
        raise ValueError('layer must fit native byte')
    return tuple(value)


class MovementState:
    def __init__(self,actor,initial_xyzlayer):
        if type(actor) is not int or not 0<actor<(1<<64):
            raise ValueError('invalid actor RID')
        self.actor=actor
        self.position=_position(initial_xyzlayer)
        self.sampled=False
        self.path_id=None
        self.moving=False

    def observe(self,mid,inner):
        """Return whether this is4/C; malformed or foreign requests raise.

        A valid count-zero4 is consumed but supplies no sample. Full validation
        precedes mutation, including trailing fields and ownership. No timeout
        extrapolation or use of a future path endpoint occurs here.
        """
        if mid not in (0x4,0xc):return False
        if not isinstance(inner,(bytes,bytearray)) or len(inner)<28:
            raise ValueError('short movement request')
        size,opcode=struct.unpack_from('>II',inner)
        owner,selector=struct.unpack_from('>QI',inner,16)
        if size!=len(inner) or opcode!=mid or selector!=mid:
            raise ValueError('movement envelope mismatch')
        if owner!=self.actor:
            raise ValueError('movement sample must belong to selected actor')
        if mid==0xc:
            if len(inner)!=41:raise ValueError('stop requires exactly13-byte position')
            point=_position(struct.unpack_from('>iiiB',inner,28))
            path_id=self.path_id
        else:
            if len(inner)<50:raise ValueError('short move path')
            count=struct.unpack_from('>i',inner,28)[0]
            if not 0<=count<=20 or len(inner)!=50+count*13:
                raise ValueError('move path count/length mismatch')
            points=[_position(struct.unpack_from('>iiiB',inner,32+i*13)) for i in range(count)]
            path_id,dir_sync,direction,speed,acceleration,behavior=struct.unpack_from('>IBfIiB',inner,32+13*count)
            if not math.isfinite(direction):raise ValueError('nonfinite movement direction')
            point=points[0] if points else None
        if point is not None:
            self.position=point
            self.sampled=True
            self.path_id=path_id
            self.moving=mid==0x4 and len(points)>1 and speed>0
        return True
