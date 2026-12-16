"""从龙宇离线控制器；数据默认禁用，原四图/三梦/六巨刃分别绑定。

伤害转场由native_dungeon_conglongyu_combat封存，控制器不后置修改职业draft。
"""
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path
import copy
import hashlib
import json
import math
import uuid
import time

from npc_protocol import NpcSpawn, build_npc_spawn, build_npc_leave
from native_dungeon_packets import build_unit_powers,build_unit_dead,build_npc_stop,build_npc_walk_speed,_npc_ground_path
from native_dungeon_units import position as unit_position
from native_dungeon_hazard import HazardHit
from native_zhenwu_visual_resources import npc_shangshan_cast_until, npc_shangshan_move_until
from skill_protocol import build_cast_visual_probe


@lru_cache(maxsize=1)
def resources():
    value=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/conglongyu.json').read_bytes())
    if value['schema']!='offline-document-conglongyu-v1':raise ValueError('从龙宇机制数据版本不符')
    return value


@dataclass(frozen=True)
class ConglongyuHit(HazardHit):
    job_id:int=0
    source_epoch:int=field(init=False)

    def __post_init__(self):
        object.__setattr__(self,'source_epoch',self.controller.epoch)

    @property
    def receipt(self):
        return f'cly:{self.controller.token}:{self.source_epoch}:hit:{self.serial}:{self.job_id}'

    def validate(self):
        m=self.controller;job=m.jobs.get(self.job_id)
        if m.r.document_mechanics is not m or not m.active() or self.serial!=m.hazard_serial or self.source_epoch!=m.epoch or job is None or job['epoch']!=self.source_epoch:
            raise ValueError('从龙宇来袭代际或任务已经变化')
        if m.phase and m.r.clock()>=m.state['deadline']:raise ValueError('从龙宇旧梦来袭已经截止')
        if self.source is None or self.source['hp'][0]<=0 or (job['source'],job['skill'])!=(self.source_actor,self.skill_id):
            raise ValueError('从龙宇来袭主体或技能已变化')
        if not self.actors or self.actors!=m.contacts(self.job_id,self.position):
            raise ValueError('从龙宇来袭实际接触已变化')

    def quote(self,defender,*,incoming,incoming_modifiers=None):
        self.validate()
        from native_dungeon_damage import quote_npc_attack,POLICY
        m=self.controller;job=m.jobs[self.job_id];data=m.r._npc_data()
        carrier=116601 if job['kind']=='meteor' else self.skill_id
        node=copy.deepcopy(data['nodes'][str(carrier)])
        node['id']=self.skill_id
        node['selection'].update(distanceMin=0,distanceMax=100000,range=100000)
        if job['kind']=='meteor':node['fields']['m_fLifeDamageFactor']=m.rules['meteor_attack_factor']*2**(len(self.actors)-1)
        source=replace(m.r._npc(self.source),position=job['origin'],enemy=True,visible=True)
        plan=quote_npc_attack(self.skill_id,source,defender,policy=POLICY,rng=m.r.rng,
            catalog_data=dict(data,nodes={**data['nodes'],str(self.skill_id):node}),aggregate_combo=False,
            incoming=incoming,incoming_modifiers=incoming_modifiers)
        plan.update(environmental=job['kind']=='meteor',document_receipt=self.receipt,hazard_actors=self.actors)
        if job['kind']=='meteor':
            from native_dungeon_hazard import POLICY as HAZARD_POLICY
            plan.update(policy=HAZARD_POLICY,numeric_source_policy=POLICY,
                document_offline_factor=node['fields']['m_fLifeDamageFactor'],document_local_carrier=116601,
                notes=['LOCAL火刑：自身原NPC攻击，经116601直接伤害载体改为8倍，重叠圈2^(n-1)倍率；不是已恢复116651伤害。'])
        elif job.get('local'):
            plan['notes']=['LOCAL从龙天缺116983/984/985，当前以自身原NPC属性复用116601原2倍直接伤害。']
        return plan

    def prepare_shared(self,draft):return []

    def committed(self,plan):
        m=self.controller
        if self.receipt not in m.r.context['casts']:raise ValueError('从龙宇来袭没有成功Store凭据')
        if self.receipt in m.hit_receipts:return
        m.hit_receipts.add(self.receipt);m.hazard_serial+=1
        job=m.jobs.get(self.job_id)
        if job is not None:
            if job['kind']=='meteor':job['impacted']=True
            else:m.jobs.pop(self.job_id)
            m.history.append(dict(kind=job['kind']+'-hit',at=m.r.clock(),damage=plan['damage'],wave=job.get('wave'),overlap=len(self.actors)))


