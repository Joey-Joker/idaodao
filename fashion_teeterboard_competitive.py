"""争竹的竞技回调与双方临时状态。"""
from copy import copy, deepcopy
import math
from random import Random

from skill_behavior_protocol import with_behavior
from skill_protocol import build_cast_visual_probe

START = 20182640
INVITE_PANDA = 20182628
PANDA_START = 20182645
PANDA_COUNTER = 20182632
PANDA_RESET = 20182641
PANDA_COUNTDOWN = 400463
PANDA_WORK = 400454
BOARD_WORK = 400455
PANDA_STANDBY = 400469
SUCCESS = 20182625
FAILURE = 20182629
RESULTS = (SUCCESS, FAILURE)
LOSE = 20182657
PANDA_REACT = 20182658
TURN = 400456
STACK = 400458
BOARD_TILTS = (400461, 400462, 400464, 400465, 400466, 400467, 400481, 400482)


def seated(registry, performance, now):
    scope = performance['scope']
    entry = performance['entry']
    state = entry.state
    if entry.scope != scope or state is None or (registry is not None and not registry.interaction_invites.live_scope(scope)):
        return False
    buff, serial = performance['pose']
    effect = state['buffs'].get(str(scope[0]), {}).get(str(buff))
    return effect is not None and effect['serial'] == serial and effect['until'] > now


def ready(registry, performance, now):
    if not seated(registry, performance, now):
        return False
    actor, map_id, scene, _ = performance['scope']
    sample = performance['terrain'].player_sample(scene, actor, map_id)
    battle = sample.get('native_status', {}).get('battle', {}) if sample is not None else {}
    return battle.get('known') is True and battle['value'] is False


def advance(group, phase, entry, performance, now, packets):
    panda = phase.get('panda')
    if panda is not None:
        if 'turn' not in phase and now >= phase['start_at']:
            panda_move(group, phase, entry, performance, PANDA_START, now, packets)
        elif phase.get('turn') == panda and now >= phase['reply_at']:
            panda_move(group, phase, entry, performance, PANDA_COUNTER, now, packets)
        return
    starter = phase['starter']
    if 'turn' not in phase:
        if entry.actor == starter and now >= phase['start_at']:
            begin(group, phase, entry, performance, now, packets)
        return
    delivery = phase.get('delivery')
    if delivery is not None and delivery['target'] == entry.actor:
        registry = phase['registry']
        if (registry.interaction_invites.live_scope(group['duet_seats'][delivery['caster']]['scope'])
                and ready(registry, performance, now)):
            receive(phase, delivery['effects'], entry, performance, now, packets)


def begin(group, phase, entry, performer, now, packets):
    caster = entry.actor
    target, = (actor for actor in phase['actors'] if actor != caster)
    partner = group['duet_seats'][target]
    if not all(ready(phase['registry'], seat, now) for seat in (performer, partner)):
        return
    from fashion_multi_duet import COMPETITIVE_COUNTDOWN, WAIT
    from fashion_multi_performance import source
    from fashion_shangwan import ROOT

    state = deepcopy(entry.state)
    owned = state['buffs'][str(caster)]
    owned.pop(str(COMPETITIVE_COUNTDOWN), None)
    worker = copy(entry)
    worker.state = state
    authored = source()
    context = dict(scope=performer['scope'], battle=False, target=target, literal_book_root=ROOT)
    row = authored['rows'][str(START)]
    board, effects, _ = callback(group, worker, performer, row, context, 0, authored, packets)
    pose = WAIT[phase['root']]
    performer['pose'] = (pose, owned[str(pose)]['serial'])
    entry.state, entry.serial = state, worker.serial
    pass_turn(group, phase, performer, target, board, effects, row['id'])


def visual(worker, row, context, actor, target, direction, flow):
    from native_entry_skills import args
    from fashion_multi_performance import STRIKE_TYPES

    packet = build_cast_visual_probe(row['id'], actor, flow, routine=0x101, caster_direction=direction, target=target)
    override = None
    for frame in row['functions']['PreCastFunc']['frames']:
        if worker.condition(frame['conditions'], worker.state, context):
            for operation in frame['operations']:
                if operation['operation_name'] == 'ChangeSkillBehavior':
                    override = args(operation)
    if override is not None:
        behavior, strike = override
        packet = with_behavior(packet, int(behavior), strike_type=STRIKE_TYPES[strike])
    return packet


