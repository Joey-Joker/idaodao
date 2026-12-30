"""贺楼明月离线控制器：原来袭、真实地面与同Store机关状态。"""
from dataclasses import dataclass,field,replace
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math,uuid

from native_dungeon_hazard import HazardHit
from native_dungeon_packets import build_unit_powers
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from skill_protocol import build_cast_visual_probe
from native_dungeon_cast_visuals import CastVisuals


@lru_cache(maxsize=1)
def resources():
    data=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/heloumingyue.json').read_bytes())
    if data['schema']!='offline-document-heloumingyue-v1':raise ValueError('贺楼机制数据版本不符')
    return data


@dataclass(frozen=True)
class HeloumingyueHit(HazardHit):
    job_id:str=''
    source_epoch:int=field(init=False)

    def __post_init__(self):object.__setattr__(self,'source_epoch',self.controller.epoch)
    def __deepcopy__(self,memo):return self
    @property
    def receipt(self):return f'heloumingyue:{self.controller.token}:{self.source_epoch}:hit:{self.job_id}'

    def validate(self):
        m=self.controller;job=m.state['job']
        if not m.active()or self.serial!=m.hazard_serial or self.source_epoch!=m.epoch or job is None or job['id']!=self.job_id:
            raise ValueError('贺楼来袭代际已变化')
        if(self.source_actor,self.skill_id,self.ordinary_skill)!=(m.boss['actor'],job['skill'],job['skill']):raise ValueError('贺楼原来袭来源不符')
        if m.position()!=tuple(self.position)or not self.actors or self.actors!=m.contacts(self.job_id,self.position):raise ValueError('贺楼来袭实际接触已变化')
        m.check_deadline(incoming=True)

    def quote(self,defender,*,incoming,incoming_modifiers=None):
        self.validate();m=self.controller;job=m.state['job']
        from native_dungeon_damage import quote_npc_attack,POLICY
        data=m.r._npc_data();node=copy.deepcopy(data['nodes'][str(self.skill_id)])
        node['selection'].update(distanceMin=0,distanceMax=job['radius'],range=job['radius'])
        source=replace(m.r._npc(m.boss),position=job['center'],visible=True,enemy=True)
        plan=quote_npc_attack(self.skill_id,source,defender,policy=POLICY,rng=m.r.rng,
            catalog_data=dict(data,nodes={**data['nodes'],str(self.skill_id):node}),aggregate_combo=False,
            incoming=incoming,incoming_modifiers=incoming_modifiers)
        plan=copy.deepcopy(plan);factor=m.state['multiplier'];f=m.f_success(job);hp=plan['expected_hp'][0]
        for hit in plan['hits']:
            base=hit.get('incoming_damage',hit['damage']);damage=0 if f else math.ceil(base*factor)
            hit['incoming_damage']=damage;hit['damage']=min(hp,damage);hp-=hit['damage'];hit['new_hp']=hp
            if f:hit.update(dingli_damage=0,new_dingli=plan['expected_dingli'][0])
        plan.update(environmental=False,document_receipt=self.receipt,hazard_actors=self.actors,
            incoming_damage=sum(h['incoming_damage']for h in plan['hits']),damage=plan['expected_hp'][0]-hp,
            new_hp=(hp,plan['expected_hp'][1]),killed=hp==0,heloumingyue_f=f,heloumingyue_multiplier=factor,
            notes=['贺楼本图原NPC属性及116201/116246-249/116294数值；机制关联、节奏和范围为LOCAL。'])
        if f:plan.update(new_dingli=plan['expected_dingli'],dingli_damage=0)
        return plan

    def prepare_shared(self,draft):return []

    def committed(self,plan):
        m=self.controller
        if self.receipt not in m.r.context['casts']or self.job_id not in m.state['resolved']:raise ValueError('贺楼来袭缺少同Store机制结算')
        m.history.append(dict(kind='incoming',at=m.r.clock(),attack_id=self.job_id,skill=self.skill_id,damage=plan['damage']))


