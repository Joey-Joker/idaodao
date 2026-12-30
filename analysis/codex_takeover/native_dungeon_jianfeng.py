"""Offline reconstruction of Jianfeng's documented Junwangfu mechanics."""
from dataclasses import dataclass
import math
from uuid import uuid4

from native_dungeon_packets import build_npc_move, build_npc_walk_speed, build_unit_powers
from skill_protocol import build_cast_visual_probe

TEMPLATES = {10894: 20907211, 10898: 20907030, 10896: 20907130}
FLY_SKILLS = {10894: 72427, 10898: 72427, 10896: 72428}
SWEEP_SKILLS = {10894: 73786, 10898: 72423, 10896: 72424}
FULL_SCREEN_DAMAGE = 0.70
SWEEP_RADII = (400, 800, 1200)
SWEEP_DAMAGE = (0.05, 0.08, 0.12)
SCAR_RADIUS = 180
SCAR_DAMAGE = 0.06
BREAK_WINDOW = 8.0
SWEEP_GAP = 0.55
FLY_CAST = 0.7
SCAR_DURATION = 4.0
SCAR_INTERVAL = 1.0


def _point_segment_distance(point, start, end):
    dx, dy = end[0] - start[0], end[1] - start[1]
    length_squared = dx * dx + dy * dy
    if length_squared == 0:
        return math.hypot(point[0] - start[0], point[1] - start[1])
    ratio = max(0.0, min(1.0, ((point[0] - start[0]) * dx + (point[1] - start[1]) * dy) / length_squared))
    return math.hypot(point[0] - (start[0] + ratio * dx), point[1] - (start[1] + ratio * dy))


@dataclass(frozen=True)
class JianfengHit:
    controller: object
    serial: int
    actors: tuple
    position: tuple
    damage: int
    skill_id: int

    @property
    def source(self):
        return self.controller.boss

    @property
    def ordinary_skill(self):
        return 0

    @property
    def receipt(self):
        r = self.controller.r
        return f'jianfeng:{r.instance}:{self.controller.token}:{self.serial}'

    def validate(self):
        c = self.controller
        r = c.r
        if r.document_mechanics is not c or r.boss is not c.boss or c.serial + 1 != self.serial:
            raise ValueError('剑锋机制伤害来源已变化')
        if not r.active() or self.source['hp'][0] <= 0 or r.store.state.powers[0][0] <= 0:
            raise ValueError('剑锋机制战斗已结束')
        if tuple(c.contacts(self.position)) != self.actors:
            raise ValueError('剑锋机制接触范围已变化')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        self.validate()
        hp = (defender.hp, defender.max_hp)
        dp = (defender.dingli, defender.max_dingli)
        damage = min(hp[0], self.damage)
        after = (hp[0] - damage, hp[1])
        return dict(policy='offline-document-hazard-v1', environmental=True,
            original_server_formula=False, caster=self.source['actor'], target=defender.actor_id,
            skill_id=self.skill_id, expected_hp=hp, new_hp=after, expected_dingli=dp,
            new_dingli=dp, damage=damage, incoming_damage=self.damage, incoming_complete=True,
            incoming_quote_mode=incoming, dingli_damage=0, killed=after[0] == 0,
            non_damaging=False, hits=[dict(skill_id=self.skill_id, hit=True, blocked=False,
                critical=False, hit_chance=1., block_chance=0., incoming_damage=self.damage,
                damage=damage, new_hp=after[0], new_dingli=dp[0], dingli_damage=0)],
            document_receipt=self.receipt, hazard_actors=self.actors,
            notes=['剑锋招式无完整伤害公式；按离线补足值结算。'])

    def committed(self):
        if self.receipt not in self.controller.r.context['casts']:
            raise ValueError('剑锋机制伤害尚未提交')
        self.controller.serial = self.serial


