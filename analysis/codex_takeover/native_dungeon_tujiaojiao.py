"""屠娇娇单人可攻击刺客伏击。技能选择、追踪排程与波次为明示LOCAL。"""
import copy
from dataclasses import dataclass, replace
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import uuid

from native_dungeon_damage import DamageRejected, POLICY, quote_npc_attack
from native_dungeon_hazard import HazardHit
from native_dungeon_barrier_geometry import arenas
from native_facing_fact import project as facing_fact
from native_dungeon_packets import build_unit_powers, _npc_ground_path, build_npc_walk_speed, build_npc_stop
from native_dungeon_units import position as npc_position
from npc_protocol import NpcSpawn, build_npc_spawn, build_npc_leave
from npc_terrain import HEIGHT_QUERY_SECONDS
from skill_protocol import build_cast_visual_probe
from native_buff_protocol import build_buff_add
from native_dungeon_tujiaojiao_field import TuField, DAMAGE_SKILLS, validate_field

MAPS = (202541,202542)
FIELDS = {'token','round','serial','phase','started_ms','basic_next_ms','wave','wave_at_ms',
          'next_wave_ms','nodes','ground_task'}
NODE_FIELDS = {'key','template','skill','actor','position','wire','status','move','next_move_ms',
               'aim_at_ms','due_ms','direction'}
TERMINAL = ('resolved','dead','cancelled')


@lru_cache(maxsize=1)
def resources():
    return json.loads((Path(__file__).parent/'static/dungeons/erengu_tujiaojiao_assassin.json').read_bytes())


@lru_cache(maxsize=1)
def rules():
    return {key:row['value'] for key,row in resources()['rules'].items()}


def current(runtime):
    value = getattr(runtime,'document_mechanics',None)
    return value if type(value) is TuJiaoJiao else None


def damage_nodes():
    result = {}
    for skill in (20258001,20258014,20258015):
        row = resources()['skills'][str(skill)]
        f = row['fields']
        result[str(skill)] = dict(id=skill,fields={key:f[key] for key in (
            'm_eLifeDamageType','m_nLifeDamageValue','m_fLifeDamageFactor','m_fLifeDamageParam','m_fGongLiDamageFactor')},
            selection=dict(distanceMin=f['m_nNeedsDistanceMin'],distanceMax=f['m_nNeedsDistanceMax'],
                range=f['m_fSelectRange'],method=f['m_eSelectMethod'],modelType=f['m_eSelectModelType']),
            declared_subskills=[],cooldown=dict(length_ms=f['m_fCDLength']),cost_mp=f['m_nCostMP'],
            behavior_id=f['m_nBehaviorID'],has_logic=False,functions={},
            fixed_categories=[f['m_nCategory'+str(i)] for i in range(1,5)],
            original_row_sha256=row['sha256'],source='原技能标量，单人施放调度LOCAL')
    return result


def inside_rectangle(origin,direction,point):
    length,width,height = rules()['rectangle']
    if origin[3]!=point[3] or abs(origin[2]-point[2])>height:
        return False
    dx,dy = point[0]-origin[0],point[1]-origin[1]
    along = dx*math.cos(direction)+dy*math.sin(direction)
    across = -dx*math.sin(direction)+dy*math.cos(direction)
    return 0<=along<=length and abs(across)<=width/2 and math.dist(origin[:3],point[:3])<=length


def reset_draft(draft):
    c = draft.travel['instance']
    old = c.get('tujiaojiao')
    if old is not None:
        actors = {n['actor'] for n in old['nodes'].values()}
        for actor in actors:
            c['hp'].pop(str(actor),None)
        c['dead'] = [actor for actor in c['dead'] if actor not in actors]
    c['tujiaojiao'] = dict(token=uuid.uuid4().hex,round=1 if old is None else old['round']+1,
        serial=0,phase='fight',started_ms=None,basic_next_ms=None,wave=0,wave_at_ms=None,
        next_wave_ms=None,nodes={},ground_task=None)


def valid_point(value,layer,*,wire=False):
    if (type(value) is not list or len(value)!=4 or value[3]!=layer
            or any(type(v) not in (int,float) or not math.isfinite(v) for v in value)):
        raise ValueError('刺客持久地形坐标无效')
    if wire and (any(type(v) is not int for v in value) or not 0<=value[2]<2**24):
        raise ValueError('刺客wire坐标无效')


