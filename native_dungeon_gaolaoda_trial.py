"""高老大两次杀手任务的过场、目标和击败结算。"""
import copy
import hashlib
import json
import math
import uuid
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

from native_all_dungeon_attacks import inside_npc_shape
from native_buff_protocol import build_buff_add, build_buff_remove
from native_career_target_registry import inside_radius
from native_dungeon_cast_visuals import CastVisuals
from native_dungeon_damage import POLICY, npc_from_node, quote_npc_attack
from native_dungeon_packets import build_unit_powers
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn
from skill_protocol import build_cast_visual_probe


GAO_KEY = 'gaolaoda'
GUARD, BIND, HIDDEN, RESOLVED = 55553, 43219, 60021, 60016
INTRO, RETURN = 20263493, 20263492
SLOT, POINT = 1087, (80599, 137546)
STAR_SLOT, STAR_POINT = 1186, (80928, 137576)
INTRO_MS, RETURN_MS, SHOW_CAST_MS = 3500, 5000, 500
# 出生脚本未给出层数，单人离线按机制表建议的一轮持花量起算。
LOCAL_TARGET_START, TARGET_THRESHOLD, MAX_DESIRE = 30, 50, 100
DISPERSE = 20263020
FIGHT_ENTER_DELAY, THINK_INTERVAL = .2, .1
RANGED, BASIC, SWEEP, LIFT = 340000002, 340000000, 340000030, 340000020
ATTACKS = (SWEEP, LIFT, BASIC, RANGED)
FIGHT_DELAY = {SWEEP: 15., LIFT: 5.}
STAR_RANGED, STAR_BASIC = 20263100, 20263110
METEOR, METEOR_LAND, METEOR_DAMAGE = 20263102, 20263103, 20263104
STAR_FAN, FAN_CHILDREN = 20263106, (20263107, 20263108, 20263109)
STAR_ATTACKS = (STAR_RANGED, 20263101, METEOR, 20263105, STAR_FAN, STAR_BASIC)


@lru_cache(maxsize=1)
def resources():
    file = Path(__file__).parent / 'static/dungeons/duer_gaolaoda_assassination.json'
    data = json.loads(file.read_bytes())
    if data['schema'] != 'gaolaoda-assassination-pc-v1':
        raise ValueError('高老大杀手任务原表版本不符')
    return data


def target_actor(instance, slot=SLOT):
    digest = hashlib.sha256(f'gaolaoda:{instance}:{slot}'.encode()).digest()
    return (2 << 48) | int.from_bytes(digest[:6], 'big')


def discard_target(context, slot):
    actor = target_actor(context['id'], slot)
    context['hp'].pop(str(actor), None)
    if actor in context['dead']:
        context['dead'].remove(actor)


def validate_trial(state, context, slot=SLOT):
    phases = ('intro', 'target', 'return', 'done') if slot == SLOT else ('retreat', 'intro', 'target', 'return', 'done')
    if (type(state) is not dict or set(state) - {'desire'} != {'phase', 'until_ms'}
            or state['phase'] not in phases
            or type(state['until_ms']) is not int or state['until_ms'] < 0
            or bool(state['until_ms']) != (state['phase'] in ('retreat', 'intro', 'return'))):
        raise ValueError('高老大杀手任务存档不符')
    if 'desire' in state:
        layers = state['desire']
        if (type(layers) is not int or not (state['phase'] == 'target' and 1 <= layers <= MAX_DESIRE
                                           or state['phase'] == 'return' and layers == 0)):
            raise ValueError('杀手任务目标欲望层数不符')
    actor = target_actor(context['id'], slot)
    hp = context['hp'].get(str(actor))
    defeated = actor in context['dead']
    if state['phase'] == 'target':
        valid = hp is not None and hp[0] > 0 and not defeated
    elif state['phase'] == 'return' and state.get('desire') != 0:
        valid = hp is not None and hp[0] == 0 and defeated
    else:
        valid = hp is None and not defeated
    if not valid:
        raise ValueError('杀手任务目标气血和结算状态不符')


def attack_reach(shape):
    radius, distance = shape['range'], shape['distanceMax']
    return min(radius, distance) if radius and distance else radius or distance


