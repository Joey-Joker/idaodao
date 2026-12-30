"""冶儿五孔雀、玄磁和五行相克；缺失数值在配套数据中列为离线规则。"""
from dataclasses import dataclass,replace
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math,uuid
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from native_dungeon_packets import build_unit_powers,build_npc_stop,build_npc_walk_speed,_npc_ground_path
from native_dungeon_hazard import HazardHit
from fashion_skill_protocol import build_skill_change
from native_buff_protocol import build_buff_add,build_buff_remove
from skill_protocol import build_cast_visual_probe,decode_cast_request
from skill_support import build_cast_failure
from native_zhenwu_visual_resources import npc_shangshan_cast_until

ORDER=('huo','jin','mu','tu','shui')
NAMES=dict(huo='火',jin='金',mu='木',tu='土',shui='水')
CUTS=(90,70,50,30,10)
MAGNETIC_BANDS={'absorption':(0,800),'thorns':(1200,3500)}
POLE_SKILLS=(74345,74346)
POLE_BUFFS=(30204,30205)


def handle_pole_request(runtime,mid,inner):
    if mid!=0x172 or len(inner)<39:return None
    skill=int.from_bytes(inner[32:36],'big')
    if skill not in POLE_SKILLS:return None
    flow=int.from_bytes(inner[36:38],'big')
    failure=[build_cast_failure(skill,flow)]
    m=runtime.document_mechanics if runtime is not None else None
    if type(m)is not Yeer:return failure
    actor=runtime.mall.actor
    if int.from_bytes(inner[16:24],'big')!=actor:return []
    try:
        req=decode_cast_request(inner)
    except ValueError:
        return failure
    cid=hashlib.sha256(m.token.encode()+inner).hexdigest()[:32]
    if cid in m.pole_commands:return []
    if (not m.pole_granted or not m.active() or skill!=POLE_SKILLS[m.player_pole]
            or m.magnetic_due is not None and runtime.clock()>=m.magnetic_due
            or req['sequence_id'] not in (0,skill) or req['interact_positions']
            or req['target_type'] not in (0,1,3,5,6)
            or req['target_type'] in (1,5) and int(req['target_raw'],16)!=actor
            or not math.isfinite(req['caster_direction']) or not math.isfinite(req['caster_level_direction'])):
        return failure
    packets=m._toggle_pole(cid)
    m.pole_commands.add(cid)
    return [build_cast_visual_probe(skill,actor,flow,routine=0x101,caster_direction=req['caster_direction']),*packets]


def validate_saved(q,ctx):
    if ((ctx['map_id'],ctx['plane_id'])not in ((11600,512000),(11601,512001))
            or type(q)is not dict or type(q.get('phase'))is not int or not 1<=q['phase']<=5):
        raise ValueError('冶儿轮次或地图不符')
    if q['phase']==5:
        if set(q)=={'phase'}:return
        if (set(q)!={'phase','deadline_ms','lit','carried'}or type(q['deadline_ms'])is not int or q['deadline_ms']<0
                or type(q['lit'])is not list or any(k not in ORDER for k in q['lit'])or len(set(q['lit']))!=len(q['lit'])
                or q['carried']not in (*ORDER,None)):
            raise ValueError('冶儿阵眼进度不符')
        return
    if (set(q)!={'phase','objects','stacks','wheel_ms'}or type(q['objects'])is not list
            or type(q['stacks'])is not int or not 0<=q['stacks']<=6
            or type(q['wheel_ms'])is not int or q['wheel_ms']<0):
        raise ValueError('冶儿五行进度不符')
    for o in q['objects']:
        if (type(o)is not dict or set(o)!={'kind','x','y','layer','cut'}or o['kind']not in ('fire_pile','gold_wheel','wood_pillar','earth')
                or type(o['cut'])is not bool or type(o['layer'])is not int or not 0<=o['layer']<=255
                or any(type(o[k])is not int or not 0<=o[k]<2**24 for k in ('x','y'))):
            raise ValueError('冶儿机关位置或类型不符')


@lru_cache(maxsize=1)
def resources():
    d=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/yeer.json').read_bytes())
    if d['schema']!='offline-document-yeer-v1':raise ValueError('冶儿机制数据版本不符')
    return d


@dataclass(frozen=True)
class YeerHit(HazardHit):
    kind:str='fire_pile'

    @property
    def receipt(self):return f'yeer:{self.controller.token}:{self.kind}:{self.serial}'

    def validate(self):
        m=self.controller
        if m.r.document_mechanics is not m or not m.active()or m.serial!=self.serial:raise ValueError('冶儿机关来源已变化')
        if not self.actors or self.actors!=m.contacts(self.kind,self.position):raise ValueError('冶儿机关接触已变化')

    def quote(self,defender,*,incoming,incoming_modifiers=None):
        q=HazardHit.quote(self,defender,incoming=incoming,incoming_modifiers=None)
        q['notes']=['冶儿环境机关；火15%、轮/水每源10%最大HP与木3秒可解定身为离线补值。'];return q

    def committed(self):
        m=self.controller
        if self.receipt not in m.r.context['casts']:raise ValueError('冶儿机关尚未提交')
        m.serial+=1
        if self.kind=='wood':
            for actor in self.actors:m.objects[actor]['next_root']=m.r.clock()+5
        else:m.next_damage[self.kind]=m.r.clock()+1


