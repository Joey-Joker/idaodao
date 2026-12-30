"""独立角色活跃银行；原等级上限和北京时间零点，不双记周目标经验。"""
import copy
from functools import lru_cache
import math
from pathlib import Path
import xml.etree.ElementTree as ET

POLICY = 'offline-quest-active-independent-bank-v1'
DAY = 86400
OFFSET = 8 * 3600


def initial():
    return dict(day=0, level=0, active=0, daily=0, updated_at=0)


def day_start(now):
    if type(now) not in (int, float) or not math.isfinite(now) or not 0 <= now <= 2**31 - 1:
        raise ValueError('角色活跃时间超出原生范围')
    return math.floor((now + OFFSET) / DAY) * DAY - OFFSET


@lru_cache(maxsize=1)
def catalog():
    raw = (Path(__file__).resolve().parent / 'static/calendar/protocol_ActivePointActorTable.xml').read_text(encoding='utf-8')
    root = ET.fromstring(raw.replace('[XlsProp]', 'XlsProp'))
    return tuple({key: int(row.attrib[key]) for key in ('nMinLevel', 'nMaxLevel', 'nMaxActive', 'nMaxActiveDaily')}
                 for row in root.iter('mActivePointActorCfg') if 'nID' in row.attrib)


def limits(level):
    return next((row['nMaxActive'], row['nMaxActiveDaily']) for row in catalog()
                if row['nMinLevel'] <= level <= row['nMaxLevel'])


def validate(progress):
    if type(progress) is not dict or set(progress) != set(initial()):
        raise ValueError('角色活跃存档字段错误')
    if any(type(value) is not int for value in progress.values()) or not 0 <= progress['level'] <= 200:
        raise ValueError('角色活跃字段或等级错误')
    if not progress['level']:
        if progress != initial():
            raise ValueError('角色活跃未初始化时不能携带余额')
        return
    maximum, daily_maximum = limits(progress['level'])
    if (not 0 <= progress['updated_at'] <= 2**31 - 1
            or day_start(progress['updated_at']) != progress['day']
            or not 0 <= progress['active'] <= maximum
            or not 0 <= progress['daily'] <= daily_maximum):
        raise ValueError('角色活跃余额、日额度或更新时间错误')


def prepare(state, level, now):
    current = state.actor_activity
    validate(current)
    if type(level) is not int or not 1 <= level <= 200:
        raise ValueError('角色活跃等级错误')
    day = day_start(now)
    if current['level'] and day < current['day']:
        raise ValueError('当前时间早于已保存的角色活跃周期')
    if current['level'] == level and current['day'] == day:
        return current
    result = copy.deepcopy(current)
    if not current['level'] or current['day'] != day:
        result['daily'] = 0
    result.update(day=day, level=level, updated_at=int(now))
    validate(result)
    state.actor_activity = result
    return result


def credit(state, level, amount, now):
    if type(amount) is not int or amount < 0:
        raise ValueError('角色活跃奖励数量错误')
    # 本地结算采用整笔额度检查，满额时让外层奖励事务保留任务/物品，不静默丢奖励。
    progress = copy.deepcopy(prepare(state, level, now))
    maximum, daily_maximum = limits(level)
    if progress['active'] + amount > maximum or progress['daily'] + amount > daily_maximum:
        raise ValueError('角色活跃已达到总额或每日上限')
    progress.update(active=progress['active'] + amount, daily=progress['daily'] + amount, updated_at=int(now))
    validate(progress)
    state.actor_activity = progress
    return progress