@dataclass(frozen=True)
class AssassinHit:
    controller: object
    source: dict
    skill_id: int
    direction: float
    receipt: str
    origin: tuple | None = None

    @property
    def ordinary_skill(self):
        return self.skill_id

    @property
    def actors(self):
        return (self.source['actor'],)

    def validate(self):
        c = self.controller
        if (c.attack is not self or c.node is not self.source or c.r.document_mechanics is not c.owner
                or not c.owner.active() or c.saved['phase'] != 'target'):
            raise ValueError('杀手任务目标来袭已经变化')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        self.validate()
        r = self.controller.r
        row = self.controller.attack_data[str(self.skill_id)]
        shape = row['geometry']
        reach = attack_reach(shape)
        caster = npc_from_node(self.source, position=self.origin, now=r.clock())
        factor = 2 if self.controller.layers >= TARGET_THRESHOLD else 1
        caster = replace(caster, learned_skills=(self.skill_id,), outgoing_hp_multiplier=caster.outgoing_hp_multiplier * factor)
        node = dict(fields=row['damage'], selection=dict(range=math.hypot(reach, shape['height'])))
        return quote_npc_attack(self.skill_id, caster, defender, policy=POLICY, rng=r.rng,
                                catalog_data={'nodes': {str(self.skill_id): node}}, now=r.clock(),
                                aggregate_combo=False, incoming=incoming, incoming_modifiers=incoming_modifiers)

    def committed(self):
        if self.receipt not in self.controller.r.context['casts']:
            raise ValueError('杀手任务来袭未结算')


