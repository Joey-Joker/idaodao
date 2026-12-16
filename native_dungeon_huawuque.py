"""无缺公子八成后的嫁衣神功、移花接玉分身和输出窗口。"""
import copy
from dataclasses import replace
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path

from fashion_skill_protocol import build_skill_change
from native_buff_protocol import build_buff_add, build_buff_remove
from native_dungeon_huawuque_final import BASIC as FINAL_BASIC, WuqueFinal
from native_dungeon_huawuque_middle import (CENTERS, CLONE_ATTIRE, CYCLE_MS, FLUTE_BORN, FOLLOW_SPEED, NPC_MARK,
                                           REAR_SENSORS, ROUND_READY, TEMPLATES, WEAK_CAST, WuqueMiddle,
                                           clone_attributes, validate_saved as validate_middle)
from native_dungeon_huawuque_opening import KEY as OPENING_KEY, WuqueOpening, opening_hp
from native_dungeon_huawuque_realm import COOLDOWNS as REALM_SKILLS, KEY as REALM_KEY, WuqueRealm
from native_dungeon_huawuque_realm import stage_draft as stage_realm
from native_dungeon_packets import (append_damage_feedback, build_npc_move, build_npc_stop, build_unit_dead)
from native_dungeon_units import position as unit_position
from native_skill_cooldowns import build_skill_cooldown
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn
from skill_protocol import build_cast_visual_probe, decode_cast_request
from skill_support import build_cast_failure


MAPS = (202581, 202582)
SUMMON = {202581: 20261600, 202582: 20261532}
COUNTER = {202581: 20261604, 202582: 20261557}
SITES = {202581: ('141', '142'), 202582: ('141', '142', '143', '144', '146')}
HELPER_POINT, HELPER, TEACH = '114', 20260316, 20261558
PUNCH, LEARNED, REPOSITION = 20261543, 58539, 20261559
SHIELD, CLOCK, WINDOW, WEAK = 55553, 58585, 58582, 20242050
UNSELECTABLE = 1016
PUNCH_MS, COOLDOWN_MS, ENTER_MS = 1200, 5000, ROUND_READY
ROUND_MS, CLOCK_MS, WINDOW_MS, WEAK_MS = CYCLE_MS, 61000, 43000, 5000
REACH, REAR_REACH, LEARN_REACH = 1300, 6600, 500
FOLLOW_DISTANCE = (2000, 500, 500, 500, 500)
PLACEMENTS = (Path(__file__).parent / 'static/dungeons/reference_mechanics'
              / 'yihua_weiwuya_source_draft_20261201/placements.json')
PUNCH_COOLDOWN = dict(id=PUNCH, cd_id=PUNCH, native_cd_ms=COOLDOWN_MS)


def current(runtime):
    mechanic = getattr(runtime, 'document_mechanics', None)
    return mechanic if type(mechanic) is HuaWuQue else None


def phase_two(hp, maximum):
    return maximum * 40 < hp * 100 <= maximum * 80


def stage_draft(context, hp, now):
    if not phase_two(*hp):
        context.pop('huawuque', None)
    elif 'huawuque' not in context:
        context['huawuque'] = dict(entered=now, serial=0, next_wave=now + ENTER_MS, waves={},
                                   learned=False, open_until=0, weak_until=0, punch_ready=0, punch=None)
    stage_realm(context, hp, now)


def validate_saved(context):
    state = context['huawuque']
    keys = {'entered', 'serial', 'next_wave', 'waves', 'learned', 'open_until', 'weak_until', 'punch_ready', 'punch'}
    if (context['map_id'] not in MAPS or type(state) is not dict or set(state) - {'combat'} != keys
            or type(state['learned']) is not bool or type(state['waves']) is not dict
            or any(type(state[key]) is not int or state[key] < 0
                   for key in keys - {'learned', 'waves', 'punch'})
            or not 0 < state['entered'] <= state['next_wave']
            or state['weak_until'] > state['open_until']
            or state['open_until'] and state['waves']):
        raise ValueError('无缺公子分身场次存档不符')
    count = len(SITES[context['map_id']])
    for wave, mask in state['waves'].items():
        if (type(wave) is not str or not wave.isascii() or not wave.isdecimal()
                or str(int(wave)) != wave or not 0 < int(wave) <= state['serial']
                or type(mask) is not int or not 0 < mask < 1 << count):
            raise ValueError('无缺公子分身批次存档不符')
    p = state['punch']
    if p is not None and (type(p) is not dict or set(p) != {'wave', 'slot', 'due', 'flow', 'direction'}
            or type(p['wave']) is not int or str(p['wave']) not in state['waves']
            or type(p['slot']) is not int or not 0 <= p['slot'] < count
            or not state['waves'][str(p['wave'])] & (1 << p['slot'])
            or not state['learned'] or type(p['due']) is not int or p['due'] < state['entered']
            or type(p['flow']) is not int or not 0 <= p['flow'] < 65536
            or type(p['direction']) not in (int, float) or not math.isfinite(p['direction'])):
        raise ValueError('碎骨重拳的读条或选中目标存档不符')
    if 'combat' in state:
        validate_middle(state)


