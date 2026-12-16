"""渡厄快活林第四场律总管、暗器机关、崩鹫、萧无怠与背水一战。"""
import copy
import hashlib
import json
import math
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

from native_all_dungeon_attacks import inside_npc_shape
from native_buff_protocol import build_buff_add, build_buff_update
from native_dungeon_cast_visuals import CastVisuals
from native_dungeon_damage import POLICY, npc_from_node, quote_npc_attack
from native_dungeon_packets import build_npc_stop, build_unit_powers
from native_dungeon_units import position as unit_position
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn
from skill_protocol import build_cast_visual_probe


KEY = 'lvxiangchuan'
BOSSES = {202590: 20262701, 202591: 20262301}
# 单人离线按地图原点位从西侧依次拆除，挑战增加东南侧一处。
SLOTS = {202590: (1001, 1003, 1002, 1004), 202591: (1001, 1003, 1005, 1002, 1004)}
MIST_TARGETS = (1027, 3027)
SAVED_SLOTS = {202590: SLOTS[202590], 202591: SLOTS[202591] + MIST_TARGETS}
XIAO_THRESHOLD, LAST_THRESHOLD = 59, 54
FINAL_PHASES = ('guard', 'mines', 'final', 'mirrors', 'weak', 'finish')
HALF = {202590: 20263695, 202591: 20263624}
BLAST, COUNTDOWN, BIRTH = 20263537, 60655, 20263693
PREPARE, RETURN, JUMP, LAND = 20263664, 20263517, 20263518, 20263519
THRESHOLD, FIRST_MS, DELAY_MS = 94, 10000, 100


@lru_cache(maxsize=1)
def resources():
    data = json.loads((Path(__file__).parent / 'static/dungeons/duer_lvxiangchuan_boxes.json').read_bytes())
    if data['schema'] != 'duer-lvxiangchuan-boxes-pc-v4':
        raise ValueError('律总管暗器机关原表版本不符')
    return data


def box_actor(instance, slot):
    digest = hashlib.sha256(f'{KEY}:{instance}:{slot}'.encode()).digest()
    return (2 << 48) | int.from_bytes(digest[:6], 'big')


def discard_units(context):
    for slot in SAVED_SLOTS[context['map_id']]:
        actor = box_actor(context['id'], slot)
        context['hp'].pop(str(actor), None)
        if actor in context['dead']:
            context['dead'].remove(actor)


def validate_saved(context):
    state, mid = context[KEY], context['map_id']
    if mid not in BOSSES or type(state) is not dict:
        raise ValueError('律总管话本与阶段不符')
    phase = state.get('phase')
    fields = {'return': {'phase', 'until_ms'}, 'boxes': {'phase', 'start_ms', 'pending'},
              'done': {'phase'}, 'cleared': {'phase'}, 'assist': {'phase', 'until_ms'}, 'xiao_done': {'phase'}}
    if phase == 'charge':
        from native_dungeon_lvxiangchuan_charge import validate_charge
        validate_charge(state, mid)
    elif phase == 'mist':
        from native_dungeon_lvxiangchuan_mist import validate_mist
        validate_mist(context)
    elif phase in FINAL_PHASES:
        from native_dungeon_lvxiangchuan_final import validate_final
        validate_final(state, mid)
    elif type(phase) is not str or phase not in fields or set(state) != fields[phase]:
        raise ValueError('律总管暗器机关阶段不符')
    if phase in ('return', 'assist') and (type(state['until_ms']) is not int or state['until_ms'] < 0):
        raise ValueError('律总管回中或萧无怠助阵时刻不符')
    if phase != 'mist' and any(str(box_actor(context['id'], slot)) in context['hp'] for slot in MIST_TARGETS):
        raise ValueError('萧无怠离场后仍有气血记录')
    if phase == 'boxes':
        pending = state['pending']
        if (type(state['start_ms']) is not int or state['start_ms'] < 0
                or type(pending) is not dict or not pending.keys() <= set(map(str, SLOTS[mid]))
                or any(v not in ('early', 'timeout') for v in pending.values())):
            raise ValueError('律总管机关倒计时或引爆记录不符')
    for slot in SLOTS[mid]:
        actor = box_actor(context['id'], slot)
        hp = context['hp'].get(str(actor))
        dead = actor in context['dead']
        if phase == 'boxes':
            if (hp is None or hp[1] != int(resources()['boxes'][str(mid)]['attributes']['nMAX_HP'])
                    or dead != (hp[0] == 0) or str(slot) in pending and not dead):
                raise ValueError('律总管机关气血与拆除进度不符')
        elif hp is not None or dead:
            raise ValueError('律总管机关清场后仍有记录')


