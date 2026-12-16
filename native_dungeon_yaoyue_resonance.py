"""万寂希声的环场分身、和鸣与持续伤害。"""
from bisect import bisect_right
import copy
from dataclasses import dataclass, replace
from functools import lru_cache
import hashlib
import itertools
import json
import math
from pathlib import Path

from native_buff_protocol import build_buff_add, build_buff_remove
from native_dungeon_damage import POLICY, quote_npc_attack
from native_dungeon_packets import build_npc_move, build_npc_walk_speed
from native_dungeon_units import position as npc_position
from native_dungeon_yaoyue_frost import in_circle
from native_dungeon_yaoyue_rush import PULSE, PULSE_DAMAGE, PULSE_MS, PULSE_RADIUS
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn
from skill_protocol import build_cast_visual_probe


SUMMON, FAN, ECHO = 20260408, 20260402, 20260426
NORMAL_FIELD = 20260460
NPCS = (20260204, 20260214, 20260215, 20260216)
APPEARANCE, NORMAL_AURA, RUSH_AURA = 57202, 57244, 57224
SPEED, RADIUS, HEIGHT = 100, 9999, 3000
NORMAL_RADIUS = 300
COOLDOWN_MS = 10000
RELAY_DELAYS_MS = (500, 2000, 3000, 4000)
RUSH_SIGNAL_MS = 3500
RUSH_DELAYS_MS = (0, 1200, 2400, 3600)
RUSH_SIGNAL_RADII = (5500, 5500, 5500, 5000)
# 客户端表保留伤害和调息，常态Buff的服务端触发间隔暂按本地每秒一跳。
NORMAL_PERIOD_MS = 1000
SUMMON_OPTION = dict(skill_id=SUMMON, minimum_range=0, maximum_range=9999, cooldown_ms=1000,
                     stages=(dict(skill_id=SUMMON, cast_ms=3000, damaging=False),))
DAMAGE = {'nodes': {
    str(ECHO): {'fields': {'m_eLifeDamageType': 8, 'm_fLifeDamageFactor': 6.0},
                'selection': {'range': math.hypot(RADIUS, HEIGHT)}},
    str(NORMAL_FIELD): {'fields': {'m_eLifeDamageType': 8, 'm_fLifeDamageFactor': 12.0},
                        'selection': {'range': math.hypot(NORMAL_RADIUS, HEIGHT)}},
    **PULSE_DAMAGE['nodes'],
}}
HIT_RADII = {ECHO: RADIUS, NORMAL_FIELD: NORMAL_RADIUS, PULSE: PULSE_RADIUS}
PLACEMENTS = (Path(__file__).parent / 'static/dungeons/reference_mechanics'
              / 'yihua_weiwuya_source_draft_20261201/placements.json')


@lru_cache(maxsize=2)
def routes(map_id):
    points = json.loads(PLACEMENTS.read_bytes())[str(map_id)]['points']
    rows = []
    for slot, template in enumerate(NPCS):
        spawn = next(p for p in points if p.get('NPCID') == str(template))
        path = sorted((p for p in points if p.get('FlockID') == str(90004 + slot)),
                      key=lambda p: int(p['InstanceID']))
        rows.append(tuple((p['InstanceID'], int(p['PosX']), int(p['PosY'])) for p in (spawn, *path)))
    return tuple(rows)


def validate_saved(state):
    keys = {'start', 'ready', 'pending'}
    if (type(state) is not dict or not keys <= set(state) <= keys | {'rush'}
            or type(state['start']) is not int or state['start'] <= 0
            or any(type(state[key]) is not list or len(state[key]) != len(NPCS) for key in ('ready', 'pending'))
            or any(type(at) is not int or at < state['start'] for at in state['ready'])
            or any(due is not None and (type(due) is not int or due < ready)
                   for due, ready in zip(state['pending'], state['ready']))):
        raise ValueError('万寂希声的路线时点或共鸣存档不符')
    if 'rush' in state:
        rush = state['rush']
        if (type(rush) is not dict or set(rush) != {'cast', 'slots'}
                or type(rush['cast']) is not int or rush['cast'] < state['start']):
            raise ValueError('万寂希声的末段调度存档不符')
        slots = rush['slots']
        if slots is not None and (type(slots) is not list
                or any(type(slot) is not int or not 0 <= slot < len(NPCS) for slot in slots)
                or slots != sorted(set(slots))):
            raise ValueError('万寂希声的末段分身范围存档不符')


