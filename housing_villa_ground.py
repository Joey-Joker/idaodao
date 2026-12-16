"""原71C0地面五层密度、71C1回执与71C2完整快照。"""
from dataclasses import dataclass
import struct

import housing_villa_catalog as catalog
from housing_villa_grass import set_density
from skill_protocol import response


SAVE_VERSION = 270
REQUEST, REPLY, SYNC = 0x71C0, 0x71C1, 0x71C2
SIDE, STEP = 188, 100
BITMAP_BYTES = SIDE*SIDE//2
MATERIALS = ('Home_grass_001', 'Home_sand_001', 'Home_rock_001', 'Home_soil_001', 'Home_ground_001')
DEFAULT = (15, 0, 0, 0, 0)
LAND, SLOT, VERSION = struct.Struct('>iQi'), struct.Struct('>3B'), struct.Struct('>iQ')


@dataclass(frozen=True)
class GroundLand:
    version: int
    land: int
    slots: tuple


def decode(actor, packet):
    from housing_villa_protocol import body

    payload = body(REQUEST, actor, packet)
    position = 0
    def take(record):
        nonlocal position
        if position+record.size > len(payload):
            raise ValueError('别业地面编辑字段不完整')
        row = record.unpack_from(payload, position)
        position += record.size
        return row
    count, = take(struct.Struct('>i'))
    if not 0 <= count <= 11:
        raise ValueError('别业地面编辑土地数超过原协议容量')
    result = []
    for _ in range(count):
        version, land, slot_count = take(LAND)
        if not 0 <= slot_count <= 200:
            raise ValueError('别业地面编辑格子数超过原协议容量')
        slots = []
        for _ in range(slot_count):
            x, y, channels = take(SLOT)
            if channels > 5:
                raise ValueError('别业地面材质通道数超过原协议容量')
            slots.append((x, y, take(struct.Struct('>'+str(channels)+'B'))))
        result.append(GroundLand(version, land, tuple(slots)))
    if position != len(payload):
        raise ValueError('别业地面编辑含多余字段')
    return tuple(result)


def reply(versions, *, error=0):
    if len(versions) > 11:
        raise ValueError('别业地面回执超过原协议容量')
    return response(REPLY, struct.pack('>ii', error, len(versions))
        +b''.join(VERSION.pack(version, land) for land, version in versions))


def decode_reply(payload):
    if len(payload) < 8:
        raise ValueError('别业地面回执字段不完整')
    error, count = struct.unpack_from('>ii', payload)
    if not 0 <= count <= 11 or len(payload) != 8+count*VERSION.size:
        raise ValueError('别业地面回执数量或长度无效')
    return error, tuple((land, version) for version, land in VERSION.iter_unpack(payload[8:]))


def dimensions(land):
    row = catalog.lands()[catalog.local_areas()[land][2]]
    return int(row['iLengthX'])//STEP, int(row['iLengthY'])//STEP


def validate(ground, shape=(SIDE, SIDE)):
    width, height = shape
    if type(ground) is not list:
        raise ValueError('别业地面密度存档无效')
    seen = set()
    for row in ground:
        if (type(row) is not list or len(row) != 7 or any(type(value) is not int for value in row)
                or not 0 <= row[0] < width or not 0 <= row[1] < height
                or any(not 0 <= value <= 15 for value in row[2:]) or tuple(row[:2]) in seen):
            raise ValueError('别业地面格子或材质密度存档无效')
        seen.add(tuple(row[:2]))


def edited(previous, command, shape=(SIDE, SIDE)):
    if not command.slots:
        raise ValueError('别业地面编辑格子不能为空')
    width, height = shape
    cells = {tuple(row[:2]): tuple(row[2:]) for row in previous}
    seen = set()
    for x, y, values in command.slots:
        if not 0 <= x < width or not 0 <= y < height or any(value > 15 for value in values) or (x, y) in seen:
            raise ValueError('别业地面格子或材质密度无效')
        seen.add((x, y))
        # 原逐点通知按绝对值覆盖，缺失后续层补0，零通道恢复第一层15。
        values = tuple(values)+(0,)*(5-len(values)) if values else DEFAULT
        if values == DEFAULT:
            cells.pop((x, y), None)
        else:
            cells[x, y] = values
    return [[x, y, *cells[x, y]] for x, y in sorted(cells, key=lambda xy: (xy[1], xy[0]))]


def snapshot(land, ground=None):
    if not ground:
        return response(SYNC, struct.pack('>Qi', land, 0))
    maps = [bytearray(b'\xff'*BITMAP_BYTES)]+[bytearray(BITMAP_BYTES) for _ in range(4)]
    width, _ = dimensions(land)
    for x, y, *values in ground:
        for bitmap, value in zip(maps, values):
            set_density(bitmap, y*width+x, value)
    return response(SYNC, struct.pack('>Qi', land, 5)
        +b''.join(struct.pack('>i', BITMAP_BYTES)+bitmap for bitmap in maps))


def visible(packet):
    # 本模块完整快照的零通道代表原默认地面，五层全零则仍是显式涂刷。
    land, channels = struct.unpack_from('>Qi', packet, 12)
    return land, channels != 0


def rotated(ground, rotation, shape=(SIDE, SIDE)):
    width, height = shape
    result = []
    for x, y, *values in ground:
        tx, ty = ((x, y), (y, width-1-x), (width-1-x, height-1-y), (height-1-y, x))[rotation]
        result.append([tx, ty, *values])
    return sorted(result, key=lambda row: (row[1], row[0]))


def handle(housing, packet):
    import housing_villa_ground as codec
    from housing_villa_paint import handle as handle_paint

    return handle_paint(housing, packet, codec, 'ground', [])
