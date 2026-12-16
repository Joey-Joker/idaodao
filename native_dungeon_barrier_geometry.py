"""封墙前使用原 RegularArea 或完整闭合 Fence 检查入场位置。"""
from functools import lru_cache
from pathlib import Path
import json
import math


@lru_cache(maxsize=1)
def arenas():
    return json.loads((Path(__file__).resolve().parent /
                       'static/dungeons/barrier/entry_areas.json').read_bytes())


def segment_distance(point, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = max(0, min(1, ((point[0]-a[0])*dx + (point[1]-a[1])*dy) / (dx*dx+dy*dy)))
    return math.hypot(point[0]-a[0]-t*dx, point[1]-a[1]-t*dy)


def region(arena, point, clearance=200):
    """返回所在区域；同一墙 ID 的不相连闭环不能互相视为同场。"""
    shape = arena['shape']
    if shape['kind'] == 'circle':
        inside = math.dist(point[:2], shape['center']) <= shape['radius'] - clearance
        selected = 0 if inside else None
    elif shape['kind'] == 'rectangle':
        x, y = point[0]-shape['center'][0], point[1]-shape['center'][1]
        c, s = math.cos(shape['rotation']), math.sin(shape['rotation'])
        inside = (abs(c*x+s*y) <= shape['half_width']-clearance and
                  abs(-s*x+c*y) <= shape['half_height']-clearance)
        selected = 0 if inside else None
    else:
        selected = None
        for index, polygon in enumerate(shape['polygons']):
            inside = False
            for a, b in zip(polygon, polygon[1:]+polygon[:1]):
                if (a[1] > point[1]) != (b[1] > point[1]):
                    crossing = a[0] + (point[1]-a[1]) * (b[0]-a[0]) / (b[1]-a[1])
                    if point[0] < crossing:
                        inside = not inside
            if inside:
                selected = index
                break
    if selected is None:
        return None
    if any(segment_distance(point, a, b) < clearance for a, b in arena['segments']):
        return None
    return selected


def ready(runtime, wall_id):
    from native_dungeon_units import position
    sample = runtime._sample()
    if sample is None:
        return False
    player = sample[0]
    boss = position(runtime.boss, runtime.clock())[0]
    if player[3] != boss[3] or abs(player[2]-boss[2]) > 300:
        return False
    arena = arenas()[str(runtime.context['map_id'])][str(wall_id)]
    boss_region = region(arena, boss)
    return boss_region is not None and region(arena, player) == boss_region
