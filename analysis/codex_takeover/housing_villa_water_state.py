"""私地与公摊的同一水体事务：最终邻格、世界账本和角色档共同提交。"""
from collections import Counter
from copy import deepcopy

import housing_villa_catalog as catalog
import housing_villa_dig_protocol as wire
import housing_villa_shared_water as shared
import housing_villa_water as water
import housing_villa_voxels as voxels


def load(store, world, owners, *, sources=None):
    from native_purchase_store import PurchaseError, PurchaseStore
    from role_appearance_store import store_path

    sources = {} if sources is None else dict(sources)
    holders = shared.eligible(world, store.actor)
    layouts = {}
    for land, actor in owners.items():
        if actor == 0:
            layouts[land] = shared.layout(world, land, holders[land])
            continue
        source = sources.get(land)
        if source is None:
            source = store if actor == store.actor else PurchaseStore(
                store_path(store.path.parent, actor), actor, store.policies,
                wall_clock=store.wall_clock, mono_clock=store.mono_clock)
        if source.persisted_sha256 is None:
            raise PurchaseError('别业地形所有者存档缺失')
        current = source.state.villa_furniture
        if current and current['land'] != land:
            raise PurchaseError('别业地形布局与土地权属不一致')
        sources[land], layouts[land] = source, current
    return sources, layouts


def update(housing, world, owners, sources, layouts, commands=(), *, token=None):
    from housing_villa_placement import EDIT_HISTORY, allocate_entity_guid, entities
    from housing_villa_protocol import building_dig_sync, version_sync
    from housing_villa_scene import edit_observers
    from native_purchase_store import FamilySavePending, PurchaseError, commit_family_saves
    from native_raid_team import MAX_OUTBOX
    from native_system_chat import build_system_chat

    store = housing.store
    by_land = {row.land: row for row in commands}
    cells = {land: {(x, y): style for x, y, style in layout.get('water', {}).get('cells', ())}
             for land, layout in layouts.items()}
    for command in commands:
        cells[command.land] = water.cells_after(layouts[command.land].get('water', {}), command, command.land)
    used = set(layouts)
    for land, layout in layouts.items():
        used.update(row[1] for row in layout.get('water', {}).get('borders', ()))
        used.update(entities(layout))
        if owners[land]:
            source = sources[land]
            used.update(source.inventory_guids(source.state))
            used.update(entities(layout))
            used.add(0x7F00000000000000 | (land & 0x00FFFFFFFFFFFFFF))
    proposed_world = deepcopy(world)
    drafts, changed_layouts, results, notifications, updates = {}, {}, {}, [], []
    queued_counts = Counter()
    world_changed = False
    ordered = [*by_land, *(land for land in sorted(layouts) if land not in by_land)]
    for land in ordered:
        previous = layouts[land]
        command = by_land.get(land)
        if command is None and not previous.get('water'):
            continue
        candidate = deepcopy(previous) if previous else dict(land=land, version=0, entities=[], receipts={})
        source = sources.get(land)
        draft = deepcopy(source.state) if source is not None else None
        def allocate():
            rid = (allocate_entity_guid(source, draft, land, used) if source is not None
                   else shared.allocate(candidate, land, used))
            used.add(rid)
            return rid
        def neighbor(x, y):
            return water.neighbor_style(land, x, y, cells)
        if command is not None:
            desired, mappings = water.edited(previous.get('water', {}), command,
                housing.villa.surfaces[land], allocate, land, neighbors=neighbor)
        else:
            desired = water.rebuild(previous['water'], land, allocate, neighbors=neighbor)
            mappings = ()
            if desired == previous['water']:
                continue
        if previous.get('version', 0) == 2**31-1:
            raise PurchaseError('别业水体土地版本已达上限')
        water.validate(desired, land, entities(candidate))
        candidate['version'] = previous.get('version', 0)+1
        if desired['cells'] or desired['borders']:
            candidate['water'] = desired
        else:
            candidate.pop('water', None)
        if command is not None:
            occupied = voxels.edited(previous.get('voxels', ()), command)
            if occupied:
                voxels.validate(occupied, land)
                candidate['voxels'] = occupied
            else:
                candidate.pop('voxels', None)
        changed_layouts[land] = candidate
        if source is None:
            proposed_world.setdefault('shared_water', {})[str(land)] = candidate
            world_changed = True
        else:
            draft.villa_furniture = candidate
            drafts[land] = draft
        if command is not None:
            results[land] = wire.LandResult(command.operation, candidate['version'], land,
                                           water.pool_rows(desired['cells']), mappings)
        packets = [building_dig_sync(land, water=candidate.get('water')),
                   *voxels.notifications(land, desired=candidate.get('voxels', ()), reset=True),
                   version_sync(land, candidate['version'])]
        observers = [observer for observer in edit_observers(housing, land, set(owners.values()))
                     if observer.housing is not housing]
        for observer in observers:
            queued_counts[id(observer)] += len(packets)
            if len(observer.edits)+queued_counts[id(observer)] > MAX_OUTBOX:
                raise PurchaseError('共建成员的别业同步队列已满，请稍后再编辑水体')
        notifications.append((packets, observers))
        updates.extend(packets)
    if not changed_layouts:
        return [], []
    reply = wire.reply(tuple(results[row.land] for row in commands)) if commands else None
    if token is not None:
        for command in commands:
            receipts = changed_layouts[command.land]['receipts']
            receipts[token] = reply.hex()
            while len(receipts) > EDIT_HISTORY:
                del receipts[next(iter(receipts))]
    changes = [(sources[land], draft) for land, draft in drafts.items()]
    notice = []
    try:
        if not world_changed and len(changes) == 1 and changes[0][0] is store:
            store._commit(changes[0][1])
        else:
            commit_family_saves(store.path.parent, changes,
                                villa_state=proposed_world if world_changed else None)
    except FamilySavePending:
        notice = [build_system_chat('别业水体编辑已登记，存档恢复后将自动刷新。',
                                   server_time=int(store.wall_clock()))]
    if world_changed:
        world.clear()
        world.update(proposed_world)
    for packets, observers in notifications:
        for observer in observers:
            observer.edits.extend(packets)
    return ([reply, *updates] if reply is not None else updates), notice


def refresh(housing, world, owners, sources, *, deliver=False):
    # 关系变化后只重建现有水格的派生包边，不清除失活公摊的持久数据。
    holders = shared.eligible(world, housing.store.actor)
    active_public = any(int(key) in holders and saved['holders'] == holders[int(key)] and saved.get('water')
                        for key, saved in world.get('shared_water', {}).items())
    if not world.get('shared_water') or not (active_public or any(
            source.state.villa_furniture.get('water') for source in sources.values())):
        return []
    from native_purchase_store import PurchaseError

    try:
        sources, layouts = load(housing.store, world, owners, sources=sources)
        updates, notice = update(housing, world, owners, sources, layouts)
    except ValueError as error:
        raise PurchaseError(str(error)) from error
    return [*updates, *notice] if deliver else notice
