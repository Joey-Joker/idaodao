"""别业地块编辑：权属、土地版本、家具库存和布局共同提交。"""

from collections import Counter
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from math import isfinite
import re
import struct

import housing_villa_catalog as catalog
import housing_villa_item as bag_item
import housing_villa_scale as scale_wire
import housing_villa_status as status_wire
import housing_villa_dig_protocol as dig_wire
import housing_villa_grass as grass_wire
import housing_villa_ground as ground_wire
from housing_placement_protocol import (
    CREATE_ROW, ENTITY_ADD, ENTITY_MOVE, ENTITY_REMOVE, VILLA_CREATE, VILLA_MOVE, VILLA_RECYCLE,
    Edit, EntityCreate, create_entity, decode_edit, edit_reply, entity_update, pack_create_entity,
)
from housing_sumeru_placement import _parent_first, _valid_parent


SAVE_VERSION = 256
EDIT_HISTORY = 128
INVALID_POSITION = -7812505
VERSION_MISMATCH = -1
NOT_LOADED = -7812507
ENTITY_NOT_FOUND = -7812512
INVALID_PARENT = -7812513
WAREHOUSE_SHORTAGE = -7812559
FLOOR_RID_PREFIX = 0x7F00000000000000
FLOOR_RID_MASK = 0x00FFFFFFFFFFFFFF
ENTITY_RID_PREFIX = 0x7E00000000000000
ENTITY_COUNTER_MASK = 0x0000FFFFFFFFFFFF


def entities(layout):
    return {row.rid: row for row in (create_entity(CREATE_ROW.unpack(bytes.fromhex(encoded)))
            for encoded in layout.get('entities', ()))}


def _is_wall_hanging(row):
    return catalog.furniture()[row.template]['iEntityIdName'].startswith('BUILDING_ENTITY_WallHanging_')


def has_placed_wall_hanging(layout):
    """Return wall-hanging evidence from a validated private villa layout."""
    return any(_is_wall_hanging(row) for row in entities(layout).values())


def floor_rid(land):
    return FLOOR_RID_PREFIX | (land & FLOOR_RID_MASK)


def allocate_entity_guid(store, draft, land, used):
    # 本地四坊各32块土地隔离场景编号，角色库存计数器仍由原存档维护。
    grand, _, tid = catalog.local_lands()[land]
    namespace = ENTITY_RID_PREFIX | ((grand*32+tid-1) << 48)
    while True:
        rid = namespace | (store.allocate_guid(draft, used) & ENTITY_COUNTER_MASK)
        if rid not in used:
            return rid


def floor_entity(land, surface_z, *, union_surface=False):
    attributes = catalog.lands()[catalog.local_areas()[land][2]]
    x = int(attributes['iPosX'])+int(attributes['iLengthX'])/2
    y = int(attributes['iPosY'])+int(attributes['iLengthY'])/2
    template = int(attributes['iUnionSurfaceEntityID'] if union_surface
                    else attributes['iSurfaceEntityID'])
    return EntityCreate(floor_rid(land), template, 0, (x, y, surface_z), (0., 0., 0., 1.),
                        0, 10, 0, 0, 0, bytes(4))


def wire_entities(land, rows):
    root = floor_rid(land)
    return tuple(replace(row, parent=root if row.parent == land else row.parent) for row in rows)


def valid_merged(rows, placed):
    if type(rows) not in (tuple, list) or len(rows) > len(placed):
        return False
    seen = set()
    for row in rows:
        if (type(row) not in (tuple, list) or len(row) != 6
                or type(row[0]) is not int or row[0] not in placed or row[0] in seen
                or type(row[1]) is not int
                or any(type(value) not in (int, float) or not isfinite(value)
                       or abs(value) > 3.4028234663852886e38 for value in row[2:])):
            return False
        rid, template = row[:2]
        base = placed[rid].template
        if (template not in (0, base)
                and (template not in catalog.furniture()
                     or catalog.furniture_material(template) != catalog.furniture_material(base))):
            return False
        seen.add(rid)
    return True


def in_land(row, land):
    attributes = catalog.lands()[catalog.local_areas()[land][2]]
    if not all(isfinite(value) for value in (*row.position, *row.rotation)):
        return False
    x, y, _ = row.position
    left, bottom = int(attributes['iPosX']), int(attributes['iPosY'])
    return (left <= x <= left+int(attributes['iLengthX'])
            and bottom <= y <= bottom+int(attributes['iLengthY']))


