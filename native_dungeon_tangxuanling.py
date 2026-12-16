"""唐玄灵：落杵木桩、真实召唤怪、吸引扫圈与圈内对掌。"""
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
from native_dungeon_units import position as unit_position
from native_zhenwu_visual_resources import npc_shangshan_cast_until, npc_shangshan_move_until
from skill_protocol import build_cast_visual_probe
from native_dungeon_cast_visuals import CastVisuals


@lru_cache(maxsize=1)
def resources():
    data = json.loads((Path(__file__).resolve().parent / 'static/dungeons/reference_mechanics/tangxuanling.json').read_bytes())
    if data['schema'] != 'offline-document-tangxuanling-v1':
        raise ValueError('唐玄灵机制数据版本不符')
    return data


@dataclass(frozen=True)
class TangxuanlingHit(HazardHit):
    kind: str = 'basic'
    job_id: int = 0

    @property
    def receipt(self):
        return f'tangxuanling:{self.controller.token}:hit:{self.serial}:{self.job_id}'

    def validate(self):
        m = self.controller
        job = m.jobs.get(self.job_id)
        if m.r.document_mechanics is not m or not m.active() or self.serial != m.serial or job is None:
            raise ValueError('唐玄灵来袭时点已变化')
        if (job['kind'], job['source'], job['skill_id']) != (self.kind, self.source_actor, self.skill_id) or self.source is None or self.source['hp'][0] <= 0 or self.ordinary_skill != self.skill_id or not self.actors or self.actors != m.contacts(self.kind, self.position, self.job_id):
            raise ValueError('唐玄灵来袭来源或接触已变化')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        self.validate()
        from native_dungeon_damage import quote_npc_attack, POLICY
        m = self.controller
        data = m.r._npc_data()
        node = copy.deepcopy(data['nodes'][str(self.skill_id)])
        node['selection'].update(distanceMin=0, distanceMax=100000, range=100000)
        node['fields']['m_fLifeDamageFactor'] = m.jobs[self.job_id]['factor']
        caster = m.r._npc(self.source)
        if self.kind == 'sweep':
            caster = replace(caster, enemy=True)
        plan = quote_npc_attack(self.skill_id, caster, defender, policy=POLICY,
            rng=m.r.rng, catalog_data=dict(data, nodes={**data['nodes'], str(self.skill_id): node}),
            aggregate_combo=False, incoming=incoming, incoming_modifiers=incoming_modifiers)
        plan.update(environmental=False, document_receipt=self.receipt, hazard_actors=self.actors,
            document_offline_factor=m.jobs[self.job_id]['factor'])
        return plan

    def prepare_shared(self, draft):
        return self.controller._retire(draft, self.controller.nodes) if draft.powers[0][0] <= 0 else []

    def committed(self, plan):
        m = self.controller
        if self.receipt not in m.r.context['casts']:
            raise ValueError('唐玄灵来袭尚未提交')
        m.serial += 1
        m.round += 1
        m._resolved(self.job_id, hit=any(v['hit'] for v in plan['hits']))


