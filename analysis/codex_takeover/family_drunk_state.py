"""帮派召唤记录与成员持久化伤害，投影为同一场太白醉侠挑战。"""
import json
import re
from bisect import bisect_left
from datetime import datetime
from functools import cache
from pathlib import Path

from weekly_calendar_state import LOCAL_TIME, week_start

STAY_SECONDS = 900
SCORE_SECONDS = 180
CROSS_COSTS = (1_000_000, 5_000_000, 10_000_000)
CROSS_COOLDOWN = 10
CROSS_CAPACITY = 150
CROSS_PARTY_SIZE = 5
MIN_FAMILY_LEVEL = 2
QUICK_SECONDS = 300
CHALLENGE_BOXES = (1001825, 1001826, 1001827)
QUICK_BOXES = (1001403, 1001404, 1001405)
RANK_BOXES = (1001879, 1001880, 1001881, 1001882, 1001883, 1001884)
RANK_BOUNDS = (1, 5, 10, 20, 50, 200)
FIRST_CALL_MINUTE = 20 * 60 + 31
LAST_CALL_MINUTE = 23 * 60 + 45
TOKEN = re.compile(r'[0-9a-f]{16}\.[1-9][0-9]{0,9}')
REQUEST = re.compile(r'[0-9a-f]{64}')
WEEK_MAIL = re.compile(r'w\.[1-9][0-9]{0,9}')


def initial():
    return dict(summon=None, damage={}, revive_at=0, contributions={}, claimed=[], rank_mail={}, visits={},
                rank_windows={})


def load(value, *, version):
    if type(value) is dict and version < 87:
        mail = value.get('rank_mail')
        if value.get('rank_windows') or (type(mail) is dict and any(WEEK_MAIL.fullmatch(key) for key in mail)):
            raise ValueError('旧版存档不包含醉侠计分窗口及周排名')
        if 'rank_windows' not in value:
            value = dict(value, rank_windows={})
    if version < 85 and type(value) is dict and type(value.get('visits')) is dict:
        if any(type(visit) is dict and 'party_members' in visit for visit in value['visits'].values()):
            raise ValueError('旧版角色存档不能包含跨帮队伍回执')
    if type(value) is dict and set(value) <= {'summon', 'damage', 'revive_at', 'rank_windows'} and {'summon', 'damage'} <= value.keys():
        value = {**initial(), **value}
    elif version < 84 and type(value) is dict and set(value) == set(initial()) - {'visits'}:
        value = dict(value, visits={})
    elif version < 84 and type(value) is dict and set(value) == set(initial()) - {'visits', 'rank_mail'}:
        value = dict(value, rank_mail={}, visits={})
    elif version < 84 and type(value) is dict and value.get('visits'):
        raise ValueError('旧版角色存档不能包含跨帮挑战记录')
    return value


def rank_reward(rank):
    index = bisect_left(RANK_BOUNDS, rank)
    return 391 + index, RANK_BOXES[index]


@cache
def resources():
    path = Path(__file__).resolve().parent / 'static/social/family_drunk_bosses.json'
    return json.loads(path.read_bytes())


def summon_allowed(now):
    local = datetime.fromtimestamp(now, LOCAL_TIME)
    return FIRST_CALL_MINUTE <= local.hour * 60 + local.minute <= LAST_CALL_MINUTE


def token(summon):
    return f"{summon['family']:016x}.{summon['started']}"


def rank_cutoff(week):
    return week + 7 * 86400 - 5 * 60


def add_rank_damage(progress, key, amount, at):
    windows = progress['rank_windows'].setdefault(key, [])
    week = week_start(at)
    if not windows or at >= windows[-1][0] + SCORE_SECONDS or week != week_start(windows[-1][0]):
        windows.append([at, at, 0, 0])
    row = windows[-1]
    row[1] = at
    row[2] += amount
    if at < rank_cutoff(week):
        row[3] += amount


def best_rank_score(windows, week):
    return max((eligible for start, _, _, eligible in windows if week_start(start) == week), default=0)


def score_window(windows, now):
    window = next((row for row in reversed(windows) if row[1] <= now), None)
    if window is None:
        return 0, 0, 0
    start, refreshed, current, _ = window
    return current if now < start + SCORE_SECONDS else 0, refreshed, start


def display_score(progress, key, damage, at, now):
    week = week_start(now)
    windows = progress['rank_windows'].get(key)
    if windows:
        current, refreshed, start = score_window([row for row in windows if week_start(row[0]) == week], now)
        return current, best_rank_score(windows, week), refreshed, start
    if not week <= at <= now or not damage:
        return 0, 0, 0, 0
    return damage if now < at + SCORE_SECONDS else 0, damage, at, at

