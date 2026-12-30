"""律总管第二阶段。两只崩鹫轮流点名，冲锋沿锁定的直线结算。"""
import copy
import math
from dataclasses import replace

from native_all_dungeon_attacks import inside_npc_shape
from native_buff_protocol import build_buff_add, build_buff_remove, build_buff_update
from native_dungeon_barrier_geometry import arenas
from native_dungeon_lvxiangchuan import KEY, XIAO_THRESHOLD, LvHit, box_actor, resources
from native_dungeon_packets import build_npc_move, build_npc_stop
from npc_protocol import NpcSpawn, build_npc_leave, build_npc_spawn


DASH, SWEEP = 20263534, 20263532
MARK, SHIELD, WEAK = 60620, 60623, 60624
THRESHOLD, WEAK_MS = 74, 5000
PILLARS = (1001, 1002)
END = 3


def validate_charge(state, mid):
    if set(state) != {'phase', 'stage', 'active', 'cleared', 'positions', 'until_ms', 'direction'}:
        raise ValueError('崩鹫冲锋记录字段不符')
    active, cleared, stage = state['active'], state['cleared'], state['stage']
    if (type(active) is not int or active not in (0, 1) or type(cleared) is not int or not 0 <= cleared <= 3
            or stage not in ('lure', 'rush', 'weak') or (stage == 'weak') != bool(cleared & (1 << active))
            or type(state['until_ms']) is not int or state['until_ms'] < 0):
        raise ValueError('崩鹫轮次与撞柱进度不符')
    angle = state['direction']
    if stage == 'rush':
        if type(angle) not in (int, float) or not -math.pi <= angle <= math.pi:
            raise ValueError('崩鹫冲锋方向不符')
    elif angle is not None:
        raise ValueError('崩鹫冲锋方向未清除')
    shape = arenas()[str(mid)]['4']['shape']
    points = state['positions']
    if (type(points) is not list or len(points) != 2 or any(
            type(p) is not list or len(p) != 2 or any(type(v) is not int for v in p)
            or math.dist(p, shape['center']) > shape['radius'] for p in points)):
        raise ValueError('崩鹫位置不在第四场内')


def wire(p):
    return p['x'], p['y'], p['wire_z'], p['layer']


