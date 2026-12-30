"""蛟王离线机制：直线冲撞、九波水瀑、背后破定与四边收缩终局。"""
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
import copy
import hashlib
import json
import math
import uuid

from npc_protocol import NpcSpawn, build_npc_spawn, build_npc_leave
from native_dungeon_packets import build_unit_powers, build_npc_stop, build_npc_walk_speed, _npc_ground_path
from native_dungeon_hazard import HazardHit
from native_zhenwu_visual_resources import npc_shangshan_cast_until, npc_shangshan_move_until
from native_dungeon_units import position as unit_position
from skill_protocol import build_cast_visual_probe
from native_dungeon_cast_visuals import CastVisuals


@lru_cache(maxsize=1)
def resources():
    value = json.loads((Path(__file__).resolve().parent / 'static/dungeons/reference_mechanics/jiaowang.json').read_bytes())
    if value['schema'] != 'offline-document-jiaowang-v1':
        raise ValueError('蛟王机制数据版本不符')
    return value


@dataclass(frozen=True)
class JiaowangHit(HazardHit):
    job_id: int = 0

    @property
    def receipt(self):
        m = self.controller
        return f'jiaowang:{m.token}:{m.epoch}:hit:{self.serial}:{self.job_id}'

    def validate(self):
        m = self.controller
        job = m.jobs.get(self.job_id)
        if m.r.document_mechanics is not m or not m.active() or self.serial != m.serial or job is None or job['epoch'] != m.epoch:
            raise ValueError('蛟王机关已换代')
        ordinary = 116070 if job['kind'] == 'basic' else 0
        if (self.source_actor, self.skill_id, self.damage, self.ordinary_skill) != (m.boss['actor'], job['skill'], job['damage'], ordinary) or not self.actors or self.actors != m.contacts(self.job_id, self.position):
            raise ValueError('蛟王机关接触或来源已改变')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        self.validate()
        plan = HazardHit.quote(self, defender, incoming=incoming, incoming_modifiers=incoming_modifiers)
        if self.ordinary_skill:
            del plan['document_attack_fallback']
        plan['notes'] = ['蛟王原116070普攻或附件缺数值的明确LOCAL机关百分比。']
        return plan

    def prepare_shared(self, draft):
        self.validate()
        m = self.controller
        if draft.powers[0][0] <= 0 or draft.travel['instance']['hp'][str(m.boss['actor'])][0] <= 0:
            return m._retire(draft, m.nodes)
        if m.jobs[self.job_id]['kind'] == 'waterfall':
            return m._retire(draft, m.jobs[self.job_id]['actors'])
        return []

    def committed(self, plan):
        m = self.controller
        if self.receipt not in m.r.context['casts'] or self.serial != m.serial or self.job_id not in m.jobs:
            raise ValueError('蛟王机关缺成功Store凭据或重复安装')
        job = m.jobs[self.job_id]
        m.serial += 1
        m.round += 1
        m.jobs.pop(self.job_id)
        m.history.append(dict(kind=job['kind'], at=m.r.clock(), damage=plan['damage'], wave=job.get('wave')))
        if job['kind'] == 'waterfall':
            m._install_retired(job['actors'])
            m._wave_finished()
        elif job['kind'] == 'wall':
            m.next_wall_damage = m.r.clock()+m.rules['final']['offline']['touch_tick_seconds']
        elif job['kind'] == 'charge':
            m.charge_hit = True
        elif job['kind'] == 'front':
            m.knockbacks = [command for command in m.knockbacks if command['token'] != job['command']]
        if not m.active():
            m.terminal_packets=m.cast_visuals.end(self.job_id,0x400)
            if job['kind']=='waterfall':
                for actor in job['actors']:m.terminal_packets.extend(m.cast_visuals.end(('waterfall',actor),0x400))
            m.terminal_packets.extend(m.cast_visuals.clear())
            m.cleanup()