class Conglongyu:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.mid=str(runtime.context['map_id'])
        data=resources();self.spec=data['encounters'][self.mid];self.rules=data['rules']
        self.actors=data['stages'][self.spec['mode']]
        expected=20188760 if self.spec['mode']=='normal' else 20188301
        if (self.boss['row']['boss_id'],self.boss['row']['template_id'])!=(5,expected):
            raise ValueError('从龙宇控制器绑定须是当前地图第五首领原本体')
        self.token=uuid.uuid4().hex;self.bound_scope=self.scope();self.serial=0;self.finished_serial=-1
        self.state=dict(stage=0,epoch=0,ready=False,started=None,deadline=None,dialogue_until=None,
            blade_deadline=None,blade_status=None,completed=[],cracks=[],closed=False)
        self.nodes={};self.terminal_retired={};self.target_transition=None;self.ground={};self.jobs={};self.pending=None
        self.query_serial=0;self.retry=0.;self.next_basic=math.inf;self.basic_count=0;self.history=[]
        self.hazard_serial=0;self.job_serial=0;self.hit_receipts=set();self.move_pending=None;self.last_player_point=None

    @property
    def phase(self):return self.state['stage']

    @property
    def epoch(self):return self.state['epoch']

    @property
    def round(self):return self.serial

    @property
    def closed(self):return self.state['closed']

    def scope(self):
        return self.r.mall.actor,self.r.context['map_id'],self.r.scene,self.r.instance

    def active(self):
        return (not self.closed and self.r.document_mechanics is self and self.r.boss is self.boss
            and self.scope()==self.bound_scope and self.r.active()
            and self.r.context['hp'][str(self.boss['actor'])][0]>0 and self.r.store.state.powers[0][0]>0)

    def snapshot(self):
        return dict(kind='conglongyu',token=self.token,round=self.serial,**copy.deepcopy(self.state))

    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):return None
    def block(self,job,position,plan):return None
    def accepted(self,key,cast):return []
    def action_committed(self):return []

    def _event(self,kind,after):
        if not self.active():raise ValueError('从龙宇事件所属战斗已结束')
        draft=copy.deepcopy(self.r.store.state)
        receipt=f'cly:{self.token}:{self.epoch}:event:{self.serial}:{kind}'
        if receipt in self.r.context['casts']:raise ValueError('从龙宇事件已提交')
        draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:]
        def install():
            self.serial+=1
            after(self.r.clock())
        self.r._commit(draft,after_store=install)

    def _controlled(self,actor):
        entry=self.r.c.active[0].entry_skills
        return entry.controlled(actor)

    def _open_attack(self,node,point,wire):
        ordinary=node is self.boss
        if ordinary:skill,shape,warning=116601,dict(kind='circle',radius=1200),0
        elif self.phase==1:
            skill,shape,warning=((116980,dict(kind='rect',length=3000,width=300),.9),
                (116981,dict(kind='sector',radius=3000,angle=180),3),
                (116982,dict(kind='circle',radius=800),3))[node['skill_index']%3]
        else:skill,shape,warning=116601,dict(kind='circle',radius=1200),0
        source=unit_position(node,self.r.clock())[0]
        direction=math.atan2(point[1]-source[1],point[0]-source[0])
        packets=[]
        def install(now):
            self.r.flow=(self.r.flow+1)&65535
            self.job_serial+=1
            self.jobs[self.job_serial]=dict(id=self.job_serial,kind='basic'if ordinary else'nightmare',source=node['actor'],
                skill=skill,flow=self.r.flow,origin=source,direction=direction,shape=shape,due=now+warning,epoch=self.epoch,local=not ordinary and self.phase==2)
            packets.append(build_cast_visual_probe(skill,node['actor'],self.r.flow,routine=0x100,caster_direction=direction))
            node['skill_index']+=1;node['next_attack']=now+max(2,warning)
            if ordinary:
                self.next_basic=now+self.rules['basic_cadence_seconds'];self.basic_count+=1
                if self.basic_count%self.rules['meteor_every_basics']==0:
                    self.r.flow=(self.r.flow+1)&65535
                    self.job_serial+=1;wave=(self.basic_count//3-1)%3+1;group=(self.basic_count//3-1)//3+1
                    circle=(2<<48)|int.from_bytes(hashlib.sha256(f'{self.token}:{self.epoch}:meteor:{self.job_serial}:0'.encode()).digest()[:6],'big')
                    self.jobs[self.job_serial]=dict(id=self.job_serial,kind='meteor',source=node['actor'],skill=116651,flow=self.r.flow,
                        origin=source,direction=direction,circles=[dict(actor=circle,point=tuple(point),wire=tuple(wire))],
                        due=now+self.rules['meteor_telegraph_seconds'],expires=now+self.rules['meteor_lifetime_seconds'],
                        epoch=self.epoch,impacted=False,wave=wave,group=group)
                    self.history.append(dict(kind='meteor-warning',at=now,wave=wave,group=group,centers=[tuple(point)]))
                    packets.extend((build_cast_visual_probe(116651,node['actor'],self.r.flow,routine=0x100),
                        *self.r._notice(f'炼狱火刑第{wave}/3轮：2秒后陨石命中当前位置，离开半径3.5米；重叠圈伤害翻倍。')))
            self.history.append(dict(kind='basic-cast'if ordinary else'nightmare-cast',at=now,skill=skill,source=node['actor']))
        self._event('attack:'+str(node['actor']),install)
        return packets

    def _cancel_attack(self,job):
        return build_cast_visual_probe(job['skill'],job['source'],job['flow'],routine=0x200,
            caster_direction=None if job['kind']=='meteor' else job['direction'])

    def cancel_attacks(self,committed=()):
        packets=[]
        for job in self.jobs.values():
            # 致死来袭的Store先安装清场，随后才调用Hit.committed；已命中的普通起手自然结束。
            receipt=f'cly:{self.token}:{job["epoch"]}:hit:{self.hazard_serial}:{job["id"]}'
            if job['kind']=='meteor' or receipt not in committed:packets.append(self._cancel_attack(job))
        self.jobs.clear()
        return packets

    def contacts(self,job_id,point):
        job=self.jobs.get(job_id)
        if job is None or job['epoch']!=self.epoch or self.r.clock()<job['due']:return ()
        source=self.boss if job['source']==self.boss['actor']else self.nodes.get(job['source'])
        if source is None or source['hp'][0]<=0:return ()
        if job['kind']=='meteor':
            if job['impacted'] or self.r.clock()>=job['expires']:return ()
            return tuple(c['actor']for c in job['circles'] if c['point'][3]==point[3]
                and abs(c['point'][2]-point[2])<=300 and math.dist(c['point'][:2],point[:2])<=self.rules['meteor_radius'])
        if self._controlled(source['actor']) or self.r.clock()<npc_shangshan_cast_until(source) or point[3]!=job['origin'][3] or abs(point[2]-job['origin'][2])>300:return ()
        dx,dy=point[0]-job['origin'][0],point[1]-job['origin'][1]
        distance=math.hypot(dx,dy);shape=job['shape'];facing=job['direction']
        front=dx*math.cos(facing)+dy*math.sin(facing);side=-dx*math.sin(facing)+dy*math.cos(facing)
        hit=(distance<=shape['radius'] if shape['kind']=='circle' else 0<=front<=shape['length'] and abs(side)<=shape['width']/2
             if shape['kind']=='rect' else distance<=shape['radius'] and (distance==0 or abs(math.atan2(side,front))<=math.radians(shape['angle']/2)))
        return (source['actor'],)if hit else ()

    def _poll_attacks(self,point,wire):
        now=self.r.clock()
        for job in tuple(self.jobs.values()):
            if job['kind']=='meteor' and now>=job['expires']:
                self._event('meteor-expired:'+str(job['id']),lambda when:self.jobs.pop(job['id']))
                return []
            if job['kind']!='meteor':
                source=self.boss if job['source']==self.boss['actor']else self.nodes.get(job['source'])
                if source is not None and source['hp'][0]>0 and (self._controlled(source['actor']) or now<npc_shangshan_cast_until(source)):
                    def cancel(when):
                        self.jobs.pop(job['id'])
                        self.history.append(dict(kind=job['kind']+'-cancel',at=when,source=job['source']))
                    self._event('attack-cancel:'+str(job['id']),cancel)
                    return [self._cancel_attack(job),*self._stop_chase(source,now)]
            if now<job['due'] or job.get('impacted'):continue
            actors=self.contacts(job['id'],point)
            if actors:
                hit=ConglongyuHit(self,self.hazard_serial,actors,tuple(point),0,skill_id=job['skill'],
                    source_actor=job['source'],ordinary_skill=0 if job['kind']=='meteor'else job['skill'],job_id=job['id'])
                return self.r._attack(point,environment=hit)
            def missed(when):
                if job['kind']=='meteor':job['impacted']=True
                else:self.jobs.pop(job['id'])
                self.history.append(dict(kind=job['kind']+'-miss',at=when,wave=job.get('wave')))
            self._event('miss:'+str(job['id']),missed)
            return []
        if not self.boss['aggro']:return []
        node=self.boss if self.phase==0 else next(n for n in self.nodes.values() if n['kind']=='dream')
        if self.phase and now<self.state['dialogue_until']:return []
        if self._controlled(node['actor']):return []
        position=unit_position(node,now)[0]
        ready=self.next_basic if node is self.boss else node['next_attack']
        if node is not self.boss and ready==math.inf:ready=self.state['dialogue_until']
        if any(j['kind']!='meteor' and j['source']==node['actor']for j in self.jobs.values()):return []
        move_locked=now<npc_shangshan_move_until(node)
        packets=self._stop_chase(node,now) if move_locked else []
        if self.move_pending is not None:return packets+self._move(node,point)
        if position[3]==point[3] and abs(position[2]-point[2])<=300 and math.dist(position[:2],point[:2])<=1200:
            if now>=max(ready,npc_shangshan_cast_until(node)):return packets+self._open_attack(node,point,wire)
            return packets
        return packets if move_locked else self._move(node,point)

    def _stop_chase(self,node,now):
        if self.move_pending is not None and self.move_pending['node'] is node:
            self.move_pending=None
        if not node.get('step'):
            return []
        node['physical'],node['wire']=unit_position(node,now)
        node['step']=None
        return [build_npc_stop(node['actor'],node['wire'],node.get('owned_facing_radians',0.))]

    def _move(self,node,point):
        now=self.r.clock();begin=unit_position(node,now)[0]
        if now<npc_shangshan_move_until(node):
            return self._stop_chase(node,now)
        if self.move_pending is None:
            if node.get('step') and now<node['step']['end_at']:return []
            if point[3]!=begin[3]:return []
            distance=math.dist(begin[:2],point[:2])
            if distance<=900:return []
            length=min(300,distance-900);end=tuple(begin[i]+(point[i]-begin[i])*length/distance for i in range(3))+(begin[3],)
            count=max(1,math.ceil(length/100));points=[]
            for i in range(count+1):
                points.append(dict(key=f'{self.token}:move:{self.query_serial}:{i}',x=round(begin[0]+(end[0]-begin[0])*i/count),
                    y=round(begin[1]+(end[1]-begin[1])*i/count),layer=begin[3]))
            ticket=self.r.terrain.request(self.r.scene,self.r.mall.actor,int(self.mid),points,node['wire'][2])
            self.query_serial+=1
            if ticket:self.move_pending=dict(ticket=ticket,node=node,points=points,begin=begin,epoch=self.epoch,
                deadline=now+2,answer=None,ready=None)
            return []
        q=self.move_pending
        if q['node']is not node or q['epoch']!=self.epoch or unit_position(node,now)[0]!=q['begin']:
            self.move_pending=None;return []
        if q['ready'] is None:
            if q['answer'] is None:q['answer']=self.r.terrain.take(q['ticket'])
            answer=q['answer']
            if answer is None and now<q['deadline']:return []
            rows=answer.get('points')if type(answer)is dict else None
            valid=(type(rows)is list and len(rows)==len(q['points']) and now<=q['deadline']
                and answer.get('scene')==self.r.scene and self.r.scene==self.r.c.npcs.scene)
            keyed={}
            if valid:
                for row in rows:
                    if type(row)is not dict or type(row.get('key'))is not str or row['key']in keyed:valid=False;break
                    keyed[row['key']]=row
            path=[];wires=[];height=q['begin'][2]
            for point in q['points']:
                row=keyed.get(point['key'])
                if (row is None or not row.get('ok') or any(row.get(k)!=point[k]for k in('x','y','layer'))
                    or not all(type(row.get(k))in(int,float)and math.isfinite(row[k])for k in('wire_z','physical_z'))
                    or abs(row['physical_z']-height)>80):valid=False;break
                height=row['physical_z'];path.append((point['x'],point['y'],height,point['layer']))
                wires.append((point['x'],point['y'],round(row['wire_z']),point['layer']))
            if not valid:self.move_pending=None;return []
            q['ready']=(path,wires)
        path,wires=q['ready'];lengths=[math.dist(a[:3],b[:3])for a,b in zip(path,path[1:])]
        speed=600 if node is self.boss else 650;direction=math.atan2(path[-1][1]-path[0][1],path[-1][0]-path[0][0])
        def move(when):
            node['physical'],node['wire']=unit_position(node,when)
            node.update(step=dict(path=path,wires=wires,lengths=lengths,begin=when,end_at=when+sum(lengths)/speed,speed=speed),
                owned_facing_radians=direction)
            self.move_pending=None
        self._event('move:'+str(node['actor']),move)
        return [build_npc_walk_speed(node['actor'],speed),_npc_ground_path(node['actor'],wires,direction,speed=speed)]

    def crack_contacts(self,path):
        """仅检测真实已执行路径；三处60度扇区的线段/圆弧交点避免跳采样漏杀。"""
        if not self.state['cracks'] or not path:return ()
        center=self.spec['center'];radius=self.rules['arena_radius'];half=math.radians(self.rules['crack_width_degrees']/2)
        contacts=set()
        def inside(point,angle):
            if point[3]!=center['layer']:return False
            x,y=point[0]-center['x'],point[1]-center['y'];length=math.hypot(x,y)
            if length<1e-7:return True
            return length<=radius and abs(math.atan2(math.sin(math.atan2(y,x)-angle),math.cos(math.atan2(y,x)-angle)))<=half+1e-10
        for slot in self.state['cracks']:
            angle=math.radians(self.rules['blade_angles'][slot-1])
            if any(inside(p,angle)for p in path):contacts.add(slot);continue
            for a,b in zip(path,path[1:]):
                if a[3]!=b[3] or a[3]!=center['layer']:continue
                ax,ay=a[0]-center['x'],a[1]-center['y'];dx,dy=b[0]-a[0],b[1]-a[1]
                length2=dx*dx+dy*dy
                if length2==0:continue
                cuts=[0.,1.]
                dot=2*(ax*dx+ay*dy);disc=dot*dot-4*length2*(ax*ax+ay*ay-radius*radius)
                if disc>=0:
                    cuts.extend(t for t in((-dot-math.sqrt(disc))/(2*length2),(-dot+math.sqrt(disc))/(2*length2))if 0<t<1)
                for ray in(angle-half,angle+half):
                    rx,ry=math.cos(ray),math.sin(ray);cross=dx*ry-dy*rx
                    if abs(cross)>1e-10:
                        t=(ay*rx-ax*ry)/cross
                        if 0<t<1 and (ax+dx*t)*rx+(ay+dy*t)*ry>=0:cuts.append(t)
                closest=-(ax*dx+ay*dy)/length2
                if 0<closest<1:cuts.append(closest)
                cuts=sorted(set(cuts));samples=cuts+[(lo+hi)/2 for lo,hi in zip(cuts,cuts[1:])]
                if any(inside((a[0]+dx*t,a[1]+dy*t,a[2]+(b[2]-a[2])*t,a[3]),angle)for t in samples):
                    contacts.add(slot);break
        return tuple(sorted(contacts))

    def _fall(self,path,contacts):
        if not self.active() or self.crack_contacts(path)!=contacts:raise ValueError('从龙宇跌落接触来源已变化')
        packets=self._control('player-death',hard_fall=True)
        packets.extend(self.r._clear_casts())
        self.r.effect.powers[0]=tuple(self.r.store.state.powers[0]);self.r.dead_at=self.r.clock()+5
        packets.extend((build_unit_powers(self.r.mall.actor,hp=self.r.store.state.powers[0]),
                        build_unit_dead(self.r.mall.actor,timestamp=int(time.time()))))
        self.history.append(dict(kind='crack-hard-fall',at=self.r.clock(),slots=contacts,path=list(path)))
        self.r.emit('dungeon_player_defeated',instance=self.r.instance,retry_seconds=5,reason='conglongyu_floor_crack')
        return packets

    def _points(self):
        center=self.spec['center'];points=[('body',center['x'],center['y'])]
        for stage,p in enumerate(self.spec['proposed_nightmare_points'],1):points.append((f'dream:{stage}',p['x'],p['y']))
        for stage,angle in enumerate(self.rules['blade_angles'],1):
            angle=math.radians(angle)
            points.append((f'blade:{stage}',round(center['x']+self.rules['blade_radius']*math.cos(angle)),round(center['y']+self.rules['blade_radius']*math.sin(angle))))
        return [dict(key=f'{self.token}:{self.query_serial}:{name}',name=name,x=x,y=y,layer=center['layer']) for name,x,y in points]

    def _layout(self):
        now=self.r.clock()
        if self.pending is None:
            if now<self.retry:return []
            points=self._points()
            ticket=self.r.terrain.request(self.r.scene,self.r.mall.actor,int(self.mid),
                [{k:p[k] for k in ('key','x','y','layer')} for p in points],self.boss['wire'][2])
            self.query_serial+=1
            if ticket:self.pending=dict(ticket=ticket,points=points,deadline=now+2,answer=None,ready=None,scope=self.scope())
            else:self.retry=now+1
            return []
        q=self.pending
        if q['ready'] is None:
            if q['answer'] is None:q['answer']=self.r.terrain.take(q['ticket'])
            answer=q['answer']
            if answer is None and now<q['deadline']:return []
            rows=answer.get('points') if type(answer)is dict else None
            valid=(type(rows)is list and now<=q['deadline'] and answer.get('scene')==self.r.scene
                and q['scope']==self.scope() and self.r.scene==self.r.c.npcs.scene)
            keyed={}
            if valid:
                for row in rows:
                    if type(row)is not dict or type(row.get('key'))is not str or row['key']in keyed:
                        valid=False;break
                    keyed[row['key']]=row
                valid=valid and len(rows)==len(q['points'])
            ground={}
            for p in q['points']:
                row=keyed.get(p['key'])
                if (row is None or not row.get('ok') or any(row.get(k)!=p[k]for k in('x','y','layer'))
                    or not all(type(row.get(k))in(int,float)and math.isfinite(row[k])for k in('wire_z','physical_z'))):
                    valid=False;break
                ground[p['name']]=((p['x'],p['y'],row['physical_z'],p['layer']),(p['x'],p['y'],round(row['wire_z']),p['layer']))
            if not valid:self.pending=None;self.retry=now+1;return []
            q['ready']=ground
        return self._control('layout',ground=q['ready'])

    def make_node(self,kind,stage,epoch,*,ground=None):
        original=self.actors[stage-1];template=original['npc_id' if kind=='dream' else 'blade_id']
        attrs=resources()['npcs'][str(template)]['attributes'];hp=int(attrs['nMAX_HP']);dp=int(attrs['nMAX_DINGLI'])
        physical,wire=self.ground[f'{kind}:{stage}'] if ground is None else ground
        actor=(2<<48)|int.from_bytes(hashlib.sha256(f'{self.token}:{epoch}:{kind}:{stage}'.encode()).digest()[:6],'big')
        row=dict(boss_id=5,template_id=template,name=attrs['szName'],level=int(attrs['nLevel']),max_hp=hp,skills=[],
            original_definition=dict(attributes=attrs),position=dict(zip(('x','y','z','layer'),wire)))
        if kind=='blade':
            row['combat_attribute_overrides']=dict(self.rules['blade_combat_attribute_overrides'])
            row['combat_attribute_override_note']='LOCAL:仅六原巨刃nDUAL_BLADE_DEF分隔文字补0；原attributes保留。'
        return dict(actor=actor,row=row,kind=kind,stage=stage,epoch=epoch,hp=(hp,hp),dingli=(dp,dp),
            physical=tuple(physical),wire=tuple(wire),spawn_physical=tuple(physical),spawn_wire=tuple(wire),
            visible=True,enemy=True,service=False,step=None,aggro=False,phase=0,next_attack=math.inf,
            skill_ready={},skill_index=0,last_move=0,owned_facing_radians=0.,owned_facing_verified=True,
            owned_facing_origin='从龙宇本图逐点地面结果')

    def spawn_packets(self,node):
        attrs=node['row']['original_definition']['attributes'];wire=node['wire']
        return [build_npc_spawn(NpcSpawn(node['actor'],node['row']['template_id'],*wire[:3],layer=wire[3],
            name=node['row']['name'],level=int(attrs['nLevel']),hp=node['hp'],camp=int(attrs['dwGang']),nature=int(attrs['dwAttitude']))),
            build_unit_powers(node['actor'],hp=node['hp'],dingli=node['dingli'])]

    def project(self,npc,*,combat=None):
        if npc.kind!='npc':return npc
        actor=npc.actor_id
        if actor in self.terminal_retired:return replace(npc,enemy=False,hp_floor=npc.hp)
        if actor!=self.boss['actor'] and actor not in self.nodes:return npc
        state=self.state if combat is None else combat.state
        now=self.r.clock();retired=actor in self.terminal_retired or combat is not None and actor in combat.retired
        hp=npc.hp;dp=npc.dingli
        notes=tuple(n for n in npc.adapter_notes if n!='conglongyu-mechanic-protected')
        if actor==self.boss['actor']:
            open_body=state['ready'] and state['stage']==0 and not state['closed']
            return replace(npc,hp=hp,dingli=dp,position=unit_position(self.boss,now)[0],enemy=open_body,
                visible=state['stage']==0,hp_floor=npc.max_hp*self.rules['body_floor_percent']//100 if open_body else hp,
                adapter_notes=(*notes,'conglongyu-mechanic-protected'))
        node=self.nodes[actor]
        locked=(retired or state['closed'] or state['deadline'] is None or now>=state['deadline']
            or node['kind']=='dream' and (state['dialogue_until'] is None or now<state['dialogue_until'])
            or node['kind']=='blade' and (state['blade_deadline'] is None or now>=state['blade_deadline']))
        floor=hp if locked else (1 if node['kind']=='blade' or state['blade_status']=='pending' else 0)
        return replace(npc,hp=hp,dingli=dp,position=unit_position(node,now)[0],enemy=not locked,hp_floor=floor,
            adapter_notes=(*notes,'conglongyu-mechanic-protected'))

    def validate_store(self,proposed):
        if self.closed:return
        if self.scope()!=self.bound_scope or self.r.scene!=self.r.c.npcs.scene or self.r.boss is not self.boss:
            raise ValueError('从龙宇Store所属场景已变化')
        context=proposed.travel['instance'];marker=f'cly:{self.token}:{self.epoch}:store:{self.serial}'
        if self.phase and self.r.clock()>=self.state['deadline']:
            new_receipts=set(context['casts'])-set(self.r.context['casts'])
            if any(s.startswith(f'cly:{self.token}:{self.epoch}:hit:')for s in new_receipts):
                raise ValueError('从龙宇旧梦来袭不能在截止后提交')
        changed=any(context['hp'].get(str(a))!=self.r.context['hp'].get(str(a)) for a in (self.boss['actor'],*self.nodes))
        if marker not in context['casts']:
            if changed:raise ValueError('从龙宇HP变化缺少封存攻击或控制事务')
            return
        modes=[s[len(marker)+1:] for s in context['casts'] if s.startswith(marker+':')]
        if len(modes)!=1 or modes[0]not in('attack','attack-noop','layout','dream-timeout','blade-timeout','player-death','exit','revive','restart','reset'):
            raise ValueError('从龙宇封存Store模式不符')
        if modes[0]=='attack-noop' and changed:
            raise ValueError('从龙宇无变化攻击凭据不能改变HP')
        if modes[0]=='attack':
            now=self.r.clock()
            if self.phase and now>=self.state['deadline']:raise ValueError('从龙宇梦境已截止，攻击不能提交')
            if self.state['blade_status']=='pending' and now>=self.state['blade_deadline']:raise ValueError('从龙宇巨刃已截止，攻击不能提交')

    def _control(self,kind,*,ground=None,hard_fall=False):
        from native_dungeon_conglongyu_combat import Combat,validate,installed,finish_targets
        draft=copy.deepcopy(self.r.store.state)
        if hard_fall:draft.powers[0]=(0,draft.powers[0][1])
        combat=Combat(self,draft)
        combat.control(draft,kind,ground=ground);transition=combat.seal(draft);validate(transition,draft)
        packets=[]
        def after_store():
            self.r._conglongyu_committed_store=(self.r.store.state,self.r.clock())
            packets.extend(installed(transition));packets.extend(finish_targets(transition))
        self.validate_store(draft)
        self.r._commit(draft,after_store=after_store)
        return packets

    def poll(self):
        if self.closed or self.terminal_retired:return []
        if not self.active():return self.cleanup()
        if not self.state['ready']:return self._layout()
        sample=self.r._sample()
        if sample is None:return []
        point,wire=sample;point=tuple(point)
        path=(point,)if self.last_player_point is None or self.last_player_point[3]!=point[3]else(self.last_player_point,point)
        contacts=self.crack_contacts(path)
        if contacts:
            packets=self._fall(path,contacts)
            self.last_player_point=point
            return packets
        self.last_player_point=point
        now=self.r.clock()
        if self.phase and now>=self.state['deadline']:return self._control('dream-timeout')
        if self.state['blade_status']=='pending' and now>=self.state['blade_deadline']:return self._control('blade-timeout')
        return self._poll_attacks(point,wire)

    def reset(self,reason):
        packets=self._control('reset')
        packets.extend(self.r._clear_casts())
        packets.append(build_npc_leave(self.boss['actor']))
        packets.extend(self.spawn_packets(self.boss))
        self.history.append(dict(kind='encounter-reset',at=self.r.clock(),reason=reason))
        return packets

    def _reset(self,reason):return self.reset(reason)

    def cleanup(self):
        if self.closed:return []
        if self.r.context is not None and self.scope()==self.bound_scope and self.r.scene==self.r.c.npcs.scene and self.r.boss is self.boss:
            return self._control('player-death' if self.r.store.state.powers[0][0]<=0 else 'exit')
        packets=self.cancel_attacks()
        for actor,node in self.nodes.items():
            if self.r.dungeon_units.get(actor)is node:self.r.dungeon_units.pop(actor);packets.append(build_npc_leave(actor))
        self.nodes.clear();self.pending=None;self.move_pending=None;self.ground={}
        self.state.update(closed=True,cracks=[],deadline=None,blade_deadline=None)
        return packets
