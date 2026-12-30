"""射月的客户端开炮分支与洗炮回调。"""
import copy
import math
from dataclasses import dataclass

import fashion_sheyue as cannon
import fashion_sheyue_flight as flight
from native_buff_protocol import build_buff_remove
from skill_protocol import build_cast_visual_probe

RETURN = 20162669
RETURN_ROOT = 20162662
WASH_POSE = 400256
BUSY = 400107


@dataclass
class Wash:
    due: float
    busy: int
    pose: int
    fire_after: int
    reacted: bool = False
    flight_query: flight.Launch | None = None


def _buff(buffs, bid, serial, now):
    row = buffs.get(str(bid))
    return row is not None and row['serial'] == serial and now < row['until']


def action(manager, packet, scope, flow, spell):
    from literal_skill_books import before_cast
    from native_entry_skills import args
    from native_fashion_summons import prepare_cast_state

    rows = cannon.source()['firing_actions']
    row = rows[str(spell)]['row']
    firing = spell in cannon.FIRE
    group, entry, store, sample, before, context, direction = cannon.owned_cast(
        manager, packet, scope, row, use_occupied_target=firing)
    own, target = group['cannon'], context['target']
    now = manager.clock()
    if firing:
        operator = own.get('operation')
        if (operator is None or now >= own['buffs'][str(cannon.COUNTDOWN)]['until']
                or not _buff(before['buffs'].get(str(entry.actor), {}), cannon.OPERATOR, operator[0], now)
                or not all(_buff(own['buffs'], bid, serial, now) for bid, serial in operator[1])):
            raise ValueError('请先操作本次炮台')
    else:
        # 第一帧IsSummon由当前技能、选中目标和本次已提交召炮证明。
        occupancy, = row['functions']['PreCastFunc']['frames'][1:]
        if 'wash' in own or entry.condition(occupancy['conditions'], before, context):
            raise ValueError('炮位有角色或正在洗炮')

    before_cast(entry, row, before, context)
    state, serial, packets = prepare_cast_state(entry, row, scope, sample, store, anchor=cannon.ROOT)
    wash = None
    if not firing:
        state['buffs'][str(target)] = copy.deepcopy(own['buffs'])
        worker = copy.copy(entry)
        worker.state, worker.serial = state, serial
        followups, _ = worker.operations(row, 'LogicFunc', state, context, packets)
        if followups != [RETURN]:
            raise ValueError('原洗炮回调发生变化')
        callback, = (op for frame in row['functions']['LogicFunc']['frames'] for op in frame['operations']
                     if op['operation_name'] == 'CastSkill')
        reaction = rows[str(RETURN)]['row']['functions']['LogicFunc']['frames'][0]['operations']
        delay, = {int(args(op)[3]) for op in reaction if op['operation_name'] == 'CastSkill'}
        buff_rows = state['buffs'].pop(str(target))
        owned = state['buffs'][str(entry.actor)]
        pose = owned[str(WASH_POSE)]
        wash = Wash(now+int(args(callback)[3])/1000, buff_rows[str(BUSY)]['serial'], pose['serial'], delay)
        if wash.due + delay/1000 >= group['until']:
            raise ValueError('炮台剩余时间不足')
        bindings = [(entry, WASH_POSE, wash.pose)]
        effects = cannon.source()['wash_behavior']['effects_by_gender'][str(entry.profile['_role_gender'])]
        for bid, duration in effects:
            previous = worker.serial
            worker.add_buff(state, entry.actor, bid, duration, packets, literal_book=True)
            if worker.serial == previous:
                raise ValueError('当前状态无法完成洗炮动作')
            effect = owned[str(bid)]
            effect.update(literal_book_source=spell, literal_book_anchor=cannon.ROOT)
            bindings.append((entry, bid, effect['serial']))
        serial = worker.serial

    visual = build_cast_visual_probe(spell, entry.actor, flow, routine=0x101,
                                     caster_direction=direction, target=target)
    store._commit(copy.deepcopy(store.state))
    entry.cancel('other_accepted_cast')
    entry.scope, entry.state, entry.serial = scope, state, serial
    if wash is not None:
        own['wash'], own['buffs'] = wash, buff_rows
        group['owned_buffs'] += tuple(bindings)
    else:
        # 洗炮的原链路也调用同一个炮口声效和动作资源。
        barrel = build_cast_visual_probe(cannon.BARREL, target, 0, routine=0x101)
        passenger = own.get('passenger')
        if passenger is not None:
            passenger.actions += (visual, barrel)
            if passenger.shot is None:
                ejection = cannon.source()['passenger_flight_policy']['fire_to_ejection'][str(spell)]
                passenger.shot = (ejection, direction, now+flight.QUERY_SECONDS)
        if group.get('public_cannon'):
            barrel = cannon.BarrelCue(barrel, group, passenger=passenger.entry.actor if passenger is not None else None)
        packets.append(barrel)
    return [visual, *packets, *cannon.start_cooldowns(manager, entry.actor, row, now)]


