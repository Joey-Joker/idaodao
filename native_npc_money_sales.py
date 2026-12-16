"""普通NPC沿用原货币售价与角色20条回购记录。"""
from copy import deepcopy
from hashlib import sha256

from identity_state import remaining_receipt_capacity
from native_pet_shop_sales import ShopSales, ACTIVITY, sale_catalog
from native_purchase_store import PurchaseError, row, transaction_lock
from native_system_chat import build_system_chat
from npc_protocol import (build_npc_shop_buyback_response, build_npc_shop_sell_response,
                          build_npc_shop_sold_list, decode_npc_shop_buyback_request,
                          decode_npc_shop_sell_request)
from skill_protocol import request_body


class NpcMoneySales(ShopSales):
    def __init__(self, shops, excluded):
        super().__init__(shops, host=shops)
        self.excluded = excluded

    def _ready(self, npc=None):
        opened = self.shop.opened
        if (not opened or opened[0] != self.shop.world.scene
                or npc is not None and opened[1] != npc
                or not self.shop._bound(opened[1], opened[2])):
            raise PurchaseError('请在商人身边打开商店后出售或回购。')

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
        if mid != 0x37de or len(inner) < 29 or inner[28] not in (3, 4):
            return None
        selling = inner[28] == 3
        try:
            if selling:
                npc, container, position, sold_type = decode_npc_shop_sell_request(inner, mall.actor)
                request = dict(npc=npc, container=container, position=position)
                failed = build_npc_shop_sell_response(npc, container, position, sold_type, error=-1)
            else:
                npc, index, sold_type = decode_npc_shop_buyback_request(inner, mall.actor)
                request = dict(npc=npc, index=index)
                failed = build_npc_shop_buyback_response(npc, index, 0, sold_type, error=-1)
        except ValueError:
            return []
        if (npc >> 48) & 15 != 2:
            return None
        operation = 'npc_shop_sell' if selling else 'npc_shop_buyback'
        token = 'id_' + sha256(b'npc-money-sale\0' + self.host.nonce.encode() + b'\0' + inner).hexdigest()
        try:
            with transaction_lock(store):
                store.assert_current_save()
                previous = store.state.identity['history'].get(token)
                if selling and previous is None:
                    # 先让原兑换路径重放已成交的售卖，原格子可能已换成普通商品。
                    if self.shop.sale_token(inner) in store.state.receipts:
                        return None
                    item = next((i for i in store.state.items
                                 if (i.container, i.position) == (container, position)), None)
                    if item is not None and (item.template_id in self.excluded
                            or str(item.template_id) not in sale_catalog()['rows']):
                        return None
                self._ready(npc)
                if sold_type:
                    raise PurchaseError('此出售或回购方式暂不可用。')
                if previous is not None:
                    return [*[bytes.fromhex(raw) for raw in previous['response']],
                            self._list(self._current(store.state)), *mall.snapshot_packets(), mall.money()]
                proposed = deepcopy(store.state)
                if remaining_receipt_capacity(proposed.identity) < 1:
                    raise PurchaseError('身份交易记录已满。')
                collection = self._current(proposed)
                reply = (self._sell(proposed, collection, request, npc=npc) if selling
                         else self._buyback(proposed, collection, request, npc=npc))
                proposed.identity['activities'][ACTIVITY] = [row(item) for item in collection]
                proposed.identity['history'][token] = dict(operation=operation, command=request,
                                                           response=[reply.hex()])
                list_packet = build_npc_shop_sold_list(collection, details=True)
                store._commit(proposed)
        except (ValueError, OSError) as error:
            text = str(error) if isinstance(error, ValueError) else '商店存档写入失败，请重试。'
            self.host.emit('npc_money_sale_rejected', operation=operation, reason=str(error))
            return [failed, build_system_chat(text, server_time=int(self.host.clock()))]
        self.visible_guids = tuple(item.guid for item in collection)
        mall._restore()
        self.host.emit('npc_money_sale', operation=operation, actor=mall.actor)
        return [reply, list_packet, *mall.snapshot_packets(), mall.money()]
