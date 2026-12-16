"""叶知秋：原阶段与实体、真实破定、十秒调息和实际魔傀吸收。"""
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
import copy
import hashlib
import json
import math
import time
import uuid

from npc_protocol import NpcSpawn, build_npc_spawn, build_npc_leave
from native_dungeon_packets import build_unit_powers, build_unit_dead, build_npc_stop, build_npc_walk_speed, _npc_ground_path
from native_dungeon_hazard import HazardHit
from native_zhenwu_visual_resources import npc_shangshan_cast_until
from skill_protocol import build_cast_visual_probe
from native_dungeon_cast_visuals import CastVisuals
from native_dungeon_donghai_input import DonghaiInput, MEDITATE


def saved_actors(q):
    actors = set(q['puppets'])
    if q['moon']:
        actors.add(q['moon'])
    actors.update(n['actor'] for n in (q['clone'], q['tornado'], *q['vortices']) if n)
    return actors


def validate_saved(q, ctx):
    fields = {'phase', 'heart', 'moon', 'stack_ms', 'dot_ms', 'clone_ms', 'moon_ms', 'weak_ms',
              'water_ms', 'puppet_ms', 'wipe_ms', 'wipe_due'}
    if ((ctx['map_id'], ctx['plane_id']) not in ((11602, 512002), (11603, 512003))
            or type(q) is not dict or set(q) != fields | {'absorbed', 'clone', 'puppets', 'tornado', 'vortices'}
            or any(type(q[k]) is not int or q[k] < 0 for k in fields) or q['phase'] > 2):
        raise ValueError('叶知秋存档阶段、场景或计时不符')
    if (type(q['absorbed']) is not list or any(type(n) is not int or not 0 <= n <= 8 for n in q['absorbed'])
            or type(q['puppets']) is not list or len(q['puppets']) != (8 if q['absorbed'] else 0)
            or any(type(a) is not int for a in q['puppets']) or type(q['vortices']) is not list
            or (q['wipe_ms'] or q['wipe_due']) and (ctx['map_id'] != 11603 or sum(q['absorbed']) < 10)):
        raise ValueError('叶知秋魔傀波次或魔行天下资格不符')
    nodes = list(q['vortices'])
    for key in ('clone', 'tornado'):
        if q[key] is not None:
            nodes.append(q[key])
    for node in nodes:
        if (type(node) is not dict or set(node) != {'actor', 'position', 'at_ms'}
                or type(node['actor']) is not int or type(node['at_ms']) is not int or node['at_ms'] < 0):
            raise ValueError('叶知秋分身或水区记录不符')
        p = node['position']
        if (type(p) is not list or len(p) != 4 or type(p[3]) is not int or not 0 <= p[3] <= 255
                or any(type(n) not in (float, int) or not math.isfinite(n) for n in p[:3])):
            raise ValueError('叶知秋分身或水区位置不符')
    actors = saved_actors(q)
    if (len(actors) != len(nodes) + len(q['puppets']) + bool(q['moon'])
            or any(str(a) not in ctx['hp'] for a in actors)):
        raise ValueError('叶知秋附属单位身份或气血不符')


@lru_cache(maxsize=1)
def resources():
    data = json.loads((Path(__file__).resolve().parent / 'static/dungeons/reference_mechanics/yezhiqiu.json').read_bytes())
    if data['schema'] != 'offline-document-yezhiqiu-v1':
        raise ValueError('叶知秋机制数据版本不符')
    return data


@dataclass(frozen=True)
class YezhiqiuHit(HazardHit):
    kind: str = 'moonbreak'
    job_id: int = 0

    @property
    def receipt(self):
        return f'yezhiqiu:{self.controller.token}:{self.kind}:{self.serial}'

    def validate(self):
        m = self.controller
        if m.r.document_mechanics is not m or not m.active() or m.serial != self.serial:
            raise ValueError('叶知秋来袭凭据已变化')
        if not self.actors or self.actors != m.contacts(self.kind, self.position, self.job_id):
            raise ValueError('叶知秋来袭范围、所有者或时点已变化')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        self.validate()
        m = self.controller
        if self.kind == 'basic':
            from native_dungeon_damage import quote_npc_attack, POLICY
            data = m.r._npc_data()
            node = copy.deepcopy(data['nodes'][str(self.skill_id)])
            node['selection'].update(distanceMin=0, distanceMax=100000, range=100000)
            node['fields']['m_fLifeDamageFactor'] *= m.damage_factor
            quote = quote_npc_attack(self.skill_id, m.r._npc(), defender, policy=POLICY, rng=m.r.rng,
                                     catalog_data=dict(data, nodes={**data['nodes'], str(self.skill_id): node}),
                                     aggregate_combo=False, incoming=incoming, incoming_modifiers=incoming_modifiers)
            quote.update(document_receipt=self.receipt, hazard_actors=self.actors)
            return quote
        quote = HazardHit.quote(self, defender, incoming=incoming, incoming_modifiers=None)
        quote['notes'] = ['叶知秋已标明的离线百分比伤害，按真实接触和当前个人心魔结算；原职业防御与复活走共享Store事务。']
        return quote

    def stage(self, q):
        m = self.controller
        if self.kind == 'clone_blast':
            q.update(clone=None, heart=m.heart_stacks + m.rules['clones']['blast_player_stacks'])
        elif self.kind == 'heart_dot':
            q['dot_ms'] = m._stamp(m.rules['meditate']['dot_interval'])
        elif self.kind == 'wipe' and m.wipe_unlocked:
            q.update(wipe_ms=m._stamp(m.rules['challenge']['repeat']), wipe_due=0)
        elif self.kind == 'moonbreak':
            q['moon_ms'] = m._stamp(max(0, m.next_moon - m.r.clock())) if math.isfinite(m.next_moon) else 0
        elif self.kind == 'vortex':
            for node in q['vortices']:
                if node['actor'] == self.actors[0]:
                    node['at_ms'] = m._stamp(m.rules['water']['tick'])
                    break

    def committed(self):
        m = self.controller
        if self.receipt not in m.r.context['casts']:
            raise ValueError('叶知秋来袭尚未成功提交')
        m.serial += 1
        if m.r.context['hp'][str(m.boss['actor'])][0] <= 0:
            return
        m._resolved(self.kind, self.job_id)