def callback(group, worker, performer, row, context, flow, authored, packets):
    state = worker.state
    host = group['room'].host
    target = context['target']
    caster = worker.actor
    caster_is_player = caster in group['duet_seats']
    target_is_player = target in group['duet_seats']
    peer = caster_is_player and target_is_player
    if peer:
        state['buffs'][str(target)] = {}
    elif not target_is_player:
        state['buffs'][str(target)] = {str(effect['id']): deepcopy(effect)
                                      for actor, effect in performer['prop_effects'] if actor == target}
    board = state['buffs'][str(host)] = deepcopy(group['stage']['birth_buffs'])
    for bid, effect in board.items():
        effect.update(group=authored['buffs'][bid]['group'], group_verified=True)
    for seat in group['duet_seats'].values():
        board.update(deepcopy(seat['host_effects']))

    context = dict(context, source_is_player=caster_is_player, target_is_player=target_is_player,
                   interaction_host=host, multi_interact_slots=group['room'].occupants(),
                   cosmetic_stack_caps={str(STACK): authored['buffs'][str(STACK)]['max_stack']})
    staged = []
    worker.check(row, state, context)
    packets.append(visual(worker, row, context, caster, target, performer['direction'], flow))
    worker.operations(row, 'LogicFunc', state, context, staged)
    host_effects = {bid: effect for bid, effect in state['buffs'].pop(str(host)).items()
                    if bid not in group['stage']['birth_buffs']}
    target_effects = tuple(state['buffs'].pop(str(target)).values()) if caster_is_player else ()
    # The target's connection attaches and publishes its own Buff instances.
    packets.extend(packet for packet in staged if not peer or int.from_bytes(packet[12:20], 'big') != target)
    return host_effects, target_effects, context.get('literal_logic_casts', ())


def track_effects(performer, host_effects, row_id):
    entry = performer['entry']
    caster = entry.actor
    owned = entry.state['buffs'][str(caster)]
    performer['owner_buffs'] = tuple((effect['id'], effect['serial']) for effect in owned.values()
                                    if effect.get('literal_book_source') == row_id
                                    or (effect['id'], effect['serial']) in performer['owner_buffs'])
    performer['host_effects'] = host_effects
    performer['host_buffs'] = tuple((effect['id'], effect['serial']) for effect in host_effects.values())


def pass_turn(group, phase, performer, target, host_effects, effects, row_id, *, reply_at=None):
    track_effects(performer, host_effects, row_id)
    if phase.get('panda') == target:
        performer['prop_effects'] = tuple((target, effect) for effect in effects)
        phase.update(turn=target, reply_at=reply_at)
        return
    partner = group['duet_seats'][target]
    partner['host_effects'], partner['host_buffs'] = {}, ()
    phase.update(turn=None, delivery=dict(caster=performer['entry'].actor, target=target, effects=effects))


def panda_move(group, phase, entry, performer, spell, now, packets):
    if not ready(phase['registry'], performer, now):
        return
    from fashion_multi_performance import source
    from fashion_shangwan import ROOT

    panda = phase['panda']
    state = deepcopy(entry.state)
    worker = copy(entry)
    worker.actor, worker.state = panda, state
    state['buffs'][str(panda)] = {str(effect['id']): deepcopy(effect)
                                for actor, effect in performer['prop_effects'] if actor == panda}
    if spell == PANDA_START:
        state['buffs'][str(entry.actor)].pop(str(PANDA_COUNTDOWN), None)
        for buff in (PANDA_WORK, PANDA_STANDBY):
            worker.add_buff(state, panda, buff, 0, packets, lifetime='cosmetic-scene', literal_book=True)

    authored = source()
    context = dict(scope=performer['scope'], battle=False, target=entry.actor, literal_book_root=ROOT)
    board, _, _ = callback(group, worker, performer, authored['rows'][str(spell)], context, 0, authored, packets)
    if spell == PANDA_START:
        host = group['room'].host
        state['buffs'][str(host)] = board
        worker.add_buff(state, host, BOARD_WORK, 0, packets, lifetime='cosmetic-scene', literal_book=True)
        state['buffs'].pop(str(host))
    effects = state['buffs'].pop(str(panda)).values()
    performer['prop_effects'] = tuple((panda, effect) for effect in effects)
    entry.state, entry.serial = state, worker.serial
    track_effects(performer, board, spell)
    phase['turn'] = entry.actor


