"""沈孤鸿：四波影卫、八影九格、破势、实地飞龙沧浪及四药解毒。"""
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
from native_zhenwu_visual_resources import npc_shangshan_cast_until, npc_shangshan_move_until


@lru_cache(maxsize=1)
def resources():
    data = json.loads((Path(__file__).resolve().parent / 'static/dungeons/reference_mechanics/shenguhong.json').read_bytes())
    if data['schema'] != 'offline-document-shenguhong-v1':
        raise ValueError('沈孤鸿机制数据版本不符')
    return data


@dataclass(frozen=True)
class ShenguhongHit(HazardHit):
    kind: str = 'basic'
    job_id: int = 0
    unblockable_basic_chain: bool = False

    @property
    def receipt(self):
        return f'shenguhong:{self.controller.token}:hit:{self.serial}:{self.job_id}:{self.kind}'

    def validate(self):
        m = self.controller
        job = m.jobs.get(self.job_id)
        if m.r.document_mechanics is not m or not m.active() or self.serial != m.serial or job is None:
            raise ValueError('沈孤鸿来袭时点已变化')
        if job['kind'] != self.kind or job['source'] != self.source_actor or job['skill_id'] != self.skill_id or self.ordinary_skill != (self.skill_id if self.kind in ('basic', 'chain') else 0) or not self.actors or self.actors != m.contacts(self.kind, self.position, self.job_id):
            raise ValueError('沈孤鸿来袭来源或接触已变化')
        if self.source is None or self.source['hp'][0] <= 0:
            raise ValueError('沈孤鸿来袭单位已死亡')
        if self.unblockable_basic_chain != (self.kind == 'chain' and self.source is m.boss and self.skill_id in m.rules['five_hit']['skills']):
            raise ValueError('破势五连凭据与实际来袭不符')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        self.validate()
        m = self.controller
        r = m.r
        if self.ordinary_skill:
            from native_dungeon_damage import quote_npc_attack, POLICY
            if self.unblockable_basic_chain:
                from native_career_damage_modifiers import bind_incoming
                incoming_modifiers = bind_incoming(dict(block_chance_override=0),
                    attacker=self.source_actor, defender=defender.actor_id, skill=self.skill_id,
                    scope=m.scope(), flow=(r.flow+1)&65535, generation=id(self.source))
                incoming = True
            data = r._npc_data()
            node = copy.deepcopy(data['nodes'][str(self.skill_id)])
            node['selection'].update(distanceMin=0, distanceMax=100000, range=100000)
            if self.source is m.boss:
                node['fields']['m_fLifeDamageFactor'] *= m.damage_factor()
            plan = quote_npc_attack(self.skill_id, r._npc(self.source), defender, policy=POLICY,
                rng=r.rng, catalog_data=dict(data, nodes={**data['nodes'], str(self.skill_id): node}),
                aggregate_combo=False, incoming=incoming, incoming_modifiers=incoming_modifiers)
            plan.update(environmental=False, document_receipt=self.receipt, hazard_actors=self.actors)
            return plan
        plan = HazardHit.quote(self, defender, incoming=incoming, incoming_modifiers=None)
        plan['notes'] = ['沈孤鸿附件机制的明确离线环境值；职业防御及真实Store统一结算。']
        return plan

    def prepare_shared(self, draft):
        m = self.controller
        if draft.travel['instance']['hp'][str(m.boss['actor'])][0] <= 0:
            return []
        job = m.jobs[self.job_id]
        return m._retire(draft, job['markers']) if self.kind in ('grid', 'palm') else []

    def committed(self, plan):
        m = self.controller
        if self.receipt not in m.r.context['casts']:
            raise ValueError('沈孤鸿来袭尚未提交')
        m.serial += 1
        m.round += 1
        if m.r.context['hp'][str(m.boss['actor'])][0] > 0:
            m._resolved(self.job_id, hit=any(v['hit'] for v in plan['hits']))


