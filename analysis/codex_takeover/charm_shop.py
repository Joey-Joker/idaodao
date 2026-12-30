"""原4081随身商店：原货架条件、碎银价格与限购。"""
import ast
from datetime import timedelta
from functools import cache
import json
from pathlib import Path
import re
import struct

from native_purchase_store import Offer, PurchaseError

SHOP = 4081


def plot_status(state):
    # 原PlotTable：3131绑定事件13001、地图10899；完成来源沿用话本事务。
    record = state.travel.get('dungeons', {}).get('records', {}).get('10899')
    return 2 if record is not None and record['clears'] else 0


def plot_update(state):
    from skill_protocol import response
    return response(0x4F6C, struct.pack('>ii', 3131, plot_status(state)))


@cache
def catalog():
    original = json.loads((Path(__file__).with_name('static') / 'charm/shop_catalog.json').read_bytes())
    shelves = {}
    for row in original['rows']:
        source = dict(shop_ids=row['dwShopIDArray'], bound=int(row['bBound']), limited=row['bLimit'],
            personal_limit=row['nPersonalLimit'], combine_limit=row['isCombineLimit'],
            reference_price=row['bReferencePrice'], suit_subitems=row['szSuitSubItemIDsArray'],
            time_limit_condition=row['timeLimitCondition'], max_buy_num=row['nMaxBuyNum'],
            teji=[row['nTeJi1'], row['nTeJi2']], refresh_mode=row['nRefreshMode'],
            refresh_parameter=row['szRefreshParameter'], refresh_start=row['szRefreshStartTime'],
            refresh_end=row['szRefreshEndTime'], sale_end=row['szSaleEndTime'],
            personal_inventory_max=row['nPersonalInventoryMax'], buy_condition=row['buyCondition'])
        costs = [dict(money_type=row[f'nMoneyType{i}'], cost_param1=row[f'nCost{i}Param1'],
                      price_param1=row[f'nPrice{i}Param1Array'], cost_range=row[f'nCost{i}Range'],
                      cost_param2=row[f'nCost{i}Param2Array']) for i in range(1, 4)]
        shelves[str(row['dwID'])] = dict(shelf_id=row['dwID'], item_id=row['dwItemID'], item_name=row['szName'],
            quantity_per_unit=row['nPackNum'], source=source, costs=costs, minimum_level=0,
            condition_blockers=['buy_condition'] if row['buyCondition'] else [])
    return dict(shops={str(SHOP):dict(attributes=original['shop'], shelf_ids=list(map(int, shelves)))}, shelves=shelves)


@cache
def condition(script):
    if not script:
        return None, ''
    match = re.fullmatch(r'if (.+?)\s+then return true else LuaSendNotice[(]"([^"]+)"[)] return false end', script)
    if match is None:
        raise ValueError('魅力商店原条件格式不匹配')
    expr = ast.parse(match[1].strip(), mode='eval').body
    functions = {'ActorGetCharmValue': 0, 'IsCollectFashionForever': 1, 'IsAchvComplete': 1,
                 'CheckActorMinLevel': 1, 'GetActorTotalSigninDays': 0, 'LuaGetShenBingTotalLv': 1,
                 'CheckIsPlotCompleted': 1}
    for node in ast.walk(expr):
        if isinstance(node, ast.Call):
            if (not isinstance(node.func, ast.Name) or node.func.id not in functions or node.keywords
                    or len(node.args) != functions[node.func.id]
                    or any(not isinstance(arg, ast.Constant) or type(arg.value) is not int for arg in node.args)):
                raise ValueError('魅力商店原条件函数不匹配')
        elif not isinstance(node, (ast.BoolOp, ast.And, ast.Or, ast.Compare, ast.Gt, ast.GtE,
                                   ast.Name, ast.Load, ast.Constant)):
            raise ValueError('魅力商店原条件表达式不匹配')
    return expr, match[2]


def quote(market, row, now):
    source, costs = row['source'], row['costs']
    condition(source['buy_condition'])
    if (source['shop_ids'] != [SHOP] or source['limited'] or source['combine_limit']
            or source['reference_price'] or source['suit_subitems'] or source['time_limit_condition']
            or any(source['teji']) or source['personal_inventory_max']
            or any(source[key] for key in ('refresh_start', 'refresh_end', 'sale_end'))
            or source['refresh_mode'] not in (0, 4)
            or source['refresh_parameter'] != ('1-00:01' if source['refresh_mode'] == 4 else '')
            or row['quantity_per_unit'] != 1 or source['bound'] != 1
            or [cost['money_type'] for cost in costs] != [2, 0, 0]
            or any(cost['price_param1'] or cost['cost_range'] or cost['cost_param2'] for cost in costs)
            or costs[0]['cost_param1'] <= 0):
        raise ValueError('魅力商店原货架配置不匹配')
    key = f'market.shelf.{row["shelf_id"]}'
    if source['refresh_mode'] == 4:
        from native_market import voucher_month_start
        key += '.month.' + voucher_month_start(now).strftime('%Y%m')
    offer = Offer(key, row['item_id'], 1, 'bound_silver', costs[0]['cost_param1'], 1,
                  purchase_limit=source['personal_limit'] or None)
    market.mall.store._offer(offer)
    return offer, (costs[0]['cost_param1'], 0, 0)


def check(row, state, role):
    from achievement_progress import completed
    from wardrobe_achievements import role_charm
    expr, notice = condition(row['source']['buy_condition'])
    if expr is None:
        return
    functions = dict(ActorGetCharmValue=lambda: role_charm(state),
        IsCollectFashionForever=lambda fid: state.fashion_owned.get(fid) == 0,
        IsAchvComplete=lambda aid: aid in completed(state),
        CheckActorMinLevel=lambda level: role is not None and role['level'] >= level,
        CheckIsPlotCompleted=lambda pid: {3131: plot_status(state)}[pid] == 2,
        GetActorTotalSigninDays=lambda: state.welfare['total'],
        LuaGetShenBingTotalLv=lambda sid: state.shenbing['rows'].get(sid, {}).get('level', 0))

    def evaluate(node):
        if isinstance(node, ast.Call):
            return functions[node.func.id](*(arg.value for arg in node.args))
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.BoolOp):
            return (all if isinstance(node.op, ast.And) else any)(evaluate(child) for child in node.values)
        left = evaluate(node.left)
        for op, right in zip(node.ops, node.comparators, strict=True):
            value = evaluate(right)
            if not (left > value if isinstance(op, ast.Gt) else left >= value):
                return False
            left = value
        return True

    if not evaluate(expr):
        raise PurchaseError(notice)


def next_refresh(now):
    from native_market import voucher_month_start
    return int((voucher_month_start(now) + timedelta(days=31)).replace(day=1).timestamp())