class Jianfeng:
    def __init__(self, runtime):
        self.r = runtime
        self.boss = runtime.boss
        self.map_id = runtime.context['map_id']
        if (self.boss['row']['boss_id'], self.boss['row']['template_id']) != (1, TEMPLATES[self.map_id]):
            raise ValueError('剑锋机制遭遇映射不符')
        self.challenge = self.map_id == 10896
        self.fly_skill = FLY_SKILLS[self.map_id]
        self.sweep_skill = SWEEP_SKILLS[self.map_id]
        self.token = uuid4().hex
        self.serial = 0
        self.started = None
        self.mode = 'idle'
        self.ready = None
        self.event = None
        self.cast_skill = None
        self.cast_flow = None
        self.cast_direction = 0.0
        self.due = 0.0
        self.hit_radius = None
        self.sweep_index = 0
        self.scar = None
        self.scar_until = 0.0
        self.next_damage = 0.0

    def open_stage(self, job, position):
        return None, []

    def inside(self, job, position):
        return None

    def block(self, job, position, plan):
        return None

    def active(self):
        r = self.r
        return r.active() and r.boss is self.boss and self.boss['hp'][0] > 0

    def _schedule(self, now):
        if self.ready is not None:
            return
        self.started = now
        self.ready = {
            'break': now + 10.0,
            'fly': now + 18.0,
            'sweep': now + 26.0,
        }

    def _cooldown(self, event):
        if event == 'break':
            return 20.0 if self.challenge else 35.0
        if event == 'fly':
            return 40.0
        return 20.0 if self.challenge else 30.0

    def _notice(self, text):
        return self.r._notice('剑锋：' + text)

    def _visual(self, skill_id, direction=None, *, routine=0x21):
        if routine in (0x200, 0x400):
            flow = self.cast_flow
        else:
            self.r.flow = (self.r.flow + 1) & 65535
            flow = self.cast_flow = self.r.flow
        return build_cast_visual_probe(skill_id, self.boss['actor'], flow,
            routine=routine, caster_direction=self.cast_direction if direction is None else direction)

    def cleanup(self):
        packets = []
        if self.cast_skill is not None:
            packets.append(self._visual(self.cast_skill, routine=0x200))
        self.mode = 'idle'
        self.cast_skill = None
        self.cast_flow = None
        self.scar = None
        return packets

    def _player(self):
        return self.r._sample()

    def _inside_sweep(self, position):
        origin = self.boss['physical']
        return (position[3] == origin[3] and abs(position[2] - origin[2]) <= 300
            and math.hypot(position[0] - origin[0], position[1] - origin[1]) <= self.hit_radius)

    def _inside_scar(self, position):
        if self.scar is None or position[3] != self.scar[0][3]:
            return False
        if abs(position[2] - self.scar[0][2]) > 300:
            return False
        return _point_segment_distance(position, self.scar[0], self.scar[1]) <= SCAR_RADIUS

    def contacts(self, position):
        if not self.active() or self.r.store.state.powers[0][0] <= 0:
            return ()
        layer = self.boss['physical'][3]
        if self.mode == 'break_fail':
            return (self.r.mall.actor,)
        if position[3] != layer:
            return ()
        if self.mode == 'sweep' and self.hit_radius is not None and self._inside_sweep(position):
            return (self.r.mall.actor,)
        if self.mode == 'scar' and self.r.clock() <= self.scar_until and self._inside_scar(position):
            return (self.r.mall.actor,)
        return ()

    def _hit(self, position, damage_ratio, skill_id):
        actors = self.contacts(position)
        if not actors:
            return []
        serial = self.serial + 1
        hit = JianfengHit(self, serial, actors, tuple(position),
            max(1, round(self.r.store.state.powers[0][1] * damage_ratio)), skill_id)
        return self.r._attack(position, environment=hit)

    def _begin_break(self, now):
        self.mode = 'break'
        self.event = 'break'
        self.due = now + BREAK_WINDOW
        self.cast_skill = 71791 if self.challenge else 71150
        label = f'{BREAK_WINDOW:g}秒内破定'
        packets = []
        if self.boss['dingli'][0] == 0:
            maximum = self.boss['dingli'][1]
            self.boss['dingli'] = (maximum, maximum)
            packets.append(build_unit_powers(self.boss['actor'], dingli=self.boss['dingli']))
        return [*packets, self._visual(self.cast_skill), *self._notice(f'“我意凌云”！{label}，全队集火破定。')]

    def _begin_fly(self, now, sample):
        player, wire = sample
        origin = tuple(self.boss['physical'])
        direction = math.atan2(player[1] - origin[1], player[0] - origin[0])
        self.mode = 'fly_cast'
        self.event = 'fly'
        self.cast_skill = self.fly_skill
        self.cast_direction = direction
        self.due = now + FLY_CAST
        self.fly_target = tuple(player)
        self.fly_target_wire = tuple(wire)
        return [self._visual(self.cast_skill, direction), *self._notice('飞燕逐月点名最远目标；把直线剑痕带向场边。')]

    def _begin_sweep(self, now):
        self.mode = 'sweep'
        self.event = 'sweep'
        self.sweep_index = 0
        self.hit_radius = None
        self.cast_skill = None
        self.cast_flow = None
        self.due = now
        return self._notice('回风落雁起手：原地三段剑光，范围逐段扩大。')

    def _begin_due(self, now, sample):
        event = min(self.ready, key=self.ready.__getitem__)
        self.ready[event] = now + self._cooldown(event)
        if event == 'break':
            return self._begin_break(now)
        if event == 'fly':
            return self._begin_fly(now, sample)
        return self._begin_sweep(now)

    def _finish_event(self, now):
        completed = self.event
        self.mode = 'idle'
        self.event = None
        self.cast_skill = None
        self.cast_flow = None
        self.hit_radius = None
        if completed is not None:
            self.ready[completed] = max(self.ready[completed], now + 4.0)
        self.boss['next_attack'] = max(self.boss['next_attack'], now + 1.0)

    def broken(self, now):
        if self.mode != 'break' or now > self.due or self.boss['dingli'][0] != 0:
            return []
        stop = self._visual(self.cast_skill, routine=0x200)
        self.cast_skill = None
        self.cast_flow = None
        self.mode = 'weak'
        self.due = now + 5.0
        return [stop, *self._notice('限时破定成功，剑锋短暂虚弱。')]

    def _poll_break(self, now, position):
        if self.boss['dingli'][0] == 0 and now <= self.due:
            return self.broken(now)
        if now < self.due:
            return []
        self.mode = 'break_fail'
        return self._poll_break_fail(now, position)

    def _poll_break_fail(self, now, position):
        if self.r.store.state.powers[0][0] <= 0:
            self._finish_event(now)
            return []
        if not self.contacts(position):
            return []
        packets = self._hit(position, FULL_SCREEN_DAMAGE, 71792 if self.challenge else 71152)
        if packets:
            stop = self._visual(self.cast_skill, routine=0x200)
            self._finish_event(now)
            return [*packets, stop, *self._notice('未能及时破定，剑荡八荒全屏重击。')]
        return []

    def _poll_sweep(self, now, position):
        if now < self.due:
            return []
        if self.sweep_index >= len(SWEEP_RADII):
            self._finish_event(now)
            return []
        if self.cast_skill is None:
            # Retained native circular cast presentation; the successive
            # radii are authored offline, not inferred from the client art.
            skill = self.sweep_skill
            self.hit_radius = SWEEP_RADII[self.sweep_index]
            self.cast_skill = skill
            self.due = now + SWEEP_GAP
            return [self._visual(skill, self.cast_direction)]
        touching = self.contacts(position)
        packets = self._hit(position, SWEEP_DAMAGE[self.sweep_index], self.cast_skill)
        if touching and not packets:
            return []
        packets.append(self._visual(self.cast_skill, routine=0x400))
        self.sweep_index += 1
        self.cast_skill = None
        self.cast_flow = None
        self.hit_radius = None
        self.due = now + SWEEP_GAP
        return packets

    def _poll_fly_cast(self, now):
        if now < self.due:
            return []
        finish = self._visual(self.cast_skill, routine=0x400)
        boss = self.boss
        start = tuple(boss['physical'])
        end = self.fly_target
        wire_start = tuple(round(v) for v in boss['wire'][:3]) + (boss['wire'][3],)
        wire_end = tuple(round(v) for v in self.fly_target_wire[:3]) + (self.fly_target_wire[3],)
        distance = math.dist(start[:2], end[:2])
        self.scar = (start, end)
        speed = 1800
        traveling = distance >= 1 and wire_start != wire_end
        travel_time = distance / speed if traveling else 0.0
        self.scar_until = now + travel_time + SCAR_DURATION
        self.next_damage = now
        self.mode = 'scar'
        self.cast_skill = None
        self.cast_flow = None
        if traveling:
            angle = math.atan2(end[1] - start[1], end[0] - start[0])
            boss['step'] = dict(start=start, end=end, wire_end=wire_end, begin=now,
                end_at=now + travel_time)
            boss['physical'] = start
            return [finish, build_npc_walk_speed(boss['actor'], speed),
                build_npc_move(boss['actor'], wire_start, wire_end, angle, speed=speed)]
        return [finish]

    def _poll_scar(self, now, position):
        if now >= self.scar_until:
            self._finish_event(now)
            self.scar = None
            return []
        if now < self.next_damage:
            return []
        packets = self._hit(position, SCAR_DAMAGE, self.fly_skill)
        if packets:
            self.next_damage = now + SCAR_INTERVAL
        return packets

    def poll(self):
        if not self.active() or not self.boss['aggro'] or self.r.store.state.powers[0][0] <= 0:
            return []
        now = self.r.clock()
        sample = self._player()
        if sample is None:
            return []
        position = sample[0]
        if self.started is None:
            self._schedule(now)
        if self.mode == 'break':
            return self._poll_break(now, position)
        if self.mode == 'break_fail':
            return self._poll_break_fail(now, position)
        if self.mode == 'weak':
            if now < self.due:
                return []
            maximum = self.boss['dingli'][1]
            self.boss['dingli'] = (maximum, maximum)
            self._finish_event(now)
            return [build_unit_powers(self.boss['actor'], dingli=self.boss['dingli'])]
        if self.mode == 'sweep':
            return self._poll_sweep(now, position)
        if self.mode == 'fly_cast':
            return self._poll_fly_cast(now)
        if self.mode == 'scar':
            return self._poll_scar(now, position)
        if (now >= min(self.ready.values()) and self.boss['step'] is None
                and self.boss.get('battle_sequence') is None and position[3] == self.boss['physical'][3]):
            self.r._cancel_walk_query()
            return self._begin_due(now, sample)
        return []
