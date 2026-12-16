"""原生action1在馥郁容器间移动，或转入本人普通背包实物。"""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256

from native_fybattle_backend import CAPACITIES, SECTION, MAX_RECEIPTS, validate_state
from native_fybattle_packets import inventory, initial, resources
from native_inventory_transfer import move_stack, MoveRejected
from native_items import NormalItem, decode_transfer, build_result, build_update, item_wire
from native_purchase_store import PurchaseError, transaction_lock
from native_system_chat import build_system_chat

NAMES = {41: 'warehouse', 42: 'bag', 43: 'safe'}


def base_item(item):
    if type(item) is not NormalItem or str(item.template_id) not in resources()['items']:
        return False
    policy = resources()['items'][str(item.template_id)]
    if policy['kind'] != 'normal':
        return False
    projected = NormalItem(item.template_id, item.guid, item.count, item.position,
        container=item.container, flags=item.flags & 1, expire_time=item.expire_time)
    return item_wire(projected) == item_wire(item)


def ordinary_sync(store, request):
    if request['source'] != 2:
        return []
    item = next((i for i in store.state.items if (i.container, i.position) == (2, request['source_slot'])), None)
    return [build_update([item])] if item is not None else [build_update(clear=[(2, request['source_slot'])])]


class Transfers:
    def __init__(self, backend, nonce, emit):
        self.backend, self.nonce, self.emit = backend, nonce, emit

    def handle_request(self, mid, inner, *, command_id=None):
        if mid != 0x3e80 or len(inner) < 33 or inner[28] != 1:
            return None
        if inner[29] not in NAMES and inner[32] not in NAMES:
            return None
        request = decode_transfer(inner)
        store = self.backend.store
        if int.from_bytes(inner[16:24], 'big') != store.actor:
            raise ValueError('foreign fybattle transfer owner')
        source_id = 0
        try:
            with transaction_lock(store):
                store.assert_current_save()
                original = self.backend._state()
                if request['source'] not in (*NAMES, 2) or request['destination'] not in NAMES:
                    raise PurchaseError('馥郁实物仅可在专用容器内移动，或从本人普通背包转入')
                for prefix in ('source', 'destination'):
                    cid = request[prefix]
                    slot = request[prefix + '_slot']
                    if cid in NAMES and not 0 <= slot < CAPACITIES[NAMES[cid]]:
                        raise PurchaseError('馥郁目标槽位未解锁')
                token = sha256(b'fybattle.transfer\0' + self.nonce.encode() + original['instance_id'].to_bytes(8, 'big') + inner + (b'' if command_id is None else command_id.encode('ascii'))).hexdigest()
                command = dict(operation='transfer', instance_id=original['instance_id'], request=request)
                previous = original['receipts'].get(token)
                if previous is not None:
                    if previous['command'] != command:
                        raise PurchaseError('馥郁移动回执冲突')
                    source_id = previous['response']['source_id']
                    return [*ordinary_sync(store, request), *initial(original['containers']),
                            build_result(1, 0, source_id, request['callback'])]
                if len(original['receipts']) >= MAX_RECEIPTS:
                    raise PurchaseError('馥郁回执已满')
                combined = inventory(original['containers'])
                source_key = request['source'], request['source_slot']
                target_key = request['destination'], request['destination_slot']
                if source_key == target_key:
                    raise PurchaseError('馥郁源槽位与目标槽位相同')
                ordinary = None
                if request['source'] == 2:
                    ordinary = next((i for i in store.state.items if (i.container, i.position) == source_key), None)
                    if ordinary is None or not base_item(ordinary):
                        raise PurchaseError('该普通背包物品没有匹配本批馥郁原生契约')
                    combined[source_key] = ordinary
                source = combined.get(source_key)
                if source is None:
                    raise PurchaseError('馥郁源槽位为空')
                source_id = source.template_id
                amount = request['count']
                total = source.count if type(source) is NormalItem else 1
                if not 1 <= amount <= total:
                    raise PurchaseError('馥郁移动数量为零或超出持有')
                if source.expire_time and int(store.wall_clock()) >= source.expire_time:
                    raise PurchaseError('馥郁物品已到期')
                target = combined.get(target_key)
                if ordinary is not None and target is not None and (
                        type(target) is not NormalItem or (target.template_id, target.flags, target.expire_time)
                        != (source.template_id, source.flags, source.expire_time)):
                    raise PurchaseError('转入时目标格必须为空或为兼容物品堆')
                proposed = deepcopy(store.state)
                limits = {int(k): p['stack_limit'] for k, p in resources()['items'].items() if p['kind'] == 'normal'}
                def allocate(items):
                    return store.allocate_guid(proposed, store.inventory_guids(proposed) | {i.guid for i in items.values()})
                moved, operation = move_stack(combined, source_key, target_key, amount, limits, allocate)
                state = proposed.identity['activities'][SECTION]
                containers = {name: [] for name in original['containers']}
                if 'equipment' in containers:
                    containers['equipment'] = deepcopy(original['containers']['equipment'])
                affixes = {row['guid']: row['affix'] for rows in original['containers'].values()
                           for row in rows if 'affix' in row}
                for (cid, slot), item in sorted(moved.items()):
                    if cid in NAMES:
                        containers[NAMES[cid]].append(dict(guid=item.guid, template_id=item.template_id,
                            count=item.count if type(item) is NormalItem else 1, bound=bool(item.flags & 1),
                            expire_time=item.expire_time, kind='normal' if type(item) is NormalItem else 'equipment', slot=slot))
                        if item.guid in affixes:
                            containers[NAMES[cid]][-1]['affix'] = deepcopy(affixes[item.guid])
                state['containers'] = containers
                extra = []
                if ordinary is not None:
                    proposed.items.remove(ordinary)
                    remainder = moved.get(source_key)
                    if remainder is not None:
                        proposed.items.append(remainder)
                        extra = [build_update([remainder])]
                    else:
                        extra = [build_update(clear=[source_key])]
                state['receipts'][token] = dict(command=command,
                    response=dict(source_id=source_id, operation=operation))
                validate_state(state)
                self.backend._commit(proposed, extra_packets=extra)
        except (PurchaseError, MoveRejected, OSError) as error:
            self.emit('fybattle_transfer_rejected', actor=store.actor, reason=str(error))
            return [build_system_chat(str(error), server_time=int(store.wall_clock())),
                    build_result(1, -120008, source_id, request['callback'])]
        self.emit('fybattle_transfer_saved', actor=store.actor, source_id=source_id)
        return [*self.backend.last_packets, build_result(1, 0, source_id, request['callback'])]
