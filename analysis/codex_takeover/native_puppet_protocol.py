"""Native DA3/type9 puppet list:396b800/396b4d0 and3922b50.

Caller chooses resource-audited config IDs and owns the entity lifecycle.
This codec does not grant buffs or substitute the owner for a puppet.
"""
from dataclasses import dataclass
import struct
import math
from native_items import response

def build_puppet_turn(actor,direction):
    """BC_TURN updates actor-data heading as well as the physics target.

    Event36 alone updates only a skill vector/physics direction. Caller must
    ensure the native non-local-control gate permits this puppet's turn.
    """
    if type(actor) is not int or not 0<actor<2**64 or actor>>48!=0x1f:
        raise ValueError('expected owned puppet RID')
    if not isinstance(direction,(int,float)) or not math.isfinite(direction):
        raise ValueError('finite puppet direction required')
    return response(0xb,struct.pack('>Qf',actor,direction))

@dataclass(frozen=True)
class PuppetState:
    actor:int
    owner:int
    config:int
    state:int
    selectable:int
    index:int
    x:int
    y:int
    z:int
    layer:int=0

def build_puppet_sync(owner,states):
    states=list(states)
    if type(owner) is not int or not 0<owner<2**64 or not 1<=len(states)<=10:
        raise ValueError('puppet owner/count')
    body=struct.pack('>QBBBB',owner,1,0,9,len(states))
    for s in states:
        if type(s.actor) is not int or not 0<s.actor<2**64 or s.actor==owner or s.owner!=owner:
            raise ValueError('puppet identity')
        if type(s.config) is not int or not 0<s.config<2**32 or s.state not in (0,1,2) or s.selectable not in (0,1) or not 0<=s.index<=5:
            raise ValueError('puppet resource/state')
        if any(type(v) is not int or not -2**31<=v<2**31 for v in (s.x,s.y,s.z)) or not 0<=s.layer<=255:
            raise ValueError('puppet position')
        body+=struct.pack('>QQIBBBiiiB',s.actor,s.owner,s.config,s.state,s.selectable,s.index,s.x,s.y,s.z,s.layer)
    return response(0xda3,body)
