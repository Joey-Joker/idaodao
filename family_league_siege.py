"""破城之影的中立刷新、巡逻及同场攻城结算。"""
from dataclasses import asdict, dataclass
import json
from math import atan2, dist, radians

from family_league import ROUND_WINDOWS
from family_league_routes import FLANKS, MIDDLE


SAVE_VERSION = 154
NEUTRAL = '507'
ESCORTS = {1: '505', 2: '506'}
POINTS = frozenset((NEUTRAL, *ESCORTS.values()))
ARRIVAL_OFFSET = 600
ARRIVAL_NOTICE = 705273
WIN_NOTICE, LOSS_NOTICE, KILL_HONOR_NOTICE = 705164, 705168, 705307
AURA_BUFF = 20984
AURA_RADIUS = 4000
AURA_LINGER_SECONDS = 10
SHIELD_BUFF = 20987
SHIELD_REQUIRED = 20
SHIELD_HP_MULTIPLIER = 0.3
UNMATCHED_ESCORT_BONUS = 1.2
CANNON_RESONANCE = 1.05
# Original nPatrolSpeed 800 and the opening BUFF_BPLS_SpeedUP +700.
PATROL_SPEED = 800
WALK_SPEED = 1500
ATTACK = 903137
ATTACK_DAMAGE = 3300
ATTACK_INTERVAL_MS = 2200
ATTACK_RANGE = 5000
SCHEMA = 'tianya-league-siege'
# ResSeqPathPointTable 164838487/256542290, original PathIndex order.
ROUTES = {
    '505': ((84417, 84543, 27162), (86894, 86894, 26772), (94332, 94332, 25127),
            (100836, 100836, 24527), (103857, 103857, 24512), (110283, 110283, 24912),
            (118153, 118153, 26685)),
    '506': ((120365, 120264, 27178), (118153, 118153, 26685), (110283, 110283, 24912),
            (103857, 103857, 24512), (100836, 100836, 24527), (94332, 94332, 25127),
            (86894, 86894, 26772)),
}


def opened_at(week, round_no):
    return week + ROUND_WINDOWS[round_no - 1][2] + ARRIVAL_OFFSET


def active_point(week, round_no, now, damage, winners):
    if now < opened_at(week, round_no):
        return None
    if not damage.get(NEUTRAL, (0, 0, 0))[2]:
        return NEUTRAL
    return ESCORTS[winners[NEUTRAL]]


def arriving(week, round_no, now, previous, damage):
    opens = opened_at(week, round_no)
    return (now >= opens and (previous is None or previous < opens)
            and not damage.get(NEUTRAL, (0, 0, 0))[2])


def close_to_escort(position, escort):
    return position[3] == 0 and dist(position[:2], escort[:2]) <= AURA_RADIUS


@dataclass(frozen=True)
class Position:
    physical: tuple
    destination: tuple
    direction: float
    speed: int


def position(point, captured, now, first_attack_ms=0, *, lane=MIDDLE):
    route = ROUTES[point] if lane == MIDDLE else FLANKS[point, lane]
    slowed = first_attack_ms / 1000
    speed = PATROL_SPEED if first_attack_ms and now >= slowed else WALK_SPEED
    if speed == PATROL_SPEED:
        remaining = (slowed - captured) * WALK_SPEED + (now - slowed) * PATROL_SPEED
    else:
        remaining = max(0., now - captured) * WALK_SPEED
    direction = radians(270)
    for start, end in zip(route, route[1:]):
        length = dist(start[:2], end[:2])
        direction = atan2(end[1] - start[1], end[0] - start[0])
        if remaining < length:
            ratio = remaining / length
            physical = tuple(round(a + (b - a) * ratio) for a, b in zip(start, end, strict=True))
            return Position(physical, end, direction, speed)
        remaining -= length
    return Position(route[-1], route[-1], direction, speed)


@dataclass(frozen=True)
class Strike:
    at_ms: int
    point: str
    hp: int


@dataclass(frozen=True)
class Progress:
    side: int
    captured: int
    first_attack_ms: int
    last: Strike
    damage: dict


