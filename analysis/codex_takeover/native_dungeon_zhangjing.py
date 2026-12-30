"""张菁单人话本机制、原伤害与职业结算。"""
import copy
from dataclasses import dataclass, replace
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import uuid

from native_buff_protocol import build_buff_add
from native_dungeon_damage import DamageRejected, POLICY, quote_npc_attack
from native_dungeon_hazard import HazardHit
from native_dungeon_packets import build_unit_powers, _npc_ground_path, build_npc_walk_speed, build_npc_stop
from native_dungeon_units import position as npc_position
from native_dungeon_zhangjing_chain import (Chain, cancel_event as cancel_chain,
    initial as initial_chain, validate_saved as validate_chain)
from native_dungeon_zhangjing_earthquake import (Earthquake, damage_nodes as earthquake_damage_nodes,
    initial_state as initial_earthquake, validate_saved as validate_earthquake)
from native_dungeon_zhangjing_fire import FireRings, damage_nodes as fire_damage_nodes, validate_saved as validate_fire
from native_dungeon_zhangjing_input import NativeRope
from npc_protocol import NpcSpawn, build_npc_spawn, build_npc_leave
from skill_protocol import build_cast_visual_probe

MAPS = (202581, 202582)
FIELDS = {'token','round','serial','phase','started_ms','cycle','next_charge_ms','next_basic_ms',
    'collisions','angry','nodes','ground_task','charge','rope','rope_ready_ms','weak_ms'}


@lru_cache(maxsize=1)
def resources():
    return json.loads((Path(__file__).parent/'static/dungeons/yihua_zhangjing_opening.json').read_bytes())


@lru_cache(maxsize=1)
def rules():
    return {key:row['value'] for key,row in resources()['rules'].items()}


def current(runtime):
    value = getattr(runtime,'document_mechanics',None)
    return value if type(value) is ZhangJing else None


def damage_nodes():
    result = {}
    for skill in (20260014,20260024,20260053,20260054,20260122):
        row = resources()['skills'][str(skill)]
        fields = row['fields']
        result[str(skill)] = dict(id=skill,fields={key:fields[key] for key in (
            'm_eLifeDamageType','m_nLifeDamageValue','m_fLifeDamageFactor','m_fLifeDamageParam','m_fGongLiDamageFactor')},
            selection=dict(distanceMin=fields['m_nNeedsDistanceMin'],distanceMax=fields['m_nNeedsDistanceMax'],
                range=fields['m_fSelectRange'],method=fields['m_eSelectMethod'],modelType=fields['m_eSelectModelType']),
            declared_subskills=[],cooldown=dict(length_ms=fields['m_fCDLength']),cost_mp=fields['m_nCostMP'],
            behavior_id=fields['m_nBehaviorID'],has_logic=False,functions={},
            fixed_categories=[fields['m_nCategory'+str(i)] for i in range(1,5)],
            original_row_sha256=row['sha256'],source='原完整伤害字段，选型与调度LOCAL')
    return {**result,**earthquake_damage_nodes(),**fire_damage_nodes()}


def reset_draft(draft):
    context = draft.travel['instance']
    previous = context.get('zhangjing')
    if previous is not None:
        actors = {node['actor'] for node in previous['nodes'].values()}
        for actor in actors:
            context['hp'].pop(str(actor),None)
        context['dead'] = [actor for actor in context['dead'] if actor not in actors]
    context['zhangjing'] = dict(token=uuid.uuid4().hex,
        round=1 if previous is None else previous['round']+1,serial=0,phase='setup',started_ms=None,
        cycle=0,next_charge_ms=None,next_basic_ms=None,collisions=0,angry=False,nodes={},charge=None,
        rope=None,rope_ready_ms=0,weak_ms=None,
        ground_task=dict(batch='spawn',kind='spawn',points=copy.deepcopy(resources()['points'][str(context['map_id'])])),
        earthquake=initial_earthquake(),flow_fire=None,chain=initial_chain())


