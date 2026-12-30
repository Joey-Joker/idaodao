"""射月炮台的腾空、滑翔、下落与落地。"""
import copy
import math
from dataclasses import dataclass
from random import Random

import fashion_sheyue as cannon
from common_motion_protocol import append_events, build_ascend_event, build_descend_event
from native_air_fact import project as project_air
from native_buff_protocol import build_buff_remove
from native_entry_motion import MAX_DRIFT, QUERY_SECONDS
from native_facing_fact import project as project_facing
from skill_behavior_protocol import with_behavior
from skill_movement_protocol import MovePoint, build_move_event
from skill_protocol import build_cast_visual_probe, decode_cast_request

GLIDE = 20162660
DESCENT = 20162650
DIVE = 20162665
LAND = 20162670
ACTIONS = (GLIDE, DESCENT, DIVE, LAND)
LAUNCH_LOCK = 400202
AIR_CHOICE = 400203
DESCENT_POSE = 400111
LANDING_LOCK = 1002
STRIKES = {f'ST_TYPE_{strike}': strike for strike in range(1, 5)}


@dataclass
class Launch:
    sample: dict
    heading: float
    points: list
    height: int
    ticket: str
    deadline: float


@dataclass
class Landing:
    callback: int
    cancellation: int


@dataclass
class Flight:
    scope: tuple
    entry: object
    sender: object
    stage: int
    due: float
    until: float
    buffs: dict
    flow: int = 0
    landing_request: int | None = None
    landing: Landing | None = None
    passenger: bool = False


@dataclass
class PassengerLaunch:
    scope: tuple
    entry: object
    sender: object
    cancellation: int
    query: Launch
    root: int
    due: float


def row(skill):
    return cannon.source()['wash_flight'][str(skill)]['row']


def _operation(skill_row, name):
    from native_entry_skills import args

    return next(args(op) for frame in skill_row['functions']['LogicFunc']['frames']
                for op in frame['operations'] if op['operation_name'] == name)


def prepare(manager, scope, sample, root, callback):
    facing = project_facing(dict(scope=scope), sample).get('original_native_facing_radians')
    if facing is None:
        return None
    turn_subject, rotation, pitch, mode = _operation(callback, 'ChangeDirection')
    if (turn_subject, pitch, mode) != ('EventTarget', '0', '0'):
        raise ValueError('原洗炮转向参数已改变')
    # 以回调前角色的实测朝向和原180度反冲构造离线路径。
    return _prepare_path(manager, scope, sample, root, facing + math.radians(float(rotation)))


def _prepare_path(manager, scope, sample, root, heading):
    rise, _ = row(root)['subSkills']['values']
    distance, height, fixed, _ = _operation(row(rise), 'Soar')
    if fixed != '1':
        raise ValueError('原炮台腾空距离模式已改变')
    x, y, _ = sample['physical_position']
    layer = sample['position'][3]
    interval = 4
    points = [dict(key=f'sheyue-launch:{i}', x=round(x+math.cos(heading)*int(distance)*i/interval),
                   y=round(y+math.sin(heading)*int(distance)*i/interval), layer=layer)
              for i in range(interval+1)]
    ticket = manager.terrain.request(scope[2], scope[0], scope[1], points, sample['position'][2])
    return Launch(sample, heading, points, int(height), ticket, manager.clock()+QUERY_SECONDS) if ticket else None


def launch(manager, group, pending):
    own, scope = group['cannon'], group['scope']
    query, root, pose, cancellation = pending
    entry, store = own['entry'], own['store']
    now = manager.clock()
    if (manager.c.active[0].entry_skills is not entry or entry.scope != scope
            or entry.cancellation_serial != cancellation or manager.sheyue_flight is not None
            or manager.terrain.sender is not own['sender']
            or store.state.travel['pending'] is not None or now >= query.deadline):
        return []
    supplied = entry.state['buffs'].get(str(entry.actor), {}).get(str(pose[0]))
    if supplied is None or supplied['serial'] != pose[1] or now >= supplied['until']:
        return []
    return _launch_path(manager, scope, entry, query, root)


