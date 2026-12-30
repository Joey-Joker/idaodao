"""Three encounter-local combat areas with a single committed defeat window."""
import hashlib
import math
import time

from native_dungeon_damage import DamageRejected
from native_dungeon_packets import build_unit_dead, build_unit_powers
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn


def templates(map_id):
    from native_dungeon_zhuque import resources
    return resources()['plane_bosses'][str(map_id)]


def validate_saved(data, context, phase):
    if data is None:
        if phase == 'p3':
            raise ValueError('朱雀三战区缺少场次状态')
        return
    if type(data) is not dict or set(data) != {'units', 'deadline_ms'} or phase not in ('p3', 'done', 'closed'):
        raise ValueError('朱雀三战区状态不符')
    units = data['units']
    if type(units) is not list or len(units) != 3:
        raise ValueError('朱雀三战区实体不齐')
    actors, fallen = set(), 0
    for unit, row in zip(units, templates(context['map_id']), strict=True):
        if type(unit) is not dict or set(unit) != {'actor', 'position', 'wire', 'next_ms'}:
            raise ValueError('朱雀战区实体字段不符')
        actor = unit['actor']
        if (type(actor) is not int or actor >> 48 != 2 or actor in actors
                or type(unit['next_ms']) is not int or unit['next_ms'] < 0):
            raise ValueError('朱雀战区实体身份或时刻不符')
        actors.add(actor)
        point, wire = unit['position'], unit['wire']
        if (type(point) is not list or type(wire) is not list or len(point) != 4 or len(wire) != 4
                or point[:2] != row['position'] or wire[:2] != row['position'] or point[3] != wire[3]
                or type(point[2]) not in (int, float) or not math.isfinite(point[2])
                or type(wire[2]) is not int or not 0 <= wire[2] < 2**24):
            raise ValueError('朱雀战区地形不符')
        pool = context['hp'].get(str(actor))
        if pool is None or pool[1] != row['hp'] or (actor in context['dead']) != (pool[0] == 0):
            raise ValueError('朱雀战区血池或击败记录不符')
        fallen += pool[0] == 0
    deadline = data['deadline_ms']
    if deadline is not None and (type(deadline) is not int or deadline < 0):
        raise ValueError('朱雀同步击破截止不符')
    if (deadline is not None) != (phase == 'p3' and 0 < fallen < 3) or phase == 'p3' and fallen == 3:
        raise ValueError('朱雀同步窗口与击败数不符')


