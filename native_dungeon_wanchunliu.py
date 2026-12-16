"""万春流单人配药、三轮心魔寒热及来袭；多人共享仍待接。"""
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
from native_dungeon_packets import build_unit_powers, append_damage_feedback
from native_buff_protocol import build_buff_add, build_buff_remove
from skill_protocol import build_cast_visual_probe
from npc_protocol import NpcSpawn, build_npc_spawn, build_npc_leave

def damage_nodes():
    result = {}
    for skill in (20258501,20258565,20258567,20258562,20258563,20258538):
        row = resources()['skills'][str(skill)]
        f = row['fields']
        result[str(skill)] = dict(id=skill, fields={key:f[key] for key in (
            'm_eLifeDamageType','m_nLifeDamageValue','m_fLifeDamageFactor','m_fLifeDamageParam','m_fGongLiDamageFactor')},
            selection=dict(distanceMin=f['m_nNeedsDistanceMin'], distanceMax=f['m_nNeedsDistanceMax'],
                range=f['m_fSelectRange'], method=f['m_eSelectMethod'], modelType=f['m_eSelectModelType']),
            declared_subskills=[], cooldown=dict(length_ms=f['m_fCDLength']), cost_mp=f['m_nCostMP'],
            behavior_id=f['m_nBehaviorID'], has_logic=False, functions={},
            fixed_categories=[f['m_nCategory'+str(i)] for i in range(1,5)],
            original_row_sha256=row['sha256'], source='万春流原技能行；药盅只复用表现载体，伤害比例与调度为本地规则')
    return result

@dataclass(frozen=True)
class WanHit(HazardHit):
    at: float = 0.
    token: str = ''
    round: int = 0
    kind: str = ''
    key: str = ''
    connected: bool = True
    schedule_ms: int = 0
    origin: tuple = ()
    direction: tuple = ()
    origin_wire: tuple = ()

    @property
    def receipt(self):
        return f'wanchunliu:{self.token}:{self.round}:{self.serial}:{self.kind}:{self.key}'

    def validate(self):
        m = self.controller
        if (not m.active() or m.token != self.token or m.saved['round'] != self.round
                or m.saved['serial'] != self.serial or self.source is not m.boss or m.boss['hp'][0] <= 0):
            raise ValueError('万春流来袭场次或来源已变化')
        if self.key and m.saved['nodes'][self.key]['claimed']:
            raise ValueError('万春流来袭实体已退休')
        if self.kind.startswith('cup_') and tuple(m.saved['nodes'][self.key]['position']) != self.origin:
            raise ValueError('万春流药盅锁点已变化')
        if self.kind=='triple_fire' and (m.saved['triple_fire']['cast'] is None
                or tuple(m.saved['triple_fire']['cast']['origin'])!=self.origin):
            raise ValueError('万春流药火锁点已变化')
        if self.kind=='guizong' and (m.saved['guizong']['due_ms'] is None
                or m.guizong_due is None or round(m.guizong_due*1000)!=self.schedule_ms
                or self.origin!=self.position):
            raise ValueError('万春流万药归宗点名或捕获位置已变化')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        self.validate()
        r = self.controller.r
        if self.ordinary_skill:
            caster, data = r._npc(self.source), r._npc_data()
            plan = quote_npc_attack(self.skill_id, caster, defender, policy=POLICY, rng=r.rng,
                catalog_data=data, aggregate_combo=False, incoming=incoming,
                incoming_modifiers=incoming_modifiers, now=self.at)
        else:
            plan = HazardHit.quote(self, defender, incoming=incoming, incoming_modifiers=incoming_modifiers)
            plan['hits'][0]['hit'] = self.connected
        plan.update(document_receipt=self.receipt, wanchunliu_kind=self.kind, connected=self.connected)
        plan['notes'] = (['文档药盅10秒；单人承伤20%、超时爆炸90%最大气血，本地规则，沿原职业受击结算。']
            if self.kind.startswith('cup_') else ['万春流原伤害标量与捕获几何，同次原职业防御；单人调度LOCAL。'])
        if self.kind=='triple_fire':
            plan['notes'] = ['文档连续三次；6米圈、1.8秒预警、2秒间隔和25%最大气血均为本地规则。']
        if self.kind=='guizong':
            plan['notes'] = ['文档点名5秒后在玩家身上爆发；单人本人20%最大HP为本地规则，多人波及待接。']
        return plan

    def committed(self):
        if self.receipt not in self.controller.r.context['casts']:
            raise ValueError('万春流来袭缺少同Store回执')

MAPS = (202541, 202542)
FIELDS = {'token','round','serial','phase','started_ms','attack_next_ms','nodes','ground_task',
          'material','medicine','ready_ms','gcd_until_ms','commands','effective','link_mode'}


def reset_draft(draft):
    context = draft.travel['instance']
    previous = context.get('wanchunliu')
    if previous is not None:
        actors = {node['actor'] for node in previous['nodes'].values()}
        for actor in actors:
            context['hp'].pop(str(actor),None)
        context['dead'] = [actor for actor in context['dead'] if actor not in actors]
    points = [{key:row[key] for key in ('key','x','y','layer')}
        for row in resources()['points'][str(context['map_id'])]]
    context['wanchunliu'] = dict(token=uuid.uuid4().hex,
        round=1 if previous is None else previous['round']+1,serial=0,phase='fight',
        started_ms=None,attack_next_ms=None,nodes={},ground_task=dict(batch=1,points=points),
        material=None,medicine=None,ready_ms=dict(cold=0,hot=0,refine=0,throw_cold=0,throw_hot=0),
        gcd_until_ms=0,commands=[],effective=0,link_mode=rules()['link_mode'])
    context['wanchunliu']['overfull'] = dict(sequence=0,next_ms=None,deadline_ms=None)
    context['wanchunliu']['triple_fire'] = dict(sequence=0,next_ms=None,cast=None)
    context['wanchunliu']['guizong'] = dict(sequence=0,next_ms=None,due_ms=None)
    context['wanchunliu']['requests'] = dict(state='idle',results=[],deadline_ms=None)