class BengJiu:
    def __init__(self, owner):
        self.m, self.r = owner, owner.r
        self.template = resources()['charge'][str(owner.mid)]
        self.arena = arenas()[str(owner.mid)]['4']['shape']
        self.shape = resources()['skills'][str(DASH)]['geometry']
        self.rush_ms = resources()['skills'][str(DASH)]['windup_ms']
        # 单人离线按60620叠层上限逐秒点名。冲锋自身没有伤害，扫中采用崩鹫原攻击20263532。
        self.lure_ms = resources()['buff_source']['buffs'][str(MARK)]['max_stack'] * 1000
        self.actors = [box_actor(self.r.instance, 1026), box_actor(self.r.instance, -1026)]
        self.nodes = {}
        self.aim = self.pillar = self.shown = None
        self.weak_shown = self.installed = False

    @property
    def state(self):
        return self.m.saved

    def project(self, npc):
        s = self.state
        if s['phase'] == 'done':
            floor = npc.max_hp * THRESHOLD // 100
        elif s['stage'] == 'weak' and self.m.wall_ms() < s['until_ms']:
            # 第一处撞柱先给一段输出机会，保留第二只的判定。
            floor = npc.max_hp * (XIAO_THRESHOLD if s['cleared'] == 3 else 60) // 100
        else:
            floor = npc.hp
        return replace(npc, hp_floor=min(npc.hp, floor))

    def commit(self, state):
        draft = copy.deepcopy(self.r.store.state)
        draft.travel['instance'][KEY] = state
        return self.r._commit(draft)

    def path(self, angle):
        s = self.state
        start = s['positions'][s['active']]
        pillar = resources()['points'][str(PILLARS[s['active']])]
        dx, dy = math.cos(angle), math.sin(angle)
        x, y = (a - b for a, b in zip(start, self.arena['center']))
        dot = x * dx + y * dy
        # 留出两米墙边余量，使撞空后的下次起点仍在可入场区域内。
        radius = self.arena['radius'] - 200
        reach = max(0, math.sqrt(max(0, dot * dot + radius ** 2 - x * x - y * y)) - dot)
        reach = min(reach, self.shape['range'])
        u, v = (a - b for a, b in zip(pillar, start))
        along = u * dx + v * dy
        struck = 0 < along <= reach and abs(v * dx - u * dy) <= self.shape['width'] / 2
        distance = along if struck else reach
        return [round(start[0] + distance * dx), round(start[1] + distance * dy)], distance, struck

    def points(self, state):
        points = {i: xy for i, xy in enumerate(state['positions']) if not state['cleared'] & (1 << i)}
        for slot in PILLARS:
            points[slot] = resources()['points'][str(slot)]
        if state['stage'] == 'rush':
            points[END] = self.path(state['direction'])[0]
        return points

    def install(self, ground, wall):
        boss = self.m.boss
        self.r._cancel_walk_query()
        packets = self.r._interrupt_boss_stage(boss, self.r.clock())
        boss.update(physical=boss['spawn_physical'], wire=boss['spawn_wire'], step=None)
        packets.append(build_npc_stop(boss['actor'], boss['wire'], 0.))
        attrs = self.template['attributes']
        for i, actor in enumerate(self.actors):
            if self.state['cleared'] & (1 << i):
                continue
            p = ground[i]
            row = dict(template_id=self.template['template'], boss_id=4, name=attrs['szName'],
                       level=int(attrs['nLevel']), max_hp=int(attrs['nMAX_HP']), original_definition=dict(attributes=attrs))
            hp = (row['max_hp'],) * 2
            self.nodes[i] = dict(actor=actor, row=row, physical=(p['x'], p['y'], p['physical_z'], p['layer']),
                                 wire=wire(p), hp=hp, dingli=(int(attrs['nMAX_DINGLI']),) * 2,
                                 step=None, visible=True, aggro=False, skill_index=0, owned_facing_radians=0.)
            npc = NpcSpawn(actor, row['template_id'], *wire(p)[:3], layer=p['layer'], name=row['name'],
                           level=row['level'], hp=hp, camp=int(attrs['dwGang']), nature=int(attrs['dwAttitude']))
            packets.append(build_npc_spawn(npc))
            packets.extend(build_buff_add(actor, buff, actor, buff, 0, run_forever=True)
                           for buff in (2122, 60522, 60582))
        self.installed = True
        if self.state['stage'] == 'weak':
            return packets + self.weak(wall)
        packets.extend(self.show_pillar(ground))
        if self.state['stage'] == 'rush':
            return packets + self.begin(ground, wall)
        return packets + self.countdown(wall)

    def show_pillar(self, ground):
        slot = PILLARS[self.state['active']]
        self.pillar = box_actor(self.r.instance, 1000 + slot)
        p = ground[slot]
        npc = NpcSpawn(self.pillar, self.m.template['template'], *wire(p)[:3], layer=p['layer'],
                       name='带盾机关柱', instance_id=slot)
        side = '西' if slot == 1001 else '东'
        return [build_npc_spawn(npc), build_buff_add(self.pillar, SHIELD, self.pillar, SHIELD, 0, run_forever=True),
                *self.r._notice(f'崩鹫点名！站到{side}侧带盾机关柱后，引它撞柱。')]

    def countdown(self, wall):
        left = self.state['until_ms'] - wall
        layers = (left + 999) // 1000
        if left <= 0 or layers == self.shown:
            return []
        actor = self.actors[self.state['active']]
        fresh = self.shown is None
        self.shown = layers
        if fresh:
            return [build_buff_add(actor, MARK, actor, MARK, left, layers=layers)]
        return [build_buff_update(actor, MARK, MARK, left, layers=layers)]

    def begin(self, ground, wall):
        s = self.state
        node = self.nodes[s['active']]
        actor, angle = node['actor'], s['direction']
        node['owned_facing_radians'] = angle
        packets = []
        if self.shown is not None:
            packets.append(build_buff_remove(actor, MARK, MARK))
            self.shown = None
        packets.append(self.m.visuals.begin(self.r, DASH, DASH, actor, routine=0x21, direction=angle))
        end = wire(ground[END])
        left = s['until_ms'] - wall
        if node['wire'] != end and left > 0:
            speed = max(1, min(65535, round(math.dist(node['wire'][:2], end[:2]) * 1000 / left)))
            packets.append(build_npc_move(actor, node['wire'], end, angle, speed=speed))
        return packets

    def weak(self, wall):
        left = self.state['until_ms'] - wall
        if left <= 0:
            return []
        boss = self.m.boss['actor']
        self.weak_shown = True
        return [build_buff_add(boss, WEAK, boss, WEAK, left), *self.r._notice('崩鹫撞柱，律总管虚弱！')]

    def settle(self, physical, wall, ground):
        s = self.state
        i, angle = s['active'], s['direction']
        end, distance, struck = self.path(angle)
        node = self.nodes[i]
        after = copy.deepcopy(s)
        after['positions'][i] = end
        after['direction'] = None
        if struck:
            after.update(stage='weak', cleared=s['cleared'] | (1 << i), until_ms=wall + WEAK_MS)
        else:
            after.update(stage='lure', active=i if s['cleared'] else 1 - i, until_ms=wall + self.lure_ms)
        if inside_npc_shape(dict(self.shape, range=distance), node['physical'], physical, angle):
            receipt = f"lv-rush:{s['until_ms']}:{i}"
            hit = LvHit(self.m, i, SWEEP, angle, receipt, after)
            self.m.issued = hit
            try:
                packets = self.r._attack(physical, environment=hit)
            finally:
                self.m.issued = None
            if receipt not in self.r.context['casts'] or not self.m.active():
                return packets
        else:
            packets = self.commit(after)
        p = ground[END]
        node.update(physical=(*end, p['physical_z'], p['layer']), wire=wire(p))
        ground[i] = p
        packets += self.m.visuals.end(DASH, 0x400)
        packets += [build_npc_stop(node['actor'], node['wire'], angle), build_npc_leave(self.pillar)]
        self.pillar = None
        if struck:
            packets.append(build_npc_leave(self.nodes.pop(i)['actor']))
            return packets + self.weak(wall)
        return packets + self.r._notice('崩鹫没有撞中机关柱，还会继续冲锋。') + self.show_pillar(ground) + self.countdown(wall)

    def poll(self, physical, wall, now):
        s = self.state
        if s['phase'] == 'done':
            hp, maximum = self.m.boss['hp']
            if hp > maximum * THRESHOLD // 100:
                return None
            first = resources()['points']['1026']
            # 两张地图只有一个敌方崩鹫点位，第二只按场心对称补出。
            opposite = [round(2 * c - v) for c, v in zip(self.arena['center'], first)]
            s = dict(phase='charge', stage='lure', active=0, cleared=0,
                     positions=[first, opposite], until_ms=wall + self.lure_ms, direction=None)
            ground = self.m.take_ground(now, self.points(s))
            if ground is None:
                return []
            return self.commit(s) + self.install(ground, wall)
        points = self.points(s)
        if not self.installed:
            ground = self.m.take_ground(now, points)
            return [] if ground is None else self.install(ground, wall)
        if wall < s['until_ms']:
            return self.countdown(wall) if s['stage'] == 'lure' else []
        if s['stage'] == 'lure':
            if self.aim is None:
                x, y = s['positions'][s['active']]
                dest = physical[:2] if tuple(physical[:2]) != (x, y) else self.arena['center']
                self.aim = math.atan2(dest[1] - y, dest[0] - x)
            points[END] = self.path(self.aim)[0]
            ground = self.m.take_ground(now, points)
            if ground is None:
                return []
            packets = self.commit(dict(s, stage='rush', direction=self.aim, until_ms=wall + self.rush_ms))
            self.aim = None
            return packets + self.begin(ground, wall)
        if s['stage'] == 'rush':
            return self.settle(physical, wall, self.m.ground)
        final = s['cleared'] == 3
        after = dict(phase='cleared') if final else dict(s, stage='lure', active=1 - s['active'],
                                                        until_ms=wall + self.lure_ms)
        packets = self.commit(after)
        if self.weak_shown:
            packets.append(build_buff_remove(self.m.boss['actor'], WEAK, WEAK))
            self.weak_shown = False
        if final:
            return packets + self.r._notice('两处带盾机关柱均已击破。')
        return packets + self.show_pillar(self.m.ground) + self.countdown(wall)

    def cleanup(self):
        packets = [build_npc_leave(node['actor']) for node in self.nodes.values()]
        self.nodes.clear()
        if self.pillar is not None:
            packets.append(build_npc_leave(self.pillar))
            self.pillar = None
        if self.weak_shown:
            packets.append(build_buff_remove(self.m.boss['actor'], WEAK, WEAK))
            self.weak_shown = False
        self.aim = self.shown = None
        self.installed = False
        return packets
