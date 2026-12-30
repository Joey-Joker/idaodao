"""江小鱼悬棺问路单人LOCAL方案，原第四奖励与完整职业安装链。"""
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
from skill_protocol import build_cast_visual_probe
from native_dungeon_packets import build_unit_powers
from npc_protocol import NpcSpawn, build_npc_spawn, build_npc_leave

MAPS = (202541, 202542)
FIELDS = {'token','round','serial','phase','started_ms','cycle','next_ms','cast','nodes','ground_task','link_mode'}


@lru_cache(maxsize=1)
def resources():
    return json.loads((Path(__file__).parent/'static/dungeons/erengu_jiangxiaoyu_coffin.json').read_bytes())


@lru_cache(maxsize=1)
def rules():
    return {key:row['value'] for key,row in resources()['rules'].items()}


def current(runtime):
    value = getattr(runtime,'document_mechanics',None)
    return value if type(value) is JiangXiaoYu else None


def damage_nodes():
    result = {}
    for skill in (20259672,20259602,20259531):
        row = resources()['skills'][str(skill)]
        f = row['fields']
        result[str(skill)] = dict(id=skill, fields={key:f[key] for key in (
            'm_eLifeDamageType','m_nLifeDamageValue','m_fLifeDamageFactor','m_fLifeDamageParam','m_fGongLiDamageFactor')},
            selection=dict(distanceMin=f['m_nNeedsDistanceMin'],distanceMax=f['m_nNeedsDistanceMax'],
                range=f['m_fSelectRange'],method=f['m_eSelectMethod'],modelType=f['m_eSelectModelType']),
            declared_subskills=[],cooldown=dict(length_ms=f['m_fCDLength']),cost_mp=f['m_nCostMP'],
            behavior_id=f['m_nBehaviorID'],has_logic=False,functions={},
            fixed_categories=[f['m_nCategory'+str(i)] for i in range(1,5)],
            original_row_sha256=row['sha256'],source='原正伤行；长条与钩爪关联及调度LOCAL')
    return result


def reset_draft(draft):
    context = draft.travel['instance']
    previous = context.get('jiangxiaoyu')
    if previous is not None:
        actors = {node['actor'] for node in previous['nodes'].values()}
        for actor in actors:
            context['hp'].pop(str(actor),None)
        context['dead'] = [actor for actor in context['dead'] if actor not in actors]
    context['jiangxiaoyu'] = dict(token=uuid.uuid4().hex,
        round=1 if previous is None else previous['round']+1,serial=0,phase='fight',started_ms=None,
        cycle=0,next_ms=None,cast=None,nodes={},ground_task=None,link_mode=rules()['link_mode'],feiyan_done=False,
        dice=dict(state='waiting',rolls=[],commands=[],next_poison_ms=None,ready_ms=0),
        clones=dict(started=False,cursor=0))


def validate_saved(s, context):
    if (type(s) is not dict or set(s)-{'feiyan_done'} not in (FIELDS,FIELDS|{'dice'},FIELDS|{'dice','clones'})
            or 'feiyan_done' in s and type(s['feiyan_done']) is not bool or context['map_id'] not in MAPS):
        raise ValueError('江小鱼存档字段或地图不符')
    if (type(s['token']) is not str or len(s['token'])!=32 or s['round']<1
            or s['phase'] not in ('fight','coffins','dice','final','done','closed') or s['link_mode']!=rules()['link_mode']):
        raise ValueError('江小鱼场次或单人范围不符')
    for key in ('round','serial','cycle'):
        if type(s[key]) is not int or s[key]<0:
            raise ValueError('江小鱼计数非法 '+key)
    for key in ('started_ms','next_ms'):
        if s[key] is not None and (type(s[key]) is not int or s[key]<0):
            raise ValueError('江小鱼持久时刻非法 '+key)
    if type(s['nodes']) is not dict:
        raise ValueError('江小鱼节点表不符')
    dice = s.get('dice')
    if dice is not None:
        if (type(dice) is not dict or set(dice)!={'state','rolls','commands','next_poison_ms','ready_ms'}
                or dice['state'] not in ('waiting','rolling','antidote','cured','lost')
                or type(dice['rolls']) is not list or len(dice['rolls'])>5
                or type(dice['commands']) is not list or len(dice['commands'])>6
                or len(set(dice['commands']))!=len(dice['commands'])
                or type(dice['ready_ms']) is not int or dice['ready_ms']<0
                or dice['next_poison_ms'] is not None and (type(dice['next_poison_ms']) is not int or dice['next_poison_ms']<0)):
            raise ValueError('江小鱼骰子存档不符')
        for roll in dice['rolls']:
            if type(roll) is not list or len(roll)!=3 or any(type(face) is not int or not 1<=face<=6 for face in roll):
                raise ValueError('江小鱼必须保存三颗1至6点骰子')
        if len(dice['commands'])!=len(dice['rolls'])+(dice['state']=='cured'):
            raise ValueError('江小鱼掷骰或服药回执数不符')
        won = bool(dice['rolls'] and sum(dice['rolls'][-1])>rules()['dice']['target'])
        if (any(sum(roll)>rules()['dice']['target'] for roll in dice['rolls'][:-1])
                or (dice['state'] in ('antidote','cured'))!=won
                or dice['state']=='lost' and len(dice['rolls'])!=5
                or dice['state']=='rolling' and len(dice['rolls'])>=5
                or dice['state']=='waiting' and dice['rolls']):
            raise ValueError('江小鱼点数和骰子阶段不符')
        if s['phase'] not in ('done','closed'):
            if ((s['phase']=='dice')!=(dice['state'] in ('rolling','antidote'))
                    or (dice['next_poison_ms'] is not None)!=(dice['state'] in ('rolling','antidote','lost'))):
                raise ValueError('江小鱼毒伤与骰子阶段不符')
    clones = s.get('clones')
    if clones is not None and (type(clones) is not dict or set(clones)!={'started','cursor'}
            or type(clones['started']) is not bool or type(clones['cursor']) is not int or clones['cursor']<0):
        raise ValueError('江小鱼分身存档不符')
    actors = set()
    templates = {'wood':20258511,'iron':20258512,'drop':20258502,
                 'clone':resources()['bosses'][str(context['map_id'])]}
    for key,node in s['nodes'].items():
        if (set(node)!={'key','kind','template','actor','position','wire','claimed','born_ms'}
                or node['key']!=key or node['kind'] not in templates
                or node['template']!=templates[node['kind']] or type(node['actor']) is not int
                or node['actor']<=0 or node['actor'] in actors or str(node['actor']) not in context['hp']
                or type(node['claimed']) is not bool or type(node['born_ms']) is not int):
            raise ValueError('江小鱼棺节点来源或时刻不符')
        actors.add(node['actor'])
        for field in ('position','wire'):
            point = node[field]
            if (type(point) is not list or len(point)!=4
                    or any(type(v) not in (int,float) or not math.isfinite(v) for v in point)):
                raise ValueError('江小鱼地形坐标不符')
    task = s['ground_task']
    if task is not None:
        if (set(task)!={'batch','kind','points','captured_ms'} or task['batch']!=s['cycle']
                or task['kind'] not in ('coffins','drop','clones') or type(task['captured_ms']) is not int
                or len(task['points'])!={'coffins':3,'drop':1,'clones':rules()['clones']['count']}[task['kind']]):
            raise ValueError('江小鱼地形任务不符')
        for point in task['points']:
            if (set(point)!={'key','kind','template','x','y','layer'}
                    or point['kind'] not in templates or point['template']!=templates[point['kind']]
                    or any(type(point[k]) is not int for k in ('x','y','layer'))):
                raise ValueError('江小鱼地形任务点不符')
    cast = s['cast']
    if cast is not None:
        if (set(cast)!={'kind','cycle','key','at_ms','due_ms','origin','wire','direction'}
                or cast['kind'] not in ('strip','drop','feiyan','clone') or cast['cycle']!=s['cycle']
                or type(cast['at_ms']) is not int or type(cast['due_ms']) is not int
                or cast['due_ms']-cast['at_ms']!=rules()[{'strip':'strip_row','drop':'second_drop','feiyan':'feiyan','clone':'clones'}[cast['kind']]]['cast_ms']):
            raise ValueError('江小鱼封存读条不符')
        for field,size in (('origin',4),('wire',4),('direction',2)):
            if (type(cast[field]) is not list or len(cast[field])!=size
                    or any(type(v) not in (int,float) or not math.isfinite(v) for v in cast[field])):
                raise ValueError('江小鱼封存方向或位置不符')
        if cast['kind']=='feiyan' and (s['phase']!='fight' or cast['key']!='' or cast['direction']!=[0.,0.]):
            raise ValueError('江小鱼飞燕逐月阶段或锁点不符')
        if cast['kind']=='drop' and (cast['key'] not in s['nodes'] or s['nodes'][cast['key']]['kind']!='drop'):
            raise ValueError('江小鱼掉棺读条缺少来源')
        if cast['kind']=='clone' and (s['phase']!='final' or cast['key'] not in s['nodes']
                or s['nodes'][cast['key']]['kind']!='clone' or clones is None or not clones['started']):
            raise ValueError('江小鱼分身读条缺少来源')


