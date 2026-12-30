"""Money sales and the original twenty-entry portable-shop buyback list."""
from copy import deepcopy
from dataclasses import replace
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import struct

from identity_state import remaining_receipt_capacity
from native_item_lifetime import expires_at
from native_items import NormalItem, item_wire
from native_purchase_store import MAX_MONEY, PurchaseError, integer, row, transaction_lock
from native_system_chat import build_system_chat
from npc_protocol import (
    build_npc_shop_buyback_response, build_npc_shop_sell_response, build_npc_shop_sold_list,
    decode_npc_shop_buyback_request, decode_npc_shop_sell_request,
)
from original_bag_layout import allocation_slots
from skill_protocol import request_body


ACTIVITY = 'portable_shop_buybacks'
MAX_BUYBACK = 20
CURRENCIES = {1: 'silver', 2: 'bound_silver', 3: 'bound_points', 23: 'shenbing_soul',
              25: 'qingmei_tokens', 30: 'villa_shells'}
SOURCE = Path(__file__).resolve().parent / 'static/identity/pet_shop_money_sale_rules_20261120.json'
SOURCE_SHA = '9d7702e642c24db6c28a7f6f725d5c12079dd55a8b5aaf15688a98e94c8fc12f'


@lru_cache(maxsize=1)
def sale_catalog():
    data = SOURCE.read_bytes()
    if hashlib.sha256(data).hexdigest() != SOURCE_SHA:
        raise ValueError('随身商店原版售价数据已变化')
    return json.loads(data)


def quote(item):
    quantity = item.count if type(item) is NormalItem else 1
    rule = sale_catalog()['rows'].get(str(item.template_id))
    if rule is None or (type(item) is NormalItem and item.fish_weight):
        return 2, quantity
    money, unit = rule
    return money, unit * quantity


def saved_items(store, state):
    rows = state.identity['activities'].get(ACTIVITY, [])
    if type(rows) is not list or len(rows) > MAX_BUYBACK:
        raise PurchaseError('Invalid portable shop buyback state')
    return store._items(rows)


def validate_saved_items(store, state, used_guids):
    for item in saved_items(store, state):
        policy = store.policies.get(item.template_id)
        kind = 'normal' if type(item) is NormalItem else 'equipment'
        if (policy is None or policy.kind != kind or item.container != 2 or item.flags not in policy.allowed_flags
                or item.guid in used_guids or item.guid in state.fashion_palettes):
            raise PurchaseError('Invalid sold item identity')
        integer(item.guid, 1, 2**64-1, 'sold GUID')
        if type(item) is NormalItem:
            integer(item.count, 1, policy.stack_limit, 'sold quantity')
        else:
            integer(item.durability, 0, policy.durability, 'sold durability')
        quote(item)
        try:
            item_wire(item)
        except (TypeError, ValueError, struct.error) as error:
            raise PurchaseError('Invalid sold item fields') from error
        used_guids.add(item.guid)


