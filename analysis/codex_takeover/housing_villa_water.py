"""别业水体及四邻格包边；窄公摊使用真实宽高，位图槽距仍为47。"""
from math import cos, isfinite, radians, sin
import struct

import housing_villa_catalog as catalog


SAVE_VERSION = 268
SIDE, STEP, CENTER = 47, 400, 200
DEPTH = 15
BITMAP_BYTES = (SIDE*SIDE+7)//8
WATER_TEMPLATES = {1: 1054, 2: 1063}
EDGE_TEMPLATES = {1: (1055, 1056, 1062, 1057, 1058),
                  2: (1064, 1065, 1070, 1066, 1067)}
# 原MergeConfig.edgeTypeConfig：缺少同样式邻格的掩码 -> 模板组/角度。
EDGE_SHAPES = {1: (1, 180), 16: (1, 0), 4: (1, 270), 64: (1, 90),
    5: (2, 180), 20: (2, 270), 80: (2, 0), 65: (2, 90),
    17: (3, 0), 68: (3, 90), 69: (4, 90), 84: (4, 270),
    21: (4, 180), 81: (4, 0), 85: (5, 0)}
FULL_BORDER = struct.Struct('>Qi7f')


def dimensions(land):
    attributes = catalog.lands()[catalog.local_areas()[land][2]]
    return int(attributes['iLengthX'])//STEP, int(attributes['iLengthY'])//STEP


def neighbor_style(land, x, y, areas):
    width, height = dimensions(land)
    if 0 <= x < width and 0 <= y < height:
        return areas[land].get((x, y))
    dx, dy = (1 if x >= width else -1 if x < 0 else 0), (1 if y >= height else -1 if y < 0 else 0)
    grand, sub, tid = catalog.local_areas()[land]
    row = catalog.lands()[tid]
    sx, sy, sw, sh = (int(row[k]) for k in ('iPosX', 'iPosY', 'iLengthX', 'iLengthY'))
    for near in areas:
        ng, ns, nt = catalog.local_areas()[near]
        if near == land or (grand, sub) != (ng, ns):
            continue
        row = catalog.lands()[nt]
        tx, ty, tw, th = (int(row[k]) for k in ('iPosX', 'iPosY', 'iLengthX', 'iLengthY'))
        if (2*tx+tw-(2*sx+sw) == dx*(sw+tw)
                and 2*ty+th-(2*sy+sh) == dy*(sh+th)):
            nw, nh = dimensions(near)
            nx = 0 if x >= width else nw-1 if x < 0 else x
            ny = 0 if y >= height else nh-1 if y < 0 else y
            return areas[near].get((nx, ny))
    return None


def pool_rows(cells):
    # 原客户端用x/y种子恢复样式，不使用wId；本地ID取区域最小格索引+1。
    pending = {(x, y): style for x, y, style in cells}
    result = []
    while pending:
        x, y = min(pending, key=lambda xy: xy[1]*SIDE+xy[0])
        style = pending.pop((x, y))
        result.append((y*SIDE+x+1, style, x, y))
        stack = [(x, y)]
        while stack:
            cx, cy = stack.pop()
            for near in ((cx-1, cy), (cx+1, cy), (cx, cy-1), (cx, cy+1)):
                if pending.get(near) == style:
                    del pending[near]
                    stack.append(near)
    if len(result) > 50:
        raise ValueError('别业水体样式区域超过原协议50条容量')
    return tuple(result)