def validate(layout, warehouse, *, public=False):
    if layout == {}:
        return
    if (type(layout) is not dict
            or not {'land', 'version', 'entities', 'receipts'} <= layout.keys()
            or not layout.keys() <= {'land', 'version', 'entities', 'receipts', 'bag_sources', 'warehouse_sources', 'merged', 'statuses', 'water', 'grass', 'ground', 'voxels'}):
        raise ValueError('别业家具存档结构无效')
    land, version = layout['land'], layout['version']
    if (type(land) is not int or land not in (catalog.local_areas() if public else catalog.local_lands())
            or type(version) is not int or not 0 <= version < 2**31):
        raise ValueError('别业土地或操作版本无效')
    rows, receipts = layout['entities'], layout['receipts']
    maximum = int(catalog.lands()[catalog.local_areas()[land][2]]['iPutMaxNum'])
    if (type(rows) is not list or len(rows) > maximum
            or any(type(row) is not str or re.fullmatch('[0-9a-f]{'+str(CREATE_ROW.size*2)+'}', row) is None
                   for row in rows)):
        raise ValueError('别业家具记录无效')
    placed = entities(layout)
    if floor_rid(land) in placed:
        raise ValueError('别业家具编号与系统底板冲突')
    if len(placed) != len(rows):
        raise ValueError('别业家具编号重复')
    if 'water' in layout:
        from housing_villa_water import validate as validate_water
        validate_water(layout['water'], land, placed)
    if 'grass' in layout:
        grass_wire.validate(layout['grass'], grass_wire.dimensions(land))
    if 'ground' in layout:
        ground_wire.validate(layout['ground'], ground_wire.dimensions(land))
    if 'voxels' in layout:
        from housing_villa_voxels import validate as validate_voxels
        validate_voxels(layout['voxels'], land)
    if not valid_merged(layout.get('merged', []), placed):
        raise ValueError('别业合并外观记录无效')
    statuses = layout.get('statuses', [])
    if type(statuses) is not list or len(statuses) > len(placed):
        raise ValueError('别业家具状态记录无效')
    status_ids = set()
    for row in statuses:
        if (type(row) is not list or len(row) != 3 or any(type(value) is not int for value in row)
                or row[0] not in placed or row[0] in status_ids
                or not -2**31 <= row[1] < 2**31 or not 0 <= row[2] <= 255):
            raise ValueError('别业家具状态编号、速度或方向无效')
        status_ids.add(row[0])
    sources = layout.get('bag_sources', {})
    if type(sources) is not dict:
        raise ValueError('别业背包家具来源无效')
    for rid, source in sources.items():
        bag_item.validate_source(source)
        tid, flags, extension, base_fs = bag_item.source_fields(source)
        if (type(rid) is not str or re.fullmatch('[1-9][0-9]*', rid) is None
                or int(rid) not in placed or catalog.bag_furniture().get(tid) != placed[int(rid)].template
                or placed[int(rid)].fengshui != (extension['fs_value'] if extension is not None else 0)):
            raise ValueError('别业背包家具与原物品不一致')
    warehouse_sources = layout.get('warehouse_sources', {})
    if type(warehouse_sources) is not dict:
        raise ValueError('别业仓库材料来源无效')
    for rid, tid in warehouse_sources.items():
        if (type(rid) is not str or re.fullmatch('[1-9][0-9]*', rid) is None
                or int(rid) not in placed or rid in sources or type(tid) is not int
                or tid not in warehouse or tid == placed[int(rid)].template
                or tid != catalog.furniture_material(placed[int(rid)].template)):
            raise ValueError('别业仓库材料与实体不一致')
    counts = Counter(row.template for row in placed.values())
    for row in placed.values():
        if (not row.rid or row.rid == land
                or (warehouse_sources.get(str(row.rid), row.template) not in warehouse
                    and str(row.rid) not in sources)
                or row.template not in catalog.furniture() or not in_land(row, land)
                or not _valid_parent(placed, row.rid, row.parent, land)):
            raise ValueError('别业家具坐标、来源或父节点无效')
    if any(count > int(catalog.furniture()[tid]['iPutMaxNum']) for tid, count in counts.items()):
        raise ValueError('别业家具超出原物件数量上限')
    if type(receipts) is not dict or len(receipts) > EDIT_HISTORY:
        raise ValueError('别业编辑回执数量无效')
    for token, encoded in receipts.items():
        if (type(token) is not str or re.fullmatch('[0-9a-f]{64}', token) is None
                or type(encoded) is not str or not 50 <= len(encoded) <= (220000 if public else 76908)
                or len(encoded) % 2 or re.fullmatch('[0-9a-f]+', encoded) is None):
            raise ValueError('别业编辑回执无效')
        packet = bytes.fromhex(encoded)
        size, mid, selector = struct.unpack_from('>III', packet)
        if (size != len(packet) or mid != selector
                or mid not in (VILLA_CREATE+1, VILLA_MOVE+1, VILLA_RECYCLE+1, scale_wire.REPLY, status_wire.REPLY, dig_wire.REPLY, grass_wire.REPLY, ground_wire.REPLY)):
            raise ValueError('别业编辑回执字段无效')
        if mid == dig_wire.REPLY:
            error, saved = dig_wire.decode_reply(packet[12:])
            versions = {row.land: row.version for row in saved}
            if (error or len(versions) != len(saved) or land not in versions
                    or not 1 <= versions[land] <= version
                    or any(rid not in catalog.local_areas() or not 1 <= value < 2**31
                           for rid, value in versions.items())):
                raise ValueError('别业格子编辑回执土地版本无效')
            continue
        if mid in (grass_wire.REPLY, ground_wire.REPLY):
            decoder = grass_wire.decode_reply if mid == grass_wire.REPLY else ground_wire.decode_reply
            error, saved = decoder(packet[12:])
            versions = dict(saved)
            if (error or len(versions) != len(saved) or land not in versions
                    or not 1 <= versions[land] <= version
                    or any(rid not in catalog.local_areas() or not 1 <= value < 2**31
                           for rid, value in versions.items())):
                raise ValueError('别业草皮/地面编辑回执土地版本无效')
            continue
        if mid in (scale_wire.REPLY, status_wire.REPLY):
            if len(packet) != 32:
                raise ValueError('别业单物件回执长度无效')
            operation, saved_version, error, rid = struct.unpack_from('>iiiQ', packet, 12)
            if error or not 1 <= saved_version <= version or rid in (0, land, floor_rid(land)):
                raise ValueError('别业单物件回执字段无效')
            continue
        operation, error = struct.unpack_from('>ii', packet, 12)
        if error:
            raise ValueError('别业编辑回执字段无效')
        position = 20
        if mid == VILLA_CREATE+1:
            if len(packet) < 24:
                raise ValueError('别业创建回执被截断')
            count, = struct.unpack_from('>i', packet, position)
            if not 0 <= count <= 500:
                raise ValueError('别业创建回执数量无效')
            position += 4+count*16
        if position >= len(packet) or not 1 <= packet[position] <= 11:
            raise ValueError('别业编辑回执土地版本无效')
        count = packet[position]
        if len(packet) != position+1+count*12:
            raise ValueError('别业编辑回执土地版本无效')
        lands = [struct.unpack_from('>Qi', packet, position+1+index*12) for index in range(count)]
        versions = dict(lands)
        if (len(versions) != count or land not in versions or not 1 <= versions[land] <= version
                or any(rid not in catalog.local_areas() or not 1 <= value < 2**31 for rid, value in lands)):
            raise ValueError('别业编辑回执土地版本无效')