def visit_encounter(scene):
    return f"{scene['id']:016x}.{scene['drunk_visit']['started']}"


def valid_party_members(members, leader):
    return (type(members) is list and 2 <= len(members) <= CROSS_PARTY_SIZE
            and all(type(actor) is int and 0 < actor < 2**64 for actor in members)
            and len(set(members)) == len(members) and leader in members)


def pending_party(travel):
    scene, pending = travel.get('instance'), travel['pending']
    if scene and pending and 'drunk_visit' in scene and scene['admission'] == pending['token']:
        return scene['drunk_visit'].get('party')
    return None


def validate_travel_receipts(progress, travel):
    pending = travel['pending']
    contexts = (travel.get('instance'), pending.get('previous_instance') if pending else None)
    for scene in contexts:
        if scene is None or 'drunk_visit' not in scene:
            continue
        receipt = progress['visits'].get(scene['admission'])
        if (receipt is None or receipt['encounter'] != visit_encounter(scene)
                or receipt['home'] != scene['drunk_visit']['home'] or receipt['at'] > scene['created']
                or scene['phase'] == 'loading' and receipt['at'] != scene['created']):
            raise ValueError('跨帮挑战场景缺少对应的入场回执')
        party = scene['drunk_visit'].get('party')
        if party and scene['admission'] == party['key']:
            committed = party['members'] if scene['phase'] == 'active' else None
            if receipt.get('party_members') != committed:
                raise ValueError('跨帮小队入场回执与队长场景不符')


def weekly_visits(progress, now):
    week = week_start(now)
    return [visit for visit in progress['visits'].values() if week <= visit['at'] <= now]


def admission_error(visits, target, now):
    if not visits:
        return 0
    latest = max(visits, key=lambda visit: visit['at'])
    if now < latest['at'] + CROSS_COOLDOWN:
        return -52367
    if int(latest['encounter'][:16], 16) != target:
        return -52368
    if len(visits) >= len(CROSS_COSTS):
        return -52372
    return 0


def open_encounter(summon, damage, now):
    if summon is None or not summon['started'] <= now < summon['started'] + STAY_SECONDS:
        return False
    _, definition = materialize(summon['tier'], summon['level'])
    return sum(hp for hp, _ in damage.values()) < definition['hp']


@cache
def materialize(tier, level):
    data = resources()
    original = data['bosses'][tier - 1]
    attrs = dict(zip(data['base_fields'], data['levels'][str(level)], strict=True))
    for key, scale in original['coefficients'].items():
        attrs[key] *= scale
    attrs.update(dwNpcID=original['template_id'], nTmplID=0, nLevel=level,
                 nINIT_HP=attrs['nMAX_HP'], nExperience=0)
    definition = dict(name=original['name'], level=level, camp=original['camp'], nature=original['nature'],
                      hp=attrs['nMAX_HP'], attributes=attrs, native_verified=True, spawn_allowed=True,
                      original_definition=dict(attributes=attrs, source=original['prop_source']))
    point = {key: original[key] for key in ('template_id', 'point_id', 'definition_key', 'x', 'y', 'z',
                                                 'layer', 'heading_radians', 'respawn_seconds')}
    return point, definition


