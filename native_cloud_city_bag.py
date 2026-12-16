"""云城令礼盒的原云上之城行囊发放规则。"""

from dataclasses import replace
import json
from pathlib import Path

from native_items import NormalItem, item_wire


SAVE_VERSION = 294
CONTAINER = 45
# 1D3F399 将容器内位置加上 1949，对应原全局槽位 1949..1998。
SLOTS = range(50)
GIFT = 17198
TOKEN = 17200
COST = 330
LIMIT = 60
SPACE_NOTICE = '云上之城行囊空间不足'


def exchange_count(history):
    # 成功兑换与扣令同档提交。重发复用原 GM 回执，永久属性和限次共用这份记录。
    return sum(row['command'].get('action')=='cloud_city_exchange' for row in history.values())


def balance(state):
    return dict(tokens=sum(item.count for item in state.cloud_city_items),
                used=exchange_count(state.gm_history), cost=COST, limit=LIMIT)


def exchange(state):
    current = balance(state)
    if current['used'] >= LIMIT:
        raise ValueError('这个角色已经服用六十颗时光·云舒。')
    if current['tokens'] < COST:
        raise ValueError('云上之城行囊中的云城令不足三百三十枚。')
    remaining = COST
    kept = []
    for item in sorted(state.cloud_city_items,key=lambda item:item.position):
        take = min(remaining,item.count)
        remaining -= take
        if take < item.count:
            kept.append(replace(item,count=item.count-take) if take else item)
    state.cloud_city_items = kept
    return dict(message='已扣除三百三十枚云城令，兑换并服用时光·云舒。力道、根骨、气劲、身法、洞察各增加一点。',
                spent=COST, used=current['used']+1, tokens=current['tokens']-COST)


def exchange_update(state):
    from native_items import build_update

    items = state.cloud_city_items
    occupied = {item.position for item in items}
    return build_update(items,[(CONTAINER,pos) for pos in SLOTS if pos not in occupied])


def apply_rules(catalog):
    from gift_catalog import compile_row

    source = Path(__file__).with_name('static') / 'gifts/item_gift_rows.json'
    row = json.loads(source.read_bytes())['items'][str(GIFT)]
    condition = ('if CanAddEquipExtratoBag(4029077,45,941,0)==false then LuaSetErrorCode(-120008) '
                 f'LuaSendNotice("{SPACE_NOTICE}") else return true end')
    if (row['condition'] != condition or row['other_effect'] != 'LuaAddItemToBag(45, 17200, 330)'
            or row['batch_max'] != 1):
        raise ValueError('云城令礼盒原发放或行囊条件已变更')
    rule = compile_row(dict(row, condition='', other_effect='AddGoods(17200,330)'),
                       {str(tid): dict(kind='normal') for tid in (GIFT, TOKEN)}, {GIFT: 2, TOKEN: 2})
    rule.update(script=row['other_effect'], condition=row['condition'], mode='native_cloud_city_bag',
                reward_container=CONTAINER, bag_capacity_notice=SPACE_NOTICE,
                grant_notice='三百三十枚云城令已放入云上之城行囊。')
    catalog['items'][str(GIFT)] = rule
    catalog['unsupported'].pop(str(GIFT), None)


def validate(items, policies):
    from native_purchase_store import PurchaseError, integer

    if type(items) is not list or len(items) > len(SLOTS):
        raise PurchaseError(SPACE_NOTICE)
    guids, positions = set(), set()
    for item in items:
        if type(item) is not NormalItem or item.template_id != TOKEN:
            raise PurchaseError('云上之城行囊物品记录无效')
        integer(item.guid, 1, 2**64-1, '云城令物品 GUID')
        integer(item.position, SLOTS.start, SLOTS.stop-1, '云上之城行囊位置')
        integer(item.count, 1, policies[TOKEN].stack_limit, '云城令数量')
        if (item != NormalItem(TOKEN, item.guid, item.count, item.position, container=CONTAINER, flags=1)
                or item.position in positions or item.guid in guids):
            raise PurchaseError('云上之城行囊物品位置、绑定或扩展字段无效')
        item_wire(item)
        guids.add(item.guid)
        positions.add(item.position)
    return guids


def deliver_reward(store, proposed, offer, quantity):
    from native_purchase_store import PurchaseError

    store._offer(offer)
    items = proposed.cloud_city_items
    used = {item.position for item in items}
    # 原条件先以单件云城装备试探空格，已有云城令堆叠可用空间时也执行此条件。
    if len(used) == len(SLOTS):
        raise PurchaseError(SPACE_NOTICE)
    remaining = offer.pack_count * quantity
    limit = store.policies[TOKEN].stack_limit
    for index, item in enumerate(items):
        amount = min(remaining, limit-item.count)
        if amount:
            items[index] = replace(item, count=item.count+amount)
            remaining -= amount
        if not remaining:
            return
    position = next(slot for slot in SLOTS if slot not in used)
    guid = store.allocate_guid(proposed, store.inventory_guids(proposed))
    items.append(NormalItem(TOKEN, guid, remaining, position, container=CONTAINER, flags=offer.flags))
