"""别业三维非水占用位；完整水体重置后使用原7216重放。"""
import housing_villa_voxel_protocol as wire
from housing_villa_water import DEPTH, dimensions


SAVE_VERSION = 276


def validate(rows, land):
    width, height = dimensions(land)
    if (type(rows) is not list or len(rows) > width*height*DEPTH
            or any(type(row) is not list or len(row) != 3
                   or any(type(v) is not int for v in row)
                   or not 0 <= row[0] < width or not 0 <= row[1] < height or not 0 <= row[2] < DEPTH
                   for row in rows)):
        raise ValueError('别业三维占用坐标无效')
    if len({tuple(row) for row in rows}) != len(rows):
        raise ValueError('别业三维占用坐标重复')


def edited(previous, command):
    cells = {tuple(row) for row in previous}
    for x, y, z, _ in command.cubes:
        if command.cube_type == 2:
            cells.add((x, y, z))
        elif command.cube_type == 0:
            cells.discard((x, y, z))
    return [list(row) for row in sorted(cells, key=lambda row: (row[2], row[1], row[0]))]


def rotated(rows, rotation, land):
    width, height = dimensions(land)
    result = []
    for x, y, z in rows:
        tx, ty = ((x, y), (y, width-1-x), (width-1-x, height-1-y), (height-1-y, x))[rotation]
        result.append([tx, ty, z])
    return sorted(result, key=lambda row: (row[2], row[1], row[0]))


def notifications(land, previous=(), desired=(), *, reset=False):
    before = set() if reset else {tuple(row) for row in previous}
    after = {tuple(row) for row in desired}
    rows = [(land, *row, 0, 0) for row in sorted(before-after)]
    rows.extend((land, *row, 2, 0) for row in sorted(after-before))
    return [wire.sync(rows[index:index+wire.MAX_CUBES])
            for index in range(0, len(rows), wire.MAX_CUBES)]
