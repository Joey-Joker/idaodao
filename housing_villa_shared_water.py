"""公摊地形和家具由世界账本保存；材料归原摆放者，正式共建共同编辑。"""
from copy import deepcopy
import re

import housing_villa_catalog as catalog

FURNITURE_FIELDS = ('entities', 'bag_sources', 'warehouse_sources', 'merged', 'statuses', 'contributors')


def contributed(layout, actor):
    """按提供者提取材料账，供仓库计数和方案净额结算使用。"""
    from housing_villa_placement import entities, pack_create_entity

    owned = {str(rid) for rid, contributor in layout.get('contributors', {}).items() if contributor == actor}
    result = dict(entities=[pack_create_entity(row).hex() for row in entities(layout).values() if str(row.rid) in owned])
    for field in ('bag_sources', 'warehouse_sources'):
        result[field] = {rid: value for rid, value in layout.get(field, {}).items() if rid in owned}
    return result


def eligible(world, actor):
    from housing_villa_union_state import membership

    if world is None:
        return {}
    group = membership(world, actor, formal=True)
    if group is None:
        return {}
    held = {catalog.local_lands()[int(key)]: (int(key), row[0])
            for key, row in world['lots'].items() if row[4] and row[0] in group['members']}
    result = {}
    for land, (grand, sub, tid) in catalog.local_areas().items():
        row = catalog.lands()[tid]
        required = catalog.shared_private_slots().get(int(row['iSlotID']))
        if required is None:
            continue
        keys = [(grand, sub, slot) for slot in required]
        if all(key in held for key in keys):
            result[land] = [list(held[key]) for key in keys]
    return result


def layout(world, land, holders):
    saved = world.get('shared_water', {}).get(str(land))
    if saved is not None and saved['holders'] == holders:
        return deepcopy(saved)
    # 换所有者时从空白开始；版本与编号不倒退，旧请求不能命中新一代公摊。
    version = 0 if saved is None else min(saved['version']+1, 2**31-1)
    current = dict(holders=deepcopy(holders), version=version,
                   next_guid=1 if saved is None else saved['next_guid'], receipts={})
    # 家具仍占用提供者材料；换权属只失效旧回执，不得无偿丢弃已出材料的实体。
    if saved is not None:
        current.update((field, deepcopy(saved[field])) for field in FURNITURE_FIELDS if field in saved)
    return current


def allocate(record, land, used):
    public = [rid for rid in catalog.local_areas() if rid not in catalog.local_lands()]
    namespace = 0x7D00000000000000 | (public.index(land) << 48)
    while record['next_guid'] < 2**48:
        rid = namespace | record['next_guid']
        record['next_guid'] += 1
        if rid not in used:
            return rid
    raise ValueError('公摊实体编号已用完')


