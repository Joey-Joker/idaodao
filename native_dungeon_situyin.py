"""司徒引：可击杀佛像、金佛阵和六佛座洗髓的离线运行。"""
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
import copy
import hashlib
import json
import math
import uuid

from npc_protocol import NpcSpawn, build_npc_spawn, build_npc_leave
from native_dungeon_packets import build_npc_walk_speed, _npc_ground_path
from native_dungeon_hazard import HazardHit
from native_dungeon_units import position as unit_position
from skill_protocol import build_cast_visual_probe
from native_dungeon_cast_visuals import CastVisuals


@lru_cache(maxsize=1)
def resources():
    data = json.loads((Path(__file__).resolve().parent / 'static/dungeons/reference_mechanics/situyin.json').read_bytes())
    if data['schema'] != 'offline-document-situyin-v1':
        raise ValueError('司徒引机制数据版本不符')
    return data


@dataclass(frozen=True)
class SituyinHit(HazardHit):
    kind: str = 'basic'
    job_id: int = 0

    @property
    def receipt(self):
        return f'situyin:{self.controller.token}:hit:{self.serial}:{self.job_id}:{self.kind}'

    def validate(self):
        m = self.controller
        job = m.jobs.get(self.job_id)
        if m.r.document_mechanics is not m or not m.active() or self.serial != m.serial or job is None:
            raise ValueError('司徒引来袭时点已变化')
        ordinary = self.skill_id if self.kind in ('basic', 'red_circle', 'frontal_line') else 0
        if job['kind'] != self.kind or job['source'] != self.source_actor or job['skill_id'] != self.skill_id or self.ordinary_skill != ordinary or self.source is not m.boss or not self.actors or self.actors != m.contacts(self.kind, self.position, self.job_id):
            raise ValueError('司徒引来袭来源或接触已变化')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        self.validate()
        if self.ordinary_skill:
            from native_dungeon_damage import quote_npc_attack, POLICY
            r = self.controller.r
            data = r._npc_data()
            node = copy.deepcopy(data['nodes'][str(self.skill_id)])
            node['selection'].update(distanceMin=0, distanceMax=100000, range=100000)
            plan = quote_npc_attack(self.skill_id, r._npc(self.source), defender, policy=POLICY,
                rng=r.rng, catalog_data=dict(data, nodes={**data['nodes'], str(self.skill_id): node}),
                aggregate_combo=False, incoming=incoming, incoming_modifiers=incoming_modifiers)
            plan.update(environmental=False, document_receipt=self.receipt, hazard_actors=self.actors)
            return plan
        plan = HazardHit.quote(self, defender, incoming=incoming, incoming_modifiers=None)
        plan['notes'] = ['司徒引附件的离线金阵/洗髓比例伤害；实际职业防御与Store须经共享来袭链结算。']
        return plan

    def prepare_shared(self, draft):
        if draft.powers[0][0] <= 0:
            return self.controller._retire(draft, self.controller.nodes)
        return []

    def committed(self, plan):
        m = self.controller
        if self.receipt not in m.r.context['casts']:
            raise ValueError('司徒引来袭尚未提交')
        m.serial += 1
        m.round += 1
        m._resolved(self.job_id, hit=any(v['hit'] for v in plan['hits']))