def validate_saved(s,context):
    if type(s) is not dict or set(s)-{'field'}!=FIELDS or context['map_id'] not in MAPS:
        raise ValueError('屠娇娇存档字段或地图不符')
    if (type(s['token']) is not str or len(s['token'])!=32
            or any(c not in '0123456789abcdef' for c in s['token']) or s['phase'] not in ('fight','done','closed')):
        raise ValueError('屠娇娇场次无效')
    for name in ('round','serial','wave'):
        if type(s[name]) is not int or s[name]<(1 if name=='round' else 0):
            raise ValueError('屠娇娇计数无效 '+name)
    for name in ('started_ms','basic_next_ms','wave_at_ms','next_wave_ms'):
        if s[name] is not None and (type(s[name]) is not int or s[name]<0):
            raise ValueError('屠娇娇时刻无效 '+name)
    if 'field' in s:
        validate_field(s['field'],context['map_id'])
    definitions = {row['key']:row for row in resources()['points'][str(context['map_id'])]}
    layer = resources()['boss_rows'][str(context['map_id'])]['position']['layer']
    if type(s['nodes']) is not dict or set(s['nodes'])-set(definitions):
        raise ValueError('刺客原节点键不符')
    actors = set()
    for key,node in s['nodes'].items():
        if (type(node) is not dict or set(node)!=NODE_FIELDS
                or any(node[f]!=definitions[key][f] for f in ('key','template','skill'))
                or type(node['actor']) is not int or not 0<node['actor']<2**64 or node['actor'] in actors
                or str(node['actor']) not in context['hp'] or node['status'] not in ('track','warning',*TERMINAL)):
            raise ValueError('刺客模板、身份或阶段不符')
        actors.add(node['actor'])
        valid_point(node['position'],layer)
        valid_point(node['wire'],layer,wire=True)
        for name in ('next_move_ms','aim_at_ms','due_ms'):
            if node[name] is not None and (type(node[name]) is not int or node[name]<0):
                raise ValueError('刺客期限不符')
        if type(node['next_move_ms']) is not int:
            raise ValueError('刺客移动期限必需')
        if (type(node['direction']) not in (float,int) or not math.isfinite(node['direction'])
                or (node['aim_at_ms'] is None)!=(node['due_ms'] is None)
                or node['aim_at_ms'] is not None and node['due_ms']-node['aim_at_ms']!=rules()['warning_ms']
                or node['status']=='warning' and node['aim_at_ms'] is None
                or node['status']=='track' and node['aim_at_ms'] is not None):
            raise ValueError('刺客预警状态不符')
        move = node['move']
        if move is not None:
            if (type(move) is not dict or set(move)!={'begin','end_at','path','wires','lengths'}
                    or type(move['begin']) not in (float,int) or type(move['end_at']) not in (float,int)
                    or not math.isfinite(move['begin']) or not math.isfinite(move['end_at'])
                    or not 0<=move['begin']<move['end_at'] or node['status']!='track'
                    or len(move['path'])!=4 or len(move['wires'])!=4 or len(move['lengths'])!=3):
                raise ValueError('刺客持久路径不符')
            for point in move['path']:
                valid_point(point,layer)
            for point in move['wires']:
                valid_point(point,layer,wire=True)
            lengths = [math.dist(a[:3],b[:3]) for a,b in zip(move['path'],move['path'][1:])]
            if lengths!=move['lengths'] or not math.isclose(move['end_at']-move['begin'],sum(lengths)/rules()['speed'],abs_tol=1e-7):
                raise ValueError('刺客原速度或路径长度不符')
    if (s['wave']==0)!=(s['wave_at_ms'] is None) or s['wave'] and set(s['nodes'])!=set(definitions):
        raise ValueError('刺客波次与原数量不符')
    task = s['ground_task']
    if task is not None:
        if type(task) is not dict or set(task)!={'kind','batch','key','points','origin','wire'} or task['kind'] not in ('spawn','move'):
            raise ValueError('刺客地形任务不符')
        if type(task['batch']) is not int or task['batch']<1 or s['phase']!='fight':
            raise ValueError('刺客地形场次不符')
        if task['kind']=='spawn':
            expected = [{k:v[k] for k in ('key','x','y','layer')} for v in definitions.values()]
            if task['points']!=expected or task['key'] is not None or task['origin'] is not None or task['wire'] is not None:
                raise ValueError('刺客出生地形必须原XY')
        else:
            if task['key'] not in s['nodes'] or s['nodes'][task['key']]['status']!='track' or len(task['points'])!=4:
                raise ValueError('刺客移动节点或四点不符')
            valid_point(task['origin'],layer)
            valid_point(task['wire'],layer,wire=True)
            for i,p in enumerate(task['points']):
                if (set(p)!={'key','x','y','layer'} or p['key']!=f'assassin:path:{task["batch"]}:{i}'
                        or p['layer']!=layer or any(type(p[k]) is not int for k in ('x','y','layer'))):
                    raise ValueError('刺客四点地形身份不符')
    if s['phase']!='fight' and (task is not None or s['basic_next_ms'] is not None
            or s['next_wave_ms'] is not None or any(n['status'] not in TERMINAL for n in s['nodes'].values())):
        raise ValueError('结束场次仍有待发票')


