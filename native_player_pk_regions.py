"""Original public-map main-city protection geometry."""

from functools import lru_cache
import hashlib
import json
from pathlib import Path

from identity_fishing_regions import contains_row, plane_eligible


CATALOG_PATH = 'static/skill_semantics/player_pk_maincity_regions_20261119.json'
CATALOG_SHA256 = '5683413a821cb6d2a715f8f589b8536fbde6c9719230b34718cde1d1df6d230d'


@lru_cache(maxsize=1)
def maincity_regions():
    raw = (Path(__file__).resolve().parent / CATALOG_PATH).read_bytes()
    if hashlib.sha256(raw).hexdigest() != CATALOG_SHA256:
        raise ValueError('原主城保护区域来源指纹变化')
    return {int(map_id): tuple((row['region_plane'], geometry)
                               for row in entry['regions']
                               for geometry in row['geometry'])
            for map_id, entry in json.loads(raw)['maps'].items()}


def maincity_protection(scope, position):
    _, map_id, _, instance = scope
    if instance:
        return 0
    x, y = (int(value) for value in position[:2])
    plane = position[3]
    return int(any(plane_eligible(region_plane, plane) and
                   plane_eligible(geometry['group_plane'], plane) and contains_row(geometry, (x, y))
                   for region_plane, geometry in maincity_regions().get(map_id, ())))