def validate_saved(s, context):
    # 原已发布存档没有overfull；首次业务提交补齐，验证不改写存档。
    if (type(s) is not dict or set(s)-{'overfull','triple_fire','guizong','requests'}!=FIELDS
            or context['map_id'] not in MAPS):
        raise ValueError('万春流存档字段或地图不符')
    if (type(s['token']) is not str or len(s['token'])!=32 or s['round']<1
            or s['phase'] not in ('fight','done','closed') or s['link_mode']!=rules()['link_mode']):
        raise ValueError('万春流场次或单人范围不符')
    for key in ('round','serial','effective','gcd_until_ms'):
        if type(s[key]) is not int or s[key]<0:
            raise ValueError('万春流计数非法 '+key)
    for key in ('started_ms','attack_next_ms'):
        if s[key] is not None and (type(s[key]) is not int or s[key]<0):
            raise ValueError('万春流持久时刻非法 '+key)
    if (s['material'] not in (None,'cold','hot') or s['medicine'] not in (None,'cold','hot','neutral')
            or s['material'] is not None and s['medicine'] is not None):
        raise ValueError('万春流药材与成药状态不符')
    if (type(s['ready_ms']) is not dict or set(s['ready_ms'])!={'cold','hot','refine','throw_cold','throw_hot'}
            or any(type(v) is not int or v<0 for v in s['ready_ms'].values())):
        raise ValueError('万春流原冷却状态不符')
    if (type(s['commands']) is not list or any(type(v) is not str for v in s['commands'])
            or len(set(s['commands']))!=len(s['commands'])):
        raise ValueError('万春流交互回执不符')
    definitions = {row['key']:row for row in resources()['points'][str(context['map_id'])]}
    if 'requests' in s:
        q = s['requests']
        if (type(q) is not dict or set(q)!={'state','results','deadline_ms'}
                or q['state'] not in ('idle','ready','active') or type(q['results']) is not list
                or len(q['results'])>3 or len(q['results'])==3 and q['state']!='idle'
                or q['deadline_ms'] is not None and (type(q['deadline_ms']) is not int or q['deadline_ms']<0)
                or (q['deadline_ms'] is not None)!=(q['state']=='active')
                or q['state']!='idle' and s['phase']!='fight'):
            raise ValueError('万春流求药轮次或截止不符')
        for index,result in enumerate(q['results']):
            count = rules()['effective_counts'][index]
            if (type(result) is not dict or set(result)!={'served','success'}
                    or type(result['served']) is not int or not 0<=result['served']<=count
                    or type(result['success']) is not bool or result['success']!=(result['served']==count)):
                raise ValueError('万春流求药结果不符')
        for index in range(min(3,len(q['results'])+1)):
            definitions.update({row['key']:row for row in request_points(context['map_id'],index)})
    if 'guizong' in s:
        mark = s['guizong']
        if (type(mark) is not dict or set(mark)!={'sequence','next_ms','due_ms'}
                or type(mark['sequence']) is not int or mark['sequence']<0
                or any(mark[k] is not None and (type(mark[k]) is not int or mark[k]<0)
                       for k in ('next_ms','due_ms'))
                or mark['due_ms'] is not None and (mark['sequence']<1 or mark['next_ms'] is not None
                    or s['phase']!='fight' or s['started_ms'] is None)):
            raise ValueError('万春流万药归宗点名存档不符')
    if 'triple_fire' in s:
        fire = s['triple_fire']
        if (type(fire) is not dict or set(fire)!={'sequence','next_ms','cast'}
                or type(fire['sequence']) is not int or fire['sequence']<0
                or fire['next_ms'] is not None and (type(fire['next_ms']) is not int or fire['next_ms']<0)):
            raise ValueError('万春流药火计数或时刻不符')
        cast = fire['cast']
        if cast is not None:
            if (type(cast) is not dict or set(cast)!={'origin','element','pulse','due_ms'}
                    or type(cast['pulse']) is not int or not 0<=cast['pulse']<3
                    or cast['element'] not in ('cold','hot') or fire['sequence']<1
                    or fire['next_ms'] is not None or s['phase']!='fight'
                    or type(cast['due_ms']) is not int or cast['due_ms']<0
                    or type(cast['origin']) is not list or len(cast['origin'])!=4
                    or any(type(v) not in (int,float) or not math.isfinite(v) for v in cast['origin'])):
                raise ValueError('万春流药火连击存档不符')
    if 'overfull' in s:
        cup = s['overfull']
        if (type(cup) is not dict or set(cup)!={'sequence','next_ms','deadline_ms'}
                or type(cup['sequence']) is not int or cup['sequence']<0
                or any(cup[k] is not None and (type(cup[k]) is not int or cup[k]<0)
                       for k in ('next_ms','deadline_ms'))):
            raise ValueError('万春流药盅存档不符')
        if cup['sequence']:
            key = 'cup:'+str(cup['sequence'])
            definitions[key] = dict(key=key,kind='cup',template=rules()['overfull']['template'])
    for phase in (2,3,4):
        definitions.update({row['key']:row for row in phase_points(context['map_id'],phase)})
    if type(s['nodes']) is not dict or set(s['nodes'])-set(definitions):
        raise ValueError('万春流节点来源不符')
    actors,served = set(),0
    for key,node in s['nodes'].items():
        if (set(node)!={'key','kind','template','actor','position','wire','claimed','need','wrong'}
                or any(node[field]!=definitions[key][field] for field in ('key','kind','template'))
                or type(node['actor']) is not int or node['actor']<=0 or node['actor'] in actors
                or str(node['actor']) not in context['hp'] or type(node['claimed']) is not bool
                or type(node['need']) is not int or node['need']<0
                or type(node['wrong']) is not int or node['wrong']<0):
            raise ValueError('万春流原摆点或需求不符')
        actors.add(node['actor'])
        for field in ('position','wire'):
            point = node[field]
            if (type(point) is not list or len(point)!=4
                    or any(type(v) not in (int,float) or not math.isfinite(v) for v in point)):
                raise ValueError('万春流地形坐标不符')
        if node['kind'] in ('cold','hot') and node['need']==0:
            served += 1
            if not node['claimed']:
                raise ValueError('万春流已满足谷民必须退休')
    for phase in (2,3,4):
        group = phase_points(context['map_id'],phase)
        if any(row['key'] in s['nodes'] for row in group):
            for row in group:
                patient = s['nodes'].get(row['key'])
                anchor = s['nodes'].get(row['anchor'])
                if (patient is None or anchor is None or patient['position']!=anchor['position']
                        or patient['wire']!=anchor['wire']):
                    raise ValueError('万春流阶段求药者或地形不完整')
    if served!=s['effective']:
        raise ValueError('万春流唯一有效计数不符')
    if 'requests' in s:
        q = s['requests']
        for index,result in enumerate(q['results']):
            nodes = [n for k,n in s['nodes'].items() if k.startswith(f'request:{index+1}:')]
            if len(nodes)!=rules()['effective_counts'][index] or sum(n['need']==0 for n in nodes)!=result['served']:
                raise ValueError('万春流求药结果与唯一谷民不符')
        if q['state']=='active':
            nodes = [n for k,n in s['nodes'].items() if k.startswith(f'request:{len(q["results"])+1}:')]
            if len(nodes)!=rules()['effective_counts'][len(q['results'])] or s['ground_task'] is not None:
                raise ValueError('万春流求药计时缺少完整地形节点')
    if 'overfull' in s:
        active_cup = any(n['kind']=='cup' and not n['claimed'] for n in s['nodes'].values())
        if (active_cup!=(s['overfull']['deadline_ms'] is not None)
                or active_cup and (s['ground_task'] is not None or s['overfull']['next_ms'] is not None)):
            raise ValueError('万春流药盅实体与截止不符')
    task = s['ground_task']
    if task is not None:
        if task['batch']==1:
            expected = [{k:row[k] for k in ('key','x','y','layer')}
                        for row in resources()['points'][str(context['map_id'])]]
            if task!=dict(batch=1,points=expected):
                raise ValueError('万春流地形任务不符')
        elif task['batch']<0:
            q = s['requests']
            expected = [{k:row[k] for k in ('key','x','y','layer')}
                        for row in request_points(context['map_id'],len(q['results']))]
            if q['state']!='ready' or task!=dict(batch=-len(q['results'])-1,points=expected):
                raise ValueError('万春流求药地形任务不符')
        elif (set(task)!={'batch','points'} or 'overfull' not in s
                or task['batch']!=s['overfull']['sequence']+1 or len(task['points'])!=1
                or set(task['points'][0])!={'key','x','y','layer'}
                or task['points'][0]['key']!='cup:'+str(s['overfull']['sequence'])
                or any(type(task['points'][0][k]) is not int for k in ('x','y','layer'))):
            raise ValueError('万春流药盅地形任务不符')