def validate_saved(state, context):
    if (type(state) is not dict or not FIELDS <= set(state) <= FIELDS | {'earthquake','flow_fire','chain'}
            or context['map_id'] not in MAPS):
        raise ValueError('张菁存档字段或地图不符')
    if (type(state['token']) is not str or len(state['token'])!=32
            or any(c not in '0123456789abcdef' for c in state['token'])
            or state['phase'] not in ('setup','mounted','weak','after_opening','done','closed')
            or type(state['angry']) is not bool):
        raise ValueError('张菁场次或阶段不符')
    for key in ('round','serial','cycle','collisions','rope_ready_ms'):
        if type(state[key]) is not int or state[key]<0:
            raise ValueError('张菁持久计数非法 '+key)
    if state['round']<1 or state['collisions']>4:
        raise ValueError('张菁场次或四撞计数非法')
    for key in ('started_ms','next_charge_ms','next_basic_ms','weak_ms'):
        if state[key] is not None and (type(state[key]) is not int or state[key]<0):
            raise ValueError('张菁持久时刻非法 '+key)
    if state['phase'] in ('weak','after_opening') and (state['collisions']!=4 or state['weak_ms'] is None):
        raise ValueError('张菁四撞弱状态缺少来源')
    placements = {p['key']:p for p in resources()['points'][str(context['map_id'])]}
    if type(state['nodes']) is not dict or state['nodes'] and set(state['nodes'])!=set(placements):
        raise ValueError('张菁马柱原键不符')
    if (state['phase']=='setup' and state['nodes'] or state['phase'] in ('mounted','weak','after_opening')
            and set(state['nodes'])!=set(placements)):
        raise ValueError('张菁阶段与马柱身份不符')
    actors = set()
    for key,node in state['nodes'].items():
        original = placements[key]
        if (type(node) is not dict or set(node)!={'key','kind','template','actor','position','wire','claimed','born_ms'}
                or any(node[k]!=original[k] for k in ('key','kind','template'))
                or type(node['actor']) is not int or node['actor']<=0 or node['actor'] in actors
                or str(node['actor']) not in context['hp'] or type(node['claimed']) is not bool
                or type(node['born_ms']) is not int or node['born_ms']<0):
            raise ValueError('张菁节点来源或HP不符')
        actors.add(node['actor'])
        for field in ('position','wire'):
            point = node[field]
            if (type(point) is not list or len(point)!=4 or type(point[3]) is not int
                    or any(type(v) not in (int,float) or not math.isfinite(v) for v in point)):
                raise ValueError('张菁地形坐标不符')
        if node['kind']=='post' and node['position'][:2]!=[original['x'],original['y']]:
            raise ValueError('张菁木桩原XY变化')
    task = state['ground_task']
    if task is not None:
        if type(task) is not dict or set(task)!={'batch','kind','points'} or task['kind'] not in ('spawn','path'):
            raise ValueError('张菁地形任务不符')
        if task['kind']=='spawn':
            if state['phase']!='setup' or task['batch']!='spawn' or task['points']!=list(placements.values()):
                raise ValueError('张菁出生原摆点不符')
        else:
            if (task['batch']!='path:'+str(state['cycle']) or len(task['points'])!=5
                    or state['charge'] is None or state['charge']['status']!='ground'):
                raise ValueError('张菁冲锋地形轮次不符')
            for index,point in enumerate(task['points']):
                if (set(point)!={'key','x','y','layer'} or point['key']!='path:'+str(index)
                        or any(type(point[k]) is not int for k in ('x','y','layer'))):
                    raise ValueError('张菁冲锋采样点不符')
    charge = state['charge']
    if charge is not None:
        if (type(charge) is not dict or set(charge)!={'cycle','status','origin','wire','direction','at_ms','due_ms','path','wires'}
                or state['phase']!='mounted' or charge['cycle']!=state['cycle']
                or charge['status'] not in ('warning','ground','rushing')
                or type(charge['at_ms']) is not int or charge['at_ms']<0 or type(charge['due_ms']) is not int
                or charge['due_ms']-charge['at_ms']!=rules()['charge_cast_ms']):
            raise ValueError('张菁冲锋读条不符')
        for key,size in (('origin',4),('wire',4),('direction',2)):
            if (type(charge[key]) is not list or len(charge[key])!=size
                    or any(type(v) not in (int,float) or not math.isfinite(v) for v in charge[key])):
                raise ValueError('张菁冲锋位置或方向不符')
        if not math.isclose(math.hypot(*charge['direction']),1.,abs_tol=1e-9):
            raise ValueError('张菁冲锋方向未归一')
        for key in ('path','wires'):
            points = charge[key]
            if type(points) is not list or len(points)!=(5 if charge['status']=='rushing' else 0):
                raise ValueError('张菁冲锋路径阶段不符')
            for point in points:
                if (type(point) is not list or len(point)!=4 or type(point[3]) is not int
                        or any(type(v) not in (int,float) or not math.isfinite(v) for v in point)):
                    raise ValueError('张菁冲锋路径坐标不符')
        if (charge['status']=='ground')!=(task is not None and task['kind']=='path'):
            raise ValueError('张菁冲锋与地形任务不符')
    rope = state['rope']
    if rope is not None:
        if (type(rope) is not dict or set(rope)!={'key','cycle','at_ms','until_ms'}
                or rope['key'] not in placements or placements[rope['key']]['kind']!='post'
                or type(rope['cycle']) is not int or rope['cycle']!=state['cycle']
                or type(rope['at_ms']) is not int or type(rope['until_ms']) is not int
                or rope['at_ms']<0 or rope['until_ms']-rope['at_ms']!=rules()['rope_window_ms']
                or charge is None or charge['status']!='rushing'):
            raise ValueError('张菁挂索来源或有效期不符')
    if state['phase'] in ('done','closed','after_opening'):
        if task is not None or charge is not None or rope is not None or any(not n['claimed'] for n in state['nodes'].values()):
            raise ValueError('张菁已退休状态仍有活动机关')
    if 'earthquake' in state:
        validate_earthquake(state['earthquake'],state['phase'],context['map_id'])
    validate_fire(state.get('flow_fire'),state['phase'])
    validate_chain(state.get('chain'),state['phase'])


def path_contact(step, point, radius, height):
    """已提交地形路径首次进入柱圆的物理时刻，独立于EventRead捕获时刻。"""
    elapsed = 0.
    for index,length in enumerate(step['lengths']):
        a,b = step['path'][index:index+2]
        dx,dy = b[0]-a[0],b[1]-a[1]
        square = dx*dx+dy*dy
        if square and a[3]==b[3]==point[3]:
            center = ((point[0]-a[0])*dx+(point[1]-a[1])*dy)/square
            radial = (a[0]+center*dx-point[0])**2+(a[1]+center*dy-point[1])**2
            if radial<=radius*radius:
                half = math.sqrt(max(0.,radius*radius-radial)/square)
                entry,leave = max(0.,center-half),min(1.,center+half)
                if entry<=leave and abs(a[2]+entry*(b[2]-a[2])-point[2])<=height:
                    return step['begin']+(elapsed+entry*length)/rules()['speed_cm_s']
        elapsed += length
    return None