class Jiaowang:
    def __init__(self, runtime):
        self.r = runtime
        self.boss = runtime.boss
        self.mid = str(runtime.context['map_id'])
        self.challenge = self.mid in ('11612', '11614')
        self.spec = resources()['encounters'][self.mid]
        self.rules = resources()['rules']
        self.token = uuid.uuid4().hex
        self.bound_scope = self.scope()
        self.closed = False
        self.failed = False
        self.phase = self.epoch = self.round = self.generation = self.query_serial = self.job_serial = 0
        self.serial = 1
        self.nodes, self.jobs, self.ground = {}, {}, {}
        self.cast_visuals = CastVisuals()
        self.terminal_packets = []
        self.pending = None
        self.retry = 0
        self.started = None
        self.next_basic = self.next_charge = math.inf
        self.flight = False
        self.wave = 0
        self.wave_due = self.landing_due = math.inf
        self.wave_choice = None
        self.weak_until = 0.
        self.face = float(self.boss.get('owned_facing_radians', 0.))
        self.final_entered = self.final_due = None
        self.final_extended = False
        self.next_wall_damage = math.inf
        self.charge = None
        self.charge_hit = False
        self.last_sample = None
        self.charge_swept = False
        self.knockbacks = []
        self.last_front = {}
        self.seen_store = None
        self.seen_hits = set()
        self.commit_before_phase = 0
        self.committed_phase = self._target_phase()
        self.history = []
        self.wall_turn = 'motion'

    def scope(self):
        return self.r.mall.actor, self.r.context['map_id'], self.r.scene, self.r.instance

    def active(self):
        return not self.closed and self.scope() == self.bound_scope and self.r.active() and self.r.boss is self.boss and self.r.context['hp'][str(self.boss['actor'])][0] > 0 and self.r.store.state.powers[0][0] > 0

    def open_stage(self, job, position): return None, []
    def inside(self, job, position): return None
    def block(self, job, position, plan): return None
    def accepted(self, key, cast): return []
    def action_committed(self): return []

    def control_proposal(self, environment, plan, incoming, position):
        from native_dungeon_jiaowang_player_control import control_proposal
        return control_proposal(self, environment, plan, incoming, position)

    def _target_phase(self):
        hp, maximum = self.r.context['hp'][str(self.boss['actor'])]
        thresholds = self.rules['phases']['challenge_thresholds' if self.challenge else 'normal_thresholds']
        return sum(hp*100 <= maximum*v for v in thresholds) if hp > 0 else self.phase

    def _commit_fact(self):
        state, when = self.r._jiaowang_committed_store
        if state is not self.r.store.state:
            raise ValueError('蛟王提交时间不属于当前Store')
        return state, when

    def store_committed(self):
        if self.closed:
            return
        state, when = self._commit_fact()
        if self.seen_store is state:
            return
        self.seen_store = state
        self.seen_hits.clear()
        self.commit_before_phase = self.committed_phase
        self.committed_phase = self._target_phase()
        if self.r.context['hp'][str(self.boss['actor'])][0] > 0 and self.challenge and self.committed_phase == 3 and self.final_entered is None:
            self.final_entered = when
            self.final_extended = self.weak_until > when
            self.final_due = when+(60 if self.final_extended else 45)

    def installed_hits(self, plans):
        if self.closed:
            return []
        state, when = self._commit_fact()
        if self.seen_store is not state:
            raise ValueError('蛟王命中安装前未记录当前Store')
        packets = []
        fields = ('caster', 'target', 'skill_id', 'expected_hp', 'new_hp', 'expected_dingli', 'new_dingli', 'rear_dingli_guard', 'hits')
        for plan in plans:
            if plan['target'] != self.boss['actor']:
                continue
            key = json.dumps([plan.get(k) for k in fields], sort_keys=True, separators=(',', ':'), default=list)
            if key in self.seen_hits:
                continue
            self.seen_hits.add(key)
            if plan['new_hp'][0] <= 0 or self.committed_phase != 2 or self.commit_before_phase != 2:
                continue
            guard = plan.get('rear_dingli_guard')
            if guard and guard['blocked'] and any(h['hit'] for h in plan['hits']):
                caster = guard['source_actor']
                if not caster:
                    continue
                if when >= self.last_front.get(caster, -math.inf)+self.rules['rear_break']['offline']['front_knockback_cooldown_seconds']:
                    self.last_front[caster] = when
                    self.knockbacks.append(dict(caster=caster, position=tuple(guard['caster_position']), origin=tuple(guard['target_position']),
                                           facing=guard['facing'], at=when, epoch=self.epoch, distance=self.rules['rear_break']['offline']['front_knockback_distance'], token=hashlib.sha256(key.encode()).hexdigest()))
            if guard and not guard['blocked'] and any(h['hit'] for h in plan['hits']) and plan['expected_dingli'][0] > 0 and plan['new_dingli'][0] == 0 and self.boss['dingli'][0] == 0 and self.weak_until <= when:
                self.weak_until = when+self.rules['boss_stats']['weakness_seconds']
                self.history.append(dict(kind='weakness', at=when, until=self.weak_until))
                packets += self.r._notice('背后破定成功：虚弱10秒。')
        return packets

    def _event(self, tag, draft=None):
        if self.scope() != self.bound_scope:
            raise ValueError('蛟王事件场景已改变')
        if draft is None:
            draft = copy.deepcopy(self.r.store.state)
        receipt = f'jiaowang:{self.token}:{self.epoch}:event:{self.round}:{tag}'
        if receipt in self.r.context['casts']:
            raise ValueError('蛟王事件重复提交')
        draft.travel['instance']['casts'] = (draft.travel['instance']['casts']+[receipt])[-256:]
        self.r._commit(draft)
        self.round += 1

    def project(self, combatant):
        if combatant.kind != 'npc':
            return combatant
        if combatant.actor_id == self.boss['actor']:
            if not self.active():
                return combatant
            phase, now = self._target_phase(), self.r.clock()
            weak = self.weak_until > now
            changes = dict(position=unit_position(self.boss, now)[0], broken_dingli_multiplier=1.5 if weak else 1.)
            if phase == 2 and not weak:
                changes['rear_dingli_facing'] = self.face if self.phase == 2 else float(self.boss.get('owned_facing_radians', self.face))
            if phase == 1 and (self.flight or self.phase != phase):
                changes.update(visible=False, enemy=False, hp_floor=combatant.hp)
            if self.final_due is not None and now >= self.final_due:
                changes['hp_floor'] = combatant.hp
            return replace(combatant, **changes)
        if combatant.actor_id in self.nodes:
            return replace(combatant, position=unit_position(self.nodes[combatant.actor_id], self.r.clock())[0], enemy=False, hp_floor=combatant.hp)
        return combatant

    def validate_store(self, proposed):
        if self.active() and self.final_due is not None and self.r.clock() >= self.final_due:
            actor = str(self.boss['actor'])
            if proposed.travel['instance']['hp'][actor] != self.r.context['hp'][actor]:
                raise ValueError('蛟王终局截止，不能再提交本体HP变化')

    def _near(self, a, b, radius, height=300):
        return a[3] == b[3] and abs(a[2]-b[2]) <= height and math.dist(a[:2], b[:2]) <= radius

    def _path(self, a, b):
        count = max(1, math.ceil(math.dist(a[:2], b[:2])/100))
        return [tuple(a[j]+(b[j]-a[j])*i/count for j in range(3))+(a[3],) for i in range(count+1)]

    def _request(self, kind, paths, **extra):
        if self.pending is not None or self.r.clock() < self.retry:
            return
        points, layout = [], []
        for key, path in paths.items():
            for i, p in enumerate(path):
                points.append(dict(key=f'jw:{self.token}:{self.epoch}:{self.query_serial}:{key}:{i}', x=round(p[0]), y=round(p[1]), layer=p[3]))
                layout.append((key, i))
        ticket = self.r.terrain.request(self.r.scene, self.r.mall.actor, self.r.context['map_id'], points, self.boss['wire'][2])
        if ticket:
            self.pending = dict(kind=kind, paths=paths, points=points, layout=layout, ticket=ticket, answer=None, deadline=self.r.clock()+2, epoch=self.epoch, extra=extra)
            self.query_serial += 1
        else:
            self.retry = self.r.clock()+1

    def _ground_poll(self):
        q, now = self.pending, self.r.clock()
        if q.get('ready'):
            paths, wires = q['ready']
        else:
            prepared = self._read_ground(q, now)
            if prepared is None:
                return []
            paths, wires = prepared
            q['ready'] = paths, wires
        if self._target_phase() != self.phase:
            self.pending = None
            return []
        return self._ground_ready(q, paths, wires, now)

    def _read_ground(self, q, now):
        if q['answer'] is None:
            q['answer'] = self.r.terrain.take(q['ticket'])
        answer = q['answer']
        if answer is None and now < q['deadline']:
            return None
        rows = {v['key']: v for v in (answer or {}).get('points', ()) if v.get('ok')}
        valid = answer is not None and now <= q['deadline'] and answer.get('scene') == self.r.scene and q['epoch'] == self.epoch
        paths, wires, heights = {}, {}, {}
        for point, (key, i) in zip(q['points'], q['layout']):
            v = rows.get(point['key'])
            if v is None or (v['x'], v['y'], v.get('layer')) != (point['x'], point['y'], point['layer']) or not all(type(v.get(k)) in (int, float) and math.isfinite(v[k]) for k in ('physical_z', 'wire_z')) or abs(v['physical_z']-heights.get(key, q['paths'][key][0][2])) > 80:
                valid = False
                break
            heights[key] = v['physical_z']
            paths.setdefault(key, []).append((point['x'], point['y'], v['physical_z'], point['layer']))
            wires.setdefault(key, []).append((point['x'], point['y'], round(v['wire_z']), point['layer']))
        if not valid:
            self.pending = None
            self.retry = now+1
            return None
        return paths, wires

    def _ground_ready(self, q, paths, wires, now):
        kind, packets = q['kind'], []
        if kind == 'layout':
            self._event('layout')
            self.ground = {key: (path[0], wires[key][0]) for key, path in paths.items()}
            self.started = now
            self.next_basic, self.next_charge = now+2, now+self.rules['charge']['offline']['first_seconds']
            packets += self.r._notice('蛟王：侧避举盾冲撞；九波水瀑看圈走位；P3绕到背后破定。')
        elif kind == 'charge':
            if now < npc_shangshan_cast_until(self.boss) or unit_position(self.boss, now)[0] != q['extra']['begin']:
                self.pending = None
                return []
            self._event('charge-warning')
            self.charge = dict(path=paths['charge'], wires=wires['charge'], cursor=0, due=now+self.rules['charge']['offline']['warning_seconds'], direction=q['extra']['direction'], step=None)
            self.charge_hit = self.charge_swept = False
            self.last_sample = now, tuple(self.r._sample()[0])
            packets += [self.cast_visuals.begin(self.r,'charge',116050,self.boss['actor'],routine=0x100,direction=self.charge['direction'])]
            packets += self.r._notice('举盾冲撞：沿当前面向直线冲出，向侧面避让。')
        elif kind == 'move':
            if self.flight or self.phase >= 2 or self.charge is not None or now < npc_shangshan_move_until(self.boss) or unit_position(self.boss, now)[0] != q['extra']['begin']:
                self.pending = None
                return []
            path, wire = paths['move'], wires['move']
            lengths = [math.dist(a[:3], b[:3]) for a, b in zip(path, path[1:])]
            direction = math.atan2(path[-1][1]-path[0][1], path[-1][0]-path[0][0])
            self._event('move')
            self.boss['physical'], self.boss['wire'] = unit_position(self.boss, now)
            self.boss.update(step=dict(path=path, wires=wire, lengths=lengths, begin=now, end_at=now+sum(lengths)/600, speed=600),
                             next_move=now+.5, owned_facing_radians=direction, owned_facing_verified=True)
            packets += [build_npc_walk_speed(self.boss['actor'], 600), _npc_ground_path(self.boss['actor'], wire, direction, speed=600)]
        elif kind == 'walls':
            made = [self._node('wall', i, path[0], wires[i][0], 20188003) for i, path in paths.items()]
            draft = copy.deepcopy(self.r.store.state)
            for node in made:
                draft.travel['instance']['hp'][str(node['actor'])] = list(node['hp'])
            self._event('walls', draft)
            for node in made:
                key = node['slot']
                node.update(full_path=paths[key], full_wires=wires[key], cursor=0)
                self.nodes[node['actor']] = node
                self.r.dungeon_units[node['actor']] = node
                packets.append(self._spawn_packet(node))
            self.generation += 1
            self.next_wall_damage = now+1
        self.pending = None
        return packets

    def _node(self, kind, slot, physical, wire, template):
        a = self.spec['npcs'][str(template)]['attributes']
        actor = (2 << 48) | int.from_bytes(hashlib.sha256(f'{self.token}:{self.epoch}:{self.generation}:{kind}:{slot}'.encode()).digest()[:6], 'big')
        row = dict(boss_id=1, template_id=template, name='水瀑预警' if kind == 'circle' else '天龙巨浪', level=int(a['nLevel']), max_hp=1, skills=[],
                   original_definition=dict(attributes=a), position=dict(x=wire[0], y=wire[1], z=wire[2], layer=wire[3]))
        return dict(actor=actor, row=row, kind=kind, slot=slot, physical=physical, wire=wire, hp=(1, 1), dingli=(0, 0), step=None,
                    visible=True, enemy=False, service=True, counterable=False, aggro=False, phase=0, next_attack=math.inf,
                    skill_ready={}, skill_index=0, last_move=0, epoch=self.epoch, owned_facing_radians=0., owned_facing_verified=True,
                    owned_facing_origin='蛟王离线机关已核本图地形')

    def _spawn_packet(self, node):
        a, w = node['row']['original_definition']['attributes'], node['wire']
        return build_npc_spawn(NpcSpawn(node['actor'], node['row']['template_id'], *w[:3], layer=w[3], name=node['row']['name'], level=int(a['nLevel']), hp=node['hp'], camp=0, nature=0))

    def _boss_spawn(self):
        a, w = self.boss['row']['original_definition']['attributes'], self.boss['wire']
        return build_npc_spawn(NpcSpawn(self.boss['actor'], self.boss['row']['template_id'], *w[:3], layer=w[3], name='蛟王', level=int(a['nLevel']), hp=self.boss['hp'], camp=int(a['dwGang']), nature=int(a['dwAttitude'])))

    def _retire(self, draft, actors):
        actors = set(actors)
        for actor in actors:
            draft.travel['instance']['hp'].pop(str(actor), None)
        draft.travel['instance']['dead'] = [actor for actor in draft.travel['instance']['dead'] if actor not in actors]
        return [build_npc_leave(actor) for actor in sorted(actors)]

    def _install_retired(self, actors):
        for actor in actors:
            node = self.nodes.pop(actor)
            if self.r.dungeon_units.get(actor) is node:
                self.r.dungeon_units.pop(actor)

    def prepare_death(self, draft, node):
        if node is self.boss:
            self._retire(draft, self.nodes)

    def _change_phase(self):
        target = self._target_phase()
        if target == self.phase:
            return []
        draft = copy.deepcopy(self.r.store.state)
        retired = list(self.nodes)
        packets = self._retire(draft, retired)
        self._event('phase:'+str(target), draft)
        self._install_retired(retired)
        was_flying = self.flight
        self.phase = target
        self.wall_turn = 'motion'
        self.epoch += 1
        self.pending = None
        packets.extend(self.cast_visuals.clear())
        self.jobs.clear()
        self.charge = None
        self.boss['physical'], self.boss['wire'] = unit_position(self.boss, self.r.clock())
        self.boss['step'] = None
        self.face = float(self.boss.get('owned_facing_radians', self.face))
        packets.append(build_npc_stop(self.boss['actor'], self.boss['wire'], self.face))
        self.flight = target == 1
        self.boss.update(visible=not self.flight, enemy=not self.flight)
        self.wave_due = self.r.clock() if self.flight else math.inf
        self.wave_choice = None
        if target == 2:
            maximum = self.boss['dingli'][1]
            self.boss['dingli'] = maximum, maximum
            self.weak_until = 0
            packets.append(build_unit_powers(self.boss['actor'], hp=self.boss['hp'], dingli=self.boss['dingli']))
        if self.flight:
            packets += [self.cast_visuals.begin(self.r,'flight',116019,self.boss['actor'],routine=0x100), build_npc_leave(self.boss['actor'])]
        elif was_flying:
            packets.append(self._boss_spawn())
        packets += self.r._notice(f'蛟王进入P{target+1}。'+('四边巨浪向中心收缩；普攻连段可减少读条耽搁。' if target == 3 else '绕到固定朝向背后破定，虚弱持续10秒。' if target == 2 else '三波规则水瀑后六波随机，完成九波后落地。'))
        return packets

    def _wave_start(self):
        keys = sorted(k for k in self.ground if k.startswith('circle:'))
        if self.wave_choice is None:
            if self.wave < 3:
                self.wave_choice = tuple(keys[(self.wave*4+i) % len(keys)] for i in range(4))
            else:
                self.wave_choice = tuple(self.r.rng.sample(keys, 4))
        made = [self._node('circle', f'{self.wave+1}:{i}', *self.ground[key], 20188002) for i, key in enumerate(self.wave_choice)]
        draft = copy.deepcopy(self.r.store.state)
        for node in made:
            draft.travel['instance']['hp'][str(node['actor'])] = list(node['hp'])
        self._event('waterfall:'+str(self.wave+1), draft)
        for node in made:
            self.nodes[node['actor']] = node
            self.r.dungeon_units[node['actor']] = node
        self.generation += 1
        self.wave += 1
        self.wave_choice = None
        self.wave_due = math.inf
        self._job('waterfall', 116035, self.rules['waterfall']['offline']['damage_max_hp_fraction']['challenge' if self.challenge else 'normal'],
                  delay=self.rules['waterfall']['offline']['telegraph_seconds'], actors=tuple(n['actor'] for n in made), wave=self.wave)
        return [packet for node in made for packet in (self._spawn_packet(node), self.cast_visuals.begin(self.r,('waterfall',node['actor']),116035,node['actor'],routine=0x100))]+self.r._notice(f'水瀑第{self.wave}/9波：'+('规则落点' if self.wave <= 3 else '随机落点'))

    def _wave_finished(self):
        if self.wave == 9:
            self.landing_due = self.r.clock()+self.rules['waterfall']['offline']['landing_delay_after_ninth_resolution_seconds']
        else:
            self.wave_due = self.r.clock()+self.rules['waterfall']['offline']['wave_interval_seconds']-self.rules['waterfall']['offline']['telegraph_seconds']

    def _job(self, kind, skill, fraction, *, delay=0, **extra):
        self.job_serial += 1
        job = dict(id=self.job_serial, epoch=self.epoch, kind=kind, skill=skill, damage=math.ceil(self.r.store.state.powers[0][1]*fraction), due=self.r.clock()+delay)
        job.update(extra)
        self.jobs[job['id']] = job
        return job

    def contacts(self, job_id, point):
        job = self.jobs.get(job_id)
        if not self.active() or self._target_phase() != self.phase or job is None or job['epoch'] != self.epoch or self.r.clock() < job['due']:
            return ()
        if job['kind'] == 'waterfall':
            return tuple(a for a in job['actors'] if a in self.nodes and self._near(point, self.nodes[a]['physical'], self.rules['waterfall']['offline']['circle_radius']+40))
        if job['kind'] == 'charge':
            return (self.boss['actor'],) if self.charge_swept and not self.charge_hit and self.r.clock() >= npc_shangshan_cast_until(self.boss) else ()
        if job['kind'] == 'wall':
            center = self.ground['center'][0]
            half = self.wall_half_extent()
            return (self.boss['actor'],) if point[3] == center[3] and abs(point[2]-center[2]) <= 300 and max(abs(point[0]-center[0]), abs(point[1]-center[1]))+40 >= half-self.rules['final']['offline']['wall_thickness']/2 else ()
        if job['kind'] == 'front':
            return (self.boss['actor'],) if self.phase == 2 and self.weak_until <= self.r.clock() and any(command['token'] == job['command'] and command['epoch'] == self.epoch and command['caster'] == self.r.mall.actor for command in self.knockbacks) else ()
        return (self.boss['actor'],) if not self.flight and self.weak_until <= self.r.clock() and self.r.clock() >= npc_shangshan_cast_until(self.boss) and self._near(point, unit_position(self.boss, self.r.clock())[0], 400) else ()

    def _hit(self, job, point):
        packets=self.r._attack(point, environment=JiaowangHit(self, self.serial, self.contacts(job['id'], point), tuple(point), job['damage'], skill_id=job['skill'], source_actor=self.boss['actor'], ordinary_skill=116070 if job['kind'] == 'basic' else 0, job_id=job['id']))
        if job['id']not in self.jobs:
            packets.extend(self.cast_visuals.end(job['id'],0x400))
            if job['kind']=='waterfall':
                for actor in job['actors']:packets.extend(self.cast_visuals.end(('waterfall',actor),0x400))
        packets.extend(self.terminal_packets);self.terminal_packets=[]
        return packets

    def _miss(self, job):
        retired = job['actors'] if job['kind'] == 'waterfall' else ()
        draft = copy.deepcopy(self.r.store.state)
        packets = self._retire(draft, retired)
        self._event('miss:'+str(job['id']), draft)
        self._install_retired(retired)
        self.jobs.pop(job['id'])
        packets.extend(self.cast_visuals.end(job['id'],0x400))
        if job['kind']=='waterfall':
            for actor in job['actors']:packets.extend(self.cast_visuals.end(('waterfall',actor),0x400))
        self.history.append(dict(kind=job['kind'], at=self.r.clock(), damage=0, wave=job.get('wave')))
        if job['kind'] == 'waterfall':
            self._wave_finished()
        elif job['kind'] == 'wall':
            self.next_wall_damage = self.r.clock()+1
        elif job['kind'] == 'front':
            self.knockbacks = [command for command in self.knockbacks if command['token'] != job['command']]
        return packets

    def wall_half_extent(self):
        nodes = [node for node in self.nodes.values() if node['kind'] == 'wall']
        if not nodes:
            return self.rules['final']['offline']['wall_half_extent']
        center = self.ground['center'][0]
        return max(math.dist(unit_position(node, self.r.clock())[0][:2], center[:2]) for node in nodes)

    @staticmethod
    def _swept(a, b, u, v, radius):
        if a[3] != b[3] or a[3] != u[3] or a[3] != v[3] or max(abs(a[2]-u[2]), abs(b[2]-v[2])) > 300:
            return False
        x, y = a[0]-u[0], a[1]-u[1]
        dx, dy = b[0]-v[0]-x, b[1]-v[1]-y
        length = dx*dx+dy*dy
        t = max(0, min(1, -(x*dx+y*dy)/length)) if length else 0
        return (x+dx*t)**2+(y+dy*t)**2 <= radius*radius

    def _charge_poll(self, point):
        now, charge = self.r.clock(), self.charge
        if now < charge['due']:
            return []
        if charge['step'] is not None:
            before, old_point = self.last_sample
            a = unit_position(dict(self.boss, step=charge['step']), before)[0]
            b = unit_position(self.boss, now)[0]
            self.charge_swept |= self._swept(old_point, point, a, b, self.rules['charge']['original_width']/2+40)
            self.last_sample = now, tuple(point)
            if self.charge_swept and not self.charge_hit:
                job = next((j for j in self.jobs.values() if j['kind'] == 'charge'), None)
                if job is None:
                    job = self._job('charge', 116050, self.rules['charge']['offline']['damage_max_hp_fraction']['challenge' if self.challenge else 'normal'])
                return self._hit(job, point)
            if now < charge['step']['end_at']:
                return []
        start = charge['cursor']
        if start == len(charge['path'])-1:
            self._event('charge-finished')
            self.boss['physical'], self.boss['wire'] = unit_position(self.boss, now)
            self.boss['step'] = None
            self.charge = None
            self.next_charge = now+self.rules['charge']['offline']['period_seconds']
            return self.cast_visuals.end('charge',0x400)+[build_npc_stop(self.boss['actor'], self.boss['wire'], charge['direction'])]
        path, wires = charge['path'][start:start+11], charge['wires'][start:start+11]
        lengths = [math.dist(a[:3], b[:3]) for a, b in zip(path, path[1:])]
        speed = self.rules['charge']['original_range']/self.rules['charge']['offline']['travel_seconds']
        self._event('charge-move:'+str(start))
        self.boss['physical'], self.boss['wire'] = unit_position(self.boss, now)
        step = dict(path=path, wires=wires, lengths=lengths, begin=now, end_at=now+sum(lengths)/speed, speed=speed)
        self.boss['step'] = charge['step'] = step
        charge['cursor'] += len(path)-1
        self.last_sample = now, tuple(point)
        return [build_npc_walk_speed(self.boss['actor'], int(speed)), _npc_ground_path(self.boss['actor'], wires, charge['direction'], speed=int(speed))]

    def _walls_motion(self):
        now, moving = self.r.clock(), []
        for node in self.nodes.values():
            if node['kind'] == 'wall' and (node['step'] is None or now >= node['step']['end_at']) and node['cursor'] < len(node['full_path'])-1:
                moving.append(node)
        if not moving:
            return []
        self._event('wall-motion')
        packets = []
        for node in moving:
            node['physical'], node['wire'] = unit_position(node, now)
            start = node['cursor']
            path, wires = node['full_path'][start:start+11], node['full_wires'][start:start+11]
            lengths = [math.dist(a[:3], b[:3]) for a, b in zip(path, path[1:])]
            remaining = sum(math.dist(a[:3], b[:3]) for a, b in zip(node['full_path'][start:], node['full_path'][start+1:]))
            speed = max(1, remaining/max(.1, self.final_due-now))
            node['step'] = dict(path=path, wires=wires, lengths=lengths, begin=now, end_at=now+sum(lengths)/speed, speed=speed)
            node['cursor'] += len(path)-1
            angle = math.atan2(path[-1][1]-path[0][1], path[-1][0]-path[0][0])
            packets += [build_npc_walk_speed(node['actor'], max(1, round(speed))), _npc_ground_path(node['actor'], wires, angle, speed=max(1, round(speed)))]
        return packets

    def poll(self):
        if not self.active():
            return self.cleanup()
        if self.final_due is not None and self.r.clock() >= self.final_due:
            from native_dungeon_failure import fail
            packets = fail(self, '天龙巨浪收拢')
            self.history.append(dict(kind='hard-failure', at=self.r.clock(), reason='天龙巨浪收拢'))
            return packets
        sample = self.r._sample()
        if sample is None:
            return []
        point, now = tuple(sample[0]), self.r.clock()
        packets = self._change_phase()
        if packets:
            return packets
        front_job = next((job for job in self.jobs.values() if job['kind'] == 'front'), None)
        if front_job is not None:
            return self._hit(front_job, point) if self.contacts(front_job['id'], point) else self._miss(front_job)
        while self.knockbacks and self.knockbacks[0]['epoch'] != self.epoch:
            self.knockbacks.pop(0)
        if self.knockbacks:
            command = self.knockbacks[0]
            if command['caster'] == self.r.mall.actor:
                job = self._job('front', 116050, 0, command=command['token'], front=command)
                return self._hit(job, point) if self.contacts(job['id'], point) else self._miss(job)
            from native_dungeon_jiaowang_motion import poll, pending
            packets = poll(self)
            if packets or pending(self):
                return packets
        cast_locked = now < npc_shangshan_cast_until(self.boss)
        if self.charge is not None and cast_locked:
            charge = self.charge
            self._event('charge-cancel')
            packets = self.cast_visuals.end('charge',0x200)
            if charge['step'] is not None:
                self.boss['physical'], self.boss['wire'] = unit_position(self.boss, now)
                self.boss['step'] = None
                packets.append(build_npc_stop(self.boss['actor'], self.boss['wire'], charge['direction']))
            self.charge = None
            self.next_charge = now+self.rules['charge']['offline']['period_seconds']
            for job in tuple(self.jobs.values()):
                if job['kind'] == 'charge':
                    self.jobs.pop(job['id'])
            return packets
        if self.pending is not None:
            packets = self._ground_poll()
            if packets:
                return packets
        if not self.ground:
            z, layer = self.boss['physical'][2:]
            paths = dict(center=[(*self.spec['center'], z, layer)])
            for i, p in enumerate(self.spec['native_waterfall_points']+self.spec['local_waterfall_points']):
                paths[f'circle:{i:02}'] = [(*p, z, layer)]
            self._request('layout', paths)
            return []
        if self.phase == 2 and self.weak_until and now >= self.weak_until:
            self._event('weakness-ended')
            self.weak_until = 0
            maximum = self.boss['dingli'][1]
            self.boss['dingli'] = maximum, maximum
            return [build_unit_powers(self.boss['actor'], hp=self.boss['hp'], dingli=self.boss['dingli'])]+self.r._notice('虚弱结束：再次绕到背后破定。')
        for job in tuple(self.jobs.values()):
            if job['kind'] == 'basic' and cast_locked:
                self._event('basic-cancel')
                self.jobs.pop(job['id'])
                return self.cast_visuals.end(job['id'],0x200)
            if now < job['due']:
                continue
            return self._hit(job, point) if self.contacts(job['id'], point) else self._miss(job)
        if self.flight:
            if now >= self.landing_due:
                self._event('land')
                self.flight = False
                self.boss.update(visible=True, enemy=True)
                self.landing_due = math.inf
                self.next_basic = now+1.5
                return self.cast_visuals.end('flight',0x400)+[self._boss_spawn(), build_unit_powers(self.boss['actor'], hp=self.boss['hp'], dingli=self.boss['dingli'])]+self.r._notice('九波水瀑结束，蛟王落地，可继续攻击。')
            if now >= self.wave_due:
                return self._wave_start()
            return []
        if self.charge is not None:
            return self._charge_poll(point)
        move_locked = now < npc_shangshan_move_until(self.boss)
        if move_locked and self.boss.get('step') and now < self.boss['step']['end_at']:
            self._event('move-cancel')
            self.boss['physical'], self.boss['wire'] = unit_position(self.boss, now)
            self.boss['step'] = None
            return [build_npc_stop(self.boss['actor'], self.boss['wire'], self.boss.get('owned_facing_radians', 0.))]
        if self.phase == 3:
            if not self.nodes:
                center, half = self.ground['center'][0], self.rules['final']['offline']['wall_half_extent']
                paths = {str(i): self._path((center[0]+dx*half, center[1]+dy*half, *center[2:]), center) for i, (dx, dy) in enumerate(((1, 0), (-1, 0), (0, 1), (0, -1)))}
                self._request('walls', paths)
            elif self.wall_turn == 'motion':
                packets = self._walls_motion()
                self.wall_turn = 'damage'
                if packets:
                    return packets
            if self.nodes and self.wall_turn != 'basic' and now >= self.next_wall_damage:
                job = self._job('wall', 116090, self.rules['final']['offline']['touch_max_hp_fraction'])
                packets = self._hit(job, point) if self.contacts(job['id'], point) else self._miss(job)
                if job['id'] not in self.jobs:
                    self.wall_turn = 'basic'
                return packets
        elif not cast_locked and self.weak_until <= now and now >= self.next_charge and (not self.boss.get('step') or now >= self.boss['step']['end_at']):
            origin = unit_position(self.boss, now)[0]
            facing = self.face if self.phase == 2 else float(self.boss.get('owned_facing_radians', self.face))
            end = origin[0]+math.cos(facing)*2000, origin[1]+math.sin(facing)*2000, *origin[2:]
            self._request('charge', dict(charge=self._path(origin, end)), begin=origin, direction=facing)
            return []
        origin = unit_position(self.boss, now)[0]
        if not cast_locked and self.weak_until <= now and now >= self.next_basic and self._near(point, origin, 400):
            self._event('basic')
            self.next_basic = now+1.5
            job=self._job('basic', 116070, 0)
            if self.phase == 3:
                self.wall_turn = 'motion'
            return [self.cast_visuals.begin(self.r,job['id'],116070,self.boss['actor'],routine=0x100)]
        if not move_locked and self.phase < 2 and self.pending is None and self.charge is None and point[3] == origin[3] and now >= self.boss.get('next_move', 0) and (not self.boss.get('step') or now >= self.boss['step']['end_at']):
            distance = math.dist(point[:2], origin[:2])
            travel = min(300, max(0, distance-300))
            if travel:
                destination = tuple(origin[i]+(point[i]-origin[i])*travel/distance for i in range(3))+(origin[3],)
                self._request('move', dict(move=self._path(origin, destination)), begin=origin)
        if self.phase == 3:
            self.wall_turn = 'motion'
        return []

    def state(self):
        if not self.active():
            return None
        return dict(token=self.token, round=self.round, title='蛟王', generation=self.epoch, phase=self.phase+1,
                    flight=self.flight, waterfall_wave=self.wave, weak_seconds=max(0, self.weak_until-self.r.clock()),
                    final_seconds=None if self.final_due is None else max(0, self.final_due-self.r.clock()), options=[])

    def interact(self, operation, token, round_number, command_id):
        raise ValueError('蛟王机制通过真实走位与技能完成')

    def cleanup(self):
        if self.closed:
            packets=self.terminal_packets;self.terminal_packets=[];return packets
        actors = list(self.nodes)
        packets = [build_npc_leave(actor) for actor in sorted(actors)]
        if actors and self.r.context is not None and self.scope() == self.bound_scope and any(str(actor) in self.r.context['hp'] for actor in actors):
            draft = copy.deepcopy(self.r.store.state)
            self._retire(draft, actors)
            self._event('cleanup', draft)
        self._install_retired(actors)
        packets.extend(self.cast_visuals.clear())
        self.closed = True
        self.pending = self.charge = None
        self.jobs.clear()
        self.knockbacks.clear()
        self.flight = False
        self.weak_until = 0
        self.ground.clear()
        return packets