def scene_snapshot(layout, surface_z=None, *, land=None, wire_parent=False, union_surface=False):
    placed = entities(layout)
    land = layout.get('land') if land is None else land
    if land is None:
        if surface_z is not None:
            raise ValueError('别业场景底板缺少土地编号')
        return []
    rows = _parent_first(placed, placed.values())
    if surface_z is not None or wire_parent:
        rows = list(wire_entities(land, rows))
    else:
        rows = list(rows)
    if surface_z is not None:
        rows.insert(0, floor_entity(land, surface_z, union_surface=union_surface))
    merged = {row[0]: row for row in layout.get('merged', ())}
    statuses = {row[0]: row for row in status_wire.entries(layout, placed)}
    return [entity_update(ENTITY_ADD, rows[index:index+1000],
                          merged=tuple(merged[row.rid] for row in rows[index:index+1000]
                                       if row.rid in merged),
                          statuses=tuple(statuses[row.rid] for row in rows[index:index+1000]
                                         if row.rid in statuses))
            for index in range(0, len(rows), 1000)]


def warehouse_counts(layout):
    sources = layout.get('bag_sources', {})
    materials = layout.get('warehouse_sources', {})
    return Counter(materials.get(str(row.rid), row.template) for row in entities(layout).values()
                   if str(row.rid) not in sources)


def warehouse_snapshot(state, *, updated=None, store=None, world=None):
    from housing_furniture import warehouse_packet

    placed = warehouse_counts(state.villa_furniture)
    if store is not None:
        from housing_villa_auction import world_state
        from housing_villa_shared_water import contributed

        world = world_state(store) if world is None else world
        if world is not None:
            for layout in world.get('shared_water', {}).values():
                placed.update(warehouse_counts(contributed(layout, store.actor)))
    return warehouse_packet(state.furniture if updated is None else updated, full=updated is None,
                            land_placements=placed)


