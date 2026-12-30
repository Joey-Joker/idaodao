"""别业旅行与加载后地形采样；场景高度只取当前客户端的地形结果。"""

from collections import Counter
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import struct
from weakref import WeakSet

import housing_villa_auction as auction
import housing_villa_catalog as catalog
import housing_villa_protocol as wire
import housing_villa_grass as grass_wire
import housing_villa_ground as ground_wire
import housing_villa_voxels as voxel_state
import housing_villa_voxel_protocol as voxel_wire
from housing_placement_protocol import (CREATE_ROW, MOVE_ROW, ENTITY_ADD, ENTITY_MOVE, ENTITY_REMOVE,
                                       VILLA_ENTER, VILLA_ENTER_BODY, create_entity, entity_update, villa_land_error)
from native_purchase_store import PurchaseError, purchase_save_guard, transaction_lock
from native_system_chat import build_system_chat


_views = WeakSet()  # 仅保存在线场景订阅；布局仍以角色存档为准。


def sent_updates(housing, packets):
    with purchase_save_guard:
        for view in _views:
            if view.housing is housing:
                view.remember(packets)
    return packets


def edit_observers(housing, land, actors):
    # 调用方持有purchase_save_guard；发送仍由各场景所属连接的poll完成。
    result = []
    owner = area_access(housing.store).get(land)
    for view in _views:
        store = view.housing.store
        context = store.state.travel['instance']
        if (store.path.parent == housing.store.path.parent and store.actor in actors
                and view.ready is not None and land in view.surfaces
                and view.owners.get(land) == owner
                and context is not None and context['id'] == view.ready[0] and context['phase'] == 'active'
                and (context['plane_id'], context['map_id']) == (catalog.PLANE, catalog.MAP)
                and not store.state.travel['pending']):
            result.append(view)
    return result


def visitable(store):
    from housing_villa_union_state import membership

    state = auction.world_state(store)
    if state is None:
        return {}
    group = membership(state, store.actor, formal=True)
    actors = group['members'] if group else (store.actor,)
    return {int(key): entry[0] for key, entry in state['lots'].items() if entry[4] and entry[0] in actors}


def union_surface(store):
    from housing_villa_union_state import membership

    group = membership(auction.world_state(store), store.actor, formal=True)
    return group is not None and len(group['members']) > 1


def area_access(store):
    from housing_villa_shared_water import eligible

    owners = visitable(store)
    owners.update((land, 0) for land in eligible(auction.world_state(store), store.actor))
    return owners


def reserved_entity_ids(housing, targets):
    from housing_villa_placement import entities, floor_rid
    from housing_villa_water_state import load

    # 已发送实体和最新存档都须保留，待发更新中的新编号也不能提前复用。
    owners = area_access(housing.store)
    views = [view for view in _views if view.housing is housing]
    for land in targets:
        views.extend(edit_observers(housing, land, set(owners.values())))
    if not views:
        return set()
    lands, reserved = {}, set()
    for view in views:
        reserved.update(view.entities)
        lands.update((land, owners[land]) for land in view.surfaces
                     if land in owners and view.owners[land] == owners[land])
    _, layouts = load(housing.store, auction.world_state(housing.store), lands)
    for land, layout in layouts.items():
        reserved.update(entities(layout))
        reserved.add(floor_rid(land))
        reserved.update(row[1] for row in layout.get('water', {}).get('borders', ()))
    return reserved


