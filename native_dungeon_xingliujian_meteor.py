"""星流剑陨星绝杀与七轮星如雨的点名、地面预警和命中。"""
import copy
from dataclasses import dataclass, replace
import math

from native_buff_protocol import build_buff_add, build_buff_remove
from native_career_target_registry import inside_radius, point as physical_point
from native_dungeon_cast_visuals import CastVisuals
from native_dungeon_damage import POLICY, npc_from_node, quote_npc_attack
from native_dungeon_packets import build_npc_stop
from native_dungeon_units import position as npc_position
from native_dungeon_xingliujian_shadow import KEY, RAIN_COUNT, THRESHOLDS
from skill_protocol import build_cast_visual_probe


CAST, LAND, DAMAGE, RED_CIRCLE = 20262031, 20262032, 20262033, 59017
CAST_MS, COOLDOWN_MS = 3000, 40000
CAST_RANGE, RADIUS, HEIGHT = 8500, 1000, 3000
# 原伤害圆柱先判定。报价覆盖圆柱外缘，并沿用职业来袭和防御结算。
DAMAGE_ROWS = {'nodes': {str(DAMAGE): {
    'fields': {'m_eLifeDamageType': 8, 'm_fLifeDamageFactor': 24.0},
    'selection': {'range': math.hypot(RADIUS, HEIGHT)},
    'behavior_id': DAMAGE,
    'original_row_sha256': 'b496f760a410a65f1e6f8797985f872878a743a9045073612fbe3ff9811a8ef0',
}}}


def validate_saved(state):
    if (type(state) is not dict or set(state) != {'ready', 'warning'}
            or type(state['ready']) is not int or state['ready'] < COOLDOWN_MS):
        raise ValueError('星流剑陨星绝杀的调息存档不符')
    warning = state['warning']
    if warning is None:
        return
    if (type(warning) is not dict or set(warning) != {'due', 'origin', 'wire_z'}
            or type(warning['due']) is not int or warning['due'] != state['ready'] - COOLDOWN_MS + CAST_MS
            or type(warning['wire_z']) is not int or not 0 <= warning['wire_z'] < 2**24):
        raise ValueError('星流剑陨星绝杀的落点存档不符')
    physical_point(warning['origin'])


@dataclass(frozen=True)
class MeteorHit:
    controller: object
    warning: dict

    ordinary_skill = skill_id = DAMAGE

    @property
    def source(self):
        return self.controller.owner.boss

    @property
    def actors(self):
        return (self.source['actor'],)

    @property
    def origin(self):
        return tuple(self.warning['origin'])

    @property
    def origin_wire(self):
        x, y, _, layer = self.origin
        return x, y, self.warning['wire_z'], layer

    @property
    def receipt(self):
        return f'xingliujian-meteor:{self.controller.r.instance}:{self.warning["due"]}'

    def validate(self):
        c = self.controller
        if (c.issued is not self or c.r.document_mechanics is not c.owner or c.r.boss is not self.source
                or c.warning is not self.warning or not c.owner.active()):
            raise ValueError('星流剑陨星绝杀的来袭来源已变化')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        self.validate()
        r = self.controller.r
        caster = npc_from_node(self.source, position=self.origin, now=r.clock())
        return quote_npc_attack(DAMAGE, replace(caster, learned_skills=(DAMAGE,)), defender,
                                policy=POLICY, rng=r.rng, catalog_data=DAMAGE_ROWS, aggregate_combo=False,
                                now=r.clock(), incoming=incoming, incoming_modifiers=incoming_modifiers)

    def stage(self, draft, control):
        self.controller.stage_landing(draft)

    def committed(self):
        if self.receipt not in self.controller.r.context['casts']:
            raise ValueError('星流剑陨星绝杀伤害缺少结算记录')