def _path(root, instance):
    return root / f'offline_league_siege_{instance}.json'


def _tower_for_side(target, side):
    return target is not None and target.side == 3 - side and target.kind in ('outer', 'inner', 'base')


def load(root, instance):
    from family_league_towers import TARGETS

    instance = int(instance)
    try:
        raw = _path(root, instance).read_bytes()
    except FileNotFoundError:
        return None
    doc = json.loads(raw)
    if type(doc) is not dict or doc.keys() != {'schema', 'version', 'instance', 'side', 'captured',
                                                'first_attack_ms', 'last', 'damage'}:
        raise ValueError('无效破城之影攻城存档。')
    side, captured, first = doc['side'], doc['captured'], doc['first_attack_ms']
    last, damage = doc['last'], doc['damage']
    if (doc['schema'] != SCHEMA or type(doc['version']) is not int or doc['version'] != 1
            or type(doc['instance']) is not int or doc['instance'] != instance
            or type(side) is not int or side not in ESCORTS or type(captured) is not int or not 0 < captured < 2**31
            or type(first) is not int or first < captured*1000 or type(last) is not dict
            or last.keys() != {'at_ms', 'point', 'hp'} or type(last['at_ms']) is not int
            or not first <= last['at_ms'] < (captured+1500)*1000
            or type(last['point']) is not str or not _tower_for_side(TARGETS.get(last['point']), side)
            or type(last['hp']) is not int or not 0 <= last['hp'] <= ATTACK_DAMAGE or type(damage) is not dict):
        raise ValueError('无效破城之影攻城场次或命中记录。')
    for point, row in damage.items():
        if (not _tower_for_side(TARGETS.get(point), side) or type(row) is not list or len(row) != 3
                or any(type(n) is not int for n in row) or not 0 < row[0] <= TARGETS[point].hp or row[1] != 0
                or row[2] and not first//1000 <= row[2] <= last['at_ms']//1000):
            raise ValueError('无效破城之影建筑伤害累计。')
    if last['hp'] > damage.get(last['point'], (0, 0, 0))[0]:
        raise ValueError('破城之影末次伤害超过累计值。')
    return Progress(side, captured, first, Strike(**last), damage)


def save(root, instance, progress):
    from family_league_schedule import _write

    instance = int(instance)
    _write(_path(root, instance), dict(schema=SCHEMA, version=1, instance=instance, **asdict(progress)))


def attack(side, captured, now_ms, totals, defended, progress, *, lane=MIDDLE):
    from family_league_towers import TARGETS, guard_count

    point = ESCORTS[side]
    if totals.get(point, (0, 0, 0))[2]:
        return None
    if progress is not None and now_ms < progress.last.at_ms + ATTACK_INTERVAL_MS:
        return None
    first = progress.first_attack_ms if progress is not None else 0
    pose = position(point, captured, now_ms/1000, first, lane=lane).physical
    candidates = []
    for key, target in TARGETS.items():
        if _tower_for_side(target, side) and not totals.get(key, (0, 0, 0))[2]:
            distance = dist(pose, (target.x, target.y, target.z))
            if distance <= ATTACK_RANGE:
                candidates.append((distance, key))
    if not candidates:
        return None
    last = progress.last.point if progress is not None else None
    _, enemy = min(candidates, key=lambda candidate: (candidate[1] != last, candidate))
    target = TARGETS[enemy]
    remaining = target.hp - totals.get(enemy, (0, 0, 0))[0]
    damage = ATTACK_DAMAGE
    if target.kind == 'base':
        damage = damage * (3 - guard_count(totals, target.side)) // 3
    if enemy in defended:
        damage = damage*7//10
    amount = min(remaining, damage)
    committed = dict(progress.damage) if progress is not None else {}
    if amount:
        prior = committed.get(enemy, (0, 0, 0))[0]
        committed[enemy] = [prior + amount, 0, now_ms//1000 if amount == remaining else 0]
    return Progress(side, captured, first or now_ms, Strike(now_ms, enemy, amount), committed)
