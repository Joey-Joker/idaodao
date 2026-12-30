"""裴道士画符与终战草稿，共用PeiDaoShi唯一Store及封存提案。"""
import copy
from dataclasses import replace
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import time

from native_career_action_read import now as action_now
from native_dungeon_damage import DamageRejected
from native_dungeon_packets import build_unit_powers
from npc_protocol import NpcSpawn, build_npc_spawn, build_npc_leave
from skill_protocol import build_cast_visual_probe


@lru_cache(maxsize=1)
def resources():
    return json.loads((Path(__file__).parent / 'static/dungeons/kuishan_peidaoshi_p2.json').read_bytes())


def new_state(at, *, cycle=1, stacks=0):
    return dict(mode='setup', cycle=cycle, stacks=stacks,
        ready_after=at + resources()['original']['stage_cast_ms'] / 1000,
        started_at=None, deadline=None, ground={}, props={}, cells=[],
        brush=None, pickup=None, ink=0, pen_down=False, ore=None, used_ores=[], stone_ink={},
        weak_until=0., disorder_until=0., next_attack=None, next_kind='red', cast=None)


def validate_saved(value, context):
    if value is None:
        return
    fields = {'mode','cycle','stacks','ready_after','started_at','deadline','ground','props','cells',
              'brush','pickup','ink','pen_down','ore','used_ores','stone_ink','weak_until',
              'disorder_until','next_attack','next_kind','cast'}
    if type(value) is not dict or set(value) != fields:
        raise ValueError('裴道士P2持久字段不符')
    if value['mode'] not in ('setup','drawing','combat','closed') or value['next_kind'] not in ('red','star'):
        raise ValueError('裴道士P2模式不符')
    for name in ('cycle','stacks','ink'):
        if type(value[name]) is not int or value[name] < (1 if name == 'cycle' else 0):
            raise ValueError('裴道士P2计数不符 ' + name)
    data = resources()
    original = data['original']
    if value['ink'] > original['ink_cap'] or value['stacks'] > original['stack_cap']:
        raise ValueError('裴道士P2墨或丹墨层数越界')
    for name in ('ready_after','started_at','deadline','weak_until','disorder_until','next_attack'):
        at = value[name]
        if (at is None and name in ('ready_after','weak_until','disorder_until')
                or at is not None and (type(at) not in (int,float) or not math.isfinite(at) or at < 0)):
            raise ValueError('裴道士P2时刻不符 ' + name)
    if type(value['pen_down']) is not bool:
        raise ValueError('裴道士落笔标志须为bool')
    for name in ('ground','props','stone_ink'):
        if type(value[name]) is not dict:
            raise ValueError('裴道士P2物件结构不符 ' + name)
    if type(value['cells']) is not list or type(value['used_ores']) is not list:
        raise ValueError('裴道士格或丹砂列表不符')
    if context['map_id'] not in (11622,11623):
        raise ValueError('裴道士P2地图不符')
    expected_phase = 'closed' if value['mode'] == 'closed' else 'p2'
    if context['peidaoshi']['phase'] != expected_phase:
        raise ValueError('裴道士owner与P2阶段不符')
    rows = data['placements'][str(context['map_id'])]['points']
    props = {row['InstanceID']:row for row in rows}
    brushes = {key for key,row in props.items() if int(row['NPCID']) == 20252608}
    ores = {key for key,row in props.items() if int(row['NPCID']) == 20252610}
    stone = 20252703 if context['map_id'] == 11622 else 20252609
    stones = {key for key,row in props.items() if int(row['NPCID']) == stone}
    for name, allowed in (('brush',brushes),('ore',ores)):
        key = value[name]
        if key is not None and (type(key) is not str or key not in allowed):
            raise ValueError('裴道士工具不是本图原键 ' + name)
    if (any(type(key) is not str or key not in ores for key in value['used_ores'])
            or len(value['used_ores']) != len(set(value['used_ores']))
            or value['ore'] is not None and value['ore'] not in value['used_ores']):
        raise ValueError('裴道士丹砂原键或消耗记录不符')
    if (value['brush'] is None and (value['ink'] != 0 or value['pen_down'])
            or value['brush'] is not None and value['ore'] is not None):
        raise ValueError('裴道士工具与墨或落笔状态不符')
    pickup = value['pickup']
    if pickup is not None:
        if (type(pickup) is not dict or set(pickup) != {'key','due'}
                or type(pickup['key']) is not str or pickup['key'] not in brushes
                or type(pickup['due']) not in (int,float) or not math.isfinite(pickup['due'])
                or value['started_at'] is None or pickup['due'] < value['started_at']
                or value['brush'] is not None or value['ore'] is not None):
            raise ValueError('裴道士拾笔结构、时刻或工具冲突')
    cells = value['cells']
    for cell in cells:
        if (type(cell) is not dict or set(cell) != {'id','ground','due','filled','missed'}
                or type(cell['id']) is not str or type(cell['ground']) is not str
                or type(cell['due']) not in (int,float) or not math.isfinite(cell['due'])
                or type(cell['filled']) is not bool or type(cell['missed']) is not bool):
            raise ValueError('裴道士画符格状态不符')
    if len(cells) != len({cell['id'] for cell in cells}):
        raise ValueError('裴道士P2格编号重复')
    if any(type(count) is not int or count < 0 for count in value['stone_ink'].values()):
        raise ValueError('裴道士砚台库存不符')
    if value['ground']:
        if (value['started_at'] is None or value['started_at'] < value['ready_after']
                or value['deadline'] is None or set(value['stone_ink']) != stones):
            raise ValueError('裴道士已开轮时刻或本图砚台不符')
        expected_cells = {f'{side}:{i}':value['started_at']+offset/1000
            for side in range(2) for i,offset in enumerate(data['local']['cell_deadline_offsets_ms'])}
        if set(expected_cells) != {cell['id'] for cell in cells}:
            raise ValueError('裴道士已开轮格集合不符')
        for cell in cells:
            if cell['ground'] != 'cell:'+cell['id'] or cell['due'] != expected_cells[cell['id']]:
                raise ValueError('裴道士格地形或提示截止不符')
        expected_deadline = (value['started_at'] + data['document']['duration_ms']/1000
            - sum(cell['missed'] for cell in cells) * data['document']['missing_penalty_ms']/1000)
        if value['deadline'] != expected_deadline:
            raise ValueError('裴道士漏阵扣秒不符')
        expected_ground = {p['key']:p for p in ground_points(context['map_id'],0)}
        if set(value['ground']) != set(expected_ground):
            raise ValueError('裴道士本图物件或十格地形集合不符')
        layers = set()
        for key, point in value['ground'].items():
            if type(point) is not dict or set(point) != {'physical','wire'}:
                raise ValueError('裴道士地形结构不符')
            for name in ('physical','wire'):
                position = point[name]
                if (type(position) is not list or len(position) != 4
                        or any(type(n) not in (int,float) or not math.isfinite(n) for n in position[:3])
                        or type(position[3]) is not int or not 0 <= position[3] <= 255
                        or position[:2] != [expected_ground[key]['x'],expected_ground[key]['y']]):
                    raise ValueError('裴道士本图地形坐标不符')
                layers.add(position[3])
            if type(point['wire'][2]) is not int or not 0 <= point['wire'][2] < 2**24:
                raise ValueError('裴道士地形wire高度不符')
        if len(layers) != 1:
            raise ValueError('裴道士地形层不一致')
    elif (cells or value['props'] or value['stone_ink'] or value['used_ores']
            or value['started_at'] is not None or value['deadline'] is not None):
        raise ValueError('裴道士未开轮时存在画符状态')
    if value['mode'] == 'drawing':
        if (not value['ground'] or set(value['props']) != set(props)
                or sum(cell['filled'] for cell in cells) >= data['local']['required_cells']):
            raise ValueError('裴道士画符阶段物件或完成数量不符')
        actors = []
        for key, actor in value['props'].items():
            identity = f'{context["id"]}:{context["peidaoshi"]["token"]}:{value["cycle"]}:pei-prop:{key}'
            expected = (2 << 48) | int.from_bytes(hashlib.sha256(identity.encode()).digest()[:6],'big')
            hp = int(data['npcs'][props[key]['NPCID']]['attributes']['nMAX_HP'])
            if (type(actor) is not int or actor != expected
                    or str(actor) not in context['hp'] or context['hp'][str(actor)] != [hp,hp]):
                raise ValueError('裴道士本图原物件actor或同Store血池不符')
            actors.append(actor)
        if len(set(actors)) != len(actors):
            raise ValueError('裴道士物件actor重复')
    elif value['props'] or value['brush'] is not None or value['ore'] is not None or pickup is not None:
        raise ValueError('裴道士非画符阶段持有物件')
    if value['mode'] in ('setup','closed') and (value['weak_until'] or value['disorder_until']):
        raise ValueError('裴道士非画符阶段残留失误期限')
    if value['mode'] == 'setup' and value['ground']:
        raise ValueError('裴道士准备阶段已有画符状态')
    cast = value['cast']
    if value['mode'] == 'combat':
        if (sum(cell['filled'] for cell in cells) < data['local']['required_cells']
                or value['next_attack'] is None or value['weak_until'] or value['disorder_until']):
            raise ValueError('裴道士终战缺少画符成功或调度')
        if cast is not None:
            if (type(cast) is not dict or set(cast) != {'kind','skill','origin','direction','start','due'}
                    or cast['kind'] not in ('red','star')
                    or cast['skill'] != (238015 if cast['kind'] == 'red' else original['star_skills'][0])
                    or any(type(cast[k]) not in (int,float) or not math.isfinite(cast[k]) for k in ('direction','start','due'))
                    or cast['start'] < 0
                    or cast['due'] != cast['start']+data['skills'][str(cast['skill'])]['original_fields']['m_fCastLength']/1000):
                raise ValueError('裴道士终战原读条不符')
            origin = cast['origin']
            if (type(origin) is not list or len(origin) != 4
                    or any(type(n) not in (int,float) or not math.isfinite(n) for n in origin[:3])
                    or type(origin[3]) is not int or not 0 <= origin[3] <= 255):
                raise ValueError('裴道士终战原锁点不符')
    elif cast is not None or value['next_attack'] is not None:
        raise ValueError('裴道士非终战阶段残留攻击调度')


