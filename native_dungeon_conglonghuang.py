"""从龙荒：四端转场、实际引刃破盾、刀灵与可消耗离线援护。"""
from dataclasses import dataclass,replace
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math,uuid
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from native_dungeon_packets import build_unit_powers,build_npc_stop,build_npc_walk_speed,_npc_ground_path
from native_dungeon_hazard import HazardHit
from native_zhenwu_visual_resources import npc_shangshan_cast_until
from skill_protocol import build_cast_visual_probe


@lru_cache(maxsize=1)
def resources():
    d=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/conglonghuang.json').read_bytes())
    if d['schema']!='offline-document-conglonghuang-v1':raise ValueError('从龙荒机制数据版本不符')
    return d


@dataclass(frozen=True)
class SupportTransition:
    controller:object
    scope:tuple
    event_id:str
    powers:tuple
    snapshot:tuple
    damage:int
    damage_remaining:int
    consumed:int
    packets:tuple=()
    def power_changes(self):return {}


class SupportDefence:
    def __init__(self,mechanic,hit):self.m=mechanic;self.hit=hit
    def quote_damage(self,scope,event_id,damage,powers,*,expected_hp):
        m=self.m;self.hit.validate()
        if scope!=m.scope()or tuple(expected_hp)!=tuple(powers[0])or type(damage)is not int or damage<0:raise ValueError('从龙援护入射范围或伤害错误')
        snapshot=m.support_snapshot();take=min(damage,snapshot[1])
        t=SupportTransition(self,scope,event_id,tuple((i,*v)for i,v in sorted(powers.items())),snapshot,damage,damage-take,take)
        self.validate(t,powers);return t
    def validate(self,t,powers):
        if type(t)is not SupportTransition or t.controller is not self or t.scope!=self.m.scope()or t.powers!=tuple((i,*v)for i,v in sorted(powers.items()))or t.snapshot!=self.m.support_snapshot():raise ValueError('从龙援护容量或作用域已变化')
        if not self.m.support_active()or t.consumed!=min(t.damage,t.snapshot[1])or t.damage_remaining!=t.damage-t.consumed:raise ValueError('从龙援护已过期或结算变化')
        self.hit.validate();return True
    def commit(self,t,powers):
        m=self.m
        if type(t)is not SupportTransition or t.controller is not self or t.scope!=m.scope()or t.snapshot!=m.support_snapshot()or t.powers!=tuple((i,*v)for i,v in sorted(powers.items()))or self.hit.receipt not in m.r.context['casts']:raise ValueError('从龙援护缺同次受击Store凭据')
        if self.hit.receipt in m.support_receipts:raise ValueError('从龙援护重复消耗')
        m.support_capacity-=t.consumed;m.support_receipts.append(self.hit.receipt)
        m.support_history.append(dict(receipt=self.hit.receipt,incoming=t.damage,consumed=t.consumed,remaining=m.support_capacity))
        return {}


@dataclass(frozen=True)
class ConglonghuangHit(HazardHit):
    kind:str='rain'
    job_id:int=0
    @property
    def receipt(self):return f'conglonghuang:{self.controller.token}:hit:{self.serial}:{self.job_id}:{self.kind}'
    def validate(self):
        m=self.controller;j=m.jobs.get(self.job_id)
        if m.r.document_mechanics is not m or not m.active()or self.serial!=m.serial or j is None or j['kind']!=self.kind or j['source']!=self.source_actor:raise ValueError('从龙荒来袭时点或来源已变化')
        if not self.actors or self.actors!=m.contacts(self.kind,self.position,self.job_id):raise ValueError('从龙荒来袭接触已变化')
        if self.source is None or self.source['hp'][0]<=0:raise ValueError('从龙荒来袭单位已死亡')
    def quote(self,defender,*,incoming,incoming_modifiers=None):
        self.validate();m=self.controller;r=m.r
        if self.ordinary_skill:
            from native_dungeon_damage import quote_npc_attack,POLICY
            data=r._npc_data();node=copy.deepcopy(data['nodes'][str(self.skill_id)])
            node['selection'].update(distanceMin=0,distanceMax=100000,range=100000)
            node['fields']['m_fLifeDamageFactor']*=m.damage_factor(self.source)
            plan=quote_npc_attack(self.skill_id,r._npc(self.source),defender,policy=POLICY,rng=r.rng,catalog_data=dict(data,nodes={**data['nodes'],str(self.skill_id):node}),aggregate_combo=False,incoming=incoming,incoming_modifiers=incoming_modifiers)
            plan.update(environmental=False,document_receipt=self.receipt,hazard_actors=self.actors);return plan
        plan=HazardHit.quote(self,defender,incoming=incoming,incoming_modifiers=None)
        plan['notes']=['从龙荒附件原3万梨花入射或明确离线环境值；职业保护与援护容量按共同Incoming/Store处理。'];return plan
    def prepare_shared(self,draft):
        m=self.controller
        if draft.travel['instance']['hp'][str(m.boss['actor'])][0]<=0:return []
        j=m.jobs[self.job_id]
        return m._retire(draft,[j['marker']])if self.kind=='mark'else []
    def committed(self,plan):
        m=self.controller
        if self.receipt not in m.r.context['casts']:raise ValueError('从龙荒受击未提交')
        m.serial+=1;m.round+=1
        if m.r.context['hp'][str(m.boss['actor'])][0]>0:m._resolved(self.job_id,hit=any(h['hit']for h in plan['hits']))


