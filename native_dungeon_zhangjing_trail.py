"""流火中的樱桃按地形路径行进，经过的足迹各自形成地火。"""
import copy
import hashlib
from itertools import accumulate
import math

from native_air_fact import project as air_facts
from native_buff_protocol import build_buff_add
from native_dungeon_barrier_geometry import region
from native_dungeon_packets import _npc_ground_path, build_npc_stop, build_npc_walk_speed
from native_dungeon_units import position as npc_position
from npc_protocol import build_npc_leave


def location(ground):
    x, y, z, wire_z, layer = ground
    return (x, y, z, layer), (x, y, wire_z, layer)


def ground_point(point):
    return (type(point) is list and len(point) == 5
            and all(type(point[i]) is int for i in (0, 1, 3, 4))
            and type(point[2]) in (int, float) and math.isfinite(point[2])
            and 0 <= point[3] < 2**24 and 0 <= point[4] <= 255)


def validate_saved(trail, wave, rule):
    limit = math.ceil(rule['max_run_cm'] / rule['interval_cm'])
    if (type(trail) is not dict or set(trail) != {'base', 'path', 'route_ms', 'prints', 'ready_ms'}
            or not ground_point(trail['base']) or type(trail['path']) is not list or len(trail['path']) > limit
            or type(trail['prints']) is not list or len(trail['prints']) > wave * limit
            or type(trail['ready_ms']) is not int or trail['ready_ms'] < 0):
        raise ValueError('樱桃地火存档不符')
    route = trail['route_ms']
    if (bool(trail['path']) != (route is not None)
            or route is not None and (type(route) is not int or route < 0)):
        raise ValueError('樱桃路径与起始时间不符')
    base = trail['base']
    if any(not ground_point(p) or p[4] != base[4] for p in trail['path']):
        raise ValueError('樱桃路径落点不符')
    expected = sorted({(p['wave'], p['slot']) for p in trail['prints']
                       if type(p) is dict and set(p) == {'wave', 'slot', 'ground', 'born_ms'}
                       and type(p['wave']) is int and 1 <= p['wave'] <= wave
                       and type(p['slot']) is int and 1 <= p['slot'] <= limit
                       and type(p['born_ms']) is int and p['born_ms'] >= 0
                       and ground_point(p['ground']) and p['ground'][4] == base[4]})
    if len(expected) != len(trail['prints']) or expected != [(p['wave'], p['slot']) for p in trail['prints']]:
        raise ValueError('樱桃足迹波次或落点不符')
    current = [p for p in trail['prints'] if p['wave'] == wave]
    if len(current) > len(trail['path']) or any(
            p['slot'] != i or p['ground'] != trail['path'][i - 1] for i, p in enumerate(current, 1)):
        raise ValueError('本波樱桃足迹与地形路径不符')


