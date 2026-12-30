"""珍露酿琼华的角色周进度。"""
import json
import math
from collections import defaultdict
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from weekly_calendar_state import week_start

ROUND_SIZE = 10
WEEKLY_ROUNDS = 10
MIN_LEVEL = 32
WEEK_SECONDS = 7 * 86400
PIRATE = '20105002'
WAVE_MS = 15 * 60 * 1000
FAMILY_FINISHERS = 10
TARGETS = (PIRATE, '10104529', '2410003', '2410001', '10140019')


@dataclass(frozen=True)
class Wave:
    key: str
    start: int
    end: int
    kind: str
    finishers: int


def rotation(family, week, now_ms, histories):
    """Derive the shared wave from durable, distinct actors' clear times."""
    prefix = f'{family:016x}.'
    clears = defaultdict(list)
    for progress in histories:
        if progress['week'] == week:
            for key, (_, completed, _) in progress['rotation']['rounds'].items():
                if completed and key.startswith(prefix) and completed <= now_ms:
                    clears[key].append(completed)
    early = set()
    start, index = week * 1000, 0
    while True:
        key = f'{prefix}{week * 1000 + index}'
        expiry = start + WAVE_MS
        times = [stamp for stamp in clears.get(key, ()) if start <= stamp < expiry]
        if len(times) >= FAMILY_FINISHERS:
            threshold = max(start + 1, sorted(times)[FAMILY_FINISHERS - 1])
            if threshold < expiry and threshold <= now_ms:
                early.add(key)
                expiry = threshold
        if expiry > now_ms:
            return Wave(key, start, expiry, TARGETS[index % len(TARGETS)], len(times)), early
        start, index = expiry, index + 1


def load(progress):
    if type(progress) is dict and set(progress) == {'week', 'rounds', 'counts', 'ready_at'}:
        return dict(progress, rotation={'ready_round': '', 'rounds': {}})
    return progress


@cache
def resources():
    source = Path(__file__).resolve().parent / 'static/social/family_brewing_points.json'
    return json.loads(source.read_bytes())


@cache
def placements():
    return {str(point[0]): (kind, point) for kind, rule in resources()['templates'].items() for point in rule['points']}


@cache
def pirates():
    path = Path(__file__).resolve().parent / 'static/social/family_brewing_pirates.json'
    return json.loads(path.read_bytes())


@cache
def pirate_points():
    return {str(p[0]): dict(point_id=p[0], x=p[1], y=p[2], z=p[3], layer=p[4],
                           heading_radians=math.radians(p[5]), template_id=int(PIRATE),
                           definition_key=PIRATE, respawn_seconds=None) for p in pirates()['points']}


def pirate_scene(level):
    source = pirates()
    attrs = dict(zip(source['base_fields'], source['level_rows'][str(level)], strict=True))
    for key, factor in source['coefficients'].items():
        attrs[key] *= factor
    attrs.update(dwNpcID=int(PIRATE), nTmplID=0, nLevel=level, nINIT_HP=attrs['nMAX_HP'], nExperience=0)
    definition = dict(name=source['name'], camp=source['camp'], nature=source['nature'], level=level,
                      hp=attrs['nMAX_HP'], attributes=attrs,
                      original_definition=dict(attributes=attrs, source=source['source']),
                      native_verified=True, spawn_allowed=True)
    return dict(definitions={PIRATE: definition}, points=list(pirate_points().values()))


def wave_end(now_ms):
    return (now_ms // WAVE_MS + 1) * WAVE_MS


def initial(week=0):
    return dict(week=week, rounds=0, counts={}, ready_at={}, rotation={'ready_round': '', 'rounds': {}})


def validate(state):
    if type(state) is not dict or set(state) != set(initial()):
        raise ValueError('珍露酿琼华存档结构错误')
    week, rounds = state['week'], state['rounds']
    if type(week) is not int or not 0 <= week < 2**32 - WEEK_SECONDS or (week and week != week_start(week)):
        raise ValueError('珍露酿琼华周周期错误')
    if type(rounds) is not int or not 0 <= rounds <= WEEKLY_ROUNDS:
        raise ValueError('珍露酿琼华周轮数错误')
    if not week and state != initial():
        raise ValueError('未开始珍露酿琼华却存在进度')
    counts, ready = state['counts'], state['ready_at']
    if type(counts) is not dict or type(ready) is not dict:
        raise ValueError('珍露酿琼华计数结构错误')
    for key, amount in counts.items():
        limit = WEEKLY_ROUNDS * ROUND_SIZE if key == PIRATE else ROUND_SIZE - 1
        if (key != PIRATE and key not in resources()['templates']) or type(amount) is not int or not 1 <= amount <= limit:
            raise ValueError('珍露酿琼华目标进度错误')
    rotating = state['rotation']
    if type(rotating) is not dict or set(rotating) != {'ready_round', 'rounds'}:
        raise ValueError('珍露酿琼华轮次存档结构错误')
    records = rotating['rounds']
    ready_round = rotating['ready_round']
    if (type(records) is not dict or len(records) > 4096 or type(ready_round) is not str
            or (ready_round and ready_round not in records)):
        raise ValueError('珍露酿琼华轮次记录错误')
    for wave_key, entry in records.items():
        if type(wave_key) is not str:
            raise ValueError('珍露酿琼华轮次编号错误')
        head, sep, marker = wave_key.partition('.')
        if (not sep or len(head) != 16 or not all(c in '0123456789abcdef' for c in head)
                or int(head, 16) == 0 or not marker.isascii() or not marker.isdecimal()
                or not 1 <= len(marker) <= 13):
            raise ValueError('珍露酿琼华轮次编号错误')
        wave_id = int(marker)
        if not week * 1000 <= wave_id < (week + WEEK_SECONDS) * 1000 or str(wave_id) != marker:
            raise ValueError('珍露酿琼华轮次编号错误')
        if type(entry) is not list or len(entry) != 3:
            raise ValueError('珍露酿琼华个人轮次记录错误')
        count, completed, claimed = entry
        if (type(count) is not int or not 0 <= count <= ROUND_SIZE or type(completed) is not int
                or type(claimed) is not bool or (count == ROUND_SIZE) != bool(completed)
                or (completed and not week * 1000 <= completed < (week + WEEK_SECONDS) * 1000)):
            raise ValueError('珍露酿琼华个人轮次计数错误')
    for key, stamp in ready.items():
        if key in pirate_points():
            if type(stamp) is not int or stamp % WAVE_MS or not week * 1000 < stamp <= (week + WEEK_SECONDS) * 1000:
                raise ValueError('珍露酿琼华海盗轮次错误')
            continue
        point = placements().get(key)
        if point is None or type(stamp) is not int or not week * 1000 < stamp <= (week + WEEK_SECONDS + point[1][4]) * 1000:
            raise ValueError('珍露酿琼华采集点恢复时间错误')
    return state
