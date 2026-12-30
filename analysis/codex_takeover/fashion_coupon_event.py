"""原外观折扣券礼盒条件与实物券的统一截止时间。"""

from datetime import datetime
from functools import cache
from hashlib import sha256
import json
from pathlib import Path
import re

from weekly_calendar_state import LOCAL_TIME


SHOP = 4375
FESTIVAL_SHOP = 4420
FESTIVAL_COIN = 'native_money_35'
FESTIVAL_COST_TYPE = 45
MOUNT_ACHIEVEMENT = 37514
MOUNT_NOTICE = '收集逐风·轩辕煤球可兑换'
MOUNT_CONDITION = (f'if IsAchvComplete({MOUNT_ACHIEVEMENT}) then return true else '
                   f'LuaSendNotice("{MOUNT_NOTICE}") return false end')
COUPONS = frozenset((1801743, 1801744))
COUPON_EXPIRY = int(datetime(2025, 12, 31, tzinfo=LOCAL_TIME).timestamp())
BOX_REWARDS = {1801745: 1801744, 1801746: 1801743}
ELIGIBILITY_NOTICE = '历史最高功力或魅力没有达到动态值，无法使用'
EXPIRED_NOTICE = '外观折扣券已到期。'
OWNED_NOTICE = '已拥有该外观'
FEMALE_NOTICE = '仅限成女、少女玩家购买'
BOX_CONDITION_SHA256 = 'f46dac67e5c0dbf5962091b40046d97f9d38724f1fe020a9ea18f2b5ea09df21'
SHOP_SOURCE = Path(__file__).resolve().parent/'static/mall/fashion_coupon_shop_original_20261211.json'
SHOP_SHA256 = '7e69b26b691902f0821ce434fdb58155ab449321ee2222f967e6d9e47cc754db'
FESTIVAL_SOURCE = SHOP_SOURCE.parents[1]/'market/festival_coin_exchange_20261211.json'
FESTIVAL_SHA256 = 'b69843d90967cd90f6d14d6bf3b6534ea629eb6a337e5be72b279de68288ca1e'
OWNERSHIP = re.compile(r'if not IsAchvComplete\((\d+)\) then return true else '
                       rf'LuaSendNotice\("{OWNED_NOTICE}"\) return false end')
FEMALE_ONLY = ('if IsAchvComplete(24020) then '
               f'LuaSendNotice("{OWNED_NOTICE}.") return false '
               f'elseif ActorGenderIsMatching(0) then LuaSendNotice("{FEMALE_NOTICE}") '
               'return false else return true end')


def compile_boxes(rows, items, policies, money_limits):
    from gift_dynamic_power_rules import GLLINE_HEADER
    from gift_simple_rules import compile_simple

    keys = (*BOX_REWARDS, *COUPONS)
    bindings = {tid: policies[str(tid)]['binding'] for tid in keys}
    if any(binding != 2 for binding in bindings.values()):
        raise ValueError('原外观折扣券或礼盒绑定规则已变更')
    compiled = {}
    for gift, coupon in BOX_REWARDS.items():
        key = str(gift)
        row = rows[key]
        condition = row['condition']
        if (sha256(condition.encode()).hexdigest() != BOX_CONDITION_SHA256
                or row['other_effect'] != f'AddGoods({coupon},1);LuaAddActorMoney(35,2000)'):
            raise ValueError('原外观折扣券礼盒使用规则已变更')
        rule = compile_simple(dict(row, condition=''), items, bindings, money_limits=money_limits,
                              additional_money_types=(35,))
        rule.update(condition=condition, power_gate=dict(kind='condition', header=GLLINE_HEADER,
                    comparison='>=', use_charm=True, notice=ELIGIBILITY_NOTICE))
        compiled[key] = rule
    return compiled


@cache
def market_catalog():
    raw = SHOP_SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SHOP_SHA256:
        raise ValueError('原外观折扣商店配置已变更')
    return json.loads(raw)


@cache
def festival_catalog():
    raw = FESTIVAL_SOURCE.read_bytes()
    if sha256(raw).hexdigest() != FESTIVAL_SHA256:
        raise ValueError('原狂欢节商店配置已变更')
    return json.loads(raw)


@cache
def shelf_condition(script):
    if match := OWNERSHIP.fullmatch(script):
        return int(match[1]), False, OWNED_NOTICE
    if ' '.join(script.split()) == FEMALE_ONLY:
        return 24020, True, OWNED_NOTICE+'.'
    raise ValueError('原外观折扣商店购买条件已变更')


def quote(store, row):
    from native_purchase_store import Offer

    source = row['source']
    shelf_condition(source['buy_condition'])
    item, points, free = row['costs']
    coupon, = item['cost_param2']
    cost = points['cost_param1']
    if (source['shop_ids'] != [SHOP] or row['quantity_per_unit'] != 1 or source['bound'] != 1
            or coupon not in COUPONS or item['money_type'] != 7 or item['cost_param1'] != 1
            or points['money_type'] != 3 or cost <= 0 or points['cost_param2']
            or free['money_type'] or free['cost_param1'] or free['cost_param2']
            or any(slot['cost_range'] or slot['price_param1'] for slot in row['costs'])):
        raise ValueError('原外观折扣商店货架价格已变更')
    offer = Offer(f"market.shelf.{row['shelf_id']}",row['item_id'],1,'bound_points',cost,1)
    store._offer(offer)
    return offer, (1,cost,0)


def check_purchase(row, state, role, now):
    from achievement_progress import completed
    from native_purchase_store import PurchaseError

    if now >= COUPON_EXPIRY:
        raise PurchaseError(EXPIRED_NOTICE)
    achievement, female_only, notice = shelf_condition(row['source']['buy_condition'])
    if achievement in completed(state):
        raise PurchaseError(notice)
    if female_only and (role is None or int.from_bytes(bytes.fromhex(role['model'])[:4],'big') == 0):
        raise PurchaseError(FEMALE_NOTICE)
