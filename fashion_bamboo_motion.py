"""竹马跳起后的滑落及掉马。"""
import math
from dataclasses import dataclass

from common_motion_protocol import append_events, build_ascend_event, build_descend_event
from native_air_fact import project
from native_entry_motion import MAX_DRIFT, QUERY_SECONDS
from native_first_jump import soar_packet
from skill_behavior_protocol import with_behavior
from skill_movement_protocol import MovePoint, build_move_event


@dataclass
class Motion:
    scope: tuple
    entry: object
    terrain: object
    sender: object
    cancellation: int
    template: bytes
    descend: bytes
    origin: dict
    height: float
    highest: float
    until: float
    marker: int | None
    heading: float
    ticket: str | None = None
    points: tuple = ()


def prepare(packet, operations):
    overrides = [values for name, values in operations if name == 'ChangeSkillBehavior']
    if overrides:
        behavior, strike = overrides[-1]
        if strike != 'ST_DEFAULT':
            raise ValueError('原跳马表现类型不符')
        packet = with_behavior(packet, int(behavior))
    slide, = {tuple(values) for name, values in operations if name == 'Slide'}
    velocity, gravity, factor, limit, _, _ = slide
    descend = build_descend_event(gravity=int(gravity), speed_factor=float(factor),
        velocity=int(velocity), velocity_max=int(limit), start_time=0)
    soar = {tuple(values) for name, values in operations if name == 'Soar'}
    if soar:
        literal, = soar
        horizontal, height, relative, factor = map(int, literal)
        if (horizontal, relative, factor) != (0, 0, 1):
            raise ValueError('原跳马腾空参数不符')
        return soar_packet(packet, height), (packet, descend, 0, height)
    ascend, = {tuple(values) for name, values in operations if name == 'Ascend'}
    distance, height, mode = map(int, ascend)
    if mode != 1:
        raise ValueError('原掉马腾空参数不符')
    return packet, (packet, descend, distance, height)


def arm(manager, scope, entry, sample, heading, data, *, jumping):
    from fashion_shangwan import BAMBOO_AIR

    clear(manager)
    template, descend, distance, height = data
    now = manager.clock()
    origin_z = sample['physical_position'][2]
    marker = entry.state['buffs'][str(entry.actor)].get(str(BAMBOO_AIR)) if jumping else None
    if jumping and marker is None:
        return False
    job = Motion(scope, entry, manager.terrain, manager.terrain.sender, entry.cancellation_serial, template, descend,
                 sample, height, origin_z, marker['until'] if marker else now+QUERY_SECONDS,
                 marker['serial'] if marker else None, heading)
    if jumping:
        manager.bamboo_motion = job
        return False
    # 离线按原掉马的-500与300生成后退上抬路径。54本身不含坐标。
    x, y, _, layer = sample['position']
    job.points = tuple(dict(key=f'bamboo-dismount:{i}', layer=layer,
                            x=round(x+math.cos(heading)*distance*i/4),
                            y=round(y+math.sin(heading)*distance*i/4)) for i in range(5))
    job.ticket = manager.terrain.request(scope[2], scope[0], scope[1], job.points, sample['position'][2])
    if job.ticket is None:
        return False
    manager.bamboo_motion = job
    return True


def clear(manager):
    job = manager.bamboo_motion
    manager.bamboo_motion = None
    if job is not None and job.ticket is not None:
        job.terrain.cancel_height(job.ticket)


def _dismount_path(manager, job, sample, answer):
    from native_dungeon_tangxuanling_motion import constrain as constrain_stake
    from native_dungeon_jiuchi_motion import constrain as constrain_jiuchi

    if (sample is None or sample['z_factor'] != job.origin['z_factor']
            or sample['position'][3] != job.origin['position'][3]
            or math.dist(sample['physical_position'], job.origin['physical_position']) > MAX_DRIFT
            or answer.get('scene') != job.scope[2] or not all(p['ok'] for p in answer['points'])):
        return []
    heights = {p['key']: p for p in answer['points']}
    wz = sample['z_factor']
    pos = sample['physical_position']
    physical = [tuple(pos)+(sample['position'][3],)]
    wire = [tuple(sample['position'])]
    for i, p in enumerate(job.points):
        z = pos[2] + job.height*i/4
        ground = heights[p['key']]
        if ground['z_factor'] != wz or z + wz < ground['physical_z']:
            return []
        if i:
            physical.append((p['x'], p['y'], z, p['layer']))
            wire.append((p['x'], p['y'], round(z/wz), p['layer']))
    physical, wire = constrain_stake(manager.c.dungeon, physical, wire)
    _, wire = constrain_jiuchi(manager.c.dungeon, physical, wire)
    return [MovePoint(*(round(v) for v in point)) for point in wire]


def poll(manager, scope, wearing):
    from fashion_shangwan import BAMBOO_AIR

    job = manager.bamboo_motion
    if job is None:
        return []
    entry = job.entry
    now = manager.clock()
    if (not wearing or scope != job.scope or entry.scope != scope or entry is not manager.c.active[0].entry_skills
            or entry.cancellation_serial != job.cancellation or manager.terrain is not job.terrain
            or manager.terrain.sender is not job.sender):
        clear(manager)
        return []
    store = manager.c.active[2].store
    if store.state.powers[0][0] <= 0 or store.state.travel['pending'] is not None:
        clear(manager)
        return []
    if now >= job.until:
        clear(manager)
        return [job.template] if job.ticket is not None else []
    sample = manager.terrain.player_sample(scope[2], scope[0], scope[1])
    if job.ticket is not None:
        answer = manager.terrain.take(job.ticket)
        if answer is None:
            return []
        try:
            points = _dismount_path(manager, job, sample, answer)
            if len(points) >= 2:
                packet = append_events(job.template, [build_ascend_event(), build_move_event(points, job.heading)])
                job.ticket = None
                job.origin, job.highest = sample, sample['physical_position'][2]
                job.height = points[-1].z*sample['z_factor'] - job.highest
                job.until = now+5
                return [packet]
        except ValueError as error:
            manager.emit('fashion_bamboo_path_unavailable', actor=entry.actor, reason=str(error))
        manager.bamboo_motion = None
        return [job.template]
    if job.marker is not None:
        marker = entry.state['buffs'].get(str(entry.actor), {}).get(str(BAMBOO_AIR))
        if marker is None or marker['serial'] != job.marker:
            manager.bamboo_motion = None
            return []
    try:
        air = project(dict(scope=scope), sample).get('original_native_is_air')
    except ValueError as error:
        manager.emit('fashion_bamboo_air_unavailable', actor=entry.actor, reason=str(error))
        manager.bamboo_motion = None
        return []
    origin = job.origin['physical_position'][2]
    if air is not True:
        if air is False and job.highest > origin:
            manager.bamboo_motion = None
        return []
    z = sample['physical_position'][2]
    # 原45/31先后送入上升控制器，46在实测达到顶点或开始回落后送入同一流水。
    reached = z >= origin+job.height-sample['z_factor']
    falling = job.highest > origin and z < job.highest
    job.highest = max(job.highest, z)
    if reached or falling:
        manager.bamboo_motion = None
        return [append_events(job.template, [job.descend])]
    return []
