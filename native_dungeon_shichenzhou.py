"""释沉舟：黑白莲花、分身、移动圈与高防持续伤害。"""
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
import copy
import hashlib
import json
import math
import uuid

from npc_protocol import NpcSpawn, build_npc_spawn, build_npc_leave
from native_dungeon_packets import build_npc_walk_speed, build_npc_stop, _npc_ground_path
from native_dungeon_hazard import HazardHit
from native_zhenwu_visual_resources import npc_shangshan_cast_until, npc_shangshan_move_until
from native_dungeon_units import position as unit_position
from skill_protocol import build_cast_visual_probe
from native_dungeon_cast_visuals import CastVisuals


@lru_cache(maxsize=1)
def resources():
    data = json.loads((Path(__file__).resolve().parent / 'static/dungeons/reference_mechanics/shichenzhou.json').read_bytes())
    if data['schema'] != 'offline-document-shichenzhou-v1':
        raise ValueError('释沉舟候选数据版本不符')
    return data


@dataclass(frozen=True)
class ShichenzhouHit(HazardHit):
    job_id: int = 0

    @property
    def receipt(self):
        m = self.controller
        return f'shichenzhou:{m.token}:{m.epoch}:hit:{self.serial}:{self.job_id}'

    def validate(self):
        m = self.controller
        job = m.jobs.get(self.job_id)
        if m.r.document_mechanics is not m or not m.active() or self.serial != m.serial or job is None:
            raise ValueError('释沉舟来袭已换代')
        ordinary = 113300 if job['kind'] == 'basic' else 0
        if (self.source_actor, self.skill_id, self.ordinary_skill, self.damage) != (job['source'], job['skill'], ordinary, job['damage']) or self.source is None or self.source['hp'][0] <= 0 or not self.actors or self.actors != m.contacts(self.job_id, self.position):
            raise ValueError('释沉舟来袭来源、伤害或接触已变化')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        self.validate()
        plan = HazardHit.quote(self, defender, incoming=incoming, incoming_modifiers=incoming_modifiers)
        plan['notes'] = ['释沉舟原113300普攻或明确离线百分比机关。']
        return plan

    def prepare_shared(self, draft):
        self.validate()
        m = self.controller
        job = m.jobs[self.job_id]
        terminal = draft.powers[0][0] <= 0 or draft.travel['instance']['hp'][str(m.boss['actor'])][0] <= 0
        retired = list(m.nodes) if terminal else [job['flower']] if job['kind'] == 'wrong_flower' else []
        return m._retire(draft, retired)

    def committed(self, plan):
        m = self.controller
        job = m.jobs.get(self.job_id)
        if self.receipt not in m.r.context['casts'] or self.serial != m.serial or job is None or job['epoch'] != m.epoch:
            raise ValueError('释沉舟来袭未经Store提交或重复安装')
        terminal = m.r.store.state.powers[0][0] <= 0 or m.r.context['hp'][str(m.boss['actor'])][0] <= 0
        if terminal and any(str(actor) in m.r.context['hp'] for actor in m.nodes):
            raise ValueError('释沉舟致死来袭未在同一Store移除全部附属单位')
        if job['kind'] == 'wrong_flower':
            if str(job['flower']) in m.r.context['hp']:
                raise ValueError('释沉舟伤害与花消费未在同一Store提交')
            if not terminal:
                m._install(retired=[job['flower']])
            if job['command']:
                m.commands = (m.commands + [job['command']])[-256:]
        if job['kind'] == 'circle':
            m.swept.clear()
            m.next_circle_damage = m.r.clock() + m.rules['circles']['damage_tick_seconds']
        if job['kind'] == 'final':
            m.next_dot = m.r.clock() + m.rules['final']['dot_tick_seconds']
        m.serial += 1
        m.round += 1
        m.jobs.pop(self.job_id)
        m.history.append(dict(kind=job['kind'], at=m.r.clock(), hit=any(h['hit'] for h in plan['hits']), damage=plan['damage']))
        if terminal:
            m.terminal_packets = m.cast_visuals.end(self.job_id,0x400)+m.cast_visuals.clear()
            m.terminal_packets += m.cleanup(send_leave=False)


