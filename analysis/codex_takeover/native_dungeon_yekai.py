"""叶开：原飞刀身份、真实路径与明示的单人接转刀规则。"""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math,uuid
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from native_dungeon_packets import _npc_ground_path,build_npc_stop,build_npc_walk_speed
from native_dungeon_hazard import HazardHit
from native_zhenwu_visual_resources import npc_shangshan_cast_until
from native_dungeon_cast_visuals import CastVisuals

@lru_cache(maxsize=1)
def resources():
    d=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/yekai.json').read_bytes())
    if d['schema']!='offline-document-yekai-v1':raise ValueError('叶开机制数据版本不符')
    return d

@dataclass(frozen=True)
class YekaiHit(HazardHit):
    kind:str='dart'
    job_id:int=0

    @property
    def receipt(self):return f'yekai:{self.controller.token}:{self.kind}:{self.serial}'

    def validate(self):
        m=self.controller
        if m.r.document_mechanics is not m or not m.active()or m.serial!=self.serial or not self.actors or self.actors!=m.contacts(self.kind,self.position,self.job_id):raise ValueError('叶开来袭凭据已变化')

    def quote(self,defender,*,incoming,incoming_modifiers=None):
        self.validate()
        if self.kind=='basic':
            from native_dungeon_damage import quote_npc_attack,POLICY
            r=self.controller.r;data=r._npc_data();node=copy.deepcopy(data['nodes'][str(self.skill_id)]);node['selection'].update(distanceMin=0,distanceMax=100000,range=100000)
            q=quote_npc_attack(self.skill_id,r._npc(),defender,policy=POLICY,rng=r.rng,catalog_data=dict(data,nodes={**data['nodes'],str(self.skill_id):node}),aggregate_combo=False,incoming=incoming,incoming_modifiers=incoming_modifiers)
            q.update(document_receipt=self.receipt,hazard_actors=self.actors);return q
        q=HazardHit.quote(self,defender,incoming=incoming,incoming_modifiers=None)
        q['notes']=['叶开附件机制的明确离线百分比伤害；原20182900/20182904飞刀身份和69505/69519/69545载体保留，原逻辑及Buff未恢复，职业防御由既有来袭事务处理。'];return q

    def committed(self):
        m=self.controller
        if self.receipt not in m.r.context['casts']:raise ValueError('叶开来袭尚未成功提交')
        m.serial+=1
        if m.r.context['hp'][str(m.boss['actor'])][0]<=0:return
        m._resolved(self.kind,self.job_id,self.actors)