def validate(records):
    from housing_villa_dig_protocol import decode_reply
    from housing_villa_water import validate as validate_water
    import housing_villa_grass as grass
    import housing_villa_ground as ground
    import housing_villa_voxels as voxels
    import housing_villa_placement as placement

    public = [rid for rid in catalog.local_areas() if rid not in catalog.local_lands()]
    if type(records) is not dict or len(records) > len(public):
        raise ValueError('公摊水体账本结构无效')
    identities = set()
    for key, saved in records.items():
        if (type(key) is not str or not key.isascii() or not key.isdecimal()
                or str(int(key)) != key or int(key) not in public
                or type(saved) is not dict or not {'holders', 'version', 'next_guid', 'receipts'} <= saved.keys()
                or saved.keys()-{'holders', 'version', 'next_guid', 'receipts', 'water', 'grass', 'ground', 'voxels', *FURNITURE_FIELDS}):
            raise ValueError('公摊水体记录无效')
        land = int(key)
        grand, sub, tid = catalog.local_areas()[land]
        required = catalog.shared_private_slots()[int(catalog.lands()[tid]['iSlotID'])]
        expected_lands = [0x7300000000000000 | grand << 32 | slot for slot in required]
        holders = saved['holders']
        if (type(holders) is not list or len(holders) != len(required)
                or any(type(row) is not list or len(row) != 2 or any(type(v) is not int for v in row)
                       or row[0] != private or not 1 <= row[1] < 2**64
                       for row, private in zip(holders, expected_lands))
                or len({row[1] for row in holders}) != len(holders)):
            raise ValueError('公摊水体共同权属无效')
        if (type(saved['version']) is not int or not 1 <= saved['version'] < 2**31
                or type(saved['next_guid']) is not int or not 1 <= saved['next_guid'] <= 2**48):
            raise ValueError('公摊水体版本或编号无效')
        furniture_layout = dict(land=land, version=saved['version'], entities=saved.get('entities', []), receipts={})
        furniture_layout.update((field, saved[field]) for field in FURNITURE_FIELDS[1:-1] if field in saved)
        placement.validate(furniture_layout, catalog.furniture(), public=True)
        placed = placement.entities(furniture_layout)
        contributors = saved.get('contributors', {})
        if (type(contributors) is not dict or contributors.keys() != {str(rid) for rid in placed}
                or any(type(actor) is not int or not 1 <= actor < 2**64 for actor in contributors.values())):
            raise ValueError('公摊家具材料提供者无效')
        namespace = 0x7D00000000000000 | (public.index(land) << 48)
        for rid in placed:
            if (rid in identities or rid >> 48 != namespace >> 48
                    or not 1 <= (rid & (2**48-1)) < saved['next_guid']):
                raise ValueError('公摊家具编号与账本不符')
            identities.add(rid)
        receipts = saved['receipts']
        if type(receipts) is not dict or len(receipts) > 128:
            raise ValueError('公摊水体回执记录无效')
        for token, encoded in receipts.items():
            if (type(token) is not str or re.fullmatch('[0-9a-f]{64}', token) is None
                    or type(encoded) is not str or len(encoded) > 220000
                    or re.fullmatch('(?:[0-9a-f]{2})+', encoded) is None):
                raise ValueError('公摊水体回执编码无效')
            packet = bytes.fromhex(encoded)
            if (len(packet) < 12 or int.from_bytes(packet[:4], 'big') != len(packet)
                    or packet[4:8] != packet[8:12]
                    or int.from_bytes(packet[4:8], 'big') not in (0x71BA, grass.REPLY, ground.REPLY,
                        placement.VILLA_CREATE+1, placement.VILLA_MOVE+1, placement.VILLA_RECYCLE+1,
                        placement.scale_wire.REPLY, placement.status_wire.REPLY)):
                raise ValueError('公摊水体回执协议无效')
            mid = int.from_bytes(packet[4:8], 'big')
            if mid not in (0x71BA, grass.REPLY, ground.REPLY):
                placement.validate(dict(furniture_layout, receipts={token: encoded}), catalog.furniture(), public=True)
                continue
            if mid == 0x71BA:
                error, rows = decode_reply(packet[12:])
                versions = {row.land: row.version for row in rows}
            else:
                decoder = grass.decode_reply if mid == grass.REPLY else ground.decode_reply
                error, rows = decoder(packet[12:])
                versions = dict(rows)
            if (error or len(versions) != len(rows) or not 1 <= versions.get(land, 0) <= saved['version']
                    or any(rid not in catalog.local_areas() or not 1 <= version < 2**31
                           for rid, version in versions.items())):
                raise ValueError('公摊水体回执与土地版本不符')
        if 'water' in saved:
            validate_water(saved['water'], land, placed)
            namespace = 0x7D00000000000000 | (public.index(land) << 48)
            for border in saved['water']['borders']:
                rid = border[1]
                if (rid in identities or rid >> 48 != namespace >> 48
                        or not 1 <= (rid & (2**48-1)) < saved['next_guid']):
                    raise ValueError('公摊水体实体编号与账本不符')
                identities.add(rid)
        if 'grass' in saved:
            grass.validate(saved['grass'], grass.dimensions(land))
        if 'ground' in saved:
            ground.validate(saved['ground'], ground.dimensions(land))
        if 'voxels' in saved:
            voxels.validate(saved['voxels'], land)
