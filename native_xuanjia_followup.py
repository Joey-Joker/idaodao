"""玄甲单人步兵/骑兵。持久状态和提交均归唯一XuanJia owner。"""
import copy
import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path
import time

from native_all_dungeon_attacks import inside_npc_shape
from native_dungeon_packets import _npc_ground_path, build_npc_stop, build_npc_walk_speed
from native_dungeon_units import position as npc_position
from npc_protocol import NpcSpawn, build_npc_spawn, build_npc_leave
from native_dungeon_packets import build_unit_powers
from skill_protocol import build_cast_visual_probe


@lru_cache(maxsize=1)
def resources():
    return json.loads((Path(__file__).parent / 'static/dungeons/kuishan_xuanjia_followup.json').read_bytes())


def retire(draft, value):
    if value is None:
        return
    context = draft.travel['instance']
    for actor in value['actors']:
        context['hp'].pop(str(actor), None)
    context['dead'] = [actor for actor in context['dead'] if actor not in value['actors']]
    value.update(actors=[], ground=[], aim=None)


def validate_saved(value, state, context):
    if value is None:
        if state['phase'] not in ('p1', 'failure_pending', 'closed'):
            raise ValueError('玄甲后续阶段缺少持久状态')
        return
    fields = {'stage', 'mode', 'entered_at', 'due', 'batch_at', 'cycle', 'index',
              'countdown', 'aim', 'ground', 'actors', 'marked_at'}
    if type(value) is not dict or set(value) != fields:
        raise ValueError('玄甲后续持久字段不符')
    stage, mode = value['stage'], value['mode']
    if stage not in ('p2', 'p3', 'final') or mode not in ('waiting', 'countdown', 'mark', 'ground', 'impact', 'done', 'closed'):
        raise ValueError('玄甲后续阶段/调度不符')
    allowed = dict(p2=('waiting','ground','impact','closed'),
        p3=('countdown','mark','ground','impact','done','closed'), final=('done','closed'))
    if mode not in allowed[stage] or (mode == 'closed') != (state['phase'] == 'closed'):
        raise ValueError('玄甲阶段与调度身份不符')
    if state['phase'] != 'closed' and stage != state['phase']:
        raise ValueError('玄甲后续阶段与owner不符')
    for name in ('entered_at', 'due', 'batch_at', 'marked_at'):
        at = value[name]
        if at is None and name in ('due', 'marked_at'):
            continue
        if type(at) not in (int, float) or not math.isfinite(at) or at < 0:
            raise ValueError('玄甲后续时刻不符 ' + name)
    for name, limit in (('cycle', 1000), ('index', 4), ('countdown', 4)):
        if type(value[name]) is not int or not 0 <= value[name] <= limit:
            raise ValueError('玄甲后续计数不符 ' + name)
    if stage == 'p2' and (value['index'] > 2 or value['countdown']):
        raise ValueError('玄甲步兵圈计数不符')
    if stage == 'p3' and mode == 'done' and value['index'] != 4:
        raise ValueError('玄甲骑兵未完成四轮')
    if stage == 'p3' and mode in ('mark','ground','impact') and value['countdown'] != 4:
        raise ValueError('玄甲骑兵尚未完成倒计时')
    if stage == 'final' and mode not in ('done', 'closed'):
        raise ValueError('玄甲终战调度不符')
    if (mode in ('done', 'closed')) != (value['due'] is None):
        raise ValueError('玄甲完成状态与期限不符')

    def point(row, *, wire=False):
        if (type(row) is not list or len(row) != 4
                or any(type(v) not in (int, float) or not math.isfinite(v) or abs(v) > 2**31-1 for v in row[:3])
                or type(row[3]) is not int or not 0 <= row[3] < 256
                or wire and (any(type(v) is not int for v in row) or not 0 <= row[2] < 2**24)):
            raise ValueError('玄甲后续物理/线坐标不符')

    aim = value['aim']
    if aim is not None:
        if type(aim) is not dict or set(aim) != {'physical', 'wire'}:
            raise ValueError('玄甲锁点字段不符')
        point(aim['physical'])
        point(aim['wire'], wire=True)
        if aim['physical'][3] != aim['wire'][3] or aim['physical'][:2] != aim['wire'][:2]:
            raise ValueError('玄甲锁点坐标身份不符')
    actors, ground = value['actors'], value['ground']
    if (type(actors) is not list or any(type(a) is not int or not 0 < a < 2**64 for a in actors)
            or len(set(actors)) != len(actors) or type(ground) is not list):
        raise ValueError('玄甲来源列表不符')
    if mode == 'impact':
        expected = 1 if stage == 'p2' else 8
        if len(actors) != expected or len(ground) != expected or aim is None or value['marked_at'] is None:
            raise ValueError('玄甲待命中缺少锁点/原来源')
        template = resources()['local']['p2_template' if stage == 'p2' else 'p3_template']
        hp = int(resources()['npcs'][str(template)]['attributes']['nMAX_HP'])
        for actor in actors:
            if context['hp'].get(str(actor)) != [hp, hp] or actor in context['dead']:
                raise ValueError('玄甲来源与持久血池不符')
    elif actors or ground or (mode == 'ground') != (aim is not None):
        raise ValueError('玄甲调度与来源存留不符')
    if mode == 'ground' and value['marked_at'] is None:
        raise ValueError('玄甲地形准备缺少锁点时刻')
    for row in ground:
        if type(row) is not dict or set(row) != {'path', 'wires', 'direction'}:
            raise ValueError('玄甲地形字段不符')
        length = 1 if stage == 'p2' else 4
        if (type(row['path']) is not list or type(row['wires']) is not list
                or len(row['path']) != length or len(row['wires']) != length
                or type(row['direction']) not in (int, float) or not math.isfinite(row['direction'])):
            raise ValueError('玄甲路径长度或方向不符')
        for physical, wire in zip(row['path'], row['wires']):
            point(physical)
            point(wire, wire=True)
            if physical[:2] != wire[:2] or physical[3] != wire[3]:
                raise ValueError('玄甲路径物理/线坐标身份不符')


