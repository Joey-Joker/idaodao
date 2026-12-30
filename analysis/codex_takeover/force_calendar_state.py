"""势力任务原分组、日期和等级分配；保存真实分配，不代替任务完成。"""
import copy
from datetime import datetime, timezone, timedelta
from functools import lru_cache
import hashlib
import json
from pathlib import Path

from daily_calendar_state import day_start, DAY_SECONDS

POLICY = 'offline-original-force-schedule-sha256-v1'


@lru_cache(maxsize=1)
def catalog():
    return json.loads((Path(__file__).resolve().parent / 'static/calendar/resources_force_calendar_catalog.json').read_text(encoding='utf-8'))


def initial():
    return dict(day=0, level=0, allocations={}, tasks={})


def validate(progress):
    if type(progress) is not dict or set(progress) != set(initial()):
        raise ValueError('势力分配存档字段错误')
    if type(progress['day']) is not int or type(progress['level']) is not int or not 0 <= progress['level'] <= 200:
        raise ValueError('势力分配等级错误')
    if not progress['level']:
        if progress != initial():
            raise ValueError('势力分配未初始化时不能携带任务')
        return
    day = progress['day']
    if type(day) is not int or day_start(day) != day:
        raise ValueError('势力分配周期不是北京时间十点')
    allocations, tasks = progress['allocations'], progress['tasks']
    if type(allocations) is not dict or len(allocations) > 7 or type(tasks) is not dict or len(tasks) > 40:
        raise ValueError('势力分配数量超过原生范围')
    data = catalog()
    for key, ids in allocations.items():
        if type(key) is not str:
            raise ValueError('势力分配日期格式错误')
        try:
            period = int(key)
        except ValueError as error:
            raise ValueError('势力分配日期格式错误') from error
        if str(period) != key or day_start(period) != period or not day - 6 * DAY_SECONDS <= period <= day:
            raise ValueError('势力分配日期超出保留期')
        if type(ids) is not list or len(ids) > 40 or any(type(tid) is not int or str(tid) not in data['tasks'] for tid in ids) or len(set(ids)) != len(ids):
            raise ValueError('势力分配编号或重复记录错误')
        counts = {}
        weekday = datetime.fromtimestamp(period, timezone(timedelta(hours=8))).isoweekday()
        for tid in ids:
            group = str(data['tasks'][str(tid)]['group'])
            config = data['groups'][group]
            if weekday not in config['weekdays'] or config['probability'] != 100:
                raise ValueError('势力分配不在原投放星期或已停用')
            counts[group] = counts.get(group, 0) + 1
        if any(count > data['groups'][gid]['count'] for gid, count in counts.items()):
            raise ValueError('势力分配超过原分组配额')
        if sum(count for gid, count in counts.items() if not data['groups'][gid]['guaranteed']) > data['random_limit']:
            raise ValueError('势力普通随机任务超过原总配额')
    for key, row in tasks.items():
        if type(key) is not str or key not in data['tasks'] or type(row) is not dict or set(row) != {'period', 'expires'}:
            raise ValueError('势力活动任务记录错误')
        period, expires = row['period'], row['expires']
        if type(period) is not int or type(expires) is not int or int(key) not in allocations.get(str(period), ()):
            raise ValueError('势力活动任务缺少真实分配记录')
        group = data['groups'][str(data['tasks'][key]['group'])]
        if expires != period + group['expires_days'] * DAY_SECONDS or not day < expires <= 2**31 - 1:
            raise ValueError('势力活动任务过期时间错误')


def _grant(progress, actor, level, period, data):
    granted = progress['allocations'].setdefault(str(period), [])
    counts = {}
    for tid in granted:
        gid = str(data['tasks'][str(tid)]['group'])
        counts[gid] = counts.get(gid, 0) + 1
    weekday = datetime.fromtimestamp(period, timezone(timedelta(hours=8))).isoweekday()
    eligible = []
    for tid, task in data['tasks'].items():
        gid = str(task['group'])
        group = data['groups'][gid]
        if group['probability'] not in (0, 100):
            raise ValueError('原势力分组出现尚未恢复的概率配置')
        if (weekday in group['weekdays'] and group['probability'] and group['count']
                and task['min_level'] <= level <= task['max_level'] and int(tid) not in granted):
            rank = hashlib.sha256(f'{actor}:{period}:{tid}'.encode('ascii')).digest()
            eligible.append((rank, int(tid), gid))
    eligible.sort()
    ordinary = sum(count for gid, count in counts.items() if not data['groups'][gid]['guaranteed'])
    for guaranteed in (True, False):
        for _, tid, gid in eligible:
            group = data['groups'][gid]
            if group['guaranteed'] != guaranteed or counts.get(gid, 0) >= group['count']:
                continue
            if not guaranteed and ordinary >= data['random_limit']:
                break
            granted.append(tid)
            counts[gid] = counts.get(gid, 0) + 1
            if not guaranteed:
                ordinary += 1
            progress['tasks'][str(tid)] = dict(period=period, expires=period + group['expires_days'] * DAY_SECONDS)


def prepare(state, actor, level, now):
    current = state.force_calendar
    validate(current)
    if type(actor) is not int or not 0 < actor < 2**64 or type(level) is not int or not 1 <= level <= 200:
        raise ValueError('势力分配角色或等级错误')
    day = day_start(now)
    if current['level'] and day < current['day']:
        raise ValueError('当前时间早于已保存的势力分配周期')
    if current['level'] == level and current['day'] == day:
        return current
    result = copy.deepcopy(current)
    data = catalog()
    if not current['level']:
        periods = (day,)
    elif current['day'] == day:
        periods = (day,)
    else:
        periods = range(max(current['day'] + DAY_SECONDS, day - 6 * DAY_SECONDS), day + 1, DAY_SECONDS)
    for period in periods:
        # 同日升级只填充新开放的槽位；已完成/已分配编号继续占据该周期名额。
        period_level = level if period == day else current['level']
        result['tasks'] = {key: row for key, row in result['tasks'].items() if row['expires'] > period}
        result['allocations'] = {key: ids for key, ids in result['allocations'].items() if int(key) >= period - 6 * DAY_SECONDS}
        _grant(result, actor, period_level, period, data)
    result['day'], result['level'] = day, level
    validate(result)
    state.force_calendar = result
    return result