class GaoTrial:
    def __init__(self, owner, *, star=False):
        self.owner, self.r = owner, owner.r
        self.key = 'star' if star else 'trial'
        self.slot, self.point = (STAR_SLOT, STAR_POINT) if star else (SLOT, POINT)
        self.actor = target_actor(self.r.instance, self.slot)
        self.target_data = resources()['star_targets' if star else 'targets'][str(owner.map_id)]
        self.attack_data = resources()['star_attacks' if star else 'attacks']
        self.attack_order = STAR_ATTACKS if star else ATTACKS
        self.node = self.landing = self.attack = None
        self.visuals = CastVisuals()
        self.buffs = set()
        self.intro_shown = self.return_shown = False
        self.due = 0.
        self.ready = {}
        self.fight_at = 0.

    @property
    def saved(self):
        return self.owner.saved.get(self.key)

    @property
    def layers(self):
        # 旧版战斗中存档只保存目标气血。
        return self.saved.get('desire', LOCAL_TARGET_START)

    def pending(self):
        return self.saved is None or self.saved['phase'] != 'done'

    def wall_ms(self):
        return int(self.r.store.wall_clock() * 1000)

    def sync_buffs(self, *ids):
        actor = self.owner.boss['actor']
        buffs = set(ids)
        packets = [build_buff_remove(actor, i, i) for i in sorted(self.buffs - buffs)]
        packets.extend(build_buff_add(actor, i, actor, i, 0, run_forever=True) for i in sorted(buffs - self.buffs))
        self.buffs = buffs
        self.owner.boss['visible'] = HIDDEN not in buffs
        return packets

    def commit_phase(self, phase, until_ms=0):
        r = self.r
        draft = copy.deepcopy(r.store.state)
        context = draft.travel['instance']
        context[GAO_KEY][self.key] = dict(phase=phase, until_ms=until_ms)
        if phase == 'target':
            context[GAO_KEY][self.key]['desire'] = LOCAL_TARGET_START
            attrs = self.target_data['attributes']
            hp = int(attrs['nMAX_HP'])
            context['hp'][str(self.actor)] = [hp, hp]
        elif phase == 'done':
            discard_target(context, self.slot)
        return self.owner.persist(f'{self.key}-{phase}', draft)

    def change_desire(self, layers, desire):
        r = self.r
        if layers:
            committed = self.owner.commit('target-desire', desire=desire, **{self.key: dict(self.saved, desire=layers)})
            if committed is None:
                return None
            return committed + self.owner.desire.sync_layers(self.actor, layers)
        draft = copy.deepcopy(r.store.state)
        context = draft.travel['instance']
        context[GAO_KEY]['desire'] = desire
        context[GAO_KEY][self.key] = dict(phase='return', until_ms=self.wall_ms() + RETURN_MS, desire=0)
        discard_target(context, self.slot)
        packets = self.owner.persist('target-disperse', draft)
        if packets is None:
            return None
        r.flow = (r.flow + 1) & 65535
        packets.append(build_cast_visual_probe(DISPERSE, self.actor, r.flow, routine=0x101))
        packets.extend(self.retire_target())
        packets.extend(self.sync_buffs(GUARD, BIND, RESOLVED))
        return packets + r._notice('杀手目标欲望归零，幻象消散。')

    def stage_death(self, context, node):
        trial = context[GAO_KEY][self.key]
        if trial['phase'] != 'target' or node is not self.node or self.actor in context['dead']:
            raise ValueError('杀手任务目标死亡已结算')
        context['dead'].append(self.actor)
        trial.pop('desire', None)
        trial.update(phase='return', until_ms=self.wall_ms() + RETURN_MS)

    def find_ground(self, now):
        if self.landing is None:
            heights = self.owner.ground(self.key, {self.slot: self.point}, now)
            if heights is not None:
                self.landing = heights[str(self.slot)]
        return self.landing is not None

    def spawn(self):
        r = self.r
        source = self.target_data
        attrs = source['attributes']
        p = self.landing
        wire = p['x'], p['y'], p['wire_z'], p['layer']
        physical = (*wire[:2], p['physical_z'], wire[3])
        hp = tuple(r.context['hp'][str(self.actor)])
        dingli = (int(attrs['nMAX_DINGLI']),) * 2
        row = dict(boss_id=self.slot, template_id=source['template'], name=attrs['szName'], level=int(attrs['nLevel']),
                   max_hp=hp[1], skills=list(map(int, self.attack_data)), original_definition=dict(attributes=attrs))
        self.node = dict(row=row, actor=self.actor, hp=hp, dingli=dingli, physical=physical, wire=wire,
                         spawn_physical=physical, spawn_wire=wire, step=None, visible=True, enemy=True, aggro=True,
                         skill_index=0, target_is_boss=False, owned_facing_radians=0., owned_facing_verified=True,
                         owned_facing_origin='杀手任务目标原生出生朝向')
        self.fight_at = r.clock()
        self.think_at = self.fight_at + FIGHT_ENTER_DELAY
        r.dungeon_units[self.actor] = self.node
        spawn = NpcSpawn(self.actor, source['template'], *wire[:3], layer=wire[3], name=row['name'], level=row['level'],
                         instance_id=self.slot, hp=hp, camp=int(attrs['dwGang']), nature=int(attrs['dwAttitude']))
        return [build_npc_spawn(spawn), build_unit_powers(self.actor, hp=hp, dingli=dingli),
                *(build_buff_add(self.actor, i, self.actor, i, 0, run_forever=True) for i in (2122, 60009, 60040)),
                *self.owner.desire.sync_layers(self.actor, self.layers)]

    def in_attack(self, skill, physical, direction):
        g = self.attack_data[str(skill)]['geometry']
        origin = self.node['physical']
        distance = math.dist(origin[:2], physical[:2])
        if skill in (RANGED, STAR_RANGED) and distance <= 1000:
            return False
        if not g['distanceMin'] <= distance <= attack_reach(g):
            return False
        if g['modelType'] == 1:
            return origin[3] == physical[3] and abs(origin[2] - physical[2]) <= g['height']
        return inside_npc_shape(g, origin, physical, direction)

    def ready_attack(self, skill, physical, direction, now):
        if now < max(self.ready.get(skill, 0), self.fight_at + FIGHT_DELAY.get(skill, 0)):
            return False
        branches = FAN_CHILDREN if skill == STAR_FAN else (skill,)
        return any(self.in_attack(s, physical, direction) for s in branches)

    def finish_attack(self, routine):
        hit, self.attack = self.attack, None
        if hit is not None:
            self.think_at = self.r.clock() + THINK_INTERVAL
        packets = self.visuals.end('attack', routine)
        if hit is not None and hit.skill_id == METEOR_DAMAGE:
            buff = self.attack_data[str(METEOR)]['warning_buff']
            packets.append(build_buff_remove(self.owner.actor, buff, buff))
            if routine == 0x400:
                self.r.flow = (self.r.flow + 1) & 65535
                packets.append(build_cast_visual_probe(METEOR_LAND, self.actor, self.r.flow,
                                                       routine=0x101, target=self.owner.actor))
        return packets

    def poll_attacks(self, physical, now):
        r, node = self.r, self.node
        entry = r.c.active[0].entry_skills
        controlled = entry is not None and entry.controlled(node['actor'])
        if self.attack is not None:
            hit = self.attack
            if controlled:
                return self.finish_attack(0x200)
            if now < self.due:
                return []
            if hit.skill_id == METEOR_DAMAGE:
                shape = self.attack_data[str(METEOR_DAMAGE)]['geometry']
                if not inside_radius(hit.origin, physical, shape['range'], height_cm=shape['height']):
                    return self.finish_attack(0x400)
            elif not self.in_attack(hit.skill_id, physical, hit.direction):
                return self.finish_attack(0x200)
            before = r.store.state
            try:
                packets = r._attack(physical, environment=hit)
            except OSError as error:
                if r.store.state is not before:
                    raise
                r.emit('gaolaoda_store_deferred', instance=r.instance, operation='assassin-hit', reason=str(error))
                return []
            if hit.receipt in r.context['casts']:
                closing = self.finish_attack(0x400)
                return closing + packets if hit.skill_id == METEOR_DAMAGE else packets + closing
            return packets
        if now < self.think_at:
            return []
        x, y = node['physical'][:2]
        heading = math.atan2(physical[1] - y, physical[0] - x)
        root = None if controlled else next((s for s in self.attack_order if self.ready_attack(s, physical, heading, now)), None)
        if root != METEOR:
            self.owner.cancel_ground('star-meteor')
        if root is None:
            return []
        skill = root
        origin = None
        packets = []
        if root == METEOR:
            ground = self.owner.ground('star-meteor', {'point': (round(physical[0]), round(physical[1]))}, now)
            if ground is None:
                return []
            p = ground['point']
            origin = (p['x'], p['y'], p['physical_z'], p['layer'])
            if not self.in_attack(METEOR, origin, heading):
                return []
            heading = math.atan2(origin[1] - y, origin[0] - x)
            row = self.attack_data[str(METEOR)]
            buff = row['warning_buff']
            packets.append(build_buff_add(self.owner.actor, buff, self.actor, buff, row['warning_ms']))
            packets.extend(r._notice('陨星绝杀，离开落点。'))
            skill = METEOR_DAMAGE
        elif root == STAR_FAN:
            roll = r.rng.randrange(101)
            skill = FAN_CHILDREN[0 if roll <= 33 else 1 if roll <= 66 else 2]
            r.flow = (r.flow + 1) & 65535
            packets.append(build_cast_visual_probe(root, self.actor, r.flow, routine=0x101))
        node['owned_facing_radians'] = heading
        cast = METEOR if root == METEOR else skill
        row = self.attack_data[str(cast)]
        self.attack = AssassinHit(self, node, skill, heading, f'gaolaoda:assassin:{r.instance}:{uuid.uuid4().hex}', origin)
        self.ready[root] = now + self.attack_data[str(root)]['cd_ms'] / 1000
        self.due = now + row['windup_ms'] / 1000
        if self.due == now:
            return packets + self.poll_attacks(physical, now)
        return packets + [self.visuals.begin(r, 'attack', cast, self.actor, routine=0x21, direction=heading)]

    def retire_target(self):
        packets = self.finish_attack(0x200)
        if self.slot == STAR_SLOT:
            self.owner.cancel_ground('star-meteor')
        if self.node is not None:
            packets.extend(self.owner.desire.sync_layers(self.actor, 0))
            self.r.dungeon_units.pop(self.actor)
            self.node = None
            packets.append(build_npc_leave(self.actor))
        return packets

    def poll(self, physical, now):
        r, boss = self.r, self.owner.boss['actor']
        wall = self.wall_ms()
        packets = []
        if self.saved is None:
            committed = self.commit_phase('intro', wall + INTRO_MS)
            if committed is None:
                return []
            packets.extend(committed)
        state = self.saved
        phase, until = state['phase'], state['until_ms']
        if phase == 'intro':
            packets.extend(self.sync_buffs(GUARD, BIND))
            if not self.intro_shown and wall < until:
                self.intro_shown = True
                packets.append(self.visuals.begin(r, INTRO, INTRO, boss, routine=0x21))
            grounded = self.find_ground(now)
            if wall < until:
                return packets
            packets.extend(self.visuals.end(INTRO, 0x400))
            packets.extend(self.sync_buffs(GUARD, BIND, HIDDEN))
            if not grounded or (committed := self.commit_phase('target')) is None:
                return packets
            packets.extend(committed)
            name = '星流剑' if self.slot == STAR_SLOT else '杀手任务目标'
            packets.extend(r._notice(f'击败{name}，或持花使其欲望降至零。'))
            phase = 'target'
        if phase == 'target':
            packets.extend(self.sync_buffs(GUARD, BIND, HIDDEN))
            if self.node is None:
                if not self.find_ground(now):
                    return packets
                return packets + self.spawn()
            return packets + self.poll_attacks(physical, now)
        if phase == 'return':
            packets.extend(self.retire_target())
            packets.extend(self.sync_buffs(GUARD, BIND, RESOLVED))
            start = until - RETURN_MS
            if wall >= start + SHOW_CAST_MS and not self.return_shown and wall < until:
                self.return_shown = True
                packets.append(self.visuals.begin(r, RETURN, RETURN, boss, routine=0x21))
            if wall >= until and (committed := self.commit_phase('done')) is not None:
                packets.extend([*committed, *self.visuals.end(RETURN, 0x400), *self.sync_buffs()])
        return packets

    def cleanup(self):
        return self.retire_target() + self.visuals.clear() + self.sync_buffs()