@dataclass(frozen=True)
class CloneStrike:
    controller: object
    slot: int
    at: int
    due: int
    origin: tuple
    origin_wire: tuple
    skill_id: int

    @property
    def ordinary_skill(self):
        return self.skill_id

    @property
    def source(self):
        return self.controller.nodes[self.slot]

    @property
    def actors(self):
        return (self.source['actor'],)

    @property
    def receipt(self):
        m = self.controller.m
        key = f'yaoyue:{m.r.instance}:{m.saved["attempt"]}:wanji:{self.slot}:{self.due}'
        return key if self.skill_id == ECHO else f'{key}:{self.skill_id}'

    def validate(self):
        owner = self.controller
        if owner.issued is not self or not owner.m.active() or self.due > self.at:
            raise ValueError('万寂希声分身来袭来源或时点不符')
        if self.skill_id == ECHO:
            expected = ECHO, owner.saved['pending'][self.slot]
        else:
            expected = owner.field_tick(self.slot, self.at)
        if expected != (self.skill_id, self.due):
            raise ValueError('万寂希声分身来袭未到结算时点')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        self.validate()
        r = self.controller.r
        caster = replace(r._npc(self.source), position=self.origin, learned_skills=(self.skill_id,))
        plan = quote_npc_attack(self.skill_id, caster, defender, policy=POLICY, rng=r.rng, catalog_data=DAMAGE,
                               aggregate_combo=False, incoming=incoming, incoming_modifiers=incoming_modifiers,
                               now=r.clock())
        plan.update(document_receipt=self.receipt, hazard_actors=self.actors)
        return plan

    def committed(self):
        if self.receipt not in self.controller.r.context['casts']:
            raise ValueError('分身来袭缺少同Store回执')
        if self.skill_id == ECHO:
            self.controller.r.emit('dungeon_yaoyue_resonance', slot=self.slot, receipt=self.receipt,
                                   source=self.actors[0])
        else:
            self.controller.field_seen[self.slot] = self.skill_id, self.due


