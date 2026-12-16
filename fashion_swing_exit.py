"""秋千树离场触发的原前翻滚，使用角色自己的地形与朝向样本。"""
import math

from common_motion_protocol import append_events
from native_entry_motion import MAX_DRIFT, QUERY_SECONDS, ROLLS, ROLL_DISTANCE
from native_facing_fact import project
from skill_behavior_protocol import with_behavior
from skill_movement_protocol import MovePoint, build_move_event
from skill_protocol import build_cast_visual_probe

ROLL = 1107002


def arm(manager, group, scope, entry, performance, *, replacing=False):
    if scope != manager._scope() or entry.scope != scope or not group['room'].slot_of(entry.actor):
        return
    pose, serial = performance['pose']
    bound = entry.state['buffs'].get(str(entry.actor), {}).get(str(pose))
    if bound is None or bound['serial'] != serial:
        return
    manager.swing_exit = dict(scope=scope, entry=entry, cancellation=entry.cancellation_serial + int(replacing),
                              flow=group['room'].host & 0xffff, deadline=manager.clock() + QUERY_SECONDS)


def poll(manager, scope):
    job = manager.swing_exit
    if job is None:
        return []
    entry = job['entry']
    if scope != job['scope'] or manager.clock() >= job['deadline']:
        manager.swing_exit = None
        return []
    store = manager.c.active[2].store
    if (manager.c.active[0].entry_skills is not entry or entry.cancellation_serial != job['cancellation']
            or store.state.powers[0][0] <= 0 or store.state.travel['pending'] is not None):
        manager.swing_exit = None
        return []
    actor, map_id, scene, _ = scope
    sample = manager.terrain.player_sample(scene, actor, map_id)
    if sample is None:
        return []
    wire = sample['position']
    if 'ticket' not in job:
        try:
            heading = project(dict(scope=scope), sample).get('original_native_facing_radians')
        except ValueError as error:
            manager.swing_exit = None
            manager.emit('fashion_swing_exit_unavailable', actor=actor, reason=str(error))
            return []
        if heading is None:
            return []
        points = []
        for i in range(4):
            distance = ROLL_DISTANCE * i / 3
            points.append(dict(key=f'entry-motion:{job["cancellation"]}:{job["flow"]}:{i}',
                               x=round(wire[0] + math.cos(heading) * distance),
                               y=round(wire[1] + math.sin(heading) * distance), layer=wire[3]))
        ticket = manager.terrain.request(scene, actor, map_id, points, wire[2])
        if ticket is None:
            manager.swing_exit = None
            return []
        job.update(ticket=ticket, points=points, sample=sample, heading=heading)
        return []
    answer = manager.terrain.take(job['ticket'])
    if answer is None:
        return []
    manager.swing_exit = None
    original = job['sample']
    if (wire[3] != original['position'][3] or sample['z_factor'] != original['z_factor']
            or math.dist(sample['physical_position'][:2], original['physical_position'][:2]) > MAX_DRIFT):
        return []
    behavior, _ = ROLLS[ROLL]
    water = sample.get('native_status', {}).get('water', {})
    visual = with_behavior(build_cast_visual_probe(ROLL, actor, job['flow'], routine=0x101,
                                                    caster_direction=job['heading']),
                           behavior, strike_type=int(water.get('known') is True and water.get('value') is True))
    packet = visual
    from native_career_counter_motion import grounded_path

    try:
        path = grounded_path(manager.c.dungeon, scope, job['points'], sample, answer)
        if len(path) >= 2:
            packet = append_events(packet, [build_move_event([MovePoint(*point) for point in path], job['heading'])])
    except ValueError as error:
        # Common forward roll keeps the native action when ground cannot certify a path.
        manager.emit('fashion_swing_exit_unavailable', actor=actor, reason=str(error))
    if manager.c.fashion_youyu is not None:
        from fashion_youyu_peers import ActorCast
        packet = ActorCast(packet, entry, visual=visual)
    return [packet]
