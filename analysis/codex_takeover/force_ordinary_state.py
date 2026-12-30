"""普通势力任务的真实持有目标和按分配期去重的完成记录。"""
import copy
from functools import lru_cache
import json
from pathlib import Path

from daily_calendar_state import day_start, DAY_SECONDS
import force_calendar_state
from quest_protocol import AcceptedQuest


@lru_cache(maxsize=1)
def catalog():
    return json.loads((Path(__file__).resolve().parent / 'static/calendar/resources_force_ordinary_catalog.json').read_text('utf-8'))


def initial():
    return dict(accepted={}, finished={}, history={})


def child_states(task):
    return [dict(accepted_at=0, committed_at=0) for _ in task['steps']]


def is_committed(state, key, qid):
    if key in state.force_ordinary['finished'] or key in state.force_completion['finished']:
        return True
    held = state.force_ordinary['accepted'].get(key)
    step = next((i for i, row in enumerate(catalog()['tasks'][key]['steps']) if row['quest_id'] == qid), None)
    return held is not None and step is not None and bool(held['children'][step]['committed_at'])


def validate(progress, *, legacy=False, entity_cooldowns=True):
    if type(progress) is not dict or set(progress) != set(initial()):
        raise ValueError('普通势力任务存档字段错误')
    for name, maximum in (('accepted', len(catalog()['tasks'])), ('finished', len(catalog()['tasks'])), ('history', 4096)):
        if type(progress[name]) is not dict or len(progress[name]) > maximum:
            raise ValueError('普通势力任务存档容量错误')
    tasks = catalog()['tasks']
    all_tasks = force_calendar_state.catalog()['tasks']
    groups = force_calendar_state.catalog()['groups']
    for name in ('accepted', 'finished', 'history'):
        for key, row in progress[name].items():
            if type(key) is not str or type(row) is not dict:
                raise ValueError('普通势力任务记录格式错误')
            fields = {'task_id', 'period', 'expires', 'quest_id'}
            fields |= {'accepted_at', 'level', 'counters'} if name == 'accepted' else {'completed_at', 'rounds', 'guild_no_recipient'}
            if name == 'accepted' and not legacy:
                fields.add('children')
            if name == 'accepted' and entity_cooldowns:
                fields.add('entity_ready_at')
            if set(row) != fields or type(row['task_id']) is not int or str(row['task_id']) not in tasks:
                raise ValueError('普通势力任务记录字段错误')
            tid = str(row['task_id'])
            if any(type(row[k]) is not int for k in fields - {'counters', 'children', 'entity_ready_at'}):
                raise ValueError('普通势力任务数值类型错误')
            if row['quest_id'] != tasks[tid]['quest_id'] or day_start(row['period']) != row['period']:
                raise ValueError('普通势力任务编号或分配日期错误')
            duration = groups[str(all_tasks[tid]['group'])]['expires_days'] * DAY_SECONDS
            if not 0 <= row['period'] < row['expires'] <= 2**31 - 1 or row['expires'] != row['period'] + duration:
                raise ValueError('普通势力任务有效期错误')
            if name == 'accepted':
                counters = row['counters']
                count = len(tasks[tid]['goals'])
                if (key != tid or not row['period'] <= row['accepted_at'] < row['expires']
                        or not 71 <= row['level'] <= 200 or type(counters) is not list or len(counters) != 8
                        or any(type(v) is not int or not 0 <= v <= tasks[tid]['goals'][i]['count'] for i, v in enumerate(counters[:count]))
                        or any(type(v) is not int or v != 0 for v in counters[count:])):
                    raise ValueError('普通势力任务持有目标错误')
                if not legacy:
                    children = row['children']
                    steps = tasks[tid]['steps']
                    if type(children) is not list or len(children) != len(steps):
                        raise ValueError('普通势力桥段数量错误')
                    previous = row['accepted_at']
                    for child, step in zip(children, steps):
                        if (type(child) is not dict or set(child) != {'accepted_at', 'committed_at'}
                                or any(type(value) is not int for value in child.values())):
                            raise ValueError('普通势力桥段状态字段错误')
                        accepted, committed = child['accepted_at'], child['committed_at']
                        if (accepted and (not previous or not previous <= accepted < row['expires'])
                                or committed and (not accepted or not accepted <= committed < row['expires'])
                                or not accepted and any(counters[i] for i in step['source_indices'])
                                or committed and any(counters[i] != tasks[tid]['goals'][i]['count'] for i in step['source_indices'])):
                            raise ValueError('普通势力桥段前置或目标状态错误')
                        previous = committed
                if entity_cooldowns:
                    ready = row['entity_ready_at']
                    points = tasks[tid]['entity_points']
                    if type(ready) is not dict or len(ready) > len(points):
                        raise ValueError('势力机关冷却记录数量错误')
                    for instance, deadline in ready.items():
                        if type(instance) is not str or instance not in points or type(deadline) is not int:
                            raise ValueError('势力机关冷却点或时间类型错误')
                        point = points[instance]
                        used = deadline - point['hide_seconds'] * 1000
                        if not row['accepted_at'] * 1000 <= used < row['expires'] * 1000 or not counters[point['source_index']]:
                            raise ValueError('势力机关冷却与实际任务进度不符')
            else:
                expected = f'{tid}:{row["period"]}'
                if (not row['period'] <= row['completed_at'] < row['expires'] or row['rounds'] not in (0, 1)
                        or row['guild_no_recipient'] not in (0, row['rounds'] * 150000)
                        or key != (tid if name == 'finished' else expected)):
                    raise ValueError('普通势力任务完成记录错误')
                if name == 'finished' and progress['history'].get(expected) != row:
                    raise ValueError('普通势力任务完成缺少持久回执')
    if set(progress['accepted']) & set(progress['finished']):
        raise ValueError('普通势力任务不能同时持有和完成')


