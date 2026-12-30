"""师妹每日信任度、每周口味和原料理奖励的离线规则。"""
import json
from functools import lru_cache
from secrets import randbelow

from native_child_catalog import RESOURCE_DIR, common, rows

TRUST = 10
DAY = 86400


def daily_boundary(now):
    cfg = common()
    offset = int(cfg['iXinQingDecHour']) * 3600 + int(cfg['iXinQingDecMinute']) * 60 - 28800
    return (now - offset) // DAY * DAY + offset


def week(now):
    # UTC+8自然周，周一00:00刷新。
    return ((now + 28800) // DAY + 3) // 7


def new_flavor(now):
    return [randbelow(6) + 1, 0, int(common()['iWeeklyFavorTime']), now]


def due(state, now):
    boundary = daily_boundary(now)
    cursor = state.get('care_updated', {})
    return any(cursor.get(str(child['rid']), -1) < boundary or not child['flavor'][0]
               or week(child['flavor'][3]) < week(now) for child in state['children'])


def settle(state, now):
    cfg = common()
    boundary = daily_boundary(now)
    bands = list(zip(*(map(int, cfg[key].split(';')) for key in
                      ('iXinQingDecLowerBound', 'iXinQingDecUpperBound', 'iXinQingDecValue'))))
    changed = []
    for child in state['children']:
        rid = str(child['rid'])
        cursor = state.setdefault('care_updated', {})
        initialized = rid in cursor
        previous = cursor.get(rid, boundary)
        before = child['powers'][TRUST][0]
        value = before
        for _ in range(max(0, (boundary - previous) // DAY)):
            if value == 0:
                break
            decrement = next(amount for lower, upper, amount in bands if lower <= value <= upper)
            value = max(0, value - decrement)
        child['powers'][TRUST][0] = value
        cursor[rid] = max(previous, boundary)
        flavor = child['flavor']
        refreshed = not initialized or not flavor[0] or week(flavor[3]) < week(now)
        if refreshed:
            flavor[:] = new_flavor(now)
        if before != value or refreshed:
            changed.append((child, before, value))
    return changed


@lru_cache(maxsize=1)
def foods():
    data = json.loads((RESOURCE_DIR / 'companion_care_original_20261123.json').read_text(encoding='utf8'))
    return {int(tid): row for tid, row in data['foods'].items()}


@lru_cache(maxsize=1)
def flavor_rewards():
    result = {}
    for row in rows('flavor_rewards'):
        rewards = []
        for power, value, weight in zip(row['PowerType'].split(';'), row['PowerValue'].split(';'),
                                        row['PowerWeight'].split(';'), strict=True):
            if power != 'E_CPT_XinQing':
                raise ValueError('尚未实现的料理奖励属性：' + power)
            rewards.append((2, int(value), int(weight)))
        if 'TourCount' in row:
            rewards.extend((3, int(value), int(weight)) for value, weight in
                           zip(row['TourCount'].split(';'), row['TourWeight'].split(';'), strict=True))
        result[int(row['FoodLevel'])] = rewards
    return result


def food_reward(template, flavor):
    food = foods()[template]
    if flavor not in food['flavors']:
        return 0, 2, 0
    rewards = flavor_rewards()[food['level']]
    choice = randbelow(sum(weight for _, _, weight in rewards))
    for kind, value, weight in rewards:
        choice -= weight
        if choice < 0:
            return 1, kind, value
    raise AssertionError('师妹料理奖励权重错误')
