"""淳于末迪鹰王、龙卷、熔岩与下蹲；原资源和文档缺值分别记录。"""
from dataclasses import dataclass,field,replace
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math,uuid
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from native_dungeon_packets import _npc_ground_path,build_npc_stop,build_npc_walk_speed
from native_dungeon_hazard import HazardHit
from native_zhenwu_visual_resources import npc_shangshan_cast_until
from skill_protocol import build_cast_visual_probe


@lru_cache(maxsize=1)
def resources():
    d=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/chunyumodi.json').read_bytes())
    if d['schema']!='offline-document-chunyumodi-v1':raise ValueError('淳于末迪机制数据版本不符')
    return d


@dataclass(frozen=True)
class ChunyumodiHit(HazardHit):
    kind:str='wind'
    sampled_at:float|None=None
    outcome:dict=field(default_factory=dict,compare=False)

    @property
    def receipt(self):return f'chunyumodi:{self.controller.token}:{self.kind}:{self.serial}'

    def validate(self):
        m=self.controller
        if m.r.document_mechanics is not m or not m.active()or m.serial!=self.serial:raise ValueError('淳于末迪来袭来源已变化')
        if not self.actors or self.actors!=m.contacts(self.kind,self.position,self.sampled_at):raise ValueError('淳于末迪来袭范围或时点已变化')

    def quote(self,defender,*,incoming,incoming_modifiers=None):
        if self.kind=='squat':
            self.validate();r=self.controller.r
            from native_dungeon_damage import quote_npc_attack,POLICY
            q=quote_npc_attack(self.skill_id,r._npc(),defender,policy=POLICY,rng=r.rng,catalog_data=r._npc_data(),aggregate_combo=False,incoming=incoming,incoming_modifiers=incoming_modifiers)
            from native_dungeon_hazard import POLICY as HAZARD_POLICY
            q.update(arithmetic_policy=q['policy'],policy=HAZARD_POLICY,environmental=True,document_receipt=self.receipt,hazard_actors=self.actors)
            self.outcome['hit']=any(h['hit']for h in q['hits'])
            q['notes'].append('下蹲保留原74034系数4；只在实际命中并成功提交后叠灰层。');return q
        q=HazardHit.quote(self,defender,incoming=incoming,incoming_modifiers=None)
        q['notes']=['淳于末迪场景伤害：鹰王俯冲20%、龙卷每股10%、红圈80%、熔岩30%/铺满120%最大HP是离线补值。'];return q

    def stage(self,proposed,control):
        if self.kind=='squat':
            self.controller._stage_squat(proposed.travel['instance'],self.outcome['hit'])

    def committed(self):
        m=self.controller
        if self.receipt not in m.r.context['casts']:raise ValueError('淳于末迪来袭尚未提交')
        m.serial+=1;m.round+=1
        m._resolved(self.kind)