def prepare(state):
    old = state.force_ordinary
    validate(old)
    result = copy.deepcopy(old)
    assignments = state.force_calendar['tasks']
    result['accepted'] = {key: row for key, row in old['accepted'].items()
        if assignments.get(key) == dict(period=row['period'], expires=row['expires'])}
    result['finished'] = {key: row for key, row in old['finished'].items()
        if row['expires'] > state.force_calendar['day']
        and (key not in assignments or assignments[key]['period'] == row['period'])}
    state.force_ordinary = result
    return result


def migrate(progress, version):
    if version >= 49:
        return progress
    validate(progress, legacy=version < 48, entity_cooldowns=False)
    result = copy.deepcopy(progress)
    for key, held in result['accepted'].items():
        # 47把原authoring主目标直接作为wire；缺少真实子接取/提交，未提交进度不能冒充合法桥段。
        # 已完成奖励和回执保持原样，不追溯扣减。
        if version < 48:
            held['counters'] = [0] * 8
            held['children'] = child_states(catalog()['tasks'][key])
        held['entity_ready_at'] = {}
    return result


def committed_ids(quest_id):
    task = next((row for row in catalog()['tasks'].values() if row['quest_id'] == quest_id), None)
    return {quest_id, *(step['quest_id'] for step in task['steps'])} if task else {quest_id}


def snapshot_rows(state):
    accepted, committed = [], set()
    for key, row in sorted(state.force_ordinary['accepted'].items()):
        task = catalog()['tasks'][key]
        accepted.append(AcceptedQuest(task['quest_id'], task['group_id'], row['accepted_at'], row['period'],
            0, 1, tuple(int(c['committed_at'] != 0) for c in row['children']) + (0,) * (8 - len(task['steps'])), row['level'], 0, 0))
        for child, step in zip(row['children'], task['steps']):
            if child['committed_at']:
                committed.add(step['quest_id'])
            elif child['accepted_at']:
                counters = tuple(row['counters'][i] for i in step['source_indices'])
                accepted.append(AcceptedQuest(step['quest_id'], step['group_id'], child['accepted_at'], row['period'],
                    0, 1, counters + (0,) * (8 - len(counters)), row['level'], 0, 0))
    for row in state.force_ordinary['finished'].values():
        committed.update(committed_ids(row['quest_id']))
    return accepted, committed
