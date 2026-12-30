"""别业水体编辑：最终邻格与私地/公摊共用同一原子保存事务。"""
from hashlib import sha256

import housing_villa_auction as auction
import housing_villa_catalog as catalog
import housing_villa_dig_protocol as wire
import housing_villa_water as water
import housing_villa_water_state as state


def _resync_dirty(housing, repair_land=0):
    from housing_villa_placement import warehouse_snapshot
    from housing_villa_protocol import building_dig_sync, version_sync
    from housing_villa_scene import area_access, sent_updates
    from housing_villa_voxels import notifications
    from native_purchase_store import PurchaseError, purchase_save_guard, transaction_lock
    from native_system_chat import build_system_chat

    store, view = housing.store, housing.villa
    failure = wire.reply((wire.LandResult(0, 0, repair_land),), error=-1)
    with transaction_lock(store), purchase_save_guard:
        context = store.state.travel['instance']
        if (context is None or context['phase'] != 'active' or store.state.travel['pending']
                or (context['plane_id'], context['map_id']) != (catalog.PLANE, catalog.MAP)
                or view.ready is None or view.ready[0] != context['id']
                or context['id'] not in view.surfaces):
            return [failure]
        try:
            store.assert_current_save()
            world = auction.world_state(store)
            owners = area_access(store)
            address = catalog.local_lands()[context['id']][:2]
            access = {land: owner for land, owner in owners.items()
                      if catalog.local_areas()[land][:2] == address}
            if (context['id'] not in owners or store.actor not in owners.values()
                    or access != view.access
                    or repair_land and repair_land not in view.surfaces
                    or any(land not in owners or view.owners.get(land) != owners[land]
                           for land in view.surfaces)):
                return [failure]
            # 修边只重建权威水格的派生包边，不应用客户端几何或旧版本。
            sources, layouts = state.load(store, world, access)
            _, notice = state.update(housing, world, access, sources, layouts)
            _, layouts = state.load(store, world, access)
        except (PurchaseError, OSError) as error:
            return [failure, build_system_chat(str(error), server_time=int(store.wall_clock()))]
        packets = []
        for land in sorted(view.surfaces):
            layout = layouts[land]
            packets.extend((building_dig_sync(land, water=layout.get('water')),
                            *notifications(land, desired=layout.get('voxels', ()), reset=True),
                            version_sync(land, layout.get('version', 0))))
        pending, view.edits = view.edits, []
        warehouse = [warehouse_snapshot(store.state, store=store, world=world)] if pending else []
        completed = (wire.reply((wire.LandResult(0, layouts[repair_land].get('version', 0), repair_land),))
                     if repair_land else failure)
        return sent_updates(housing, [completed, *pending, *packets, *warehouse, *notice])


def handle(housing, packet):
    from housing_villa_placement import warehouse_snapshot
    from housing_villa_scene import area_access, sent_updates
    from native_purchase_store import PurchaseError, purchase_save_guard, transaction_lock
    from native_system_chat import build_system_chat

    store, view = housing.store, housing.villa
    try:
        commands = wire.decode(store.actor, packet)
    except ValueError:
        return []
    versions = {}
    def reject():
        return [wire.reply(tuple(wire.LandResult(row.operation, versions.get(row.land, row.version), row.land)
            for row in commands), error=-1)]
    if not commands or len({row.land for row in commands}) != len(commands):
        return reject()
    if any(row.fix_dirty for row in commands):
        if (len(commands) == 1 and commands[0].fix_dirty == 1
                and commands[0].operation == 0
                and commands[0].cube_type == 0 and not commands[0].cubes
                and not commands[0].pools):
            row = commands[0]
            if row.land == 0 and row.version == 0:
                return _resync_dirty(housing)
            if row.land and row.version >= 0 and not row.borders:
                return _resync_dirty(housing, row.land)
        return reject()
    if any(row.pools or row.cube_type not in (0, 1, 2) for row in commands):
        return reject()
    token = sha256(housing.nonce.encode()+packet).hexdigest()
    with transaction_lock(store), purchase_save_guard:
        context = store.state.travel['instance']
        if (context is None or context['phase'] != 'active' or store.state.travel['pending']
                or (context['plane_id'], context['map_id']) != (catalog.PLANE, catalog.MAP)
                or view.ready is None or view.ready[0] != context['id']
                or context['id'] not in view.surfaces):
            return reject()
        try:
            store.assert_current_save()
            world = auction.world_state(store)
            owners = area_access(store)
            address = catalog.local_lands()[context['id']][:2]
            access = {land: owner for land, owner in owners.items() if catalog.local_areas()[land][:2] == address}
            if (context['id'] not in owners or store.actor not in owners.values()
                    or access != view.access
                    or any(row.land not in view.surfaces or row.land not in owners
                           or view.owners.get(row.land) != owners[row.land] for row in commands)):
                return reject()
            sources, layouts = state.load(store, world, owners)
            versions.update((row.land, layouts[row.land].get('version', 0)) for row in commands)
            receipts = [layouts[row.land].get('receipts', {}).get(token) for row in commands]
            if all(receipt is not None for receipt in receipts):
                if len(set(receipts)) != 1:
                    raise PurchaseError('别业水体跨地块回执不一致')
                return [bytes.fromhex(receipts[0])]
            if any(receipt is not None for receipt in receipts):
                raise PurchaseError('别业水体跨地块回执不完整')
            if any(row.version != versions[row.land] or row.version == 2**31-1 for row in commands):
                return reject()
            if any(row.cube_type == 1 and any(style not in water.WATER_TEMPLATES
                    or style == 2 and 1063 not in store.state.furniture for _, _, _, style in row.cubes)
                    for row in commands):
                return reject()
            try:
                packets, notice = state.update(housing, world, owners, sources, layouts, commands, token=token)
            except ValueError:
                return reject()
        except (PurchaseError, OSError) as error:
            return [*reject(), build_system_chat(str(error), server_time=int(store.wall_clock()))]
        pending, view.edits = view.edits, []
        warehouse_packets = [warehouse_snapshot(store.state, store=store, world=world)] if pending else []
        return sent_updates(housing, [packets[0], *pending, *packets[1:], *warehouse_packets, *notice])
