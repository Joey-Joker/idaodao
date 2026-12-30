"""离线别业成长：等级和资材随土地，家具解锁保存在角色仓库。"""

from copy import deepcopy

import housing_villa_catalog as catalog


def validate(records, lots):
    from native_purchase_store import PurchaseError, integer

    if type(records) is not dict:
        raise PurchaseError('别业成长账本无效')
    for land, record in records.items():
        if (land not in lots or not lots[land][4] or type(record) is not list or len(record) != 2):
            raise PurchaseError('别业成长土地记录无效')
        integer(record[0], 1, max(catalog.levels()), '别业等级')
        integer(record[1], 0, 2**31-1, '别业资材')


def view(world, land):
    return tuple(world.get('progression', {}).get(str(land), (1, 0)))


def unlock(proposed, level):
    for tid in catalog.level_materials():
        row = catalog.furniture()[tid]
        if 'iUnlockInfo' in row and int(row['iUnlockInfo']) <= level:
            proposed.furniture.setdefault(tid, 0)


def unlock_owned(store, proposed, world):
    for key, lot in (world['lots'].items() if world else ()):
        if lot[0] == store.actor and lot[4]:
            unlock(proposed, view(world, int(key))[0])


def ensure_unlocks(store):
    from housing_villa_auction import world_state
    from native_purchase_store import purchase_save_guard, transaction_lock

    with transaction_lock(store), purchase_save_guard:
        store.assert_current_save()
        proposed = deepcopy(store.state)
        unlock_owned(store, proposed, world_state(store))
        if proposed.furniture != store.state.furniture:
            store._commit(proposed)


def signin(store, proposed, world):
    from native_purchase_store import PurchaseError

    for land, lot in (world['lots'].items() if world else ()):
        if lot[0] != store.actor or not lot[4]:
            continue
        level, supplies = view(world, int(land))
        supplies += catalog.levels()[level]['iSigninSupplies']
        if supplies > 2**31-1:
            raise PurchaseError('别业资材余额超出原协议上限')
        while level+1 in catalog.levels() and supplies >= catalog.levels()[level]['iSupplies']:
            supplies -= catalog.levels()[level]['iSupplies']
            level += 1
        world.setdefault('progression', {})[land] = [level, supplies]
        unlock(proposed, level)
        return world
    return None


def packets(store):
    from housing_villa_auction import owned, owned_info
    from housing_villa_placement import warehouse_snapshot

    if not owned(store):
        return []
    return [owned_info(store), warehouse_snapshot(store.state, store=store)]