class Tangxuanling:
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
        self.started = None
        self.phase = self.phase_target = 0
        self.round = 0
        self.serial = 1
        self.generation = self.query_serial = self.job_serial = 0
        self.nodes, self.jobs, self.ground = {}, {}, {}
        self.cast_visuals = CastVisuals()
        self.pending = None
        self.retry = 0
        self.history, self.commands = [], []
        self.adds_started = self.vajra_started = self.palm_started = False
        self.next_basic = self.next_fall = self.next_adds = self.next_pull = self.next_palm = math.inf
        self.fall_round = self.add_round = self.palm_round = 0
        self.world = self.channel = self.pull = None
        self.pull_immune_until = 0
        self.last_motion = None
        self.accepted_casts = {}
        self.escaped_casts = {}
        self.escape_facts = {}
        from native_dungeon_lianhua_input import NativeLianhua
        self.native = NativeLianhua(self, 113528)

    def scope(self):
        return self.r.mall.actor, self.r.context['map_id'], self.r.scene, self.r.instance

    def active(self):
        return not self.closed and self.scope() == self.bound_scope and self.r.active() and self.r.boss is self.boss and self.boss['hp'][0] > 0 and self.r.store.state.powers[0][0] > 0

    def open_stage(self, job, position):
        return None, []

    def inside(self, job, position):
        return None

    def block(self, job, position, plan):
        return None

    def action_committed(self):
        return []

    def accepted(self, key, cast):
        if not self.active() or self.r.casts.get(key) is not cast or not cast['charged'] or not cast['accepted'] or self.accepted_casts.get(key) == id(cast):
            return []
        if self.channel is not None:
            self._event('channel-action-cancel')
            self.channel = None
            self.history.append(dict(kind='channel-cancel', reason='paid-player-action', at=self.r.clock()))
        control = self.escape_facts.get(key)
        proven = self.pull is not None and control == (id(cast), self.pull['id'])
        packets = self.escape_committed(key, cast, prevents_control=True) if self.pull is not None and (proven or self._immune_control(source_root=key[0])) else []
        self.accepted_casts[key] = id(cast)
        return packets

    def cast_installed(self, prepared, proposal):
        """消费原职业Store后已安装的真实解控动作，不靠技能名生成事实。"""
        from native_career_cast_bridge import Commit, _SEAL
        if type(prepared) is not Commit or prepared.seal is not _SEAL or prepared.cast is not proposal.get('_career_cast'):
            raise ValueError('唐玄灵解控需要原职业已提交施法')
        action = prepared.action
        from native_career_action_owner import ActionsProposal, _SEAL as action_seal, _fingerprint
        if type(action) is not ActionsProposal or action.seal is not action_seal or action.payload_sha256 != _fingerprint(action):
            raise ValueError('唐玄灵解控职业动作内容已变化')
        if action.owner is not self.r or action.scope != self.bound_scope or action.token not in getattr(action.controller, '_career_action_installed', {}):
            raise ValueError('唐玄灵解控职业事务或场景不符')
        if not self.active() or self.pull is None:
            return
        key = (proposal['spell'], proposal['flow'])
        cast = self.r.casts[key]
        if cast['created'] < self.pull['started']:
            return
        if any(a['kind'] in ('clear_control', 'cleanse_control_request', 'cleanse_self_control', 'cleanse') and a['source_root'] == key[0] for a in action.applied):
            self.escape_facts[key] = (id(cast), self.pull['id'])

    def escape_committed(self, key, cast, *, prevents_control):
        if not self.active() or self.r.casts.get(key) is not cast or not cast['charged'] or not cast['accepted'] or not prevents_control or self.escaped_casts.get(key) == id(cast):
            raise ValueError('唐玄灵解控需要当前真实已付费职业动作及已验证免控事实')
        self._event('escape:' + str(key))
        self.pull = None
        self.pull_immune_until = self.r.clock() + self.rules['central_vajra']['control_escape_immunity_seconds']
        self.escaped_casts[key] = id(cast)
        return self.cast_visuals.end('pull',0x200)+self.r._notice('已解开金刚杵吸引。')

    def _event(self, tag, draft=None):
        if self.scope() != self.bound_scope:
            raise ValueError('唐玄灵事件所属场景已变化')
        if draft is None:
            draft = copy.deepcopy(self.r.store.state)
        receipt = f'tangxuanling:{self.token}:event:{self.round}:{tag}'
        if receipt in self.r.context['casts']:
            raise ValueError('唐玄灵事件重复提交')
        draft.travel['instance']['casts'] = (draft.travel['instance']['casts'] + [receipt])[-256:]
        self.r._commit(draft)
        self.round += 1

    def store_committed(self):
        if self.closed:
            return
        hp, maximum = self.r.context['hp'][str(self.boss['actor'])]
        thresholds = self.rules['phases']['challenge_thresholds' if self.challenge else 'normal_thresholds']
        self.phase_target = sum(hp * 100 <= maximum * v for v in thresholds) if hp > 0 else self.phase

    def prepare_death(self, draft, node):
        if node is self.boss:
            self._retire(draft, self.nodes)

    def project(self, c):
        if not self.active() or c.actor_id not in self.nodes or 'tangxuanling-document' in c.adapter_notes:
            return c
        n = self.nodes[c.actor_id]
        return replace(c, position=unit_position(n, self.r.clock())[0], visible=n['visible'], enemy=n['enemy'],
            hp_floor=c.hp if n['service'] else 0, adapter_notes=(*c.adapter_notes, 'tangxuanling-document'))

    def _near(self, a, b, radius, height=300):
        return a[3] == b[3] and abs(a[2] - b[2]) <= height and math.dist(a[:2], b[:2]) <= radius

    def _controlled(self, actor):
        entry = getattr(self.r.c.active[0], 'entry_skills', None)
        return bool(entry and entry.controlled(actor)) or actor == self.r.mall.actor and self.r.clock() < self.r.document_control.stagger_until

    def _grounded(self, point):
        from native_air_fact import project
        sample = self.r.entry_sample(self.r.scene, self.r.mall.actor, self.r.context['map_id'])
        return sample is not None and project(dict(scope=self.scope()), sample).get('original_native_is_air') is False and point[3] == self.ground['center'][0][3]

    def _node(self, template, kind, physical, wire, slot, **extra):
        attributes = resources()['visual_candidate']['original_npc']['attributes'] if kind == 'post' else self.spec['npcs'][str(template)]['attributes']
        a = copy.deepcopy(attributes)
        service = kind in ('fall', 'vajra', 'gold', 'monk')
        hp = self.rules['wooden_posts']['hp'] if kind == 'post' else int(a['nMAX_HP'])
        if kind == 'post':
            a.update(nMAX_HP=str(hp), nMAX_DINGLI='0', nINIT_DINGLI='0', enumNpcType='ET_NORMAL',
                szName='木桩', dwGang='9', dwAttitude='2', BornEvent='', dwFightingAI='0')
        actor = (2 << 48) | int.from_bytes(hashlib.sha256(f'{self.token}:{self.generation}:{kind}:{slot}'.encode()).digest()[:6], 'big')
        dingli = 0 if service else int(a['nMAX_DINGLI'])
        row = dict(boss_id=2, template_id=template, name='木桩' if kind == 'post' else a['szName'], level=int(a['nLevel']), max_hp=hp,
            skills=[113504] if kind in ('small', 'large') else [], original_definition=dict(attributes=a),
            position=dict(x=wire[0], y=wire[1], z=wire[2], layer=wire[3]))
        return dict(actor=actor, row=row, hp=(hp, hp), dingli=(dingli, dingli), kind=kind, slot=slot,
            physical=physical, wire=wire, step=None, visible=True, enemy=not service, service=service, counterable=not service,
            aggro=False, phase=0, next_attack=math.inf, skill_ready={}, skill_index=0, last_move=0,
            next_move=self.r.clock(), owned_facing_radians=0., owned_facing_verified=True,
            owned_facing_origin='唐玄灵核地形候选', born=self.r.clock(), **extra)

    def _spawn_packet(self, n):
        a = n['row']['original_definition']['attributes']
        w = n['wire']
        return build_npc_spawn(NpcSpawn(n['actor'], n['row']['template_id'], *w[:3], layer=w[3], name=n['row']['name'],
            level=n['row']['level'], hp=n['hp'], camp=0 if n['service'] else int(a['dwGang']), nature=0 if n['service'] else int(a['dwAttitude'])))

    def _retire(self, draft, actors):
        actors = set(actors)
        for actor in actors:
            draft.travel['instance']['hp'].pop(str(actor), None)
        draft.travel['instance']['dead'] = [a for a in draft.travel['instance']['dead'] if a not in actors]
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

    def clip_segment(self, start, end):
        """共享普通移动、翻滚/冲刺和强制位移必须在提交前调用。"""
        if start[3] != end[3]:
            raise ValueError('唐玄灵木桩路径不可跨层')
        dx, dy = end[0] - start[0], end[1] - start[1]
        length2 = dx * dx + dy * dy
        fraction = 1.
        for n in self.nodes.values():
            if n['kind'] != 'post' or n['hp'][0] <= 0 or n['physical'][3] != start[3]:
                continue
            fx, fy = start[0] - n['physical'][0], start[1] - n['physical'][1]
            radius = self.rules['wooden_posts']['radius'] + 40
            c = fx * fx + fy * fy - radius * radius
            zlow, zhigh = n['physical'][2] - 100, n['physical'][2] + self.rules['wooden_posts']['height']
            if not length2:
                dz = end[2] - start[2]
                if c <= 0 and dz and not zlow <= start[2] <= zhigh:
                    entry, leave = sorted(((zlow - start[2]) / dz, (zhigh - start[2]) / dz))
                    if 0 <= entry <= min(1., leave):
                        fraction = min(fraction, max(0., entry - 1 / abs(dz)))
                continue
            if c <= 0 and zlow <= start[2] <= zhigh:
                if fx * dx + fy * dy >= 0:
                    continue
                fraction = 0.
                continue
            b = 2 * (fx * dx + fy * dy)
            disc = b * b - 4 * length2 * c
            if length2 and disc >= 0:
                entry = max(0., (-b - math.sqrt(disc)) / (2 * length2))
                leave = min(1., (-b + math.sqrt(disc)) / (2 * length2))
                dz = end[2] - start[2]
                if dz:
                    zentry, zleave = sorted(((zlow - start[2]) / dz, (zhigh - start[2]) / dz))
                    entry, leave = max(entry, zentry), min(leave, zleave)
                elif not zlow <= start[2] <= zhigh:
                    continue
                if 0 <= entry <= leave and entry <= fraction:
                    fraction = max(0., entry - 1 / max(1, math.sqrt(length2)))
        return tuple(start[i] + fraction * (end[i] - start[i]) for i in range(3)) + (start[3],)

    def constrain_movement(self, path):
        if not self.active() or len(path) < 2:
            return tuple(path)
        result = [tuple(path[0])]
        for end in path[1:]:
            clipped = self.clip_segment(result[-1], tuple(end))
            result.append(clipped)
            if clipped != tuple(end):
                break
        return tuple(result)

    def _path(self, a, b):
        count = max(1, math.ceil(math.dist(a[:2], b[:2]) / 100))
        return [tuple(a[j] + (b[j] - a[j]) * i / count for j in range(3)) + (a[3],) for i in range(count + 1)]

    def _request(self, kind, paths, **extra):
        if self.pending is not None or self.r.clock() < self.retry:
            return
        points, layout = [], []
        for key, path in paths.items():
            for i, point in enumerate(path):
                points.append(dict(key=f'txl:{self.token}:{self.query_serial}:{key}:{i}', x=round(point[0]), y=round(point[1]), layer=point[3]))
                layout.append((key, i))
        ticket = self.r.terrain.request(self.r.scene, self.r.mall.actor, self.r.context['map_id'], points, self.boss['wire'][2])
        if ticket:
            self.pending = dict(kind=kind, paths=paths, points=points, layout=layout, ticket=ticket, answer=None,
                deadline=self.r.clock() + self.rules['geometry']['terrain_timeout'], extra=extra)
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
            if v is None or (v['x'], v['y'], v.get('layer')) != (point['x'], point['y'], point['layer']) or not all(type(v.get(k)) in (int, float) and math.isfinite(v[k]) for k in ('physical_z', 'wire_z')) or abs(v['physical_z'] - heights.get(key, q['paths'][key][0][2])) > self.rules['geometry']['terrain_max_step']:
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
        kind, now = q['kind'], self.r.clock()
        made, packets = [], []
        if kind in ('fall', 'adds', 'palm', 'vajra'):
            for key, descriptor in q['extra']['descriptors'].items():
                template, role = descriptor
                made.append(self._node(template, role, paths[key][0], wires[key][0], key))
        if kind == 'move':
            actor = q['extra']['actor']
            n = self.boss if actor == self.boss['actor'] else self.nodes.get(actor)
            if n is None or n['hp'][0] <= 0 or self._controlled(actor) or now < npc_shangshan_move_until(n) or math.dist(unit_position(n, now)[0][:3], q['extra']['begin'][:3]) > 1 or unit_position(n, now)[0][3] != q['extra']['begin'][3]:
                self.pending = None
                return []
            from native_dungeon_tangxuanling_motion import constrain
            paths['move'], clipped_wires = constrain(self.r, paths['move'], wires['move'])
            wires['move'] = tuple(tuple(round(v) for v in p[:3]) + (p[3],) for p in clipped_wires)
        if kind == 'pull':
            begin = q['extra']['begin']
            sample = self.r._sample()
            if self.pull is None or self.pull['id'] != q['extra']['pull_id'] or now >= self.pull['until'] or sample is None or sample[0][3] != begin[3] or math.dist(sample[0][:3], begin[:3]) > 60 or self._immune_control():
                self.pending = None
                return []
            from native_dungeon_tangxuanling_motion import constrain
            paths['pull'], wires['pull'] = constrain(self.r, paths['pull'], wires['pull'])
        draft = copy.deepcopy(self.r.store.state)
        for n in made:
            draft.travel['instance']['hp'][str(n['actor'])] = list(n['hp'])
        self._event(kind + '-ground', draft)
        self._install(made)
        packets += [self._spawn_packet(n) for n in made]
        if kind == 'layout':
            self.ground = {key: (path[0], wires[key][0]) for key, path in paths.items()}
            self.started = now
            self.next_basic = now + self.rules['basic']['first']
            self.next_fall = now + self.rules['falling_vajras']['first']
        elif kind == 'fall':
            self.fall_round += 1
            self.next_fall = now + self.rules['falling_vajras']['interval']
            n = next(n for n in made if n['kind'] == 'fall')
            conf = self.rules['falling_vajras']
            n['expires'] = now + conf['warning_seconds'] + conf['lifetime_after_impact']
            self._job('fall', conf['warning_seconds'], self.boss, 113504, n['physical'], conf['radius'], conf['factor'])
            packets += self.r._notice('落杵预警：离开落点，转火清理木桩。')
        elif kind == 'adds':
            self.add_round += 1
            self.next_adds = now + self.rules['persistent_adds']['interval']
            for n in made:
                n['next_attack'] = now + self.rules['persistent_adds']['first_attack_after_spawn']
        elif kind == 'vajra':
            self.vajra_started = True
        elif kind == 'palm':
            conf = self.rules['palm_world']
            self.palm_round += 1
            self.world = dict(generation=self.palm_round, start=now, deadline=now + conf['deadline_seconds'],
                gold=next(n['actor'] for n in made if n['kind'] == 'gold'), monk=next(n['actor'] for n in made if n['kind'] == 'monk'),
                large=next(n['actor'] for n in made if n['kind'] == 'large'), success=False)
            self.next_palm = now + conf['interval']
            for n in made:
                if n['kind'] == 'large':
                    n['next_attack'] = now + conf['large_add_attack_interval']
            packets += self.r._notice('照见万法：70秒内保护对掌。进入金圈后使用对掌或从导航开始，保持3秒；大怪实际命中会打断。')
            packets += [self.cast_visuals.begin(self.r, 'palm', 113553, self.boss['actor'], routine=0x100)]
        elif kind == 'move':
            path = paths['move']
            lengths = [math.dist(a[:3], b[:3]) for a, b in zip(path, path[1:])]
            total = sum(lengths)
            n['next_move'] = now + .25
            if total:
                speed = q['extra']['speed']
                n['step'] = dict(path=path, wires=wires['move'], lengths=lengths, begin=now, end_at=now + total / speed, speed=speed)
                angle = math.atan2(path[-1][1] - path[0][1], path[-1][0] - path[0][0])
                packets += [build_npc_walk_speed(n['actor'], speed), _npc_ground_path(n['actor'], wires['move'], angle, speed=speed)]
        elif kind == 'pull':
            from native_dungeon_control import HitControl
            path = tuple(tuple(round(v) for v in point[:3]) + (point[3],) for point in wires['pull'])
            angle = math.atan2(path[-1][1] - path[0][1], path[-1][0] - path[0][0])
            packets.extend(self.cast_visuals.end('pull',0x400))
            opening=[self.cast_visuals.begin(self.r,'pull',113544,self.pull['source'],routine=0x100,direction=angle)]
            flow=self.cast_visuals.opened['pull'][2]
            control = HitControl(self.r.document_control, (self.r.instance, id(self.boss), 113544, flow), 0, 0, path, angle, '唐玄灵金刚杵吸引')
            packets += control.feedback(opening)
            self.pull['issued'] += math.dist(paths['pull'][0][:2], paths['pull'][-1][:2])
            self.pull['next'] = now + self.rules['central_vajra']['pull_step_seconds']
            self.last_motion = dict(kind='pull', physical_path=paths['pull'], wire_path=path, at=now, arrival_observed=False)
        self.pending = None
        return packets

    def _change_phases(self):
        if self.phase == self.phase_target:
            return []
        self._event('phase:' + str(self.phase_target))
        self.phase = self.phase_target
        now = self.r.clock()
        if not self.adds_started and (self.phase >= 2 if self.challenge else self.phase >= 1):
            self.adds_started = True
            self.next_adds = now + self.rules['persistent_adds']['first_after_threshold']
        if self.challenge and self.phase >= 1 and math.isinf(self.next_pull):
            self.next_pull = now + self.rules['central_vajra']['first_after_threshold']
        if self.challenge and self.phase >= 3 and not self.palm_started:
            self.palm_started = True
            self.next_palm = now + self.rules['palm_world']['first_after_threshold']
        return self.r._notice(f'唐玄灵阶段已随真实血量进入P{self.phase + 1}。')

    def _job(self, kind, warning, source, skill, origin, radius, factor):
        self.job_serial += 1
        job = dict(id=self.job_serial, kind=kind, opened=self.r.clock(), due=self.r.clock() + warning,
            source=source['actor'], skill_id=skill, origin=tuple(origin), radius=radius, factor=factor)
        self.jobs[job['id']] = job
        return job

    def contacts(self, kind, point, job_id):
        job = self.jobs.get(job_id)
        if job is None or job['kind'] != kind or self.r.clock() < job['due']:
            return ()
        source = self.boss if job['source'] == self.boss['actor'] else self.nodes.get(job['source'])
        if source is None or source['hp'][0] <= 0 or kind in ('basic', 'small', 'large') and (self._controlled(source['actor']) or self.r.clock() < npc_shangshan_cast_until(source)):
            return ()
        return (source['actor'],) if self._near(point, job['origin'], job['radius'], 3000 if kind in ('sweep', 'fullscreen') else 300) else ()

    def _hit(self, job, point):
        hit = TangxuanlingHit(self, self.serial, self.contacts(job['kind'], point, job['id']), tuple(point), 0,
            skill_id=job['skill_id'], source_actor=job['source'], ordinary_skill=job['skill_id'], kind=job['kind'], job_id=job['id'])
        packets = self.r._attack(point, environment=hit)
        if job['id'] not in self.jobs:packets.extend(self.cast_visuals.end(job['id'], 0x400))
        if job['kind']=='fullscreen' and job['id'] not in self.jobs:packets.extend(self.cast_visuals.end('palm',0x400))
        if not self.active():packets.extend(self.cast_visuals.clear())
        return packets

    def _resolved(self, job_id, *, hit=False):
        job = self.jobs.pop(job_id)
        self.history.append(dict(kind=job['kind'], at=self.r.clock(), hit=hit, source=job['source']))
        if job['kind'] == 'large' and hit and self.channel is not None:
            self.channel = None
            self.history.append(dict(kind='channel-cancel', reason='actual-large-hit', at=self.r.clock()))
        if job['kind'] == 'fullscreen':
            self.world = None
            self.channel = None

    def _open_attack(self, node, kind):
        now = self.r.clock()
        if self._controlled(node['actor']) or now < npc_shangshan_cast_until(node):
            return []
        if kind == 'large':
            conf = self.rules['palm_world']
            warning, interval, factor = conf['large_add_attack_warning'], conf['large_add_attack_interval'], conf['large_add_attack_factor']
        else:
            warning = self.rules['basic']['warning_seconds'] if kind == 'basic' else self.rules['persistent_adds']['attack_warning_seconds']
            interval, factor = self.rules['basic']['interval'] if kind == 'basic' else 5., 3
        self._event(kind + '-attack')
        job = self._job(kind, warning, node, 113504, unit_position(node, now)[0], 400, factor)
        if kind == 'basic':
            self.next_basic = now + interval
        else:
            node['next_attack'] = now + interval
        return [self.cast_visuals.begin(self.r, job['id'], 113504, node['actor'], routine=0x100, direction=node['owned_facing_radians'])]

    def _fall_request(self, point):
        conf = self.rules['falling_vajras']
        center = self.ground['center'][0]
        seed = int.from_bytes(hashlib.sha256(f'{self.token}:fall:{self.fall_round}'.encode()).digest()[:8], 'big')
        angle = seed / 2**64 * math.tau
        fall = (point[0] + 250 * math.cos(angle), point[1] + 250 * math.sin(angle), *point[2:])
        distance = math.dist(fall[:2], center[:2])
        if distance > self.rules['geometry']['arena_radius']:
            fall = tuple(center[i] + (fall[i] - center[i]) * self.rules['geometry']['arena_radius'] / distance for i in range(3)) + (center[3],)
        template = conf['challenge_template' if self.challenge else 'normal_template']
        paths, descriptors = dict(fall=[fall]), dict(fall=(template, 'fall'))
        # 留出正北350宽逃生走廊和149金圈，不通过清除旧桩维持通道。
        for i in range(self.rules['wooden_posts']['count_each_wave']):
            a = angle + i * math.pi
            for attempt in range(24):
                theta = a + attempt * math.tau / 24
                radius = 900 + (self.fall_round % 4) * 450
                p = (round(center[0] + radius * math.cos(theta)), round(center[1] + radius * math.sin(theta)), *center[2:])
                occupied = [n['physical'] for n in self.nodes.values() if n['kind'] == 'post' and n['hp'][0] > 0] + [v[0] for k, v in paths.items() if k != 'fall']
                if abs(p[0] - center[0]) < 315 and p[1] > center[1] or self._near(p, self.ground['149'][0], 900) or self._near(p, point, 250) or any(self._near(p, q, 300) for q in occupied):
                    continue
                key = 'post' + str(i)
                paths[key] = [p]
                descriptors[key] = (20184208, 'post')
                break
            else:
                # 场地已积满时只发落杵，原木桩不偷偷清理；明确离线空间上限。
                break
        self._request('fall', paths, descriptors=descriptors)

    def _adds_request(self):
        center = self.ground['center'][0]
        paths, descriptors = {}, {}
        for i, template in enumerate(self.rules['persistent_adds']['templates']):
            angle = (self.add_round + i * 2) * math.pi / 2
            key = 'small' + str(i)
            paths[key] = [(round(center[0] + 1800 * math.cos(angle)), round(center[1] + 1800 * math.sin(angle)), *center[2:])]
            descriptors[key] = (template, 'small')
        self._request('adds', paths, descriptors=descriptors)

    def _palm_request(self):
        conf = self.rules['palm_world']
        center = self.ground['center'][0]
        large = (center[0] + conf['large_add_spawn_offset'][0], center[1] + conf['large_add_spawn_offset'][1], *center[2:])
        self._request('palm', dict(gold=[self.ground['149'][0]], monk=[self.ground['333'][0]], large=[large]),
            descriptors=dict(gold=(conf['gold_template'], 'gold'), monk=(conf['monk_template'], 'monk'), large=(conf['large_add_template'], 'large')))

    def _immune_control(self, *, source_root=None):
        if source_root is None and self.r.clock() < self.pull_immune_until:
            return True
        entry = self.r.c.active[0].entry_skills
        from native_career_sequence_immunity import active
        leases = (entry.state or {}).get('status', {}).get('career_effect_leases', {}).values()
        return any(v['target'] == self.r.mall.actor and (source_root is None or v['source'] == source_root) and tuple(v['scope']) == self.scope() and active(entry, v, self.r.clock()) and
            (v.get('sequence_owner') or self.r.clock() < v['until']) and (v.get('modifiers', {}).get('immune_control') or v.get('modifiers', {}).get('immune_all')) for v in leases)

    def _start_pull(self):
        conf = self.rules['central_vajra']
        source = next(n for n in self.nodes.values() if n['kind'] == 'vajra')
        self._event('pull-open')
        now = self.r.clock()
        self.pull = dict(id=self.round, source=source['actor'], started=now, until=now + conf['pull_seconds'], next=now, issued=0)
        self.next_pull = now + conf['interval']
        for skill, due, radius, factor in zip(conf['sweep_skills'], conf['sweep_times_after_start'], conf['sweep_radii'], conf['factors']):
            self._job('sweep', due, source, skill, self.ground['center'][0], radius, factor)
        return self.r._notice('金刚杵吸引：解控向外走，千机扫将连续扩张三轮。')

    def _poll_pull(self, point):
        pull = self.pull
        if pull is None:
            return []
        conf = self.rules['central_vajra']
        now = self.r.clock()
        if now >= pull['until'] or pull['issued'] >= conf['pull_distance']:
            self._event('pull-finish')
            self.pull = None
            return self.cast_visuals.end('pull',0x400)
        if self.pending is not None or now < pull['next'] or self._immune_control() or not self._near(point, self.ground['center'][0], conf['pull_radius']):
            return []
        center = self.ground['center'][0]
        distance = math.dist(point[:2], center[:2])
        step = min(distance, conf['pull_distance'] - pull['issued'], conf['pull_distance'] / conf['pull_seconds'] * conf['pull_step_seconds'])
        if step <= 1:
            return []
        end = tuple(point[i] + (center[i] - point[i]) * step / distance for i in range(3)) + (point[3],)
        end = self.clip_segment(point, end)
        if math.dist(point[:2], end[:2]) <= 1:
            return []
        self._request('pull', dict(pull=self._path(point, end)), begin=point, pull_id=pull['id'])
        return []

    def _stop_unit(self, node, now):
        node['physical'], node['wire'] = unit_position(node, now)
        node['step'] = None
        wire = tuple(round(v) for v in node['wire'][:3]) + (node['wire'][3],)
        return build_npc_stop(node['actor'], wire, node['owned_facing_radians'])

    def _poll_units(self, point):
        now = self.r.clock()
        packets = []
        for n in [self.boss, *self.nodes.values()]:
            if n['step'] is not None:
                controlled = self._controlled(n['actor']) or now < npc_shangshan_move_until(n)
                if controlled:
                    self._event('unit-control-stop:' + str(n['actor']))
                    packets.append(self._stop_unit(n, now))
                else:
                    n['physical'], n['wire'] = unit_position(n, now)
                    if now >= n['step']['end_at']:
                        n['step'] = None
        for n in self.nodes.values():
            if n['kind'] in ('small', 'large') and n['hp'][0] > 0 and not self._controlled(n['actor']) and self._near(point, n['physical'], 400) and now >= max(n['next_attack'], npc_shangshan_cast_until(n)) and not any(j['source'] == n['actor'] for j in self.jobs.values()):
                return packets + self._open_attack(n, n['kind'])
        if self.pending is None:
            for n in [*self.nodes.values(), self.boss]:
                if n is not self.boss and n['kind'] not in ('small', 'large') or n['hp'][0] <= 0 or self._controlled(n['actor']) or n['step'] is not None or now < max(n.get('next_move', 0), npc_shangshan_move_until(n)):
                    continue
                start = n['physical']
                distance = math.dist(start[:2], point[:2])
                if start[3] != point[3] or distance <= 300:
                    continue
                speed = 700 if n is self.boss else self.rules['persistent_adds']['original_speed'] if n['kind'] == 'small' else self.rules['palm_world']['large_add_speed']
                amount = min(distance - 250, speed * .5)
                end = tuple(start[i] + (point[i] - start[i]) * amount / distance for i in range(3)) + (start[3],)
                end = self.clip_segment(start, end)
                if math.dist(start[:2], end[:2]) > 1:
                    self._request('move', dict(move=self._path(start, end)), actor=n['actor'], speed=speed, begin=tuple(start))
                    break
        return packets

    def _finish_world(self, success):
        world = self.world
        retired = [world['gold'], world['monk']]
        draft = copy.deepcopy(self.r.store.state)
        packets = self._retire(draft, retired)
        self._event('palm-success' if success else 'palm-failed', draft)
        self._install(retired=retired)
        if success:
            self.channel['completed'] = True
        self.channel = None
        self.history.append(dict(kind='palm-resolution', generation=world['generation'], success=success, at=self.r.clock()))
        if success:
            packets.extend(self.cast_visuals.end('palm',0x200))
            self.world = None
            packets += self.r._notice('对掌完成，本轮全屏AOE已取消。')
        else:
            world['success'] = False
            world['resolving'] = True
            conf = self.rules['palm_world']
            self._job('fullscreen', 0, self.boss, 113504, self.ground['center'][0], conf['failed_aoe_radius'], conf['failed_aoe_factor'])
        return packets

    def poll_deadline(self):
        if self.world is not None and not self.world.get('resolving') and self.r.clock() >= self.world['deadline']:
            return self._finish_world(False)
        return []

    def _poll_channel(self, point):
        deadline_packets = self.poll_deadline()
        if deadline_packets or self.channel is None:
            return deadline_packets
        if self._controlled(self.r.mall.actor):
            self._event('channel-control-cancel')
            self.channel = None
            self.history.append(dict(kind='channel-cancel', reason='player-controlled', at=self.r.clock()))
            return []
        conf = self.rules['palm_world']
        valid = self._grounded(point) and self._near(point, self.ground['149'][0], conf['gold_radius']) and self._near(point, self.channel['position'], 5)
        if not valid:
            self._event('channel-position-cancel')
            self.channel = None
            self.history.append(dict(kind='channel-cancel', reason='position-or-air', at=self.r.clock()))
            return []
        if self.r.clock() >= self.channel['complete_at']:
            return self._finish_world(True)
        return []

    def state(self):
        if not self.active():
            return None
        sample = self.r._sample()
        p = sample[0] if sample else None
        world = self.world
        enabled = world is not None and not world.get('resolving') and self.r.clock() + self.rules['palm_world']['channel_seconds'] < world['deadline'] and self.channel is None and p is not None and not self._controlled(self.r.mall.actor) and self._grounded(p) and self._near(p, self.ground['149'][0], self.rules['palm_world']['gold_radius'])
        operations = [] if world is None else [dict(id='palm:' + str(world['generation']), label='开始对掌（保持3秒）', enabled=bool(enabled))]
        text = f'P{self.phase + 1}；木桩{sum(n["kind"] == "post" and n["hp"][0] > 0 for n in self.nodes.values())}根。'
        if world is not None:
            text += f' 对掌窗口余{max(0, world["deadline"] - self.r.clock()):.1f}秒。'
        if self.channel is not None:
            text += f' 对掌中余{max(0, self.channel["complete_at"] - self.r.clock()):.1f}秒。'
        geometry = None
        if p is not None and self.ground:
            now = self.r.clock()
            zones = []
            if world is not None and not world.get('resolving'):
                position = self.ground['149'][0]
                distance = '不同层' if p[3] != position[3] else f'距金圈中心{math.dist(p[:2], position[:2])/100:.1f}米'
                operations[0]['label'] += '·' + distance
                detail = f'对掌中余{max(0, self.channel["complete_at"] - now):.1f}秒' if self.channel is not None else f'窗口余{max(0, world["deadline"] - now):.1f}秒'
                zones.append(dict(kind='palm', position=list(position), radius=self.rules['palm_world']['gold_radius'],
                    label='对掌金圈', detail=detail, available=bool(enabled), active=now < world['deadline']))
            geometry = dict(kind='lianhua', name='唐玄灵', center=list(self.ground['center'][0]), player=list(p),
                boss=dict(position=list(unit_position(self.boss, now)[0]), hp=list(self.boss['hp'])), zones=zones,
                units=[dict(kind=n['kind'], label={'post': '木桩', 'small': '小怪', 'large': '大怪', 'vajra': '中央金刚杵', 'monk': '对掌法相'}[n['kind']],
                    position=list(unit_position(n, now)[0]), radius=self.rules['wooden_posts']['radius'] + 40 if n['kind'] == 'post' else 80,
                    hp=list(n['hp'])) for n in self.nodes.values() if n['kind'] in ('post', 'small', 'large', 'vajra', 'monk') and n['hp'][0] > 0],
                warnings=[dict(position=list(j['origin']), radius=j['radius'], remaining=max(0, j['due'] - now),
                    label='落杵' if j['kind'] == 'fall' else '千机扫') for j in self.jobs.values() if j['kind'] in ('fall', 'sweep')],
                guidance=('进入金圈后使用对掌或点击开始对掌，并保持3秒；大怪命中会打断。' if world is not None else
                    '避开落杵和千机扫范围，转火清理木桩与小怪。' if self.challenge else '避开落杵范围，转火清理木桩与小怪。') + '灰圈为木桩碰撞范围。')
        return dict(token=self.token, round=self.round, title='唐玄灵 · 金刚杵与对掌', text=text, operations=operations, geometry=geometry)

    def interact(self, operation, token, round_id, command_id, *, native=False):
        view = self.state()
        if view is None or token != self.token or round_id != self.round or type(command_id) is not str or not 1 <= len(command_id) <= 160 or command_id in self.commands:
            raise ValueError('唐玄灵对掌指令已过期')
        selected = next((v for v in view['operations'] if v['id'] == operation), None)
        if selected is None or not selected['enabled']:
            raise ValueError('须当前轮窗口内落地进入金圈才能对掌')
        p = tuple(self.r._sample()[0])
        self._event('palm-start:' + command_id)
        self.channel = dict(generation=self.world['generation'], position=p,
                            complete_at=self.r.clock() + self.rules['palm_world']['channel_seconds'], completed=False)
        self.commands = (self.commands + [command_id])[-256:]
        return self.r._notice('正在对掌，保持位置3秒并避免大怪命中。') + ([] if native else self.native.sync())

    def poll(self):
        packets = self._poll()
        return packets + self.native.sync()

    def _poll(self):
        if not self.active():
            return self.cleanup()
        sample = self.r._sample()
        if sample is None:
            return self.poll_deadline()
        point, now = sample[0], self.r.clock()
        packets = []
        self.store_committed()
        if self.pending is not None:
            packets += self._ground_poll()
            if packets:return packets
        if not self.ground:
            z, layer = self.boss['physical'][2:]
            paths = dict(center=[(*self.rules['geometry']['center'], z, layer)])
            for row in resources()['original_bindings']['geometry']['original_layout'][self.mid]['points']:
                a = row['attributes']
                paths[a['InstanceID']] = [(int(a['PosX']), int(a['PosY']), z, layer)]
            self._request('layout', paths)
            return packets
        packets += self._change_phases()
        for job in tuple(self.jobs.values()):
            if job['kind'] in ('basic', 'small', 'large'):
                actor = job['source']
                source = self.boss if actor == self.boss['actor'] else self.nodes.get(actor)
                locked = source is not None and now < npc_shangshan_cast_until(source)
                if locked or self._controlled(actor):
                    self._event('control-cancel:' + str(job['id']))
                    self._resolved(job['id'])
                    packets.extend(self.cast_visuals.end(job['id'], 0x200))
                    if locked:
                        if source['step'] is not None:
                            packets.append(self._stop_unit(source, now))
                        return packets
                    continue
            if now < job['due']:
                continue
            if self.contacts(job['kind'], point, job['id']):
                return packets + self._hit(job, point)
            self._event('miss:' + str(job['id']))
            self._resolved(job['id'])
            packets.extend(self.cast_visuals.end(job['id'], 0x400))
            if job['kind']=='fullscreen':packets.extend(self.cast_visuals.end('palm',0x400))
        packets += self._poll_channel(point)
        if packets:return packets
        retired = [a for a, n in self.nodes.items() if n['hp'][0] <= 0 or n['kind'] == 'fall' and now >= n['expires']]
        if retired:
            draft = copy.deepcopy(self.r.store.state)
            packets += self._retire(draft, retired)
            self._event('retire', draft)
            self._install(retired=retired)
            packets.extend(self.cast_visuals.clear(retired))
        if self.challenge and self.phase >= 1:
            if not self.vajra_started:
                self._request('vajra', dict(vajra=[self.ground['36'][0]]), descriptors=dict(vajra=(20185501, 'vajra')))
            elif now >= self.next_pull:
                packets += self._start_pull()
            packets += self._poll_pull(point)
        if self.pending is None:
            if self.palm_started and now >= self.next_palm and self.world is None:
                self._palm_request()
            elif self.adds_started and now >= self.next_adds:
                self._adds_request()
            elif now >= self.next_fall:
                self._fall_request(point)
        packets += self._poll_units(point)
        if now >= self.next_basic and self._near(point, self.boss['physical'], 400) and not any(j['kind'] == 'basic' for j in self.jobs.values()):
            packets += self._open_attack(self.boss, 'basic')
        return packets

    def cleanup(self, *, send_leave=True):
        if self.closed:
            return self.native.clear()
        retired = list(self.nodes)
        packets = []
        if retired and self.r.context is not None and self.scope() == self.bound_scope:
            draft = copy.deepcopy(self.r.store.state)
            packets += self._retire(draft, retired)
            if any(str(actor) in self.r.context['hp'] or actor in self.r.context['dead'] for actor in retired):
                self._event('cleanup', draft)
        self._install(retired=retired)
        if not send_leave:packets = []
        packets.extend(self.cast_visuals.clear())
        packets.extend(self.native.clear())
        self.closed = True
        self._cancel_ground()
        self.jobs.clear()
        self.world = self.channel = self.pull = None
        self.last_motion = None
        return packets
