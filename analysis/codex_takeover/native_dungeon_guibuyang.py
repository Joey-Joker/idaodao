"""鬼捕阳：背袭、真实回中半场刀、追犬及连续接触兽夹。"""
from dataclasses import dataclass,replace
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math,time,uuid
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from native_dungeon_packets import build_unit_powers,build_unit_dead,build_npc_stop,build_npc_walk_speed,_npc_ground_path
from native_dungeon_hazard import HazardHit
from native_zhenwu_visual_resources import npc_shangshan_cast_until, npc_shangshan_move_until
from skill_protocol import build_cast_visual_probe


@lru_cache(maxsize=1)
def resources():
    data=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/guibuyang.json').read_bytes())
    if data['schema']!='offline-document-guibuyang-v1':raise ValueError('鬼捕阳机制数据版本不符')
    return data


@dataclass(frozen=True)
class GuibuyangHit(HazardHit):
    kind:str='pounce'
    job_id:int=0

    @property
    def receipt(self):return f'guibuyang:{self.controller.token}:{self.kind}:{self.serial}'

    def validate(self):
        m=self.controller
        if m.r.document_mechanics is not m or not m.active()or m.serial!=self.serial:raise ValueError('鬼捕阳来袭来源已变化')
        if not self.actors or self.actors!=m.contacts(self.kind,self.position,self.job_id):raise ValueError('鬼捕阳来袭范围或时点已变化')
        if self.source is None or self.source['hp'][0]<=0 or self.source['actor']!=m.jobs[self.job_id]['source']:raise ValueError('鬼捕阳来袭单位已变化')

    def quote(self,defender,*,incoming,incoming_modifiers=None):
        self.validate();m=self.controller;r=m.r
        if self.ordinary_skill:
            from native_dungeon_damage import quote_npc_attack,POLICY
            data=r._npc_data();node=copy.deepcopy(data['nodes'][str(self.skill_id)]);node['selection'].update(distanceMin=0,distanceMax=100000,range=100000)
            plan=quote_npc_attack(self.skill_id,r._npc(self.source),defender,policy=POLICY,rng=r.rng,catalog_data=dict(data,nodes={**data['nodes'],str(self.skill_id):node}),aggregate_combo=False,incoming=incoming,incoming_modifiers=incoming_modifiers)
            plan.update(environmental=False,document_receipt=self.receipt,hazard_actors=self.actors);return plan
        plan=HazardHit.quote(self,defender,incoming=incoming,incoming_modifiers=None)
        plan['notes']=['鬼捕阳缺失扑咬/兽夹原回调的明确离线百分比；职业保护和解控走真实共享事务。'];return plan

    def prepare_shared(self,draft):
        if self.kind!='trap':return []
        m=self.controller
        if draft.travel['instance']['hp'][str(m.boss['actor'])][0]<=0:return []
        self.validate();node=m.nodes[m.jobs[self.job_id]['source']];ctx=draft.travel['instance']
        if ctx['hp'][str(node['actor'])]!=list(node['hp']):raise ValueError('兽夹消耗HP事务冲突')
        ctx['hp'][str(node['actor'])]=[0,1];ctx['dead'].append(node['actor'])
        return [build_npc_leave(node['actor'])]

    def committed(self):
        m=self.controller
        if self.receipt not in m.r.context['casts']:raise ValueError('鬼捕阳来袭尚未提交')
        m.serial+=1;m.round+=1;m._resolved(self.kind,self.job_id,hit=True)


