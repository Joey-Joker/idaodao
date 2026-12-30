"""所属领地的建设、木矿采购与施工账目。"""
from bisect import bisect_right
from copy import deepcopy
from functools import cache
import json
from pathlib import Path
import re
import struct

from actor_activity_state import DAY, day_start
from skill_protocol import response

BUILD_REQ, BUILD_RSP = 0x5029, 0x502a
STOP_REQ, STOP_RSP = 0x502d, 0x502e
RUIN_REQ, RUIN_RSP = 0x502f, 0x5030
BUY_REQ, BUY_RSP = 0x5e23, 0x5e24
ACTIONS = {BUILD_REQ: 'manor_build', STOP_REQ: 'manor_stop', RUIN_REQ: 'manor_ruin', BUY_REQ: 'manor_buy'}
BUILD_AUTH, BUY_AUTH = 1 << 33, 1 << 31
RESOURCE_MAX = 2**31 - 1


@cache
def rules():
    path = Path(__file__).resolve().parent / 'static/social/family_manor_buildings.json'
    return json.loads(path.read_bytes())


@cache
def prices():
    path = Path(__file__).resolve().parent / 'static/social/family_union_table.xml'
    raw = path.read_text(encoding='utf-8')
    return tuple(tuple(int(value) for value in re.findall(fr'<iManor{kind}BuyMoney v="(\d+)"/>', raw))
                 for kind in ('Wood', 'Mineral'))


def profile(kind, level):
    return rules()['levels'][str(kind)][str(level)]


def manor_level(state):
    return min(len(rules()['manor_exps']), 1 + bisect_right(rules()['manor_exps'], state['exp']))


def project(site, saved, now):
    today = day_start(now)
    if saved is None:
        return dict(site=site['id'], day=today, exp=0, resources=[site['wood'], site['mineral']],
                    purchases=[0, 0], buildings={}, build_points=site['build_points'])
    if saved['site'] != site['id']:
        raise ValueError('帮派领地与施工账目不一致。')
    state = deepcopy(saved)
    state.setdefault('build_points', site['build_points'])
    if today <= state['day']:
        return state
    output = rules()['resource_output']
    while state['day'] < today:
        active = [row for _, row in sorted(state['buildings'].items(), key=lambda item: int(item[0]))
                  if row['started'] and not row['paused']]
        days = 1 if active else (today-state['day'])//DAY
        for resource, kind in enumerate((10, 9)):
            income = sum(output[row['level']] for row in state['buildings'].values() if row['kind'] == kind)
            state['resources'][resource] = min(RESOURCE_MAX, state['resources'][resource]+income*days)
        if not active:
            break
        share, extra = divmod(rules()['daily_exp'], len(active))
        for i, row in enumerate(active):
            needed = profile(row['kind'], row['level']+1)['exp']
            gained = min(needed-row['exp'], share+(i < extra))
            row['exp'] += gained
            state['exp'] += gained
            if row['exp'] == needed:
                row.update(level=row['level']+1, exp=0, started=0, paused=False, pauses=0)
        state['day'] += DAY
    state.update(day=today, purchases=[0, 0])
    return state


def apply(state, mid, request, now, money, power):
    """更新尚未提交的领地账目，返回帮资与行动力扣款及回包中的建筑级别。"""
    if day_start(now) < state['day']:
        raise ValueError('当前时间早于领地账期。')
    if mid == BUY_REQ:
        resource = request['resource']
        bought = state['purchases'][resource]
        fees = prices()[resource]
        if bought == len(fees):
            raise ValueError('该资源今日购买次数已用完。')
        fee = fees[bought]
        if money < fee:
            raise ValueError('帮派资金不足。')
        if state['resources'][resource]+500 > RESOURCE_MAX:
            raise ValueError('领地资源将超出上限。')
        state['resources'][resource] += 500
        state['purchases'][resource] += 1
        return fee, 0, 0

    config = rules()
    slots = config['slots'][str(state['site'])]
    key = str(request['slot'])
    if key not in slots:
        raise ValueError('该槽位不属于本帮领地。')
    slot = slots[key]
    buildings = state['buildings']
    current = buildings.get(key)
    if mid == BUILD_REQ:
        kind = request['kind']
        if all(config['apps'][str(app)]['type'] != kind for app in slot['choices']):
            raise ValueError('此槽位无法建造所选建筑。')
        if current is not None and (current['kind'] != kind or current['started']):
            raise ValueError('该槽位已有其他建筑或正在施工。')
        level = current['level'] if current is not None else 0
        target = config['levels'][str(kind)].get(str(level+1))
        if target is None:
            raise ValueError('建筑已达到最高等级。')
        main_level = max((row['level'] for sid, row in buildings.items() if not slots[sid]['main']), default=0)
        if (manor_level(state) < max(slot['manor'], target['manor'])
                or main_level < max(slot['main'], target['main'])):
            raise ValueError('领地或主建筑等级不足。')
        if money < target['money'] or power < target['power']:
            raise ValueError('帮派资金或行动力不足。')
        if state['resources'][0] < target['wood'] or state['resources'][1] < target['mineral']:
            raise ValueError('领地木材或铁矿不足。')
        state['resources'][0] -= target['wood']
        state['resources'][1] -= target['mineral']
        buildings[key] = dict(kind=kind, level=level, exp=0, started=now, paused=False, pauses=0)
        return target['money'], target['power'], level

    if current is None:
        raise ValueError('该槽位还没有建筑。')
    level = current['level']
    if mid == STOP_REQ:
        stopping = request['flag'] == 0
        if not current['started'] or current['paused'] == stopping:
            raise ValueError('建筑当前施工状态不允许此操作。')
        if stopping and current['pauses'] == config['stop_limit']:
            raise ValueError('本次施工暂停次数已用完。')
        current['paused'] = stopping
        current['pauses'] += int(stopping)
        return 0, 0, level

    if not slot['main'] and len(buildings) > 1:
        raise ValueError('请先拆除依附于主建筑的功能建筑。')
    cost = profile(current['kind'], level)['ruin']
    if power < cost:
        raise ValueError('帮派行动力不足。')
    del buildings[key]
    return 0, cost, level


