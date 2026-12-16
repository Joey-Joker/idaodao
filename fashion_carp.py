"""唤鲤的荷塘召唤及原F键动作。"""
from functools import lru_cache
from pathlib import Path
import copy
import hashlib
import json
import math
import struct

from skill_behavior_protocol import with_behavior
from skill_protocol import build_cast_visual_probe, decode_cast_request


ROOT = 20162501
INTERACT = 20162500
PERMIT = 300030
OWNER_MARK = 300032
LOCK = 20716
NAME = '唤鲤'
POLICY = 'original owned carp, summon points and one-use DynamicSkill'
SOURCE = Path(__file__).resolve().parent / 'static/mall/fashion_resources/carp_original_action.json'
NPCS = (20161003, 20161004, 20161004)


@lru_cache(maxsize=1)
def original():
    raw = SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != 'a7bc864bcb350dac084b7a2f1e69bcdea1eb1f78788d86505ac7fbd92b1d118e':
        raise ValueError('Original carp action and interaction points changed')
    return json.loads(raw)


@lru_cache(maxsize=1)
def material():
    from literal_skill_books import material as books

    row = books()['rows'][ROOT]
    raw = json.dumps(row, sort_keys=True, separators=(',', ':')).encode()
    if hashlib.sha256(raw).hexdigest() != '855472bf73751acd479f2763f8a5059722d9e7316842c841767c8795da419486':
        raise ValueError('Original carp summon changed')
    templates = {int(npc): dict(name='荷塘', level=90, hp=(1000, 1000), camp=14, nature=3,
                                buffs=(source['birth'],))
                 for npc, source in original()['templates'].items()}
    return dict(root=dict(row, literal_book_source=True), name=NAME, parents=NPCS, children=(),
                templates=templates, lease_ms=120000, remove_birth_on_leave=True, policy=POLICY)


def bind(group, entry, store, sender, state, place):
    ox, oy = original()['templates'][str(group['templates'][0])]['offset_xy']
    # 原1A87140用NPC反向朝向和侧向构造交互点的XY。
    direction, = struct.unpack('>f', struct.pack('>f', place['direction']))
    dx, dy = math.cos(direction), math.sin(direction)
    x = place['x'] - dy * ox - dx * oy
    y = place['y'] + dx * ox - dy * oy
    group['carp'] = dict(entry=entry, store=store, sender=sender, layer=place['layer'], point=(x, y))
    own = state['buffs'][str(entry.actor)]
    group['owned_buffs'] = tuple((entry, buff, own[str(buff)]['serial']) for buff in (PERMIT, OWNER_MARK))


def interact(manager, packet, scope, flow):
    from literal_skill_books import before_cast, native_battle
    from native_entry_skills import args
    from native_fashion_summons import prepare_cast_state
    from world_mob_combat import request_target

    group = manager.groups.get(ROOT)
    now = manager.clock()
    if group is None or group['scope'] != scope or now >= group['until']:
        raise ValueError('本次召出的荷塘已消失')
    c = manager.c
    entry, store = c.active[0].entry_skills, c.active[2].store
    carp = group['carp']
    if (ROOT not in c.profile.get('_literal_book_skills', ()) or entry is not carp['entry']
            or store is not carp['store'] or manager.terrain.sender is not carp['sender']
            or not store.state.powers[0][0] or store.state.travel['pending'] is not None):
        raise ValueError('当前角色无法与荷塘互动')
    before = entry.fresh_state(scope)
    permit = before['buffs'].get(str(entry.actor), {}).get(str(PERMIT))
    if (permit is None or permit['until'] <= now
            or (entry, PERMIT, permit['serial']) not in group['owned_buffs']):
        raise ValueError('唤鲤的互动许可已消失')
    target, = group['actors']
    request = decode_cast_request(packet)
    direction = request['caster_direction']
    if not math.isfinite(direction):
        raise ValueError('唤鲤互动的朝向无效')
    kind = request['target_type']
    if kind == 4:
        # 原1A87462写入type4，首个目标点为层号和XYZ。只用经原表校验的落点授权动作。
        layer, x, y, _ = struct.unpack_from('>4i', bytes.fromhex(request['target_raw']))
        if layer != carp['layer'] or any(abs(a - int(b)) > 1 for a, b in zip((x, y), carp['point'], strict=True)):
            raise ValueError('所选位置与本次荷塘的原交互点不符')
    else:
        explicit = int(request['target_raw'], 16) if kind in (1, 5) else 0
        if kind in (2, 7) or request_target(request) != target or explicit not in (0, target):
            raise ValueError('请选择当前角色召出的荷塘')
    sample = manager.terrain.player_sample(scope[2], scope[0], scope[1])
    row = original()['action']
    if (sample is None or sample['position'][3] != carp['layer']
            or math.dist(sample['physical_position'][:2], carp['point']) > row['selection']['distanceMax']):
        raise ValueError('请靠近荷塘的互动位置')
    context = dict(scope=scope, literal_book_root=ROOT, target=target, carp_summon_interaction=True,
                   battle=native_battle(sample), powers=store.state.powers)
    entry.check(row, before, context)
    before_cast(entry, row, before, context)
    behavior = row['behaviorID']
    for frame in row['functions']['PreCastFunc']['frames']:
        if entry.condition(frame['conditions'], before, context):
            for op in frame['operations']:
                if op['operation_name'] == 'BlockEvent':
                    raise ValueError('当前荷塘无法互动')
                if op['operation_name'] == 'ChangeSkillBehavior':
                    behavior = int(args(op)[0])
    state, serial, packets = prepare_cast_state(entry, row, scope, sample, store, anchor=ROOT, target=target)
    worker = copy.copy(entry)
    worker.state, worker.serial = state, serial
    worker.operations(row, 'LogicFunc', state, context, packets)
    state['version'] += 1
    visual = build_cast_visual_probe(INTERACT, entry.actor, flow, routine=0x101,
                                     caster_direction=direction, target=target)
    visual = with_behavior(visual, behavior)
    store._commit(copy.deepcopy(store.state))
    entry.cancel('other_accepted_cast')
    entry.scope, entry.state, entry.serial = scope, state, worker.serial
    return [visual, *packets]
