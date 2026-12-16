"""Original legacy estate parcels and the 工部承议郎 browse service."""

from functools import cache
from hashlib import sha256
import json
from pathlib import Path
import struct

from skill_protocol import response


SOURCE = Path(__file__).with_name('static') / 'mall/legacy_land_directory_original_20261121.json'
SOURCE_SHA256 = '0467756ee1fc9e97c4d2485af25d00bd725ed266d1ae3384449ef1fcb3c678bb'
LAND_INFO_REQ, LAND_INFO_RSP = 0x6C35, 0x6C36
LAND_BROWSE_REQ, LAND_BROWSE_RSP = 0x6C39, 0x6C3A
PAGE_SIZE = 10
_BROWSE = struct.Struct('>iBiBiBBBBH')
_LAND_INFO = struct.Struct('>QQiBQBQiQ')


@cache
def original():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('旧地皮原始目录发生变化')
    return json.loads(raw)


@cache
def parcels():
    # Original 1B410EE..1B410FF: the slot is the high word of the ID.
    return {(slot << 32) | tid: (map_id, plane_id, size)
            for tid, slot, map_id, plane_id, size in original()['land_rows']}


def add_world_npcs(catalog):
    from static.dungeons.build_all_entry_world import merge_world_catalog

    data = original()
    npc = str(data['npc']['id'])
    roots = [row['id'] for row in data['menus'] if row['attributes']['bFirstLevel'] == 'True']
    leaves = [row['id'] for row in data['menus'] if not any(row['arrays']['child_idx'])]
    nodes = {str(row['id']): {'tree': row} for row in data['menus']}
    service = dict(unconditional_roots=roots, unconditional_leaves=leaves, nodes=nodes)
    worlds = {int(mid): (dict(map_id=int(mid), npcs=[point], definitions={npc: data['npc']}),
                         dict(npcs={npc: service}))
              for mid, point in data['points'].items()}
    return merge_world_catalog(catalog, worlds)


def _descriptor(state, parcel_id, status, begin, entry):
    from housing_construction import PHASES

    owner, price, owned_at = (entry[0], entry[1], entry[3]) if entry and entry[4] else (0, 0, 0)
    house = state['houses'].get(str(parcel_id)) if owner else None
    rid, template = house[:2] if house else (0, 0)
    return _LAND_INFO.pack(parcel_id, rid, template, PHASES if house else 0, owner, status, price, owned_at, begin)


def info(body, state=None, now=0):
    from housing_land_auction import view

    parcel_id, = struct.unpack('>Q', body)
    return [response(LAND_INFO_RSP, _descriptor(state, parcel_id, *view(state, parcel_id, now)))] if parcel_id in parcels() else []


def browse(body, mall, world):
    from housing_land_auction import nearby, terms, view, world_state

    flow, use_map, map_id, use_plane, plane_id, use_size, size, use_status, status, page = _BROWSE.unpack(body)
    if any(flag not in (0, 1) for flag in (use_map, use_plane, use_size, use_status)):
        return []
    now = int(mall.store.wall_clock())
    state = world_state(mall.store, open_today=mall.role['level'] >= terms()[2] and nearby(world))
    matching = []
    for parcel, (world_map, plane, kind) in parcels().items():
        if use_map and map_id != world_map or use_plane and plane_id != plane or use_size and size != kind:
            continue
        record = view(state, parcel, now)
        if not use_status or status == record[0]:
            matching.append((parcel, *record))
    offset = (max(1, page) - 1) * PAGE_SIZE
    listed = matching[offset:offset + PAGE_SIZE]
    return [response(LAND_BROWSE_RSP, struct.pack('>iiH', flow, len(matching), len(listed))
                     + b''.join(_descriptor(state, *record) for record in listed))]
