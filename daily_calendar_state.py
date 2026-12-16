"""每日必玩池的角色状态；北京时间十点补额，由统一存档事务提交。"""
import copy
import math
import re
import struct

MAX_DAY = 2**31 - 1
MAX_POOL = 2**64 - 1
MAX_ID = 2**31 - 1
DAY_SECONDS = 86400
RESET_UTC = 2 * 3600


def initial():
    return dict(day=0, level=0, exp_pool=[0] * 6, xiuwei_pool=[0] * 6,
                ready_at={}, history={})


def day_start(now):
    if type(now) not in (int, float) or (type(now) is float and not math.isfinite(now)):
        raise ValueError('每日必玩当前时间错误')
    if not -2**31 <= now <= MAX_DAY + DAY_SECONDS:
        raise ValueError('每日必玩当前时间超出原生时间范围')
    day = math.floor((now - RESET_UTC) / DAY_SECONDS) * DAY_SECONDS + RESET_UTC
    if not -2**31 <= day <= MAX_DAY:
        raise ValueError('每日必玩周期超出原生时间范围')
    return day


def validate(progress):
    if type(progress) is not dict or set(progress) != set(initial()):
        raise ValueError('每日必玩存档字段错误')
    if type(progress['day']) is not int or not -2**31 <= progress['day'] <= MAX_DAY:
        raise ValueError('每日必玩周期错误')
    if type(progress['level']) is not int or not 0 <= progress['level'] <= 200:
        raise ValueError('每日必玩等级错误')
    if progress['level']:
        if day_start(progress['day']) != progress['day']:
            raise ValueError('每日必玩周期必须为北京时间十点')
    elif progress != initial():
        raise ValueError('每日必玩未初始化时不能携带进度')
    for name in ('exp_pool', 'xiuwei_pool'):
        values = progress[name]
        if (type(values) is not list or len(values) != 6
                or any(type(value) is not int or not 0 <= value <= MAX_POOL for value in values)):
            raise ValueError('每日必玩池必须为六项 uint64')
    ready = progress['ready_at']
    if type(ready) is not dict or len(ready) > 4096:
        raise ValueError('每日必玩冷却记录容量或格式错误')
    for key, value in ready.items():
        if (type(key) is not str or re.fullmatch(r'[1-9][0-9]{0,9}', key) is None
                or int(key) > MAX_ID or type(value) is not int or not 0 <= value <= 2**63 - 1):
            raise ValueError('每日必玩冷却编号或时间错误')
    history = progress['history']
    if type(history) is not dict or len(history) > 4096:
        raise ValueError('每日必玩事务记录容量或格式错误')
    for key, receipt in history.items():
        if type(key) is not str or re.fullmatch(r'[a-f0-9]{32}\.[a-f0-9]{64}', key) is None:
            raise ValueError('每日必玩事务编号错误')
        if type(receipt) is not dict or set(receipt) != {'template_id', 'bound', 'result_hex'}:
            raise ValueError('每日必玩事务记录字段错误')
        if (type(receipt['template_id']) is not int or not 1 <= receipt['template_id'] <= MAX_ID
                or type(receipt['bound']) is not int or receipt['bound'] not in (0, 1)):
            raise ValueError('每日必玩事务物品或绑定标记错误')
        packet = receipt['result_hex']
        if type(packet) is not str or re.fullmatch(r'(?:[a-f0-9]{2}){12,8000}', packet) is None:
            raise ValueError('每日必玩事务响应错误')
        raw = bytes.fromhex(packet)
        size, mid, selector = struct.unpack_from('>III', raw)
        if size != len(raw) or mid != selector or mid == 0:
            raise ValueError('每日必玩事务响应头错误')


def prepare(state, role_level, now, catalog):
    progress = state.daily_calendar
    validate(progress)
    if type(role_level) is not int or not 1 <= role_level <= 200:
        raise ValueError('每日必玩角色等级错误')
    current_day = day_start(now)
    if progress['level'] and current_day < progress['day']:
        raise ValueError('当前时间早于已保存的每日必玩周期')
    row = catalog['growth'][str(role_level)]
    names = ('ullKillMonsterExpPoolSupply', 'ullKillMonsterExpPoolMax',
             'iPaoZaoExpDaily', 'iPaoZaoExpPoolMax',
             'iPaoZaoXiuWeiDaily', 'iPaoZaoXiuWeiPoolMax')
    if any(type(row[name]) is not int or not 0 <= row[name] <= MAX_POOL for name in names):
        raise ValueError('原始每日必玩补额或上限错误')
    if progress['level'] == role_level and current_day == progress['day']:
        return progress
    fresh = copy.deepcopy(progress)
    if not progress['level']:
        # 本地离线策略：首次只补当前周期一份，不追补角色创建之前的日期。
        days, supply = 1, row
    else:
        days = (current_day - progress['day']) // DAY_SECONDS
        supply = catalog['growth'][str(progress['level'])]
        if any(type(supply[name]) is not int or not 0 <= supply[name] <= MAX_POOL for name in names):
            raise ValueError('原始每日必玩补额或上限错误')
    for pool, index, daily, maximum in (
            ('exp_pool', 0, 'ullKillMonsterExpPoolSupply', 'ullKillMonsterExpPoolMax'),
            ('exp_pool', 5, 'iPaoZaoExpDaily', 'iPaoZaoExpPoolMax'),
            ('xiuwei_pool', 5, 'iPaoZaoXiuWeiDaily', 'iPaoZaoXiuWeiPoolMax')):
        # 未观测到中间改级的时刻；已过去的周期按上次对齐等级计算。
        fresh[pool][index] = min(row[maximum], fresh[pool][index] + days * supply[daily])
    fresh.update(day=current_day, level=role_level)
    validate(fresh)
    state.daily_calendar = fresh
    return fresh