@dataclass(frozen=True)
class JiangHit(HazardHit):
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
    blocked_by: int = 0
    aim_ms: int = 0

    @property
    def receipt(self):
        return f'jiangxiaoyu:{self.token}:{self.round}:{self.serial}:{self.kind}:{self.key}'

    def validate(self):
        m = self.controller
        if (not m.active() or m.token!=self.token or m.saved['round']!=self.round
                or m.saved['serial']!=self.serial or m.boss['hp'][0]<=0):
            raise ValueError('江小鱼来袭场次已变化')
        if self.kind=='poison':
            dice = m.saved['dice']
            if (dice['next_poison_ms']!=self.schedule_ms or dice['state'] not in ('rolling','antidote','lost')
                    or self.source is not m.boss):
                raise ValueError('江小鱼骰毒来袭已变化')
            return
        cast = m.saved['cast']
        if (cast is None or cast['kind']!=self.kind or cast['due_ms']!=self.schedule_ms
                or cast['at_ms']!=self.aim_ms or tuple(cast['origin'])!=self.origin
                or tuple(cast['wire'])!=self.origin_wire or tuple(cast['direction'])!=self.direction):
            raise ValueError('江小鱼来袭读条或锁点已变化')
        if self.kind in ('drop','clone'):
            spec = m.saved['nodes'][self.key]
            source = m.nodes.get(spec['actor'])
            if (spec['claimed'] or source is None or self.source is not source
                    or spec['actor']!=self.source_actor or tuple(spec['position'])!=self.origin
                    or not source['visible'] or source['enemy']!=(self.kind=='clone')):
                raise ValueError('江小鱼掉棺来源已变化')
        elif self.source is not m.boss:
            raise ValueError('江小鱼长条来源已变化')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        self.validate()
        r = self.controller.r
        if self.ordinary_skill:
            caster = replace(r._npc(self.source),position=self.origin,enemy=True)
            data = copy.deepcopy(r._npc_data())
            selection = data['nodes'][str(self.skill_id)]['selection']
            selection['distanceMax'] = max(selection['distanceMax'],math.dist(self.origin[:3],self.position[:3]))
            plan = quote_npc_attack(self.skill_id,caster,defender,policy=POLICY,rng=r.rng,
                catalog_data=data,aggregate_combo=False,incoming=incoming,
                incoming_modifiers=incoming_modifiers,now=self.at)
        else:
            plan = HazardHit.quote(self,defender,incoming=incoming,incoming_modifiers=incoming_modifiers)
            plan['hits'][0]['hit'] = self.connected
        plan.update(document_receipt=self.receipt,jiangxiaoyu_kind=self.kind,connected=self.connected)
        plan['notes'] = ['原长条/掉棺面板与伤害标量及职业防御；钩爪关联、时钟、几何LOCAL。']
        if self.kind=='feiyan':
            plan['notes'] = ['飞燕逐月单人本地规则：固定8米圈、2.3秒预警、35%最大气血；原技能仅作候选表现。']
        if self.kind=='poison':
            plan['notes'] = ['骰子中毒56652的单人本地规则：每3秒3%最大气血；66613仅复用环境受击报文载体。']
        if self.kind=='clone':
            plan['notes'] = ['39%分身本地映射：本体模型及原20259531正伤行；数量、HP、位置和调度为单人规则。']
        return plan

    def committed(self):
        if self.receipt not in self.controller.r.context['casts']:
            raise ValueError('江小鱼来袭缺少同Store回执')