class Guibuyang:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.mid=str(runtime.context['map_id']);self.challenge=self.mid in('11605','11607')
        self.spec=resources()['encounters'][self.mid];self.rules=resources()['rules'];self.token=uuid.uuid4().hex
        self.closed=False;self.failed=False;self.started=None;self.serial=1;self.round=0;self.generation=0
        self.phase=0;self.phase_target=0;self.dual_unlocked=False;self.centered=False;self.ground={}
        self.pending=None;self.retry=0;self.query_serial=0;self.nodes={};self.dogs={};self.traps={};self.trap_slots={};self.jobs={};self.job_serial=0
        self.next_basic=math.inf;self.next_blink=math.inf;self.next_slash=math.inf;self.next_wave=math.inf;self.wave=0;self.dual_started=False
        self.third_at=-math.inf;self.third_owner=None;self.third_generation=None;self.third_phase=None;self.third_packet=None;self.seen={}
        from native_dungeon_yuye_input import NativeYuye
        self.native=NativeYuye(self,'struggle')
        self.commands=[];self.struggle=0;self.last_struggle=-math.inf;self.last_frame=None;self.history=[];self.trap_results=[]

    def active(self):return not self.closed and not self.failed and self.r.active()and self.r.boss is self.boss and self.boss['hp'][0]>0 and self.r.store.state.powers[0][0]>0
    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):return None
    def block(self,job,position,plan):return None
    def action_committed(self):return []

    def _event(self,tag,draft=None):
        r=self.r
        if draft is None:draft=copy.deepcopy(r.store.state)
        receipt=f'guibuyang:{self.token}:{self.round}:{tag}'
        if receipt in r.context['casts']:raise ValueError('鬼捕阳事件重复提交')
        draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:]
        r._commit(draft);self.round+=1;return []

    def store_committed(self):
        if self.closed:return
        hp,maximum=self.r.context['hp'][str(self.boss['actor'])]
        if hp<=0:return
        if hp*100<=maximum*self.rules['phases']['p2_percent']:self.phase_target=1
        if self.challenge and hp*100<=maximum*self.rules['phases']['challenge_dual_percent']:self.dual_unlocked=True

    def prepare_death(self,draft,node):
        if node is not self.boss:return
        ctx=draft.travel['instance'];aux=set(self.nodes)
        for actor in aux:ctx['hp'].pop(str(actor),None)
        ctx['dead']=[actor for actor in ctx['dead']if actor not in aux]

    def project(self,c):
        if not self.active()or c.actor_id not in self.nodes or'guibuyang-document'in c.adapter_notes:return c
        node=self.nodes[c.actor_id];changes=dict(position=self._position(node,self.r.clock())[0],visible=node['visible'],enemy=node['kind']=='dog'and node['hp'][0]>0)
        if node['kind']=='trap':changes['hp_floor']=c.hp
        return replace(c,adapter_notes=(*c.adapter_notes,'guibuyang-document'),**changes)

    def _near(self,a,b,radius):return a[3]==b[3]and abs(a[2]-b[2])<=self.rules['geometry']['height']and math.dist(a[:2],b[:2])<=radius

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

    def _new_node(self,kind,slot,physical,wire,*,hits=0):
        self_generation=self.generation+1
        if kind=='dog':template=self.rules['dogs']['template_id'];a=self.spec['npcs'][str(template)]['attributes'];hp=self.rules['dogs']['max_hp'];dp=int(a['nMAX_DINGLI']);name='华英犬'
        else:
            a=resources()['original_bindings']['traps']['visual']['attributes'];template=int(a['dwNpcID']);hp=1;dp=0;name='铁蒺藜·'+slot
        actor=(2<<48)|int.from_bytes(hashlib.sha256(f'{self.token}:{kind}:{slot}:{self_generation}'.encode()).digest()[:6],'big')
        row=dict(boss_id=1,template_id=template,name=name,level=int(a['nLevel']),max_hp=hp,skills=[],original_definition=dict(attributes=a),position=dict(x=wire[0],y=wire[1],z=wire[2],layer=wire[3]))
        return dict(actor=actor,row=row,kind=kind,slot=slot,generation=self_generation,hp=(hp,hp),dingli=(dp,dp),physical=physical,wire=wire,step=None,visible=True,enemy=kind=='dog',service=kind=='trap',aggro=False,phase=0,next_attack=math.inf,skill_ready={},skill_index=0,last_move=0,target_is_boss=False,owned_facing_radians=0.,owned_facing_verified=True,owned_facing_origin='鬼捕阳已核地形离线机关',required_hits=hits,trap_hits=0,trap_actors=[])

    def _spawn_packet(self,node):
        a=node['row']['original_definition']['attributes'];w=node['wire'];friendly=node['kind']=='trap'
        return build_npc_spawn(NpcSpawn(node['actor'],node['row']['template_id'],*w[:3],layer=w[3],name=node['row']['name'],level=node['row']['level'],hp=node['hp'],camp=0 if friendly else int(a['dwGang']),nature=0 if friendly else int(a['dwAttitude'])))

    def _request(self,kind,paths,**extra):
        if self.pending is not None or self.r.clock()<self.retry:return
        points=[];layout=[]
        for owner,path in paths.items():
            for i,p in enumerate(path):points.append(dict(key=f'gby:{self.token}:{self.query_serial}:{owner}:{i}',x=round(p[0]),y=round(p[1]),layer=p[3]));layout.append((owner,i))
        ticket=self.r.terrain.request(self.r.scene,self.r.mall.actor,self.r.context['map_id'],points,self.boss['wire'][2])
        if ticket:self.pending=dict(kind=kind,paths=paths,points=points,layout=layout,ticket=ticket,answer=None,deadline=self.r.clock()+2,extra=extra);self.query_serial+=1
        else:self.retry=self.r.clock()+1

    def _cancel_ground(self):
        if self.pending is not None:
            self.r.terrain.cancel_height(self.pending['ticket'])
            self.pending=None

    def _ground_poll(self,p):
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
        if q['kind']=='dogs'and any(self.dogs[int(actor)]['hp'][0]>0 and self._position(self.dogs[int(actor)],now)[0]!=path[0]for actor,path in q['paths'].items()):valid=False
        if not valid:self._cancel_ground();self.retry=now+1;return []
        packets=[]
        if q['kind']=='layout':
            packets+=self._event('layout');now=r.clock();self.ground={key:(path[0],wires[key][0])for key,path in paths.items()};self.started=now;self.next_basic=now+self.rules['basic']['first'];self.next_blink=now+self.rules['p1_blink']['first']
            packets+=r._notice('鬼捕阳：背后突袭后侧移避刀；60%回中，半场刀预警后完成实际三段跳。华英犬需引过不同铁蒺藜，自己不要踩夹。')
        elif q['kind']in('blink','center'):
            kind=q['kind']
            if kind=='blink'and(self.phase_target or now<npc_shangshan_cast_until(self.boss)):return self._cancel_blink()
            physical,wire=paths['boss'][0],wires['boss'][0];direction=math.atan2(p[1]-physical[1],p[0]-physical[0])
            packets+=self._event(kind+'-land');now=r.clock();self.boss.update(physical=physical,wire=wire,owned_facing_radians=direction,owned_facing_verified=True)
            packets+=[build_cast_visual_probe(self.rules['p1_blink']['move_carrier'],self.boss['actor'],r.flow,routine=0x100),build_npc_stop(self.boss['actor'],wire,direction)]
            if kind=='center':
                self.centered=True;self.next_slash=now+self.rules['p2_slash']['first_after_center'];self.next_wave=now;packets+=r._notice('已回到场中固定站位；半场刀以预警方向为准，可侧移到安全半场或完成本轮三段跳。')
            else:
                conf=self.rules['p1_blink'];self._job('blink',conf['windup'],source=self.boss['actor'],skill_id=conf['hit_carrier'],percent=0,origin=physical,direction=direction,length=conf['line_length'],width=conf['line_width'])
                self.next_blink=now+conf['interval'];packets+=r._notice('狴犴破日：背袭落地，1.5秒后沿当前锁定矩形出刀，立即向前或侧方移出。')
        elif q['kind']=='dogs':
            packets+=self._event('dog-paths');now=r.clock()
            for actor,path in paths.items():
                node=self.dogs[int(actor)]
                if node['hp'][0]<=0 or now<npc_shangshan_move_until(node):continue
                wire=wires[actor];speed=self.rules['dogs']['chase_speed'];lengths=[math.dist(a[:3],b[:3])for a,b in zip(path,path[1:])]
                node['step']=dict(begin=now,end_at=now+sum(lengths)/speed,path=path,wires=wire,lengths=lengths,speed=speed);node['next_move']=max(node['step']['end_at'],now+self.rules['dogs']['path_interval'])
                direction=math.atan2(path[-1][1]-path[0][1],path[-1][0]-path[0][0]);packets += [build_npc_walk_speed(node['actor'],speed),_npc_ground_path(node['actor'],wire,direction,speed=speed)]
        self.pending=None;return packets

    def _cancel_blink(self):
        self._cancel_ground();self.jobs={k:j for k,j in self.jobs.items()if j['kind']!='blink'};return []

    def _wave(self,dual):
        r=self.r;created=[];retired=[];slots=[f'D{i+1}'for i in range(8)]if dual else[f'N{i+1}'for i in range(3)];required=self.rules['traps']['dual_hits_to_kill'if dual else'normal_hits_to_kill']
        for slot in slots:
            old=self.trap_slots.get(slot)
            if old is not None and old['hp'][0]>0:continue
            physical,wire=self.ground[slot];created.append(self._new_node('trap',slot,physical,wire))
            if old is not None:retired.append(old)
        for i in range(2 if dual else 1):
            physical,wire=self.ground[f'dog{i}'];created.append(self._new_node('dog',f'{self.wave+1}:{i+1}',physical,wire,hits=required))
        draft=copy.deepcopy(r.store.state);ctx=draft.travel['instance'];removed={n['actor']for n in retired}
        for node in created:ctx['hp'][str(node['actor'])]=list(node['hp'])
        for actor in removed:ctx['hp'].pop(str(actor),None)
        ctx['dead']=[actor for actor in ctx['dead']if actor not in removed]
        packets=self._event('wave:'+str(self.wave+1),draft);now=r.clock()
        for old in retired:self.nodes.pop(old['actor']);r.dungeon_units.pop(old['actor']);self.traps.pop(old['actor'])
        for node in created:
            self.nodes[node['actor']]=node;r.dungeon_units[node['actor']]=node;node.update(born=now,active_after=now+self.rules['dogs']['spawn_grace']if node['kind']=='dog'else now+self.rules['traps']['arming_warning'],next_move=now+self.rules['dogs']['spawn_grace'],next_pounce=now+self.rules['dogs']['spawn_grace'])
            if node['kind']=='dog':self.dogs[node['actor']]=node
            else:self.traps[node['actor']]=node;self.trap_slots[node['slot']]=node
            packets.append(self._spawn_packet(node))
        self.generation+=1;self.wave+=1;self.next_wave=now+self.rules['dogs']['dual_interval']if dual else math.inf
        if dual:self.dual_started=True
        return packets+r._notice('双犬新波：各需4个不同夹；8个夹位补充后2秒生效，30秒后继续来犬。'if dual else'一只华英犬与3个铁蒺藜已出现；夹子2秒后生效，犬3秒后开始追击。')

    def _job(self,kind,warning,**extra):
        self.job_serial+=1;now=self.r.clock();job=dict(id=self.job_serial,kind=kind,opened=now,due=now+warning,visual_flow=None);job.update(extra);self.jobs[job['id']]=job;return job

    def _cancel_visual(self,job):
        if job['visual_flow'] is None:return []
        return [build_cast_visual_probe(job['skill_id'],job['source'],job['visual_flow'],routine=0x200,caster_direction=job['direction'])]

    def _air(self):
        r=self.r;s=r.entry_sample(r.scene,r.mall.actor,r.context['map_id'])
        if s is None:return None
        from native_air_fact import project
        return project(dict(scope=(r.mall.actor,r.context['map_id'],r.scene,r.instance)),s).get('original_native_is_air')

    def accepted(self,key,cast):
        r=self.r;e=getattr(r.c.active[0],'entry_skills',None)
        if not self.active()or e is None or key[0]!=1101391 or r.casts.get(key)is not cast or not cast['charged']or not cast['accepted']or self.seen.get(key)==id(cast):return []
        if cast['instance']!=r.instance or cast['scene']!=r.scene or cast.get('entry_controller')!=id(e)or cast.get('entry_generation')!=e.generation:return []
        phases=[(raw,p)for raw,p in e.issued.items()if p['root']==key[0]and p['flow']==key[1]and p['kind']=='default'and p.get('done')and e.authorize(raw)is p and'native45_committed_at'in p]
        if not phases:return []
        raw,p=phases[0]
        if f'entry:{cast["entry_prefix"]}:{p["ordinal"]}:{p["skill"]}'not in r.context['casts']:raise ValueError('三段跳缺成功提交凭据')
        self.third_at=p['native45_committed_at'];self.third_owner=e;self.third_generation=e.generation;self.third_phase=p;self.third_packet=raw;self.seen[key]=id(cast)
        while len(self.seen)>256:del self.seen[next(iter(self.seen))]
        return []

    def _third_air(self,job):
        e=getattr(self.r.c.active[0],'entry_skills',None)
        return self.third_at>=job['opened']and e is not None and e is self.third_owner and e.generation==self.third_generation and e.authorize(self.third_packet)is self.third_phase and 0<=self.r.clock()-self.third_at<=3 and self._air()is True

    def _segment_contact(self,a,b,center,radius):
        if a[3]!=b[3]or a[3]!=center[3]:return None
        dx,dy=b[0]-a[0],b[1]-a[1];x,y=a[0]-center[0],a[1]-center[1];aa=dx*dx+dy*dy;bb=2*(x*dx+y*dy);cc=x*x+y*y-radius*radius;lo,hi=0.,1.
        if aa:
            disc=bb*bb-4*aa*cc
            if disc<0:return None
            lo=max(lo,(-bb-math.sqrt(disc))/(2*aa));hi=min(hi,(-bb+math.sqrt(disc))/(2*aa))
        elif cc>0:return None
        dz=b[2]-a[2];z=a[2]-center[2];height=self.rules['geometry']['height']
        if dz:
            limits=sorted(((-height-z)/dz,(height-z)/dz));lo=max(lo,limits[0]);hi=min(hi,limits[1])
        elif abs(z)>height:return None
        return lo if lo<=hi else None

    def _trap_contacts(self,p):
        now=self.r.clock();start,player,dogs=self.last_frame if self.last_frame is not None else(now,tuple(p),{})
        paths={self.r.mall.actor:[(start,player),(now,tuple(p))]}
        for actor,node in self.dogs.items():
            if node['hp'][0]<=0:continue
            begin=max(start,node['active_after']);end=self._position(node,now)[0]
            if begin>now:continue
            points=[(begin,dogs[actor]if actor in dogs and begin==start else self._position(node,begin)[0])];step=node['step']
            if step is not None:
                when=step['begin']
                if begin<when<now:points.append((when,step['path'][0]))
                for length,pos in zip(step['lengths'],step['path'][1:]):
                    when+=length/step['speed']
                    if begin<when<now:points.append((when,pos))
            paths[actor]=points+[(now,end)]
        hits=[];reserved={j['source']for j in self.jobs.values()if j['kind']=='trap'}
        for trap in self.traps.values():
            if trap['hp'][0]<=0 or now<trap['active_after']or trap['actor']in reserved:continue
            for actor,path in paths.items():
                for(a_at,a),(b_at,b)in zip(path,path[1:]):
                    begin=max(a_at,trap['active_after'])
                    if begin>b_at:continue
                    if begin>a_at and b_at>a_at:
                        t=(begin-a_at)/(b_at-a_at);a=tuple(a[i]+t*(b[i]-a[i])for i in range(3))+(a[3],)
                    fraction=self._segment_contact(a,b,trap['physical'],self.rules['traps']['trigger_radius'])
                    if fraction is not None:hits.append((begin+(b_at-begin)*fraction,0 if actor==self.r.mall.actor else 1,actor,trap['actor']));break
        return sorted(hits)

    def _consume_dog_trap(self,contact):
        at,_,actor,trap_actor=contact;r=self.r;dog=self.dogs[actor];trap=self.nodes[trap_actor];draft=copy.deepcopy(r.store.state);ctx=draft.travel['instance']
        if ctx['hp'][str(actor)]!=list(dog['hp'])or ctx['hp'][str(trap_actor)]!=[1,1]:raise ValueError('华英犬踩夹HP事务冲突')
        damage=math.ceil(dog['hp'][1]/dog['required_hits']);after=max(0,dog['hp'][0]-damage);ctx['hp'][str(actor)]=[after,dog['hp'][1]];ctx['hp'][str(trap_actor)]=[0,1];ctx['dead'].append(trap_actor)
        if after==0:
            from native_dungeon_units import prepare_death
            prepare_death(r,draft,dog,r.rng)
        packets=self._event('dog-trap:'+str(trap_actor),draft);dog['hp']=(after,dog['hp'][1]);trap['hp']=(0,1);trap['visible']=False;dog['trap_hits']+=1;dog['trap_actors'].append(trap_actor)
        packets.extend([build_npc_leave(trap_actor),build_unit_powers(actor,hp=dog['hp'])]);self.trap_results.append(dict(trap=trap_actor,target=actor,at=at,kind='dog',hp=dog['hp']))
        if after==0:
            dog['visible']=False;self.jobs={k:j for k,j in self.jobs.items()if j['source']!=actor};packets.extend([build_unit_dead(actor,timestamp=int(time.time())),build_npc_leave(actor)])
        return packets+r._notice(f'华英犬已中夹{dog["trap_hits"]}/{dog["required_hits"]}'+('，已夹死。'if after==0 else'，继续引向未消耗夹位。'))

    def contacts(self,kind,p,job_id=0):
        job=self.jobs.get(job_id)
        if job is None or job['kind']!=kind or self.r.clock()<job['due']:return ()
        source=self.boss if job['source']==self.boss['actor']else self.nodes.get(job['source'])
        if source is None or source['hp'][0]<=0 or source is not self.boss and not source['visible']:return ()
        if kind=='trap':
            return(source['actor'],)if job['contact'][2:]==(self.r.mall.actor,source['actor'])else()
        entry=getattr(self.r.c.active[0],'entry_skills',None)
        if entry is not None and entry.controlled(source['actor'],include_npc_suppression=kind!='pounce'):return ()
        if kind in('basic','blink','slash')and self.r.clock()<npc_shangshan_cast_until(source):return ()
        if kind=='pounce':return(source['actor'],)if self._near(p,self._position(source,self.r.clock())[0],self.rules['dogs']['pounce_range'])else()
        origin=job['origin'];dx,dy=p[0]-origin[0],p[1]-origin[1]
        if p[3]!=origin[3]or abs(p[2]-origin[2])>self.rules['geometry']['height']:return ()
        along=dx*math.cos(job['direction'])+dy*math.sin(job['direction']);across=abs(-dx*math.sin(job['direction'])+dy*math.cos(job['direction']))
        if kind=='blink':inside=0<=along<=job['length']and across<=job['width']/2
        else:inside=math.hypot(dx,dy)<=job['radius']and(math.hypot(dx,dy)==0 or along/math.hypot(dx,dy)>=math.cos(math.radians(job['angle']/2)))
        if kind=='slash'and self._third_air(job):inside=False
        return(source['actor'],)if inside else()

    def _hit(self,kind,p,job_id):
        actors=self.contacts(kind,p,job_id)
        if not actors:return []
        job=self.jobs[job_id];ordinary=kind in('basic','blink','slash');skill=job['skill_id']
        return self.r._attack(p,environment=GuibuyangHit(self,self.serial,actors,tuple(p),math.ceil(self.r.store.state.powers[0][1]*job['percent']/100),skill_id=skill,source_actor=job['source'],ordinary_skill=skill if ordinary else 0,kind=kind,job_id=job_id))

    def _resolved(self,kind,job_id,*,hit=False):
        job=self.jobs.pop(job_id);now=self.r.clock();self.history.append(dict(kind=kind,at=now,source=job['source'],hit=hit))
        if kind=='pounce':
            node=self.dogs[job['source']];node['next_move']=now;node['next_pounce']=now+self.rules['dogs']['pounce_cooldown'];self.struggle=0;self.last_struggle=-math.inf
        elif kind=='trap'and hit:
            node=self.nodes[job['source']];node['hp']=(0,1);node['visible']=False;self.trap_results.append(dict(trap=node['actor'],target=self.r.mall.actor,at=job['contact'][0],kind='player'))
        elif kind=='slash':self.third_at=-math.inf

    def _bound(self):
        c=self.r.document_control
        return c.actor==self.boss['actor']and c.label=='华英犬扑咬束缚'and self.r.clock()<c.stagger_until

    def state(self, *, native=False):
        from native_dungeon_yuye_view import guibuyang as geometry
        if not self.active():return None
        now=self.r.clock();text=f'P{self.phase+1}'+('；已回中固定站位。'if self.centered else'；正准备回中。'if self.phase else'；注意身后狴犴破日。')
        if self.phase:text+=f' 存活华英犬{sum(n["hp"][0]>0 for n in self.dogs.values())}只，未消耗夹{sum(n["hp"][0]>0 for n in self.traps.values())}个。'
        if self.dual_started:text+=f' 下一波双犬{max(0,self.next_wave-now):.1f}秒。'
        bound=self._bound()
        if bound:text+=f' 扑咬束缚：连续挣脱{self.struggle}/3，或使用实际职业解控。'
        return dict(token=self.token,round=self.round,title='鬼捕阳 · 引犬入夹',text=text,operations=[dict(id='struggle',label='挣脱一次（原生技能或此按钮）',enabled=bound and now>=self.last_struggle+self.rules['dogs']['struggle_min_interval'])],geometry=geometry(self))

    def interact(self,operation,token,round_id,command_id,*,native=False):
        if not self.active()or token!=self.token or round_id!=self.round or type(command_id)is not str or not command_id or len(command_id)>160 or command_id in self.commands:raise ValueError('鬼捕阳挣脱指令已过期')
        if operation!='struggle'or not self._bound()or self.r.clock()<self.last_struggle+self.rules['dogs']['struggle_min_interval']:raise ValueError('当前不能继续挣脱')
        packets=self._event('struggle:'+command_id);self.commands=(self.commands+[command_id])[-256:];self.last_struggle=self.r.clock();self.struggle+=1
        if self.struggle>=self.rules['dogs']['struggle_presses']:self.r.document_control.stagger_until=0;packets+=self.r._notice('已完成三次挣脱，华英犬束缚解除。')
        return packets+([] if native else self.native.sync())

    def poll(self):
        packets=self._poll()
        return packets+self.native.sync()

    def _change_phase(self):
        if not self.phase_target or self.phase:return []
        packets=self._event('phase:1')
        self.phase=1
        for jid,job in tuple(self.jobs.items()):
            if job['kind'] in ('blink','basic'):
                packets.extend(self._cancel_visual(job))
                self.jobs.pop(jid)
        self.next_blink=math.inf
        if self.pending is not None and self.pending['kind']=='blink':self._cancel_ground()
        return packets

    def poll_without_position(self):
        packets=self._change_phase()
        now=self.r.clock()
        if self.pending is not None and now>self.pending['deadline']:
            self._cancel_ground()
            self.retry=now+1
        return packets

    def _poll(self):
        if not self.active():return self.cleanup()
        r=self.r;sample=r._sample()
        if sample is None:return self.poll_without_position()
        p=sample[0];now=r.clock();packets=self._change_phase()
        if packets:return packets
        if self.pending is not None:
            packets+=self._ground_poll(p);now=r.clock()
            if packets:return packets
        if not self.ground:
            x,y=self.rules['geometry']['center_by_map'][self.mid];z,layer=self.boss['physical'][2:];paths={'center':[(x,y,z,layer)]}
            for i in range(3):a=math.tau*i/3;paths[f'N{i+1}']=[(x+1200*math.cos(a),y+1200*math.sin(a),z,layer)]
            for i in range(8):a=math.tau*(i%4)/4+(math.pi/4 if i>=4 else 0);radius=1000 if i<4 else 1500;paths[f'D{i+1}']=[(x+radius*math.cos(a),y+radius*math.sin(a),z,layer)]
            paths.update({f'dog{i}':[(x+dx,y+dy,z,layer)]for i,(dx,dy)in enumerate(self.rules['dogs']['spawn_offsets_cm'])});self._request('layout',paths);return packets
        if self.phase and not self.centered:
            self._request('center',dict(boss=[self.ground['center'][0]]))
        elif self.phase and(self.dual_unlocked and not self.dual_started or now>=self.next_wave):return packets+self._wave(self.dual_unlocked)
        for jid,job in self.jobs.items():
            if job['kind']=='trap':return packets+self._hit('trap',p,jid)
        contacts=self._trap_contacts(p)
        if contacts:
            contact=contacts[0]
            if contact[2]!=r.mall.actor:return packets+self._consume_dog_trap(contact)
            trap=self.nodes[contact[3]];existing=next((j for j in self.jobs.values()if j['kind']=='trap'and j['source']==trap['actor']),None)
            if existing is None:
                packets+=self._event('trap-contact:'+str(trap['actor']));existing=self._job('trap',0,source=trap['actor'],skill_id=112324,percent=self.rules['traps']['player_damage_percent'],contact=contact)
            return packets+self._hit('trap',p,existing['id'])
        cast_locked=now<npc_shangshan_cast_until(self.boss);entry=getattr(r.c.active[0],'entry_skills',None)
        boss_controlled=cast_locked or bool(entry and entry.controlled(self.boss['actor']))
        for jid,job in tuple(self.jobs.items()):
            if boss_controlled and job['kind'] in ('basic','blink','slash'):
                packets+=self._event('cast-cancel:'+str(jid));self._resolved(job['kind'],jid)
                return packets+self._cancel_visual(job)
            if r.clock()<job['due']:continue
            if self.contacts(job['kind'],p,jid):return packets+self._hit(job['kind'],p,jid)
            packets+=self._event('miss:'+str(jid));self._resolved(job['kind'],jid)
        paths={}
        for actor,node in self.dogs.items():
            if node['hp'][0]<=0:
                self.jobs={k:j for k,j in self.jobs.items()if j['source']!=actor};continue
            physical,wire=self._position(node,now);node.update(physical=physical,wire=wire)
            if node['step']is not None and now>=node['step']['end_at']:node['step']=None
            if now<node['active_after']:continue
            controlled=entry is not None and entry.controlled(actor,include_npc_suppression=False)
            move_locked=now<npc_shangshan_move_until(node)
            if (controlled or move_locked)and node['step']is not None:
                node['step']=None;packets.append(build_npc_stop(actor,wire,0))
            if controlled:continue
            if any(j['kind']=='pounce'and j['source']==actor for j in self.jobs.values()):continue
            if now>=node['next_pounce']and self._near(p,physical,self.rules['dogs']['pounce_range']):
                packets+=self._event('pounce-open:'+str(actor));node['step']=None;node['next_move']=math.inf;self._job('pounce',self.rules['dogs']['pounce_windup'],source=actor,skill_id=112334,percent=self.rules['dogs']['pounce_damage_percent']);packets.append(build_npc_stop(actor,wire,0));return packets
            if not move_locked and now>=node['next_move']and node['step']is None and self.pending is None and p[3]==physical[3]and abs(p[2]-physical[2])<=self.rules['geometry']['height']:
                distance=math.dist(physical[:2],p[:2]);ratio=min(1,self.rules['dogs']['path_max_length']/distance)if distance else 0
                if distance>40:
                    end=tuple(physical[i]+(p[i]-physical[i])*ratio for i in range(3))+(physical[3],);paths[str(actor)]=[tuple(physical[j]+(end[j]-physical[j])*i/4 for j in range(3))+(physical[3],)for i in range(5)]
        if paths:self._request('dogs',paths)
        if not self.phase and not cast_locked and now>=self.next_blink and self.pending is None:
            from native_facing_fact import project
            pose=r.terrain.player_sample(r.scene,r.mall.actor,r.context['map_id']);facts=project(dict(scope=(r.mall.actor,r.context['map_id'],r.scene,r.instance)),pose)
            if 'original_native_facing'in facts:
                unit=facts['original_native_facing'];distance=self.rules['p1_blink']['behind_distance'];self._request('blink',dict(boss=[(p[0]-unit[0]*distance,p[1]-unit[1]*distance,p[2],p[3])]))
        for kind,ready in(('basic',self.next_basic),('slash',self.next_slash)):
            if now<ready or boss_controlled or kind=='slash'and not self.centered:continue
            conf=self.rules['basic'if kind=='basic'else'p2_slash'];origin=self.boss['physical'];direction=math.atan2(p[1]-origin[1],p[0]-origin[0])
            packets+=self._event(kind+'-open');r.flow=(r.flow+1)&65535;self._job(kind,conf['windup'],source=self.boss['actor'],skill_id=conf['skill_id'],percent=0,origin=origin,direction=direction,radius=conf['range']if kind=='basic'else conf['radius'],angle=conf['angle'],visual_flow=r.flow)
            if kind=='basic':self.next_basic=r.clock()+conf['interval']
            else:self.next_slash=r.clock()+conf['interval'];packets+=r._notice('半场狴犴破日：1.87秒后按当前方向出刀，立即离开该半场或完成本轮三段跳。')
            packets.append(build_cast_visual_probe(conf['skill_id'],self.boss['actor'],r.flow,routine=0x100,caster_direction=direction))
            break
        self.last_frame=(r.clock(),tuple(p),{a:self._position(n,r.clock())[0]for a,n in self.dogs.items()if n['hp'][0]>0})
        return packets

    def cleanup(self, *, send_leave=True):
        if self.closed:return self.native.clear()
        packets=[packet for job in self.jobs.values()for packet in self._cancel_visual(job)]
        packets.extend(self.native.clear())
        self.closed=True;self._cancel_ground();self.jobs={};self.last_frame=None
        control=self.r.document_control
        if control.actor==self.boss['actor']and control.label=='华英犬扑咬束缚':control.stagger_until=0
        if send_leave:packets.extend(build_npc_leave(actor) for actor,node in self.nodes.items() if node['visible'])
        for actor,node in self.nodes.items():
            node['visible']=False;node['step']=None
            if self.r.dungeon_units.get(actor) is node:self.r.dungeon_units.pop(actor)
        return packets