@dataclass(frozen=True)
class TuHit(HazardHit):
    at: float = 0.
    token: str = ''
    round: int = 0
    kind: str = ''
    key: str = ''
    connected: bool = True
    schedule_ms: int = 0
    origin: tuple = ()
    origin_wire: tuple = ()
    direction: float = 0.
    field_after: dict | None = None
    turned: bool = False

    @property
    def receipt(self):
        return f'tujiaojiao:{self.token}:{self.round}:{self.serial}:{self.kind}:{self.key}'

    def validate(self):
        m = self.controller
        source = self.source
        if (not m.active() or m.issued is not self or m.token!=self.token or m.saved['round']!=self.round
                or m.saved['serial']!=self.serial or source is None or source['hp'][0]<=0):
            raise ValueError('屠娇娇来袭场次或来源变化')
        if self.kind=='ambush':
            spec = m.saved['nodes'][self.key]
            if (m.nodes.get(self.source_actor) is not source or spec['actor']!=self.source_actor
                    or spec['status']!='warning' or spec['due_ms']!=self.schedule_ms
                    or spec['skill']!=self.skill_id or tuple(spec['position'])!=self.origin
                    or tuple(spec['wire'])!=self.origin_wire or spec['direction']!=self.direction):
                raise ValueError('刺客原锁定票据变化')
        elif self.kind in DAMAGE_SKILLS:
            if (source is not m.boss or self.skill_id!=DAMAGE_SKILLS[self.kind]
                    or self.field_after is None or self.ordinary_skill):
                raise ValueError('屠娇娇场地伤害来源变化')
        elif self.kind!='basic' or source is not m.boss:
            raise ValueError('屠娇娇来袭类型无效')

    def quote(self,defender,*,incoming,incoming_modifiers=None):
        self.validate()
        r = self.controller.r
        if self.kind in DAMAGE_SKILLS:
            plan = HazardHit.quote(self,defender,incoming=incoming,incoming_modifiers=incoming_modifiers)
            plan.update(tujiaojiao_kind=self.kind,connected=True)
            return plan
        if self.connected:
            # 原模板、原职业投影与Incoming来源位置共用首次capture。
            caster = replace(r._npc(self.source,context={'_juezhi_event_read':self.controller.read}),position=self.origin)
            plan = quote_npc_attack(self.skill_id,caster,defender,policy=POLICY,rng=r.rng,
                catalog_data=r._npc_data(),aggregate_combo=False,incoming=incoming,
                incoming_modifiers=incoming_modifiers,now=self.at)
        else:
            plan = HazardHit.quote(self,defender,incoming=incoming,incoming_modifiers=incoming_modifiers)
            plan['hits'][0]['hit'] = False
        plan.update(document_receipt=self.receipt,connected=self.connected,tujiaojiao_kind=self.kind)
        plan['notes'] = ['原来源模板与技能字段，LOCAL单人调度及矩形；原职业防御同Hit捕获。']
        return plan

    def committed(self):
        if self.receipt not in self.controller.r.context['casts']:
            raise ValueError('刺客来袭缺同Store回执')


