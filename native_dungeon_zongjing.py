"""郡王府二号：枪阵预警、按朝向击飞、箭雨落点复伤。"""
from dataclasses import dataclass
import math
from uuid import uuid4

from native_dungeon_control import HitControl
from native_dungeon_hazard import HazardHit
from native_facing_fact import project
from skill_protocol import build_cast_visual_probe

BOSSES = {10894: 20907213, 10898: 20907032, 10896: 20907132}
# 这两项为对应普通/挑战原AI技能；它们是否会显示枪阵圈，仍待客户端核验。
CARRIER = {10894: 71408, 10898: 71408, 10896: 71409}
FIRST, INTERVAL, WINDUP = 8., 14., 2.
RED, ARROW_INNER, ARROWS, REACH, HEIGHT = 250, 800, 1750, 1750, 240
PUSH, STEP, STAGGER, ARRIVAL = 480, 80, .8, 1.2


def near(point, center, radius):
    return (point[3] == center[3] and abs(point[2]-center[2]) <= HEIGHT
            and math.dist(point[:2], center[:2]) <= radius)


def in_arrows(point, center):
    return near(point, center, ARROWS) and math.dist(point[:2], center[:2]) > ARROW_INNER


@dataclass(frozen=True)
class GunHit(HazardHit):
    kind: str = 'gun'

    @property
    def receipt(self):
        m = self.controller
        return f'zongjing:{m.r.instance}:{m.token}:{self.serial}:{self.kind}'

    def validate(self):
        m = self.controller
        if (m.r.document_mechanics is not m or not m.active()
                or m.serial != self.serial or self.actors != (m.boss['actor'],)
                or not m.contact(self.kind, self.position)):
            raise ValueError('赵宗景枪阵的场次或位置已变化')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        plan = super().quote(defender, incoming=incoming, incoming_modifiers=incoming_modifiers)
        plan['notes'] = ['赵宗景枪阵与箭雨：按本地补充值在真实角色来袭事务中结算。']
        return plan

    def committed(self):
        m = self.controller
        if self.receipt not in m.r.context['casts']:
            raise ValueError('枪阵伤害尚未提交')
        if self.kind == 'gun':
            if m.proposed_landing is not None:
                endpoint, arena = m.proposed_landing
                r = m.r
                record = r.terrain.player_sample_record(r.scene, r.mall.actor, r.context['map_id'], fresh=False)
                if record is not None:
                    m.landing = (endpoint, arena, record['received_at'], r.clock()+ARRIVAL)
        else:
            m.landing = None
        m.proposed_landing = None


