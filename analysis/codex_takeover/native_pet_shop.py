"""Original shop 10 purchase flow for owned pets with an enabled shop skill."""
import hashlib
import json
from functools import lru_cache
from pathlib import Path
import struct
from types import SimpleNamespace

from identity_hunting_pet_catalog import skills
from market_protocol import decode_global_open_request
from native_purchase_store import PurchaseError, transaction_lock
from native_system_chat import build_system_chat
from npc_protocol import (
    NpcShopStock, build_npc_shop_buy_response, build_npc_shop_open_response,
    decode_npc_shop_buy_request,
)
from pet_lifetime import require_alive
from pet_passive import active_pets
from native_pet_shop_repair import repair
from native_pet_shop_sales import ShopSales


SHOP_ID = 10
OPEN_ATTRIBUTE = 23
SALE_ATTRIBUTE = 68
CURRENCIES = {1: 'silver', 2: 'bound_silver', 3: 'bound_points', 21: 'native_money_11'}
SOURCE = Path(__file__).resolve().parent / 'static/identity/pet_portable_shop_source_20261120.json'
SOURCE_SHA = '412ce7a1dfb0d7a72ade874267f4540035b9bc4efa4adae57a1f6523efe1c4e1'


@lru_cache(maxsize=1)
def shelves():
    data = SOURCE.read_bytes()
    if hashlib.sha256(data).hexdigest() != SOURCE_SHA:
        raise ValueError('随身商店原版货架数据已变化')
    result = {}
    for row in json.loads(data)['shelves']:
        sid = row['dwID']
        costs = [(row[f'nMoneyType{i}'], row[f'nCost{i}Param1'], row[f'nCost{i}Param2Array'])
                 for i in (1, 2, 3)]
        result[sid] = (row, costs)
    return result


