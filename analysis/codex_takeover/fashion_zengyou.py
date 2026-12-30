"""曾游的原场地、主副位与合演状态。"""
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path

from native_buff_protocol import build_buff_remove

ROOT = 20201577
SIT = 20201578
JOIN = 20201579
LEAVE = 20201580
GUEST_LEAVE = 20201581
DUET = 20201582
NPC = 20186121
ROOM = 313
BIRTH = 401913
SOLO = 401914
LEAD = 401942
EXIT_MARKER = 401947
INVITE_BLOCK_MARKER = 401948
GUEST_POSES = range(401918, 401927)
SOURCE = Path(__file__).resolve().parent / 'static/mall/fashion_resources/fashion_zengyou_original.json'


@lru_cache(maxsize=1)
def source():
    raw = SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != '08d7f9fbdc3ddf3664828c9d854e94a70ca28e32bf03ba163f60d570c66f9e43':
        raise ValueError('Original Zengyou room and actions changed')
    return json.loads(raw)


def create_marker(entry, state, serial, packets, row, scope):
    from native_entry_skills import args
    from native_fashion_summons import add_owned_buff

    context = dict(scope=scope, literal_book_root=ROOT)
    operation, = (op for frame in row['functions']['LogicFunc']['frames']
                   if entry.condition(frame['conditions'], state, context)
                   for op in frame['operations'] if op['operation_name'] == 'CreatMultiInteract')
    room, buff, duration, *_ = args(operation)
    if int(room) != ROOM or int(duration) != source()['room']['lease_ms']:
        raise ValueError('Original Zengyou creation changed')
    buff = int(buff)
    serial = add_owned_buff(entry, state, serial, packets, ROOT, buff, int(duration), anchor=ROOT)
    state['version'] += 1
    return entry, buff, serial


def waiting_seat(group, actor):
    from fashion_multi_performance import bound_live

    if group['room'].master != actor or group['room'].owner_slot != 1:
        return None
    entry = group['stage']['entry']
    scope = group['scope']
    performance = group['performance']
    lead, = (binding for binding in performance['owner_buffs'] if binding[0] == LEAD)
    if (entry.scope == scope and bound_live(entry, entry.state, performance['pose'], entry.clock())
            and bound_live(entry, entry.state, lead, entry.clock())):
        return scope, 1, lead
    return None


def guest_pose(worker, state, context, group, now, packets):
    from native_entry_skills import args
    from native_fashion_summons import add_owned_buff

    owner = group['stage']['entry']
    waiting = waiting_seat(group, owner.actor)
    if waiting is None:
        raise ValueError('曾游主位已离席')
    row = source()['rows'][str(DUET)]
    duet_context = dict(context, target=owner.actor, owned_duet_target=dict(gender=owner.profile['_role_gender']))
    worker.check(row, state, duet_context)
    frame, = (frame for frame in row['functions']['LogicFunc']['frames']
              if worker.condition(frame['conditions'], state, duet_context))
    guest_buff, host_buff = (args(op) for op in frame['operations'])
    guest_pose, host_pose = int(guest_buff[2]), int(host_buff[2])
    ends = min(group['until'], now + int(guest_buff[3]) / 1000)
    milliseconds = math.ceil((ends - now) * 1000)
    worker.serial = add_owned_buff(worker, state, worker.serial, packets, DUET, guest_pose, milliseconds, anchor=ROOT)
    guest_binding = (guest_pose, worker.serial)
    # 原副位离席要求401947。按本次入座绑定，离席或房间结束时同步清除。
    worker.serial = add_owned_buff(worker, state, worker.serial, packets, DUET, EXIT_MARKER, milliseconds, anchor=ROOT)
    owned = state['buffs'][str(worker.actor)]
    owned[str(guest_pose)]['until'] = owned[str(EXIT_MARKER)]['until'] = ends
    return dict(owner=waiting, guest_scope=context['scope'], guest_pose=guest_binding,
                host_pose=host_pose, ends=ends)


def advance(group, entry, state, performance, now, packets):
    from fashion_multi_performance import bound_live

    room = group['room']
    pair = group.get('zengyou_pair')
    if entry.actor != room.master:
        return (pair is performance['zengyou_pair'] and room.occupants()[2] == entry.actor
                and now < pair['ends'] and waiting_seat(group, room.master) == pair['owner'])
    active = (pair is not None and now < pair['ends'] and room.occupants()[2] == pair['guest_scope'][0]
              and pair['guest_entry'].scope == pair['guest_scope']
              and bound_live(pair['guest_entry'], pair['guest_entry'].state, pair['guest_pose'], now)
              and waiting_seat(group, room.master) == pair['owner'])
    if active and performance.get('applied_pair') is pair:
        return bound_live(entry, state, performance['pair_pose'], now)
    if (binding := performance.pop('pair_pose', None)) is not None:
        bid, serial = binding
        owned = state['buffs'][str(entry.actor)]
        old = owned.get(str(bid))
        if old is not None and old['serial'] == serial:
            del owned[str(bid)]
            packets.append(build_buff_remove(entry.actor, bid, serial))
        performance['owner_buffs'] = tuple(effect for effect in performance['owner_buffs'] if effect != binding)
        performance.pop('applied_pair')
    if active:
        bid = pair['host_pose']
        serial = entry.serial
        entry.add_buff(state, entry.actor, bid, math.ceil((pair['ends'] - now) * 1000), packets,
                       source=pair['guest_scope'][0], at=now, literal_book=True)
        if entry.serial == serial:
            del group['zengyou_pair']
            return True
        effect = state['buffs'][str(entry.actor)][str(bid)]
        effect.update(literal_book_source=DUET, literal_book_anchor=ROOT, until=pair['ends'])
        binding = (bid, effect['serial'])
        performance.update(pair_pose=binding, applied_pair=pair)
        performance['owner_buffs'] += (binding,)
    elif pair is not None:
        del group['zengyou_pair']
    return True