@dataclass(frozen=True)
class ZhangHit(HazardHit):
    at: float = 0.
    token: str = ''
    round: int = 0
    kind: str = ''
    key: str = ''
    connected: bool = True
    schedule_ms: int = 0
    origin: tuple = ()
    origin_wire: tuple = ()
    direction: tuple = ()
    cycle: int = 0
    collision_key: str = ''

    @property
    def receipt(self):
        return f'zhangjing:{self.token}:{self.round}:{self.serial}:{self.kind}:{self.cycle}'

    def validate(self):
        m = self.controller
        if (not m.active() or m.token!=self.token or m.saved['round']!=self.round
                or m.saved['serial']!=self.serial or m.boss['hp'][0]<=0 or m.issued is not self):
            raise ValueError('张菁来袭场次已变化')
        if self.kind=='basic':
            if self.source is not m.boss or m.saved['next_basic_ms']!=self.schedule_ms:
                raise ValueError('张菁普攻来源或时刻已变化')
        elif self.kind in ('quake_bind','quake'):
            m.earthquake.validate_hit(self)
        elif self.kind=='fire_ring':
            m.fire.validate_hit(self)
        elif self.kind=='horse_fire':
            m.fire.trail.validate_hit(self)
        elif self.kind=='chain_damage':
            m.chain.validate_hit(self)
        else:
            charge = m.saved['charge']
            spec = m.saved['nodes']['horse']
            if (charge is None or charge['status']!='rushing' or charge['cycle']!=self.cycle
                    or self.source is not m.nodes[spec['actor']] or self.source_actor!=spec['actor']):
                raise ValueError('张菁冲锋来源或轮次已变化')
        physical,wire = npc_position(self.source,self.at)
        if tuple(physical)!=self.origin or tuple(wire)!=self.origin_wire:
            raise ValueError('张菁事件捕获位置已变化')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        self.validate()
        r = self.controller.r
        if self.ordinary_skill:
            caster = replace(r._npc(self.source,context={'_juezhi_event_read':self.controller.read}),position=self.origin)
            catalog = r._npc_data()
            if self.kind=='quake':
                key = str(self.skill_id)
                node = catalog['nodes'][key]
                # 站在围墙内时，地面冲击以平面范围命中尚未解控的人。
                reach = max(node['selection']['range'],math.dist(self.origin[:3],defender.position[:3]))
                node = dict(node,selection=dict(node['selection'],distanceMax=reach))
                catalog = dict(catalog,nodes={**catalog['nodes'],key:node})
            elif self.kind=='fire_ring':
                caster = replace(caster,position=tuple(self.controller.fire.saved['origin']))
                key = str(self.skill_id)
                node = catalog['nodes'][key]
                reach = math.dist(caster.position[:3],defender.position[:3])
                node = dict(node,selection=dict(node['selection'],distanceMin=0,distanceMax=reach))
                catalog = dict(catalog,nodes={**catalog['nodes'],key:node})
            plan = quote_npc_attack(self.skill_id,caster,defender,policy=POLICY,rng=r.rng,
                catalog_data=catalog,aggregate_combo=False,incoming=incoming,
                incoming_modifiers=incoming_modifiers,now=self.at)
        else:
            plan = HazardHit.quote(self,defender,incoming=incoming,incoming_modifiers=incoming_modifiers)
            plan['hits'][0]['hit'] = self.connected
        plan.update(document_receipt=self.receipt,zhangjing_kind=self.kind,connected=self.connected)
        if self.kind in ('quake_bind','quake'):
            plan['notes'] = ['地崩山摧沿用原子技能伤害，阶段门槛及解控腾空判定采用离线规则。']
        elif self.kind=='fire_ring':
            plan['notes'] = ['流火沿用原火环伤害，波速和逐人命中采用单人规则。']
        elif self.kind in ('horse_fire','chain_damage'):
            plan['notes'] = [self.environment_note]
        else:
            plan['notes'] = ['本体原16倍率与职业防御。冲锋122原零伤，几何、挂索、四撞和时序按明示LOCAL。']
        return plan

    def committed(self):
        if self.receipt not in self.controller.r.context['casts']:
            raise ValueError('张菁来袭缺少同Store回执')


