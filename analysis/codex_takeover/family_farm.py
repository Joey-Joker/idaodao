"""驻地开垦、作物生长和原农田协议。"""
from collections import defaultdict
from functools import cache, lru_cache
from hashlib import sha256
import json
from pathlib import Path
import struct

from actor_activity_state import DAY, OFFSET, day_start
from native_items import NormalItem
from skill_protocol import request_body, response
from weekly_calendar_state import week_start
import family_wish as wish

MAP, PLANE = 250014, 74304
FAMILY, PLANT = 2, 21
PICK, POST_RIPE = 23, 24
SAVE_VERSION = 217
CARE_SAVE_VERSION = 218
HELP_HARVEST_SAVE_VERSION = 219
STEAL_SAVE_VERSION = 220
TIMEOUT_MAIL_SAVE_VERSION = 223
LEDGER = 'crops'
MAIL = 'crop_mail'
MAIL_PREFIX = 0x79 << 48
MAIL_LIFETIME = 365 * DAY
MAIL_LIMIT = 4096
PLANT_ACTION = 'crop_plant'
HARVEST_ACTION = 'crop_harvest'
HELP_HARVEST_ACTION = 'crop_help_harvest'
STEAL_ACTION = 'crop_steal'
REMOVE_ACTION = 'crop_remove'
CARE_ACTION, HELP_CARE_ACTION = 'crop_care', 'crop_help_care'
PLANT_REQ, PLANT_RSP, OPEN_BC = 0x6aa5, 0x6aa6, 0x6aae
REMOVE_REQ, REMOVE_RSP = 0x6aa7, 0x6aa8
HARVEST_REQ, HARVEST_RSP = 0x6b6d, 0x6b6e
HELP_HARVEST_RSP = 0x6b6f
STEAL_REQ, STEAL_RSP = 0x6b71, 0x6b72
CROP_BC, REMOVE_BC, LIST_REQ, LIST_RSP = 0x6b89, 0x6b8a, 0x6b90, 0x6b91
DETAIL_REQ, DETAIL_RSP = 0x6b8b, 0x6b8c
QUOTA_REQ, QUOTA_RSP = 0x6b8e, 0x6b8f
CARE_REQUESTS = {0x6b74: 1, 0x6b7c: 2, 0x6b78: 3}
REQUESTS = {PLANT_REQ: '>Q5i', REMOVE_REQ: '>Q3iQ2i', HARVEST_REQ: '>BQiB', STEAL_REQ: '>QiB',
            LIST_REQ: '>Q', QUOTA_REQ: '>Q',
            **dict.fromkeys(CARE_REQUESTS, '>BQiB'), wish.BLESS_REQ: '>QiB', wish.WISH_REQ: '>QiB'}
ACTIONS = {PLANT_REQ: PLANT_ACTION, HARVEST_REQ: HARVEST_ACTION, REMOVE_REQ: REMOVE_ACTION, STEAL_REQ: STEAL_ACTION}
CROP_ACTIONS = (*ACTIONS.values(), CARE_ACTION, HELP_CARE_ACTION, HELP_HARVEST_ACTION, *wish.ACTIONS)
SHOVEL = 40103034
SEEDS = {
    40101101: (1, 10102, (40103017, 40102078)),
    40101201: (1, 20102, (40102064, 40102079)),
    40101301: (2, 30102, (40102052, 40102080)),
}
TODDLER_SECONDS, GROW_SECONDS, RIPE_SECONDS = 36_000, 432_000, 172_800
LIFETIME = TODDLER_SECONDS + GROW_SECONDS + RIPE_SECONDS
GATHER_LIMITS = (2, 4, 8)
HELP_CARE_LIMIT = 8
HELP_HARVEST_LIMIT = 5
CARE_REWARD = 100000
HEALTH_BY_EVENT = (0, 20, 35, 50)
HOUR = 3600
GROW_PROTECTION = 24 * HOUR
EVENT_INTERVAL = 4 * HOUR
LIST_LIMIT = 30
INTERACTION_RANGE = 1000
FORESTER_SHOP = 4190
FORESTER_TEMPLATE, FORESTER_MENU = 20107771, 2010777100
FORESTER_POINTS = ((497, 61459, 104188), (498, 75836, 110480), (499, 93861, 102517))
SEED_SHELVES = {4710: 40101101, 4711: 40101201, 4712: 40101301}