def receive(phase, effects, entry, performance, now, packets):
    from fashion_multi_performance import source

    state = deepcopy(entry.state)
    worker = copy(entry)
    worker.state = state
    staged, bindings = [], []
    actor = entry.actor
    for effect in effects:
        until = effect['until']
        if until <= now:
            continue
        permanent = math.isinf(until)
        ms = 0 if permanent else max(1, round((until - now) * 1000))
        serial = worker.serial
        buff = effect['id']
        layers = effect['layers']
        if buff == STACK:
            current = state['buffs'][str(actor)].get(str(buff))
            if current is not None and current['until'] > now and (buff, current['serial']) in performance['owner_buffs']:
                maximum = source()['buffs'][str(buff)]['max_stack']
                layers = min(maximum, layers + current['layers'])
        worker.add_buff(state, actor, buff, ms, staged, source=effect['source'], layers=layers,
                        lifetime='cosmetic-scene' if permanent else None, at=now, literal_book=True)
        if worker.serial == serial:
            raise ValueError('竞技状态无法施加给当前角色')
        record = state['buffs'][str(actor)][str(buff)]
        record.update(literal_book_source=effect['literal_book_source'], literal_book_anchor=effect['literal_book_anchor'])
        bindings.append((buff, record['serial']))
    entry.state, entry.serial = state, worker.serial
    performance['owner_buffs'] += tuple(bindings)
    del phase['delivery']
    phase['turn'] = actor
    packets.extend(staged)


def result(group, worker, performer, row, context, flow, authored, now, packets):
    from native_entry_skills import args
    from native_common_skills import _event_predicate

    room = group['room']
    phase = group.get('duet')
    actor = worker.actor
    if phase is None or phase.get('ended') or phase.get('turn') != actor:
        raise ValueError('当前没有可提交的争竹回合')
    seat = room.slot_of(actor)
    panda = phase.get('panda')
    target = panda if panda is not None else room.occupants()[3 - seat]
    marker = worker.state['buffs'][str(actor)].get(str(TURN))
    if (not target or marker is None or marker['source'] != target or marker['until'] <= now
            or (TURN, marker['serial']) not in performer['owner_buffs']):
        raise ValueError('当前争竹回合已结束')
    if panda is None and not seated(phase['registry'], group['duet_seats'][target], now):
        raise ValueError('对手已离开争竹座位')

    frames = authored['buffs'][str(TURN)]['functions']['SkillOutFunc']['frames']
    maximum, = (int(args(cell)[0]) for frame in frames for cell in frame['conditions']
                if cell['operation_name'] == 'RandomResultGen')
    rng = Random(0)
    rng.setstate(worker.cosmetic_rng.getstate())
    draw = rng.randint(0, maximum)
    context = dict(context, target=target, target_is_player=panda is None)
    commands = []
    for frame in frames:
        casts = [int(args(op)[2]) for op in frame['operations'] if op['operation_name'] == 'CastSkill']
        if not casts:
            continue
        conditions = []
        for condition in frame['conditions']:
            if condition['operation_name'] == 'RandomResultInRange':
                low, high = map(int, args(condition))
                conditions.append(dict(operation_name='None', arguments=[]))
                if not low <= draw <= high:
                    conditions.append(dict(operation_name='Not', arguments=[]))
            else:
                conditions.append(condition)
        if _event_predicate(worker, conditions, row, worker.state, context):
            commands.extend(casts)

    packets.append(build_cast_visual_probe(row['id'], actor, flow, routine=0x101, caster_direction=performer['direction']))
    if commands in ([LOSE], [LOSE, PANDA_REACT]):
        lost = authored['rows'][str(LOSE)]
        worker.check(lost, worker.state, context)
        packets.append(visual(worker, lost, context, actor, None, performer['direction'], flow))
        if PANDA_REACT in commands:
            after = room.seat(actor, 0).occupants()
            reaction = authored['rows'][str(PANDA_REACT)]
            panda_context = dict(context, target=room.host, multi_interact_slots=after)
            packets.append(visual(worker, reaction, panda_context, after[3], room.host, performer['direction'], flow))
        return dict(rng=rng.getstate(), effects=None)
    child, = commands
    board, effects, casts = callback(group, worker, performer, authored['rows'][str(child)], context, flow, authored, packets)
    reply_at = None
    if panda is not None:
        delay, = (delay for sid, delay in casts if sid == PANDA_COUNTER)
        reply_at = now + delay / 1000
    return dict(rng=rng.getstate(), target=target, board=board, effects=effects, skill=child, reply_at=reply_at)
