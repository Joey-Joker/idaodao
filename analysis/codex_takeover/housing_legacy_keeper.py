"""Housekeeper identities and original per-appearance positions."""

from functools import cache
from hashlib import sha256
import json
from pathlib import Path

from housing_land_teleport import catalog, target
from housing_wallpaper import house_styles


SOURCE = Path(__file__).with_name('static') / 'mall/legacy_housekeeper_original_20261121.json'
SOURCE_SHA256 = 'abef9f7bb0f41d43fa581ff2d0e34be75e58be07034f740a3c8eb1bacccdf100'
INSTANCE_PREFIX = 0x5100000


@cache
def original():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('原家园管家配置发生变化')
    return json.loads(raw)


def actor_id(map_id, parcel):
    from native_world_npcs import npc_actor_id

    return npc_actor_id(map_id, INSTANCE_PREFIX + (parcel >> 32))


def register(world, map_id, parcel, house, owner):
    if world.ready and actor_id(map_id, parcel) in world.by_actor:
        return None
    config = house_styles()[str(house[1])]
    source = original()
    template = str(config['housekeeper_npc'])
    where = target(parcel)
    sector = catalog()['positions'][str(parcel)][4]
    dx, dy, dz = source['positions_by_appearance_and_direction'][str(config['appearance_id'])][sector]
    row = dict(instance_id=INSTANCE_PREFIX + (parcel >> 32), template_id=int(template),
               position=dict(x=round(where['x'] + dx), y=round(where['y'] + dy), z=round(where['z'] + dz)),
               heading=where['direction'], fixed_height=True,
               housekeeper=(parcel, house[0], owner, int(template) * 100, source['wallpaper_menu'][template]))
    return world.attach_service_point(row, source['npc_definitions'][template])
