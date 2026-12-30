"""玉蝴蝶 P1 索吻、P2 光柱与 P3 分身毒阵；未公开参数均为离线补值。"""
from dataclasses import dataclass, replace
from hashlib import sha256
from math import dist, inf, isfinite
from uuid import uuid4
import copy

from native_dungeon_hazard import HazardHit
from native_dungeon_reference import phase
from npc_protocol import NpcSpawn, build_npc_spawn, build_npc_leave
from native_dungeon_packets import build_unit_powers

BOSSES = {10200: 20901101, 10298: 20902269, 10299: 20902101}
RADIUS_CM = 400
HEIGHT_CM = 300
WARNING_SECONDS = 1.5
ACTIVE_SECONDS = 6.0
REPEAT_SECONDS = 10.0
TICK_SECONDS = 1.0
DAMAGE_PERCENT = 7
CLONE_OFFSETS_CM = ((600, 0), (0, 600), (-600, 0), (0, -600))
CLONE_HP_PERCENT = 8
POISON_RADIUS_CM = 500
POISON_GROWTH_CM_PER_SECOND = 100
POISON_MAX_RADIUS_CM = 2400
POISON_HEIGHT_CM = 250
POISON_TICK_SECONDS = 1.5
POISON_DAMAGE_PERCENT = 3
SPREAD_RADIUS = 300
KISS_CAST_SECONDS = 3.0
KISS_POISON_SECONDS = 8.0
KISS_TICK_SECONDS = 2.0
KISS_DAMAGE_PERCENT = 5
P3_ROOT_SECONDS = 2.0


@dataclass(frozen=True)
class ButterflyPillarHit(HazardHit):
    kind: str = 'pillar'
    zone_actor: int = 0

    @property
    def receipt(self):
        m = self.controller
        if self.kind in ('pillar', 'kiss'):
            return f'bloodtower-{self.kind}:{m.r.instance}:{m.boss["actor"]}:{m.token}:{self.serial}'
        return f'bloodtower-yuhudie:{m.r.instance}:{m.boss["actor"]}:{m.token}:{self.kind}:{self.zone_actor}:{self.serial}'

    def validate(self):
        super().validate()
        m = self.controller
        if self.source is not m.boss:
            raise ValueError('玉蝴蝶机关首领来源已变化')
        if self.kind == 'pillar' and not m.in_phase():
            raise ValueError('玉蝴蝶光柱所在P2阶段已变化')
        if self.kind == 'kiss' and not m.in_kiss_phase():
            raise ValueError('玉蝴蝶索吻所在P1阶段已变化')
        if self.kind == 'poison' and not m.poison_zone_contacts(self.zone_actor, self.position):
            raise ValueError('玉蝴蝶毒阵分身已失效或接触范围已变化')
        if self.kind not in ('pillar', 'kiss', 'poison'):
            raise ValueError('玉蝴蝶机关类型不符')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        plan = super().quote(defender, incoming=incoming, incoming_modifiers=incoming_modifiers)
        plan['notes'] = ['玉蝴蝶 P1 索吻、P2 光柱或 P3 分身毒阵：离线最大气血比例，走通用环境伤害结算。']
        return plan

    def committed(self):
        m = self.controller
        if self.receipt not in m.r.context['casts']:
            raise ValueError('玉蝴蝶机关伤害尚未提交')
        m.serial += 1
        if self.kind == 'poison':
            m.poison_next[self.zone_actor] = m.r.clock() + POISON_TICK_SECONDS
        else:
            m.next_damage = m.r.clock() + TICK_SECONDS
            if self.kind == 'kiss':
                m.next_damage = m.r.clock() + KISS_TICK_SECONDS