def decode_request(mid, inner, actor):
    body = request_body(mid, inner)
    if struct.unpack_from('>Q', inner, 16)[0] != actor:
        raise ValueError('驻地作物请求与当前角色不符。')
    if mid == DETAIL_REQ:
        if len(body) < 9:
            raise ValueError('无效驻地作物查询。')
        flow, count = struct.unpack_from('>ii', body)
        if not 0 <= count <= LIST_LIMIT or len(body) != 9 + 8 * count:
            raise ValueError('无效驻地作物查询数量。')
        return flow, struct.unpack_from(f'>{count}Q', body, 8), body[-1]
    fmt = REQUESTS[mid]
    if len(body) != struct.calcsize(fmt):
        raise ValueError('无效驻地作物请求长度。')
    return struct.unpack(fmt, body)


@cache
def plots():
    raw = (Path(__file__).parent / 'static/social/family_farm_plots.json').read_bytes()
    return {int(slot): tuple(row) for slot, row in json.loads(raw)['plots'].items()}


def open_plots(family):
    technology = family.get('tech', {}).get('55', (0,))[0]
    return tuple(slot for slot, (_, level, _, rank, *_) in plots().items()
                 if family['level'] >= level and technology >= rank)


def farm_rid(guild, slot):
    identity = sha256(b'family-farm\0' + struct.pack('>QI', guild, slot)).digest()
    return 0x6600000000000000 | int.from_bytes(identity[:7], 'big')


def crop_rid(token):
    return 0x6700000000000000 | int(token[:14], 16)


def active_crops(family, now):
    return {rid: crop for rid, crop in family.get(LEDGER, {}).items()
            if now < (wish.expires_at(crop) if crop['seed'] == wish.SEED else crop['planted'] + LIFETIME)}


def seed_kind(seed):
    return wish.KIND if seed == wish.SEED else SEEDS.get(seed, (0,))[0]