def eject_passenger(manager, scope, entry, sample, spell, heading):
    source, target, next_skill, delay, _ = _operation(row(spell), 'CastSkill')
    if source != 'EventSource' or target != 'EventSource':
        raise ValueError('原乘客弹射施放者已改变')
    root = int(next_skill)
    query = _prepare_path(manager, scope, sample, root, heading)
    if query is None:
        return None
    visual = build_cast_visual_probe(spell, entry.actor, 0, routine=0x101)
    state, serial, packets = _stage(entry, scope, ((spell, 'LogicFunc'),))
    entry.cancel('other_accepted_cast')
    entry.state, entry.serial = state, serial
    manager.sheyue_guest_launch = PassengerLaunch(scope, entry, manager.terrain.sender,
        entry.cancellation_serial, query, root, manager.clock()+int(delay)/1000)
    return visual, packets


def poll_passenger_launch(manager, scope):
    pending = manager.sheyue_guest_launch
    if pending is None:
        return []
    entry = pending.entry
    now = manager.clock()
    if (scope != pending.scope or entry.scope != scope or manager.c.active[0].entry_skills is not entry
            or pending.sender is not manager.terrain.sender or entry.cancellation_serial != pending.cancellation
            or now >= pending.query.deadline or manager.sheyue_flight is not None):
        manager.sheyue_guest_launch = None
        return []
    store = manager.c.active[2].store
    if store.state.powers[0][0] <= 0 or store.state.travel['pending'] is not None:
        manager.sheyue_guest_launch = None
        return []
    if now < pending.due:
        return []
    try:
        packets = _launch_path(manager, scope, entry, pending.query, pending.root, passenger=True)
    except ValueError as error:
        manager.emit('fashion_sheyue_launch_unavailable', actor=entry.actor, reason=str(error))
        packets = []
    if packets is None:
        return []
    manager.sheyue_guest_launch = None
    return packets


def _launch_path(manager, scope, entry, query, root, *, passenger=False):
    from native_dungeon_tangxuanling_motion import constrain as constrain_stake
    from native_dungeon_jiuchi_motion import constrain as constrain_jiuchi

    answer = manager.terrain.take(query.ticket)
    if answer is None:
        return None
    sample = manager.terrain.player_sample(scope[2], scope[0], scope[1])
    if (sample is None or sample['z_factor'] != query.sample['z_factor']
            or sample['position'][3] != query.sample['position'][3]
            or math.dist(sample['physical_position'], query.sample['physical_position']) > MAX_DRIFT
            or answer.get('scene') != scope[2] or not all(p['ok'] for p in answer['points'])):
        return []

    rise, glide = row(root)['subSkills']['values']
    factor = sample['z_factor']
    physical = [tuple(sample['physical_position'])+(sample['position'][3],)]
    wire = [tuple(sample['position'])]
    heights = {p['key']: p for p in answer['points']}
    if any(heights[p['key']]['z_factor'] != factor
           or sample['physical_position'][2]+query.height*i/(len(query.points)-1) < heights[p['key']]['physical_z']
           for i, p in enumerate(query.points)):
        return []
    for i, p in enumerate(query.points[1:], 1):
        z = sample['physical_position'][2] + query.height*i/(len(query.points)-1)
        physical.append((p['x'], p['y'], z, p['layer']))
        wire.append((p['x'], p['y'], round(z/factor), p['layer']))
    dungeon = manager.c.dungeon
    physical, wire = constrain_stake(dungeon, physical, wire)
    _, wire = constrain_jiuchi(dungeon, physical, wire)
    if len(wire) < 2:
        return []
    visual = build_cast_visual_probe(rise, entry.actor, 0, routine=0x101)
    visual = append_events(visual, (build_ascend_event(), build_move_event(
        [MovePoint(*(round(v) for v in point)) for point in wire], query.heading)))
    phases = ((root, 'PreCastFunc'), (rise, 'LogicFunc')) if passenger else ((rise, 'LogicFunc'),)
    state, serial, packets = _stage(entry, scope, phases)
    now = manager.clock()
    flight = Flight(scope, entry, manager.terrain.sender, glide, now+row(rise)['cast_group_ms']/1000,
                    now+(row(rise)['cast_group_ms']+row(glide)['cast_group_ms'])/1000, {}, passenger=passenger)
    _install(flight, state, serial, rise)
    if passenger:
        _install(flight, state, serial, root)
        packets.insert(0, build_cast_visual_probe(root, entry.actor, 0, routine=0x101))
    manager.sheyue_flight = flight
    return [*packets, visual]


