"""m0381离线补全。AOE/突进的参数为LOCAL，普攻沿原报价。"""
from dataclasses import dataclass
import math
import time
import uuid

from native_career_action_read import now as action_now
from native_dungeon_hazard import HazardHit
from native_dungeon_units import position as npc_position


RULES = dict(first_delay=4., interval=8., aoe_windup=1.2, aoe_radius=800.,
             aoe_percent=12, dash_windup=.6, dash_range=3000., dash_speed=1800,
             dash_width=150., dash_percent=10, height=300., ground_timeout=2.)
POLICY = 'LOCAL leizang P4 attacks v1'
FEEDBACK = 234380


def inside(job, point):
    origin = job['origin']
    if point[3] != origin[3]:
        return False
    if job['kind'] == 'aoe':
        return (abs(point[2] - origin[2]) <= RULES['height']
                and math.dist(point[:2], origin[:2]) <= RULES['aoe_radius'])
    path = job['path']
    for start, end in zip(path, path[1:]):
        dx, dy = end[0] - start[0], end[1] - start[1]
        length = dx * dx + dy * dy
        scale = 0. if not length else max(0., min(1., (
            (point[0] - start[0]) * dx + (point[1] - start[1]) * dy) / length))
        nearest = tuple(start[i] + (end[i] - start[i]) * scale for i in range(3))
        if (abs(point[2] - nearest[2]) <= RULES['height']
                and math.dist(point[:2], nearest[:2]) <= RULES['dash_width']):
            return True
    return False


@dataclass(frozen=True)
class FinalHit(HazardHit):
    job: object = None
    shared_source: object = None

    @property
    def source(self):
        if self.shared_source is not None:
            return self.shared_source.attack['npc']
        return self.controller.boss

    @property
    def receipt(self):
        if self.shared_source is not None:
            return self.shared_source.attack['event']
        return self.job['event'] + ':solo'

    def validate(self):
        if self.shared_source is not None:
            from native_leizang_offline_shared import validate_hit
            return validate_hit(self.shared_source)
        owner = self.controller.offline_attacks
        if owner.job is not self.job or owner.pending is not self or not owner.active():
            raise ValueError('LOCAL雷藏P4来袭已离开原场次')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        from native_dungeon_damage import DamageRejected
        self.validate()
        if not inside(self.job, defender.position):
            raise DamageRejected('outside_local_leizang_p4_area')
        plan = super().quote(defender, incoming=incoming, incoming_modifiers=incoming_modifiers)
        plan.update(local_rule=POLICY, local_attack_kind=self.job['kind'],
                    original_server_formula=False, feedback_resource_only=True)
        plan['notes'] = ['m0381规定P4普攻/AOE/突进。此击范围、时序和伤害为LOCAL补值。',
                         '234380仅复用本图已有反馈资源；此击不使用234380原伤害系数。']
        return plan

    def stage(self, draft, control):
        self.validate()
        casts = draft.travel['instance']['casts']
        if self.receipt not in casts:
            draft.travel['instance']['casts'] = (casts + [self.receipt])[-256:]

    def committed(self):
        owner = self.controller.offline_attacks
        owner.r.emit('leizang_final_local_hit', receipt=self.receipt,
                     hit_kind=self.job['kind'], policy=POLICY, at=action_now(owner.r))
        owner.finish()


