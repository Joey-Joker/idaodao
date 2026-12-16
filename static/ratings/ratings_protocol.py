"""Isolated native rating display codecs; no persistence or inferred scoring.

The wire fight type numbers below are proved by the actual UI cache consumer.
They deliberately are not E_RES_ATTR enum numbers or the primary6/7 slots.
Caller owns calculation and authorization. This module is not core-integrated.
"""
import struct

GONGLI_WIRE_TYPE=91
PVE_RATING_WIRE_TYPE=99
DISPLAY_GONGLI_WIRE_TYPE=160
DISPLAY_PVE_RATING_WIRE_TYPE=161

def _i32(value):
    if type(value) is not int or not -2**31<=value<2**31:raise ValueError('native i32')
    return value

def _response(mid,body):return struct.pack('>III',12+len(body),mid,mid)+body

def build_current_ratings(gongli,pve_rating,*,serial=0):
    """515 sparse absolute basic/merged records, no other attributes changed."""
    if type(serial) is not int or not 0<=serial<2**32:raise ValueError('serial')
    rows=((GONGLI_WIRE_TYPE,_i32(gongli)),(PVE_RATING_WIRE_TYPE,_i32(pve_rating)),
          (DISPLAY_GONGLI_WIRE_TYPE,_i32(gongli)),(DISPLAY_PVE_RATING_WIRE_TYPE,_i32(pve_rating)))
    body=struct.pack('>hh',0,len(rows))+b''.join(struct.pack('>Biii',t,n,n,0) for t,n in rows)+struct.pack('>I',serial)
    return _response(0x515,body)

def decode_show_query(inner,actor):
    """1BC: selected target RID and existing iShow_zhanli request field.

    Early pre-selection header RID10 is intentionally outside this owned actor
    decoder; caller should defer/drop early queries without closing transport.
    """
    if len(inner)!=40 or struct.unpack_from('>II',inner)!=(40,0x1bc):raise ValueError('show query envelope')
    if int.from_bytes(inner[24:28],'big')!=0x1bc or int.from_bytes(inner[16:24],'big')!=actor:
        raise ValueError('show query identity')
    target,shown=struct.unpack_from('>Qi',inner,28)
    return {'target':target,'requested_show_value':shown}

def build_show_sync(value,attr_type):
    """1BB: actual route3BF2080->38F3320; separate shown rating storage."""
    if attr_type not in (91,99):raise ValueError('unsupported native rating selector')
    return _response(0x1bb,struct.pack('>ii',_i32(value),attr_type))

def build_show_result(target,value,attr_type,*,error=0):
    """1BD: actual route3BF2080->3A0D140,20B packed data payload."""
    if type(target) is not int or not 0<target<2**64:raise ValueError('target RID')
    if attr_type not in (91,99):raise ValueError('unsupported native rating selector')
    return _response(0x1bd,struct.pack('>iQii',_i32(error),target,_i32(value),attr_type))