@dataclass(frozen=True)
class LvHit:
    controller: object
    slot: int
    skill_id: int
    direction: float
    receipt: str
    after: dict | None = None

    @property
    def uses_prop(self):
        return self.after is not None and self.after['phase'] in ('charge', 'mines')

    @property
    def source(self):
        if self.after is None:
            return self.controller.boss
        m = self.controller
        return {'charge': m.charge, 'mist': m.mist, 'mines': m.final}[self.after['phase']].nodes[self.slot]

    @property
    def ordinary_skill(self):
        return self.skill_id

    @property
    def actors(self):
        return (self.controller.actors[self.slot] if self.after is None else self.source['actor'],)

    def validate(self):
        m = self.controller
        if (m.issued is not self or m.r.document_mechanics is not m or m.r.boss is not m.boss
                or not m.active() or m.saved['phase'] != ('boxes' if self.after is None else self.after['phase'])):
            raise ValueError('律总管阶段伤害来源已变化')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        self.validate()
        m = self.controller
        row = resources()['skills'][str(self.skill_id)]
        shape = m.charge.shape if self.after is not None and self.after['phase'] == 'charge' else row['geometry']
        caster = npc_from_node(self.source, now=m.r.clock())
        if self.after is not None and self.after['phase'] == 'mist' and self.after['outcome'] == 'search':
            caster = replace(caster, outgoing_hp_multiplier=.05)
        node = dict(fields=row['damage'], selection=dict(range=math.hypot(shape['range'], shape['height'])))
        return quote_npc_attack(self.skill_id, replace(caster, learned_skills=(self.skill_id,)), defender,
                                policy=POLICY, rng=m.r.rng, now=m.r.clock(), aggregate_combo=False,
                                catalog_data={'nodes': {str(self.skill_id): node}}, incoming=incoming,
                                incoming_modifiers=incoming_modifiers)

    def stage(self, draft, control):
        context = draft.travel['instance']
        if self.after is not None:
            context[KEY] = self.after
            return
        actor = self.controller.actors[self.slot]
        if actor not in context['dead']:
            context['hp'][str(actor)][0] = 0
            context['dead'].append(actor)
        context[KEY]['pending'].pop(str(self.slot), None)

    def committed(self):
        if self.receipt not in self.controller.r.context['casts']:
            raise ValueError('律总管阶段伤害缺少结算记录')