class Shichenzhou:
    def __init__(self, runtime):
        self.r = runtime
        self.boss = runtime.boss
        self.mid = str(runtime.context['map_id'])
        self.challenge = self.mid == '11609'
        self.spec = resources()['encounters'][self.mid]
        self.rules = resources()['rules']
        self.token = uuid.uuid4().hex
        self.bound_scope = self.scope()
        self.closed = False
        self.epoch = self.round = self.generation = self.query_serial = self.job_serial = 0
        self.serial = 1
        self.phase = 0
        self.nodes, self.jobs, self.ground = {}, {}, {}
        self.cast_visuals = CastVisuals()
        self.terminal_packets = []
        self.pending = None
        self.retry = 0
        self.started = None
        self.mark = self.absorbed = None
        self.clone_round = 0
        self.white_due = None
        self.commands, self.history = [], []
        self.next_black = self.next_flowers = self.next_basic = math.inf
        self.next_circles = self.circle_warning = self.next_circle_damage = self.next_dot = math.inf
        self.circle_turn = 'damage'
        self.last_sample = None
        self.swept = set()
        from native_dungeon_lianhua_input import NativeLianhua
        self.native = NativeLianhua(self, 113313)

    def scope(self):
        return self.r.mall.actor, self.r.context['map_id'], self.r.scene, self.r.instance

    def active(self):
        return not self.closed and self.scope() == self.bound_scope and self.r.active() and self.r.boss is self.boss and self.r.context['hp'][str(self.boss['actor'])][0] > 0 and self.r.store.state.powers[0][0] > 0

    def open_stage(self, job, position): return None, []
    def inside(self, job, position): return None
    def block(self, job, position, plan): return None
    def accepted(self, key, cast): return []
    def action_committed(self): return []
    def store_committed(self): return None

    def _event(self, tag, draft=None):
        if self.scope() != self.bound_scope:
            raise ValueError('释沉舟事件场景已变化')
        if draft is None:
            draft = copy.deepcopy(self.r.store.state)
        receipt = f'shichenzhou:{self.token}:{self.epoch}:event:{self.round}:{tag}'
        if receipt in self.r.context['casts']:
            raise ValueError('释沉舟事件重复提交')
        draft.travel['instance']['casts'] = (draft.travel['instance']['casts'] + [receipt])[-256:]
        self.r._commit(draft)
        self.round += 1

    def prepare_death(self, draft, node):
        if node is self.boss:
            self._retire(draft, self.nodes)

    def _target_phase(self):
        hp, maximum = self.r.context['hp'][str(self.boss['actor'])]
        return sum(hp * 100 <= maximum * v for v in self.rules['phases']['thresholds']) if hp > 0 else self.phase

    def project(self, combatant):
        if combatant.kind != 'npc':
            return combatant
        if combatant.actor_id == self.boss['actor']:
            if self.active() and self._target_phase() == 2 and 'shichenzhou-final' not in combatant.adapter_notes:
                factor = self.rules['final']['defense_multiplier']
                stats = replace(combatant.stats, external_defense=combatant.stats.external_defense*factor,
                    internal_defense=combatant.stats.internal_defense*factor)
                return replace(combatant, stats=stats, adapter_notes=(*combatant.adapter_notes, 'shichenzhou-final'))
            return combatant
        node = self.nodes.get(combatant.actor_id)
        if node is None:
            return combatant
        if not self.active() or self._target_phase() != self.phase:
            return replace(combatant, enemy=False, hp_floor=combatant.hp, damage_bonus_from_actor=())
        if 'shichenzhou-node' in combatant.adapter_notes:
            return combatant
        now = self.r.clock()
        color = self.absorbed['color'] if self.absorbed and now < self.absorbed['until'] else None
        bonus = (self.r.mall.actor, self.rules['clones']['correct_damage_multiplier']) if node['kind'] == 'clone' and color == self.rules['clones']['correct_colors'][node['color'] + '_clone'] else ()
        return replace(combatant, position=unit_position(node, now)[0], enemy=not node['service'],
            visible=node['visible'], hp_floor=combatant.hp if node['service'] or now < node['invulnerable_until'] else 0,
            damage_bonus_from_actor=bonus, adapter_notes=(*combatant.adapter_notes, 'shichenzhou-node'))

    def _controlled(self, actor):
        entry = getattr(self.r.c.active[0], 'entry_skills', None)
        return bool(entry and entry.controlled(actor)) or actor == self.r.mall.actor and self.r.clock() < self.r.document_control.stagger_until

    def _near(self, a, b, radius, height=300):
        return a[3] == b[3] and abs(a[2]-b[2]) <= height and math.dist(a[:2], b[:2]) <= radius

    def _grounded(self, point):
        from native_air_fact import project
        sample = self.r.entry_sample(self.r.scene, self.r.mall.actor, self.r.context['map_id'])
        return sample is not None and project(dict(scope=self.scope()), sample).get('original_native_is_air') is False and point[3] == self.boss['physical'][3]

    def _retire(self, draft, actors):
        actors = set(actors)
        for actor in actors:
            draft.travel['instance']['hp'].pop(str(actor), None)
        draft.travel['instance']['dead'] = [a for a in draft.travel['instance']['dead'] if a not in actors]
        return [build_npc_leave(a) for a in sorted(actors)]

    def _install(self, made=(), retired=()):
        for actor in retired:
            node = self.nodes.pop(actor)
            if self.r.dungeon_units.get(actor) is node:
                self.r.dungeon_units.pop(actor)
        for node in made:
            self.nodes[node['actor']] = node
            self.r.dungeon_units[node['actor']] = node
        if made:
            self.generation += 1

    def _node(self, template, kind, color, physical, wire, slot, *, first=False):
        attributes = self.spec['npcs'][str(template)]['attributes']
        actor = (2 << 48) | int.from_bytes(hashlib.sha256(f'{self.token}:{self.epoch}:{self.generation}:{slot}'.encode()).digest()[:6], 'big')
        hp = int(attributes['nMAX_HP'])
        service = kind != 'clone'
        dingli = 0 if service else int(attributes['nMAX_DINGLI'])
        now = self.r.clock()
        name = ('白圈' if color == 'white' else '黑圈') if kind == 'circle' else attributes['szName']
        row = dict(boss_id=4, template_id=template, name=name, level=int(attributes['nLevel']),
            max_hp=hp, skills=[113300] if not service else [], original_definition=dict(attributes=copy.deepcopy(attributes)),
            position=dict(x=wire[0], y=wire[1], z=wire[2], layer=wire[3]))
        return dict(actor=actor, row=row, hp=(hp, hp), dingli=(dingli, dingli), kind=kind, color=color,
            physical=physical, wire=wire, step=None, visible=True, enemy=not service, service=service,
            counterable=not service, aggro=False, phase=0, next_attack=now+3, next_move=now+3,
            skill_ready={}, skill_index=0, last_move=0, born=now, epoch=self.epoch,
            held_until=now+3 if not service else 0, invulnerable_until=now+3 if not service and not first else 0,
            expires=now+(self.rules['flowers']['original_lifetime_seconds'] if kind == 'flower' else self.rules['circles']['original_lifetime_seconds']) if service else math.inf,
            owned_facing_radians=0., owned_facing_verified=True, owned_facing_origin='释沉舟候选核地形')

    def _spawn_packet(self, node):
        a = node['row']['original_definition']['attributes']
        w = node['wire']
        return build_npc_spawn(NpcSpawn(node['actor'], node['row']['template_id'], *w[:3], layer=w[3],
            name=node['row']['name'], level=node['row']['level'], hp=node['hp'],
            camp=0 if node['service'] else int(a['dwGang']), nature=0 if node['service'] else int(a['dwAttitude'])))

    def _path(self, a, b):
        count = max(1, math.ceil(math.dist(a[:2], b[:2])/100))
        return [tuple(a[j]+(b[j]-a[j])*i/count for j in range(3))+(a[3],) for i in range(count+1)]

    def _request(self, kind, paths, **extra):
        if self.pending is not None or self.r.clock() < self.retry:
            return
        points, layout = [], []
        for key, path in paths.items():
            for i, point in enumerate(path):
                points.append(dict(key=f'scz:{self.token}:{self.epoch}:{self.query_serial}:{key}:{i}', x=round(point[0]), y=round(point[1]), layer=point[3]))
                layout.append((key, i))
        ticket = self.r.terrain.request(self.r.scene, self.r.mall.actor, self.r.context['map_id'], points, self.boss['wire'][2])
        if ticket:
            self.pending = dict(kind=kind, paths=paths, points=points, layout=layout, ticket=ticket, answer=None,
                deadline=self.r.clock()+2, extra=extra, epoch=self.epoch)
            self.query_serial += 1
        else:
            self.retry = self.r.clock()+1

    def _cancel_ground(self):
        if self.pending is not None:
            ticket = self.pending['ticket']
            self.pending = None
            self.r.terrain.cancel_height(ticket)

    def _ground_poll(self):
        q, now = self.pending, self.r.clock()
        if q['epoch'] != self.epoch or self._target_phase() != self.phase:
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
            if v is None or (v['x'], v['y'], v.get('layer')) != (point['x'], point['y'], point['layer']) or not all(type(v.get(k)) in (int, float) and math.isfinite(v[k]) for k in ('physical_z', 'wire_z')) or abs(v['physical_z']-heights.get(key, q['paths'][key][0][2])) > 80:
                valid = False
                break
            heights[key] = v['physical_z']
            paths.setdefault(key, []).append((point['x'], point['y'], v['physical_z'], point['layer']))
            wires.setdefault(key, []).append((point['x'], point['y'], round(v['wire_z']), point['layer']))
        if not valid:
            self._cancel_ground()
            self.retry = now+1
            return []
        return self._ground_ready(q, paths, wires)

    def _ground_ready(self, q, paths, wires):
        if q is not self.pending or not self.active() or q['epoch'] != self.epoch or self._target_phase() != self.phase:
            if q is self.pending:
                self.pending = None
            return []
        kind, now = q['kind'], self.r.clock()
        if kind == 'move':
            node = self.boss if q['extra']['actor'] == self.boss['actor'] else self.nodes.get(q['extra']['actor'])
            if node is None or node['hp'][0] <= 0 or self._controlled(node['actor']) or now < npc_shangshan_move_until(node) or unit_position(node, now)[0] != q['extra']['begin']:
                self.pending = None
                return []
        made = []
        if kind in ('black', 'white', 'flowers'):
            if self.phase != 0:
                self.pending = None
                return []
            for key, (template, role, color, first) in q['extra']['descriptors'].items():
                made.append(self._node(template, role, color, paths[key][0], wires[key][0], key, first=first))
        elif kind == 'circles':
            if self.phase != 1:
                self.pending = None
                return []
            templates = self.rules['circles']['challenge_templates' if self.challenge else 'normal_templates']
            for i, key in enumerate(('x', 'x', 'y', 'y')):
                path, wire = paths[key], wires[key]
                if i in (0, 3):
                    path, wire = list(reversed(path)), list(reversed(wire))
                node = self._node(templates[i], 'circle', self.rules['circles']['colors'][i], path[0], wire[0], str(446+i))
                node['cycle_path'], node['cycle_wires'] = path+path[-2::-1], wire+wire[-2::-1]
                node['motion_quarter'], node['motions'] = 0, []
                made.append(node)
        retired = [a for a, n in self.nodes.items() if kind == 'white' and n['kind'] == 'flower' and n['color'] == 'white']
        draft = copy.deepcopy(self.r.store.state)
        packets = self._retire(draft, retired)
        for node in made:
            draft.travel['instance']['hp'][str(node['actor'])] = list(node['hp'])
        self._event(kind+'-ground', draft)
        self._install(made, retired)
        packets += [self._spawn_packet(n) for n in made]
        if kind == 'layout':
            self.ground = {key: (path[0], wires[key][0]) for key, path in paths.items()}
            self.started = now
            self.next_black = now+self.rules['clones']['first_black_spawn_seconds']
            self.next_basic = now+2
        elif kind == 'black':
            self.mark = dict(color=self.rules['flowers']['mark_sequence'][self.clone_round % 2], until=now+self.rules['flowers']['mark_seconds'])
            self.clone_round += 1
            self.white_due = now+self.rules['clones']['white_delay_from_black_seconds']
            self.next_black = now+self.rules['clones']['cycle_seconds']
            self.next_flowers = now+15
            packets += self.r._notice('莲执·'+{'black':'黑','white':'白'}[self.mark['color']]+'：接触异色莲花后，按实际吃到的花色转火相反分身。')
        elif kind == 'white':
            self.white_due = None
        elif kind == 'flowers':
            self.next_flowers = now+15
        elif kind == 'circles':
            packets.extend(self.cast_visuals.end('circles',0x400))
            self.circle_warning = math.inf
            self.next_circle_damage = now+1
            self.last_sample = (now, tuple(self.r._sample()[0]))
            self.swept.clear()
            for node in made:
                packets += self._circle_step(node, now)
        elif kind == 'move':
            path, wire, speed = paths['move'], wires['move'], q['extra']['speed']
            lengths = [math.dist(a[:3], b[:3]) for a, b in zip(path, path[1:])]
            node['next_move'] = now+.25
            if sum(lengths):
                node['step'] = dict(path=path, wires=wire, lengths=lengths, begin=now, end_at=now+sum(lengths)/speed, speed=speed)
                direction = math.atan2(path[-1][1]-path[0][1], path[-1][0]-path[0][0])
                packets += [build_npc_walk_speed(node['actor'], speed), _npc_ground_path(node['actor'], wire, direction, speed=speed)]
        self.pending = None
        return packets

    def _flower_paths(self):
        present = {n['color'] for n in self.nodes.values() if n['kind'] == 'flower' and n['hp'][0] > 0 and n['expires'] > self.r.clock()}
        paths, descriptors = {}, {}
        origin = self.ground['boss'][0]
        for color in ('black', 'white'):
            if color not in present:
                offset = self.rules['flowers']['placement_offsets'][color]
                paths[color+'_flower'] = [(origin[0]+offset[0], origin[1]+offset[1], *origin[2:])]
                descriptors[color+'_flower'] = (self.rules['flowers']['templates'][color], 'flower', color, False)
        return paths, descriptors

    def _clone_request(self, color):
        paths, descriptors = self._flower_paths()
        if color == 'white':
            origin = self.ground['boss'][0]
            offset = self.rules['flowers']['placement_offsets']['white']
            paths['white_flower'] = [(origin[0]+offset[0], origin[1]+offset[1], *origin[2:])]
            descriptors['white_flower'] = self.rules['flowers']['templates']['white'], 'flower', 'white', False
        conf = self.rules['clones']['challenge' if self.challenge else 'normal']
        first = color == 'black' and self.clone_round == 0
        template = conf['first_black' if first else 'recurring_black' if color == 'black' else 'white']
        paths['clone'] = [self.ground['444' if color == 'black' else '445'][0]]
        descriptors['clone'] = template, 'clone', color, first
        self._request(color, paths, descriptors=descriptors)

    def _circle_request(self):
        center = self.ground['center'][0]
        a, b = (center[0]-1000, *center[1:]), (center[0]+1000, *center[1:])
        c, d = (center[0], center[1]-1000, *center[2:]), (center[0], center[1]+1000, *center[2:])
        self._request('circles', dict(x=self._path(a, b), y=self._path(c, d)))

    def _circle_step(self, node, begin):
        cycle, wire_cycle = node['cycle_path'], node['cycle_wires']
        quarter = node['motion_quarter'] % 4
        path, wires = cycle[quarter*10:quarter*10+11], wire_cycle[quarter*10:quarter*10+11]
        lengths = [math.dist(a[:2], b[:2]) for a, b in zip(path, path[1:])]
        speed = sum(lengths)/3
        node['step'] = dict(path=path, wires=wires, lengths=lengths, begin=begin, end_at=begin+3, speed=speed)
        node['motion_quarter'] += 1
        node['motions'].append(node['step'])
        direction = math.atan2(path[-1][1]-path[0][1], path[-1][0]-path[0][0])
        return [build_npc_walk_speed(node['actor'], round(speed)), _npc_ground_path(node['actor'], wires, direction, speed=round(speed))]

    def circle_position(self, node, at):
        step = next((s for s in reversed(node['motions']) if at >= s['begin']), None)
        return unit_position(dict(node, step=step), at)[0]

    @staticmethod
    def swept_contact(a, b, u, v, radius, height=300):
        if a[3] != b[3] or u[3] != v[3] or a[3] != u[3]:
            return False
        x, y, z = a[0]-u[0], a[1]-u[1], a[2]-u[2]
        dx, dy, dz = b[0]-v[0]-x, b[1]-v[1]-y, b[2]-v[2]-z
        lo, hi = 0., 1.
        if dz:
            zlo, zhi = sorted(((-height-z)/dz, (height-z)/dz))
            lo, hi = max(lo, zlo), min(hi, zhi)
        elif abs(z) > height:
            return False
        if lo > hi:
            return False
        denominator = dx*dx+dy*dy
        t = max(lo, min(hi, -(x*dx+y*dy)/denominator)) if denominator else lo
        return (x+dx*t)**2+(y+dy*t)**2 <= radius*radius

    def _sample_circles(self, point):
        now = self.r.clock()
        old_time, old_point = self.last_sample if self.last_sample else (now, point)
        for node in self.nodes.values():
            if node['kind'] != 'circle':
                continue
            start, end = max(old_time, node['born']), min(now, node['expires'])
            if start > end:
                continue
            cuts = sorted({start, end, *(s['begin']+i*.3 for s in node['motions'] for i in range(11) if start < s['begin']+i*.3 < end)})
            if start == end:
                cuts = [start, end]
            for a, b in zip(cuts, cuts[1:]):
                fa, fb = (0., 1.) if now == old_time else ((a-old_time)/(now-old_time), (b-old_time)/(now-old_time))
                pa = tuple(old_point[i]+(point[i]-old_point[i])*fa for i in range(3))+(old_point[3],)
                pb = tuple(old_point[i]+(point[i]-old_point[i])*fb for i in range(3))+(point[3],)
                if self.swept_contact(pa, pb, self.circle_position(node, a), self.circle_position(node, b), self.rules['circles']['motion']['radius']+40):
                    self.swept.add(node['actor'])
        self.last_sample = now, tuple(point)

    def _job(self, kind, source, point, *, actors=(), flower=None, command=None, native=False):
        fraction = 0 if kind == 'basic' else self.rules['flowers']['wrong_contact_damage']['challenge_max_hp_fraction' if self.challenge else 'normal_max_hp_fraction'] if kind == 'wrong_flower' else self.rules['circles']['damage']['challenge_max_hp_fraction' if self.challenge else 'normal_max_hp_fraction'] if kind == 'circle' else self.rules['final']['dot']['challenge_max_hp_fraction' if self.challenge else 'normal_max_hp_fraction']
        self.job_serial += 1
        job = dict(id=self.job_serial, epoch=self.epoch, kind=kind, source=source['actor'], skill=113300 if kind == 'basic' else 113319 if kind == 'wrong_flower' else 113331 if kind == 'circle' else 113337,
            damage=math.ceil(self.r.store.state.powers[0][1]*fraction), origin=tuple(point), due=self.r.clock(), actors=tuple(actors), flower=flower, command=command, native=native)
        self.jobs[job['id']] = job
        return job

    def contacts(self, job_id, point):
        job = self.jobs.get(job_id)
        if not self.active() or self._target_phase() != self.phase or job is None or job['epoch'] != self.epoch or self.r.clock() < job['due']:
            return ()
        if job['kind'] == 'basic':
            node = self.boss if job['source'] == self.boss['actor'] else self.nodes.get(job['source'])
            return (job['source'],) if node is not None and node['hp'][0] > 0 and not self._controlled(node['actor']) and self.r.clock() >= npc_shangshan_cast_until(node) and self._near(point, job['origin'], 350) else ()
        if job['kind'] == 'wrong_flower':
            node = self.nodes.get(job['flower'])
            mark = self.mark['color'] if self.mark and self.r.clock() < self.mark['until'] else None
            radius = 300 if job['native'] else self.rules['flowers']['pickup_radius']
            return (job['flower'],) if node is not None and node['expires'] > self.r.clock() and mark == node['color'] and self._grounded(point) and self._near(point, node['physical'], radius) else ()
        if job['kind'] == 'circle':
            return job['actors'] if self.phase == 1 and job['actors'] and len(set(job['actors'])) == len(job['actors']) and set(job['actors']) <= self.swept and all(a in self.nodes and self.nodes[a]['kind'] == 'circle' and self.nodes[a]['epoch'] == self.epoch for a in job['actors']) else ()
        return (self.boss['actor'],) if self.phase == 2 and self._near(point, self.ground['center'][0], self.rules['final']['area_radius'], 3000) else ()

    def _hit(self, job, point):
        hit = ShichenzhouHit(self, self.serial, self.contacts(job['id'], point), tuple(point), job['damage'],
            skill_id=job['skill'], source_actor=job['source'], ordinary_skill=113300 if job['kind'] == 'basic' else 0, job_id=job['id'])
        packets = self.r._attack(point, environment=hit)
        if job['id'] not in self.jobs:packets.extend(self.cast_visuals.end(job['id'], 0x400))
        packets.extend(self.terminal_packets);self.terminal_packets=[]
        return packets

    def _pickup(self, node, point, command=None, *, native=False):
        radius = 300 if native else self.rules['flowers']['pickup_radius']
        if not self.active() or self.phase != 0 or self._target_phase() != self.phase or self.nodes.get(node['actor']) is not node or node['kind'] != 'flower' or node['epoch'] != self.epoch or node['expires'] <= self.r.clock() or not self._grounded(point) or not self._near(point, node['physical'], radius):
            raise ValueError('释沉舟花接触必须是本轮地面近身活人')
        mark = self.mark['color'] if self.mark and self.r.clock() < self.mark['until'] else None
        if mark == node['color']:
            previous = next((j for j in self.jobs.values() if j['kind'] == 'wrong_flower' and j['flower'] == node['actor']), None)
            job = previous if previous is not None else self._job('wrong_flower', self.boss, point, flower=node['actor'], command=command, native=native)
            return self._hit(job, point)
        draft = copy.deepcopy(self.r.store.state)
        packets = self._retire(draft, [node['actor']])
        self._event('flower:'+str(node['actor']), draft)
        self._install(retired=[node['actor']])
        self.mark = None
        self.absorbed = dict(color=node['color'], until=self.r.clock()+self.rules['flowers']['consumed_color_duration_seconds'])
        if command:
            self.commands = (self.commands+[command])[-256:]
        return packets+self.r._notice('已吸收'+{'black':'黑','white':'白'}[node['color']]+'莲花。')

    def state(self, *, native=False):
        if not self.active() or self._target_phase() != self.phase:
            return None
        sample = self.r._sample()
        point = sample[0] if sample else None
        now = self.r.clock()
        colors = {'black': '黑', 'white': '白'}
        mark = self.mark if self.mark and now < self.mark['until'] else None
        absorbed = self.absorbed if self.absorbed and now < self.absorbed['until'] else None
        text = f'P{self.phase+1} · {self.rules["phases"]["names"][self.phase]}。'
        if mark:text += f' 莲执·{colors[mark["color"]]}，余{mark["until"]-now:.1f}秒。'
        if absorbed:text += f' 吸收·{colors[absorbed["color"]]}，余{absorbed["until"]-now:.1f}秒。'
        target = None if absorbed is None else next(color for color in colors if self.rules['clones']['correct_colors'][color+'_clone'] == absorbed['color'])
        if self.phase == 0:
            guidance = '选中3米内莲花使用我执；靠近2.2米会自动接触。有莲执时选异色花，同色花会造成伤害。'
            if mark:guidance = '当前莲执·'+colors[mark['color']]+'，靠近'+colors['white' if mark['color']=='black' else 'black']+'莲花解除。'
            if target:guidance += ' 已吸收'+colors[absorbed['color']]+'莲花，转火'+colors[target]+'分身。'
        elif self.phase == 1:
            guidance = '黑白移动圈都会造成伤害，避开其移动轨迹。'
            if math.isfinite(self.circle_warning):text += f' 移动圈预警余{max(0,self.circle_warning-now):.1f}秒。'
        else:
            text += f' 防御{self.rules["final"]["defense_multiplier"]}倍，范围内每{self.rules["final"]["dot_tick_seconds"]}秒持续伤害。'
            guidance = '集中攻击本体，持续伤害范围见红圈。'
        operations, zones, units = [], [], []
        for n in self.nodes.values():
            if n['hp'][0] <= 0 or now >= n['expires']:continue
            if n['kind'] == 'flower' and self.phase == 0:
                radius = 300 if native else self.rules['flowers']['pickup_radius']
                enabled = point is not None and bool(self.ground) and self._grounded(point) and self._near(point, n['physical'], radius)
                danger = mark is not None and mark['color'] == n['color']
                detail = ('同色受伤' if danger else '异色解莲执' if mark else '吸收花色')+f' · 余{n["expires"]-now:.1f}秒'
                distance = '' if point is None else ' · 不同层' if point[3] != n['physical'][3] else f' · 距中心{math.dist(point[:2],n["physical"][:2])/100:.1f}米'
                operations.append(dict(id='flower:'+str(n['actor']),label='接触'+colors[n['color']]+'莲花 · '+detail+distance,enabled=bool(enabled)))
                zones.append(dict(kind='flower',position=list(n['physical']),radius=self.rules['flowers']['pickup_radius'],
                    label=colors[n['color']]+'莲花',color=n['color'],detail=detail,active=True,available=bool(enabled),danger=danger))
            elif n['kind'] == 'circle' and self.phase == 1:
                zones.append(dict(kind='circle',position=list(self.circle_position(n,now)),radius=self.rules['circles']['motion']['radius']+40,
                    label=colors[n['color']]+'圈',color=n['color'],detail=f'伤害圈 · 余{n["expires"]-now:.1f}秒',active=True,available=False,danger=True))
            elif n['kind'] == 'clone':
                units.append(dict(kind='clone',position=list(unit_position(n,now)[0]),radius=80,hp=list(n['hp']),color=n['color'],
                    label=colors[n['color']]+'分身'+(' · 转火' if n['color']==target else '')))
        geometry = None
        if point is not None and self.ground:
            if self.phase == 2:
                zones.append(dict(kind='final',position=list(self.ground['center'][0]),radius=self.rules['final']['area_radius'],
                    label='持续伤害范围',detail=f'每{self.rules["final"]["dot_tick_seconds"]}秒伤害',active=True,available=False,danger=True))
            geometry = dict(kind='lianhua',name='释沉舟',center=list(self.ground['center'][0]),player=list(point),
                boss=dict(position=list(unit_position(self.boss,now)[0]),hp=list(self.boss['hp'])),zones=zones,units=units,warnings=[],guidance=guidance,
                legend='青色：你　黑白填色：花与分身颜色　红边：危险范围；淡色为不同层。')
        return dict(token=self.token, round=self.round, title='释沉舟', generation=self.epoch,
            text=text, operations=operations, geometry=geometry)

    def interact(self, operation, token, round_id, command_id, *, native=False):
        view = self.state(native=native)
        if view is None or token != self.token or round_id != self.round or type(command_id) is not str or not 1 <= len(command_id) <= 160 or command_id in self.commands:
            raise ValueError('释沉舟交互指令已过期')
        selected = next((row for row in view['operations'] if row['id'] == operation), None)
        if selected is None or not selected['enabled']:
            raise ValueError('必须实际靠近本轮莲花')
        packets = self._pickup(self.nodes[int(operation.split(':')[1])], self.r._sample()[0], command_id, native=native)
        return packets + ([] if native else self.native.sync())

    def _change_phase(self):
        target = self._target_phase()
        if target == self.phase:
            return []
        retired = list(self.nodes)
        draft = copy.deepcopy(self.r.store.state)
        packets = self._retire(draft, retired)
        self._event('phase:'+str(target), draft)
        self._install(retired=retired)
        self.epoch += 1
        self.phase = target
        packets.extend(self.cast_visuals.clear())
        self.jobs.clear()
        self._cancel_ground()
        self.mark = self.absorbed = None
        self.white_due = None
        self.last_sample = None
        self.swept.clear()
        self.next_circles = self.r.clock() if target == 1 else math.inf
        self.circle_warning = self.next_circle_damage = math.inf
        self.circle_turn = 'damage'
        self.next_dot = self.r.clock()+self.rules['final']['dot_tick_seconds'] if target == 2 else math.inf
        return packets+self.r._notice(f'释沉舟进入P{target+1}。')

    def _poll_units(self, point):
        now, packets = self.r.clock(), []
        for node in (self.boss, *self.nodes.values()):
            if node['hp'][0] <= 0 or node.get('service'):
                continue
            controlled = self._controlled(node['actor']) or now < node.get('held_until', 0)
            cast_locked = controlled or now < npc_shangshan_cast_until(node)
            move_locked = controlled or now < npc_shangshan_move_until(node)
            doomed = [j for j in self.jobs.values() if j['kind'] == 'basic' and j['source'] == node['actor']] if cast_locked else []
            if doomed or move_locked and node.get('step'):
                self._event('controlled:'+str(node['actor']))
                for job in doomed:
                    self.jobs.pop(job['id'])
                    packets.extend(self.cast_visuals.end(job['id'],0x200))
                if move_locked and node.get('step'):
                    node['physical'], node['wire'] = unit_position(node, now)
                    node['step'] = None
                    packets.append(build_npc_stop(node['actor'], node['wire'], node.get('owned_facing_radians', 0.)))
            if node.get('step') and now >= node['step']['end_at']:
                node['physical'], node['wire'] = unit_position(node, now)
                node['step'] = None
            position = unit_position(node, now)[0]
            ready = self.next_basic if node is self.boss else node['next_attack']
            if not cast_locked and self._near(point, position, 350) and now >= ready:
                self._event('basic:'+str(node['actor']))
                job = self._job('basic', node, position)
                if node is self.boss:
                    self.next_basic = now+1.5
                else:
                    node['next_attack'] = now+1.5
                packets.append(self.cast_visuals.begin(self.r,job['id'],113300,node['actor'],routine=0x100))
            elif not move_locked and not self._near(point, position, 350) and self.pending is None and now >= node.get('next_move', 0) and not node.get('step') and point[3] == position[3]:
                speed = 700 if node is self.boss else 400
                distance = math.dist(point[:2], position[:2])
                travel = min(speed*.5, max(0, distance-250))
                if not travel:
                    continue
                destination = tuple(position[i]+(point[i]-position[i])*travel/distance for i in range(3))+(position[3],)
                self._request('move', dict(move=self._path(position, destination)), actor=node['actor'], begin=position, speed=speed)
        return packets

    def _cancel_wrong_flower_jobs(self, *, retired=None):
        for job in tuple(self.jobs.values()):
            if job['kind'] == 'wrong_flower' and (retired is None or job['flower'] in retired):
                self.jobs.pop(job['id'])

    def _poll_expirations(self, now):
        retired = [actor for actor, node in self.nodes.items() if node['hp'][0] <= 0 or now >= node['expires']]
        if retired:
            draft = copy.deepcopy(self.r.store.state)
            packets = self._retire(draft, retired)
            self._event('retire', draft)
            self._install(retired=retired)
            self.swept.difference_update(retired)
            self._cancel_wrong_flower_jobs(retired=retired)
            return self.cast_visuals.clear(retired) + packets
        mark_expired = self.mark is not None and now >= self.mark['until']
        color_expired = self.absorbed is not None and now >= self.absorbed['until']
        if mark_expired or color_expired:
            self._event('color-expiry')
            if mark_expired:
                self.mark = None
                self._cancel_wrong_flower_jobs()
            if color_expired:
                self.absorbed = None
        return []

    def poll_without_position(self):
        packets = self._change_phase()
        return packets if packets else self._poll_expirations(self.r.clock())

    def poll(self):
        packets = self._poll()
        return packets + self.native.sync()

    def _poll(self):
        if not self.active():
            return self.cleanup()
        sample = self.r._sample()
        if sample is None:
            return self.poll_without_position()
        point, now, packets = sample[0], self.r.clock(), []
        packets += self._change_phase()
        if packets:
            return packets
        if self.pending is not None:
            grounded_packets = self._ground_poll()
            packets += grounded_packets
            if grounded_packets:
                return packets
        if not self.ground:
            z, layer = self.boss['physical'][2:]
            paths = dict(boss=[(*self.rules['geometry']['boss_spawn'], z, layer)], center=[(*self.rules['geometry']['circle_center'], z, layer)])
            for i, position in zip(('444', '445'), self.rules['geometry']['clone_positions']):
                paths[i] = [(*position, z, layer)]
            self._request('layout', paths)
            return packets
        if self.phase == 1:
            self._sample_circles(point)
        expired_packets = self._poll_expirations(now)
        if expired_packets:
            return packets+expired_packets
        if self.phase == 0:
            if self.white_due is not None and now >= self.white_due:
                self._clone_request('white')
            elif now >= self.next_black:
                if any(n['kind'] == 'clone' and n['hp'][0] > 0 for n in self.nodes.values()):
                    self._event('postpone-clones')
                    self.next_black += self.rules['clones']['cycle_seconds']
                else:
                    self._clone_request('black')
            elif now >= self.next_flowers:
                paths, descriptors = self._flower_paths()
                if paths:
                    self._request('flowers', paths, descriptors=descriptors)
                else:
                    self._event('flowers-present')
                    self.next_flowers = now+15
        elif self.phase == 1:
            pending = next((job for job in self.jobs.values() if job['kind'] == 'circle'), None)
            if pending is not None:
                if self.contacts(pending['id'], point):
                    hit_packets = self._hit(pending, point)
                    if not self.closed and pending['id'] not in self.jobs:
                        self.circle_turn = 'motion'
                    return packets+hit_packets
                self._event('miss:'+str(pending['id']))
                self.jobs.pop(pending['id'])
                self.circle_turn = 'motion'
                return packets
            if self.circle_turn == 'damage' and now >= self.next_circle_damage:
                if self.swept:
                    job = self._job('circle', self.boss, point, actors=tuple(sorted(self.swept)))
                    hit_packets = self._hit(job, point)
                    if not self.closed and job['id'] not in self.jobs:
                        self.circle_turn = 'motion'
                    return packets+hit_packets
                self._event('circle-avoided')
                self.next_circle_damage = now+1
            if now >= self.next_circles:
                self._event('circle-warning')
                self.circle_warning = now+self.rules['circles']['telegraph_seconds']
                self.next_circles = now+self.rules['circles']['period_seconds']
                packets.append(self.cast_visuals.begin(self.r, 'circles', 113331, self.boss['actor'], routine=0x100))
                return packets
            if now >= self.circle_warning:
                self._circle_request()
            moving = [node for node in self.nodes.values() if node['kind'] == 'circle' and now >= node['step']['end_at']]
            if moving and self.circle_turn != 'basic':
                self._event('circle-loop')
                for node in moving:
                    packets += self._circle_step(node, now)
                self.circle_turn = 'basic' if now >= self.next_basic or any(job['kind'] == 'basic' for job in self.jobs.values()) else 'damage'
                return packets
        packets += self._poll_units(point)
        for job in tuple(self.jobs.values()):
            if self.contacts(job['id'], point):
                packets += self._hit(job, point)
                if not self.active():
                    return packets+self.cleanup()
            else:
                self._event('miss:'+str(job['id']))
                self.jobs.pop(job['id'])
                packets.extend(self.cast_visuals.end(job['id'],0x400))
        if self.phase == 0:
            for node in tuple(self.nodes.values()):
                if node['kind'] == 'flower' and self._grounded(point) and self._near(point, node['physical'], self.rules['flowers']['pickup_radius']):
                    return packets+self._pickup(node, point)
        elif self.phase == 1:
            # 稀疏poll也轮流推进圈伤、移动与原普攻；每批移动提交后先发布回包。
            self.circle_turn = 'damage'
        elif now >= self.next_dot:
            job = self._job('final', self.boss, point)
            if self.contacts(job['id'], point):
                return packets+self._hit(job, point)
            self._event('final-outside')
            self.jobs.pop(job['id'])
            self.next_dot = now+self.rules['final']['dot_tick_seconds']
        return packets

    def cleanup(self, *, send_leave=True):
        if self.closed:
            packets=self.terminal_packets;self.terminal_packets=[];return packets+self.native.clear()
        retired, packets = list(self.nodes), []
        if retired and self.r.context is not None and self.scope() == self.bound_scope:
            if send_leave:packets = [build_npc_leave(actor) for actor in sorted(retired)]
            if any(str(actor) in self.r.context['hp'] or actor in self.r.context['dead'] for actor in retired):
                draft = copy.deepcopy(self.r.store.state)
                self._retire(draft, retired)
                self._event('cleanup', draft)
        self._install(retired=retired)
        packets.extend(self.cast_visuals.clear())
        packets.extend(self.native.clear())
        self.closed = True
        self._cancel_ground()
        self.jobs.clear()
        self.mark = self.absorbed = None
        self.white_due = None
        self.ground.clear()
        self.last_sample = None
        self.swept.clear()
        self.next_black = self.next_flowers = self.next_basic = math.inf
        self.next_circles = self.circle_warning = self.next_circle_damage = self.next_dot = math.inf
        self.circle_turn = 'damage'
        return packets
