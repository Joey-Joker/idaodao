"""曲无忆：真实半场、双子锁血、四象踩阵与斗转引球。"""
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
import copy
import hashlib
import json
import math
import time
import uuid

from npc_protocol import NpcSpawn, build_npc_spawn, build_npc_leave
from native_dungeon_packets import build_unit_powers, build_unit_dead, build_npc_stop, build_npc_walk_speed, _npc_ground_path
from native_dungeon_hazard import HazardHit
from native_buff_protocol import build_buff_add, build_buff_remove
from native_zhenwu_visual_resources import npc_shangshan_cast_until
from native_dungeon_cast_visuals import CastVisuals


@lru_cache(maxsize=1)
def resources():
    data=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/quwuyi.json').read_bytes())
    if data['schema']!='offline-document-quwuyi-v1':raise ValueError('曲无忆机制数据版本不符')
    return data


@dataclass(frozen=True)
class QuwuyiHit(HazardHit):
    kind:str='boundary'
    job_id:int=0

    @property
    def receipt(self):return f'quwuyi:{self.controller.token}:{self.kind}:{self.serial}'

    def speed_override(self):
        if self.kind!='slow':return None
        from native_dungeon_speed import prepare_override
        return prepare_override(self.controller.r,1,self.receipt)

    def validate(self):
        m=self.controller
        if m.r.document_mechanics is not m or not m.active()or m.serial!=self.serial:raise ValueError('曲无忆来袭来源已变化')
        if not self.actors or self.actors!=m.contacts(self.kind,self.position,self.job_id):raise ValueError('曲无忆来袭范围或时点已变化')
        if self.source is None or self.source['hp'][0]<=0 or self.source['actor']!=m.jobs[self.job_id]['source']:raise ValueError('曲无忆来袭单位已变化')

    def quote(self,defender,*,incoming,incoming_modifiers=None):
        self.validate();m=self.controller;r=m.r
        if self.kind in('basic','clone_basic'):
            from native_dungeon_damage import quote_npc_attack,POLICY
            data=r._npc_data();node=copy.deepcopy(data['nodes'][str(self.skill_id)])
            node['selection'].update(distanceMin=0,distanceMax=100000,range=100000)
            if self.kind=='basic':node['fields']['m_fLifeDamageFactor']*=m.damage_factor
            plan=quote_npc_attack(self.skill_id,r._npc(self.source),defender,policy=POLICY,rng=r.rng,catalog_data=dict(data,nodes={**data['nodes'],str(self.skill_id):node}),aggregate_combo=False,incoming=incoming,incoming_modifiers=incoming_modifiers)
            plan.update(environmental=False,document_receipt=self.receipt,hazard_actors=self.actors)
            return plan
        plan=HazardHit.quote(self,defender,incoming=incoming,incoming_modifiers=None)
        plan['notes']=['曲无忆明确离线数值的分界/四象/斗转伤害；保留实际职业防御、控制与复活。']
        return plan

    def committed(self):
        m=self.controller
        if self.receipt not in m.r.context['casts']:raise ValueError('曲无忆来袭尚未提交')
        m.serial+=1;m.round+=1
        m._resolved(self.kind,self.job_id)


