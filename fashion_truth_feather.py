"""灵憩·真理之羽的主位和退出动作。"""
from functools import lru_cache
import copy
import hashlib
import json
import math
from pathlib import Path

from native_skill_cooldowns import binding, build_skill_cooldown
from skill_protocol import build_cast_visual_probe, decode_cast_request
from static.travel.position_correction import build_physical_correction

ROOT = 20201481
LEAVE = 20201483
ROOM_TYPE = 312
POSE = 401759
RECRUIT = 401766
OWNER_MARKER = 401771
NAME = '灵憩·真理之羽'
SOURCE = Path(__file__).resolve().parent / 'static/mall/fashion_resources/fashion_truth_feather_original.json'


@lru_cache(maxsize=1)
def source():
    raw = SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != '49ef207eeefa0df575bf3b71ed310a5f945949f4eb47ce29393918a7eea68934':
        raise ValueError('Original Truth Feather room and seat changed')
    return json.loads(raw)


def definitions():
    return {int(buff): dict(id=int(buff), group=int(buff), behavior=0, param=0,
                            categories=[0, 0, 0, 0], all_categories=[0],
                            extra_categories=[], extra_categories_captured=True,
                            functions={name: dict(frames=[]) for name in ('SkillOutFunc', 'BuffInFunc', 'PersistFunc')},
                            raw_sha256=stamp['sha256'])
            for buff, stamp in source()['markers'].items()}


def visible_pose(group):
    entry, buff, serial = group['owned_buffs'][0]
    if entry.scope != group['scope'] or entry.state is None:
        return None
    pose = entry.state['buffs'].get(str(entry.actor), {}).get(str(buff))
    if pose is not None and pose['serial'] == serial and pose['until'] > entry.clock():
        return bytes.fromhex(pose['literal_native_add'])
    return None


def places(x, y, layer):
    data = source()
    npc = data['room']['host']
    seat = data['seat']
    direction = math.radians(npc['direction_degrees'])
    angle = direction + math.radians(seat['angle_degrees'])
    return [dict(key='carrier', x=x, y=y, layer=layer, direction=direction),
            dict(key='seat', x=round(x + seat['distance'] * math.cos(angle)),
                 y=round(y + seat['distance'] * math.sin(angle)), layer=layer)]


def seat_owner(entry, room, state, serial, root, job, sample, packets):
    from native_entry_skills import args

    data = source()['seat']
    join = data['join']
    _, seat = job['places']
    height = job['heights'][1]
    position = (seat['x'], seat['y'], height['physical_z'])
    if math.dist(sample['physical_position'], position) > join['selection']['distanceMax']:
        raise ValueError('所选位置无法进入真理之羽主位')
    correction = build_physical_correction(entry.actor, *map(math.trunc, position), seat['layer'])
    worker = copy.copy(entry)
    worker.state, worker.serial = state, serial
    context = dict(scope=job['scope'], literal_book_root=ROOT, target=room.host,
                   battle=sample['native_status']['battle']['value'], multi_interact_slots=room.occupants(),
                   multi_interact_destination=data['slot'])
    worker.check(join, state, context)

    creation, = root['functions']['LogicFunc']['frames'][0]['operations']
    kind, marker, duration, *_ = args(creation)
    if creation['operation_name'] != 'CreatMultiInteract' or (int(kind), int(marker)) != (room.kind, OWNER_MARKER):
        raise ValueError('Original Truth Feather creation changed')
    buffs = []
    worker.add_buff(state, entry.actor, OWNER_MARKER, int(duration), buffs, literal_book=True)
    marks = state['buffs'][str(entry.actor)]
    owner = marks[str(OWNER_MARKER)]
    owner.update(literal_book_source=ROOT, literal_book_anchor=ROOT)
    worker.operations(join, 'LogicFunc', state, context, buffs)
    seat_room = room.seat(entry.actor, data['slot'])
    state['version'] += 1
    packets.extend((seat_room.sync(), correction, *buffs))
    owned = tuple((entry, buff, marks[str(buff)]['serial']) for buff in (POSE, RECRUIT, OWNER_MARKER))
    return seat_room, worker.serial, owned


def leave(manager, packet, scope, flow):
    from literal_skill_books import before_cast, material
    from native_entry_skills import args
    from native_fashion_summons import prepare_cast_state

    row = material()['rows'][LEAVE]
    if LEAVE not in manager.c.profile.get('_literal_book_skills', ()):
        raise ValueError('尚未学习' + NAME)
    request = decode_cast_request(packet)
    direction = request['caster_direction']
    if not math.isfinite(direction):
        raise ValueError('施放方向无效')
    actor = scope[0]
    if manager.clock() < manager.cooldowns.get((actor, LEAVE), 0):
        raise ValueError(NAME + '尚在冷却')
    entry = manager.c.active[0].entry_skills
    store = manager.c.active[2].store
    if store.state.powers[0][0] <= 0:
        raise ValueError('角色已重伤')
    if store.state.travel.get('pending') is not None:
        raise ValueError('正在切换地图')
    context = dict(scope=scope, literal_book_root=ROOT, powers=store.state.powers, target=actor)
    before_cast(entry, row, entry.fresh_state(scope), context)
    state, serial, effects = prepare_cast_state(entry, row, scope, None, store, anchor=ROOT)
    worker = copy.copy(entry)
    worker.state, worker.serial = state, serial
    worker.operations(dict(row, literal_book_source=True), 'LogicFunc', state, context, effects)
    room_remove, _ = row['functions']['LogicFunc']['frames'][0]['operations']
    if room_remove['operation_name'] != 'MultiInteractRemove' or args(room_remove) != ['EventSource']:
        raise ValueError('Original Truth Feather leave changed')
    visual = build_cast_visual_probe(LEAVE, actor, flow, routine=1, caster_direction=direction)
    milliseconds = int(row['cdLength'])
    cooldown = build_skill_cooldown(binding(LEAVE), total_ms=milliseconds)
    store._commit(copy.deepcopy(store.state))
    entry.cancel('other_accepted_cast')
    entry.state, entry.scope, entry.serial = state, scope, worker.serial
    cleanup = manager.clear_group(ROOT)
    manager.cooldowns[actor, LEAVE] = manager.clock() + milliseconds / 1000
    return [visual, *effects, *cleanup, cooldown]
