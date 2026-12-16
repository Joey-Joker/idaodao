"""离玉堂：真实八名援兵、背刺流血、勘破和离线队友分摊。"""
from dataclasses import dataclass,replace
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math,time,uuid
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from native_dungeon_packets import build_unit_powers,build_unit_dead,build_npc_stop,build_npc_walk_speed,_npc_ground_path
from native_dungeon_hazard import HazardHit
from native_zhenwu_visual_resources import npc_shangshan_cast_until
from native_dungeon_cast_visuals import CastVisuals
from native_dungeon_donghai_input import DonghaiInput, REVEAL

def saved_actors(q):
    return set(q['support'].values())|{a for batch in q['batches']for a in batch.values()}|({q['elite']}if q['elite']else set())


def validate_saved(q,ctx):
    numbers={'phase','elite','batch_ms','stab_ms','mode_ms','bleed_ms','bleed_ticks','heal_ms','hot_ticks','combo_ms'}
    if ((ctx['map_id'],ctx['plane_id'])not in ((11602,512002),(11603,512003))
            or type(q)is not dict or set(q)!=numbers|{'support','batches','mode','position','arrival','combo'}):
        raise ValueError('离玉堂存档或地图不符')
    if (any(type(q[k])is not int or q[k]<0 for k in numbers)or q['phase']>1 or q['bleed_ticks']>4 or q['hot_ticks']>5
            or q['mode']not in ('idle','backstab','reveal-wait','reveal-warning','arrival','reveal','exposed')
            or q['combo']not in ('idle','bomb','flash')or ctx['map_id']==11602 and q['combo']!='idle'):
        raise ValueError('离玉堂阶段或计时不符')
    if (type(q['support'])is not dict or set(q['support'])!={'guide','guard'}
            or type(q['batches'])is not list or len(q['batches'])>4
            or any(type(b)is not dict or set(b)!={'shield','throw'}for b in q['batches'])
            or any(type(a)is not int for group in [q['support'],*q['batches']]for a in group.values())):
        raise ValueError('离玉堂助手或援兵不符')
    actors=saved_actors(q)
    if len(actors)!=2+2*len(q['batches'])+int(bool(q['elite']))or any(str(a)not in ctx['hp']for a in actors):
        raise ValueError('离玉堂附属单位气血不符')
    for point in (q['position'],q['arrival']):
        if point is not None and (type(point)is not list or len(point)!=4 or type(point[3])is not int
                or any(type(v)not in(int,float)or not math.isfinite(v)for v in point[:3])):
            raise ValueError('离玉堂背刺或显形位置不符')
    if q['mode']=='reveal'and q['arrival']is None or q['mode']=='backstab'and q['position']is None:
        raise ValueError('离玉堂当前阶段缺少位置')


@lru_cache(maxsize=1)
def resources():
    d=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/liyutang.json').read_bytes())
    if d['schema']!='offline-document-liyutang-v1':raise ValueError('离玉堂机制数据版本不符')
    return d

@dataclass(frozen=True)
class LiyutangHit(HazardHit):
    kind:str='backstab'
    job_id:int=0
    shares:tuple=()
    sampled_at:float|None=None

    @property
    def receipt(self):return f'liyutang:{self.controller.token}:{self.kind}:{self.serial}'

    def validate(self):
        m=self.controller
        if m.r.document_mechanics is not m or not m.active()or m.serial!=self.serial or not self.actors or self.actors!=m.contacts(self.kind,self.position,self.job_id):raise ValueError('离玉堂来袭凭据已变化')
        if self.kind in('bomb','flash')and self.shares!=m.share_snapshot(self.position,self.sampled_at):raise ValueError('离玉堂分摊队友或气血已变化')

    def quote(self,defender,*,incoming,incoming_modifiers=None):
        if self.kind=='basic':
            self.validate()
            from native_dungeon_damage import quote_npc_attack,POLICY
            r=self.controller.r;data=r._npc_data();node=copy.deepcopy(data['nodes'][str(self.skill_id)]);node['selection'].update(distanceMin=0,distanceMax=100000,range=100000)
            q=quote_npc_attack(self.skill_id,r._npc(),defender,policy=POLICY,rng=r.rng,catalog_data=dict(data,nodes={**data['nodes'],str(self.skill_id):node}),aggregate_combo=False,incoming=incoming,incoming_modifiers=incoming_modifiers)
            q.update(document_receipt=self.receipt,hazard_actors=self.actors);return q
        q=HazardHit.quote(self,defender,incoming=incoming,incoming_modifiers=None)
        q['notes']=['离玉堂附件机制明确离线百分比；真实职业防御处理玩家伤害，存活助手与玩家当段距离决定分摊。'];return q

    def prepare_shared(self,proposed):
        m=self.controller;r=m.r;ctx=proposed.travel['instance']
        if ctx['hp'][str(m.boss['actor'])][0]<=0:return []
        q=ctx['liyutang']
        if self.kind=='backstab':q.update(mode='reveal-wait',mode_ms=m._stamp(2),bleed_ms=m._stamp(),bleed_ticks=0)
        elif self.kind=='teleport':q.update(mode='arrival',mode_ms=m._stamp(10))
        elif self.kind=='bleed':
            q['bleed_ticks']=(m.bleed['ticks']+1)%5
            if not q['bleed_ticks']:q['bleed_ms']=0
        elif self.kind=='bomb':q.update(combo='flash',combo_ms=m._stamp(.35))
        elif self.kind=='flash':q.update(combo='idle',combo_ms=m._stamp(45))
        if self.kind not in('bomb','flash'):return []
        self.validate();packets=[]
        from native_dungeon_units import prepare_death
        for actor,hp,maximum in self.shares:
            n=m.support[actor]
            if ctx['hp'][str(actor)]!=[hp,maximum]:raise ValueError('离玉堂助手分摊事务冲突')
            after=max(0,hp-self.damage);ctx['hp'][str(actor)]=[after,maximum]
            packets.append(build_unit_powers(actor,hp=(after,maximum),dingli=n['dingli']))
            if after==0:prepare_death(r,proposed,n,r.rng);packets.extend((build_unit_dead(actor,timestamp=int(time.time())),build_npc_leave(actor)))
        return packets

    def committed(self):
        m=self.controller
        if self.receipt not in m.r.context['casts']:raise ValueError('离玉堂来袭尚未成功提交')
        m.serial+=1
        if m.r.context['hp'][str(m.boss['actor'])][0]<=0:return
        m._resolved(self.kind,self.job_id)

