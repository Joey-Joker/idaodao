"""唐青枫：桑叶环刃、三方向傀儡、杏仁治疗与三道儡丝。"""
from dataclasses import dataclass,replace
from functools import lru_cache
from pathlib import Path
import copy
import hashlib
import json
import math
import uuid

from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from native_dungeon_packets import build_unit_powers,build_npc_stop,build_npc_walk_speed,_npc_ground_path
from native_dungeon_hazard import HazardHit
from native_zhenwu_visual_resources import npc_shangshan_cast_until, npc_shangshan_move_until
from native_dungeon_cast_visuals import CastVisuals


@lru_cache(maxsize=1)
def resources():
    data=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/tangqingfeng.json').read_bytes())
    if data['schema']!='offline-document-tangqingfeng-v1':raise ValueError('唐青枫机制数据版本不符')
    return data


@dataclass(frozen=True)
class TangqingfengHit(HazardHit):
    kind:str='blade'
    job_id:int=0

    @property
    def receipt(self):return f'tangqingfeng:{self.controller.token}:{self.kind}:{self.serial}'

    def validate(self):
        m=self.controller
        if m.r.document_mechanics is not m or not m.active()or m.serial!=self.serial:raise ValueError('唐青枫来袭来源已变化')
        if not self.actors or self.actors!=m.contacts(self.kind,self.position,self.job_id):raise ValueError('唐青枫来袭范围或时点已变化')
        if self.source is None or self.source['hp'][0]<=0 or self.source['actor']!=m.jobs[self.job_id]['source']:raise ValueError('唐青枫来袭单位已变化')

    def quote(self,defender,*,incoming,incoming_modifiers=None):
        self.validate();m=self.controller;r=m.r
        if self.ordinary_skill:
            from native_dungeon_damage import quote_npc_attack,POLICY
            data=r._npc_data();node=copy.deepcopy(data['nodes'][str(self.skill_id)])
            node['selection'].update(distanceMin=0,distanceMax=100000,range=100000)
            node['fields']['m_fLifeDamageFactor']*=m.jobs[self.job_id]['factor']
            plan=quote_npc_attack(self.skill_id,r._npc(self.source),defender,policy=POLICY,rng=r.rng,catalog_data=dict(data,nodes={**data['nodes'],str(self.skill_id):node}),aggregate_combo=False,incoming=incoming,incoming_modifiers=incoming_modifiers)
            plan.update(environmental=False,document_receipt=self.receipt,hazard_actors=self.actors)
            return plan
        plan=HazardHit.quote(self,defender,incoming=incoming,incoming_modifiers=None)
        plan['notes']=['唐青枫附件桑叶/儡丝的明确离线几何与伤害补值；实际职业防御、控制和复活走共享事务。']
        return plan

    def committed(self):
        m=self.controller
        if self.receipt not in m.r.context['casts']:raise ValueError('唐青枫来袭尚未提交')
        m.serial+=1;m.round+=1;m._resolved(self.kind,self.job_id)


