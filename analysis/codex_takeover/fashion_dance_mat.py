"""欲舞的原选点、舞毯和出生状态。"""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import hashlib
import json
import math

from native_buff_protocol import build_buff_add, build_buff_remove

ROOT = 20201311
START = 20201312
OFFER = 20201318
OFFER_BUFF = 401444
ROOM_TYPE = 308
NAME = '欲舞'
POLICY = 'original dance mat template and ground predicate'
SOURCE = Path(__file__).resolve().parent / 'static/mall/fashion_resources/dance_mat_original_sources.json'
SOURCE_SHA = '5b2852c0e765062c529171d90439c784d1d09bb41232ae2e43b5276757b4f8bc'
BRAZIERS_SOURCE = SOURCE.with_name('dance_mat_brazier_original.json')
BRAZIERS_SHA = 'aaee57baf9e73bcbedd1a7f3aae3a27f999159b467ed74dd446fa5f586de5654'
# 原子动作六次调用的环形角度用于本地站位。半径取共同参数500作为离线布局。
BRAZIER_RADIUS = 500


@lru_cache(maxsize=1)
def braziers():
    raw = BRAZIERS_SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != BRAZIERS_SHA:
        raise ValueError('Original dance mat companion source changed')
    doc = json.loads(raw)
    result = []
    for operation in doc['router']['operations']:
        values = [arg['value'] for arg in operation['arguments']]
        template = doc['templates'][values[1]]['template']
        result.append((int(values[1]), int(values[10]), int(values[14]), int(values[15]), template))
    return tuple(result)


@lru_cache(maxsize=1)
def material():
    from literal_skill_books import material as books

    raw = SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCE_SHA:
        raise ValueError('Original dance mat source changed')
    data = json.loads(raw)
    root = books()['rows'][ROOT]
    encoded = json.dumps(root, sort_keys=True, separators=(',', ':')).encode()
    if hashlib.sha256(encoded).hexdigest() != data['root_sha256']:
        raise ValueError('Original dance mat spell changed')
    npc = data['npc']
    template = dict(npc['template'], direction=math.radians(npc['slot_heading']),
                    buffs=(npc['birth_buff'],), buff_lifetimes={npc['birth_buff']: npc['birth_ms']})
    children = braziers()
    templates = {npc['id']: template, **{tid: dict(props, buffs=(bid,), buff_lifetimes={bid: ms}, owner_sources=(bid,))
                                       for tid, _, bid, ms, props in children}}
    return dict(root=root, name=NAME, parents=(npc['id'],), children=tuple(tid for tid, *_ in children),
                lease_ms=data['lease_ms'], templates=templates, remove_birth_on_leave=True, policy=POLICY)


def points(data, x, y, layer):
    host, = data['parents']
    heading = data['templates'][host]['direction']
    result = [dict(key='carrier', template=host, x=x, y=y, layer=layer, direction=heading)]
    for tid, degrees, *_ in braziers():
        angle = heading + math.radians(degrees)
        result.append(dict(key=str(tid), template=tid, layer=layer, direction=angle % math.tau,
                           x=round(x + BRAZIER_RADIUS * math.cos(angle)),
                           y=round(y + BRAZIER_RADIUS * math.sin(angle))))
    return result


@lru_cache(maxsize=1)
def offer_material():
    from static.mall.fashion_resources.parse_skill_logical_source import SOURCE, SOURCE_SHA, entry_row, parse

    raw = SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCE_SHA:
        raise ValueError('原欲舞起舞许可数据已改变')
    row, = (entry_row(item['fields']) for item in parse(raw)['rows'] if item['fields']['m_nSkillID'] == OFFER)
    frame, = row['functions']['LogicFunc']['frames']
    operation, = frame['operations']
    source, target, effect, duration, *_ = (arg['value'] for arg in operation['arguments'])
    if (operation['operation_name'], source, target, int(effect)) != ('AddBuff', 'EventSource', 'EventTarget', OFFER_BUFF):
        raise ValueError('原欲舞起舞许可操作已改变')
    return row['selection']['distanceMax'], int(duration)


@dataclass(frozen=True)
class Offer:
    scope: tuple
    group: dict
    host: int
    serial: int
    until: float


def target_hint(manager, scope):
    offer = manager.dance_offer
    if (offer is not None and offer.scope == scope and manager.clock() < offer.until
            and not offer.group.get('room_closed') and not offer.group['room'].occupants()[1]):
        return offer.host
    return 0


def clear_offer(manager, scope):
    offer = manager.dance_offer
    manager.dance_offer = None
    if offer is not None and offer.scope == scope:
        return [build_buff_remove(scope[0], OFFER_BUFF, offer.serial)]
    return []


def poll_offer(manager, scope, team):
    owner = manager.groups.get(ROOT)
    invites = team.registry.interaction_invites if team is not None else None
    views = () if invites is None else invites.inbox.get(team.lease.token, {}).values()
    approved = [view for view in views if view.group['room'].kind == ROOM_TYPE and view.application == 'approved'
                and view.delivered and not view.consumed]
    if (scope is None or manager.terrain is None or not (owner or approved)
            or manager.guest_performance is not None or manager.feather_guest is not None
            or any(group['room'].owner_slot for group in manager.groups.values() if 'room' in group)):
        return clear_offer(manager, scope)
    sample = manager.terrain.player_sample(scope[2], scope[0], scope[1])
    battle = sample.get('native_status', {}).get('battle', {}) if sample is not None else {}
    store = manager.c.active[2].store
    if (battle.get('known') is not True or battle['value'] or store.state.travel['pending'] is not None
            or store.state.powers[0][0] <= 0):
        return clear_offer(manager, scope)
    groups = [view.group for view in approved if invites.current(team.lease, scope, view)]
    if (owner is not None and owner['scope'] == scope
            and ROOT in manager.c.profile.get('_literal_book_skills', ())):
        groups.append(owner)
    now = manager.clock()
    radius, duration = offer_material()
    options = []
    for group in groups:
        room = group['room']
        stage = group['stage']
        birth = stage['birth_buffs'].get('401439')
        if (group.get('room_closed') or now >= group['until'] or room.occupants()[1] or room.slot_of(scope[0])
                or birth is None or now >= birth['until'] or sample['position'][3] != stage['layer']):
            continue
        distance = math.dist(sample['physical_position'], stage['point'])
        if distance <= radius:
            options.append((distance, room.host, group))
    if not options:
        return clear_offer(manager, scope)
    _, host, group = min(options, key=lambda option: option[:2])
    old = manager.dance_offer
    if old is not None and old.scope == scope and old.group is group and now < old.until - .3:
        return []
    packets = clear_offer(manager, scope)
    entry = manager.c.active[0].entry_skills
    entry.serial = (entry.serial + 1) & 0xffffffff
    milliseconds = min(duration, math.ceil((group['stage']['birth_buffs']['401439']['until'] - now) * 1000))
    manager.dance_offer = Offer(scope, group, host, entry.serial, now + milliseconds / 1000)
    packets.append(build_buff_add(scope[0], OFFER_BUFF, host, entry.serial, milliseconds))
    return packets
