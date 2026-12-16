"""原子应用别业方案；按目标地块业主分别结算家具差额。"""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json
from math import sqrt
import struct

import housing_villa_catalog as catalog
import housing_villa_item as bag_item
import housing_villa_placement as placement
from housing_placement_protocol import (CREATE_ROW, MERGE_ROW, ENTITY_REMOVE, create_entity, entity_update,
                                       pack_create_entity)
from housing_villa_protocol import body, version_sync
from skill_protocol import response

APPLY, APPLY_REPLY = 0x7291, 0x7292


def layout_digest(layout):
    return sha256(json.dumps(layout, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def source_counts(layout):
    if type(layout) is list:
        stock, bag = Counter(), Counter()
        for entry in layout:
            counts, items = source_counts(entry)
            stock.update(counts);bag.update(items)
        return stock, bag
    sources = layout.get('bag_sources', {})
    warehouse = placement.warehouse_counts(layout)
    bag = Counter(tuple(source) for source in sources.values())
    return warehouse, bag


def settle_inventory(store, draft, previous, desired):
    from housing_furniture import MAX_COUNT
    from native_items import NormalItem
    from native_purchase_store import Offer, PurchaseError

    old_stock, old_bag = source_counts(previous)
    new_stock, new_bag = source_counts(desired)
    for tid in old_stock.keys() | new_stock.keys():
        count = draft.furniture.get(tid, 0)+old_stock[tid]-new_stock[tid]
        if not 0 <= count <= MAX_COUNT:
            raise PurchaseError('方案所需家具不足或家具仓库容量不足。')
        draft.furniture[tid] = count
    # 先扣实际短缺的物品，净返还时才能使用腾出的格子；不临时回收可直接复用的家具。
    for source, needed in (new_bag-old_bag).items():
        tid, flags, extension, base_fs = bag_item.source_fields(source)
        for item in sorted(draft.items, key=lambda item: (item.container, item.position)):
            if (type(item) is not NormalItem or item.container != 2
                    or (item.template_id, item.flags, item.subtype, item.villa_furniture, item.furniture_fs) !=
                       (tid, flags, 14 if extension is not None else 0, extension, base_fs)
                    or replace(item, template_id=0, guid=0, count=0, position=0, flags=0,
                               subtype=0, villa_furniture=None, furniture_fs=0) != NormalItem(0, 0, 0, 0)):
                continue
            taken = min(needed, item.count)
            draft.items.remove(item)
            if taken != item.count:
                draft.items.append(replace(item, count=item.count-taken))
            needed -= taken
            if not needed:
                break
        if needed:
            raise PurchaseError('方案所需背包家具不足，须使用相同绑定标记和风水值的物品。')
    for source, count in (old_bag-new_bag).items():
        tid, flags, extension, base_fs = bag_item.source_fields(source)
        store._deliver(draft, Offer(f'villa.scheme.recycle.{tid}', tid, count, 'points', 0, flags), 1,
                       villa_furniture=extension, furniture_fs=base_fs)


def transformed_layout(store, draft, saved, land, rotation, version, height_delta, *, allocator=None, public=False, reserved=()):
    attributes = catalog.lands()[catalog.local_areas()[saved['land']][2]]
    cx = int(attributes['iPosX'])+int(attributes['iLengthX'])/2
    cy = int(attributes['iPosY'])+int(attributes['iLengthY'])/2
    target = catalog.lands()[catalog.local_areas()[land][2]]
    tx = int(target['iPosX'])+int(target['iLengthX'])/2
    ty = int(target['iPosY'])+int(target['iLengthY'])/2
    rows = placement.entities(saved)
    used = (store.inventory_guids(draft) | placement.entities(store.state.villa_furniture).keys()
            | rows.keys() | {land, saved['land']} | set(reserved))
    used.update(row[1] for layout in (store.state.villa_furniture, saved)
                for row in layout.get('water', {}).get('borders', ()))
    identities = {0: 0, saved['land']: land}
    for rid in rows:
        identities[rid] = (placement.allocate_entity_guid(store, draft, land, used) if allocator is None
                           else allocator(used))
        used.add(identities[rid])
    half = sqrt(.5)
    # 原按钮按南/西/北/东排列；本地绕原地块中心旋转后平移到目标中心。
    delta = ((0., 0., 0., 1.), (0., 0., -half, half),
             (0., 0., -1., 0.), (0., 0., -half, -half))[rotation]
    transformed = []
    for row in rows.values():
        x, y, z = row.position
        dx, dy = x-cx, y-cy
        dx, dy = ((dx, dy), (dy, -dx), (-dx, -dy), (-dy, dx))[rotation]
        changed = replace(row, rid=identities[row.rid], parent=identities[row.parent],
            position=(tx+dx, ty+dy, z+height_delta),
            rotation=placement._rotation_product(delta, row.rotation) if rotation else row.rotation)
        # 存档与原CREATE_ROW使用相同float32精度。
        transformed.append(create_entity(CREATE_ROW.unpack(pack_create_entity(changed))))
    layout = dict(land=land, version=version, entities=[pack_create_entity(row).hex() for row in transformed],
                  receipts={})
    if saved.get('bag_sources'):
        layout['bag_sources'] = {str(identities[int(rid)]): list(source)
                                 for rid, source in saved['bag_sources'].items()}
    if saved.get('warehouse_sources'):
        layout['warehouse_sources'] = {str(identities[int(rid)]): tid
                                       for rid, tid in saved['warehouse_sources'].items()}
    if saved.get('statuses'):
        layout['statuses'] = [[identities[rid], speed, direction] for rid, speed, direction in saved['statuses']]
    if saved.get('merged'):
        layout['merged'] = []
        for rid, template, *quaternion in saved['merged']:
            # 原融合输出为 inverse(家具姿态) * 世界融合姿态，整体旋转时保持相对值。
            encoded = MERGE_ROW.pack(identities[rid], template, *quaternion)
            layout['merged'].append(list(MERGE_ROW.unpack(encoded)))
    if 'water' in saved:
        from housing_villa_water import FULL_BORDER, SIDE

        water = saved['water']
        def rotated_cell(x, y):
            return ((x, y), (y, SIDE-1-x), (SIDE-1-x, SIDE-1-y), (SIDE-1-y, x))[rotation]
        cells = [[*rotated_cell(x, y), style] for x, y, style in water['cells']]
        borders = []
        for index, rid, template, x, y, z, *quaternion in water['borders']:
            real = placement.allocate_entity_guid(store, draft, land, used)
            used.add(real)
            gx, gy = rotated_cell(index % SIDE, index // SIDE)
            dx, dy = x-cx, y-cy
            dx, dy = ((dx, dy), (dy, -dx), (-dx, -dy), (-dy, dx))[rotation]
            quaternion = placement._rotation_product(delta, quaternion) if rotation else quaternion
            encoded = FULL_BORDER.pack(real, template, tx+dx, ty+dy, z+height_delta, *quaternion)
            borders.append([gy*SIDE+gx, *FULL_BORDER.unpack(encoded)])
        layout['water'] = dict(height=struct.unpack('>f', struct.pack('>f', water['height']+height_delta))[0],
                               cells=cells, borders=borders)
    if 'grass' in saved:
        from housing_villa_grass import rotated

        layout['grass'] = rotated(saved['grass'], rotation)
    if 'ground' in saved:
        from housing_villa_ground import rotated as rotate_ground

        layout['ground'] = rotate_ground(saved['ground'], rotation)
    if 'voxels' in saved:
        from housing_villa_voxels import rotated as rotate_voxels

        layout['voxels'] = rotate_voxels(saved['voxels'], rotation, saved['land'])
    placement.validate(layout, draft.furniture, public=public)
    return layout


def layout_notifications(previous, desired, *, union_surface=False, owner=None):
    old_rows = placement.entities(previous)
    ordered = placement._parent_first(old_rows, old_rows.values())
    removed = [row.rid for row in reversed(ordered)]
    packets = [entity_update(ENTITY_REMOVE, removed[index:index+1000])
               for index in range(0, len(removed), 1000)]
    if 'water' in previous or 'water' in desired:
        from housing_villa_protocol import building

        if owner is None:
            raise ValueError('别业水体方案同步缺少土地所有者')
        water = desired.get('water')
        height = (water if water is not None else previous['water'])['height']
        slot = int(catalog.lands()[catalog.local_areas()[desired['land']][2]]['iSlotID'])
        packets.insert(0, building(desired['land'], owner, desired['version'], slot, height, water=water))
    from housing_villa_voxels import notifications as voxel_notifications
    # 完整水体包会清空所有占用位，必须在其后重放；无水方案只发送真实差量。
    packets.extend(voxel_notifications(desired['land'], previous.get('voxels', ()),
        desired.get('voxels', ()), reset='water' in previous or 'water' in desired))
    if 'grass' in previous or 'grass' in desired:
        from housing_villa_grass import snapshot

        packets.insert(0, snapshot(desired['land'], desired.get('grass')))
    if 'ground' in previous or 'ground' in desired:
        from housing_villa_ground import snapshot as ground_snapshot

        packets.insert(0, ground_snapshot(desired['land'], desired.get('ground')))
    packets.extend(placement.scene_snapshot(desired, land=desired['land'], wire_parent=True,
                                            union_surface=union_surface))
    packets.append(version_sync(desired['land'], desired['version']))
    return packets


def multi_land_mapping(saved_lands, lands, rotation):
    from native_purchase_store import PurchaseError

    def rectangles(group):
        return [tuple(int(catalog.lands()[catalog.local_areas()[land][2]][field])
                      for field in ('iPosX', 'iPosY', 'iLengthX', 'iLengthY')) for land in group]

    source, target = rectangles(saved_lands), rectangles(lands)
    # 与单地块规则一致：整组绕包围矩形中心旋转，再平移到目标组中心。
    # 使用双倍中心坐标，地块匹配保持整数精度；不缩放、不镜像。
    sx = min(row[0] for row in source)+max(row[0]+row[2] for row in source)
    sy = min(row[1] for row in source)+max(row[1]+row[3] for row in source)
    tx = min(row[0] for row in target)+max(row[0]+row[2] for row in target)
    ty = min(row[1] for row in target)+max(row[1]+row[3] for row in target)
    by_rectangle = {(2*x+w, 2*y+h, w, h): land for land, (x, y, w, h) in zip(lands, target)}
    mapped = []
    for x, y, w, h in source:
        dx, dy = 2*x+w-sx, 2*y+h-sy
        dx, dy = ((dx, dy), (dy, -dx), (-dx, -dy), (-dy, dx))[rotation]
        if rotation % 2:
            w, h = h, w
        land = by_rectangle.get((tx+dx, ty+dy, w, h))
        if land is None:
            raise PurchaseError('所选地块与方案旋转后的形状或尺寸不匹配。')
        mapped.append(land)
    return mapped


def restore_multi(housing, record, lands, rotation, packet, pid, *, ptype=0):
    from housing_villa_auction import world_state
    from housing_villa_scene import edit_observers, reserved_entity_ids, sent_updates, union_surface, visitable
    from housing_villa_schemes import HISTORY, pattern_type
    from native_purchase_store import FamilySavePending, PurchaseError, PurchaseStore, commit_family_saves
    from native_raid_team import MAX_OUTBOX
    from native_system_chat import build_system_chat
    from role_appearance_store import store_path

    store = housing.store
    world = world_state(store)
    saved_lands = [layout['land'] for layout in record['layouts']]
    owners = visitable(store)
    if (len(lands) != len(saved_lands) or any(land not in owners for land in lands)
            or pattern_type(lands) is None):
        raise PurchaseError('请选择可访问的完整共建地块形状。')
    if ptype == 0 and (set(owners[land] for land in lands) != set(record['owners'])
            or any(land in lands and owners[land] != owner
                   for land, owner in zip(saved_lands, record['owners']))):
        raise PurchaseError('方案地块的所有者或正式共建关系已变化，请重新保存方案。')
    mapped_lands = multi_land_mapping(saved_lands, lands, rotation)
    context = store.state.travel['instance']
    if (context is None or context['phase'] != 'active' or store.state.travel['pending']
            or (context['plane_id'], context['map_id']) != (catalog.PLANE, catalog.MAP)
            or context['id'] not in lands or owners[context['id']] != store.actor):
        raise PurchaseError('请进入本人别业后恢复共建方案。')
    home = context['id']
    heights = {}
    if housing.villa.ready is not None and housing.villa.ready[0] == home:
        heights.update(housing.villa.surfaces)
        if housing.villa.surface_z is not None:
            heights[home] = housing.villa.surface_z
    deltas = []
    for saved, target in zip(record['layouts'], mapped_lands):
        if saved['land'] == target:
            deltas.append(0.)
            continue
        source_height = record.get('surfaces', {}).get(str(saved['land']))
        if source_height is None:
            raise PurchaseError('该方案缺少来源地块的实测地表高度，请重新保存整组方案。')
        if target not in heights:
            raise PurchaseError('请等待目标共建地块地表高度加载完成后再应用方案。')
        deltas.append(heights[target]-source_height)
    sources, previous = [], []
    for land in mapped_lands:
        owner = owners[land]
        source = store if owner == store.actor else PurchaseStore(
            store_path(store.path.parent, owner), owner, store.policies,
            wall_clock=store.wall_clock, mono_clock=store.mono_clock)
        if source.persisted_sha256 is None:
            raise PurchaseError('共建地皮所有者存档缺失')
        layout = source.state.villa_furniture
        if layout and layout['land'] != land:
            raise PurchaseError('别业家具布局与方案土地不一致')
        sources.append(source)
        previous.append(layout)
    home_index = mapped_lands.index(home)
    version = previous[home_index].get('version', 0)
    terrain_state = None
    geometry = [record['layouts'], record['owners'], mapped_lands, deltas]
    current_scope = previous
    if 'public_terrain' in record:
        import housing_villa_scheme_terrain as public_terrain

        terrain_state = public_terrain.load(housing, record, lands, rotation)
        world, owners, terrain_sources, terrain_previous, public_mapped = terrain_state
        current_scope = [previous, [terrain_previous[land] for land in public_mapped]]
        geometry.extend([record['public_terrain'], public_mapped,
                         [heights.get(target) if int(key) != target and ('water' in saved or saved.get('entities')) else None
                          for (key, saved), target in zip(record['public_terrain'].items(), public_mapped)]])
    token = sha256(housing.nonce.encode()+packet+bytes.fromhex(layout_digest(geometry))).hexdigest()
    reply = response(APPLY_REPLY, struct.pack('>iiQ', 0, ptype, pid))
    if store.state.villa_schemes.get('applications', {}).get(token) == [home, version, layout_digest(current_scope)]:
        return [reply]
    role_drafts = {}
    if terrain_state is not None:
        from collections import defaultdict
        from housing_villa_shared_water import contributed

        old_materials, new_materials = defaultdict(list), defaultdict(list)
        for source, current, saved in zip(sources, previous, record['layouts']):
            role_drafts[source.actor] = source, deepcopy(source.state)
            old_materials[source.actor].append(current)
            new_materials[source.actor].append(saved)
        for (_, saved), target in zip(record['public_terrain'].items(), public_mapped):
            current = terrain_previous[target]
            for actor in set(current.get('contributors', {}).values()):
                if actor not in role_drafts:
                    source = store if actor == store.actor else PurchaseStore(
                        store_path(store.path.parent, actor), actor, store.policies,
                        wall_clock=store.wall_clock, mono_clock=store.mono_clock)
                    if source.persisted_sha256 is None:
                        raise PurchaseError('公摊家具材料提供者存档缺失')
                    role_drafts[actor] = source, deepcopy(source.state)
                old_materials[actor].append(contributed(current, actor))
            new_materials[store.actor].append(saved)
        for actor, (source, draft) in role_drafts.items():
            settle_inventory(source, draft, old_materials[actor], new_materials[actor])
    reserved = reserved_entity_ids(housing, mapped_lands)
    changes = []
    for source, current, saved, target, height_delta in zip(
            sources, previous, record['layouts'], mapped_lands, deltas):
        current_version = current.get('version', 0)
        if current_version == 2**31-1:
            raise PurchaseError('别业土地操作版本达到上限。')
        draft = role_drafts[source.actor][1] if terrain_state is not None else deepcopy(source.state)
        if terrain_state is None:
            settle_inventory(source, draft, current, saved)
        try:
            draft.villa_furniture = transformed_layout(
                source, draft, saved, target, rotation, current_version+1, height_delta, reserved=reserved)
        except OverflowError as error:
            raise PurchaseError('方案旋转后的家具坐标或朝向超出原协议范围。') from error
        changes.append((source, draft))
    if terrain_state is not None:
        changes = list(role_drafts.values())
    proposed_world = None
    public_changes = []
    before_by_land = dict(zip(mapped_lands, previous))
    if terrain_state is not None:
        proposed_world, changes, final_terrain, public_changes = public_terrain.prepare(
            housing, record, public_mapped, world, owners, terrain_sources, terrain_previous,
            changes, rotation, heights)
        before_by_land.update(terrain_previous)
        final_scope = [[final_terrain[land] for land in mapped_lands],
                       [final_terrain[land] for land in public_mapped]]
    else:
        final_scope = [draft.villa_furniture for _, draft in changes]
    notifications, response_updates = [], []
    queued_counts = Counter()
    packets_by_land = [(draft.villa_furniture['land'], layout_notifications(
        before_by_land[draft.villa_furniture['land']], draft.villa_furniture,
        union_surface=union_surface(housing.store), owner=source.actor)) for source, draft in changes
        if draft.villa_furniture != source.state.villa_furniture]
    packets_by_land.extend((target, public_terrain.notifications(target, before, after))
                           for target, before, after in public_changes)
    for target, updates in packets_by_land:
        observers = edit_observers(housing, target, set(owners.values()))
        for view in observers:
            if view.housing is not housing:
                queued_counts[id(view)] += len(updates)
                if len(view.edits)+queued_counts[id(view)] > MAX_OUTBOX:
                    raise PurchaseError('同地块成员的别业同步队列已满，请稍后再应用方案。')
        if target == home or any(view.housing is housing for view in observers):
            response_updates.extend(updates)
        notifications.append((updates, observers))
    actor_draft = next(draft for source, draft in changes if source.actor == store.actor)
    applications = actor_draft.villa_schemes.setdefault('applications', {})
    applications[token] = [home, version+1, layout_digest(final_scope)]
    while len(applications) > HISTORY:
        del applications[next(iter(applications))]
    actor_bag_changed = actor_draft.items != store.state.items
    notice = []
    try:
        commit_family_saves(store.path.parent, changes, villa_state=proposed_world)
    except FamilySavePending:
        notice = [build_system_chat('共建方案恢复已登记，存档恢复后将自动刷新。', server_time=int(store.wall_clock()))]
    pending = []
    for updates, observers in notifications:
        for view in observers:
            if view.housing is housing:
                pending.extend(view.edits)
                view.edits.clear()
            else:
                view.edits.extend(updates)
    bag_packets = []
    if actor_bag_changed:
        housing.mall._restore()
        bag_packets = housing.mall.snapshot_packets()
    return sent_updates(housing, [reply, *pending, *response_updates, *bag_packets,
                                 placement.warehouse_snapshot(store.state, store=store,
                                                              world=proposed_world if proposed_world is not None else world), *notice])


def handle(housing, packet):
    store = housing.store
    try:
        payload = body(APPLY, store.actor, packet)
        if len(payload) < 16:
            return []
        ptype, pid, count = struct.unpack_from('>iQi', payload)
        if ptype not in (0, 2):
            return None
        if not 1 <= count <= 11 or len(payload) < 25+count*8:
            return []
        lands = struct.unpack_from(f'>{count}Q', payload, 16)
        if len(set(lands)) != count:
            return []
        land = lands[0]
        access_start = 20+count*8
        access_size, = struct.unpack_from('>I', payload, 16+count*8)
        access_end = access_start+access_size
        if (not 1 <= access_size <= 64 or access_end+4 != len(payload)
                or payload[access_end-1] or b'\0' in payload[access_start:access_end-1]):
            return []
        rotation, = struct.unpack_from('>i', payload, access_end)
        if rotation not in range(4):
            return []
    except ValueError:
        return []

    from housing_villa_auction import SAVE_FAILED
    from housing_villa_scene import edit_observers, reserved_entity_ids, sent_updates, union_surface, visitable
    from housing_villa_schemes import HISTORY, SLOTS
    from native_purchase_store import PurchaseError, purchase_save_guard, transaction_lock
    from native_raid_team import MAX_OUTBOX
    from native_system_chat import build_system_chat

    def reply(error=0):
        return response(APPLY_REPLY, struct.pack('>iiQ', error, ptype, pid))

    def failure(message, error=SAVE_FAILED):
        return [reply(error), build_system_chat(message, server_time=int(store.wall_clock()))]

    with transaction_lock(store), purchase_save_guard:
        try:
            store.assert_current_save()
            if ptype == 2:
                from housing_villa_blueprints import entry

                record = entry(store.state, pid, payload[access_start:access_end-1])['record']
            else:
                slots = store.state.villa_schemes.get('slots', {})
                if not 1 <= pid <= SLOTS or str(pid-1) not in slots:
                    return failure('该别业方案尚未保存。')
                record = slots[str(pid-1)]
            if 'layouts' in record:
                return restore_multi(housing, record, lands, rotation, packet, pid, ptype=ptype)
            if count != 1:
                return failure('单地块方案只能选择一块目标土地。')
            owners = visitable(store)
            context = store.state.travel['instance']
            if (owners.get(land) != store.actor or context is None
                    or context['phase'] != 'active' or store.state.travel['pending']
                    or (context['plane_id'], context['map_id'], context['id']) !=
                       (catalog.PLANE, catalog.MAP, land)):
                return failure('请进入本人别业后应用方案。', placement.NOT_LOADED)
            saved = record['layout']
            height_delta = 0.
            if saved['land'] != land:
                if 'surface_z' not in record:
                    return failure('该方案缺少原地块实测地表高度，请在原地块重新保存方案。')
                if (housing.villa.ready is None or housing.villa.ready[0] != land
                        or housing.villa.surface_z is None):
                    return failure('请等待当前别业地表高度加载完成后再应用方案。', placement.NOT_LOADED)
                height_delta = housing.villa.surface_z-record['surface_z']
            previous = store.state.villa_furniture
            if previous and previous['land'] != land:
                raise PurchaseError('别业家具布局与当前土地不一致')
            version = previous['version'] if previous else 0
            geometry = [saved, record.get('surface_z'), height_delta]
            token = sha256(housing.nonce.encode()+packet+bytes.fromhex(layout_digest(geometry))).hexdigest()
            if store.state.villa_schemes.get('applications', {}).get(token) == [land, version, layout_digest(previous)]:
                return [reply()]
            if version == 2**31-1:
                return failure('别业土地操作版本达到上限。')
            draft = deepcopy(store.state)
            settle_inventory(store, draft, previous, saved)
            try:
                draft.villa_furniture = transformed_layout(store, draft, saved, land, rotation, version+1, height_delta,
                                                          reserved=reserved_entity_ids(housing, (land,)))
            except OverflowError as error:
                raise PurchaseError('方案旋转后的家具坐标或朝向超出原协议范围。') from error
            applications = draft.villa_schemes.setdefault('applications', {})
            applications[token] = [land, version+1, layout_digest(draft.villa_furniture)]
            while len(applications) > HISTORY:
                del applications[next(iter(applications))]
            notifications = layout_notifications(previous, draft.villa_furniture,
                                                 union_surface=union_surface(store), owner=store.actor)
            observers = edit_observers(housing, land, set(owners.values()))
            if any(view.housing is not housing and len(view.edits)+len(notifications) > MAX_OUTBOX
                   for view in observers):
                raise PurchaseError('同地块成员的别业同步队列已满，请稍后再应用方案。')
            bag_changed = draft.items != store.state.items
            store._commit(draft)
        except (PurchaseError, OSError) as error:
            return failure(str(error))
        pending = []
        for view in observers:
            if view.housing is housing:
                pending.extend(view.edits)
                view.edits.clear()
            else:
                view.edits.extend(notifications)
        bag_packets = []
        if bag_changed:
            housing.mall._restore()
            bag_packets = housing.mall.snapshot_packets()
        return sent_updates(housing, [reply(), *pending, *notifications, *bag_packets,
                                     placement.warehouse_snapshot(store.state, store=store)])
