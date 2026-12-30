"""薛无眉传能、燕二打断与挑战破球；调度补值见独立LOCAL资料。"""
from dataclasses import replace
import native_xuewumei_protection as protection
from functools import lru_cache
from pathlib import Path
import copy
import json
import math
import time

from native_dungeon_units import target, position as npc_position
from native_dungeon_packets import _npc_ground_path, build_npc_walk_speed
from skill_protocol import build_cast_visual_probe


@lru_cache(maxsize=1)
def resources():
    return json.loads((Path(__file__).parent / 'static/dungeons/juezhi_xuewumei_p2.json').read_bytes())


def validate_saved(value):
    if value is None:
        return
    if value['mode'] not in ('setup', 'collect', 'interrupt', 'weak', 'closed'):
        raise ValueError('薛无眉P2模式无效')
    for name in ('cycle', 'carried', 'energy', 'arrows', 'generated', 'spawned'):
        if type(value[name]) is not int or value[name] < 0:
            raise ValueError('薛无眉P2计数无效：' + name)
    if (value['carried'] > resources()['local']['carry_capacity']
            or value['energy'] > value['required']
            or not value['arrows'] <= value['generated'] <= resources()['document']['total_arrows']
            or value['spawned'] > resources()['document']['platform_count']):
        raise ValueError('薛无眉P2库存或累计越界')
    if len(value['actors']) != len(set(value['actors'])):
        raise ValueError('薛无眉P2单位重复')
    shield = value['protection']
    if not 0 <= shield['stacks'] <= 5 or shield['until'] < 0:
        raise ValueError('薛无眉保护能量状态无效')
    hole = shield['hole']
    if hole is not None and (hole['status'] not in ('active', 'broken', 'expired', 'cancelled')
            or hole['status'] == 'active' and hole['actor'] not in value['actors']):
        raise ValueError('薛无眉法阵缺少有效单位登记')
    if len(value['balls']) != len({b['index'] for b in value['balls']}):
        raise ValueError('薛无眉P2球序重复')
    for ball in value['balls']:
        if ball['status'] not in ('flying', 'broken', 'missed', 'cancelled'):
            raise ValueError('薛无眉P2球状态无效')
        if ball['status'] == 'flying' and ball['actor'] not in value['actors']:
            raise ValueError('薛无眉P2飞球缺少已登记单位')


def new_state(map_id, at_ms):
    return dict(mode='setup', cycle=1, entered_ms=at_ms, started_ms=None,
                required=resources()['document']['energy'][str(map_id)], carried=0, energy=0,
                next_energy_ms=None, arrows=0, generated=0, next_arrow_ms=None,
                spawned=0, next_ball_ms=None, actors=[], yue=None, yan=None, platforms=[], balls=[],
                full_cast_ms=None, full_due_ms=None, full_started=False, interrupt_ms=None,
                weak_until_ms=None, ground={}, protection=protection.initial(at_ms))