class ZhangJing:
    def __init__(self, runtime):
        self.r,self.boss = runtime,runtime.boss
        if self.boss['row']['template_id']!=resources()['bosses'][str(runtime.context['map_id'])]:
            raise ValueError('张菁原模板不符')
        self.boss.update(control_immune=True,control_immune_source=2122)
        self.pending = self.issued = self.command = None
        self.read = self.read_signature = None
        self.nodes,self.ground = {},{}
        self.native_rope = NativeRope(self)
        self.earthquake = Earthquake(self)
        self.fire = FireRings(self,self.earthquake.arena)
        self.chain = Chain(self,self.earthquake.arena)
        self.ground_query = self.ground_batch = self.ground_deadline = None
        self.warning_installed_at = None
        self.weak_installed_at = 0.
        self.history = []
        self.closed = False

    def project(self, npc):
        from native_career_action_read import now
        state = self.saved
        if npc.actor_id==self.boss['actor']:
            marker = 'zhangjing_boss_projection'
            if marker in npc.adapter_notes:
                return npc
            at = now(self.r)
            weak = (state['phase']=='weak' and at<self.weak_due()) or self.fire.weak(at)
            stats = npc.stats
            if weak:
                stats = replace(stats,evasion_rate=max(0.,stats.evasion_rate-999),tenacity=max(0.,stats.tenacity-999))
            return replace(npc,hp_floor=self.earthquake.floor(npc) if state['collisions']==4 else 1,
                stats=stats,outgoing_hp_multiplier=npc.outgoing_hp_multiplier*(rules()['anger_multiplier'] if state['angry'] else 1.),
                adapter_notes=(*npc.adapter_notes,marker))
        node = self.nodes.get(npc.actor_id)
        if node is None:
            return npc
        spec = state['nodes'][node['key']]
        horse = spec['kind']=='horse'
        rushing = state['charge'] is not None and state['charge']['status']=='rushing'
        stats = npc.stats
        marker = 'zhangjing_horse_weak_projection'
        notes = npc.adapter_notes
        if horse and state['phase']=='weak' and now(self.r)<self.weak_due() and marker not in notes:
            stats = replace(stats,evasion_rate=max(0.,stats.evasion_rate-999),tenacity=max(0.,stats.tenacity-999))
            notes = (*notes,marker)
        return replace(npc,enemy=horse and not spec['claimed'],visible=node['visible'],
            hp_floor=1 if horse else 0,hp_damage_multiplier=0. if horse and rushing else npc.hp_damage_multiplier,
            stats=stats,adapter_notes=notes)

    def close_state(self, state, phase):
        state.update(phase=phase,next_charge_ms=None,next_basic_ms=None,charge=None,rope=None,ground_task=None)
        cancel_chain(state)
        if 'earthquake' in state:
            state['earthquake']['event'] = None
        fire = state.get('flow_fire')
        if fire is not None and fire['phase']!='done':
            state['flow_fire'] = None
        for node in state['nodes'].values():
            node['claimed'] = True

    def prepare_stage(self, draft, *, resetting=False, rng=None):
        if resetting or draft.travel['instance'] is None:
            return
        self.validate_store(draft)
        if self.pending is not None:
            return
        context = draft.travel['instance']
        state = context['zhangjing']
        if state['phase'] in ('done','closed'):
            return
        if draft.powers[0][0]<=0:
            self.close_state(state,'closed')
            return
        hp,maximum = context['hp'][str(self.boss['actor'])]
        if hp<=0:
            self.close_state(state,'done')
            return
        if not self.fire.before_earthquake(state,hp,maximum):
            self.earthquake.prepare_stage(state,hp,maximum)
        horse = state['nodes'].get('horse')
        if horse is not None and not horse['claimed']:
            horse_hp,horse_max = context['hp'][str(horse['actor'])]
            if horse_hp*100<horse_max*rules()['anger_percent']:
                state['angry'] = True
        damaged = any(context['hp'][actor][0]<value[0] for actor,value in self.r.context['hp'].items()
            if actor in context['hp'])
        if state['started_ms'] is None and damaged:
            at = self.at_ms()
            state.update(started_ms=at,next_basic_ms=at+rules()['basic_period_ms'])
            if state['phase']=='mounted':
                state['next_charge_ms'] = at+rules()['first_charge_ms']

    def marker(self, kind, change, install=None):
        draft = copy.deepcopy(self.r.store.state)
        change(draft)
        context = draft.travel['instance']
        receipt = f'zhangjing:{self.token}:{self.saved["round"]}:{self.saved["serial"]}:marker:{kind}'
        context['casts'] = (context['casts']+[receipt])[-256:]
        context['zhangjing']['serial'] += 1
        self.prepare_stage(draft)
        def finish():
            self.r._commit(draft)
            self.sync_nodes()
            self.r.emit('zhangjing_marker_committed',marker_kind=kind,receipt=receipt)
            return [] if install is None else install()
        return self.seal(draft,finish,kind=kind)

    def spawn(self):
        task,at = self.saved['ground_task'],self.at_ms()
        def change(draft):
            context = draft.travel['instance']
            state = context['zhangjing']
            for point in task['points']:
                key = point['key']
                identity = f'{self.r.instance}:{self.token}:{self.saved["round"]}:{key}'
                actor = (2<<48)|int.from_bytes(hashlib.sha256(identity.encode()).digest()[:6],'big')
                maximum = int(resources()['npcs'][str(point['template'])]['attributes']['nMAX_HP'])
                state['nodes'][key] = dict(key=key,kind=point['kind'],template=point['template'],actor=actor,
                    claimed=False,born_ms=at,**copy.deepcopy(self.ground[key]))
                context['hp'][str(actor)] = [maximum,maximum]
            state.update(phase='mounted',ground_task=None)
            if state['started_ms'] is not None:
                state['next_charge_ms'] = at+rules()['first_charge_ms']
        def install():
            self.cancel_ground()
            return self.refresh_nodes()
        return self.marker('spawn',change,install)

    def aim(self, point):
        horse = self.nodes[self.saved['nodes']['horse']['actor']]
        origin,wire = npc_position(horse,self.r.clock())
        dx,dy = point[0]-origin[0],point[1]-origin[1]
        length = math.hypot(dx,dy)
        direction = [dx/length,dy/length] if length else [1.,0.]
        at = self.at_ms()
        def change(draft):
            state = draft.travel['instance']['zhangjing']
            state['cycle'] += 1
            state['next_charge_ms'] = None
            state['charge'] = dict(cycle=state['cycle'],status='warning',origin=list(origin),wire=list(wire),
                direction=direction,at_ms=at,due_ms=at+rules()['charge_cast_ms'],path=[],wires=[])
        def install():
            self.warning_installed_at = self.r.clock()
            self.r.flow = (self.r.flow+1)&65535
            return [build_cast_visual_probe(rules()['charge_skill'],horse['actor'],self.r.flow,
                routine=0x101,caster_direction=math.atan2(direction[1],direction[0]))]
        return self.marker('aim',change,install)

    def warning_due(self):
        charge = self.saved['charge']
        return max(charge['due_ms']/1000,self.warning_installed_at+rules()['charge_cast_ms']/1000)

    def request_path(self):
        charge = self.saved['charge']
        x,y,_,layer = charge['origin']
        ux,uy = charge['direction']
        points = [dict(key='path:'+str(i),x=round(x+ux*rules()['charge_length_cm']*i/4),
            y=round(y+uy*rules()['charge_length_cm']*i/4),layer=layer) for i in range(5)]
        def change(draft):
            state = draft.travel['instance']['zhangjing']
            state['charge']['status'] = 'ground'
            state['ground_task'] = dict(batch='path:'+str(state['cycle']),kind='path',points=points)
        return self.marker('path_ground',change)

    def start_path(self):
        task,charge = self.saved['ground_task'],self.saved['charge']
        path = [self.ground[p['key']]['position'] for p in task['points']]
        wires = [self.ground[p['key']]['wire'] for p in task['points']]
        path[0],wires[0] = list(charge['origin']),list(charge['wire'])
        lengths = [math.dist(a[:3],b[:3]) for a,b in zip(path,path[1:])]
        if not sum(lengths):
            raise ValueError('张菁原4000cm路径没有长度')
        actor = self.saved['nodes']['horse']['actor']
        direction = math.atan2(charge['direction'][1],charge['direction'][0])
        def change(draft):
            state = draft.travel['instance']['zhangjing']
            state['charge'].update(status='rushing',path=path,wires=wires)
            state['ground_task'] = None
        def install():
            self.cancel_ground()
            at = self.r.clock()
            node = self.nodes[actor]
            node.update(step=dict(begin=at,end_at=at+sum(lengths)/rules()['speed_cm_s'],
                path=copy.deepcopy(path),wires=copy.deepcopy(wires),lengths=lengths),
                walk_speed=rules()['speed_cm_s'],owned_facing_radians=direction,owned_facing_verified=True,
                owned_facing_origin='LOCAL原XY地形路径')
            return [build_npc_walk_speed(actor,rules()['speed_cm_s']),
                _npc_ground_path(actor,wires,direction,speed=rules()['speed_cm_s'])]
        return self.marker('path_start',change,install)

    def stop_horse(self):
        spec = self.saved['nodes']['horse']
        node = self.nodes[spec['actor']]
        node.update(physical=tuple(spec['position']),wire=tuple(spec['wire']),step=None)
        speed = int(node['row']['original_definition']['attributes']['nBattleSpeed'])
        node['walk_speed'] = speed
        return [build_npc_stop(node['actor'],tuple(round(v) for v in node['wire']),node['owned_facing_radians']),
            build_npc_walk_speed(node['actor'],speed)]

    def weak_due(self):
        return max(self.saved['weak_ms']/1000,self.weak_installed_at+rules()['weak_ms']/1000)

    def prepare_incoming_hit(self, hit, draft, plan, incoming, control):
        state = draft.travel['instance']['zhangjing']
        at = round(hit.at*1000)
        if hit.kind=='basic':
            state['next_basic_ms'] = at+rules()['basic_period_ms']
        elif hit.kind in ('quake_bind','quake'):
            self.earthquake.prepare_hit(state,hit,control)
        elif hit.kind=='fire_ring':
            state['flow_fire']['hit'] = True
        elif hit.kind=='horse_fire':
            state['flow_fire']['trail']['ready_ms'] = at+self.fire.trail.rule['tick_ms']
        elif hit.kind=='chain_damage':
            self.chain.prepare_hit(state,hit)
        else:
            state['nodes']['horse'].update(position=list(hit.origin),wire=list(hit.origin_wire))
            state.update(charge=None,rope=None,next_charge_ms=at+rules()['charge_cd_ms'])
            if hit.collision_key:
                state['collisions'] += 1
                if state['collisions']==rules()['collisions']:
                    state.update(phase='weak',weak_ms=at+rules()['weak_ms'],next_charge_ms=None)
                    cancel_chain(state)
        state['serial'] += 1
        self.prepare_stage(draft)
        return None

    def issue(self, point, kind, *, collision_key='', schedule=None):
        state = self.saved
        source = self.boss if kind=='basic' else self.nodes[state['nodes']['horse']['actor']]
        at = self.r.clock()
        origin,wire = npc_position(source,at)
        skill = rules()['basic_skills'][str(self.r.context['map_id'])] if kind=='basic' else rules()['charge_skill']
        connected = point[3]==origin[3] and abs(point[2]-origin[2])<=rules()['height_cm']
        connected = connected and math.dist(point[:3],origin[:3])<= (300 if kind=='basic' else rules()['charge_width_cm']/2)
        hit = ZhangHit(self,state['serial'],(source['actor'],),tuple(point),0,
            skill_id=skill,source_actor=source['actor'],ordinary_skill=skill if kind=='basic' and connected else 0,
            at=at,token=self.token,round=state['round'],kind=kind,key='' if kind=='basic' else 'horse',
            connected=bool(connected),schedule_ms=state['next_basic_ms'] if kind=='basic' else round(schedule*1000),
            origin=tuple(origin),origin_wire=tuple(wire),direction=() if kind=='basic' else tuple(state['charge']['direction']),
            cycle=state['cycle'],collision_key=collision_key)
        return self.issue_hit(hit)

    def issue_hit(self, hit):
        self.issued = hit
        from native_juezhi_event_read import capture
        capture(self,hit)
        return self.r._attack(hit.position,environment=hit)

    def enqueue(self, command):
        if (self.command is not None or self.pending is not None or not self.active()
                or command['actor']!=str(self.r.mall.actor) or command['mechanic_token']!=self.token
                or command['mechanic_round']!=self.saved['round']):
            raise ValueError('张菁指令本人或场次不符')
        parts = command['operation'].split('.')
        if (len(parts)!=3 or parts[:2]!=['zhang','rope'] or parts[2] not in self.saved['nodes']
                or self.saved['nodes'][parts[2]]['kind']!='post'):
            raise ValueError('张菁绊马目标不符')
        self.command = copy.deepcopy(command)

    def can_rope(self, post, point, at):
        state = self.saved
        origin = post['position']
        return (state['phase']=='mounted' and post['kind']=='post' and not post['claimed']
                and at>=state['rope_ready_ms'] and point[3]==origin[3]
                and abs(point[2]-origin[2])<=rules()['height_cm']
                and math.dist(point[:3],origin[:3])<=rules()['rope_range_cm'])

    def command_poll(self, point):
        command,state,at = self.command,self.saved,self.at_ms()
        key = command['operation'].split('.')[2]
        post = state['nodes'][key]
        origin = post['position']
        charge = state['charge']
        if not self.can_rope(post,point,at):
            return self.finish_command(command,'rejected','绊马需开场、柱旁200cm及10秒冷却就绪。')
        horse = self.nodes[state['nodes']['horse']['actor']]
        physical,wire = npc_position(horse,self.r.clock())
        timely = (charge is not None and charge['status']=='rushing'
            and physical[3]==origin[3] and abs(physical[2]-origin[2])<=rules()['height_cm']
            and math.dist(physical[:3],origin[:3])<=rules()['rope_trigger_cm'])
        def change(draft):
            value = draft.travel['instance']['zhangjing']
            value['rope_ready_ms'] = at+rules()['rope_cd_ms']
            if timely:
                value['rope'] = dict(key=key,cycle=value['cycle'],at_ms=at,until_ms=at+rules()['rope_window_ms'])
            else:
                value.update(charge=None,rope=None,ground_task=None,next_charge_ms=at+rules()['charge_cd_ms'])
                value['nodes']['horse'].update(position=list(physical),wire=list(wire))
        def install():
            packets = self.finish_command(command,'executed','挂索已保存。' if timely else '提前绊马已停马，本次不计撞柱。')
            if not timely:
                self.cancel_ground()
                packets.extend(self.stop_horse())
            return packets
        return self.marker('rope' if timely else 'early_rope',change,install)

    def poll(self):
        if self.pending is not None:
            return self.retry()
        if not self.active():
            return []
        packets = self.refresh_nodes()
        if self.earthquake.escape_queued:
            return packets+self.earthquake.release()
        if self.expired():
            def change(draft):
                value = draft.travel['instance']['zhangjing']
                value['phase'] = 'after_opening'
                for node in value['nodes'].values():
                    node['claimed'] = True
            return packets+self.marker('weak_finished',change)
        fire_end = self.fire.expire()
        if fire_end is not None:
            return packets+fire_end
        sample = self.r._sample()
        if sample is None:
            return packets
        point,at = sample[0],self.r.clock()
        leash = max(3000,int(self.boss['row']['original_definition']['attributes']['nChaseRange']))
        center = self.boss.get('leash_center',self.boss['spawn_physical'])
        if self.boss['aggro'] and math.dist(point[:3],center[:3])>leash:
            return packets+self.r._reset_leash(point)
        state = self.saved
        if state['phase'] in ('done','closed'):
            return packets
        fire_packets = self.fire.poll()
        if fire_packets is not None:
            return packets+fire_packets
        quake_packets = self.earthquake.poll()
        if quake_packets is not None:
            return packets+quake_packets
        task = state['ground_task']
        if task is not None:
            self.poll_ground()
            if self.ground:
                return packets+(self.spawn() if task['kind']=='spawn' else self.start_path())
        charge = state['charge']
        if charge is not None and charge['status']=='rushing':
            horse = self.nodes[state['nodes']['horse']['actor']]
            step = horse['step']
            rope = state['rope']
            if rope is not None:
                post = state['nodes'][rope['key']]['position']
                contact = path_contact(step,post,rules()['post_radius_cm'],rules()['height_cm'])
                if contact is not None and rope['at_ms']/1000<=contact<=rope['until_ms']/1000 and at>=contact:
                    return packets+self.issue(point,'charge',collision_key=rope['key'],schedule=contact)
            if at>=step['end_at']:
                return packets+self.issue(point,'charge',schedule=step['end_at'])
        if charge is not None and charge['status']=='warning' and at>=self.warning_due():
            return packets+self.request_path()
        if self.command is not None:
            return packets+self.command_poll(point)
        if state['next_charge_ms'] is not None and at>=state['next_charge_ms']/1000:
            return packets+self.aim(point)
        chain_packets = self.chain.poll(point,sample[1],at)
        if chain_packets is not None:
            return packets+chain_packets
        if state['next_basic_ms'] is not None and at>=state['next_basic_ms']/1000 and state['phase']!='weak':
            return packets+self.issue(point,'basic')
        return packets

    def retry(self):
        proposal = self.pending
        if (self.r.store.state is not proposal['before'] or self.saved['serial']!=proposal['serial']
                or self.token!=proposal['token'] or self.saved['round']!=proposal['round']
                or vars(proposal['draft'])!=proposal['content']):
            raise ValueError('张菁原before/draft/完整内容已变化')
        if proposal['hit'] is not None:
            proposal['hit'].validate()
        rng,flow = self.r.rng.getstate(),self.r.flow
        self.r.rng.setstate(proposal['rng'])
        self.r.flow = proposal['flow']
        try:
            packets = proposal['finish']()
        except Exception:
            if self.r.store.state is proposal['before']:
                self.r.rng.setstate(rng)
                self.r.flow = flow
            raise
        if self.r.store.state is not proposal['draft']:
            raise ValueError('张菁安装尾段未提交原draft')
        hit,plan = proposal['hit'],proposal['plan']
        if hit is not None:
            row = dict(receipt=hit.receipt,at=hit.at,schedule_ms=hit.schedule_ms,
                committed_at=self.r.clock(),connected=hit.connected,source_actor=hit.source_actor,
                skill_id=hit.skill_id,origin=list(hit.origin),origin_wire=list(hit.origin_wire),position=list(hit.position),
                collision_key=hit.collision_key,cycle=hit.cycle,damage=plan['damage'],incoming_damage=plan['incoming_damage'],
                hp_before=plan['expected_hp'],hp_after=plan['new_hp'])
            self.history.append(dict(kind=hit.kind,**row))
            self.r.emit('zhangjing_hit_committed',hit_kind=hit.kind,**row)
            if not self.closed and hit.kind=='charge':
                packets.extend(self.stop_horse())
                if self.saved['phase']=='weak':
                    self.weak_installed_at = self.r.clock()
            elif not self.closed and hit.kind in ('quake_bind','quake'):
                packets.extend(self.earthquake.after_hit(hit))
            elif not self.closed and hit.kind=='horse_fire':
                self.fire.trail.ready_ms = self.at_ms()+self.fire.trail.rule['tick_ms']
            elif not self.closed and hit.kind=='chain_damage':
                self.chain.after_hit()
        if self.pending is proposal:
            self.pending = None
        self.issued = None
        if not self.closed:
            self.sync_nodes()
            packets.extend(self.refresh_nodes())
        return packets

    def snapshot(self):
        value = copy.deepcopy(self.saved)
        at = self.r.clock()
        charge = value['charge']
        deadline = None
        if charge is not None:
            if charge['status']=='warning':
                deadline = self.warning_due()
            elif charge['status']=='rushing':
                deadline = self.nodes[value['nodes']['horse']['actor']]['step']['end_at']
        operations = []
        for key,spec in value['nodes'].items():
            node = self.nodes.get(spec['actor'])
            if node is not None:
                spec['current_position'] = list(npc_position(node,at)[0])
            if spec['kind']=='post':
                operations.append(dict(id='zhang.rope.'+key,label='绊马 '+key,
                    enabled=value['phase']=='mounted' and not spec['claimed'] and at>=value['rope_ready_ms']/1000
                        and self.pending is None))
        title = '小仙女·开场绊马'
        help_text = '在柱旁2米内选柱使用绊马技能，也可通过导航挂索。马进入柱旁6米后挂索，1秒内实际撞柱才计数。提前拉索会停马。累计4撞，虚弱8秒。马气血低于69%时本体增伤25%。'
        fire = value.get('flow_fire')
        if fire is not None and fire['phase']!='done':
            title = '小仙女·流火'
            help_text = (f'第{fire["wave"]}波火环。把樱桃引向边缘，跳过火环并避开地火。' if fire['phase']=='ring'
                         else '流火已结束，抓紧虚弱时间输出。')
        elif self.earthquake.saved['event'] is not None:
            title = '小仙女·地崩山摧'
            help_text = '受缚时先用解控技能。五次红圈逐次结算，腾空时可以躲过当前一波。'
        elif self.chain.event is not None:
            title = '小仙女·相思暗缚'
            help_text = ('读条期间离开张菁周围的圆圈。' if self.chain.event['phase']=='warning'
                         else '远离锁链锚点21米即可断链。')
        return dict(kind='yihua_zhangjing_opening',**value,title=title,
            pending=self.pending is not None,operations=operations,charge_deadline=deadline,
            charge_seconds=None if deadline is None else max(0.,deadline-at),
            rope_cd_seconds=max(0.,value['rope_ready_ms']/1000-at),
            weak_seconds=max(0.,self.weak_due()-at) if value['phase']=='weak' else 0.,
            text=help_text,
            rule_basis='DOCUMENT_LOCAL及逐项LOCAL',unfinished=resources()['unfinished'],
            shared_verified=False,original_f_verified=False)

    def prepare_control(self, hit, plan, incoming):
        return self.earthquake.prepare_control(hit,plan,incoming)


    def expired(self):
        return self.active() and (self.earthquake.escape_queued
            or self.saved['phase']=='weak' and self.r.clock()>=self.weak_due())


    def bound(self):
        return self.active() and self.earthquake.bound()


    def reject_cast(self, skill):
        if self.pending is not None:
            return '张菁原提案待保存'
        if self.bound() and not self.earthquake.escape_skill(skill):
            return '地崩山摧束缚，先用解控'
        return None


    def accepted(self, key, cast):
        if self.pending is None and self.active():
            self.earthquake.accepted(key,cast)
        return []


    @property
    def saved(self):
        return self.r.context['zhangjing']


    @property
    def token(self):
        return self.saved['token']


    @property
    def bound_scope(self):
        return (self.r.c.active[0].entry_skills.actor, self.r.context['map_id'], self.r.scene, self.r.instance)


    def at_ms(self, at=None):
        from native_career_action_read import now
        return round((now(self.r) if at is None else at) * 1000)


    def active(self):
        return (not self.closed and self.r.active() and self.r.boss is self.boss
                and self.r.store.state.powers[0][0] > 0)


    def validate_store(self, draft):
        if self.pending is not None and draft is not self.pending['draft']:
            raise DamageRejected('zhangjing_pending')


    def store_committed(self):
        # 原finish_phase/installed仍需读取本批节点及HP，下一poll才同步显隐。
        return None


    def seal(self, draft, finish, *, kind, hit=None, plan=None, incoming=None):
        if self.pending is not None:
            raise ValueError('张菁已有待提交提案')
        self.pending = dict(before=self.r.store.state, draft=draft, content=copy.deepcopy(vars(draft)),
            finish=finish, kind=kind, hit=hit, plan=copy.deepcopy(plan), incoming=incoming, serial=self.saved['serial'],
            token=self.token, round=self.saved['round'], rng=self.r.rng.getstate(), flow=self.r.flow)
        return self.retry()


    def stage_phase(self, entry, packet, phase, draft, finish):
        def install():
            if self.r.c.active[0].entry_skills is not entry or entry.authorize(packet) is not phase:
                raise ValueError('张菁原玩家阶段已变化')
            return finish()
        return self.seal(draft, install, kind='player_phase')


    def seal_hit(self, hit, draft, plan, incoming, control, finish, *, prepared_node):
        return self.seal(draft, finish, kind=hit.kind, hit=hit, plan=plan, incoming=incoming)


    def open_stage(self, job, position):
        return None, []


    def inside(self, job, position):
        return None


    def block(self, job, position, plan):
        return None


    def ground_points(self):
        return [{k: p[k] for k in ('key','x','y','layer')} for p in self.saved['ground_task']['points']]


    def cancel_ground(self):
        if self.ground_query is not None:
            self.r.terrain.cancel_height(self.ground_query)
        self.ground_query = self.ground_batch = None
        self.ground_deadline = None
        self.ground.clear()


    def poll_ground(self):
        task = self.saved['ground_task']
        if self.ground_batch != task['batch']:
            self.cancel_ground()
            self.ground_batch = task['batch']
        if self.ground:
            return
        points = self.ground_points()
        if self.ground_query is None:
            from npc_terrain import HEIGHT_QUERY_SECONDS
            requested_at = self.r.terrain.clock()
            self.ground_query = self.r.terrain.request(self.r.scene, self.r.mall.actor,
                self.r.context['map_id'], points, round(self.boss['wire'][2]))
            if self.ground_query is not None:
                self.ground_deadline = requested_at + HEIGHT_QUERY_SECONDS
            return
        answer = self.r.terrain.take(self.ground_query)
        if answer is None:
            if self.r.terrain.clock() >= self.ground_deadline:
                self.r.terrain.cancel_height(self.ground_query)
                self.ground_query = self.ground_deadline = None
            return
        self.ground_query = self.ground_deadline = None
        if answer.get('timeout'):
            return
        if answer['scene'] != self.r.scene:
            raise ValueError('张菁地形场景不符')
        values = {row['key']: row for row in answer['points']}
        ground = {}
        for point in points:
            row = values[point['key']]
            if not row['ok']:
                return
            if ((row['x'], row['y'], row['layer']) != (point['x'], point['y'], point['layer'])
                    or not math.isfinite(row['physical_z']) or not 0 <= round(row['wire_z']) < 2**24):
                raise ValueError('张菁地形坐标不符')
            ground[point['key']] = dict(position=[row['x'], row['y'], row['physical_z'], row['layer']],
                wire=[row['x'], row['y'], round(row['wire_z']), row['layer']])
        self.ground = ground


    def sync_nodes(self):
        self.boss['hp'] = tuple(self.r.context['hp'][str(self.boss['actor'])])
        for spec in self.saved['nodes'].values():
            node = self.nodes.get(spec['actor'])
            if node is not None:
                node['hp'] = tuple(self.r.context['hp'][str(spec['actor'])])


    def refresh_nodes(self):
        packets = []
        for spec in self.saved['nodes'].values():
            actor = spec['actor']
            if spec['claimed']:
                node = self.nodes.pop(actor, None)
                if node is not None:
                    if self.r.dungeon_units.pop(actor) is not node:
                        raise ValueError('张菁退休registry身份不符')
                    if node['visible']:
                        packets.append(build_npc_leave(actor))
                        node['visible'] = False
                continue
            if actor not in self.nodes:
                self.nodes[actor] = self.r.dungeon_units[actor] = self.node(spec)
            node = self.nodes[actor]
            visible = not spec['claimed'] and node['hp'][0] > 0
            if visible and not node['visible']:
                packets.extend(spawn_packets(node))
                if spec['kind']=='post':
                    tag = rules()['post_tag_projection']
                    packets.append(build_buff_add(actor,tag,actor,tag,0,run_forever=True))
            elif not visible and node['visible']:
                packets.append(build_npc_leave(actor))
            node['visible'] = visible
            node['enemy'] = visible and spec['kind']=='horse'
        return packets+self.native_rope.sync()+self.chain.refresh()


    def cleanup(self, *, send_leave=True):
        self.cancel_ground()
        packets = self.chain.clear(send_leave=send_leave)+self.fire.clear(send_leave=send_leave)+self.earthquake.clear()
        if self.command is not None:
            packets.extend(self.finish_command(self.command, 'rejected', '张菁场次已结束。'))
        packets.extend(self.native_rope.clear())
        for actor, node in self.nodes.items():
            if self.r.dungeon_units.pop(actor) is not node:
                raise ValueError('张菁清理registry身份不符')
            if node['visible']:
                if send_leave:
                    packets.append(build_npc_leave(actor))
                node['visible'] = False
        self.nodes.clear()
        self.pending = self.issued = None
        self.read = self.read_signature = None
        self.warning_installed_at = None
        self.closed = True
        self.r.c.active[0].entry_skills.cancel('zhangjing_cleanup')
        return packets


    def finish_command(self, command, status, message):
        portal = self.r.c.portal
        if portal is not None and 'native' not in command:
            portal.seen[command['command_id']] = status
            portal.last_result = dict(command_id=command['command_id'], status=status, message=message)
        self.command = None
        return self.native_rope.complete(command,status=='executed')


    def node(self, spec):
        attrs = resources()['npcs'][str(spec['template'])]['attributes']
        hp = tuple(self.r.context['hp'][str(spec['actor'])])
        return auxiliary_node(spec,attrs,hp,self.r.clock())


