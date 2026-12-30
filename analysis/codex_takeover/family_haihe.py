"""血战海河洲的原开放时段与帮派场次。"""
from functools import cache
import hashlib
import json
import math
from pathlib import Path

from actor_activity_state import DAY
from weekly_calendar_state import week_start


ACTIVITY, PLANE, MAP, EVENT = 2, 74305, 250015, 25001
DURATION = 3600
PREPARATION = 120
CLEAR_CONTRIBUTION = 500
COUNTDOWN_SLOT = 12
START_COUNTDOWN = 28084
BOAT_TEMPLATE, BOAT_POINT = 80044, 268
BOAT_TRANSFERS = {8004401: 6030, 8004407: 17}

# Original AI groups 1990101101086, 1990101201093 and 1990101001093.
# A tighter attack distance comes from the AI condition when one is present.
DIRECT_ATTACKS = {2500001: (26333, 500), 2500002: (65056, 600), 2500009: (65051, 600)}


@cache
def rules():
    path = Path(__file__).resolve().parent / 'static/social/family_haihe_rules.json'
    return json.loads(path.read_bytes())


@cache
def open_window():
    schedule = rules()['schedule']
    start = (int(schedule['iStartWeekDay']) - 1) * DAY + int(schedule['iStartHour']) * 3600 + int(schedule['iStartMin']) * 60
    end = (int(schedule['iEndWeekDay']) - 1) * DAY + int(schedule['iEndHour']) * 3600 + (int(schedule['iEndMin']) + 1) * 60
    return start, end


def scheduled(now):
    start, end = open_window()
    return start <= now - week_start(now) < end


def active(record, now):
    return record is not None and record['opened'] <= now < record['opened'] + DURATION


def seconds_left(opened, now):
    return max(0, opened + DURATION - int(now))


def status(record, now):
    running = active(record, now)
    if record is None or record['opened'] > now:
        return False, 0, 0
    opened = record['opened']
    count = int(week_start(opened) == week_start(now))
    return running, opened if running or count else 0, count


def instance_id(family, opened):
    key = f'family-haihe:{family}:{opened}'.encode('ascii')
    return int.from_bytes(hashlib.sha256(key).digest()[:8], 'big') or 1


