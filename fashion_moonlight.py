"""月光宝盒的原动作和本次召唤持有的角色与镜头状态。"""
import copy
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path

from cooldown_protocol import CooldownRow, build_cooldown_instance
from fashion_skill_protocol import build_skill_change
from native_buff_protocol import build_buff_remove
from skill_protocol import build_cast_visual_probe, decode_cast_request

ROOT, RETURN, VIEW = 20201224, 20201225, 20201226
ACTIONS = (RETURN, VIEW)
NAME = '遁世'
POLICY = 'original moonlight actions bound to the current owned box'
NPC = 20186084
CAMERA, FILTER, CAMERA_MODE, ALT_CAMERA = 401303, 401304, 401305, 401306
LOCK = 1002
BIRTHS = (400707, CAMERA, 401307)
LEASE_MS = 180000
SOURCE = Path(__file__).resolve().parent / 'static/mall/fashion_resources/fashion_moonlight_original_actions.json'


@lru_cache(maxsize=1)
def source():
    raw = SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != '89e2b281dfcaf3116fa19c33c260af8982de3d683d7bf34e8edf1fad65f2c5a6':
        raise ValueError('Original moonlight action definitions changed')
    return json.loads(raw)


def definitions():
    return {int(bid): row for bid, row in source()['buffs'].items()}


@lru_cache(maxsize=1)
def material():
    from literal_skill_books import material as books

    row = books()['rows'][ROOT]
    graph = {key: row[key] for key in ('functions', 'selection', 'cdLength', 'behaviorID', 'costMP')}
    encoded = json.dumps(graph, sort_keys=True, separators=(',', ':')).encode()
    if hashlib.sha256(encoded).hexdigest() != 'd8b5c73ec1c1afedf1867ec5fce74434b4e4e1eda443f7b400158b3b542af503':
        raise ValueError('Original moonlight summon changed')
    template = dict(name='月光宝盒', level=90, hp=(1000, 1000), camp=14, nature=3,
                    buffs=BIRTHS, permanent_buffs=BIRTHS)
    return dict(root=row, name=NAME, parents=(NPC,), children=(), lease_ms=LEASE_MS,
                templates={NPC: template}, remove_birth_on_leave=True, policy=POLICY)


def open_scene(job, group, state, serial, packets):
    from native_fashion_summons import add_owned_buff

    entry, store = job['entry'], job['store']
    row = dict(job['data']['root'], literal_book_source=True)
    worker = copy.copy(entry)
    worker.state, worker.serial = state, serial
    worker.operations(row, 'LogicFunc', state, dict(scope=job['scope'], literal_book_root=ROOT), packets)
    worker.add_buff(state, entry.actor, FILTER, 0, packets, literal_book=True, lifetime='cosmetic-scene')
    owned = state['buffs'][str(entry.actor)]
    owned[str(FILTER)].update(literal_book_source=ROOT, literal_book_anchor=ROOT)
    lock_ms = source()['behaviors'][str(row['behaviorID'])]['bind_ms']
    serial = add_owned_buff(entry, state, worker.serial, packets, ROOT, LOCK, lock_ms, anchor=ROOT)
    tag = group['actors'][0]
    group['moonlight'] = dict(entry=entry, store=store, sender=job['sender'],
        granted=False, owned={bid: owned[str(bid)]['serial'] for bid in (FILTER, CAMERA_MODE, LOCK)},
        tag_buffs={str(bid): dict(id=bid, serial=index, source=tag, native=True, layers=1, until=math.inf)
                   for index, bid in enumerate(BIRTHS, 1)})
    return serial


def bound(stage, state):
    owned = state['buffs'].get(str(stage['entry'].actor), {})
    current = owned.get(str(FILTER))
    return current is not None and current['serial'] == stage['owned'][FILTER]


def current_owner(manager, group):
    stage = group['moonlight']
    active = manager.c.active
    return (active[0].entry_skills is stage['entry'] and active[2].store is stage['store']
            and manager.terrain.sender is stage['sender'] and stage['entry'].scope == group['scope'])


def poll(manager, group):
    stage = group['moonlight']
    if not current_owner(manager, group) or not bound(stage, stage['entry'].state):
        return manager.clear_group(ROOT)
    if not stage['granted'] and manager.clock() >= group['created_at'] + source()['dynamic_grant']['delay_ms'] / 1000:
        stage['granted'] = True
        return [build_skill_change(spell, forget=False, source_type=1) for spell in ACTIONS]
    return []