class BloodTowerButterfly:
    def __init__(self, runtime):
        self.r = runtime
        self.boss = runtime.boss
        self.mid = runtime.context['map_id']
        self.token = uuid4().hex
        self.serial = 0
        self.center = None
        self.next_pillar = -inf
        self.opens_at = self.ends_at = self.next_damage = inf
        self.clones = {}
        self.poison_next = {}
        self.spawn_serial = 0
        self.pending = None
        self.retry_spawn = 0.0
        self.kiss_state = 'idle'
        self.kiss_due = self.kiss_until = inf
        self.p3_root_started = None
        self.p3_root_until = None
        self.pillar_opened = False
        self.peers = {}
        self.party_ticket = None

    def project(self, npc):
        if npc.actor_id != self.boss['actor'] or not npc.hp:
            return npc
        # 限制越阶段伤害，让索吻至少命中一次、光柱实际升起，最后留血到分身清完。
        stage = phase(self.mid, 2, npc.hp, npc.max_hp)
        if stage == 0 and not self.serial:
            floor = npc.max_hp * 70 // 100 + 1
        elif stage < 2 and not self.pillar_opened:
            floor = npc.max_hp * 39 // 100 + 1
        elif not self.clones or any(n['hp'][0] for n in self.clones.values()):
            floor = 1
        else:
            return npc
        return replace(npc, hp_floor=max(npc.hp_floor, min(npc.hp, floor)))

    def _party(self, now):
        if self.peers or self.kiss_state == 'done':
            return []
        r = self.r
        if self.party_ticket is None:
            x, y, _, layer = self.boss['spawn_physical']
            points = [dict(key=f'peer{i}', x=round(x+500+i*250), y=round(y), layer=layer)
                      for i in range(3)]
            self.party_ticket = r.terrain.request(r.scene, r.mall.actor, self.mid, points, self.boss['spawn_wire'][2])
            self.party_deadline = now + 2
            return []
        result = r.terrain.take(self.party_ticket)
        if result is None:
            if now >= self.party_deadline:
                r.terrain.cancel_height(self.party_ticket)
                self.party_ticket = None
            return []
        self.party_ticket = None
        if result.get('timeout') or str(result['scene']) != str(r.scene):
            return []
        points = {p['key']:p for p in result['points'] if p['ok']}
        if len(points) != 3:
            return []
        packets = []
        for i in range(3):
            p = points[f'peer{i}']
            actor = (2 << 48) | int.from_bytes(sha256(f'{self.token}:peer{i}'.encode()).digest()[:6], 'big')
            self.peers[actor] = dict(position=(p['x'],p['y'],p['physical_z'],p['layer']), hp=100)
            packets.append(build_npc_spawn(NpcSpawn(actor,20258110,p['x'],p['y'],round(p['wire_z']),
                layer=p['layer'],name=f'同伴{i+1}',level=155,hp=(100,100))))
        return packets

    def _clear_party(self):
        if self.party_ticket is not None:
            self.r.terrain.cancel_height(self.party_ticket)
            self.party_ticket = None
        packets = [build_npc_leave(a) for a in self.peers]
        self.peers.clear()
        return packets

    def _spread(self, point):
        # 只从本次毒伤前已中毒的角色传出，每次向外传播一跳。
        sources = [point] + [n['position'] for n in self.peers.values() if n['hp'] < 100]
        packets = []
        for actor, n in self.peers.items():
            p = n['position']
            if any(p[3] == q[3] and dist(p[:3], q[:3]) <= SPREAD_RADIUS for q in sources):
                if n['hp'] == 100:
                    packets.extend(self.r._notice('索吻已传给身边同伴，立刻远离人群。'))
                n['hp'] -= KISS_DAMAGE_PERCENT
                packets.append(build_unit_powers(actor, hp=(n['hp'],100)))
        return packets

    def snapshot(self):
        if not self.active():
            return None
        sample = self.r._sample()
        if sample is None:
            return None
        point = sample[0]
        sites = []
        now = self.r.clock()
        if self.in_kiss_phase():
            if self.kiss_state == 'done':
                return None
            for i, (actor, n) in enumerate(self.peers.items(),1):
                infected = n['hp'] < 100
                sites.append(dict(key=str(actor), position=n['position'], radius=SPREAD_RADIUS,
                                  kind='red' if infected else 'partner', label=f'同伴{i} {n["hp"]}%'))
            if self.kiss_state == 'poisoned':
                count = sum(n['hp'] < 100 for n in self.peers.values())
                text = f'索吻中毒还剩{max(0,self.kiss_until-now):.1f}秒，已传染{count}人。远离同伴3米。'
            else:
                text = '索吻点名，远离同伴3米。'
        elif self.in_phase():
            if self.center is None or now >= self.ends_at:
                return None
            warning = now < self.opens_at
            sites.append(dict(key='pillar',position=self.center,radius=RADIUS_CM,
                              kind='yellow' if warning else 'red',label='光柱预警' if warning else '光柱'))
            text = (f'{self.opens_at-now:.1f}秒后光柱升起。' if warning else
                    f'光柱还剩{self.ends_at-now:.1f}秒。') + '离开4米范围。'
        elif self.in_p3():
            for a, node in self.clones.items():
                if node['visible'] and node['hp'][0]:
                    sites.append(dict(key=str(a), position=node['physical'], radius=self.radius(node, now),
                                      kind='red',label=node['row']['name']))
            text = (f'定身还剩{self.p3_root_until-now:.1f}秒。' if self.rooted() else '')
            text += ('毒阵已清，可击杀玉蝴蝶。' if self.clones and not sites else
                     f'分身毒阵扩张中，逐个击杀。剩余{len(sites) if self.clones else 4}个。')
        else:
            return None
        return dict(kind='bloodtower_yuhudie', title='玉蝴蝶', text=text, operations=[],
                    geometry=dict(kind='butterfly', player=point, sites=sites, guidance=text))

    @staticmethod
    def radius(node, now):
        return min(POISON_MAX_RADIUS_CM,
                   POISON_RADIUS_CM + (now - node['last_move']) * POISON_GROWTH_CM_PER_SECOND)

    def in_phase(self):
        return self.active() and phase(self.mid, 2, *self.boss['hp']) == 1

    def in_kiss_phase(self):
        return self.active() and phase(self.mid, 2, *self.boss['hp']) == 0

    def active(self):
        return (self.r.active() and self.r.boss is self.boss and self.boss['aggro']
                and self.boss['hp'][0] > 0 and self.r.store.state.powers[0][0] > 0)

    def in_p3(self):
        return self.active() and phase(self.mid, 2, *self.boss['hp']) == 2

    def _pillar_contacts(self, point):
        center = self.center
        now = self.r.clock()
        if (self.in_phase() and center is not None and self.opens_at <= now < self.ends_at and now >= self.next_damage
                and point[3] == center[3] and abs(point[2] - center[2]) <= HEIGHT_CM
                and dist(point[:2], center[:2]) <= RADIUS_CM):
            return (self.boss['actor'],)
        return ()

    def poison_zone_contacts(self, actor, point):
        node = self.clones.get(actor)
        now = self.r.clock()
        if (not self.in_p3() or node is None or self.r.dungeon_units.get(actor) is not node
                or not node['visible'] or node['hp'][0] <= 0 or self.poison_next[actor] > now):
            return False
        center = node['physical']
        radius = self.radius(node, now)
        return (point[3] == center[3] and abs(point[2] - center[2]) <= POISON_HEIGHT_CM
                and dist(point[:2], center[:2]) <= radius)

    def contacts(self, point):
        if self._pillar_contacts(point):
            return (self.boss['actor'],)
        if (self.kiss_state == 'poisoned' and self.in_kiss_phase()
                and self.r.clock() < self.kiss_until and self.r.clock() >= self.next_damage):
            return (self.boss['actor'],)
        for actor in self.clones:
            if self.poison_zone_contacts(actor, point):
                return (actor,)
        return ()

    def open_stage(self, job, position):
        return None, []

    def inside(self, job, position):
        return None

    def block(self, job, position, plan):
        return None

    def accepted(self, key, cast):
        return []

    def poll(self):
        if not self.active():
            return self.cleanup()
        sample = self.r._sample()
        if not sample:
            return []
        point = tuple(sample[0])
        if point[3] != self.boss['physical'][3]:
            return []
        leash = max(3000, int(self.boss['row']['original_definition']['attributes'].get('nChaseRange', 8000)))
        if dist(point[:3], self.boss.get('leash_center', self.boss['spawn_physical'])[:3]) > leash:
            return self.cleanup()
        if self.in_kiss_phase():
            return self._party(self.r.clock()) + self._poll_kiss(point)
        packets = self._clear_party()
        if self.in_p3():
            return packets + self._poll_p3(point)
        if not self.in_phase():
            return packets + self.cleanup()
        self.kiss_state = 'idle'
        self.kiss_due = self.kiss_until = inf
        return packets + self._poll_p2(point)

    def _poll_kiss(self, point):
        now = self.r.clock()
        self.center = None
        self.opens_at = self.ends_at = inf
        if self.kiss_state == 'idle':
            self.kiss_state = 'casting'
            self.kiss_due = now + KISS_CAST_SECONDS
            self.r.emit('bloodtower_butterfly_kiss_cast', instance=self.r.instance,
                        target=self.r.mall.actor, resolves_at=self.kiss_due)
            return self.r._notice(f'玉蝴蝶索吻：你被点名，{KISS_CAST_SECONDS:g}秒后中毒。')
        if self.kiss_state == 'casting':
            if now < self.kiss_due:
                return []
            self.kiss_state = 'poisoned'
            self.kiss_until = now + KISS_POISON_SECONDS
            self.next_damage = now
            self.r.emit('bloodtower_butterfly_poison_applied', instance=self.r.instance,
                        target=self.r.mall.actor, duration=KISS_POISON_SECONDS)
            notice = self.r._notice('玉蝴蝶索吻：中毒，持续受到毒伤。')
        else:
            notice = []
        if self.kiss_state != 'poisoned':
            return notice
        if now >= self.kiss_until:
            self.kiss_state = 'done'
            return notice + self._clear_party()
        if now < self.next_damage:
            return notice
        damage = max(1, self.r.store.state.powers[0][1] * KISS_DAMAGE_PERCENT // 100)
        serial = self.serial
        packets = self.r._attack(point, environment=ButterflyPillarHit(
            self, serial, (self.boss['actor'],), point, damage,
            interval=KISS_TICK_SECONDS, source_actor=self.boss['actor'], kind='kiss'))
        if self.serial > serial:
            packets.extend(self._spread(point))
        return notice + packets

    def _poll_p2(self, point):
        now = self.r.clock()
        if self.center is not None and now >= self.opens_at:
            self.pillar_opened = True
        if self.center is not None and now >= self.ends_at:
            self.center = None
        if now >= self.next_pillar and point[3] == self.boss['spawn_physical'][3]:
            self.center = point
            self.opens_at = now + WARNING_SECONDS
            self.ends_at = self.opens_at + ACTIVE_SECONDS
            self.next_damage = self.opens_at
            self.next_pillar = now + REPEAT_SECONDS
            self.r.emit('bloodtower_butterfly_pillar_warning', instance=self.r.instance,
                        center=point, radius_cm=RADIUS_CM, duration=ACTIVE_SECONDS)
            return self.r._notice(
                f'玉蝴蝶光柱：约（{round(point[0]/100)}，{round(point[1]/100)}），'
                f'{WARNING_SECONDS:g}秒后升起，远离落点{RADIUS_CM/100:g}米。')
        actors = self._pillar_contacts(point)
        if actors:
            damage = max(1, self.r.store.state.powers[0][1] * DAMAGE_PERCENT // 100)
            return self.r._attack(point, environment=ButterflyPillarHit(
                self, self.serial, actors, point, damage, interval=TICK_SECONDS,
                source_actor=self.boss['actor']))
        return []

    def rooted(self):
        return self.p3_root_until is not None and self.r.clock() < self.p3_root_until and self.in_p3()

    def escape_root(self, cast_started):
        if (not self.rooted() or cast_started < self.p3_root_started
            or cast_started >= self.p3_root_until):
            return False
        self.p3_root_started = None
        self.p3_root_until = 0.0
        return True

    def _poll_p3(self, point):
        now = self.r.clock()
        packets = []
        if self.p3_root_until is None:
            self.p3_root_started = now
            self.p3_root_until = now + P3_ROOT_SECONDS
            self.r.emit('bloodtower_yuhudie_p3_rooted', instance=self.r.instance,
                        actor=self.r.mall.actor, duration=P3_ROOT_SECONDS)
            packets.extend(self.r._notice(f'玉蝴蝶P3定身：{P3_ROOT_SECONDS:g}秒内无法移动。'))
        self.center = None
        self.opens_at = self.ends_at = self.next_damage = inf
        self.next_pillar = inf
        packets.extend(self._poll_clone_spawn(now))
        for actor, node in self.clones.items():
            if node['visible'] and not node['hp'][0]:
                packets.append(build_npc_leave(actor))
                node['visible'] = False
            elif not node['visible'] and node['hp'][0]:
                packets.extend(self._show_clone(node))
                node['visible'] = True
        actors = self.contacts(point)
        if actors:
            damage = max(1, self.r.store.state.powers[0][1] * POISON_DAMAGE_PERCENT // 100)
            packets.extend(self.r._attack(point, environment=ButterflyPillarHit(
                self, self.serial, actors, point, damage,
                interval=POISON_TICK_SECONDS, source_actor=self.boss['actor'],
                kind='poison', zone_actor=actors[0])))
        return packets

    def _poll_clone_spawn(self, now):
        if self.pending is not None:
            return self._finish_clone_spawn(now)
        if self.clones or now < self.retry_spawn:
            return []
        origin = self.boss['physical']
        layer = self.boss['wire'][3]
        points = [dict(key=f'yuhudie:{self.token}:{self.spawn_serial}:{i}',
                       x=round(origin[0] + dx), y=round(origin[1] + dy), layer=layer)
                  for i, (dx, dy) in enumerate(CLONE_OFFSETS_CM)]
        ticket = self.r.terrain.request(self.r.scene, self.r.mall.actor, self.mid, points,
                                        self.boss['wire'][2])
        if not ticket:
            self.retry_spawn = now + 1
            return []
        self.pending = dict(ticket=ticket, points=points, origin=origin, scene=self.r.scene, answer=None,
                            instance=self.r.instance, boss=self.boss['actor'], deadline=now + 2)
        self.r.emit('bloodtower_yuhudie_clone_spawn_requested', instance=self.r.instance,
                    count=len(points), phase='P3')
        return []

    def _finish_clone_spawn(self, now):
        q = self.pending
        if q['answer'] is None:
            q['answer'] = self.r.terrain.take(q['ticket'])
        answer = q['answer']
        if answer is None and now < q['deadline']:
            return []
        rows = {p['key']: p for p in (answer or {}).get('points', ()) if p.get('ok')}
        valid = (answer is not None and now <= q['deadline']
                 and str(answer.get('scene')) == str(q['scene'])
                 and self.r.scene == q['scene'] and self.r.instance == q['instance']
                 and self.boss['actor'] == q['boss'] and self.in_p3())
        grounds = []
        if valid:
            for point in q['points']:
                value = rows.get(point['key'])
                if (value is None or (value['x'], value['y'], value.get('layer', point['layer']))
                        != (point['x'], point['y'], point['layer'])
                        or not all(type(value.get(k)) in (int, float) and isfinite(value[k])
                                   for k in ('wire_z', 'physical_z'))
                        or abs(value['physical_z'] - q['origin'][2]) > POISON_HEIGHT_CM):
                    valid = False
                    break
                grounds.append(value)
        if not valid:
            if answer is None:
                self.r.terrain.cancel_height(q['ticket'])
            self.pending = None
            self.retry_spawn = now + 1
            return []

        attrs = copy.deepcopy(self.boss['row']['original_definition']['attributes'])
        maximum = max(1, self.boss['hp'][1] * CLONE_HP_PERCENT // 100)
        attrs['nMAX_HP'] = maximum
        attrs['nINIT_HP'] = maximum
        nodes = []
        packets = []
        for i, (point, ground) in enumerate(zip(q['points'], grounds)):
            actor = (2 << 48) | int.from_bytes(sha256(
                f'{self.token}:{self.spawn_serial}:{i}'.encode()).digest()[:6], 'big')
            wire = (point['x'], point['y'], round(ground['wire_z']), point['layer'])
            physical = (point['x'], point['y'], ground['physical_z'], point['layer'])
            name = f'玉蝴蝶分身{i + 1}'
            row = copy.deepcopy(self.boss['row'])
            row.update(name=name, max_hp=maximum, skills=[], basic_attack_skill=None)
            row['original_definition'] = dict(attributes=copy.deepcopy(attrs))
            row['position'] = dict(x=wire[0], y=wire[1], z=wire[2], layer=wire[3])
            node = dict(row=row, actor=actor, hp=(maximum, maximum),
                        dingli=(0, max(0, int(attrs.get('nMAX_DINGLI', 0)))),
                        physical=physical, wire=wire, spawn_physical=physical, spawn_wire=wire,
                        step=None, aggro=True, phase=0, next_attack=inf, skill_ready={},
                        skill_index=0, last_move=now, target_is_boss=False, enemy=True,
                        visible=True, service=False, owned_facing_radians=0.,
                        owned_facing_verified=True, owned_facing_origin='offline yuhudie P3 clone')
            nodes.append(node)
            packets.extend(self._show_clone(node))

        draft = copy.deepcopy(self.r.store.state)
        context = draft.travel['instance']
        for node in nodes:
            context['hp'][str(node['actor'])] = list(node['hp'])
        receipt = f'bloodtower-yuhudie:{self.r.instance}:{self.boss["actor"]}:{self.token}:clones:{self.spawn_serial}'
        context['casts'] = (context['casts'] + [receipt])[-256:]
        self.r._commit(draft)
        self.clones.update({node['actor']: node for node in nodes})
        self.r.dungeon_units.update(self.clones)
        self.poison_next.update({node['actor']: now for node in nodes})
        self.spawn_serial += 1
        self.pending = None
        self.r.emit('bloodtower_yuhudie_clones_spawned', instance=self.r.instance,
                    actors=list(self.clones), hp=maximum, poison_radius_cm=POISON_RADIUS_CM)
        return [*packets, *self.r._notice('玉蝴蝶召出四个分身，分身周围已形成毒阵；优先逐个击杀。')]

    @staticmethod
    def _show_clone(node):
        row, wire, actor = node['row'], node['wire'], node['actor']
        attrs = row['original_definition']['attributes']
        return [build_npc_spawn(NpcSpawn(actor, row['template_id'], *wire[:3],
                    layer=wire[3], name=row['name'], level=row['level'], hp=node['hp'],
                    camp=int(attrs.get('dwGang', 9)), nature=int(attrs.get('dwAttitude', 3)))),
                build_unit_powers(actor, hp=node['hp'], dingli=node['dingli'])]

    def cleanup(self, *, send_leave=True):
        self.center = None
        self.opens_at = self.ends_at = self.next_damage = inf
        self.next_pillar = -inf
        self.kiss_state = 'idle'
        self.kiss_due = self.kiss_until = inf
        if self.pending is not None:
            self.r.terrain.cancel_height(self.pending['ticket'])
        self.pending = None
        if self.p3_root_until is not None:
            self.p3_root_started = None
            self.p3_root_until = 0.0
        packets = self._clear_party()
        for node in self.clones.values():
            if node['visible']:
                if send_leave:
                    packets.append(build_npc_leave(node['actor']))
                node['visible'] = False
        return packets

    def prepare_exit(self):
        if self.pending is not None:
            self.r.terrain.cancel_height(self.pending['ticket'])
            self.pending = None
