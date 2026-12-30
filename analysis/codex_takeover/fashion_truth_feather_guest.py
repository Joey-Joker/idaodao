"""真理之羽副位的原准入、地形结算和离席。"""
import copy
from dataclasses import dataclass
from functools import cache
import hashlib
import json
import math

import fashion_truth_feather as feather
from native_buff_protocol import build_buff_add, build_buff_remove
from native_skill_cooldowns import build_skill_cooldown
from skill_protocol import build_cast_visual_probe, decode_cast_request
from static.travel.position_correction import build_physical_correction

JOIN = 20201482
POSE = 401760
PERMIT = 401767
OCCUPIED = 401769
VACATED = 401770


@dataclass(frozen=True)
class Seat:
    view: object
    entry: object
    permit_serial: int
    pose_serial: int


@cache
def source():
    raw = feather.SOURCE.with_name('fashion_truth_feather_guest_original.json').read_bytes()
    if hashlib.sha256(raw).hexdigest() != '13c872ce34ae6019ca53e2e047fa46915387acb10c2026ec6a4ea1defa6f8a30':
        raise ValueError('Original Truth Feather guest slot changed')
    return json.loads(raw)


def candidate(manager, team, scope, host, *, automatic=False):
    from literal_skill_books import before_cast, material

    entry = manager.c.active[0].entry_skills
    state = entry.fresh_state(scope)
    permit = state['buffs'].get(str(entry.actor), {}).get(str(PERMIT))
    if permit is None or permit['until'] <= manager.clock():
        raise ValueError('当前没有真理之羽副位许可')
    invitations = team.registry.interaction_invites
    views = [view for view in invitations.inbox.get(team.lease.token, {}).values()
             if view.group['room'].kind == feather.ROOM_TYPE and view.visible_room is not None
             and view.owner_scope[0] == permit['source']
             and (not host or view.group['room'].host == host)]
    if len(views) != 1 or not invitations.current(team.lease, scope, views[0]):
        raise ValueError('找不到本次许可对应的真理之羽')
    view, = views
    room = view.group['room']
    slot = source()['slot']
    if room.slot_of(entry.actor) or room.occupants()[slot] or manager.guest_performance is not None:
        raise ValueError('当前无法进入真理之羽副位')
    store = manager.c.active[2].store
    if store.state.powers[0][0] <= 0 or store.state.travel.get('pending') is not None:
        raise ValueError('当前角色无法入座')
    sample = manager.terrain.player_sample(scope[2], scope[0], scope[1])
    battle = sample.get('native_status', {}).get('battle', {}) if sample is not None else {}
    stage = view.group['stage']
    row = material()['rows'][JOIN]
    join = source()['join']
    if manager.clock() < manager.cooldowns.get((entry.actor, join['id']), 0):
        raise ValueError('真理之羽副位尚在冷却')
    if (battle.get('known') is not True or sample['position'][3] != stage['layer']
            or math.dist(stage['point'], sample['physical_position']) > row['selection']['distanceMax']):
        raise ValueError('无法确认真理之羽的入座位置')
    context = dict(scope=scope, target=room.host, battle=battle['value'], powers=store.state.powers,
                   literal_book_root=JOIN, multi_interact_slots=room.occupants(), multi_interact_destination=slot)
    before_cast(entry, row, state, context)
    entry.check(row, state, context)
    if automatic:
        from native_fashion_summons import prepare_cast_state

        # A recruited recipient transitions through the old pose's original SkillOut.
        # Keep this a draft until the native seat and its ground have been accepted.
        state, _, _ = prepare_cast_state(entry, row, scope, sample, store, anchor=JOIN, target=room.host)
    for frame in row['functions']['PreCastFunc']['frames']:
        if entry.condition(frame['conditions'], state, context):
            raise ValueError('当前姿态无法进入真理之羽')
    entry.check(join, state, context)
    return view, entry, permit, sample, context


def begin(manager, packet, scope, key):
    team = manager._online_team()
    if team is None:
        raise ValueError('当前无法进入真理之羽副位')
    req = decode_cast_request(packet)
    direction = req['caster_direction']
    if not math.isfinite(direction):
        raise ValueError('施放方向无效')
    selected = req['selected_target_id']
    explicit = int(req['target_raw'], 16) if req['target_type'] in (1, 5) else 0
    if selected and explicit and selected != explicit:
        raise ValueError('真理之羽的施放目标不一致')
    with team.registry.lock:
        queue_join(manager, team, scope, key, selected or explicit, direction)
    return []


def queue_join(manager, team, scope, key, host, direction, *, recruitment=None):
    if manager.pending is not None or manager.feather_guest is not None:
        raise ValueError('当前无法进入真理之羽副位')
    view, entry, permit, sample, _ = candidate(manager, team, scope, host, automatic=recruitment is not None)
    stage = view.group['stage']
    x, y, _ = stage['point']
    seat = source()
    angle = math.radians(seat['angle_degrees'] + feather.source()['room']['host']['direction_degrees'])
    point = dict(key='guest', x=round(x + seat['distance'] * math.cos(angle)),
                 y=round(y + seat['distance'] * math.sin(angle)), layer=stage['layer'])
    ticket = manager.terrain.request(scope[2], scope[0], scope[1], [point], sample['position'][2])
    if ticket is None:
        raise ValueError('暂时无法确认真理之羽副位地形')
    now = manager.clock()
    manager.pending = dict(key=key, scope=scope, spell=JOIN, flow=key[2], ticket=ticket,
                           point=point, direction=direction, view=view, entry=entry, recruitment=recruitment,
                           permit=permit['serial'], settle_at=now+seat['delay_ms']/1000, deadline=now+10)