def repair_scene_entity_ids(housing, sources, *, shared_surface, reserved=()):
    from housing_placement_protocol import pack_create_entity
    import housing_villa_placement as placement
    from housing_villa_scheme_apply import layout_notifications
    from native_purchase_store import FamilySavePending, commit_family_saves
    from native_raid_team import MAX_OUTBOX

    rows_by_land = {land: placement.entities(source.state.villa_furniture)
                    for land, source in sources.items()}
    reserved = set(reserved)
    reserved.update(row[1] for source in sources.values()
                    for row in source.state.villa_furniture.get('water', {}).get('borders', ()))
    counts = Counter(rid for rows in rows_by_land.values() for rid in rows)
    counts.update(reserved)
    conflicts = {rid for rid, count in counts.items() if count > 1}
    if not conflicts:
        return []
    used = set(counts)
    for source in sources.values():
        used.update(source.inventory_guids(source.state))
    actors = set(visitable(housing.store).values())
    changes, notifications = [], []
    queued_counts = Counter()
    for land, source in sources.items():
        rows = rows_by_land[land]
        if not rows.keys() & conflicts:
            continue
        current = source.state.villa_furniture
        if current['version'] == 2**31-1:
            raise PurchaseError('别业土地版本已达上限，无法修复重复家具编号。')
        draft = deepcopy(source.state)
        identities = {}
        for rid in rows:
            if rid in conflicts:
                identities[rid] = placement.allocate_entity_guid(source, draft, land, used)
                used.add(identities[rid])
        layout = draft.villa_furniture
        layout['entities'] = [pack_create_entity(replace(row, rid=identities.get(row.rid, row.rid),
            parent=identities.get(row.parent, row.parent))).hex() for row in rows.values()]
        for field in ('bag_sources', 'warehouse_sources'):
            if field in layout:
                layout[field] = {str(identities.get(int(rid), int(rid))): value
                                 for rid, value in layout[field].items()}
        if 'merged' in layout:
            layout['merged'] = [[identities.get(row[0], row[0]), *row[1:]] for row in layout['merged']]
        if 'statuses' in layout:
            layout['statuses'] = [[identities.get(row[0], row[0]), *row[1:]] for row in layout['statuses']]
        layout['version'] += 1
        # 原映射回执已引用旧RID；增版后旧请求只能重新同步，不能再次扣料。
        layout['receipts'] = {}
        changes.append((source, draft))
        visible_previous = dict(current, entities=[pack_create_entity(row).hex() for row in rows.values()
                                                  if row.rid not in reserved])
        updates = layout_notifications(visible_previous, layout, union_surface=shared_surface, owner=source.actor)
        observers = [view for view in edit_observers(housing, land, actors) if view.housing is not housing]
        for view in observers:
            queued_counts[id(view)] += len(updates)
            if len(view.edits)+queued_counts[id(view)] > MAX_OUTBOX:
                raise PurchaseError('共建成员的别业同步队列已满，请稍后重新进入别业修复家具编号。')
        notifications.append((updates, observers))
    notice = []
    try:
        commit_family_saves(housing.store.path.parent, changes)
    except FamilySavePending:
        notice = [build_system_chat('共建家具编号修复已登记，存档恢复后将自动刷新。',
                                   server_time=int(housing.store.wall_clock()))]
    for updates, observers in notifications:
        for view in observers:
            view.edits.extend(updates)
    return notice