class PlaneBattle:
    def __init__(self, mechanic):
        self.m, self.r = mechanic, mechanic.r
        self.templates = templates(self.r.context['map_id'])
        self.nodes = {}
        self.query = None
        self.victory_sent = False

    @property
    def saved(self):
        return self.m.saved['planes']

    def actor(self, index):
        s = self.m.saved
        identity = f'{self.r.instance}:{s["token"]}:{s["round"]}:{s["serial"]}:plane:{index}'
        return (2 << 48) | int.from_bytes(hashlib.sha256(identity.encode()).digest()[:6], 'big')

    def active_unit(self, point=None, *, at=None):
        if self.m.saved['phase'] != 'p3':
            return None
        data = self.saved
        at = self.m.at_ms() if at is None else at
        if data['deadline_ms'] is not None and at >= data['deadline_ms']:
            return None
        if point is None:
            sample = self.r._sample()
            if sample is None:
                return None
            point = sample[0]
        from native_dungeon_zhuque import rules
        for unit in data['units']:
            origin = unit['position']
            if (point[3] == origin[3] and abs(point[2]-origin[2]) <= rules()['height_cm']
                    and math.dist(point[:2], origin[:2]) <= rules()['plane_radius_cm']):
                return unit
        return None

    def target_allowed(self, actor, point=None):
        if actor not in self.nodes:
            return True
        unit = self.active_unit(point)
        return unit is not None and unit['actor'] == actor

    def cancel_ground(self):
        if self.query is not None:
            self.r.terrain.cancel_height(self.query)
            self.query = None

    def poll_ground(self, at):
        layer = self.m.boss['spawn_wire'][3]
        requests = [dict(key=f'zhuque:plane:{i}', x=row['position'][0], y=row['position'][1], layer=layer)
            for i, row in enumerate(self.templates)]
        if self.query is None:
            self.query = self.r.terrain.request(self.r.scene, self.r.mall.actor, self.r.context['map_id'],
                requests, round(self.m.boss['spawn_wire'][2]))
            return []
        result = self.r.terrain.take(self.query)
        if result is None:
            return []
        self.query = None
        if result.get('timeout'):
            return []
        points = {row['key']: row for row in result['points']}
        if result['scene'] != self.r.scene or set(points) != {row['key'] for row in requests}:
            raise ValueError('朱雀三战区地形回包不符')
        if not all(row['ok'] for row in points.values()):
            return []
        from native_dungeon_zhuque import rules
        units = []
        for i, request in enumerate(requests):
            p = points[request['key']]
            if (any(p[k] != request[k] for k in ('x', 'y', 'layer')) or not math.isfinite(p['physical_z'])
                    or not 0 <= round(p['wire_z']) < 2**24):
                raise ValueError('朱雀战区落点不符')
            units.append(dict(actor=self.actor(i), position=[p['x'], p['y'], p['physical_z'], layer],
                wire=[p['x'], p['y'], round(p['wire_z']), layer], next_ms=at+rules()['basic_period_ms']))

        def change(draft):
            ctx = draft.travel['instance']
            for unit, row in zip(units, self.templates, strict=True):
                ctx['hp'][str(unit['actor'])] = [row['hp'], row['hp']]
            ctx['zhuque'].update(phase='p3', planes=dict(units=units, deadline_ms=None))

        locations = '，'.join(f'{row["name"]}（{round(row["position"][0]/100)}，{round(row["position"][1]/100)}）'
            for row in self.templates)
        return self.m.marker('planes_open', change,
            lambda: self.r._notice(f'{locations}。走到对应战区攻击，首次击败后{rules()["plane_sync_ms"]/1000:g}秒内击败其余两处。'))

    def node(self, unit, row, hp):
        attrs = self.m.boss['row']['original_definition']['attributes']
        attack, level, dp = row['attack'], self.m.boss['row']['level'], 20000
        stats = {k: attrs[k] for k in ('fHitRate', 'fDodgeRate', 'dwGang', 'dwAttitude')}
        stats.update(nLevel=level, nMAX_HP=row['hp'], nMAX_DINGLI=dp, nNEIGONG_DEF=21600, nWAIGONG_DEF=21600,
            nNEIGONG_ATK_MIN=attack, nNEIGONG_ATK_MAX=attack, nWAIGONG_ATK_MIN=attack, nWAIGONG_ATK_MAX=attack)
        pos, wire = tuple(unit['position']), tuple(unit['wire'])
        combat_row = dict(boss_id=self.m.boss['row']['boss_id'], template_id=row['template_id'], name=row['name'],
            level=level, max_hp=row['hp'], skills=[], position=dict(zip(('x', 'y', 'z', 'layer'), wire)),
            original_definition=dict(attributes=stats))
        return dict(actor=unit['actor'], row=combat_row, hp=hp, dingli=(dp, dp), physical=pos, wire=wire,
            spawn_physical=pos, spawn_wire=wire, step=None, visible=True, enemy=True, service=False,
            target_is_boss=True, aggro=False, phase=0, next_attack=0, last_move=self.r.clock(), skill_ready={}, skill_index=0,
            owned_facing_radians=0., owned_facing_verified=True, owned_facing_origin='战区首领出生朝向')

    def retire(self, actor):
        node = self.nodes.pop(actor)
        if self.r.dungeon_units.pop(actor) is not node:
            raise ValueError('朱雀战区实体登记已变化')
        node['visible'] = False
        return build_npc_leave(actor)

    def cleanup(self, *, send_leave):
        self.cancel_ground()
        packets = [self.retire(actor) for actor in tuple(self.nodes)]
        return packets if send_leave else []

    def publish(self):
        data = self.saved
        if data is None:
            return []
        ctx = self.r.context
        rows = [(unit, row, tuple(ctx['hp'][str(unit['actor'])]))
            for unit, row in zip(data['units'], self.templates, strict=True)]
        live = {unit['actor'] for unit, _, hp in rows if hp[0] and self.m.saved['phase'] == 'p3'}
        packets = [self.retire(actor) for actor in tuple(self.nodes) if actor not in live]
        for unit, row, hp in rows:
            actor = unit['actor']
            if actor not in live:
                continue
            if actor in self.nodes:
                self.nodes[actor]['hp'] = hp
                continue
            node = self.node(unit,row,hp)
            self.nodes[actor] = self.r.dungeon_units[actor] = node
            attrs = node['row']['original_definition']['attributes']
            packets.extend([build_npc_spawn(NpcSpawn(actor,row['template_id'],*node['wire'][:3],layer=node['wire'][3],
                name=row['name'],level=node['row']['level'],hp=hp,camp=int(attrs['dwGang']),nature=int(attrs['dwAttitude']))),
                build_unit_powers(actor,hp=hp,dingli=node['dingli'])])
        if self.m.saved['phase'] == 'done' and not self.victory_sent and not any(hp[0] for _, _, hp in rows):
            self.victory_sent = True
            boss = self.m.boss
            boss['hp'] = tuple(ctx['hp'][str(boss['actor'])])
            self.r.next_stage = self.r.clock()+3
            packets.extend([build_unit_powers(boss['actor'],hp=boss['hp']),
                build_unit_dead(boss['actor'],timestamp=int(time.time())),
                *self.r._notice('三个战区已同步击破，话本奖励已记录。')])
        return packets

    def revive(self, at):
        from native_dungeon_zhuque import rules
        def change(draft):
            ctx = draft.travel['instance']
            data = ctx['zhuque']['planes']
            for i, (unit, row) in enumerate(zip(data['units'], self.templates, strict=True)):
                actor = unit['actor']
                if actor in ctx['dead']:
                    ctx['dead'].remove(actor)
                    del ctx['hp'][str(actor)]
                    unit.update(actor=self.actor(i), next_ms=at+rules()['basic_period_ms'])
                    ctx['hp'][str(unit['actor'])] = [row['hp'], row['hp']]
            data['deadline_ms'] = None
        return self.m.marker('planes_revive', change,
            lambda: self.r._notice('同步击破超时，已倒下的战区首领恢复满血。'))

    def prepare_death(self, draft, node, rng, *, root, at):
        from native_dungeon_zhuque import rules
        ctx = draft.travel['instance']
        data = ctx['zhuque']['planes']
        current = self.m.at_ms()
        if not self.target_allowed(node['actor']) or (data['deadline_ms'] is not None and current >= data['deadline_ms']):
            raise DamageRejected('zhuque_plane_target_or_deadline')
        if all(unit['actor'] in ctx['dead'] for unit in data['units']):
            from native_dungeon_units import prepare_death
            hp = ctx['hp'][str(self.m.boss['actor'])]
            hp[0] = 0
            data['deadline_ms'] = None
            prepare_death(self.r,draft,self.m.boss,rng,root=root,at=at)
        elif data['deadline_ms'] is None:
            data['deadline_ms'] = current+rules()['plane_sync_ms']

    def prepare_attack(self, draft, hit):
        from native_dungeon_zhuque import rules
        unit = next(u for u in draft.travel['instance']['zhuque']['planes']['units'] if u['actor'] == hit.source_actor)
        unit['next_ms'] = self.m.at_ms(hit.at)+rules()['basic_period_ms']

    def poll(self, point, at):
        if self.m.saved['phase'] == 'p3_ready':
            return self.poll_ground(at)
        deadline = self.saved['deadline_ms']
        if deadline is not None and at >= deadline:
            return self.revive(at)
        if point is None:
            return []
        unit = self.active_unit(point, at=at)
        node = None if unit is None else self.nodes.get(unit['actor'])
        issued = self.m.issued
        if issued is not None:
            if node is not None and issued.source is node and issued.position == tuple(point):
                return self.r._attack(issued.position, environment=issued)
            self.m.issued = self.m.read = self.m.read_signature = None
        from native_dungeon_zhuque import ZhuHit, rules
        entry = self.r.c.active[0].entry_skills
        if (node is None or at < unit['next_ms'] or (entry is not None and entry.controlled(node['actor']))
                or math.dist(point[:2],node['physical'][:2]) > rules()['basic_radius_cm']):
            return []
        origin = node['physical']
        hp, maximum = node['hp']
        fallen = sum(other['actor'] in self.r.context['dead'] for other in self.saved['units'])
        multiplier = (100+(maximum-hp)*rules()['plane_low_hp_bonus_percent']//maximum
            + fallen*rules()['plane_fallen_bonus_percent'])
        skill, actor = rules()['basic_skill'], node['actor']
        hit = ZhuHit(self.m, self.m.saved['serial'], (actor,), tuple(point), 0, skill_id=skill,
            source_actor=actor, ordinary_skill=skill, at=self.r.clock(), token=self.m.token,
            round=self.m.saved['round'], kind='plane_basic', schedule_ms=unit['next_ms'], origin=origin,
            direction=math.atan2(point[1]-origin[1],point[0]-origin[0]), multiplier=multiplier)
        return self.m.start_hit(hit)