def _host_effect(group, previous, current, source_actor):
    host = group['room'].host
    effects = group['stage']['birth_buffs']
    packets = []
    if (removed := effects.pop(str(previous), None)) is not None:
        packet = build_buff_remove(host, previous, removed['serial'])
        group['birth_removals'] = tuple(p for p in group['birth_removals'] if p != packet)
        packets.append(packet)
    serial = group.get('feather_effect_serial', 1) + 1
    group['feather_effect_serial'] = serial
    effects[str(current)] = dict(id=current, source=source_actor, serial=serial, until=math.inf)
    group['birth_removals'] += (build_buff_remove(host, current, serial),)
    return [*packets, build_buff_add(host, current, source_actor, serial, 0, run_forever=True)]


def settle(manager, job):
    from literal_skill_books import material
    from native_fashion_summons import prepare_cast_state

    team = manager._online_team()
    if team is None:
        raise ValueError('真理之羽场地连接已失效')
    if manager.clock() < job['settle_at']:
        return []
    point = job['point']
    given = job.get('ground')
    if given is None:
        answer = manager.terrain.take(job['ticket'])
        if answer is None:
            return []
        if answer.get('timeout'):
            raise ValueError('确认真理之羽副位地形超时')
        given, = answer['points']
        if (not given['ok'] or any(given[key] != point[key] for key in ('key', 'x', 'y'))
                or given.get('layer', point['layer']) != point['layer']):
            raise ValueError('真理之羽副位没有可用地面')
        job['ground'] = given
    with team.registry.lock:
        view, entry, permit, sample, context = candidate(manager, team, job['scope'], job['view'].group['room'].host,
                                                         automatic=job['recruitment'] is not None)
        if view is not job['view'] or entry is not job['entry'] or permit['serial'] != job['permit']:
            raise ValueError('真理之羽副位许可已改变')
        group = view.group
        room = group['room']
        correction = build_physical_correction(entry.actor, point['x'], point['y'],
                                               math.trunc(given['physical_z']), point['layer'])
        store = manager.c.active[2].store
        state, serial, packets = prepare_cast_state(entry, material()['rows'][JOIN], job['scope'], sample,
                                                     store, anchor=JOIN, target=room.host)
        worker = copy.copy(entry)
        worker.state, worker.serial = state, serial
        join = source()['join']
        frame, = join['functions']['LogicFunc']['frames']
        _, _, pose_operation, _, _ = frame['operations']
        pose_row = dict(join, functions=dict(join['functions'],
            LogicFunc=dict(frames=[dict(frame, operations=[pose_operation])])))
        effects = []
        worker.operations(pose_row, 'LogicFunc', state, context, effects)
        pose = state['buffs'][str(entry.actor)][str(POSE)]
        pose_packet = bytes.fromhex(pose['literal_native_add'])
        packets.extend(p for p in effects if p != pose_packet)
        state['version'] += 1
        visual = build_cast_visual_probe(JOIN, entry.actor, job['flow'], routine=1,
                                         caster_direction=job['direction'], target=room.host)
        milliseconds = int(join['cdLength'])
        cooldown = build_skill_cooldown(dict(id=join['id'],cd_id=join['id'],native_cd_ms=milliseconds))
        try:
            store._commit(copy.deepcopy(store.state))
        except OSError:
            if job['recruitment'] is None:
                raise
            # 自动入座保留许可及同一地形回执，下次仍按当前场景重新检查。
            return []
        entry.cancel('other_accepted_cast')
        entry.state, entry.scope, entry.serial = state, job['scope'], worker.serial
        manager.pending = None
        manager.seen[job['key']] = True
        if len(manager.seen) > 256:
            manager.seen.pop(next(iter(manager.seen)))
        group['room'] = room.seat(entry.actor, source()['slot'])
        seat = Seat(view, entry, permit['serial'], pose['serial'])
        manager.feather_guest = group['feather_guest'] = seat
        # NPC状态属于当前房间，由两端和之后进入视野的角色共用。
        public = [pose_packet, *_host_effect(group, VACATED, OCCUPIED, entry.actor)]
        team.registry.interaction_invites.publish(team.lease.token, group, public, participant=view, room_changed=True)
        manager.cooldowns[entry.actor, join['id']] = manager.clock() + milliseconds/1000
        return [visual, *packets, group['room'].sync(), correction, *public, cooldown]


def poll(manager, scope, team, *, leaving=False):
    seat = manager.feather_guest
    if seat is None:
        return []
    view, entry = seat.view, seat.entry
    group = view.group
    current = entry.state if entry.scope == view.guest_scope else None
    active = current['buffs'].get(str(entry.actor), {}) if current is not None else {}
    pose = active.get(str(POSE))
    room = group['room']
    alive = team is not None and team.registry.interaction_invites.current(team.lease, scope, view)
    if not leaving and alive and pose is not None and pose['serial'] == seat.pose_serial:
        return []
    packets = []
    for buff, serial in ((PERMIT, seat.permit_serial), (POSE, seat.pose_serial)):
        row = active.get(str(buff))
        if row is not None and row['serial'] == serial:
            del active[str(buff)]
            current['version'] += 1
            packets.append(build_buff_remove(entry.actor, buff, serial))
    manager.feather_guest = None
    if (group.get('feather_guest') is seat and not group.get('room_closed')
            and manager.clock() < group['until']):
        del group['feather_guest']
        group['room'] = room.seat(entry.actor, 0)
        changes = _host_effect(group, OCCUPIED, VACATED, room.host)
        if team is not None:
            public = [build_buff_remove(entry.actor, POSE, seat.pose_serial), *changes]
            team.registry.interaction_invites.publish(team.lease.token, group, public, participant=view, room_changed=True)
        packets.extend((*changes, group['room'].sync()))
    return packets if scope == view.guest_scope else []