def snapshot(water):
    bitmap = bytearray(BITMAP_BYTES)
    if water is None:
        return bytes(bitmap), (), ()
    for x, y, _ in water['cells']:
        bit = x*SIDE+y
        bitmap[bit//8] |= 1 << (bit % 8)
    return (bytes(bitmap), pool_rows(water['cells']),
            tuple(tuple(row[1:]) for row in water['borders']))


def validate(water, land, furniture_ids):
    if type(water) is not dict or water.keys() != {'height', 'cells', 'borders'}:
        raise ValueError('别业水体存档结构无效')
    if (type(water['height']) not in (int, float) or not isfinite(water['height'])
            or abs(water['height']) > 3.4028234663852886e38):
        raise ValueError('别业水体地表高度无效')
    rows = water['cells']
    width, height = dimensions(land)
    if type(rows) is not list or len(rows) > width*height:
        raise ValueError('别业水体格子无效')
    cells = {}
    for row in rows:
        if (type(row) is not list or len(row) != 3 or any(type(v) is not int for v in row)
                or not 0 <= row[0] < width or not 0 <= row[1] < height
                or row[2] not in WATER_TEMPLATES or tuple(row[:2]) in cells):
            raise ValueError('别业水体坐标或样式无效')
        cells[tuple(row[:2])] = row[2]
    pool_rows(rows)
    borders = water['borders']
    if type(borders) is not list or len(borders) > SIDE*SIDE:
        raise ValueError('别业水体包边数量无效')
    attributes = catalog.lands()[catalog.local_areas()[land][2]]
    left, bottom = int(attributes['iPosX']), int(attributes['iPosY'])
    indices, identities = set(), set(furniture_ids) | {land, 0, 0x7F00000000000000 | (land & 0x00FFFFFFFFFFFFFF)}
    for row in borders:
        if (type(row) is not list or len(row) != 10
                or any(type(v) is not int for v in row[:3])
                or not 0 <= row[0] < SIDE*SIDE or row[0] in indices
                or not 1 <= row[1] < 2**64 or row[1] in identities
                or any(type(v) not in (int, float) or not isfinite(v)
                       or abs(v) > 3.4028234663852886e38 for v in row[3:])):
            raise ValueError('别业水体包边编号或变换无效')
        x, y = row[0] % SIDE, row[0] // SIDE
        style = cells.get((x, y))
        if (style is None or row[2] not in EDGE_TEMPLATES[style]
                or abs(row[3]-(left+x*STEP+CENTER)) > .02
                or abs(row[4]-(bottom+y*STEP+CENTER)) > .02
                or abs(row[5]-water['height']) > .02):
            raise ValueError('别业水体包边与格子样式或地表不一致')
        indices.add(row[0])
        identities.add(row[1])


def boundary_shapes(cells, land, height, *, neighbors=None):
    attributes = catalog.lands()[catalog.local_areas()[land][2]]
    left, bottom = int(attributes['iPosX']), int(attributes['iPosY'])
    shapes = {}
    for (x, y), style in cells.items():
        mask = sum(bit for dx, dy, bit in ((1, 0, 1), (0, 1, 4), (-1, 0, 16), (0, -1, 64))
                   if (cells.get((x+dx, y+dy)) if neighbors is None else neighbors(x+dx, y+dy)) != style)
        if mask:
            group, degree = EDGE_SHAPES[mask]
            angle = radians(degree)/2
            shapes[y*SIDE+x] = (EDGE_TEMPLATES[style][group-1],
                left+x*STEP+CENTER, bottom+y*STEP+CENTER, height, 0., 0., sin(angle), cos(angle))
    return shapes


def same_shape(row, shape):
    return (row[2] == shape[0] and all(abs(a-b) <= .02 for a, b in zip(row[3:6], shape[1:4]))
        and min(sum((a-sign*b)**2 for a, b in zip(row[6:], shape[4:]))
                for sign in (1, -1)) <= 4e-10)


def cells_after(previous, command, land):
    if command.fix_dirty or command.pools or command.cube_type not in (0, 1, 2):
        raise ValueError('该别业体素或修复业务尚未接通')
    if not command.cubes and not command.borders:
        raise ValueError('别业水体编辑没有变化记录')
    cells = {(x, y): style for x, y, style in previous.get('cells', ())}
    width, height = dimensions(land)
    seen = set()
    for x, y, z, style in command.cubes:
        if (not 0 <= x < width or not 0 <= y < height or not 0 <= z < DEPTH
                or command.cube_type == 1 and z != 0 or (x, y, z) in seen):
            raise ValueError('别业体素或水体格子坐标无效或重复')
        seen.add((x, y, z))
        if command.cube_type == 1:
            if style not in WATER_TEMPLATES:
                raise ValueError('别业水体样式无效')
            cells[x, y] = style
        elif command.cube_type == 0 and z == 0:
            cells.pop((x, y), None)
    return cells


def edited(previous, command, height, allocate, land, *, neighbors=None):
    cells = cells_after(previous, command, land)
    borders = {row[0]: list(row) for row in previous.get('borders', ())}
    shapes = boundary_shapes(cells, land, height, neighbors=neighbors)
    previews = {}
    for index, rid, template, *tail in command.borders:
        *transform, operation = tail
        if operation == 2:
            if index not in borders or borders[index][1] != rid:
                raise ValueError('别业水体待删除包边不存在')
            del borders[index]
        elif operation == 1:
            if index in borders or index in previews:
                raise ValueError('别业水体包边替换缺少删除记录')
            candidate = [index, rid, template, *transform]
            if index not in shapes or not same_shape(candidate, shapes[index]):
                raise ValueError('别业水体包边与四邻格生成结果不一致')
            previews[index] = candidate
        else:
            raise ValueError('别业水体包边操作无效')
    generated = _generate(shapes, borders, previews, allocate)
    # 只有客户端新建过预览的索引需要映射；其余真实RID随完整71BF交付。
    mappings = tuple((index, generated[index][1]) for index in previews)
    return _state(cells, generated, height), mappings


def _generate(shapes, borders, previews, allocate):
    generated = {}
    for index in sorted(shapes):
        shape = shapes[index]
        current = borders.get(index)
        if index not in previews and current is not None and same_shape(current, shape):
            generated[index] = current
        else:
            generated[index] = [index, *FULL_BORDER.unpack(FULL_BORDER.pack(allocate(), *shape))]
    return generated


def _state(cells, generated, height):
    return dict(height=struct.unpack('>f', struct.pack('>f', height))[0],
        cells=[[x, y, cells[x, y]] for x, y in sorted(cells, key=lambda xy: xy[1]*SIDE+xy[0])],
        borders=list(generated.values()))


def rebuild(previous, land, allocate, *, neighbors):
    cells = {(x, y): style for x, y, style in previous['cells']}
    shapes = boundary_shapes(cells, land, previous['height'], neighbors=neighbors)
    borders = {row[0]: list(row) for row in previous['borders']}
    return _state(cells, _generate(shapes, borders, {}, allocate), previous['height'])
