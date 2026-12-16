"""Original ActorInfo stAvator codec for equipment and wardrobe dye.

Native 392FA50/392FAD0: equipment[44], EquipDye, FashionAdjustment,
EquipExt(count<=7). Values are resolved equipment template IDs, not wardrobe
FashionTable IDs or AvatarTable IDs. No ownership/projection policy here.
"""
import struct
from build_create_role_probe import Reader

BASE_SLOTS=44
EXT_SLOTS=7
SLOTS=51
EMPTY_AVATAR=bytes(186)


def _equipment(values):
    out=tuple(values)
    if len(out) not in (BASE_SLOTS,SLOTS):raise ValueError('appearance needs44 or51 equipment slots')
    if any(type(v) is not int or not -2**31<=v<2**31 for v in out):raise ValueError('appearance equipment ID bounds')
    return out+(0,)*(SLOTS-len(out))


def encode_avatar(equipment, *, ext_count=EXT_SLOTS,dyes=(),tie_dyes=()):
    """Emit stAvator with native dye records and positional extended slots.

    ext_count7 explicitly represents all native positions44..50. Use0 only
    when all seven are zero; arbitrary nonzero truncation is rejected.
    """
    ids=_equipment(equipment)
    if type(ext_count) is not int or not 0<=ext_count<=EXT_SLOTS:raise ValueError('appearance extension count')
    if any(ids[BASE_SLOTS+ext_count:]):raise ValueError('appearance extension truncation')
    from fashion_dye_protocol import encode_equip_dyes
    return struct.pack('>44i',*ids[:BASE_SLOTS])+encode_equip_dyes(dyes,tie_dyes)+bytes(4)+struct.pack('>i',ext_count)+struct.pack('>'+str(ext_count)+'i',*ids[BASE_SLOTS:BASE_SLOTS+ext_count])


def read_avatar(reader):
    """Consume the native equipment/dye profile from an ActorInfo Reader.

    Nonempty FashionAdjustment arrays still require their own codec.
    """
    start=reader.pos
    ids=struct.unpack('>44i',reader.take(BASE_SLOTS*4))
    from fashion_dye_protocol import read_equip_dyes
    dyes,tie_dyes=read_equip_dyes(reader)
    if reader.number('i')!=0:raise ValueError('appearance adjustment profile unsupported')
    count=reader.number('i')
    if not 0<=count<=EXT_SLOTS:raise ValueError('appearance extension count')
    ext=tuple(reader.number('i') for _ in range(count))
    return {'equipment':ids+ext+(0,)*(EXT_SLOTS-count),'ext_count':count,'dyes':dyes,'tie_dyes':tie_dyes,
            'wire':reader.data[start:reader.pos]}


def decode_avatar(wire):
    if type(wire) is not bytes:raise ValueError('appearance wire must be bytes')
    rd=Reader(wire);out=read_avatar(rd);rd.end();return out


def actor_avatar_span(info):
    """Find stAvator dynamically after role name/model, without fixed offsets."""
    if type(info) is not bytes:raise ValueError('ActorInfo must be bytes')
    rd=Reader(info);rd.take(12);rd.string();rd.take(4);rd.model();rd.take(20)
    if rd.number('B') not in (0,1):raise ValueError('ActorInfo alive field')
    start=rd.pos;read_avatar(rd);return start,rd.pos


def replace_actor_info_avatar(info,equipment, *, ext_count=EXT_SLOTS,dyes=(),tie_dyes=()):
    """Pure replacement of an ActorInfo avatar, preserving the model.

    Useful for integrating with the existing canonical ActorInfo builder.
    Does not alter login envelopes or account/group tail and never persists.
    """
    start,end=actor_avatar_span(info)
    return info[:start]+encode_avatar(equipment,ext_count=ext_count,dyes=dyes,tie_dyes=tie_dyes)+info[end:]
