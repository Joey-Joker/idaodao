"""Original Villa and Sumeru furniture editing messages."""

from dataclasses import dataclass
import struct

from build_create_role_probe import cs
from skill_protocol import request_body, response


VILLA_CREATE, VILLA_MOVE, VILLA_RECYCLE = 0x71AD, 0x71AF, 0x71B1
VILLA_ENTER, VILLA_ACTOR_LAND_QUERY = 0x72C6, 0x72CE
SUMERU_ENTER, SUMERU_CREATE, SUMERU_MOVE, SUMERU_RECYCLE = 0x3553, 0x3555, 0x3557, 0x3559
SUMERU_SCHEME_QUERY = 0x355B
SUMERU_WAREHOUSE = 0x3567
SUMERU_OWNER_SYNC, SUMERU_EXIT = 0x3568, 0x3582
ENTITY_ADD, ENTITY_REMOVE, ENTITY_MOVE = 0x7211, 0x7212, 0x7213
ENTITY_STATUS = 0x7214
ENTITY_INTERACT = 0x7215
INTERACT_CREATE = 0x7287
LEGACY_SET, LEGACY_REMOVE = 0x6C77, 0x6C79
LEGACY_EDIT = {LEGACY_SET: struct.Struct('>QiBH'), LEGACY_REMOVE: struct.Struct('>Qi')}
FURNITURE_RECORD = struct.Struct('>iiQiiQi')
VILLA_EDIT = frozenset((VILLA_CREATE, VILLA_MOVE, VILLA_RECYCLE))
SUMERU_EDIT = frozenset((SUMERU_CREATE, SUMERU_MOVE, SUMERU_RECYCLE))
CREATE = frozenset((VILLA_CREATE, SUMERU_CREATE))
MOVE = frozenset((VILLA_MOVE, SUMERU_MOVE))

I32 = struct.Struct('>i')
RID = struct.Struct('>Q')
VILLA_ENTER_BODY = struct.Struct('>QI')
BYTE = struct.Struct('>B')
FLAGS = struct.Struct('>BB')
CREATE_ROW = struct.Struct('>QiQ7fBBHBB4s')
MOVE_ROW = struct.Struct('>Q7fQBBHB4s')
MERGE_ROW = struct.Struct('>Qi4f')
STATUS_ROW = struct.Struct('>Q4siB')
LAND_ROW = struct.Struct('>Qi')
MAPPING = struct.Struct('>QQ')
# The original union carries 3 bytes for a bag item and 5 for a warehouse item.
SOURCE_ROWS = {1: struct.Struct('>BH'), 2: struct.Struct('>HBH')}


@dataclass(frozen=True)
class EntityCreate:
    rid: int
    template: int
    parent: int
    position: tuple
    rotation: tuple
    mask: int
    scale: int
    attach_index: int
    fengshui: int
    mirror: int
    color: bytes


@dataclass(frozen=True)
class EntityMove:
    rid: int
    position: tuple
    rotation: tuple
    parent: int
    mask: int
    scale: int
    attach_index: int
    mirror: int
    color: bytes


@dataclass(frozen=True)
class Edit:
    entities: tuple
    merged: tuple
    operation: int | None = None
    sources: tuple = ()
    create_first: int = 0
    use_unbound_only: int = 0
    lands: tuple = ()


def create_entity(row):
    return EntityCreate(*row[:3], row[3:6], row[6:10], *row[10:])


def pack_create_entity(row):
    return CREATE_ROW.pack(row.rid, row.template, row.parent, *row.position, *row.rotation,
                           row.mask, row.scale, row.attach_index, row.fengshui, row.mirror, row.color)


def decode_room_owner(mid, actor, packet):
    if mid not in (SUMERU_ENTER, SUMERU_SCHEME_QUERY):
        raise ValueError('Unknown Sumeru room owner request')
    if int.from_bytes(packet[16:24], 'big') != actor:
        raise ValueError('Housing room actor mismatch')
    payload = request_body(mid, packet)
    if len(payload) != RID.size:
        raise ValueError('Invalid Sumeru room request size')
    return RID.unpack(payload)[0]


def decode_enter(actor, packet):
    return decode_room_owner(SUMERU_ENTER, actor, packet)


def decode_edit(mid, actor, packet):
    villa = mid in VILLA_EDIT
    if not villa and mid not in SUMERU_EDIT:
        raise ValueError('Unknown furniture edit message')
    if int.from_bytes(packet[16:24], 'big') != actor:
        raise ValueError('Furniture edit actor mismatch')
    payload = request_body(mid, packet)
    position = 0
    maximum = 500 if villa else 100

    def take(record):
        nonlocal position
        if position + record.size > len(payload):
            raise ValueError('Truncated furniture edit fields')
        row = record.unpack_from(payload, position)
        position += record.size
        return row

    def array(record):
        count, = take(I32)
        if not 0 <= count <= maximum:
            raise ValueError('Furniture edit count exceeds original bounds')
        return tuple(take(record) for _ in range(count))

    operation = take(I32)[0] if villa else None
    sources = ()
    create_first = use_unbound_only = 0
    if mid in CREATE:
        rows = array(CREATE_ROW)
        entities = tuple(create_entity(row) for row in rows)
        if villa:
            decoded = []
            for _ in entities:
                kind, = take(BYTE)
                # Unknown selectors have an empty union in the original codec.
                item = take(SOURCE_ROWS[kind]) if kind in SOURCE_ROWS else ()
                decoded.append((kind, item))
            sources = tuple(decoded)
    elif mid in MOVE:
        entities = tuple(EntityMove(row[0], row[1:4], row[4:8], *row[8:]) for row in array(MOVE_ROW))
    else:
        entities = tuple(rid for rid, in array(RID))
    merged = array(MERGE_ROW)
    lands = ()
    if villa:
        if mid == VILLA_CREATE:
            create_first, use_unbound_only = take(FLAGS)
        count, = take(BYTE)
        if count > 11:
            raise ValueError('Furniture edit land count exceeds original bounds')
        lands = tuple(take(LAND_ROW) for _ in range(count))
    if position != len(payload):
        raise ValueError('Trailing furniture edit data')
    return Edit(entities, merged, operation, sources, create_first, use_unbound_only, lands)