class Tangqingfeng:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.mid=str(runtime.context['map_id']);self.challenge=self.mid=='11603'
        self.spec=resources()['encounters'][self.mid];self.rules=resources()['rules'];self.token=uuid.uuid4().hex
        self.closed=False;self.failed=False;self.started=None;self.serial=1;self.round=0;self.generation=0
        self.phase=0;self.phase_target=0;self.direction_unlocked=set();self.xingren_unlocked=False
        self.ground={};self.pending=None;self.retry=0;self.query_serial=0
        self.nodes={};self.sangye=None;self.directions={};self.xingren=None;self.ranged={};self.anchors={}
        self.death_times={};self.death_positions={};self.premature_deaths=set();self.direction_done=False;self.direction_terminated=False;self.direction_deadline=None;self.directions_complete_at=None
        self.next_sangye=math.inf;self.sangye_death_handled=None;self.xingren_spawned=False;self.next_heal=math.inf
        self.ranged_started=None;self.ranged_level=0;self.next_upgrade=math.inf;self.ranged_cleared=False
        self.line_due=math.inf;self.line_warning=False;self.lines_active=False;self.lines_armed=False;self.line_delayed=False;self.next_line_damage=math.inf;self.line_trace=[]
        self.next_basic=math.inf;self.jobs={};self.job_serial=0;self.history=[]
        self.cast_visuals=CastVisuals()

    def active(self):return not self.closed and not self.failed and self.r.active()and self.r.boss is self.boss and self.boss['hp'][0]>0 and self.r.store.state.powers[0][0]>0
    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):return None
    def block(self,job,position,plan):return None
    def accepted(self,key,cast):return []
    def action_committed(self):return []

    def _event(self,tag,draft=None):
        r=self.r
        if draft is None:draft=copy.deepcopy(r.store.state)
        receipt=f'tangqingfeng:{self.token}:{self.round}:{tag}'
        if receipt in r.context['casts']:raise ValueError('唐青枫事件重复提交')
        draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:]
        r._commit(draft);self.round+=1;return []

    def store_committed(self):
        if self.closed:return
        ctx=self.r.context;hp,maximum=ctx['hp'][str(self.boss['actor'])]
        if hp<=0:return
        if hp*100<=maximum*self.rules['phases']['p2_percent']:self.phase_target=max(self.phase_target,1)
        if hp*100<=maximum*self.rules['phases']['p3_percent']:self.phase_target=2
        self.direction_unlocked.update(i for i,value in enumerate(self.rules['directional']['thresholds'])if hp*100<=maximum*value)
        if hp*100<=maximum*self.rules['xingren']['threshold']:self.xingren_unlocked=True
        for actor,node in self.nodes.items():
            if actor in ctx['dead']and actor not in self.death_times:
                self.death_times[actor]=self.r.clock();self.death_positions[actor]=self._position(node,self.r.clock())
                if node['kind']=='direction'and len(self.directions)<3:self.premature_deaths.add(actor)

    def prepare_death(self,draft,node):
        if node is not self.boss:return
        ctx=draft.travel['instance'];aux=set(self.nodes)
        for actor in aux:ctx['hp'].pop(str(actor),None)
        ctx['dead']=[actor for actor in ctx['dead']if actor not in aux]

    def project(self,c):
        if not self.active()or c.actor_id not in self.nodes or'tangqingfeng-document'in c.adapter_notes:return c
        node=self.nodes[c.actor_id];changes=dict(position=self._position(node,self.r.clock())[0],visible=node['visible'],enemy=node['kind']!='anchor'and node['hp'][0]>0)
        if node['kind']=='anchor':changes['hp_floor']=c.hp
        return replace(c,adapter_notes=(*c.adapter_notes,'tangqingfeng-document'),**changes)

    def _new_node(self,kind,instance,generation,*,physical=None,wire=None):
        placement=self.spec['placements'][str(instance)];template=placement['template_id'];a=self.spec['npcs'][str(template)]['attributes']
        if physical is None:physical,wire=self.ground[str(instance)]
        hp=int(a['nMAX_HP'])if kind!='anchor'else 1;dp=int(a['nMAX_DINGLI'])if kind!='anchor'else 0
        actor=(2<<48)|int.from_bytes(hashlib.sha256(f'{self.token}:{kind}:{instance}:{generation}'.encode()).digest()[:6],'big')
        name=a['szName']if kind!='anchor'else'儡丝锚·'+a['szName']
        row=dict(boss_id=4,template_id=template,name=name,level=int(a['nLevel']),max_hp=hp,skills=[],original_definition=dict(attributes=a),position=dict(x=wire[0],y=wire[1],z=wire[2],layer=wire[3]))
        return dict(actor=actor,row=row,instance=instance,kind=kind,generation=generation,hp=(hp,hp),dingli=(dp,dp),physical=physical,wire=wire,step=None,visible=kind!='anchor',enemy=kind!='anchor',service=kind=='anchor',aggro=False,phase=0,next_attack=math.inf,skill_ready={},skill_index=0,last_move=0,target_is_boss=False,owned_facing_radians=0.,owned_facing_verified=True,owned_facing_origin='唐青枫原Designer与核验地形')

    def _spawn_packet(self,node):
        a=node['row']['original_definition']['attributes'];w=node['wire'];friendly=node['kind']=='anchor'
        return build_npc_spawn(NpcSpawn(node['actor'],node['row']['template_id'],*w[:3],layer=w[3],name=node['row']['name'],level=node['row']['level'],hp=node['hp'],camp=0 if friendly else int(a['dwGang']),nature=0 if friendly else int(a['dwAttitude'])))

    def _install_nodes(self,tag,created,retired=()):
        r=self.r;draft=copy.deepcopy(r.store.state);ctx=draft.travel['instance'];removed={n['actor']for n in retired}
        for node in created:ctx['hp'][str(node['actor'])]=list(node['hp'])
        for actor in removed:ctx['hp'].pop(str(actor),None)
        ctx['dead']=[actor for actor in ctx['dead']if actor not in removed]
        packets=self._event(tag,draft)
        for node in retired:
            if node['visible']:packets.append(build_npc_leave(node['actor']))
            self.nodes.pop(node['actor']);r.dungeon_units.pop(node['actor']);self.death_times.pop(node['actor'],None);self.death_positions.pop(node['actor'],None)
            self.premature_deaths.discard(node['actor'])
        self.jobs={k:j for k,j in self.jobs.items()if j['source']not in removed}
        packets.extend(self.cast_visuals.clear(removed))
        for node in created:
            self.nodes[node['actor']]=node;r.dungeon_units[node['actor']]=node
            if node['visible']:packets.append(self._spawn_packet(node))
        if created:self.generation=max(n['generation']for n in created)
        return packets

    def _request(self,kind,paths,**extra):
        if self.pending is not None or self.r.clock()<self.retry:return
        points=[];layout=[]
        for owner,path in paths.items():
            for i,p in enumerate(path):points.append(dict(key=f'tqf:{self.token}:{self.query_serial}:{owner}:{i}',x=round(p[0]),y=round(p[1]),layer=p[3]));layout.append((owner,i))
        ticket=self.r.terrain.request(self.r.scene,self.r.mall.actor,self.r.context['map_id'],points,self.boss['wire'][2])
        if ticket:self.pending=dict(kind=kind,paths=paths,points=points,layout=layout,ticket=ticket,answer=None,deadline=self.r.clock()+2,extra=extra);self.query_serial+=1
        else:self.retry=self.r.clock()+1

    def _position(self,node,when):
        step=node['step']
        if step is None:return node['physical'],node['wire']
        left=max(0,(when-step['begin'])*step['speed'])
        for i,length in enumerate(step['lengths']):
            if length and left<=length:
                t=left/length;a,b=step['path'][i:i+2];u,v=step['wires'][i:i+2]
                return tuple(a[j]+t*(b[j]-a[j])for j in range(3))+(a[3],),tuple(round(u[j]+t*(v[j]-u[j]))for j in range(3))+(u[3],)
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
        if not valid:self.pending=None;self.retry=now+1;return []
        packets=[]
        if q['kind']=='layout':
            packets+=self._event('layout');now=r.clock();self.ground={key:(path[0],wires[key][0])for key,path in paths.items()};self.started=now;self.next_sangye=now+self.rules['sangye']['first'];self.next_basic=now+self.rules['basic']['first']
            packets+=r._notice('唐青枫：桑叶20秒后扩刃，内圈安全12秒；88/68/48三方向先打残，齐出后15秒连清。50%优先击杀杏仁，40%准备拉桑叶躲儡丝。')
        elif q['kind']=='move':
            node=self.sangye
            if node is not None and node['actor']==q['extra']['actor']and node['hp'][0]>0 and now>=npc_shangshan_move_until(node):
                path=paths['sangye'];wire=wires['sangye'];speed=self.rules['sangye']['chase_speed'];lengths=[math.dist(a[:3],b[:3])for a,b in zip(path,path[1:])]
                packets+=self._event('sangye-path');now=r.clock();node['step']=dict(begin=now,end_at=now+sum(lengths)/speed,path=path,wires=wire,lengths=lengths,speed=speed);node['next_move']=max(node['step']['end_at'],now+self.rules['sangye']['path_interval'])
                direction=math.atan2(path[-1][1]-path[0][1],path[-1][0]-path[0][0]);packets += [build_npc_walk_speed(node['actor'],speed),_npc_ground_path(node['actor'],wire,direction,speed=speed)]
        self.pending=None;return packets

    def _spawn_sangye(self):
        node=self._new_node('sangye',178,self.generation+1);old=[self.sangye]if self.sangye is not None else[]
        packets=self._install_nodes('sangye-spawn',[node],old);now=self.r.clock();self.sangye=node;self.sangye_death_handled=None;self.next_sangye=math.inf
        node.update(born=now,enlarged=False,blade_due=now+self.rules['sangye']['countdown'],next_blade=now+1,next_move=now)
        if self.lines_armed or self.line_warning and now>=self.line_due:
            self.line_warning=True;self.line_due=now+self.rules['strings']['windup'];self.lines_active=False;self.line_trace=[]
            packets+=self.r._notice('桑叶已重生：3秒后重新连接三道儡丝。')
        return packets+self.r._notice('桑叶已出现：20秒扩刃倒计时开始；引向场边，扩刃后进入其内圈。')

    def _spawn_direction(self,index):
        instance=self.rules['directional']['instances'][index];node=self._new_node('direction',instance,self.generation+1);old=[self.directions[index]]if index in self.directions else[]
        packets=self._install_nodes('direction-spawn:'+str(index),[node],old);self.directions[index]=node
        if len(self.directions)==3 and self.directions_complete_at is None:self.directions_complete_at=self.r.clock()
        node['next_attack']=self.r.clock()+self.rules['directional']['initial_stagger']*(index+1)
        return packets+self.r._notice(f'{node["row"]["name"]}已从原阵点出现；先打残，三方向齐出后15秒内收尾。')

    def _poll_directions(self):
        if self.direction_done or self.direction_terminated:return []
        packets=[];r=self.r
        for index in sorted(self.direction_unlocked-set(self.directions)):packets+=self._spawn_direction(index)
        dead=[index for index,node in self.directions.items()if node['hp'][0]<=0]
        if len(self.directions)==3:
            early=[i for i in dead if self.directions[i]['actor']in self.premature_deaths]
            for i in early:
                if r.clock()>=self.death_times[self.directions[i]['actor']]+self.rules['directional']['premature_respawn_seconds']:packets+=self._spawn_direction(i)
            dead=[i for i,node in self.directions.items()if node['hp'][0]<=0]
            if any(self.directions[i]['actor']in self.premature_deaths for i in dead):return packets
            deaths=[self.death_times[self.directions[i]['actor']]for i in dead]
            deadline=max(min(deaths),self.directions_complete_at)+self.rules['directional']['finish_window_seconds']if deaths else None
            if len(dead)==3 and max(deaths)<=deadline:
                packets+=self._event('directions-cleared');self.direction_done=True;self.direction_deadline=None
                return packets+r._notice('三方向傀儡已协同清除，本组不再重生。')
            if dead and self.direction_deadline is None:
                packets+=self._event('directions-finish-window');self.direction_deadline=deadline;packets+=r._notice('三方向收尾窗口：首个死亡后15秒内击杀剩余傀儡，否则已死者重生。')
            if self.direction_deadline is not None and r.clock()>=self.direction_deadline:
                for i in dead:packets+=self._spawn_direction(i)
                self.direction_deadline=None
        else:
            for i in dead:
                if r.clock()>=self.death_times[self.directions[i]['actor']]+self.rules['directional']['premature_respawn_seconds']:packets+=self._spawn_direction(i)
        return packets

    def _spawn_xingren(self):
        node=self._new_node('xingren',180,self.generation+1);packets=self._install_nodes('xingren-spawn',[node]);self.xingren=node;self.xingren_spawned=True;self.next_heal=self.r.clock()+self.rules['xingren']['heal_interval']
        return packets+self.r._notice('杏仁·千机活化：每2秒为唐青枫恢复1%最大气血，立即转火杏仁。')

    def _enter_ranged(self):
        created=[];reused={};retired=[]
        for i,instance in enumerate(self.rules['ranged']['instances']):
            old=next((n for n in self.directions.values()if n['instance']==instance),None)
            if old is not None and old['hp'][0]>0:reused[instance]=old
            else:
                created.append(self._new_node('ranged',instance,self.generation+len(created)+1))
                if old is not None:retired.append(old)
        packets=self._install_nodes('ranged-stage',created,retired);now=self.r.clock();self.ranged={**reused,**{n['instance']:n for n in created}}
        self.direction_terminated=True;self.direction_deadline=None;self.ranged_started=now;self.next_upgrade=now+self.rules['ranged']['upgrade_interval'];self.line_due=now+self.rules['ranged']['baji_window']
        for i,instance in enumerate(self.rules['ranged']['instances']):self.ranged[instance].update(kind='ranged',next_attack=now+self.rules['ranged']['initial_stagger']*(i+1))
        return packets+self.r._notice('挑战四远程已接管阵点：每20秒增强，45秒后开八极阵；45秒内全清可延至60秒。')

    def _endpoint_pair(self,instance):
        live=[n for n in self.nodes.values()if n['instance']==instance and n['kind']in('direction','ranged')and n['hp'][0]>0]
        if live:return self._position(max(live,key=lambda n:n['generation']),self.r.clock())
        dead=[n for n in self.nodes.values()if n['instance']==instance and n['actor']in self.death_positions]
        if dead:return self.death_positions[max(dead,key=lambda n:n['generation'])['actor']]
        return self.ground[str(instance)]

    def _endpoint(self,instance):return self._endpoint_pair(instance)[0]

    def _open_lines(self):
        created=[]
        for i,instance in enumerate(self.rules['strings']['anchor_instances']):
            if instance not in self.anchors:
                p,w=self._endpoint_pair(instance)
                node=self._new_node('anchor',instance,self.generation+len(created)+1,physical=p,wire=w);node['visible']=True;created.append(node)
        packets=self._install_nodes('strings-active',created);self.anchors.update({n['instance']:n for n in created});self.lines_armed=True;self.lines_active=True;self.line_warning=False;self.next_line_damage=self.r.clock();self.line_trace=[]
        return packets+self.r._notice('八极阵已开启：桑叶连接三个“儡丝锚”，远离这三条实际线段；击杀桑叶可暂时断线。')

    def _line_contact(self,p,a,b):
        if p[3]!=a[3]or p[3]!=b[3]:return False
        dx,dy=b[0]-a[0],b[1]-a[1];length=dx*dx+dy*dy
        t=max(0,min(1,((p[0]-a[0])*dx+(p[1]-a[1])*dy)/length))if length else 0
        q=tuple(a[i]+t*(b[i]-a[i])for i in range(3))
        return abs(p[2]-q[2])<=self.rules['geometry']['height']and math.dist(p[:2],q[:2])<=self.rules['strings']['line_half_width']

    @staticmethod
    def _poly_roots(coeff):
        coeff=list(coeff)
        while len(coeff)>1 and abs(coeff[-1])<1e-14:coeff.pop()
        if len(coeff)==1:return []
        if len(coeff)==2:return [-coeff[0]/coeff[1]]if 0<=-coeff[0]/coeff[1]<=1 else[]
        cuts=[0.,*Tangqingfeng._poly_roots([i*c for i,c in enumerate(coeff)][1:]),1.]
        value=lambda t:sum(c*t**i for i,c in enumerate(coeff));roots=[]
        for a,b in zip(cuts,cuts[1:]):
            fa,fb=value(a),value(b)
            if abs(fa)<=1e-8:roots.append(a)
            if fa*fb<0:
                for _ in range(54):
                    mid=(a+b)/2;fm=value(mid)
                    if fa*fm<=0:b=mid
                    else:a=mid;fa=fm
                roots.append((a+b)/2)
        if abs(value(1))<=1e-8:roots.append(1.)
        return roots

    def _swept_line(self,p0,p1,a0,a1,b0,b1):
        if len({p0[3],p1[3],a0[3],a1[3],b0[3],b1[3]})!=1:return False
        def add(a,b,scale=1):return [sum((a[i]if i<len(a)else 0,scale*b[i]if i<len(b)else 0))for i in range(max(len(a),len(b)))]
        def mul(a,b):return [sum(a[j]*b[i-j]for j in range(len(a))if 0<=i-j<len(b))for i in range(len(a)+len(b)-1)]
        def affine(v,w):return [v,w-v]
        def feasible(polys):
            cuts=sorted({0.,1.,*(t for poly in polys for t in self._poly_roots(poly))})
            probes=cuts+[(a+b)/2 for a,b in zip(cuts,cuts[1:])]
            return any(all(sum(c*t**i for i,c in enumerate(poly))>=-1e-6 for poly in polys)for t in probes)
        width=self.rules['strings']['line_half_width'];height=self.rules['geometry']['height']
        u=[affine(p0[i]-a0[i],p1[i]-a1[i])for i in range(3)];v=[affine(b0[i]-a0[i],b1[i]-a1[i])for i in range(3)]
        length=add(mul(v[0],v[0]),mul(v[1],v[1]));dot=add(mul(u[0],v[0]),mul(u[1],v[1]));cross=add(mul(u[0],v[1]),mul(u[1],v[0]),-1)
        z=add(mul(u[2],length),mul(dot,v[2]),-1);vertical=[height*c for c in length]
        if any(abs(c)>1e-9 for c in length)and feasible([add(length,[-1e-5]),dot,add(length,dot,-1),add([width*width*c for c in length],mul(cross,cross),-1),add(vertical,z,-1),add(vertical,z)]):return True
        for e0,e1 in((a0,a1),(b0,b1)):
            d=[affine(p0[i]-e0[i],p1[i]-e1[i])for i in range(3)]
            if feasible([add([width*width],add(mul(d[0],d[0]),mul(d[1],d[1])),-1),add([height],d[2],-1),add([height],d[2])]):return True
        return False

    def _line_frame(self,p,when):
        return (when,tuple(p),self._position(self.sangye,when)[0],tuple(self._endpoint(i)for i in self.rules['strings']['anchor_instances']))

    def _line_frames(self,p):
        now=self.r.clock();current=self._line_frame(p,now)
        if not self.line_trace:return [current]
        previous=self.line_trace[-1];frames=list(self.line_trace)
        if now<=previous[0]:return [*frames[:-1],current]
        step=self.sangye['step']
        if step is not None:
            when=step['begin'];cuts=[when]
            for length in step['lengths']:when+=length/step['speed'];cuts.append(when)
            for when in cuts:
                if previous[0]<when<now:
                    t=(when-previous[0])/(now-previous[0]);point=tuple(previous[1][i]+t*(p[i]-previous[1][i])for i in range(3))+(p[3],)
                    endpoints=tuple(tuple(a[i]+t*(b[i]-a[i])for i in range(3))+(b[3],)for a,b in zip(previous[3],current[3]))
                    frames.append((when,point,self._position(self.sangye,when)[0],endpoints))
        return [*frames,current]

    def _strings_contact(self,p):
        if not self.lines_active:return False
        frames=self._line_frames(p)
        if any(self._line_contact(p,frames[-1][2],b)for b in frames[-1][3]):return True
        for before,after in zip(frames,frames[1:]):
            if any(self._swept_line(before[1],after[1],before[2],after[2],a,b)for a,b in zip(before[3],after[3])):return True
        return False

    def _job(self,kind,warning,**extra):
        self.job_serial+=1;now=self.r.clock();job=dict(id=self.job_serial,kind=kind,opened=now,due=now+warning);job.update(extra);self.jobs[job['id']]=job;return job

    def contacts(self,kind,p,job_id=0):
        job=self.jobs.get(job_id)
        if job is None or job['kind']!=kind or self.r.clock()<job['due']:return ()
        source=self.boss if job['source']==self.boss['actor']else self.nodes.get(job['source'])
        if source is None or source['hp'][0]<=0 or source is not self.boss and not source['visible']:return ()
        if kind=='blade':
            origin=self._position(source,self.r.clock())[0];radius=math.dist(p[:2],origin[:2]);conf=self.rules['sangye']
            inside=conf['inner_safe_radius']<=radius<=conf['large_radius']if source['enlarged']else radius<=conf['small_radius']
            return(source['actor'],)if inside and p[3]==origin[3]and abs(p[2]-origin[2])<=self.rules['geometry']['height']else()
        if kind=='strings':
            return(source['actor'],)if self._strings_contact(p)else()
        if self.r.clock()<npc_shangshan_cast_until(source):return ()
        origin=job['origin'];dx,dy=p[0]-origin[0],p[1]-origin[1]
        if p[3]!=origin[3]or abs(p[2]-origin[2])>self.rules['geometry']['height']:return ()
        if kind=='basic':inside=math.hypot(dx,dy)<=job['length']
        else:
            along=dx*math.cos(job['direction'])+dy*math.sin(job['direction']);across=abs(-dx*math.sin(job['direction'])+dy*math.cos(job['direction']))
            inside=0<=along<=job['length']and across<=job['width']/2
        return(source['actor'],)if inside else()

    def _hit(self,kind,p,job_id):
        actors=self.contacts(kind,p,job_id)
        if not actors:return []
        job=self.jobs[job_id];ordinary=kind in('basic','direction','ranged');skill=job['skill_id']
        packets=self.r._attack(p,environment=TangqingfengHit(self,self.serial,actors,tuple(p),math.ceil(self.r.store.state.powers[0][1]*job['percent']/100),skill_id=skill,source_actor=job['source'],ordinary_skill=skill if ordinary else 0,kind=kind,job_id=job_id))
        if job_id not in self.jobs:packets.extend(self.cast_visuals.end(job_id,0x400))
        return packets

    def _resolved(self,kind,job_id):
        job=self.jobs.pop(job_id);now=self.r.clock();self.history.append(dict(kind=kind,at=now,source=job['source']))
        if kind=='blade'and self.sangye is not None and self.sangye['actor']==job['source']:self.sangye['next_blade']=now+self.rules['sangye']['tick_interval']
        elif kind=='strings':self.next_line_damage=now+self.rules['strings']['tick_interval'];self.line_trace=self.line_trace[-1:]

    def state(self):
        now=self.r.clock();text=f'P{self.phase+1}；三方向已出{len(self.directions)}/3'+('，已清除。'if self.direction_done else'。')
        if self.direction_deadline is not None:text+=f' 连清窗口{max(0,self.direction_deadline-now):.1f}秒。'
        if self.sangye is not None and self.sangye['hp'][0]>0:text+=(' 桑叶扩刃：内400厘米安全。'if self.sangye['enlarged']else f' 桑叶扩刃倒计时{max(0,self.sangye["blade_due"]-now):.1f}秒。')
        if self.xingren is not None and self.xingren['hp'][0]>0:text+=' 杏仁存活：每2秒治疗本体1%。'
        if self.ranged_started is not None:text+=f' 四远程强化{self.ranged_level}层，'+('已全清；'if self.ranged_cleared else'优先清除；')
        if self.lines_active:text+=' 三道儡丝已激活；按桑叶与三个锚点实际连线避让。'
        elif not math.isinf(self.line_due):text+=f' 八极阵约{max(0,self.line_due-now):.1f}秒后开启。'
        return dict(token=self.token,round=self.round,title='唐青枫 · 傀儡八极',text=text,operations=[])

    def interact(self,operation,token,round_id,command_id):raise ValueError('唐青枫机制由真实移动与战斗推进，无菜单代打')

    def poll(self):
        if not self.active():return self.cleanup()
        r=self.r;sample=r._sample()
        if sample is None:return []
        p=sample[0];now=r.clock();packets=[]
        if self.lines_active and self.sangye is not None and self.sangye['hp'][0]>0:self.line_trace=self._line_frames(p)
        if self.pending is not None:packets+=self._ground_poll();now=r.clock()
        if packets:return packets
        if not self.ground:
            z,layer=self.boss['physical'][2:];paths={key:[(*v['xy'],z,layer)]for key,v in self.spec['placements'].items()};self._request('layout',paths);return packets
        if self.phase<self.phase_target:
            packets+=self._event('phase:'+str(self.phase_target));self.phase=self.phase_target
            if self.phase==2 and not self.challenge:self.line_due=r.clock()+self.rules['strings']['windup'];self.line_warning=True;packets+=r._notice('40%进入末段：3秒后桑叶与三方向残骸连线，拉动桑叶改变线向。')
        if now>=self.next_sangye:packets+=self._spawn_sangye();now=r.clock()
        if packets:return packets
        packets+=self._poll_directions();now=r.clock()
        if packets:return packets
        if self.xingren_unlocked and not self.xingren_spawned:packets+=self._spawn_xingren();now=r.clock()
        if packets:return packets
        if self.phase==2 and self.challenge and self.ranged_started is None:packets+=self._enter_ranged();now=r.clock()
        if packets:return packets
        if self.sangye is not None:
            node=self.sangye
            if node['hp'][0]<=0:
                if self.sangye_death_handled!=node['actor']:
                    packets+=self._event('sangye-death');self.sangye_death_handled=node['actor'];self.next_sangye=r.clock()+self.rules['sangye']['respawn_after_death'];self.jobs={k:j for k,j in self.jobs.items()if j['source']!=node['actor']}
                    if self.lines_active:self.lines_active=False;self.line_warning=False;self.line_due=math.inf;self.line_trace=[]
            else:
                node.update(physical=self._position(node,now)[0],wire=self._position(node,now)[1])
                move_locked=now<npc_shangshan_move_until(node)
                if node['step']is not None:
                    if move_locked:
                        node['step']=None;packets.append(build_npc_stop(node['actor'],node['wire'],0.))
                    elif now>=node['step']['end_at']:node['step']=None
                if now>=node['blade_due']:
                    packets+=self._event('blade-size');now=r.clock();node['enlarged']=not node['enlarged'];node['blade_due']=now+self.rules['sangye']['enlarged_duration'if node['enlarged']else'countdown']
                    packets+=r._notice('桑叶刀刃放大12秒：进入400厘米内圈，400–1400厘米环带危险。'if node['enlarged']else'桑叶恢复小刃，下一轮20秒后放大。')
                if now>=node['next_blade']and not any(j['kind']=='blade'for j in self.jobs.values()):
                    packets+=self._event('blade-tick');self._job('blade',0,percent=self.rules['sangye']['damage_percent'],source=node['actor'],skill_id=109689)
                if not move_locked and now>=node['next_move']and node['step']is None and self.pending is None:
                    start=node['physical'];distance=math.dist(start[:2],p[:2]);ratio=min(1,self.rules['sangye']['path_max_length']/distance)if distance else 0
                    if distance>40 and p[3]==start[3]and abs(p[2]-start[2])<=self.rules['geometry']['height']:
                        end=tuple(start[i]+(p[i]-start[i])*ratio for i in range(3))+(start[3],);path=[tuple(start[j]+(end[j]-start[j])*i/4 for j in range(3))+(start[3],)for i in range(5)]
                        self._request('move',dict(sangye=path),actor=node['actor'])
        if self.xingren is not None and self.xingren['hp'][0]>0 and now>=self.next_heal:
            draft=copy.deepcopy(r.store.state);hp,maximum=draft.travel['instance']['hp'][str(self.boss['actor'])];healed=min(maximum,hp+math.ceil(maximum*self.rules['xingren']['heal_max_hp_percent']/100));draft.travel['instance']['hp'][str(self.boss['actor'])]=[healed,maximum]
            packets+=self._event('xingren-heal',draft);self.boss['hp']=(healed,maximum);self.next_heal=r.clock()+self.rules['xingren']['heal_interval'];packets.append(build_unit_powers(self.boss['actor'],hp=self.boss['hp']));now=r.clock()
        if self.ranged_started is not None:
            if not self.ranged_cleared and all(n['hp'][0]<=0 for n in self.ranged.values()):
                packets+=self._event('ranged-cleared');self.ranged_cleared=True
                if not self.line_delayed and max(self.death_times[n['actor']]for n in self.ranged.values())<=self.ranged_started+self.rules['ranged']['baji_window']:
                    self.line_delayed=True;self.line_warning=False;self.line_due=self.ranged_started+self.rules['ranged']['baji_window']+self.rules['ranged']['clear_delay'];packets+=r._notice('四远程已在45秒内清除，八极阵推迟至进入末段60秒。')
            if not self.ranged_cleared and now>=self.next_upgrade:
                packets+=self._event('ranged-upgrade');self.ranged_level+=1;self.next_upgrade=r.clock()+self.rules['ranged']['upgrade_interval'];packets+=r._notice(f'四远程已强化{self.ranged_level}层，实际攻击加伤并加快。')
        if not self.lines_active and not math.isinf(self.line_due):
            if not self.line_warning and now>=self.line_due-self.rules['strings']['windup']:
                packets+=self._event('strings-warning');self.line_warning=True;self.line_due=max(self.line_due,r.clock()+self.rules['strings']['windup']);packets+=r._notice('八极阵3秒后连线：按桑叶当前位置和三个儡丝锚准备避让。')
            if self.line_warning and r.clock()>=self.line_due and self.sangye is not None and self.sangye['hp'][0]>0:packets+=self._open_lines();now=r.clock()
        if self.lines_active and self.sangye is not None and self.sangye['hp'][0]>0 and now>=self.next_line_damage and not any(j['kind']=='strings'for j in self.jobs.values()):
            packets+=self._event('strings-tick');self._job('strings',0,percent=self.rules['strings']['damage_percent'],source=self.sangye['actor'],skill_id=109690)
        if self.lines_active:
            for instance,anchor in self.anchors.items():
                physical,wire=self._endpoint_pair(instance)
                if anchor['physical']!=physical or anchor['wire']!=wire:
                    anchor.update(physical=physical,wire=wire);packets.append(build_npc_stop(anchor['actor'],wire,0))
        for jid,job in tuple(self.jobs.items()):
            if job['kind']in('basic','direction','ranged'):
                source=self.boss if job['source']==self.boss['actor']else self.nodes.get(job['source'])
                if source is not None and r.clock()<npc_shangshan_cast_until(source):
                    packets+=self._event('cast-cancel:'+str(jid));self._resolved(job['kind'],jid)
                    return packets+self.cast_visuals.end(jid,0x200)
            if r.clock()<job['due']:continue
            if self.contacts(job['kind'],p,jid):return packets+self._hit(job['kind'],p,jid)
            packets+=self._event('miss:'+str(jid));self._resolved(job['kind'],jid)
            packets.extend(self.cast_visuals.end(jid,0x400))
        for kind,node in [('basic',self.boss),*((n['kind'],n)for n in self.nodes.values()if n['kind']in('direction','ranged'))]:
            ready=self.next_basic if kind=='basic'else node['next_attack']
            if node['hp'][0]<=0 or r.clock()<max(ready,npc_shangshan_cast_until(node)):continue
            conf=self.rules['basic'if kind=='basic'else'directional'if kind=='direction'else'ranged'];origin=node['physical'];direction=math.atan2(p[1]-origin[1],p[0]-origin[0]);factor=1+self.rules['ranged']['damage_add_per_level']*self.ranged_level if kind=='ranged'else 1
            packets+=self._event(kind+'-open');job=self._job(kind,conf['windup'],source=node['actor'],skill_id=conf['skill_id']if kind=='basic'else conf['offline_carrier_skill'],percent=0,origin=origin,direction=direction,length=conf['range']if kind=='basic'else conf['line_length'],width=conf.get('line_width',0),factor=factor)
            interval=conf['interval']if kind=='basic'else conf['attack_interval']if kind=='direction'else conf['base_interval']/factor
            if kind=='basic':self.next_basic=r.clock()+interval
            else:node['next_attack']=r.clock()+interval
            packets.append(self.cast_visuals.begin(r,job['id'],conf['skill_id']if kind=='basic'else conf['offline_carrier_skill'],node['actor'],routine=0x100,direction=direction))
        return packets

    def cleanup(self):
        if self.closed:return []
        self.closed=True;self.pending=None;self.jobs={};self.lines_active=False;self.lines_armed=False;self.line_trace=[]
        return [*self.cast_visuals.clear(),*(build_npc_leave(actor)for actor,node in self.nodes.items()if node['visible'])]