class Yekai:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.spec=resources()['encounter'];self.rules=resources()['rules'];self.token=uuid.uuid4().hex
        self.round=0;self.serial=1;self.commands=set();self.closed=False;self.failed=False;self.phase=0;self.started=None;self.jobs={};self.job_serial=0
        self.cast_visuals=CastVisuals()
        self.pending=None;self.query_serial=0;self.retry=0;self.ground={};self.objects={};self.pair=None;self.pair_index=0;self.pairs_resolved=0;self.pairs_success=0;self.pair_started=False;self.selected=None
        self.created_counts=dict(white=0,black=0,marker=0,dart=0);self.barrage=None;self.darts_decision=None;self.deadline_hp=runtime.context['hp'][str(self.boss['actor'])][0];self.last_hp=self.deadline_hp;self.deadline_observed_at=None
        self.flying=None;self.flying_pending=False;self.flying_used=False;self.last_player=None;self.last_player_at=None;self.next_basic=math.inf

    def active(self):return not self.closed and not self.failed and self.r.active()and self.r.boss is self.boss and self.boss['hp'][0]>0 and self.r.store.state.powers[0][0]>0
    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):return None
    def block(self,job,position,plan):return None
    def project(self,c):return c
    def accepted(self,key,cast):return []

    def _near(self,p,q,radius):return p[3]==q[3]and abs(p[2]-q[2])<=300 and math.dist(p[:2],q[:2])<=radius

    def _controlled(self):
        e=getattr(self.r.c.active[0],'entry_skills',None)
        return bool(e and e.controlled(self.r.mall.actor))or self.r.clock()<self.r.document_control.stagger_until

    def _event(self,tag,draft=None,*,advance=True):
        if draft is None:draft=copy.deepcopy(self.r.store.state)
        receipt=f'yekai:{self.token}:{self.round}:{self.serial}:{tag}'
        if receipt in self.r.context['casts']:raise ValueError('叶开交互重复提交')
        ctx=draft.travel['instance'];ctx['casts']=(ctx['casts']+[receipt])[-256:];self.r._commit(draft)
        if advance:self.round+=1
        else:self.serial+=1

    def store_committed(self):
        if self.closed:return
        ctx=self.r.context;key=str(self.boss['actor'])
        if key not in ctx['hp']:return
        hp=ctx['hp'][key][0];now=self.r.clock();maximum=self.boss['hp'][1]
        if self.started is not None and self.darts_decision is None:
            if now<=self.started+20:self.deadline_hp=hp
            else:self._lock_deadline(now)
        if hp>0 and self.last_hp*100>maximum*41 and hp*100<=maximum*41 and not self.flying_used:self.flying_pending=True
        self.last_hp=hp
        if hp<=0:self.flying_pending=False;self.flying=None;self.jobs={}

    def _lock_deadline(self,now):
        self.darts_decision='skip'if self.deadline_hp*100<self.boss['hp'][1]*30 else'barrage';self.deadline_observed_at=now

    def prepare_death(self,draft,node):
        if node['actor']!=self.boss['actor']:return
        ctx=draft.travel['instance'];aux=set(self.r.dungeon_units)-{self.boss['actor']}
        for actor in aux:ctx['hp'].pop(str(actor),None)
        ctx['dead']=[actor for actor in ctx['dead']if actor not in aux]

    def _node(self,kind,key,p,w):
        template=20182900 if kind=='white'else 20182904 if kind in('black','dart')else 20184014
        src=self.spec['marker']if kind=='marker'else self.spec['npcs'][str(template)];a=src['attributes'];actor=(2<<48)|int.from_bytes(hashlib.sha256(f'{self.token}:{key}'.encode()).digest()[:6],'big')
        name={'white':'白刀（离线）','black':'黑刀（离线）','dart':'飞镖（离线）','marker':'刀位标记（离线）'}[kind]
        row=dict(boss_id=self.boss['row']['boss_id'],template_id=template,name=name,level=int(a['nLevel']),max_hp=int(a['nMAX_HP']),skills=[],original_definition=dict(attributes=a),position=dict(x=w[0],y=w[1],z=w[2],layer=w[3]))
        return dict(actor=actor,row=row,hp=(row['max_hp'],row['max_hp']),dingli=(0,0),kind=kind,physical=p,wire=w,spawn_physical=p,spawn_wire=w,step=None,visible=True,service=True,enemy=False,aggro=False,phase=0,next_attack=math.inf,skill_ready={},skill_index=0,last_move=0,target_is_boss=False,owned_facing_radians=0.,owned_facing_verified=True,owned_facing_origin='叶开已确认地形',hit=False,hazard=False,active_after=math.inf)

    def _spawn(self,n):
        a=n['row']['original_definition']['attributes'];w=n['wire']
        return build_npc_spawn(NpcSpawn(n['actor'],n['row']['template_id'],*w[:3],layer=w[3],name=n['row']['name'],level=n['row']['level'],hp=n['hp'],camp=int(a['dwGang']),nature=int(a['dwAttitude'])))

    def _request(self,kind,paths,**extra):
        if self.pending is not None or self.r.clock()<self.retry:return
        points=[];layout=[]
        for owner,path in paths.items():
            for i,p in enumerate(path):
                point=dict(key=f'yekai:{self.token}:{self.query_serial}:{owner}:{i}',x=round(p[0]),y=round(p[1]),layer=p[3]);points.append(point);layout.append((owner,i))
        ticket=self.r.terrain.request(self.r.scene,self.r.mall.actor,self.r.context['map_id'],points,self.boss['wire'][2])
        if ticket:self.pending=dict(kind=kind,paths=paths,points=points,layout=layout,ticket=ticket,answer=None,deadline=self.r.clock()+2,extra=extra);self.query_serial+=1
        else:self.retry=self.r.clock()+1

    def _path(self,a,b):return[tuple(a[j]+(b[j]-a[j])*i/4 for j in range(3))+(a[3],)for i in range(5)]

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
        if valid and q['kind']=='black':
            pair=self.pair;valid=pair is not None and pair['number']==q['extra']['number']and self._near(paths['move'][-1],self.objects[pair['white']]['physical'],100)
        if not valid:self._cancel_pending();self.retry=now+1;return []
        kind=q['kind'];extra=q['extra'];packets=[]
        if kind in('pair','darts')and(self.flying_pending or self.flying is not None):self.pending=None;return []
        if kind=='layout':
            self._event('layout');self.ground={k:(p[0],wires[k][0])for k,p in paths.items()}
            packets+=r._notice('叶开：20秒剩余低于30%跳飞镖，41%开飞剑读条。接刀用离线面板选择并接取，刀位标记代替缺失原刀体。')
        elif kind=='pair':
            number=self.pair_index+1;white=self._node('white',f'pair:{number}:white',paths['white'][0],wires['white'][0]);black=self._node('black',f'pair:{number}:black',paths['black'][0],wires['black'][0]);nodes=[white,black]
            for n in tuple(nodes):
                marker=self._node('marker',f'marker:{n["actor"]}',n['physical'],n['wire']);marker['row']['name']='白刀标记（离线）'if n['kind']=='white'else'黑刀标记（离线）';n['marker']=marker['actor'];marker['owner']=n['actor'];nodes.append(marker)
            packets=[self._spawn(n)for n in nodes];self._event('pair-spawn');at=r.clock();self.objects.update({n['actor']:n for n in nodes});r.dungeon_units.update({n['actor']:n for n in nodes})
            for n in nodes:self.created_counts[n['kind']]+=1
            self.pair_index=number;self.pair_started=True;self.selected=None;self.pair=dict(number=number,white=white['actor'],black=black['actor'],stage='catch',opened=at,catch_deadline=at+6,role=extra['role'],success=False)
            packets+=self._install_path(white,paths['white'],wires['white'],300,at)
            packets+=r._notice(f'第{number}/13对白刀：到5米刀位，先选择再接刀。未接倒计时6秒。')
        elif kind in('black','return','wrong'):
            pair=self.pair
            if pair is None or pair['number']!=extra['number']:self.pending=None;return []
            node=self.objects[pair['black'if kind=='black'else'white']];packets=self._path_packets(node,paths['move'],wires['move'],250 if kind=='black'else 600)
            self._event(kind+'-path');at=r.clock();self._set_path(node,paths['move'],wires['move'],250 if kind=='black'else 600,at)
            if kind=='black':pair.update(stage='black-moving')
            elif kind=='return':pair.update(stage='returning');black=self.objects[pair['black']];packets+=self._hide([black]);pair['success']=True
            else:pair.update(stage='wrong-moving');node.update(hazard=True,active_after=at,hit=False)
        elif kind=='darts':
            if self.barrage is None or self.flying is not None:self.pending=None;return []
            nodes=[];number=self.barrage['waves']
            for owner,path in paths.items():
                n=self._node('dart',f'dart:{number}:{owner}',path[0],wires[owner][0]);marker=self._node('marker',f'marker:{n["actor"]}',n['physical'],n['wire']);marker['row']['name']='飞镖标记（离线）';n['marker']=marker['actor'];marker['owner']=n['actor'];nodes.extend((n,marker));packets.extend((self._spawn(n),self._spawn(marker)))
            self._event('darts-spawn');at=r.clock()
            for n in nodes:self.objects[n['actor']]=n;r.dungeon_units[n['actor']]=n;self.created_counts[n['kind']]+=1
            for (owner,path),n in zip(paths.items(),nodes[::2]):n.update(hazard=False,active_after=at+2,queued_path=(path,wires[owner]))
            self.barrage['waves']+=1;self.barrage['next_wave']=at+2
        self.pending=None;return packets

    def _set_path(self,n,path,wires,speed,at):
        lengths=[math.dist(a[:3],b[:3])for a,b in zip(path,path[1:])];n['step']=dict(begin=at,end_at=at+sum(lengths)/speed,path=path,wires=wires,lengths=lengths,speed=speed)
        if'marker'in n:self.objects[n['marker']]['step']=n['step']

    def _path_packets(self,n,path,wires,speed):
        direction=math.atan2(path[-1][1]-path[0][1],path[-1][0]-path[0][0]);actors=[n['actor']]+([n['marker']]if'marker'in n else[])
        return[p for a in actors for p in(build_npc_walk_speed(a,speed),_npc_ground_path(a,wires,direction,speed=speed))]

    def _install_path(self,n,path,wires,speed,at):
        packets=self._path_packets(n,path,wires,speed);self._set_path(n,path,wires,speed,at);return packets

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

    def _hide(self,nodes):
        packets=[]
        for node in nodes:
            for n in[node]+([self.objects[node['marker']]]if'marker'in node else[]):
                if n['visible']:packets.append(build_npc_leave(n['actor']));n['visible']=False;n['hazard']=False
        return packets

    def _stop(self,n,at):
        p,w=self._position(n,at);n.update(physical=p,wire=w,step=None);packets=[build_npc_stop(n['actor'],w,0.)]
        if'marker'in n:
            marker=self.objects[n['marker']];marker.update(physical=p,wire=w,step=None);packets.append(build_npc_stop(marker['actor'],w,0.))
        return packets

    def _job(self,kind,warning,**extra):
        self.job_serial+=1;j=dict(id=self.job_serial,kind=kind,opened=self.r.clock(),due=self.r.clock()+warning);j.update(extra);self.jobs[j['id']]=j;return j

    def _segment_contact(self,a,b,radius):
        dx=b[0]-a[0];dy=b[1]-a[1];aa=dx*dx+dy*dy;bb=2*(a[0]*dx+a[1]*dy);cc=a[0]*a[0]+a[1]*a[1]-radius*radius;lo,hi=0.,1.
        if aa:
            disc=bb*bb-4*aa*cc
            if disc<0:return False
            lo=max(lo,(-bb-math.sqrt(disc))/(2*aa));hi=min(hi,(-bb+math.sqrt(disc))/(2*aa))
        elif cc>0:return False
        dz=b[2]-a[2]
        if dz:
            limits=sorted(((-300-a[2])/dz,(300-a[2])/dz));lo=max(lo,limits[0]);hi=min(hi,limits[1])
        elif abs(a[2])>300:return False
        return lo<=hi

    def _contact(self,n,p):
        now=self.r.clock();at=self._position(n,now)[0]
        expiry=n['step']['end_at']if n['step']else now
        if n['kind']=='dart'and self.barrage:expiry=min(expiry,self.barrage['due'])
        if n['active_after']<=now<=expiry and self._near(at,p,100):return True
        if self.last_player is None or now<=self.last_player_at or self.last_player[3]!=p[3]:return False
        start=max(self.last_player_at,n['active_after']);end=min(now,expiry)
        if start>=end:return False
        cuts={start,end};s=n['step']
        if s:
            t=s['begin']
            if start<t<end:cuts.add(t)
            for length in s['lengths']:
                t+=length/s['speed']
                if start<t<end:cuts.add(t)
        relative=[]
        for t in sorted(cuts):
            f=(t-self.last_player_at)/(now-self.last_player_at);player=tuple(self.last_player[i]+f*(p[i]-self.last_player[i])for i in range(3));obj=self._position(n,t)[0]
            if obj[3]!=p[3]:return False
            relative.append(tuple(player[i]-obj[i]for i in range(3)))
        return any(self._segment_contact(a,b,100)for a,b in zip(relative,relative[1:]))

    def contacts(self,kind,p,job_id=0):
        if kind=='projectile':return tuple(a for a,n in self.objects.items()if n['visible']and n['hazard']and not n['hit']and self._contact(n,p))
        j=self.jobs.get(job_id)
        if j is None or j['kind']!=kind or self.r.clock()<j['due']:return ()
        if kind=='flying':return(self.boss['actor'],)
        if kind=='explosion':return(self.boss['actor'],)if self._near(p,j['center'],300)else()
        origin=j['origin'];dx=p[0]-origin[0];dy=p[1]-origin[1];forward=dx*math.cos(j['direction'])+dy*math.sin(j['direction']);side=dy*math.cos(j['direction'])-dx*math.sin(j['direction'])
        return(self.boss['actor'],)if p[3]==origin[3]and abs(p[2]-origin[2])<=300 and 0<=forward<=2500 and abs(side)<=400 else()

    def _hit(self,kind,p,job_id=0):
        actors=self.contacts(kind,p,job_id)
        if not actors:return []
        percent=90 if kind=='flying'else 120 if kind=='explosion'else sum(20 if self.objects[a]['kind']=='dart'else 120 for a in actors)if kind=='projectile'else 0
        sid=69554 if kind=='basic'else 69519 if kind=='flying'else 69545 if kind=='projectile'else 69505
        packets=self.r._attack(p,environment=YekaiHit(self,self.serial,actors,tuple(p),math.ceil(self.r.store.state.powers[0][1]*percent/100),skill_id=sid,ordinary_skill=sid if kind=='basic'else 0,kind=kind,job_id=job_id))
        if job_id not in self.jobs:packets.extend(self.cast_visuals.end(job_id,0x400))
        return packets

    def _resolved(self,kind,job_id,actors):
        if kind=='projectile':
            for a in actors:self.objects[a]['hit']=True
        else:
            self.jobs.pop(job_id)
            if kind=='flying':self.flying=None

    def state(self):
        if not self.active():return None
        sample=self.r._sample()
        if sample is None:return None
        return self._view(sample[0],self.r.clock())

    def _view(self,p,now):
        free=not self._controlled();ops=[];decision={None:'待截止','skip':'已跳过','barrage':'飞镖进行中'if self.barrage else'飞镖待发','completed':'飞镖已结束'}[self.darts_decision];text=f'P{self.phase+1}，接转刀{self.pairs_resolved}/13（成功{self.pairs_success}），20秒判定：{decision}。'
        g=dict(kind='yekai',center=self.boss['physical'][:2],player=p[:2],stage='idle',darts=[],
               roles={k:v[0][:2]for k,v in self.ground.items()if k!='boss'},task='等待开战')
        if self.started is not None:
            g['task']=f'压血余 {max(0,self.started+20-now):.1f} 秒 · 剩余低于 30% 跳过飞镖'if self.darts_decision is None else'继续攻击叶开'
        if self.pair:
            pair=self.pair;white=self.objects[pair['white']];pos=self._position(white,now)[0];near=self._near(p,pos,150);role_point=self.ground[pair['role']][0];at_role=self._near(p,role_point,150)
            role={'north':'北','east':'东','south':'南','west':'西'}[pair['role']];stage={'catch':'接白刀','black-warning':'等待黑刀','black-moving':'等待刀尖相碰','turn':'转刀窗口','return-pending':'准备返刀','returning':'返刀中','wrong-pending':'错转预告','wrong-moving':'错转刀袭来','failed':'漏接爆炸'}[pair['stage']];black=self._position(self.objects[pair['black']],now)[0]
            text+=f' 第{pair["number"]}对·{role}，接刀站位({role_point[0]:.0f},{role_point[1]:.0f})，{stage}。'
            ops.append(dict(id=f'select:{white["actor"]}',label='选择本对白刀（离线）',enabled=bool(free and self.selected is None and pair['stage']=='catch'and now<=pair['catch_deadline'])))
            ops.append(dict(id='catch',label='接取已选白刀',enabled=bool(free and at_role and near and self.selected is not None and self.selected['actor']==white['actor']and self.selected['token']==self.token and pair['stage']=='catch'and now<=pair['catch_deadline'])))
            ops.append(dict(id='turn',label='转刀朝向叶开'if pair['stage']=='turn'and now<=pair['turn_due']else'转刀（时机错误）',enabled=bool(free and near and pair['stage']in('black-warning','black-moving','turn')and self.pending is None)))
            task=stage
            if pair['stage']=='catch':
                task=('先选白刀'if not self.selected else'现在接刀'if ops[1]['enabled']else'在刀位等白刀靠近')+f' · 余 {max(0,pair["catch_deadline"]-now):.1f} 秒'
            elif pair['stage']=='black-warning':task=f'保持站位 · 黑刀 {max(0,pair["black_due"]-now):.1f} 秒后出发'
            elif pair['stage']=='black-moving':task='保持站位，刀尖相碰再转'
            elif pair['stage']=='turn':
                left=max(0,pair['turn_due']-now);text+=f' 刀尖已相碰，转刀余{left:.2f}秒。'
                task=('现在转刀'if ops[2]['enabled']else'靠近白刀转刀')+f' · 余 {left:.2f} 秒'if now<=pair['turn_due']else'已超时，避开错刀'
            elif pair['stage'].startswith('wrong'):task='离开错刀路线'
            g.update(stage=pair['stage'],turn_ready=pair['stage']=='turn'and now<=pair['turn_due']and ops[2]['enabled'],white=pos[:2],black=black[:2],role=pair['role'],task=f'第{pair["number"]}对 · {role} · '+task)
        if self.barrage:
            g.update(stage='barrage',task=f'沿镖间空隙躲避 · 余 {max(0,self.barrage["due"]-now):.1f} 秒')
            for n in self.objects.values():
                if n['kind']!='dart'or not n['visible']or n['hit']:continue
                path=n['queued_path'][0]if 'queued_path'in n else n['step']['path']
                g['darts'].append(dict(position=self._position(n,now)[0][:2],end=path[-1][:2],warning='queued_path'in n))
        for j in self.jobs.values():
            left=max(0,j['due']-now)
            if j['kind']=='explosion':
                g.update(explosion=j['center'][:2],task=f'离开爆炸点 3 米 · 余 {left:.1f} 秒')
            elif j['kind']=='basic':
                g.update(basic=dict(origin=j['origin'][:2],direction=j['direction'],length=2500,width=800),task=f'横移避开刀气 · 余 {left:.1f} 秒')
                text+=f' 前方刀气余{left:.1f}秒，离开锁定直线。'
        if self.flying:g['task']+=f' · 飞剑 {max(0,self.flying["due"]-now):.1f} 秒'
        if self.barrage:text+=f' 飞镖余{max(0,self.barrage["due"]-now):.1f}秒。'
        if self.flying:text+=f' 飞剑余{max(0,self.flying["due"]-now):.1f}秒；实际击杀可取消。'
        return dict(token=self.token,round=self.round,title='叶开 · 接刀与飞镖',text=text,operations=ops,geometry=g)

    def interact(self,operation,token,round_id,command_id):
        sample=self.r._sample();now=self.r.clock()
        view=self._view(sample[0],now)if self.active()and sample is not None else None
        if view is None or command_id in self.commands or token!=self.token or type(round_id)is not int or round_id!=self.round or not any(o['id']==operation and o['enabled']for o in view['operations']):raise ValueError('叶开交互已换代或位置时机不符')
        pair=self.pair;white=self.objects[pair['white']]
        action=operation.split(':')[0]
        if action=='turn'and (pair['stage']!='turn'or now>pair['turn_due']):action='wrong-turn'
        self._event(action+':'+command_id);self.commands.add(command_id)
        if action=='select':
            self.selected=dict(actor=white['actor'],token=self.token,round=self.round);return self.r._notice('已通过离线面板选中本对白刀；到本对四方站位并靠近白刀后接取。')
        if operation=='catch':
            packets=self._stop(white,now);pair.update(stage='black-warning',caught_at=self.r.clock(),black_due=self.r.clock()+2);return packets+self.r._notice('白刀固定在接取处；2秒后黑刀接近，刀尖相碰再转。')
        valid=action=='turn';pair['stage']='return-pending'if valid else'wrong-pending'
        if not valid:pair['wrong_target']=tuple(sample[0])
        return self.r._notice('转刀成功，白刀回返抵消黑刀。'if valid else'转刀时机错误，白刀将沿锁定位置飞来！')

    def _finish_pair(self):
        pair=self.pair;self._event('pair-finish');packets=self._hide([self.objects[pair['white']],self.objects[pair['black']]]);self.pairs_resolved+=1;self.pairs_success+=int(pair['success']);self.pair=None;self.selected=None;return packets

    def _pair_poll(self,p):
        pair=self.pair;now=self.r.clock();white=self.objects[pair['white']];black=self.objects[pair['black']];stage=pair['stage']
        if stage=='catch'and now>pair['catch_deadline']:
            center=self._position(white,now)[0];self._event('catch-missed');pair['stage']='failed';self.selected=None;self._job('explosion',2,center=center);return self.r._notice('白刀落地，2秒后3米爆开，立即离开！')
        if stage=='black-warning'and now>=pair['black_due']and self.pending is None:
            a=self._position(black,now)[0];b=self._position(white,now)[0];self._request('black',{'move':self._path(a,b)},number=pair['number'])
        elif stage=='black-moving':
            a=self._position(black,now)[0];b=self._position(white,now)[0]
            if self._near(a,b,100):
                self._event('tips-overlap');packets=self._stop(black,now);pair.update(stage='turn',turn_opened=self.r.clock(),turn_due=self.r.clock()+.8);return packets+self.r._notice('刀尖相碰：0.8秒内手动转刀！')
        elif stage=='turn'and now>pair['turn_due']:
            self._event('turn-missed');pair.update(stage='wrong-pending',wrong_target=tuple(p));self.selected=None
        elif stage in('return-pending','wrong-pending')and self.pending is None:
            a=self._position(white,now)[0]
            if stage=='return-pending':b=self.boss['physical'];kind='return'
            else:
                target=pair['wrong_target'];angle=math.atan2(target[1]-a[1],target[0]-a[0]);b=(a[0]+1200*math.cos(angle),a[1]+1200*math.sin(angle),a[2],a[3]);kind='wrong'
            self._request(kind,{'move':self._path(a,b)},number=pair['number'])
        elif stage in('returning','wrong-moving')and now>=white['step']['end_at']:return self._finish_pair()
        elif stage=='failed'and not any(j['kind']=='explosion'for j in self.jobs.values()):return self._finish_pair()
        return []

    def _cancel_pending(self):
        if self.pending and self.pending['answer']is None:self.r.terrain.cancel_height(self.pending['ticket'])
        self.pending=None

    def _end_barrage(self):
        self._event('barrage-end')
        self._cancel_pending();self.barrage=None;self.darts_decision='completed'
        return self._hide([n for n in self.objects.values()if n['kind']=='dart'and n['visible']])

    def poll(self,*,position_ready=True):
        if not self.active():return []
        sample=self.r._sample()if position_ready else None
        now=self.r.clock()
        if sample is None:
            self.last_player=None;self.last_player_at=None
            if self.started is not None and self.darts_decision is None and now>self.started+20:self._lock_deadline(now)
            if self.barrage and now>=self.barrage['due']:return self._end_barrage()
            if self.pending and now>self.pending['deadline']:self._cancel_pending();self.retry=now+1
            return []
        p=tuple(sample[0])
        # 先结算本次采样前经过玩家的飞镖，再处理新一波地形或预警。
        packets=self._hit('projectile',p)if self.contacts('projectile',p)else self._poll(p)
        self.last_player=p;self.last_player_at=now
        return packets

    def _poll(self,p):
        r=self.r;now=r.clock();packets=[]
        if self.started is None:
            self._event('start');self.started=r.clock();self.deadline_hp=self.last_hp;self.next_basic=self.started+7;return r._notice('叶开已开战，20秒压血计时开始。')
        if self.darts_decision is None and now>self.started+20:self._lock_deadline(now)
        self.phase=0 if self.last_hp*100>self.boss['hp'][1]*70 else 1 if self.last_hp*100>self.boss['hp'][1]*40 else 2
        if self.barrage and now>=self.barrage['due']:return self._end_barrage()
        if self.pending:
            packets=self._ground_poll()
            if packets:return packets
        if not self.ground:
            if self.pending is None:
                a=self.boss['physical'];points={'boss':[a]}
                for name,dx,dy in(('north',0,500),('east',500,0),('south',0,-500),('west',-500,0)):points[name]=[(a[0]+dx,a[1]+dy,a[2],a[3])]
                self._request('layout',points)
            return packets
        if self.flying_pending and self.flying is None:
            self._event('flying-warning',advance=False);self.flying=self._job('flying',5);self.flying_pending=False;self.flying_used=True;packets+=[self.cast_visuals.begin(r,self.flying['id'],69519,self.boss['actor'],routine=0x21)];packets+=r._notice('41%飞剑预告5秒：真实击杀可直接结束；未击杀将承受全场高伤。')
            return packets
        shangshan=now<npc_shangshan_cast_until(self.boss)
        for j in list(self.jobs.values()):
            if shangshan and j['kind']=='basic':
                self._event('basic-cancel',advance=False);self._resolved('basic',j['id'],())
                packets.extend(self.cast_visuals.end(j['id'],0x200))
                return packets
            if r.clock()<j['due']:continue
            if self.contacts(j['kind'],p,j['id']):return packets+self._hit(j['kind'],p,j['id'])
            self._event(j['kind']+'-avoided',advance=False);self._resolved(j['kind'],j['id'],());return packets+self.cast_visuals.end(j['id'],0x400)
        launching=[n for n in self.objects.values()if n['visible']and'queued_path'in n and now>=n['active_after']]
        if launching:
            for n in launching:
                path,wires=n['queued_path'];packets.extend(self._path_packets(n,path,wires,600))
            self._event('dart-launch');at=r.clock()
            for n in launching:
                path,wires=n.pop('queued_path');self._set_path(n,path,wires,600,at);n.update(hazard=True,active_after=at)
            return packets
        expired=[n for n in self.objects.values()if n['kind']=='dart'and n['visible']and n['step']and now>=n['step']['end_at']]
        if expired:
            self._event('dart-expire');return self._hide(expired)
        if self.pair:
            packets=self._pair_poll(p)
            if packets:return packets
        busy=self.pair is not None
        if self.darts_decision=='barrage'and self.barrage is None and not busy and self.flying is None and self.pending is None:
            self._event('barrage-start');at=r.clock();self.barrage=dict(started=at,due=at+30,next_wave=at,waves=0);packets+=r._notice('飞镖阶段30秒：沿空隙移动，仍可真实攻击叶开。')
            return packets
        if self.barrage:
            if self.flying is None and self.pending is None and r.clock()>=self.barrage['next_wave']:
                a=self.boss['physical'];paths={}
                for i in range(12):
                    angle=(i*30+self.barrage['waves']*15)*math.pi/180;b=(a[0]+2400*math.cos(angle),a[1]+2400*math.sin(angle),a[2],a[3]);paths[str(i)]=self._path(a,b)
                self._request('darts',paths)
        elif self.flying is None and self.pending is None and self.pair is None and self.pair_index<13 and now>=self.started+15 and(self.pair_started or self.phase==0):
            index=self.pair_index;role=('north','east','south','west')[index//3]if index<12 else'north';a=self.ground['boss'][0];b=self.ground[role][0];black=(b[0]+(b[0]-a[0]),b[1]+(b[1]-a[1]),b[2],b[3]);self._request('pair',{'white':self._path(a,b),'black':[black]},role=role)
        elif not shangshan and self.flying is None and self.barrage is None and self.pair is None and self.pending is None and now>=self.next_basic:
            a=self.boss['physical'];direction=math.atan2(p[1]-a[1],p[0]-a[0]);self._event('basic-warning',advance=False);job=self._job('basic',2,origin=a,direction=direction);self.next_basic=r.clock()+7;packets+=[self.cast_visuals.begin(r,job['id'],69554,self.boss['actor'],routine=0x21,direction=direction)]
        return packets

    def cleanup(self,*,send_leave=True):
        self._cancel_pending()
        packets=self._hide(self.objects.values())if send_leave else []
        packets.extend(self.cast_visuals.clear());self.closed=True;self.objects={};self.barrage=None;self.pair=None;self.selected=None;self.jobs={};self.flying=None;self.flying_pending=False;return packets