def auxiliary_node(spec, attrs, hp, at):
    dp = int(attrs['nMAX_DINGLI'])
    row = dict(boss_id=1, template_id=spec['template'], name=attrs['szName'], level=int(attrs['nLevel']),
        max_hp=hp[1], skills=[], position=dict(zip(('x','y','z','layer'),spec['wire'])),
        original_definition=dict(attributes=copy.deepcopy(attrs)))
    return dict(actor=spec['actor'], key=spec['key'], row=row, hp=hp, dingli=(dp,dp),
        physical=tuple(spec['position']), wire=tuple(spec['wire']), spawn_physical=tuple(spec['position']),
        spawn_wire=tuple(spec['wire']), visible=False, enemy=spec['kind']=='horse', service=False, target_is_boss=False,
        control_immune=True,control_immune_source=2122,aggro=False, phase=0, step=None, next_attack=0, last_move=at,
        skill_ready={}, skill_index=0, owned_facing_radians=0., owned_facing_verified=True,
        owned_facing_origin='LOCAL placement direction')


def spawn_packets(node):
    row = node['row']
    attrs = row['original_definition']['attributes']
    actor = node['actor']
    return [build_npc_spawn(NpcSpawn(actor, row['template_id'], *node['wire'][:3],
        layer=node['wire'][3], name=row['name'], level=row['level'], hp=node['hp'],
        camp=int(attrs['dwGang']), nature=int(attrs['dwAttitude']))),
        build_unit_powers(actor, hp=node['hp'], dingli=node['dingli'])]