class Yezhiqiu:
    def __init__(self, runtime):
        self.r = runtime
        self.boss = runtime.boss
        self.boss['visible'] = True
        self.mid = str(runtime.context['map_id'])
        self.spec = resources()['encounters'][self.mid]
        self.rules = resources()['rules']
        self.challenge = runtime.context['map_id'] == 11603
        self.source_dingli = int(self.spec['boss']['original_definition']['attributes']['nMAX_DINGLI'])
        self.token = uuid.uuid4().hex
        self.round = 0
        self.event_serial = 0
        self.serial = 1
        self.phase = 0
        self.phase_target = 0
        self.closed = False
        self.failed = False
        self.started = None
        self.pending = None
        self.query_serial = 0
        self.retry = 0
        self.ground = {}
        self.nodes = {}
        self.clones = {}
        self.puppets = {}
        self.tornadoes = {}
        self.vortices = {}
        self.moon_marker = None
        self.spawn_serial = 0
        self.clone_cast = None
        self.clone_cycles = 0
        self.next_clone = math.inf
        self.charge = None
        self.weak_until = 0
        self.break_latched = False
        self.last_action_at = None
        self.breaks = 0
        self.moon_failures = 0
        self.next_moon = math.inf
        self.heart_stacks = 0
        self.next_stack = math.inf
        self.next_dot = math.inf
        self.meditation = None
        self.meditations = 0
        self.boss_stacks = 0
        self.wave = 0
        self.absorbed_by_wave = {}
        self.damage_factor = 1.
        self.next_puppets = math.inf
        self.next_water = math.inf
        self.water_cycles = 0
        self.water_cast = None
        self.puppet_cast = None
        self.center_ready = False
        self.last_player = None
        self.player_at = None
        self.wipe_unlocked = False
        self.next_wipe = math.inf
        self.next_basic = math.inf
        self.jobs = {}
        self.cast_visuals = CastVisuals()
        self.native = DonghaiInput(self, MEDITATE)
        self.job_serial = 0
        self.history = []
        if 'yezhiqiu' in runtime.context:
            self.boss['aggro'] = True
            self.phase = runtime.context['yezhiqiu']['phase']

    def _stamp(self, seconds=0):
        return round((self.r.store.wall_clock() + seconds) * 1000)

    def _when(self, stamp):
        return self.r.clock() + (stamp - self._stamp()) / 1000

    def active(self):
        return not self.closed and not self.failed and self.r.active() and self.r.boss is self.boss and self.boss['hp'][0] > 0 and self.r.store.state.powers[0][0] > 0

    def open_stage(self, job, position): return None, []
    def inside(self, job, position): return None
    def block(self, job, position, plan): return None
    def accepted(self, key, cast):
        if not self.active() or self.meditation is None or self.r.casts.get(key) is not cast:
            return []
        if not cast['charged'] or not cast['accepted'] or cast['instance'] != self.r.instance or cast['scene'] != self.r.scene:
            return []
        if self.meditation['casts_at_start'].get(key) == id(cast) or cast['created'] < self.meditation['opened']:
            return []
        return self.action_committed()

    def _near(self, p, q, radius):
        return p[3] == q[3] and abs(p[2] - q[2]) <= 300 and math.dist(p[:2], q[:2]) <= radius

    def _controlled(self):
        entry = getattr(self.r.c.active[0], 'entry_skills', None)
        return bool(entry and entry.controlled(self.r.mall.actor)) or self.r.clock() < self.r.document_control.stagger_until

    def _event(self, tag, draft=None, **progress):
        r = self.r
        if draft is None:
            draft = copy.deepcopy(r.store.state)
        receipt = f'yezhiqiu:{self.token}:event:{self.event_serial}:{tag}'
        if receipt in r.context['casts']:
            raise ValueError('叶知秋事件重复提交')
        ctx = draft.travel['instance']
        ctx['casts'] = (ctx['casts'] + [receipt])[-256:]
        if progress:
            ctx.setdefault('yezhiqiu', {}).update(progress)
        r._commit(draft)
        self.event_serial += 1
        if tag.startswith(('meditate-start:', 'meditation-')) or tag == 'moon-spawn':
            self.round += 1

    def store_committed(self):
        if self.closed:
            return
        ctx = self.r.context
        key = str(self.boss['actor'])
        if key not in ctx['hp']:
            return
        hp, maximum = ctx['hp'][key]
        if hp <= 0:
            self.jobs = {}
            self.charge = None
            self.meditation = None
            self.clone_cast = None
            return
        self.phase_target = 2 if hp * 100 <= maximum * self.rules['phases']['p3_percent'] else 1 if hp * 100 <= maximum * self.rules['phases']['p2_percent'] else 0
        for actor, node in self.nodes.items():
            if str(actor) in ctx['hp']:
                node['hp'] = tuple(ctx['hp'][str(actor)])

    def prepare_death(self, draft, node):
        if node['actor'] != self.boss['actor']:
            return
        ctx = draft.travel['instance']
        aux = set(self.r.dungeon_units) - {self.boss['actor']}
        if 'yezhiqiu' in ctx:
            aux.update(saved_actors(ctx.pop('yezhiqiu')))
        for actor in aux:
            ctx['hp'].pop(str(actor), None)
        ctx['dead'] = [actor for actor in ctx['dead'] if actor not in aux]

    def project(self, c):
        if not self.active() or 'yezhiqiu-document' in c.adapter_notes:
            return c
        changes = {}
        if c.actor_id == self.boss['actor']:
            if not (self.charge is not None and self.r.clock() < self.charge['due']) and self.r.clock() >= self.weak_until:
                changes.update(dingli=0, max_dingli=0)
        elif c.actor_id in self.nodes:
            node = self.nodes[c.actor_id]
            changes.update(position=self._position(node, self.r.clock())[0], visible=node['visible'])
            if node['kind'] == 'clone':
                changes['enemy'] = node['owner'] == self.r.mall.actor
            elif node['kind'] != 'puppet':
                changes['enemy'] = False
        else:
            return c
        return replace(c, adapter_notes=(*c.adapter_notes, 'yezhiqiu-document'), **changes)

    def _observe_break(self):
        if self.charge is not None and self.boss['dingli'] == (0, self.source_dingli) and self.last_action_at is not None and self.last_action_at < self.charge['due']:
            self.break_latched = True

    def action_committed(self):
        if not self.active():
            return []
        self._observe_break()
        self.last_action_at = self.r.clock()
        if self.meditation is None:
            return []
        self.meditation = None
        self.round += 1
        self.history.append(dict(kind='meditation-skill-interrupt', at=self.r.clock()))
        return self.native.end_cast() + self.r._notice('技能已实际释放，本次调息中断，个人心魔未清除。')

    def _node(self, kind, key, physical, wire, **extra):
        if kind == 'moon':
            template = self.rules['meditate']['template_id']
        elif kind in ('clone', 'puppet'):
            template = self.rules['clones' if kind == 'clone' else 'puppets']['templates'][self.mid]
        else:
            template = self.rules['water']['marker_template_id']
        attrs = self.spec['npcs'][str(template)]['attributes']
        hp = int(attrs['nMAX_HP'])
        dp = int(attrs['nMAX_DINGLI']) if kind in ('clone', 'puppet') else 0
        actor = (2 << 48) | int.from_bytes(hashlib.sha256(f'{self.token}:{key}'.encode()).digest()[:6], 'big')
        name = dict(clone='心魔分身·只认本人', puppet='魔傀·向首领移动', moon='月光调息·离线标记', tornado='水龙卷', vortex='永久漩涡')[kind]
        row = dict(boss_id=2, template_id=template, name=name, level=int(attrs['nLevel']), max_hp=hp, skills=[],
                   original_definition=dict(attributes=attrs), position=dict(x=wire[0], y=wire[1], z=wire[2], layer=wire[3]))
        node = dict(actor=actor, row=row, hp=(hp, hp), dingli=(dp, dp), kind=kind, physical=physical, wire=wire,
                    spawn_physical=physical, spawn_wire=wire, step=None, visible=True, enemy=kind in ('clone', 'puppet'), service=kind not in ('clone', 'puppet'),
                    aggro=False, phase=0, next_attack=math.inf, skill_ready={}, skill_index=0, last_move=0, target_is_boss=False,
                    owned_facing_radians=0., owned_facing_verified=True, owned_facing_origin='叶知秋已核验路径', next_damage=math.inf)
        node.update(extra)
        return node

    def _spawn(self, node):
        attrs = node['row']['original_definition']['attributes']
        wire = node['wire']
        friend = not node['enemy']
        return build_npc_spawn(NpcSpawn(node['actor'], node['row']['template_id'], *wire[:3], layer=wire[3], name=node['row']['name'], level=node['row']['level'], hp=node['hp'], camp=0 if friend else int(attrs['dwGang']), nature=0 if friend else int(attrs['dwAttitude'])))

    def _path(self, start, end):
        count = max(4, math.ceil(math.dist(start[:2], end[:2]) / 300))
        return [tuple(start[j] + (end[j] - start[j]) * i / count for j in range(3)) + (start[3],) for i in range(count + 1)]

    def _request(self, kind, paths, **extra):
        if self.pending is not None or self.r.clock() < self.retry:
            return
        points = []
        layout = []
        for owner, path in paths.items():
            for i, p in enumerate(path):
                points.append(dict(key=f'yezhiqiu:{self.token}:{self.query_serial}:{len(points)}', x=round(p[0]), y=round(p[1]), layer=p[3]))
                layout.append((owner, i))
        # 八条魔傀路径共72点，TerrainBridge 单次只接受64点。所有批次通过后才提交整波。
        ticket = self.r.terrain.request(self.r.scene, self.r.mall.actor, self.r.context['map_id'], points[:64], self.boss['wire'][2])
        if ticket:
            self.pending = dict(kind=kind, paths=paths, points=points, layout=layout, ticket=ticket, answer=None, checked=[], deadline=self.r.clock() + 2, extra=extra)
            self.query_serial += 1
        else:
            self.retry = self.r.clock() + 1

    def _step(self, node, path, wires, speed, *, elapsed=0):
        lengths = [math.dist(a[:3], b[:3]) for a, b in zip(path, path[1:])]
        if elapsed:
            left = elapsed * speed
            for i, length in enumerate(lengths):
                if left < length:
                    t = left / length
                    a, b = path[i:i+2]
                    u, v = wires[i:i+2]
                    node['physical'] = tuple(a[j] + t * (b[j]-a[j]) for j in range(3)) + (a[3],)
                    node['wire'] = tuple(round(u[j] + t * (v[j]-u[j])) for j in range(3)) + (u[3],)
                    path = [node['physical'], *path[i+1:]]
                    wires = [node['wire'], *wires[i+1:]]
                    lengths = [length-left, *lengths[i+1:]]
                    break
                left -= length
            else:
                node.update(physical=path[-1], wire=wires[-1])
                return []
        now = self.r.clock()
        node['step'] = dict(begin=now, end_at=now + sum(lengths) / speed, path=path, wires=wires, lengths=lengths, speed=speed)
        direction = math.atan2(path[-1][1] - path[0][1], path[-1][0] - path[0][0])
        return [build_npc_walk_speed(node['actor'], speed), _npc_ground_path(node['actor'], wires, direction, speed=speed)]

    def _position(self, node, when):
        step = node['step']
        if step is None:
            return node['physical'], node['wire']
        left = max(0, (when - step['begin']) * step['speed'])
        for i, length in enumerate(step['lengths']):
            if length and left <= length:
                ratio = left / length
                a, b = step['path'][i:i + 2]
                u, v = step['wires'][i:i + 2]
                return tuple(a[j] + ratio * (b[j] - a[j]) for j in range(3)) + (a[3],), tuple(round(u[j] + ratio * (v[j] - u[j])) for j in range(3)) + (u[3],)
            left -= length
        return step['path'][-1], step['wires'][-1]

    def _puppet_paths(self, center):
        conf = self.rules['puppets']
        paths = {}
        for i in range(conf['count']):
            angle = i * 2 * math.pi / conf['count']
            start = (center[0] + conf['spawn_radius'] * math.cos(angle), center[1] + conf['spawn_radius'] * math.sin(angle), *center[2:])
            paths[i] = self._path(start, center)
        return paths

    def _layout_paths(self):
        x, y = self.rules['geometry']['center_xy']
        z, layer = self.boss['physical'][2:]
        offset = self.rules['meditate']['offset']
        center = (x, y, z, layer)
        paths = dict(center=[center], moon=[(x + offset[0], y + offset[1], z, layer)])
        ctx = self.r.context
        if 'yezhiqiu' in ctx:
            q = ctx['yezhiqiu']
            for node in (q['clone'], q['tornado'], *q['vortices']):
                if node and ctx['hp'][str(node['actor'])][0] > 0:
                    paths[node['actor']] = [node['position']]
            if q['puppets']:
                for i, path in self._puppet_paths(center).items():
                    actor = q['puppets'][i]
                    if ctx['hp'][str(actor)][0] > 0:
                        paths[actor] = path
        return paths

    def _restore_layout(self, paths, wires):
        r = self.r
        q = r.context['yezhiqiu']
        self._event('layout')
        self.started = now = r.clock()
        self.ground = {k: (paths[k][0], wires[k][0]) for k in ('center', 'moon')}
        self.next_basic = now + self.rules['basic']['first']
        self.next_clone = self._when(q['clone_ms'])
        self.heart_stacks = q['heart']
        self.absorbed_by_wave = dict(enumerate(q['absorbed'], 1))
        self.wave = len(q['absorbed'])
        self.boss_stacks = sum(q['absorbed']) * self.rules['puppets']['boss_stacks_per_absorb']
        self.damage_factor = 1 + max(q['absorbed'], default=0) * self.rules['puppets']['per_wave_damage_increment']
        self.water_cycles = len(q['vortices'])
        self.wipe_unlocked = self.challenge and self.boss_stacks >= self.rules['challenge']['threshold']
        if self.wipe_unlocked:
            self.next_wipe = self._when(q['wipe_ms'])
            if q['wipe_due']:
                self._job('wipe', max(0, self._when(q['wipe_due']) - now),
                          percent=self.rules['challenge']['damage_percent'], source=self.boss['actor'])
        if q['dot_ms']:
            self.next_dot = max(now, self._when(q['dot_ms']))
        if self.phase:
            self.next_stack = max(now, self._when(q['stack_ms']))
            self.next_moon = self._when(q['moon_ms'])
            self.weak_until = max(0, self._when(q['weak_ms'])) if q['weak_ms'] else 0
        self.boss['dingli'] = (0, self.source_dingli if self.weak_until > now else 0)
        packets = [build_unit_powers(self.boss['actor'], dingli=self.boss['dingli'])]
        if q['water_ms']:
            self.center_ready = True
            physical, wire = self.ground['center']
            self.boss.update(physical=physical, wire=wire, step=None)
            packets.append(build_npc_stop(self.boss['actor'], wire, 0.))
            self.next_water = self._when(q['water_ms'])
            self.next_puppets = self._when(q['puppet_ms'])

        def restore(kind, actor, key, **extra):
            node = self._node(kind, key, paths[key][0], wires[key][0], **extra)
            node.update(actor=actor, hp=tuple(r.context['hp'][str(actor)]))
            self.nodes[actor] = r.dungeon_units[actor] = node
            return node

        if q['moon']:
            self.moon_marker = restore('moon', q['moon'], 'moon')
        clone = q['clone']
        if clone and clone['actor'] in paths:
            actor = clone['actor']
            self.clones[actor] = restore('clone', actor, actor, owner=r.mall.actor, spent=False, expires=self._when(clone['at_ms']))
        for v in q['vortices']:
            actor = v['actor']
            self.vortices[actor] = restore('vortex', actor, actor, target=r.mall.actor, touch_seen=False, active_from=self._when(v['at_ms']),
                source_template=self.rules['water']['vortex_templates'][self.mid], next_damage=max(now, self._when(v['at_ms'])))
        tornado = q['tornado']
        if tornado and tornado['actor'] in paths:
            actor = tornado['actor']
            self.tornadoes[actor] = restore('tornado', actor, actor, target=r.mall.actor, touch_seen=False, expires=self._when(tornado['at_ms']),
                source_template=self.rules['water']['tornado_templates'][self.mid], next_damage=now+self.rules['water']['tick'], next_move=now)
        moves = []
        for actor in q['puppets']:
            if actor not in paths:
                continue
            node = self.puppets[actor] = restore('puppet', actor, actor, wave=self.wave, absorbed=False)
            elapsed = max(0, now - self.next_puppets + self.rules['puppets']['interval'])
            moves += self._step(node, paths[actor], wires[actor], self.rules['puppets']['speed'], elapsed=elapsed)
        return packets + [self._spawn(node) for node in self.nodes.values()] + moves

    def _ground_poll(self):
        q = self.pending
        r = self.r
        now = r.clock()
        if q['answer'] is None:
            q['answer'] = r.terrain.take(q['ticket'])
        answer = q['answer']
        if answer is None and now < q['deadline']:
            return []
        batch = (answer or {}).get('points', ())
        offset = len(q['checked'])
        wanted = q['points'][offset:offset + 64]
        if (answer is None or now > q['deadline'] or answer.get('scene') != r.scene
                or len(batch) != len(wanted) or {v['key'] for v in batch if v.get('ok')} != {p['key'] for p in wanted}):
            self.pending = None
            self.retry = now + 1
            return []
        offset += len(batch)
        if offset < len(q['points']):
            ticket = r.terrain.request(r.scene, r.mall.actor, r.context['map_id'], q['points'][offset:offset+64], self.boss['wire'][2])
            if not ticket:
                self.pending = None
                self.retry = now + 1
                return []
            q['checked'].extend(batch)
            q.update(ticket=ticket, answer=None)
            return []
        rows = {v['key']: v for v in (*q['checked'], *batch)}
        valid = True
        paths, wires, height = {}, {}, {}
        for point, (owner, i) in zip(q['points'], q['layout']):
            v = rows.get(point['key'])
            if v is None or (v['x'], v['y'], v.get('layer')) != (point['x'], point['y'], point['layer']) or not all(type(v.get(k)) in (int, float) and math.isfinite(v[k]) for k in ('physical_z', 'wire_z')):
                valid = False
                break
            previous = height.get(owner, q['paths'][owner][0][2])
            if abs(v['physical_z'] - previous) > 80:
                valid = False
                break
            height[owner] = v['physical_z']
            paths.setdefault(owner, []).append((point['x'], point['y'], v['physical_z'], point['layer']))
            wires.setdefault(owner, []).append((point['x'], point['y'], round(v['wire_z']), point['layer']))
        if not valid:
            self.pending = None
            self.retry = now + 1
            return []
        kind, extra = q['kind'], q['extra']
        packets = []
        if kind == 'layout' and 'yezhiqiu' in r.context:
            packets = self._restore_layout(paths, wires)
        elif kind == 'layout':
            self._event('layout', phase=0, heart=0, absorbed=[], moon=0, clone=None, puppets=[], tornado=None, vortices=[],
                        clone_ms=self._stamp(self.rules['clones']['first']), stack_ms=0, dot_ms=0, moon_ms=0,
                        weak_ms=0, water_ms=0, puppet_ms=0, wipe_ms=0, wipe_due=0)
            now = r.clock()
            self.ground = {key: (path[0], wires[key][0]) for key, path in paths.items()}
            self.started = now
            self.next_clone = now + self.rules['clones']['first']
            self.next_basic = now + self.rules['basic']['first']
            self.boss['dingli'] = (0, 0)
            packets += [build_unit_powers(self.boss['actor'], dingli=(0, 0))]
            packets += r._notice('叶知秋：75%明月碎，50%碧海潮生；心魔分身只可由本人击杀。进入月光手动调息10秒清个人心魔并恢复30%气血（离线援助）。')
        elif kind == 'boss-center':
            self._event('boss-center', water_ms=self._stamp(self.rules['water']['first']),
                        puppet_ms=self._stamp(self.rules['puppets']['first']))
            now = r.clock()
            self.boss.update(physical=paths['boss'][-1], wire=wires['boss'][-1], step=None)
            self.center_ready = True
            packets += [build_cast_visual_probe(109280, self.boss['actor'], r.flow, routine=0x100), build_npc_stop(self.boss['actor'], wires['boss'][-1], 0.)]
            self.next_water = now + self.rules['water']['first']
            self.next_puppets = now + self.rules['puppets']['first']
        elif kind == 'tornado-move':
            actor = extra['actor']
            node = self.tornadoes[actor]
            if node['visible'] and node['hp'][0] > 0 and now < node['expires']:
                self._event('tornado-path:' + str(actor), tornado=dict(r.context['yezhiqiu']['tornado'], position=list(paths['path'][0])))
                packets += self._step(node, paths['path'], wires['path'], self.rules['water']['speed'])
                node['next_move'] = r.clock() + .5
        else:
            created = []
            if kind == 'moon':
                created = [self._node('moon', 'moon', paths['moon'][0], wires['moon'][0])]
            elif kind == 'clone':
                created = [self._node('clone', f'clone:{self.clone_cycles}', paths['clone'][0], wires['clone'][0], owner=extra['owner'], expires=now + self.rules['clones']['lifetime'], spent=False)]
            elif kind == 'puppets':
                created = [self._node('puppet', f'puppet:{self.wave + 1}:{i}', paths[i][0], wires[i][0], wave=self.wave + 1, absorbed=False) for i in range(self.rules['puppets']['count'])]
            elif kind == 'water':
                created = [self._node('tornado', f'tornado:{self.water_cycles}', paths['tornado'][0], wires['tornado'][0], target=extra['nearest'], source_template=self.rules['water']['tornado_templates'][self.mid], expires=now + self.rules['water']['lifetime'][self.mid], next_move=now, next_damage=now + self.rules['water']['tick'], touch_seen=False),
                           self._node('vortex', f'vortex:{self.water_cycles}', paths['vortex'][0], wires['vortex'][0], target=extra['farthest'], source_template=self.rules['water']['vortex_templates'][self.mid], next_damage=now + self.rules['water']['vortex_windup'], touch_seen=False)]
            draft = copy.deepcopy(r.store.state)
            for node in created:
                draft.travel['instance']['hp'][str(node['actor'])] = list(node['hp'])
            qsave = draft.travel['instance']['yezhiqiu']
            if kind == 'moon':
                qsave['moon'] = created[0]['actor']
            elif kind == 'clone':
                qsave.update(clone=dict(actor=created[0]['actor'], position=list(paths['clone'][0]), at_ms=self._stamp(self.rules['clones']['lifetime'])),
                             heart=self.heart_stacks + self.rules['clones']['spawn_player_stacks'],
                             dot_ms=self._stamp(self.rules['meditate']['dot_interval']),
                             clone_ms=self._stamp(max(0, self.next_clone-now)))
            elif kind == 'puppets':
                qsave['absorbed'].append(0)
                qsave.update(puppets=[n['actor'] for n in created], puppet_ms=self._stamp(self.rules['puppets']['interval']))
            elif kind == 'water':
                qsave.update(tornado=dict(actor=created[0]['actor'], position=list(paths['tornado'][0]), at_ms=self._stamp(self.rules['water']['lifetime'][self.mid])),
                             water_ms=self._stamp(self.rules['water']['interval']))
                qsave['vortices'].append(dict(actor=created[1]['actor'], position=list(paths['vortex'][0]), at_ms=self._stamp(self.rules['water']['vortex_windup'])))
            self._event(kind + '-spawn', draft)
            now = r.clock()
            for node in created:
                if node['kind'] == 'clone':
                    node['expires'] = now + self.rules['clones']['lifetime']
                elif node['kind'] == 'tornado':
                    node.update(expires=now + self.rules['water']['lifetime'][self.mid], next_move=now, next_damage=now + self.rules['water']['tick'])
                elif node['kind'] == 'vortex':
                    node['active_from'] = node['next_damage'] = now + self.rules['water']['vortex_windup']
                self.nodes[node['actor']] = node
                r.dungeon_units[node['actor']] = node
                packets.append(self._spawn(node))
            if kind == 'moon':
                self.moon_marker = created[0]
            elif kind == 'clone':
                self.clones[created[0]['actor']] = created[0]
                self.clone_cycles += 1
                self.clone_cast = None
                packets.extend(self.cast_visuals.end('clone',0x400))
                self.heart_stacks += self.rules['clones']['spawn_player_stacks']
                self.next_dot = min(self.next_dot, now + self.rules['meditate']['dot_interval'])
                packets += r._notice('魔道不孤：已生成你的心魔分身，20秒内用实际技能清除；他人的分身不能替打。')
            elif kind == 'puppets':
                self.wave += 1
                self.absorbed_by_wave[self.wave] = 0
                for i, node in enumerate(created):
                    self.puppets[node['actor']] = node
                    packets += self._step(node, paths[i], wires[i], self.rules['puppets']['speed'])
                self.next_puppets = now + self.rules['puppets']['interval']
                self.puppet_cast = None
                self._job('root', 0, percent=0, source=self.boss['actor'])
                packets += r._notice('魔傀横行：8名魔傀正走向首领，先解控再清怪；每只被吸收会使首领魔气增加3层。')
            elif kind == 'water':
                self.tornadoes[created[0]['actor']] = created[0]
                self.vortices[created[1]['actor']] = created[1]
                self.water_cycles += 1
                self.water_cast = None
                self.next_water = now + self.rules['water']['interval']
                self.history.append(dict(kind='water-targets', at=now, nearest=extra['nearest'], farthest=extra['farthest'], farthest_position=paths['vortex'][0]))
                packets += r._notice('水龙卷追最近者，最远者脚下留下永久漩涡；本离线场次只有你一名参与玩家，两者均按你的实际位置选取。')
        self.pending = None
        return packets

    def _retire(self, node, tag):
        draft = copy.deepcopy(self.r.store.state)
        ctx = draft.travel['instance']
        actor = node['actor']
        ctx['hp'][str(actor)] = [0, node['hp'][1]]
        if actor not in ctx['dead']:
            ctx['dead'].append(actor)
        q = ctx['yezhiqiu']
        if node['kind'] == 'puppet':
            q['absorbed'][node['wave'] - 1] += 1
        elif node['kind'] == 'tornado':
            q['tornado'] = None
        self._event(tag, draft)
        node.update(hp=(0, node['hp'][1]), visible=False, step=None)
        return [build_unit_dead(actor, timestamp=int(time.time())), build_npc_leave(actor)]

    def participants(self):
        sample = self.r._sample()
        if sample is None or self.r.store.state.powers[0][0] <= 0:
            return ()
        return ((self.r.mall.actor, tuple(sample[0])),)

    def _swept_near(self, player_before, player_after, node_before, node_after, radius):
        if player_before is None or len({player_before[3], player_after[3], node_before[3], node_after[3]}) != 1:
            return False
        a = [node_before[i] - player_before[i] for i in range(3)]
        b = [node_after[i] - player_after[i] for i in range(3)]
        delta = [b[i] - a[i] for i in range(3)]
        quadratic = delta[0] ** 2 + delta[1] ** 2
        linear = 2 * (a[0] * delta[0] + a[1] * delta[1])
        constant = a[0] ** 2 + a[1] ** 2 - radius ** 2
        low, high = 0., 1.
        if quadratic:
            discriminant = linear ** 2 - 4 * quadratic * constant
            if discriminant < 0:
                return False
            root = math.sqrt(discriminant)
            low = max(low, (-linear - root) / (2 * quadratic))
            high = min(high, (-linear + root) / (2 * quadratic))
        elif constant > 0:
            return False
        if delta[2]:
            zlow, zhigh = sorted(((-300 - a[2]) / delta[2], (300 - a[2]) / delta[2]))
            low, high = max(low, zlow), min(high, zhigh)
        elif abs(a[2]) > 300:
            return False
        return low <= high

    def _observe_water(self, p, now):
        before, start = self.last_player, self.player_at
        self.last_player, self.player_at = tuple(p), now
        if before is None or before[3] != p[3]:
            return
        for node in self.vortices.values():
            if not node['visible'] or now < node['active_from']:
                continue
            a = before
            if start < node['active_from'] and start < now:
                t = (node['active_from'] - start) / (now - start)
                a = tuple(before[i] + t * (p[i] - before[i]) for i in range(3)) + (p[3],)
            node['touch_seen'] |= self._swept_near(a, p, node['physical'], node['physical'], self.rules['water']['vortex_radius'])
        for node in self.tornadoes.values():
            if not node['visible'] or now >= node['expires']:
                continue
            end = self._position(node, now)[0]
            node['touch_seen'] |= self._swept_near(before, p, node['physical'], end, self.rules['water']['radius'])

    def _job(self, kind, warning, **extra):
        self.job_serial += 1
        job = dict(id=self.job_serial, kind=kind, opened=self.r.clock(), due=self.r.clock() + warning)
        job.update(extra)
        self.jobs[job['id']] = job
        return job

    def contacts(self, kind, p, job_id=0):
        job = self.jobs.get(job_id)
        if job is None or job['kind'] != kind or self.r.clock() < job['due']:
            return ()
        actor = job['source']
        if kind in ('root', 'wipe'):
            return (actor,)
        if kind == 'heart_dot':
            return (actor,) if self.heart_stacks else ()
        if kind == 'moonbreak':
            return (actor,) if self._near(p, self.ground['center'][0], 2800) else ()
        if kind == 'clone_blast':
            node = self.clones[actor]
            return (actor,) if node['hp'][0] > 0 and not node['spent'] and node['owner'] == self.r.mall.actor else ()
        if kind in ('tornado', 'vortex'):
            node = self.nodes[job['hazard']]
            radius = self.rules['water']['radius' if kind == 'tornado' else 'vortex_radius']
            return (node['actor'],) if node['visible'] and (node['touch_seen'] or self._near(p, self._position(node, self.r.clock())[0], radius)) else ()
        if self.r.clock() < npc_shangshan_cast_until(self.boss):
            return ()
        origin = job['origin']
        dx, dy = p[0] - origin[0], p[1] - origin[1]
        forward = dx * math.cos(job['direction']) + dy * math.sin(job['direction'])
        side = dy * math.cos(job['direction']) - dx * math.sin(job['direction'])
        distance = math.hypot(dx, dy)
        in_sector = distance <= job['length'] and (distance == 0 or forward / distance >= math.cos(math.radians(self.rules['basic']['angle'] / 2)))
        return (actor,) if p[3] == origin[3] and abs(p[2] - origin[2]) <= 300 and in_sector else ()

    def _hit(self, kind, p, job_id=0):
        actors = self.contacts(kind, p, job_id)
        if not actors:
            return []
        job = self.jobs[job_id]
        skill = self.rules['basic']['skill_id'] if kind == 'basic' else self.rules['moon']['skill_id'] if kind == 'moonbreak' else self.rules['challenge']['skill_id'] if kind == 'wipe' else self.rules['water'][kind + '_skill_id'] if kind in ('tornado', 'vortex') else self.rules['clones']['blast_skill_id'] if kind == 'clone_blast' else self.rules['puppets']['skill_id'] if kind == 'root' else self.rules['clones']['blast_skill_id']
        percent = job['percent'] * (self.damage_factor if kind == 'moonbreak' else 1)
        damage = math.ceil(self.r.store.state.powers[0][1] * percent / 100)
        packets = self.r._attack(p, environment=YezhiqiuHit(self, self.serial, actors, tuple(p), damage, skill_id=skill,
                               source_actor=job['source'], ordinary_skill=skill if kind == 'basic' else 0, kind=kind, job_id=job_id))
        if job_id not in self.jobs:packets.extend(self.cast_visuals.end('moon' if kind=='moonbreak' else job_id,0x400))
        if not self.active():packets.extend(self.cast_visuals.clear())
        return packets

    def _resolved(self, kind, job_id):
        job = self.jobs.pop(job_id)
        now = self.r.clock()
        self.history.append(dict(kind=kind, at=now, job_id=job_id))
        if kind == 'clone_blast':
            self.clones[job['source']]['spent'] = True
            self.heart_stacks += self.rules['clones']['blast_player_stacks']
        elif kind == 'moonbreak':
            self.moon_failures += 1
        elif kind == 'heart_dot':
            self.next_dot = job['due'] + self.rules['meditate']['dot_interval']
        elif kind in ('tornado', 'vortex'):
            self.nodes[job['hazard']]['next_damage'] = job['due'] + self.rules['water']['tick']
            self.nodes[job['hazard']]['touch_seen'] = False
        elif kind == 'wipe':
            self.next_wipe = now + self.rules['challenge']['repeat']

    def _cancel_meditation(self, tag):
        self._event(tag)
        self.meditation = None
        self.history.append(dict(kind=tag, at=self.r.clock()))

    def _meditation_position_valid(self, p):
        return self.meditation is not None and self._near(p, self.meditation['origin'], self.rules['meditate']['move_tolerance']) and self._near(p, self.moon_marker['physical'], self.rules['meditate']['radius'])

    def can_meditate(self, p):
        return bool(self.phase >= 1 and self.moon_marker and self.moon_marker['visible']
                    and self.meditation is None and not self._controlled()
                    and self._near(p, self.moon_marker['physical'], self.rules['meditate']['radius']))

    def state(self):
        if not self.active():
            return None
        sample = self.r._sample()
        if sample is None:
            return None
        p = sample[0]
        if self.meditation is not None and not self._meditation_position_valid(p):
            self._cancel_meditation('meditation-observed-move')
        now = self.r.clock()
        text = f'P{self.phase + 1}；个人心魔{self.heart_stacks}层，首领魔气{self.boss_stacks}层；吸收强化伤害×{self.damage_factor:.3g}。'
        if self.charge is not None:
            text += f' 明月碎蓄劲余{max(0, self.charge["due"] - now):.1f}秒，定力{self.boss["dingli"][0]}/{self.source_dingli}。'
        if now < self.weak_until:
            text += f' 破定虚弱余{self.weak_until - now:.1f}秒。'
        if self.meditation is not None:
            text += f' 正在调息，余{max(0, self.meditation["due"] - now):.1f}秒；移动或实际释放技能将中断。'
        text += f' 存活分身{sum(n["hp"][0] > 0 and not n["spent"] for n in self.clones.values())}，存活魔傀{sum(n["hp"][0] > 0 for n in self.puppets.values())}，永久漩涡{sum(n["visible"] for n in self.vortices.values())}处。'
        if self.challenge:
            text += ' 首领魔气30层解锁魔行天下（附件C级/存疑，离线按30执行）；打坐只清个人心魔。'
        for job in self.jobs.values():
            if job['kind'] in ('basic', 'wipe'):
                text += f' {"剑气" if job["kind"] == "basic" else "魔行天下"}余{max(0, job["due"] - now):.1f}秒。'
        ready = self.can_meditate(p)
        g = dict(kind='yezhiqiu', player=p[:2], boss=self.boss['physical'][:2], moon=None, basic=None,
                 clones=[], puppets=[], vortices=[], tornadoes=[], warning=None, moon_radius=self.rules['meditate']['radius'],
                 water_radius=self.rules['water']['radius'], vortex_radius=self.rules['water']['vortex_radius'])
        tips = []
        for job in self.jobs.values():
            if job['kind'] == 'wipe':
                tips.append(f'魔行天下还剩{max(0, job["due"]-now):.1f}秒，立即保命')
            elif job['kind'] == 'basic':
                g['basic'] = dict(origin=job['origin'][:2], direction=job['direction'], length=job['length'], angle=self.rules['basic']['angle'])
        if self.moon_marker:
            g['moon'] = self.moon_marker['physical'][:2]
        if self.charge:
            tips.append(f'优先破定，明月碎还剩{max(0, self.charge["due"]-now):.1f}秒')
        if self.water_cast:
            g['warning'] = self.water_cast['target'][:2]
            tips.append(f'离开漩涡落点，水龙卷还剩{max(0, self.water_cast["due"]-now):.1f}秒出现')
        if self.puppet_cast:
            tips.append(f'魔傀横行还剩{max(0, self.puppet_cast["due"]-now):.1f}秒，准备解控')
        for n in self.clones.values():
            if n['hp'][0] > 0 and not n['spent']:
                g['clones'].append(n['physical'][:2])
                tips.append(f'击破自己的分身，距自爆{max(0, n["expires"]-now):.1f}秒')
        for n in self.puppets.values():
            if n['hp'][0] > 0:
                g['puppets'].append(self._position(n, now)[0][:2])
        if g['puppets']:
            tips.append(f'拦截{len(g["puppets"])}只魔傀，本波已吸收{self.absorbed_by_wave[self.wave]}只')
        for n in self.tornadoes.values():
            if n['visible'] and now < n['expires']:
                g['tornadoes'].append(self._position(n, now)[0][:2])
                tips.append(f'沿外圈引开水龙卷，剩{n["expires"]-now:.1f}秒')
        g['vortices'] = [dict(point=n['physical'][:2], active=now>=n['active_from']) for n in self.vortices.values() if n['visible']]
        if self.meditation:
            tips.append('保持站定，停止施技')
        elif not tips and self.weak_until > now:
            tips.append('叶知秋虚弱中，趁机输出')
        elif not tips and g['moon']:
            tips.append('可用静心凝神，站定10秒' if ready else '靠近月光，解除控制后调息')
        elif not tips:
            tips.append('观察剑气方向，留意心魔分身')
        g['task'] = ' · '.join(tips)
        return dict(token=self.token, round=self.round, title='叶知秋 · 明月照心', text=text, geometry=g,
                    operations=[dict(id='meditate', label='F · 静心凝神（调息10秒）', enabled=ready)])

    def interact(self, operation, token, round_id, command_id, *, native=False):
        view = self.state()
        if view is None or token != self.token or type(round_id) is not int or round_id != self.round or not any(o['id'] == operation and o['enabled'] for o in view['operations']):
            raise ValueError('叶知秋调息位置、时机或交互代次已变化')
        p = self.r._sample()[0]
        self._event('meditate-start:' + command_id)
        self.meditation = dict(completed=False, origin=tuple(p), opened=self.r.clock(), due=self.r.clock() + self.rules['meditate']['duration'], casts_at_start={key: id(cast) for key, cast in self.r.casts.items()})
        packets = self.r._notice('开始10秒调息；站定并停止释放技能，完成后清个人心魔并恢复30%气血。')
        return packets if native else packets + self.native.sync()

    def poll(self, *, position_ready=True):
        packets = self._poll(position_ready=position_ready)
        return packets + self.native.sync()

    def _poll(self, *, position_ready):
        if not self.active():
            return self.cleanup()
        r = self.r
        sample = r._sample() if position_ready else None
        if sample is None:
            self.last_player = None
            return []
        p, now = sample[0], r.clock()
        self._observe_water(p, now)
        packets = []
        if self.meditation is not None and (not self._meditation_position_valid(p) or self._controlled()):
            self._cancel_meditation('meditation-move-or-control')
            packets += r._notice('移动或控制使调息中断，个人心魔未清除。')
        if self.pending is not None:
            packets += self._ground_poll()
            if packets:return packets
        if not self.ground:
            self._request('layout', self._layout_paths())
            return packets
        if self.phase < self.phase_target:
            timing = {}
            if self.phase == 0:
                timing = dict(moon_ms=self._stamp(self.rules['moon']['first']),
                              stack_ms=self._stamp(self.rules['meditate']['stack_interval']),
                              dot_ms=self._stamp(self.rules['meditate']['dot_interval']))
            self._event('phase:' + str(self.phase + 1), phase=self.phase+1, **timing)
            now = r.clock()
            self.phase += 1
            if self.phase == 1:
                self.next_moon = now + self.rules['moon']['first']
                self.next_stack = now + self.rules['meditate']['stack_interval']
                self.next_dot = now + self.rules['meditate']['dot_interval']
                self.clone_cast = None
                packets.extend(self.cast_visuals.end('clone',0x200))
                packets += r._notice('明月碎蓄劲7秒内破定可获得8秒虚弱。进入月光标记2.5米内按F静心凝神，站定10秒。')
            else:
                self.next_water = now + self.rules['water']['first']
                self.next_puppets = now + self.rules['puppets']['first']
                packets += r._notice('进入碧海潮生：龙卷追最近者，最远脚下留永久漩涡；每波8魔傀，可解控并实际击杀。')
        if self.phase >= 1 and self.moon_marker is None:
            self._request('moon', dict(moon=[self.ground['moon'][0]]))
        if self.phase == 2 and not self.center_ready and self.charge is None and now >= self.weak_until:
            self._request('boss-center', dict(boss=self._path(self.boss['physical'], self.ground['center'][0])))
        if self.meditation is not None and now >= self.meditation['due']:
            draft = copy.deepcopy(r.store.state)
            hp, maximum = draft.powers[0]
            draft.powers[0] = (min(maximum, hp + math.ceil(maximum * self.rules['meditate']['completion_heal_percent'] / 100)), maximum)
            self._event('meditation-complete', draft, heart=0, stack_ms=self._stamp(self.rules['meditate']['stack_interval']))
            now = r.clock()
            self.heart_stacks = 0
            self.meditation['completed'] = True
            self.meditation = None
            self.meditations += 1
            self.next_stack = now + self.rules['meditate']['stack_interval']
            packets += [build_unit_powers(r.mall.actor, hp=draft.powers[0])]
            packets += r._notice('完整调息完成：个人心魔已清零，并恢复30%气血；首领魔气不变。')
        if self.phase >= 1 and now >= self.next_stack:
            self._event('heart-stack', heart=self.heart_stacks+1,
                        stack_ms=self._stamp(self.next_stack-now+self.rules['meditate']['stack_interval']))
            self.heart_stacks += 1
            self.next_stack += self.rules['meditate']['stack_interval']
        if self.charge is not None:
            self._observe_break()
            if self.break_latched:
                self._event('moon-broken', weak_ms=self._stamp(self.rules['moon']['weak']),
                            moon_ms=self._stamp(max(0, self.next_moon-now)))
                packets.extend(self.cast_visuals.end('moon',0x200))
                now = r.clock()
                self.charge = None
                self.weak_until = now + self.rules['moon']['weak']
                self.breaks += 1
                self.history.append(dict(kind='moon-broken', at=now))
                packets += r._notice('真实破定成功：明月碎取消，叶知秋虚弱8秒。')
            elif now >= self.charge['due']:
                self._event('moon-failed')
                self.charge = None
                self.boss['dingli'] = (0, 0)
                self._job('moonbreak', 0, percent=self.rules['moon']['fail_percent'], source=self.boss['actor'])
                packets += [build_unit_powers(self.boss['actor'], dingli=(0, 0))]
        if self.weak_until and now >= self.weak_until:
            self._event('weak-end', weak_ms=0)
            self.weak_until = 0
            self.boss['dingli'] = (0, 0)
            packets += [build_unit_powers(self.boss['actor'], dingli=(0, 0))]
        for node in self.puppets.values():
            if node['hp'][0] <= 0:
                continue
            physical, wire = self._position(node, now)
            node.update(physical=physical, wire=wire)
            if self._near(physical, self.ground['center'][0], self.rules['puppets']['absorb_radius']):
                packets += self._retire(node, 'puppet-absorbed:' + str(node['actor']))
                node['absorbed'] = True
                self.absorbed_by_wave[node['wave']] += 1
                self.damage_factor = max(self.damage_factor, 1 + min(8, self.absorbed_by_wave[node['wave']]) / 8)
                self.boss_stacks += self.rules['puppets']['boss_stacks_per_absorb']
                self.history.append(dict(kind='puppet-absorbed', at=now, actor=node['actor'], wave=node['wave'], position=physical, boss_stacks=self.boss_stacks))
                if self.challenge and self.boss_stacks >= self.rules['challenge']['threshold'] and not self.wipe_unlocked:
                    self.wipe_unlocked = True
                    self.next_wipe = r.clock()
        for node in self.tornadoes.values():
            if not node['visible']:
                continue
            physical, wire = self._position(node, now)
            node.update(physical=physical, wire=wire)
            if now >= node['expires']:
                packets += self._retire(node, 'tornado-expired:' + str(node['actor']))
            elif now >= node['next_move'] and self.pending is None:
                candidates = self.participants()
                if candidates:
                    actor, target = min(candidates, key=lambda item: math.dist(item[1][:2], self.boss['physical'][:2]))
                    self._request('tornado-move', dict(path=self._path(physical, target)), actor=node['actor'], target=actor)
        for node in self.clones.values():
            if node['hp'][0] <= 0:
                continue
            if node['spent']:
                packets += self._retire(node, 'clone-exploded:' + str(node['actor']))
            elif now >= node['expires'] and not any(j['kind'] == 'clone_blast' and j['source'] == node['actor'] for j in self.jobs.values()):
                self._event('clone-explosion-open:' + str(node['actor']))
                self._job('clone_blast', 0, percent=self.rules['clones']['blast_percent'], source=node['actor'])
        if self.heart_stacks and now >= self.next_dot and not any(j['kind'] == 'heart_dot' for j in self.jobs.values()):
            self._event('heart-dot-open')
            self._job('heart_dot', 0, percent=self.rules['meditate']['percent_per_stack'] * self.heart_stacks, source=self.boss['actor'])
        for node in (*self.tornadoes.values(), *self.vortices.values()):
            if node['visible'] and now >= node['next_damage'] and not any(j.get('hazard') == node['actor'] for j in self.jobs.values()):
                self._event('water-tick-open:' + str(node['actor']))
                self._job(node['kind'], 0, percent=self.rules['water']['percent'], source=self.boss['actor'], hazard=node['actor'])
        for jid, job in tuple(self.jobs.items()):
            if job['kind'] == 'basic' and now < npc_shangshan_cast_until(self.boss):
                self._event('basic-cancel:' + str(jid))
                self.jobs.pop(jid)
                packets.extend(self.cast_visuals.end(jid,0x200))
                return packets
            if now < job['due']:
                continue
            if self.contacts(job['kind'], p, jid):
                return packets + self._hit(job['kind'], p, jid)
            self._event('miss:' + str(jid))
            self.jobs.pop(jid)
            packets.extend(self.cast_visuals.end('moon' if job['kind']=='moonbreak' else jid,0x400))
            if job['kind'] in ('tornado', 'vortex'):
                self.nodes[job['hazard']]['next_damage'] = now + self.rules['water']['tick']
                self.nodes[job['hazard']]['touch_seen'] = False
            elif job['kind'] == 'clone_blast':
                self.clones[job['source']]['spent'] = True
            elif job['kind'] == 'heart_dot':
                self.next_dot = now + self.rules['meditate']['dot_interval']
        if self.wipe_unlocked and now >= self.next_wipe and not any(j['kind'] == 'wipe' for j in self.jobs.values()):
            self._event('wipe-open', wipe_due=self._stamp(self.rules['challenge']['windup']))
            job=self._job('wipe', self.rules['challenge']['windup'], percent=self.rules['challenge']['damage_percent'], source=self.boss['actor'])
            packets += [self.cast_visuals.begin(r,job['id'],self.rules['challenge']['skill_id'],self.boss['actor'],routine=0x100)]
            packets += r._notice('首领魔气达到30层，魔行天下蓄劲！这是团灭强度攻击，职业免伤与复活仍按实际状态处理。')
        if self.phase == 0 and self.clone_cast is None and now >= self.next_clone:
            self._event('clone-charge')
            now = r.clock()
            self.clone_cast = dict(due=now + self.rules['clones']['windup'])
            self.next_clone = now + self.rules['clones']['interval']
            packets += [self.cast_visuals.begin(r,'clone',self.rules['clones']['skill_ids'][self.mid],self.boss['actor'],routine=0x100)]
        if self.clone_cast is not None and now >= self.clone_cast['due']:
            self._request('clone', dict(clone=[(p[0] + self.rules['clones']['spawn_offset'], p[1], p[2], p[3])]), owner=r.mall.actor)
        ready = self.charge is None and now >= self.weak_until and self.meditation is None and self.water_cast is None and self.puppet_cast is None
        if self.phase >= 1 and ready and now >= self.next_moon:
            self._event('moon-charge')
            now = r.clock()
            self.charge = dict(opened=now, due=now + self.rules['moon']['charge'])
            self.break_latched = False
            self.last_action_at = None
            self.boss['dingli'] = (self.source_dingli, self.source_dingli)
            self.next_moon = now + self.rules['moon']['interval']
            packets += [build_unit_powers(self.boss['actor'], dingli=self.boss['dingli']), self.cast_visuals.begin(r,'moon',self.rules['moon']['skill_id'],self.boss['actor'],routine=0x100)]
            packets += r._notice('明月碎蓄劲7秒：立刻用实际破定技能削空定力！')
        if self.phase == 2 and self.center_ready and ready and self.charge is None and now >= self.next_water:
            candidates = self.participants()
            if candidates:
                nearest = min(candidates, key=lambda item: math.dist(item[1][:2], self.boss['physical'][:2]))
                farthest = max(candidates, key=lambda item: math.dist(item[1][:2], self.boss['physical'][:2]))
                self._event('water-warning')
                now = r.clock()
                self.water_cast = dict(due=now + self.rules['water']['windup'], nearest=nearest[0], farthest=farthest[0], target=farthest[1])
                packets += r._notice('水龙卷与漩涡将在3秒后出现，请离开当前最远目标的脚下落点。')
        if self.water_cast is not None and now >= self.water_cast['due']:
            cast = self.water_cast
            self._request('water', dict(tornado=[self.ground['center'][0]], vortex=[cast['target']]), nearest=cast['nearest'], farthest=cast['farthest'])
        if self.phase == 2 and self.center_ready and ready and self.charge is None and self.water_cast is None and now >= self.next_puppets:
            self._event('puppet-warning')
            now = r.clock()
            self.puppet_cast = dict(due=now + self.rules['puppets']['windup'])
            packets += r._notice('魔傀横行将在2秒后定身全场并召出8名魔傀，准备解控。')
        if self.puppet_cast is not None and now >= self.puppet_cast['due']:
            self._request('puppets', self._puppet_paths(self.ground['center'][0]))
        if now >= max(self.next_basic, npc_shangshan_cast_until(self.boss)) and self.charge is None and now >= self.weak_until and self.meditation is None:
            conf = self.rules['basic']
            origin = self.boss['physical']
            direction = math.atan2(p[1] - origin[1], p[0] - origin[0])
            self._event('basic-open')
            now = r.clock()
            job=self._job('basic', conf['windup'], percent=0, source=self.boss['actor'], origin=origin, direction=direction, length=conf['length'], width=conf['width'])
            self.next_basic = now + conf['interval']
            packets += [self.cast_visuals.begin(r,job['id'],conf['skill_id'],self.boss['actor'],routine=0x100,direction=direction)]
        return packets

    def cleanup(self):
        if self.closed:
            return []
        self.closed = True
        self.pending = None
        self.jobs = {}
        self.meditation = None
        self.charge = None
        return self.native.clear()+self.cast_visuals.clear()+[build_npc_leave(actor) for actor, node in self.nodes.items() if node['visible']]
