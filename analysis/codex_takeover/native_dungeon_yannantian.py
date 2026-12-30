"""燕孤白传功、双圈、连穴与天外来剑，第三奖励推进原第四首领。"""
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
from native_dungeon_yannantian_trial import Trial, DAMAGE, templates, validate as validate_trial
from native_dungeon_packets import build_unit_powers
from native_buff_protocol import build_buff_add, build_buff_remove
from npc_protocol import NpcSpawn, build_npc_spawn, build_npc_leave

def damage_nodes():
    result = {}
    for skill in (20259001,20259153):
        row = resources()['skills'][str(skill)]
        f = row['fields']
        result[str(skill)] = dict(id=skill, fields={key:f[key] for key in (
            'm_eLifeDamageType','m_nLifeDamageValue','m_fLifeDamageFactor','m_fLifeDamageParam','m_fGongLiDamageFactor')},
            selection=dict(distanceMin=f['m_nNeedsDistanceMin'], distanceMax=f['m_nNeedsDistanceMax'],
                range=f['m_fSelectRange'], method=f['m_eSelectMethod'], modelType=f['m_eSelectModelType']),
            declared_subskills=[], cooldown=dict(length_ms=f['m_fCDLength']), cost_mp=f['m_nCostMP'],
            behavior_id=f['m_nBehaviorID'], has_logic=False, functions={},
            fixed_categories=[f['m_nCategory'+str(i)] for i in range(1,5)],
            original_row_sha256=row['sha256'], source='燕南天原正伤行；单人剑选行与普攻循环LOCAL')
    return result

@dataclass(frozen=True)
class YanHit(HazardHit):
    at: float = 0.
    token: str = ''
    round: int = 0
    kind: str = ''
    key: str = ''
    connected: bool = True
    schedule_ms: int = 0
    origin: tuple = ()
    origin_wire: tuple = ()
    trial_after: dict = None

    @property
    def receipt(self):
        return f'yannantian:{self.token}:{self.round}:{self.serial}:{self.kind}:{self.key}'

    def validate(self):
        m = self.controller
        if (not m.active() or m.token!=self.token or m.saved['round']!=self.round
                or m.saved['serial']!=self.serial or m.boss['hp'][0]<=0):
            raise ValueError('燕南天来袭场次已变化')
        if self.kind=='sword':
            spec = m.saved['nodes'][self.key]
            source = m.nodes.get(spec['actor'])
            if (spec['claimed'] or source is None or self.source is not source
                    or spec['actor']!=self.source_actor or tuple(spec['position'])!=self.origin
                    or tuple(spec['wire'])!=self.origin_wire or not source['visible'] or source['enemy']):
                raise ValueError('燕南天剑来袭来源或锁点已变化')
        elif self.source is not m.boss:
            raise ValueError('燕南天普攻来源已变化')

    def quote(self, defender, *, incoming, incoming_modifiers=None):
        self.validate()
        r = self.controller.r
        if self.ordinary_skill:
            caster,data = r._npc(self.source),r._npc_data()
            if self.kind=='sword':
                caster = replace(caster,position=self.origin,enemy=True)
                data = copy.deepcopy(data)
                selection = data['nodes'][str(self.skill_id)]['selection']
                selection['distanceMax'] = max(selection['distanceMax'],math.dist(self.origin[:3],self.position[:3]))
            plan = quote_npc_attack(self.skill_id,caster,defender,policy=POLICY,rng=r.rng,
                catalog_data=data,aggregate_combo=False,incoming=incoming,
                incoming_modifiers=incoming_modifiers,now=self.at)
        else:
            plan = HazardHit.quote(self,defender,incoming=incoming,incoming_modifiers=incoming_modifiers)
            plan['hits'][0]['hit'] = self.connected
        plan.update(document_receipt=self.receipt,yannantian_kind=self.kind,connected=self.connected)
        plan['notes'] = [self.environment_note if self.trial_after else '剑及普攻使用原面板，单人选行、出生和周期为离线值。']
        return plan

    def committed(self):
        if self.receipt not in self.controller.r.context['casts']:
            raise ValueError('燕南天来袭缺少同Store回执')


