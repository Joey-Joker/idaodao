"""享榻的本次卧榻、上榻、下榻与享乐。"""
import copy
import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path

from cooldown_protocol import CooldownRow, build_cooldown_instance
from native_buff_protocol import build_buff_add, build_buff_remove
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn
from skill_protocol import build_cast_visual_probe, decode_cast_request

from fashion_pendant_resources import XIANGTA as ROOT

SIT = (20164131, 20164132, 20164133)
DANCE = 20164134
STAND = 20164135
ACTIONS = frozenset((*SIT, DANCE, STAND))
READY = 400262
POSE = 400264
SHOW = 400263
SEAT_POSES = frozenset((SHOW, POSE))
DANCER_BUFF = 400265
UI_DELAY = {DANCE: (7.90, 9.533, 5.), STAND: (7.91, 9.534, 5.01)}
SOURCE = Path(__file__).resolve().parent / 'static/mall/fashion_resources/couch_original_actions.json'


@lru_cache(maxsize=1)
def rows():
    raw = SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != '39ddf319fbf8b0d0b4429aa9e8353dffdcceaed3145661d2f44966605de405c6':
        raise ValueError('Original couch actions changed')
    return {int(key): row for key, row in json.loads(raw)['actions'].items()}


def context(manager, scope, spell):
    group = manager.groups.get(ROOT)
    c = manager.c
    if group is None or group['scope'] != scope or manager.clock() >= group['until']:
        raise ValueError('卧榻已消失')
    placement = group['couch']
    entry, store = c.active[0].entry_skills, c.active[2].store
    if (placement['entry'] is not entry or placement['store'] is not store or placement['sender'] is not manager.terrain.sender
            or ROOT not in c.profile.get('_literal_book_skills', ()) or store.state.powers[0][0] <= 0
            or store.state.travel['pending'] is not None):
        raise ValueError('当前不能使用卧榻')
    state = entry.fresh_state(scope)
    required = READY if spell in SIT else SHOW if spell == DANCE else POSE
    mark = state['buffs'].get(str(entry.actor), {}).get(str(required))
    if mark is None or (entry, required, mark['serial']) not in group['owned_buffs']:
        raise ValueError('当前没有该卧榻动作')
    gender = c.profile['_role_gender']
    if spell in SIT:
        if spell != SIT[gender]:
            raise ValueError('当前角色模型无法使用该上榻动作')
    elif manager.clock() < placement['sat_at'] + UI_DELAY[spell][gender]:
        raise ValueError('请等待上榻动作完成')
    if manager.clock() < manager.cooldowns.get((scope[0], spell), 0):
        raise ValueError('卧榻动作尚在冷却')
    sample = manager.terrain.player_sample(scope[2], scope[0], scope[1])
    battle = sample.get('native_status', {}).get('battle', {}) if sample else {}
    if battle.get('known') is not True:
        raise ValueError('暂时无法确认角色状态')
    current = dict(scope=scope, powers=store.state.powers, battle=battle['value'], literal_book_root=ROOT,
                   target=group['actors'][0] if spell in SIT else scope[0])
    row = rows()[spell]
    entry.check(row, state, current)
    from literal_skill_books import before_cast
    before_cast(entry, row, state, current)
    return group, entry, store, sample, current


def action(manager, packet, scope, spell, flow, key):
    group, entry, store, sample, current = context(manager, scope, spell)
    req = decode_cast_request(packet)
    direction = req['caster_direction']
    if not math.isfinite(direction):
        raise ValueError('施放方向无效')
    if spell in SIT:
        target = group['actors'][0]
        selected = req['selected_target_id']
        explicit = int(req['target_raw'], 16) if req['target_type'] in (1, 5) else 0
        if ((selected or explicit) != target or (explicit and explicit != target)
                or req['target_type'] in (2, 4, 7)):
            raise ValueError('请选择本次召出的卧榻')
        pose = group['couch']
        if sample['position'][3] != pose['layer'] or math.dist(sample['physical_position'], pose['point']) > rows()[spell]['selection']['distanceMax']:
            raise ValueError('请靠近卧榻')
    if spell == DANCE:
        if manager.pending is not None:
            raise ValueError('正在确认召唤落点')
        # 本地以角色朝向为原两组站位参数的基准，取得各自真实地面。
        x, y, z, layer = sample['position']
        points = []
        for frame in rows()[DANCE]['functions']['LogicFunc']['frames']:
            for op in frame['operations']:
                args = [cell['value'] for cell in op['arguments']]
                tid, angle, offset, heading = (int(args[i]) for i in (1, 6, 8, 10))
                angle = direction + math.radians(angle)
                points.append(dict(key=str(tid), x=round(x + offset * math.cos(angle)),
                                   y=round(y + offset * math.sin(angle)), layer=layer, direction=math.radians(heading)))
        ticket = manager.terrain.request(scope[2], scope[0], scope[1], points, z)
        if ticket is None:
            raise ValueError('暂时无法确认舞者站位')
        manager.pending = dict(key=key, scope=scope, spell=spell, flow=flow, group=group, deadline=manager.clock()+5,
                               points=points, ticket=ticket, position=tuple(sample['physical_position']), direction=direction,
                               cancel_serial=entry.cancellation_serial)
        group['couch']['height_ticket'] = ticket
        return []
    return commit(manager, group, entry, store, sample, current, spell, flow, key, direction)