def result(mid, request, *, error=0, kind=0, level=0):
    if mid == BUY_REQ:
        return response(BUY_RSP, struct.pack('>Bi', request.get('resource', 0), error))
    slot = request.get('slot', 0)
    if mid == BUILD_REQ:
        return response(BUILD_RSP, struct.pack('>iiB', error, slot, request.get('kind', 0)))
    if mid == STOP_REQ:
        return response(STOP_RSP, struct.pack('>iiBBB', error, slot, kind, level, request.get('flag', 0)))
    return response(RUIN_RSP, struct.pack('>ii', error, slot))


def encode_rows(state, order_book, family, now):
    import family_manor_production as production
    from family_tech import building_durability

    rows = bytearray()
    for slot, row in sorted(state['buildings'].items(), key=lambda item: int(item[0])):
        kind, level = row['kind'], row['level']
        hp = profile(kind, level)['hp']
        if level:
            hp += building_durability(family, kind)
        rows.extend(struct.pack('>iBBiBBiii', int(slot), kind, level, row['exp'],
                                bool(row['started']), row['paused'], 0, row['started'], hp))
        rows.extend(production.encode_status(state['site'], int(slot), family['id'], order_book, now)
                    if order_book is not None and kind == production.KIND and level else bytes(32))
    return bytes(rows)


def validate(state):
    from social_state import _integer

    if type(state) is not dict or state.keys()-{'build_points'} != {'site', 'day', 'exp', 'resources', 'purchases', 'buildings'}:
        raise ValueError('无效领地施工账目。')
    if 'build_points' in state:
        _integer(state['build_points'], 0, 2**31-1, 'manor.build_points')
    _integer(state['site'], 1, len(rules()['slots']), 'manor.site')
    for field in ('day', 'exp'):
        _integer(state[field], 0, 2**31-1, f'manor.{field}')
    if state['day'] != day_start(state['day']):
        raise ValueError('无效领地施工账期。')
    for field, limits in (('resources', (RESOURCE_MAX, RESOURCE_MAX)), ('purchases', tuple(map(len, prices())))):
        values = state[field]
        if type(values) is not list or len(values) != 2:
            raise ValueError('无效领地木矿账目。')
        for value, limit in zip(values, limits):
            _integer(value, 0, limit, f'manor.{field}')
    config = rules()
    slots = config['slots'][str(state['site'])]
    buildings = state['buildings']
    if type(buildings) is not dict or not buildings.keys() <= slots.keys():
        raise ValueError('无效领地建筑槽位。')
    for key, row in buildings.items():
        if (type(row) is not dict or row.keys() != {'kind', 'level', 'exp', 'started', 'paused', 'pauses'}
                or type(row['kind']) is not int or type(row['paused']) is not bool
                or all(config['apps'][str(app)]['type'] != row['kind'] for app in slots[key]['choices'])):
            raise ValueError('无效领地建筑。')
        for field in ('level', 'exp', 'started', 'pauses'):
            _integer(row[field], 0, 2**31-1, f'manor.building.{field}')
        levels = config['levels'][str(row['kind'])]
        if (str(row['level']) not in levels or row['pauses'] > config['stop_limit']
                or row['started'] and (str(row['level']+1) not in levels
                                       or row['exp'] >= profile(row['kind'], row['level']+1)['exp'])
                or not row['started'] and (not row['level'] or row['exp'] or row['paused'] or row['pauses'])):
            raise ValueError('无效领地建筑进度。')
