"""Original SYNC_DECO(1B8) full local-player decorator-ID snapshot codec.

Decorators modify original skills; they are not learned skills or appearance
equipment. Caller must merge every authoritative decorator source before this
absolute replacement and verify all IDs against original stSkillDecoTable.
"""
import struct
from native_items import response

SYNC_DECO=0x1b8
DECO_ENCODER=0x3bf1120
DECO_DECODER=0x3bf11c0
DECO_NATIVE_SIZE=0x40c
MAX_DECO=256


def _fields(actor,deco_ids):
    if type(actor) is not int or not 0<actor<2**64 or ((actor>>48)&15)!=1:
        raise ValueError('player actor RID')
    ids=tuple(deco_ids)
    if len(ids)>MAX_DECO or any(type(v) is not int or not 0<v<2**31 for v in ids):
        raise ValueError('decorator ID/count')
    if len(set(ids))!=len(ids):raise ValueError('duplicate decorator ID')
    return ids


def build_deco_sync(actor,deco_ids):
    """Count, IDs then trailing actorRID; do not reuse187 learning serializer."""
    ids=_fields(actor,deco_ids)
    return response(SYNC_DECO,struct.pack('>i',len(ids))+struct.pack('>'+'i'*len(ids),*ids)+struct.pack('>Q',actor))


def merge_deco_ids(base_ids,*additional_sources):
    """Full deterministic union; never erase base sources to fit native capacity.

    No IDs are inferred or treated as learned spells. This can prepare a client
    snapshot independently of whether a chargeable server transition is allowed.
    """
    result=set()
    for source in (base_ids,*additional_sources):
        for value in source:
            if type(value) is not int or not 0<value<2**31:raise ValueError('decorator ID')
            result.add(value)
    if len(result)>MAX_DECO:raise ValueError('full decorator union exceeds native capacity')
    return tuple(sorted(result))


def build_deco_native_image(actor,deco_ids):
    """Expected pure3BF11C0 packed output, not wire or a dispatch-ready object."""
    ids=_fields(actor,deco_ids);image=bytearray(DECO_NATIVE_SIZE)
    struct.pack_into('<i',image,0,len(ids))
    struct.pack_into('<'+'i'*len(ids),image,4,*ids)
    struct.pack_into('<Q',image,0x404,actor)
    return bytes(image)


def decode_deco_sync(packet):
    if not isinstance(packet,(bytes,bytearray)) or len(packet)<24:raise ValueError('short decorator snapshot')
    size,mid,selector,count=struct.unpack_from('>IIIi',packet)
    if size!=len(packet) or mid!=SYNC_DECO or selector!=mid or not 0<=count<=MAX_DECO or len(packet)!=24+count*4:
        raise ValueError('decorator snapshot envelope/count')
    ids=struct.unpack_from('>'+'i'*count,packet,16)
    actor=struct.unpack_from('>Q',packet,16+count*4)[0]
    _fields(actor,ids)
    return actor,ids