def request_points(mid, index):
    # 文档人数；三组本地落点复用原寒热谷民模型，全部经TerrainBridge核地形。
    furnace = next(p for p in resources()['points'][str(mid)] if p['kind']=='furnace')
    count = rules()['effective_counts'][index]
    rows = []
    for i in range(count):
        group, slot = i%3, i//3
        dx,dy = ((-800,0),(0,800),(800,0))[group]
        color = 'cold' if slot%2==0 else 'hot'
        rows.append(dict(key=f'request:{index+1}:{i+1}',kind=color,
            template=20258110 if color=='cold' else 20258111,
            x=furnace['x']+dx+(slot%4)*120-180,
            y=furnace['y']+dy+(slot//4)*120-120,layer=furnace['layer']))
    return rows


# 开场原摆点与第一轮心魔已核地形的位置，寒热交错，每两点相距超过3米。
PHASE_ANCHORS = {
    202541: ('medicine:2006','medicine:2008','medicine:8117','medicine:8118',
             'medicine:8119','medicine:8122','medicine:8121','medicine:8126'),
    202542: ('medicine:2004','medicine:2007','medicine:2005','medicine:2008',
             'medicine:2006','request:1:5','request:1:1','request:1:6'),
}


@lru_cache(maxsize=6)
def phase_points(mid, phase):
    sources = {r['key']:r for r in resources()['points'][str(mid)] + request_points(mid,0)}
    anchors = PHASE_ANCHORS[mid][:4 if phase==2 else 8]
    return tuple(dict(key=f'phase:{phase}:{i}',anchor=key,kind=sources[key]['kind'],
                      template=sources[key]['template']) for i,key in enumerate(anchors,1))


def throw_ready(state, color):
    return max(state['ready_ms']['throw_cold'],state['ready_ms']['throw_hot']) if color=='neutral' else state['ready_ms']['throw_'+color]


@lru_cache(maxsize=1)
def resources():
    return json.loads((Path(__file__).parent/'static/dungeons/erengu_wanchunliu_medicine.json').read_bytes())


@lru_cache(maxsize=1)
def rules():
    return {key:row['value'] for key,row in resources()['rules'].items()}


def current(runtime):
    value = getattr(runtime,'document_mechanics',None)
    return value if type(value) is WanChunLiu else None


class WanChunLiu:
    def project(self, npc):
        if npc.actor_id==self.boss['actor']:
            if 'wanchunliu_projected' in npc.adapter_notes:
                return npc
            q = self.saved.get('requests',dict(state='idle',results=[]))
            index = len(q['results'])
            floor = min(npc.hp,(npc.max_hp*rules()['thresholds'][index]+99)//100) if index<3 else 0
            return replace(npc,hp_floor=floor,enemy=self.saved['phase']=='fight',
                hp_damage_multiplier=0. if q['state']!='idle' else npc.hp_damage_multiplier,
                outgoing_hp_multiplier=npc.outgoing_hp_multiplier*self.enrage_multiplier(),
                adapter_notes=(*npc.adapter_notes,'wanchunliu_projected'))
        node = self.nodes.get(npc.actor_id)
        return npc if node is None else replace(npc,enemy=False,visible=node['visible'])

    def close_state(self, state, phase):
        state.update(phase=phase,attack_next_ms=None,ground_task=None,material=None,medicine=None)
        state['overfull'].update(next_ms=None,deadline_ms=None)
        state['triple_fire'].update(next_ms=None,cast=None)
        state['guizong'].update(next_ms=None,due_ms=None)
        state['requests'].update(state='idle',deadline_ms=None)
        for node in state['nodes'].values():
            node['claimed'] = True

    def prepare_stage(self, draft, *, resetting=False, rng=None):
        if resetting or draft.travel['instance'] is None:
            return
        self.validate_store(draft)
        if self.pending is not None:
            return
        context = draft.travel['instance']
        s = context['wanchunliu']
        if 'overfull' not in s:
            s['overfull'] = dict(sequence=0,next_ms=None if s['started_ms'] is None or s['phase']!='fight' else
                self.at_ms()+rules()['overfull']['first_ms'],deadline_ms=None)
        if 'triple_fire' not in s:
            s['triple_fire'] = dict(sequence=0,next_ms=None if s['started_ms'] is None or s['phase']!='fight' else
                self.at_ms()+rules()['triple_fire']['first_ms'],cast=None)
        if 'guizong' not in s:
            s['guizong'] = dict(sequence=0,next_ms=None if s['started_ms'] is None or s['phase']!='fight' else
                self.at_ms()+rules()['guizong']['first_ms'],due_ms=None)
        if 'requests' not in s:
            s['requests'] = dict(state='idle',results=[],deadline_ms=None)
        if s['phase'] in ('done','closed'):
            return
        if draft.powers[0][0]<=0:
            self.close_state(s,'closed')
            return
        hp = context['hp'][str(self.boss['actor'])][0]
        if hp<=0:
            self.close_state(s,'done')
        elif s['started_ms'] is None and hp<self.r.context['hp'][str(self.boss['actor'])][0]:
            at = self.at_ms()
            s.update(started_ms=at,attack_next_ms=at+rules()['basic_period_ms'])
            s['overfull']['next_ms'] = at+rules()['overfull']['first_ms']
            s['triple_fire']['next_ms'] = at+rules()['triple_fire']['first_ms']
            s['guizong']['next_ms'] = at+rules()['guizong']['first_ms']
        q = s['requests']
        index = len(q['results'])
        maximum = context['hp'][str(self.boss['actor'])][1]
        if (hp<=0 or hp*10>=maximum*9 or q['state']!='idle'
                or not {'rack','furnace'}<={n['kind'] for n in s['nodes'].values()}):
            return
        if index<3 and hp<=(maximum*rules()['thresholds'][index]+99)//100:
            q.update(state='ready',deadline_ms=None)
            for node in s['nodes'].values():
                if node['kind'] not in ('rack','furnace'):
                    node['claimed'] = True
            s['overfull'].update(next_ms=None,deadline_ms=None)
            s['triple_fire'].update(next_ms=None,cast=None)
            s['guizong'].update(next_ms=None,due_ms=None)
            s['attack_next_ms'] = None
            points = [{k:row[k] for k in ('key','x','y','layer')}
                      for row in request_points(context['map_id'],index)]
            s['ground_task'] = dict(batch=-index-1,points=points)
            return
        # 限时心魔优先，70%结算后继续压血才开启第三阶段。
        if index and hp*10>=maximum*7:
            return
        phase = 2 if index==0 else 3 if hp*2>=maximum else 4
        patients = phase_points(context['map_id'],phase)
        if patients[0]['key'] in s['nodes']:
            return
        for node in s['nodes'].values():
            if node['kind'] in ('cold','hot'):
                node['claimed'] = True
        for row in patients:
            self.add_node(context,row,s['nodes'][row['anchor']])

    def marker(self, kind, change, install=None):
        draft = copy.deepcopy(self.r.store.state)
        change(draft)
        context = draft.travel['instance']
        state = context['wanchunliu']
        receipt = f'wanchunliu:{self.token}:{self.saved["round"]}:{self.saved["serial"]}:marker:{kind}'
        context['casts'] = (context['casts']+[receipt])[-256:]
        state['serial'] += 1
        self.prepare_stage(draft)
        def finish():
            self.r._commit(draft)
            self.sync_nodes()
            self.r.emit('wanchunliu_marker_committed',marker_kind=kind,receipt=receipt,effective=self.saved['effective'])
            return [] if install is None else install()
        return self.seal(draft,finish,kind=kind)

    def prepare_incoming_hit(self, hit, draft, plan, incoming, control):
        state = draft.travel['instance']['wanchunliu']
        if hit.kind=='guizong':
            state['guizong'].update(due_ms=None,next_ms=round(hit.at*1000)+rules()['guizong']['interval_ms'])
        elif hit.kind=='triple_fire':
            self.advance_fire(state,round(hit.at*1000))
        elif hit.kind.startswith('cup_'):
            state['nodes'][hit.key]['claimed'] = True
            state['overfull'].update(next_ms=round(hit.at*1000)+rules()['overfull']['interval_ms'],deadline_ms=None)
        else:
            state['attack_next_ms'] = round(hit.at*1000)+rules()['basic_period_ms']
        state['serial'] += 1
        self.prepare_stage(draft)
        return None

    def issue(self, point):
        skill = rules()['basic_skill']
        hit = WanHit(self,self.saved['serial'],(self.boss['actor'],),tuple(point),0,
            skill_id=skill,source_actor=self.boss['actor'],ordinary_skill=skill,at=self.r.clock(),
            token=self.token,round=self.saved['round'],kind='basic',key='',connected=True,
            schedule_ms=self.saved['attack_next_ms'])
        from native_juezhi_event_read import capture
        capture(self,hit)
        self.issued = hit
        return self.r._attack(hit.position,environment=hit)

    def enrage_multiplier(self):
        q = self.saved.get('requests')
        return rules()['request_enrage_multiplier'] if q is not None and any(not r['success'] for r in q['results']) else 1

    def request_served(self, state=None):
        s = self.saved if state is None else state
        prefix = 'request:'+str(len(s['requests']['results'])+1)+':'
        return sum(n['need']==0 for k,n in s['nodes'].items() if k.startswith(prefix))

    def throw_targets(self, key):
        s = self.saved
        if s.get('requests',{}).get('state')!='active':
            return [key]
        target = s['nodes'][key]
        return [k for k,n in s['nodes'].items() if n['kind'] in ('cold','hot') and not n['claimed']
                and self.near(n['position'],target['position'],rules()['throw_area_cm'])]

    def sync_requests(self):
        q = self.saved['requests']
        signature = len(q['results']) if q['state']=='active' else None
        if signature!=self.request_signature:
            self.request_due = (max(q['deadline_ms'],self.at_ms()+rules()['request_window_ms'])/1000
                                if signature is not None else None)
            self.request_signature = signature

    def expired(self):
        if not self.active() or self.request_due is None or self.at_ms()<round(self.request_due*1000):
            return False
        # 已封存的投药按捕获时刻结算；普通攻击未提交则不能越过截止。
        return self.pending is None or self.pending['kind'] in ('player_phase','career_tick','request_timeout')

    def finish_request(self, state, success):
        q = state['requests']
        q['results'].append(dict(served=self.request_served(state),success=success))
        q.update(state='idle',deadline_ms=None)
        for key,node in state['nodes'].items():
            if node['kind'] in ('cold','hot'):
                # 40%和10%心魔暂时收走末段八人，结束后仅恢复未治愈者。
                node['claimed'] = not (key.startswith('phase:4:') and node['need'])
        at = self.at_ms()
        state['attack_next_ms'] = at+rules()['basic_period_ms']
        for key in ('overfull','triple_fire','guizong'):
            state[key]['next_ms'] = at+rules()[key]['first_ms']

    def poll_deadline(self):
        if self.pending is not None and self.pending['kind']=='request_timeout':
            return self.retry()
        if not self.expired():
            return []
        if self.pending is not None:
            if self.r.store.state is not self.pending['before']:
                raise ValueError('万春流截止不能撤销已提交尾段')
            self.pending = None
        packets = []
        if self.command is not None:
            packets.extend(self.finish_command(self.command,'rejected','求药已满60秒，本次操作取消。'))
        self.r.c.active[0].entry_skills.cancel('wanchunliu_request_deadline')
        packets.extend(self.r._clear_casts())
        return packets+self.marker('request_timeout',lambda draft:self.finish_request(
            draft.travel['instance']['wanchunliu'],False),lambda:self.refresh_nodes()+self.r._notice(
                '心魔寒热未达标，万春流暴走：本地规则，后续伤害翻倍，直至重置。'))

    def near(self, point, origin, radius):
        return (point[3]==origin[3] and abs(point[2]-origin[2])<=rules()['throw_height_cm']
            and math.hypot(point[0]-origin[0],point[1]-origin[1])<=radius)

    def add_node(self, context, row, ground):
        key = row['key']
        identity = f'{self.r.instance}:{self.token}:{self.saved["round"]}:{key}'
        actor = (2<<48)|int.from_bytes(hashlib.sha256(identity.encode()).digest()[:6],'big')
        maximum = int(resources()['npcs'][str(row['template'])]['attributes']['nMAX_HP'])
        context['wanchunliu']['nodes'][key] = dict(key=key,kind=row['kind'],template=row['template'],actor=actor,
            claimed=False,need=rules()['initial_needs'] if row['kind'] in ('cold','hot') else 0,
            wrong=0,position=ground['position'].copy(),wire=ground['wire'].copy())
        context['hp'][str(actor)] = [maximum,maximum]

    def start_nodes(self):
        batch = self.saved['ground_task']['batch']
        request = batch<0
        cup = batch>1
        definitions = ([dict(key=self.saved['ground_task']['points'][0]['key'],kind='cup',
                       template=rules()['overfull']['template'])] if cup else
                       request_points(self.r.context['map_id'],len(self.saved['requests']['results'])) if request else
                       resources()['points'][str(self.r.context['map_id'])])
        at = self.at_ms()
        def change(draft):
            context = draft.travel['instance']
            s = context['wanchunliu']
            for row in definitions:
                self.add_node(context,row,self.ground[row['key']])
            s['ground_task'] = None
            if cup:
                s['overfull']['deadline_ms'] = at+rules()['overfull']['window_ms']
            if request:
                s['requests'].update(state='active',deadline_ms=at+rules()['request_window_ms'])
        def install():
            self.cancel_ground()
            return self.refresh_nodes()
        return self.marker('spawn',change,install)

    def aim_cup(self, point):
        rule = rules()['overfull']
        dx,dy = self.boss['physical'][0]-point[0],self.boss['physical'][1]-point[1]
        length = math.hypot(dx,dy)
        dx,dy = (1.,0.) if length==0 else (dx/length,dy/length)
        sequence = self.saved['overfull']['sequence']+1
        target = dict(key='cup:'+str(sequence),x=round(point[0]+dx*rule['offset_cm']),
                      y=round(point[1]+dy*rule['offset_cm']),layer=point[3])
        def change(draft):
            context = draft.travel['instance']
            state = context['wanchunliu']
            for key,node in list(state['nodes'].items()):
                if node['kind']=='cup':
                    if not node['claimed']:
                        raise ValueError('上一药盅尚未结算')
                    context['hp'].pop(str(node['actor']))
                    del state['nodes'][key]
            state['overfull'].update(sequence=sequence,next_ms=None)
            state['ground_task'] = dict(batch=sequence+1,points=[target])
        return self.marker('cup_aim',change)

    def cup_hit(self, point, spec, *, explode):
        rule = rules()['overfull']
        if point[3]!=spec['position'][3]:
            def retire(draft):
                state = draft.travel['instance']['wanchunliu']
                state['nodes'][spec['key']]['claimed'] = True
                state['overfull'].update(next_ms=self.at_ms()+rule['interval_ms'],deadline_ms=None)
            return self.marker('cup_other_layer',retire,self.refresh_nodes)
        percent = rule['explosion_percent'] if explode else rule['absorb_percent']
        skill = rule['explosion_skill'] if explode else rule['absorb_skill']
        hit = WanHit(self,self.saved['serial'],(spec['actor'],),tuple(point),
            max(1,self.r.store.state.powers[0][1]*percent*self.enrage_multiplier()//100),
            skill_id=skill,source_actor=self.boss['actor'],at=self.r.clock(),token=self.token,
            round=self.saved['round'],kind='cup_explode' if explode else 'cup_absorb',key=spec['key'],
            schedule_ms=round(self.nodes[spec['actor']]['cup_deadline']*1000),origin=tuple(spec['position']),origin_wire=tuple(spec['wire']))
        from native_juezhi_event_read import capture
        capture(self,hit)
        self.issued = hit
        return self.r._attack(hit.position,environment=hit)

    def aim_fire(self, point):
        rule = rules()['triple_fire']
        state = self.saved['triple_fire']
        wire = tuple(self.r._sample()[1])
        sequence = state['sequence']+1
        held = self.saved['medicine'] or self.saved['material']
        element = held if held in ('cold','hot') else ('cold' if sequence%2 else 'hot')
        def change(draft):
            draft.travel['instance']['wanchunliu']['triple_fire'].update(sequence=sequence,next_ms=None,
                cast=dict(origin=list(point),element=element,pulse=0,due_ms=self.at_ms()+rule['warning_ms']))
        return self.marker('triple_aim',change,lambda:self.start_fire_visual(wire)+self.r._notice(
            '药火三叠：'+('寒' if element=='cold' else '热')+'性药火已锁定：离开标记6米外，或到丹炉转换同属性药材/成药，中断剩余连击。'))

    def advance_fire(self, state, at):
        fire = state['triple_fire']
        rule = rules()['triple_fire']
        cast = fire['cast']
        if cast['pulse']+1==rule['count']:
            fire.update(cast=None,next_ms=at+rule['interval_ms'])
        else:
            cast.update(pulse=cast['pulse']+1,due_ms=at+rule['pulse_ms'])

    def sync_fire(self):
        fire = self.saved.get('triple_fire')
        cast = None if fire is None else fire['cast']
        signature = None if cast is None else (fire['sequence'],cast['pulse'])
        if signature==self.fire_signature:
            return
        if cast is None:
            if fire['next_ms'] is not None:
                self.fire_next_not_before = (round(self.r.clock()*1000)+rules()['triple_fire']['interval_ms'])/1000
            self.fire_due = None
        else:
            duration = rules()['triple_fire']['warning_ms' if cast['pulse']==0 else 'pulse_ms']
            self.fire_due = max(cast['due_ms'],round(self.r.clock()*1000)+duration)/1000
        self.fire_signature = signature

    def fire_hit(self, point):
        cast = self.saved['triple_fire']['cast']
        rule = rules()['triple_fire']
        origin = cast['origin']
        if (point[3]!=origin[3] or abs(point[2]-origin[2])>rule['height_cm']
                or math.hypot(point[0]-origin[0],point[1]-origin[1])>rule['range_cm']):
            return self.marker('triple_miss',lambda draft:self.advance_fire(
                draft.travel['instance']['wanchunliu'],self.at_ms()),self.fire_miss_visual)
        hit = WanHit(self,self.saved['serial'],(self.boss['actor'],),tuple(point),
            max(1,self.r.store.state.powers[0][1]*rule['damage_percent']*self.enrage_multiplier()//100),
            skill_id=rule['skills'][cast['element']],source_actor=self.boss['actor'],at=self.r.clock(),
            token=self.token,round=self.saved['round'],kind='triple_fire',
            schedule_ms=round(self.fire_due*1000),origin=tuple(origin))
        from native_juezhi_event_read import capture
        capture(self,hit)
        self.issued = hit
        return self.r._attack(hit.position,environment=hit)

    def aim_guizong(self):
        def change(draft):
            mark = draft.travel['instance']['wanchunliu']['guizong']
            mark.update(sequence=mark['sequence']+1,next_ms=None,due_ms=self.at_ms()+rules()['guizong']['warning_ms'])
        return self.marker('guizong_aim',change,lambda:self.r._notice(
            '万药归宗点名：5秒后药气在你身上爆发，预警圈随你移动，请远离队友。单人本地本人承伤20%最大气血。'))

    def sync_guizong(self):
        mark = self.saved['guizong']
        signature = None if mark['due_ms'] is None else mark['sequence']
        if signature==self.guizong_signature:
            return
        if signature is None:
            self.guizong_due = None
            if mark['next_ms'] is not None:
                self.guizong_next_not_before = (round(self.r.clock()*1000)+rules()['guizong']['interval_ms'])/1000
        else:
            self.guizong_due = max(mark['due_ms'],round(self.r.clock()*1000)+rules()['guizong']['warning_ms'])/1000
        self.guizong_signature = signature

    def guizong_hit(self, point):
        rule = rules()['guizong']
        hit = WanHit(self,self.saved['serial'],(self.boss['actor'],),tuple(point),
            max(1,self.r.store.state.powers[0][1]*rule['damage_percent']*self.enrage_multiplier()//100),
            skill_id=rule['skill'],source_actor=self.boss['actor'],at=self.r.clock(),
            token=self.token,round=self.saved['round'],kind='guizong',
            schedule_ms=round(self.guizong_due*1000),origin=tuple(point),origin_wire=tuple(self.r._sample()[1]))
        from native_juezhi_event_read import capture
        capture(self,hit)
        self.issued = hit
        return self.r._attack(hit.position,environment=hit)

    def start_fire_visual(self, wire):
        fire = self.saved['triple_fire']
        cast = fire['cast']
        spec = rules()['visuals']['fire'][cast['element']]
        identity = f'{self.r.instance}:{self.token}:{self.saved["round"]}:fire_visual:{fire["sequence"]}'
        actor = (2<<48)|int.from_bytes(hashlib.sha256(identity.encode()).digest()[:6], 'big')
        attrs = resources()['npcs'][str(spec['template'])]['attributes']
        self.fire_visual = dict(actor=actor, skill=spec['skill'], buff=spec['buff'],
            signature=None, refresh_at=0., wire=wire, warning_flows=[])
        return [build_npc_spawn(NpcSpawn(actor, spec['template'], *wire[:3], layer=wire[3],
            name=attrs['szName'], level=int(attrs['nLevel']), hp=(1,1),
            camp=int(attrs['dwGang']), nature=int(attrs['dwAttitude']))),
            build_buff_add(actor, spec['buff'], actor, spec['buff'], 0, run_forever=True)]

    def fire_miss_visual(self):
        visual = self.fire_visual
        self.r.flow = (self.r.flow+1)&65535
        return [build_cast_visual_probe(visual['skill'], visual['actor'], self.r.flow, routine=0x101)]

    def sync_visuals(self):
        packets = []
        cast = self.saved['triple_fire']['cast']
        visual = self.fire_visual
        if visual is not None:
            if cast is None:
                packets.extend([*[build_cast_visual_probe(visual['skill'],visual['actor'],flow,routine=0x200)
                      for flow in visual['warning_flows']],
                    build_buff_remove(visual['actor'],visual['buff'],visual['buff']),
                    build_npc_leave(visual['actor'])])
                self.fire_visual = None
            else:
                signature = (self.saved['triple_fire']['sequence'],cast['pulse'])
                if signature != visual['signature'] or self.r.clock() >= visual['refresh_at']:
                    self.r.flow = (self.r.flow+1)&65535
                    packets.append(build_cast_visual_probe(visual['skill'],visual['actor'],
                        self.r.flow,routine=0x21))
                    visual['warning_flows'].append(self.r.flow)
                    visual.update(signature=signature,
                        refresh_at=self.r.clock()+rules()['visuals']['warning_refresh_ms']/1000)
        mark = self.saved['guizong']
        visual = self.guizong_visual
        if mark['due_ms'] is None:
            if visual is not None:
                packets.append(build_buff_remove(self.r.mall.actor,55517,visual['instance']))
                self.guizong_visual = None
        else:
            sample = self.r._sample()
            if sample is not None:
                position = tuple(sample[0])
                if visual is None or visual['position'] != position:
                    if visual is not None:
                        packets.append(build_buff_remove(self.r.mall.actor,55517,visual['instance']))
                    instance = 0x60000000 | (mark['sequence'] & 0xfffffff)
                    # 原特效followTarget=0，角色移动时重定位；不把原左右长条冒充本地12米圈。
                    packets.append(build_buff_add(self.r.mall.actor,55517,self.r.mall.actor,instance,
                        max(1,math.ceil((self.guizong_due-self.r.clock())*1000))))
                    self.guizong_visual = dict(instance=instance,position=position)
        return packets

    def clear_visuals(self):
        packets = []
        visual = self.fire_visual
        if visual is not None:
            packets.extend([*[build_cast_visual_probe(visual['skill'],visual['actor'],flow,routine=0x200)
                      for flow in visual['warning_flows']],
                build_buff_remove(visual['actor'],visual['buff'],visual['buff']),
                build_npc_leave(visual['actor'])])
            self.fire_visual = None
        visual = self.guizong_visual
        if visual is not None:
            packets.append(build_buff_remove(self.r.mall.actor,55517,visual['instance']))
            self.guizong_visual = None
        return packets

    def medicine_sites(self):
        names = {'rack':'药架','furnace':'丹炉·调药','cold':'需寒药','hot':'需热药'}
        counts = {'cold':0,'hot':0}
        sites = []
        for key,node in sorted(self.saved['nodes'].items()):
            kind = node['kind']
            if kind=='cup':
                continue
            label = names[kind]
            if kind in counts:
                counts[kind] += 1
                label += str(counts[kind])+'号'
            if not node['claimed']:
                sites.append(dict(key=key,kind=kind,label=label,position=list(node['position']),need=node['need']))
        return sites

    def wrong_material(self, color):
        # 单人开场同时受理寒热两路。只剩一路求药时才判另一种药材为错方。
        hp, maximum = self.boss['hp']
        if hp * 10 < maximum * 9 or color is None:
            return False
        needed = {n['kind'] for n in self.saved['nodes'].values()
                  if n['kind'] in ('cold','hot') and not n['claimed']}
        return len(needed) == 1 and color not in needed

    def operations(self, point, sites):
        s,at = self.saved,self.at_ms()
        enabled = (self.active() and s['phase']=='fight' and s.get('requests',{}).get('state')!='ready'
            and not self.expired() and self.pending is None and self.issued is None
            and self.command is None and s['ground_task'] is None and at>=s['gcd_until_ms'])
        rack = next((n for n in sites if n['kind']=='rack'),None)
        furnace = next((n for n in sites if n['kind']=='furnace'),None)
        rows = [dict(id='wanchunliu_pick_'+kind,label='取寒药材' if kind=='cold' else '取热药材',
            enabled=enabled and rack is not None and s['material'] is None and s['medicine'] is None
                and at>=s['ready_ms'][kind],position=None if rack is None else list(rack['position']),
            range=rules()['station_range_cm']) for kind in ('cold','hot')]
        label = '炼药（药性不符，会炼出废药）' if self.wrong_material(s['material']) else '炼药'
        rows.append(dict(id='wanchunliu_refine',label=label,enabled=enabled and furnace is not None
            and s['material'] is not None and s['medicine'] is None and at>=s['ready_ms']['refine'],
            position=None if furnace is None else list(furnace['position']),range=rules()['station_range_cm']))
        held = s['medicine'] or s['material']
        rows.append(dict(id='wanchunliu_adjust',label='调药：'+('寒转热' if held=='cold' else '热转寒' if held=='hot' else '须携带药材或成药'),
            enabled=enabled and furnace is not None and held in ('cold','hot'),
            position=None if furnace is None else list(furnace['position']),range=rules()['station_range_cm']))
        if s.get('requests',{}).get('state')=='active':
            rows.append(dict(id='wanchunliu_neutralize',label='调成中性药（本地：一份覆盖3米内寒热谷民）',
                enabled=enabled and furnace is not None and s['medicine'] in ('cold','hot'),
                position=None if furnace is None else list(furnace['position']),range=rules()['station_range_cm']))
        for node in sites:
            if node['kind'] not in ('cold','hot'):
                continue
            rows.append(dict(id='wanchunliu_throw_'+node['key'],label=f'投给{node["label"]}（尚需{node["need"]}份，范围内{len(self.throw_targets(node["key"]))}人）',
                enabled=enabled and s['medicine'] is not None and at>=throw_ready(s,s['medicine']),
                position=list(node['position']),range=rules()['throw_range_cm']))
        for op in rows:
            op['enabled'] = bool(op['enabled'] and point is not None and self.near(point,op['position'],op['range']))
        return rows

    def snapshot(self):
        sites = self.medicine_sites()
        sample = self.r.entry_sample(self.r.scene,self.r.mall.actor,self.r.context['map_id'])
        point = [*sample['physical_position'],sample['position'][3]] if sample else None
        s = self.saved
        geometry = None
        if point and sites and s['phase']=='fight':
            fire = s.get('triple_fire')
            cast = None if fire is None else fire['cast']
            wanted = ('furnace' if cast is not None and (s['medicine'] or s['material'])==cast['element']
                      else 'furnace' if s.get('requests',{}).get('state')=='active' and s['medicine'] in ('cold','hot')
                      else s['medicine'] or ('furnace' if s['material'] else 'rack'))
            available = (n for n in sites if (n['kind']==wanted or wanted=='neutral' and n['kind'] in ('cold','hot')) and n['position'][3]==point[3])
            target = min(available,key=lambda n:(-len(self.throw_targets(n['key'])) if wanted=='neutral' else 0,
                math.dist(point[:2],n['position'][:2])),default=None)
            geometry = dict(kind='medicine',player=point,sites=sites,target=target['key'] if target else None,
                material=s['material'],medicine=s['medicine'],effective=s['effective'],cup=None,fire=None,guizong=None,
                requests=None,enraged=self.enrage_multiplier()>1)
            q = s.get('requests')
            if q is not None:
                index = len(q['results'])
                geometry['requests'] = dict(state=q['state'],round=min(3,index+1),completed=index,
                    target=rules()['effective_counts'][index] if index<3 else 0,
                    served=self.request_served() if index<3 else 0,results=copy.deepcopy(q['results']),
                    remaining_ms=None if self.request_due is None else max(0,round(self.request_due*1000)-self.at_ms()),
                    radius=rules()['throw_area_cm'])
            if cast is not None and self.fire_due is not None:
                geometry['fire'] = dict(position=list(cast['origin']),element=cast['element'],
                    radius=rules()['triple_fire']['range_cm'],remaining=3-cast['pulse'],
                    remaining_ms=max(0,round(self.fire_due*1000)-round(self.r.clock()*1000)),
                    same_layer=point[3]==cast['origin'][3])
            if self.guizong_due is not None:
                geometry['guizong'] = dict(position=list(point),radius=rules()['guizong']['range_cm'],
                    remaining_ms=max(0,round(self.guizong_due*1000)-round(self.r.clock()*1000)))
            for spec in s['nodes'].values():
                if spec['kind']=='cup' and not spec['claimed']:
                    node = self.nodes.get(spec['actor'])
                    if node is not None and node['visible']:
                        rule = rules()['overfull']
                        geometry['cup'] = dict(key=spec['key'],position=list(spec['position']),
                            radius=rule['range_cm'],remaining_ms=max(0,math.ceil((node['cup_deadline']-self.r.clock())*1000)),
                            same_layer=point[3]==spec['position'][3])
        return dict(kind='erengu_wanchunliu_medicine',**copy.deepcopy(self.saved),title='万春流',
            pending=self.pending is not None,operations=self.operations(point,sites),geometry=geometry,shared_verified=False,
            text='开场100%至90%按在场谷民所需取药。只剩一种需求时，另一种药材会炼成废药，可先在丹炉调药纠正。低于90%出现2寒2热，低于70%出现4寒4热，低于50%换为最后8人。限时心魔期间普通求药暂停。心魔寒热：70%、40%、10%三轮，各60秒救治35、33、30人。求药期间首领无敌并暂停其他招式；地形就绪后计时。单人本地：谷民分三组，炼成药后在丹炉调成中性药，投给组内中间谷民，覆盖目标3米内同层且高差不超过3米的实际谷民；中性适配寒热，非中性错药仍加重病情。未达标后续伤害翻倍至重置。三组布局、中性转换、群体分配及暴走倍率是本地映射。取药与炼药仍需往返原站点。 在药架和丹炉2.5米内取药、炼药，谷民20米内投药。投错药会加重病情。过盛药盅出现后10秒内靠近4米承伤消除；超时同层全场爆炸。本地承伤20%、爆炸90%最大气血。药火三叠锁定后离开6米圈，1.8秒后首击，随后每2秒一次，共三次，每次25%最大气血；本地调药点复用丹炉：2.5米内转换寒热药材或成药，转换后与当前药火异性便中断剩余连击；空手不能调药，已到期伤害先结算。调药共用0.5秒冷却，中断提交后30秒再出药火。这些范围、间隔、伤害与调药映射为本地规则。万药归宗点名5秒后在本人身上爆发，圈随角色移动和换层；本地首次24秒、结算后40秒再出、12米提示圈、本人承伤20%最大气血。多人波及待接。',unfinished=resources()['unfinished'])

    def command_poll(self, point):
        command,s,at = self.command,self.saved,self.at_ms()
        if command['command_id'] in s['commands']:
            return self.finish_command(command,'executed','本次操作已保存。')
        if command['operation']=='wanchunliu_throw_area':
            operation = self.native_medicine.prepare_area(command, point)
            if operation is None:return []
            if operation is False:
                return self.finish_command(command,'rejected','投药选点、地形或距离不满足。')
        else:
            operation = next((row for row in self.operations(point,self.medicine_sites()) if row['id']==command['operation']),None)
        if (operation is None or operation['position'] is None or s['phase']!='fight'
                or not self.near(point,operation['position'],operation['range']) or at<s['gcd_until_ms']):
            return self.finish_command(command,'rejected','站点地形尚未就绪、距离不符或冷却中。')
        action = command['operation'].removeprefix('wanchunliu_')
        if action in ('pick_cold','pick_hot'):
            color = action.removeprefix('pick_')
            valid = s['material'] is None and s['medicine'] is None and at>=s['ready_ms'][color]
            skill,cd_key,cd = rules()['pickup_skills'][color],color,rules()['pickup_cd_ms']
        elif action=='refine':
            color = s['material']
            valid = color is not None and s['medicine'] is None and at>=s['ready_ms']['refine']
            skill,cd_key,cd = rules()['refine_skill'],'refine',rules()['refine_cd_ms']
        elif action=='neutralize':
            valid = s['requests']['state']=='active' and s['medicine'] in ('cold','hot')
            color,skill,cd_key,cd = 'neutral',None,None,0
        elif action=='adjust':
            held = s['medicine'] or s['material']
            valid = held in ('cold','hot')
            color = 'hot' if held=='cold' else 'cold'
            skill,cd_key,cd = None,None,0
        elif action=='throw_area':
            color = s['medicine']
            valid = color in ('cold','hot') and at>=throw_ready(s,color)
            skill = command['native_medicine']['skill']
            cd_key,cd = 'throw_'+str(color),rules()['throw_cd_ms']
        else:
            color = s['medicine']
            key = action.removeprefix('throw_')
            node = s['nodes'][key]
            valid = color is not None and not node['claimed'] and at>=throw_ready(s,color)
            skill = rules()['throw_skills'][color] if color in ('cold','hot') else None
            cd_key,cd = 'throw_'+str(color),rules()['throw_cd_ms']
        if not valid:
            return self.finish_command(command,'rejected','药材、成药或原技能冷却不满足。')
        mismatch = action in ('pick_cold','pick_hot','refine') and self.wrong_material(color)
        targets = []
        if action.startswith('throw_'):
            targets = operation['targets'] if action=='throw_area' else self.throw_targets(key)
        fire = s['triple_fire']['cast']
        interrupted = action=='adjust' and fire is not None and color!=fire['element']
        def change(draft):
            state = draft.travel['instance']['wanchunliu']
            if action.startswith('pick_'):
                state['material'] = color
            elif action=='refine':
                state.update(material=None,medicine=None if mismatch else color)
            elif action=='neutralize':
                state['medicine'] = color
            elif action=='adjust':
                state['medicine' if state['medicine'] is not None else 'material'] = color
                if interrupted:
                    state['triple_fire'].update(cast=None,next_ms=at+rules()['triple_fire']['interval_ms'])
            else:
                state['medicine'] = None
                for target_key in targets:
                    target = state['nodes'][target_key]
                    if target['kind']==color or color=='neutral':
                        target['need'] -= 1
                        if target['need']==0:
                            target['claimed'] = True
                            state['effective'] += 1
                    else:
                        target['need'] += rules()['wrong_need_increment']
                        target['wrong'] += 1
                q = state['requests']
                if q['state']=='active' and self.request_served(state)==rules()['effective_counts'][len(q['results'])]:
                    self.finish_request(state,True)
            if cd_key=='throw_neutral':
                state['ready_ms'].update(throw_cold=at+cd,throw_hot=at+cd)
            elif cd_key is not None:
                state['ready_ms'][cd_key] = at+cd
            state['gcd_until_ms'] = at+rules()['gcd_ms']
            state['commands'].append(command['command_id'])
        def install():
            message = ('药性已转换，药火三叠已中断。' if interrupted else '药性已转换。') if action=='adjust' else '用药结果已保存。'
            if mismatch:
                message = ('药性不符，炼出了废药，请重新取药。' if action=='refine'
                           else '当前无人需要这种药，炼药前请先在丹炉调换寒热。')
            packets = self.finish_command(command,'executed',message)
            if mismatch:
                packets.extend(self.r._notice(message))
            self.r.emit('wanchunliu_medicine_committed',operation=action,skill=skill,captured_ms=at,
                command_id=command['command_id'],effective=self.saved['effective'],targets=targets)
            return packets+self.refresh_nodes()
        return self.marker(action,change,install)

    def poll(self):
        packets = self._poll_state()
        if self.active():
            packets.extend(self.sync_visuals())
        return packets

    def _poll_state(self):
        if self.expired():
            return self.poll_deadline()
        if self.pending is not None:
            return self.retry()
        if not self.active():
            return []
        if any(key not in self.saved for key in ('overfull','triple_fire','guizong','requests')):
            return self.marker('upgrade_medicine',lambda draft:None)
        sample = self.r._sample()
        if sample is None:
            return []
        point = sample[0]
        from native_dungeon_units import position
        step = self.boss['step']
        if step is not None:
            self.boss['physical'], self.boss['wire'] = position(self.boss, self.r.clock())
            if self.r.clock() >= step['end_at']:
                self.boss['step'] = None
        leash = int(self.boss['row']['original_definition']['attributes']['nChaseRange'])
        if self.boss['aggro'] and math.dist(point[:3],self.boss['spawn_physical'][:3])>leash:
            return self.r._reset_leash(point)
        packets = self.refresh_nodes()
        self.sync_fire()
        self.sync_guizong()
        self.sync_requests()
        packets.extend(self.native_pickup.sync())
        packets.extend(self.native_medicine.sync())
        if self.issued is not None:
            return packets+self.r._attack(self.issued.position,environment=self.issued)
        if self.guizong_due is not None and self.r.clock()>=self.guizong_due:
            return packets+self.guizong_hit(point)
        if self.fire_due is not None and self.r.clock()>=self.fire_due:
            return packets+self.fire_hit(point)
        for spec in self.saved['nodes'].values():
            if spec['kind']=='cup' and not spec['claimed']:
                explode = self.r.clock()>=self.nodes[spec['actor']]['cup_deadline']
                if explode or self.near(point,spec['position'],rules()['overfull']['range_cm']):
                    return packets+self.cup_hit(point,spec,explode=explode)
        if self.command is not None:
            return packets+self.command_poll(point)
        if self.saved['ground_task'] is not None:
            self.poll_ground()
            return packets+(self.start_nodes() if self.ground else [])
        mark_due = self.saved['guizong']['next_ms']
        if mark_due is not None and self.r.clock()>=max(mark_due/1000,self.guizong_next_not_before):
            return packets+self.aim_guizong()
        fire_due = self.saved['triple_fire']['next_ms']
        if fire_due is not None and self.r.clock()>=max(fire_due/1000,self.fire_next_not_before):
            return packets+self.aim_fire(point)
        cup_due = self.saved['overfull']['next_ms']
        if cup_due is not None and self.at_ms()>=cup_due:
            return packets+self.aim_cup(point)
        due = self.saved['attack_next_ms']
        if due is not None and self.at_ms()>=due and self.near(point,self.boss['physical'],
                resources()['skills'][str(rules()['basic_skill'])]['fields']['m_nNeedsDistanceMax']):
            return packets+self.issue(point)
        if self.boss['aggro'] and self.r.barrier.active is None and self.saved['requests']['state']=='idle':
            from native_dungeon_barrier_geometry import arenas,region
            from native_career_target_runtime import blocks_ai
            arena=arenas()[str(self.r.context['map_id'])]['2']
            entry=self.r.c.active[0].entry_skills
            if (region(arena,self.boss['physical']) is None and region(arena,point) is not None
                    and not entry.controlled(self.boss['actor'],include_npc_suppression=False)
                    and not blocks_ai(self.r,entry,self.boss['actor'])):
                return packets+self.r._walk(self.boss,point,entry,self.r.clock())
        return packets

    def prepare_control(self, hit, plan, incoming):
        return None

    def bound(self):
        return False

    def reject_cast(self, skill):
        if self.pending is not None:
            return '万春流正在提交'
        if self.expired():
            return '万春流求药已到期'
        if self.r.context['map_id']!=202542 or self.saved['material'] is None:
            return None
        from native_dungeon_damage import catalog_from_profile
        row = catalog_from_profile(self.r.c.profile)['nodes'].get(str(skill))
        if skill==rules()['refine_skill'] or row is not None and {9,48}&set(row['fixed_categories']):
            return None
        return '原55565搬药状态禁止此技能'

    def accepted(self, key, cast):
        return []


    def __init__(self, runtime):
        self.r, self.boss = runtime, runtime.boss
        if self.boss['row']['template_id'] != resources()['bosses'][str(runtime.context['map_id'])]:
            raise ValueError('万春流原模板不符')
        self.pending = self.issued = self.command = None
        self.read = self.read_signature = None
        self.nodes, self.ground, self.seen = {}, {}, {}
        self.ground_query = self.ground_batch = self.ground_deadline = None
        self.history = []
        self.fire_signature = self.fire_due = None
        self.fire_next_not_before = 0.
        self.guizong_signature = self.guizong_due = None
        self.guizong_next_not_before = 0.
        self.request_signature = self.request_due = None
        self.fire_visual = None
        self.guizong_visual = None
        self.closed = False
        from native_dungeon_wanchunliu_input import NativePickup
        self.native_pickup = NativePickup(self)
        from native_dungeon_wanchunliu_medicine_input import NativeMedicine
        self.native_medicine = NativeMedicine(self)


    @property
    def saved(self):
        return self.r.context['wanchunliu']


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
            raise DamageRejected('wanchunliu_pending')


    def store_committed(self):
        # 原finish_phase/installed仍需读取本批节点及HP，下一poll才同步显隐。
        return None


    def seal(self, draft, finish, *, kind, hit=None, plan=None):
        if self.pending is not None:
            raise ValueError('万春流已有待提交提案')
        self.pending = dict(before=self.r.store.state, draft=draft, content=copy.deepcopy(vars(draft)),
            finish=finish, kind=kind, hit=hit, plan=copy.deepcopy(plan), serial=self.saved['serial'],
            token=self.token, round=self.saved['round'], rng=self.r.rng.getstate(), flow=self.r.flow)
        return self.retry()


    def retry(self):
        p = self.pending
        if (self.r.store.state is not p['before'] or self.saved['serial'] != p['serial']
                or self.token != p['token'] or self.saved['round'] != p['round'] or vars(p['draft']) != p['content']):
            raise ValueError('万春流原before/draft/完整内容已变化')
        if p['hit'] is not None:
            p['hit'].validate()
        rng, flow = self.r.rng.getstate(), self.r.flow
        self.r.rng.setstate(p['rng'])
        self.r.flow = p['flow']
        fire_visual = self.fire_visual
        try:
            packets = p['finish']()
        except Exception:
            if self.r.store.state is p['before']:
                self.r.rng.setstate(rng)
                self.r.flow = flow
            raise
        if self.r.store.state is not p['draft']:
            raise ValueError('万春流安装尾段未提交原draft')
        if p['hit'] is not None:
            hit, plan = p['hit'], p['plan']
            if hit.kind in ('triple_fire','guizong','cup_absorb','cup_explode'):
                actor = (fire_visual['actor'] if hit.kind == 'triple_fire' else
                         self.saved['nodes'][hit.key]['actor'] if hit.kind.startswith('cup_') else self.boss['actor'])
                skill = fire_visual['skill'] if hit.kind == 'triple_fire' else hit.skill_id
                self.r.flow = (self.r.flow+1)&65535
                visual = build_cast_visual_probe(skill, actor, self.r.flow, routine=0x101)
                packets.insert(0, append_damage_feedback(visual, [(self.r.mall.actor,
                    plan['damage'], plan['new_hp'][0], int(any(h['critical'] for h in plan['hits'])))]))
            row = dict(receipt=hit.receipt, kind=hit.kind, key=hit.key, at=hit.at,
                schedule_ms=hit.schedule_ms, committed_at=self.r.clock(), connected=hit.connected,
                damage=plan['damage'], incoming_damage=plan['incoming_damage'],
                hp_before=plan['expected_hp'], hp_after=plan['new_hp'])
            self.history.append(row)
            self.r.emit('wanchunliu_hit_committed', hit_kind=row['kind'], **{k:v for k,v in row.items() if k!='kind'})
        if self.pending is p:
            self.pending = None
        self.issued = None
        if not self.closed:
            self.sync_nodes()
            self.sync_fire()
            self.sync_guizong()
            self.sync_requests()
            packets.extend(self.sync_visuals())
            packets.extend(self.native_pickup.sync())
            packets.extend(self.native_medicine.sync())
        return packets


    def stage_phase(self, entry, packet, phase, draft, finish):
        if self.r.c.active[0].entry_skills is not entry or entry.authorize(packet) is not phase:
            raise ValueError('万春流原玩家阶段已变化')
        def install():
            from native_tianxiang_current_source import cancelled
            # 已授权并封存的伤害只重试原提交；写盘延迟不重新计算技能有效期。
            if (self.r.c.active[0].entry_skills is not entry or entry.issued.get(packet) is not phase
                    or not phase['valid'] or entry.generation != phase['generation']
                    or cancelled(entry, phase)):
                raise ValueError('万春流原玩家阶段已变化')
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


    def ground_points(self):
        return [{k: p[k] for k in ('key','x','y','layer')} for p in self.saved['ground_task']['points']]


    def cancel_ground(self):
        if self.ground_query is not None:
            self.r.terrain.cancel_height(self.ground_query)
        self.ground_query = self.ground_batch = self.ground_deadline = None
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
            raise ValueError('万春流地形场景不符')
        values = {row['key']: row for row in answer['points']}
        ground = {}
        for point in points:
            row = values[point['key']]
            if not row['ok']:
                return
            if ((row['x'], row['y']) != (point['x'], point['y'])
                    or not math.isfinite(row['physical_z']) or not 0 <= round(row['wire_z']) < 2**24):
                raise ValueError('万春流地形坐标不符')
            ground[point['key']] = dict(position=[row['x'], row['y'], row['physical_z'], point['layer']],
                wire=[row['x'], row['y'], round(row['wire_z']), point['layer']])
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
                        raise ValueError('万春流退休registry身份不符')
                    if node['visible']:
                        if spec['kind'] == 'cup':
                            packets.append(build_buff_remove(actor, 55534, 55534))
                        packets.append(build_npc_leave(actor))
                        node['visible'] = False
                continue
            if actor not in self.nodes:
                self.nodes[actor] = self.r.dungeon_units[actor] = self.node(spec)
                if spec['kind']=='cup':
                    self.nodes[actor]['cup_deadline'] = max(self.saved['overfull']['deadline_ms']/1000,
                        self.r.clock()+rules()['overfull']['window_ms']/1000)
            node = self.nodes[actor]
            visible = not spec['claimed'] and node['hp'][0] > 0
            if visible and not node['visible']:
                row = node['row']
                attrs = row['original_definition']['attributes']
                packets.extend([build_npc_spawn(NpcSpawn(actor, row['template_id'], *node['wire'][:3],
                    layer=node['wire'][3], name=row['name'], level=row['level'], hp=node['hp'],
                    camp=int(attrs['dwGang']), nature=int(attrs['dwAttitude']))),
                    build_unit_powers(actor, hp=node['hp'], dingli=node['dingli'])])
                if spec['kind'] == 'cup':
                    packets.append(build_buff_add(actor, 55534, actor, 55534, 0, run_forever=True))
            elif not visible and node['visible']:
                packets.append(build_npc_leave(actor))
            node['visible'] = visible
            node['enemy'] = visible and False
        return packets


    def cleanup(self, *, send_leave=True):
        self.cancel_ground()
        packets = self.native_pickup.clear()+self.native_medicine.clear()
        if self.command is not None:
            packets.extend(self.finish_command(self.command, 'rejected', '万春流场次已结束。'))
        packets.extend(self.clear_visuals())
        for actor, node in self.nodes.items():
            if self.r.dungeon_units.pop(actor) is not node:
                raise ValueError('万春流清理registry身份不符')
            if node['visible']:
                if node['kind'] == 'cup':
                    packets.append(build_buff_remove(actor, 55534, 55534))
                packets.append(build_npc_leave(actor))
                node['visible'] = False
        self.nodes.clear()
        self.pending = self.issued = None
        self.read = self.read_signature = None
        self.guizong_signature = self.guizong_due = None
        self.request_signature = self.request_due = None
        self.closed = True
        self.r.c.active[0].entry_skills.cancel('wanchunliu_cleanup')
        return packets if send_leave else []


    def enqueue(self, command):
        if (not self.active() or self.command is not None or self.pending is not None or self.issued is not None
                or command['mechanic_token'] != self.token or command['mechanic_round'] != self.saved['round']):
            raise ValueError('万春流场次已变化或正在提交')
        self.command = copy.deepcopy(command)


    def finish_command(self, command, status, message):
        portal = self.r.c.portal
        if portal is not None:
            portal.seen[command['command_id']] = status
            portal.last_result = dict(command_id=command['command_id'], status=status, message=message)
        self.command = None
        return self.native_pickup.complete(command, status)+self.native_medicine.complete(command, status)


    def node(self, spec):
        attrs = resources()['npcs'][str(spec['template'])]['attributes']
        hp = tuple(self.r.context['hp'][str(spec['actor'])])
        dp = int(attrs['nMAX_DINGLI'])
        row = dict(boss_id=2, template_id=spec['template'], name=attrs['szName'], level=int(attrs['nLevel']),
            max_hp=hp[1], skills=[], position=dict(zip(('x','y','z','layer'),spec['wire'])),
            original_definition=dict(attributes=copy.deepcopy(attrs)))
        if spec['kind']=='cup':
            row['name'] = '过盛药盅'
        return dict(actor=spec['actor'], key=spec['key'], kind=spec['kind'], row=row, hp=hp, dingli=(dp,dp),
            physical=tuple(spec['position']), wire=tuple(spec['wire']), spawn_physical=tuple(spec['position']),
            spawn_wire=tuple(spec['wire']), visible=False, enemy=False, service=False, target_is_boss=False,
            aggro=False, phase=0, step=None, next_attack=0, last_move=self.r.clock(), skill_ready={}, skill_index=0,
            owned_facing_radians=0., owned_facing_verified=True, owned_facing_origin='LOCAL placement direction')
