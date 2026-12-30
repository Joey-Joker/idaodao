"""原71BC草皮增减量、71BD回执及71BE四位密度图同步。"""
from dataclasses import dataclass
import re
import struct

import housing_villa_catalog as catalog
from skill_protocol import response


SAVE_VERSION = 269
REQUEST, REPLY, SYNC = 0x71BC, 0x71BD, 0x71BE
SIDE, STEP = 94, 200
BITMAP_BYTES = SIDE*SIDE//2
STYLES = {1: 'grass_010_home', 2: 'grass_011_home', 3: 'grass_012_home',
          4: 'grass_013_home', 5: 'grass_014_home'}
LAND = struct.Struct('>iQiBi')
SLOT = struct.Struct('>3B')
VERSION = struct.Struct('>Qi')


@dataclass(frozen=True)
class GrassLand:
    version: int
    land: int
    style: int
    add: int
    slots: tuple


def decode(actor, packet):
    from housing_villa_protocol import body

    payload = body(REQUEST, actor, packet)
    position = 0
    def take(record):
        nonlocal position
        if position+record.size > len(payload):
            raise ValueError('别业草皮编辑字段不完整')
        row = record.unpack_from(payload, position)
        position += record.size
        return row
    count, = take(struct.Struct('>i'))
    if not 0 <= count <= 11:
        raise ValueError('别业草皮编辑土地数超过原协议容量')
    result = []
    for _ in range(count):
        version, land, style, add, slots = take(LAND)
        if not 0 <= slots <= 100:
            raise ValueError('别业草皮编辑格子数超过原协议容量')
        result.append(GrassLand(version, land, style, add, tuple(take(SLOT) for _ in range(slots))))
    if position != len(payload):
        raise ValueError('别业草皮编辑含多余字段')
    return tuple(result)


def reply(versions, *, error=0):
    if len(versions) > 11:
        raise ValueError('别业草皮回执超过原协议容量')
    return response(REPLY, struct.pack('>ii', error, len(versions))
                    +b''.join(VERSION.pack(*row) for row in versions))


def decode_reply(payload):
    if len(payload) < 8:
        raise ValueError('别业草皮回执字段不完整')
    error, count = struct.unpack_from('>ii', payload)
    if not 0 <= count <= 11 or len(payload) != 8+count*VERSION.size:
        raise ValueError('别业草皮回执数量或长度无效')
    return error, tuple(VERSION.iter_unpack(payload[8:]))


def dimensions(land):
    row = catalog.lands()[catalog.local_areas()[land][2]]
    return int(row['iLengthX'])//STEP, int(row['iLengthY'])//STEP


def validate(grass, shape=(SIDE, SIDE)):
    size = shape[0]*shape[1]//2
    if (type(grass) is not dict or not grass.keys() <= {str(style) for style in STYLES}
            or any(type(value) is not str or re.fullmatch('[0-9a-f]{'+str(size*2)+'}', value) is None
                   for value in grass.values())):
        raise ValueError('别业草皮样式或四位密度存档无效')


def density(data, index):
    return data[index//2] >> (index % 2*4) & 15


def set_density(data, index, value):
    shift = index % 2*4
    data[index//2] = data[index//2] & ~(15 << shift) | value << shift


def edited(previous, command, shape=(SIDE, SIDE)):
    if (command.add not in (0, 1) or not command.slots
            or command.add == 1 and command.style not in STYLES
            or command.add == 0 and command.style != -1):
        raise ValueError('别业草皮样式或编辑方式无效')
    width, height = shape
    data = {style: bytearray.fromhex(value) for style, value in previous.items()}
    targets = [data.setdefault(str(command.style), bytearray(width*height//2))] if command.add else list(data.values())
    seen = set()
    for x, y, amount in command.slots:
        if not 0 <= x < width or not 0 <= y < height or amount > 15 or (x, y) in seen:
            raise ValueError('别业草皮格子或增减量无效')
        seen.add((x, y))
        index = y*width+x
        for bitmap in targets:
            value = density(bitmap, index)+(amount if command.add else -amount)
            set_density(bitmap, index, min(15, max(0, value)))
    return {style: bitmap.hex() for style, bitmap in data.items() if any(bitmap)}


def snapshot(land, grass=None):
    grass = {} if grass is None else grass
    rows = []
    # 明确发送全部5种原样式，零图也覆盖客户端旧密度，不依赖缓存残留。
    for style in STYLES:
        data = bytes.fromhex(grass[str(style)]).ljust(BITMAP_BYTES, b'\0') if str(style) in grass else bytes(BITMAP_BYTES)
        rows.append(struct.pack('>ii', style, BITMAP_BYTES)+data)
    return response(SYNC, struct.pack('>Qi', land, len(rows))+b''.join(rows))


def visible(packet):
    # 只读取本模块snapshot产生的内部消息；每通道固定4418字节。
    land, = struct.unpack_from('>Q', packet, 12)
    return land, any(any(packet[32+i*(8+BITMAP_BYTES):32+i*(8+BITMAP_BYTES)+BITMAP_BYTES])
                     for i in range(len(STYLES)))


def rotated(grass, rotation, shape=(SIDE, SIDE)):
    width, height = shape
    target_width = height if rotation % 2 else width
    result = {}
    for style, value in grass.items():
        before = bytes.fromhex(value)
        after = bytearray(width*height//2)
        for y in range(height):
            for x in range(width):
                tx, ty = ((x, y), (y, width-1-x), (width-1-x, height-1-y), (height-1-y, x))[rotation]
                set_density(after, ty*target_width+tx, density(before, y*width+x))
        result[style] = after.hex()
    return result


def handle(housing, packet):
    import housing_villa_grass as codec
    from housing_villa_paint import handle as handle_paint

    return handle_paint(housing, packet, codec, 'grass', {})