class Heloumingyue:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.mid=str(runtime.context['map_id']);self.source=resources()
        self.proposal=self.source['proposal'];self.spec=self.source['encounters'][self.mid]
        if(self.boss['row']['boss_id'],self.boss['row']['template_id'])!=(2,self.spec['template_id']):raise ValueError('贺楼必须绑定本图第二首领原NPC')
        self.token=uuid.uuid4().hex;self.bound_scope=self.scope();self.serial=0;self.finished_serial=-1
        self.state=self.initial(0);self.ground={};self.nodes={};self.terminal_retired={};self.target_transition=None
        self.pending=None;self.query_serial=0;self.retry_at=0.;self.history=[];self.cast_visuals=CastVisuals()

    def initial(self,epoch):
        return dict(epoch=epoch,ready=False,phase=1,mode='normal',closed=False,reason=None,job=None,attack_seq=0,
            p2_zangjian=False,p2_circles=0,p2_next='zangjian',p2_cycle_until=0.,next_at=0.,injuries=0,
            counters=[],resolved=[],weak_until=None,execute_until=None,execute_profile=None,duel_done=False,
            multiplier=1.,guard=None,f_attempt=None)

    @property
    def epoch(self):return self.state['epoch']
    @property
    def round(self):return self.state['attack_seq']
    @property
    def closed(self):return self.state['closed']
    @property
    def phase(self):return self.state['phase']
    @property
    def hazard_serial(self):return self.serial

    def scope(self):return self.r.mall.actor,self.r.context['map_id'],self.r.scene,self.r.c.npcs.scene,self.r.instance
    def position(self):
        sample=self.r._sample()
        if sample is None:raise ValueError('贺楼需要当前实际角色位置')
        return tuple(sample[0])
    def _bound(self):
        if self.scope()!=self.bound_scope or self.r.boss is not self.boss or self.r.document_mechanics is not self:raise ValueError('贺楼场景或首领代际已变化')
    def active(self):
        return(not self.closed and self.r.document_mechanics is self and self.r.boss is self.boss and self.scope()==self.bound_scope
            and self.r.active()and self.r.store.state.powers[0][0]>0 and self.r.context['hp'][str(self.boss['actor'])][0]>0)
    def _active(self):
        self._bound()
        if not self.active():raise ValueError('贺楼战斗已结束')

    def check_deadline(self,state=None,*,incoming=False):
        state=self.state if state is None else state;values=[]
        if state['job']and not incoming:values.append(state['job']['due'])
        for key in('weak_until','execute_until'):
            if state[key]is not None:values.append(state[key])
        if values and self.r.clock()>=min(values):raise ValueError('贺楼最早来袭或失效必须先结算')
        return min(values)if values else None

    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):return None
    def block(self,job,position,plan):return None
    def accepted(self,key,cast):return []
    def action_committed(self):return []

    def project(self,npc,*,combat=None):
        if npc.kind!='npc'or npc.actor_id!=self.boss['actor']:return npc
        state=self.state if combat is None else combat.gate_state;hp=npc.hp;phase=state['phase']
        if not state['ready']or state['closed']:floor=hp
        elif phase==1:floor=math.ceil(npc.max_hp*.89)
        elif phase==2:floor=math.ceil(npc.max_hp*.59)
        elif phase==3:floor=math.ceil(npc.max_hp*.19)if state['mode']=='weak'else hp
        else:floor=0 if state['mode']=='finish'or combat is not None and combat.execution is not None and not combat.execution_used else hp
        weak=state['mode']=='weak'
        stats=replace(npc.stats,external_defense=0.,internal_defense=0.)if weak else npc.stats
        return replace(npc,visible=True,enemy=not state['closed'],hp_floor=min(hp,floor),dingli_locked=floor>=hp,stats=stats,dingli=0 if weak else npc.dingli,
            adapter_notes=(*tuple(n for n in npc.adapter_notes if n!='heloumingyue-mechanic-protected'),'heloumingyue-mechanic-protected'))

    def f_success(self,job,*,state=None):
        state=self.state if state is None else state;attempt=state['f_attempt']
        return bool(job['kind']in('zangjian','circle')and attempt and job['due']-.3<=attempt['at']<job['due'])

    def contacts(self,job_id,point):
        job=self.state['job']
        if job is None or job['id']!=job_id or job['epoch']!=self.epoch or self.r.clock()<job['due']:return ()
        center=job['center']
        if point[3]!=center[3]or abs(point[2]-center[2])>180 or math.dist(point[:2],center[:2])>job['radius']:return ()
        return(self.boss['actor'],)

    def _layout(self):
        geometry=self.proposal['geometry'][self.mid];pos=geometry['center'];duel=geometry['duel_point']
        points=[dict(name='body',x=pos['x'],y=pos['y'],layer=self.spec['position']['layer']),dict(name='duel',x=duel['x'],y=duel['y'],layer=0)]
        ready=self._ground(points,'layout')
        return []if ready is None else self._control('layout',ground=ready)

    def _ground(self,points,purpose):
        self._active();now=self.r.clock()
        if self.pending is None:
            if now<self.retry_at:return None
            self.query_serial+=1
            points=[dict(p,key=f'{self.token}:{self.epoch}:{self.query_serial}:{p["name"]}')for p in points]
            ticket=self.r.terrain.request(self.r.scene,self.r.mall.actor,int(self.mid),[{k:p[k]for k in('key','x','y','layer')}for p in points],self.boss['wire'][2])
            if ticket:self.pending=dict(ticket=ticket,points=points,purpose=purpose,scope=self.scope(),deadline=now+2,answer=None,ready=None)
            else:self.retry_at=now+1
            return None
        q=self.pending
        if q['purpose']!=purpose:raise ValueError('贺楼地面请求目标变化')
        if q['ready']is not None:return q['ready']
        if q['answer']is None:q['answer']=self.r.terrain.take(q['ticket'])
        answer=q['answer']
        if answer is None and now<q['deadline']:return None
        rows=[]if answer is None else answer.get('points',[]);keyed={row['key']:row for row in rows}
        valid=answer is not None and answer.get('scene')==self.r.scene and q['scope']==self.scope()and now<=q['deadline']and len(rows)==len(keyed)==len(q['points'])
        ready={}
        for point in q['points']:
            row=keyed.get(point['key'])
            if(row is None or not row.get('ok')or any(row.get(k)!=point[k]for k in('x','y','layer'))
                or not all(type(row.get(k))in(int,float)and math.isfinite(row[k])for k in('wire_z','physical_z'))):valid=False;break
            ready[point['name']]=((point['x'],point['y'],row['physical_z'],point['layer']),
                (point['x'],point['y'],round(row['wire_z']),point['layer']))
        if not valid:self.pending=None;self.retry_at=now+1;return None
        q['ready']=ready;return ready

    def _start(self,point):
        state=self.state
        if state['mode']in('normal','weak','finish'):
            from native_zhenwu_visual_resources import npc_shangshan_cast_until
            if self.r.clock()<npc_shangshan_cast_until(self.boss):return []
            kind='basic';center=self.boss['physical'];wire=self.boss['wire'];number=0;seconds=.5;skill=116201;radius=700
        elif state['phase']==2:
            kind=state['p2_next'];number=state['p2_circles']+1 if kind=='huifeng'else 0
            points=[dict(name='strike',x=point[0],y=point[1],layer=point[3])]
            if self.pending and self.pending['purpose']=='strike':
                p=self.pending['points'][0]
                if(p['x'],p['y'],p['layer'])!=(point[0],point[1],point[3]):self.pending=None
            ground=self._ground(points,'strike')
            if ground is None:return []
            center,wire=ground['strike'];seconds=2 if kind=='zangjian'or number==1 else 1
            skill=116201 if kind=='zangjian'else(116246,116247,116248,116249)[number-1];radius=400
        elif state['phase']==3:kind='circle';center,wire=self.ground['body'];number=0;seconds=2;skill=116201;radius=3500
        else:kind='duel';center,wire=self.ground['duel'];number=0;seconds=4;skill=116294;radius=700
        command=dict(kind=kind,number=number,center=tuple(center),wire=tuple(wire),seconds=seconds,skill=skill,radius=radius,position=tuple(point))
        return self._control('start',command=command)

    def _control(self,kind,*,ground=None,command=None):
        from native_dungeon_heloumingyue_combat import Combat,validate,installed,finish_targets
        draft=copy.deepcopy(self.r.store.state);rng=copy.deepcopy(self.r.rng);combat=Combat(self,draft)
        if not combat.control(draft,kind,rng,ground=ground,command=command):return []
        transition=combat.seal(draft);validate(transition,draft);packets=[]
        def after_store():
            self.r._heloumingyue_committed_store=(self.r.store.state,self.r.clock());self.r.rng.setstate(rng.getstate())
            packets.extend(installed(transition));packets.extend(finish_targets(transition))
        self.validate_store(draft);self.r._commit(draft,after_store=after_store);return packets

    def validate_store(self,draft):
        if self.closed:return
        self._bound();context=draft.travel['instance'];actor=str(self.boss['actor']);marker=f'heloumingyue:{self.token}:{self.epoch}:store:{self.serial}'
        changed=context['hp'][actor]!=self.r.context['hp'][actor]
        if marker not in context['casts']:
            if changed:raise ValueError('贺楼HP变化缺少封存事务')
            return
        modes=[v[len(marker)+1:]for v in context['casts']if v.startswith(marker+':')]
        if len(modes)!=1 or modes[0]not in('attack','attack-noop','layout','start','f','miss','interrupt-basic','due','guard','incoming','reset','player-death','exit','revive','restart'):
            raise ValueError('贺楼Store模式不符')
        if modes[0]not in('layout','due','reset','player-death','exit','revive','restart'):
            self.check_deadline(incoming=modes[0]in('incoming','miss'))
        if modes[0]=='attack-noop'and changed:raise ValueError('贺楼无变化攻击不能写HP')

    def _spawn_packet(self):
        b=self.boss;attrs=b['row']['original_definition']['attributes'];wire=b['wire']
        return build_npc_spawn(NpcSpawn(b['actor'],b['row']['template_id'],*wire[:3],layer=wire[3],name=b['row']['name'],
            level=int(attrs['nLevel']),hp=b['hp'],camp=int(attrs['dwGang']),nature=int(attrs['dwAttitude'])))

    def after_transition(self,t,now):
        before=t.before['state'];packets=[];controls=t.payload['controls'];job=self.state['job']
        if t.payload['ground']is not None:
            self.pending=None
            if self.ground:
                old_wire=self.boss['wire']
                self.boss['physical'],self.boss['wire']=self.ground['body'];self.boss['spawn_physical'],self.boss['spawn_wire']=self.ground['body']
                if self.boss['wire']!=old_wire:
                    packets.extend((build_npc_leave(self.boss['actor']),self._spawn_packet()))
        if'start'in controls:
            self.pending=None
            if job['kind']=='duel':
                self.boss['physical'],self.boss['wire']=job['center'],job['wire'];packets.extend((build_npc_leave(self.boss['actor']),self._spawn_packet()))
            packets.append(self.cast_visuals.begin(self.r,job['id'],job['skill'],self.boss['actor'],routine=0x100))
            label={'zangjian':'葬剑：缩圈末段按F或施放有效防御','huifeng':f'回风落雁第{job["number"]}/4圈：离开落点',
                'circle':f'圆月：末段防御，当前反击{len(self.state["counters"])}/15','duel':'太白单挑：4秒后末段无痕反击'}
            if job['kind']in label:packets.extend(self.r._notice(label[job['kind']]))
        previous=before['job']
        if previous is not None and (job is None or job['id']!=previous['id']):
            routine=0x400 if 'interrupt-basic' not in controls and any(c in controls for c in ('incoming','miss')) else 0x200
            packets.extend(self.cast_visuals.end(previous['id'],routine))
        if self.state['mode']=='weak'and before['mode']!='weak':packets.extend(self.r._notice('反击累计15次：贺楼进入15秒虚弱。'))
        if self.state['mode']=='execute'and before['mode']!='execute':packets.extend(self.r._notice('太白反击成功：10秒内以风雷命中贺楼。'))
        if self.state['multiplier']==1.5 and before['multiplier']!=1.5:packets.extend(self.r._notice('贺楼后续伤害提高50%，继续击败首领。'))
        if self.state['injuries']!=before['injuries']:packets.extend(self.r._notice(f'经脉受损：{self.state["injuries"]}/3层。'))
        if self.closed or'reset'in controls:self.pending=None
        self.history.append(dict(kind='store',at=now,phase=self.phase,mode=self.state['mode'],controls=list(controls),impacts=[v['receipt']for v in t.payload['impacts']]))
        return packets

    def snapshot(self):
        state=self.state;job=state['job'];now=self.r.clock();remaining=state['weak_until']or state['execute_until']or(job['due']if job else None)
        enabled=job is not None and job['kind']in('zangjian','circle')and now<job['due']and state['f_attempt']is None
        return dict(kind='heloumingyue',token=self.token,round=self.round,generation=self.epoch,title='贺楼明月',phase=self.phase,mode=state['mode'],
            text=f'经脉受损{state["injuries"]}/3；反击{len(state["counters"])}/15。',injuries=state['injuries'],counters=len(state['counters']),
            deadline=remaining,countdown=max(0,math.ceil(remaining-now))if remaining is not None else None,
            entities=[]if job is None else[dict(actor=self.boss['actor'],kind=job['kind'],position=job['center'],radius=job['radius'],number=job['number'])],
            operations=[dict(id=f'f:{job["id"]}',label='F 精准防御',enabled=enabled)]if job and job['kind']in('zangjian','circle')else[])

    def interact(self,operation,token,round_number,command_id):
        self._active()
        if type(command_id)is not str or not 1<=len(command_id)<=160:raise ValueError('贺楼交互命令无效')
        job=self.state['job']
        if token!=self.token or type(round_number)is not int or round_number!=self.round or job is None or operation!=f'f:{job["id"]}':raise ValueError('贺楼F不属于当前来袭')
        receipt='heloumingyue:'+self.token+':f:'+hashlib.sha256(command_id.encode()).hexdigest()
        return self._control('f',command=dict(attack_id=job['id'],receipt=receipt))

    def poll(self):
        if self.closed:return []
        if not self.active():return self.cleanup()
        if not self.state['ready']:return self._layout()
        now=self.r.clock()
        if any(self.state[k]is not None and now>=self.state[k]for k in('weak_until','execute_until')):return self._control('due')
        sample=self.r._sample()
        if sample is None:return []
        point=tuple(sample[0]);job=self.state['job']
        if job:
            from native_zhenwu_visual_resources import npc_shangshan_cast_until
            if job['kind']=='basic' and now<npc_shangshan_cast_until(self.boss):
                return self._control('interrupt-basic')
            if now<job['due']:return []
            actors=self.contacts(job['id'],point)
            if not actors:return self._control('miss',command=dict(position=point))
            hit=HeloumingyueHit(self,self.hazard_serial,actors,point,0,skill_id=job['skill'],source_actor=self.boss['actor'],ordinary_skill=job['skill'],job_id=job['id'])
            return self.r._attack(point,environment=hit)
        if self.state['mode']=='execute'or now<self.state['next_at']or not self.boss['aggro']:return []
        return self._start(point)

    def reset(self,reason):
        packets=self._control('reset');packets.extend(self.r._clear_casts());packets.append(build_npc_leave(self.boss['actor']));packets.append(self._spawn_packet())
        self.history.append(dict(kind='reset',at=self.r.clock(),reason=reason));return packets
    def _reset(self,reason):return self.reset(reason)
    def cleanup(self):
        if self.closed:return []
        if self.r.context is not None and self.scope()==self.bound_scope and self.r.boss is self.boss:return self._control('player-death'if self.r.store.state.powers[0][0]<=0 else'exit')
        self.pending=None;self.state.update(epoch=self.epoch+1,closed=True,mode='closed',job=None,guard=None,f_attempt=None,weak_until=None,execute_until=None)
        return self.cast_visuals.clear()