class TuJiaoJiao:
    def __init__(self,runtime):
        self.r,self.boss = runtime,runtime.boss
        if self.boss['row']['template_id']!=resources()['bosses'][str(runtime.context['map_id'])]:
            raise ValueError('屠娇娇原模板不符')
        self.pending = self.issued = self.read = self.read_signature = None
        self.nodes,self.ground,self.warning_visible = {},{},{}
        self.warning_flows = {}
        self.warning_facing = {}
        self.arena = arenas()[str(self.r.context['map_id'])]['1']['shape']
        self.ground_query = self.ground_batch = self.ground_deadline = None
        self.wave_visible_at = None
        self.closed = False
        self.history = []
        self.field = TuField(self)

    def project(self,npc):
        if npc.actor_id==self.boss['actor']:
            return replace(npc,hp_floor=self.field.floor(npc.hp,npc.max_hp))
        node = self.nodes.get(npc.actor_id)
        return npc if node is None else replace(npc,hp_floor=0,enemy=True,visible=node['visible'])

    def close_state(self,state,phase):
        state.update(phase=phase,basic_next_ms=None,next_wave_ms=None,ground_task=None)
        for node in state['nodes'].values():
            if node['status'] not in TERMINAL:
                node.update(status='cancelled',move=None)

    def prepare_stage(self,draft,*,resetting=False,rng=None):
        if resetting or draft.travel['instance'] is None:
            return
        self.validate_store(draft)
        if self.pending is not None:
            return
        c = draft.travel['instance']
        s = c['tujiaojiao']
        if s['phase']!='fight':
            return
        if draft.powers[0][0]<=0:
            self.close_state(s,'closed')
        elif c['hp'][str(self.boss['actor'])][0]<=0:
            self.close_state(s,'done')
        else:
            if s['started_ms'] is None and c['hp'][str(self.boss['actor'])][0]<self.r.context['hp'][str(self.boss['actor'])][0]:
                at = self.at_ms()
                s.update(started_ms=at,basic_next_ms=at+rules()['basic_period_ms'],next_wave_ms=at)
            for node in s['nodes'].values():
                if c['hp'][str(node['actor'])][0]<=0 and node['status'] not in TERMINAL:
                    node.update(status='dead',move=None)
                    if s['ground_task'] is not None and s['ground_task']['key']==node['key']:
                        s['ground_task'] = None

    def marker(self,kind,change,install=None):
        draft = copy.deepcopy(self.r.store.state)
        change(draft)
        c = draft.travel['instance']
        receipt = f'tujiaojiao:{self.token}:{self.saved["round"]}:{self.saved["serial"]}:marker:{kind}'
        c['casts'] = (c['casts']+[receipt])[-256:]
        c['tujiaojiao']['serial'] += 1
        self.prepare_stage(draft)
        def finish():
            self.r._commit(draft)
            self.r.emit('tujiaojiao_marker_committed',marker_kind=kind,receipt=receipt)
            return [] if install is None else install()
        return self.seal(draft,finish,kind=kind)

    def retry(self):
        p = self.pending
        if (self.r.store.state is not p['before'] or self.saved['serial']!=p['serial']
                or self.token!=p['token'] or self.saved['round']!=p['round'] or vars(p['draft'])!=p['content']):
            raise ValueError('刺客原before/draft/完整内容变化')
        if p['hit'] is not None:
            p['hit'].validate()
        rng,flow = self.r.rng.getstate(),self.r.flow
        self.r.rng.setstate(p['rng'])
        self.r.flow = p['flow']
        try:
            packets = p['finish']()
        except Exception:
            if self.r.store.state is p['before']:
                self.r.rng.setstate(rng)
                self.r.flow = flow
            raise
        if self.r.store.state is not p['draft']:
            raise ValueError('刺客安装尾段未提交原draft')
        if p['hit'] is not None:
            hit,plan = p['hit'],p['plan']
            if hit.kind == 'ambush':
                self.warning_visible.pop(hit.key, None)
                self.warning_flows.pop(hit.key, None)
                self.warning_facing.pop(hit.key, None)
                if hit.turned:
                    packets.extend(self.r._notice('转身识破刺客，避开影残同戮。'))
                if not hit.connected:
                    self.r.flow = (self.r.flow+1)&65535
                    packets.insert(0, build_cast_visual_probe(hit.skill_id, hit.source_actor,
                        self.r.flow, routine=0x101, caster_direction=hit.direction))
            row = dict(receipt=hit.receipt,kind=hit.kind,key=hit.key,source=hit.source_actor,
                at=hit.at,schedule_ms=hit.schedule_ms,origin=hit.origin,position=hit.position,
                direction=hit.direction,committed_at=self.r.clock(),connected=hit.connected,turned=hit.turned,
                damage=plan['damage'],incoming_damage=plan['incoming_damage'],
                hp_before=plan['expected_hp'],hp_after=plan['new_hp'])
            self.history.append(row)
            self.r.emit('tujiaojiao_hit_committed', hit_kind=row['kind'], **{k:v for k,v in row.items() if k!='kind'})
        if self.pending is p:
            self.pending = None
        self.issued = None
        # 所有原职业expected_store/HP/定力/速度/来源尾段已经返回。
        if not self.closed:
            self.sync_nodes()
            packets.extend(self.refresh_nodes())
            packets.extend(self.field.view.sync(p['kind']))
        return packets

    def prepare_incoming_hit(self,hit,draft,plan,incoming,control):
        s = draft.travel['instance']['tujiaojiao']
        if hit.kind in DAMAGE_SKILLS:
            s['field'] = hit.field_after
        elif hit.kind=='ambush':
            s['nodes'][hit.key].update(status='resolved',move=None)
        else:
            s['basic_next_ms'] = round(hit.at*1000)+rules()['basic_period_ms']
        s['serial'] += 1
        self.prepare_stage(draft)
        return None

    def field_hit(self,kind,after,point,percent):
        s = self.saved
        origin,wire = npc_position(self.boss,self.r.clock())
        damage = max(1, self.r.store.state.powers[0][1]*percent//100)
        self.issued = hit = TuHit(self,s['serial'],(self.boss['actor'],),tuple(point),damage,
            skill_id=DAMAGE_SKILLS[kind],source_actor=self.boss['actor'],at=self.r.clock(),
            token=self.token,round=s['round'],kind=kind,origin=tuple(origin),origin_wire=tuple(wire),
            field_after=after,environment_note='千面修罗单人场地伤害，按最大气血比例结算。')
        from native_juezhi_event_read import capture
        capture(self,hit)
        return self.r._attack(hit.position,environment=hit)

    def facing(self):
        sample = self.r.entry_sample(self.r.scene,self.r.mall.actor,self.r.context['map_id'])
        return facing_fact(dict(scope=self.bound_scope),sample).get('original_native_facing')

    def turned(self,key,origin,point,facing):
        # 离线要求预警后转动至少90度，收招时朝向刺客的前方120度扇区。
        before = self.warning_facing[key]
        if before is None or facing is None or math.sumprod(before,facing)>1e-8:
            return False
        dx,dy = origin[0]-point[0],origin[1]-point[1]
        distance = math.hypot(dx,dy)
        return distance>0 and dx*facing[0]+dy*facing[1]>=distance/2

    def issue(self,point,key=None):
        s = self.saved
        spec = None if key is None else s['nodes'][key]
        node = self.boss if spec is None else self.nodes[spec['actor']]
        origin,wire = npc_position(node,self.r.clock())
        if spec is not None and origin[3]!=point[3]:
            def miss(draft):
                saved = draft.travel['instance']['tujiaojiao']
                saved['nodes'][key].update(status='resolved',move=None)
            return self.marker('other_layer:'+key,miss)
        direction = math.atan2(point[1]-origin[1],point[0]-origin[0]) if spec is None else spec['direction']
        connected = True if spec is None else inside_rectangle(origin,direction,point)
        turned = spec is not None and connected and self.turned(key,origin,point,self.facing())
        if turned:
            connected = False
        skill = rules()['basic_skill'] if spec is None else spec['skill']
        hit = TuHit(self,s['serial'],(node['actor'],),tuple(point),0,skill_id=skill,
            source_actor=node['actor'],ordinary_skill=skill if connected else 0,at=self.r.clock(),
            token=self.token,round=s['round'],kind='basic' if spec is None else 'ambush',key=key or '',
            connected=connected,turned=turned,schedule_ms=s['basic_next_ms'] if spec is None else spec['due_ms'],
            origin=tuple(origin),origin_wire=tuple(wire),direction=direction)
        self.issued = hit
        from native_juezhi_event_read import capture
        capture(self,hit)
        return self.r._attack(hit.position,environment=hit)

    def start_wave(self):
        points = [{k:v[k] for k in ('key','x','y','layer')} for v in resources()['points'][str(self.r.context['map_id'])]]
        def change(draft):
            s = draft.travel['instance']['tujiaojiao']
            s['ground_task'] = dict(kind='spawn',batch=s['serial']+1,key=None,points=points,origin=None,wire=None)
        return self.marker('wave_ground',change)

    def spawn(self):
        at = self.at_ms()
        definitions = resources()['points'][str(self.r.context['map_id'])]
        def change(draft):
            c = draft.travel['instance']
            s = c['tujiaojiao']
            old = {v['actor'] for v in s['nodes'].values()}
            for actor in old:
                c['hp'].pop(str(actor),None)
            c['dead'] = [v for v in c['dead'] if v not in old]
            s['wave'] += 1
            s.update(nodes={},wave_at_ms=at,next_wave_ms=at+rules()['wave_period_ms'],ground_task=None)
            for row in definitions:
                key = row['key']
                identity = f'{self.r.instance}:{self.token}:{s["round"]}:{s["wave"]}:{key}'
                actor = (2<<48)|int.from_bytes(hashlib.sha256(identity.encode()).digest()[:6],'big')
                hp = int(resources()['npcs'][str(row['template'])]['attributes']['nMAX_HP'])
                s['nodes'][key] = dict(key=key,template=row['template'],skill=row['skill'],actor=actor,
                    status='track',move=None,next_move_ms=at,aim_at_ms=None,due_ms=None,direction=0.,
                    **copy.deepcopy(self.ground[key]))
                c['hp'][str(actor)] = [hp,hp]
        def install():
            self.cancel_ground()
            self.warning_visible.clear()
            self.warning_flows.clear()
            self.warning_facing.clear()
            self.wave_visible_at = self.r.clock()
            return self.refresh_nodes()
        return self.marker('spawn',change,install)

    def cancel_ground(self):
        if self.ground_query is not None:
            self.r.terrain.cancel_height(self.ground_query)
        self.ground_query = self.ground_batch = self.ground_deadline = None
        self.ground.clear()

    def poll_ground(self):
        task = self.saved['ground_task']
        if self.ground_batch!=task['batch']:
            self.cancel_ground()
            self.ground_batch = task['batch']
        if self.ground:
            return
        if self.ground_query is None:
            self.ground_query = self.r.terrain.request(self.r.scene,self.r.mall.actor,self.r.context['map_id'],
                task['points'],round(self.boss['wire'][2]))
            self.ground_deadline = self.r.terrain.clock()+HEIGHT_QUERY_SECONDS
            return
        answer = self.r.terrain.take(self.ground_query)
        if answer is None:
            if self.r.terrain.clock()>=self.ground_deadline:
                self.cancel_ground()
            return
        self.ground_query = self.ground_deadline = None
        if answer.get('timeout'):
            return
        if answer['scene']!=self.r.scene:
            raise ValueError('刺客地形场景不符')
        values = {v['key']:v for v in answer['points']}
        ground = {}
        for point in task['points']:
            row = values[point['key']]
            if not row['ok']:
                return
            if ((row['x'],row['y'])!=(point['x'],point['y'])
                    or not math.isfinite(row['physical_z']) or not 0<=round(row['wire_z'])<2**24):
                raise ValueError('刺客原XY或地形Z不符')
            ground[point['key']] = dict(position=[row['x'],row['y'],row['physical_z'],point['layer']],
                wire=[row['x'],row['y'],round(row['wire_z']),point['layer']])
        self.ground = ground

    def request_move(self,key,point):
        node = self.nodes[self.saved['nodes'][key]['actor']]
        origin,wire = npc_position(node,self.r.clock())
        if origin[3]!=point[3]:
            return []
        distance = math.hypot(point[0]-origin[0],point[1]-origin[1])
        if distance<=rules()['track_standoff_cm']:
            return []
        ratio = (distance-rules()['track_standoff_cm'])/distance
        end = (origin[0]+(point[0]-origin[0])*ratio,origin[1]+(point[1]-origin[1])*ratio)
        if self.r.barrier.active is not None:
            cx,cy = self.arena['center']
            radius = self.arena['radius']-1
            span = math.dist((cx,cy),end)
            if span>radius:
                end = cx+(end[0]-cx)*radius/span,cy+(end[1]-cy)*radius/span
        batch = self.saved['serial']+1
        points = [dict(key=f'assassin:path:{batch}:{i}',x=round(origin[0]+(end[0]-origin[0])*i/3),
            y=round(origin[1]+(end[1]-origin[1])*i/3),layer=origin[3]) for i in range(4)]
        # 整数地形点须产生实际XY位移，避免近停距时四点全落回原点。
        if all(p['x']==origin[0] and p['y']==origin[1] for p in points):
            return []
        def change(draft):
            draft.travel['instance']['tujiaojiao']['ground_task'] = dict(kind='move',batch=batch,key=key,
                points=points,origin=list(origin),wire=list(wire))
        return self.marker('move_ground',change)

    def move_start(self):
        task = self.saved['ground_task']
        key = task['key']
        path = [self.ground[p['key']]['position'] for p in task['points']]
        wires = [self.ground[p['key']]['wire'] for p in task['points']]
        path[0],wires[0] = task['origin'],task['wire']
        lengths = [math.dist(a[:3],b[:3]) for a,b in zip(path,path[1:])]
        at = self.r.clock()
        if not sum(lengths):
            raise ValueError('刺客地形路径没有长度')
        step = dict(begin=at,end_at=at+sum(lengths)/rules()['speed'],path=path,wires=wires,lengths=lengths)
        direction = math.atan2(path[-1][1]-path[0][1],path[-1][0]-path[0][0])
        actor = self.saved['nodes'][key]['actor']
        packet = _npc_ground_path(actor,wires,direction,speed=rules()['speed'])
        def change(draft):
            s = draft.travel['instance']['tujiaojiao']
            s['nodes'][key].update(move=step,next_move_ms=round(at*1000)+rules()['track_repath_ms'])
            s['ground_task'] = None
        def install():
            self.cancel_ground()
            node = self.nodes[actor]
            installed_at = self.r.clock()
            if installed_at >= self.wave_visible_at + rules()['track_ms']/1000:
                return []
            # 存档记录原路径提案，实际位移从发出路径时开始。
            live_step = dict(step, begin=installed_at, end_at=installed_at + sum(lengths)/rules()['speed'])
            node.update(step=live_step,last_move=installed_at,walk_speed=rules()['speed'],owned_facing_radians=direction,
                owned_facing_verified=True,owned_facing_origin='LOCAL四点原TerrainBridge路径')
            self.r.emit('tujiaojiao_move_committed',actor=actor,begin=at,installed_at=installed_at,path=path)
            return [build_npc_walk_speed(actor,rules()['speed']),packet]
        return self.marker('move_start',change,install)

    def stop(self,node):
        if node['step'] is None:
            return []
        physical,wire = npc_position(node,self.r.clock())
        node.update(physical=tuple(physical),wire=tuple(wire),step=None)
        speed = int(node['row']['original_definition']['attributes']['nBattleSpeed'])
        node['walk_speed'] = speed
        return [build_npc_stop(node['actor'],tuple(round(v) for v in wire),node['owned_facing_radians']),
                build_npc_walk_speed(node['actor'],speed)]

    def advance_steps(self):
        packets = []
        at = self.r.clock()
        track_end = self.wave_visible_at+rules()['track_ms']/1000
        for node in self.nodes.values():
            step = node['step']
            if step is not None:
                sample_at = min(at,track_end)
                physical,wire = npc_position(node,sample_at)
                node.update(physical=tuple(physical),wire=tuple(wire))
                if at>=min(step['end_at'],track_end):
                    node['step'] = None
                    speed = int(node['row']['original_definition']['attributes']['nBattleSpeed'])
                    node['walk_speed'] = speed
                    packets.extend([build_npc_stop(node['actor'],tuple(round(v) for v in wire),node['owned_facing_radians']),
                        build_npc_walk_speed(node['actor'],speed)])
        return packets

    def warn(self,key,point):
        spec = self.saved['nodes'][key]
        node = self.nodes[spec['actor']]
        origin,wire = npc_position(node,self.r.clock())
        at = self.at_ms()
        direction = node['owned_facing_radians']
        if point[3]==origin[3]:
            direction = math.atan2(point[1]-origin[1],point[0]-origin[0])
        def change(draft):
            s = draft.travel['instance']['tujiaojiao']
            s['nodes'][key].update(status='warning',move=None,aim_at_ms=at,due_ms=at+rules()['warning_ms'],
                position=list(origin),wire=list(wire),direction=direction)
            if s['ground_task'] is not None and s['ground_task']['key']==key:
                s['ground_task'] = None
        def install():
            self.cancel_ground()
            speed = int(node['row']['original_definition']['attributes']['nBattleSpeed'])
            packets = [build_npc_stop(node['actor'],tuple(round(v) for v in wire),direction),
                build_npc_walk_speed(node['actor'],speed)]
            node.update(physical=tuple(origin),wire=tuple(wire),step=None,owned_facing_radians=direction,
                walk_speed=speed,owned_facing_verified=True,owned_facing_origin='LOCAL实际锁定方向')
            if not self.warning_visible:
                packets.extend(self.r._notice('影残同戮！3秒内侧移离开红区，或转身面向来袭刺客。'))
            self.warning_visible[key] = self.r.clock()
            self.warning_facing[key] = self.facing()
            self.r.flow = (self.r.flow+1)&65535
            self.warning_flows[key] = self.r.flow
            packets.append(build_cast_visual_probe(spec['skill'],node['actor'],self.r.flow,
                routine=0x21,caster_direction=direction))
            self.r.emit('tujiaojiao_warning',actor=node['actor'],at=self.r.clock(),nominal_at_ms=at,
                origin=origin,direction=direction,duration_ms=rules()['warning_ms'])
            return packets
        return self.marker('warning',change,install)

    def sync_nodes(self):
        self.boss['hp'] = tuple(self.r.context['hp'][str(self.boss['actor'])])
        for spec in self.saved['nodes'].values():
            node = self.nodes.get(spec['actor'])
            if node is not None:
                node['hp'] = tuple(self.r.context['hp'][str(spec['actor'])])

    def node(self,spec):
        attrs = resources()['npcs'][str(spec['template'])]['attributes']
        hp = tuple(self.r.context['hp'][str(spec['actor'])])
        dp = int(attrs['nMAX_DINGLI'])
        row = dict(boss_id=1,template_id=spec['template'],name=attrs['szName'],level=int(attrs['nLevel']),
            max_hp=hp[1],skills=[spec['skill']],position=dict(zip(('x','y','z','layer'),spec['wire'])),
            original_definition=dict(attributes=copy.deepcopy(attrs)))
        return dict(actor=spec['actor'],key=spec['key'],row=row,hp=hp,dingli=(dp,dp),
            physical=tuple(spec['position']),wire=tuple(spec['wire']),spawn_physical=tuple(spec['position']),
            spawn_wire=tuple(spec['wire']),visible=False,enemy=True,service=False,target_is_boss=False,
            control_immune=True,control_immune_source=2122,aggro=True,phase=0,
            step=copy.deepcopy(spec['move']),next_attack=0,last_move=self.r.clock(),skill_ready={},skill_index=0,
            walk_speed=int(attrs['nBattleSpeed']),owned_facing_radians=spec['direction'],owned_facing_verified=True,
            owned_facing_origin='LOCAL原XY地形出生方向')

    def refresh_nodes(self):
        packets = []
        if self.saved['ground_task'] is None and self.ground_query is not None:
            self.cancel_ground()
        for spec in self.saved['nodes'].values():
            actor = spec['actor']
            if spec['status'] in TERMINAL:
                node = self.nodes.pop(actor,None)
                if node is not None:
                    if spec['key'] in self.warning_visible:
                        self.warning_visible.pop(spec['key'])
                        self.warning_facing.pop(spec['key'])
                        packets.append(build_cast_visual_probe(spec['skill'], actor,
                            self.warning_flows.pop(spec['key']), routine=0x200, caster_direction=spec['direction']))
                    packets.extend(self.stop(node))
                    if self.r.dungeon_units.pop(actor) is not node:
                        raise ValueError('刺客退休registry身份不符')
                    if node['visible']:
                        packets.append(build_npc_leave(actor))
                        node['visible'] = False
                continue
            if actor not in self.nodes:
                self.nodes[actor] = self.r.dungeon_units[actor] = self.node(spec)
            node = self.nodes[actor]
            if not node['visible']:
                attrs = node['row']['original_definition']['attributes']
                packets.extend([build_npc_spawn(NpcSpawn(actor,spec['template'],*node['wire'][:3],
                    layer=node['wire'][3],name=attrs['szName'],level=int(attrs['nLevel']),hp=node['hp'],
                    camp=int(attrs['dwGang']),nature=int(attrs['dwAttitude']))),
                    build_unit_powers(actor,hp=node['hp'],dingli=node['dingli'])])
                packets.append(build_buff_add(actor,2122,actor,2,0,run_forever=True))
                milliseconds = rules()['self_stun_ms'][str(self.r.context['map_id'])]
                if milliseconds:
                    # 原编译1002自施，仅NPC展示及本owner移动禁用，绝不写玩家Buff。
                    packets.append(build_buff_add(actor,1002,actor,1,milliseconds))
                node['visible'] = True
        return packets

    def cleanup(self,*,send_leave=True):
        self.cancel_ground()
        packets = self.field.cleanup()
        for actor,node in self.nodes.items():
            if node['key'] in self.warning_visible:
                self.warning_visible.pop(node['key'])
                self.warning_facing.pop(node['key'])
                packets.append(build_cast_visual_probe(node['row']['skills'][0], actor,
                    self.warning_flows.pop(node['key']), routine=0x200, caster_direction=node['owned_facing_radians']))
            packets.extend(self.stop(node))
            if self.r.dungeon_units.pop(actor) is not node:
                raise ValueError('刺客清场registry身份不符')
            if node['visible']:
                packets.append(build_npc_leave(actor))
                node['visible'] = False
        self.nodes.clear()
        self.pending = self.issued = self.read = self.read_signature = None
        self.closed = True
        self.r.c.active[0].entry_skills.cancel('tujiaojiao_cleanup')
        return packets if send_leave else []

    def warning_due(self,key):
        spec = self.saved['nodes'][key]
        return max(spec['due_ms']/1000,self.warning_visible[key]+rules()['warning_ms']/1000)

    def wave_due(self):
        nominal = self.saved['next_wave_ms']/1000
        return nominal if self.wave_visible_at is None else max(nominal,self.wave_visible_at+rules()['wave_period_ms']/1000)

    def snapshot(self):
        s = copy.deepcopy(self.saved)
        now = self.r.clock()
        for key,n in s['nodes'].items():
            n['hp'] = list(self.r.context['hp'][str(n['actor'])])
            n['remaining_ms'] = (max(0,math.ceil((self.warning_due(key)-now)*1000)) if n['status']=='warning'
                else max(0,math.ceil((self.wave_visible_at+rules()['track_ms']/1000-now)*1000))
                if n['status']=='track' and self.wave_visible_at is not None else 0)
            if n['actor'] in self.nodes:
                at = min(now,self.wave_visible_at+rules()['track_ms']/1000) if n['status']=='track' else now
                n['current_position'] = list(npc_position(self.nodes[n['actor']],at)[0])
        geometry = None
        if not self.closed and s['phase']=='fight':
            sample = self.r.entry_sample(self.r.scene,self.r.mall.actor,self.r.context['map_id'])
            if sample is not None:
                player = [*sample['physical_position'],sample['position'][3]]
                length,width,height = rules()['rectangle']
                assassins = []
                facing = facing_fact(dict(scope=self.bound_scope),sample).get('original_native_facing')
                for number,(key,n) in enumerate(s['nodes'].items(),1):
                    node = self.nodes.get(n['actor'])
                    if n['status'] in TERMINAL or node is None or not node['visible']:
                        continue
                    stage = n['status']
                    if stage=='warning' and (n['remaining_ms']==0 or self.issued is not None and self.issued.key==key):
                        stage = 'resolving'
                    origin = n['current_position']
                    direction = n['direction'] if stage!='track' else node['owned_facing_radians']
                    dz = abs(player[2]-origin[2])
                    radius = math.sqrt(max(0,length*length-dz*dz)) if dz<=height else 0
                    assassins.append(dict(key=key,number=number,position=origin,direction=direction,stage=stage,
                        remaining_ms=n['remaining_ms'],radius=radius,
                        turned=stage=='warning' and self.turned(key,origin,player,facing),
                        inside=stage=='warning' and inside_rectangle(origin,direction,player)))
                geometry = dict(kind='assassins',player=player,assassins=assassins,length=length,width=width,
                                field=self.field.view.geometry(), facing=facing,
                                wall=self.arena if self.r.barrier.active is not None else None)
        return dict(kind='erengu_tujiaojiao_assassin',**s,title='屠娇娇 · 千面修罗',
            pending=self.pending is not None,operations=[],shared_verified=False,geometry=geometry,
            text='红阳蓝阴，异色解毒，同色相撞会爆。约每30秒禁碰5秒。低于90%进异体针圈压白，躲开同体针圈。'
                 '70%与30%各救三轮，每轮4秒，漏救每人扣5%最大气血。低于70%至40%躲红圈。'
                 '刺客追踪7秒后锁定，3秒内侧移或转身至少90度面向来袭刺客。单人场由谷民补位。',
            unfinished=['真人多人点名与同步救援','原服半径、伤害和调度','刺客潜行及客户端表现'])

    def poll(self):
        if self.pending is not None:
            return self.retry()
        if not self.active():
            return []
        sample = self.r._sample()
        if sample is None:
            return []
        point = sample[0]
        leash = int(self.boss['row']['original_definition']['attributes']['nChaseRange'])
        if self.boss['aggro'] and math.dist(point[:3],self.boss['spawn_physical'][:3])>leash:
            return self.r._reset_leash(point)
        packets = self.refresh_nodes()
        if self.issued is not None:
            return packets+self.r._attack(self.issued.position,environment=self.issued)
        if self.wave_visible_at is not None:
            packets.extend(self.advance_steps())
        s,now = self.saved,self.r.clock()
        if s['started_ms'] is None or s['phase']!='fight':
            return packets
        # 四秒窗口内先采纳本次进圈，避免同时锁定的多名刺客把有效位置挤到截止后。
        rescuing = self.field.saved is not None and self.field.saved['rescue'] is not None
        if rescuing:
            saved = self.field.rescue(self.field.saved,point,self.at_ms())
            if saved is not None:
                return packets+saved
        for key,spec in s['nodes'].items():
            if spec['status']=='warning' and now>=self.warning_due(key):
                return packets+self.issue(point,key)
        if self.wave_visible_at is not None and now>=self.wave_visible_at+rules()['track_ms']/1000:
            for key,spec in s['nodes'].items():
                if spec['status']=='track':
                    return packets+self.warn(key,point)
        if not rescuing:
            field_packets = self.field.poll(point,sample[1])
            if field_packets is not None:
                return packets+field_packets
        if s['ground_task'] is not None:
            self.poll_ground()
            if self.ground:
                packets.extend(self.spawn() if s['ground_task']['kind']=='spawn' else self.move_start())
            return packets
        if s['next_wave_ms'] is not None and now>=self.wave_due() and all(n['status'] in TERMINAL for n in s['nodes'].values()):
            return packets+self.start_wave()
        if self.wave_visible_at is not None and now>=self.wave_visible_at+rules()['self_stun_ms'][str(self.r.context['map_id'])]/1000:
            for key,spec in s['nodes'].items():
                if (spec['status']=='track' and self.nodes[spec['actor']]['step'] is None
                        and self.at_ms()>=spec['next_move_ms']
                        and (spec['move'] is None or now>=self.nodes[spec['actor']]['last_move']+rules()['track_repath_ms']/1000)):
                    moved = self.request_move(key,point)
                    if moved or self.saved['ground_task'] is not None:
                        return packets+moved
        due = s['basic_next_ms']
        origin = npc_position(self.boss,now)[0]
        if (due is not None and self.at_ms()>=due and point[3]==origin[3]
                and math.dist(point[:3],origin[:3])<=700):
            return packets+self.issue(point)
        return packets

    def expired(self):
        return False

    def bound(self):
        return False

    def reject_cast(self,skill):
        return '刺客提案正在保存' if self.pending is not None else None

    def prepare_control(self,hit,plan,incoming):
        return None

    def accepted(self,key,cast):
        return []


    @property
    def saved(self):
        return self.r.context['tujiaojiao']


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
            raise DamageRejected('tujiaojiao_pending')


    def store_committed(self):
        # 原finish_phase/installed仍需读取本批节点及HP，下一poll才同步显隐。
        return None


    def seal(self, draft, finish, *, kind, hit=None, plan=None):
        if self.pending is not None:
            raise ValueError('屠娇娇已有待提交提案')
        self.pending = dict(before=self.r.store.state, draft=draft, content=copy.deepcopy(vars(draft)),
            finish=finish, kind=kind, hit=hit, plan=copy.deepcopy(plan), serial=self.saved['serial'],
            token=self.token, round=self.saved['round'], rng=self.r.rng.getstate(), flow=self.r.flow)
        return self.retry()


    def stage_phase(self, entry, packet, phase, draft, finish):
        if self.r.c.active[0].entry_skills is not entry or entry.authorize(packet) is not phase:
            raise ValueError('屠娇娇原玩家阶段已变化')
        def install():
            from native_tianxiang_current_source import cancelled
            # 已授权并封存的伤害只重试原提交；写盘延迟不重新计算技能有效期。
            if (self.r.c.active[0].entry_skills is not entry or entry.issued.get(packet) is not phase
                    or not phase['valid'] or entry.generation != phase['generation']
                    or cancelled(entry, phase)):
                raise ValueError('屠娇娇原玩家阶段已变化')
            return finish()
        return self.seal(draft, install, kind='player_phase')


    def seal_hit(self, hit, draft, plan, incoming, control, finish, *, prepared_node):
        return self.seal(draft, finish, kind=hit.kind, hit=hit, plan=plan)


    def open_stage(self, job, position):
        return None, []


    def inside(self, job, position):
        return None


    def block(self, job, position, plan):
        return None