class Quwuyi:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.mid=str(runtime.context['map_id'])
        self.spec=resources()['encounters'][self.mid];self.rules=resources()['rules'];self.challenge=self.mid=='11603'
        self.boss['visible']=True;self.token=uuid.uuid4().hex;self.round=0;self.serial=1
        self.phase=0;self.phase_target=0;self.rotate_started=None;self.ball_unlocked=False
        self.closed=False;self.failed=False;self.started=None;self.pending=None;self.query_serial=0;self.retry=0
        self.ground={};self.nodes={};self.clone=None;self.star_arrays={};self.ball_arrays={};self.ball=None;self.line_markers=[]
        self.next_line=math.inf;self.line_mark_angle=0.;self.line_route=None;self.line_retry=0
        self.identity='normal';self.locked=False;self.enraged=False;self.wrong_order=False;self.damage_factor=1.
        self.slow=0;self.slow_until=0;self.next_boundary=math.inf
        self.next_basic=math.inf;self.next_clone_basic=math.inf;self.next_element=math.inf;self.next_ball=math.inf
        self.element=None;self.element_cycles=0;self.element_clears=0;self.next_effect=math.inf
        self.ball_cast=None;self.ball_cycles=0;self.ball_results=[];self.jobs={};self.job_serial=0;self.history=[]
        self.cast_visuals=CastVisuals()

    def active(self):return not self.closed and not self.failed and self.r.active()and self.r.boss is self.boss and self.boss['hp'][0]>0 and self.r.store.state.powers[0][0]>0
    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):return None
    def block(self,job,position,plan):return None
    def accepted(self,key,cast):return []
    def action_committed(self):return []

    def _near(self,p,q,radius):return p[3]==q[3]and abs(p[2]-q[2])<=300 and math.dist(p[:2],q[:2])<=radius

    def _controlled(self):
        e=getattr(self.r.c.active[0],'entry_skills',None)
        return bool(e and e.controlled(self.r.mall.actor))or self.r.clock()<self.r.document_control.stagger_until

    def speed_frame(self,slow=None):
        value=self.slow if slow is None else slow;r=self.r
        return dict(token=self.token,scope=(r.mall.actor,r.context['map_id'],r.scene,r.instance),boss=id(self.boss),slow=value,multiplier=.5 if value else 1.)

    def _event(self,tag,draft=None,*,slow_after=None):
        r=self.r
        if draft is None:draft=copy.deepcopy(r.store.state)
        receipt=f'quwuyi:{self.token}:{self.round}:{tag}'
        if receipt in r.context['casts']:raise ValueError('曲无忆事件重复提交')
        draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:]
        e=getattr(r.c.active[0],'entry_skills',None);speed=None
        if slow_after is not None and e is not None:
            from native_dungeon_speed import prepare_override
            from native_career_speed_runtime import prepare
            scope=(r.mall.actor,r.context['map_id'],r.scene,r.instance);proposed=e.fresh_state(scope)
            speed=prepare(r,e,proposed,dict(scope=scope,position=r._sample()[0],now=r.clock()),draft,document_override=prepare_override(r,slow_after,receipt))
        def after():
            if slow_after is not None:self.slow=slow_after
            from native_career_speed_owner import Speed
            if isinstance(speed,Speed)and e.state is None:e.state=proposed;e.scope=scope
        r._commit(draft,after_store=after);self.round+=1
        if e is not None and speed is not None:
            from native_career_speed_runtime import installed
            return installed(r,e,speed,())[0]
        return []

    def store_committed(self):
        if self.closed:return
        ctx=self.r.context;key=str(self.boss['actor'])
        if key not in ctx['hp']:return
        hp,maximum=ctx['hp'][key]
        if hp<=0:self.jobs={};self.element=None;self.ball_cast=None;return
        if hp==1:self.locked=True
        values=[(hp,maximum)]
        if self.clone is not None:
            values.append(tuple(ctx['hp'][str(self.clone['actor'])]))
            if self.clone['actor']in ctx['dead']and values[-1][0]==0 and not self.locked:self.enraged=True;self.wrong_order=True;self.damage_factor=self.rules['twins']['enrage_multiplier']
        if any(h*100<=m*self.rules['phases']['p2_percent']for h,m in values):self.phase_target=1
        if self.challenge and any(h*100<=m*self.rules['phases']['ball_percent']for h,m in values):self.ball_unlocked=True

    def prepare_death(self,draft,node):
        if node is not self.boss:return
        ctx=draft.travel['instance'];aux=set(self.nodes)
        for actor in aux:ctx['hp'].pop(str(actor),None)
        ctx['dead']=[actor for actor in ctx['dead']if actor not in aux]

    def angle(self,now=None):
        if self.rotate_started is None:return 0.
        return -2*math.pi*max(0,(self.r.clock()if now is None else now)-self.rotate_started)/self.rules['geometry']['rotation_period']

    def side(self,p,now=None):
        x,y=self.rules['geometry']['center_xy'];a=self.angle(now)
        distance=(p[1]-y)*math.cos(a)-(p[0]-x)*math.sin(a)
        return 'star'if distance>1e-7 else'normal'

    def target_allowed(self,node,*,fresh=False):
        if not self.active()or self.started is None or node not in(self.boss,self.clone)or not node['visible']or node['hp'][0]<=0:return False
        if fresh:
            sample=self.r.terrain.player_sample(self.r.scene,self.r.mall.actor,self.r.context['map_id'])
            if sample is None:return False
            p=tuple(sample['physical_position'])+(sample['position'][3],)
        else:
            sample=self.r._sample()
            if sample is None:return False
            p=sample[0]
        q=node['physical']
        return p[3]==q[3]and abs(p[2]-q[2])<=300 and self.identity==self.side(p)==self.side(q)

    def project(self,c):
        if not self.active()or 'quwuyi-document'in c.adapter_notes:return c
        if c.actor_id==self.boss['actor']:node=self.boss
        elif c.actor_id in self.nodes:node=self.nodes[c.actor_id]
        else:return c
        changes=dict(enemy=self.target_allowed(node),visible=node['visible'])
        if node is self.boss:changes['hp_floor']=min(1,c.hp)
        elif node is self.clone:changes['position']=node['physical']
        else:changes.update(enemy=False,hp_floor=c.hp,position=self._position(node,self.r.clock())[0])
        return replace(c,adapter_notes=(*c.adapter_notes,'quwuyi-document'),**changes)

    def eligible_finisher(self,projection,*,fresh=False):
        from native_career_drinking_owner import DrinkingPlan,validate_plan
        if type(projection)is not DrinkingPlan:return False
        validate_plan(projection)
        if not self.active()or not self.locked or self.clone is None or not self.target_allowed(self.boss,fresh=fresh):return False
        ctx=self.r.context;p=projection;o=p.original
        return bool(p.stage_eligible and p.force_crit and o.caster.actor_id==self.r.mall.actor and o.target.actor_id==self.boss['actor']and o.target.hp==1 and ctx['hp'][str(self.boss['actor'])][0]==1 and ctx['hp'][str(self.clone['actor'])][0]==0 and self.clone['actor']in ctx['dead']and p.scope==(self.r.mall.actor,ctx['map_id'],self.r.scene,self.r.instance))

    def _node(self,kind,key,physical,wire,template,**extra):
        original=template
        if kind!='clone':template=self.rules['ball']['marker_template_id']
        attrs=self.spec['npcs'][str(template)]['attributes'];source=self.spec['npcs'][str(original)]['attributes']
        hp=int(source['nMAX_HP']);dp=int(source['nMAX_DINGLI'])if kind=='clone'else 0
        actor=(2<<48)|int.from_bytes(hashlib.sha256(f'{self.token}:{key}'.encode()).digest()[:6],'big')
        name='星相蜃影'if kind=='clone'else extra.pop('name')
        row=dict(boss_id=3,template_id=template,name=name,level=int(attrs['nLevel']),max_hp=hp,skills=[],original_definition=dict(attributes=attrs),position=dict(x=wire[0],y=wire[1],z=wire[2],layer=wire[3]))
        node=dict(actor=actor,row=row,hp=(hp,hp),dingli=(dp,dp),kind=kind,source_template=original,physical=physical,wire=wire,step=None,visible=kind in('clone','ball'),enemy=kind=='clone',service=kind!='clone',aggro=False,phase=0,next_attack=math.inf,skill_ready={},skill_index=0,last_move=0,target_is_boss=False,owned_facing_radians=0.,owned_facing_verified=True,owned_facing_origin='曲无忆原阵点与核验地形')
        if kind=='clone':row['original_definition']['attributes']=source
        node.update(extra);return node

    def _spawn(self,node):
        a=node['row']['original_definition']['attributes'];w=node['wire'];friend=not node['enemy']
        return build_npc_spawn(NpcSpawn(node['actor'],node['row']['template_id'],*w[:3],layer=w[3],name=node['row']['name'],level=node['row']['level'],hp=node['hp'],camp=0 if friend else int(a['dwGang']),nature=0 if friend else int(a['dwAttitude'])))

    def _path(self,start,end):
        count=max(4,math.ceil(math.dist(start[:2],end[:2])/300))
        return [tuple(start[j]+(end[j]-start[j])*i/count for j in range(3))+(start[3],)for i in range(count+1)]

    def _request(self,kind,paths,**extra):
        if self.pending is not None or self.r.clock()<(self.line_retry if kind=='line-route'else self.retry):return
        points=[];layout=[]
        for owner,path in paths.items():
            for i,p in enumerate(path):
                points.append(dict(key=f'quwuyi:{self.token}:{self.query_serial}:{owner}:{i}',x=round(p[0]),y=round(p[1]),layer=p[3]));layout.append((owner,i))
        ticket=self.r.terrain.request(self.r.scene,self.r.mall.actor,self.r.context['map_id'],points,self.boss['wire'][2])
        if ticket:self.pending=dict(kind=kind,paths=paths,points=points,layout=layout,ticket=ticket,answer=None,deadline=self.r.clock()+2,extra=extra);self.query_serial+=1
        elif kind=='line-route':self.line_retry=self.r.clock()+1
        else:self.retry=self.r.clock()+1

    def _step(self,node,path,wires,speed,*,duration=None):
        lengths=[math.dist(a[:3],b[:3])for a,b in zip(path,path[1:])];now=self.r.clock()
        packet_speed=max(1,round(speed))
        direction=math.atan2(path[-1][1]-path[0][1],path[-1][0]-path[0][0])
        packets=[build_npc_walk_speed(node['actor'],packet_speed),_npc_ground_path(node['actor'],wires,direction,speed=packet_speed)]
        node['step']=dict(begin=now,end_at=now+(sum(lengths)/speed if duration is None else duration),path=path,wires=wires,lengths=lengths,speed=speed)
        return packets

    def _position(self,node,when):
        step=node['step']
        if step is None:return node['physical'],node['wire']
        left=max(0,(when-step['begin'])*step['speed'])
        for i,length in enumerate(step['lengths']):
            if length and left<=length:
                ratio=left/length;a,b=step['path'][i:i+2];u,v=step['wires'][i:i+2]
                return tuple(a[j]+ratio*(b[j]-a[j])for j in range(3))+(a[3],),tuple(round(u[j]+ratio*(v[j]-u[j]))for j in range(3))+(u[3],)
            left-=length
        return step['path'][-1],step['wires'][-1]

    def _ground_poll(self):
        q=self.pending;r=self.r;now=r.clock()
        if q['answer']is None:q['answer']=r.terrain.take(q['ticket'])
        answer=q['answer']
        if answer is None and now<q['deadline']:return []
        rows={v['key']:v for v in(answer or{}).get('points',())if v.get('ok')};valid=answer is not None and now<=q['deadline']and answer.get('scene')==r.scene
        paths={};wires={};height={}
        for point,(owner,i)in zip(q['points'],q['layout']):
            v=rows.get(point['key'])
            if v is None or(v['x'],v['y'],v.get('layer'))!=(point['x'],point['y'],point['layer'])or not all(type(v.get(k))in(int,float)and math.isfinite(v[k])for k in('physical_z','wire_z')):valid=False;break
            if abs(v['physical_z']-height.get(owner,q['paths'][owner][0][2]))>80:valid=False;break
            height[owner]=v['physical_z'];paths.setdefault(owner,[]).append((point['x'],point['y'],v['physical_z'],point['layer']));wires.setdefault(owner,[]).append((point['x'],point['y'],round(v['wire_z']),point['layer']))
        if not valid:
            self.pending=None
            if q['kind']=='line-route':self.line_retry=now+1
            else:self.retry=now+1
            return []
        kind=q['kind'];packets=[]
        if kind=='layout':
            clone=self._node('clone','clone',paths['clone'][-1],wires['clone'][-1],self.rules['twins']['templates'][self.mid])
            created=[clone];stars={};arrays={};markers=[]
            for i in range(2):
                key=f'line:{i}';node=self._node('line_marker',key,paths[key][0],wires[key][0],self.rules['ball']['marker_template_id'],name=f'分界端{i+1}[离线]',visible=True);created.append(node);markers.append(node)
            for element,conf in self.rules['elements']['bindings'].items():
                stars[element]=[]
                for i,point in enumerate(conf['star_points']):
                    key=f'star:{element}:{i}';name=self.spec['npcs'][str(point['template_id'])]['attributes']['szName']
                    node=self._node('star_array',key,paths[key][0],wires[key][0],point['template_id'],name=f'{conf["name"]}·{name}[离线阵]',element=element);created.append(node);stars[element].append(node)
                key='array:'+element
                node=self._node('ball_array',key,paths[key][0],wires[key][0],conf['array_template'],name=f'斗转·{conf["color"]}{conf["name"]}阵',element=element);created.append(node);arrays[element]=node
            draft=copy.deepcopy(r.store.state)
            for node in created:draft.travel['instance']['hp'][str(node['actor'])]=list(node['hp'])
            packets+=self._event('layout',draft);now=r.clock()
            self.ground={key:(path[-1],wires[key][-1])for key,path in paths.items()};self.clone=clone;self.star_arrays=stars;self.ball_arrays=arrays;self.line_markers=markers;self.line_mark_angle=0.
            for node in created:self.nodes[node['actor']]=node;r.dungeon_units[node['actor']]=node
            self.boss.update(physical=paths['body'][-1],wire=wires['body'][-1],step=None)
            self.started=now;self.next_basic=now+self.rules['basic']['first'];self.next_clone_basic=self.next_basic+3;self.next_boundary=now+1
            packets += [build_npc_stop(self.boss['actor'],self.boss['wire'],0.),self._spawn(clone),*(self._spawn(n)for n in markers)]
            packets += r._notice('曲无忆：南普通、北星辉。场中250厘米内手动切身份，错半场每秒损3%气血；先压本体至锁血濒死，再击杀蜃影，最后用真实饮血收尾。')
        elif kind=='line-route':
            packets+=self._event('line-route');self.line_route=(paths['circle'],wires['circle'])
        elif kind=='ball':
            if self.ball_cast is None:self.pending=None;return []
            element=self.ball_cast['element'];conf=self.rules['elements']['bindings'][element]
            node=self._node('ball',f'ball:{self.ball_cycles}',paths['ball'][0],wires['ball'][0],conf['ball_template'],name=f'{conf["color"]}球→{conf["name"]}阵',element=element)
            draft=copy.deepcopy(r.store.state);draft.travel['instance']['hp'][str(node['actor'])]=list(node['hp'])
            packets+=self._event('ball-spawn',draft);now=r.clock()
            node.update(expires=now+self.rules['ball']['lifetime'],next_move=now,checked_at=now,buff_id=conf['ball_buff'],buff_instance=self.ball_cycles+1)
            self.nodes[node['actor']]=node;r.dungeon_units[node['actor']]=node;self.ball=node;self.ball_cycles+=1;self.ball_cast=None;self.next_ball=now+self.rules['ball']['interval']
            packets += [self._spawn(node),build_buff_add(node['actor'],node['buff_id'],self.boss['actor'],node['buff_instance'],int(self.rules['ball']['lifetime']*1000))]
            packets+=r._notice(f'斗转球已出现：{conf["color"]}色，20秒内引至{conf["name"]}阵；普通攻击无效。')
        elif kind=='ball-move':
            node=self.ball
            if node is not None and node['actor']==q['extra']['actor']and node['visible']and now<node['expires']:
                contact=self._ball_contact(node,now)
                if contact is not None:return self._finish_ball('correct'if contact[1]==node['element']else'wrong',contact)
                packets+=self._event('ball-path');packets+=self._step(node,paths['ball'],wires['ball'],self.rules['ball']['speed']);node['next_move']=max(node['step']['end_at'],r.clock()+self.rules['ball']['move_interval']);node['checked_at']=r.clock()
        self.pending=None;return packets

    def _job(self,kind,warning,**extra):
        self.job_serial+=1;now=self.r.clock();job=dict(id=self.job_serial,kind=kind,opened=now,due=now+warning);job.update(extra);self.jobs[job['id']]=job;return job

    def contacts(self,kind,p,job_id=0):
        job=self.jobs.get(job_id)
        if job is None or job['kind']!=kind or self.r.clock()<job['due']:return ()
        source=job['source']
        if kind=='boundary':return(source,)if self.identity!=self.side(p)and self._near(p,self.ground['center'][0],self.rules['geometry']['arena_radius'])else()
        if kind in('burn','slow','white'):
            return(source,)if self.element is not None and self.element['id']==job['element_id']and self.element['applied']and self._near(p,self.ground['center'][0],self.rules['geometry']['arena_radius'])else()
        if kind in('ball_wrong','ball_timeout'):return(source,)if self._near(p,self.ground['center'][0],self.rules['geometry']['arena_radius'])else()
        if kind=='lightning':return(source,)if self.element is not None and self.element['id']==job['element_id']and self._near(p,job['origin'],self.rules['elements']['lightning_radius'])else()
        node=self.boss if kind=='basic'else self.clone
        if node is None or not node['visible']or node['hp'][0]<=0 or self.r.clock()<npc_shangshan_cast_until(node)or self.identity!=self.side(p)or self.side(p)!=self.side(node['physical']):return()
        origin=job['origin'];dx,dy=p[0]-origin[0],p[1]-origin[1];distance=math.hypot(dx,dy)
        forward=dx*math.cos(job['direction'])+dy*math.sin(job['direction'])
        return(source,)if p[3]==origin[3]and abs(p[2]-origin[2])<=300 and distance<=job['length']and(distance==0 or forward/distance>=math.cos(math.radians(self.rules['basic']['angle']/2)))else()

    def _hit(self,kind,p,job_id=0):
        actors=self.contacts(kind,p,job_id)
        if not actors:return []
        job=self.jobs[job_id];skill=self.rules['basic']['skill_id']if kind in('basic','clone_basic')else self.rules['elements']['bindings'][dict(burn='zhuque',slow='xuanwu',white='baihu',lightning='qinglong')[kind]]['skill_id']if kind in('burn','slow','white','lightning')else 109503 if kind.startswith('ball_')else 109401
        damage=math.ceil(self.r.store.state.powers[0][1]*job['percent']/100)
        packets=self.r._attack(p,environment=QuwuyiHit(self,self.serial,actors,tuple(p),damage,skill_id=skill,source_actor=job['source'],ordinary_skill=skill if kind in('basic','clone_basic')else 0,kind=kind,job_id=job_id))
        if job_id not in self.jobs:packets.extend(self.cast_visuals.end(job_id,0x400))
        return packets

    def _resolved(self,kind,job_id,hit=True):
        self.jobs.pop(job_id);now=self.r.clock();self.history.append(dict(kind=kind,at=now,job_id=job_id))
        if kind=='boundary':self.next_boundary=now+self.rules['identity']['wrong_side_interval']
        elif kind=='burn':self.next_effect=now+self.rules['elements']['burn_interval']
        elif kind=='lightning':self.next_effect=now+self.rules['elements']['lightning_interval']
        elif kind=='slow'and hit:self.slow=1;self.slow_until=now+self.rules['elements']['slow_duration']

    def _clear_element(self,reason):
        current=self.element
        if current is None:return []
        packets=self._event('element-'+reason,slow_after=0 if self.slow else None)
        for node in self.star_arrays[current['element']]:
            if node['visible']:packets.append(build_npc_leave(node['actor']));node['visible']=False
        self.jobs={k:j for k,j in self.jobs.items()if j.get('element_id')!=current['id']}
        self.element=None;self.next_effect=math.inf;self.slow_until=0
        control=self.r.document_control
        if control.actor==self.boss['actor']and control.label=='曲无忆白虎束缚':control.stagger_until=0
        if reason=='cleared':self.element_clears+=1
        self.history.append(dict(kind='element-'+reason,element=current['element'],at=self.r.clock()))
        return packets+self.r._notice('星辉踩阵成功，当前四象已消除。'if reason=='cleared'else'本轮四象结束。')

    def _array_contact(self,start,end,center,radius):
        if len({start[3],end[3],center[3]})!=1:return None
        a=[start[i]-center[i]for i in range(3)];delta=[end[i]-start[i]for i in range(3)]
        quadratic=delta[0]**2+delta[1]**2;linear=2*(a[0]*delta[0]+a[1]*delta[1]);constant=a[0]**2+a[1]**2-radius**2;low,high=0.,1.
        if quadratic:
            discriminant=linear**2-4*quadratic*constant
            if discriminant<0:return None
            root=math.sqrt(discriminant);low=max(low,(-linear-root)/(2*quadratic));high=min(high,(-linear+root)/(2*quadratic))
        elif constant>0:return None
        if delta[2]:
            zlo,zhi=sorted(((-300-a[2])/delta[2],(300-a[2])/delta[2]));low=max(low,zlo);high=min(high,zhi)
        elif abs(a[2])>300:return None
        return low if low<=high else None

    def _ball_contact(self,node,now):
        end=min(now,node['expires']);begin=node['checked_at'];step=node['step'];times=[begin,end]
        if step is not None:
            at=step['begin']
            for length in step['lengths']:
                at+=length/step['speed']
                if begin<at<end:times.append(at)
        times=sorted(set(times));best=None
        for a,b in zip(times,times[1:]):
            start=self._position(node,a)[0];stop=self._position(node,b)[0]
            for key,array in self.ball_arrays.items():
                f=self._array_contact(start,stop,array['physical'],self.rules['ball']['array_radius'])
                if f is not None:
                    candidate=(a+(b-a)*f,key)
                    if best is None or candidate<best:best=candidate
        return best

    def _finish_ball(self,result,contact=None):
        node=self.ball;draft=copy.deepcopy(self.r.store.state);ctx=draft.travel['instance']
        ctx['hp'][str(node['actor'])]=[0,node['hp'][1]];ctx['dead'].append(node['actor'])
        packets=self._event('ball-'+result,draft);node.update(hp=(0,node['hp'][1]),visible=False,step=None)
        self.ball_results.append(dict(result=result,element=node['element'],contact=contact,at=self.r.clock(),actor=node['actor']))
        self.ball=None
        if self.pending is not None and self.pending['kind']=='ball-move':self.pending=None
        packets += [build_buff_remove(node['actor'],node['buff_id'],node['buff_instance']),build_unit_dead(node['actor'],timestamp=int(time.time())),build_npc_leave(node['actor'])]
        if result!='correct':self._job('ball_'+result,0,percent=self.rules['ball'][result+'_percent'],source=self.boss['actor'])
        return packets+self.r._notice('斗转引球成功。'if result=='correct'else'斗转球进入错阵，全场冲击！'if result=='wrong'else'斗转球超时自爆！')

    def state(self):
        if not self.active()or self.started is None:return None
        sample=self.r._sample()
        if sample is None:return None
        p=sample[0];now=self.r.clock();near=self._near(p,self.ground['center'][0],self.rules['geometry']['switch_radius'])and not self._controlled()
        text=f'P{self.phase+1}；身份{"星辉"if self.identity=="star"else"普通"}，当前半场{"星辉"if self.side(p)=="star"else"普通"}；本体'+('锁血濒死（1HP，文档0血语义）'if self.locked and self.boss['hp'][0]==1 else str(self.boss['hp'][0]))+'；蜃影'+('已击败'if self.clone['hp'][0]<=0 else str(self.clone['hp'][0]))+'。'
        if self.enraged:text+=' 蜃影先死，本体持续狂暴×2。'
        if self.phase:text+=f' 分界线每120秒顺时针一周，当前角{math.degrees(self.angle())%360:.0f}°；两端人形为离线分界标记。'
        if self.line_route is None:text+=' 分界标记地形待核，端点暂未跟随旋转；实际半场判定继续。'
        if self.element is not None:
            e=self.element;conf=self.rules['elements']['bindings'][e['element']]
            text+=f' {conf["name"]}'+(f'预警{max(0,e["due"]-now):.1f}秒'if not e['applied']else f'持续余{max(0,e["expires"]-now):.1f}秒')+'；星辉身份踩亮起的七星阵任一点可消除。'
        if self.ball is not None:
            conf=self.rules['elements']['bindings'][self.ball['element']];text+=f' 斗转球{conf["color"]}色→{conf["name"]}阵，余{max(0,self.ball["expires"]-now):.1f}秒。'
        if self.locked and self.clone['hp'][0]==0:text+=' 返回本体同侧后，以真实饮血技能终结。'
        return dict(token=self.token,round=self.round,title='曲无忆 · 星相分界',text=text,operations=[dict(id='identity:'+value,label='切换为'+label+'身份（场中250厘米）',enabled=bool(near and self.identity!=value))for value,label in(('normal','普通'),('star','星辉'))])

    def interact(self,operation,token,round_id,command_id):
        view=self.state()
        if view is None or token!=self.token or type(round_id)is not int or round_id!=self.round or not any(o['id']==operation and o['enabled']for o in view['operations']):raise ValueError('曲无忆身份交互位置、时机或代次已变化')
        packets=self._event('identity:'+command_id);self.identity=operation.split(':')[1]
        return packets+self.r._notice('身份已手动切换为'+('星辉'if self.identity=='star'else'普通')+'；按当前分界走位，错半场仍会持续掉血。')

    def poll(self):
        if not self.active():return self.cleanup()
        r=self.r;sample=r._sample()
        if sample is None:return []
        p=sample[0];now=r.clock();packets=[]
        if self.pending is not None:packets+=self._ground_poll();now=r.clock()
        if packets:return packets
        if not self.ground:
            z,layer=self.boss['physical'][2:];conf=self.rules['geometry'];at=lambda xy:(*xy,z,layer)
            paths=dict(center=[at(conf['center_xy'])],body=self._path(self.boss['physical'],at(conf['body_xy'])),clone=self._path(at([99022,267087]),at(conf['clone_xy'])))
            for i in range(2):paths[f'line:{i}']=[at([conf['center_xy'][0]+(-1 if i else 1)*conf['line_marker_radius'],conf['center_xy'][1]])]
            for element,binding in self.rules['elements']['bindings'].items():
                for i,point in enumerate(binding['star_points']):paths[f'star:{element}:{i}']=[at(point['xy'])]
                paths['array:'+element]=[at(binding['ball_array_xy'])]
            self._request('layout',paths);return packets
        if self.phase<self.phase_target:
            packets+=self._event('phase2');self.phase=1;self.rotate_started=r.clock();now=r.clock();self.next_line=now;self.next_element=now+self.rules['elements']['first'];packets+=r._notice('任一双子达到50%：分界线开始顺时针匀速旋转，按实际所在半场输出；12秒后首轮四象。')
        if self.ball_unlocked and math.isinf(self.next_ball):
            packets+=self._event('ball-unlock');now=r.clock();self.next_ball=now+self.rules['ball']['first']
            for node in self.ball_arrays.values():node['visible']=True;packets.append(self._spawn(node))
        if self.slow and now>=self.slow_until:packets+=self._event('slow-expired',slow_after=0);self.slow_until=0;now=r.clock()
        if self.element is not None:
            e=self.element;conf=self.rules['elements'];stars=self.star_arrays[e['element']]
            if self.identity=='star'and any(self._near(p,n['physical'],conf['array_radius'])for n in stars):packets+=self._clear_element('cleared');now=r.clock()
            elif e['applied']and now>=e['expires']:packets+=self._clear_element('expired');now=r.clock()
            elif not e['applied']and now>=e['due']:
                packets+=self._event('element-active');now=r.clock();e.update(applied=True,expires=now+conf['duration']);self.next_effect=now
                if e['element']in('xuanwu','baihu'):self._job('slow'if e['element']=='xuanwu'else'white',0,percent=0,source=self.boss['actor'],element_id=e['id'])
            if self.element is not None and e['applied']and now>=self.next_effect and not any(j.get('element_id')==e['id']for j in self.jobs.values()):
                if e['element']=='zhuque':
                    packets+=self._event('burn-open');self._job('burn',0,percent=conf['burn_percent'],source=self.boss['actor'],element_id=e['id'])
                elif e['element']=='qinglong':
                    packets+=self._event('lightning-open');self._job('lightning',conf['lightning_warning'],percent=conf['lightning_percent'],source=self.boss['actor'],element_id=e['id'],origin=tuple(p));packets+=r._notice('青龙落雷锁定脚下，1.5秒后落下；离开250厘米范围。')
        if self.ball is not None:
            node=self.ball;contact=self._ball_contact(node,now)
            if contact is not None:packets+=self._finish_ball('correct'if contact[1]==node['element']else'wrong',contact)
            elif now>=node['expires']:packets+=self._finish_ball('timeout')
            else:
                node.update(physical=self._position(node,now)[0],wire=self._position(node,now)[1],checked_at=now)
                if now>=node['next_move']and self.pending is None:
                    start=node['physical'];distance=math.dist(start[:2],p[:2]);reach=self.rules['ball']['speed']*self.rules['ball']['move_interval'];ratio=min(1,reach/distance)if distance else 0
                    end=tuple(start[i]+(p[i]-start[i])*ratio for i in range(3))+(start[3],)
                    if p[3]==start[3]and abs(p[2]-start[2])<=300:self._request('ball-move',dict(ball=self._path(start,end)),actor=node['actor'])
        if now>=self.next_boundary and not any(j['kind']=='boundary'for j in self.jobs.values()):
            packets+=self._event('boundary-open');self._job('boundary',0,percent=self.rules['identity']['wrong_side_percent'],source=self.boss['actor'])
        for jid,job in tuple(self.jobs.items()):
            if job['kind'] in ('basic','clone_basic'):
                node=self.boss if job['kind']=='basic'else self.clone
                if now<npc_shangshan_cast_until(node):
                    packets+=self._event('basic-cancel:'+str(jid));self.jobs.pop(jid)
                    packets.extend(self.cast_visuals.end(jid,0x200))
                    return packets
            if now<job['due']:continue
            if self.contacts(job['kind'],p,jid):return packets+self._hit(job['kind'],p,jid)
            packets+=self._event('miss:'+str(jid));self._resolved(job['kind'],jid,hit=False);now=r.clock()
            packets.extend(self.cast_visuals.end(jid,0x400))
        if self.phase>=1 and self.element is None and now>=self.next_element and self.ball_cast is None:
            conf=self.rules['elements'];element=conf['order'][self.element_cycles%len(conf['order'])]
            packets+=self._event('element-warning');now=r.clock();self.element_cycles+=1
            self.element=dict(id=self.element_cycles,element=element,opened=now,due=now+conf['windup'],expires=math.inf,applied=False);self.next_element=now+conf['interval']
            for node in self.star_arrays[element]:node['visible']=True;packets.append(self._spawn(node))
            label=conf['bindings'][element]['name'];packets+=r._notice(f'{label}之力3秒后生效；星辉身份可立即踩亮起的{label}阵提前消除。')
        if self.ball_unlocked and self.ball is None and self.ball_cast is None and now>=self.next_ball:
            order=self.rules['elements']['order'];element=order[self.ball_cycles%4]
            packets+=self._event('ball-warning');now=r.clock();self.ball_cast=dict(element=element,due=now+self.rules['ball']['windup']);packets+=r._notice('斗转星移：3秒后中央出现一个能量球，按球颜色引到对应阵。')
        if self.ball_cast is not None and now>=self.ball_cast['due']:self._request('ball',dict(ball=[self.ground['center'][0]]))
        if self.line_route is None and self.ball is None and self.ball_cast is None:
            center=self.ground['center'][0];count=self.rules['geometry']['line_ground_segments'];radius=self.rules['geometry']['line_marker_radius']
            circle=[(center[0]+radius*math.cos(-i*2*math.pi/count),center[1]+radius*math.sin(-i*2*math.pi/count),center[2],center[3])for i in range(count+1)]
            self._request('line-route',dict(circle=circle))
        if self.phase and self.line_route is not None and now>=self.next_line:
            packets+=self._event('line-rotate');now=r.clock()
            count=self.rules['geometry']['line_ground_segments'];segment=self.rules['geometry']['rotation_period']/count;progress=(now-self.rotate_started)/segment;index=math.floor(progress);fraction=progress-index;duration=(1-fraction)*segment
            route,wires=self.line_route
            for i,node in enumerate(self.line_markers):
                slot=(index+i*(count//2))%count;a,b=route[slot:slot+2];u,v=wires[slot:slot+2]
                start=tuple(a[j]+fraction*(b[j]-a[j])for j in range(3))+(a[3],);wire=tuple(round(u[j]+fraction*(v[j]-u[j]))for j in range(3))+(u[3],)
                node.update(physical=start,wire=wire);packets.append(build_npc_stop(node['actor'],wire,self.angle(now)))
                packets+=self._step(node,[start,b],[wire,v],math.dist(start[:3],b[:3])/duration,duration=duration)
            self.line_mark_angle=self.angle(now);self.next_line=now+duration
        for kind,node,attr in(('basic',self.boss,'next_basic'),('clone_basic',self.clone,'next_clone_basic')):
            if node['hp'][0]<=0 or now<max(getattr(self,attr),npc_shangshan_cast_until(node)):continue
            if self.element is not None or self.ball_cast is not None:continue
            origin=node['physical'];direction=math.atan2(p[1]-origin[1],p[0]-origin[0]);conf=self.rules['basic']
            packets+=self._event(kind+'-open');now=r.clock();job=self._job(kind,conf['windup'],percent=0,source=node['actor'],origin=origin,direction=direction,length=conf['length']);setattr(self,attr,now+conf['interval'])
            packets.append(self.cast_visuals.begin(r,job['id'],conf['skill_id'],node['actor'],routine=0x100,direction=direction))
        return packets

    def cleanup(self):
        if self.closed:return []
        self.closed=True;self.pending=None;self.jobs={};self.element=None;self.ball_cast=None;self.slow=0;self.slow_until=0
        packets=[build_npc_leave(actor)for actor,node in self.nodes.items()if node['visible']]
        packets.extend(self.cast_visuals.clear())
        from native_dungeon_speed import reconcile
        packets+=reconcile(self.r)
        return packets
