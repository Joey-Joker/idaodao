"""返场兑换复用既有原生商店协议和永久限购事务，单独校验外观条件。"""
from dataclasses import replace
import json
from pathlib import Path
import re

from fitting_lottery_shop import FittingShop
from market_protocol import decode_group_request
from npc_protocol import decode_npc_shop_buy_request, build_npc_shop_buy_response
from native_purchase_store import PurchaseError, transaction_lock

HERE = Path(__file__).resolve().parent


class EncoreShop(FittingShop):
    def __init__(self, mall, nonce, emit):
        catalog = json.loads((HERE / 'static/encore/shop_catalog.json').read_text(encoding='utf8'))
        shelves = catalog['shops']['4415']['shelf_ids']
        catalog = dict(catalog, shops={'4415': catalog['shops']['4415']},
                       shelves={str(key): catalog['shelves'][str(key)] for key in shelves})
        super().__init__(mall, nonce,
            lambda kind, **values: emit(kind.replace('fitting_shop_', 'fashion_encore_shop_'), **values),
            None, catalog=catalog)
        self.fashions = json.loads((HERE / 'static/mall/fashion_resources/fashion_catalog.json').read_text(encoding='utf8'))['by_item']

    def handle_request(self, mid, inner):
        if mid != 0x37de or len(inner) < 29:
            return None
        action = inner[28]
        if action == 9:
            shops = decode_group_request(inner, self.mall.actor)
            if not shops or any(str(shop) not in self.catalog['shops'] for shop in shops):
                return None
        elif action != 7:
            if action not in (1, 2) or len(inner) < 41 or int.from_bytes(inner[29:37], 'big') != 0:
                return None
            shop = int.from_bytes(inner[37:41], 'big')
            if str(shop) not in self.catalog['shops']:
                return None
        if action == 2:
            request = decode_npc_shop_buy_request(inner, self.mall.actor, allow_global=True)
        try:
            with transaction_lock(self.mall.store):
                self.mall.store.assert_current_save()
                return super().handle_request(mid, inner)
        except (PurchaseError, OSError) as error:
            if action != 2:
                return []
            shelf, count = request['shelf_id'], request['count']
            self.emit('fitting_shop_purchase', shop=shop, shelf=shelf, count=count, error=-1,
                      reason=str(error), new_commit=False)
            return [build_npc_shop_buy_response(0, shop, shelf, count, stock=0, error=-1, allow_global=True)]

    def quote(self, shelf, now):
        offer = super().quote(shelf, now)
        return replace(offer, product_id=offer.product_id.replace('fitting.shelf.', 'encore.shelf.', 1))

    def check_condition(self, shelf):
        row = self.catalog['shelves'][str(shelf)]
        condition = row['source']['buy_condition']
        if not condition:
            return
        if re.fullmatch(r'if not IsAchvComplete\(\d+\) then return true else LuaSendNotice\("已拥有该外观"\) return false end', condition) is None:
            raise PurchaseError('返场兑换条件尚未恢复')
        if any(key in self.mall.store.state.fashion_owned for key in self.fashions.get(str(row['item_id']), [])):
            raise PurchaseError('已拥有该外观')