class Situyin:
    def __init__(self, runtime):
        self.r = runtime
        self.boss = runtime.boss
        self.mid = str(runtime.context['map_id'])
        self.challenge = self.mid == '11609'
        self.spec = resources()['encounters'][self.mid]
        self.rules = resources()['rules']
        self.token = uuid.uuid4().hex
        self.bound_scope = self.scope()
        self.closed = self.failed = False
        self.started = None
        self.phase = self.phase_target = 0
        self.round = 0
        self.serial = 1
        self.generation = self.query_serial = self.job_serial = 0
        self.nodes = {}
        self.ground = {}
        self.pending = None
        self.retry = 0
        self.jobs = {}
        self.cast_visuals = CastVisuals()
        self.history = []
        self.centered = False
        self.center_path = None
        self.p2_started = None
        self.waves = []
        self.wave_active = None
        self.wave_cleared_at = None
        self.gold_active = False
        self.next_gold_tick = math.inf
        self.next_washing = math.inf
        self.washing_round = 0
        self.mark = None
        self.bonus_until = 0
        self.commands = []
        self.next_basic = self.next_circle = self.next_line = math.inf
        from native_dungeon_lianhua_input import NativeLianhua
        self.native = NativeLianhua(self, 112931)

    def active(self):
        return not self.closed and not self.failed and self.scope() == self.bound_scope and self.r.active() and self.r.boss is self.boss and self.boss['hp'][0] > 0 and self.r.store.state.powers[0][0] > 0

    def scope(self):
        return self.r.mall.actor, self.r.context['map_id'], self.r.scene, self.r.instance

    def barrier_ready(self):
        if not self.centered:
            return False
        sample = self.r._sample()
        # 原1号围墙距中心最短2508cm；预留玩家碰撞半径后再封墙。
        return sample is not None and self._near(sample[0], self.ground['center'][0], 2300)

    def open_stage(self, job, position):
        return None, []

    def inside(self, job, position):
        return None

    def block(self, job, position, plan):
        return None

    def accepted(self, key, cast):
        return []

    def action_committed(self):
        return []

    def _event(self, tag, draft=None):
        if self.scope() != self.bound_scope:
            raise ValueError('司徒引事件所属场景已变化')
        if draft is None:
            draft = copy.deepcopy(self.r.store.state)
        receipt = f'situyin:{self.token}:event:{self.round}:{tag}'
        if receipt in self.r.context['casts']:
            raise ValueError('司徒引事件重复提交')
        draft.travel['instance']['casts'] = (draft.travel['instance']['casts'] + [receipt])[-256:]
        self.r._commit(draft)
        self.round += 1

    def store_committed(self):
        if self.closed:
            return
        hp, maximum = self.r.context['hp'][str(self.boss['actor'])]
        if hp > 0:
            percent = hp * 100 / maximum
            self.phase_target = 2 if percent <= self.rules['phases']['p3_percent'] else 1 if percent <= self.rules['phases']['p2_percent'] else 0

    def prepare_death(self, draft, node):
        if node is self.boss:
            self._retire(draft, self.nodes)

    def project(self, c):
        if c.actor_id == self.boss['actor']:
            bonus = (self.r.mall.actor, 1 + self.rules['seats']['bonus_fraction']) if self.active() and self.r.clock() < self.bonus_until else ()
            return replace(c, damage_bonus_from_actor=bonus)
        if not self.active() or c.actor_id not in self.nodes or 'situyin-document' in c.adapter_notes:
            return c
        n = self.nodes[c.actor_id]
        return replace(c, position=unit_position(n, self.r.clock())[0], visible=n['visible'], enemy=n['enemy'],
            hp_floor=c.hp if n['service'] else 0, adapter_notes=(*c.adapter_notes, 'situyin-document'))

    def _controlled(self, actor):
        entry = getattr(self.r.c.active[0], 'entry_skills', None)
        return bool(entry and entry.controlled(actor)) or actor == self.r.mall.actor and self.r.clock() < self.r.document_control.stagger_until

    def _near(self, a, b, radius, height=300):
        return a[3] == b[3] and abs(a[2] - b[2]) <= height and math.dist(a[:2], b[:2]) <= radius

    def _grounded(self, point):
        from native_air_fact import project
        sample = self.r.entry_sample(self.r.scene, self.r.mall.actor, self.r.context['map_id'])
        if sample is None or project(dict(scope=self.scope()), sample).get('original_native_is_air') is not False:
            return False
        return point[3] == self.ground['center'][0][3]

    def _node(self, template, kind, physical, wire, slot, name, **extra):
        a = self.spec['npcs'][str(template)]['attributes']
        service = kind != 'statue'
        hp = 1 if service else int(a['nMAX_HP'])
        dingli = 0 if service else int(a['nMAX_DINGLI'])
        actor = (2 << 48) | int.from_bytes(hashlib.sha256(f'{self.token}:{self.generation}:{kind}:{slot}'.encode()).digest()[:6], 'big')
        row = dict(boss_id=1, template_id=template, name=name, level=int(a['nLevel']), max_hp=hp, skills=[],
            original_definition=dict(attributes=a), position=dict(x=wire[0], y=wire[1], z=wire[2], layer=wire[3]))
        return dict(actor=actor, row=row, hp=(hp, hp), dingli=(dingli, dingli), kind=kind, slot=int(slot),
            physical=physical, wire=wire, step=None, visible=True, enemy=not service, service=service,
            aggro=False, phase=0, next_attack=math.inf, skill_ready={}, skill_index=0, last_move=0,
            target_is_boss=False, owned_facing_radians=0., owned_facing_verified=True,
            owned_facing_origin='司徒引核地形候选', born=self.r.clock(), **extra)

    def _spawn_packet(self, n):
        a = n['row']['original_definition']['attributes']
        w = n['wire']
        return build_npc_spawn(NpcSpawn(n['actor'], n['row']['template_id'], *w[:3], layer=w[3],
            name=n['row']['name'], level=n['row']['level'], hp=n['hp'],
            camp=0 if n['service'] else int(a['dwGang']), nature=0 if n['service'] else int(a['dwAttitude'])))

    def _retire(self, draft, actors):
        actors = set(actors)
        ctx = draft.travel['instance']
        for actor in actors:
            ctx['hp'].pop(str(actor), None)
        ctx['dead'] = [a for a in ctx['dead'] if a not in actors]
        return [build_npc_leave(a) for a in actors]

    def _install(self, made=(), retired=()):
        for actor in retired:
            node = self.nodes.pop(actor)
            if self.r.dungeon_units.get(actor) is node:
                self.r.dungeon_units.pop(actor)
        for n in made:
            self.nodes[n['actor']] = n
            self.r.dungeon_units[n['actor']] = n
        if made:
            self.generation += 1

    def _path(self, a, b):
        count = max(1, math.ceil(math.dist(a[:2], b[:2]) / 300))
        return [tuple(a[j] + (b[j] - a[j]) * i / count for j in range(3)) + (a[3],) for i in range(count + 1)]

    def _request(self, kind, paths, **extra):
        if self.pending is not None or self.r.clock() < self.retry:
            return
        points, layout = [], []
        for key, path in paths.items():
            for i, point in enumerate(path):
                points.append(dict(key=f'sty:{self.token}:{self.query_serial}:{key}:{i}', x=round(point[0]), y=round(point[1]), layer=point[3]))
                layout.append((key, i))
        ticket = self.r.terrain.request(self.r.scene, self.r.mall.actor, self.r.context['map_id'], points, self.boss['wire'][2])
        if ticket:
            self.pending = dict(kind=kind, paths=paths, points=points, layout=layout, ticket=ticket, answer=None,
                deadline=self.r.clock() + self.rules['geometry']['ground_timeout'], phase=self.phase, extra=extra)
            self.query_serial += 1
        else:
            self.retry = self.r.clock() + 1

    def _cancel_ground(self):
        if self.pending is not None:
            ticket = self.pending['ticket']
            self.pending = None
            self.r.terrain.cancel_height(ticket)

    def _ground_poll(self):
        q = self.pending
        now = self.r.clock()
        if q['kind'] in ('wave', 'seats') and q['phase'] != self.phase_target:
            self._cancel_ground()
            return []
        if q['answer'] is None:
            q['answer'] = self.r.terrain.take(q['ticket'])
        answer = q['answer']
        if answer is None and now < q['deadline']:
            return []
        rows = {v['key']: v for v in (answer or {}).get('points', ()) if v.get('ok')}
        valid = answer is not None and now <= q['deadline'] and answer.get('scene') == self.r.scene
        paths, wires, heights = {}, {}, {}
        for point, (key, i) in zip(q['points'], q['layout']):
            v = rows.get(point['key'])
            if v is None or (v['x'], v['y'], v.get('layer')) != (point['x'], point['y'], point['layer']) or not all(type(v.get(k)) in (int, float) and math.isfinite(v[k]) for k in ('physical_z', 'wire_z')) or abs(v['physical_z'] - heights.get(key, q['paths'][key][0][2])) > self.rules['geometry']['ground_max_step']:
                valid = False
                break
            heights[key] = v['physical_z']
            paths.setdefault(key, []).append((point['x'], point['y'], v['physical_z'], point['layer']))
            wires.setdefault(key, []).append((point['x'], point['y'], round(v['wire_z']), point['layer']))
        if not valid:
            self._cancel_ground()
            self.retry = now + 1
            return []
        return self._ground_ready(q, paths, wires)

    def _ground_ready(self, q, paths, wires):
        kind = q['kind']
        now = self.r.clock()
        made, retired = [], []
        if kind == 'wave':
            for key in paths:
                template = self.rules['statues']['challenge_templates' if self.challenge else 'normal_templates'][int(key) - 45]
                name = self.spec['npcs'][str(template)]['attributes']['szName']
                made.append(self._node(template, 'statue', paths[key][0], wires[key][0], key, name))
            if not any(n['kind'] == 'gold' for n in self.nodes.values()):
                for index in self.rules['gold_formation']['instances']:
                    point, wire = self.ground[str(index)]
                    made.append(self._node(20185401, 'gold', point, wire, str(index), '金佛阵'))
        elif kind == 'seats':
            retired = [a for a, n in self.nodes.items() if n['kind'] == 'seat']
            durations = self.rules['seats']['countdown_seconds']
            for key in paths:
                index = int(key) - 45
                duration = durations[(index + self.washing_round) % len(durations)]
                template = self.rules['statues']['challenge_templates' if self.challenge else 'normal_templates'][index]
                made.append(self._node(template, 'seat', paths[key][0], wires[key][0], key,
                    '佛座' + str(index + 1), expires=now + duration, occupied=False, seat_generation=self.washing_round + 1))
        draft = copy.deepcopy(self.r.store.state)
        packets = self._retire(draft, retired)
        for n in made:
            draft.travel['instance']['hp'][str(n['actor'])] = list(n['hp'])
        packets += [self._spawn_packet(n) for n in made]
        self._event(kind + '-ground', draft)
        self._install(made, retired)
        if kind == 'layout':
            self.ground = {key: (path[0], wires[key][0]) for key, path in paths.items()}
            self.started = now
            self.next_basic = now + self.rules['basic']['first']
            self.next_circle = now + self.rules['red_circle']['first']
            self.next_line = now + self.rules['frontal_line']['first']
        elif kind == 'center':
            path = paths['center']
            lengths = [math.dist(a[:3], b[:3]) for a, b in zip(path, path[1:])]
            total = sum(lengths)
            if total:
                speed = 700
                self.boss['step'] = dict(path=path, wires=wires['center'], lengths=lengths, begin=now, end_at=now + total / speed, speed=speed)
                angle = math.atan2(path[-1][1] - path[0][1], path[-1][0] - path[0][0])
                packets += [build_npc_walk_speed(self.boss['actor'], speed), _npc_ground_path(self.boss['actor'], wires['center'], angle, speed=speed)]
            else:
                self.centered = True
                self.boss['leash_center'] = path[-1]
            self.center_path = path
        elif kind == 'wave':
            actors = [n['actor'] for n in made if n['kind'] == 'statue']
            self.waves.append(actors)
            self.wave_active = dict(actors=actors, deadline=now + self.rules['gold_formation']['wave_clear_deadline'])
            self.wave_cleared_at = None
            self.gold_active = True
            self.next_gold_tick = now + self.rules['gold_formation']['tick_seconds']
            packets += self.r._notice(f'第{len(self.waves)}/3批佛像{len(actors)}尊；45秒内真实击杀，阵内免持续掉血。')
            packets += [self.cast_visuals.begin(self.r, ('gold', n['actor']), self.rules['gold_formation']['carrier'], n['actor'], routine=0x100) for n in made if n['kind'] == 'gold']
        elif kind == 'seats':
            self.washing_round += 1
            count = min(self.washing_round, self.rules['washing']['later_challenge_count']) if self.challenge else 1
            self.mark = dict(generation=self.washing_round, remaining=count, required=count,
                expires=now + self.rules['washing']['mark_seconds'], seated=[])
            self.next_washing = now + self.rules['washing']['interval']
            packets += self.r._notice(f'洗髓第{self.washing_round}轮：单人需依次入{count}个不同佛座；靠近后使用调息洗髓或在导航中入座，倒计时到0不可用。')
        self.pending = None
        return packets

    def _change_phases(self):
        if self.phase_target == self.phase:
            return []
        now = self.r.clock()
        retired = list(self.nodes) if self.phase_target == 2 else []
        draft = copy.deepcopy(self.r.store.state)
        packets = self._retire(draft, retired)
        self._event('phase:' + str(self.phase_target), draft)
        self._install(retired=retired)
        self.phase = self.phase_target
        packets.extend(self.cast_visuals.clear())
        self.jobs.clear()
        self._cancel_ground()
        self.r.document_control.ground = None
        if self.phase == 1:
            self.p2_started = now
        elif self.phase == 2:
            self.next_circle = self.next_line = self.next_gold_tick = math.inf
            self.gold_active = False
            self.wave_active = None
            self.next_washing = now + self.rules['washing']['first_after_p3']
        packets += self.r._notice('P2：击杀外圈佛像，金佛阵内免机制掉血。' if self.phase == 1 else '39%洗髓：六佛座倒计时，点名后靠近使用调息洗髓，或在导航中入座。')
        return packets

    def _job(self, kind, warning, **values):
        self.job_serial += 1
        now = self.r.clock()
        job = dict(id=self.job_serial, kind=kind, opened=now, due=now + warning, source=self.boss['actor'])
        job.update(values)
        self.jobs[job['id']] = job
        return job

    def _open_attack(self, kind, point):
        conf = self.rules[kind]
        origin = unit_position(self.boss, self.r.clock())[0]
        angle = math.atan2(point[1] - origin[1], point[0] - origin[0])
        self._event(kind + '-open')
        job = self._job(kind, conf['warning_seconds'] if kind != 'basic' else 0,
            skill_id=conf['carrier'], origin=origin, direction=angle)
        self.boss.update(owned_facing_radians=angle, owned_facing_verified=True)
        key = {'basic': 'next_basic', 'red_circle': 'next_circle', 'frontal_line': 'next_line'}[kind]
        setattr(self, key, self.r.clock() + conf['interval'])
        return [self.cast_visuals.begin(self.r, job['id'], conf['carrier'], self.boss['actor'], routine=0x100, direction=angle)]

    def contacts(self, kind, point, job_id):
        job = self.jobs.get(job_id)
        if job is None or job['kind'] != kind or self.r.clock() < job['due']:
            return ()
        if kind in ('gold', 'mark_failure'):
            inside = bool(job['contact'])
        elif self._controlled(self.boss['actor']):
            inside = False
        elif kind == 'basic':
            inside = self._near(point, job['origin'], self.rules['basic']['selection_range'])
        elif kind == 'red_circle':
            conf = self.rules[kind]
            inside = self._near(point, job['origin'], conf['radius'], conf['height'])
        else:
            conf = self.rules[kind]
            dx, dy = point[0] - job['origin'][0], point[1] - job['origin'][1]
            along = dx * math.cos(job['direction']) + dy * math.sin(job['direction'])
            across = -dx * math.sin(job['direction']) + dy * math.cos(job['direction'])
            inside = point[3] == job['origin'][3] and abs(point[2] - job['origin'][2]) <= conf['height'] and 0 <= along <= conf['length'] and abs(across) <= conf['width'] / 2
        return (self.boss['actor'],) if inside else ()

    def _hit(self, job, point):
        kind = job['kind']
        fraction = self.rules['gold_formation']['outside_max_hp_fraction'] if kind == 'gold' else self.rules['washing']['failure_max_hp_fraction'] if kind == 'mark_failure' else 0
        damage = math.ceil(self.r.store.state.powers[0][1] * fraction)
        hit = SituyinHit(self, self.serial, self.contacts(kind, point, job['id']), tuple(point), damage,
            skill_id=job['skill_id'], source_actor=self.boss['actor'],
            ordinary_skill=job['skill_id'] if kind in ('basic', 'red_circle', 'frontal_line') else 0, kind=kind, job_id=job['id'])
        packets = self.r._attack(point, environment=hit)
        if job['id'] not in self.jobs:packets.extend(self.cast_visuals.end(job['id'], 0x400))
        if not self.active():packets.extend(self.cast_visuals.clear())
        return packets

    def _resolved(self, job_id, *, hit=False):
        job = self.jobs.pop(job_id)
        now = self.r.clock()
        self.history.append(dict(kind=job['kind'], at=now, hit=hit))
        if job['kind'] == 'gold':
            self.next_gold_tick = now + self.rules['gold_formation']['tick_seconds']
        if job['kind'] == 'mark_failure':
            self.failed = self.r.store.state.powers[0][0] <= 0
            if not self.failed:
                self.mark['expires'] = now + self.rules['washing']['failure_retry_seconds']
        if self.r.store.state.powers[0][0] <= 0:
            self.mark = None
            self.bonus_until = 0

    def _gold_safe(self, point):
        conf = self.rules['gold_formation']
        return self.gold_active and self._grounded(point) and any(self._near(point, self.ground[str(i)][0], conf['radius'], conf['height']) for i in conf['instances'])

    def control_proposal(self, environment, plan, incoming, position):
        from native_dungeon_control import HitControl, AwaitGround
        environment.validate()
        if environment.kind != 'frontal_line' or not any(v['hit'] for v in plan['hits']) or plan['killed']:
            return None
        r = self.r
        control = r.document_control
        entry = getattr(r.c.active[0], 'entry_skills', None)
        state = entry.state if entry is not None else None
        from native_career_incoming import Controller
        for stage in incoming.stages:
            modifiers = getattr(stage.transition, 'modifiers', {})
            if modifiers.get('immune_control') or modifiers.get('immune_all'):
                return None
            if type(stage.controller) is Controller:
                state = stage.transition.effects.state
                if any(a['kind'] in ('cancel_incoming_control', 'prevent_control') for a in stage.transition.batch.actions):
                    return None
        if entry is not None:
            from native_career_sequence_immunity import active
            leases = (state or {}).get('status', {}).get('career_effect_leases', {}).values()
            if any(v['target'] == r.mall.actor and tuple(v['scope']) == self.scope() and active(entry, v, r.clock()) and (v.get('sequence_owner') or r.clock() < v['until']) and v.get('modifiers', {}).get('immune_control') for v in leases):
                return None
        key = (r.instance, id(self.boss), environment.skill_id, r.flow)
        conf = self.rules['frontal_line']
        pending = control.ground
        begin, wire = r._sample()
        if pending is None or pending['key'] != key:
            angle = self.jobs[environment.job_id]['direction']
            distance = conf['knockback_distance']
            points = [dict(key=f'司徒引击退:{self.token}:{r.flow}:{i}', x=round(begin[0] + math.cos(angle) * distance * i / 3), y=round(begin[1] + math.sin(angle) * distance * i / 3), layer=begin[3]) for i in range(4)]
            ticket = r.terrain.request(r.scene, r.mall.actor, r.context['map_id'], points, wire[2])
            if not ticket:
                return HitControl(control, key, 0, conf['knockback_seconds'], label='司徒引直线击退')
            control.ground = dict(key=key, ticket=ticket, begin=begin, wire=wire, points=points, angle=angle, deadline=r.clock() + 2, answer=None)
            raise AwaitGround()
        if pending['answer'] is None:
            pending['answer'] = r.terrain.take(pending['ticket'])
        answer = pending['answer']
        if answer is None and r.clock() < pending['deadline']:
            raise AwaitGround()
        valid = answer is not None and r.clock() <= pending['deadline'] and answer.get('scene') == r.scene and begin[3] == pending['begin'][3] and math.dist(begin[:3], pending['begin'][:3]) <= 60
        path = []
        rows = {v['key']: v for v in (answer or {}).get('points', ()) if v.get('ok')}
        height = begin[2]
        if valid:
            for point in pending['points']:
                value = rows.get(point['key'])
                if value is None or (value['x'], value['y'], value.get('layer')) != (point['x'], point['y'], point['layer']) or not all(type(value.get(k)) in (int, float) and math.isfinite(value[k]) for k in ('physical_z', 'wire_z')) or abs(value['physical_z'] - height) > self.rules['geometry']['ground_max_step']:
                    break
                height = value['physical_z']
                path.append((point['x'], point['y'], round(value['wire_z']), point['layer']))
        if len(path) > 1:
            path[0] = tuple(round(v) for v in wire)
        else:
            path = []
        return HitControl(control, key, 0, conf['knockback_seconds'], tuple(path), pending['angle'], '司徒引直线击退')

    def _settle_statues(self, now):
        packets = []
        current = self.wave_active
        if current is not None:
            all_dead = all(self.r.context['hp'][str(a)][0] <= 0 for a in current['actors'])
            if all_dead:
                draft = copy.deepcopy(self.r.store.state)
                packets += self._retire(draft, current['actors'])
                self._event('wave-cleared', draft)
                self._install(retired=current['actors'])
                self.wave_active = None
                self.wave_cleared_at = now
                if not self.gold_active:
                    packets.extend(self.cast_visuals.begin(self.r, ('gold', n['actor']), self.rules['gold_formation']['carrier'], n['actor'], routine=0x100) for n in self.nodes.values() if n['kind'] == 'gold')
                self.gold_active = True
                packets += self.r._notice('本批佛像已真实清除，金佛阵恢复。')
            elif self.gold_active and now >= current['deadline']:
                self._event('formation-failed')
                self.gold_active = False
                for n in self.nodes.values():
                    if n['kind'] == 'gold':packets.extend(self.cast_visuals.end(('gold', n['actor']), 0x400))
                packets += self.r._notice('佛像未清，金佛阵失效；清完本批恢复。')
        return packets

    def _poll_statues(self):
        now = self.r.clock()
        packets = self._settle_statues(now)
        if self.wave_active is not None or len(self.waves) >= 3 or self.pending is not None:
            return packets
        if self.wave_cleared_at is not None and now < self.wave_cleared_at + self.rules['statues']['minimum_gap_after_clear']:
            return packets
        number = len(self.waves)
        conf = self.rules['statues']['waves'][number]
        hp, maximum = self.r.context['hp'][str(self.boss['actor'])]
        due = now >= self.p2_started + self.rules['statues']['first_after_p2'] if number == 0 else hp * 100 / maximum <= conf['hp_percent'] or now >= self.p2_started + conf['elapsed_p2']
        if due:
            self._request('wave', {str(i): [self.ground[str(i)][0]] for i in conf['instances']})
        return packets

    def _queue_mark_failure(self, now):
        mark = self.mark
        if (mark is not None and mark['remaining'] > 0 and now >= mark['expires']
                and not any(job['kind'] == 'mark_failure' for job in self.jobs.values())):
            self._event('washing-failed')
            self._job('mark_failure', 0, skill_id=self.rules['washing']['windup_carrier'], contact=True)

    def poll_without_position(self):
        self.store_committed()
        packets = self._change_phases()
        if packets:
            return packets
        now = self.r.clock()
        if self.phase == 1:
            return self._settle_statues(now)
        if self.phase == 2:
            self._queue_mark_failure(now)
        return []

    def poll(self):
        packets = self._poll()
        return packets + self.native.sync()

    def _poll(self):
        from native_zhenwu_visual_resources import npc_shangshan_cast_until
        if not self.active():
            return self.cleanup()
        sample = self.r._sample()
        if sample is None:
            return self.poll_without_position()
        point = sample[0]
        now = self.r.clock()
        packets = []
        self.store_committed()
        if self.pending is not None:
            packets += self._ground_poll()
            if packets:return packets
        if not self.ground:
            z, layer = self.boss['physical'][2:]
            paths = dict(center=[(*self.rules['geometry']['arena_center'], z, layer)])
            for row in resources()['original_bindings']['geometry']['original_layout'][self.mid]['points']:
                a = row['attributes']
                paths[a['InstanceID']] = [(int(a['PosX']), int(a['PosY']), z, layer)]
            self._request('layout', paths)
            return packets
        packets += self._change_phases()
        if self.boss['step'] is not None:
            self.boss['physical'], self.boss['wire'] = unit_position(self.boss, now)
            if now >= self.boss['step']['end_at']:
                self.boss['step'] = None
                self.centered = True
                self.boss['leash_center'] = self.ground['center'][0]
        if not self.centered:
            if self.boss['step'] is None:
                self._request('center', dict(center=self._path(self.boss['physical'], self.ground['center'][0])))
            return packets
        blocked = now < npc_shangshan_cast_until(self.boss)
        for job in tuple(self.jobs.values()):
            if blocked and job['kind'] in ('basic', 'red_circle', 'frontal_line'):
                self._event('cast-cancel:' + str(job['id']))
                control = self.r.document_control
                key = (self.r.instance, id(self.boss), job['skill_id'])
                if job['kind'] == 'frontal_line' and control.ground and control.ground['key'][:3] == key:
                    control.ground = None
                self._resolved(job['id'])
                packets.extend(self.cast_visuals.end(job['id'], 0x200))
                continue
            if now < job['due']:
                continue
            if self.contacts(job['kind'], point, job['id']):
                return packets + self._hit(job, point)
            self._event('miss:' + str(job['id']))
            self._resolved(job['id'])
            packets.extend(self.cast_visuals.end(job['id'], 0x400))
        if self.phase == 1:
            packets += self._poll_statues()
            if self.waves and now >= self.next_gold_tick and not any(j['kind'] == 'gold' for j in self.jobs.values()):
                self._event('gold-tick-open')
                self._job('gold', 0, skill_id=self.rules['gold_formation']['carrier'], contact=not self._gold_safe(point))
        if self.phase == 2:
            self._queue_mark_failure(now)
            if now >= self.next_washing and (self.mark is None or self.mark['remaining'] == 0):
                self._request('seats', {str(i): [self.ground[str(i)][0]] for i in self.rules['seats']['instances']})
        if not blocked and not self._controlled(self.boss['actor']):
            attacks = [('basic', self.next_basic)]
            if self.phase < 2:
                attacks += [('red_circle', self.next_circle), ('frontal_line', self.next_line)]
            for kind, due in attacks:
                if now >= due and not any(j['kind'] == kind for j in self.jobs.values()):
                    if kind != 'basic' or self._near(point, self.boss['physical'], self.rules['basic']['selection_range']):
                        packets += self._open_attack(kind, point)
        return packets

    def state(self):
        if not self.active():
            return None
        now = self.r.clock()
        sample = self.r._sample()
        point = sample[0] if sample else None
        actionable = bool(self.ground) and point is not None and not self._controlled(self.r.mall.actor) and self._grounded(point)
        operations = []
        zones = []
        for node in self.nodes.values():
            if node['kind'] != 'seat':
                continue
            remaining = max(0, node['expires'] - now)
            enabled = actionable and self.mark is not None and self.mark['remaining'] > 0 and now < self.mark['expires'] and node['seat_generation'] == self.mark['generation'] and remaining > 0 and not node['occupied'] and self._near(point, node['physical'], self.rules['seats']['interaction_radius'], self.rules['seats']['interaction_height'])
            status = '已入座' if node['occupied'] else f'余{remaining:.1f}秒' if remaining else '已到期'
            distance = '' if point is None else '·不同层' if point[3] != node['physical'][3] else f'·距{math.dist(point[:2], node["physical"][:2])/100:.1f}米'
            operations.append(dict(id='sit:' + str(node['actor']), label=node['row']['name'] + '·' + status + distance, enabled=bool(enabled)))
            zones.append(dict(kind='seat', position=list(node['physical']), radius=self.rules['seats']['interaction_radius'],
                label=node['row']['name'], detail=status, available=bool(enabled), active=not node['occupied'] and remaining > 0))
        text = f'P{self.phase+1}；佛像{len(self.waves)}/3批；金阵' + ('有效' if self.gold_active else '无保护') + '。'
        if self.mark is not None:
            text += f' 洗髓第{self.washing_round}轮，尚余{self.mark["remaining"]}印、{max(0,self.mark["expires"]-now):.1f}秒。'
        if now < self.bonus_until:
            text += f' 洗髓增伤25%余{self.bonus_until-now:.1f}秒。'
        geometry = None
        if point is not None and self.ground:
            for index, node in enumerate(n for n in self.nodes.values() if n['kind'] == 'gold'):
                zones.append(dict(kind='safe', position=list(node['physical']), radius=self.rules['gold_formation']['radius'],
                    label='金阵' + str(index + 1), detail='保护有效' if self.gold_active else '保护失效', available=False, active=self.gold_active))
            warnings = []
            for job in self.jobs.values():
                if job['kind'] not in ('red_circle', 'frontal_line'):
                    continue
                conf = self.rules[job['kind']]
                shape = dict(radius=conf['radius']) if job['kind'] == 'red_circle' else dict(length=conf['length'], width=conf['width'], direction=job['direction'])
                warnings.append(dict(position=list(job['origin']), label='红圈' if job['kind'] == 'red_circle' else '正面击退',
                    remaining=max(0, job['due'] - now), **shape))
            geometry = dict(kind='lianhua', name='司徒引', center=list(self.ground['center'][0]), player=list(point),
                boss=dict(position=list(unit_position(self.boss, now)[0]), hp=list(self.boss['hp'])), zones=zones, warnings=warnings,
                units=[dict(kind='statue', label=n['row']['name'], position=list(n['physical']), radius=80, hp=list(n['hp']))
                    for n in self.nodes.values() if n['kind'] == 'statue' and n['hp'][0] > 0],
                guidance='靠近佛座后使用调息洗髓或点击对应入座按钮；金阵只免除阵外持续掉血。')
        return dict(token=self.token, round=self.round, title='司徒引 · 金佛阵与洗髓', text=text, operations=operations, geometry=geometry)

    def interact(self, operation, token, round_id, command_id, *, native=False):
        view = self.state()
        if view is None or token != self.token or round_id != self.round or type(command_id) is not str or not 1 <= len(command_id) <= 160 or command_id in self.commands:
            raise ValueError('司徒引入座指令已过期')
        selected = next((v for v in view['operations'] if v['id'] == operation), None)
        if selected is None or not selected['enabled']:
            raise ValueError('须被洗髓点名、落地靠近未占且未过期的本轮佛座')
        node = self.nodes[int(operation.split(':')[1])]
        self._event('sit:' + command_id)
        node['occupied'] = True
        self.mark['remaining'] -= 1
        self.mark['seated'].append(node['actor'])
        self.bonus_until = self.r.clock() + self.rules['seats']['bonus_seconds']
        self.commands = (self.commands + [command_id])[-256:]
        return self.r._notice(f'已解除一印，剩余{self.mark["remaining"]}印；对司徒引增伤25%持续20秒，不叠加。') + ([] if native else self.native.sync())

    def cleanup(self, *, send_leave=True):
        if self.closed:
            return self.native.clear()
        retired = list(self.nodes)
        if retired and self.r.context is not None and self.scope() == self.bound_scope:
            draft = copy.deepcopy(self.r.store.state)
            packets = self._retire(draft, retired)
            if any(str(actor) in self.r.context['hp'] or actor in self.r.context['dead'] for actor in retired):
                self._event('cleanup', draft)
            self._install(retired=retired)
        else:
            packets = []
            self._install(retired=retired)
        if not send_leave:packets = []
        packets.extend(self.cast_visuals.clear())
        packets.extend(self.native.clear())
        self.closed = True
        self._cancel_ground()
        self.jobs.clear()
        self.mark = None
        self.bonus_until = 0
        self.gold_active = False
        control = self.r.document_control
        if control.actor == self.boss['actor'] and control.label == '司徒引直线击退':
            control.stagger_until = 0
            control.ground = None
        return packets