class VillaScene:
    def __init__(self, housing):
        self.housing = housing
        self.pending = None
        self.ready = None
        self.surface_z = None
        self.surfaces = {}
        self.owners = {}
        self.access = {}
        self.edit_access_sent = False
        self.entities = {}
        self.water = {}
        self.voxels = {}
        self.water_topology_pending = False
        self.grass = set()
        self.ground = set()
        self.edits = []

    def remember(self, packets):
        # 只记已交付本连接的实体；排队但尚未发送的创建不能作为可见实体清理。
        versions = {}
        for packet in packets:
            if int.from_bytes(packet[4:8], 'big') == wire.VERSION_SYNC:
                count, = struct.unpack_from('>i', packet, 12)
                for index in range(count):
                    land, version = struct.unpack_from('>Qi', packet, 16+index*12)
                    versions[land] = version
        for packet in packets:
            mid = int.from_bytes(packet[4:8], 'big')
            if mid == wire.EDIT_ACCESS:
                self.edit_access_sent = bool(struct.unpack_from('>i', packet, 12)[0])
                continue
            if mid == voxel_wire.SYNC:
                cubes, _ = voxel_wire.decode_sync(packet[12:])
                for land, x, y, z, operation, _ in cubes:
                    if operation == 2:
                        self.voxels.setdefault(land, set()).add((x, y, z))
                    elif operation == 0 and land in self.voxels:
                        self.voxels[land].discard((x, y, z))
                        if not self.voxels[land]:
                            del self.voxels[land]
                continue
            if mid == ground_wire.SYNC:
                land, visible = ground_wire.visible(packet)
                if visible:
                    self.ground.add(land)
                else:
                    self.ground.discard(land)
                continue
            if mid == grass_wire.SYNC:
                land, visible = grass_wire.visible(packet)
                if visible:
                    self.grass.add(land)
                else:
                    self.grass.discard(land)
                continue
            if mid == wire.BUILDING_SYNC:
                self.water_topology_pending = True
                land, owner, version, map_id, slot, dig_size = struct.unpack_from('>QQiiii', packet, 12)
                self.voxels.pop(land, None)
                bitmap_size, = struct.unpack_from('>i', packet, 44+dig_size)
                if any(packet[48+dig_size:48+dig_size+bitmap_size]):
                    self.water[land] = owner, version, slot, self.surfaces[land]
                else:
                    self.water.pop(land, None)
                continue
            if mid == wire.BUILDING_DIG_SYNC:
                self.water_topology_pending = True
                land, dirty, dig_size = struct.unpack_from('>Qii', packet, 12)
                self.voxels.pop(land, None)
                bitmap_size, = struct.unpack_from('>i', packet, 28+dig_size)
                if any(packet[32+dig_size:32+dig_size+bitmap_size]):
                    slot = int(catalog.lands()[catalog.local_areas()[land][2]]['iSlotID'])
                    self.water[land] = self.owners[land], versions[land], slot, self.surfaces[land]
                else:
                    self.water.pop(land, None)
                continue
            if mid not in (ENTITY_ADD, ENTITY_MOVE, ENTITY_REMOVE):
                continue
            count, = struct.unpack_from('>i', packet, 12)
            for index in range(count):
                if mid == ENTITY_ADD:
                    row = create_entity(CREATE_ROW.unpack_from(packet, 16+index*CREATE_ROW.size))
                    self.entities[row.rid] = row
                elif mid == ENTITY_MOVE:
                    row = MOVE_ROW.unpack_from(packet, 16+index*MOVE_ROW.size)
                    if row[0] in self.entities:
                        self.entities[row[0]] = replace(self.entities[row[0]],
                            position=row[1:4], rotation=row[4:8], parent=row[8],
                            mask=row[9], scale=row[10], attach_index=row[11],
                            mirror=row[12], color=row[13])
                else:
                    rid, = struct.unpack_from('>Q', packet, 16+index*8)
                    self.entities.pop(rid, None)

    def clear_visible(self):
        from housing_sumeru_placement import _parent_first

        if not self.entities and not self.water and not self.voxels and not self.grass and not self.ground and not self.edit_access_sent:
            return []
        ordered = _parent_first(self.entities, self.entities.values())
        removed = [row.rid for row in reversed(ordered)]
        packets = [wire.building(land, owner, version, slot, height)
                   for land, (owner, version, slot, height) in sorted(self.water.items())]
        for land, cells in sorted(self.voxels.items()):
            if land not in self.water:
                packets.extend(voxel_state.notifications(land, cells))
        packets.extend(grass_wire.snapshot(land) for land in sorted(self.grass))
        packets.extend(ground_wire.snapshot(land) for land in sorted(self.ground))
        packets.extend(entity_update(ENTITY_REMOVE, removed[index:index+1000])
                       for index in range(0, len(removed), 1000))
        grand, sub, _ = catalog.local_lands()[self.ready[0]]
        return [*packets, wire.scene(0, grand, sub, []), wire.edit_access()]

    def enter(self, packet, travel):
        store = self.housing.store
        try:
            payload = wire.body(VILLA_ENTER, store.actor, packet)
            if len(payload) != VILLA_ENTER_BODY.size:
                return []
            land, uin = VILLA_ENTER_BODY.unpack(payload)
        except ValueError:
            return []
        with transaction_lock(store):
            if land not in visitable(store):
                return [villa_land_error(VILLA_ENTER, store.actor, auction.LAND_NOT_FOUND)]
            token = sha256(self.housing.nonce.encode()+packet).hexdigest()
            progress = store.state.travel
            if progress['history'].get(token) == 'complete' or (progress['pending'] and progress['pending']['token'] == token):
                return []
            if progress['instance'] or progress['pending'] or store.state.powers[0][0] <= 0:
                return [villa_land_error(VILLA_ENTER, store.actor, -1)]
            if travel.terrain is None:
                return [villa_land_error(VILLA_ENTER, store.actor, -1),
                        build_system_chat('别业地形查询尚未连接，请重新启动本地游戏。', server_time=int(store.wall_clock()))]
            from native_travel_catalog import tables, transfer_location

            attributes = catalog.lands()[catalog.local_lands()[land][2]]
            target = transfer_location(tables()[1][int(attributes['iTransferId'])])
            context = dict(id=land, plane_id=catalog.PLANE, map_id=catalog.MAP, origin=travel.current_location(),
                location=target, created=int(store.wall_clock()), phase='loading', session=self.housing.nonce,
                hp={}, dead=[], casts=[])
            try:
                store.assert_current_save()
                packets = travel.change_instance(target, context, token, (villa_land_error(VILLA_ENTER, store.actor, 0),))
            except (PurchaseError, OSError) as error:
                self.housing.emit('villa_entry_failed', actor=store.actor, land=land, reason=str(error))
                return [villa_land_error(VILLA_ENTER, store.actor, -1),
                        build_system_chat(str(error), server_time=int(store.wall_clock()))]
            return [*self.loaded(None), *packets]

    def loaded(self, map_id):
        with purchase_save_guard:
            packets = [wire.edit_access()] if self.edit_access_sent else []
            self.edit_access_sent = False
            self.pending = self.ready = None
            self.surface_z = None
            self.surfaces.clear()
            self.owners.clear()
            self.access.clear()
            self.entities.clear()
            self.water.clear()
            self.voxels.clear()
            self.water_topology_pending = False
            self.grass.clear()
            self.ground.clear()
            self.edits.clear()
            _views.discard(self)
        return packets

    def building_query(self, packet):
        store = self.housing.store
        try:
            wire.decode_building_query(store.actor, packet)
        except ValueError:
            return []
        with transaction_lock(store), purchase_save_guard:
            context = store.state.travel['instance']
            if (context is None or context['phase'] != 'active' or store.state.travel['pending']
                    or (context['plane_id'], context['map_id']) != (catalog.PLANE, catalog.MAP)
                    or self.ready is None or self.ready[0] != context['id']
                    or context['id'] not in self.surfaces):
                return []
            try:
                from native_purchase_store import PurchaseStore
                from role_appearance_store import store_path

                store.assert_current_save()
                owners = area_access(store)
                address = catalog.local_lands()[context['id']][:2]
                access = {land: owner for land, owner in owners.items()
                           if catalog.local_areas()[land][:2] == address}
                if (context['id'] not in access or access != self.access
                        or any(owners.get(land) != self.owners[land] for land in self.surfaces)):
                    return []
                packets = []
                world = auction.world_state(store)
                from housing_villa_water_state import refresh
                notices = refresh(self.housing, world, owners, {})
                from housing_villa_shared_water import eligible, layout as shared_layout
                holders = eligible(world, store.actor)
                for land in sorted(self.surfaces, key=lambda rid: (rid != context['id'], rid)):
                    owner = owners[land]
                    if owner == 0:
                        layout = shared_layout(world, land, holders[land])
                    else:
                        source = store if owner == store.actor else PurchaseStore(
                            store_path(store.path.parent, owner), owner, store.policies,
                            wall_clock=store.wall_clock, mono_clock=store.mono_clock)
                        if source.persisted_sha256 is None:
                            raise PurchaseError('共建地皮所有者存档缺失')
                        layout = source.state.villa_furniture
                        if layout and layout['land'] != land:
                            raise PurchaseError('别业家具布局与土地权属不一致')
                    attributes = catalog.lands()[catalog.local_areas()[land][2]]
                    packets.append(wire.building(land, owner, layout.get('version', 0),
                        int(attributes['iSlotID']), self.surfaces[land], water=layout.get('water')))
                    packets.extend(voxel_state.notifications(land, desired=layout.get('voxels', ()), reset=True))
                    if layout.get('grass') or land in self.grass:
                        packets.append(grass_wire.snapshot(land, layout.get('grass')))
                    if layout.get('ground') or land in self.ground:
                        packets.append(ground_wire.snapshot(land, layout.get('ground')))
            except (PurchaseError, OSError) as error:
                return [build_system_chat(str(error), server_time=int(store.wall_clock()))]
            pending, self.edits = self.edits, []
            self.remember(pending)
            if pending:
                from housing_villa_placement import warehouse_snapshot

                packets.append(warehouse_snapshot(store.state, store=store, world=world))
            packets.extend(notices)
            self.remember(packets)
            self.water_topology_pending = False
            return [*pending, *packets]

    def poll(self, travel):
        store = self.housing.store
        context = store.state.travel['instance']
        if (context is None or (context['plane_id'], context['map_id']) != (catalog.PLANE, catalog.MAP)
                or context['phase'] != 'active' or store.state.travel['pending'] or not travel.scene):
            return self.loaded(None)
        scope = (context['id'], travel.scene)
        if self.ready is not None and self.ready != scope:
            packets = self.loaded(None)
            if packets:
                return packets
        if self.ready == scope:
            with transaction_lock(store), purchase_save_guard:
                owners = area_access(store)
                address = catalog.local_lands()[scope[0]][:2]
                access = {land: owner for land, owner in owners.items()
                           if catalog.local_areas()[land][:2] == address}
                if (scope[0] not in owners
                        or access != self.access):
                    packets = self.clear_visible()
                    self.loaded(None)
                    return packets
                if self.water_topology_pending and not self.edits:
                    try:
                        from housing_villa_water_state import refresh
                        packets = refresh(self.housing, auction.world_state(store), owners, {}, deliver=True)
                    except (PurchaseError, OSError) as error:
                        return [build_system_chat(str(error), server_time=int(store.wall_clock()))]
                    self.remember(packets)
                    self.water_topology_pending = False
                    if packets:
                        return packets
                if not self.edits:
                    return []
                packets, self.edits = self.edits, []
                self.remember(packets)
                from housing_villa_placement import warehouse_snapshot

                return [*packets, warehouse_snapshot(store.state, store=store)]
        if scope[0] not in visitable(store):
            self.loaded(None)
            return []
        if self.pending is not None:
            pending_scope, request, lands = self.pending
            if pending_scope != scope:
                self.pending = None
                return []
            result = travel.terrain.take(request)
            if result is None:
                return []
            self.pending = None
            self.ready = scope
            heights = {int(row['key']): row['physical_z'] for row in result.get('points', ()) if row['ok']}
            if context['id'] not in heights:
                self.housing.emit('villa_terrain_unresolved', actor=store.actor, land=context['id'], scene=travel.scene)
                return [build_system_chat('别业地表高度未能读取，请重新进入别业。', server_time=int(store.wall_clock()))]
            grand, sub, _ = catalog.local_lands()[context['id']]
            try:
                with transaction_lock(store), purchase_save_guard:
                    owners = area_access(store)
                    owner = owners.get(context['id'])
                    if owner is None:
                        return []
                    lands = {rid: row for rid, row in lands.items()
                             if rid in heights and owners.get(rid) == row[1]}
                    if context['id'] not in lands:
                        self.loaded(None)
                        return []
                    sources = {}
                    for rid, (_, land_owner) in lands.items():
                        if land_owner == 0:
                            continue
                        if land_owner == store.actor:
                            owner_store = store
                        else:
                            from native_purchase_store import PurchaseStore
                            from role_appearance_store import store_path

                            owner_store = PurchaseStore(store_path(store.path.parent, land_owner), land_owner,
                                store.policies, wall_clock=store.wall_clock, mono_clock=store.mono_clock)
                            if owner_store.persisted_sha256 is None:
                                raise PurchaseError('共建地皮所有者存档缺失')
                        land_layout = owner_store.state.villa_furniture
                        if land_layout and land_layout['land'] != rid:
                            raise PurchaseError('别业家具布局与土地权属不一致')
                        sources[rid] = owner_store
                    shared_surface = union_surface(store)
                    world = auction.world_state(store)
                    from housing_villa_shared_water import eligible, layout as shared_layout
                    from housing_villa_placement import entities, floor_rid
                    holders = eligible(world, store.actor)
                    public_layouts = {rid: shared_layout(world, rid, holders[rid]) for rid in lands if owners[rid] == 0}
                    reserved = {floor_rid(rid) for rid in lands}
                    for layout in public_layouts.values():
                        reserved.update(entities(layout))
                        reserved.update(row[1] for row in layout.get('water', {}).get('borders', ()))
                    notices = repair_scene_entity_ids(self.housing, sources, shared_surface=shared_surface, reserved=reserved)
                    from housing_villa_water_state import refresh
                    notices.extend(refresh(self.housing, world, owners, sources))
                    layouts = {rid: source.state.villa_furniture for rid, source in sources.items()}
                    layouts.update((rid, shared_layout(world, rid, holders[rid]))
                                   for rid in lands if owners[rid] == 0)
                    self.edits.clear()
                    self.surface_z = heights[context['id']]
                    self.surfaces = {rid: height for rid, height in heights.items()
                                     if rid in lands and owners.get(rid) == lands[rid][1]}
                    self.owners = {rid: land_owner for rid, (_, land_owner) in lands.items()}
                    self.access = {rid: land_owner for rid, land_owner in self.access.items()
                                   if owners.get(rid) == land_owner}
                    _views.add(self)
            except (PurchaseError, OSError) as error:
                self.housing.emit('villa_scene_failed', actor=store.actor, land=context['id'], reason=str(error))
                return [build_system_chat(str(error), server_time=int(store.wall_clock()))]
            scene_rows = [(rid, int(attributes['iSlotID']), land_owner, heights[rid])
                          for rid, (attributes, land_owner) in lands.items() if rid in heights]
            scene_rows.sort(key=lambda row: row[0] != context['id'])
            packets = [wire.scene(0, grand, sub, scene_rows)]
            from housing_villa_placement import scene_snapshot, warehouse_snapshot
            for rid, slot, land_owner, height in scene_rows:
                land_layout = layouts[rid]
                version = land_layout['version'] if land_layout else 0
                packets.append(wire.building(rid, land_owner, version,
                    slot, height, water=land_layout.get('water')))
                packets.extend(voxel_state.notifications(rid, desired=land_layout.get('voxels', ()), reset=True))
                if land_layout.get('grass'):
                    packets.append(grass_wire.snapshot(rid, land_layout['grass']))
                if land_layout.get('ground'):
                    packets.append(ground_wire.snapshot(rid, land_layout['ground']))
                packets.extend(scene_snapshot(land_layout, height, land=rid,
                                              union_surface=shared_surface))
            packets.append(warehouse_snapshot(store.state, store=store, world=world))
            permissions = []
            for rid, slot, land_owner, height in scene_rows:
                attributes = lands[rid][0]
                permissions.append((rid, land_owner, grand, sub, 0, int(attributes['iDistrictID']),
                                    int(attributes['szLandName']) if land_owner else 0, catalog.local_areas()[rid][2]))
            packets.append(wire.edit_access(permissions))
            packets.extend(notices)
            current_layout = layouts[context['id']]
            current_version = current_layout['version'] if current_layout else 0
            self.housing.emit('villa_scene_synced', actor=store.actor, land=context['id'],
                              owner=owner, version=current_version, lands=len(scene_rows),
                              surface_z=heights[context['id']])
            self.remember(packets)
            return packets
        sample = travel.terrain.player_sample(travel.scene, store.actor, catalog.MAP)
        if sample is None:
            return []
        grand, sub, _ = catalog.local_lands()[context['id']]
        lands = {rid: (catalog.lands()[catalog.local_areas()[rid][2]], owner)
                 for rid, owner in area_access(store).items()
                 if catalog.local_areas()[rid][:2] == (grand, sub)}
        self.access = {rid: owner for rid, (_, owner) in lands.items()}
        points = [dict(key=str(rid), x=int(attributes['iPosX'])+int(attributes['iLengthX'])//2,
                       y=int(attributes['iPosY'])+int(attributes['iLengthY'])//2, layer=0)
                  for rid, (attributes, _) in lands.items()]
        request = travel.terrain.request(travel.scene, store.actor, catalog.MAP, points, sample['position'][2])
        if request is None:
            self.ready = scope
            self.housing.emit('villa_terrain_unavailable', actor=store.actor, land=context['id'])
            return [build_system_chat('别业地形查询尚未连接，请重新启动本地游戏。', server_time=int(store.wall_clock()))]
        self.pending = scope, request, lands
        return []
