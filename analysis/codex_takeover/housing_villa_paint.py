"""草皮与地面共用私地/公摊事务；公摊保存在世界账本。"""
from collections import Counter
from copy import deepcopy
from hashlib import sha256

import housing_villa_auction as auction
import housing_villa_catalog as catalog
import housing_villa_water_state as terrain


def handle(housing, packet, codec, field, empty):
    from housing_villa_placement import EDIT_HISTORY, warehouse_snapshot
    from housing_villa_protocol import version_sync
    from housing_villa_scene import area_access, edit_observers, sent_updates
    from native_purchase_store import (FamilySavePending, PurchaseError,
        commit_family_saves, purchase_save_guard, transaction_lock)
    from native_raid_team import MAX_OUTBOX
    from native_system_chat import build_system_chat

    name = '草皮' if field == 'grass' else '地面'
    store, view = housing.store, housing.villa
    try:
        commands = codec.decode(store.actor, packet)
    except ValueError:
        return []
    versions = {}
    def reject():
        return [codec.reply(tuple((row.land, versions.get(row.land, row.version)) for row in commands), error=-1)]
    if not commands or len({row.land for row in commands}) != len(commands):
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
            sources, layouts = terrain.load(store, world, {row.land: owners[row.land] for row in commands})
            versions.update((row.land, layouts[row.land].get('version', 0)) for row in commands)
            receipts = [layouts[row.land].get('receipts', {}).get(token) for row in commands]
            if all(receipt is not None for receipt in receipts):
                if len(set(receipts)) != 1:
                    raise PurchaseError('别业'+name+'跨地块回执不一致')
                return [bytes.fromhex(receipts[0])]
            if any(receipt is not None for receipt in receipts):
                raise PurchaseError('别业'+name+'跨地块回执不完整')
            if any(row.version != versions[row.land] or row.version == 2**31-1 for row in commands):
                return reject()
            changes, results, notifications, updates, changed_layouts = [], [], [], [], []
            proposed_world = deepcopy(world)
            world_changed = False
            queued_counts = Counter()
            for command in commands:
                land = command.land
                previous = layouts[land]
                layout = deepcopy(previous) if previous else dict(land=land, version=0, entities=[], receipts={})
                try:
                    desired = codec.edited(previous.get(field, empty), command, codec.dimensions(land))
                except ValueError:
                    return reject()
                layout['version'] = versions[land]+1
                if desired:
                    layout[field] = desired
                else:
                    layout.pop(field, None)
                if owners[land] == 0:
                    proposed_world.setdefault('shared_water', {})[str(land)] = layout
                    world_changed = True
                else:
                    source = sources[land]
                    draft = deepcopy(source.state)
                    draft.villa_furniture = layout
                    changes.append((source, draft))
                changed_layouts.append(layout)
                results.append((land, layout['version']))
                packets = [codec.snapshot(land, desired), version_sync(land, layout['version'])]
                observers = [observer for observer in edit_observers(housing, land, set(owners.values()))
                             if observer.housing is not housing]
                for observer in observers:
                    queued_counts[id(observer)] += len(packets)
                    if len(observer.edits)+queued_counts[id(observer)] > MAX_OUTBOX:
                        raise PurchaseError('共建成员的别业同步队列已满，请稍后再编辑'+name)
                notifications.append((packets, observers))
                updates.extend(packets)
            result = codec.reply(tuple(results))
            for layout in changed_layouts:
                receipts = layout['receipts']
                receipts[token] = result.hex()
                while len(receipts) > EDIT_HISTORY:
                    del receipts[next(iter(receipts))]
            notice = []
            try:
                if not world_changed and len(changes) == 1 and changes[0][0] is store:
                    store._commit(changes[0][1])
                else:
                    commit_family_saves(store.path.parent, changes,
                                        villa_state=proposed_world if world_changed else None)
            except FamilySavePending:
                notice = [build_system_chat('别业'+name+'编辑已登记，存档恢复后将自动刷新。',
                                           server_time=int(store.wall_clock()))]
        except (PurchaseError, OSError) as error:
            return [*reject(), build_system_chat(str(error), server_time=int(store.wall_clock()))]
        pending, view.edits = view.edits, []
        for packets, observers in notifications:
            for observer in observers:
                observer.edits.extend(packets)
        warehouse_packets = [warehouse_snapshot(store.state, store=store, world=proposed_world)] if pending else []
        return sent_updates(housing, [result, *pending, *updates, *warehouse_packets, *notice])