class Zongjing:
    def __init__(self, runtime):
        self.r = runtime
        self.boss = runtime.boss
        self.challenge = runtime.context['map_id'] == 10896
        if self.boss['row']['template_id'] != BOSSES[runtime.context['map_id']]:
            raise ValueError('赵宗景首领模板与原资源不符')
        self.carrier = CARRIER[runtime.context['map_id']]
        self.token = uuid4().hex
        self.serial = 0
        self.next_cast = None
        self.cast = self.ground = self.proposed_landing = self.landing = self.ready_path = None

    def active(self):
        r = self.r
        return (r.active() and r.boss is self.boss and self.boss['hp'][0] > 0
                and r.store.state.powers[0][0] > 0)

    def open_stage(self, job, position):
        return None, []

    def inside(self, job, position):
        if job is None:
            return True
        stage = job['stages'][job['index']]
        return not stage['cast_ms'] or self.r.attack_provider.inside_windup(
            stage['skill_id'], self.boss['physical'], position, job['direction'])

    def block(self, job, position, plan):
        return None

    def quote(self, skill, attacker, defender, *, policy, rng, now, **kwargs):
        from native_dungeon_damage import quote_npc_attack
        return quote_npc_attack(skill, attacker, defender, policy=policy, rng=rng,
                                catalog_data=self.r._npc_data(), **kwargs)

    def contact(self, kind, point):
        if kind == 'gun':
            return self.cast is not None and near(point, self.cast['red'], RED)
        if self.landing is None:
            return False
        destination, arena, _, _ = self.landing
        return near(point, destination, 120) and in_arrows(point, arena)

    def holding(self):
        return self.cast is not None or self.landing is not None

    def _cancel_ground(self):
        if self.ground is not None:
            ticket = self.ground[0]
            if self.ground[-1] is None:
                self.r.terrain.cancel_height(ticket)
            self.ground = None

    def _close_cast(self):
        cast, self.cast = self.cast, None
        self._cancel_ground()
        self.proposed_landing = None
        if cast is None:
            return []
        return [build_cast_visual_probe(self.carrier, self.boss['actor'], cast['flow'],
                                        routine=0x200, caster_direction=cast['angle'])]

    def _direction(self, sample):
        scope = (self.r.mall.actor, self.r.context['map_id'], self.r.scene, self.r.instance)
        return project(dict(scope=scope), sample).get('original_native_facing_radians')

    def _request_path(self, point, record, now):
        sample = record['sample']
        direction = self._direction(sample)
        if direction is None:
            return None
        points = [dict(key=f'gun:{self.token}:{self.serial}:{i}',
                       x=round(point[0]+math.cos(direction)*i*STEP),
                       y=round(point[1]+math.sin(direction)*i*STEP), layer=point[3])
                  for i in range(PUSH//STEP+1)]
        ticket = self.r.terrain.request(self.r.scene, self.r.mall.actor,
            self.r.context['map_id'], points, sample['position'][2])
        if ticket is None:
            return None
        return (ticket, points, point, tuple(sample['position']), direction, now+WINDUP+.75, None)

    def _resolved_path(self, point, record, now):
        if record is None:
            return None
        sample = record['sample']
        if self.ground is None:
            self.ground = self._request_path(point, record, now)
            return None
        ticket, points, begin, wire, direction, expiry, answer = self.ground
        facing = self._direction(sample)
        if (facing is None or now > expiry or point[3] != begin[3]
                or math.dist(point[:3], begin[:3]) > 60
                or abs(math.remainder(facing-direction, math.tau)) > math.pi/8):
            self._cancel_ground()
            return None
        if answer is None:
            answer = self.r.terrain.take(ticket)
            if answer is None:
                return None
            self.ground = (*self.ground[:-1], answer)
        if answer.get('scene') != self.r.scene:
            self._cancel_ground()
            return None
        rows = {row['key']: row for row in answer['points'] if row['ok']}
        if answer.get('timeout'):
            self._cancel_ground()
            return None
        path = [tuple(round(v) for v in wire)]
        endpoint = begin
        height = begin[2]
        for i, query in enumerate(points):
            row = rows.get(query['key'])
            if (row is None or (row['x'], row['y'], row.get('layer', query['layer'])) !=
                    (query['x'], query['y'], begin[3])
                    or not all(type(row[k]) in (int,float) and math.isfinite(row[k])
                               for k in ('physical_z','wire_z'))
                    or abs(row['physical_z']-height) > STEP
                    or not all(0 <= value < 2**24 for value in
                               (row['x'], row['y'], round(row['wire_z'])))):
                break
            height = row['physical_z']
            if i:
                path.append((row['x'], row['y'], round(row['wire_z']), begin[3]))
                endpoint = row['x'], row['y'], height, begin[3]
        if len(path) < 2:
            self._cancel_ground()
            return None
        self._cancel_ground()
        return tuple(path), direction, endpoint

    def cleanup(self):
        self.landing = None
        self.next_cast = None
        self.ready_path = None
        return self._close_cast()

    def _begin(self, point, now):
        r = self.r
        arena = self.boss['spawn_physical']
        angle = math.atan2(point[1]-arena[1], point[0]-arena[0])
        self.serial += 1
        self.ready_path = None
        self.cast = dict(arena=arena, red=point, angle=angle, due=now+WINDUP)
        record = r.terrain.player_sample_record(r.scene, r.mall.actor, r.context['map_id'])
        self.ground = None if record is None else self._request_path(point, record, now)
        self.boss['next_attack'] = max(self.boss['next_attack'], now+WINDUP+1.)
        r._cancel_walk_query()
        r.flow = (r.flow+1)&65535
        self.cast['flow'] = r.flow
        r.emit('dungeon_zongjing_gun_warning', instance=r.instance, center=point, radius=RED,
               arrow_center=arena, arrow_radius=ARROWS, due=now+WINDUP)
        return [build_cast_visual_probe(self.carrier, self.boss['actor'], r.flow, routine=0x21,
                                        caster_direction=angle),
                *r._notice('枪阵预警：2秒后击飞，面向场外。若客户端未显示地面红圈，请立即离开当前落点区域。')]

    def _hit(self, kind, p, fraction):
        r = self.r
        damage = round(r.store.state.powers[0][1]*fraction)
        hit = GunHit(self, self.serial, (self.boss['actor'],), p, damage,
                     skill_id=self.carrier, kind=kind)
        self.proposed_landing = None
        return hit, r._attack(p, environment=hit)

    def control_proposal(self, position, incoming, plan):
        """只提议已核验路径；Store 成功后由 GunHit.committed 接收落点。"""
        r = self.r
        if not any(hit['hit'] for hit in plan['hits']) or plan['killed'] or any(
                                 getattr(stage.transition,'modifiers',{}).get('immune_control')
                                 or getattr(stage.transition,'modifiers',{}).get('immune_all')
                                 for stage in incoming.stages):
            return None
        key = (r.instance, id(self.boss), self.carrier, r.flow)
        stagger = HitControl(r.document_control, key, 0, STAGGER, label='枪阵击飞')
        record = r.terrain.player_sample_record(r.scene, r.mall.actor, r.context['map_id'])
        sample = None if record is None else record['sample']
        if sample is None or (*sample['physical_position'], sample['position'][3]) != position:
            return stagger
        if self.ready_path is None:
            return stagger
        path, direction, endpoint = self.ready_path
        arena = self.cast['arena']
        if not in_arrows(position, arena) and in_arrows(endpoint, arena):
            self.proposed_landing = (endpoint, arena)
        return HitControl(r.document_control, key, 0, STAGGER, path, direction, '枪阵击飞')

    def poll(self):
        if not self.active() or not self.boss['aggro']:
            return []
        r = self.r
        now = r.clock()
        if self.landing is not None:
            endpoint, _, sent_at, deadline = self.landing
            if now > deadline:
                self.landing = None
                return []
            arrival = r.terrain.player_sample_record(r.scene, r.mall.actor, r.context['map_id'])
            if arrival is None or arrival['received_at'] <= sent_at:
                return []
            sample = arrival['sample']
            p = (*sample['physical_position'], sample['position'][3])
            if (math.dist(p[:2], endpoint[:2]) > 180 or not self.contact('arrow', p)):
                return []
            hit, packets = self._hit('arrow', p, .24 if self.challenge else .18)
            if hit.receipt in r.context['casts']:
                packets.extend(r._notice('箭雨：被击飞落入箭雨区，受到二次伤害。'))
            return packets
        sample = r._sample()
        if sample is None:
            return []
        p = sample[0]
        if self.cast is not None:
            if now < self.cast['due']:
                return []
            if not self.contact('gun', p):
                packets = []
            else:
                record = r.terrain.player_sample_record(r.scene, r.mall.actor, r.context['map_id'])
                self.ready_path = self._resolved_path(p, record, now)
                if self.ready_path is None and now < self.cast['due']+.75:
                    return []
                hit, packets = self._hit('gun', p, .16 if self.challenge else .12)
                if hit.receipt not in r.context['casts']:
                    return packets
            self.next_cast = now+INTERVAL
            return packets+self._close_cast()
        if self.next_cast is None:
            self.next_cast = now+FIRST
        if (now >= self.next_cast and self.boss['step'] is None
                and self.boss.get('battle_sequence') is None and near(p, self.boss['spawn_physical'], REACH)):
            return self._begin(p, now)
        return []