def validate(value, *, actor=None):
    if type(value) is not dict or set(value) != set(initial()):
        raise ValueError('无效醉侠挑战存档')
    if type(value['revive_at']) is not int or not 0 <= value['revive_at'] < 2**31:
        raise ValueError('无效醉侠切磋复起时间')
    summon = value['summon']
    if summon is not None:
        fields = {'family', 'started', 'tier', 'level', 'request'}
        if type(summon) is not dict or set(summon) != fields:
            raise ValueError('无效醉侠召唤记录')
        bounds = {'family': (1, 2**64 - 1), 'started': (1, 2**31 - 1), 'tier': (1, 3), 'level': (1, 200)}
        if (any(type(summon[k]) is not int or not lo <= summon[k] <= hi for k, (lo, hi) in bounds.items())
                or type(summon['request']) is not str or not REQUEST.fullmatch(summon['request'])):
            raise ValueError('无效醉侠召唤字段')
    damages = value['damage']
    if type(damages) is not dict:
        raise ValueError('无效醉侠伤害记录')
    for key, damage in damages.items():
        if (type(key) is not str or not TOKEN.fullmatch(key) or int(key[:16], 16) == 0
                or type(damage) is not list or len(damage) != 2
                or any(type(n) is not int or not 0 <= n < 2**31 for n in damage) or not any(damage)):
            raise ValueError('无效醉侠伤害字段')
    contributions = value['contributions']
    if type(contributions) is not dict or contributions.keys() - damages.keys():
        raise ValueError('无效醉侠结算记录')
    for key, row in contributions.items():
        if (type(row) is not list or len(row) != 3 or any(type(n) is not int for n in row)
                or not 1 <= row[0] <= 3 or not 1 <= row[1] < 2**31 or not 0 <= row[2] <= damages[key][0] <= row[1]):
            raise ValueError('无效醉侠结算字段')
    claimed = value['claimed']
    if (type(claimed) is not list or any(type(key) is not str or key not in damages for key in claimed)
            or len(set(claimed)) != len(claimed)):
        raise ValueError('无效醉侠奖励领取记录')
    mail = value['rank_mail']
    if type(mail) is not dict:
        raise ValueError('无效醉侠排名邮件记录')
    for key, row in mail.items():
        if (type(row) is not dict or set(row) != {'rank', 'sent', 'read_at', 'claimed'}
                or any(type(row[k]) is not int for k in ('rank', 'sent', 'read_at'))
                or not 1 <= row['rank'] <= RANK_BOUNDS[-1] or not 1 <= row['sent'] < 2**31
                or row['read_at'] != 0 and not row['sent'] <= row['read_at'] < 2**31 or type(row['claimed']) is not bool):
            raise ValueError('无效醉侠排名邮件字段')
        if WEEK_MAIL.fullmatch(key):
            week = int(key[2:])
            if week_start(week) != week or row['sent'] != rank_cutoff(week):
                raise ValueError('无效醉侠周排名发奖时间')
        elif key not in damages or not damages[key][0]:
            raise ValueError('无效旧版醉侠排名邮件来源')
    visits = value['visits']
    if type(visits) is not dict:
        raise ValueError('无效跨帮挑战记录')
    weeks = {}
    for request, visit in visits.items():
        if (not REQUEST.fullmatch(request) or type(visit) is not dict
                or set(visit) - {'party_members'} != {'encounter', 'home', 'at', 'damage', 'early'}):
            raise ValueError('无效跨帮挑战回执')
        encounter, home, at, damage = (visit[k] for k in ('encounter', 'home', 'at', 'damage'))
        if (type(encounter) is not str or not TOKEN.fullmatch(encounter)
                or type(home) is not int or not 0 < home < 2**64
                or type(at) is not int or not 1 <= at < 2**31
                or type(damage) is not list or len(damage) != 2
                or any(type(n) is not int or not 0 <= n < 2**31 for n in damage)
                or type(visit['early']) is not int or not 0 <= visit['early'] <= damage[0]):
            raise ValueError('无效跨帮挑战字段')
        target, started = int(encounter[:16], 16), int(encounter[17:])
        if target in (0, home) or not started <= at < started + STAY_SECONDS:
            raise ValueError('跨帮挑战场次不符')
        if 'party_members' in visit and not valid_party_members(visit['party_members'], actor):
            raise ValueError('跨帮小队入场回执无效')
        weeks.setdefault(week_start(at), []).append(target)
    if any(len(targets) > len(CROSS_COSTS) or len(set(targets)) != 1 for targets in weeks.values()):
        raise ValueError('跨帮挑战周记录不符')
    windows = value['rank_windows']
    if type(windows) is not dict or windows.keys() - damages.keys() - visits.keys():
        raise ValueError('无效醉侠计分场次')
    for key, rounds in windows.items():
        visit = visits.get(key)
        lower = visit['at'] if visit else int(key[17:])
        upper = int(visit['encounter'][17:]) + STAY_SECONDS if visit else lower + STAY_SECONDS
        maximum = visit['damage'][0] if visit else damages[key][0]
        if type(rounds) is not list or not rounds:
            raise ValueError('无效醉侠计分窗口')
        previous = None
        total = 0
        for row in rounds:
            if type(row) is not list or len(row) != 4 or any(type(n) is not int for n in row):
                raise ValueError('无效醉侠计分记录')
            start, refreshed, current, eligible = row
            if (not lower <= start <= refreshed < min(start + SCORE_SECONDS, upper, 2**31)
                    or not 0 <= eligible <= current or not current
                    or (previous is not None and (start <= previous[1] or
                        week_start(start) == week_start(previous[0]) and start < previous[0] + SCORE_SECONDS))):
                raise ValueError('醉侠计分窗口冲突')
            cutoff = rank_cutoff(week_start(start))
            if start >= cutoff and eligible or refreshed < cutoff and current != eligible:
                raise ValueError('醉侠周结算计分不符')
            total += current
            previous = row
        if total > maximum:
            raise ValueError('醉侠计分超过有效气血伤害')
