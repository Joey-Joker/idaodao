"""22种奇珍包装及18卡54阶段的原53号专用背包。"""
from dataclasses import replace
from functools import cache
from hashlib import sha256
import json
from pathlib import Path

SAVE_VERSION = 285
CONTAINER = 53
CAPACITY = 300
RESOURCE = Path(__file__).parent/'static/gifts/offline_rare_bag22_20261207.json'
RESOURCE_SHA256 = 'b308f5bae8a6a19aa6dbf09ad638940f528b7a6b68de10a7476b55c6ef051a5e'


@cache
def resources():
    raw = RESOURCE.read_bytes()
    if sha256(raw).hexdigest() != RESOURCE_SHA256:
        raise ValueError('奇珍包装原记录已变更')
    return json.loads(raw)


def apply_rules(catalog):
    from gift_catalog import compile_row
    data = resources()
    rows = json.loads((RESOURCE.parents[2]/'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = {key: value for key, value in data['items'].items()}
    bindings = {int(key): value['binding'] for key, value in data['policies'].items()}
    for key, frozen in data['sources'].items():
        row = rows[key]
        if row != frozen['row']:
            raise ValueError('奇珍包装完整原记录已变更：'+key)
        tid = frozen['child_id']
        if row['other_effect'] != f'AddGoods({tid},1,1,53)' or row['batch_max'] != 1:
            raise ValueError('奇珍包装原调用已变更：'+key)
        rule = compile_row(dict(row, other_effect=f'AddGoods({tid},1,true)'), items, bindings)
        rule.update(script=row['other_effect'], mode='native_rare_bag', reward_container=CONTAINER,
                    batch_max=1)
        catalog['items'][key] = rule
        catalog['unsupported'].pop(key, None)


def validate(items, policies):
    from native_items import NormalItem, item_wire
    from native_purchase_store import PurchaseError, integer
    if type(items) is not list or len(items) > CAPACITY:
        raise PurchaseError('奇珍背包容量错误')
    from rare_collection_state import catalog
    children = {entry['child_id'] for entry in resources()['sources'].values()} | catalog()[1].keys()
    guids, positions = set(), set()
    for item in items:
        if type(item) is not NormalItem or item.template_id not in children:
            raise PurchaseError('奇珍背包含本批之外的物品')
        integer(item.template_id, 1, 2**32-1, 'rare item template')
        integer(item.container, CONTAINER, CONTAINER, 'rare container')
        integer(item.flags, 1, 1, 'rare binding')
        integer(item.subtype, 0, 0, 'rare extension selector')
        policy = policies[item.template_id]
        if policy.kind != 'normal' or policy.stack_limit != 9999 or 1 not in policy.allowed_flags or policy.use_count:
            raise PurchaseError('奇珍物品原策略不一致')
        integer(item.guid, 1, 2**64-1, 'rare item GUID')
        integer(item.position, 0, CAPACITY-1, 'rare item position')
        integer(item.count, 1, policy.stack_limit, 'rare item count')
        if item != NormalItem(item.template_id, item.guid, item.count, item.position, container=CONTAINER, flags=1):
            raise PurchaseError('奇珍背包物品容器、绑定或扩展字段错误')
        if item.guid in guids or item.position in positions:
            raise PurchaseError('奇珍背包GUID或位置重复')
        item_wire(item)
        guids.add(item.guid)
        positions.add(item.position)
    return guids


def deliver_reward(store, proposed, offer, quantity):
    from native_items import NormalItem
    from native_purchase_store import PurchaseError
    from rare_collection_state import catalog
    children = {entry['child_id'] for entry in resources()['sources'].values()} | catalog()[1].keys()
    if offer.template_id not in children or offer.flags != 1:
        raise PurchaseError('奇珍背包奖励不属于冻结范围或原绑定')
    store._offer(offer)
    remaining = offer.pack_count*quantity
    limit = store.policies[offer.template_id].stack_limit
    for index, item in enumerate(proposed.rare_items):
        if item.template_id != offer.template_id:
            continue
        amount = min(remaining, limit-item.count)
        if amount:
            proposed.rare_items[index] = replace(item, count=item.count+amount)
            remaining -= amount
        if not remaining:
            return
    guids = store.inventory_guids(proposed)
    positions = {item.position for item in proposed.rare_items}
    while remaining:
        position = next((slot for slot in range(CAPACITY) if slot not in positions), None)
        if position is None:
            raise PurchaseError('奇珍背包空间不足，道具未消耗')
        guid = store.allocate_guid(proposed, guids)
        amount = min(remaining, limit)
        proposed.rare_items.append(NormalItem(offer.template_id, guid, amount, position,
                                            container=CONTAINER, flags=1))
        guids.add(guid)
        positions.add(position)
        remaining -= amount


def snapshot(state):
    from original_bag_layout import update_packets
    positions = {item.position for item in state.rare_items}
    return update_packets(state.rare_items, [(CONTAINER, slot) for slot in range(CAPACITY)
                                            if slot not in positions])