def ground_points(map_id, layer):
    data = resources()
    rows = data['placements'][str(map_id)]['points']
    points = [dict(key='prop:' + row['InstanceID'], x=int(row['PosX']),
                   y=int(row['PosY']), layer=layer) for row in rows]
    stone = 20252703 if map_id == 11622 else 20252609
    stones = sorted((r for r in rows if int(r['NPCID']) == stone),
                    key=lambda r: (int(r['PosY']), int(r['PosX'])))
    for side, row in enumerate(stones):
        for index in range(5):
            angle = 2 * math.pi * index / 5
            radius = data['local']['cell_ring_cm']
            points.append(dict(key=f'cell:{side}:{index}',
                x=round(int(row['PosX']) + radius * math.cos(angle)),
                y=round(int(row['PosY']) + radius * math.sin(angle)), layer=layer))
    return points


class PeiP2:
    def __init__(self, mechanic):
        self.m = mechanic
        self.r = mechanic.r
        self.query = None
        self.retry_at = 0.
        self.nodes = {}
        self.command = None
        self.announced_cycle = 0

    @property
    def saved(self):
        return self.m.saved['p2']

    def prepare_enter(self, draft, at):
        state = draft.travel['instance']['peidaoshi']
        state.update(phase='p2', p2=new_state(at), cast=None, ink=None)

    def expired(self, at=None):
        value = self.saved
        at = self.r.clock() if at is None else at
        return (value is not None and value['mode'] == 'drawing'
                and at >= value['deadline'])

    def validate_store(self, draft):
        if not self.expired() or draft.travel['instance'] is None:
            return
        if self.m.pending is not None and self.m.pending['kind'] == 'p2_failure':
            return
        old, new = self.r.context, draft.travel['instance']
        actor = str(self.m.boss['actor'])
        value = new['peidaoshi']['p2']
        restarting = value['mode'] == 'setup' and value['cycle'] == self.saved['cycle'] + 1
        if (new['hp'][actor][0] < old['hp'][actor][0] or new['dead'] != old['dead']
                or value['mode'] == 'combat'
                or not restarting and value['cells'] != self.saved['cells']):
            raise DamageRejected('peidaoshi_p2_deadline')

    def retire(self, draft):
        value = draft.travel['instance']['peidaoshi']['p2']
        actors = set(value['props'].values())
        context = draft.travel['instance']
        for actor in actors:
            del context['hp'][str(actor)]
        context['dead'] = [actor for actor in context['dead'] if actor not in actors]
        value['props'] = {}

    def close_draft(self, draft):
        value = draft.travel['instance']['peidaoshi']['p2']
        if value is None or value['mode'] == 'closed':
            return
        self.retire(draft)
        value.update(mode='closed', brush=None, pickup=None, ink=0, pen_down=False,
                     ore=None, weak_until=0., disorder_until=0., cast=None, next_attack=None)

    def prepare_stage(self, draft):
        context = draft.travel['instance']
        if context is None:
            return
        value = context['peidaoshi']['p2']
        if value is not None and (draft.powers[0][0] <= 0 or context['hp'][str(self.m.boss['actor'])][0] <= 0):
            self.close_draft(draft)

    def poll_deadline(self):
        pending = self.m.pending
        if pending is not None and pending['kind'] == 'p2_failure':
            return self.m.retry()
        if not self.expired():
            return []
        if pending is not None:
            if self.r.store.state is not pending['before']:
                raise ValueError('裴道士截止不能取消已提交安装尾段')
            self.m.pending = None
        self.m.read = self.m.read_signature = None
        self.r.c.active[0].entry_skills.cancel('peidaoshi_p2_deadline')
        packets = self.r._clear_casts()
        if self.command is not None:
            self.finish_command(self.command, 'rejected', '画符截止，本次操作未提交。')
            self.command = None
        at = self.r.clock()
        data = resources()

        def failure(draft):
            old = draft.travel['instance']['peidaoshi']['p2']
            stacks = min(data['original']['stack_cap'], old['stacks'] + data['document']['failure_stacks'])
            cycle = old['cycle'] + 1
            self.retire(draft)
            draft.travel['instance']['peidaoshi']['p2'] = new_state(at, cycle=cycle, stacks=stacks)

        return packets + self.m.marker('p2_failure', failure,
            lambda: self.r._notice('画符失败，丹墨之力增加30层，重新画符。'))

    def prepare_node(self, draft, row, point):
        template = int(row['NPCID'])
        attrs = resources()['npcs'][str(template)]['attributes']
        key = row['InstanceID']
        value = draft.travel['instance']['peidaoshi']['p2']
        identity = f'{self.r.instance}:{self.m.token}:{value["cycle"]}:pei-prop:{key}'
        actor = (2 << 48) | int.from_bytes(hashlib.sha256(identity.encode()).digest()[:6], 'big')
        hp, dp = int(attrs['nMAX_HP']), resources()['local']['prop_dingli']
        physical, wire = tuple(point['physical']), tuple(point['wire'])
        definition = dict(boss_id=1, template_id=template, name=attrs['szName'], level=int(attrs['nLevel']),
            max_hp=hp, skills=[], position=dict(zip(('x','y','z','layer'), wire)),
            original_definition=dict(attributes=copy.deepcopy(attrs)))
        node = dict(actor=actor, row=definition, hp=(hp,hp), dingli=(dp,dp), physical=physical,
            wire=wire, spawn_physical=physical, spawn_wire=wire, enemy=False, visible=True,
            service=False, target_is_boss=False, aggro=False, phase=0, step=None,
            next_attack=0, last_move=self.r.clock(), skill_ready={}, skill_index=0,
            owned_facing_radians=0., owned_facing_verified=True,
            owned_facing_origin='original placement with TerrainBridge physical ground')
        if str(actor) in draft.travel['instance']['hp']:
            raise ValueError('裴道士辅助单位重复')
        draft.travel['instance']['hp'][str(actor)] = [hp,hp]
        value['props'][key] = actor
        return node

    def install_node(self, node):
        actor = node['actor']
        if actor in self.r.dungeon_units or self.r.context['hp'][str(actor)] != list(node['hp']):
            raise ValueError('裴道士辅助单位缺少同Store血池')
        self.nodes[actor] = self.r.dungeon_units[actor] = node
        row, attrs = node['row'], node['row']['original_definition']['attributes']
        return [build_npc_spawn(NpcSpawn(actor, row['template_id'], *node['wire'][:3],
            layer=node['wire'][3], name=row['name'], level=row['level'], hp=node['hp'],
            camp=int(attrs['dwGang']), nature=int(attrs['dwAttitude']))),
            build_unit_powers(actor, hp=node['hp'], dingli=node['dingli'])]

    def initialize(self):
        if self.r.clock() < self.saved['ready_after'] or self.r.clock() < self.retry_at:
            return []
        if self.query is None:
            points = ground_points(self.r.context['map_id'], self.m.boss['wire'][3])
            ticket = self.r.terrain.request(self.r.scene, self.r.mall.actor, self.r.context['map_id'],
                                          points, round(self.m.boss['wire'][2]))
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
            self.retry_at = self.r.clock() + 1.
            return []
        if reply['scene'] != self.r.scene:
            raise ValueError('裴道士地形回包场景不符')
        answers = {row['key']:row for row in reply['points'] if row['ok']}
        if set(answers) != {point['key'] for point in query['points']}:
            self.retry_at = self.r.clock() + 1.
            return []
        ground = {}
        for point in query['points']:
            row = answers[point['key']]
            if ((row['x'],row['y']) != (point['x'],point['y'])
                    or not all(math.isfinite(row[k]) for k in ('physical_z','wire_z'))
                    or not 0 <= round(row['wire_z']) < 2**24):
                raise ValueError('裴道士地形坐标不符')
            ground[point['key']] = dict(physical=[row['x'],row['y'],row['physical_z'],point['layer']],
                wire=[row['x'],row['y'],round(row['wire_z']),point['layer']])
        nodes, at = [], self.r.clock()
        data = resources()

        def ready(draft):
            value = draft.travel['instance']['peidaoshi']['p2']
            value.update(mode='drawing', started_at=at, deadline=at + data['document']['duration_ms']/1000,
                         ground=copy.deepcopy(ground))
            for row in data['placements'][str(self.r.context['map_id'])]['points']:
                nodes.append(self.prepare_node(draft, row, ground['prop:'+row['InstanceID']]))
                if int(row['NPCID']) in (20252703,20252609):
                    value['stone_ink'][row['InstanceID']] = data['local']['stone_initial_ink']
            value['cells'] = [dict(id=f'{side}:{i}', ground=f'cell:{side}:{i}',
                due=at+offset/1000, filled=False, missed=False)
                for side in range(2) for i,offset in enumerate(data['local']['cell_deadline_offsets_ms'])]

        return self.m.marker('p2_ready', ready,
            lambda: [packet for node in nodes for packet in self.install_node(node)])

    def store_committed(self):
        packets = []
        for actor,node in tuple(self.nodes.items()):
            if str(actor) not in self.r.context['hp']:
                if node['visible']:
                    packets.append(build_npc_leave(actor))
                del self.r.dungeon_units[actor]
                del self.nodes[actor]
        value = self.saved
        if value is not None and value['mode'] == 'setup' and value['cycle'] != self.announced_cycle:
            self.announced_cycle = value['cycle']
            skill = resources()['original']['stage_skills'][str(self.r.context['map_id'])]
            packets.append(build_cast_visual_probe(skill, self.m.boss['actor'], self.r.flow,
                                                   routine=0x21, caster_direction=0.))
        return packets

    def near(self, point, ground, radius):
        return (point[3] == ground[3] and math.dist(point[:2],ground[:2]) <= radius
                and abs(point[2]-ground[2]) <= resources()['local']['interact_height_cm'])

    def finish_command(self, command, status, message):
        portal = self.r.c.portal
        with portal.lock:
            portal.seen[command['command_id']] = status
            portal.last_result = dict(command_id=command['command_id'], status=status, message=message)
        self.r.emit('peidaoshi_portal_result', command_id=command['command_id'], status=status, message=message)

    def enqueue(self, command):
        value = self.saved
        if (self.command is not None or self.m.pending is not None or value is None
                or value['mode'] != 'drawing' or command['actor'] != str(self.r.mall.actor)
                or command['mechanic_token'] != self.m.token
                or command['mechanic_round'] != self.m.saved['round']):
            raise ValueError('裴道士指令本人或场次不符')
        parts = command['operation'].split('.')
        if (len(parts) != 4 or parts[0] != 'pei' or parts[1] != str(value['cycle'])
                or parts[2] not in ('pick','dip','ore','deposit','draw','lift','discard')):
            raise ValueError('裴道士机关指令或轮次不符')
        self.command = copy.deepcopy(command)

    def command_poll(self):
        command = self.command
        sample = self.r._sample()
        if sample is None:
            return []
        point = sample[0]
        value, at, data = self.saved, self.r.clock(), resources()
        _, cycle, action, key = command['operation'].split('.')
        if cycle != str(value['cycle']) or value['mode'] != 'drawing':
            self.finish_command(command, 'rejected', '画符轮次已变化。')
            self.command = None
            return []
        if at < max(value['weak_until'], value['disorder_until']) or value['pickup'] is not None:
            self.finish_command(command, 'rejected', '请等待当前读条或失误状态结束。')
            self.command = None
            return []
        error = None
        selected = None
        if action in ('pick','dip','ore','deposit'):
            row = next((r for r in data['placements'][str(self.r.context['map_id'])]['points']
                        if r['InstanceID'] == key), None)
            template = None if row is None else int(row['NPCID'])
            allowed = dict(pick=(20252608,), dip=(20252703,20252609),
                           ore=(20252610,), deposit=(20252703,20252609))
            if (template not in allowed[action] or key not in value['props']
                    or not self.near(point,value['ground']['prop:'+key]['physical'],data['local']['interact_radius_cm'])):
                error = '请靠近对应原物件。'
            elif action == 'pick' and (value['brush'] is not None or value['ore'] is not None):
                error = '请先放下当前工具。'
            elif action == 'dip' and (value['brush'] is None or value['ink'] == data['original']['ink_cap'] or value['stone_ink'][key] == 0):
                error = '需要毛笔及可补充的砚台墨水。'
            elif action == 'ore' and (value['brush'] is not None or value['ore'] is not None or key in value['used_ores']):
                error = '需要空手及本轮未取用的丹砂。'
            elif action == 'deposit' and value['ore'] is None:
                error = '请先搬取丹砂。'
        elif action == 'draw':
            selected = next((c for c in value['cells'] if self.near(
                point,value['ground'][c['ground']]['physical'],data['local']['cell_radius_cm'])),None)
            if value['brush'] is None or value['ink'] == 0:
                error = '落笔需要毛笔和墨。'
            elif selected is not None and selected['filled']:
                self.finish_command(command,'completed','本格已完成。')
                self.command = None
                return []
        if error is not None:
            self.finish_command(command,'rejected',error)
            self.command = None
            return []
        selected_id = None if selected is None else selected['id']

        def change(draft):
            state = draft.travel['instance']['peidaoshi']['p2']
            if action == 'pick':
                state['pickup'] = dict(key=key, due=at+data['original']['pickup_ms']/1000)
            elif action == 'dip':
                amount = min(data['original']['ink_cap']-state['ink'],state['stone_ink'][key])
                state['ink'] += amount
                state['stone_ink'][key] -= amount
            elif action == 'ore':
                state['ore'] = key
                state['used_ores'].append(key)
            elif action == 'deposit':
                state['stone_ink'][key] += data['local']['ore_ink']
                state['ore'] = None
            elif action == 'lift':
                state['pen_down'] = False
            elif action == 'discard':
                state.update(brush=None, ink=0, pen_down=False)
                for cell in state['cells']:
                    cell['filled'] = False
            elif selected_id is None:
                state['weak_until'] = max(state['weak_until'],at+data['document']['weak_ms']/1000)
            elif state['pen_down']:
                state['disorder_until'] = max(state['disorder_until'],at+data['document']['disorder_ms']/1000)
            else:
                next(c for c in state['cells'] if c['id'] == selected_id)['filled'] = True
                state['ink'] -= 1
                state['pen_down'] = True
                if sum(c['filled'] for c in state['cells']) == data['local']['required_cells']:
                    self.retire(draft)
                    state.update(mode='combat', brush=None, ink=0, pen_down=False, ore=None,
                                 weak_until=0., disorder_until=0., next_attack=at+data['local']['terminal_first_ms']/1000)

        def install():
            self.finish_command(command,'completed','机关操作已保存。')
            self.command = None
            if action == 'pick':
                return [build_cast_visual_probe(238023,self.r.mall.actor,self.r.flow,
                                               routine=0x21,caster_direction=0.)]
            return []

        return self.m.marker('p2_command:'+command['command_id'],change,install)

    def project(self, combatant):
        value = self.saved
        marker = 'peidaoshi-p2-document'
        if value is None or marker in combatant.adapter_notes:
            return combatant
        if combatant.actor_id == self.m.boss['actor']:
            original = resources()['original']
            factor = 1 + value['stacks'] * original['attack_per_stack']
            if value['stacks'] >= original['large_attack_threshold']:
                factor *= resources()['local']['large_attack_multiplier']
            stats = replace(combatant.stats,
                external_attack=tuple(v*factor for v in combatant.stats.external_attack),
                internal_attack=tuple(v*factor for v in combatant.stats.internal_attack))
            return replace(combatant,stats=stats,hp_floor=0 if value['mode'] in ('combat','closed') else 1,
                           adapter_notes=(*combatant.adapter_notes,marker))
        if combatant.actor_id in value['props'].values():
            return replace(combatant,enemy=False,hp_floor=combatant.hp)
        if combatant.actor_id == self.r.mall.actor and action_now(self.r) < value['weak_until']:
            return replace(combatant,stats=replace(combatant.stats,
                evasion_rate=max(0.,combatant.stats.evasion_rate-999),
                tenacity=max(0.,combatant.stats.tenacity-999)),
                adapter_notes=(*combatant.adapter_notes,marker))
        return combatant

    def rooted(self, at):
        return self.saved is not None and at < self.saved['weak_until']

    def reject_cast(self, skill):
        value = self.saved
        if value is None:
            return None
        at = action_now(self.r)
        if at < max(value['weak_until'],value['disorder_until']):
            return '画符失误状态尚未结束'
        if value['mode'] == 'drawing':
            if value['brush'] is not None and skill not in (238021,238022,238047):
                return '请先完成画符或弃笔'
            if value['ore'] is not None and skill != 238029:
                return '请先放下当前丹砂'
        return None

    def prepare_hit(self, draft, hit):
        value = draft.travel['instance']['peidaoshi']['p2']
        if value['mode'] != 'combat' or value['cast'] is None or hit.kind != 'p2_'+value['cast']['kind']:
            raise ValueError('裴道士终战来袭不属于原读条')
        value.update(cast=None,next_kind='star' if hit.kind == 'p2_red' else 'red',
                     next_attack=hit.at+resources()['local']['terminal_gap_ms']/1000)

    def combat_poll(self):
        value, at, data = self.saved, self.r.clock(), resources()
        sample = self.r._sample()
        if sample is None:
            return []
        cast = value['cast']
        if cast is None:
            if at < value['next_attack']:
                return []
            kind = value['next_kind']
            skill = 238015 if kind == 'red' else data['original']['star_skills'][0]
            origin = tuple(self.m.boss['physical'])
            direction = math.atan2(sample[0][1]-origin[1],sample[0][0]-origin[0])
            cast = dict(kind=kind,skill=skill,origin=list(origin),direction=direction,start=at,
                        due=at+data['skills'][str(skill)]['original_fields']['m_fCastLength']/1000)
            skills = (skill,) if kind == 'red' else data['original']['star_skills']
            return self.m.marker('p2_cast_'+kind,
                lambda d: d.travel['instance']['peidaoshi']['p2'].update(cast=cast),
                lambda: [build_cast_visual_probe(s,self.m.boss['actor'],self.r.flow,
                    routine=0x21,caster_direction=direction) for s in skills])
        if at < cast['due']:
            return []
        from native_dungeon_peidaoshi import inside_original
        skills = (cast['skill'],) if cast['kind'] == 'red' else data['original']['star_skills']
        connected = any(inside_original(s,cast['origin'],sample[0],cast['direction']) for s in skills)
        return self.m.issue_hit('p2_'+cast['kind'],cast['skill'],sample[0],cast['origin'],
                               cast['direction'],connected,self.m.at_ms(cast['start']))

    def poll(self):
        if self.expired():
            return self.poll_deadline()
        value, at = self.saved, self.r.clock()
        if value['mode'] == 'setup':
            return self.initialize()
        if value['mode'] == 'combat':
            return self.combat_poll()
        if value['mode'] == 'closed':
            return []
        missing = [c for c in value['cells'] if not c['filled'] and not c['missed'] and at >= c['due']]
        if missing:
            selected = min(missing,key=lambda c:(c['due'],c['id']))['id']

            def miss(draft):
                state = draft.travel['instance']['peidaoshi']['p2']
                next(c for c in state['cells'] if c['id'] == selected)['missed'] = True
                state['deadline'] -= resources()['document']['missing_penalty_ms']/1000

            return self.m.marker('p2_miss:'+selected,miss)
        pickup = value['pickup']
        if pickup is not None and at >= pickup['due']:
            sample = self.r._sample()
            if sample is None:
                return []
            near = self.near(sample[0],value['ground']['prop:'+pickup['key']]['physical'],
                             resources()['local']['interact_radius_cm'])

            def complete(draft):
                state = draft.travel['instance']['peidaoshi']['p2']
                state['pickup'] = None
                if near:
                    state['brush'] = pickup['key']

            return self.m.marker('p2_pickup_complete',complete)
        if self.command is not None:
            return self.command_poll()
        return []

    def snapshot(self):
        value = self.saved
        at = action_now(self.r)
        data = resources()
        sample = self.r._sample()
        active = (value['mode']=='drawing' and not self.expired(at) and self.m.pending is None
                  and self.command is None and value['pickup'] is None and sample is not None
                  and at >= max(value['weak_until'],value['disorder_until']))
        operations = []
        def add(action,key,label,enabled):
            operations.append(dict(id=f'pei.{value["cycle"]}.{action}.{key}',label=label,enabled=bool(enabled)))
        for row in data['placements'][str(self.r.context['map_id'])]['points']:
            key,template = row['InstanceID'],int(row['NPCID'])
            nearby = active and key in value['props'] and self.near(sample[0],
                value['ground']['prop:'+key]['physical'],resources()['local']['interact_radius_cm'])
            if template == 20252608:
                add('pick',key,'拾笔 '+key,nearby and value['brush'] is None and value['ore'] is None)
            elif template == 20252610:
                add('ore',key,'搬丹砂 '+key,nearby and value['brush'] is None and value['ore'] is None and key not in value['used_ores'])
            else:
                add('dip',key,'蘸墨 '+key,nearby and value['brush'] is not None and value['ink']<15 and value['stone_ink'][key]>0)
                add('deposit',key,'放入丹砂 '+key,nearby and value['ore'] is not None)
        add('draw','','落笔',active and value['brush'] is not None and value['ink']>0)
        add('lift','','抬笔',active and value['pen_down'])
        add('discard','','弃笔消痕',active and value['brush'] is not None)
        lines = [f'已补{sum(c["filled"] for c in value["cells"])}/{data["local"]["required_cells"]}，'
                 f'墨{value["ink"]}/{data["original"]["ink_cap"]}，丹墨{value["stacks"]}层。']
        if value['mode'] == 'drawing':
            lines.insert(0, f'本轮剩余{max(0., value["deadline"]-at):.3f}秒。')
            lines.append('未补格到提示截止扣5秒，扣时后仍可补；所有操作须在本轮截止前提交。')
            for cell in value['cells']:
                point = value['ground'][cell['ground']]['physical']
                side, index = map(int, cell['id'].split(':'))
                label = ('左' if side == 0 else '右') + f'区第{index+1}格'
                due = cell['due'] - value['started_at']
                if cell['filled']:
                    status = '已补，已扣5秒' if cell['missed'] else '已补'
                elif cell['missed']:
                    status = '已漏阵扣5秒，仍可补'
                elif at >= cell['due']:
                    status = '提示已截止，待结算扣5秒'
                else:
                    status = f'未补，距提示截止{cell["due"]-at:.3f}秒'
                lines.append(f'{label}（{round(point[0])},{round(point[1])}）'
                             f'开轮后{due:g}秒提示截止，{status}。')
            if value['pickup'] is not None:
                lines.append(f'拾笔读条剩余{max(0., value["pickup"]["due"]-at):.3f}秒，请保持靠近毛笔。')
            if at < value['weak_until']:
                lines.append(f'虚弱剩余{value["weak_until"]-at:.3f}秒。')
            if at < value['disorder_until']:
                lines.append(f'紊乱剩余{value["disorder_until"]-at:.3f}秒。')
        elif value['mode'] == 'setup':
            lines.insert(0, f'符印天地读条剩余{max(0., value["ready_after"]-at):.3f}秒，地形准备完成后开始画符。')
        elif value['mode'] == 'combat':
            due = value['next_attack'] if value['cast'] is None else value['cast']['due']
            label = '下一次攻击开始' if value['cast'] is None else '当前攻击判定'
            lines.insert(0, f'画符成功，可以击败裴道士；距{label}{max(0., due-at):.3f}秒。')
        else:
            lines.insert(0, '本轮已结束。')
        return dict(kind='peidaoshi_p2',token=self.m.token,round=self.m.saved['round'],
            title='裴道士画符' if value['mode']!='combat' else '裴道士终战',
            text=' '.join(lines),
            operations=operations,targets=[],state=copy.deepcopy(value),
            original_f_verified=False,local_rules=True)

    def cleanup(self, *, send_leave=True):
        if self.query is not None:
            self.r.terrain.cancel_height(self.query['ticket'])
            self.query = None
        if self.command is not None:
            self.finish_command(self.command,'rejected','本次场景已结束。')
            self.command = None
        packets = []
        for actor,node in tuple(self.nodes.items()):
            if send_leave and node['visible']:
                packets.append(build_npc_leave(actor))
            self.r.dungeon_units.pop(actor,None)
        self.nodes.clear()
        return packets