def recycle(store, draft, rids, *, layout=None):
    from housing_furniture import MAX_COUNT
    from native_purchase_store import Offer, PurchaseError

    layout = draft.villa_furniture if layout is None else layout
    placed = entities(layout)
    sources = layout.get('bag_sources', {})
    materials = layout.get('warehouse_sources', {})
    counts = Counter(materials.get(str(rid), placed[rid].template) for rid in rids if str(rid) not in sources)
    if any(draft.furniture[tid]+count > MAX_COUNT for tid, count in counts.items()):
        raise PurchaseError('家具仓库容量不足')
    bag = Counter(tuple(sources[str(rid)]) for rid in rids if str(rid) in sources)
    for source, count in bag.items():
        tid, flags, extension, base_fs = bag_item.source_fields(source)
        store._deliver(draft, Offer(f'villa.recycle.{tid}', tid, count, 'points', 0, flags), 1,
                       villa_furniture=extension, furniture_fs=base_fs)
    for tid, count in counts.items():
        draft.furniture[tid] += count


def _rotation_product(left, right):
    x, y, z, w = left
    a, b, c, d = right
    return (x*d+w*a+y*c-z*b, y*d+w*b+z*a-x*c,
            z*d+w*c+x*b-y*a, w*d-x*a-y*b-z*c)


def _rotate(rotation, position):
    x, y, z, w = rotation
    a, b, c = position
    dot = 2*(x*a+y*b+z*c)
    factor = 2*w*w-1
    return (factor*a+x*dot+2*w*(y*c-z*b),
            factor*b+y*dot+2*w*(z*a-x*c),
            factor*c+z*dot+2*w*(x*b-y*a))