class Chunyumodi:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.spec=resources()['encounters'][str(runtime.context['map_id'])]
        self.token=uuid.uuid4().hex;self.serial=1;self.round=0;self.phase=0;self.started=None;self.gray=0
        self.mode='idle';self.due=math.inf;self.warning=None;self.pending=None;self.retry=0;self.query_serial=0;self.return_step=None;self.return_eagle=None
        self.dive_rule=resources()['runtime_rules']['eagle']['dive'];self.next_dive=math.inf;self.dive=None
        self.eagle=None;self.tornadoes={};self.wind_wave=0;self.next_wind=math.inf;self.next_move=0;self.wind_at=runtime.clock();self.wind_damage=0;self.wind_player=None
        self.next_pull=math.inf;self.origin=None;self.lava_at=None;self.lava_nodes=[];self.lava_damage=0;self.squat_index=0;self.squat_due=math.inf
        self.third_at=-math.inf;self.third_owner=None;self.third_generation=None;self.third_phase=None;self.third_packet=None;self.rush=None;self.seen={}
        if 'chunyumodi'in runtime.context:
            saved=runtime.context['chunyumodi'];self.gray=saved['gray'];self.squat_index=saved['squats']
            self.boss['aggro']=True;self.mode='return'

    def active(self):return self.r.active()and self.r.boss is self.boss and self.boss['hp'][0]>0 and self.r.store.state.powers[0][0]>0
    def block(self,job,position,plan):return None

    def _controlled(self,actor):
        e=getattr(self.r.c.active[0],'entry_skills',None)
        return bool(e and e.controlled(actor))

    def _cast_locked(self):
        return self._controlled(self.boss['actor'])or self.r.clock()<npc_shangshan_cast_until(self.boss)

    def _stage_squat(self,ctx,hit):
        progress=ctx['chunyumodi']
        progress['gray']=self.gray+int(hit)
        progress['squats']=max(self.squat_index+1,math.floor((self.r.clock()-self.lava_at+3.5)/45))

    def _event(self,tag,draft=None):
        r=self.r
        if draft is None:draft=copy.deepcopy(r.store.state)
        if tag in ('avoid:squat','cancel:squat'):self._stage_squat(draft.travel['instance'],False)
        receipt=f'chunyumodi:{self.token}:event:{self.round}:{tag}'
        if receipt in r.context['casts']:raise ValueError('淳于末迪事件重复提交')
        draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:];r._commit(draft);self.round+=1

    def _stop(self):
        r=self.r;b=self.boss;packets=r._interrupt_boss_stage(b,r.clock());r._cancel_walk_query();s=b['step']
        if s:
            f=max(0,min(1,(r.clock()-s['begin'])/(s['end_at']-s['begin'])))
            b['physical']=tuple(s['start'][i]+f*(s['end'][i]-s['start'][i])for i in range(3))+(s['start'][3],)
            b['wire']=tuple(round(b['wire'][i]+f*(s['wire_end'][i]-b['wire'][i]))for i in range(3))+(b['wire'][3],)
        b['step']=None;return [*packets,build_npc_stop(b['actor'],tuple(round(v)for v in b['wire']),b['owned_facing_radians'])]

    def project(self,c):
        if not self.active()or'chunyumodi-document'in c.adapter_notes or c.actor_id!=self.boss['actor']:return c
        floor=c.max_hp*(90 if self.phase==0 else 60)//100 if self.phase<2 else 0;s=c.stats;factor=1+self.gray*.1
        s=replace(s,external_attack=tuple(min(2**31-1,v*factor)for v in s.external_attack),internal_attack=tuple(min(2**31-1,v*factor)for v in s.internal_attack),external_defense=s.external_defense*factor,internal_defense=s.internal_defense*factor)
        return replace(c,stats=s,hp_floor=min(c.hp,floor),adapter_notes=(*c.adapter_notes,'chunyumodi-document'))

    def open_stage(self,job,position):
        if job['root']not in(74001,74012):return None,[]
        if job['index']==0:job['document_origin']=self.boss['physical'];job['document_direction']=math.atan2(position[1]-self.boss['physical'][1],position[0]-self.boss['physical'][0])
        text='正面120度、7米扇形，横移或绕背。'if job['root']==74001 else'前方9米×5米连续刀光，四段固定初始方向。'
        return job['document_direction'],self.r._notice(text)if job['index']==0 else[]

    def inside(self,job,p):
        if job is None or job['root']not in(74001,74012):return None
        a=job['document_origin'];d=job['document_direction'];dx=p[0]-a[0];dy=p[1]-a[1];forward=dx*math.cos(d)+dy*math.sin(d);side=dy*math.cos(d)-dx*math.sin(d)
        if p[3]!=a[3]or abs(p[2]-a[2])>(300 if job['root']==74001 else 200):return False
        return math.hypot(dx,dy)<=700 and abs(math.atan2(side,forward))<=math.pi/3 if job['root']==74001 else 0<=forward<=900 and abs(side)<=250

    def quote(self,sid,caster,defender,**kwargs):
        from native_dungeon_damage import quote_npc_attack
        data=self.r._npc_data();node=copy.deepcopy(data['nodes'][str(sid)])
        # 径向预筛包含整个水平扇形/矩形及允许高差，最终形状由inside判定。
        node['selection'].update(distanceMin=0,distanceMax=math.hypot(700,300)if sid==74001 else math.sqrt(900**2+250**2+200**2))
        q=quote_npc_attack(sid,caster,defender,catalog_data=dict(data,nodes={**data['nodes'],str(sid):node}),aggregate_combo=False,**kwargs)
        q['notes'].append('文件120度扇形；矩形保留原9米×5米，离线统一子段9米判定并锁首段方向。');return q

    def state(self):
        if not self.active():return None
        r=self.r;now=r.clock();sample=r._sample();p=sample[0]if sample else None
        b=self.boss;c=self.spec['center_point']
        g=dict(kind='chunyumodi',phase=self.phase+1,mode=self.mode,center=(c['x'],c['y']),boss=b['physical'][:2],
               player=p[:2]if p else None,winds=[],eagle=None,dive=None,blade=None,blast=None,lava=None)
        text=f'第{self.phase+1}阶段，灰层{self.gray}（每层内外攻防+10%）。'
        tips=[]
        if self.phase==0 and 'chunyumodi'not in r.context:text+='90%回中召鹰。'
        if self.mode=='return':
            if 'chunyumodi'in r.context:tips.append('恢复本场站位')
            elif self.return_step:tips.append(f'回中召鹰 · {max(0,self.return_step["summon_at"]-now):.1f} 秒')
            else:tips.append('首领准备跳回中场召鹰')
        job=b.get('battle_sequence')
        if job and job['root']in(74001,74012)and 'document_origin'in job:
            fan=job['root']==74001
            g['blade']=dict(origin=job['document_origin'][:2],direction=job['document_direction'],fan=fan,
                            length=700 if fan else 900,width=500,inside=p is not None and self.inside(job,p))
            tips.append(('扇形刀气'if fan else f'矩形刀气第{job["index"]+1}段')+f' · {max(0,b["next_attack"]-now):.1f} 秒')
        if self.eagle:
            if self.eagle['hp'][0]:
                from native_dungeon_units import position
                g['eagle']=position(self.eagle,now)[0][:2]
                text+=f' 鹰王{self.eagle["hp"][0]}/{self.eagle["hp"][1]}。'
                if self.dive and self.dive['stage']!='back':
                    d=self.dive;left=max(0,d['due']-now)
                    g['dive']=dict(target=d['target'][:2],radius=self.dive_rule['radius_cm'],stage=d['stage'])
                    tips.append(('鹰王即将俯冲'if d['stage']=='warning'else'鹰王即将落地')+f' · {left:.1f} 秒')
            else:text+=' 鹰王已击败。'
        for n in self.tornadoes.values():
            pos=self._position(n,now)[0]
            g['winds'].append(dict(position=pos[:2],end=n['step']['end'][:2]if n['step']else None))
        if self.phase==1:
            text+=f' 在场龙卷 {len(self.tornadoes)} 股。'
            if self.eagle['hp'][0]and self.mode!='lava':text+=f' 下次召风约 {max(0,self.next_wind-now):.1f} 秒。'
        if self.mode in('pull','burst'):
            g['blast']=dict(center=self.origin[:2],radius=700)
            tips.append(('即将吸附'if self.mode=='pull'else'红圈爆发')+f' · {max(0,self.due-now):.1f} 秒')
        if self.lava_at is not None:
            radius=self.lava_radius();center=self.lava_nodes[0]['physical'];remaining=max(0,130-(now-self.lava_at))
            g['lava']=dict(center=center[:2],radius=radius,boundary=3000,
                           distance=math.dist(p[:2],center[:2])if p and p[3]==center[3]else None)
            text+=f' 熔岩半径 {radius/100:.1f} 米，{remaining:.1f} 秒后铺满。'
            if self.mode=='squat':
                tips.append(f'下蹲倒计时 {max(0,self.due-now):.1f} 秒 · 三跳接穿云')
                if p and self._rush_air(p):tips.append('当前腾空位移达标')
            else:tips.append(f'下次下蹲约 {max(0,self.squat_due-now):.1f} 秒')
        if not p:tips.insert(0,'等待角色位置')
        g['task']='　'.join(tips)
        return dict(token=self.token,round=self.round,title='淳于末迪 · 鹰与熔岩',text=text,operations=[],geometry=g)

    def interact(self,operation,token,round_id,command_id):raise ValueError('淳于末迪需要实际走位、跳跃或攻击鹰王')

    def _air(self):
        r=self.r;s=r.entry_sample(r.scene,r.mall.actor,r.context['map_id'])
        if s is None:return None
        from native_air_fact import project
        return project(dict(scope=(r.mall.actor,r.context['map_id'],r.scene,r.instance)),s).get('original_native_is_air')

    def accepted(self,key,cast):
        r=self.r;e=getattr(r.c.active[0],'entry_skills',None)
        if not self.active()or e is None or r.casts.get(key)is not cast or not cast['charged']or not cast['accepted']or self.seen.get(key)==id(cast):return []
        if cast['instance']!=r.instance or cast['scene']!=r.scene or cast.get('entry_controller')!=id(e)or cast.get('entry_generation')!=e.generation or key[0]not in(1101391,1103200):return []
        field='native45_committed_at'if key[0]==1101391 else'motion_committed_at'
        phases=[(raw,p)for raw,p in e.issued.items()if p['root']==key[0]and p['flow']==key[1]and p['kind']=='default'and p.get('done')and e.authorize(raw)is p and field in p]
        if not phases:return []
        raw,p=phases[0]
        if f'entry:{cast["entry_prefix"]}:{p["ordinal"]}:{p["skill"]}'not in r.context['casts']:raise ValueError('淳于末迪跳跃缺实际提交凭据')
        if key[0]==1101391:self.third_at=p[field];self.third_owner=e;self.third_generation=e.generation;self.third_phase=p;self.third_packet=raw
        elif e is self.third_owner and e.generation==self.third_generation+1 and self.third_phase.get('cancel_reason')=='new_entry'and 0<=p[field]-self.third_at<=2:self.rush=dict(at=p[field],origin=p['motion_origin'],scope=p['motion_scope'],direction=p['motion_direction'],third=self.third_at,owner=e,generation=e.generation,phase=p,packet=raw)
        self.seen[key]=id(cast)
        while len(self.seen)>256:del self.seen[next(iter(self.seen))]
        return []

    def _rush_air(self,p):
        q=self.rush;r=self.r;e=getattr(r.c.active[0],'entry_skills',None)
        if q is None or e is not q['owner']or e.generation!=q['generation']or e.authorize(q['packet'])is not q['phase']or q['scope']!=(r.mall.actor,r.context['map_id'],r.scene,r.instance)or not 0<=r.clock()-q['at']<=1.5 or not 0<=r.clock()-q['third']<=3 or self._air()is not True:return False
        a=q['origin'];dx=p[0]-a[0];dy=p[1]-a[1];d=q['direction']
        return p[3]==a[3]and dx*math.cos(d)+dy*math.sin(d)>=400 and abs(-dx*math.sin(d)+dy*math.cos(d))<=200

    def _node(self,kind,key,physical,wire,template=None):
        template=self.spec['kinds'][kind]if template is None else template;a=self.spec['npcs'][str(template)]['attributes'];hp=int(a['nMAX_HP']);dp=int(a['nMAX_DINGLI'])
        actor=(2<<48)|int.from_bytes(hashlib.sha256(f'{self.token}:{key}'.encode()).digest()[:6],'big')
        name=a['szName']if kind=='eagle'else{'tornado':'追踪龙卷','magma':'熔岩'}[kind]
        row=dict(boss_id=1,template_id=template,name=name,level=int(a['nLevel']),max_hp=hp,skills=[],original_definition=dict(attributes=a),position=dict(x=wire[0],y=wire[1],z=wire[2],layer=wire[3]))
        return dict(actor=actor,row=row,hp=(hp,hp),dingli=(dp,dp),kind=kind,physical=physical,wire=wire,spawn_physical=physical,spawn_wire=wire,step=None,aggro=False,phase=0,next_attack=math.inf,skill_ready={},skill_index=0,last_move=0,target_is_boss=False,enemy=kind=='eagle',visible=True,service=kind!='eagle',owned_facing_radians=0.,owned_facing_verified=True,owned_facing_origin='淳于末迪地形核验')

    def _spawn(self,n):
        a=n['row']['original_definition']['attributes'];w=n['wire']
        return build_npc_spawn(NpcSpawn(n['actor'],n['row']['template_id'],*w[:3],layer=w[3],name=n['row']['name'],level=n['row']['level'],hp=n['hp'],camp=int(a['dwGang']),nature=int(a['dwAttitude'])))

    def _request(self,kind):
        r=self.r
        if self.pending is not None or r.clock()<self.retry:return
        origins={};layout=[]
        if kind=='return':
            a=self.boss['physical'];p=self.spec['center_point'];origins['boss']=a
            layout=[dict(x=round(a[0]+(p['x']-a[0])*i/4),y=round(a[1]+(p['y']-a[1])*i/4),layer=a[3],owner='boss')for i in range(1,5)]+[dict(self.spec['eagle_spawn_point'],owner='eagle')]
        elif kind=='lava':layout=[dict(self.spec['center_point'],owner='center')]+[dict(p,owner='magma')for p in self.spec['magma_points']]
        elif kind=='dive':
            a=self.eagle['physical'];sample=r._sample()
            if sample is None or sample[0][3]!=a[3]:return
            p=sample[0];origins['eagle']=a
            layout=[dict(x=round(a[0]+(p[0]-a[0])*i/4),y=round(a[1]+(p[1]-a[1])*i/4),layer=a[3],owner='eagle')for i in range(1,5)]
        elif kind=='wind':layout=[dict(p,owner='wind')for p in self.spec['tornado_spawn_points']]
        else:
            sample=r._sample()
            if sample is None:return
            p=sample[0]
            for actor,n in self.tornadoes.items():
                a=n['physical'];distance=math.hypot(p[0]-a[0],p[1]-a[1])
                if n['step']is not None or p[3]!=a[3]or distance<1:continue
                origins[actor]=a;length=min(600,distance)
                layout.extend(dict(x=round(a[0]+(p[0]-a[0])/distance*length*i/4),y=round(a[1]+(p[1]-a[1])/distance*length*i/4),layer=a[3],owner=actor)for i in range(1,5))
        if not layout:return
        points=[dict(key=f'chunyumodi:{self.token}:{self.query_serial}:{i}',x=p['x'],y=p['y'],layer=p['layer'])for i,p in enumerate(layout)]
        ticket=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],points,self.boss['wire'][2])
        if ticket:self.pending=dict(kind=kind,layout=layout,points=points,ticket=ticket,answer=None,deadline=r.clock()+2,origins=origins);self.query_serial+=1
        else:self.retry=r.clock()+1

    def _path(self,origin,wire,points,wires,speed,now):
        path=[origin,*points];lengths=[math.dist(a[:3],b[:3])for a,b in zip(path,path[1:])]
        return dict(begin=now,end_at=now+sum(lengths)/speed,start=origin,end=points[-1],wire_end=wires[-1],path=path,wires=[wire,*wires],lengths=lengths,speed=speed)

    def _position(self,n,when):
        s=n['step']
        if s is None:return n['physical'],n['wire']
        left=max(0,(when-s['begin'])*s['speed'])
        for i,length in enumerate(s['lengths']):
            if left<=length and length:
                f=left/length;a=s['path'][i];b=s['path'][i+1];u=s['wires'][i];v=s['wires'][i+1]
                return tuple(a[j]+f*(b[j]-a[j])for j in range(3))+(a[3],),tuple(round(u[j]+f*(v[j]-u[j]))for j in range(3))+(u[3],)
            left-=length
        return s['end'],s['wire_end']

    def _cancel_pending(self):
        if self.pending and self.pending['answer']is None:self.r.terrain.cancel_height(self.pending['ticket'])
        self.pending=None

    def _ground_poll(self,player=None):
        r=self.r;q=self.pending;now=r.clock()
        if q['answer']is None:q['answer']=r.terrain.take(q['ticket'])
        answer=q['answer']
        if answer is None and now<q['deadline']:return []
        rows={v['key']:v for v in(answer or{}).get('points',())if v.get('ok')};valid=answer is not None and now<=q['deadline']and answer.get('scene')==r.scene;heights={k:p[2]for k,p in q['origins'].items()}
        for p,layout in zip(q['points'],q['layout']):
            v=rows.get(p['key']);owner=layout['owner']
            if v is None or(v['x'],v['y'],v.get('layer',p['layer']))!=(p['x'],p['y'],p['layer'])or not all(type(v.get(k))in(int,float)and math.isfinite(v[k])for k in('physical_z','wire_z')):valid=False;break
            if owner in heights:
                if abs(v['physical_z']-heights[owner])>80:valid=False;break
                heights[owner]=v['physical_z']
        if q['kind']=='move':valid=valid and all(a in self.tornadoes and self.tornadoes[a]['step']is None and self.tornadoes[a]['physical']==p for a,p in q['origins'].items())
        if q['kind']=='return':valid=valid and self.mode=='return'and self.boss['physical']==q['origins']['boss']
        if q['kind']in('wind','dive'):
            valid=valid and self.phase==1 and self.eagle['hp'][0]>0 and not self._controlled(self.eagle['actor'])
        if q['kind']=='dive':valid=valid and self.eagle['step']is None and self.eagle['physical']==q['origins']['eagle']
        if not valid:self._cancel_pending();self.retry=now+1;return []
        physical=[(p['x'],p['y'],rows[p['key']]['physical_z'],p['layer'])for p in q['points']];wires=[(p['x'],p['y'],round(rows[p['key']]['wire_z']),p['layer'])for p in q['points']];kind=q['kind']
        if kind=='return':
            rules=resources()['runtime_rules'];phase=rules['phases'];speed=phase['return_center_speed_cm_per_second']
            a=self.boss['physical'];d=math.atan2(physical[3][1]-a[1],physical[3][0]-a[0])
            delay=0
            if 'chunyumodi'not in r.context:
                delay=rules['eagle']['original_summon_delay_seconds']
                for i in range(3):
                    f=(i+1)/4;lift=round(4*f*(1-f)*phase['return_center_jump_height_cm'])
                    x,y,z,layer=physical[i];factor=rows[q['points'][i]['key']]['z_factor']
                    physical[i]=(x,y,z+lift,layer)
                    wires[i]=(x,y,wires[i][2]+round(lift/factor),layer)
            packet=_npc_ground_path(self.boss['actor'],[self.boss['wire'],*wires[:4]],d,speed=speed)
            eagle=self._node('eagle','eagle',physical[-1],wires[-1])
            self._event('return-path')
            step=self._path(a,self.boss['wire'],physical[:4],wires[:4],speed,r.clock())
            step['summon_at']=max(step['end_at'],step['begin']+delay)
            self.return_step=step;self.return_eagle=eagle;packets=[packet]
        elif kind=='dive':
            packets=r._notice('鹰王锁定脚下，1.5秒后俯冲，离开落点3米！')
            self._event('dive-warning')
            self.dive=dict(stage='warning',target=physical[-1],step=None,due=r.clock()+self.dive_rule['warning_seconds'],
                           path=[self.eagle['physical'],*physical],wires=[self.eagle['wire'],*wires])
            self.next_dive=r.clock()+self.dive_rule['interval_seconds']
        elif kind=='wind':
            nodes=[self._node('tornado',f'wind:{self.wind_wave}:{i}',p,w)for i,(p,w)in enumerate(zip(physical,wires))];packets=[]
            for n in nodes:packets.extend((self._spawn(n),build_npc_walk_speed(n['actor'],300)))
            self._event('wind-spawn');self.tornadoes.update({n['actor']:n for n in nodes});self.wind_wave+=1;self.next_wind=r.clock()+18;self.wind_at=r.clock();self.wind_player=tuple(player)if player else None
        elif kind=='lava':
            nodes=[self._node('magma',f'lava:{i}',p,w,template=20184111 if i==0 else q['layout'][i]['npc_id'])for i,(p,w)in enumerate(zip(physical,wires))]
            for n in nodes:n['visible']=False
            nodes[0]['visible']=True;packets=[self._spawn(nodes[0]),*(build_npc_leave(a)for a in self.tornadoes)]
            draft=copy.deepcopy(r.store.state);saved=draft.travel['instance']['chunyumodi']
            started=saved['lava_ms']
            if started is None:saved['lava_ms']=round(r.store.wall_clock()*1000)
            self._event('lava-stage',draft)
            elapsed=0 if started is None else max(0,r.store.wall_clock()-started/1000)
            self.phase=2;self.lava_at=r.clock()-elapsed;self.lava_nodes=nodes;self.tornadoes={};self.next_wind=math.inf
            self.mode='idle';self.squat_due=self.lava_at+45*(self.squat_index+1);self.next_pull=math.inf
            packets.extend(r._notice('60%熔岩出现，留在30米场边以内，45秒后首次下蹲。'if started is None else
                                     f'本场熔岩继续扩散，距铺满 {max(0,130-elapsed):.1f} 秒，灰层 {self.gray}。'))
        else:
            moves=[];packets=[]
            for actor,a in q['origins'].items():
                indexes=[i for i,p in enumerate(q['layout'])if p['owner']==actor];ps=[physical[i]for i in indexes];ws=[wires[i]for i in indexes];n=self.tornadoes[actor];d=math.atan2(ps[-1][1]-a[1],ps[-1][0]-a[0]);packets.append(_npc_ground_path(actor,[n['wire'],*ws],d,speed=300));moves.append((n,ps,ws))
            self._event('wind-move')
            for n,ps,ws in moves:n['step']=self._path(n['physical'],n['wire'],ps,ws,300,r.clock())
            self.next_move=r.clock()+.2
        self.pending=None;return packets

    def _stop_dive(self):
        d=self.dive;self.dive=None
        if not d or d['stage']=='warning'or self.eagle['step']is not d['step']:return []
        n=self.eagle;n['physical'],n['wire']=self._position(n,self.r.clock());n['step']=None
        if not n['hp'][0]:return []
        speed=int(self.spec['eagle']['attributes']['nBattleSpeed'])
        return [build_npc_stop(n['actor'],n['wire'],0.),build_npc_walk_speed(n['actor'],speed)]

    def _dive_poll(self,p):
        r=self.r;now=r.clock();d=self.dive;n=self.eagle
        if not n['hp'][0]or self._controlled(n['actor'])or n['step']is not d['step']:
            return self._stop_dive()
        if d['stage']=='warning':
            if now<d['due']:return []
            speed=self.dive_rule['speed_cm_per_second']
            path=d['path'];wires=d['wires']
            angle=math.atan2(path[-1][1]-path[0][1],path[-1][0]-path[0][0])
            route=path[1:]+path[-2::-1];wire_route=wires[1:]+wires[-2::-1]
            packets=[build_npc_walk_speed(n['actor'],speed),_npc_ground_path(n['actor'],[wires[0],*wire_route],angle,speed=speed)]
            self._event('dive-launch')
            s=self._path(path[0],wires[0],route,wire_route,speed,r.clock())
            n['step']=s;d.update(stage='out',step=s,due=s['begin']+sum(s['lengths'][:4])/speed)
            return packets
        if d['stage']=='out'and now>=d['due']:
            if self.contacts('dive',p):return self._hit('dive',p)
            self._event('dive-avoided');self._resolved('dive')
            return r._notice('已离开鹰王俯冲落点。')
        if now>=d['step']['end_at']:return self._stop_dive()
        n['physical'],n['wire']=self._position(n,now)
        return []

    @staticmethod
    def _contact_fraction(p,q,u,v,radius):
        if p[3]!=u[3]:return None
        x,y,z=(p[i]-u[i] for i in range(3))
        dx,dy,dz=(q[i]-v[i]-offset for i,offset in enumerate((x,y,z)))
        square=dx*dx+dy*dy;offset=x*x+y*y-radius**2
        low,high=0.,1.
        if square:
            dot=x*dx+y*dy;disc=dot*dot-square*offset
            if disc<0:return None
            low=max(low,(-dot-math.sqrt(disc))/square)
            high=min(high,(-dot+math.sqrt(disc))/square)
        elif offset>0:return None
        if dz:
            lo,hi=sorted(((-300-z)/dz,(300-z)/dz))
            low=max(low,lo);high=min(high,hi)
        elif abs(z)>300:return None
        return low if low<=high else None

    def _wind_events(self,now,player):
        times={self.wind_at,now}
        if self.wind_at<self.wind_damage<now:times.add(self.wind_damage)
        for n in self.tornadoes.values():
            s=n['step']
            if s:
                t=s['begin']
                if self.wind_at<t<now:times.add(t)
                for length in s['lengths']:
                    t+=length/s['speed']
                    if self.wind_at<t<now:times.add(t)
        times=sorted(times);gone=set();hits=set()
        previous=self.wind_player
        tracked=player is not None and previous is not None and previous[3]==player[3]and now>self.wind_at
        def player_at(t):
            f=(t-self.wind_at)/(now-self.wind_at)
            return tuple(previous[i]+f*(player[i]-previous[i])for i in range(3))+(player[3],)
        # 分段按首次接触时刻配对，同一时刻两股风先抵消。
        for left,right in zip(times,times[1:]):
            paths={a:(self._position(n,left)[0],self._position(n,right)[0])for a,n in self.tornadoes.items()if a not in gone}
            actors=list(paths);events=[]
            for i,a in enumerate(actors):
                for b in actors[i+1:]:
                    at=self._contact_fraction(*paths[a],*paths[b],250)
                    if at is not None:events.append((at,a,b))
            removed={}
            for at,a,b in sorted(events):
                if a not in removed and b not in removed:removed[a]=removed[b]=at
            if tracked and left>=self.wind_damage:
                u,v=player_at(left),player_at(right)
                for a,path in paths.items():
                    at=self._contact_fraction(*path,u,v,220)
                    if at is not None and at<removed.get(a,math.inf):hits.add(a)
            gone.update(removed)
        if player is not None and now>=self.wind_damage:
            for a,n in self.tornadoes.items():
                if a in gone:continue
                p=self._position(n,now)[0]
                if p[3]==player[3]and abs(p[2]-player[2])<=300 and math.dist(p[:2],player[:2])<=220:hits.add(a)
        return gone,tuple(sorted(hits))

    def _advance_winds(self,player=None):
        now=self.r.clock()
        gone,hits=self._wind_events(now,player)
        leaves=[build_npc_leave(a)for a in sorted(gone)]
        packets=[]
        if hits:
            serial=self.serial
            packets=self._hit('wind',player,sampled_at=now)
            if self.serial==serial or not self.tornadoes:return packets
        elif gone:self._event('wind-collision')
        packets.extend(leaves)
        for a,n in list(self.tornadoes.items()):
            if a in gone:del self.tornadoes[a];continue
            n['physical'],n['wire']=self._position(n,now)
            if n['step']is not None and now>=n['step']['end_at']:n['step']=None
        self.wind_at=now;self.wind_player=tuple(player)if player is not None else None
        return packets

    def lava_radius(self):return min(3000,400+max(0,self.r.clock()-self.lava_at)*20)if self.lava_at is not None else 0

    def contacts(self,kind,p,sampled_at=None):
        now=self.r.clock()if sampled_at is None else sampled_at
        b=self.boss;a=self.origin
        if kind=='wind':return self._wind_events(now,p)[1]
        if kind=='dive':
            d=self.dive;n=self.eagle
            if not d or d['stage']!='out'or now<d['due']or n['step']is not d['step']or not n['hp'][0]or self._controlled(n['actor']):return ()
            t=d['target']
            inside=p[3]==t[3]and abs(p[2]-t[2])<=self.dive_rule['height_cm']and math.dist(p[:2],t[:2])<=self.dive_rule['radius_cm']
            return (n['actor'],)if inside else()
        if kind=='lava':
            if self.lava_at is None or now<self.lava_damage:return ()
            radius=self.lava_radius();a=self.lava_nodes[0]['physical'];distance=math.dist(p[:2],a[:2])
            return (b['actor'],)if p[3]==a[3]and(radius>=3000 or abs(p[2]-a[2])<=300 and(distance<=radius or distance>3000))else()
        if self.mode!=kind or now<self.due or self._cast_locked():return ()
        if p[3]!=a[3]:return ()
        distance=math.dist(p[:2],a[:2]);height=abs(p[2]-a[2])
        if kind=='pull':inside=distance<=5000 and height<=300
        elif kind=='burst':inside=distance<=700 and height<=300
        else:inside=distance<=10000 and height<=500 and not self._rush_air(p)
        return (b['actor'],)if inside else()

    def _cancel_warning(self):
        warning=self.warning
        if warning is None:return []
        self.warning=None
        return [build_cast_visual_probe(*warning,routine=0x200)]

    def _resolved(self,kind):
        now=self.r.clock()
        if kind in('pull','burst','squat'):self.warning=None
        if kind=='dive':self.dive['stage']='back'
        elif kind=='wind':self.wind_damage=now+1
        elif kind=='lava':self.lava_damage=now+1
        elif kind=='pull':self.mode='burst';self.due=now+2
        else:
            self.mode='idle';self.due=math.inf
            if kind=='squat'and 'chunyumodi'in self.r.context:
                saved=self.r.context['chunyumodi'];self.gray=saved['gray'];self.squat_index=saved['squats']
                self.squat_due=self.lava_at+45*(self.squat_index+1)

    def _hit(self,kind,p,*,sampled_at=None):
        r=self.r;actors=self.contacts(kind,p,sampled_at);percent={'dive':self.dive_rule['damage_percent'],'pull':0,'burst':80,'wind':10*len(actors),'lava':120 if self.lava_radius()>=3000 else 30,'squat':0}[kind]
        sid={'dive':self.dive_rule['feedback_skill'],'pull':74019,'burst':74020,'wind':66613,'lava':74182,'squat':74034}[kind]
        return r._attack(p,environment=ChunyumodiHit(self,self.serial,actors,tuple(p),min(2**31-1,r.store.state.powers[0][1]*percent//100),skill_id=sid,source_actor=self.eagle['actor']if kind=='dive'else 0,kind=kind,sampled_at=sampled_at))

    def _lava_poll(self,p=None):
        r=self.r;now=r.clock()
        touching=p is not None and self.contacts('lava',p)
        if touching and self.lava_radius()>=3000:return self._hit('lava',p)
        if self.mode=='idle'and now>=self.squat_due-3.5 and not self._cast_locked():
            flow=(r.flow+1)&65535;packets=[build_cast_visual_probe(74034,self.boss['actor'],flow,routine=0x21),*r._notice('3.5秒后下蹲AOE：第三跳接穿云，保持腾空并实际前移4米；命中增加灰层。')]
            self._event('squat-open');r.flow=flow;self.warning=(74034,self.boss['actor'],flow);self.mode='squat';self.due=r.clock()+3.5;stop=self._stop();self.origin=self.boss['physical'];return [*stop,*packets]
        if touching:return self._hit('lava',p)
        fresh=[n for n in self.lava_nodes if not n['visible']and math.dist(n['physical'][:2],self.lava_nodes[0]['physical'][:2])<=self.lava_radius()]
        if fresh:
            packets=[self._spawn(n)for n in fresh];self._event('lava-expand')
            for n in fresh:n['visible']=True
            return packets
        return []

    def poll(self,*,position_ready=True):
        if not self.active():return []
        r=self.r;now=r.clock();sample=r._sample()if position_ready else None
        if sample is None:
            self.wind_player=None
            if self.pending and now>self.pending['deadline']:self._cancel_pending();self.retry=now+1
            if self.phase==2:return self._lava_poll()
            if self.tornadoes:return self._advance_winds()
            return []
        p=sample[0]
        if self._air()is False:self.third_at=-math.inf;self.rush=None
        if self.started is None:
            if not self.boss['aggro']:return []
            self.started=now
        if self.mode=='return'and self.return_step is not None:
            s=self.return_step;n=dict(step=s,physical=self.boss['physical'],wire=self.boss['wire']);physical,wire=self._position(n,now)
            if now<s['summon_at']:self.boss['physical']=physical;self.boss['wire']=wire;return []
            eagle=self.return_eagle;draft=copy.deepcopy(r.store.state);ctx=draft.travel['instance']
            if 'chunyumodi'in ctx:
                actor=ctx['chunyumodi']['eagle'];hp=tuple(ctx['hp'][str(actor)])
                eagle=dict(eagle,actor=actor,hp=hp,visible=hp[0]>0)
            else:
                ctx['hp'][str(eagle['actor'])]=list(eagle['hp'])
                ctx['chunyumodi']=dict(eagle=eagle['actor'],gray=0,lava_ms=None,squats=0)
            packets=[build_npc_stop(self.boss['actor'],wire,0.)]
            if eagle['visible']:
                packets.append(self._spawn(eagle))
                if ctx['chunyumodi']['lava_ms']is None:packets.extend(r._notice('鹰王在场，会锁定脚下俯冲并召风，可先攻击鹰王。'))
            else:packets.extend(r._notice('本场鹰王已击败。'))
            self._event('eagle-arrived',draft)
            self.boss['physical']=physical;self.boss['wire']=wire;self.eagle=eagle;r.dungeon_units[eagle['actor']]=eagle
            self.phase=1;self.mode='idle';self.return_step=None;self.next_pull=r.clock()+8
            if eagle['visible']:self.next_dive=r.clock()+self.dive_rule['first_seconds'];self.next_wind=r.clock()+18
            return packets
        if self.phase==0 and self.mode=='idle'and self.boss['hp'][0]<=self.boss['hp'][1]*90//100:
            packets=r._notice('淳于末迪气血降至90%，跳回中场召唤鹰王。');self._event('return-start');self.mode='return';return [*self._stop(),*packets]
        if self.phase==1 and self.boss['hp'][0]<=self.boss['hp'][1]*60//100:
            if self.mode!='lava':
                packets=r._notice('60%：熔岩阶段开始。');self._event('lava-start');self.mode='lava';self.next_dive=math.inf;self._cancel_pending();r.document_control.cancel_ground();return [*self._stop_dive(),*self._cancel_warning(),*self._stop(),*packets]
        if self.mode in('pull','burst','squat')and self._cast_locked():
            kind=self.mode;packets=r._notice('首领受控，本次'+('下蹲'if kind=='squat'else'吸附连招')+'取消。');self._event('cancel:'+kind);r.document_control.cancel_ground()
            packets=[*self._cancel_warning(),*packets]
            self._resolved('burst'if kind=='pull'else kind)
            return packets
        if self.mode in('pull','burst','squat')and now>=self.due:
            kind=self.mode
            if self.contacts(kind,p):return self._hit(kind,p)
            packets=r._notice('已避开本次'+dict(pull='吸附',burst='红圈爆发',squat='下蹲AOE') [kind]+'。');self._event('avoid:'+kind)
            if kind=='pull':r.document_control.cancel_ground()
            self.serial+=1;self._resolved(kind);return packets
        if self.dive:
            packets=self._dive_poll(p)
            if packets:return packets
        if self.tornadoes:
            packets=self._advance_winds(p)
            if packets:return packets
        if self.pending is not None:
            packets=self._ground_poll(p)
            if packets:return packets
        if self.mode=='return'and self.return_step is None:self._request('return')
        elif self.mode=='lava':self._request('lava')
        if self.phase==2:return self._lava_poll(p)
        if self.phase==1:
            if self.mode=='idle'and now>=self.next_pull and not self._cast_locked():
                flow=(r.flow+1)&65535;packets=[build_cast_visual_probe(74019,self.boss['actor'],flow,routine=0x21),*r._notice('1秒后吸入红圈，随后2秒爆发；走位、翻滚或原职业解控脱离。')]
                self._event('pull-open');r.flow=flow;self.warning=(74019,self.boss['actor'],flow);self.mode='pull';self.due=r.clock()+1;self.next_pull=r.clock()+25;stop=self._stop();self.origin=self.boss['physical'];return [*stop,*packets]
            if self.eagle['hp'][0]>0 and not self._controlled(self.eagle['actor'])and now>=self.next_wind and len(self.tornadoes)<=10:self._request('wind')
            if now>=self.next_move:self._request('move')
            if (self.mode=='idle'and self.dive is None and now>=self.next_dive and self.eagle['hp'][0]>0
                    and self.eagle['step']is None and not self._controlled(self.eagle['actor'])):self._request('dive')
        return []

    def cleanup(self):
        packets=[*self._cancel_warning(),*(build_npc_leave(n['actor'])for n in[*self.tornadoes.values(),*self.lava_nodes]if n['visible'])]
        self._cancel_pending();self.r.document_control.cancel_ground();self.dive=None;self.return_step=None;self.tornadoes={};self.lava_nodes=[];self.rush=None;return packets


def attack_options(mid,bid,options):
    if mid not in(11600,11601)or bid!=1:return options
    from native_all_dungeon_attacks import _sequences
    basic=next(o for o in options if o['skill_id']==74001);blade=_sequences()[74012]
    return [dict(basic,stages=(dict(skill_id=74001,cast_ms=1000,damaging=True),)),dict(blade,maximum_range=900,stages=tuple(dict(s,cast_ms=1000 if i==0 else 0)for i,s in enumerate(blade['stages'])))]