class LvXiangChuan:
    def __init__(self, runtime):
        self.r, self.boss = runtime, runtime.boss
        self.mid = runtime.context['map_id']
        self.slots = SLOTS[self.mid]
        self.actors = {s: box_actor(runtime.instance, s) for s in self.slots}
        self.template = resources()['boxes'][str(self.mid)]
        self.maximum = int(self.template['attributes']['nMAX_HP'])
        # 原服各盒秒数未取得。按两档半场技能的原读条等距排期。
        self.interval = resources()['skills'][str(HALF[self.mid])]['windup_ms']
        self.return_ms = int(resources()['skills'][str(LAND)]['group_param'])
        self.jump_ms = int(resources()['skills'][str(JUMP)]['group_param'])
        self.started = self.query = self.ground = self.issued = None
        self.nodes, self.shown = {}, {}
        self.visuals = CastVisuals()
        self.jumped = self.arrived = False
        from native_dungeon_lvxiangchuan_charge import BengJiu
        self.charge = BengJiu(self)
        from native_dungeon_lvxiangchuan_mist import XiaoWuDai
        self.mist = XiaoWuDai(self)
        from native_dungeon_lvxiangchuan_final import LastStand
        self.final = LastStand(self)

    @property
    def saved(self):
        return self.r.context.get(KEY)

    def active(self):
        return self.r.active() and self.boss['hp'][0] > 0 and self.r.store.state.powers[0][0] > 0

    def wall_ms(self):
        return int(self.r.store.wall_clock() * 1000)

    def deadline(self, slot):
        return self.saved['start_ms'] + (self.slots.index(slot) + 1) * self.interval

    def snapshot(self):
        return dict(stage=self.saved, boxes={s: self.shown[s] for s in self.nodes if s in self.shown})

    def project(self, combatant):
        if self.saved is not None and self.saved['phase'] in ('cleared', 'mist', 'assist', 'xiao_done'):
            return self.mist.project(combatant)
        if combatant.actor_id != self.boss['actor']:
            return combatant
        if self.saved is not None and self.saved['phase'] in ('done', 'charge'):
            return self.charge.project(combatant)
        if self.saved is not None and self.saved['phase'] in FINAL_PHASES:
            return self.final.project(combatant)
        return replace(combatant, hp_floor=min(combatant.hp, combatant.max_hp * THRESHOLD // 100))

    def stage_boundary(self, draft):
        context = draft.travel['instance']
        if context is None or context['id'] != self.r.instance or KEY not in context:
            return
        if draft.powers[0][0] <= 0 or self.boss['actor'] in context['dead']:
            discard_units(context)
            del context[KEY]
        elif context[KEY]['phase'] == 'mist':
            self.mist.stage_hits(context)

    def stage_death(self, context, node):
        slot = node['row']['boss_id']
        if self.nodes.get(slot) is not node or node['actor'] in context['dead']:
            raise ValueError('律总管机关已拆除或更换')
        # 同次范围攻击以出手前尚存的最短倒计时为准，不依赖命中列表顺序。
        first = next(s for s, a in self.actors.items() if a not in self.r.context['dead'])
        context['dead'].append(node['actor'])
        if self.wall_ms() >= self.deadline(slot):
            context[KEY]['pending'][str(slot)] = 'timeout'
        elif slot != first:
            context[KEY]['pending'][str(slot)] = 'early'

    def cast(self, skill, actor, direction=0.):
        self.r.flow = (self.r.flow + 1) & 65535
        return build_cast_visual_probe(skill, actor, self.r.flow, routine=0x101, caster_direction=direction)

    def enter_phase(self, phase, wall):
        draft = copy.deepcopy(self.r.store.state)
        ctx = draft.travel['instance']
        state = ctx[KEY] = dict(phase=phase)
        if phase == 'return':
            state['until_ms'] = wall + DELAY_MS + self.return_ms
        elif phase == 'boxes':
            state.update(start_ms=wall, pending={})
            for actor in self.actors.values():
                ctx['hp'][str(actor)] = [self.maximum, self.maximum]
        else:
            discard_units(ctx)
        return self.r._commit(draft)

    def take_ground(self, now, coordinates):
        r = self.r
        if self.ground is not None and all(k in self.ground and
                (self.ground[k]['x'], self.ground[k]['y']) == tuple(xy) for k, xy in coordinates.items()):
            return self.ground
        if self.query is None:
            _, _, z, layer = self.boss['spawn_wire']
            points = [dict(key=str(slot), x=x, y=y, layer=layer) for slot, (x, y) in coordinates.items()]
            ticket = r.terrain.request(r.scene, r.mall.actor, self.mid, points, z)
            if ticket is not None:
                self.query = ticket, now + 3
            return
        ticket, deadline = self.query
        reply = r.terrain.take(ticket)
        if reply is None:
            if now >= deadline:
                r.terrain.cancel_height(ticket)
                self.query = None
            return
        self.query = None
        points = {int(p['key']): p for p in reply['points'] if p['ok'] and 0 <= p['wire_z'] < 2**24}
        if points.keys() >= coordinates.keys():
            self.ground = points
            return points

    def combat_node(self, slot, p, actor, template, *, prop=False):
        attrs = template['attributes']
        wire = p['x'], p['y'], p['wire_z'], p['layer']
        physical = (*wire[:2], p['physical_z'], wire[3])
        hp = (int(attrs['nMAX_HP']),) * 2 if prop else tuple(self.r.context['hp'][str(actor)])
        dingli = (int(attrs['nMAX_DINGLI']),) * 2
        row = dict(boss_id=slot, template_id=template['template'], name=attrs['szName'],
                   level=int(attrs['nLevel']), max_hp=hp[1], skills=[], original_definition=dict(attributes=attrs))
        node = dict(row=row, actor=actor, hp=hp, dingli=dingli, physical=physical, wire=wire,
                    spawn_physical=physical, spawn_wire=wire, step=None, visible=True, enemy=True, aggro=not prop,
                    skill_index=0, target_is_boss=False, owned_facing_radians=0., owned_facing_verified=True,
                    owned_facing_origin='律总管附属单位出生朝向')
        npc = NpcSpawn(actor, row['template_id'], *wire[:3], layer=wire[3], name=row['name'], level=row['level'],
                       instance_id=slot, hp=hp, camp=int(attrs['dwGang']), nature=int(attrs['dwAttitude']))
        return node, [build_npc_spawn(npc), build_unit_powers(actor, hp=hp, dingli=dingli)]

    def spawn(self, slot):
        actor = self.actors[slot]
        node, packets = self.combat_node(slot, self.ground[slot], actor, self.template)
        self.nodes[slot] = self.r.dungeon_units[actor] = node
        return [*packets,
                *(build_buff_add(actor, i, actor, i, 0, run_forever=True) for i in (60656, 2122, 60516)),
                self.cast(BIRTH, actor), build_buff_add(actor, 2307, actor, 2307, 0, run_forever=True)]

    def retire(self, slot, *, send_leave=True):
        if slot not in self.nodes:
            return []
        actor = self.nodes.pop(slot)['actor']
        self.r.dungeon_units.pop(actor)
        self.shown.pop(slot, None)
        return [build_npc_leave(actor)] if send_leave else []

    def sync_timer(self, slot, left):
        actor = self.actors[slot]
        layers = (left + 999) // 1000
        if self.shown.get(slot) == layers:
            return []
        fresh = slot not in self.shown
        self.shown[slot] = layers
        if fresh:
            return [build_buff_add(actor, COUNTDOWN, actor, COUNTDOWN, left, layers=layers)]
        return [build_buff_update(actor, COUNTDOWN, COUNTDOWN, left, layers=layers)]

    def explode(self, slot, reason, physical):
        r = self.r
        skill = HALF[self.mid] if reason == 'early' else BLAST
        x, y = resources()['points'][str(slot)]
        origin = self.boss['spawn_physical']
        direction = math.atan2(y - origin[1], x - origin[0])
        receipt = f'lv-box:{self.saved["start_ms"]}:{slot}:{reason}'
        hit = LvHit(self, slot, skill, direction, receipt)
        shape = resources()['skills'][str(skill)]['geometry']
        if inside_npc_shape(shape, origin, physical, direction):
            self.issued = hit
            try:
                packets = r._attack(physical, environment=hit)
            finally:
                self.issued = None
            if receipt not in r.context['casts']:
                return packets
        else:
            draft = copy.deepcopy(r.store.state)
            hit.stage(draft, None)
            ctx = draft.travel['instance']
            ctx['casts'] = (ctx['casts'] + [receipt])[-256:]
            packets = r._commit(draft) + [self.cast(skill, self.boss['actor'], direction)]
        info = '拆除顺序错误，机关提前引爆半场。' if reason == 'early' else '机关倒计时结束，全场引爆。'
        return packets + self.retire(slot) + r._notice(info)

    def poll_boxes(self, physical, wall, now):
        r = self.r
        packets = []
        for slot, actor in self.actors.items():
            reason = self.saved['pending'].get(str(slot))
            if reason is None and actor not in r.context['dead'] and wall >= self.deadline(slot):
                reason = 'timeout'
            if reason:
                return self.explode(slot, reason, physical)
        live = [slot for slot, actor in self.actors.items() if actor not in r.context['dead']]
        if not live:
            packets.extend(self.enter_phase('done', wall))
            return packets + self.cleanup() + r._notice('暗器机关已清场，继续攻击律总管。')
        # 重进时先结算待引爆和过期的机关，仅存活机关的出生需要地面。
        if self.take_ground(now, {s: resources()['points'][str(s)] for s in live}) is None:
            return packets
        if not self.nodes:
            packets.extend(r._notice(f'场上有{len(live)}个暗器机关，先拆倒计时最短的。'))
        for slot, actor in self.actors.items():
            if actor in r.context['dead']:
                packets.extend(self.retire(slot))
            else:
                if slot not in self.nodes:
                    packets.extend(self.spawn(slot))
                packets.extend(self.sync_timer(slot, self.deadline(slot) - wall))
        return packets

    def poll(self, physical, now):
        r, boss = self.r, self.boss
        if not self.active() or not boss['aggro']:
            return None
        wall = self.wall_ms()
        if self.started is None:
            self.started = wall
        packets = []
        before = r.store.state
        try:
            if self.saved is not None and self.saved['phase'] in ('done', 'charge'):
                return self.charge.poll(physical, wall, now)
            if self.saved is not None and self.saved['phase'] in FINAL_PHASES:
                return self.final.poll(physical, wall, now)
            if self.saved is not None and self.saved['phase'] in ('cleared', 'mist', 'assist', 'xiao_done'):
                if (self.saved['phase'] in ('assist', 'xiao_done')
                        and boss['hp'][0] <= boss['hp'][1] * LAST_THRESHOLD // 100):
                    return self.final.start(wall)
                return self.mist.poll(physical, wall, now)
            if self.saved is None:
                hp, maximum = boss['hp']
                if hp > maximum * THRESHOLD // 100 and wall - self.started < FIRST_MS:
                    return None
                packets.extend(self.enter_phase('return', wall))
                r._cancel_walk_query()
                at, wire = unit_position(boss, now)
                boss.update(physical=at, wire=wire, step=None)
                packets.extend(r._interrupt_boss_stage(boss, now))
                packets.extend([build_npc_stop(boss['actor'], wire, 0.), self.cast(PREPARE, boss['actor'])])
            if self.saved['phase'] == 'return':
                ground = self.take_ground(now, {s: resources()['points'][str(s)] for s in self.slots})
                left = self.saved['until_ms'] - wall
                if 0 < left <= self.return_ms and RETURN not in self.visuals.opened:
                    packets.append(self.visuals.begin(r, RETURN, RETURN, boss['actor'], routine=0x21))
                if 0 < left <= self.return_ms - self.jump_ms and not self.jumped:
                    packets.append(self.cast(JUMP, boss['actor']))
                    self.jumped = True
                if left > 0 or ground is None:
                    return packets
                packets.extend(self.enter_phase('boxes', wall))
                packets.extend(self.visuals.end(RETURN, 0x400))
                packets.append(self.cast(LAND, boss['actor']))
            if not self.arrived:
                boss.update(physical=boss['spawn_physical'], wire=boss['spawn_wire'], step=None)
                self.arrived = True
                packets.append(build_npc_stop(boss['actor'], boss['wire'], 0.))
            return packets + self.poll_boxes(physical, wall, now)
        except OSError as error:
            if r.store.state is not before:
                raise
            r.emit('lvxiangchuan_store_deferred', instance=r.instance, reason=str(error))
            return packets

    def open_stage(self, job, position):
        return None, []

    def inside(self, job, position):
        return None

    def block(self, job, position, plan):
        return None

    def cleanup(self, *, send_leave=True):
        if self.query is not None:
            self.r.terrain.cancel_height(self.query[0])
            self.query = None
        self.ground = None
        packets = self.visuals.clear() + self.charge.cleanup() + self.mist.cleanup(send_leave=send_leave)
        packets.extend(self.final.cleanup())
        for slot in tuple(self.nodes):
            packets.extend(self.retire(slot, send_leave=send_leave))
        return packets