def poll(group, now):
    own = group['cannon']
    manager, entry, scope = own['manager'], own['entry'], group['scope']
    if 'launch' in own:
        try:
            launched = flight.launch(manager, group, own['launch'])
        except ValueError as error:
            manager.emit('fashion_sheyue_launch_unavailable', actor=entry.actor, reason=str(error))
            launched = []
        if launched is not None:
            del own['launch']
            return launched
        return []
    wash = own.get('wash')
    if wash is None or now < wash.due:
        return []

    target, = group['actors']
    owned = entry.state['buffs'].get(str(entry.actor), {}) if entry.scope == scope else {}
    if (not _buff(owned, WASH_POSE, wash.pose, now)
            or manager.terrain.sender is not own['sender']
            or own['store'].state.travel['pending'] is not None):
        del own['wash']
        return _remove_busy(own, wash, target)

    packets = []
    rows = cannon.source()['firing_actions']
    if not wash.reacted:
        marker = own['buffs'].get(str(BUSY))
        if marker is None or marker['serial'] != wash.busy:
            del own['wash']
            return []
        packets.extend(_remove_busy(own, wash, target))
        sample = manager.terrain.player_sample(scope[2], scope[0], scope[1])
        maximum = rows[str(RETURN)]['row']['selection']['distanceMax']
        if (sample is None or sample['position'][3] != own['layer']
                or math.dist(sample['physical_position'], own['position']) > maximum):
            del own['wash']
            return packets
        packets.append(build_cast_visual_probe(RETURN, target, 0, routine=0x101, target=entry.actor))
        if manager.sheyue_flight is None:
            try:
                wash.flight_query = flight.prepare(manager, scope, sample, RETURN_ROOT, rows[str(RETURN)]['row'])
            except ValueError as error:
                manager.emit('fashion_sheyue_launch_unavailable', actor=entry.actor, reason=str(error))
        wash.reacted = True
    if now < wash.due+wash.fire_after/1000:
        return packets

    state = entry.fresh_state(scope)
    worker = copy.copy(entry)
    worker.state = state
    context = dict(scope=scope, literal_book_root=cannon.ROOT, target=entry.actor)
    worker.operations(rows[str(RETURN_ROOT)]['row'], 'PreCastFunc', state, context, packets)
    entry.state, entry.serial = state, worker.serial
    new_pose = state['buffs'][str(entry.actor)][str(WASH_POSE)]
    group['owned_buffs'] += ((entry, WASH_POSE, new_pose['serial']),)
    if wash.flight_query is not None:
        own['launch'] = (wash.flight_query, RETURN_ROOT, (WASH_POSE, new_pose['serial']), entry.cancellation_serial)
    del own['wash']
    barrel = build_cast_visual_probe(cannon.BARREL, target, 0, routine=0x101)
    if group.get('public_cannon'):
        barrel = cannon.BarrelCue(barrel, group)
    return [*packets, build_cast_visual_probe(RETURN_ROOT, entry.actor, 0, routine=0x101),
            barrel]


def _remove_busy(own, wash, target):
    marker = own['buffs'].get(str(BUSY))
    if marker is not None and marker['serial'] == wash.busy:
        del own['buffs'][str(BUSY)]
        return [build_buff_remove(target, BUSY, wash.busy)]
    return []