def enter_reply(owner, *, error=0):
    return response(SUMERU_ENTER + 1, I32.pack(error) + RID.pack(owner))


def empty_room_scheme_reply(role):
    # This runtime has no saved schemes. The original room response still
    # carries the owner's full model and identity after the zero-length array.
    actor = role['actor_id']
    payload = struct.pack('>iQi', 0, actor, 0) + bytes.fromhex(role['model'])
    payload += struct.pack('>Qii', actor, role['level'], role['career'])
    return response(SUMERU_SCHEME_QUERY + 1, payload + cs(role['name'].encode('utf-8')))


def decode_exit(actor, packet):
    if int.from_bytes(packet[16:24], 'big') != actor:
        raise ValueError('Housing exit actor mismatch')
    if request_body(SUMERU_EXIT, packet) != b'\0':
        raise ValueError('Invalid Sumeru exit request')


def exit_reply(*, error=0):
    return response(SUMERU_EXIT + 1, I32.pack(error))


def decode_legacy_edit(mid, actor, packet):
    if int.from_bytes(packet[16:24], 'big') != actor:
        raise ValueError('Legacy furniture actor mismatch')
    payload = request_body(mid, packet)
    record = LEGACY_EDIT[mid]
    if len(payload) != record.size:
        raise ValueError('Invalid legacy furniture edit size')
    return record.unpack(payload)


def legacy_edit_reply(mid, error):
    return response(mid + 1, I32.pack(error))


def owner_sync(owner, direction):
    return response(SUMERU_OWNER_SYNC, struct.pack('>Qf', owner, direction))


def furniture_interact_reply(entity, *, error=0):
    return response(INTERACT_CREATE + 1, struct.pack('>iQ', error, entity))


def furniture_interact_sync(entity, host):
    # 3916240 / 3915FE0: selector 1 carries stMulti_interact.ullHost_rid.
    return response(ENTITY_INTERACT, struct.pack('>iQiQ', 1, entity, 1, host))


def edit_reply(mid, *, error=0, operation=None, mappings=(), lands=()):
    villa = mid in VILLA_EDIT
    if not villa and mid not in SUMERU_EDIT:
        raise ValueError('Unknown furniture edit reply')
    if villa != (operation is not None) or (lands and not villa) or (mappings and mid not in CREATE):
        raise ValueError('Furniture edit reply fields do not match its message')
    if len(mappings) > (500 if villa else 100) or len(lands) > 11:
        raise ValueError('Furniture edit result count exceeds original bounds')
    payload = (I32.pack(operation) if villa else b'') + I32.pack(error)
    if mid in CREATE:
        payload += I32.pack(len(mappings)) + b''.join(MAPPING.pack(*pair) for pair in mappings)
    if villa:
        payload += bytes([len(lands)]) + b''.join(LAND_ROW.pack(*pair) for pair in lands)
    return response(mid + 1, payload)


def villa_land_error(mid, actor, error):
    if mid == VILLA_ENTER:
        return response(mid + 1, I32.pack(error))
    if mid == VILLA_ACTOR_LAND_QUERY:
        return response(mid + 1, struct.pack('>iQiii', error, actor, 0, 0, 0))
    raise ValueError('Unknown villa land request')


def entity_update(mid, entities, *, merged=(), statuses=()):
    if len(entities) > 1000 or len(merged) > 1000 or len(statuses) > 1000:
        raise ValueError('Furniture scene update exceeds original bounds')
    if statuses and mid != ENTITY_ADD:
        raise ValueError('Furniture statuses require entity creation or separate status sync')
    if mid == ENTITY_ADD:
        rows = (pack_create_entity(entity) for entity in entities)
    elif mid == ENTITY_MOVE:
        rows = (MOVE_ROW.pack(r.rid, *r.position, *r.rotation, r.parent,
                              r.mask, r.scale, r.attach_index, r.mirror, r.color)
                for r in entities)
    elif mid == ENTITY_REMOVE:
        rows = (RID.pack(rid) for rid in entities)
    else:
        raise ValueError('Unknown furniture scene update')
    payload = I32.pack(len(entities)) + b''.join(rows)
    payload += I32.pack(len(merged)) + b''.join(MERGE_ROW.pack(*row) for row in merged)
    if mid == ENTITY_ADD:
        payload += I32.pack(len(statuses))+b''.join(STATUS_ROW.pack(*row) for row in statuses)
        payload += bytes(4)  # 没有恢复运行中的互动实例。
    return response(mid, payload)