class XingMeteor:
    def __init__(self, owner):
        self.owner, self.r = owner, owner.r
        self.query = self.issued = None
        self.visuals = CastVisuals()

    @property
    def warning(self):
        return self.owner.saved.get('meteor', {}).get('warning')

    @property
    def raining(self):
        state = self.owner.saved
        return 'rain' in state and state['rain'] < RAIN_COUNT

    def ready(self, now):
        boss = self.owner.boss
        if self.raining:
            return boss['aggro']
        hp, maximum = boss['hp']
        shadow = self.owner.shadow.state
        middle = ('rain' not in self.owner.saved and shadow is not None
                  and shadow['tier'] == len(THRESHOLDS) - 1 and shadow['round'] is None
                  and maximum * THRESHOLDS[-1] < hp * 100 <= maximum * THRESHOLDS[-2])
        finale = self.owner.finale
        late = (finale.active() and finale.rotation_open() and not finale.rupture_ready()
                and boss.get('battle_sequence') is None)
        return boss['aggro'] and (middle or late) and now >= self.owner.saved.get('meteor', {}).get('ready', 0)

    def poll(self, now, sample):
        if self.warning is not None:
            if self.raining and not self.visuals.opened and now < self.warning['due']:
                return self.show(self.warning['origin'], self.warning['due'] - now)
            if sample is None or now < self.warning['due']:
                return []
            return self.land(sample[0])
        if self.visuals.opened:
            return self.clear()
        if not self.ready(now):
            self.cancel_ground()
            return []
        if sample is None:
            return []
        r, boss = self.r, self.owner.boss
        position, wire = sample
        if self.query is None:
            if inside_radius(npc_position(boss, r.clock())[0], position, CAST_RANGE):
                x, y, _, layer = position
                ticket = r.terrain.request(r.scene, r.mall.actor, r.context['map_id'],
                                           [dict(key='xing-meteor', x=round(x), y=round(y), layer=layer)],
                                           wire[2])
                if ticket is not None:
                    self.query = ticket, r.clock() + 2
            return []
        ticket, deadline = self.query
        answer = r.terrain.take(ticket)
        if answer is None:
            if r.clock() >= deadline:
                self.cancel_ground()
            return []
        self.query = None
        if not answer['points']:
            return []
        ground, = answer['points']
        if not ground['ok'] or not 0 <= ground['wire_z'] < 2**24:
            return []
        origin = [ground['x'], ground['y'], ground['physical_z'], ground['layer']]
        at, _ = npc_position(boss, r.clock())
        if not inside_radius(at, origin, CAST_RANGE):
            return []
        draft = copy.deepcopy(r.store.state)
        draft.travel['instance'][KEY]['meteor'] = dict(ready=now + COOLDOWN_MS,
            warning=dict(due=now + CAST_MS, origin=origin, wire_z=ground['wire_z']))
        return r._commit(draft) + self.show(origin, CAST_MS)

    def show(self, origin, left):
        r, boss = self.r, self.owner.boss
        at, encoded = npc_position(boss, r.clock())
        r._cancel_walk_query()
        packets = r._interrupt_boss_stage(boss, r.clock())
        boss.update(physical=at, wire=encoded, step=None)
        actor = boss['actor']
        direction = math.atan2(origin[1] - at[1], origin[0] - at[0])
        notice = (f"星如雨第{self.owner.saved['rain'] + 1}/{RAIN_COUNT}轮，不能翻滚，走出落点！"
                  if self.raining else '陨星绝杀，离开落点。')
        return packets + [build_npc_stop(actor, encoded, direction),
                          self.visuals.begin(r, CAST, CAST, actor, routine=0x21, direction=direction),
                          build_buff_add(r.mall.actor, RED_CIRCLE, actor, RED_CIRCLE, left),
                          *r._notice(notice)]

    def stage_landing(self, draft):
        state = draft.travel['instance'][KEY]
        state['meteor']['warning'] = None
        if self.raining:
            state['rain'] += 1

    def land(self, point):
        r = self.r
        warning = self.warning
        if inside_radius(warning['origin'], point, RADIUS, height_cm=HEIGHT):
            self.issued = hit = MeteorHit(self, warning)
            try:
                packets = r._attack(point, environment=hit)
            finally:
                self.issued = None
            if self.warning is not None:
                return packets
        else:
            draft = copy.deepcopy(r.store.state)
            self.stage_landing(draft)
            packets = r._commit(draft)
        r.flow = (r.flow + 1) & 65535
        return [*self.finish(0x400), build_cast_visual_probe(LAND, self.owner.boss['actor'], r.flow,
                                                           routine=0x101, target=r.mall.actor), *packets]

    def finish(self, routine):
        if not self.visuals.opened:
            return []
        return [*self.visuals.end(CAST, routine), build_buff_remove(self.r.mall.actor, RED_CIRCLE, RED_CIRCLE)]

    def cancel_ground(self):
        if self.query is not None:
            self.r.terrain.cancel_height(self.query[0])
            self.query = None

    def clear(self):
        self.cancel_ground()
        return self.finish(0x200)