def edit_land(housing, mid, packet):
    from housing_villa_auction import NO_LAND, SAVE_FAILED
    from native_purchase_store import (FamilySavePending, PurchaseError, PurchaseStore, commit_family_saves,
                                       purchase_save_guard, transaction_lock)
    from housing_villa_scene import area_access, edit_observers, reserved_entity_ids, sent_updates
    from housing_villa_auction import world_state
    import housing_villa_shared_water as shared
    from native_system_chat import build_system_chat
    from housing_villa_protocol import version_sync

    store = housing.store
    scaling = mid == scale_wire.REQUEST
    setting_status = mid == status_wire.REQUEST
    single_entity = scaling or setting_status
    single_wire = status_wire if setting_status else scale_wire
    try:
        if single_entity:
            single_command = single_wire.decode(store.actor, packet)
            command = Edit((), (), single_command.operation)
            mid = VILLA_MOVE
        else:
            command = decode_edit(mid, store.actor, packet)
    except ValueError:
        return []
    current_version = 0
    token = sha256(housing.nonce.encode()+packet).hexdigest()
    with transaction_lock(store), purchase_save_guard:
        def reject(error):
            if single_entity:
                return [single_wire.reply(single_command, current_version, error)]
            return [edit_reply(mid, operation=command.operation, error=error)]

        owners = area_access(store)
        owned_lands = {land for land, actor in owners.items() if actor == store.actor}
        if not owned_lands:
            return reject(NO_LAND)
        context = store.state.travel['instance']
        if (context is None or context['phase'] != 'active' or store.state.travel['pending']
                or (context['plane_id'], context['map_id']) != (catalog.PLANE, catalog.MAP)
                or context['id'] not in owners):
            return reject(NOT_LOADED)
        land = context['id']
        if single_entity:
            view = housing.villa
            if view.ready is None or view.ready[0] != land or land not in view.surfaces:
                return reject(NOT_LOADED)
            requested = {target: single_command.version for target in view.surfaces
                         if target in owners and view.owners.get(target) == owners[target]}
        else:
            requested = dict(command.lands)
        if ((not single_entity and len(requested) != len(command.lands)) or not requested
                or not requested.keys() <= owners.keys()):
            return reject(VERSION_MISMATCH)
        if (mid != VILLA_MOVE and context['id'] not in owned_lands
                and not any(owners[target] == 0 for target in requested)):
            return reject(NOT_LOADED)
        if any(owners[target] == 0 and (target not in housing.villa.surfaces
                or housing.villa.owners.get(target) != 0) for target in requested):
            return reject(NOT_LOADED)
        try:
            store.assert_current_save()
            from role_appearance_store import store_path

            world = world_state(store)
            holders = shared.eligible(world, store.actor)
            layouts = {}
            for target in requested:
                actor = owners[target]
                if actor == 0:
                    layouts[target] = None, shared.layout(world, target, holders[target])
                    continue
                source = store if actor == store.actor else PurchaseStore(
                    store_path(store.path.parent, actor), actor, store.policies,
                    wall_clock=store.wall_clock, mono_clock=store.mono_clock)
                if source.persisted_sha256 is None:
                    raise PurchaseError('共建地皮所有者存档缺失')
                current = source.state.villa_furniture
                if current and current['land'] != target:
                    raise PurchaseError('别业家具布局与土地权属不一致')
                layouts[target] = source, current
            if single_entity:
                matches = [target for target, (_, current) in layouts.items()
                           if single_command.entity in entities(current) or token in current.get('receipts', {})]
                if len(matches) != 1:
                    return reject(ENTITY_NOT_FOUND)
                land = matches[0]
                requested = {land: single_command.version}
                layouts = {land: layouts[land]}
            elif command.entities:
                if mid == VILLA_CREATE:
                    candidates = []
                    for target, (_, current) in layouts.items():
                        rows = tuple(replace(row, parent=target if row.parent == floor_rid(target) else row.parent)
                                     for row in command.entities)
                        combined = entities(current) | {row.rid: row for row in rows}
                        if all(in_land(row, target) and _valid_parent(combined, row.rid, row.parent, target)
                               for row in rows):
                            candidates.append(target)
                else:
                    seen = {row if mid == VILLA_RECYCLE else row.rid for row in command.entities}
                    candidates = [target for target, (_, current) in layouts.items() if seen <= entities(current).keys()]
                if len(candidates) == 1 and (mid == VILLA_MOVE or owners[candidates[0]] == 0):
                    land = candidates[0]
                elif land not in requested:
                    public_targets = [target for target in requested if owners[target] == 0]
                    if len(public_targets) != 1:
                        return reject(VERSION_MISMATCH)
                    land = public_targets[0]
            elif land not in requested:
                public_targets = [target for target in requested if owners[target] == 0]
                if not public_targets:
                    return reject(VERSION_MISMATCH)
                land = public_targets[0]
            owner_store, layout = layouts[land]
        except (PurchaseError, OSError) as error:
            return [*reject(SAVE_FAILED), build_system_chat(str(error), server_time=int(store.wall_clock()))]
        version = layout['version'] if layout else 0
        current_version = version
        old = layout.get('receipts', {}).get(token)
        if old is not None:
            return [bytes.fromhex(old)]
        if mid != VILLA_MOVE and owners[land] not in (0, store.actor):
            return reject(NOT_LOADED)
        if mid in (VILLA_CREATE, VILLA_MOVE):
            command = replace(command, entities=tuple(
                replace(row, parent=land if row.parent == floor_rid(land) else row.parent)
                for row in command.entities))
        versions = {target: current.get('version', 0) for target, (_, current) in layouts.items()}
        if requested != versions:
            return reject(VERSION_MISMATCH)
        if any(value == 2**31-1 for value in versions.values()):
            return reject(SAVE_FAILED)
        if single_entity:
            previous = entities(layout)[single_command.entity]
            if scaling:
                metadata = catalog.furniture()[previous.template]
                if (metadata.get('bScalable') != 'TRUE'
                        or not int(metadata['fScaleMin']) <= single_command.value <= int(metadata['fScaleMax'])):
                    return reject(-1)
                row = replace(previous, scale=single_command.value, mirror=single_command.negative)
            else:
                row = replace(previous, color=single_command.color)
            command = replace(command, entities=(row,),
                              lands=((land, version),))
        if not command.entities and not command.merged:
            return reject(ENTITY_NOT_FOUND)
        placed = entities(layout)
        statuses = {rid: (speed, direction) for rid, speed, direction in layout.get('statuses', ())}
        merge_targets, origins = {}, {}
        for target, (_, current) in layouts.items():
            rows = entities(current)
            if merge_targets.keys() & rows.keys():
                return [*reject(ENTITY_NOT_FOUND), build_system_chat(
                    '共建地块存在重复家具编号，请先重新应用各地块方案。', server_time=int(store.wall_clock()))]
            merge_targets.update(rows)
            origins.update((rid, target) for rid in rows)
        existing_ids = set(merge_targets)
        if mid == VILLA_CREATE:
            merge_targets.update((row.rid, row) for row in command.entities)
            origins.update((row.rid, land) for row in command.entities)
        elif mid == VILLA_RECYCLE:
            for rid in command.entities:
                merge_targets.pop(rid, None)
        if not valid_merged(command.merged, merge_targets):
            return reject(ENTITY_NOT_FOUND)
        affected = ({land} if command.entities else set()) | {origins[row[0]] for row in command.merged}
        if affected != requested.keys():
            return reject(ENTITY_NOT_FOUND)
        merge_by_land = {target: tuple(row for row in command.merged if origins[row[0]] == target)
                         for target in requested}
        command = replace(command, merged=merge_by_land[land])
        merged = {row[0]: list(row) for row in layout.get('merged', ())}
        merge_updates = command.merged
        seen = {row if mid == VILLA_RECYCLE else row.rid for row in command.entities}
        if (0 in seen or land in seen or floor_rid(land) in seen
                or len(seen) != len(command.entities)):
            return reject(ENTITY_NOT_FOUND)
        public = owners[land] == 0
        material_store = store if public else owner_store
        draft = deepcopy(material_store.state)
        role_changes = {material_store.actor: (material_store, draft)}
        sources = deepcopy(layout.get('bag_sources', {}))
        materials = deepcopy(layout.get('warehouse_sources', {}))
        contributors = deepcopy(layout.get('contributors', {}))
        candidate = deepcopy(layout)
        mappings = []
        if setting_status:
            row, = command.entities
            placed[row.rid] = row
            statuses[row.rid] = single_command.speed, single_command.direction
            entity_updates = [status_wire.sync(((row.rid, row.color, single_command.speed, single_command.direction),))]
        elif mid == VILLA_CREATE:
            if seen & existing_ids:
                return reject(ENTITY_NOT_FOUND)
            from native_items import NormalItem

            quantities = Counter(catalog.furniture_material(row.template) for row, (kind, _) in zip(command.entities, command.sources)
                                 if kind == 2)
            if any(tid not in catalog.furniture() or draft.furniture.get(tid, 0) < count
                   for tid, count in quantities.items()):
                return reject(WAREHOUSE_SHORTAGE)
            bag_sources = {}
            for row, (kind, source) in zip(command.entities, command.sources):
                if kind == 2:
                    if row.fengshui or source != (catalog.furniture_material(row.template), 0, 1):
                        return reject(WAREHOUSE_SHORTAGE)
                elif kind == 1:
                    item = next((item for item in draft.items
                                 if (item.container, item.position) == source), None)
                    if (type(item) is not NormalItem or source[0] != 2
                            or catalog.bag_furniture().get(item.template_id) != row.template
                            or item.subtype not in (0, 14)
                            or replace(item, template_id=0, guid=0, count=0, position=0, flags=0,
                                       subtype=0, villa_furniture=None, furniture_fs=0)
                               != NormalItem(0, 0, 0, 0)
                            or row.fengshui != (item.villa_furniture['fs_value'] if item.subtype == 14 else 0)
                            or command.use_unbound_only and item.flags & 1):
                        return reject(WAREHOUSE_SHORTAGE)
                    draft.items.remove(item)
                    if item.count > 1:
                        draft.items.append(replace(item, count=item.count-1))
                    bag_sources[row.rid] = [item.template_id, item.flags]
                    if item.subtype == 14:
                        bag_sources[row.rid].append(item.villa_furniture['fs_value'])
                    if item.furniture_fs:
                        bag_sources[row.rid] = [item.template_id, item.flags,
                            item.villa_furniture['fs_value'] if item.subtype == 14 else None, item.furniture_fs]
                else:
                    return reject(WAREHOUSE_SHORTAGE)
            if any(not in_land(row, land) for row in command.entities):
                return reject(INVALID_POSITION)
            counts = Counter(row.template for row in placed.values())+Counter(row.template for row in command.entities)
            maximum = int(catalog.lands()[catalog.local_areas()[land][2]]['iPutMaxNum'])
            if (len(placed)+len(seen) > maximum
                    or any(count > int(catalog.furniture()[tid]['iPutMaxNum']) for tid, count in counts.items())):
                return reject(WAREHOUSE_SHORTAGE)
            used = material_store.inventory_guids(draft) | existing_ids | seen | {land, floor_rid(land)}
            try:
                used.update(reserved_entity_ids(housing, (land,)))
            except (PurchaseError, OSError) as error:
                return [*reject(SAVE_FAILED), build_system_chat(str(error), server_time=int(store.wall_clock()))]
            used.update(row[1] for _, current in layouts.values() for row in current.get('water', {}).get('borders', ()))
            for row in command.entities:
                rid = (shared.allocate(candidate, land, used) if public else
                       allocate_entity_guid(material_store, draft, land, used))
                used.add(rid)
                mappings.append((row.rid, rid))
            identities = dict(mappings)
            merge_updates = tuple((identities.get(row[0], row[0]), *row[1:]) for row in command.merged)
            changed = []
            for row in command.entities:
                rid = identities[row.rid]
                placed[rid] = replace(row, rid=rid, parent=identities.get(row.parent, row.parent))
                if public:
                    contributors[str(rid)] = store.actor
                if row.rid in bag_sources:
                    sources[str(rid)] = bag_sources[row.rid]
                elif catalog.furniture_material(row.template) != row.template:
                    materials[str(rid)] = catalog.furniture_material(row.template)
                changed.append(placed[rid])
            if any(not _valid_parent(placed, row.rid, row.parent, land) for row in changed):
                return reject(INVALID_PARENT)
            for tid, count in quantities.items():
                draft.furniture[tid] -= count
            if not public:
                hanging_count = sum(_is_wall_hanging(row) for row in changed)
                if hanging_count:
                    from achievement_events import record
                    record(draft, 226, (12,), amount=hanging_count, requirement_ids={1683})
            entity_updates = [entity_update(ENTITY_ADD, wire_entities(land, _parent_first(placed, changed)),
                                            merged=merge_updates)]
        elif mid == VILLA_MOVE:
            if not seen <= placed.keys():
                return reject(ENTITY_NOT_FOUND)
            if any(not in_land(row, land) for row in command.entities):
                return reject(INVALID_POSITION)
            targets = placed | {row.rid: row for row in command.entities}
            if any(not _valid_parent(targets, row.rid, row.parent, land) for row in command.entities):
                return reject(INVALID_PARENT)
            # 原7213递归变换旧子树；按实际回包顺序更新存档，避免父子重复移动。
            ordered = _parent_first(targets, command.entities)
            moved_ids = set(seen)
            children = {}
            for row in placed.values():
                children.setdefault(row.parent, []).append(row.rid)
            for row in ordered:
                previous = placed[row.rid]
                descendants = list(children.get(row.rid, ()))
                if descendants:
                    delta = _rotation_product(row.rotation,
                        (*(-value for value in previous.rotation[:3]), previous.rotation[3]))
                    for rid in descendants:
                        descendants.extend(children.get(rid, ()))
                        moved_ids.add(rid)
                        child = placed[rid]
                        offset = _rotate(delta, tuple(value-origin for value, origin
                                                     in zip(child.position, previous.position)))
                        transformed = replace(child,
                            position=tuple(origin+value for origin, value in zip(row.position, offset)),
                            rotation=_rotation_product(delta, child.rotation),
                            color=previous.color)
                        try:
                            placed[rid] = create_entity(CREATE_ROW.unpack(pack_create_entity(transformed)))
                        except OverflowError:
                            return reject(INVALID_POSITION)
                placed[row.rid] = EntityCreate(row.rid, previous.template, row.parent,
                    row.position, row.rotation, row.mask, row.scale, row.attach_index,
                    previous.fengshui, row.mirror, row.color)
                if previous.parent != row.parent:
                    children[previous.parent].remove(row.rid)
                    children.setdefault(row.parent, []).append(row.rid)
            if any(not in_land(row, land) for row in placed.values()):
                return reject(INVALID_POSITION)
            # 补齐子孙的最终绝对姿态，使客户端单精度重算后与保存结果一致。
            changed = wire_entities(land, _parent_first(placed, (row for row in placed.values() if row.rid in moved_ids)))
            entity_updates = [entity_update(ENTITY_MOVE, changed[index:index+1000],
                merged=command.merged if index+1000 >= len(changed) else ())
                for index in range(0, max(1, len(changed)), 1000)]
        else:
            if not seen <= placed.keys():
                return reject(ENTITY_NOT_FOUND)
            if any(row.parent in seen and row.rid not in seen for row in placed.values()):
                return reject(INVALID_PARENT)
            try:
                if public:
                    for actor in {contributors[str(rid)] for rid in seen}:
                        if actor not in role_changes:
                            source = PurchaseStore(store_path(store.path.parent, actor), actor, store.policies,
                                wall_clock=store.wall_clock, mono_clock=store.mono_clock)
                            if source.persisted_sha256 is None:
                                raise PurchaseError('公摊家具材料提供者存档缺失')
                            role_changes[actor] = source, deepcopy(source.state)
                        source, returned = role_changes[actor]
                        recycle(source, returned, {rid for rid in seen if contributors[str(rid)] == actor}, layout=layout)
                else:
                    recycle(material_store, draft, seen)
            except (PurchaseError, OSError):
                return reject(WAREHOUSE_SHORTAGE)
            removal = _parent_first(placed, (placed[rid] for rid in command.entities))
            for rid in seen:
                del placed[rid]
                sources.pop(str(rid), None)
                materials.pop(str(rid), None)
                contributors.pop(str(rid), None)
            entity_updates = [entity_update(ENTITY_REMOVE, tuple(row.rid for row in reversed(removal)),
                                            merged=command.merged)]
        reply = (single_wire.reply(single_command, version+1) if single_entity else
                 edit_reply(mid, operation=command.operation, mappings=mappings,
                            lands=tuple((target, value+1) for target, value in versions.items())))
        candidate.update(version=version+1,
            entities=[pack_create_entity(row).hex() for row in placed.values()], receipts={})
        if not public:
            candidate['land'] = land
        if materials:
            candidate['warehouse_sources'] = materials
        else:
            candidate.pop('warehouse_sources', None)
        if sources:
            candidate['bag_sources'] = sources
        else:
            candidate.pop('bag_sources', None)
        if public:
            candidate['contributors'] = contributors
        saved_statuses = [[rid, *values] for rid, values in statuses.items() if rid in placed]
        if saved_statuses:
            candidate['statuses'] = saved_statuses
        else:
            candidate.pop('statuses', None)
        merged.update((row[0], list(row)) for row in merge_updates)
        saved_merged = [row for rid, row in merged.items() if rid in placed]
        if saved_merged:
            candidate['merged'] = saved_merged
        else:
            candidate.pop('merged', None)
        bag_changed = draft.items != material_store.state.items
        changes, notifications, response_updates = [], [], []
        proposed_world = deepcopy(world)
        world_changed = False
        notice = []
        try:
            from native_raid_team import MAX_OUTBOX

            queued_counts = Counter()
            for target, (source, current) in layouts.items():
                if target == land:
                    target_layout = candidate
                    updates = [*entity_updates, version_sync(target, versions[target]+1)]
                else:
                    target_layout = deepcopy(current)
                    target_layout['version'] = versions[target]+1
                    target_merged = {row[0]: list(row) for row in current.get('merged', ())}
                    target_merged.update((row[0], list(row)) for row in merge_by_land[target])
                    target_layout['merged'] = list(target_merged.values())
                    updates = [entity_update(ENTITY_MOVE, (), merged=merge_by_land[target]),
                               version_sync(target, versions[target]+1)]
                receipts = dict(current.get('receipts', {}))
                receipts[token] = reply.hex()
                if len(receipts) > EDIT_HISTORY:
                    del receipts[next(iter(receipts))]
                target_layout['receipts'] = receipts
                if source is None:
                    proposed_world.setdefault('shared_water', {})[str(target)] = target_layout
                    world_changed = True
                else:
                    if source.actor not in role_changes:
                        role_changes[source.actor] = source, deepcopy(source.state)
                    role_changes[source.actor][1].villa_furniture = target_layout
                observers = edit_observers(housing, target, set(owners.values()))
                for view in observers:
                    if view.housing is not housing:
                        queued_counts[id(view)] += len(updates)
                        if len(view.edits)+queued_counts[id(view)] > MAX_OUTBOX:
                            raise PurchaseError('同地块成员的别业同步队列已满，请稍后再编辑')
                if target == land or any(view.housing is housing for view in observers):
                    response_updates.extend(updates)
                notifications.append((updates, observers))
            changes = [(source, proposed) for source, proposed in role_changes.values() if proposed != source.state]
            if not world_changed and len(changes) == 1 and owner_store is store:
                store._commit(draft)
            else:
                commit_family_saves(store.path.parent, changes,
                                    villa_state=proposed_world if world_changed else None)
        except FamilySavePending:
            notice = [build_system_chat('别业编辑已登记，存档恢复后将自动刷新。', server_time=int(store.wall_clock()))]
        except (PurchaseError, OSError) as error:
            return [*reject(SAVE_FAILED), build_system_chat(str(error), server_time=int(store.wall_clock()))]
        pending = []
        for updates, observers in notifications:
            for view in observers:
                if view.housing is housing:
                    pending.extend(view.edits)
                    view.edits.clear()
                else:
                    view.edits.extend(updates)
        bag_packets = []
        if bag_changed:
            housing.mall._restore()
            bag_packets = housing.mall.snapshot_packets()
        return sent_updates(housing, [reply, *pending, *response_updates, *bag_packets,
                                     warehouse_snapshot(store.state, store=store,
                                                        world=proposed_world if world_changed else world), *notice])