class Liyutang:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.boss['visible']=True;self.spec=resources()['encounters'][str(runtime.context['map_id'])];self.rules=resources()['rules'];self.challenge=runtime.context['map_id']==11603
        self.token=uuid.uuid4().hex;self.round=0;self.serial=1;self.event_serial=0;self.closed=False;self.failed=False;self.phase=0;self.started=None
        self.pending=None;self.query_serial=0;self.retry=0;self.ground={};self.adds={};self.support={};self.elite=None;self.batch=0;self.next_batch=math.inf
        self.p2_pending=False;self.combo_eligible=False;self.last_hp=runtime.context['hp'][str(self.boss['actor'])][0];self.jobs={};self.job_serial=0
        self.mode='idle';self.hidden=False;self.next_backstab=math.inf;self.reveal_due=math.inf;self.reveal=None;self.exposed_until=0;self.cycle_count=0;self.bleed=None;self.bleed_ticks=0
        self.teleport_origin=None;self.teleport_path=None;self.teleport_target=None;self.arrival_due=math.inf;self.next_combo=math.inf;self.combo=None;self.combo_count=0
        self.heal_ready=0;self.hot=None;self.heals=0;self.next_basic=math.inf;self.history=[]
        self.cast_visuals=CastVisuals()
        self.native=DonghaiInput(self,REVEAL)
        if 'liyutang'in runtime.context:
            q=runtime.context['liyutang'];self.phase=q['phase'];self.mode=q['mode'];self.batch=len(q['batches'])
            self.hidden=bool(self.phase and self.mode!='exposed');self.boss['visible']=not self.hidden or self.mode=='backstab'
            self.boss['aggro']=True

    def _stamp(self,seconds=0):
        return round((self.r.store.wall_clock()+seconds)*1000)

    def _when(self,stamp):
        return self.r.clock()+(stamp-self._stamp())/1000

    def active(self):return not self.closed and not self.failed and self.r.active()and self.r.boss is self.boss and self.boss['hp'][0]>0 and self.r.store.state.powers[0][0]>0
    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):return None
    def block(self,job,position,plan):return None
    def accepted(self,key,cast):return []
    def _near(self,p,q,radius):return p[3]==q[3]and abs(p[2]-q[2])<=300 and math.dist(p[:2],q[:2])<=radius

    def _controlled(self):
        e=getattr(self.r.c.active[0],'entry_skills',None)
        return bool(e and e.controlled(self.r.mall.actor))or self.r.clock()<self.r.document_control.stagger_until

    def _event(self,tag,draft=None,**progress):
        if draft is None:draft=copy.deepcopy(self.r.store.state)
        receipt=f'liyutang:{self.token}:event:{self.event_serial}:{tag}'
        if receipt in self.r.context['casts']:raise ValueError('离玉堂事件重复提交')
        ctx=draft.travel['instance'];ctx['casts']=(ctx['casts']+[receipt])[-256:]
        if progress:ctx.setdefault('liyutang',{}).update(progress)
        self.r._commit(draft);self.event_serial+=1
        if tag.startswith(('reveal:','heal:'))or tag in ('reveal-arrival','reveal-missed','reveal-end'):self.round+=1

    def store_committed(self):
        if self.closed:return
        ctx=self.r.context;key=str(self.boss['actor'])
        if key not in ctx['hp']:return
        hp=ctx['hp'][key][0];maximum=self.boss['hp'][1]
        if hp<=0:self.jobs={};self._cancel_pending();self.reveal=None;self.combo=None;self.bleed=None;self.hot=None;self.p2_pending=False;return
        if self.phase==0 and hp*100<=maximum*60:self.p2_pending=True
        if self.challenge and hp*100<=maximum*50 and not self.combo_eligible:self.combo_eligible=True;self.next_combo=self.r.clock()
        self.last_hp=hp
        nodes={**self.adds,**self.support}
        if self.elite is not None:nodes[self.elite['actor']]=self.elite
        present={a for a in nodes if str(a)in ctx['hp']}
        if not present:return
        if len(present)!=len(nodes):raise ValueError('离玉堂持久单位只移除了部分实体')
        for actor,n in nodes.items():
            n['hp']=tuple(ctx['hp'][str(actor)])
            if actor in self.support and n['hp'][0]<=0:n['visible']=False;n['step']=None

    def prepare_death(self,draft,node):
        if node['actor']!=self.boss['actor']:return
        ctx=draft.travel['instance'];aux=set(self.r.dungeon_units)-{self.boss['actor']}
        if 'liyutang'in ctx:aux.update(saved_actors(ctx.pop('liyutang')))
        for actor in aux:ctx['hp'].pop(str(actor),None)
        ctx['dead']=[actor for actor in ctx['dead']if actor not in aux]

    def project(self,c):
        if not self.active():return c
        if c.actor_id==self.boss['actor']:
            return replace(c,visible=self.boss['visible'],adapter_notes=(*c.adapter_notes,'liyutang-document-visibility'))
        if self.elite is not None and c.actor_id==self.elite['actor']:
            return replace(c,visible=self.elite['visible'],adapter_notes=(*c.adapter_notes,'liyutang-document-visibility'))
        return c

    def _node(self,kind,key,p,w):
        aconf=self.rules['adds'];mid=str(self.r.context['map_id']);template=aconf['primary_templates'][mid][kind]if kind in('shield','throw')else aconf['elite_templates'][mid]if kind=='elite'else 20184421 if kind=='guide'else 20184418
        a=self.spec['npcs'][str(template)]['attributes'];friend=kind in('guide','guard');hp=self.r.store.state.powers[0][1]if friend else int(a['nMAX_HP']);dp=0 if friend else int(a['nMAX_DINGLI'])
        actor=(2<<48)|int.from_bytes(hashlib.sha256(f'{self.token}:{key}'.encode()).digest()[:6],'big');name={'guide':'子桑不墨·离线疗伤','guard':'护卫·离线分摊','shield':'刀盾兵·盾击','throw':'刺客·投刃','elite':'精锐刺客'}[kind]
        row=dict(boss_id=1,template_id=template,name=name,level=int(a['nLevel']),max_hp=hp,skills=[],original_definition=dict(attributes=a),position=dict(x=w[0],y=w[1],z=w[2],layer=w[3]))
        return dict(actor=actor,row=row,hp=(hp,hp),dingli=(dp,dp),kind=kind,physical=p,wire=w,spawn_physical=p,spawn_wire=w,step=None,visible=True,enemy=not friend,service=friend,aggro=False,phase=0,next_attack=math.inf,skill_ready={},skill_index=0,last_move=0,target_is_boss=False,owned_facing_radians=0.,owned_facing_verified=True,owned_facing_origin='离玉堂已核验地形',next_damage=math.inf)

    def _spawn(self,n):
        a=n['row']['original_definition']['attributes'];w=n['wire'];friend=n['kind']in('guide','guard')if'kind'in n else False
        return build_npc_spawn(NpcSpawn(n['actor'],n['row']['template_id'],*w[:3],layer=w[3],name=n['row']['name'],level=n['row']['level'],hp=n['hp'],camp=0 if friend else int(a['dwGang']),nature=0 if friend else int(a['dwAttitude'])))

    def _request(self,kind,paths,**extra):
        if self.pending is not None or self.r.clock()<self.retry:return
        points=[];layout=[]
        for owner,path in paths.items():
            for i,p in enumerate(path):points.append(dict(key=f'liyutang:{self.token}:{self.query_serial}:{owner}:{i}',x=round(p[0]),y=round(p[1]),layer=p[3]));layout.append((owner,i))
        ticket=self.r.terrain.request(self.r.scene,self.r.mall.actor,self.r.context['map_id'],points,self.boss['wire'][2])
        if ticket:self.pending=dict(kind=kind,paths=paths,points=points,layout=layout,ticket=ticket,answer=None,deadline=self.r.clock()+2,extra=extra);self.query_serial+=1
        else:self.retry=self.r.clock()+1

    def _path(self,a,b):
        count=max(4,math.ceil(math.dist(a[:2],b[:2])/300))
        return[tuple(a[j]+(b[j]-a[j])*i/count for j in range(3))+(a[3],)for i in range(count+1)]

    def _cancel_pending(self):
        if self.pending and self.pending['answer']is None:self.r.terrain.cancel_height(self.pending['ticket'])
        self.pending=None

    def _batch_paths(self,c,batch):
        angle=batch*math.pi/2
        return {role:[(c[0]+600*math.cos(angle+i*.35),c[1]+600*math.sin(angle+i*.35),c[2],c[3])]for i,role in enumerate(('shield','throw'))}

    def _layout_request(self):
        x,y=self.rules['geometry']['center_xy'];z,layer=self.boss['physical'][2:]
        center=(x,y,z,layer)
        paths=dict(center=[center],guide=[(x,y+100,z,layer)],guard=[(x+100,y,z,layer)])
        if 'liyutang'in self.r.context:
            q=self.r.context['liyutang']
            if q['position']is not None:paths['boss']=[q['position']]
            if q['elite']:paths['elite']=[(x+600,y,z,layer)]
            for i,b in enumerate(q['batches']):
                for kind,path in self._batch_paths(center,i).items():paths[b[kind]]=path
        self._request('layout',paths)

    def _restore_layout(self,ground):
        r=self.r;ctx=r.context;q=ctx['liyutang'];packets=[];units={}
        for role,actor in q['support'].items():units[actor]=self._node(role,role,*ground[role])
        for b in q['batches']:
            for role,actor in b.items():units[actor]=self._node(role,str(actor),*ground[actor])
        if q['elite']:units[q['elite']]=self._node('elite','elite',*ground['elite'])
        for actor,n in units.items():
            n['actor']=actor;n['hp']=tuple(ctx['hp'][str(actor)])
            n['visible']=n['hp'][0]>0 and (n['kind']!='elite'or not self.hidden)
            if n['visible']:packets.append(self._spawn(n))
        self._event('layout')
        self.ground=ground;self.started=r.clock();self.next_basic=self.started+5
        self.support={a:n for a,n in units.items()if n['service']}
        self.adds={a:n for a,n in units.items()if n['kind']in('shield','throw')}
        self.elite=units[q['elite']]if q['elite']else None
        r.dungeon_units.update(units)
        for n in units.values():
            if n['enemy']:n['next_damage']=self.started+3
        self.next_batch=self._when(q['batch_ms'])
        if self.phase:self.next_backstab=self._when(q['stab_ms'])
        if q['position']is not None:
            p,w=ground['boss'];self.boss.update(physical=p,wire=w)
            if self.boss['visible']:packets.append(build_npc_stop(self.boss['actor'],w,0.))
        if not self.boss['visible']:packets.append(build_npc_leave(self.boss['actor']))
        due=self._when(q['mode_ms'])
        if self.mode=='backstab':self._job('backstab',max(0,due-self.started),center=self.boss['physical'],percent=45,source=self.boss['actor'])
        elif self.mode in ('reveal-wait','reveal-warning'):self.reveal_due=due
        elif self.mode=='arrival':self.teleport_target=ground['center'][0];self.arrival_due=due
        elif self.mode=='reveal':self.reveal=dict(arrival=tuple(q['arrival']),opened=due-5,due=due,spent=False)
        elif self.mode=='exposed':self.exposed_until=due
        if q['bleed_ms']:
            start=self._when(q['bleed_ms']);ticks=q['bleed_ticks']
            self.bleed=dict(started=start,next=start+2*(ticks+1),ticks=ticks)
        if q['heal_ms']:
            self.heal_ready=self._when(q['heal_ms']);ticks=q['hot_ticks']
            if ticks<5:
                start=self.heal_ready-15;self.hot=dict(started=start,next=start+2*(ticks+1),ticks=ticks)
        if q['combo_ms']:
            due=self._when(q['combo_ms']);kind=q['combo']
            if kind=='idle':self.next_combo=due
            else:
                j=self._job(kind,max(0,due-r.clock()),percent=90,source=self.boss['actor'])
                self.combo=dict(stage=kind,opened=due-(4 if kind=='bomb'else .35),due=j['due'])
                if kind=='bomb':packets.append(self.cast_visuals.begin(r,j['id'],109062,self.boss['actor'],routine=0x100))
        return packets

    def _ground_poll(self):
        q=self.pending;r=self.r;now=r.clock()
        if q['answer']is None:q['answer']=r.terrain.take(q['ticket'])
        answer=q['answer']
        if answer is None and now<q['deadline']:return []
        rows={v['key']:v for v in(answer or{}).get('points',())if v.get('ok')};valid=answer is not None and now<=q['deadline']and answer.get('scene')==r.scene;paths={};wires={};height={}
        for point,(owner,i)in zip(q['points'],q['layout']):
            v=rows.get(point['key'])
            if v is None or(v['x'],v['y'],v.get('layer'))!=(point['x'],point['y'],point['layer'])or not all(type(v.get(k))in(int,float)and math.isfinite(v[k])for k in('physical_z','wire_z')):valid=False;break
            previous=height.get(owner,q['paths'][owner][0][2])
            if abs(v['physical_z']-previous)>80:valid=False;break
            height[owner]=v['physical_z'];paths.setdefault(owner,[]).append((point['x'],point['y'],v['physical_z'],point['layer']));wires.setdefault(owner,[]).append((point['x'],point['y'],round(v['wire_z']),point['layer']))
        kind=q['kind'];extra=q['extra'];sample=r._sample()
        if kind in('teleport','backstab'):
            valid=valid and sample is not None and self._near(sample[0],extra['player'],30)
            if valid and kind=='backstab':valid=self._facing(sample[0])==extra['facing']
        if kind=='gather':valid=valid and all(a in self.support and self.support[a]['hp'][0]>0 and self.support[a]['step']is None and self.support[a]['physical']==p[0]for a,p in q['paths'].items())
        if not valid:
            self._cancel_pending();self.retry=now+1
            return r._notice('集合路径未通过核验，助手留在原处。')if kind=='gather'else []
        packets=[]
        if kind=='layout'and 'liyutang'in r.context:
            packets=self._restore_layout({k:(p[0],wires[k][0])for k,p in paths.items()})
        elif kind=='layout':
            nodes={owner:self._node(owner,owner,paths[owner][0],wires[owner][0])for owner in('guide','guard')};draft=copy.deepcopy(r.store.state)
            for n in nodes.values():draft.travel['instance']['hp'][str(n['actor'])]=list(n['hp']);packets.append(self._spawn(n))
            self._event('layout',draft,phase=0,support={k:n['actor']for k,n in nodes.items()},batches=[],elite=0,batch_ms=self._stamp(2),
                        mode='idle',mode_ms=0,stab_ms=0,arrival=None,position=None,bleed_ms=0,bleed_ticks=0,
                        heal_ms=0,hot_ticks=0,combo='idle',combo_ms=0)
            self.ground={k:(p[0],wires[k][0])for k,p in paths.items()};self.support={n['actor']:n for n in nodes.values()};r.dungeon_units.update(self.support);self.started=r.clock();self.next_batch=self.started+2;self.next_basic=self.started+5
            packets+=r._notice('离玉堂：60%黑衣，八名小怪分四批；子桑不墨可手动疗伤，挑战50%集合分摊。疗伤和两名助手为离线单人援助。')
        elif kind in('batch','elite'):
            nodes=[self._node(role,f'{kind}:{self.batch}:{role}',path[0],wires[role][0])for role,path in paths.items()];draft=copy.deepcopy(r.store.state)
            for n in nodes:draft.travel['instance']['hp'][str(n['actor'])]=list(n['hp'])
            if kind=='batch':
                draft.travel['instance']['liyutang']['batches'].append({n['kind']:n['actor']for n in nodes})
                self._event('batch-spawn',draft,batch_ms=self._stamp(12))
            else:self._event('elite-spawn',draft,elite=nodes[0]['actor'])
            for n in nodes:
                n['next_damage']=r.clock()+3;r.dungeon_units[n['actor']]=n
                if kind=='batch':self.adds[n['actor']]=n
                else:self.elite=n;n['visible']=not self.hidden
                if n['visible']:packets.append(self._spawn(n))
            if kind=='batch':self.batch+=1;self.next_batch=r.clock()+12;packets+=r._notice(f'第{self.batch}/4批：刀盾兵与投刃刺客，累计{self.batch*2}/8名；请实际击杀。')
        elif kind=='backstab':
            p=paths['boss'][-1];w=wires['boss'][-1];direction=math.atan2(extra['player'][1]-p[1],extra['player'][0]-p[0]);packets=[build_npc_stop(self.boss['actor'],w,direction)]
            self._event('backstab-position',mode='backstab',mode_ms=self._stamp(3),position=list(p),stab_ms=self._stamp(45));self.boss.update(physical=p,wire=w,owned_facing_radians=direction,visible=True);packets.insert(0,self._spawn(self.boss));self.mode='backstab';self.cycle_count+=1;self.next_backstab=r.clock()+45
            self._job('backstab',3,center=p,percent=45,source=self.boss['actor']);packets+=r._notice('留心身后：龙鳞刺3秒后出手，命中附加10秒流血；可呼叫疗伤。')
        elif kind=='teleport':
            self._event('teleport-ready');self.teleport_origin=tuple(sample[0]);self.teleport_path=tuple(wires['player']);self.teleport_target=paths['player'][-1];self.mode='teleport';packets+=r._notice('勘破：准备传至中场，到达后站定并手动显形。')
        elif kind=='gather':
            for actor,path in paths.items():
                n=self.support[actor];direction=math.atan2(path[-1][1]-path[0][1],path[-1][0]-path[0][0]);packets.extend((build_npc_walk_speed(actor,500),_npc_ground_path(actor,wires[actor],direction,speed=500)))
            self._event('gather')
            for actor,path in paths.items():
                lengths=[math.dist(a[:3],b[:3])for a,b in zip(path,path[1:])];self.support[actor]['step']=dict(begin=r.clock(),end_at=r.clock()+sum(lengths)/500,path=path,wires=wires[actor],lengths=lengths,speed=500)
            packets+=r._notice('已请求存活助手到中场集合；每段分摊按实际到位人数计算。')
        self.pending=None;return packets

    def _position(self,n,when):
        s=n['step']
        if s is None:return n['physical'],n['wire']
        left=max(0,(when-s['begin'])*s['speed'])
        for i,length in enumerate(s['lengths']):
            if length and left<=length:
                f=left/length;a,b=s['path'][i:i+2];u,v=s['wires'][i:i+2]
                return tuple(a[j]+f*(b[j]-a[j])for j in range(3))+(a[3],),tuple(round(u[j]+f*(v[j]-u[j]))for j in range(3))+(u[3],)
            left-=length
        return s['path'][-1],s['wires'][-1]

    def _facing(self,p):
        from native_facing_fact import sample_arguments
        r=self.r;facts=sample_arguments(r,r.c,dict(scope=(r.mall.actor,r.context['map_id'],r.scene,r.instance),position=tuple(p)))
        return facts.get('defender_facing')

    def _visibility(self,hidden):
        packets=[];self.hidden=hidden
        for n in(self.boss,self.elite):
            if n is None or n['hp'][0]<=0:continue
            n['visible']=not hidden
            if n['actor'] not in self.native.targets:
                packets.append(build_npc_leave(n['actor'])if hidden else self._spawn(n))
        return packets

    def _job(self,kind,warning,**extra):
        self.job_serial+=1;j=dict(id=self.job_serial,kind=kind,due=self.r.clock()+warning,opened=self.r.clock());j.update(extra);self.jobs[j['id']]=j;return j

    def contacts(self,kind,p,job_id=0):
        if kind=='teleport':return(self.boss['actor'],)if self.mode=='teleport'and self.teleport_origin is not None and self._near(p,self.teleport_origin,30)else()
        j=self.jobs.get(job_id)
        if j is None or j['kind']!=kind or self.r.clock()<j['due']:return ()
        source=j['source'];node=self.boss if source==self.boss['actor']else self.r.dungeon_units[source]
        if node['hp'][0]<=0 or kind=='basic'and self.r.clock()<npc_shangshan_cast_until(node):return ()
        if kind in('bleed','bomb','flash'):return(source,)
        if kind in('backstab','throw'):return(source,)if self._near(p,j['center'],250 if kind=='backstab'else 200)else()
        a=j['origin'];dx=p[0]-a[0];dy=p[1]-a[1];f=dx*math.cos(j['direction'])+dy*math.sin(j['direction']);s=dy*math.cos(j['direction'])-dx*math.sin(j['direction'])
        return(source,)if p[3]==a[3]and abs(p[2]-a[2])<=300 and 0<=f<=j['length']and abs(s)<=j['width']/2 else()

    def share_snapshot(self,p,sampled_at=None):
        now=self.r.clock()if sampled_at is None else sampled_at
        return tuple((a,n['hp'][0],n['hp'][1])for a,n in self.support.items()if self.r.dungeon_units.get(a)is n and n['hp'][0]>0 and n['visible']and self._near(p,self._position(n,now)[0],300))

    def _hit(self,kind,p,job_id=0):
        actors=self.contacts(kind,p,job_id)
        if not actors:return []
        j=self.jobs[job_id]if job_id else None;percent=j['percent']if j else 0;sampled_at=self.r.clock()
        shares=self.share_snapshot(p,sampled_at)if kind in('bomb','flash')else()
        damage=math.ceil(self.r.store.state.powers[0][1]*percent/(100*(len(shares)+1)))
        skill={'basic':109029,'shield':109029,'throw':109042,'elite':109042,'backstab':109061,'bleed':109061,'teleport':109065,'bomb':109062,'flash':109054}[kind]
        packets=self.r._attack(p,environment=LiyutangHit(self,self.serial,actors,tuple(p),damage,skill_id=skill,source_actor=actors[0],ordinary_skill=skill if kind=='basic'else 0,kind=kind,job_id=job_id,shares=shares,sampled_at=sampled_at))
        if job_id not in self.jobs:packets.extend(self.cast_visuals.end(job_id,0x400))
        return packets

    def _resolved(self,kind,job_id):
        now=self.r.clock()
        if kind=='teleport':self.mode='arrival';self.arrival_due=now+10;return
        j=self.jobs.pop(job_id);self.history.append(dict(kind=kind,at=now,job_id=job_id))
        if kind=='backstab':
            self.bleed=dict(started=now,next=now+2,ticks=0);self.mode='reveal-wait';self.reveal_due=now+2
        elif kind=='bleed':
            self.bleed['ticks']+=1;self.bleed_ticks+=1
            if self.bleed['ticks']==5:self.bleed=None
            else:self.bleed['next']=self.bleed['started']+2*(self.bleed['ticks']+1)
        elif kind=='bomb':
            flash=self._job('flash',.35,percent=90,source=self.boss['actor'])
            self.combo.update(stage='flash',due=flash['due'])
        elif kind=='flash':self.combo=None;self.combo_count+=1;self.next_combo=now+45

    def _heal(self,percent,tag):
        r=self.r;draft=copy.deepcopy(r.store.state);hp,maximum=draft.powers[0];draft.powers[0]=(min(maximum,hp+math.ceil(maximum*percent/100)),maximum);packets=[build_unit_powers(r.mall.actor,hp=draft.powers[0])]
        for a,n in self.support.items():
            hp,maximum=draft.travel['instance']['hp'][str(a)]
            if hp<=0:continue
            hp=min(maximum,hp+math.ceil(maximum*percent/100));draft.travel['instance']['hp'][str(a)]=[hp,maximum];packets.append(build_unit_powers(a,hp=(hp,maximum),dingli=n['dingli']))
        if percent==30:self._event(tag,draft,heal_ms=self._stamp(15),hot_ticks=0)
        else:self._event(tag,draft,hot_ticks=self.hot['ticks']+1)
        return packets

    def _reveal_position_valid(self,p):return self.reveal is not None and not self.reveal['spent']and self._near(p,self.reveal['arrival'],30)

    def _expire_reveal(self,p,now):
        if self.mode!='reveal'or self._reveal_position_valid(p)and now<=self.reveal['due']:return False
        self._event('reveal-missed',mode='idle',arrival=None);self.reveal=None;self.mode='idle';return True

    def state(self):
        if not self.active()or not self.ground:return None
        sample=self.r._sample()
        if sample is None:return None
        p=sample[0];free=not self._controlled();now=self.r.clock()
        self._expire_reveal(p,now)
        dead=sum(n['hp'][0]<=0 for n in self.adds.values())
        text=f'P{self.phase+1}，援兵已出{self.batch*2}/8、已击败{dead}/8，精锐'+('未出现'if self.elite is None else'已击杀'if self.elite['hp'][0]<=0 else'存活')+'。'
        shares={a for a,_,_ in self.share_snapshot(p,now)}
        g=dict(kind='liyutang',stage=self.mode,player=p[:2],boss=self.boss['physical'][:2]if self.boss['visible']else None,
               center=self.ground['center'][0][:2],helpers=[],enemies=[],attacks=[],shares=1+len(shares),combo=None,arrival=None)
        if self.hidden and self.mode!='backstab':text+=' 首领潜行中。'
        if self.bleed:text+=f' 流血{self.bleed["ticks"]}/5跳，下一跳余{max(0,self.bleed["next"]-now):.1f}秒。'
        if self.hot:text+=f' 持续疗伤{self.hot["ticks"]}/5次。'
        if now<self.heal_ready:text+=f' 疗伤冷却{self.heal_ready-now:.1f}秒。'
        if self.batch<4 and math.isfinite(self.next_batch):text+=f' 下一批援兵余{max(0,self.next_batch-now):.1f}秒。'
        heal=False
        for a,n in self.support.items():
            q=self._position(n,now)[0];guide=n['kind']=='guide';hp,maximum=n['hp'];name='子桑不墨'if guide else'护卫'
            text+=f' {name}气血{hp}/{maximum}。'
            if guide:heal=free and hp>0 and now>=self.heal_ready and self._near(p,q,400)
            if hp:g['helpers'].append(dict(name=name,position=q[:2],sharing=a in shares,guide=guide))
        for n in [*self.adds.values(),self.elite]:
            if n is not None and n['visible']and n['hp'][0]:g['enemies'].append(dict(kind=n['kind'],position=n['physical'][:2]))
        tips=[]
        if self.combo:
            g['combo']=self.combo['stage']
            attack='爆弹'if g['combo']=='bomb'else'瞬影一闪'
            tips.append(f'{attack}余{max(0,self.combo["due"]-now):.2f}秒，当前{g["shares"]}人分摊')
        if self.mode=='reveal':
            g['arrival']=self.reveal['arrival'][:2]
            tips.append(f'站定按 F 显形，还剩{max(0,self.reveal["due"]-now):.1f}秒')
        elif self.mode=='exposed':text+=f' 显形余{max(0,self.exposed_until-now):.1f}秒。'
        elif self.mode=='arrival':tips.append(f'等待传中到位并解除短控，余{max(0,self.arrival_due-now):.1f}秒')
        elif self.mode in ('reveal-warning','teleport'):tips.append('即将传至中场，到位后保持站定')
        elif self.mode=='reveal-wait':tips.append('准备勘破，留意传中提示')
        names=dict(backstab='龙鳞刺',shield='盾击',throw='投刃',elite='精锐突刺',basic='离玉堂刀气')
        for j in self.jobs.values():
            k=j['kind']
            if k not in names:continue
            seconds=max(0,j['due']-now);text+=f' {names[k]}余{seconds:.1f}秒。'
            if k in ('backstab','throw'):
                g['attacks'].append(dict(kind=k,center=j['center'][:2],radius=250 if k=='backstab'else 200))
            else:g['attacks'].append(dict(kind=k,origin=j['origin'][:2],direction=j['direction'],length=j['length'],width=j['width']))
        if not tips:
            if self.mode=='backstab':tips.append('离开身后龙鳞刺的红圈，避免流血')
            elif g['attacks']:tips.append('避开红色预警范围')
            elif self.mode=='exposed':tips.append('集火已显形的离玉堂和精锐')
            elif self.hidden:tips.append('留意身后，准备避开龙鳞刺')
            elif g['enemies']:tips.append('优先击破刀盾兵和投刃刺客')
            else:tips.append('靠近子桑不墨可以呼叫疗伤')
        g['task']=' · '.join(tips)
        gather=free and now>=self.retry and self.pending is None and any(n['hp'][0]>0 and n['step']is None for n in self.support.values())
        ops=[dict(id='reveal',label='F · 显形',enabled=free and self.mode=='reveal'),
             dict(id='heal',label='H · 子桑不墨疗伤',enabled=heal),dict(id='gather',label='G · 助手中场集合',enabled=gather)]
        return dict(token=self.token,round=self.round,title='离玉堂 · 黑衣行侠',text=text,operations=ops,geometry=g)

    def interact(self,operation,token,round_id,command_id,*,native=False):
        view=self.state()
        if view is None or token!=self.token or type(round_id)is not int or round_id!=self.round or not any(o['id']==operation and o['enabled']for o in view['operations']):raise ValueError('离玉堂交互已换代或位置时机不符')
        if operation=='heal':
            packets=self._heal(30,'heal:'+command_id);self.heal_ready=self.r.clock()+15;self.hot=dict(started=self.r.clock(),ticks=0,next=self.r.clock()+2);self.heals+=1;return packets+self.r._notice('已施援助治疗，存活者恢复30%并获得10秒持续恢复；15秒后可再次呼叫。')
        if operation=='reveal':
            self._event('reveal:'+command_id,mode='exposed',mode_ms=self._stamp(25),arrival=None);self.reveal['spent']=True;self.reveal=None;self.mode='exposed';self.exposed_until=self.r.clock()+25
            packets=self._visibility(False)+self.r._notice('勘破成功，离玉堂与存活精锐显形25秒，可以集火。')
            return packets if native else packets+self.native.sync()
        paths={a:self._path(n['physical'],self.ground[n['kind']][0])for a,n in self.support.items()if n['hp'][0]>0 and n['step']is None}
        self._request('gather',paths)
        if self.pending is None:raise ValueError('助手集合路径未受理，请稍后重试')
        return self.r._notice('正在核验助手集合路径。')

    def poll(self,*,position_ready=True):
        packets=self._poll(position_ready=position_ready)
        return packets+self.native.sync()

    def _poll(self,*,position_ready):
        if not self.active():return self.cleanup()
        r=self.r;sample=r._sample()if position_ready else None
        if sample is None:
            if self.pending and r.clock()>self.pending['deadline']:self._cancel_pending();self.retry=r.clock()+1
            return []
        p=sample[0];now=r.clock();packets=[]
        if self.ground and self._expire_reveal(p,now):return r._notice('本次显形机会已错过，目标继续潜行。')
        if self.combo is not None and now>=self.combo['due']:
            j=next(j for j in self.jobs.values()if j['kind']==self.combo['stage'])
            return self._hit(j['kind'],p,j['id'])
        cast_locked=now<npc_shangshan_cast_until(self.boss)
        if cast_locked:
            for jid,j in tuple(self.jobs.items()):
                if j['kind']=='basic':
                    self._event('basic-cancel');self.jobs.pop(jid)
                    packets.extend(self.cast_visuals.end(jid,0x200))
        if self.hidden and self.mode!='backstab'and self.boss['visible']:
            self._event('backstab-hide');self.boss['visible']=False;packets.append(build_npc_leave(self.boss['actor']))
            return packets
        for n in self.support.values():
            if n['step']and now>=n['step']['end_at']:
                at,w=self._position(n,now);self._event('support-arrival:'+str(n['actor']));n.update(physical=at,wire=w,step=None);packets.append(build_npc_stop(n['actor'],w,0.))
        if self.pending:return packets+self._ground_poll()
        if not self.ground:self._layout_request();return packets
        if self.hot is not None and now>=self.hot['next']:
            packets+=self._heal(6,'hot:'+str(self.hot['ticks']));self.hot['ticks']+=1
            if self.hot['ticks']==5:self.hot=None
            else:self.hot['next']=self.hot['started']+2*(self.hot['ticks']+1)
            return packets
        if self.p2_pending:
            self._event('phase2',phase=1,stab_ms=self._stamp(2));self.p2_pending=False;self.phase=1;self.mode='idle';self.next_backstab=r.clock()+2;packets+=self._visibility(True);packets+=r._notice('第二阶段：黑衣行侠。精锐刺客将加入，八名已排小怪仍会分批到场。')
        if self.phase and self.elite is None:
            c=self.ground['center'][0];self._request('elite',dict(elite=[(c[0]+600,c[1],c[2],c[3])]));return packets
        if self.batch<4 and now>=self.next_batch:
            self._request('batch',self._batch_paths(self.ground['center'][0],self.batch));return packets
        if self.bleed and now>=self.bleed['next']and not any(j['kind']=='bleed'for j in self.jobs.values()):
            self._event('bleed-tick-open');self._job('bleed',0,percent=3,source=self.boss['actor'])
        for jid,j in tuple(self.jobs.items()):
            if now<j['due']:continue
            if self.contacts(j['kind'],p,jid):return packets+self._hit(j['kind'],p,jid)
            self._event('miss:'+str(jid),**(dict(mode='reveal-wait',mode_ms=self._stamp(2))if j['kind']=='backstab'else{}));self.jobs.pop(jid)
            packets.extend(self.cast_visuals.end(jid,0x400))
            if j['kind']=='backstab':self.mode='reveal-wait';self.reveal_due=r.clock()+2
        if self.mode=='reveal-wait'and now>=self.reveal_due:
            self._event('reveal-warning',mode='reveal-warning',mode_ms=self._stamp(2));self.mode='reveal-warning';self.reveal_due=r.clock()+2;return packets+r._notice('屏息，你被盯上了。2秒后传至中场，站定后手动显形。')
        if self.mode=='reveal-warning'and now>=self.reveal_due:
            self._request('teleport',dict(player=self._path(p,self.ground['center'][0])),player=tuple(p));return packets
        if self.mode=='teleport':
            if not self._near(p,self.teleport_origin,30):self._event('teleport-origin-moved');self.mode='reveal-warning';self.reveal_due=r.clock();return packets
            return packets+self._hit('teleport',p)
        if self.mode=='arrival':
            if now>=self.arrival_due:self._event('arrival-missed',mode='idle');self.mode='idle';return packets
            if self._near(p,self.teleport_target,60)and not self._controlled():self._event('reveal-arrival',mode='reveal',arrival=list(p),mode_ms=self._stamp(5));self.mode='reveal';self.reveal=dict(arrival=tuple(p),opened=r.clock(),due=r.clock()+5,spent=False);return packets+r._notice('站定并选中精锐刺客或离玉堂，5秒内按F显形。走开会失去机会。')
            return packets
        if self.mode=='reveal':return packets
        if self.mode=='exposed'and now>=self.exposed_until:
            self._event('reveal-end',mode='idle');self.mode='idle';packets+=self._visibility(True)
        if self.combo is not None:return packets
        if self.challenge and self.combo_eligible and now>=self.next_combo and self.bleed is None and self.mode in('idle','exposed'):
            self._event('combo-open',combo='bomb',combo_ms=self._stamp(4));job=self._job('bomb',4,percent=90,source=self.boss['actor'])
            self.combo=dict(stage='bomb',opened=job['opened'],due=job['due']);return packets+[self.cast_visuals.begin(r,job['id'],109062,self.boss['actor'],routine=0x100)]+r._notice('爆弹→瞬影一闪：4秒后两段近乎连续，主动与存活助手靠拢分摊，离开红圈不能免伤。')
        if self.phase and self.mode=='idle'and now>=self.next_backstab:
            facing=self._facing(p)
            if facing is None:return packets
            b=(p[0]-180*math.cos(facing),p[1]-180*math.sin(facing),p[2],p[3]);self._request('backstab',dict(boss=self._path(self.boss['physical'],b)),player=tuple(p),facing=facing);return packets
        if self.mode not in('idle','exposed')or self.bleed is not None:return packets
        if self.phase==0 and not cast_locked and now>=self.next_basic:
            a=self.boss['physical'];d=math.atan2(p[1]-a[1],p[0]-a[0]);self._event('basic-open');job=self._job('basic',.8,origin=a,direction=d,length=2000,width=700,percent=0,source=self.boss['actor']);self.next_basic=r.clock()+16;packets.append(self.cast_visuals.begin(r,job['id'],109029,self.boss['actor'],routine=0x100,direction=d));return packets
        nodes=list(self.adds.values())+([self.elite]if self.elite is not None else[])
        for n in nodes:
            if n['hp'][0]<=0 or not n['visible']or now<n['next_damage']:continue
            kind=n['kind'];a=n['physical'];d=math.atan2(p[1]-a[1],p[0]-a[0]);self._event('add-warning:'+str(n['actor']));n['next_damage']=r.clock()+(10 if kind=='elite'else 8)
            if kind=='throw':job=self._job(kind,2,center=tuple(p),percent=6,source=n['actor'])
            else:job=self._job(kind,2,origin=a,direction=d,length=700,width=250,percent=10 if kind=='elite'else 6,source=n['actor'])
            packets.append(self.cast_visuals.begin(r,job['id'],109042 if kind=='throw'else 109029,n['actor'],routine=0x100,direction=d));return packets
        return packets

    def cleanup(self):
        if self.closed:return []
        nodes={**self.adds,**self.support}
        if self.elite is not None:nodes[self.elite['actor']]=self.elite
        packets=self.native.clear()+[build_npc_leave(a)for a,n in nodes.items()if n['visible']];packets.extend(self.cast_visuals.clear());self.closed=True;self._cancel_pending();self.jobs={};self.reveal=None;self.combo=None;self.bleed=None;self.hot=None;return packets