def handle_request(coordinator, mid, inner):
    if mid != 0x172 or len(inner) < 38:
        return None
    spell = int.from_bytes(inner[32:36], 'big')
    if spell != PUNCH and spell not in REALM_SKILLS:
        return None
    flow = int.from_bytes(inner[36:38], 'big')
    mechanic = current(coordinator.dungeon)
    if mechanic is None:
        return [build_cast_failure(spell, flow)]
    return mechanic.request(inner) if spell == PUNCH else mechanic.realm.request(inner, spell, flow)


@lru_cache(maxsize=2)
def placements(map_id):
    data = json.loads(PLACEMENTS.read_bytes())[str(map_id)]['points']
    anchors = {p['InstanceID']: p for p in data}
    return {'center': CENTERS[map_id], **{key: (int(anchors[key]['PosX']), int(anchors[key]['PosY']))
                                         for key in (HELPER_POINT, *SITES[map_id])}}


class HuaWuQue:
    def __init__(self, runtime):
        self.r, self.boss, self.actor = runtime, runtime.boss, runtime.mall.actor
        self.mid = runtime.context['map_id']
        self.nodes = {}
        self.ground = {}
        self.height = None
        self.chase_height = None
        self.next_chase = 0
        self.helper = None
        self.transition_shown = False
        self.shield_shown = 0
        self.round_shown = 0
        self.open_shown = False
        self.learned_shown = False
        self.shown_punch = None
        self.closed = False
        self.realm = WuqueRealm(self)
        self.final = WuqueFinal(self)
        self.opening = WuqueOpening(self)
        self.middle = WuqueMiddle(self)

    @property
    def saved(self):
        return self.r.context.get('huawuque')

    def wall_ms(self):
        return int(self.r.store.wall_clock() * 1000)

    def active(self):
        return (not self.closed and self.r.active() and self.boss['hp'][0] > 0
                and self.r.store.state.powers[0][0] > 0
                and not (self.r.intros and self.r.intros.blocked(4)))

    def stage_boundary(self, draft):
        context = draft.travel.get('instance')
        if context is not None and context['id'] == self.r.instance:
            if draft.powers[0][0] <= 0:
                context.pop('huawuque', None)
                context.pop(REALM_KEY, None)
                context.pop(OPENING_KEY, None)
            else:
                hp = context['hp'][str(self.boss['actor'])]
                now = self.wall_ms()
                self.opening.stage_boundary(context, hp, now)
                stage_draft(context, hp, now)

    def project(self, combatant):
        if combatant.actor_id != self.boss['actor'] or not self.active():
            return combatant
        hp, maximum = self.boss['hp']
        if hp * 100 > maximum * 80:
            return replace(combatant, hp_floor=maximum * 80 // 100)
        if not phase_two(hp, maximum):
            return self.realm.project(combatant)
        state = self.saved
        if self.wall_ms() < state['open_until']:
            return replace(combatant, hp_floor=maximum * 40 // 100)
        return replace(combatant, hp_floor=hp, dingli_locked=True)

    def holding(self):
        state = self.saved
        return (self.realm.holding() or self.final.holding() or self.opening.holding() or self.middle.holding()
                or state is not None and (not state['serial'] or self.wall_ms() < state['weak_until']))

    def attack_choices(self, choices):
        opening = opening_hp(*self.boss['hp'])
        if opening or self.saved is not None or self.final.active():
            if opening:
                choices = self.r.attack_provider.choices(self.mid, self.boss['row']['boss_id'])
            return [dict(row, minimum_range=500.0) if row['skill_id'] == FINAL_BASIC[1] else row
                    for row in choices if row['skill_id'] in FINAL_BASIC]
        return choices

    def open_stage(self, job, position):
        return None, []

    def inside(self, job, position):
        return None

    def block(self, job, position, plan):
        return None

    def identifier(self, wave, slot):
        text = f'huawuque:{self.r.instance}:{self.saved["entered"]}:{wave}:{slot}'
        return (2 << 48) | int.from_bytes(hashlib.sha256(text.encode()).digest()[:6], 'big')

    def terrain(self, points):
        wire = self.boss['spawn_wire']
        rows = [dict(key=key, x=x, y=y, layer=wire[3]) for key, (x, y) in points.items()]
        return self.r.terrain.request(self.r.scene, self.actor, self.mid, rows, wire[2])

    def take_ground(self, request):
        result = self.r.terrain.take(request)
        if result is None:
            return None
        return {p['key']: ((p['x'], p['y'], p['physical_z'], p['layer']),
                           (p['x'], p['y'], p['wire_z'], p['layer']))
                for p in result['points'] if p['ok'] and 0 <= p['wire_z'] < 2**24}

    def load_ground(self):
        anchors = placements(self.mid)
        if self.height is None:
            self.height = self.terrain(anchors)
        else:
            ground = self.take_ground(self.height)
            if ground is not None:
                self.height = None
                if ground.keys() == anchors.keys():
                    self.ground = ground

    def cast_visual(self, spell, actor, *, flow=None, routine=0x101, target=None, direction=None):
        if flow is None:
            self.r.flow = (self.r.flow + 1) & 65535
            flow = self.r.flow
        return build_cast_visual_probe(spell, actor, flow, routine=routine, target=target,
                                       caster_direction=direction)

    def scene_packets(self, now):
        state = self.saved
        boss, packets = self.boss, []
        actor = boss['actor']
        if not self.transition_shown:
            self.transition_shown = True
            packets.extend(self.r._interrupt_boss_stage(boss, self.r.clock()))
            self.r._cancel_walk_query()
            physical, wire = self.ground['center']
            boss.update(physical=physical, wire=wire, step=None)
            packets.extend([self.cast_visual(REPOSITION, actor),
                            build_npc_stop(actor, boss['wire'], boss['owned_facing_radians'])])
        open_window = now < state['open_until']
        shield_until = state['next_wave'] if not state['serial'] else self.middle.guard_until(state)
        shield = shield_until if now < shield_until else 0
        if self.shield_shown != shield:
            self.shield_shown = shield
            packets.append(build_buff_add(actor, SHIELD, actor, SHIELD, shield - now) if shield else
                           build_buff_remove(actor, SHIELD, SHIELD))
        new_round = self.round_shown != state['serial']
        if new_round:
            self.round_shown = state['serial']
            packets.extend(self.middle.cancel_burst())
            packets.extend(self.middle.finish_counter(0x200))
            packets.append(self.cast_visual(SUMMON[self.mid], actor))
            packets.extend(self.middle.guard_flags(now))
            if not open_window:
                packets.append(build_buff_add(actor, CLOCK, actor, CLOCK,
                                              max(0, state['next_wave'] - now + CLOCK_MS - ROUND_MS)))
        if self.open_shown != open_window:
            self.open_shown = open_window
            if open_window:
                packets.extend([build_buff_remove(actor, CLOCK, CLOCK),
                                build_buff_add(actor, WINDOW, actor, WINDOW, state['open_until'] - now)])
                if now < state['weak_until']:
                    packets.extend([build_buff_add(actor, WEAK, actor, WEAK, state['weak_until'] - now),
                                    self.cast_visual(WEAK_CAST, actor)])
                packets.extend(self.r._notice('移花接玉分身已清完，可以攻击无缺公子。'))
            else:
                packets.append(build_buff_remove(actor, WINDOW, WINDOW))
        if self.ground and self.helper is None:
            self.helper = self.identifier(0, 0)
            _, wire = self.ground[HELPER_POINT]
            packets.extend([build_npc_spawn(NpcSpawn(self.helper, HELPER, *wire[:3], layer=wire[3],
                                                     name='嫁衣神功点位', level=155, camp=9, nature=3)),
                            build_buff_add(self.helper, UNSELECTABLE, self.helper, UNSELECTABLE, 0,
                                           run_forever=True),
                            *self.r._notice('靠近嫁衣神功点位，再从分身背后使用碎骨重拳。')])
        for wave, mask in state['waves'].items():
            for slot, key in enumerate(SITES[self.mid]):
                if not mask & (1 << slot) or (int(wave), slot) in self.nodes:
                    continue
                clone = self.identifier(int(wave), slot)
                point, wire = self.ground[key]
                x, y, *_ = boss['spawn_physical']
                face = math.atan2(y - point[1], x - point[0])
                template = TEMPLATES[self.mid][slot]
                attrs = clone_attributes(template)
                level = int(attrs['nLevel'])
                maximum = int(attrs['nMAX_HP'])
                self.nodes[(int(wave), slot)] = dict(actor=clone, physical=point, wire=wire,
                                                     direction=face, step=None, hp=(maximum, maximum))
                packets.append(build_npc_spawn(NpcSpawn(clone, template, *wire[:3], layer=wire[3],
                                direction=face, name='移花接玉分身', level=level, hp=(maximum, maximum),
                                camp=int(attrs['dwGang']), nature=int(attrs['dwAttitude']))))
                for buff in (CLONE_ATTIRE, NPC_MARK + 2 * slot, REAR_SENSORS[self.mid] + slot, FLUTE_BORN):
                    packets.append(build_buff_add(clone, buff, clone, buff, 0, run_forever=True))
                self.r.emit('huawuque_clone_spawned', instance=self.r.instance, actor=clone,
                            template=template, wave=int(wave), slot=slot)
        packets.extend(self.middle.clone_marks())
        if state['learned'] and not self.learned_shown and self.helper is not None:
            self.learned_shown = True
            packets.extend([self.cast_visual(TEACH, self.helper, target=self.actor),
                            build_buff_add(self.actor, LEARNED, self.helper, LEARNED, 0, run_forever=True),
                            build_skill_change(PUNCH, forget=False, source_type=1)])
            if now < state['punch_ready']:
                packets.append(build_skill_cooldown(PUNCH_COOLDOWN, remaining_ms=state['punch_ready'] - now))
        if state['punch'] is not None and self.shown_punch is None:
            p = state['punch']
            self.shown_punch = p
            packets.append(self.punch_visual(p, 0x21))
        return packets

    def motion_packets(self, position):
        at = self.r.clock()
        mover = {}
        for key, clone in self.nodes.items():
            if clone['step'] is not None and at >= clone['step']['end_at']:
                clone['physical'], clone['wire'] = unit_position(clone, at)
                clone['step'] = None
            mover[str(clone['actor'])] = key, clone
        if self.chase_height is not None:
            answer = self.take_ground(self.chase_height)
            if answer is None:
                return []
            self.chase_height = None
            packets = []
            for actor, (end, wire) in answer.items():
                if actor not in mover:
                    continue
                _, clone = mover[actor]
                start = clone['physical']
                x, y = end[0] - start[0], end[1] - start[1]
                if wire == clone['wire'] or (x, y) == (0, 0):
                    continue
                direction = math.atan2(y, x)
                clone.update(direction=direction, step=dict(begin=at, end_at=at + math.hypot(x, y) / FOLLOW_SPEED,
                                                           start=start, end=end, wire_end=wire))
                packets.append(build_npc_move(clone['actor'], clone['wire'], wire, direction, speed=FOLLOW_SPEED))
            return packets
        if position is None or at < self.next_chase:
            return []
        self.next_chase = at + .25
        steps = {}
        for actor, ((_, slot), clone) in mover.items():
            x, y, _, layer = clone['physical']
            if clone['step'] is not None or position[3] != layer:
                continue
            dx, dy = position[0] - x, position[1] - y
            distance = math.hypot(dx, dy)
            if distance > FOLLOW_DISTANCE[slot] + 100:
                part = min(FOLLOW_SPEED, distance - FOLLOW_DISTANCE[slot]) / distance
                steps[actor] = round(x + dx * part), round(y + dy * part)
                if len(steps) == 64:
                    break
        if steps:
            self.chase_height = self.terrain(steps)
        return []

    def poll(self, *, position_ready=True):
        if not self.active():
            return []
        opening = self.opening.poll(position_ready=position_ready)
        if opening:
            return opening
        if self.saved is None:
            packets = self.clear_phase() if self.transition_shown else []
            if self.realm.saved is not None:
                packets.extend(self.realm.poll(position_ready=position_ready))
                packets.extend(self.final.poll(position_ready=position_ready))
            return packets
        state, now = self.saved, self.wall_ms()
        sample = self.r._sample() if position_ready else None
        point = sample[0] if sample is not None else None
        if not self.ground:
            self.load_ground()
            if not self.ground:
                return []
        if state['punch'] is not None and now >= state['punch']['due'] and self.nodes:
            return self.settle_punch(point, now)
        draft = None
        if now >= state['next_wave']:
            draft = copy.deepcopy(self.r.store.state)
            pending = draft.travel['instance']['huawuque']
            serial = pending['serial'] + 1
            pending['serial'] = serial
            pending['waves'][str(serial)] = (1 << len(SITES[self.mid])) - 1
            pending.update(next_wave=now + ROUND_MS, open_until=0, weak_until=0)
            if 'combat' in pending:
                pending['combat'].update(burst=None, counter=0)
        elif not state['learned'] and point is not None:
            source = self.ground[HELPER_POINT][0]
            if source[3] == point[3] and abs(source[2] - point[2]) <= 5000 and math.dist(source[:2], point[:2]) <= LEARN_REACH:
                draft = copy.deepcopy(self.r.store.state)
                draft.travel['instance']['huawuque']['learned'] = True
        if draft is not None:
            return self.r._commit(draft) + self.scene_packets(now)
        packets = self.scene_packets(now)
        if packets:
            return packets
        packets = self.middle.poll(now, point)
        return packets or self.motion_packets(point)

    def receipt(self, flow):
        return f'huawuque:{self.r.instance}:{self.saved["entered"]}:{flow}'

    def request(self, inner):
        if int.from_bytes(inner[16:24], 'big') != self.actor:
            return []
        flow = int.from_bytes(inner[36:38], 'big')
        failure = [build_cast_failure(PUNCH, flow)]
        if not self.active() or self.saved is None or not self.learned_shown:
            return failure
        state, now = self.saved, self.wall_ms()
        if self.receipt(flow) in self.r.context['casts'] or self.shown_punch and self.shown_punch['flow'] == flow:
            return []
        if state['punch'] is not None or now < state['punch_ready'] or self.controlled():
            return failure
        try:
            req = decode_cast_request(inner)
        except ValueError:
            return failure
        if (req['target_type'] not in (0, 1, 3, 5, 6) or req['sequence_id'] not in (0, PUNCH)
                or req['interact_positions'] or not math.isfinite(req['caster_direction'])
                or not math.isfinite(req['caster_level_direction'])):
            return failure
        raw = int(req['target_raw'], 16) if req['target_type'] in (1, 5) else 0
        actor = raw or req['selected_target_id']
        if actor == 0 or req['selected_target_id'] not in (0, actor):
            return failure
        slot = next((key for key, clone in self.nodes.items() if clone['actor'] == actor), None)
        if slot is None:
            return failure
        sample = self.r._sample()
        if sample is None or not self.in_reach(self.nodes[slot], sample[0]):
            return failure
        draft = copy.deepcopy(self.r.store.state)
        p = dict(wave=slot[0], slot=slot[1], due=now + PUNCH_MS, flow=flow, direction=req['caster_direction'])
        draft.travel['instance']['huawuque'].update(punch=p, punch_ready=now + COOLDOWN_MS)
        packets = self.r._commit(draft)
        self.shown_punch = p
        return [*packets, self.punch_visual(p, 0x21),
                build_skill_cooldown(PUNCH_COOLDOWN, remaining_ms=COOLDOWN_MS)]

    def controlled(self):
        entry = self.r.c.active[0].entry_skills
        return entry is not None and entry.controlled(self.actor)

    def in_reach(self, clone, point):
        origin, _ = unit_position(clone, self.r.clock())
        return (point[3] == origin[3] and abs(point[2] - origin[2]) <= 3000
                and math.dist(point[:2], origin[:2]) <= REACH)

    def behind(self, clone, point):
        origin, _ = unit_position(clone, self.r.clock())
        dx, dy = point[0] - origin[0], point[1] - origin[1]
        distance = math.hypot(dx, dy)
        front = dx * math.cos(clone['direction']) + dy * math.sin(clone['direction'])
        return 0 < distance <= REAR_REACH and abs(point[2] - origin[2]) <= 2000 and front <= -distance / math.sqrt(2)

    def punch_visual(self, p, routine):
        return self.cast_visual(PUNCH, self.actor, routine=routine, flow=p['flow'], direction=p['direction'],
                                target=self.identifier(p['wave'], p['slot']))

    def settle_punch(self, point, now):
        p = self.saved['punch']
        pair = p['wave'], p['slot']
        clone = self.nodes[pair]
        receipt = self.receipt(p['flow'])
        draft = copy.deepcopy(self.r.store.state)
        context = draft.travel['instance']
        state = context['huawuque']
        state['punch'] = None
        context['casts'] = (context['casts'] + [receipt])[-256:]
        interrupted = point is None or self.controlled()
        killed = not interrupted and self.in_reach(clone, point) and self.behind(clone, point)
        if killed:
            wave = str(p['wave'])
            mask = state['waves'][wave] & ~(1 << p['slot'])
            if mask:
                state['waves'][wave] = mask
            else:
                del state['waves'][wave]
            if not state['waves']:
                state['open_until'] = min(now + WINDOW_MS, state['next_wave'])
                state['weak_until'] = min(now + WEAK_MS, state['open_until'])
                if 'combat' in state:
                    state['combat'].update(burst=None, counter=0)
        packets = self.r._commit(draft)
        initiated = self.shown_punch is not None
        self.shown_punch = None
        if interrupted:
            return packets + ([self.punch_visual(p, 0x200)] if initiated else [])
        damage = self.punch_visual(p, 0x101)
        if killed:
            actor = clone['actor']
            damage = append_damage_feedback(damage, [(actor, clone['hp'][0], 0, 0)])
            del self.nodes[pair]
            packets.extend([damage, self.punch_visual(p, 0x400),
                            self.cast_visual(COUNTER[self.mid], actor, target=self.boss['actor']),
                            build_unit_dead(actor, timestamp=now // 1000), build_npc_leave(actor)])
            if not state['waves']:
                packets.extend(self.middle.cancel_burst())
                packets.extend(self.middle.finish_counter(0x200))
                packets.extend(self.middle.guard_flags(now))
            self.r.emit('huawuque_clone_broken', actor=actor, wave=p['wave'], slot=p['slot'], receipt=receipt)
        else:
            packets.extend([damage, self.punch_visual(p, 0x400), *self.r._notice('从分身背后使用碎骨重拳。')])
        return packets + self.scene_packets(now)

    def clear_phase(self):
        packets = []
        self.transition_shown = False
        packets.extend(self.middle.clear())
        if self.shown_punch is not None:
            p = self.shown_punch
            clone = self.nodes.get((p['wave'], p['slot']))
            if clone is not None:
                packets.append(self.cast_visual(PUNCH, self.actor, routine=0x200, flow=p['flow'],
                                               direction=p['direction'], target=clone['actor']))
            self.shown_punch = None
        for request in (self.height, self.chase_height):
            if request is not None:
                self.r.terrain.cancel_height(request)
        self.height = self.chase_height = None
        packets.extend(build_npc_leave(n['actor']) for n in self.nodes.values())
        self.nodes.clear()
        if self.learned_shown:
            self.learned_shown = False
            packets.extend([build_buff_remove(self.actor, LEARNED, LEARNED),
                            build_skill_change(PUNCH, forget=True, source_type=1)])
        if self.helper is not None:
            packets.append(build_npc_leave(self.helper))
            self.helper = None
        if self.shield_shown:
            packets.append(build_buff_remove(self.boss['actor'], SHIELD, SHIELD))
            self.shield_shown = 0
        if self.round_shown:
            packets.append(build_buff_remove(self.boss['actor'], CLOCK, CLOCK))
            self.round_shown = 0
        if self.open_shown:
            packets.extend(build_buff_remove(self.boss['actor'], b, b) for b in (WINDOW, WEAK))
            self.open_shown = False
        return packets

    def cleanup(self):
        self.closed = True
        return self.clear_phase() + self.opening.clear() + self.realm.clear() + self.final.clear()

    def hit_committed(self):
        return self.clear_phase() if self.saved is None else []

    def snapshot(self):
        state = self.saved
        return dict(kind='yihua_huawuque', title='无缺公子', phase_two=state is not None,
                    remaining=0 if state is None else sum(mask.bit_count() for mask in state['waves'].values()),
                    open_ms=0 if state is None else max(0, state['open_until'] - self.wall_ms()))