class XuanjiaFollowup:
    def __init__(self, owner):
        self.m, self.r = owner, owner.r
        self.nodes = {}
        self.retired = {}
        self.query = None
        self.retry_at = 0.
        self.motion_end = None

    @property
    def saved(self):
        return self.m.saved['followup']

    def prepare_enter(self, draft, stage, at):
        state = draft.travel['instance']['xuanjia']
        retire(draft, state['followup'])
        p2 = stage == 'p2'
        state.update(phase=stage, transition_at=at, next_attack=None,
            followup=dict(stage=stage, mode='waiting' if p2 else 'countdown', entered_at=at,
                due=at + (resources()['local']['p2_first_mark_seconds'] if p2 else 0.),
                batch_at=at, cycle=0, index=0, countdown=0, aim=None, ground=[], actors=[], marked_at=None))

    def prepare_stage(self, draft, at):
        state = draft.travel['instance']['xuanjia']
        value = state['followup']
        hp, maximum = draft.travel['instance']['hp'][str(self.m.boss['actor'])]
        if state['phase'] == 'p2' and hp * 100 < maximum * 60:
            self.prepare_enter(draft, 'p3', at)
        elif state['phase'] == 'p3' and value['mode'] == 'done' and hp <= math.ceil(maximum * .4):
            state.update(phase='final', transition_at=at,
                next_attack=at + resources()['local']['terminal_attack_interval_seconds'])
            value.update(stage='final')

    def prepare_close(self, draft):
        value = draft.travel['instance']['xuanjia']['followup']
        if value is not None:
            retire(draft, value)
            value.update(mode='closed', due=None)

    def prepare_hit(self, hit, draft):
        state = draft.travel['instance']['xuanjia']
        value = state['followup']
        retire(draft, value)
        if hit.kind == 'infantry':
            if value['index'] < 2:
                value.update(index=value['index'] + 1, mode='waiting',
                    due=hit.at + resources()['local']['p2_next_mark_after_hit_seconds'])
            else:
                value.update(index=0, cycle=value['cycle'] + 1, mode='waiting',
                    due=max(hit.at, value['batch_at'] + resources()['document']['p2_batch_seconds']))
        else:
            value['index'] += 1
            if value['index'] == resources()['document']['p3_rounds']:
                value.update(mode='done', due=None)
                state['next_attack'] = hit.at + resources()['local']['terminal_attack_interval_seconds']
            else:
                value.update(mode='countdown', countdown=0,
                    due=hit.at + resources()['local']['p3_between_rounds_seconds'])

    def validate_hit(self, hit):
        value = self.saved
        expected = 'infantry' if self.m.saved['phase'] == 'p2' else 'cavalry'
        if (value is None or value['mode'] != 'impact' or hit.kind != expected
                or tuple(value['actors']) != hit.actors or hit.source_actor not in value['actors']
                or self.nodes.get(hit.source_actor) is not hit.source or hit.source['hp'][0] <= 0
                or tuple(value['ground'][value['actors'].index(hit.source_actor)]['path'][0]) != hit.origin):
            raise ValueError('玄甲后续来袭来源/锁点已变化')

    def marker(self, kind, prepare, install=lambda: []):
        draft = copy.deepcopy(self.r.store.state)
        prepare(draft)
        state = draft.travel['instance']['xuanjia']
        receipt = f'xuanjia:{self.m.token}:{state["round"]}:{state["serial"]}:{kind}'
        draft.travel['instance']['casts'].append(receipt)
        state['serial'] += 1
        self.m.prepare_stage(draft)

        def finish():
            self.r._commit(draft)
            packets = install()
            self.r.emit('xuanjia_followup_marker', kind=kind, at=self.r.clock(),
                receipt=receipt, state=copy.deepcopy(self.saved))
            return packets

        return self.m.seal(draft, finish, kind=kind)

    def lock(self, point, wire):
        at = self.r.clock()
        # 采样位置保留物理高度；原路径线坐标仅使用整数XY。
        physical = [round(point[0]), round(point[1]), point[2], point[3]]
        wire = [physical[0], physical[1], round(wire[2]), point[3]]

        def prepare(draft):
            value = draft.travel['instance']['xuanjia']['followup']
            value.update(mode='ground', marked_at=at, due=at + 1.,
                aim=dict(physical=physical, wire=wire))
            if value['stage'] == 'p2' and value['index'] == 0:
                value['batch_at'] = at

        return self.marker('infantry_lock' if self.m.saved['phase'] == 'p2' else 'cavalry_lock', prepare)

    def ground(self):
        now = self.r.clock()
        value = self.saved
        p2 = value['stage'] == 'p2'
        if self.query is None:
            if now < self.retry_at:
                return []
            origin = value['aim']['physical']
            length = resources()['local']['p3_motion_distance_cm']
            points = []
            for ray in range(1 if p2 else 8):
                direction = math.tau * ray / 8
                for index in range(1 if p2 else 4):
                    points.append(dict(key=f'xuanjia:{self.m.token}:{self.m.saved["serial"]}:{ray}:{index}',
                        x=round(origin[0] + math.cos(direction) * length * index / 3),
                        y=round(origin[1] + math.sin(direction) * length * index / 3), layer=origin[3]))
            ticket = self.r.terrain.request(self.r.scene, self.r.mall.actor, self.r.context['map_id'],
                points, value['aim']['wire'][2])
            if ticket is not None:
                self.query = dict(ticket=ticket, points=points, deadline=time.monotonic()+5.)
            return []
        query = self.query
        reply = self.r.terrain.take(query['ticket'])
        if reply is None and time.monotonic() < query['deadline']:
            return []
        self.query = None
        if reply is None:
            self.r.terrain.cancel_height(query['ticket'])
        if reply is None or reply.get('timeout'):
            self.retry_at = now + 1.
            return []
        if reply['scene'] != self.r.scene:
            raise ValueError('玄甲地形回包场景不符')
        answers = {row['key']:row for row in reply['points'] if row['ok']}
        if set(answers) != {p['key'] for p in query['points']}:
            self.retry_at = now + 1.
            return []
        ground = []
        count = 1 if p2 else 4
        for offset in range(0, len(query['points']), count):
            path, wires = [], []
            for point in query['points'][offset:offset+count]:
                row = answers[point['key']]
                if ((row['x'], row['y'], row.get('layer', point['layer'])) != (point['x'], point['y'], point['layer'])
                        or not all(type(row[k]) in (int, float) and math.isfinite(row[k]) for k in ('physical_z', 'wire_z'))
                        or not 0 <= round(row['wire_z']) < 2**24):
                    raise ValueError('玄甲地形回包坐标不符')
                path.append([point['x'], point['y'], row['physical_z'], point['layer']])
                wires.append([point['x'], point['y'], round(row['wire_z']), point['layer']])
            ground.append(dict(path=path, wires=wires, direction=math.tau * (offset//count) / 8))
        nodes = []
        template = resources()['local']['p2_template' if p2 else 'p3_template']

        def prepare(draft):
            target = draft.travel['instance']['xuanjia']['followup']
            target.update(mode='impact', ground=copy.deepcopy(ground))
            if not p2:
                target.update(marked_at=now, due=now+resources()['document']['p3_impact_after_mark_seconds'])
            for index, row in enumerate(ground):
                nodes.append(self.prepare_node(draft, template, row, index))
            target['actors'] = [node['actor'] for node in nodes]

        paths = []
        if not p2:
            for row in ground:
                lengths = tuple(math.dist(a[:3], b[:3]) for a, b in zip(row['path'], row['path'][1:]))
                distance = sum(lengths)
                speed = round(distance / resources()['local']['p3_motion_seconds'])
                if not 1 <= speed <= 65535:
                    raise ValueError('玄甲骑兵地形速度超出原uint16路径契约')
                paths.append((lengths, distance, speed))

        def install():
            packets, started_at = [], self.r.clock()
            self.motion_end = None
            for index, node in enumerate(nodes):
                packets.extend(self.install_node(node))
                skill = 239225 if p2 else 239209
                packets.append(build_cast_visual_probe(skill, node['actor'], self.r.flow,
                    routine=0x21, caster_direction=ground[index]['direction']))
                if not p2:
                    row = ground[index]
                    lengths, distance, speed = paths[index]
                    node['step'] = dict(begin=started_at, end_at=started_at+distance/speed,
                        path=tuple(tuple(p) for p in row['path']), wires=tuple(tuple(p) for p in row['wires']), lengths=lengths)
                    node['walk_speed'] = speed
                    packets.extend([build_npc_walk_speed(node['actor'], speed),
                        _npc_ground_path(node['actor'], row['wires'], row['direction'], speed=speed)])
                    self.motion_end = max(self.motion_end or started_at, node['step']['end_at'])
                    self.r.emit('xuanjia_cavalry_move_start', actor=node['actor'], at=started_at,
                        end_at=node['step']['end_at'], path=row['path'], speed=speed)
            return packets

        return self.marker('infantry_spawn' if p2 else 'cavalry_move_start', prepare, install)

    def prepare_node(self, draft, template, ground, index):
        attrs = resources()['npcs'][str(template)]['attributes']
        identity = f'{self.m.token}:{self.m.saved["serial"]}:{template}:{index}'
        actor = (2 << 48) | int.from_bytes(hashlib.sha256(identity.encode()).digest()[:6], 'big')
        hp, dp = int(attrs['nMAX_HP']), int(attrs['nMAX_DINGLI'])
        physical, wire = tuple(ground['path'][0]), tuple(ground['wires'][0])
        row = dict(boss_id=3, template_id=template, name=attrs['szName'], level=int(attrs['nLevel']),
            max_hp=hp, skills=[], position=dict(zip(('x','y','z','layer'), wire)),
            original_definition=dict(attributes=copy.deepcopy(attrs)))
        if str(actor) in draft.travel['instance']['hp']:
            raise ValueError('玄甲后续辅助单位重复')
        draft.travel['instance']['hp'][str(actor)] = [hp, hp]
        return dict(actor=actor, row=row, hp=(hp,hp), dingli=(dp,dp), physical=physical, wire=wire,
            spawn_physical=physical, spawn_wire=wire, enemy=True, visible=True, service=False,
            target_is_boss=False, aggro=False, phase=0, step=None, next_attack=0,
            last_move=self.r.clock(), skill_ready={}, skill_index=0,
            owned_facing_radians=ground['direction'], owned_facing_verified=True,
            owned_facing_origin='LOCAL eight-ray placement on actual TerrainBridge path')

    def install_node(self, node):
        actor, row = node['actor'], node['row']
        if actor in self.r.dungeon_units or self.r.context['hp'][str(actor)] != list(node['hp']):
            raise ValueError('玄甲来源安装缺少唯一Store血池')
        self.nodes[actor] = self.r.dungeon_units[actor] = node
        attrs = row['original_definition']['attributes']
        return [build_npc_spawn(NpcSpawn(actor, row['template_id'], *node['wire'][:3],
            layer=node['wire'][3], name=row['name'], level=row['level'], hp=node['hp'],
            camp=int(attrs['dwGang']), nature=int(attrs['dwAttitude']))),
            build_unit_powers(actor, hp=node['hp'], dingli=node['dingli'])]

    def step(self):
        packets, now = [], self.r.clock()
        for node in self.nodes.values():
            if node['step'] is not None:
                node['physical'], node['wire'] = npc_position(node, now)
                if now >= node['step']['end_at']:
                    node['step'] = None
                    packets.append(build_npc_stop(node['actor'], node['wire'], node['owned_facing_radians']))
                    self.r.emit('xuanjia_cavalry_arrived', actor=node['actor'], at=now, position=node['physical'])
        return packets

    def contact(self, point):
        value = self.saved
        skill = 239225 if value['stage'] == 'p2' else 239209
        f = resources()['skills'][str(skill)]['fields']
        shape = dict(modelType=f['m_eSelectModelType'], range=f['m_fSelectRange'],
            width=f['m_fSelectWide'], height=f['m_nSelectHeight'], angle=f['m_fSelectAngle'],
            distanceOffset=f['m_fSelectDistanceOffset'], directionOffset=f['m_fSelectDirectionOffset'])
        for index, row in enumerate(value['ground']):
            actor = value['actors'][index]
            if (inside_npc_shape(shape, row['path'][0], point, row['direction'])
                    and f['m_nNeedsDistanceMin'] <= math.dist(self.nodes[actor]['physical'][:3], point[:3]) <= f['m_nNeedsDistanceMax']):
                return True, actor, tuple(row['path'][0])
        return False, value['actors'][0], tuple(value['ground'][0]['path'][0])

    def poll(self, point, wire):
        value, now = self.saved, self.r.clock()
        if value['mode'] == 'done':
            return None
        if value['mode'] == 'ground':
            return self.ground()
        packets = self.step()
        if now < value['due']:
            return packets
        if value['mode'] in ('waiting', 'mark'):
            return packets + self.lock(point, wire)
        if value['mode'] == 'countdown':
            def prepare(draft):
                target = draft.travel['instance']['xuanjia']['followup']
                target['countdown'] += 1
                target['due'] = now + resources()['local']['p3_countdown_step_seconds']
                if target['countdown'] == 4:
                    target.update(mode='mark', due=now+resources()['document']['p3_mark_after_countdown_seconds'])
            return packets + self.marker('cavalry_countdown', prepare)
        if value['stage'] == 'p3' and (self.motion_end is None or now < self.motion_end):
            return packets
        connected, actor, origin = self.contact(point)
        return packets + self.m.followup_hit(point, connected=connected, actor=actor, origin=origin)

    def remove_nodes(self, actors, *, send_leave):
        packets = []
        for actor in actors:
            node = self.nodes.pop(actor)
            if node['step'] is not None:
                node['physical'], node['wire'] = npc_position(node, self.r.clock())
                node['step'] = None
                packets.append(build_npc_stop(actor, node['wire'], node['owned_facing_radians']))
            if send_leave and node['visible']:
                packets.append(build_npc_leave(actor))
            del self.r.dungeon_units[actor]
        return packets

    def store_committed(self):
        # Store已退休HP，原职业/范围伤害安装仍须访问同一目标对象。
        self.retired.update((actor, node) for actor, node in self.nodes.items()
            if str(actor) not in self.r.context['hp'])
        if self.saved is None or self.saved['mode'] != 'ground':
            if self.query is not None:
                self.r.terrain.cancel_height(self.query['ticket'])
                self.query = None
        return []

    def finish_retired(self):
        packets = self.remove_nodes(tuple(self.retired), send_leave=True)
        self.retired.clear()
        if not self.nodes:
            self.motion_end = None
        return packets

    def cleanup(self, *, send_leave=True):
        self.retired.clear()
        if self.query is not None:
            self.r.terrain.cancel_height(self.query['ticket'])
            self.query = None
        self.motion_end = None
        return self.remove_nodes(tuple(self.nodes), send_leave=send_leave)

    def reject_cast(self, skill):
        if self.m.saved['phase'] != 'p2':
            return None
        from native_roll_completion import ROLLS
        from native_career_motion_owner import _catalog
        row = _catalog()['rows'].get(skill)
        if (skill in (1101291,1101391,1103200,1122000,1114001,1101091)
                or self.r.document_control.jumping(skill) or skill in ROLLS
                or row is not None and row.get('kind') in ('signed_segment_group','native_rush','static_planar_curve')):
            return '玄甲步兵阶段禁轻功，请使用地面走位'
        return None

    def text(self, at):
        value = self.saved
        if value is None:
            return ''
        due = '' if value['due'] is None else f' 下一事件{max(0., value["due"]-at):.1f}秒。'
        if value['stage'] == 'p2':
            text = f' 步兵第{value["cycle"]+1}批，第{value["index"]+1}/3圈，禁轻功，锁点后地面走出600cm。'
        elif value['stage'] == 'p3':
            word = '' if not value['countdown'] else resources()['document']['p3_countdown'][value['countdown']-1]
            text = f' 骑兵完成{value["index"]}/4轮，倒计时{word}，点名后1秒米字冲击。'
        else:
            text = ' 终战已开放，可真实击败首领并领取原奖励。'
        if value['aim'] is not None:
            text += f' 锁点{value["aim"]["physical"][:3]}。'
        return text + due + ' 当前单人受方，多人分担尚未接入。'