def _stage(entry, scope, phases, *, air=False):
    state = entry.fresh_state(scope)
    worker = copy.copy(entry)
    worker.state = state
    packets = []
    context = dict(scope=scope, literal_book_root=cannon.ROOT, original_native_is_air=air)
    for skill, phase in phases:
        worker.operations(row(skill), phase, state, context, packets)
    return state, worker.serial, packets


def _install(flight, state, serial, *skills):
    entry = flight.entry
    entry.state, entry.serial = state, serial
    for buff in state['buffs'][str(entry.actor)].values():
        if buff.get('literal_book_source') in skills:
            flight.buffs[buff['id']] = buff['serial']
            if flight.passenger and buff['id'] == LAUNCH_LOCK:
                buff['sheyue_passenger_flight'] = True


def clear(manager):
    flight = manager.sheyue_flight
    manager.sheyue_flight = None
    manager.sheyue_guest_launch = None
    if flight is None or flight.entry.scope != flight.scope:
        return []
    return _release(flight, flight.entry.state)


def _release(flight, state):
    entry = flight.entry
    active = state['buffs'].get(str(entry.actor), {})
    packets = []
    for bid, serial in flight.buffs.items():
        buff = active.get(str(bid))
        if buff is not None and buff['serial'] == serial:
            del active[str(bid)]
            packets.append(build_buff_remove(entry.actor, bid, serial))
    return packets


def _air(manager, scope):
    sample = manager.terrain.player_sample(scope[2], scope[0], scope[1])
    return project_air(dict(scope=scope), sample).get('original_native_is_air')


def has_active_air_phase(manager, entry, scope, state):
    flight = manager.sheyue_flight
    now = manager.clock()
    if (flight is None or flight.entry is not entry or flight.scope != scope
            or flight.sender is not manager.terrain.sender or now >= flight.until):
        return False
    active = state['buffs'].get(str(entry.actor), {})
    for buff in (DESCENT_POSE, AIR_CHOICE, LAUNCH_LOCK):
        row = active.get(str(buff))
        if row is not None and row['serial'] == flight.buffs.get(buff) and now < row['until']:
            return True
    return False


def _slide(skill, actor, flow):
    from native_entry_skills import args

    slide, = (args(op) for frame in row(skill)['functions']['LogicFunc']['frames']
              for op in frame['operations'] if op['operation_name'] == 'Slide')
    velocity, gravity, factor, limit, _, _ = slide
    return append_events(build_cast_visual_probe(skill, actor, flow, routine=0x101), [
        build_descend_event(gravity=int(gravity), speed_factor=float(factor), velocity=int(velocity),
                            velocity_max=int(limit), start_time=0)])


def _cooldown_active(manager, actor, game_row, now):
    return any(now < manager.cooldowns.get((actor, key), 0)
               for key in (game_row['group_at8'], *(key for key, _ in game_row['gcd'])))