@lru_cache(maxsize=2048)
def care_events(rid, planted):
    grown = planted + TODDLER_SECONDS
    ripe = grown + GROW_SECONDS
    events = []
    for start, end, maximum, weights in (
            (planted, grown, 5, (85, 100, 5)),
            (grown + GROW_PROTECTION, ripe, 15, (5, 3, 2))):
        next_event = start
        remaining = maximum
        for hour in range((start // HOUR + 1) * HOUR, end, HOUR):
            if hour < next_event or not 7 <= (hour + OFFSET) // HOUR % 24 <= 21:
                continue
            roll = int.from_bytes(sha256(struct.pack('>QI', int(rid, 16), hour)).digest()[:4], 'big') % sum(weights)
            water, fertilize, _ = weights
            event = 1 if roll < water else 2 if roll < water + fertilize else 3
            next_event = hour + EVENT_INTERVAL
            events.append((hour, min(next_event, end), event))
            remaining -= 1
            if not remaining:
                break
    return tuple(events)


def care_state(rid, crop, now):
    cared = crop.get('care', ())
    health = 0
    active = None
    for start, end, event in care_events(rid, crop['planted']):
        if start > now:
            break
        if start in cared:
            health += HEALTH_BY_EVENT[event]
        elif now < end:
            active = start, event
    return min(health, 100), active


def quality(health):
    return int(health >= 30) + int(health >= 80)


def harvest_reward(seed, color, *, helper=False, stolen=False):
    _, reward, (material, common) = SEEDS[seed]
    offset = color + 3 * helper + 6 * stolen
    return reward + offset, ((material + offset, 1), (common, 2 if seed == 40101101 and color else 1))


def validate(crops):
    if type(crops) is not dict or len(crops) > 2 * len(plots()):
        raise ValueError('无效驻地作物账目。')
    slots = set()
    fields = {'seed', 'owner', 'plot', 'slot', 'planted', 'gathered'}
    for rid, crop in crops.items():
        if (type(rid) is not str or len(rid) != 16 or not rid.startswith('67')
                or any(digit not in '0123456789abcdef' for digit in rid)
                or type(crop) is not dict or crop.keys() - {'care', 'helpers', 'thieves', 'wish'} != fields
                or any(type(crop[key]) is not int for key in fields)):
            raise ValueError('无效驻地作物记录。')
        seed, plot, slot = crop['seed'], crop['plot'], crop['slot']
        if (plot not in plots() or plots()[plot][0] != seed_kind(seed)
                or slot not in (0, 1) or (plot, slot) in slots
                or not 0 < crop['owner'] < 2**64 or not 0 < crop['planted'] < 2**31 - LIFETIME):
            raise ValueError('无效驻地作物位置或进度。')
        if seed == wish.SEED:
            if crop.keys() != fields | {'wish'} or any(plots()[p][0] == wish.KIND for p, _ in slots):
                raise ValueError('无效帮派许愿树地块。')
            wish.validate(crop)
            slots.add((plot, slot))
            continue
        if 'wish' in crop:
            raise ValueError('普通作物不能包含许愿记录。')
        if 'care' in crop:
            care = crop['care']
            possible = {start for start, _, _ in care_events(rid, crop['planted'])}
            if (type(care) is not list or not care or any(type(at) is not int or at not in possible for at in care)
                    or care != sorted(set(care))):
                raise ValueError('无效驻地作物照料记录。')
        health, _ = care_state(rid, crop, crop['planted'] + LIFETIME)
        color = quality(health)
        if not 0 <= crop['gathered'] <= GATHER_LIMITS[color]:
            raise ValueError('无效驻地作物采集次数。')
        for key in ('helpers', 'thieves'):
            if key in crop:
                actors = crop[key]
                if (type(actors) is not list or not 0 < len(actors) <= crop['gathered']
                        or any(type(actor) is not int or not 0 < actor < 2**64 or actor == crop['owner']
                               for actor in actors) or len(set(actors)) != len(actors)):
                    raise ValueError('无效驻地作物采集角色记录。')
        thieves = crop.get('thieves', ())
        if (thieves and (not color or len(thieves) > GATHER_LIMITS[color] // 2)
                or len(crop.get('helpers', ())) + len(thieves) > crop['gathered']):
            raise ValueError('无效驻地作物私摘次数。')
        slots.add((plot, slot))


def stage(crop, now, color):
    planted = crop['planted']
    ripe = planted + TODDLER_SECONDS + GROW_SECONDS
    if now >= ripe:
        event = POST_RIPE if crop['gathered'] == GATHER_LIMITS[color] else PICK
        return ripe, 2, event
    if now >= planted + TODDLER_SECONDS:
        return planted + TODDLER_SECONDS, 1, 0
    return planted, 0, 0


def crop_info(guild, rid, crop, now):
    if crop is None:
        return bytes(struct.calcsize('>iiQQ11iBBiBQ4i'))
    seed = crop['seed']
    if seed == wish.SEED:
        started, growth, event = wish.stage(crop, now)
        rank = wish.color(crop)
        count = len(crop['wish']['blessed'])
        wishes = len(crop['wish']['wished'])
        return struct.pack('>iiQQ11iBBi', seed, seed, int(rid, 16), crop['owner'], event, count, rank,
                           rank if growth == 2 else 0, started, growth, crop['slot'], crop['plot'],
                           crop['planted'], 0, 0, 0, 0, wishes) + crop_location(guild, crop)
    health, active = care_state(rid, crop, now)
    rank = quality(health)
    started, growth, event = stage(crop, now, rank)
    if active is not None:
        event = active[1]
    color = rank if growth == 2 else 0
    helpers = crop.get('helpers', ())
    thieves = crop.get('thieves', ())
    return struct.pack('>iiQQ11iB', seed, seed, int(rid, 16), crop['owner'],
                       event, health, rank, color, started, growth, crop['slot'], crop['plot'], crop['planted'],
                       crop['gathered'], GATHER_LIMITS[color], len(helpers)) + struct.pack(
                           f'>{len(helpers)}QB{len(thieves)}Qi', *helpers, len(thieves), *thieves, 0
                       ) + crop_location(guild, crop)


def crop_location(guild, crop):
    x, y, z = (round(coord) for coord in plots()[crop['plot']][4:7])
    return struct.pack('>BQ4i', FAMILY, guild, MAP, x, y, z)


def removed(guild, rid, crop):
    return response(REMOVE_BC, struct.pack('>Q3iQ', int(rid, 16), crop['seed'], crop['slot'], crop['plot'], crop['owner'])
                    + crop_location(guild, crop))


def owned_crops(guild, crops, actor, now):
    wires = [crop_info(guild, rid, crop, now) for rid, crop in crops.items() if crop['owner'] == actor][:LIST_LIMIT]
    return response(LIST_RSP, bytes((len(wires),)) + b''.join(wires))


def crop_details(guild, crops, flow, requested, now):
    keys = (f'{rid:016x}' for rid in dict.fromkeys(requested))
    wires = [crop_info(guild, rid, crops[rid], now) for rid in keys if rid in crops]
    return response(DETAIL_RSP, struct.pack('>ii', flow, len(wires)) + b''.join(wires) + bytes((FAMILY,)))


def harvested(actor, *, helper=False, success=True):
    return response(HELP_HARVEST_RSP if helper else HARVEST_RSP, struct.pack('>Qi', actor, 0 if success else -1))

def stole(actor, *, success=True):
    return response(STEAL_RSP, struct.pack('>Qi', actor, 0 if success else -1))



def cared(mid, actor, helper, *, success):
    return response(mid + (2 if helper else 1), struct.pack('>Qi', actor, 0 if success else -1))


def help_count(operations, action, since, now):
    return sum(row['action'] == action and since <= row['at'] <= now for row in operations.values())


def quotas(operations, now):
    day, week = day_start(now), week_start(now)
    records = [struct.pack('>IIHHHi', 0, now, help_count(operations, action, day, now),
                           help_count(operations, action, week, now), 0, 0)
               for action in (HELP_HARVEST_ACTION, HELP_CARE_ACTION)]
    for action in (wish.BLESS_ACTION, wish.PLANT_ACTION):
        records.append(struct.pack('>IIHHHi', 0, now, wish.count_in_period(operations, action, day, now),
                                   wish.count_in_period(operations, action, week, now), 0, 0))
    return response(QUOTA_RSP, b''.join(records) + struct.pack('>ii', 1, wish.GROUP) + b''.join(records[2:]))


def wish_result(mid, actor, helper, *, success=True):
    return response(mid + (2 if helper else 1), struct.pack('>Qi', actor, 0 if success else -1))


def add_mail(inbox, token, helper_name, now, *, harvest=None, stolen=False):
    inbox = {key: row for key, row in inbox.items() if now < row['sent'] + MAIL_LIFETIME}
    if len(inbox) >= MAIL_LIMIT:
        raise ValueError('作物主人的种植邮件已满。')
    identity = sha256(f'family-crop-help:{token}'.encode('ascii')).digest()
    mail_id = MAIL_PREFIX | int.from_bytes(identity[:6], 'big')
    key = f'{mail_id:016x}'
    if key in inbox:
        raise ValueError('作物采集邮件编号重复。')
    inbox[key] = dict(helper=helper_name, harvest=harvest, sent=now, read_at=0, pending=3 if harvest else 0)
    if stolen:
        inbox[key]['stolen'] = True
    return inbox


def care_timeouts(crops, now):
    for rid, crop in crops.items():
        if crop['seed'] == wish.SEED:
            continue
        cared = crop.get('care', ())
        for start, end, event in care_events(rid, crop['planted']):
            if end > now:
                break
            if start not in cared and now < end + MAIL_LIFETIME:
                digest = sha256(f'family-crop-timeout:{rid}:{start}'.encode('ascii')).digest()
                key = f'{MAIL_PREFIX | int.from_bytes(digest[:6], "big"):016x}'
                yield crop['owner'], (key, event, end)


def add_timeout_mail(inbox, events, now):
    missing = {key: dict(timeout=event, harvest=None, sent=end, read_at=0, pending=0)
               for key, event, end in events if key not in inbox}
    if not missing:
        return inbox
    updated = {key: row for key, row in inbox.items() if now < row['sent'] + MAIL_LIFETIME}
    updated.update(missing)
    if len(updated) > MAIL_LIMIT:
        from native_purchase_store import PurchaseError
        raise PurchaseError('作物主人的种植邮件已满。')
    return updated


def validate_mail(inbox):
    from social_state import _hex, _integer, _text

    if type(inbox) is not dict or len(inbox) > MAIL_LIMIT:
        raise ValueError('无效驻地作物邮件账目。')
    for key, row in inbox.items():
        _hex(key, 16, MAIL)
        if int(key, 16) >> 48 != MAIL_PREFIX >> 48 or type(row) is not dict:
            raise ValueError('无效驻地作物邮件记录。')
        fields = {'harvest', 'sent', 'read_at', 'pending'}
        if 'timeout' in row:
            if row.keys() != fields | {'timeout'} or row['harvest'] is not None:
                raise ValueError('无效驻地作物照料超时邮件。')
            _integer(row['timeout'], 1, 3, MAIL)
        else:
            if row.keys() - {'stolen'} != fields | {'helper'}:
                raise ValueError('无效驻地作物邮件记录。')
            if 'stolen' in row and (row['stolen'] is not True or row['harvest'] is None):
                raise ValueError('无效驻地作物私摘邮件。')
            _text(row['helper'], 31, MAIL)
        _integer(row['sent'], 1, 2**31 - 1, MAIL)
        _integer(row['read_at'], row['sent'] if row['read_at'] else 0, 2**31 - 1, MAIL)
        harvest = row['harvest']
        if harvest is None:
            _integer(row['pending'], 0, 0, MAIL)
        else:
            if (type(harvest) is not list or len(harvest) != 2
                    or type(harvest[0]) is not int or harvest[0] not in SEEDS):
                raise ValueError('无效驻地作物邮件奖励。')
            _integer(harvest[1], 0, 2, MAIL)
            if row.get('stolen') and not harvest[1]:
                raise ValueError('绿色驻地作物处于系统保护。')
            _integer(row['pending'], 0 if row['read_at'] else 3, 3, MAIL)


def incoming_mail(inbox, now):
    for key, row in inbox.items():
        expires = min(2**31 - 1, row['sent'] + MAIL_LIFETIME)
        if expires <= now:
            continue
        mail_id = int(key, 16)
        if row['harvest'] is None:
            attachments = []
            text = ('您的作物因无人照料健康度未获得提升。' if 'timeout' in row
                    else f"{row['helper']}帮助您照料了作物。")
        else:
            _, items = harvest_reward(*row['harvest'], stolen=row.get('stolen', False))
            attachments = [NormalItem(tid, mail_id + i, count, i) if row['pending'] & 1 << i else None
                           for i, (tid, count) in enumerate(items)]
            text = f"{row['helper']}帮助您收获了作物，请领取您的收获奖励。"
            if row.get('stolen'):
                text = '您的作物被他人私摘了一次，您采集奖励略微减少了。请领取您的收获奖励。'
        yield dict(crop_mail=key, id=mail_id, sender='系统', title='种植系统邮件', text=text,
                   sent=row['sent'], expires=expires, read_at=row['read_at'], claimed=not row['pending'],
                   exact_attachments=attachments)


def updated(wire):
    return response(CROP_BC, wire)


def planted(guild, rid='', crop=None, now=0):
    belonger = (FAMILY, crop['plot'], crop['slot']) if crop else (0, 0, 0)
    return response(PLANT_RSP, struct.pack('>i', 0 if crop else -1)
                    + crop_info(guild, rid, crop, now) + struct.pack('>3i', *belonger))


def dug_up(land, belonger, plot, slot, rid, *, success):
    return response(REMOVE_RSP, struct.pack('>iQQ3i', 0 if success else -1, land, rid, belonger, plot, slot))


def opened(guild, slots, crops=None):
    by_plot = defaultdict(list)
    if crops is not None:
        for crop, wire in crops.values():
            by_plot[crop['plot']].append(wire)
    body = struct.pack('>i', len(slots))
    body += b''.join(struct.pack('>QQiiiQi', slot, farm_rid(guild, slot), FAMILY, plots()[slot][0], PLANT, guild,
                                 len(by_plot[slot])) + b''.join(by_plot[slot]) for slot in slots)
    return response(OPEN_BC, body)