class Yeer:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.spec=resources()['encounters'][str(runtime.context['map_id'])]
        self.token=uuid.uuid4().hex;self.serial=1;self.round=0;self.phase=0;self.cycle=0;self.failed=False
        self.started=None;self.mode='idle';self.due=math.inf;self.pending=None;self.retry=0;self.query_serial=0;self.ground={};self.return_step=None
        self.peacocks={};self.active_element=None;self.effect_done=False;self.fire_due=None;self.fire_point=None;self.gold_due=None;self.gold_dead_at=None
        self.objects={};self.object_serial=0;self.gold_remains=[];self.elements=set();self.carried=None
        self.earth_stacks=0;self.next_earth=math.inf;self.next_earth_aoe=math.inf;self.eyes={};self.lit=set();self.array_done=False
        self.pole_granted=False;self.pole_commands=set()
        self.player_pole=0;self.boss_pole=0;self.magnetic_due=None;self.magnetic_kind=None;self.magnetic_origin=None;self.magnetic_count=0;self.next_magnetic=math.inf
        self.next_damage=dict(fire_pile=0,gold_wheel=0,water_tornado=0);self.next_move=0;self.move_at=runtime.clock()
        if 'yeer'in runtime.context:
            saved=runtime.context['yeer'];self.phase=saved['phase'];self.elements=set(ORDER[:self.phase])
            self.boss['aggro']=True
            if self.phase==5:
                if 'lit'in saved:self.lit=set(saved['lit']);self.carried=saved['carried']
                self.array_done=len(self.lit)==5
                if not self.array_done:self.mode='array_spawn'

    def active(self):return self.r.active()and self.r.boss is self.boss and self.boss['hp'][0]>0 and self.r.store.state.powers[0][0]>0
    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):return None
    def block(self,job,position,plan):return None
    def accepted(self,key,cast):return []

    def _event(self,tag,draft=None,*,advance=False):
        r=self.r
        if draft is None:draft=copy.deepcopy(r.store.state)
        receipt=f'yeer:{self.token}:event:{self.serial}:{tag}'
        if receipt in r.context['casts']:raise ValueError('冶儿事件重复提交')
        draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:]
        r._commit(draft);self.serial+=1
        if advance:self.round+=1

    def _stop(self):
        r=self.r;b=self.boss;packets=r._interrupt_boss_stage(b,r.clock());r._cancel_walk_query();s=b['step']
        if s:
            f=max(0,min(1,(r.clock()-s['begin'])/(s['end_at']-s['begin'])))
            b['physical']=tuple(s['start'][i]+f*(s['end'][i]-s['start'][i])for i in range(3))+(s['start'][3],)
            b['wire']=tuple(round(b['wire'][i]+f*(s['wire_end'][i]-b['wire'][i]))for i in range(3))+(b['wire'][3],)
        b['step']=None
        return [*packets,build_npc_stop(b['actor'],tuple(round(v)for v in b['wire']),b['owned_facing_radians'])]

    def project(self,c):
        if not self.active()or'yeer-document'in c.adapter_notes:return c
        changes={}
        if c.actor_id==self.boss['actor']:
            floor=c.max_hp*CUTS[self.phase]//100 if self.phase<5 else 0 if self.array_done else 1
            if self.magnetic_due is not None and self.r.clock()>=self.magnetic_due:floor=c.hp
            changes['hp_floor']=min(c.hp,floor)
        elif c.actor_id==self.r.mall.actor:
            s=c.stats;f=1-self.earth_stacks/12
            changes['stats']=replace(s,external_attack=tuple(v*f for v in s.external_attack),internal_attack=tuple(v*f for v in s.internal_attack),typed_attack={k:v*f for k,v in s.typed_attack.items()})
        elif any(n['actor']==c.actor_id for n in self.peacocks.values()):
            if self.mode!='action'or self.peacocks[self.active_element]['actor']!=c.actor_id:changes['hp_damage_multiplier']=0.
        else:return c
        return replace(c,adapter_notes=(*c.adapter_notes,'yeer-document'),**changes)

    def prepare_death(self,draft,node):
        if self.active_element!='jin'or self.mode!='action'or node is not self.peacocks['jin']:return
        receipt=f'yeer:{self.token}:gold-death:{node["actor"]}:{self.r.clock():.9f}'
        ctx=draft.travel['instance'];ctx['casts']=(ctx['casts']+[receipt])[-256:]

    def _gold_death_time(self):
        return self.gold_dead_at if self.gold_dead_at is not None else math.inf

    def store_committed(self):
        if self.mode!='action'or self.active_element!='jin'or self.gold_dead_at is not None:return
        n=self.peacocks['jin'];ctx=self.r.context
        if n['actor']in ctx['dead']and ctx['hp'][str(n['actor'])][0]==0:self.gold_dead_at=self.r.clock()

    def _near(self,p,q,radius):return p[3]==q[3]and abs(p[2]-q[2])<=300 and math.dist(p[:2],q[:2])<=radius

    def _node(self,kind,key,p,w):
        template=self.spec['kinds']['center'if kind=='earth'else kind];a=self.spec['npcs'][str(template)]['attributes']
        hp=int(a['nMAX_HP']);dp=int(a['nMAX_DINGLI']);actor=(2<<48)|int.from_bytes(hashlib.sha256(f'{self.token}:{key}'.encode()).digest()[:6],'big')
        name='土之领域'if kind=='earth'else a.get('szName')or dict(fire_pile='火堆',gold_wheel='金轮',wood_pillar='木桩',water_tornado='水龙卷',center='五行中心').get(kind,'五行阵眼')
        row=dict(boss_id=2,template_id=template,name=name,level=int(a['nLevel']),max_hp=hp,skills=[],original_definition=dict(attributes=a),position=dict(x=w[0],y=w[1],z=w[2],layer=w[3]))
        return dict(actor=actor,row=row,hp=(hp,hp),dingli=(min(dp,int(a.get('nINIT_DINGLI',dp))),dp),kind=kind,physical=p,wire=w,spawn_physical=p,spawn_wire=w,step=None,aggro=False,phase=0,next_attack=math.inf,skill_ready={},skill_index=0,last_move=0,target_is_boss=False,enemy=kind.startswith('peacock_'),visible=True,service=not kind.startswith('peacock_'),owned_facing_radians=0.,owned_facing_verified=True,owned_facing_origin='冶儿已核验地形',cut=False,next_root=0)

    def _spawn(self,n):
        a=n['row']['original_definition']['attributes'];w=n['wire']
        return build_npc_spawn(NpcSpawn(n['actor'],n['row']['template_id'],*w[:3],layer=w[3],name=n['row']['name'],level=n['row']['level'],hp=n['hp'],camp=int(a['dwGang']),nature=int(a['dwAttitude'])))

    def _request(self,kind,layout,origins=None):
        r=self.r
        if self.pending is not None or r.clock()<self.retry:return
        points=[dict(key=f'yeer:{self.token}:{self.query_serial}:{i}',x=round(p['x']),y=round(p['y']),layer=p['layer'])for i,p in enumerate(layout)]
        ticket=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],points,self.boss['wire'][2])
        if ticket:self.pending=dict(kind=kind,layout=layout,points=points,ticket=ticket,answer=None,deadline=r.clock()+2,origins=origins or{});self.query_serial+=1
        else:self.retry=r.clock()+1

    def _cancel_pending(self):
        if self.pending and self.pending['answer']is None:self.r.terrain.cancel_height(self.pending['ticket'])
        self.pending=None

    def _layout_request(self):
        layout=[dict(self.spec['center_point'],owner='center')]
        layout.extend(dict(p,owner='peacock:'+key)for key,p in self.spec['peacock_points'].items())
        layout.extend(dict(p,owner='array:'+key)for key,p in self.spec['array_points'].items())
        if 0<self.phase<5:
            layout.extend(dict(x=o['x'],y=o['y'],layer=o['layer'],owner=f'saved:{i}')for i,o in enumerate(self.r.context['yeer']['objects']))
        self._request('layout',layout)

    def _object_request(self,kind,p,*,tag):
        self._request(tag,[dict(x=p[0],y=p[1],layer=p[3],owner=kind)])

    def _ground_poll(self):
        r=self.r;q=self.pending;now=r.clock()
        if q['answer']is None:q['answer']=r.terrain.take(q['ticket'])
        answer=q['answer']
        if answer is None and now<q['deadline']:return []
        rows={v['key']:v for v in(answer or{}).get('points',())if v.get('ok')}
        valid=answer is not None and now<=q['deadline']and answer.get('scene')==r.scene;heights={k:p[2]for k,p in q['origins'].items()}
        for point,layout in zip(q['points'],q['layout']):
            v=rows.get(point['key']);owner=layout['owner']
            if v is None or(v['x'],v['y'],v.get('layer'))!=(point['x'],point['y'],point['layer'])or not all(type(v.get(k))in(int,float)and math.isfinite(v[k])for k in('physical_z','wire_z')):valid=False;break
            if owner in heights:
                if abs(v['physical_z']-heights[owner])>80:valid=False;break
                heights[owner]=v['physical_z']
        if q['kind']=='move':valid=valid and all(a in self.objects and self.objects[a]['physical']==p and self.objects[a]['step']is None for a,p in q['origins'].items())
        if q['kind']=='return':valid=valid and self.mode=='return'and self.boss['physical']==q['origins']['boss']
        if not valid:self._cancel_pending();self.retry=now+1;return []
        ps=[(p['x'],p['y'],rows[p['key']]['physical_z'],p['layer'])for p in q['points']]
        ws=[(p['x'],p['y'],round(rows[p['key']]['wire_z']),p['layer'])for p in q['points']];kind=q['kind']
        if kind=='layout':
            packets=r._notice('玄磁喊话后3秒内按F两极反转并走位。五轮依次留下火、金、木、土、水。')
            ground={p['owner']:(a,b)for p,a,b in zip(q['layout'],ps,ws)}
            objects={};remains=[]
            if 0<self.phase<5:
                saved=r.context['yeer']
                for i,o in enumerate(saved['objects']):
                    n=self._node(o['kind'],f'saved:{i}',*ground[f'saved:{i}'])
                    n['cut']=o['cut'];objects[n['actor']]=n;packets.append(self._spawn(n))
                    if n['kind']=='gold_wheel':packets.append(build_npc_walk_speed(n['actor'],300))
                if self.phase>=2:
                    gold=self._node('peacock_jin','remains',*ground['peacock:jin'])
                    remains.append(dict(actor=gold['actor'],physical=gold['physical'],wire=gold['wire'],
                                        next_wheel=now+max(0,saved['wheel_ms']/1000-r.store.wall_clock())))
            self._event('layout',advance=True);self.ground=ground;self.started=r.clock();self.next_magnetic=self.started+12
            packets.extend(self._grant_pole())
            self.objects=objects;self.gold_remains=remains
            if 0<self.phase<5:self.earth_stacks=saved['stacks']
            if any(n['kind']=='earth'for n in objects.values()):self.next_earth=self.started+5;self.next_earth_aoe=self.started+6
        elif kind=='wave':
            nodes={p['owner']:self._node('peacock_'+p['owner'],f'peacock:{self.cycle}:{self.phase}:{p["owner"]}',a,b)for p,a,b in zip(q['layout'],ps,ws)}
            packets=[packet for n in nodes.values()for packet in(self._spawn(n),build_unit_powers(n['actor'],hp=n['hp'],dingli=n['dingli']))]
            draft=copy.deepcopy(r.store.state)
            for n in nodes.values():draft.travel['instance']['hp'][str(n['actor'])]=list(n['hp'])
            self._event('wave-spawn',draft);self.peacocks=nodes;r.dungeon_units.update({n['actor']:n for n in nodes.values()});self.mode='break';self.due=r.clock()+120
        elif kind=='return':
            a=self.boss['physical'];path=[a,*ps];wires=[self.boss['wire'],*ws];lengths=[math.dist(a[:3],b[:3])for a,b in zip(path,path[1:])]
            packets=[_npc_ground_path(self.boss['actor'],wires,math.atan2(path[-1][1]-a[1],path[-1][0]-a[0]),speed=600)]
            self._event('return-path');now=r.clock();self.return_step=dict(begin=now,end_at=now+sum(lengths)/600,start=a,end=path[-1],wire_end=wires[-1],path=path,wires=wires,lengths=lengths,speed=600)
        elif kind=='move':
            moves=[];packets=[]
            for actor,a in q['origins'].items():
                ids=[i for i,v in enumerate(q['layout'])if v['owner']==actor];n=self.objects[actor];path=[a,*[ps[i]for i in ids]];wires=[n['wire'],*[ws[i]for i in ids]];speed=300 if n['kind']=='gold_wheel'else 250
                lengths=[math.dist(a[:3],b[:3])for a,b in zip(path,path[1:])]
                packets.append(_npc_ground_path(actor,wires,math.atan2(path[-1][1]-a[1],path[-1][0]-a[0]),speed=speed))
                moves.append((n,dict(begin=now,end_at=now+sum(lengths)/speed,start=a,end=path[-1],wire_end=wires[-1],path=path,wires=wires,lengths=lengths,speed=speed)))
            self._event('move')
            for n,s in moves:s['begin']=r.clock();s['end_at']=s['begin']+sum(s['lengths'])/s['speed'];n['step']=s
            self.next_move=r.clock()+.2
        else:
            object_kind=q['layout'][0]['owner'];n=self._node(object_kind,f'object:{self.cycle}:{self.object_serial}',ps[0],ws[0]);packets=[self._spawn(n)]
            if object_kind in('gold_wheel','water_tornado'):packets.append(build_npc_walk_speed(n['actor'],300 if object_kind=='gold_wheel'else 250))
            self._event('object:'+kind,advance=kind=='release');self.objects[n['actor']]=n;self.object_serial+=1
            if kind=='fire':self.fire_due=None;self.fire_point=None;self.effect_done=True
            elif kind=='gold':self.gold_due=None;self.effect_done=True
            elif kind=='release':
                remains=next(v for v in self.gold_remains if v['actor']==q['remains']);remains['next_wheel']=r.clock()+15
            elif kind=='element':
                self.effect_done=True
                if object_kind=='earth':self.next_earth=r.clock()+5;self.next_earth_aoe=r.clock()+6
        self.pending=None
        return packets

    def _position(self,n,when):
        s=n['step']
        if s is None:return n['physical'],n['wire']
        left=max(0,(when-s['begin'])*s['speed'])
        for i,length in enumerate(s['lengths']):
            if length and left<=length:
                f=left/length;a=s['path'][i];b=s['path'][i+1];u=s['wires'][i];v=s['wires'][i+1]
                return tuple(a[j]+f*(b[j]-a[j])for j in range(3))+(a[3],),tuple(round(u[j]+f*(v[j]-u[j]))for j in range(3))+(u[3],)
            left-=length
        return s['end'],s['wire_end']

    def _contact(self,a,b,c,radius):
        if a[3]!=c[3]or b[3]!=c[3]:return None
        dx=b[0]-a[0];dy=b[1]-a[1];x=a[0]-c[0];y=a[1]-c[1];aa=dx*dx+dy*dy;bb=2*(x*dx+y*dy);cc=x*x+y*y-radius*radius
        if aa==0:
            if cc>0:return None
            lo,hi=0.,1.
        else:
            disc=bb*bb-4*aa*cc
            if disc<0:return None
            lo=max(0,(-bb-math.sqrt(disc))/(2*aa));hi=min(1,(-bb+math.sqrt(disc))/(2*aa))
        dz=b[2]-a[2];z=a[2]-c[2]
        if dz:
            limits=sorted(((-300-z)/dz,(300-z)/dz));lo=max(lo,limits[0]);hi=min(hi,limits[1])
        elif abs(z)>300:return None
        return lo if lo<=hi else None

    def _crosses(self,a,b,c,radius):return self._contact(a,b,c,radius)is not None

    def _travel_points(self,n,start,end):
        points=[self._position(n,start)[0]];s=n['step']
        if s:
            at=s['begin']
            for i,length in enumerate(s['lengths']):
                at+=length/s['speed']
                if start<at<end:points.append(s['path'][i+1])
        points.append(self._position(n,end)[0]);return points

    def _advance(self):
        now=self.r.clock();removed=set();cut=set();positions={}
        for actor,n in self.objects.items():
            if n['kind']not in('gold_wheel','water_tornado'):continue
            positions[actor]=self._position(n,now)
            if n['kind']!='gold_wheel':continue
            path=self._travel_points(n,self.move_at,now)
            for a,b in zip(path,path[1:]):
                events=[]
                for other,o in self.objects.items():
                    if o['kind']not in('fire_pile','wood_pillar')or o['kind']=='wood_pillar'and(o['cut']or other in cut):continue
                    contact=self._contact(a,b,o['physical'],200 if o['kind']=='fire_pile'else 150)
                    if contact is not None:events.append((contact,0 if o['kind']=='fire_pile'else 1,other))
                for _,kind,other in sorted(events):
                    if kind==0:removed.add(actor);break
                    cut.add(other)
                if actor in removed:break
        if removed or cut:
            packets=[build_npc_leave(a)for a in removed]+self.r._notice('五行相克：金轮遇火消散，割开的木桩保留清土作用。')
            self._event('element-collision')
            for actor in removed:del self.objects[actor]
            for actor in cut:self.objects[actor]['cut']=True
        else:packets=[]
        for actor,(p,w)in positions.items():
            if actor not in self.objects:continue
            n=self.objects[actor];n['physical']=p;n['wire']=w
            if n['step']is not None and now>=n['step']['end_at']:n['step']=None
        self.move_at=now;return packets

    def _move_request(self,p):
        origins={};layout=[]
        for actor,n in self.objects.items():
            a=n['physical'];d=math.dist(a[:2],p[:2])
            if n['kind']not in('gold_wheel','water_tornado')or n['step']is not None or a[3]!=p[3]or d<1:continue
            origins[actor]=a;length=min(600,d)
            layout.extend(dict(x=round(a[0]+(p[0]-a[0])*length/d*i/4),y=round(a[1]+(p[1]-a[1])*length/d*i/4),layer=a[3],owner=actor)for i in range(1,5))
        if layout:self._request('move',layout,origins)

    def contacts(self,kind,p):
        now=self.r.clock()
        if kind!='wood'and now<self.next_damage[kind]:return ()
        source='wood_pillar'if kind=='wood'else kind;radius=400 if kind=='wood'else 200 if kind=='fire_pile'else 150
        return tuple(a for a,n in self.objects.items()if n['kind']==source and(kind!='wood'or not n['cut']and now>=n['next_root'])and self._near(p,n['physical'],radius))

    def _hit(self,kind,p):
        actors=self.contacts(kind,p);percent=(0 if kind=='wood'else 15 if kind=='fire_pile'else 10)*len(actors)
        return self.r._attack(p,environment=YeerHit(self,self.serial,actors,tuple(p),min(2**31-1,self.r.store.state.powers[0][1]*percent//100),skill_id=66613,kind=kind))

    def _grant_pole(self):
        actor=self.r.mall.actor
        skill,buff=POLE_SKILLS[self.player_pole],POLE_BUFFS[self.player_pole]
        self.pole_granted=True
        return [build_skill_change(skill,forget=False,source_type=1),
                build_buff_add(actor,buff,actor,buff,0,run_forever=True)]

    def clear_pole(self):
        if not self.pole_granted:return []
        skill,buff=POLE_SKILLS[self.player_pole],POLE_BUFFS[self.player_pole]
        self.pole_granted=False
        return [build_buff_remove(self.r.mall.actor,buff,buff),build_skill_change(skill,forget=True,source_type=1)]

    def _toggle_pole(self,command_id):
        self._event('pole:'+command_id,advance=True)
        packets=self.clear_pole()
        self.player_pole^=1
        name='阳极' if self.player_pole else '阴极'
        return packets+self._grant_pole()+self.r._notice(f'已切换为{name}，请同时完成实际走位。')

    def _magnetic_safe(self,p):
        a=self.magnetic_origin;low,high=MAGNETIC_BANDS[self.magnetic_kind]
        match=(self.player_pole==self.boss_pole)==(self.magnetic_kind=='absorption')
        return match and self._near(p,a,high)and math.dist(p[:2],a[:2])>=low

    def state(self):
        if not self.active():return None
        sample=self.r._sample();p=sample[0]if sample else None;now=self.r.clock()
        g=dict(kind='yeer',stage=self.mode,boss=self.boss['physical'][:2],player=p[:2]if p else None,
               magnetic=None,peacocks=[],objects=[],eyes=[],carried=self.carried,fire=None)
        ops=[dict(id='toggle_pole',label='F 切换磁极',enabled=self.started is not None and(self.magnetic_due is None or now<self.magnetic_due))]
        text=f'已完成 {self.phase}/5 轮，土降攻 {self.earth_stacks}/6 层，当前为'+('阳极。'if self.player_pole else'阴极。')
        tips=[]
        if self.phase<5:
            leave=ORDER[self.phase]
            if self.mode in('return','spawn','break','wait'):
                broken=0
                for key,n in self.peacocks.items():
                    empty=n['dingli'][0]==0;broken+=int(empty)
                    g['peacocks'].append(dict(position=n['physical'][:2],name=NAMES[key],leave=key==leave,
                                              broken=empty,dingli=n['dingli'][0]))
                if self.mode=='wait':tips.append(f'保留{NAMES[leave]}孔雀，{max(0,self.due-now):.1f} 秒后行动')
                elif self.mode=='break':tips.append(f'留{NAMES[leave]}孔雀，已破 {broken}/4 · {max(0,self.due-now):.1f} 秒')
                else:tips.append(f'冶儿回中，准备留{NAMES[leave]}孔雀')
            elif self.mode=='action':
                n=self.peacocks[leave]
                if n['hp'][0]>0:
                    g['peacocks'].append(dict(position=n['physical'][:2],name=NAMES[leave],leave=False,broken=False,dingli=None))
                    tips.append('击败'+NAMES[leave]+'孔雀')
                if self.fire_due is not None:
                    at=self.fire_point or p
                    if at:g['fire']=at[:2]
                    tips.append('等待火堆落地'if self.fire_point else f'把火带离中场 · {max(0,self.fire_due-now):.1f} 秒')
                if self.gold_due is not None and n['hp'][0]>0:tips.append(f'金轮出现还剩 {max(0,self.gold_due-now):.1f} 秒')
            else:tips.append(f'气血降至 {CUTS[self.phase]}% 后，留{NAMES[leave]}孔雀，破其余四只定力')
        elif self.array_done:tips.append('五行阵已破，击败冶儿')
        elif self.mode=='array_spawn':tips.append('已集齐五行，准备入阵')
        for n in self.objects.values():
            pos=self._position(n,now)[0]
            g['objects'].append(dict(kind=n['kind'],position=pos[:2],end=n['step']['end'][:2]if n['step']else None,cut=n['cut']))
        if self.next_earth_aoe!=math.inf:text+=f' 土之领域还剩 {max(0,self.next_earth_aoe-now):.1f} 秒。'
        for remains in self.gold_remains:
            at=remains['physical'];ready=max(self.retry,remains['next_wheel'])
            g['objects'].append(dict(kind='remains',position=at[:2]))
            label='G 金遗骸补轮'+(f' · {ready-now:.1f} 秒'if now<ready else' · 靠近至3米')
            ops.append(dict(id=f'release_wheel:{remains["actor"]}',label=label,enabled=bool(p and self._near(p,at,300)and now>=ready and self.pending is None and self.mode not in('array','array_spawn'))))
        if self.mode=='array':
            tips.append(f'已亮 {len(self.lit)}/5 · 携带{NAMES[self.carried]if self.carried else"无"} · {max(0,self.due-now):.1f} 秒')
            for index,key in enumerate(ORDER,1):
                n=self.eyes[key];lit=key in self.lit;near=bool(p and self._near(p,n['physical'],300))
                g['eyes'].append(dict(key=key,name=NAMES[key],position=n['physical'][:2],lit=lit,near=near))
                if near and not lit:tips.append(('G 点亮'if self.carried==key else f'先按 {index} 携带{NAMES[key]}，再点亮')+NAMES[key]+'眼')
                ops.append(dict(id='carry:'+key,label=f'{index} 携带{NAMES[key]}',enabled=key in self.elements and now<self.due))
                ops.append(dict(id='light:'+key,label='点亮'+NAMES[key]+'眼'+(''if self.carried==key else'（错配重置）'),enabled=not lit and near and now<self.due))
        if self.magnetic_due is not None:
            a=self.magnetic_origin;inner,outer=MAGNETIC_BANDS[self.magnetic_kind]
            match=(self.player_pole==self.boss_pole)==(self.magnetic_kind=='absorption')
            safe=bool(p and self._magnetic_safe(p))
            g['magnetic']=dict(center=a[:2],inner=inner,outer=outer,matched=match,safe=safe)
            text+=f' 首领{"阳"if self.boss_pole else"阴"}极。'
            if p:text+=f' 距判定中心 {math.dist(p[:2],a[:2])/100:.1f} 米。'
            goal='吸溃同极，贴近至8米内'if inner==0 else'荆棘异极，移至12–35米'
            tips.insert(0,('切极和站位正确，保持'if safe else (''if match else'按 F 切极，')+goal)+f' · {max(0,self.magnetic_due-now):.1f} 秒')
        if not p:tips.insert(0,'等待角色位置')
        g['task']='\n'.join(tips)
        return dict(token=self.token,round=self.round,title='傀儡·冶儿 · 五行与玄磁',text=text,operations=ops,geometry=g)

    def interact(self,operation,token,round_id,command_id):
        view=self.state();r=self.r
        if view is None or token!=self.token or type(round_id)is not int or round_id!=self.round:raise ValueError('冶儿交互轮次已变化')
        if not any(o['id']==operation and o['enabled']for o in view['operations']):raise ValueError('请在当前窗口靠近对应机关')
        if operation=='toggle_pole':
            return self._toggle_pole(command_id)
        if operation.startswith('release_wheel:'):
            remains=next(v for v in self.gold_remains if v['actor']==int(operation.split(':')[1]))
            self._object_request('gold_wheel',remains['physical'],tag='release')
            if self.pending is None:raise ValueError('补轮地形请求未受理，请稍后重试')
            self.pending['remains']=remains['actor']
            return r._notice('金遗骸正在核验地面，成功出现后开始15秒冷却。')
        action,key=operation.split(':')
        draft=copy.deepcopy(r.store.state);saved=draft.travel['instance']['yeer']
        if action=='carry':
            saved['carried']=key
            packets=r._notice('已携带'+NAMES[key]+'属性。');self._event('carry:'+command_id,draft,advance=True);self.carried=key;return packets
        if self.carried!=key:return self._reset_array('属性与阵眼不符')
        packets=r._notice(NAMES[key]+'眼已点亮。');last=len(self.lit)==4
        if last:packets.extend(build_npc_leave(n['actor'])for n in self.eyes.values())
        saved['lit'].append(key)
        self._event('light:'+command_id,draft,advance=True);self.lit.add(key)
        if last:self.array_done=True;self.mode='idle';self.eyes={};self.due=math.inf
        return packets

    def _reset_array(self,reason):
        r=self.r;nodes=[*self.peacocks.values(),*self.objects.values(),*self.eyes.values()]
        packets=[build_npc_leave(n['actor'])for n in nodes if n['visible']]+[build_unit_powers(self.boss['actor'],hp=(self.boss['hp'][1],self.boss['hp'][1]))]+r._notice(reason+'：冶儿回满，五轮重开。')
        draft=copy.deepcopy(r.store.state);ctx=draft.travel['instance'];ctx['hp'][str(self.boss['actor'])]=[self.boss['hp'][1]]*2
        actors={n['actor']for n in self.peacocks.values()if n['visible']}
        for actor in actors:ctx['hp'].pop(str(actor))
        ctx['dead']=[a for a in ctx['dead']if a not in actors]
        ctx.pop('yeer',None)
        self._event('array-reset',draft,advance=True);self.boss['hp']=(self.boss['hp'][1],self.boss['hp'][1]);self.phase=0;self.cycle+=1;self.mode='idle';self.due=math.inf
        for n in self.peacocks.values():r.dungeon_units.pop(n['actor'],None)
        self.peacocks={};self.objects={};self.eyes={};self.lit=set();self.elements=set();self.carried=None;self.array_done=False;self.gold_remains=[];self.earth_stacks=0
        self.fire_due=None;self.fire_point=None;self.gold_due=None;self.gold_dead_at=None;self.effect_done=False;self.active_element=None;self._cancel_pending();self.return_step=None;self.next_earth=math.inf;self.next_earth_aoe=math.inf;self.magnetic_due=None;self.next_magnetic=r.clock()+12
        return packets

    def _activate(self):
        r=self.r;key=ORDER[self.phase];others=[n for k,n in self.peacocks.items()if k!=key]
        packets=[build_npc_leave(n['actor'])for n in others]+r._notice(NAMES[key]+'孔雀开始行动，现在可以真实击杀。')
        if key=='huo':packets.extend(r._notice('点火4秒：把火带离场中，倒数结束在实际脚下落火。'))
        if key=='jin':packets.extend(r._notice('金傀儡15秒：及时击杀可阻止金轮，超时须引轮入火。'))
        draft=copy.deepcopy(r.store.state);ctx=draft.travel['instance']
        for n in others:ctx['hp'].pop(str(n['actor']))
        self._event('activate',draft);self.mode='action';self.active_element=key;self.effect_done=False;self.due=math.inf
        for n in others:n['visible']=False;r.dungeon_units.pop(n['actor'],None)
        if key=='huo':self.fire_due=r.clock()+4
        elif key=='jin':self.gold_due=r.clock()+15;self.gold_dead_at=None
        return packets

    def _finish_wave(self):
        r=self.r;n=self.peacocks[self.active_element];key=self.active_element
        packets=[build_npc_leave(n['actor']),*r._notice(NAMES[key]+'孔雀已击败，属性已收集。')]
        draft=copy.deepcopy(r.store.state);ctx=draft.travel['instance'];actors={n['actor']}
        for actor in actors:ctx['hp'].pop(str(actor))
        ctx['dead']=[a for a in ctx['dead']if a not in actors]
        saved=ctx['yeer']=dict(phase=self.phase+1)
        if self.phase<4:
            # 保留上一轮完成时的机关落点，重载时重新核地形，移动中的金轮重新追踪。
            objects=[]
            for o in self.objects.values():
                x,y,_,layer=self._position(o,r.clock())[0]
                objects.append(dict(kind=o['kind'],x=round(x),y=round(y),layer=layer,cut=o['cut']))
            wheel_ms=0
            if self.gold_remains:
                wheel_ms=round(1000*(r.store.wall_clock()+max(0,self.gold_remains[0]['next_wheel']-r.clock())))
            saved.update(objects=objects,stacks=self.earth_stacks,wheel_ms=wheel_ms)
        self._event('wave-finish',draft);self.elements.add(key)
        if key=='jin':self.gold_remains.append(dict(actor=n['actor'],physical=n['physical'],wire=n['wire'],next_wheel=r.clock()))
        for node in self.peacocks.values():r.dungeon_units.pop(node['actor'],None)
        self.peacocks={};self.active_element=None;self.phase+=1;self.mode='array_spawn'if self.phase==5 else'idle';self._cancel_pending()
        return packets

    def _array(self):
        r=self.r;eyes={k:self._node('array_'+k,f'array:{self.cycle}:{k}',*self.ground['array:'+k])for k in ORDER}
        draft=copy.deepcopy(r.store.state);ctx=draft.travel['instance']
        if 'yeer'in ctx and 'deadline_ms'in ctx['yeer']:
            seconds=max(0,ctx['yeer']['deadline_ms']/1000-r.store.wall_clock())
        else:
            seconds=90
            ctx['yeer']=dict(phase=5,deadline_ms=round((r.store.wall_clock()+seconds)*1000),lit=[],carried=None)
        packets=[build_npc_leave(n['actor'])for n in self.objects.values()]+[self._spawn(n)for n in eyes.values()]
        packets.extend(r._notice(f'五行大阵还剩{math.ceil(seconds)}秒，携对应属性到阵眼3米内逐一点亮。'))
        self._event('array-open',draft,advance=True);self.eyes=eyes;self.objects={};self.earth_stacks=0;self.next_earth=math.inf;self.next_earth_aoe=math.inf
        self.mode='array';self.due=r.clock()+seconds;self.gold_remains=[];self._cancel_pending()
        return packets

    def poll(self):
        if not self.active():return []
        r=self.r;now=r.clock();sample=r._sample()
        if sample is None or not self.boss['aggro']:
            if self.pending and now>self.pending['deadline']:self._cancel_pending();self.retry=now+1
            return []
        p=sample[0]
        if self.started is None:
            if self.pending is None:self._layout_request();return []
            return self._ground_poll()
        if self.fire_due is not None and now>=self.fire_due and self.fire_point is None:self.fire_point=tuple(p)
        from native_dungeon_failure import fail
        if self.magnetic_due is not None and now>=self.magnetic_due:
            if not self._magnetic_safe(p):return fail(self,'玄磁极性或站位错误')
            packets=r._notice('玄磁极性与站位正确。');self._event('magnetic-safe',advance=True);self.magnetic_due=None;return packets
        if self.mode in('break','wait'):
            broken=[k for k,n in self.peacocks.items()if n['dingli'][0]==0]
            if len(broken)==5:
                if now<npc_shangshan_cast_until(self.boss):return []
                return fail(self,'五只孔雀全部破定')
            if self.mode=='break'and len(broken)==4:
                if ORDER[self.phase]in broken:return fail(self,'留存孔雀属性错误')
                packets=r._notice('四只破定正确，等待留存孔雀15秒后行动。');self._event('four-broken');self.mode='wait';self.due=r.clock()+15;return packets
            if self.mode=='break'and now>=self.due:return fail(self,'孔雀破定超过120秒')
            if self.mode=='wait'and now>=self.due:return self._activate()
        if self.mode=='array'and now>=self.due:return self._reset_array('五行阵超时')
        if self.objects:
            packets=self._advance()
            if packets:return packets
            wood=any(n['kind']=='wood_pillar'and self._near(p,n['physical'],400)for n in self.objects.values())
            if wood and self.earth_stacks:
                packets=r._notice('接触木桩，土降攻已清除。');self._event('wood-cleanse');self.earth_stacks=0;return packets
            if now>=self.next_earth:
                stacks=min(6,self.earth_stacks+1);packets=r._notice(f'土降攻{stacks}/6层。')
                self._event('earth-stack');self.earth_stacks=stacks;self.next_earth=r.clock()+5;return packets
            if now>=self.next_earth_aoe:
                earth=[n for n in self.objects.values()if n['kind']=='earth'];gone=[a for a,n in self.objects.items()if n['kind']=='water_tornado'and any(self._near(n['physical'],e['physical'],600)for e in earth)]
                packets=[build_npc_leave(a)for a in gone]+r._notice('土之领域发动，范围6米内水龙卷消散。');self._event('earth-aoe');self.next_earth_aoe=r.clock()+6
                for actor in gone:del self.objects[actor]
                return packets
            for kind in('wood','fire_pile','gold_wheel','water_tornado'):
                if self.contacts(kind,p):return self._hit(kind,p)
        if self.pending is not None:
            packets=self._ground_poll()
            if packets:return packets
        if self.mode=='action':
            key=self.active_element;n=self.peacocks[key]
            if key=='huo'and self.fire_due is not None and now>=self.fire_due:
                if self.fire_point is None:self.fire_point=tuple(p)
                self._object_request('fire_pile',self.fire_point,tag='fire')
            elif key=='jin'and self.gold_due is not None:
                if n['hp'][0]<=0 and self._gold_death_time()<self.gold_due:
                    packets=r._notice('金傀儡15秒内实际击杀，未生成追踪轮。');self._event('gold-fast');self.gold_due=None;self.effect_done=True;return packets
                if now>=self.gold_due:self._object_request('gold_wheel',n['physical'],tag='gold')
            elif key in('mu','tu','shui')and not self.effect_done:self._object_request(dict(mu='wood_pillar',tu='earth',shui='water_tornado')[key],n['physical'],tag='element')
            if n['hp'][0]<=0 and self.effect_done:return self._finish_wave()
        if self.mode=='array_spawn':
            if r.context['map_id']==11601 and now<npc_shangshan_cast_until(self.boss):return []
            return self._array()
        if self.mode=='idle'and self.phase<5 and self.magnetic_due is None and self.boss['hp'][0]<=self.boss['hp'][1]*CUTS[self.phase]//100:
            packets=r._notice(f'第{self.phase+1}轮孔雀：冶儿回场中，留{NAMES[ORDER[self.phase]]}，先破其余四只定力。')
            self._event('wave-start');self.mode='return'if math.dist(self.boss['physical'][:3],self.ground['center'][0][:3])>1 else'spawn';self._cancel_pending();return [*self._stop(),*packets]
        if self.mode=='return':
            if self.return_step is not None:
                n=dict(step=self.return_step,physical=self.boss['physical'],wire=self.boss['wire']);physical,wire=self._position(n,now)
                if now>=self.return_step['end_at']:
                    packets=[build_npc_stop(self.boss['actor'],wire,0.)];self._event('return-arrival');self.boss['physical']=physical;self.boss['wire']=wire;self.return_step=None;self.mode='spawn';return packets
                self.boss['physical']=physical;self.boss['wire']=wire
            else:
                a=self.boss['physical'];p=self.ground['center'][0]
                self._request('return',[dict(x=round(a[0]+(p[0]-a[0])*i/4),y=round(a[1]+(p[1]-a[1])*i/4),layer=a[3],owner='boss')for i in range(1,5)],{'boss':a})
            return []
        if self.mode=='spawn':self._request('wave',[dict(p,owner=k)for k,p in self.spec['peacock_points'].items()])
        if self.magnetic_due is None and now>=self.next_magnetic and now>=npc_shangshan_cast_until(self.boss):
            kind='absorption'if self.magnetic_count%2==0 else'thorns';pole=1-self.player_pole if kind=='absorption'else self.player_pole
            packets=r._notice('玄磁3秒内按F切极并走位，'+ ('同极吸溃贴近8米。'if kind=='absorption'else'异极荆棘远离至12–35米。')+f'首领{"阳"if pole else"阴"}极。')
            self._event('magnetic-open',advance=True);self.magnetic_kind=kind;self.boss_pole=pole;self.magnetic_count+=1;self.magnetic_due=r.clock()+3;self.next_magnetic=r.clock()+18;stop=self._stop();self.magnetic_origin=self.boss['physical']
            actor=self.boss['actor'];buff=30202+pole
            return [*stop,build_buff_add(actor,buff,actor,buff,3000),*packets]
        if now>=self.next_move:self._move_request(p)
        return []

    def cleanup(self):
        packets=self.clear_pole()+[build_npc_leave(n['actor'])for n in[*self.objects.values(),*self.eyes.values()]]
        self._cancel_pending();self.return_step=None;self.objects={};self.eyes={};self.peacocks={};self.gold_remains=[];self.magnetic_due=None;return packets


def thresholds(mid,bid,values):return CUTS if mid in(11600,11601)and bid==2 else values


def attack_options(mid,bid,options):
    if mid not in(11600,11601)or bid!=2:return options
    from native_all_dungeon_attacks import choices,_sequences,_aimed_engagement
    direct=[_aimed_engagement(o)for o in choices(mid,bid)if o['skill_id']in(74202,74231)]
    return direct+[_sequences()[74210]]