def _land(manager, flight, store, flow, now):
    from literal_skill_books import before_cast
    from native_entry_skills import args

    entry = flight.entry
    game_row = row(LAND)
    worker = copy.copy(entry)
    state = worker.state = entry.fresh_state(flight.scope)
    context = dict(scope=flight.scope, literal_book_root=cannon.ROOT)
    entry.check(game_row, state, context)
    before_cast(entry, game_row, state, context)
    if _cooldown_active(manager, entry.actor, game_row, now):
        raise ValueError('落地动作尚在冷却')

    gen, *branches, cleanup = game_row['functions']['PreCastFunc']['frames']
    maximum, = map(int, args(gen['conditions'][0]))
    rng = Random(0)
    rng.setstate(entry.cosmetic_rng.getstate())
    draw = rng.randint(0, maximum)
    frame, = (branch for branch in branches
              if int(args(branch['conditions'][0])[0]) <= draw <= int(args(branch['conditions'][0])[1]))
    behavior, strike = next(args(op) for op in frame['operations'] if op['operation_name'] == 'ChangeSkillBehavior')
    selected = dict(game_row, functions=dict(game_row['functions'],
        PreCastFunc=dict(frames=[dict(frame, conditions=[]), cleanup])))
    packets = []
    worker.operations(selected, 'PreCastFunc', state, context, packets)
    packets.extend(_release(flight, state))
    visual = with_behavior(build_cast_visual_probe(LAND, entry.actor, flow, routine=0x101),
                           int(behavior), strike_type=STRIKES[strike])
    delayed = context.get('literal_logic_casts', ())
    if delayed:
        (callback, delay), = delayed
        pose = state['buffs'][str(entry.actor)][str(LANDING_LOCK)]

    store._commit(copy.deepcopy(store.state))
    entry.cancel('other_accepted_cast')
    entry.state, entry.serial = state, worker.serial
    entry.cosmetic_rng.setstate(rng.getstate())
    if delayed:
        flight.buffs = {LANDING_LOCK: pose['serial']}
        flight.landing = Landing(callback, entry.cancellation_serial)
        flight.stage, flight.flow, flight.landing_request = None, flow, None
        flight.due, flight.until = now + delay/1000, pose['until']
    else:
        manager.sheyue_flight = None
    if manager.c.fashion_youyu is not None:
        from fashion_youyu_peers import ActorCast
        visual = ActorCast(visual, entry)
    return [*packets, visual, *cannon.start_cooldowns(manager, entry.actor, game_row, now)]


def poll(manager, scope):
    flight = manager.sheyue_flight
    if flight is None:
        return []
    now = manager.clock()
    entry = flight.entry
    if (scope != flight.scope or entry is not manager.c.active[0].entry_skills or entry.scope != scope
            or flight.sender is not manager.terrain.sender or now >= flight.until
            or not flight.passenger and cannon.ROOT not in manager.c.profile.get('_literal_book_skills', ())):
        return clear(manager)
    store = manager.c.active[2].store
    if store.state.powers[0][0] <= 0 or store.state.travel['pending'] is not None:
        return clear(manager)
    descent = DESCENT_POSE in flight.buffs
    if now < flight.due and flight.landing_request is None:
        return []
    try:
        air = _air(manager, scope)
    except ValueError as error:
        manager.emit('fashion_sheyue_air_unavailable', actor=entry.actor, reason=str(error))
        return clear(manager)
    active = entry.state['buffs'].get(str(entry.actor), {})
    if flight.landing is not None:
        pose = active.get(str(LANDING_LOCK))
        if (pose is None or pose['serial'] != flight.buffs[LANDING_LOCK] or air is True
                or entry.cancellation_serial != flight.landing.cancellation):
            return clear(manager)
        if air is None:
            return []
        callback = flight.landing.callback
        state, serial, packets = _stage(entry, scope, ((callback, 'LogicFunc'),))
        entry.state, entry.serial = state, serial
        manager.sheyue_flight = None
        return [*packets, build_cast_visual_probe(callback, entry.actor, flight.flow, routine=0x101)]
    if descent:
        gate = active.get(str(DESCENT_POSE))
        if gate is None or gate['serial'] != flight.buffs[DESCENT_POSE]:
            return clear(manager)
        if air is False:
            flight.stage = None
            flow = flight.landing_request
            if flow is None:
                return []
            flight.landing_request = None
            try:
                return _land(manager, flight, store, flow, now)
            except (OSError, ValueError) as error:
                return manager._reject(LAND, flow, error)
    if flight.stage is None:
        return clear(manager) if air is False else []
    if not descent:
        gate = active.get(str(LAUNCH_LOCK))
        if gate is None or gate['serial'] != flight.buffs[LAUNCH_LOCK]:
            return clear(manager)
    if air is not True or now < flight.due:
        return []
    stage = flight.stage
    visual = _slide(stage, entry.actor, flight.flow)
    if descent:
        flight.stage = None
        return [visual]
    state, serial, packets = _stage(entry, scope, ((stage, 'LogicFunc'),), air=True)
    if flight.passenger:
        # 两条原来客滑落分支没有刷新起飞锁。在进入滑落时结清本次起飞实例。
        lock = state['buffs'][str(entry.actor)].get(str(LAUNCH_LOCK))
        if lock is not None and lock['serial'] == flight.buffs[LAUNCH_LOCK]:
            del state['buffs'][str(entry.actor)][str(LAUNCH_LOCK)]
            packets.append(build_buff_remove(entry.actor, LAUNCH_LOCK, lock['serial']))
    _install(flight, state, serial, stage)
    flight.until = state['buffs'][str(entry.actor)][str(AIR_CHOICE)]['until']
    flight.stage = None
    return [*packets, visual]