class JiangXiaoYu:
    def live_coffins(self):
        return [spec for spec in self.saved['nodes'].values() if spec['kind'] in ('wood','iron')
            and not spec['claimed'] and self.r.context['hp'][str(spec['actor'])][0]>0]

    def safe_iron(self, point):
        rule = rules()['iron_safe']
        for spec in self.live_coffins():
            origin = spec['position']
            if (spec['kind']=='iron' and point[3]==origin[3] and abs(point[2]-origin[2])<=rule['height_cm']
                    and math.hypot(point[0]-origin[0],point[1]-origin[1])<=rule['radius_cm']):
                return spec['actor']
        return 0

    def cover(self, origin, point):
        dx,dy,dz = (point[i]-origin[i] for i in range(3))
        length2 = dx*dx+dy*dy
        if point[3]!=origin[3] or (length2==0 and dz==0):
            return 0
        rule = rules()['cover']
        contacts = []
        for spec in self.live_coffins():
            p = spec['position']
            if p[3]!=origin[3]:
                continue
            # 沿线段同时处于圆截面与高度范围内，才碰到棺体。
            entry,leave = 0.,1.
            px,py = p[0]-origin[0],p[1]-origin[1]
            radius2 = rule['radius_cm']**2
            if length2:
                center = (px*dx+py*dy)/length2
                radial2 = (px*dy-py*dx)**2/length2
                if radial2>radius2:
                    continue
                span = math.sqrt((radius2-radial2)/length2)
                entry,leave = max(entry,center-span),min(leave,center+span)
            elif px*px+py*py>radius2:
                continue
            offset = p[2]-origin[2]
            height = rule['height_cm']
            if dz:
                lower,upper = sorted(((offset-height)/dz,(offset+height)/dz))
                entry,leave = max(entry,lower),min(leave,upper)
            elif abs(offset)>height:
                continue
            if entry<=leave and entry<1 and leave>0:
                contacts.append((entry,spec['actor']))
        return min(contacts)[1] if contacts else 0

    def project(self, npc):
        if npc.actor_id==self.boss['actor']:
            if 'jiangxiaoyu_projected' in npc.adapter_notes:
                return npc
            s = self.saved
            gate = 0
            if s['phase']=='fight':
                opening = rules()['feiyan']['min_hp_percent']
                gate = (opening if not s.get('feiyan_done') and npc.hp*100>=npc.max_hp*opening
                        else rules()['threshold']['percent'])
            elif s['phase']=='coffins':
                # 首次长条和落棺均结算后再开骰。玄铁棺避开新锁定也算完成这一轮。
                first = s['cycle']==0 or s['cycle']==1 and (s['cast'] is not None or s['ground_task'] is not None)
                gate = rules()['dice']['threshold_percent'] + int(first)
            elif s['phase']=='final' and ('clones' not in s or not s['clones']['started'] or s['ground_task'] is not None):
                gate = rules()['clones']['threshold_percent']
            floor = min(npc.hp,npc.max_hp*gate//100)
            return replace(npc,hp_floor=floor,enemy=self.saved['phase'] in ('fight','coffins','dice','final'),
                hp_damage_multiplier=0. if self.saved['phase']=='dice' else npc.hp_damage_multiplier,
                adapter_notes=(*npc.adapter_notes,'jiangxiaoyu_projected'))
        node = self.nodes.get(npc.actor_id)
        if node is None:
            return npc
        spec = self.saved['nodes'][node['key']]
        enemy = (spec['kind'] in ('wood','iron','clone') and not spec['claimed']
            and self.r.context['hp'][str(npc.actor_id)][0]>0)
        return replace(npc,hp_floor=0,enemy=enemy,visible=node['visible'])

    def close_state(self, state, phase):
        state.update(phase=phase,next_ms=None,cast=None,ground_task=None)
        state['dice']['next_poison_ms'] = None
        for node in state['nodes'].values():
            node['claimed'] = True

    def prepare_stage(self, draft, *, resetting=False, rng=None):
        if resetting or draft.travel['instance'] is None:
            return
        self.validate_store(draft)
        if self.pending is not None:
            return
        context = draft.travel['instance']
        state = context['jiangxiaoyu']
        if 'dice' not in state:
            state['dice'] = dict(state='waiting',rolls=[],commands=[],next_poison_ms=None,ready_ms=0)
        if 'clones' not in state:
            state['clones'] = dict(started=False,cursor=0)
        if state['phase'] in ('done','closed'):
            return
        for spec in state['nodes'].values():
            if context['hp'][str(spec['actor'])][0]<=0:
                spec['claimed'] = True
        if draft.powers[0][0]<=0:
            self.close_state(state,'closed')
            return
        hp,maximum = context['hp'][str(self.boss['actor'])]
        if hp<=0:
            self.close_state(state,'done')
            return
        at = self.at_ms()
        if state['cast'] is not None and state['cast']['kind']=='clone' and state['nodes'][state['cast']['key']]['claimed']:
            state.update(cast=None,next_ms=at+rules()['clones']['interval_ms'])
        if state['started_ms'] is None and hp<self.r.context['hp'][str(self.boss['actor'])][0]:
            state.update(started_ms=at,next_ms=at+rules()['feiyan']['first_ms'])
        if state['phase']=='fight' and hp*100<maximum*rules()['feiyan']['min_hp_percent']:
            state.update(next_ms=None,cast=None)
        if state['phase']=='fight' and hp*100<=maximum*rules()['threshold']['percent']:
            points = [dict(key='coffin:'+str(p['instance_id']),kind='iron' if p['template']==20258512 else 'wood',
                template=p['template'],x=p['x'],y=p['y'],layer=self.boss['physical'][3])
                for p in resources()['placements'][str(context['map_id'])]]
            state.update(phase='coffins',ground_task=dict(batch=0,kind='coffins',points=points,captured_ms=at))
        if state['dice']['state']=='waiting' and hp<=maximum*rules()['dice']['threshold_percent']//100:
            state.update(phase='dice',cast=None,next_ms=None,ground_task=None)
            state['dice'].update(state='rolling',next_poison_ms=at+rules()['dice']['poison_interval_ms'])
            for node in state['nodes'].values():
                node['claimed'] = True
        if (state['phase']=='final' and not state['clones']['started']
                and hp*100<=maximum*rules()['clones']['threshold_percent']):
            x,y,_,layer = self.boss['physical']
            offset = rules()['clones']['offset_cm']
            points = [dict(key='clone:'+str(i),kind='clone',template=self.boss['row']['template_id'],
                x=round(x+sign*offset),y=round(y),layer=layer) for i,sign in enumerate((-1,1))]
            state['clones']['started'] = True
            state.update(next_ms=None,ground_task=dict(batch=state['cycle'],kind='clones',points=points,captured_ms=at))

    def marker(self, kind, change=None, install=None, *, lock_delay_ms=None):
        draft = copy.deepcopy(self.r.store.state)
        if change is not None:
            change(draft)
        context = draft.travel['instance']
        state = context['jiangxiaoyu']
        if lock_delay_ms is not None:
            state['next_ms'] = self.at_ms()+lock_delay_ms
        receipt = f'jiangxiaoyu:{self.token}:{self.saved["round"]}:{self.saved["serial"]}:marker:{kind}'
        context['casts'] = (context['casts']+[receipt])[-256:]
        state['serial'] += 1
        self.prepare_stage(draft)
        def finish():
            self.r._commit(draft)
            self.sync_nodes()
            self.r.emit('jiangxiaoyu_marker_committed',marker_kind=kind,receipt=receipt,cycle=self.saved['cycle'])
            packets = [] if install is None else install()
            if lock_delay_ms is not None:
                self.lock_ready_at = self.r.clock()+lock_delay_ms/1000
            return packets
        return self.seal(draft,finish,kind=kind)

    def finish_cast(self, state, position, at):
        cast = state['cast']
        state['cast'] = None
        if cast['kind']=='feiyan':
            state['feiyan_done'] = True
            state['next_ms'] = at+rules()['feiyan']['interval_ms']
        elif cast['kind']=='clone':
            state['next_ms'] = at+rules()['clones']['interval_ms']
        elif cast['kind']=='strip':
            key = 'drop:'+str(state['cycle'])
            point = dict(key=key,kind='drop',template=rules()['second_drop']['template'],
                x=round(position[0]),y=round(position[1]),layer=position[3])
            state['ground_task'] = dict(batch=state['cycle'],kind='drop',points=[point],captured_ms=at)
        else:
            state['nodes'][cast['key']]['claimed'] = True
            state['next_ms'] = None

    def prepare_incoming_hit(self, hit, draft, plan, incoming, control):
        state = draft.travel['instance']['jiangxiaoyu']
        if hit.kind=='poison':
            state['dice']['next_poison_ms'] = round(hit.at*1000)+rules()['dice']['poison_interval_ms']
        else:
            self.finish_cast(state,hit.position,round(hit.at*1000))
        state['serial'] += 1
        self.prepare_stage(draft)
        return None

    def aim_feiyan(self):
        at = self.at_ms()
        origin,wire = list(self.boss['physical']),list(self.boss['wire'])
        def change(draft):
            state = draft.travel['instance']['jiangxiaoyu']
            state.update(next_ms=None,cast=dict(kind='feiyan',cycle=state['cycle'],key='',at_ms=at,
                due_ms=at+rules()['feiyan']['cast_ms'],origin=origin,wire=wire,direction=[0.,0.]))
        return self.marker('feiyan_aim',change,self.install_warning)

    def aim(self, point):
        at = self.at_ms()
        iron = self.safe_iron(point)
        origin,wire = self.boss['physical'],self.boss['wire']
        dx,dy = point[0]-origin[0],point[1]-origin[1]
        length = math.hypot(dx,dy)
        direction = [dx/length,dy/length] if length else [1.,0.]
        def change(draft):
            state = draft.travel['instance']['jiangxiaoyu']
            state['cycle'] += 1
            state['next_ms'] = None
            if not iron:
                state['cast'] = dict(kind='strip',cycle=state['cycle'],key='',at_ms=at,
                    due_ms=at+rules()['strip_row']['cast_ms'],origin=list(origin),wire=list(wire),direction=direction)
        if iron:
            return self.marker('iron_safe',change,lock_delay_ms=rules()['iron_skip_retry_ms'])
        return self.marker('aim',change,self.install_warning)

    def aim_clone(self):
        live = [s for s in self.saved['nodes'].values() if s['kind']=='clone' and not s['claimed']]
        spec = live[self.saved['clones']['cursor']%len(live)]
        from native_dungeon_units import position
        physical,wire = position(self.nodes[spec['actor']],self.r.clock())
        at = self.at_ms()
        def change(draft):
            state = draft.travel['instance']['jiangxiaoyu']
            state['nodes'][spec['key']].update(position=list(physical),wire=list(wire))
            state['clones']['cursor'] += 1
            state.update(next_ms=None,cast=dict(kind='clone',cycle=state['cycle'],key=spec['key'],at_ms=at,
                due_ms=at+rules()['clones']['cast_ms'],origin=list(physical),wire=list(wire),direction=[0.,0.]))
        return self.marker('clone_aim',change,self.install_warning)

    def start_nodes(self):
        task,at = self.saved['ground_task'],self.at_ms()
        def change(draft):
            context = draft.travel['instance']
            state = context['jiangxiaoyu']
            for point in task['points']:
                key = point['key']
                identity = f'{self.r.instance}:{self.token}:{self.saved["round"]}:{key}'
                actor = (2<<48)|int.from_bytes(hashlib.sha256(identity.encode()).digest()[:6],'big')
                maximum = int(resources()['npcs'][str(point['template'])]['attributes']['nMAX_HP'])
                if point['kind']=='clone':
                    maximum = maximum*rules()['clones']['hp_percent']//100
                state['nodes'][key] = dict(key=key,kind=point['kind'],template=point['template'],actor=actor,
                    claimed=False,born_ms=at,**copy.deepcopy(self.ground[key]))
                context['hp'][str(actor)] = [maximum,maximum]
            state['ground_task'] = None
            if task['kind']=='drop':
                point, = task['points']
                spec = state['nodes'][point['key']]
                state['cast'] = dict(kind='drop',cycle=state['cycle'],key=spec['key'],at_ms=at,
                    due_ms=at+rules()['second_drop']['cast_ms'],origin=list(spec['position']),
                    wire=list(spec['wire']),direction=[0.,0.])
        def install():
            self.cancel_ground()
            packets = self.refresh_nodes()
            if task['kind']=='drop':
                packets.extend(self.install_warning())
            elif task['kind']=='clones':
                packets.extend(self.r._notice('小魔星召出分身！可击败分身减轻压力，击败本体结束战斗。'))
            return packets
        delay = (rules()['cycle']['first_after_ground_commit_ms'] if task['kind']=='coffins'
                 else rules()['clones']['first_ms'] if task['kind']=='clones' else None)
        return self.marker('spawn_'+task['kind'],change,install,lock_delay_ms=delay)

    def install_warning(self):
        self.warning_installed_at = self.r.clock()
        cast = self.saved['cast']
        kind = cast['kind']
        skill = rules()[{'feiyan':'feiyan','strip':'strip_row','drop':'second_drop','clone':'clones'}[kind]]['skill_id']
        actor = self.saved['nodes'][cast['key']]['actor'] if kind in ('drop','clone') else self.boss['actor']
        direction = math.atan2(cast['direction'][1],cast['direction'][0])
        self.warning_visual = (skill,actor,direction,((self.r.flow+1)&65535,))
        visual = build_cast_visual_probe(skill,actor,(self.r.flow+1)&65535,
            routine=0x101 if kind=='strip' else 0x21,caster_direction=direction)
        self.warning_refresh_at = self.r.clock()+.8 if kind=='strip' else None
        if kind in ('feiyan','clone'):
            text = ('分身' if kind=='clone' else '')+'飞燕逐月：2.3秒后爆发，离开已锁定的8米圈。'
        elif kind=='strip':
            text = '悬棺问路：长条已锁定，向侧面闪避或躲到棺材后。'
        else:
            text = '悬棺问路：落棺将至，离开落点 6 米外。'
        return [visual,*self.r._notice(text)]

    def cancel_warning(self):
        if self.warning_visual is None:
            return []
        skill,actor,direction,flows = self.warning_visual
        self.warning_visual = None
        return [build_cast_visual_probe(skill,actor,flow,routine=0x200,caster_direction=direction) for flow in flows]

    def warning_due(self):
        cast = self.saved['cast']
        return max(cast['due_ms']/1000,self.warning_installed_at+(cast['due_ms']-cast['at_ms'])/1000)

    def issue(self, point):
        cast = self.saved['cast']
        kind = cast['kind']
        origin = tuple(cast['origin'])
        if point[3]!=origin[3]:
            at = self.at_ms()
            def miss(draft):
                self.finish_cast(draft.travel['instance']['jiangxiaoyu'],point,at)
            return self.marker('other_layer_'+kind,miss,
                lock_delay_ms=rules()['feiyan' if kind=='feiyan' else 'clones']['interval_ms']
                    if kind in ('feiyan','clone') else None)
        rule = rules()[{'strip':'strip_row','drop':'second_drop','feiyan':'feiyan','clone':'clones'}[kind]]
        dx,dy = point[0]-origin[0],point[1]-origin[1]
        connected = abs(point[2]-origin[2])<=rule['height_cm']
        blocked = 0
        if kind=='strip':
            ux,uy = cast['direction']
            connected = connected and 0<=dx*ux+dy*uy<=rule['range_cm'] and abs(dx*uy-dy*ux)<=rule['width_cm']/2
            blocked = self.cover(origin,point) if connected else 0
            connected = connected and not blocked
            source = self.boss
        elif kind=='feiyan':
            connected = connected and math.hypot(dx,dy)<=rule['range_cm']
            source = self.boss
        else:
            connected = connected and math.hypot(dx,dy)<=rule['range_cm']
            source = self.nodes[self.saved['nodes'][cast['key']]['actor']]
        skill = rule['skill_id']
        damage = self.r.store.state.powers[0][1]*rule['damage_percent']//100 if kind=='feiyan' and connected else 0
        hit = JiangHit(self,self.saved['serial'],(source['actor'],),tuple(point),damage,
            skill_id=skill,source_actor=source['actor'],ordinary_skill=skill if connected and kind!='feiyan' else 0,
            at=self.r.clock(),token=self.token,round=self.saved['round'],kind=kind,key=cast['key'],
            connected=bool(connected),schedule_ms=cast['due_ms'],origin=origin,origin_wire=tuple(cast['wire']),
            direction=tuple(cast['direction']),blocked_by=blocked,aim_ms=cast['at_ms'])
        from native_juezhi_event_read import capture
        capture(self,hit)
        self.issued = hit
        return self.r._attack(hit.position,environment=hit)

    def operations(self, *, native=False):
        dice = self.saved.get('dice')
        if dice is None or dice['state'] in ('waiting','cured','lost'):
            return []
        sample = self.r.entry_sample(self.r.scene,self.r.mall.actor,self.r.context['map_id'])
        point = None if sample is None else [*sample['physical_position'],sample['position'][3]]
        origin = self.boss['physical']
        near = (point is not None and point[3]==origin[3] and abs(point[2]-origin[2])<=300
            and math.dist(point[:2],origin[:2])<=rules()['dice']['range_cm'])
        if native:
            near = self.native_dice.near('jiang_dice:184',self.native_dice.data['range_cm'])
        enabled = (self.active() and self.pending is None and self.issued is None and self.command is None
            and self.r.clock()>=self.dice_ready_at and self.at_ms()>=dice['ready_ms'])
        return [dict(id='jiangxiaoyu_roll',label='掷三颗骰子（剩余'+str(5-len(dice['rolls']))+'次）',
                     enabled=bool(enabled and near and dice['state']=='rolling')),
                dict(id='jiangxiaoyu_antidote',label='服用酸菜鱼解药',
                     enabled=bool(enabled and dice['state']=='antidote'))]

    def enqueue(self, command):
        if (not self.active() or self.command is not None or self.pending is not None or self.issued is not None
                or command['mechanic_token']!=self.token or command['mechanic_round']!=self.saved['round']):
            raise ValueError('江小鱼场次已变化或正在提交')
        self.command = copy.deepcopy(command)

    def command_poll(self):
        command,dice = self.command,self.saved['dice']
        if command['command_id'] in dice['commands']:
            self.finish_command(command,'executed','本次掷骰或服药已保存。')
            return []
        self.command = None
        allowed = (any(row['id']==command['operation'] and row['enabled'] for row in self.operations(native='native' in command))
            and self.native_dice.command_valid(command))
        self.command = command
        if not allowed:
            self.finish_command(command,'rejected','当前距离、次数、解药或冷却不满足。')
            return self.native_dice.complete(command, rejected=True)
        action = command['operation']
        faces = [self.r.rng.randint(1,6) for _ in range(3)] if action=='jiangxiaoyu_roll' else None
        at = self.at_ms()
        def change(draft):
            state = draft.travel['instance']['jiangxiaoyu']
            d = state['dice']
            if faces is not None:
                d['rolls'].append(faces)
                if sum(faces)>rules()['dice']['target']:
                    d['state'] = 'antidote'
                elif len(d['rolls'])==5:
                    d['state'] = 'lost'
                    state['phase'] = 'final'
            else:
                d.update(state='cured',next_poison_ms=None)
                state['phase'] = 'final'
            d['commands'].append(command['command_id'])
            d['ready_ms'] = at+rules()['dice']['gcd_ms']
        def install():
            self.dice_ready_at = self.r.clock()+rules()['dice']['gcd_ms']/1000
            message = ('三骰 '+str(faces)+'，共'+str(sum(faces))+'点。'+
                ('赢得解药，靠近场边酸菜鱼3米内自动服用。' if self.saved['dice']['state']=='antidote' else
                 '五次已用完，中毒持续，可以继续攻击首领。' if self.saved['dice']['state']=='lost' else '未超过10点，可继续投掷。')) if faces is not None else '已服用解药，中毒解除，可以继续攻击首领。'
            if self.saved['phase']=='final':
                message += '留好余音和爆发，39%分身出现时优先攻击本体。'
            self.finish_command(command,'executed',message)
            self.r.emit('jiangxiaoyu_dice_committed',command_id=command['command_id'],operation=action,
                faces=faces,state=self.saved['dice']['state'])
            return self.r._notice(message)+self.native_dice.complete(command)
        return self.marker(action,change,install)

    def issue_poison(self, point):
        dice = self.saved['dice']
        damage = self.r.store.state.powers[0][1]*rules()['dice']['poison_percent']//100
        hit = JiangHit(self,self.saved['serial'],(self.boss['actor'],),tuple(point),damage,
            skill_id=66613,source_actor=self.boss['actor'],at=self.r.clock(),token=self.token,
            round=self.saved['round'],kind='poison',key=str(dice['next_poison_ms']),
            schedule_ms=dice['next_poison_ms'],origin=tuple(self.boss['physical']),
            origin_wire=tuple(self.boss['wire']))
        from native_juezhi_event_read import capture
        capture(self,hit)
        self.issued = hit
        return self.r._attack(hit.position,environment=hit)

    def poll(self):
        if self.pending is not None:
            return self.retry()
        if not self.active():
            return []
        if 'dice' not in self.saved or 'clones' not in self.saved:
            return self.marker('upgrade_mechanics')
        sample = self.r._sample()
        if sample is None:
            return []
        point = sample[0]
        leash = int(self.boss['row']['original_definition']['attributes']['nChaseRange'])
        if self.boss['aggro'] and math.dist(point[:3],self.boss['spawn_physical'][:3])>leash:
            return self.r._reset_leash(point)
        packets = self.refresh_nodes()+self.native_dice.sync()
        if self.issued is not None:
            return packets+self.r._attack(self.issued.position,environment=self.issued)
        poison = self.saved['dice']['next_poison_ms']
        if poison is not None and self.at_ms()>=poison and self.r.clock()>=self.poison_ready_at:
            return packets+self.issue_poison(point)
        self.native_dice.pickup()
        if self.command is not None:
            return packets+self.command_poll()
        if self.saved['phase']=='dice':
            return packets
        if self.saved['ground_task'] is not None:
            self.poll_ground()
            return packets+self.start_nodes() if self.ground else packets
        at = self.at_ms()
        cast = self.saved['cast']
        if cast is not None:
            if self.r.clock()>=self.warning_due():
                return packets+self.issue(point)
            if cast['kind']=='strip' and self.warning_refresh_at is not None and self.r.clock()>=self.warning_refresh_at:
                skill,actor,direction,flows = self.warning_visual
                self.warning_refresh_at = None
                flow = (self.r.flow+1)&65535
                if flow not in flows:
                    self.warning_visual = (skill,actor,direction,(*flows,flow))
                packets.append(build_cast_visual_probe(skill,actor,flow,
                    routine=0x101,caster_direction=direction))
            return packets
        due = self.saved['next_ms']
        if self.saved['phase']=='final':
            live = any(s['kind']=='clone' and not s['claimed'] for s in self.saved['nodes'].values())
            if live and due is not None and at>=due and self.r.clock()>=self.lock_ready_at:
                return packets+self.aim_clone()
            return packets
        if self.saved['phase']=='fight':
            hp,maximum = self.boss['hp']
            if self.saved['started_ms'] is None or hp*100<maximum*rules()['feiyan']['min_hp_percent']:
                return packets
            if due is None:
                return packets+self.marker('feiyan_resume',lock_delay_ms=rules()['feiyan']['first_ms'])
            if at>=due and self.r.clock()>=self.lock_ready_at and point[3]==self.boss['physical'][3]:
                return packets+self.aim_feiyan()
            return packets
        if due is None and self.saved['phase']=='coffins':
            return packets+self.marker('cycle_wait',lock_delay_ms=rules()['cycle']['next_after_previous_drop_finish_ms'])
        if (due is not None and at>=due and self.r.clock()>=self.lock_ready_at
                and point[3]==self.boss['physical'][3]):
            return packets+self.aim(point)
        return packets

    def field_view(self):
        if self.closed or self.saved['phase'] not in ('fight','coffins','dice','final'):
            return None
        sample = self.r.entry_sample(self.r.scene,self.r.mall.actor,self.r.context['map_id'])
        if sample is None:
            return None
        warning = None
        cast = self.saved['cast']
        installing = self.pending and self.pending['kind'] in ('aim','spawn_drop','feiyan_aim')
        if cast and not installing and self.issued is None and self.warning_installed_at is not None:
            remaining = round((self.warning_due()-self.r.clock())*1000)
            if remaining>0:
                warning = dict(kind=cast['kind'],origin=list(cast['origin']),remaining_ms=remaining)
                if cast['kind']=='strip':
                    strip = rules()['strip_row']
                    warning.update(direction=list(cast['direction']),width=strip['width_cm'],length=strip['range_cm'])
                else:
                    warning['radius'] = rules()[{'feiyan':'feiyan','clone':'clones','drop':'second_drop'}[cast['kind']]]['range_cm']
        return dict(kind='coffins',phase=self.saved['phase'],dice=copy.deepcopy(self.saved.get('dice')),boss=list(self.boss['physical']),
            player=[*sample['physical_position'],sample['position'][3]],warning=warning,
            coffins=[dict(kind=c['kind'],position=list(c['position'])) for c in self.live_coffins()],
            clones_started='clones' in self.saved and self.saved['clones']['started'],
            clones=[dict(actor=c['actor'],position=list(c['position'])) for c in self.saved['nodes'].values()
                    if c['kind']=='clone' and not c['claimed']],
            cover_radius=rules()['cover']['radius_cm'],iron_radius=rules()['iron_safe']['radius_cm'])

    def snapshot(self):
        return dict(kind='erengu_jiangxiaoyu_coffin',**copy.deepcopy(self.saved),title='小魔星',
            geometry=self.field_view(),
            pending=self.pending is not None,operations=self.operations(),shared_verified=False,hook_original_verified=False,
            text='90%先躲飞燕逐月，2.3秒内离开8米圈。89%起悬棺，首轮长条和落棺结束或用玄铁棺避开新锁定后，49%进入掷骰。中毒每3秒损失3%最大气血，靠近场中的骰子20米内按F投掷三骰，最多五次，总点数大于10赢得酸菜鱼解药，靠近场边酸菜鱼3米内自动服用解除中毒。单人本地规则：掷骰期间暂停棺技并保护首领血量；服药或五次耗尽后恢复攻击，未解毒则持续掉血。留好余音，39%召出两具可攻击分身，优先攻击本体。分身各有本体最大气血的10%，依次释放8米圆形技能，击败本体统一清理；分身数量、血量和调度为本地规则。点数、0.5秒操作间隔、范围、毒伤及阶段保护为本地映射，原投掷技能已接入；酸菜鱼3米自动服用为单人本地规则。', 
            unfinished=resources()['unfinished'])

    def prepare_control(self, hit, plan, incoming):
        return None

    def expired(self):
        return False

    def bound(self):
        return False

    def reject_cast(self, skill):
        return '江小鱼原提案待保存' if self.pending is not None else None

    def accepted(self, key, cast):
        return []


    def __init__(self, runtime):
        self.r, self.boss = runtime, runtime.boss
        if self.boss['row']['template_id'] != resources()['bosses'][str(runtime.context['map_id'])]:
            raise ValueError('江小鱼原模板不符')
        self.pending = self.issued = self.command = None
        self.read = self.read_signature = None
        self.nodes, self.ground, self.seen = {}, {}, {}
        self.ground_query = self.ground_batch = None
        self.ground_deadline = None
        self.history = []
        self.warning_installed_at = None
        self.warning_visual = None
        self.warning_refresh_at = None
        self.lock_ready_at = 0.
        self.poison_ready_at = self.dice_ready_at = 0.
        self.closed = False
        from native_dungeon_jiangxiaoyu_input import NativeDice
        self.native_dice = NativeDice(self)


    @property
    def saved(self):
        return self.r.context['jiangxiaoyu']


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
            raise DamageRejected('jiangxiaoyu_pending')


    def store_committed(self):
        # 原finish_phase/installed仍需读取本批节点及HP，下一poll才同步显隐。
        return None


    def seal(self, draft, finish, *, kind, hit=None, plan=None, incoming=None):
        if self.pending is not None:
            raise ValueError('江小鱼已有待提交提案')
        self.pending = dict(before=self.r.store.state, draft=draft, content=copy.deepcopy(vars(draft)),
            finish=finish, kind=kind, hit=hit, plan=copy.deepcopy(plan), incoming=incoming, serial=self.saved['serial'],
            token=self.token, round=self.saved['round'], rng=self.r.rng.getstate(), flow=self.r.flow)
        return self.retry()


    def retry(self):
        p = self.pending
        if (self.r.store.state is not p['before'] or self.saved['serial'] != p['serial']
                or self.token != p['token'] or self.saved['round'] != p['round'] or vars(p['draft']) != p['content']):
            raise ValueError('江小鱼原before/draft/完整内容已变化')
        if p['hit'] is not None:
            p['hit'].validate()
        rng, flow = self.r.rng.getstate(), self.r.flow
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
            raise ValueError('江小鱼安装尾段未提交原draft')
        before_cast = p['before'].travel['instance']['jiangxiaoyu']['cast']
        if not self.closed and before_cast is not None and self.saved['cast'] is None:
            if p['hit'] is not None and p['hit'].kind in ('feiyan','strip','drop','clone'):
                self.warning_visual = None
            else:
                packets += self.cancel_warning()
        if p['hit'] is not None:
            hit, plan = p['hit'], p['plan']
            row = dict(receipt=hit.receipt, kind=hit.kind, key=hit.key, at=hit.at,
                schedule_ms=hit.schedule_ms, aim_ms=hit.aim_ms, blocked_by=hit.blocked_by, direction=list(hit.direction), committed_at=self.r.clock(), connected=hit.connected,
                origin=list(hit.origin),origin_wire=list(hit.origin_wire),position=list(hit.position),
                source_actor=hit.source_actor,skill_id=hit.skill_id,
                damage=plan['damage'], incoming_damage=plan['incoming_damage'],
                hp_before=plan['expected_hp'], hp_after=plan['new_hp'])
            self.history.append(row)
            self.r.emit('jiangxiaoyu_hit_committed',hit_kind=row['kind'],**{k:v for k,v in row.items() if k!='kind'})
        if not self.closed and self.saved['phase']=='fight' and self.saved['next_ms'] is not None:
            if p['hit'] is not None and p['hit'].kind=='feiyan':
                self.lock_ready_at = self.r.clock()+rules()['feiyan']['interval_ms']/1000
            elif p['before'].travel['instance']['jiangxiaoyu']['started_ms'] is None and self.saved['started_ms'] is not None:
                self.lock_ready_at = self.r.clock()+rules()['feiyan']['first_ms']/1000
        if not self.closed:
            prior = p['before'].travel['instance']
            if self.saved['phase']=='fight' and not self.saved.get('feiyan_done'):
                hp,maximum = self.r.context['hp'][str(self.boss['actor'])]
                threshold = maximum*rules()['feiyan']['min_hp_percent']//100
                if hp==threshold and prior['hp'][str(self.boss['actor'])][0]>threshold:
                    packets += self.r._notice('飞燕逐月即将起手！先远离本体，首轮结束后可继续压血。')
            if self.saved['phase']=='coffins' and prior['jiangxiaoyu']['phase']=='fight':
                packets += self.r._notice('悬棺问路！躲到木棺后挡长条，再避开落棺。首轮结束后可压到49%掷骰。')
            before_dice = prior['jiangxiaoyu'].get('dice')
            dice = self.saved['dice']
            if dice['next_poison_ms'] is not None and (before_dice is None or
                    before_dice['next_poison_ms'] is None or p['hit'] is not None and p['hit'].kind=='poison'):
                self.poison_ready_at = self.r.clock()+rules()['dice']['poison_interval_ms']/1000
            if self.saved['phase'] in ('dice','final','done','closed'):
                if self.saved['ground_task'] is None:self.cancel_ground()
                if self.saved['cast'] is None:self.warning_installed_at = None
            if p['hit'] is not None and p['hit'].kind=='clone':
                self.lock_ready_at = self.r.clock()+rules()['clones']['interval_ms']/1000
            if self.saved['phase']=='dice' and p['before'].travel['instance']['jiangxiaoyu']['phase']!='dice':
                packets += self.r._notice('中毒了！小魔星10点，三颗骰子共有五次机会。靠近场中的骰子，按F投掷取解药。')
        if self.pending is p:
            self.pending = None
        self.issued = None
        if not self.closed:
            self.sync_nodes()
        return packets if self.closed else packets+self.refresh_nodes()+self.native_dice.sync()


    def stage_phase(self, entry, packet, phase, draft, finish):
        if self.r.c.active[0].entry_skills is not entry or entry.authorize(packet) is not phase:
            raise ValueError('江小鱼原玩家阶段已变化')
        def install():
            from native_tianxiang_current_source import cancelled
            # 已授权并封存的伤害只重试原提交；写盘延迟不重新计算技能有效期。
            if (self.r.c.active[0].entry_skills is not entry or entry.issued.get(packet) is not phase
                    or not phase['valid'] or entry.generation != phase['generation']
                    or cancelled(entry, phase)):
                raise ValueError('江小鱼原玩家阶段已变化')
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
            raise ValueError('江小鱼地形场景不符')
        values = {row['key']: row for row in answer['points']}
        ground = {}
        for point in points:
            row = values[point['key']]
            if not row['ok']:
                return
            if ((row['x'], row['y']) != (point['x'], point['y'])
                    or not math.isfinite(row['physical_z']) or not 0 <= round(row['wire_z']) < 2**24):
                raise ValueError('江小鱼地形坐标不符')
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
                        raise ValueError('江小鱼退休registry身份不符')
                    if node['visible']:
                        packets.append(build_npc_leave(actor))
                        node['visible'] = False
                continue
            if actor not in self.nodes:
                self.nodes[actor] = self.r.dungeon_units[actor] = self.node(spec)
            node = self.nodes[actor]
            visible = not spec['claimed'] and node['hp'][0] > 0
            if visible and not node['visible']:
                row = node['row']
                attrs = row['original_definition']['attributes']
                packets.extend([build_npc_spawn(NpcSpawn(actor, row['template_id'], *node['wire'][:3],
                    layer=node['wire'][3], name=row['name'], level=row['level'], hp=node['hp'],
                    camp=int(attrs['dwGang']), nature=int(attrs['dwAttitude']))),
                    build_unit_powers(actor, hp=node['hp'], dingli=node['dingli'])])
            elif not visible and node['visible']:
                packets.append(build_npc_leave(actor))
            node['visible'] = visible
            node['enemy'] = visible and spec['kind'] in ('wood','iron','clone')
        return packets


    def cleanup(self, *, send_leave=True):
        self.cancel_ground()
        if self.command is not None:
            self.finish_command(self.command, 'rejected', '江小鱼场次已结束。')
        packets = self.cancel_warning()+self.native_dice.clear()
        for actor, node in self.nodes.items():
            if self.r.dungeon_units.pop(actor) is not node:
                raise ValueError('江小鱼清理registry身份不符')
            if node['visible']:
                packets.append(build_npc_leave(actor))
                node['visible'] = False
        self.nodes.clear()
        self.pending = self.issued = None
        self.read = self.read_signature = None
        self.warning_installed_at = None
        self.closed = True
        self.r.c.active[0].entry_skills.cancel('jiangxiaoyu_cleanup')
        return packets if send_leave else []


    def finish_command(self, command, status, message):
        portal = self.r.c.portal
        if portal is not None and 'native' not in command:
            portal.seen[command['command_id']] = status
            portal.last_result = dict(command_id=command['command_id'], status=status, message=message)
        self.command = None


    def node(self, spec):
        attrs = resources()['npcs'][str(spec['template'])]['attributes']
        hp = tuple(self.r.context['hp'][str(spec['actor'])])
        dp = int(attrs['nMAX_DINGLI'])
        row = dict(boss_id=4, template_id=spec['template'], name=attrs['szName'], level=int(attrs['nLevel']),
            max_hp=hp[1], skills=[], position=dict(zip(('x','y','z','layer'),spec['wire'])),
            original_definition=dict(attributes=copy.deepcopy(attrs)))
        if spec['kind']=='clone':row['name']='小魔星分身'
        return dict(actor=spec['actor'], key=spec['key'], row=row, hp=hp, dingli=(dp,dp),
            physical=tuple(spec['position']), wire=tuple(spec['wire']), spawn_physical=tuple(spec['position']),
            spawn_wire=tuple(spec['wire']), visible=False, enemy=spec['kind'] in ('wood','iron','clone'), service=False, target_is_boss=False,
            aggro=False, phase=0, step=None, next_attack=0, last_move=self.r.clock(), skill_ready={}, skill_index=0,
            owned_facing_radians=0., owned_facing_verified=True, owned_facing_origin='LOCAL placement direction')