class ShopSales:
    def __init__(self, shop, *, host=None):
        self.shop = shop
        self.host = shop.host if host is None else host
        self.visible_guids = ()

    def close(self):
        self.visible_guids = ()

    def _current(self, state):
        now = int(self.host.clock())
        return [item for item in saved_items(self.host.mall.store, state)
                if not (deadline := expires_at(item)) or deadline > now]

    def _list(self, items, *, details=True):
        self.visible_guids = tuple(item.guid for item in items)
        return build_npc_shop_sold_list(items, details=details)

    def _ready(self):
        if self.shop.opened != self.host.pets._scope() or not self.shop.sale_attribute():
            raise PurchaseError('请先启用可出售物品的宠物技能，并打开随身商店。')

    def _sell(self, state, collection, request, *, npc=0):
        container, position = request['container'], request['position']
        item = next((i for i in state.items if (i.container, i.position) == (container, position)), None)
        if container != 2 or item is None:
            raise PurchaseError('请在背包里选择要出售的物品。')
        if (deadline := expires_at(item)) and deadline <= int(self.host.clock()):
            raise PurchaseError('此物品已过期。')
        money, price = quote(item)
        currency = CURRENCIES[money]
        caps = sale_catalog()['sale_currency_caps'].get(str(money))
        limit = caps[self.host.role['level']-1] if caps else MAX_MONEY
        balance = state.wallets.get(currency, 0) + price
        if balance > limit:
            raise PurchaseError('出售会超过该货币的持有上限。')
        state.wallets[currency] = balance
        state.items.remove(item)
        collection.append(item)
        del collection[:-MAX_BUYBACK]
        return build_npc_shop_sell_response(npc, container, position, 0, error=0, item=item,
                                           add_buyback=True)

    def _buyback(self, state, collection, request, *, npc=0):
        index = request['index']
        if index >= len(self.visible_guids):
            raise PurchaseError('回购列表已更新，请重新选择物品。')
        guid = self.visible_guids[index]
        item = next((i for i in collection if i.guid == guid), None)
        if item is None:
            raise PurchaseError('此物品已不在回购列表。')
        money, price = quote(item)
        currency = CURRENCIES[money]
        # The local buyback reverses the exact sale credit from the same item record.
        if state.wallets.get(currency, 0) < price:
            raise PurchaseError('回购所需货币余额不足。')
        occupied = {i.position for i in state.items}
        slot = next((pos for pos in allocation_slots(item, state.bag_slots) if pos not in occupied), None)
        if slot is None:
            raise PurchaseError('背包空间不足，物品仍在回购列表。')
        state.wallets[currency] -= price
        state.items.append(replace(item, position=slot))
        collection.remove(item)
        return build_npc_shop_buyback_response(npc, index, item.template_id, 0, error=0)

    def handle_request(self, mid, inner):
        mall = self.host.mall
        store = mall.store
        if mid in (0x37e1, 0x37e3):
            try:
                body = request_body(mid, inner)
                if int.from_bytes(inner[16:24], 'big') != mall.actor or body != b'\0':
                    return []
                self._ready()
            except ValueError:
                return []
            return [self._list(self._current(store.state), details=mid == 0x37e3)]
        selling = inner[28] == 3
        try:
            if selling:
                npc, container, position, sold_type = decode_npc_shop_sell_request(inner, mall.actor)
                request = {'container': container, 'position': position}
                failed = build_npc_shop_sell_response(npc, container, position, sold_type, error=-1)
            else:
                npc, index, sold_type = decode_npc_shop_buyback_request(inner, mall.actor)
                request = {'index': index}
                failed = build_npc_shop_buyback_response(npc, index, 0, sold_type, error=-1)
        except ValueError:
            return []
        operation = 'pet_shop_sell' if selling else 'pet_shop_buyback'
        try:
            with transaction_lock(store):
                if npc or sold_type:
                    raise PurchaseError('此出售或回购方式暂不可用。')
                self._ready()
                store.assert_current_save()
                if self.host.tx.previous(operation, request, inner) is not None:
                    return [*mall.snapshot_packets(), mall.money(), self._list(self._current(store.state))]
                proposed = deepcopy(store.state)
                history = proposed.identity['history']
                if remaining_receipt_capacity(proposed.identity) < 1:
                    raise PurchaseError('身份交易记录已满。')
                collection = self._current(proposed)
                reply = self._sell(proposed, collection, request) if selling else self._buyback(proposed, collection, request)
                proposed.identity['activities'][ACTIVITY] = [row(item) for item in collection]
                history[self.host.tx.token(operation, inner)] = {
                    'operation': operation, 'command': request, 'response': [reply.hex()],
                }
                list_packet = build_npc_shop_sold_list(collection, details=True)
                store._commit(proposed)
        except (ValueError, OSError) as error:
            text = str(error) if isinstance(error, ValueError) else '随身商店存档写入失败，请重试。'
            self.host.emit('pet_shop_sale_rejected', operation=operation, reason=str(error))
            return [failed, build_system_chat(text, server_time=int(self.host.clock()))]
        self.visible_guids = tuple(item.guid for item in collection)
        mall._restore()
        self.host._publish_predicates()
        self.host.emit('pet_shop_sale', operation=operation, actor=mall.actor)
        return [reply, list_packet, *mall.snapshot_packets(), mall.money()]
