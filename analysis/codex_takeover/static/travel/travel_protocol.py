"""Pure original map, instance, and island transport wire codecs; no live side effects.

Decoder routes and field labels are retained beside this module. This does
not choose destinations, waive costs, move a character, or claim a complete
scene transition. The owning server must validate resources and state first.
"""
import math,struct

MAP_TELEPORT_REQ=0x4e25
MAP_TELEPORT_RSP=0x4e26
INSTANCE_TRANSPORT_REQ=0x4e21
INSTANCE_TRANSPORT_RSP=0x4e22
TRANS_BACK_REQ=0x4e2f
TRANS_BACK_RSP=0x4e30
ISLAND_TELEPORT_REQ=0x701f
ISLAND_TELEPORT_RSP=0x7020

def _integer(value,lo,hi):
    if type(value) is not int or not lo<=value<=hi:raise ValueError('Transport integer outside original native field')
    return value

def _request(data,mid,actor,size):
    _integer(actor,1,2**64-1)
    if type(data) is not bytes or len(data)!=28+size:raise ValueError('Unexpected transport request shape')
    length,outer,zero,tick,rid,selector=struct.unpack_from('>IIIIQI',data)
    if length!=len(data) or outer!=mid or selector!=mid or zero!=0 or rid!=actor:
        raise ValueError('Transport request identity/selector mismatch')
    return data[28:]

def response(mid,body):
    _integer(mid,0,2**32-1)
    if type(body) is not bytes:raise ValueError('Native transport response bytes required')
    return struct.pack('>III',12+len(body),mid,mid)+body

def decode_teleport(data,actor):
    point,skip=struct.unpack('>Ii',_request(data,MAP_TELEPORT_REQ,actor,8))
    return dict(teleport_id=point,skip_cd=skip)

def teleport_response(teleport_id,error=0,skip_cd=0,entry_level=0):
    return response(MAP_TELEPORT_RSP,struct.pack('>Iiii',
        _integer(teleport_id,0,2**32-1),_integer(error,-2**31,2**31-1),
        _integer(skip_cd,-2**31,2**31-1),_integer(entry_level,-2**31,2**31-1)))

def decode_instance_transport(data,actor):
    return dict(instance=struct.unpack('>Q',_request(data,INSTANCE_TRANSPORT_REQ,actor,8))[0])

def instance_transport_response(error=0):
    return response(INSTANCE_TRANSPORT_RSP,struct.pack('>i',_integer(error,-2**31,2**31-1)))

def decode_return(data,actor):
    # Original debug printer calls this single field iReserved; its meaning in an
    # outbound client request needs UI correlation before assigning semantics.
    return dict(value=struct.unpack('>i',_request(data,TRANS_BACK_REQ,actor,4))[0])

def return_response(error=0):
    return response(TRANS_BACK_RSP,struct.pack('>i',_integer(error,-2**31,2**31-1)))

def decode_island_teleport(data,actor):
    # 3AB3CA0: ullActor_rid, bIgnore_check. 航海面板用 0。
    return struct.unpack('>QB',_request(data,ISLAND_TELEPORT_REQ,actor,9))


def island_teleport_response(owner,error=0):
    # 39D8CF0: ullActor_rid, iErrcode.
    return response(ISLAND_TELEPORT_RSP,struct.pack('>Qi',owner,error))


def enter_instance_response(uid,map_id,x,y,layer,direction,instance):
    """Original unused/unverified-at-runtime4E24 schema, NOT SceneEnter3FD."""
    values=[_integer(v,-2**31,2**31-1) for v in (uid,map_id,x,y,layer)]
    if type(direction) not in (int,float) or not math.isfinite(direction):raise ValueError('Native transport direction')
    return response(0x4e24,struct.pack('>5ifQ',*values,direction,_integer(instance,0,2**64-1)))
