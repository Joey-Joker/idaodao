"""师妹排课使用的原课程配置、排课限制和逐课结算。"""

from collections import Counter
from dataclasses import dataclass
from functools import cache

from native_child_catalog import common, index, rows, training_cap
from native_purchase_store import PurchaseError


LESSON_TYPES = {'cy': 'E_CLT_Caiyi', 'wy': 'E_CLT_WuYi'}
REST = 'E_CLT_XiuXi'
FATIGUE = 9
PRIME = {f'E_CPAT_{name}': slot for slot, name in enumerate(
    ('LiDao', 'GenGu', 'YuanQi', 'ShenFa', 'DongCha'))}


@dataclass(frozen=True)
class Lesson:
    kind: str
    master_item: int
    item_count: int
    prime: tuple
    power: tuple


@cache
def lessons():
    powers = {row['ePowerType']: int(row['iId']) - 1 for row in rows('powers')}
    result = {}
    for tid, row in index('lessons').items():
        prime = ()
        if 'AttrTypeGet' in row:
            prime = tuple(zip((PRIME[key] for key in row['AttrTypeGet'].split(';')),
                map(int, row['AttrValueGetMin'].split(';')), map(int, row['AttrValueGetMax'].split(';')), strict=True))
        power = tuple(zip((powers[key] for key in row['PowerTypeGet'].split(';')),
            map(int, row['PowerValueGetMin'].split(';')), map(int, row['PowerValueGetMax'].split(';')), strict=True))
        result[tid] = Lesson(row['LessonType'], int(row.get('LessonItemId', 0)),
                             int(row.get('LessonItemCount', 0)), prime, power)
    return result


@cache
def timing():
    cfg = common()
    duration = int(cfg['iLessonTime'])
    return duration, duration + int(cfg['iLessonBreakTime'])


def attending(child, now):
    lesson = child['lesson']
    count = len(lesson['cy']) + len(lesson['wy'])
    duration, interval = timing()
    return lesson['start'] > 0 and count > 0 and now <= lesson['start'] + (count - 1) * interval + duration


def validate_selection(command):
    catalog = lessons()
    selected = {key: [catalog.get(tid) for tid in command[key]] for key in LESSON_TYPES}
    for key, group in selected.items():
        if any(lesson is None or lesson.kind not in (LESSON_TYPES[key], REST) for lesson in group):
            raise PurchaseError('请安排六节有效的课程，武艺课和才艺课请放入对应课程栏。')
    return selected


def plan(child, command, selected, now, roll):
    if child['growth'][0] != 1 or min(child['growth'][2:]) <= 0 or child['tour'][1] == 1:
        raise PurchaseError('当前状态无法排课。')
    rule = common()
    fatigue_max = int(index('powers')[FATIGUE + 1]['iUpperBound'])
    if child['powers'][FATIGUE][0] >= fatigue_max and any(
            lesson.kind != REST for group in selected.values() for lesson in group):
        raise PurchaseError('疲劳度已满，请安排休息或玩耍课程。')
    schedule = dict(start=now)
    costs = Counter()
    for key, limit_field in (('cy', 'iWenyiMasterNumMax'), ('wy', 'iWuyiMasterNumMax')):
        field = key + '_master'
        schedule[field] = child['lesson'][field] + sum(bool(row.master_item) for row in selected[key])
        if schedule[field] > int(rule[limit_field]):
            raise PurchaseError('聘请名师次数已超上限。')
    for key, group in selected.items():
        schedule[key] = []
        for tid, lesson in zip(command[key], group, strict=True):
            if lesson.master_item:
                costs[lesson.master_item] += lesson.item_count
            result = dict(id=tid, prime_get=[0] * 8, power_get=[0] * 11)
            for field, bounds in (('prime_get', lesson.prime), ('power_get', lesson.power)):
                for slot, lower, upper in bounds:
                    result[field][slot] = lower + (roll(upper - lower + 1) if upper > lower else 0)
            schedule[key].append(result)
    return schedule, costs


@cache
def fatigue_ratios():
    return tuple((int(r['iLowerBound']), int(r['iUpperBound']),
                  round(100 * float(r['fEffectParam'].split(';')[-1])) if 'fEffectParam' in r else 100)
                 for r in rows('power_status') if r['ePowerType'] == 'E_CPT_PiLao')


def apply_result(child, result, career):
    fatigue = child['powers'][FATIGUE][0]
    factor = next(ratio for lower, upper, ratio in fatigue_ratios() if lower <= fatigue <= upper)
    for slot, gain in enumerate(result['prime_get'][:len(PRIME)]):
        if gain:
            before = child['prime'][slot]
            after = before + min(gain * factor // 100, max(0, training_cap(career, child, 1, slot) - before))
            child['prime'][slot] = after
            result['prime_get'][slot] = after - before
    for slot, gain in enumerate(result['power_get']):
        if gain:
            power = index('powers')[slot + 1]
            before = child['powers'][slot][0]
            if slot != FATIGUE and gain > 0:
                gain = gain * factor // 100
            after = min(int(power['iUpperBound']), max(int(power['iLowerBound']), before + gain))
            child['powers'][slot][0] = after
            result['power_get'][slot] = after - before


def due_slots(child, now):
    duration, interval = timing()
    return min(6, (now - child['lesson']['start'] + interval - duration - 1) // interval)