MAPS = (202541, 202542)
FIELDS = {'token','round','serial','phase','started_ms','attack_next_ms','sword_next_ms',
          'batch','nodes','ground_task','link_mode'}


def reset_draft(draft):
    context = draft.travel['instance']
    previous = context.get('yannantian')
    if previous is not None:
        actors = {node['actor'] for node in previous['nodes'].values()}
        if 'power' in previous:
            actors.update(node['actor'] for node in previous['power']['anchors'].values())
        for actor in actors:
            context['hp'].pop(str(actor),None)
        context['dead'] = [actor for actor in context['dead'] if actor not in actors]
    context['yannantian'] = dict(token=uuid.uuid4().hex,
        round=1 if previous is None else previous['round']+1,serial=0,phase='fight',
        started_ms=None,attack_next_ms=None,sword_next_ms=None,batch=0,nodes={},
        ground_task=None,link_mode=rules()['link_mode'])
    from native_dungeon_yannantian_input import initial_state
    context['yannantian']['power']=initial_state()


def validate_saved(s, context):
    if type(s) is not dict or set(s) not in (FIELDS,FIELDS|{'power'},FIELDS|{'power','trial'}) or context['map_id'] not in MAPS:
        raise ValueError('燕南天存档字段或地图不符')
    if (type(s['token']) is not str or len(s['token'])!=32 or s['round']<1
            or s['phase'] not in ('fight','swords','done','closed') or s['link_mode']!=rules()['link_mode']):
        raise ValueError('燕南天场次或单人范围不符')
    for key in ('round','serial','batch'):
        if type(s[key]) is not int or s[key]<0:
            raise ValueError('燕南天计数非法 '+key)
    for key in ('started_ms','attack_next_ms','sword_next_ms'):
        if s[key] is not None and (type(s[key]) is not int or s[key]<0):
            raise ValueError('燕南天持久时刻非法 '+key)
    if type(s['nodes']) is not dict:
        raise ValueError('燕南天节点表不符')
    actors = set()
    for key,node in s['nodes'].items():
        if (set(node)!={'key','kind','template','actor','position','wire','claimed','born_ms','next_ms'}
                or node['key']!=key or (node['kind'],node['template']) not in (
                    ('sword',rules()['sword_template']),('phantom',20258320))
                or type(node['actor']) is not int or node['actor']<=0 or node['actor'] in actors
                or str(node['actor']) not in context['hp'] or type(node['claimed']) is not bool
                or type(node['born_ms']) is not int or type(node['next_ms']) is not int
                or node['next_ms']<node['born_ms']):
            raise ValueError('燕南天剑节点来源或时刻不符')
        actors.add(node['actor'])
        for field in ('position','wire'):
            point = node[field]
            if (type(point) is not list or len(point)!=4
                    or any(type(v) not in (int,float) or not math.isfinite(v) for v in point)):
                raise ValueError('燕南天地形坐标不符')
    if 'power' in s:
        from native_dungeon_yannantian_input import validate_power
        validate_power(s['power'],context)
    if 'trial' in s:
        validate_trial(s['trial'])
        if (s['power']['phase']=='learned')!=(s['trial']['passed']==3):
            raise ValueError('燕孤白传功阶段不符')
    task = s['ground_task']
    if task is not None:
        if (set(task)!={'batch','points','captured_ms'} or task['batch']!=s['batch']
                or type(task['captured_ms']) is not int or len(task['points']) not in ((1,3) if task['batch']==1 else (1,))):
            raise ValueError('燕南天地形任务不符')
        for i,point in enumerate(task['points']):
            key = 'sword:'+str(task['batch'])+(':'+str(i) if i else '')
            if (set(point)!={'key','x','y','layer'} or point['key']!=key
                    or any(type(point[k]) is not int for k in ('x','y','layer'))):
                raise ValueError('燕南天锁点字段不符')