class YaoyueResonance:
    def __init__(self, mechanic):
        self.m, self.r = mechanic, mechanic.r
        self.paths = {}
        self.queries = {}
        self.nodes = {}
        self.field_seen = {}
        self.issued = None

    @property
    def saved(self):
        return self.m.saved.get('wanji')

    def ready(self, rushing):
        return (len(self.paths) == len(NPCS)
                and (self.saved is None or rushing and 'rush' not in self.saved))

    def prepare_paths(self):
        r = self.r
        wire = self.m.boss['spawn_wire']
        map_id = r.context['map_id']
        for slot, route in enumerate(routes(map_id)):
            if slot in self.paths:
                continue
            request = self.queries.get(slot)
            if request is None:
                points = [dict(key=key, x=x, y=y, layer=wire[3]) for key, x, y in route]
                request = r.terrain.request(r.scene, self.m.actor, map_id, points, wire[2])
                if request is not None:
                    self.queries[slot] = request
                continue
            answer = r.terrain.take(request)
            if answer is None:
                continue
            del self.queries[slot]
            guides = {p['key']: p for p in answer['points'] if p['ok'] and 0 <= p['wire_z'] < 2**24}
            if len(guides) != len(route):
                continue
            ordered = [guides[key] for key, _, _ in (*route, route[1])]
            physical = [(p['x'], p['y'], p['physical_z'], p['layer']) for p in ordered]
            wires = [(p['x'], p['y'], p['wire_z'], p['layer']) for p in ordered]
            times = tuple(itertools.accumulate((math.dist(a[:2], b[:2]) / SPEED
                                                for a, b in zip(physical, physical[1:])), initial=0.))
            self.paths[slot] = physical, wires, times

    def pose(self, slot, now):
        physical, wires, times = self.paths[slot]
        total = max(0., (now - self.saved['start']) / 1000)
        elapsed = total if total < times[-1] else times[1] + (total - times[1]) % (times[-1] - times[1])
        leg = bisect_right(times, elapsed) - 1
        start, end = physical[leg:leg+2]
        u, v = wires[leg:leg+2]
        left, right = times[leg:leg+2]
        fraction = (elapsed - left) / (right - left)
        point = tuple(a + fraction * (b - a) for a, b in zip(start[:3], end[:3])) + (start[3],)
        wire = tuple(round(a + fraction * (b - a)) for a, b in zip(u[:3], v[:3])) + (u[3],)
        ends = round(now + (right - elapsed) * 1000)
        direction = math.atan2(end[1] - start[1], end[0] - start[0])
        return point, wire, v, direction, ends

    def move(self, slot, now):
        point, wire, endpoint, direction, ends = self.pose(slot, now)
        packets = []
        node = self.nodes.get(slot)
        if node is None:
            b, r = self.m.boss, self.r
            identity = f'yaoyue:{r.instance}:{self.m.saved["attempt"]}:wanji:{slot}'
            actor = (2 << 48) | int.from_bytes(hashlib.sha256(identity.encode()).digest()[:6], 'big')
            attributes = dict(b['row']['original_definition']['attributes'], nLevel=155, nMAX_HP=81756700,
                              nSpeed=SPEED, nBattleSpeed=0)
            row = dict(boss_id=3, template_id=NPCS[slot], skills=tuple(HIT_RADII),
                       original_definition=dict(attributes=attributes))
            node = self.nodes[slot] = dict(actor=actor, row=row, hp=(81756700, 81756700), dingli=(20000, 20000),
                                           skill_index=0, enemy=True, visible=True)
            packets += [build_npc_spawn(NpcSpawn(actor, NPCS[slot], *wire[:3], layer=wire[3], direction=direction,
                                                  level=155, hp=node['hp'], camp=9, nature=2)),
                        build_buff_add(actor, APPEARANCE, actor, APPEARANCE, 0, run_forever=True),
                        build_npc_walk_speed(actor, SPEED)]
        node.update(physical=point, wire=wire)
        actor = node['actor']
        aura = self.field(slot, now)[0]
        previous = node.get('aura')
        if previous != aura:
            if previous is not None:
                packets.append(build_buff_remove(actor, previous, previous))
            packets.append(build_buff_add(actor, aura, actor, aura, 0, run_forever=True))
            node['aura'] = aura
        if node.get('ends') != ends and wire != endpoint:
            node['ends'] = ends
            packets.append(build_npc_move(node['actor'], wire, endpoint, direction, speed=SPEED))
        return packets

    def start(self, rushing):
        draft = copy.deepcopy(self.r.store.state)
        now = self.m.wall_ms()
        saved = draft.travel['instance']['yaoyue']
        if 'wanji' not in saved:
            saved['wanji'] = dict(start=now, ready=[now] * len(NPCS), pending=[None] * len(NPCS))
        if rushing:
            saved['wanji']['rush'] = dict(cast=now, slots=None)
        return self.r._commit(draft) + self.poll()

    def dispatch_rush(self, now):
        rush = self.saved.get('rush')
        if rush is None or rush['slots'] is not None or now < rush['cast'] + RUSH_SIGNAL_MS:
            return None
        boss, _ = npc_position(self.m.boss, self.r.clock())
        slots = [slot for slot, radius in enumerate(RUSH_SIGNAL_RADII)
                 if in_circle(boss, self.pose(slot, now)[0], radius)]
        draft = copy.deepcopy(self.r.store.state)
        draft.travel['instance']['yaoyue']['wanji']['rush']['slots'] = slots
        return self.r._commit(draft) + self.poll()

    def field(self, slot, now):
        rush = self.saved.get('rush')
        if rush is not None and rush['slots'] is not None and slot in rush['slots']:
            begins = rush['cast'] + RUSH_SIGNAL_MS + RUSH_DELAYS_MS[slot]
            if now >= begins:
                return RUSH_AURA, PULSE, begins, PULSE_MS
        return NORMAL_AURA, NORMAL_FIELD, self.saved['start'], NORMAL_PERIOD_MS

    def field_tick(self, slot, now):
        _, skill, begins, interval = self.field(slot, now)
        due = now - (now - begins) % interval
        return skill, due if due >= begins + interval else None

    def queue(self, state, slots, now, delays):
        changed = False
        rush = state.get('rush')
        disabled = () if rush is None or rush['slots'] is None else rush['slots']
        for slot in slots:
            if slot not in disabled and state['pending'][slot] is None and state['ready'][slot] <= now:
                state['pending'][slot] = now + delays[slot]
                changed = True
        return changed

    def stage_fan(self, draft, job):
        if not self.nodes:
            return False
        state = draft.travel['instance']['yaoyue']['wanji']
        inside = self.r.attack_provider.inside_windup
        boss = self.m.boss['physical']
        contacts = (slot for slot, node in self.nodes.items() if inside(FAN, boss, node['physical'], job['direction']))
        if not self.queue(state, contacts, self.m.wall_ms(), (0,) * len(NPCS)):
            return False
        ctx = draft.travel['instance']
        receipt = job['mingyu_receipt']
        if receipt not in ctx['casts']:
            ctx['casts'] = (ctx['casts'] + [receipt])[-256:]
        return True

    def fan_missed_player(self, job):
        if not self.nodes:
            return []
        draft = copy.deepcopy(self.r.store.state)
        return self.r._commit(draft) if self.stage_fan(draft, job) else []

    def stage_echo(self, context, strike):
        strike.validate()
        state = context['yaoyue']['wanji']
        state['pending'][strike.slot] = None
        state['ready'][strike.slot] = strike.at + COOLDOWN_MS
        contacts = (slot for slot, node in self.nodes.items() if slot != strike.slot
                    and in_circle(strike.origin, node['physical'], RADIUS))
        self.queue(state, contacts, strike.at, RELAY_DELAYS_MS)

    def poll(self):
        self.prepare_paths()
        if self.saved is None or len(self.paths) != len(NPCS):
            return []
        now = self.m.wall_ms()
        return [packet for slot in range(len(NPCS)) for packet in self.move(slot, now)]

    def release(self, point):
        if not self.nodes:
            return None
        now = self.m.wall_ms()
        switch = self.dispatch_rush(now)
        if switch is not None:
            return switch
        if point is None:
            return self.poll()
        pending = self.saved['pending']
        due = min((at for at in pending if at is not None and at <= now), default=None)
        if due is None:
            for slot in self.nodes:
                skill, tick = self.field_tick(slot, now)
                if tick is None or self.field_seen.get(slot) == (skill, tick):
                    continue
                origin, wire, *_ = self.pose(slot, now)
                if in_circle(origin, point, HIT_RADII[skill]):
                    hit = CloneStrike(self, slot, now, tick, origin, wire, skill)
                    if hit.receipt not in self.r.context['casts']:
                        self.nodes[slot].update(physical=origin, wire=wire)
                        return self.execute(hit, point)
                self.field_seen[slot] = skill, tick
            return None
        for slot, node in self.nodes.items():
            physical, wire, *_ = self.pose(slot, now)
            node.update(physical=physical, wire=wire)
        slot = pending.index(due)
        node = self.nodes[slot]
        return self.execute(CloneStrike(self, slot, now, due, node['physical'], node['wire'], ECHO), point)

    def execute(self, hit, point):
        self.issued = hit
        try:
            if in_circle(hit.origin, point, HIT_RADII[hit.skill_id]):
                return self.r._attack(point, environment=hit)
            return self.miss(hit)
        finally:
            self.issued = None

    def miss(self, hit):
        if hit.skill_id != ECHO:
            self.field_seen[hit.slot] = hit.skill_id, hit.due
            return []
        draft = copy.deepcopy(self.r.store.state)
        ctx = draft.travel['instance']
        self.stage_echo(ctx, hit)
        ctx['casts'] = (ctx['casts'] + [hit.receipt])[-256:]
        packets = self.r._commit(draft)
        self.r.flow = (self.r.flow + 1) & 65535
        hit.committed()
        return [*packets, build_cast_visual_probe(ECHO, hit.actors[0], self.r.flow, routine=0x101)]

    def clear(self):
        for request in self.queries.values():
            self.r.terrain.cancel_height(request)
        self.queries.clear()
        packets = [build_npc_leave(node['actor']) for node in self.nodes.values()]
        self.nodes.clear()
        self.field_seen.clear()
        return packets