def commit(manager, group, entry, store, sample, current, spell, flow, key, direction, dancers=()):
    from native_fashion_summons import prepare_cast_state

    scope = current['scope']
    row = rows()[spell]
    state, serial, status = prepare_cast_state(entry, row, scope, sample, store, anchor=ROOT)
    worker = copy.copy(entry)
    worker.state, worker.serial = state, serial
    if spell != DANCE:
        worker.operations(row, 'LogicFunc', state, current, status)
    if spell == STAND:
        angle = row['functions']['LogicFunc']['frames'][0]['operations'][0]['arguments'][1]['value']
        direction = math.radians(int(angle))
    visual = build_cast_visual_probe(spell, entry.actor, flow, routine=0x101,
                                    caster_direction=direction, target=current['target'] if spell in SIT else None)
    ms = int(row['cdLength'])
    cooldown = build_cooldown_instance([CooldownRow(1, row['group_at8'], ms, ms)])
    owned = state['buffs'].get(str(entry.actor), {})
    bound = group['owned_buffs']
    added = tuple((entry, buff['id'], buff['serial']) for buff in owned.values()
                  if buff.get('literal_book_anchor') == ROOT and (entry, buff['id'], buff['serial']) not in bound)
    store._commit(copy.deepcopy(store.state))
    entry.cancel('other_accepted_cast')
    entry.scope, entry.state, entry.serial = scope, state, worker.serial
    from fashion_couch_views import CouchCue
    if spell != DANCE:
        visual = CouchCue(visual, entry, scope, group)
    group['owned_buffs'] = (*bound, *added)
    if spell in SIT:
        group['couch']['sat_at'] = manager.clock()
    manager.cooldowns[(entry.actor, spell)] = manager.clock() + ms/1000
    manager.seen[key] = True
    if len(manager.seen) > 256:
        manager.seen.pop(next(iter(manager.seen)))
    return [*status, visual, cooldown, *dancers]


def poll_show(manager, job):
    scope, spell, flow = job['scope'], job['spell'], job['flow']
    try:
        if manager.clock() >= job['deadline']:
            raise ValueError('确认舞者站位超时')
        group, entry, store, sample, current = context(manager, scope, spell)
        if entry.cancellation_serial != job['cancel_serial']:
            raise ValueError('角色技能状态已改变')
        if (group is not job['group'] or tuple(sample['physical_position']) != job['position']
                or sample['position'][3] != job['points'][0]['layer']):
            raise ValueError('享乐位置已改变')
    except ValueError:
        manager.terrain.cancel_height(job['ticket'])
        job['group']['couch'].pop('height_ticket', None)
        raise
    answer = manager.terrain.take(job['ticket'])
    if answer is None:
        return []
    group['couch'].pop('height_ticket', None)
    layer = sample['position'][3]
    heights = {p['key']: p for p in answer['points'] if p['ok'] and p.get('layer', layer) == layer}
    if len(heights) != len(job['points']):
        raise ValueError('舞者站位没有可用地面')
    actors, packets, records = [], [], []
    for point, name in zip(job['points'], ('舞男', '舞女'), strict=True):
        template = int(point['key'])
        identity = f'couch:{manager.c.session_nonce}:{scope}:{manager.serial+1}:{template}'.encode()
        actor = (2 << 48) | int.from_bytes(hashlib.sha256(identity).digest()[:6], 'big')
        actors.append(actor)
        height = heights[point['key']]
        spawn = build_npc_spawn(NpcSpawn(actor, template, point['x'], point['y'], height['wire_z'],
            layer=point['layer'], direction=point['direction'], name=name, level=90, hp=(1000, 1000),
            camp=14, nature=3, lord_rid=scope[0]))
        packets.append(spawn)
        records.append(dict(actor=actor, spawn=spawn, position=(point['x'], point['y'], height['physical_z']),
                            layer=point['layer'], birth_packet=None))
    packets.append(build_buff_add(actors[1], DANCER_BUFF, actors[1], 1, 0, run_forever=True))
    records[1]['birth_packet'] = packets[-1]
    out = commit(manager, group, entry, store, sample, current, spell, flow, job['key'], job['direction'], packets)
    old = clear_show(manager, group)
    manager.serial += 1
    manager.pending = None
    group['couch']['show'] = (tuple(actors), min(group['until'], manager.clock()+43))
    team = manager._online_team()
    if team is not None:
        with team.registry.lock:
            team.registry.couch_dancers.register_show(team.lease, group, records, manager.clock)
    from fashion_couch_views import CouchCue
    visual_index = next(index for index, packet in enumerate(out) if int.from_bytes(packet[4:8], 'big') == 0x15f)
    out[visual_index] = CouchCue(out[visual_index], entry, scope, group)
    return [*old, *out]


def clear_show(manager, group):
    ticket = group['couch'].get('height_ticket')
    if ticket is not None and manager.groups.get(ROOT) is not group:
        del group['couch']['height_ticket']
        manager.terrain.cancel_height(ticket)
        if manager.pending is not None and manager.pending.get('ticket') == ticket:
            manager.pending = None
    show = group['couch'].get('show')
    if show is None:
        return []
    team = manager._online_team()
    if team is not None:
        with team.registry.lock:
            team.registry.couch_dancers.retract_show(team.lease, group, show)
    del group['couch']['show']
    actors, _ = show
    return [build_buff_remove(actors[1], DANCER_BUFF, 1), *(build_npc_leave(actor) for actor in reversed(actors))]