class HorseTrail:
    def __init__(self, fire, rule):
        self.fire, self.m, self.r = fire, fire.m, fire.r
        self.rule = rule
        self.horse = None
        self.prints = {}
        self.query = None
        self.aimed_wave = 0
        self.path_installed_ms = 0
        self.ready_ms = 0

    def wave_state(self, previous):
        prior = previous.get('trail') if previous is not None else None
        if self.horse is None:
            spec = self.m.saved['nodes']['horse']
            physical, wire = spec['position'], spec['wire']
        else:
            physical, wire = npc_position(self.horse, self.r.clock())
        return dict(base=[round(physical[0]), round(physical[1]), physical[2], wire[2], physical[3]],
                    path=[], route_ms=None, prints=[] if prior is None else copy.deepcopy(prior['prints']),
                    ready_ms=0 if prior is None else prior['ready_ms'])

    def enter(self):
        self.cancel_query()
        self.aimed_wave = self.path_installed_ms = 0
        packets = []
        if self.horse is not None:
            physical, wire = location(self.fire.saved['trail']['base'])
            if self.horse['step'] is not None:
                packets.append(build_npc_stop(self.horse['actor'], wire, self.horse['owned_facing_radians']))
            self.horse.update(physical=physical, wire=wire, step=None)
        return packets + self.refresh(self.fire.saved)

    def cancel_query(self):
        if self.query is not None:
            self.r.terrain.cancel_height(self.query)
            self.query = None

    def close(self, *, send_leave=True):
        self.cancel_query()
        nodes = list(self.prints.values())
        if self.horse is not None:
            nodes.append(self.horse)
        self.prints.clear()
        self.horse = None
        self.ready_ms = 0
        for node in nodes:
            if self.r.dungeon_units.pop(node['actor']) is not node:
                raise ValueError('樱桃与足迹退场身份不符')
            node['visible'] = False
        return [build_npc_leave(node['actor']) for node in nodes] if send_leave else []

    def register(self, node):
        actor = node['actor']
        if actor in self.r.dungeon_units:
            raise ValueError('樱桃与足迹的NPC身份已被占用')
        node.update(enemy=False, visible=True)
        self.r.dungeon_units[actor] = node

    def refresh(self, event):
        from native_dungeon_zhangjing import auxiliary_node, spawn_packets
        trail = event['trail']
        packets = []
        if self.horse is None:
            self.horse = self.m.node(self.m.saved['nodes']['horse'])
            self.horse['physical'], self.horse['wire'] = location(trail['base'])
            motion = self.project_route(trail) if trail['path'] else []
            self.horse['physical'], self.horse['wire'] = npc_position(self.horse, self.r.clock())
            self.register(self.horse)
            actor, buff = self.horse['actor'], self.rule['horse_buff']
            packets += [*spawn_packets(self.horse), build_buff_add(actor, buff, actor, buff, 0, run_forever=True),
                        *motion]
        for p in trail['prints']:
            key = (p['wave'], p['slot'])
            if key in self.prints:
                continue
            token = f'{self.r.instance}:{self.m.token}:{self.m.saved["round"]}:樱桃足迹:{key[0]}:{key[1]}'
            actor = (2 << 48) | int.from_bytes(hashlib.sha256(token.encode()).digest()[:6], 'big')
            physical, wire = location(p['ground'])
            attrs = self.rule['npc']['attributes']
            maximum = int(attrs['nMAX_HP'])
            spec = dict(actor=actor, key=key, kind='footprint', template=self.rule['npc']['id'],
                        position=physical, wire=wire)
            node = auxiliary_node(spec, attrs, (maximum, maximum), self.r.clock())
            node['born_ms'] = max(p['born_ms'], self.m.at_ms())
            self.register(node)
            self.prints[key] = node
            buff = self.rule['print_buff']
            packets += [*spawn_packets(node), build_buff_add(actor, buff, actor, buff, 0, run_forever=True)]
        return packets

    def project_route(self, trail):
        points, wires = zip(*(location(p) for p in [trail['base'], *trail['path']]))
        lengths = [math.dist(a[:3], b[:3]) for a, b in zip(points, points[1:])]
        begin = max(trail['route_ms'], self.path_installed_ms) / 1000
        speed = self.rule['speed_cm_s']
        step = dict(begin=begin, end_at=begin + sum(lengths) / speed, path=points, wires=wires, lengths=lengths)
        dx, dy = points[-1][0] - points[0][0], points[-1][1] - points[0][1]
        direction = math.atan2(dy, dx)
        self.horse.update(step=step, walk_speed=speed, owned_facing_radians=direction,
                          owned_facing_origin='樱桃地形路径')
        now = self.r.clock()
        remaining = wires[1 + self.reached(step, now):]
        if not remaining:
            return []
        actor = self.horse['actor']
        current_wire = npc_position(self.horse, now)[1]
        return [build_npc_walk_speed(actor, speed), _npc_ground_path(actor, (current_wire, *remaining), direction,
                                                                    speed=speed)]

    def reached(self, step, at):
        return sum(at >= step['begin'] + distance / self.rule['speed_cm_s']
                   for distance in accumulate(step['lengths']))

    def poll_route(self, event, record, at):
        if 'trail' not in event:
            return None
        trail = event['trail']
        if self.horse is None:
            return self.refresh(event)
        if not trail['path']:
            return self.aim(event, record, at)
        through = self.reached(self.horse['step'], at)
        placed = sum(p['wave'] == event['wave'] for p in trail['prints'])
        if through <= placed:
            return None
        def change(draft):
            prints = draft.travel['instance']['zhangjing']['flow_fire']['trail']['prints']
            prints.extend(dict(wave=event['wave'], slot=i + 1, ground=list(trail['path'][i]), born_ms=self.m.at_ms(at))
                          for i in range(placed, through))
        return self.m.marker('horse_footprints', change, lambda: self.refresh(self.fire.saved))

    def aim(self, event, record, at):
        start = self.fire.start_ms(event)
        now = self.m.at_ms(at)
        deadline = start + self.rule['route_deadline_ms']
        if now >= deadline:
            self.cancel_query()
            return None
        if self.query is None:
            if (self.aimed_wave == event['wave'] or record is None
                    or self.m.at_ms(record['received_at']) < start + self.rule['aim_ms']):
                return None
            sample = record['sample']
            target = (*sample['physical_position'], sample['position'][3])
            base = event['trail']['base']
            if target[3] != base[4] or region(self.fire.arena, target, 0) is None:
                return None
            dx, dy = target[0] - base[0], target[1] - base[1]
            distance = math.hypot(dx, dy)
            if distance < self.rule['radius_cm']:
                return None
            limit = min(distance, self.rule['max_run_cm'])
            interval = self.rule['interval_cm']
            fractions = [min(limit, i * interval) / distance for i in range(1, math.ceil(limit / interval) + 1)]
            steps = [dict(key=f'horse-trail:{event["wave"]}:{i}', x=round(base[0] + dx * t),
                          y=round(base[1] + dy * t), layer=base[4]) for i, t in enumerate(fractions, 1)]
            if len(steps) > 1 and all(steps[-1][k] == steps[-2][k] for k in ('x', 'y')):
                steps.pop()
            if any(region(self.fire.arena, (p['x'], p['y']), 0) is None for p in steps):
                return None
            self.query = self.r.terrain.request(self.r.scene, self.r.mall.actor, self.r.context['map_id'], steps,
                base[3], reply_deadline=self.r.terrain.clock() + (deadline - now) / 1000)
            if self.query is not None:
                self.aimed_wave = event['wave']
            return None
        answer = self.r.terrain.take(self.query)
        if answer is None:
            return None
        self.query = None
        rows = sorted(answer['points'], key=lambda p: p['key'])
        if not rows or any(not p['ok'] or not 0 <= p['wire_z'] < 2**24 for p in rows):
            return None
        path = [[p['x'], p['y'], p['physical_z'], p['wire_z'], p['layer']] for p in rows]
        def change(draft):
            trail = draft.travel['instance']['zhangjing']['flow_fire']['trail']
            trail.update(path=path, route_ms=now)
        def install():
            self.path_installed_ms = self.m.at_ms()
            return self.project_route(self.fire.saved['trail'])
        return self.m.marker('horse_fire_route', change, install)

    def contact(self, node, point):
        origin = node['physical']
        return (point[3] == origin[3] and abs(point[2] - origin[2]) <= self.rule['height_cm']
                and math.dist(origin[:2], point[:2]) <= self.rule['radius_cm']
                and region(self.fire.arena, point, 0) is not None)

    def poll_damage(self, event, record, at):
        if not self.prints:
            return []
        trail = event['trail']
        due = max(trail['ready_ms'], self.ready_ms)
        if self.m.at_ms(at) < due:
            return []
        sample = record['sample']
        if air_facts(dict(scope=self.m.bound_scope), sample).get('original_native_is_air') is True:
            return []
        point = (*sample['physical_position'], sample['position'][3])
        sampled_ms = self.m.at_ms(record['received_at'])
        contacts = [n for n in self.prints.values() if sampled_ms >= n['born_ms'] and self.contact(n, point)]
        if not contacts:
            return []
        node = min(contacts, key=lambda n: math.dist(n['physical'][:2], point[:2]))
        from native_dungeon_zhangjing import ZhangHit
        damage = max(1, self.r.store.state.powers[0][1] * self.rule['damage_percent'] // 100)
        source = node['actor']
        return self.m.issue_hit(ZhangHit(self.m, self.m.saved['serial'], (source,), point, damage,
            skill_id=self.rule['contact_skill'], source_actor=source, at=at,
            token=self.m.token, round=self.m.saved['round'],
            kind='horse_fire', schedule_ms=due, origin=node['physical'], origin_wire=node['wire'],
            cycle=event['wave'], environment_note='樱桃足迹使用本地触地伤害。'))

    def owns(self, node, event):
        return (event is not None and event['phase'] == 'ring' and 'trail' in event and node is not None
                and self.prints.get(node.get('key')) is node and any((p['wave'], p['slot']) == node['key']
                    and location(p['ground']) == (node['physical'], node['wire']) for p in event['trail']['prints']))

    def validate_hit(self, hit):
        event = self.fire.saved
        if (not self.owns(hit.source, event) or hit.cycle != event['wave'] or hit.skill_id != self.rule['contact_skill']
                or hit.schedule_ms != max(event['trail']['ready_ms'], self.ready_ms)
                or self.m.at_ms(hit.at) < hit.schedule_ms or not self.contact(hit.source, hit.position)):
            raise ValueError('樱桃足迹来袭来源、时刻或接触位置不符')