class PortableShop:
    def __init__(self, host):
        self.host = host
        self.opened = None
        self.last_attributes = (0, 0)
        self.sales = ShopSales(self)

    def projected_attributes(self, core=None):
        if core is None:
            core = self.host.catalog.attributes(self.host.state['core']['identities'])
        now = int(self.host.clock())
        shop_skills = {sid for sid, skill in skills().items() if skill['eSkillType'] == 'PST_PORTABLE_SHOP'}
        for pet in active_pets(SimpleNamespace(identity=self.host.state)):
            if not any(entry['skill_id'] in shop_skills for entry in pet['common_skills']):
                continue
            try:
                require_alive(pet, now)
            except ValueError:
                continue
            return max(core[OPEN_ATTRIBUTE], 1), max(core[SALE_ATTRIBUTE], 1)
        return core[OPEN_ATTRIBUTE], core[SALE_ATTRIBUTE]

    def open_attribute(self):
        return self.projected_attributes()[0]

    def sale_attribute(self):
        opened, sale = self.projected_attributes()
        return sale if opened else 0

    def close(self):
        self.opened = None
        self.sales.close()

    def _scope(self):
        return self.host.pets._scope()

    def _condition(self, sid, row):
        if not row['buyCondition']:
            return
        if sid == 3135:
            identities = self.host.state['core']['identities']
            if any(record['identity_id'] == 11 and record['identity_state'] == 2
                   and any(talent['talent_id'] == 10 and talent['talent_level'] >= 1
                           for talent in record['talents']) for record in identities):
                return
            raise PurchaseError('未习得烹饪身份天赋，无法购买明玉箱。')
        if sid == 4970:
            from family_manor import distribution, sites
            social = self.host.c.social
            with social.lock:
                family = social.family_for(self.host.mall.actor)
                if family and family['leader'] == self.host.mall.actor:
                    families = {entry['id']: entry for entry in social.families()}
                    _, owners = distribution(social.root, families, int(self.host.clock()))
                    if any(owner == family['id'] and sites()[site]['camp'] == family['alliance']
                           for site, owner in owners.items()):
                        return
            raise PurchaseError('占领地盘的帮主才能购买。')
        # The local alliance service currently assigns members only.
        raise PurchaseError('此货架需要原盟会总舵主、副总舵主、军师或统领身份。')

    def _purchase(self, inner):
        mall = self.host.mall
        try:
            req = decode_npc_shop_buy_request(inner, mall.actor, allow_global=True)
        except ValueError:
            return []
        sid, count = req['shelf_id'], req['count']
        operation = 'pet_shop_purchase'
        try:
            with transaction_lock(mall.store):
                mall.store.assert_current_save()
                if not self.open_attribute() or self.opened != self._scope():
                    raise PurchaseError('请先通过已启用的宠物技能打开随身商店。')
                previous = self.host.tx.previous(operation, req, inner)
                if previous is not None:
                    return [*previous, *mall.snapshot_packets(), mall.money()]
                if sid not in shelves() or not 1 <= count <= 65535:
                    raise PurchaseError('该货架或购买数量无效。')
                row, costs = shelves()[sid]
                self._condition(sid, row)
                wallet_costs = {CURRENCIES[kind]: price * count
                                for kind, price, _ in costs if kind in CURRENCIES}
                items = [dict(template_id=tid, count=price * count)
                         for kind, price, item_ids in costs if kind == 7 for tid in item_ids]
                reply = build_npc_shop_buy_response(0, SHOP_ID, sid, count, stock=0,
                                                    error=0, allow_global=True)
                grant = dict(template_id=row['dwItemID'], amount=row['nPackNum'] * count,
                             flags=int(row['bBound']))
                return self.host._commit(operation, req, inner, self.host._plan(
                    self.host.state, costs=wallet_costs, template_costs=items,
                    grants=[grant], response=[reply]))
        except (ValueError, OSError) as error:
            text = {
                'Insufficient exchange items': '兑换所需材料不足。',
                'Bag is full': '背包空间不足。',
                '身份玩法货币或修为不足': '随身商店所需货币余额不足。',
            }.get(str(error), str(error)) if isinstance(error, ValueError) else '商店存档写入失败，请重试。'
            self.host.emit('pet_shop_buy_rejected', shelf=sid, reason=str(error))
            return [build_npc_shop_buy_response(0, SHOP_ID, sid, count, stock=0,
                                                error=-1, allow_global=True),
                    build_system_chat(text, server_time=int(self.host.clock()))]

    def handle_request(self, mid, inner):
        if self.opened is not None and (mid in (0x37e1, 0x37e3) or
                mid == 0x37de and len(inner) >= 37 and inner[28] in (3, 4) and inner[29:37] == bytes(8)):
            if mid in (0x37e1, 0x37e3):
                try:
                    self.host.mall.store.assert_current_save()
                except (PurchaseError, OSError):
                    return []
            return self.sales.handle_request(mid, inner)
        if mid != 0x37de or len(inner) < 41 or inner[28] not in (1, 2, 5, 6):
            return None
        if struct.unpack_from('>QI', inner, 29) != (0, SHOP_ID):
            if inner[28] == 1 and int.from_bytes(inner[16:24], 'big') == self.host.mall.actor:
                self.close()
            return None
        if int.from_bytes(inner[16:24], 'big') != self.host.mall.actor:
            return []
        if inner[28] in (5, 6):
            return repair(self, inner)
        if inner[28] == 2:
            return self._purchase(inner)
        try:
            decode_global_open_request(inner, self.host.mall.actor)
        except ValueError:
            return []
        try:
            self.host.mall.store.assert_current_save()
            scope = self._scope()
        except (ValueError, OSError):
            scope = None
        if scope is None or not self.open_attribute():
            self.close()
            return [build_npc_shop_open_response(0, SHOP_ID, error=-1, allow_global=True)]
        self.opened = scope
        self.sales.close()
        stocks = []
        for sid, (_, costs) in shelves().items():
            prices = tuple(price for _, price, _ in costs)
            stocks.append(NpcShopStock(sid, price=prices, original_price=prices))
        return [build_npc_shop_open_response(0, SHOP_ID, stocks, error=0, allow_global=True)]