class FinalAttacks:
    def __init__(self, mechanic):
        self.m = mechanic
        self.r = mechanic.r
        self.job = None
        self.pending = None
        self.serial = 0
        self.next_kind = 'aoe'
        self.next_at = None

    def active(self):
        m, r = self.m, self.r
        if (m.mid != 11618 or m.closed or m.failed or r.document_mechanics is not m
                or r.boss is not m.boss or not r.active() or m.boss['hp'][0] <= 0
                or m.boss['hp'][0] * 100 > m.boss['hp'][1] * 30
                or m.final.deadline is None or action_now(r) >= m.final.deadline):
            return False
        member = r.shared_npc
        if member is None:
            return r.store.state.powers[0][0] > 0
        return (member.is_owner and not member.closed and not member.encounter.closed
                and member.encounter.npc_identity == id(m.boss))

    def cleanup(self):
        packets = []
        job, b = self.job, self.m.boss
        if job is not None:
            if job['ground'] is not None:
                self.r.terrain.cancel_height(job['ground']['ticket'])
            if job['step'] is not None and b['step'] is job['step']:
                from native_dungeon_packets import build_npc_stop
                physical, wire = npc_position(b, action_now(self.r))
                packets.append(build_npc_stop(b['actor'], wire, job['direction']))
                b.update(physical=physical, wire=wire, step=None)
        self.job = self.pending = None
        return packets

    def finish(self):
        job = self.job
        self.r.emit('leizang_final_local_complete', receipt=job['event'], hit_kind=job['kind'],
                    policy=POLICY, at=action_now(self.r))
        self.serial += 1
        self.next_kind = 'dash' if job['kind'] == 'aoe' else 'aoe'
        self.next_at = action_now(self.r) + RULES['interval']
        self.job = self.pending = None

    def _start(self, point, now):
        r, b = self.r, self.m.boss
        origin, wire = npc_position(b, now)
        kind = self.next_kind
        event = f'lz-p4-local:{r.instance}:{self.m.token}:{self.serial}:{uuid.uuid4().hex}'
        direction = math.atan2(point[1] - origin[1], point[0] - origin[0])
        self.job = dict(event=event, kind=kind, at=now, origin=tuple(origin),
                        wire=tuple(wire), end=tuple(origin), direction=direction,
                        due=now + RULES[kind + '_windup'], deadline=self.m.final.deadline,
                        targets=None, index=0, pending=None, path=(), step=None,
                        ground=None, retry_at=0., target=tuple(point))
        if kind == 'dash':
            distance = math.dist(point[:2], origin[:2])
            scale = min(1., RULES['dash_range'] / distance) if distance else 0.
            end = (round(origin[0] + (point[0] - origin[0]) * scale),
                   round(origin[1] + (point[1] - origin[1]) * scale), point[2], origin[3])
            self.job['end'] = end
        from skill_protocol import build_cast_visual_probe
        packets = [build_cast_visual_probe(FEEDBACK, b['actor'], (r.flow + 1) & 65535,
                                          routine=0x21, caster_direction=direction)]
        r.emit('leizang_final_local_windup', receipt=event, hit_kind=kind, policy=POLICY,
               at=now, due=self.job['due'], origin=origin, aim=point)
        return packets

    def _ground(self, now):
        r, job = self.r, self.job
        pending = job['ground']
        if pending is None:
            if now < job['retry_at']:
                return False
            start, end = job['origin'], job['end']
            points = tuple(dict(key=f'lz4:{self.m.token}:{self.serial}:{i}',
                                x=round(start[0] + (end[0] - start[0]) * i / 3),
                                y=round(start[1] + (end[1] - start[1]) * i / 3), layer=start[3])
                           for i in range(4))
            ticket = r.terrain.request(r.scene, r.mall.actor, self.m.mid, list(points), round(job['wire'][2]))
            if ticket is not None:
                job['ground'] = dict(ticket=ticket, points=points,
                                     io_deadline=time.monotonic() + RULES['ground_timeout'])
            return False
        result = r.terrain.take(pending['ticket'])
        if result is None and time.monotonic() < pending['io_deadline']:
            return False
        if result is None:
            r.terrain.cancel_height(pending['ticket'])
        job['ground'] = None
        job['retry_at'] = now + 1.
        if result is None or result.get('timeout') or result.get('scene', r.scene) != r.scene:
            return False
        answers = {row['key']: row for row in result['points'] if row['ok']}
        if len(answers) != len(pending['points']):
            return False
        path, wires = [], []
        for point in pending['points']:
            row = answers.get(point['key'])
            if (row is None or (row['x'], row['y'], row.get('layer', point['layer'])) !=
                    (point['x'], point['y'], point['layer'])
                    or not all(type(row[key]) in (float, int) and math.isfinite(row[key])
                               for key in ('physical_z', 'wire_z'))
                    or not 0 <= round(row['wire_z']) < 2**24):
                return False
            path.append((row['x'], row['y'], row['physical_z'], point['layer']))
            wires.append((row['x'], row['y'], round(row['wire_z']), point['layer']))
        # 起点仍由当前已安装NPC位置持有；地面回复只提供后续三点。
        path[0], wires[0] = job['origin'], job['wire']
        job['path'], job['wires'] = tuple(path), tuple(wires)
        job['end'] = path[-1]
        job['ground_proof'] = dict(ticket=pending['ticket'], points=pending['points'], result=result)
        return True

    def _move(self, now):
        from native_dungeon_packets import _npc_ground_path, build_npc_walk_speed
        job, b = self.job, self.m.boss
        lengths = tuple(math.dist(a[:3], c[:3]) for a, c in zip(job['path'], job['path'][1:]))
        if not sum(lengths):
            self.finish()
            return []
        speed = RULES['dash_speed']
        packet = _npc_ground_path(b['actor'], job['wires'], job['direction'], speed=speed)
        step = dict(begin=now, end_at=now + sum(lengths) / speed, path=job['path'],
                    wires=job['wires'], lengths=lengths)
        if step['end_at'] >= job['deadline']:
            self.finish()
            return []
        b.update(step=step, walk_speed=speed, owned_facing_radians=job['direction'],
                 owned_facing_verified=True, owned_facing_origin=POLICY)
        job['step'], job['due'] = step, step['end_at']
        self.r.emit('leizang_final_local_move', receipt=job['event'], at=now,
                    end_at=step['end_at'], path=job['path'], policy=POLICY)
        return [build_npc_walk_speed(b['actor'], speed), packet]

    def _impact(self, now):
        r, job = self.r, self.job
        if r.shared_npc is not None:
            from native_leizang_offline_shared import impact
            return impact(self, now)
        sample = r._sample()
        if sample is None:
            return []
        point = tuple(sample[0])
        if not inside(job, point):
            r.emit('leizang_final_local_missed', receipt=job['event'], position=point, policy=POLICY)
            self.finish()
            return []
        if self.pending is None:
            damage = max(1, math.ceil(r.store.state.powers[0][1] * RULES[job['kind'] + '_percent'] / 100))
            self.pending = FinalHit(self.m, self.serial, (r.mall.actor,), point, damage,
                                    skill_id=FEEDBACK, source_actor=self.m.boss['actor'], job=job)
        return r._attack(point, environment=self.pending)

    def poll(self, point):
        if not self.active():
            packets = self.cleanup()
            return packets or None
        r, b, now = self.r, self.m.boss, action_now(self.r)
        sequence = b.get('battle_sequence')
        if sequence is not None and sequence['root'] != FEEDBACK:
            return r._interrupt_boss_stage(b, now)
        if self.next_at is None:
            self.next_at = self.m.final.entered_at + RULES['first_delay']
        if self.job is None:
            if now < self.next_at or b['step'] is not None or sequence is not None:
                return None
            return self._start(tuple(point), now)
        job = self.job
        if job['kind'] == 'dash' and job['step'] is None:
            if not job['path'] and not self._ground(now):
                return []
            if now < job['due']:
                return []
            return self._move(now)
        if now < job['due']:
            if job['step'] is not None and b['step'] is not job['step']:
                self.finish()
            return []
        packets = []
        if job['step'] is not None and not job.get('arrived'):
            if tuple(b['physical']) != job['path'][-1]:
                self.finish()
                return []
            from native_dungeon_packets import build_npc_stop
            packets.append(build_npc_stop(b['actor'], b['wire'], job['direction']))
        result = self._impact(now)
        if packets:
            job['arrived'] = True
        return packets + result
