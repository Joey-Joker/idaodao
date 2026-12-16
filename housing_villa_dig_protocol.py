"""原71B9/71BA格子和边界编辑协议；不在编解码层结算材料。"""
from dataclasses import dataclass
import struct

from housing_villa_protocol import body
from skill_protocol import response


REQUEST, REPLY = 0x71B9, 0x71BA
MAX_LANDS, MAX_CUBES, MAX_POOLS, MAX_BORDERS = 11, 64, 50, 256
I32, U16 = struct.Struct('>i'), struct.Struct('>H')
LAND = struct.Struct('>QiiiB')
CUBE, POOL = struct.Struct('>4B'), struct.Struct('>4H')
BORDER = struct.Struct('>iQi7fB')
RESULT = struct.Struct('>iiQ')
MAPPING = struct.Struct('>iQ')


@dataclass(frozen=True)
class LandDig:
    land: int
    fix_dirty: int
    operation: int
    version: int
    cube_type: int
    cubes: tuple
    pools: tuple
    borders: tuple


@dataclass(frozen=True)
class LandResult:
    operation: int
    version: int
    land: int
    pools: tuple = ()
    mappings: tuple = ()


def decode(actor, packet):
    payload = body(REQUEST, actor, packet)
    position = 0

    def take(record):
        nonlocal position
        if position+record.size > len(payload):
            raise ValueError('别业格子编辑字段不完整')
        row = record.unpack_from(payload, position)
        position += record.size
        return row

    def array(record, count_type, maximum):
        count, = take(count_type)
        if not 0 <= count <= maximum:
            raise ValueError('别业格子编辑条数超出原协议容量')
        return tuple(take(record) for _ in range(count))

    count, = take(I32)
    if not 0 <= count <= MAX_LANDS:
        raise ValueError('别业格子编辑土地数超出原协议容量')
    rows = []
    for _ in range(count):
        header = take(LAND)
        cubes = array(CUBE, I32, MAX_CUBES)
        pools = array(POOL, U16, MAX_POOLS)
        borders = array(BORDER, I32, MAX_BORDERS)
        rows.append(LandDig(*header, cubes, pools, borders))
    if position != len(payload):
        raise ValueError('别业格子编辑含多余字段')
    return tuple(rows)


def reply(rows, *, error=0):
    if len(rows) > MAX_LANDS:
        raise ValueError('别业格子回执土地数超出原协议容量')
    payload = [struct.pack('>ii', error, len(rows))]
    for row in rows:
        if len(row.pools) > MAX_POOLS or len(row.mappings) > MAX_BORDERS:
            raise ValueError('别业格子回执水池或边界映射超出原协议容量')
        payload.extend((RESULT.pack(row.operation, row.version, row.land),
            U16.pack(len(row.pools)), b''.join(POOL.pack(*pool) for pool in row.pools),
            I32.pack(len(row.mappings)), b''.join(MAPPING.pack(*mapping) for mapping in row.mappings)))
    return response(REPLY, b''.join(payload))


def decode_reply(payload):
    position = 0

    def take(record):
        nonlocal position
        if position+record.size > len(payload):
            raise ValueError('别业格子回执字段不完整')
        row = record.unpack_from(payload, position)
        position += record.size
        return row

    def array(record, count_type, maximum):
        count, = take(count_type)
        if not 0 <= count <= maximum:
            raise ValueError('别业格子回执条数超出原协议容量')
        return tuple(take(record) for _ in range(count))

    error, count = take(struct.Struct('>ii'))
    if not 0 <= count <= MAX_LANDS:
        raise ValueError('别业格子回执土地数超出原协议容量')
    rows = []
    for _ in range(count):
        header = take(RESULT)
        pools = array(POOL, U16, MAX_POOLS)
        mappings = array(MAPPING, I32, MAX_BORDERS)
        rows.append(LandResult(*header, pools, mappings))
    if position != len(payload):
        raise ValueError('别业格子回执含多余字段')
    return error, tuple(rows)