@lru_cache(maxsize=1)
def resources():
    return json.loads((Path(__file__).parent/'static/dungeons/erengu_yannantian_swords.json').read_bytes())


@lru_cache(maxsize=1)
def rules():
    return {key:row['value'] for key,row in resources()['rules'].items()}


def current(runtime):
    value = getattr(runtime,'document_mechanics',None)
    return value if type(value) is YanNanTian else None


class YanNanTian:
    def project(self, npc):
        if 'yannantian_projected' in npc.adapter_notes:return npc
        t = self.trial.saved
        rage = t['rage'] if t else 0
        scale = npc.outgoing_hp_multiplier*(1+.5*rage)
        notes = (*npc.adapter_notes,'yannantian_projected')
        if npc.actor_id==self.boss['actor']:
            return replace(npc,hp_floor=self.trial.floor(npc.hp,npc.max_hp),enemy=self.saved['phase'] in ('fight','swords'),
                hp_damage_multiplier=npc.hp_damage_multiplier*(1-.3*rage),outgoing_hp_multiplier=scale,adapter_notes=notes)
        node = self.nodes.get(npc.actor_id)
        if node is None:return npc
        phantom = node['key'].startswith('phantom:')
        return replace(npc,hp_floor=0,enemy=phantom and node['visible'] and npc.hp>0,visible=node['visible'],
                       outgoing_hp_multiplier=scale,adapter_notes=notes)

    def close_state(self, state, phase):
        state.update(phase=phase,attack_next_ms=None,sword_next_ms=None,ground_task=None)
        for node in state['nodes'].values():
            node['claimed'] = True

    def prepare_stage(self, draft, *, resetting=False, rng=None):
        if resetting or draft.travel['instance'] is None:
            return
        self.validate_store(draft)
        if self.pending is not None:
            return
        context = draft.travel['instance']
        s = context['yannantian']
        if s['phase'] in ('done','closed'):
            return
        if draft.powers[0][0]<=0:
            self.close_state(s,'closed')
            return
        hp,maximum = context['hp'][str(self.boss['actor'])]
        if hp<=0:
            self.close_state(s,'done')
            return
        if 'power' not in s:
            from native_dungeon_yannantian_input import initial_state
            s['power'] = initial_state()
        for spec in s['nodes'].values():
            if spec['kind']=='phantom' and context['hp'][str(spec['actor'])][0]<=0:
                spec['claimed'] = True
        if s['power']['phase']=='waiting' and hp*100<=maximum*89:
            s['power']['phase']='open'
        at = self.at_ms()
        if s['started_ms'] is None and hp<self.r.context['hp'][str(self.boss['actor'])][0]:
            s.update(started_ms=at,attack_next_ms=at+rules()['basic_period_ms'])
        if s['phase']=='fight' and hp*100<=maximum*rules()['threshold_percent']:
            s.update(phase='swords',sword_next_ms=at)

    def marker(self, kind, change, install=None):
        draft = copy.deepcopy(self.r.store.state)
        change(draft)
        context = draft.travel['instance']
        state = context['yannantian']
        receipt = f'yannantian:{self.token}:{self.saved["round"]}:{self.saved["serial"]}:marker:{kind}'
        context['casts'] = (context['casts']+[receipt])[-256:]
        state['serial'] += 1
        self.prepare_stage(draft)
        def finish():
            self.r._commit(draft)
            self.sync_nodes()
            self.r.emit('yannantian_marker_committed',marker_kind=kind,receipt=receipt,batch=self.saved['batch'])
            return [] if install is None else install()
        return self.seal(draft,finish,kind=kind)

    def prepare_incoming_hit(self, hit, draft, plan, incoming, control):
        state = draft.travel['instance']['yannantian']
        at = round(hit.at*1000)
        if hit.trial_after is not None:
            state['trial'] = hit.trial_after
        elif hit.kind=='sword':
            state['nodes'][hit.key]['next_ms'] = at+rules()['tick_ms']
        else:
            state['attack_next_ms'] = at+rules()['basic_period_ms']
        state['serial'] += 1
        self.prepare_stage(draft)
        return None

    @staticmethod
    def in_sword_range(point, origin):
        return (point[3]==origin[3] and abs(point[2]-origin[2])<=rules()['height_cm']
                and math.hypot(point[0]-origin[0],point[1]-origin[1])<=rules()['range_cm'])

    def trial_hit(self,kind,after,point,percent):
        s = self.saved
        damage = max(1,self.r.store.state.powers[0][1]*percent*(2+after['rage'])//200)
        self.issued = hit = YanHit(self,s['serial'],(self.boss['actor'],),tuple(point),damage,
            skill_id=DAMAGE[kind],source_actor=self.boss['actor'],at=self.r.clock(),token=self.token,round=s['round'],
            kind=kind,origin=tuple(self.boss['physical']),origin_wire=tuple(self.boss['wire']),
            trial_after=after,environment_note='燕孤白单人场地伤害按气血上限结算，幻形与内伤借用普攻表现。')
        from native_juezhi_event_read import capture
        capture(self,hit)
        return self.r._attack(hit.position,environment=hit)

    def issue(self, point, key=''):
        if key:
            spec = self.saved['nodes'][key]
            source = self.nodes[spec['actor']]
            origin,wire = tuple(spec['position']),tuple(spec['wire'])
            if point[3]!=origin[3]:
                next_ms = self.at_ms()+rules()['tick_ms']
                def skip_layer(draft):
                    draft.travel['instance']['yannantian']['nodes'][key]['next_ms'] = next_ms
                return self.marker('other_layer:'+key,skip_layer)
            skill = rules()['sword_skill']
            connected = self.in_sword_range(point,origin) and not self.trial.opened(point)
            schedule = spec['next_ms']
        else:
            source = self.boss
            origin,wire = tuple(source['physical']),tuple(source['wire'])
            skill,connected,schedule = rules()['basic_skill'],True,self.saved['attack_next_ms']
        hit = YanHit(self,self.saved['serial'],(source['actor'],),tuple(point),0,
            skill_id=skill,source_actor=source['actor'],ordinary_skill=skill if connected else 0,
            at=self.r.clock(),token=self.token,round=self.saved['round'],kind='sword' if key else 'basic',
            key=key,connected=connected,schedule_ms=schedule,origin=origin,origin_wire=wire)
        from native_juezhi_event_read import capture
        capture(self,hit)
        self.issued = hit
        return self.r._attack(hit.position,environment=hit)

    def aim(self, point):
        at,batch = self.at_ms(),self.saved['batch']+1
        key = 'sword:'+str(batch)
        locked = [dict(key=key,x=round(point[0]),y=round(point[1]),layer=point[3])]
        if batch==1:
            x,y = self.boss['spawn_physical'][:2]
            angle = math.atan2(point[1]-y,point[0]-x)
            for i,side in enumerate((-1,1),1):
                locked.append(dict(key=f'{key}:{i}',x=round(x-side*800*math.sin(angle)),
                                   y=round(y+side*800*math.cos(angle)),layer=point[3]))
        def change(draft):
            state = draft.travel['instance']['yannantian']
            state.update(batch=batch,ground_task=dict(batch=batch,points=locked,captured_ms=at),
                sword_next_ms=at+rules()['spawn_period_ms'])
        return self.marker('aim',change)

    def start_nodes(self):
        task = self.saved['ground_task']
        at = self.at_ms()
        def change(draft):
            context = draft.travel['instance']
            state = context['yannantian']
            for point in task['points']:
                key = point['key']
                identity = f'{self.r.instance}:{self.token}:{self.saved["round"]}:{key}'
                actor = (2<<48)|int.from_bytes(hashlib.sha256(identity.encode()).digest()[:6],'big')
                template = rules()['sword_template']
                maximum = int(resources()['npcs'][str(template)]['attributes']['nMAX_HP'])
                state['nodes'][key] = dict(key=key,kind='sword',template=template,actor=actor,claimed=False,
                    born_ms=at,next_ms=at+rules()['windup_ms'],**copy.deepcopy(self.ground[key]))
                context['hp'][str(actor)] = [maximum,maximum]
            state['ground_task'] = None
        def install():
            self.cancel_ground()
            return self.refresh_nodes()
        return self.marker('spawn',change,install)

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
        if packets:return packets
        if self.issued is not None:
            return packets+self.r._attack(self.issued.position,environment=self.issued)
        packets.extend(self.native_power.sync())
        if packets:return packets
        result = self.trial.poll(point)
        if result is not None:return result
        if self.command is not None:
            packets.extend(self.native_power.execute(point))
            if packets or self.pending is not None:return packets
        packets.extend(self.native_power.poll_ground())
        if packets:return packets
        if self.saved['ground_task'] is not None:
            self.poll_ground()
            if self.ground:
                return packets+self.start_nodes()
        at = self.at_ms()
        due = [(s['next_ms'],'sword',key) for key,s in self.saved['nodes'].items() if s['kind']=='sword' and not s['claimed']
               and self.r.clock() >= self.nodes[s['actor']]['first_hit_at']]
        next_basic = self.saved['attack_next_ms']
        if (next_basic is not None and point[3]==self.boss['physical'][3]
                and math.dist(point[:3],self.boss['physical'][:3])<=500):
            due.append((next_basic,'basic',''))
        next_sword = self.saved['sword_next_ms']
        if next_sword is not None and self.saved['ground_task'] is None:
            due.append((next_sword,'aim',''))
        if due:
            deadline,kind,key = min(due)
            if at>=deadline:
                return packets+(self.aim(point) if kind=='aim' else self.issue(point,key))
        return packets

    def field_view(self):
        if self.closed or self.saved['phase'] in ('done','closed'):
            return None
        sample = self.r.entry_sample(self.r.scene,self.r.mall.actor,self.r.context['map_id'])
        if sample is None:
            return None
        player = [*sample['physical_position'],sample['position'][3]]
        now = self.r.clock()
        swords = []
        for node in self.nodes.values():
            spec = self.saved['nodes'][node['key']]
            if spec['kind']=='sword' and node['visible'] and not spec['claimed']:
                position = spec['position']
                remaining = max(0,math.ceil((node['first_hit_at']-now)*1000))
                swords.append(dict(key=node['key'],position=list(position),remaining_ms=remaining,
                    inside=self.in_sword_range(player,position) and not self.trial.opened(player)))
        return dict(kind='swords',player=player,swords=swords,radius=rules()['range_cm'],sites=self.trial.view.geometry())

    def snapshot(self):
        return dict(kind='erengu_yannantian_swords',**copy.deepcopy(self.saved),title='燕南天 · 燕孤白',
            pending=self.pending is not None,operations=self.native_power.operations(),shared_verified=False,
            geometry=self.field_view(),text=self.trial.view.status(),
            unfinished=['多人互传与分工由本地同伴代位，原版调度和客户端实机待验证。'])

    def prepare_control(self, hit, plan, incoming):
        return None

    def expired(self):
        return False

    def bound(self):
        return self.trial.active('stun') or self.trial.active('wall')

    def reject_cast(self, skill):
        if self.pending is not None:return '燕南天原提案待保存'
        if self.trial.active('stun'):return '内伤过度眩晕中'
        return '燕南天交互读条进行中' if self.command is not None else None

    def accepted(self, key, cast):
        return []


    def __init__(self, runtime):
        self.r, self.boss = runtime, runtime.boss
        if self.boss['row']['template_id'] != resources()['bosses'][str(runtime.context['map_id'])]:
            raise ValueError('燕南天原模板不符')
        self.pending = self.issued = self.command = None
        self.read = self.read_signature = None
        self.nodes, self.ground, self.seen = {}, {}, {}
        self.ground_query = self.ground_batch = self.ground_deadline = None
        self.history = []
        self.closed = False
        from native_dungeon_yannantian_input import NativePower
        self.native_power=NativePower(self)
        self.trial=Trial(self)


    @property
    def saved(self):
        return self.r.context['yannantian']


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
            raise DamageRejected('yannantian_pending')


    def store_committed(self):
        # 原finish_phase/installed仍需读取本批节点及HP，下一poll才同步显隐。
        return None


    def seal(self, draft, finish, *, kind, hit=None, plan=None):
        if self.pending is not None:
            raise ValueError('燕南天已有待提交提案')
        self.pending = dict(before=self.r.store.state, draft=draft, content=copy.deepcopy(vars(draft)),
            finish=finish, kind=kind, hit=hit, plan=copy.deepcopy(plan), serial=self.saved['serial'],
            token=self.token, round=self.saved['round'], rng=self.r.rng.getstate(), flow=self.r.flow)
        return self.retry()


    def retry(self):
        p = self.pending
        if (self.r.store.state is not p['before'] or self.saved['serial'] != p['serial']
                or self.token != p['token'] or self.saved['round'] != p['round'] or vars(p['draft']) != p['content']):
            raise ValueError('燕南天原before/draft/完整内容已变化')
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
            raise ValueError('燕南天安装尾段未提交原draft')
        if p['hit'] is not None:
            hit, plan = p['hit'], p['plan']
            row = dict(receipt=hit.receipt, kind=hit.kind, key=hit.key, at=hit.at,
                schedule_ms=hit.schedule_ms, committed_at=self.r.clock(), connected=hit.connected,
                origin=list(hit.origin),origin_wire=list(hit.origin_wire),position=list(hit.position),
                source_actor=hit.source_actor,skill_id=hit.skill_id,
                damage=plan['damage'], incoming_damage=plan['incoming_damage'],
                hp_before=plan['expected_hp'], hp_after=plan['new_hp'])
            self.history.append(row)
            self.r.emit('yannantian_hit_committed', hit_kind=row['kind'], **{k:v for k,v in row.items() if k!='kind'})
        if self.pending is p:
            self.pending = None
        self.issued = None
        if not self.closed:
            self.sync_nodes()
            packets.extend(self.trial.installed(p['kind']))
            packets.extend(self.native_power.sync())
        return packets


    def stage_phase(self, entry, packet, phase, draft, finish):
        if self.r.c.active[0].entry_skills is not entry or entry.authorize(packet) is not phase:
            raise ValueError('燕南天原玩家阶段已变化')
        def install():
            from native_tianxiang_current_source import cancelled
            # 已授权并封存的伤害只重试原提交；写盘延迟不重新计算技能有效期。
            if (self.r.c.active[0].entry_skills is not entry or entry.issued.get(packet) is not phase
                    or not phase['valid'] or entry.generation != phase['generation']
                    or cancelled(entry, phase)):
                raise ValueError('燕南天原玩家阶段已变化')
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
            raise ValueError('燕南天地形场景不符')
        values = {row['key']: row for row in answer['points']}
        ground = {}
        for point in points:
            row = values[point['key']]
            if not row['ok']:
                return
            if ((row['x'], row['y']) != (point['x'], point['y'])
                    or not math.isfinite(row['physical_z']) or not 0 <= round(row['wire_z']) < 2**24):
                raise ValueError('燕南天地形坐标不符')
            ground[point['key']] = dict(position=[row['x'], row['y'], row['physical_z'], point['layer']],
                wire=[row['x'], row['y'], round(row['wire_z']), point['layer']])
        self.ground = ground


    def sync_nodes(self):
        self.boss['hp'] = tuple(self.r.context['hp'][str(self.boss['actor'])])
        for spec in self.saved['nodes'].values():
            node = self.nodes.get(spec['actor'])
            if node is not None:
                node['hp'] = tuple(self.r.context['hp'][str(spec['actor'])])


    @staticmethod
    def leave_node(node):
        actor = node['actor']
        packets = [build_buff_remove(actor,56020,56020)] if node['key'].startswith('sword:') else []
        node['visible'] = False
        return [*packets,build_npc_leave(actor)]

    def refresh_nodes(self):
        packets = []
        for spec in self.saved['nodes'].values():
            actor = spec['actor']
            if spec['claimed']:
                node = self.nodes.pop(actor, None)
                if node is not None:
                    if self.r.dungeon_units.pop(actor) is not node:
                        raise ValueError('燕南天退休registry身份不符')
                    if node['visible']:
                        packets.extend(self.leave_node(node))
                continue
            if actor not in self.nodes:
                self.nodes[actor] = self.r.dungeon_units[actor] = self.node(spec)
            node = self.nodes[actor]
            visible = not spec['claimed'] and node['hp'][0] > 0
            if visible and not node['visible']:
                node['first_hit_at'] = self.r.clock() + rules()['windup_ms']/1000
                row = node['row']
                attrs = row['original_definition']['attributes']
                packets.extend([build_npc_spawn(NpcSpawn(actor, row['template_id'], *node['wire'][:3],
                    layer=node['wire'][3], name=row['name'], level=row['level'], hp=node['hp'],
                    camp=int(attrs['dwGang']), nature=int(attrs['dwAttitude']))),
                    build_unit_powers(actor, hp=node['hp'], dingli=node['dingli'])])
                if spec['kind']=='sword':
                    packets.append(build_buff_add(actor, 56020, actor, 56020, 0, run_forever=True))
            elif not visible and node['visible']:
                packets.extend(self.leave_node(node))
            node['visible'] = visible
            node['enemy'] = visible and spec['kind']=='phantom'
        return packets


    def cleanup(self, *, send_leave=True):
        self.cancel_ground()
        packets = self.native_power.clear()+self.trial.clear()
        for actor, node in self.nodes.items():
            if self.r.dungeon_units.pop(actor) is not node:
                raise ValueError('燕南天清理registry身份不符')
            if node['visible']:
                packets.extend(self.leave_node(node))
        self.nodes.clear()
        self.pending = self.issued = None
        self.read = self.read_signature = None
        self.closed = True
        self.r.c.active[0].entry_skills.cancel('yannantian_cleanup')
        return packets if send_leave else []


    def finish_command(self, command, status, message):
        portal = self.r.c.portal
        if portal is not None:
            portal.seen[command['command_id']] = status
            portal.last_result = dict(command_id=command['command_id'], status=status, message=message)
        self.command = None


    def node(self, spec):
        attrs = (templates()[20258320] if spec['template']==20258320 else
                 resources()['npcs'][str(spec['template'])]['attributes'])
        hp = tuple(self.r.context['hp'][str(spec['actor'])])
        dp = int(attrs['nMAX_DINGLI'])
        row = dict(boss_id=3, template_id=spec['template'], name=attrs['szName'], level=int(attrs['nLevel']),
            max_hp=hp[1], skills=[], position=dict(zip(('x','y','z','layer'),spec['wire'])),
            original_definition=dict(attributes=copy.deepcopy(attrs)))
        return dict(actor=spec['actor'], key=spec['key'], row=row, hp=hp, dingli=(dp,dp),
            physical=tuple(spec['position']), wire=tuple(spec['wire']), spawn_physical=tuple(spec['position']),
            spawn_wire=tuple(spec['wire']), visible=False, enemy=False, service=False, target_is_boss=False,
            aggro=False, phase=0, step=None, next_attack=0, last_move=self.r.clock(), skill_ready={}, skill_index=0,
            owned_facing_radians=0., owned_facing_verified=True, owned_facing_origin='LOCAL placement direction')