class Shenguhong:
    def __init__(self, runtime):
        self.r = runtime
        self.boss = runtime.boss
        self.boss['visible'] = True
        self.mid = str(runtime.context['map_id'])
        self.challenge = self.mid in ('11605', '11607')
        self.spec = resources()['encounters'][self.mid]
        self.rules = resources()['rules']
        self.token = uuid.uuid4().hex
        self.closed = False
        self.failed = False
        self.started = None
        self.phase = self.phase_target = 0
        self.round = 0
        self.serial = 1
        self.nodes = {}
        self.ground = {}
        self.pending = None
        self.query_serial = 0
        self.retry = 0
        self.generation = 0
        self.jobs = {}
        self.cast_visuals = CastVisuals()
        self.job_serial = 0
        self.history = []
        self.guard_waves = []
        self.guards_cleared = False
        self.clear_target = False
        self.p2 = False
        self.p2_target = False
        self.flying_started = self.flying_target = False
        self.poison_started = self.poison_target = False
        self.stacks = 0
        self.next_guard = self.next_grid = self.next_basic = math.inf
        self.next_chain = self.next_palm = self.next_rising = math.inf
        self.rising_until = 0
        self.next_flying = self.next_wave = self.next_poison = math.inf
        self.flying = None
        self.next_poison_tick = 0
        self.carry = None
        from native_dungeon_yuye_input import NativeYuye
        self.native = NativeYuye(self, 'medicine')
        self.commands = []
        self.post_packets = []

    def active(self):
        return not self.closed and not self.failed and self.r.active() and self.r.boss is self.boss and self.boss['hp'][0] > 0 and self.r.store.state.powers[0][0] > 0

    def scope(self):
        return self.r.mall.actor, self.r.context['map_id'], self.r.scene, self.r.instance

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
        if draft is None:
            draft = copy.deepcopy(self.r.store.state)
        receipt = f'shenguhong:{self.token}:event:{self.round}:{tag}'
        if receipt in self.r.context['casts']:
            raise ValueError('沈孤鸿事件重复提交')
        draft.travel['instance']['casts'] = (draft.travel['instance']['casts'] + [receipt])[-256:]
        self.r._commit(draft)
        self.round += 1

    def store_committed(self):
        if self.closed:
            return
        ctx = self.r.context
        hp, maximum = ctx['hp'][str(self.boss['actor'])]
        if hp <= 0:
            return
        self.clear_target = len(self.guard_waves) == 4 and all(ctx['hp'][str(a)][0] <= 0 for wave in self.guard_waves for a in wave)
        percent = hp * 100 / maximum
        self.p2_target = self.clear_target and (40 < percent <= 70 if self.challenge else percent > 50)
        self.flying_target = self.clear_target and percent <= self.rules['phases']['flying_and_wave_percent']
        self.poison_target = self.challenge and self.clear_target and percent <= self.rules['phases']['poison_percent']
        if self.clear_target:
            self.phase_target = (2 if percent <= 40 else 1 if percent <= 70 else 0) if self.challenge else (2 if percent <= 50 else 1)

    def prepare_death(self, draft, node):
        if node is self.boss:
            ctx = draft.travel['instance']
            for actor in self.nodes:
                ctx['hp'].pop(str(actor), None)
            ctx['dead'] = [a for a in ctx['dead'] if a not in self.nodes]

    def project(self, c):
        if not self.active() or c.actor_id not in self.nodes or 'shenguhong-document' in c.adapter_notes:
            return c
        n = self.nodes[c.actor_id]
        return replace(c, position=unit_position(n, self.r.clock())[0], visible=n['visible'], enemy=n['enemy'],
            hp_floor=c.hp if n['service'] else 0, adapter_notes=(*c.adapter_notes, 'shenguhong-document'))

    def _controlled(self, actor):
        entry = getattr(self.r.c.active[0], 'entry_skills', None)
        return bool(entry and entry.controlled(actor)) or actor == self.r.mall.actor and self.r.clock() < self.r.document_control.stagger_until

    def _near(self, a, b, radius, height=300):
        return a[3] == b[3] and abs(a[2] - b[2]) <= height and math.dist(a[:2], b[:2]) <= radius

    def _node(self, template, kind, physical, wire, slot, name, **extra):
        a = self.spec['npcs'][str(template)]['attributes']
        service = kind != 'guard'
        hp = 1 if service else int(a['nMAX_HP'])
        dingli = 0 if service else int(a['nMAX_DINGLI'])
        actor = (2 << 48) | int.from_bytes(hashlib.sha256(f'{self.token}:{self.generation}:{slot}'.encode()).digest()[:6], 'big')
        row = dict(boss_id=4, template_id=template, name=name, level=int(a['nLevel']), max_hp=hp, skills=[],
            original_definition=dict(attributes=a), position=dict(x=wire[0], y=wire[1], z=wire[2], layer=wire[3]))
        return dict(actor=actor, row=row, hp=(hp, hp), dingli=(dingli, dingli), kind=kind,
            physical=physical, wire=wire, spawn_physical=physical, spawn_wire=wire, step=None,
            visible=True, enemy=not service, service=service, aggro=False, phase=0,
            next_attack=math.inf, skill_ready={}, skill_index=0, last_move=0, target_is_boss=False,
            owned_facing_radians=0., owned_facing_verified=True, owned_facing_origin='沈孤鸿核验地形',
            born=self.r.clock(), next_basic=math.inf, **extra)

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
            self.nodes.pop(actor)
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
                points.append(dict(key=f'sgh:{self.token}:{self.query_serial}:{key}:{i}', x=round(point[0]), y=round(point[1]), layer=point[3]))
                layout.append((key, i))
        ticket = self.r.terrain.request(self.r.scene, self.r.mall.actor, self.r.context['map_id'], points, self.boss['wire'][2])
        if ticket:
            self.pending = dict(kind=kind, paths=paths, points=points, layout=layout, ticket=ticket, answer=None,
                deadline=self.r.clock() + self.rules['geometry']['ground_timeout'], extra=extra)
            self.query_serial += 1
        else:
            self.retry = self.r.clock() + 1

    def _cancel_ground(self):
        if self.pending is not None:
            self.r.terrain.cancel_height(self.pending['ticket'])
            self.pending = None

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

    def _phase_ground_obsolete(self, kind):
        return (self.clear_target and kind in ('grid', 'guards', 'guard_move')
                or not self.p2_target and kind == 'palm')

    def _ground_ready(self, q, paths, wires):
        kind = q['kind']
        now = self.r.clock()
        made = []
        if kind == 'guard_move':
            n = self.nodes.get(q['extra']['actor'])
            if n is None or n['hp'][0] <= 0 or self._controlled(n['actor']) or self.r.clock() < npc_shangshan_move_until(n):
                self._cancel_ground()
                return []
        if self._phase_ground_obsolete(kind) or kind == 'trail' and (self.flying is None or now > self.flying['until']):
            self._cancel_ground()
            return []
        if kind == 'guards':
            template = self.rules['guards']['challenge_template' if self.challenge else 'normal_template']
            for key, path in paths.items():
                made.append(self._node(template, 'guard', path[0], wires[key][0], key, '影卫', wave=len(self.guard_waves), next_move=now))
        elif kind == 'grid':
            for key, path in paths.items():
                if int(key) != q['extra']['empty']:
                    made.append(self._node(self.rules['grid']['proxy_template'], 'grid', path[0], wires[key][0], key, '剑雨危险格'+key))
        elif kind == 'palm':
            for key, path in paths.items():
                made.append(self._node(self.rules['palm']['proxy_template'], 'palm', path[0], wires[key][0], key, '金掌·进入' if key == 'gold' else '黑掌·远离'))
        elif kind == 'trail':
            made = [self._node(20184812, 'trail', paths['trail'][0], wires['trail'][0], 'trail', '飞龙剑气', expires=now+self.rules['flying']['trail_delay']+self.rules['flying']['trail_lifetime'])]
        elif kind == 'wave':
            for key, path in paths.items():
                made.append(self._node(20184812, 'wave', path[0], wires[key][0], key, '沧浪剑·浪头', wave_path=path, wave_wires=wires[key]))
        elif kind == 'poison':
            placements = {int(v['attributes']['InstanceID']): v['attributes'] for v in resources()['original_bindings']['geometry']['poison']}
            for key, path in paths.items():
                index = int(placements[int(key)]['NPCID']) - 20185109
                medicine = self.rules['medicines']['mapping'][index]
                made.append(self._node(20184812, 'poison', path[0], wires[key][0], key, medicine['poison']+'·毒雾',
                    instance=int(key), poison_type=index, active_at=now+self.rules['poison']['warning_seconds'],
                    poison_stage=0, stage_at=now+self.rules['poison']['warning_seconds'],
                    cure_ready=now+self.rules['poison']['warning_seconds']))
        elif kind == 'medicines':
            for key, path in paths.items():
                index = int(key) - 150
                medicine = self.rules['medicines']['mapping'][index]
                made.append(self._node(medicine['medicine_template'], 'medicine', path[0], wires[key][0], key, medicine['medicine'], medicine_type=index, ready=now))
        draft = copy.deepcopy(self.r.store.state)
        for n in made:
            draft.travel['instance']['hp'][str(n['actor'])] = list(n['hp'])
        spawn_packets = [self._spawn_packet(n) for n in made]
        self._event(kind+'-ground', draft)
        self._install(made)
        packets = spawn_packets
        if kind == 'layout':
            self.ground = {key: (path[0], wires[key][0]) for key, path in paths.items()}
            self.started = now
            self.next_guard = now + self.rules['guards']['first']
            self.next_grid = now + self.rules['grid']['first']
            packets += self.r._notice('暗卫共四波，须真实击杀全场影卫；剑雨预警显示八危险格，走入唯一空格落地。')
        elif kind == 'guards':
            self.guard_waves.append([n['actor'] for n in made])
            self.next_guard = now + self.rules['guards']['interval'] if len(self.guard_waves) < 4 else math.inf
            for n in made:
                n['next_basic'] = now + self.rules['guards']['basic_first']
            packets += self.r._notice(f'暗卫第{len(self.guard_waves)}/4波，共{len(made)}名；第三波请聚到场心。')
        elif kind == 'guard_move':
            n = self.nodes[q['extra']['actor']]
            path = paths['move']
            lengths = [math.dist(a[:3], b[:3]) for a, b in zip(path, path[1:])]
            total = sum(lengths)
            if total:
                speed = self.rules['guards']['move_speed']
                n['physical'], n['wire'] = path[0], wires['move'][0]
                n['step'] = dict(path=path, wires=wires['move'], lengths=lengths, begin=now, end_at=now+total/speed, speed=speed)
                angle = math.atan2(path[-1][1]-path[0][1], path[-1][0]-path[0][0])
                packets += [build_npc_walk_speed(n['actor'], speed), _npc_ground_path(n['actor'], wires['move'], angle, speed=speed)]
            n['next_move'] = now + .75
        elif kind == 'grid':
            self._job('grid', self.rules['grid']['warning_seconds'], skill_id=self.rules['grid']['carrier'],
                markers=[n['actor'] for n in made], empty=q['extra']['empty'], cells={key:path[0] for key,path in paths.items()})
            self.next_grid = now + self.rules['grid']['interval']
            packets += self.r._notice(f'九宫剑雨：第{q["extra"]["empty"]-7}格为空，6秒后其余八格同次落剑；空格须落地。')
        elif kind == 'palm':
            self._job('palm', self.rules['palm']['warning_seconds'], skill_id=self.rules['palm']['carrier'],
                markers=[n['actor'] for n in made], gold=paths['gold'][0], black=paths['black'][0])
            self.next_palm = now + self.rules['palm']['interval']
            packets += self.r._notice('真如掌：4秒内进入金掌600范围，并避开黑掌；按实际站位判定。')
        elif kind == 'trail':
            n = made[0]
            self._job('trail', self.rules['flying']['trail_delay'], skill_id=self.rules['flying']['carrier'],
                origin=n['physical'], marker=n['actor'], expires=n['expires'])
            self.flying['next'] = now + self.rules['flying']['trail_interval']
        elif kind == 'wave':
            self._job('wave', self.rules['cross_wave']['warning_seconds'], skill_id=self.rules['cross_wave']['missing_damage_carrier'],
                markers=[n['actor'] for n in made], moving=False, hit_waves=set(), contact=None)
            self.next_wave = now + self.rules['cross_wave']['interval']
            packets += self.r._notice('沧浪剑：4秒后四方浪头向对面翻涌，交汇处致命；实际三段跳和穿云越过浪头。')
        elif kind == 'poison':
            self.next_poison = now + self.rules['poison']['interval']
            packets += self.r._notice('毒雾落点已标记，6秒后起效并逐阶扩张；采集对应解药后，15秒内靠近毒雾可每秒消退一阶。')
        self.pending = None
        return packets

    def _job(self, kind, warning, **values):
        self.job_serial += 1
        now = self.r.clock()
        job = dict(id=self.job_serial, kind=kind, opened=now, due=now+warning, source=self.boss['actor'])
        job.update(values)
        self.jobs[job['id']] = job
        return job

    def _change_phases(self):
        packets = []
        now = self.r.clock()
        changed = self.clear_target != self.guards_cleared or self.p2_target != self.p2 or self.phase_target != self.phase
        flying = self.flying_target and not self.flying_started
        poison = self.poison_target and not self.poison_started
        if changed or flying or poison:
            cancelled = [j for j in self.jobs.values() if self.clear_target and j['kind'] == 'grid' or not self.p2_target and j['kind'] in ('chain', 'rising', 'palm')] if changed else []
            removed = [actor for j in cancelled for actor in j.get('markers', ())]
            draft = copy.deepcopy(self.r.store.state)
            packets += self._retire(draft, removed)
            self._event('phase', draft)
            now = self.r.clock()
            if self.pending is not None and self._phase_ground_obsolete(self.pending['kind']):
                self._cancel_ground()
            self._install(retired=removed)
            for j in cancelled:
                self.jobs.pop(j['id'])
                packets.extend(self.cast_visuals.end('chain' if j['kind']=='chain' else j['id'], 0x200))
            if self.clear_target and not self.guards_cleared:
                self.next_basic = now + self.rules['basic']['first']
                self.next_grid = math.inf
                packets += self.r._notice('四波影卫已经全部真实击杀。'+('挑战升腾/破势待本体70%。' if self.challenge and not self.p2_target and not self.poison_target else '按真实气血进入下一阶段。'))
            if self.p2_target and not self.p2:
                self.rising_until = now + self.rules['rising']['duration']
                self.next_rising = now + self.rules['rising']['tick_seconds']
                self.next_chain = now + self.rules['five_hit']['first']
                self.next_palm = now + self.rules['palm']['first']
                packets += self.r._notice('升腾90秒持续掉血；破势五连格挡无效，首段命中后可真实解控侧离。职业治疗仍有效。')
            if not self.p2_target:
                self.next_rising = self.next_chain = self.next_palm = math.inf
                self.rising_until = 0
            self.guards_cleared = self.clear_target
            self.p2 = self.p2_target
            self.phase = self.phase_target
        if flying:
            self.flying_started = True
            self.next_flying = now + self.rules['flying']['first']
            self.next_wave = now + self.rules['cross_wave']['first']
        if poison:
            self.poison_started = True
            self.next_poison = now + self.rules['poison']['first']
        return packets

    def damage_factor(self):
        return 1 + self.stacks * self.rules['five_hit']['stack_multiplier']

    def _open_basic(self, source, point):
        c = self.rules['basic'] if source is self.boss else self.rules['guards']
        origin = unit_position(source, self.r.clock())[0]
        angle = math.atan2(point[1]-origin[1], point[0]-origin[0])
        self._event('basic-open:'+str(source['actor']))
        skill = c['skill'] if source is self.boss else c['basic_carrier']
        warning = c['warning'] if source is self.boss else c['basic_warning']
        radius = c['range'] if source is self.boss else c['basic_range']
        job = self._job('basic', warning, source=source['actor'], skill_id=skill, origin=origin, direction=angle, radius=radius, angle=c['angle'] if source is self.boss else 120)
        if source is self.boss:
            self.next_basic = self.r.clock() + c['interval']
        else:
            source['next_basic'] = self.r.clock() + c['basic_interval']
        source.update(owned_facing_radians=angle, owned_facing_verified=True)
        return [self.cast_visuals.begin(self.r, job['id'], skill, source['actor'], routine=0x100, direction=angle)]

    def _open_chain(self, point):
        c = self.rules['five_hit']
        origin = self.boss['physical']
        angle = math.atan2(point[1]-origin[1], point[0]-origin[0])
        self._event('five-hit-open')
        self._job('chain', c['opening_warning'], skill_id=c['skills'][0], index=0, origin=origin, direction=angle)
        self.next_chain = self.r.clock() + c['interval']
        self.boss.update(owned_facing_radians=angle, owned_facing_verified=True)
        return [self.cast_visuals.begin(self.r, 'chain', c['root'], self.boss['actor'], routine=0x100, direction=angle), *self.r._notice('破势五连：1.2秒后首段，后续间隔0.65秒；首段束缚可解控，侧离锁定方向。')]

    def _cell(self, point, cells):
        center = self.ground['center'][0]
        half = self.rules['geometry']['arena_half_width']
        if point[3] != center[3] or abs(point[0]-center[0]) > half or abs(point[1]-center[1]) > half:
            return None
        spacing = self.rules['grid']['spacing']
        ix = min(2, math.floor((point[0]-center[0]+half)/spacing)) - 1
        iy = min(2, math.floor((point[1]-center[1]+half)/spacing)) - 1
        return next((int(key) for key, q in cells.items() if round((q[0]-center[0])/spacing) == ix and round((q[1]-center[1])/spacing) == iy), None)

    def poison_stage(self, node, at=None):
        now = self.r.clock() if at is None else at
        c = self.rules['poison']
        return min(c['maximum_stage'], node['poison_stage'] + max(0, math.floor((now-node['stage_at'])/c['growth_interval'])))

    def poison_radius(self, node):
        c = self.rules['poison']
        return c['initial_radius'] + self.poison_stage(node) * c['growth_step']

    def cure_radius(self, node):
        c = self.rules['poison']
        return c['cure_initial_radius'] + self.poison_stage(node) * c['cure_radius_step']

    def contacts(self, kind, point, job_id):
        job = self.jobs.get(job_id)
        if job is None or job['kind'] != kind or self.r.clock() < job['due']:
            return ()
        source = self.boss if job['source'] == self.boss['actor'] else self.nodes.get(job['source'])
        if source is None or source['hp'][0] <= 0:
            return ()
        if kind == 'wave':
            inside = bool(job['contact'])
        elif kind == 'grid':
            cell = self._cell(point, job['cells'])
            if cell is None:
                return ()
            ground = job['cells'][str(cell)]
            from native_air_fact import project
            sample = self.r.entry_sample(self.r.scene, self.r.mall.actor, self.r.context['map_id'])
            airborne = sample is not None and project(dict(scope=self.scope()), sample).get('original_native_is_air') is True
            inside = abs(point[2]-ground[2]) <= self.rules['grid']['height'] and (cell != job['empty'] or airborne or abs(point[2]-ground[2]) > self.rules['geometry']['ground_max_step'])
        elif kind == 'palm':
            c = self.rules['palm']
            center = self.ground['center'][0]
            inside = self._near(point, center, self.rules['geometry']['arena_half_width']*math.sqrt(2), self.rules['geometry']['height']) and (not self._near(point, job['gold'], c['radius']) or self._near(point, job['black'], c['radius']))
        elif kind == 'trail':
            inside = self.r.clock() <= job['expires'] and self._near(point, job['origin'], self.rules['flying']['trail_radius'])
        elif kind == 'poison':
            inside = any(n['kind'] == 'poison' and self.r.clock() >= n['active_at'] and self._near(point, n['physical'], self.poison_radius(n)) for n in self.nodes.values())
        elif kind == 'rising':
            inside = self.p2 and point[3] == self.ground['center'][0][3]
        else:
            if self._controlled(source['actor']):
                return ()
            if kind == 'chain':
                geometry = next(v['geometry'] for v in resources()['captured_skills'] if v['id'] == job['skill_id'])
                offset = geometry['distanceOffset']
                origin = (job['origin'][0]+math.cos(job['direction'])*offset, job['origin'][1]+math.sin(job['direction'])*offset, *job['origin'][2:])
                radius, angle, height = geometry['range'], geometry['angle'], geometry['height']
            else:
                origin = job['origin']
                radius, angle, height = job['radius'], job['angle'], self.rules['geometry']['height']
            dx, dy = point[0]-origin[0], point[1]-origin[1]
            length = math.hypot(dx, dy)
            inside = self._near(point, origin, radius, height) and (not length or (dx*math.cos(job['direction'])+dy*math.sin(job['direction']))/length >= math.cos(math.radians(angle/2)))
        return (source['actor'],) if inside else ()

    def _hit(self, job, point):
        kind = job['kind']
        percent = 0
        if kind == 'grid': percent = self.rules['grid']['damage_percent']
        elif kind == 'palm': percent = self.rules['palm']['damage_percent']
        elif kind == 'rising': percent = self.rules['rising']['tick_damage_percent']
        elif kind == 'trail': percent = self.rules['flying']['damage_percent']
        elif kind == 'poison': percent = self.rules['poison']['damage_percent']
        elif kind == 'wave': percent = self.rules['cross_wave']['center_damage_percent' if len(job['contact']['overlap']) > 1 else 'damage_percent']
        damage = math.ceil(self.r.store.state.powers[0][1] * percent / 100 * self.damage_factor())
        hit = ShenguhongHit(self, self.serial, self.contacts(kind, point, job['id']), tuple(point), damage,
            skill_id=job['skill_id'], source_actor=job['source'], ordinary_skill=job['skill_id'] if kind in ('basic', 'chain') else 0,
            kind=kind, job_id=job['id'], unblockable_basic_chain=kind == 'chain')
        packets = self.r._attack(point, environment=hit)
        packets += self.post_packets
        self.post_packets = []
        if not self.active():packets.extend(self.cast_visuals.clear())
        return packets

    def _resolved(self, job_id, *, hit=False, interrupted=False):
        job = self.jobs[job_id]
        kind = job['kind']
        now = self.r.clock()
        self.history.append(dict(kind=kind, at=now, hit=hit, source=job['source'], index=job.get('index')))
        if kind == 'wave':
            job['hit_waves'].update(job['contact']['new'])
            job['contact'] = None
            return
        self.jobs.pop(job_id)
        if kind in ('grid', 'palm'):
            self._install(retired=job['markers'])
        if kind == 'chain':
            if hit and self.r.store.state.powers[0][0] > 0:
                self.stacks = min(self.rules['five_hit']['stack_maximum'], self.stacks+1)
            if not interrupted and self.p2_target and job['index'] < 4 and self.r.store.state.powers[0][0] > 0:
                index = job['index'] + 1
                self._job('chain', self.rules['five_hit']['segment_gap'], skill_id=self.rules['five_hit']['skills'][index], index=index, origin=self.boss['physical'], direction=job['direction'])
        elif kind == 'rising':
            self.next_rising = now + self.rules['rising']['tick_seconds']
        elif kind == 'poison':
            self.next_poison_tick = now + self.rules['poison']['tick_seconds']
        if kind == 'basic' or kind == 'chain' and not any(j['kind']=='chain' for j in self.jobs.values()):
            self.post_packets.extend(self.cast_visuals.end('chain' if kind=='chain' else job_id, 0x200 if interrupted else 0x400))
        if self.r.store.state.powers[0][0] <= 0:
            self.stacks = 0

    def control_proposal(self, environment, plan, incoming, position):
        from native_dungeon_control import HitControl
        job = self.jobs[environment.job_id]
        if environment.kind != 'chain' or job['index'] != 0 or not any(v['hit'] for v in plan['hits']) or plan['killed']:
            return None
        entry = getattr(self.r.c.active[0], 'entry_skills', None)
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
            if any(v['target'] == self.r.mall.actor and tuple(v['scope']) == self.scope() and active(entry, v, self.r.clock()) and (v.get('sequence_owner') or self.r.clock() < v['until']) and v.get('modifiers', {}).get('immune_control') for v in (state or {}).get('status', {}).get('career_effect_leases', {}).values()):
                return None
        key = self.r.instance, id(self.boss), environment.skill_id, self.r.flow
        return HitControl(self.r.document_control, key, 0, self.rules['five_hit']['first_bind_seconds'], label='破势首段束缚')

    def _rect_interval(self, a, b, along, across, height):
        low, high = 0., 1.
        for start, end, radius in zip(a, b, (along, across, height)):
            delta = end-start
            if delta:
                left, right = sorted(((-radius-start)/delta, (radius-start)/delta))
                low, high = max(low, left), min(high, right)
            elif abs(start) > radius:
                return None
        return (low, high) if low <= high else None

    def _wave_contact(self, job, point):
        start, end = job['checked_at'], self.r.clock()
        previous = job['previous_player']
        if previous[3] != point[3]:
            return None
        span = max(1e-9, end-start)
        intervals = []
        c = self.rules['cross_wave']
        for actor in job['markers']:
            node = self.nodes[actor]
            step = node['step']
            if point[3] != step['path'][0][3]:
                continue
            begin, finish = max(start, step['begin']), min(end, step['end_at'])
            if finish < begin:
                continue
            times = [begin, finish]
            at = step['begin']
            for length in step['lengths']:
                at += length/step['speed']
                if begin < at < finish:
                    times.append(at)
            times = sorted(set(times))
            if len(times) == 1:
                times.append(times[0])
            for ta, tb in zip(times, times[1:]):
                wa = unit_position(node, ta)[0]
                wb = unit_position(node, tb)[0]
                pa = tuple(previous[i]+(point[i]-previous[i])*(ta-start)/span for i in range(3))
                pb = tuple(previous[i]+(point[i]-previous[i])*(tb-start)/span for i in range(3))
                direction = node['wave_direction']
                relative = []
                for player, wave in ((pa, wa), (pb, wb)):
                    dx, dy = player[0]-wave[0], player[1]-wave[1]
                    relative.append((dx*math.cos(direction)+dy*math.sin(direction), -dx*math.sin(direction)+dy*math.cos(direction), player[2]-wave[2]))
                interval = self._rect_interval(*relative, c['half_thickness'], c['half_length'], c['height'])
                if interval is not None:
                    intervals.append((ta+(tb-ta)*interval[0], ta+(tb-ta)*interval[1], actor))
        candidates = [v[0] for v in intervals if v[2] not in job['hit_waves']]
        if not candidates:
            return None
        at = min(candidates)
        overlap = sorted({actor for lo, hi, actor in intervals if lo-1e-8 <= at <= hi+1e-8})
        new = sorted(set(overlap)-job['hit_waves'])
        return dict(at=at, overlap=overlap, new=new)

    def _wave_poll(self, job, point):
        now = self.r.clock()
        if not job['moving']:
            if now < job['due']:
                return []
            self._event('wave-motion:'+str(job['id']))
            packets = []
            for actor in job['markers']:
                node = self.nodes[actor]
                path = node['wave_path']
                lengths = [math.dist(a[:3], b[:3]) for a, b in zip(path, path[1:])]
                speed = self.rules['cross_wave']['speed']
                direction = math.atan2(path[-1][1]-path[0][1], path[-1][0]-path[0][0])
                node['step'] = dict(path=path, wires=node['wave_wires'], lengths=lengths, begin=now, end_at=now+sum(lengths)/speed, speed=speed)
                node['wave_direction'] = direction
                packets += [build_npc_walk_speed(actor, speed), _npc_ground_path(actor, node['wave_wires'], direction, speed=speed)]
            job.update(moving=True, due=now, checked_at=now, previous_player=tuple(point))
            return packets
        if job['contact'] is None:
            contact = self._wave_contact(job, point)
            if contact:
                self._event('wave-contact:'+str(job['id']))
                job['contact'] = contact
        if job['contact']:
            return self._hit(job, point)
        if now >= max(self.nodes[a]['step']['end_at'] for a in job['markers']):
            draft = copy.deepcopy(self.r.store.state)
            packets = self._retire(draft, job['markers'])
            self._event('wave-finished', draft)
            self._install(retired=job['markers'])
            self.jobs.pop(job['id'])
            return packets
        job['checked_at'] = now
        job['previous_player'] = tuple(point)
        return []

    def _schedule_ground(self, point):
        if self.pending is not None:
            return
        now = self.r.clock()
        if now >= self.next_guard:
            wave = len(self.guard_waves)
            count = self.rules['guards']['wave_counts'][wave]
            center = self.ground['center'][0]
            radius = self.rules['guards']['spawn_radius']
            paths = {}
            for i in range(count):
                angle = math.tau*i/count + wave*math.pi/4
                paths[str(i)] = [(center[0]+radius*math.cos(angle), center[1]+radius*math.sin(angle), *center[2:])]
            self._request('guards', paths)
        elif now >= self.next_grid and not any(j['kind'] == 'grid' for j in self.jobs.values()):
            self._request('grid', {str(i): [self.ground[str(i)][0]] for i in self.rules['grid']['instances']}, empty=self.r.rng.choice(self.rules['grid']['instances']))
        elif self.poison_started and not any(n['kind'] == 'medicine' for n in self.nodes.values()):
            self._request('medicines', {str(i): [self.ground[str(i)][0]] for i in self.rules['medicines']['instances']})
        elif self.p2 and now >= self.next_palm:
            choices = [i for i in self.rules['grid']['instances'] if self._near(point, self.ground[str(i)][0], self.rules['palm']['maximum_gold_travel'], 3000)]
            if choices:
                gold = self.r.rng.choice(choices)
                black = self.r.rng.choice([i for i in self.rules['grid']['instances'] if i != gold])
                self._request('palm', dict(gold=[self.ground[str(gold)][0]], black=[self.ground[str(black)][0]]))
        elif now >= self.next_wave and not any(j['kind'] == 'wave' for j in self.jobs.values()):
            self._request('wave', {str(i): self._path(self.ground[str(i)][0], self.ground[str(i+8)][0]) for i in self.rules['cross_wave']['instances']})
        elif now >= self.next_poison:
            occupied = {n['instance'] for n in self.nodes.values() if n['kind'] == 'poison'}
            choices = [i for i in self.rules['poison']['instances'] if i not in occupied]
            if choices:
                selected = self.r.rng.sample(choices, min(len(choices), self.rules['poison']['initial_count']))
                self._request('poison', {str(i): [self.ground[str(i)][0]] for i in selected})
            else:
                self.next_poison = now + self.rules['poison']['interval']
        elif self.flying is not None and now >= self.flying['next'] and now <= self.flying['until']:
            center = self.ground['center'][0]
            self._request('trail', {'trail': [(point[0], point[1], center[2], point[3])]})
        else:
            guards = [n for n in self.nodes.values() if n['kind'] == 'guard' and n['hp'][0] > 0 and now >= max(n['next_move'],npc_shangshan_move_until(n)) and not self._controlled(n['actor'])]
            guards.sort(key=lambda n: (n['next_move'], n['actor']))
            for n in guards:
                origin = unit_position(n, now)[0]
                length = math.dist(origin[:2], point[:2])
                if origin[3] == point[3] and length > self.rules['guards']['basic_range'] * .7:
                    distance = min(700, length-self.rules['guards']['basic_range']*.65)
                    end = (origin[0]+(point[0]-origin[0])*distance/length, origin[1]+(point[1]-origin[1])*distance/length, *origin[2:])
                    self._request('guard_move', {'move': self._path(origin, end)}, actor=n['actor'])
                    break
                n['next_move'] = now + .75

    def expire_medicine(self):
        if self.carry is None or self.r.clock() < self.carry['until']:
            return []
        self._event('medicine-expired')
        self.carry = None
        return self.r._notice('携药已过期，请重新采集对应解药。')

    def _maintain_phase(self):
        expired = self.expire_medicine()
        if expired:
            return expired
        self.store_committed()
        return self._change_phases() if self.ground else []

    def poll_without_position(self):
        packets = self._maintain_phase()
        now = self.r.clock()
        if self.pending is not None and now > self.pending['deadline']:
            self._cancel_ground()
            self.retry = now + 1
        return packets

    def poll(self):
        packets = self._poll()
        return packets + self.native.sync()

    def _poll(self):
        if not self.active():
            return self.cleanup()
        sample = self.r._sample()
        if sample is None:
            return self.poll_without_position()
        packets = self._maintain_phase()
        if packets:
            return packets
        point = sample[0]
        now = self.r.clock()
        if self.pending is not None:
            packets += self._ground_poll()
            if packets:return packets
        if not self.ground:
            x, y = self.rules['geometry']['center_by_map'][self.mid]
            cx, cy = self.rules['geometry']['original_center']
            z, layer = self.boss['physical'][2:]
            paths = dict(center=[(x, y, z, layer)])
            layout = resources()['original_bindings']['geometry']['original_layout']['11605' if self.challenge else '11604']['points']
            for row in layout:
                a = row['attributes']
                paths[a['InstanceID']] = [(x+int(a['PosX'])-cx, y+int(a['PosY'])-cy, z, layer)]
            self._request('layout', paths)
            return packets
        for n in self.nodes.values():
            if n['kind'] == 'guard' and n['step'] is not None:
                n['physical'], n['wire'] = unit_position(n, now)
                if now >= n['step']['end_at'] or self._controlled(n['actor']) or now < npc_shangshan_move_until(n):
                    n['step'] = None
        if self.carry is not None:
            view = self.state()
            cures = [op['id'] for op in view['operations'] if op['enabled'] and op['id'].startswith('cure:')]
            if cures:
                nodes = [self.nodes[int(op.split(':')[1])] for op in cures]
                return packets + self._cure(nodes, 'aura:'+str(self.round))
        for job in tuple(self.jobs.values()):
            if job['kind'] == 'wave':
                before = self.round
                packets += self._wave_poll(job, point)
                if self.round != before:
                    return packets
                continue
            source = self.boss if job['source'] == self.boss['actor'] else self.nodes[job['source']]
            if job['kind'] in ('basic', 'chain') and now < npc_shangshan_cast_until(source):
                self._event('cast-cancel:' + str(job['id']))
                self._resolved(job['id'], interrupted=True)
                packets.extend(self.post_packets);self.post_packets=[]
                return packets
            if now < job['due'] and source['hp'][0] > 0:
                continue
            if self.contacts(job['kind'], point, job['id']):
                return packets + self._hit(job, point)
            if job['kind'] == 'trail' and now < job['expires']:
                continue
            draft = copy.deepcopy(self.r.store.state)
            if job['kind'] in ('grid', 'palm'):
                packets += self._retire(draft, job['markers'])
            self._event('miss:'+str(job['id']), draft)
            self._resolved(job['id'])
            packets.extend(self.post_packets);self.post_packets=[]
            if packets:return packets
        expired = [n['actor'] for n in self.nodes.values() if n['kind'] == 'trail' and now >= n['expires']]
        if expired:
            draft = copy.deepcopy(self.r.store.state)
            packets += self._retire(draft, expired)
            self._event('trail-expired', draft)
            self._install(retired=expired)
            return packets
        if self.flying is not None and now > self.flying['until']:
            self._event('flying-mark-ended')
            self.flying = None
        if now >= self.next_flying:
            self._event('flying-mark')
            self.flying = dict(until=now+self.rules['flying']['mark_seconds'], next=now)
            self.next_flying = now + self.rules['flying']['interval']
            packets += self.r._notice('飞龙在天：最远玩家标记15秒，沿实际移动路径留剑气；请沿外圈持续移动。')
            self._schedule_ground(point)
            return packets
        if self.p2 and now >= self.rising_until:
            self._event('rising-renew')
            self.rising_until = now + self.rules['rising']['duration']
        if self.p2 and now >= self.next_rising and not any(j['kind'] == 'rising' for j in self.jobs.values()):
            self._event('rising-tick')
            self._job('rising', 0, skill_id=112784)
        if self.p2 and now >= max(self.next_chain,npc_shangshan_cast_until(self.boss)) and not any(j['kind'] == 'chain' for j in self.jobs.values()):
            return packets+self._open_chain(point)
        if self.poison_started and now >= self.next_poison_tick and not any(j['kind'] == 'poison' for j in self.jobs.values()):
            touching = any(n['kind'] == 'poison' and now >= n['active_at'] and self._near(point, n['physical'], self.poison_radius(n)) for n in self.nodes.values())
            if touching:
                self._event('poison-tick')
                self._job('poison', 0, skill_id=112784)
        self._schedule_ground(point)
        for source in [self.boss, *self.nodes.values()]:
            if source['hp'][0] <= 0 or source is not self.boss and source['kind'] != 'guard' or self._controlled(source['actor']) or now < npc_shangshan_cast_until(source):
                continue
            due = self.next_basic if source is self.boss else source['next_basic']
            radius = self.rules['basic']['range'] if source is self.boss else self.rules['guards']['basic_range']
            if now >= due and self._near(point, unit_position(source, now)[0], radius) and not any(j['kind'] == 'basic' and j['source'] == source['actor'] for j in self.jobs.values()):
                return packets+self._open_basic(source, point)
        return packets

    def state(self, *, native=False):
        from native_dungeon_yuye_view import shenguhong as geometry
        if not self.active():
            return None
        now = self.r.clock()
        sample = self.r._sample()
        point = sample[0] if sample else None
        actionable = point is not None and not self._controlled(self.r.mall.actor)
        carry = self.carry if self.carry is not None and now < self.carry['until'] else None
        operations = []
        c = self.rules['medicines']
        for n in self.nodes.values():
            if n['kind'] == 'medicine':
                replacing = carry is not None and carry['type'] != n['medicine_type']
                enabled = actionable and (carry is None or replacing) and now >= max(n['ready'], self.native.ready, self.native.skill_ready.get(112735+n['medicine_type'], 0)) and self._near(point, n['physical'], 200 if native else c['interaction_radius'])
                label = ('换取' if replacing else '采集') + n['row']['name'] + f'（冷却{max(0,n["ready"]-now):.1f}秒）'
                if replacing:
                    label += '；替换原药物光环'
                operations.append(dict(id='collect:'+str(n['actor']), label=label, enabled=bool(enabled)))
            elif n['kind'] == 'poison':
                enabled = point is not None and carry is not None and carry['type'] == n['poison_type'] and now >= max(n['active_at'], n['cure_ready']) and self._near(point, n['physical'], self.cure_radius(n))
                operations.append(dict(id='cure:'+str(n['actor']), label='消退'+n['row']['name']+f'（第{self.poison_stage(n)+1}阶）', enabled=bool(enabled)))
        remaining = sum(n['kind'] == 'guard' and n['hp'][0] > 0 for n in self.nodes.values())
        text = f'P{self.phase+1}；影卫{len(self.guard_waves)}/4波，存活{remaining}名；破势{self.stacks}/10层。'
        if self.p2:
            text += f' 升腾本轮剩余{max(0,self.rising_until-now):.1f}秒。'
        if self.flying:
            text += f' 飞龙标记剩余{max(0,self.flying["until"]-now):.1f}秒。'
        if carry:
            text += f' 携带{c["mapping"][carry["type"]]["medicine"]}，光环剩余{carry["until"]-now:.1f}秒；匹配毒雾每秒退一阶。'
        return dict(token=self.token, round=self.round, title='沈孤鸿 · 九宫剑雨与四药', text=text, operations=operations,geometry=geometry(self))

    def interact(self, operation, token, round_id, command_id, *, native=False):
        view = self.state(native=native)
        if view is None or token != self.token or round_id != self.round or type(command_id) is not str or not 1 <= len(command_id) <= 160 or command_id in self.commands:
            raise ValueError('沈孤鸿采药或解毒指令已过期')
        selected = next((v for v in view['operations'] if v['id'] == operation), None)
        if selected is None or not selected['enabled']:
            radius = 200 if native else self.rules['medicines']['interaction_radius']
            raise ValueError(f'须在{radius}范围内、可行动且药物匹配；同种药不能重复采集，换药需等待该药冷却，解毒需毒雾已起效')
        kind, actor = operation.split(':')
        node = self.nodes[int(actor)]
        if kind == 'cure':
            return self._cure([node], command_id) + self.native.sync()
        c = self.rules['medicines']
        now = self.r.clock()
        replaced = kind == 'collect' and self.carry is not None and now < self.carry['until']
        draft = copy.deepcopy(self.r.store.state)
        self._event('medicine:'+command_id, draft)
        now = self.r.clock()
        self.carry = dict(type=node['medicine_type'], until=now+c['carry_seconds'])
        node['ready'] = now + c['refresh_seconds']
        self.native.ready = now + 1.
        self.native.skill_ready[112735+node['medicine_type']] = now + 3.
        self.commands = (self.commands+[command_id])[-256:]
        return self.r._notice(('已替换药物光环，' if replaced else '已采集，')+'光环持续15秒，靠近对应毒雾每秒消退一阶。')+([] if native else self.native.sync())

    def _cure(self, nodes, command_id):
        stages = [(node, self.poison_stage(node)) for node in nodes]
        retired = [node['actor'] for node, stage in stages if stage == 0]
        draft = copy.deepcopy(self.r.store.state)
        packets = self._retire(draft, retired)
        self._event('medicine:'+command_id, draft)
        now = self.r.clock()
        self._install(retired=retired)
        for node, stage in stages:
            if stage:
                node.update(poison_stage=stage-1, stage_at=now, cure_ready=now+self.rules['poison']['cure_interval'])
            self.history.append(dict(kind='cure' if stage == 0 else 'cure-stage', at=now, source=node['actor'],
                                     poison_type=node['poison_type'], stage_before=stage, stage_after=stage-1,
                                     automatic=command_id.startswith('aura:')))
        self.commands = (self.commands+[command_id])[-256:]
        return packets+self.r._notice(f'{len(nodes)}处匹配毒雾消退一阶，{len(retired)}处已完全消退；药效持续至光环结束。')

    def cleanup(self, *, send_leave=True):
        if self.closed:
            return self.native.clear()
        native_packets = self.native.clear()
        self.closed = True
        self._cancel_ground()
        self.jobs = {}
        self.flying = None
        self.carry = None
        self.stacks = 0
        control = self.r.document_control
        if control.actor == self.boss['actor'] and control.label == '破势首段束缚':
            control.stagger_until = 0
            control.ground = None
        packets=native_packets+self.post_packets+self.cast_visuals.clear();self.post_packets=[]
        if send_leave:packets.extend(build_npc_leave(actor) for actor,node in self.nodes.items() if node['visible'])
        for actor,node in self.nodes.items():
            node['visible']=False;node['step']=None
            if self.r.dungeon_units.get(actor) is node:self.r.dungeon_units.pop(actor)
        return packets
