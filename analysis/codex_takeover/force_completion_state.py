"""真实势力完成、日轮和减负回执；奖励由同一PurchaseStore提案提交。"""
import copy
from functools import lru_cache
import json
from pathlib import Path
import re
import struct
from daily_calendar_state import day_start, DAY_SECONDS
import force_calendar_state

ITEM = 9554049


@lru_cache(maxsize=1)
def catalog():
    return json.loads((Path(__file__).resolve().parent / 'static/calendar/resources_force_quick_catalog.json').read_text(encoding='utf-8'))


def initial():
    return dict(day=0, level=0, rounds=0, count=0, accepted_at=0, ready_at=0, finished={}, history={})


def validate(progress):
    if type(progress) is not dict or set(progress) != set(initial()):
        raise ValueError('势力完成存档字段错误')
    if any(type(progress[key]) is not int for key in ('day', 'level', 'rounds', 'count', 'accepted_at', 'ready_at')):
        raise ValueError('势力完成数值类型错误')
    if not 0 <= progress['level'] <= 200 or not 0 <= progress['rounds'] <= 3 or progress['count'] not in (0, 1):
        raise ValueError('势力完成等级或轮次错误')
    if not progress['level']:
        if progress != initial():
            raise ValueError('势力完成未初始化时不能携带回执')
        return
    day = progress['day']
    if day_start(day) != day or not 0 <= progress['ready_at'] <= 2**63 - 1:
        raise ValueError('势力完成日期或冷却错误')
    active = progress['level'] >= 71 and progress['rounds'] < 3
    if (active and not day <= progress['accepted_at'] < day + DAY_SECONDS
            or not active and progress['accepted_at'] != 0
            or progress['rounds'] == 3 and progress['count']):
        raise ValueError('势力日轮接取时间或最终目标状态错误')
    history, finished = progress['history'], progress['finished']
    if type(history) is not dict or len(history) > 4096 or type(finished) is not dict or len(finished) > 40:
        raise ValueError('势力完成回执容量或格式错误')
    data = force_calendar_state.catalog()
    for token, receipt in history.items():
        if type(token) is not str or re.fullmatch(r'[a-f0-9]{32}\.[a-f0-9]{64}', token) is None:
            raise ValueError('势力完成事务编号错误')
        if type(receipt) is not dict or set(receipt) != {'tasks', 'rounds', 'guild_no_recipient', 'bound', 'completed_at', 'result_hex'}:
            raise ValueError('势力完成事务字段错误')
        if (type(receipt['rounds']) is not int or receipt['rounds'] not in (0, 1)
                or type(receipt['bound']) is not int or receipt['bound'] not in (0, 1)
                or type(receipt['completed_at']) is not int or not 0 <= receipt['completed_at'] <= 2**31 - 1
                or type(receipt['guild_no_recipient']) is not int
                or receipt['guild_no_recipient'] not in (0, receipt['rounds'] * 150000)):
            raise ValueError('势力完成事务奖励或时间错误')
        tasks = receipt['tasks']
        if type(tasks) is not list or not 1 <= len(tasks) <= 2:
            raise ValueError('势力减负完成数量错误')
        ids = []
        for row in tasks:
            if type(row) is not dict or set(row) != {'id', 'period'} or type(row['id']) is not int or str(row['id']) not in catalog()['tasks']:
                raise ValueError('势力完成事务任务编号错误')
            if type(row['period']) is not int or day_start(row['period']) != row['period'] or row['period'] > receipt['completed_at']:
                raise ValueError('势力完成事务分配日期错误')
            ids.append(row['id'])
        if len(set(ids)) != len(ids):
            raise ValueError('势力减负同笔重复完成任务')
        wire = receipt['result_hex']
        if type(wire) is not str or re.fullmatch(r'[a-f0-9]{50}', wire) is None:
            raise ValueError('势力完成回执消息错误')
        size, mid, selector, action, error, template, _ = struct.unpack('>IIIBiIi', bytes.fromhex(wire))
        if (size, mid, selector, action, error, template) != (25, 0x3e81, 0x3e81, 3, 0, ITEM):
            raise ValueError('势力完成回执不是同一道具成功消息')
    for key, row in finished.items():
        if type(key) is not str or key not in data['tasks'] or type(row) is not dict or set(row) != {'period', 'expires', 'quest_id', 'token'}:
            raise ValueError('势力已完成任务字段错误')
        task = data['tasks'][key]
        if task['quest_type'] == 'RES_FORCE_TASK_ALLIANCE' or row['quest_id'] != task['quest_id']:
            raise ValueError('势力已完成任务的原Quest不符')
        if type(row['period']) is not int or type(row['expires']) is not int:
            raise ValueError('势力已完成任务时间错误')
        if type(row['token']) is not str:
            raise ValueError('势力已完成事务引用错误')
        group = data['groups'][str(task['group'])]
        if row['expires'] != row['period'] + group['expires_days'] * DAY_SECONDS or not day < row['expires'] <= 2**31 - 1:
            raise ValueError('势力已完成任务过期时间错误')
        receipt = history.get(row['token'])
        if receipt is None or dict(id=int(key), period=row['period']) not in receipt['tasks']:
            raise ValueError('势力已完成任务缺少实际事务回执')


def prepare(state, level, now):
    old = state.force_completion
    validate(old)
    if type(level) is not int or not 1 <= level <= 200:
        raise ValueError('势力完成角色等级错误')
    day = day_start(now)
    if old['level'] and day < old['day']:
        raise ValueError('当前时间早于已保存的势力日轮')
    result = copy.deepcopy(old)
    if not old['level'] or old['day'] != day:
        result.update(rounds=0, count=0, accepted_at=int(now) if level >= 71 else 0)
    elif old['level'] < 71 <= level and old['rounds'] < 3:
        result['accepted_at'] = int(now)
    if level < 71:
        result['accepted_at'] = 0
    result.update(day=day, level=level)
    assignments = state.force_calendar['tasks']
    result['finished'] = {key: row for key, row in result['finished'].items()
                          if row['expires'] > day and (key not in assignments or assignments[key]['period'] == row['period'])}
    validate(result)
    state.force_completion = result
    return result


def daily_quest(level):
    return next((int(qid), row) for qid, row in catalog()['daily'].items()
                if row['min_level'] <= level and (row['max_level'] == 0 or level <= row['max_level']))