def cleanup(group, replacement_state):
    stage = group['moonlight']
    entry = stage['entry']
    packets = []
    if entry.scope == group['scope']:
        state = entry.state if replacement_state is None else replacement_state
        owned = state['buffs'].get(str(entry.actor), {})
        for bid, serial in stage['owned'].items():
            row = owned.get(str(bid))
            if row is not None and row['serial'] == serial:
                del owned[str(bid)]
                packets.append(build_buff_remove(entry.actor, bid, serial))
    if stage['granted']:
        packets.extend(build_skill_change(spell, forget=True, source_type=1) for spell in ACTIONS)
    return packets


def bind_event_tag(row):
    functions = row['functions']
    precast = functions['PreCastFunc']
    frames = []
    for frame in precast['frames']:
        operations = [dict(op, arguments=[dict(arg, value='EventTarget') if arg['value'] == 'EventTag' else arg
                                          for arg in op['arguments']]) for op in frame['operations']]
        frames.append(dict(frame, operations=operations))
    return dict(row, functions=dict(functions, PreCastFunc=dict(precast, frames=frames)))


def cooldowns(manager, actor):
    rows = []
    for spell in ACTIONS:
        left = math.ceil((manager.cooldowns.get((actor, spell), 0) - manager.clock()) * 1000)
        if left > 0:
            row = source()['rows'][str(spell)]
            total = int(row['cdLength'])
            rows.append(CooldownRow(1, row['group_at8'], min(left, total), total))
    return [build_cooldown_instance(rows)] if rows else []


def action(manager, packet, scope, spell, flow):
    from literal_skill_books import before_cast
    from native_fashion_summons import add_owned_buff, prepare_cast_state

    group = manager.groups.get(ROOT)
    now = manager.clock()
    if group is None or group['scope'] != scope or now >= group['until']:
        raise ValueError('月光宝盒已消失')
    stage = group['moonlight']
    c = manager.c
    entry, store = stage['entry'], stage['store']
    if (not current_owner(manager, group)
            or ROOT not in c.profile.get('_literal_book_skills', ()) or store.state.powers[0][0] <= 0
            or store.state.travel['pending'] is not None or not stage['granted']):
        raise ValueError('当前无法使用月光宝盒动作')
    if now < manager.cooldowns.get((entry.actor, spell), 0):
        raise ValueError('月光宝盒动作尚在冷却')
    req = decode_cast_request(packet)
    direction = req['caster_direction']
    explicit = int(req['target_raw'], 16) if req['target_type'] in (1, 5) else 0
    tag = group['actors'][0]
    targets = (0, entry.actor, tag) if spell == VIEW else (0, entry.actor)
    if not math.isfinite(direction) or explicit not in targets or req['target_type'] in (2, 4, 7):
        raise ValueError('月光宝盒动作目标无效')
    before = entry.fresh_state(scope)
    sample = manager.terrain.player_sample(scope[2], scope[0], scope[1])
    if sample is None or not bound(stage, before):
        raise ValueError('月光宝盒状态已消失')
    row = source()['rows'][str(spell)]
    context = dict(scope=scope, powers=store.state.powers, literal_book_root=ROOT, target=tag)
    entry.check(row, before, context)
    before_cast(entry, row, before, context)
    state, serial, packets = prepare_cast_state(entry, row, scope, sample, store, anchor=ROOT)
    worker = copy.copy(entry)
    worker.state, worker.serial = state, serial
    if spell == VIEW:
        state['buffs'][str(tag)] = copy.deepcopy(stage['tag_buffs'])
        worker.operations(bind_event_tag(row), 'PreCastFunc', state, context, packets)
        tag_buffs = state['buffs'].pop(str(tag))
    else:
        worker.operations(row, 'LogicFunc', state, context, packets)
        lock_ms = source()['behaviors'][str(row['behaviorID'])]['bind_ms']
        worker.serial = add_owned_buff(entry, state, worker.serial, packets, spell, LOCK, lock_ms, anchor=ROOT)
    visual = build_cast_visual_probe(spell, entry.actor, flow, routine=0x101, caster_direction=direction)
    store._commit(copy.deepcopy(store.state))
    entry.cancel('other_accepted_cast')
    entry.scope, entry.state, entry.serial = scope, state, worker.serial
    manager.cooldowns[(entry.actor, spell)] = now + int(row['cdLength']) / 1000
    if spell == VIEW:
        stage['tag_buffs'] = tag_buffs
        owned = state['buffs'][str(entry.actor)]
        if str(CAMERA_MODE) in owned:
            stage['owned'][CAMERA_MODE] = owned[str(CAMERA_MODE)]['serial']
        else:
            stage['owned'].pop(CAMERA_MODE)
        group['birth_removals'] = tuple(build_buff_remove(tag, b['id'], b['serial']) for b in tag_buffs.values())
    else:
        packets.extend(manager.clear_group(ROOT))
    return [*packets, visual, *cooldowns(manager, entry.actor)]