def combat_panels(instance):
    # 同一场次的戒空大师、薛启各只选用一个原布点。
    return (1, (2, 8, 9)[instance % 3], 3, 4, (5, 10, 11)[instance // 3 % 3], 6)


def phases(instance):
    panels = rules()['panels']
    return tuple(tuple((slot, str(point)) for slot, point in panels[str(panel)]) for panel in combat_panels(instance))


def scene(level, instance):
    data = rules()
    base = dict(zip(data['attribute_fields'], data['level_rows'][str(level)], strict=True))
    definitions, points = {}, []
    for phase in phases(instance):
        for _, key in phase:
            template, x, y, z, layer, degrees = data['points'][key]
            source = data['definitions'][str(template)]
            fields = source['fields']
            attrs = {name: value * int(fields[name]) for name, value in base.items()}
            attrs.update(dwNpcID=template, nTmplID=0, nLevel=level, nINIT_HP=attrs['nMAX_HP'], nExperience=0,
                         dwFightingAI=int(fields['dwFightingAI']), iAvatarID=int(fields['iAvatarID']))
            definitions[str(template)] = dict(name=fields['szName'], camp=int(fields['dwGang']), nature=3,
                level=level, hp=attrs['nMAX_HP'], attributes=attrs, native_verified=True, spawn_allowed=True,
                original_definition=dict(attributes=attrs, source=source['offset']))
            points.append(dict(point_id=int(key), x=x, y=y, z=z, layer=layer, heading_radians=math.radians(degrees),
                               template_id=template, definition_key=str(template), respawn_seconds=None))
    return dict(definitions=definitions, points=points)


def damage_totals(actors, key):
    totals = {}
    for progress in actors.values():
        for point, (hp, dp) in progress['haihe_damage'].get(key, {}).items():
            prior_hp, prior_dp = totals.get(point, (0, 0))
            totals[point] = prior_hp + hp, prior_dp + dp
    return totals


def cleared(level, key, totals):
    if len(totals) < 9:
        return False
    arena = scene(level, int(key, 16))
    return all(totals[str(point['point_id'])][0] >= arena['definitions'][point['definition_key']]['hp']
               for point in arena['points'])


def clear_gift(level, family_level):
    rows = rules()['schedule_rewards']
    tier = min(level, rows[-1]['level'][1])
    row = next(row for row in rows if row['level'][0] <= tier <= row['level'][1])
    return [row['grants'][2][1], 9 if family_level < 8 else 12]


def contributions(records):
    totals = {}
    for row in records.values():
        if row['settled']:
            key = f"{row['family']:016x}"
            totals[key] = totals.get(key, 0) + CLEAR_CONTRIBUTION
    return totals


def reward_mail(records, now, lifetime):
    for key, row in records.items():
        sent = row['settled']
        if not sent or now >= sent + lifetime:
            continue
        number = int.from_bytes(hashlib.sha256(f'haihe-clear:{key}'.encode()).digest()[:6], 'big')
        yield dict(id=(3 << 48) | number, sender='帮派', title='血战海河洲通关奖励',
                   text='本帮已击败场次内全部首领，请领取帮派贡献礼。',
                   sent=sent, expires=min(2**31 - 1, sent + lifetime), read_at=row['read'],
                   claimed=row['claimed'], attachments=(tuple(row['gift']),), haihe_reward=key)


def validate_rewards(records):
    from social_state import _id_key, _integer

    if type(records) is not dict:
        raise ValueError('无效血战海河洲奖励记录')
    templates = {row['grants'][2][1] for row in rules()['schedule_rewards']} if records else set()
    for key, row in records.items():
        _id_key(key, 'haihe_rewards.instance')
        if type(row) is not dict or set(row) != {'family', 'opened', 'level', 'gift', 'settled', 'read', 'claimed'}:
            raise ValueError('无效血战海河洲奖励字段')
        guild, opened = row['family'], row['opened']
        _integer(guild, 1, 2**64 - 1, 'haihe_rewards.family')
        _integer(opened, 1, 2**31 - 1, 'haihe_rewards.opened')
        _integer(row['level'], 1, 201, 'haihe_rewards.level')
        if f'{instance_id(guild, opened):016x}' != key or not scheduled(opened):
            raise ValueError('血战海河洲奖励场次不符')
        gift = row['gift']
        if (type(gift) is not list or len(gift) != 2 or type(gift[0]) is not int or gift[0] not in templates
                or type(gift[1]) is not int or gift[1] not in (9, 12)):
            raise ValueError('无效血战海河洲礼盒')
        paid, read = row['settled'], row['read']
        _integer(paid, opened if paid else 0, 2**31 - 1, 'haihe_rewards.settled')
        _integer(read, paid if read else 0, 2**31 - 1, 'haihe_rewards.read')
        if type(row['claimed']) is not bool or read and not paid or row['claimed'] and not read:
            raise ValueError('无效血战海河洲邮件状态')


def validate(record, family):
    from social_state import _hex, _integer

    if record is None:
        return
    if family is None or type(record) is not dict or set(record) != {'opened', 'request', 'level'}:
        raise ValueError('无效血战海河洲场次')
    _integer(record['opened'], family['created_at'], 2**31 - 1, 'haihe.opened')
    _hex(record['request'], 64, 'haihe.request')
    _integer(record['level'], 1, 201, 'haihe.level')
    if not scheduled(record['opened']):
        raise ValueError('血战海河洲场次不在开放时段')


def validate_damage(records):
    from social_state import _id_key, _integer

    if type(records) is not dict:
        raise ValueError('无效血战海河洲伤害记录')
    for instance, points in records.items():
        _id_key(instance, 'haihe_damage.instance')
        allowed = {point for phase in phases(int(instance, 16)) for _, point in phase}
        if type(points) is not dict or not points or points.keys() - allowed:
            raise ValueError('无效血战海河洲首领布点')
        for row in points.values():
            if type(row) is not list or len(row) != 2 or not any(row):
                raise ValueError('无效血战海河洲伤害明细')
            for amount in row:
                _integer(amount, 0, 2**31 - 1, 'haihe_damage.amount')


def damage_deltas(owner, world, targets):
    if world is None or world is owner.state:
        return {}
    hits = {}
    for actor, after in world['mobs'].items():
        before = owner.state['mobs'].get(actor)
        if before is None or not before['alive'] or after['point_id'] not in targets:
            continue
        hp = before['hp'][0] - after['hp'][0]
        dp = before['dingli'][0] - after['dingli'][0]
        if hp > 0 or dp > 0:
            hits[after['point_id']] = (max(0, hp), max(0, dp))
    return hits


def capture_damage(owner, proposed, world):
    hits = damage_deltas(owner, world, owner.haihe_targets)
    if not hits:
        return False
    instance = f'{owner.haihe_scope:016x}'
    points = proposed.social['haihe_damage'].setdefault(instance, {})
    stamp = {}
    for point, (hp, dp) in hits.items():
        prior_hp, prior_dp = points.get(point, (0, 0))
        definition = owner._definition(owner.points[point])
        hp_max = definition['hp']
        dp_max = definition['attributes']['nMAX_DINGLI']
        points[point] = [min(hp_max, prior_hp + hp), min(dp_max, prior_dp + dp)]
        stamp[point] = (hits[point], tuple(points[point]))
    world['haihe_commit'] = stamp
    return True


def require_damage(owner, world):
    hits = damage_deltas(owner, world, owner.haihe_targets)
    if not hits:
        return
    saved = owner.store.state.social['haihe_damage'].get(f'{owner.haihe_scope:016x}', {})
    committed = {point: (value, tuple(saved.get(point, ()))) for point, value in hits.items()}
    if world.get('haihe_commit') != committed:
        raise ValueError('血战海河洲伤害尚未保存')