class XueP2:
    def __init__(self, mechanic):
        self.m = mechanic
        self.r = mechanic.r
        self.query = None
        self.retry_at = 0.
        self.command = None
        self.command_cycle = None

    @property
    def saved(self):
        return self.m.saved['p2']

    @property
    def challenge(self):
        return self.r.context['map_id'] == 11621

    def prepare_enter(self, draft, at):
        state = draft.travel['instance']['xuewumei']
        state.update(phase='p2', transition_ms=self.m.at_ms(at),
                     p2=new_state(draft.travel['instance']['map_id'], self.m.at_ms(at)))

    def project(self, combatant):
        if combatant.actor_id == self.m.boss['actor']:
            value = self.saved
            from native_career_action_read import now as action_now
            weak = value['mode'] == 'weak' and action_now(self.r) < value['weak_until_ms'] / 1000
            floor = math.ceil(combatant.max_hp * .70) if weak else combatant.hp
            return replace(combatant, hp_floor=floor)
        if combatant.actor_id in self.saved['actors']:
            return replace(combatant, enemy=False, hp_floor=combatant.hp)
        return combatant

    def prepare_stage(self, draft):
        state = draft.travel['instance']['xuewumei']
        value = state['p2']
        if state['phase'] != 'p2' or value is None:
            return
        if draft.powers[0][0] <= 0:
            self.close_draft(draft)
            return
        hp, maximum = draft.travel['instance']['hp'][str(self.m.boss['actor'])]
        if value['mode'] == 'weak' and hp * 100 <= maximum * 70:
            self.close_draft(draft)
            state.update(phase='p3_pending', transition_ms=self.m.at_ms())

    def close_draft(self, draft):
        protection.close(self, draft)
        value = draft.travel['instance']['xuewumei']['p2']
        self.m.retire_nodes(draft, value['actors'])
        for ball in value['balls']:
            if ball['status'] == 'flying':
                ball['status'] = 'cancelled'
        value.update(mode='closed', actors=[], carried=0, arrows=0, platforms=[], yue=None, yan=None)

    def begin_cycle(self, value, now):
        local = resources()['local']
        value.update(mode='collect', started_ms=now, carried=0, energy=0,
                     next_energy_ms=now + local['energy_interval_ms'], arrows=0, generated=0,
                     next_arrow_ms=now + 1000, spawned=0, next_ball_ms=now + local['first_ball_ms'],
                     balls=[], full_cast_ms=now + local['first_fullscreen_ms'],
                     full_due_ms=now + local['first_fullscreen_ms'] + local['fullscreen_cast_ms'],
                     full_started=False, interrupt_ms=None, weak_until_ms=None,
                     protection=protection.initial(now))

    def restart_draft(self, draft, at):
        protection.close(self, draft)
        value = draft.travel['instance']['xuewumei']['p2']
        actors = [b['actor'] for b in value['balls'] if b['status'] == 'flying']
        if value['yan'] is not None:
            actors.append(value['yan'])
        self.m.retire_nodes(draft, actors)
        value['actors'] = [a for a in value['actors'] if a not in actors]
        value['yan'] = None
        value['cycle'] += 1
        self.begin_cycle(value, self.m.at_ms(at))

    def ground_points(self):
        layer = self.m.boss['wire'][3]
        rows = resources()['placements'][str(self.r.context['map_id'])]
        points = [dict(key='npc:' + row['InstanceID'], x=int(row['PosX']), y=int(row['PosY']), layer=layer)
                  for row in rows if self.challenge or int(row['NPCID']) != 20252421]
        if self.challenge:
            boss = self.m.boss['spawn_physical']
            platforms = [r for r in rows if int(r['NPCID']) == 20252421]
            for i, row in enumerate(platforms):
                start = (int(row['PosX']), int(row['PosY']))
                for j in range(4):
                    points.append(dict(key=f'ball:{i}:{j}',
                        x=round(start[0] + (boss[0] - start[0]) * j / 3),
                        y=round(start[1] + (boss[1] - start[1]) * j / 3), layer=layer))
        points.append(protection.ground_point(self, rows))
        return points

    def initialize(self):
        if self.query is None:
            if self.r.clock() < self.retry_at:
                return []
            points = self.ground_points()
            ticket = self.r.terrain.request(self.r.scene, self.r.mall.actor, self.r.context['map_id'],
                                            points, round(self.m.boss['wire'][2]))
            if ticket is not None:
                self.query = dict(ticket=ticket, points=points, until=time.monotonic() + 5.)
            return []
        query = self.query
        reply = self.r.terrain.take(query['ticket'])
        if reply is None and time.monotonic() < query['until']:
            return []
        self.query = None
        if reply is None:
            self.r.terrain.cancel_height(query['ticket'])
        if reply is None or reply.get('timeout'):
            self.retry_at = self.r.clock() + 1.
            return []
        if reply['scene'] != self.r.scene:
            raise ValueError('薛无眉P2地形来自其他场景')
        answers = {row['key']: row for row in reply['points'] if row['ok']}
        if len(answers) != len(query['points']):
            self.retry_at = self.r.clock() + 1.
            return []
        ground = {}
        for point in query['points']:
            row = answers[point['key']]
            if ((row['x'], row['y']) != (point['x'], point['y'])
                    or not all(math.isfinite(row[k]) for k in ('physical_z', 'wire_z'))
                    or not 0 <= round(row['wire_z']) < 2**24):
                raise ValueError('薛无眉P2地形坐标无效')
            ground[point['key']] = dict(physical=[row['x'], row['y'], row['physical_z'], point['layer']],
                                        wire=[row['x'], row['y'], round(row['wire_z']), point['layer']],
                                        z_factor=row['z_factor'])
        nodes = []
        now = self.m.at_ms()

        def change(draft):
            value = draft.travel['instance']['xuewumei']['p2']
            value['ground'] = ground
            rows = resources()['placements'][str(self.r.context['map_id'])]
            for row in rows:
                template = int(row['NPCID'])
                if template == 20252410 or template == 20252421 and not self.challenge:
                    continue
                point = ground['npc:' + row['InstanceID']]
                node = self.prepare_node(draft, template, point, 'placement:' + row['InstanceID'])
                nodes.append(node)
                value['actors'].append(node['actor'])
                if template == 20252413:
                    value['yue'] = node['actor']
                else:
                    value['platforms'].append(node['actor'])
            self.begin_cycle(value, now)

        def install():
            return [packet for node in nodes for packet in self.m.install_node(node)] + self.r._notice(
                '收集能量并贴近越九九传递。' + ('站上紫台可射击轮回之眸。' if self.challenge else ''))

        return self.m.marker('p2_ready', change, install)

    def prepare_node(self, draft, template, point, label):
        return self.m.prepare_node(draft, template=template, physical=tuple(point['physical']),
            wire=tuple(point['wire']), label=label, attributes=resources()['npcs'][str(template)]['attributes'])

    def spawn_ball(self):
        value = self.saved
        index, cycle = value['spawned'], value['cycle']
        local = resources()['local']
        height = local['sphere_height_cm']
        points = [value['ground'][f'ball:{index}:{j}'] for j in range(4)]
        path = tuple((p['physical'][0], p['physical'][1], p['physical'][2] + height, p['physical'][3]) for p in points)
        wires = tuple((p['wire'][0], p['wire'][1], p['wire'][2] + round(height / p['z_factor']), p['wire'][3]) for p in points)
        lengths = tuple(math.dist(a[:3], b[:3]) for a, b in zip(path, path[1:]))
        seconds = local['ball_flight_ms'] / 1000
        speed = round(sum(lengths) / seconds)
        if not 1 <= speed <= 65535 or any(not 0 <= w[2] < 2**24 for w in wires):
            raise ValueError('薛无眉飞球路径超出原包坐标或速度范围')
        facing = math.atan2(path[-1][1] - path[0][1], path[-1][0] - path[0][0])
        prepared = []
        at = self.r.clock()

        def change(draft):
            state = draft.travel['instance']['xuewumei']['p2']
            node = self.prepare_node(draft, 20252422, dict(physical=path[0], wire=wires[0]), f'ball:{cycle}:{index}')
            prepared.append(node)
            state['actors'].append(node['actor'])
            state['balls'].append(dict(index=index, actor=node['actor'], status='flying',
                                       start_ms=self.m.at_ms(at), end_ms=self.m.at_ms(at) + local['ball_flight_ms']))
            state['spawned'] += 1
            state['next_ball_ms'] += local['ball_interval_ms']

        def install():
            node = prepared[0]
            packets = self.m.install_node(node)
            node.update(step=dict(begin=at, end_at=at + seconds, path=path, wires=wires, lengths=lengths),
                        walk_speed=speed, owned_facing_radians=facing)
            return packets + [build_npc_walk_speed(node['actor'], speed),
                              _npc_ground_path(node['actor'], wires, facing, speed=speed)]

        return self.m.marker('p2_ball_spawn', change, install)

    def near(self, point, node, radius, height):
        location = npc_position(node, self.r.clock())[0]
        return (point[3] == location[3] and math.dist(point[:2], location[:2]) <= radius
                and abs(point[2] - location[2]) <= height)

    def on_platform(self, point):
        local = resources()['local']
        return any(self.near(point, target(self.r, actor), local['platform_radius_cm'], local['platform_height_cm'])
                   for actor in self.saved['platforms'])

    def finish_command(self, command, status, message):
        portal = self.r.c.portal
        with portal.lock:
            portal.seen[command['command_id']] = status
            portal.last_result = dict(command_id=command['command_id'], status=status, message=message)
        self.r.emit('xuewumei_portal_result', command_id=command['command_id'], status=status)

    def enqueue(self, command):
        if (self.command is not None or self.m.pending is not None or self.m.saved['phase'] != 'p2'
                or self.saved['mode'] != 'collect' or command['mechanic_token'] != self.m.token
                or command['mechanic_round'] != self.m.saved['round']):
            raise ValueError('薛无眉机关轮次变化或正在等待本人提交')
        self.command = copy.deepcopy(command)
        self.command_cycle = self.saved['cycle']

    def command_poll(self):
        command = self.command
        sample = self.r._sample()
        if sample is None:
            return []
        point, _wire = sample
        state, local = self.saved, resources()['local']
        operation = command['operation']
        if operation == 'xue_protect':
            return protection.command(self, command, point)
        error = None
        ball = None
        if state['mode'] != 'collect' or state['cycle'] != self.command_cycle:
            error = '阶段已变化，请等待下一轮机关。'
        elif operation == 'xue_transfer':
            if state['carried'] <= 0 or not self.near(point, target(self.r, state['yue']),
                                                    local['transfer_radius_cm'], local['transfer_height_cm']):
                error = '请携带能量靠近越九九。'
        elif operation.startswith('xue_shoot:'):
            suffix = operation.removeprefix('xue_shoot:')
            ball = next((b for b in state['balls'] if str(b['index']) == suffix and b['status'] == 'flying'), None)
            if (ball is None or state['arrows'] == 0 or not self.on_platform(point)
                    or self.r.clock() >= ball['end_ms'] / 1000):
                error = '请站上紫台，用现有箭支射击仍在飞行的球。'
            elif not self.near(point, target(self.r, ball['actor']), local['shot_range_cm'], 2000):
                error = '目标不在射程或同一层。'
        else:
            error = '未知薛无眉机关操作。'
        if error is not None:
            self.finish_command(command, 'rejected', error)
            self.command = None
            self.command_cycle = None
            return []
        nodes = []
        now = self.m.at_ms()

        def change(draft):
            value = draft.travel['instance']['xuewumei']['p2']
            if operation == 'xue_transfer':
                amount = min(value['carried'], value['required'] - value['energy'])
                value['carried'] -= amount
                value['energy'] += amount
                if value['energy'] == value['required']:
                    row = next(p for p in resources()['placements'][str(self.r.context['map_id'])]
                               if int(p['NPCID']) == 20252410)
                    node = self.prepare_node(draft, 20252410, value['ground']['npc:' + row['InstanceID']],
                                             'yan:' + str(value['cycle']))
                    nodes.append(node)
                    value['actors'].append(node['actor'])
                    value.update(mode='interrupt', yan=node['actor'], interrupt_ms=now + resources()['original']['yan_cast_ms'])
            else:
                value['arrows'] -= 1
                selected = next(b for b in value['balls'] if b['index'] == ball['index'])
                selected['status'] = 'broken'
                self.m.retire_nodes(draft, [ball['actor']])
                value['actors'].remove(ball['actor'])

        def install():
            packets = [p for node in nodes for p in self.m.install_node(node)]
            self.finish_command(command, 'executed', '能量已传递。' if operation == 'xue_transfer' else '轮回之眸已击破。')
            self.command = None
            self.command_cycle = None
            if nodes:
                direction = math.atan2(self.m.boss['physical'][1] - nodes[0]['physical'][1],
                                       self.m.boss['physical'][0] - nodes[0]['physical'][0])
                packets.append(build_cast_visual_probe(235980, nodes[0]['actor'], self.r.flow,
                                                       routine=0x21, caster_direction=direction))
                packets.extend(self.r._notice('能量已满，燕二开始天龙扑月，2秒后打断。'))
            return packets

        return self.m.marker('p2_command:' + command['command_id'], change, install)

    def interrupt(self, due_ms):

        def change(draft):
            protection.close(self, draft)
            value = draft.travel['instance']['xuewumei']['p2']
            actors = []
            for ball in value['balls']:
                if ball['status'] == 'flying':
                    ball['status'] = 'cancelled'
                    actors.append(ball['actor'])
            self.m.retire_nodes(draft, actors)
            value['actors'] = [a for a in value['actors'] if a not in actors]
            value.update(mode='weak', weak_until_ms=due_ms + resources()['document']['weak_seconds'] * 1000,
                         full_started=False, full_cast_ms=None, full_due_ms=None, carried=0, arrows=0)

        return self.m.marker('p2_interrupt', change, lambda: self.r._notice('燕二已打断，薛无眉虚弱15秒。'))

    def prepare_hit(self, draft, hit, plan):
        value = draft.travel['instance']['xuewumei']['p2']
        if hit.kind == 'p2_blackhole':
            protection.prepare_hit(self, draft, hit)
        elif hit.kind == 'p2_ball':
            ball = next(b for b in value['balls'] if b['actor'] == hit.source_actor)
            ball['status'] = 'missed'
            self.m.retire_nodes(draft, [ball['actor']])
            value['actors'].remove(ball['actor'])
        elif hit.kind == 'p2_fullscreen':
            if not plan['killed']:
                self.restart_draft(draft, value['full_due_ms'] / 1000)
        else:
            raise ValueError('未知薛无眉P2来袭')

    def incoming(self, kind, source, damage):
        sample = self.r._sample()
        if sample is None:
            return []
        at = self.r.clock()
        origin = npc_position(source, at)[0]
        skill = resources()['local']['hit_carriers'][kind]
        return self.m.issue_hit(kind=kind, channel='p2', skill_id=skill, key=str(source['actor']),
            position=sample[0], origin=origin, direction=0., connected=sample[0][3] == origin[3],
            damage=damage, source=source, at=at)

    def poll(self):
        value = self.saved
        if value['mode'] == 'setup':
            return self.initialize()
        if value['mode'] == 'closed':
            return []
        now = self.r.clock()
        now_ms = self.m.at_ms(now)
        if self.command is not None and (value['mode'] != 'collect' or value['cycle'] != self.command_cycle):
            self.finish_command(self.command, 'rejected', '能量轮次已变化。')
            self.command = self.command_cycle = None
        if value['mode'] == 'weak':
            if now >= value['weak_until_ms'] / 1000:
                ended_at = value['weak_until_ms'] / 1000
                return self.m.marker('p2_weak_end', lambda d: self.restart_draft(d, ended_at),
                                     lambda: self.r._notice('虚弱结束，重新收集能量。'))
            return []
        # 已登记截止按时间结算。同刻全屏、球、打断依次优先，均先于机关命令。
        deadlines = [(value['full_due_ms'], 0, 'p2_fullscreen', self.m.boss['actor'])]
        deadlines.extend((ball['end_ms'], 1, 'p2_ball', ball['actor'])
                         for ball in value['balls'] if ball['status'] == 'flying')
        if value['mode'] == 'interrupt':
            deadlines.append((value['interrupt_ms'], 2, 'p2_interrupt', value['yan']))
        deadlines.extend(protection.deadlines(self))
        due_ms, _priority, kind, actor = min(deadlines)
        if now >= due_ms / 1000:
            if kind in ('p2_blackhole', 'p2_protection_end'):
                return protection.tick(self, kind)
            if kind == 'p2_interrupt':
                return self.interrupt(due_ms)
            damage = (math.ceil(self.r.store.state.powers[0][1] * resources()['local']['fullscreen_max_hp_ratio'])
                      if kind == 'p2_fullscreen' else resources()['local']['missed_ball_damage'])
            return self.incoming(kind, target(self.r, actor), damage)
        if value['mode'] == 'collect' and not value['protection']['spawned']:
            return protection.spawn(self)
        if self.command is not None:
            return self.command_poll()
        if value['mode'] == 'interrupt':
            return []
        if now >= value['full_cast_ms'] / 1000 and not value['full_started']:
            return self.m.marker('p2_fullscreen_cast',
                lambda d: d.travel['instance']['xuewumei']['p2'].update(full_started=True),
                lambda: self.r._notice('薛无眉开始全屏读条，6秒后落下。'))
        if now >= value['next_energy_ms'] / 1000:
            local = resources()['local']
            ticks = (now_ms - value['next_energy_ms']) // local['energy_interval_ms'] + 1

            def energy(draft):
                s = draft.travel['instance']['xuewumei']['p2']
                s['carried'] = min(local['carry_capacity'], s['carried'] + ticks * local['energy_per_tick'])
                s['next_energy_ms'] += ticks * local['energy_interval_ms']

            return self.m.marker('p2_energy', energy)
        if self.challenge and value['generated'] < resources()['document']['total_arrows'] and now >= value['next_arrow_ms'] / 1000:
            count = min((now_ms - value['next_arrow_ms']) // 1000 + 1, resources()['document']['total_arrows'] - value['generated'])

            def arrows(draft):
                s = draft.travel['instance']['xuewumei']['p2']
                s.update(arrows=s['arrows'] + count, generated=s['generated'] + count,
                         next_arrow_ms=s['next_arrow_ms'] + count * 1000)

            return self.m.marker('p2_arrows', arrows)
        if self.challenge and value['spawned'] < resources()['document']['platform_count'] and now >= value['next_ball_ms'] / 1000:
            return self.spawn_ball()
        return []

    def snapshot(self):
        value = self.saved
        sample = self.r._sample()
        active = sample is not None and value['mode'] == 'collect' and self.m.pending is None and self.command is None
        operations = []
        local = resources()['local']
        near_yue = active and self.near(sample[0], target(self.r, value['yue']),
                                        local['transfer_radius_cm'], local['transfer_height_cm'])
        operations.append(dict(id='xue_transfer', label='传递能量', enabled=bool(near_yue and value['carried'])))
        operations.append(protection.operation(self, None if sample is None else sample[0], active))
        on_platform = active and self.challenge and self.on_platform(sample[0])
        for ball in value['balls']:
            if ball['status'] != 'flying':
                continue
            in_range = on_platform and self.near(sample[0], target(self.r, ball['actor']), local['shot_range_cm'], 2000)
            operations.append(dict(id='xue_shoot:' + str(ball['index']), label='射击轮回之眸 ' + str(ball['index'] + 1),
                                   enabled=bool(in_range and value['arrows'] and self.r.clock() < ball['end_ms'] / 1000)))
        label = {'setup': '场地准备中', 'collect': '收集能量', 'interrupt': '燕二正在打断', 'weak': '虚弱输出', 'closed': '阶段结束'}[value['mode']]
        text = f"{label} · 携带 {value['carried']}/{local['carry_capacity']} · 已传 {value['energy']}/{value['required']}"
        shield = value['protection']
        stacks = shield['stacks'] if protection.covered(self, self.r.clock()) else 0
        text += f" · 保护 {stacks}层"
        if self.challenge:
            text += f" · 箭支 {value['arrows']}（已生成 {value['generated']}/15）"
        if value['mode'] == 'weak':
            text += f" · 剩余 {max(0, value['weak_until_ms'] - self.m.at_ms()) / 1000:.1f}秒"
        return dict(title='薛无眉 · 能量与天龙扑月', text=text, token=self.m.token,
                    round=self.m.saved['round'], operations=operations, local_rules=True)

    def cleanup(self):
        if self.query is not None:
            self.r.terrain.cancel_height(self.query['ticket'])
            self.query = None
        if self.command is not None:
            self.finish_command(self.command, 'rejected', '场次或阶段已结束。')
            self.command = None
            self.command_cycle = None
        return []
