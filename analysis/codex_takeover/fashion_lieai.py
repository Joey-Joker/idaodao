"""按时装技能的原矩形选择当前玩家的物理中心点。"""
from functools import lru_cache
import math
from fashion_splash import CHILDREN as SPLASH_CHILDREN

ROOT = 20201505
HIT = 20201504
MISS = 20201506
BIAOYIXIA = 20162606
BIAO_HIT = 20162605
LINGRUN = 20201633
RECTANGLE_HITS = {ROOT: HIT, BIAOYIXIA: BIAO_HIT, **SPLASH_CHILDREN}


@lru_cache(maxsize=5)
def geometry(skill):
    from literal_skill_books import material
    from world_mob_targeting import decode_geometry

    rows = material()['rows']
    area = decode_geometry(rows[skill]['raw_hex'])
    hit = rows[RECTANGLE_HITS.get(skill,skill)]['selection']
    if (area['method'], area['modelType'], area['connectivity'], area['direction']) != (2, 4, 1, 0):
        raise ValueError('Original fashion rectangle changed')
    return area['range'], area['width'], area['distanceOffset'], area['height'], hit['distanceMax']


def includes(skill, origin, direction, point):
    length, width, offset, height, reach = geometry(skill)
    dx, dy = point[0] - origin[0], point[1] - origin[1]
    cos, sin = math.cos(direction), math.sin(direction)
    forward, lateral = dx*cos + dy*sin, dy*cos - dx*sin
    return (origin[3] == point[3] and abs(point[2] - origin[2]) <= height
            and offset <= forward <= offset + length and abs(lateral) <= width/2
            and math.hypot(dx, dy) <= reach)