class Conglonghuang:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.boss['visible']=True;self.mid=str(runtime.context['map_id']);self.challenge=self.mid in('11605','11607')
        self.spec=resources()['encounters'][self.mid];self.rules=resources()['rules'];self.token=uuid.uuid4().hex
        self.closed=False;self.failed=False;self.started=None;self.phase=0;self.phase_target=0;self.round=0;self.serial=1
        self.nodes={};self.ground={};self.pending=None;self.query_serial=0;self.retry=0;self.generation=0
        self.jobs={};self.job_serial=0;self.history=[];self.thresholds_seen=set();self.queue=[];self.event=None;self.event_next=0
        self.moves=0;self.blades=0;self.central=None;self.central_spawned=False;self.blade=None;self.boundaries=[]
        self.soul_unlocked=False;self.soul_started=False;self.soul_waves=0;self.next_soul=math.inf
        self.tide_unlocked=False;self.tide_started=False;self.tide_index=0;self.next_tide=math.inf
        self.danger=False;self.danger_after=math.inf;self.next_danger=0;self.last_player=None
        self.next_basic=math.inf;self.next_rain=math.inf;self.support=None;self.support_epoch=0;self.support_capacity=0;self.support_until=0;self.support_ready=0
        self.hot=None;self.support_receipts=[];self.support_history=[];self.commands=[]
    def active(self):return not self.closed and not self.failed and self.r.active()and self.r.boss is self.boss and self.boss['hp'][0]>0 and self.r.store.state.powers[0][0]>0
    def scope(self):return(self.r.mall.actor,self.r.context['map_id'],self.r.scene,self.r.instance)
    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):return None
    def block(self,job,position,plan):return None
    def accepted(self,key,cast):return []
    def action_committed(self):return []
    def _event(self,tag,draft=None):
        if draft is None:draft=copy.deepcopy(self.r.store.state)
        receipt=f'conglonghuang:{self.token}:event:{self.round}:{tag}'
        if receipt in self.r.context['casts']:raise ValueError('从龙荒事件重复提交')
        draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:]
        self.r._commit(draft);self.round+=1;return []
    def store_committed(self):
        if self.closed:return
        ctx=self.r.context;hp,maximum=ctx['hp'][str(self.boss['actor'])]
        if hp<=0:return
        phases=self.rules['phases']['challenge_main_percent'if self.challenge else'normal_main_percent']
        self.phase_target=max(self.phase_target,sum(hp*100<=maximum*v for v in phases))
        events=sorted([(v,'transfer',i)for i,v in enumerate(self.rules['phases']['transfer_percent'])]+[(v,'blade',i)for i,v in enumerate(self.rules['phases']['blade_percent'])],reverse=True)
        for threshold,kind,index in events:
            if hp*100<=maximum*threshold and threshold not in self.thresholds_seen:self.queue.append(dict(kind=kind,index=index,threshold=threshold));self.thresholds_seen.add(threshold)
        self.soul_unlocked|=hp*100<=maximum*self.rules['soul']['unlock_percent']
        self.tide_unlocked|=self.challenge and hp*100<=maximum*self.rules['tide']['threshold']
    def prepare_death(self,draft,node):
        if node is self.boss:
            ctx=draft.travel['instance'];aux=set(self.nodes)
            for actor in aux:ctx['hp'].pop(str(actor),None)
            ctx['dead']=[a for a in ctx['dead']if a not in aux]
    def project(self,c):
        if not self.active()or c.actor_id not in self.nodes or'conglonghuang-document'in c.adapter_notes:return c
        n=self.nodes[c.actor_id];floor=c.hp if n['service']or n['kind']=='central'and n['shielded']or n['kind']=='tide'and not n['landed']else 0
        return replace(c,position=n['physical'],visible=n['visible'],enemy=n['enemy'],hp_floor=floor,adapter_notes=(*c.adapter_notes,'conglonghuang-document'))
    def _controlled(self,actor):
        entry=getattr(self.r.c.active[0],'entry_skills',None)
        return bool(entry and entry.controlled(actor))or actor==self.r.mall.actor and self.r.clock()<self.r.document_control.stagger_until
    def _near(self,p,q,radius,height=300):return p[3]==q[3]and abs(p[2]-q[2])<=height and math.dist(p[:2],q[:2])<=radius
    def _node(self,template,kind,p,w,slot):
        a=self.spec['npcs'][str(template)]['attributes'];friendly=kind in('support','boundary','blade','mark');hp=1 if friendly and kind!='support'else int(a['nMAX_HP']);dp=0 if friendly else int(a['nMAX_DINGLI'])
        actor=(2<<48)|int.from_bytes(hashlib.sha256(f'{self.token}:{self.generation}:{slot}'.encode()).digest()[:6],'big')
        name={'central':'刀意·护体','soul':'影武刀灵','tide':'影武天极·待落地','support':'沈逆风·离线援护','boundary':'安全小圆·斧标','blade':'青梅之刃·斧标','mark':'点名落点·斧标'}[kind]
        row=dict(boss_id=3,template_id=template,name=name,level=int(a['nLevel']),max_hp=hp,skills=[],original_definition=dict(attributes=a),position=dict(x=w[0],y=w[1],z=w[2],layer=w[3]))
        return dict(actor=actor,row=row,hp=(hp,hp),dingli=(dp,dp),kind=kind,physical=p,wire=w,spawn_physical=p,spawn_wire=w,step=None,visible=True,enemy=not friendly,service=friendly,aggro=False,phase=0,next_attack=math.inf,skill_ready={},skill_index=0,last_move=0,target_is_boss=False,owned_facing_radians=0.,owned_facing_verified=True,owned_facing_origin='从龙荒已核实地形',born=self.r.clock(),next_basic=math.inf,next_rain=math.inf,shielded=kind=='central',landed=kind!='tide',next_mark=math.inf)
    def _spawn_packet(self,n):
        a=n['row']['original_definition']['attributes'];w=n['wire']
        return build_npc_spawn(NpcSpawn(n['actor'],n['row']['template_id'],*w[:3],layer=w[3],name=n['row']['name'],level=n['row']['level'],hp=n['hp'],camp=0 if n['service']else int(a['dwGang']),nature=0 if n['service']else int(a['dwAttitude'])))
    def _retire(self,draft,actors):
        actors=set(actors);ctx=draft.travel['instance']
        for actor in actors:ctx['hp'].pop(str(actor),None)
        ctx['dead']=[a for a in ctx['dead']if a not in actors]
        return [build_npc_leave(a)for a in actors]
    def _install(self,made,retired=()):
        for actor in retired:self.nodes.pop(actor);self.r.dungeon_units.pop(actor)
        for n in made:self.nodes[n['actor']]=n;self.r.dungeon_units[n['actor']]=n
        self.generation+=1
    def _path(self,a,b):
        count=max(1,min(19,math.ceil(math.dist(a[:2],b[:2])/300)))
        return [tuple(a[j]+(b[j]-a[j])*i/count for j in range(3))+(a[3],)for i in range(count+1)]
    def _request(self,kind,paths,**extra):
        if self.pending is not None or self.r.clock()<self.retry:return
        points=[];layout=[]
        for owner,path in paths.items():
            for i,p in enumerate(path):points.append(dict(key=f'clh:{self.token}:{self.query_serial}:{owner}:{i}',x=round(p[0]),y=round(p[1]),layer=p[3]));layout.append((owner,i))
        r=self.r;ticket=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],points,self.boss['wire'][2])
        if ticket:self.pending=dict(kind=kind,paths=paths,points=points,layout=layout,ticket=ticket,answer=None,deadline=r.clock()+self.rules['geometry']['ground_timeout'],extra=extra);self.query_serial+=1
        else:self.retry=r.clock()+1
    def _ground_poll(self):
        q=self.pending;r=self.r;now=r.clock()
        if q['answer']is None:q['answer']=r.terrain.take(q['ticket'])
        answer=q['answer']
        if answer is None and now<q['deadline']:return []
        rows={v['key']:v for v in(answer or{}).get('points',())if v.get('ok')};valid=answer is not None and now<=q['deadline']and answer.get('scene')==r.scene;paths={};wires={};heights={}
        for point,(owner,i)in zip(q['points'],q['layout']):
            v=rows.get(point['key'])
            if v is None or(v['x'],v['y'],v.get('layer'))!=(point['x'],point['y'],point['layer'])or not all(type(v.get(k))in(int,float)and math.isfinite(v[k])for k in('physical_z','wire_z'))or abs(v['physical_z']-heights.get(owner,q['paths'][owner][0][2]))>self.rules['geometry']['ground_max_step']:valid=False;break
            heights[owner]=v['physical_z'];paths.setdefault(owner,[]).append((point['x'],point['y'],v['physical_z'],point['layer']));wires.setdefault(owner,[]).append((point['x'],point['y'],round(v['wire_z']),point['layer']))
        if not valid:self.pending=None;self.retry=now+1;return []
        packets=[];made=[];retired=[];draft=copy.deepcopy(r.store.state);kind=q['kind']
        if kind=='layout':made=[self._node(self.rules['offline_support']['template'],'support',paths['support'][0],wires['support'][0],'support')]
        elif kind=='transfer':
            retired=self.boundaries[:]
            made=[self._node(20184812,'boundary',path[0],wires[key][0],f'boundary:{key}')for key,path in paths.items()if key.startswith('boundary')]
            if not self.central_spawned:
                template=self.rules['central_illusion']['challenge_template'if self.challenge else'normal_template'];made.append(self._node(template,'central',paths['central'][0],wires['central'][0],'central'))
        elif kind=='blade':made=[self._node(self.rules['blade']['visual_proxy_template'],'blade',paths['blade'][0],wires['blade'][0],'blade')]
        elif kind=='soul':
            template=self.rules['soul']['challenge_template'if self.challenge else'normal_template'];made=[self._node(template,'soul',path[0],wires[key][0],f'soul:{self.soul_waves}:{key}')for key,path in paths.items()]
        elif kind=='tide':made=[self._node(self.rules['tide']['challenge_template'],'tide',paths['tide'][0],wires['tide'][0],f'tide:{self.tide_index}')]
        elif kind=='mark':
            source=self.nodes[q['extra']['source']]
            if source['hp'][0]<=0:self.pending=None;return []
            made=[self._node(20184812,'mark',paths['mark'][0],wires['mark'][0],f'mark:{source["actor"]}')]
        packets+=self._retire(draft,retired)
        for n in made:draft.travel['instance']['hp'][str(n['actor'])]=list(n['hp'])
        spawn_packets=[self._spawn_packet(n)for n in made]
        self._event(kind+'-ground',draft);self._install(made,retired);now=r.clock()
        for n in made:n['born']=now
        packets+=spawn_packets
        if kind=='layout':
            self.ground={key:(v[0],wires[key][0])for key,v in paths.items()};self.started=now;self.support=made[0];self.next_basic=now+self.rules['basic']['first'];self.next_rain=now+self.rules['rain']['first']
            packets+=r._notice('从龙荒：89/79/69/59转场，84/74/64/54引直线青梅刃穿过中央幻象。梨花基础3万；靠近沈逆风可领离线援护。')
        elif kind=='transfer':
            self.boss.update(physical=paths['boss'][-1],wire=wires['boss'][-1],step=None);packets.append(build_npc_stop(self.boss['actor'],self.boss['wire'],0.))
            self.boundaries=[n['actor']for n in made if n['kind']=='boundary'];self.moves+=1;self.danger=True;self.danger_after=now+self.rules['transfer']['arrival_grace'];self.event_next=self.danger_after
            for n in made:
                if n['kind']=='central':self.central=n;self.central_spawned=True;n['next_basic']=now+self.rules['central_illusion']['basic_interval'];n['next_rain']=now+self.rules['soul']['lingering_seconds']
            self.event=None;packets+=r._notice('已转到'+self.rules['geometry']['transfer_labels'][self.moves-1]+'端，4秒后旧战场危险；斧标内为安全小圆，中央与径向窄路可引刃。')
        elif kind=='blade':
            n=made[0];path=paths['blade'];lengths=[math.dist(a[:3],b[:3])for a,b in zip(path,path[1:])];speed=self.rules['blade']['speed'];direction=math.atan2(path[-1][1]-path[0][1],path[-1][0]-path[0][0])
            n['step']=dict(path=path,wires=wires['blade'],lengths=lengths,begin=now,end_at=now+sum(lengths)/speed,speed=speed)
            self.blade=dict(node=n,checked_at=now,last_player=tuple(r._sample()[0]),hit=set());self.event['stage']='flight'
            packets.extend([build_npc_walk_speed(n['actor'],speed),_npc_ground_path(n['actor'],wires['blade'],direction,speed=speed)])
        elif kind=='soul':
            self.soul_waves+=1;self.next_soul=now+self.rules['soul']['interval']
            for n in made:n['next_basic']=now+6;n['next_rain']=now+self.rules['soul']['lingering_seconds']
            packets+=r._notice('东西两端各出现一名刀灵；久留16秒会准备独立3万梨花，真实精英可按职业饮血。')
        elif kind=='tide':
            n=made[0];n['land_due']=now+self.rules['tide']['arrival_grace'];self.tide_index+=1;self.next_tide=now+self.rules['tide']['spawn_gap']if self.tide_index<4 else math.inf
            packets+=r._notice(f'外围第{self.tide_index}/4名小怪到场，3秒落地准备期免伤，落地后尽快击杀。')
        elif kind=='mark':
            n=made[0];source=self.nodes[q['extra']['source']];source['next_mark']=now+self.rules['tide']['mark_interval']
            self._job('mark',self.rules['tide']['mark_warning'],source=source['actor'],skill_id=112518,origin=n['physical'],radius=self.rules['tide']['mark_radius'],marker=n['actor'])
            packets+=r._notice('外围小怪锁定斧标脚下，2秒后命中4.5米范围；走出圈或击杀来源。')
        self.pending=None;return packets
    def _job(self,kind,warning,**values):
        self.job_serial+=1;now=self.r.clock();job=dict(id=self.job_serial,kind=kind,opened=now,due=now+warning);job.update(values);self.jobs[job['id']]=job;return job
    def _open_attack(self,source,kind,p):
        now=self.r.clock();origin=source['physical'];direction=math.atan2(p[1]-origin[1],p[0]-origin[0]);self._event(f'open:{kind}:{source["actor"]}')
        if kind=='basic':
            c=self.rules['basic'];near=math.dist(p[:2],origin[:2])<=c['melee_range'];skill=c['melee_skill'if near else'ranged_skill'];radius=c['melee_range'if near else'ranged_range'];warning=c['windup'];interval=c['interval'];angle=c['angle'if near else'ranged_angle']
            if source is self.boss:self.next_basic=now+interval
            else:source['next_basic']=now+interval
        else:
            c=self.rules['rain'];skill=c['boss_candidate_carrier']if source is self.boss else 112518;radius=c['radius'];warning=c['warning_seconds']if source is self.boss else self.rules['soul']['rain_warning_seconds'];angle=360
            if source is self.boss:self.next_rain=now+c['interval']
            else:source['next_rain']=now+self.rules['soul']['rain_interval']
        flow=(self.r.flow+1)&65535
        opening=build_cast_visual_probe(skill,source['actor'],flow,routine=0x100,caster_direction=direction)
        self.r.flow=flow
        self._job(kind,warning,source=source['actor'],skill_id=skill,origin=origin,direction=direction,radius=radius,angle=angle,
            visual=(skill,source['actor'],flow,direction))
        source.update(owned_facing_radians=direction,owned_facing_verified=True)
        packets=[opening]
        if kind=='rain':packets+=self.r._notice(f'{source["row"]["name"]}：暴雨梨花{warning}秒后，基础30000，当前入射{math.ceil(30000*self.damage_factor(source))}；提前恢复与援护。')
        return packets
    def _cancel_cast(self,job):
        visual=job.pop('visual',None)
        if visual is None:return []
        skill,actor,flow,direction=visual
        return [build_cast_visual_probe(skill,actor,flow,routine=0x200,caster_direction=direction)]
    def damage_factor(self,n):
        if n is self.boss:return 1+self.bonus_stacks()*self.rules['tide']['boss_bonus_per_stack']
        if n['kind']=='central':return 1+int(max(0,self.r.clock()-n['born'])/self.rules['central_illusion']['strength_interval'])*self.rules['central_illusion']['strength_increment']
        return 1
    def bonus_stacks(self):
        return sum(1+int(max(0,self.r.clock()-n['landed_at'])/self.rules['tide']['bonus_stack_interval'])for n in self.nodes.values()if n['kind']=='tide'and n['hp'][0]>0 and n['landed'])
    def contacts(self,kind,p,job_id):
        j=self.jobs.get(job_id)
        if j is None or j['kind']!=kind or self.r.clock()<j['due']:return ()
        n=self.boss if j['source']==self.boss['actor']else self.nodes.get(j['source'])
        if n is None or n['hp'][0]<=0 or not n['visible']:return ()
        if kind in('blade','danger'):return(n['actor'],)if j['contact']else()
        if kind=='basic'and(self._controlled(n['actor'])or self.r.clock()<npc_shangshan_cast_until(n)):return ()
        if kind=='rain'and n is not self.boss and n['kind']=='central'and n['shielded']:return ()
        height=self.rules['rain']['height']if kind=='rain'else self.rules['geometry']['height']
        if not self._near(p,j['origin'],j['radius'],height):return ()
        if kind=='basic':
            dx,dy=p[0]-j['origin'][0],p[1]-j['origin'][1];length=math.hypot(dx,dy)
            if length and(dx*math.cos(j['direction'])+dy*math.sin(j['direction']))/length<math.cos(math.radians(j['angle']/2)):return ()
        return(n['actor'],)
    def _hit(self,j,p):
        n=self.boss if j['source']==self.boss['actor']else self.nodes[j['source']];kind=j['kind']
        percent=self.rules['blade']['player_damage_percent']if kind=='blade'else self.rules['transfer']['danger_damage_percent']if kind=='danger'else self.rules['tide']['mark_damage_percent']if kind=='mark'else 0
        damage=math.ceil(self.rules['rain']['incoming_damage']*self.damage_factor(n))if kind=='rain'else math.ceil(self.r.store.state.powers[0][1]*percent/100)
        hit=ConglonghuangHit(self,self.serial,self.contacts(kind,p,j['id']),tuple(p),damage,skill_id=j['skill_id'],source_actor=n['actor'],ordinary_skill=j['skill_id']if kind=='basic'else 0,kind=kind,job_id=j['id'])
        return self.r._attack(p,environment=hit)
    def _resolved(self,job_id,*,hit=False):
        j=self.jobs.pop(job_id);now=self.r.clock();self.history.append(dict(kind=j['kind'],source=j['source'],at=now,hit=hit))
        if j['kind']=='blade'and self.blade is not None:self.blade['hit'].add(self.r.mall.actor)
        if j['kind']=='danger':self.next_danger=now+self.rules['transfer']['danger_tick_seconds']
        if j['kind']=='mark':self._install([], [j['marker']])
    def support_snapshot(self):return(self.support_epoch,self.support_capacity,self.support_until,self.support['actor']if self.support is not None else 0)
    def support_active(self):return self.active()and self.support is not None and self.support['hp'][0]>0 and self.r.clock()<self.support_until and self.support_capacity>0
    def support_controller(self,hit):return SupportDefence(self,hit)if self.support_active()else None
    def _heal(self,percent,tag):
        from native_wanxiang_team_source import received_heal
        from native_dungeon_healing import received
        r=self.r;draft=copy.deepcopy(r.store.state);hp,maximum=draft.powers[0]
        if hp<=0:raise ValueError('离线援护不复活已死亡角色')
        amount=math.ceil(maximum*percent/100);e=getattr(r.c.active[0],'entry_skills',None)
        amount=received_heal(r,e,dict(scope=self.scope(),now=r.clock(),private=True),(hp,maximum),amount)if e is not None else received(r,amount)
        draft.powers[0]=(min(maximum,hp+amount),maximum);self._event(tag,draft)
        return [build_unit_powers(r.mall.actor,hp=draft.powers[0])]
    def state(self):
        from native_dungeon_yuye_view import conglonghuang as geometry
        if not self.active():return None
        now=self.r.clock();sample=self.r._sample();p=sample[0]if sample else None;c=self.rules['offline_support']
        enabled=p is not None and self.support is not None and self.support['hp'][0]>0 and not self._controlled(self.r.mall.actor)and now>=self.support_ready and self._near(p,self.support['physical'],c['interaction_radius'])
        text=f'P{self.phase+1}；转场{self.moves}/4、飞刀{self.blades}/4；刀灵已出{self.soul_waves}轮；外围加伤{self.bonus_stacks()}层。援护盾{self.support_capacity if self.support_active()else 0}/24000，冷却{max(0,self.support_ready-now):.1f}秒。'
        if self.central is not None and self.central['hp'][0]>0:text+=' 中央幻象'+('护盾尚在，须引直线刀穿过。'if self.central['shielded']else'已破盾，可实际攻击。')
        if self.event:text+=f' 当前{self.event["kind"]}第{self.event["index"]+1}轮，{self.event["stage"]}。'
        return dict(token=self.token,round=self.round,title='从龙荒 · 引刃破盾',text=text,operations=[dict(id='support',label='领取离线援护（近身）',enabled=bool(enabled))],geometry=geometry(self))
    def interact(self,operation,token,round_id,command_id):
        view=self.state()
        if view is None or token!=self.token or round_id!=self.round or type(command_id)is not str or not 1<=len(command_id)<=160 or command_id in self.commands:raise ValueError('从龙荒机关指令已过期')
        if operation!='support'or not view['operations'][0]['enabled']:raise ValueError('需靠近存活援护者、可行动且冷却完成')
        c=self.rules['offline_support'];packets=self._heal(c['immediate_heal_percent'],'support:'+command_id);now=self.r.clock()
        self.support_epoch+=1;self.support_capacity=c['shield_capacity'];self.support_until=now+c['shield_seconds'];self.support_ready=now+c['cooldown'];self.hot=dict(next=now+c['hot_interval'],ticks=0)
        self.commands=(self.commands+[command_id])[-256:]
        return packets+self.r._notice('离线援护：8秒24000容量盾，立即恢复并持续治疗，25秒后可再次领取。')
    def _cylinder_interval(self,a,b,c,radius,height=None):
        if a[3]!=b[3]or a[3]!=c[3]:return None
        height=self.rules['geometry']['height']if height is None else height
        dx,dy=b[0]-a[0],b[1]-a[1];x,y=a[0]-c[0],a[1]-c[1];aa=dx*dx+dy*dy;bb=2*(x*dx+y*dy);cc=x*x+y*y-radius*radius;lo,hi=0.,1.
        if aa:
            disc=bb*bb-4*aa*cc
            if disc<0:return None
            lo=max(lo,(-bb-math.sqrt(disc))/(2*aa));hi=min(hi,(-bb+math.sqrt(disc))/(2*aa))
        elif cc>0:return None
        dz=b[2]-a[2];z=a[2]-c[2]
        if dz:
            limits=sorted(((-height-z)/dz,(height-z)/dz));lo=max(lo,limits[0]);hi=min(hi,limits[1])
        elif abs(z)>height:return None
        return(lo,hi)if lo<=hi else None
    def _danger_contact(self,a,b):
        center=self.ground['center'][0];small=self.boss['physical'];c=self.rules['transfer'];arena=self._cylinder_interval(a,b,center,self.rules['geometry']['arena_radius'])
        if arena is None:return False
        intervals=[q for q in(self._cylinder_interval(a,b,center,c['central_safe_radius']),self._cylinder_interval(a,b,small,c['small_safe_radius']))if q is not None]
        dx,dy=small[0]-center[0],small[1]-center[1];length=math.hypot(dx,dy);ux,uy=dx/length,dy/length;lo,hi=0.,1.
        for v,d,minimum,maximum in(((a[0]-center[0])*ux+(a[1]-center[1])*uy,(b[0]-a[0])*ux+(b[1]-a[1])*uy,0,length),(-(a[0]-center[0])*uy+(a[1]-center[1])*ux,-(b[0]-a[0])*uy+(b[1]-a[1])*ux,-c['radial_safe_corridor_half_width'],c['radial_safe_corridor_half_width']),(a[2]-center[2],b[2]-a[2],-self.rules['geometry']['height'],self.rules['geometry']['height'])):
            if d:l,h=sorted(((minimum-v)/d,(maximum-v)/d));lo=max(lo,l);hi=min(hi,h)
            elif not minimum<=v<=maximum:lo,hi=1,0;break
        if lo<=hi:intervals.append((lo,hi))
        cursor=arena[0]
        for lo,hi in sorted(intervals):
            if hi<cursor:continue
            if lo>cursor+1e-9:return True
            cursor=max(cursor,hi)
            if cursor>=arena[1]-1e-9:return False
        return cursor<arena[1]-1e-9
    def _blade_contacts(self,p):
        blade=self.blade;n=blade['node'];step=n['step'];start=blade['checked_at'];end=min(self.r.clock(),step['end_at']);times=[start,end];when=step['begin']
        for length in step['lengths']:
            when+=length/step['speed']
            if start<when<end:times.append(when)
        from native_dungeon_units import position
        hits=[];previous=blade['last_player'];span=max(1e-9,self.r.clock()-start)
        for ta,tb in zip(sorted(set(times)),sorted(set(times))[1:]):
            a=position(n,ta)[0];b=position(n,tb)[0]
            if self.central is not None and self.central['hp'][0]>0 and self.central['shielded']and self.central['actor']not in blade['hit']:
                interval=self._cylinder_interval(a,b,self.central['physical'],self.rules['blade']['center_hit_radius'])
                if interval:hits.append((ta+(tb-ta)*interval[0],self.central['actor']))
            if self.r.mall.actor not in blade['hit']and previous[3]==p[3]==a[3]:
                pa=tuple(previous[i]+(p[i]-previous[i])*(ta-start)/span for i in range(3))+(p[3],);pb=tuple(previous[i]+(p[i]-previous[i])*(tb-start)/span for i in range(3))+(p[3],)
                relative_a=tuple(a[i]-pa[i]for i in range(3))+(a[3],);relative_b=tuple(b[i]-pb[i]for i in range(3))+(b[3],)
                interval=self._cylinder_interval(relative_a,relative_b,(0,0,0,p[3]),self.rules['blade']['line_radius'])
                if interval:hits.append((ta+(tb-ta)*interval[0],self.r.mall.actor))
        return sorted(set(hits))
    def _blade_poll(self,p):
        blade=self.blade;contacts=self._blade_contacts(p)
        if contacts:
            at,actor=contacts[0]
            if actor==self.r.mall.actor:
                self._event('blade-contact');j=self._job('blade',0,source=self.boss['actor'],skill_id=112508,contact=(at,actor));return self._hit(j,p)
            self._event('blade-break:'+str(actor));self.central['shielded']=False;blade['hit'].add(actor);self.central['next_rain']=max(self.r.clock(),self.central['next_rain'])
            return self.r._notice('青梅之刃实际穿过中央幻象，护盾解除；立即集火。')
        n=blade['node'];now=self.r.clock()
        if now>=n['step']['end_at']:
            draft=copy.deepcopy(self.r.store.state);packets=self._retire(draft,[n['actor']]);self._event('blade-finished',draft);self._install([], [n['actor']]);self.blade=None;self.blades+=1;self.event=None;self.event_next=now;return packets
        blade['checked_at']=now;blade['last_player']=tuple(p)
        return []
    def _start_event(self):
        item=self.queue[0];self._event('threshold-open:'+str(item['threshold']));self.event=dict(item,stage='warning',opened=self.r.clock(),due=self.r.clock()+self.rules['transfer'if item['kind']=='transfer'else'blade']['warning_seconds']);self.queue.pop(0)
        return self.r._notice(('准备转向'+self.rules['geometry']['transfer_labels'][item['index']]+'端，2.4秒后转场。')if item['kind']=='transfer'else'青梅之刃点名：3秒后锁定实际位置；跑到中央幻象相对首领的另一侧，引直线刀穿过它。')
    def _event_poll(self,p):
        event=self.event
        if self.r.clock()<event['due']or self.pending is not None:return []
        if event['kind']=='transfer':
            q=self.ground['transfer'+str(event['index'])][0];paths=dict(boss=self._path(self.boss['physical'],q));radius=self.rules['transfer']['small_safe_radius']
            for i in range(8):a=math.tau*i/8;paths['boundary'+str(i)]=[(q[0]+radius*math.cos(a),q[1]+radius*math.sin(a),q[2],q[3])]
            if not self.central_spawned:paths['central']=[self.ground['center'][0]]
            self._request('transfer',paths)
        elif event['stage']=='warning':
            self._event('blade-lock');event['target']=tuple(p);event['origin']=self.boss['physical'];event['stage']='ground'
        elif event['stage']=='ground':
            a=event['origin'];p=event['target'];length=math.dist(a[:2],p[:2]);direction=((p[0]-a[0])/length,(p[1]-a[1])/length)if length else(1.,0.);end=(a[0]+direction[0]*self.rules['blade']['max_path'],a[1]+direction[1]*self.rules['blade']['max_path'],a[2],a[3]);self._request('blade',dict(blade=self._path(a,end)))
        return []

    def _change_phase(self):
        if self.phase_target > self.phase:
            self._event('phase:'+str(self.phase_target))
            self.phase = self.phase_target

    def _poll_support(self):
        if self.support is None or self.support['hp'][0] <= 0:
            self.hot = None
            self.support_capacity = self.support_until = 0
        if self.hot is None or self.r.clock() < self.hot['next']:
            return []
        rules = self.rules['offline_support']
        packets = self._heal(rules['hot_percent'], 'hot:'+str(self.support_epoch)+':'+str(self.hot['ticks']))
        self.hot['ticks'] += 1
        if self.hot['ticks'] == rules['hot_count']:
            self.hot = None
        else:
            self.hot['next'] = self.r.clock() + rules['hot_interval']
        return packets

    def poll_without_position(self):
        self._change_phase()
        return self._poll_support()

    def poll(self):
        if not self.active():return self.cleanup()
        r=self.r;sample=r._sample()
        if sample is None:return self.poll_without_position()
        p=sample[0];now=r.clock();packets=[]
        self._change_phase()
        if self.pending is not None:
            packets+=self._ground_poll()
            if packets:return packets
        if not self.ground:
            x,y=self.rules['geometry']['center_by_map'][self.mid];z,layer=self.boss['physical'][2:];paths=dict(center=[(x,y,z,layer)],support=[(x+250,y,z,layer)]);cx,cy=self.rules['geometry']['original_center']
            for i,(px,py)in enumerate(self.rules['geometry']['transfer_xy_original']):paths['transfer'+str(i)]=[(x+px-cx,y+py-cy,z,layer)]
            layout=resources()['original_bindings']['geometry']['full_relevant_layout']['11605'if self.challenge else'11604']['points']
            for iid in(23,25,27,28,29,30):
                a=next(v['attributes']for v in layout if v['attributes']['InstanceID']==str(iid));paths['instance'+str(iid)]=[(x+int(a['PosX'])-cx,y+int(a['PosY'])-cy,z,layer)]
            self._request('layout',paths);return packets
        packets+=self._poll_support()
        if packets:return packets
        for actor,n in tuple(self.nodes.items()):
            if n['hp'][0]<=0:
                continue
            if n['kind']=='tide'and not n['landed']and now>=n['land_due']:
                self._event('land:'+str(actor));n['landed']=True;n['landed_at']=now;n['next_mark']=now+self.rules['tide']['mark_first_after_landing'];packets+=r._notice('外围小怪已落地，可攻击；本体加伤层数开始计算。')
                return packets
        for jid,j in tuple(self.jobs.items()):
            source=self.boss if j['source']==self.boss['actor']else self.nodes[j['source']]
            if j['kind']in('basic','rain')and(source['hp'][0]<=0 or j['kind']=='basic'and(
                    self._controlled(source['actor'])or now<npc_shangshan_cast_until(source))):
                self._event(j['kind']+'-cancel:'+str(jid));self.jobs.pop(jid)
                return packets+self._cancel_cast(j)
            if now<j['due']and source['hp'][0]>0:continue
            if self.contacts(j['kind'],p,jid):return packets+self._hit(j,p)
            draft=copy.deepcopy(r.store.state)
            if j['kind']=='mark':packets+=self._retire(draft,[j['marker']])
            self._event('miss:'+str(jid),draft);self._resolved(jid)
            if packets:return packets
        if self.blade is not None:
            before=self.round;packets+=self._blade_poll(p)
            if self.round!=before:return packets
        if self.event is not None:packets+=self._event_poll(p)
        elif self.queue and now>=self.event_next:packets+=self._start_event()
        if packets:return packets
        busy=self.event is not None or bool(self.queue)or self.pending is not None
        if not busy and self.soul_unlocked and not self.soul_started:
            draft=copy.deepcopy(r.store.state);packets+=self._retire(draft,self.boundaries);self._event('soul-unlock',draft);self._install([],self.boundaries);self.boundaries=[];self.danger=False;self.soul_started=True;self.next_soul=now+self.rules['soul']['first_after_unlock']
            if packets:return packets
        if not busy and self.tide_unlocked and not self.tide_started:self._event('tide-unlock');self.tide_started=True;self.next_tide=now
        if self.pending is None and not busy:
            if now>=self.next_soul:self._request('soul',{str(i):[self.ground['instance'+str(i)][0]]for i in self.rules['soul']['layout_instances']})
            elif now>=self.next_tide:self._request('tide',dict(tide=[self.ground['instance'+str(self.rules['tide']['layout_instances'][self.tide_index])][0]]))
            else:
                source=next((n for n in self.nodes.values()if n['kind']=='tide'and n['hp'][0]>0 and n['landed']and now>=n['next_mark']),None)
                if source is not None:self._request('mark',dict(mark=[p]),source=source['actor'])
        if self.danger and now>=self.danger_after and now>=self.next_danger and self._danger_contact(self.last_player if self.last_player is not None else p,p):
            self._event('danger-contact');j=self._job('danger',0,source=self.boss['actor'],skill_id=112533,contact=True);return packets+self._hit(j,p)
        self.last_player=tuple(p)
        for n in [self.boss,*list(self.nodes.values())]:
            if n['hp'][0]<=0 or n is not self.boss and n['kind']not in('central','soul'):continue
            rain_due=self.next_rain if n is self.boss else n['next_rain'];basic_due=self.next_basic if n is self.boss else n['next_basic']
            if now>=rain_due and not(n is not self.boss and n['kind']=='central'and n['shielded'])and not any(j['source']==n['actor']and j['kind']=='rain'for j in self.jobs.values()):return packets+self._open_attack(n,'rain',p)
            if now>=max(basic_due,npc_shangshan_cast_until(n)) and not self._controlled(n['actor'])and not any(j['source']==n['actor']and j['kind']=='basic'for j in self.jobs.values()):return packets+self._open_attack(n,'basic',p)
        return packets
    def cleanup(self, *, send_leave=True):
        if self.closed:return []
        packets=[]
        for job in self.jobs.values():packets+=self._cancel_cast(job)
        self.closed=True;self.pending=None;self.jobs={};self.queue=[];self.event=None;self.blade=None;self.hot=None;self.support_capacity=0;self.support_until=0
        if send_leave:packets.extend(build_npc_leave(actor) for actor,node in self.nodes.items() if node['visible'])
        for actor,node in self.nodes.items():
            node['visible']=False;node['step']=None
            if self.r.dungeon_units.get(actor) is node:self.r.dungeon_units.pop(actor)
        self.support=None;self.central=None;self.boundaries=[];self.danger=False
        return packets