def action(manager, packet, scope, flow):
    from literal_skill_books import before_cast

    flight = manager.sheyue_flight
    now = manager.clock()
    if (flight is None or flight.scope != scope or now >= flight.until
            or flight.sender is not manager.terrain.sender):
        raise ValueError('当前没有可用的射月空中动作')
    entry, store = manager.c.active[0].entry_skills, manager.c.active[2].store
    if (entry is not flight.entry or entry.scope != scope or store.state.travel['pending'] is not None
            or store.state.powers[0][0] <= 0
            or not flight.passenger and cannon.ROOT not in manager.c.profile.get('_literal_book_skills', ())):
        raise ValueError('当前角色无法使用射月空中动作')
    request = decode_cast_request(packet)
    spell = request['spell_id']
    target_type = request['target_type']
    # 原自身动作由目标联合决定。光标当前选中对象独立于自身动作。
    if (target_type not in (0, 1, 3, 5, 6)
            or target_type in (1, 5) and int(request['target_raw'], 16) != entry.actor):
        raise ValueError('射月空中动作只能用于自己')
    air = _air(manager, scope)
    if spell == LAND:
        pose = entry.state['buffs'].get(str(entry.actor), {}).get(str(DESCENT_POSE))
        if (pose is None or pose['serial'] != flight.buffs.get(DESCENT_POSE)
                or flight.landing_request is not None):
            raise ValueError('当前没有可结算的射月落地动作')
        if air is False:
            return _land(manager, flight, store, flow, now)
        flight.landing_request = flow
        return []

    if flight.stage is not None or air is not True:
        raise ValueError('当前角色无法使用射月空中动作')
    game_row = row(spell)
    before = entry.fresh_state(scope)
    active = before['buffs'].get(str(entry.actor), {}).get(str(AIR_CHOICE))
    if active is None or active['serial'] != flight.buffs.get(AIR_CHOICE):
        raise ValueError('射月滑翔状态已结束')
    if _cooldown_active(manager, entry.actor, game_row, now):
        raise ValueError('滑翔动作尚在冷却')
    entry.check(game_row, before, dict(scope=scope))
    before_cast(entry, game_row, before, dict(scope=scope))
    if spell == GLIDE:
        visual = _slide(spell, entry.actor, flow)
        store._commit(copy.deepcopy(store.state))
        return [visual, *cannon.start_cooldowns(manager, entry.actor, game_row, now)]

    body, continuation = game_row['subSkills']['values']
    entry.check(row(body), before, dict(scope=scope))
    state, serial, packets = _stage(entry, scope, ((spell, 'PreCastFunc'), (body, 'LogicFunc')), air=True)
    pose_until = state['buffs'][str(entry.actor)]['400256']['until']
    store._commit(copy.deepcopy(store.state))
    entry.cancel('other_accepted_cast')
    _install(flight, state, serial, spell, body)
    flight.stage, flight.flow, flight.until = continuation, flow, pose_until
    flight.due = now + row(body)['cast_group_ms']/1000
    return [build_cast_visual_probe(spell, entry.actor, flow, routine=0x101), *packets,
            build_cast_visual_probe(body, entry.actor, flow, routine=0x101)]
