"""韩莹莹四批兵、变身反制、天龙和断龙枪；未明数值采用明示离线规则。"""
from dataclasses import dataclass,replace
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math,time,uuid
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from native_dungeon_packets import build_unit_powers,build_unit_dead,append_damage_feedback,_npc_ground_path,build_npc_stop
from native_dungeon_hazard import HazardHit
from native_zhenwu_visual_resources import npc_shangshan_cast_until
from npc_terrain import show_native_damage_if_missing
from skill_protocol import build_cast_visual_probe

NAMES={'shield':'盾','bow':'弓','horse':'骑','small':'小盾','dragon':'天龙','ring':'断龙枪','reinforcement':'增援弓兵'}


@lru_cache(maxsize=1)
def resources():
    d=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/hanyingying.json').read_bytes())
    if d['schema']!='offline-document-hanyingying-v1':raise ValueError('韩莹莹机制数据版本不符')
    return d


def segment_distance(p,a,b):
    dx=b[0]-a[0];dy=b[1]-a[1];square=dx*dx+dy*dy
    f=max(0,min(1,((p[0]-a[0])*dx+(p[1]-a[1])*dy)/square))if square else 0
    return math.hypot(p[0]-a[0]-f*dx,p[1]-a[1]-f*dy)


@dataclass(frozen=True)
class HanyingyingHit(HazardHit):
    kind:str='rain'
    due_reinforcements:tuple=()

    @property
    def receipt(self):return f'hanyingying:{self.controller.token}:{self.kind}:{self.serial}'

    def validate(self):
        m=self.controller
        if m.r.document_mechanics is not m or not m.active()or m.serial!=self.serial:raise ValueError('韩莹莹来袭来源已变化')
        if self.actors!=m.contacts(self.kind,self.position,self.due_reinforcements):raise ValueError('韩莹莹来袭时间、范围或实体已变化')
        if not self.actors:raise ValueError('韩莹莹来袭已避开')

    def quote(self,defender,*,incoming,incoming_modifiers=None):
        q=HazardHit.quote(self,defender,incoming=incoming,incoming_modifiers=None)
        q['notes']=['韩莹莹文档环境伤害；原技能仅候选动作，比例、空间与单人变身能力均按列明离线规则。'];return q

    def prepare_shared(self,draft,*,feedback_damage):
        if self.kind=='ring':return self.controller._ring_finish()
        if self.kind=='rain':return self.controller._rain_transition(draft,feedback_damage)
        return []

    def committed(self):
        m=self.controller
        if self.receipt not in m.r.context['casts']:raise ValueError('韩莹莹来袭尚未提交')
        m.serial+=1;m.round+=1;m._resolved(self.kind,self.due_reinforcements or self.actors)


class Hanyingying:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.spec=resources()['encounters'][str(runtime.context['map_id'])];self.challenge=runtime.context['map_id']==11562
        self.rules=resources()['offline_rules']
        x,y,_,_=self.boss['spawn_physical']
        self.carpet=(x-2500,y+2300,x+2500,y+2900) if self.challenge else None
        self.token=uuid.uuid4().hex;self.serial=1;self.round=0;self.started=None;self.phase=0
        self.units={};self.drops={};self.wave=0;self.wave_done=0;self.wave_actors=[];self.next_wave=0
        self.unlocked=set();self.form=None;self.form_until=0;self.form_ready={k:0 for k in('shield','bow','horse')};self.ability_ready=0;self.shield_until=0;self.commands=[]
        self.pending=None;self.retry=0;self.query_serial=0;self.charge=None;self.dragon=None;self.dragon_done=False
        self.ring_spawned=False;self.ring_count=0;self.ring_cast=None;self.next_ring=math.inf
        self.p2_at=None;self.aoe_index=0;self.aoe_warned=0;self.next_reinforcement=math.inf;self.reinforcement_wave=0
        self.rain=None;self.next_rain=math.inf;self.red_ready=0;self.previous_player=None
        self.rain_visual=None;self.rain_tail=None;self.rain_feedback=[]
        from native_dungeon_hanyingying_input import NativeInput
        self.native_input=NativeInput(self)
        self.third_at=-math.inf;self.third_owner=None;self.third_generation=None;self.third_phase=None;self.third_packet=None;self.rush=None;self.seen={}

    def active(self):return self.r.active()and self.r.boss is self.boss and self.boss['hp'][0]>0 and self.r.store.state.powers[0][0]>0
    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):return None
    def block(self,job,position,plan):return None
    def _distance(self,p,q):return math.dist(p[:3],q[:3])if p[3]==q[3]else math.inf

    def _controlled(self,actor):
        e=getattr(self.r.c.active[0],'entry_skills',None)
        return bool(e and e.controlled(actor))or actor==self.r.mall.actor and self.r.clock()<self.r.document_control.stagger_until

    def _cast_locked(self,node):
        return self._controlled(node['actor'])or self.r.clock()<npc_shangshan_cast_until(node)

    def _interrupted(self,node,since):
        # 已安装在NPC上的控制期限在恢复后仍能证明这次蓄力曾被打断。
        return self._cast_locked(node)or max(node.get('career_control_until',0),npc_shangshan_cast_until(node))>since

    def _event(self,tag,draft=None,*,advance=True):
        r=self.r
        if draft is None:draft=copy.deepcopy(r.store.state)
        receipt=f'hanyingying:{self.token}:event:{self.round}:{tag}'
        if receipt in r.context['casts']:raise ValueError('韩莹莹事件重复提交')
        draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:];r._commit(draft)
        if advance:self.round+=1

    def project(self,c):
        if not self.active()or'hanyingying-document'in c.adapter_notes:return c
        notes=(*c.adapter_notes,'hanyingying-document')
        if c.actor_id==self.boss['actor']:
            first=c.max_hp*(50 if self.challenge else 70)//100;dragon=4200000 if self.challenge else first;ring=2400000 if self.challenge else c.max_hp*40//100
            floor=first if self.wave_done<4 or self.phase==0 else dragon if not self.dragon_done else ring if not self.ring_spawned else 1 if any(n['kind']=='ring'and n['hp'][0]>0 for n in self.units.values())else 0
            return replace(c,hp_floor=min(c.hp,floor),adapter_notes=notes)
        n=self.units.get(c.actor_id)
        if n is None:return c
        allowed=n['kind']not in('horse','small','dragon')or n['kind']=='small'and n['shield_left']==0 or n['kind']=='dragon'and n['mode']=='window'and self.r.clock()<n['due']
        return replace(c,visible=c.visible and allowed,adapter_notes=notes)

    def _form(self,kind):return self.form==kind and self.r.clock()<self.form_until

    def geometry(self,p,now):
        sites=[];lane=[];incoming={};supports={}
        rings=self.ring_cast
        for actor,n in self.units.items():
            if n['hp'][0]<=0:continue
            kind=n['kind'];point=n['physical'];radius=85;color='blue';label=NAMES[kind]
            if kind=='dragon':
                point=self._dragon_position()[0]
                if n['mode']=='charge':
                    _,path=self._move_path(point,n['target'],self.rules['tianlong']['dash_length_cm'])
                    lane=[point[:2],*[(v['x'],v['y']) for v in path]]
                elif n['mode']=='rush' and not n['hit']:
                    lane=[point[:2],n['step']['end'][:2]]
                elif n['mode']=='window' and now<n['due']:color='green';label='可击杀'
            elif kind=='ring':
                label='枪'
                if rings and actor in rings['actors']:
                    radius=self.rules['circles']['big_radius_cm' if rings['big'] else 'small_radius_cm']
                    color='red' if rings['big'] else 'phantom'
            elif kind=='reinforcement':
                supports[point]=supports.get(point,0)+1
                if n['attack']:
                    key=(n['attack']['origin'],n['attack']['due'])
                    incoming[key]=incoming.get(key,0)+1
                continue
            elif kind=='small':
                label=f"盾{self.wave_actors.index(actor)+1} · {n['shield_left']}" if n['shield_left'] else '已破盾'
                if not n['shield_left']:color='green'
            sites.append(dict(key=f'{kind}:{actor}',position=point,kind=color,label=label,radius=radius))
        for i,(point,count) in enumerate(supports.items()):
            sites.append(dict(key=f'unit:{i}',position=point,kind='blue',label=f'援×{count}',radius=70))
        for i,((point,due),count) in enumerate(incoming.items()):
            sites.append(dict(key=f'strike:{i}',position=point,kind='burst',label=f'增援×{count} · {max(0,due-now):.1f}秒',
                              radius=self.rules['reinforcements']['attack_radius_cm']))
        loot={}
        for n in self.drops.values():
            if n['visible'] and n['kind'] not in self.unlocked:
                loot.setdefault(n['physical'],[]).append(NAMES[n['kind']])
        for i,(point,names) in enumerate(loot.items()):
            sites.append(dict(key=f'drop:{i}',position=point,kind='yellow',label='拾'+''.join(names),radius=100))
        return dict(kind='hanyingying',center=self.boss['physical'],player=p,sites=sites,radius=320,
                    guard=max(0,self.shield_until-now) if self._form('shield') else 0,ring_count=self.ring_count,
                    carpet=self.carpet,lane=lane,width=self.rules['tianlong']['dash_width_cm'],
                    rain=max(0,self.rain['due']-now) if self.rain else None,
                    aoe=max(0,self.p2_at+self.aoe_index*45-now) if self.p2_at is not None else None)

    def state(self):
        from native_dungeon_units import position
        if not self.active()or self.started is None:return None
        r=self.r;now=r.clock();sample=r._sample();p=sample[0]if sample else None;free=p is not None and not self._controlled(r.mall.actor)
        free=free and self.native_input.casting is None
        free=free and self.native_input.roll_query is None
        text=f'第{self.phase+1}阶段；四批已清{self.wave_done}/4。变身'+(NAMES[self.form]+f'余{max(0,self.form_until-now):.1f}秒。'if self.form and now<self.form_until else'未激活。')
        ops=[]
        for actor,n in self.drops.items():
            if n['visible']:ops.append(dict(id=f'pickup:{actor}',label='拾取'+NAMES[n['kind']]+'变身',enabled=bool(free and self._distance(p,n['physical'])<=600)))
        for kind in('shield','bow','horse'):
            if kind in self.unlocked:
                text+=NAMES[kind]+f'变身CD{max(0,self.form_ready[kind]-now):.1f}秒。'
                ops.append(dict(id='form:'+kind,label='激活'+NAMES[kind]+'变身（30秒）',enabled=bool(free and now>=self.form_ready[kind])))
        if self._form('shield'):ops.append(dict(id='guard',label='举盾挡箭（3秒）',enabled=bool(free and now>=self.ability_ready)))
        for actor,n in self.units.items():
            if n['hp'][0]<=0:continue
            if self._form('bow')and n['kind']=='horse':ops.append(dict(id=f'shoot:{actor}',label='射击骑兵',enabled=bool(free and now>=self.ability_ready and self._distance(p,n['physical'])<=2000)))
            if self._form('horse'):
                name='小盾'+str(self.wave_actors.index(actor)+1) if n['kind']=='small' else n['row']['name']
                ops.append(dict(id=f'charge:{actor}',label='一骑绝尘冲向'+name,enabled=bool(free and self.charge is None and self.pending is None and now>=self.ability_ready and 10<=self._distance(p,position(n,now)[0])<=600)))
            if n['kind']=='small':text+=f' 小盾{self.wave_actors.index(actor)+1}定力{n["shield_left"]}/100。'
        if self.dragon and self.dragon['hp'][0]>0:
            mode=self.dragon['mode'];remaining=self.dragon['due']-now
            if mode=='window' and remaining<=0:text+=' 天龙击杀时限已到。'
            else:text+=f' 天龙{dict(charge="锁位蓄力",rush="直线扑击",window="可击杀")[mode]}，余{max(0,remaining):.1f}秒。'
        if self.ring_cast:text+=(' 大圈'if self.ring_cast['big']else' 小圈')+f'余{max(0,self.ring_cast["due"]-now):.1f}秒。'
        if self.p2_at is not None:text+=f' 全屏第{self.aoe_index+1}次余{max(0,self.p2_at+self.aoe_index*45-now):.1f}秒；持续增兵。'
        return dict(token=self.token,round=self.round,title='韩莹莹 · 兵种与军阵',text=text,operations=ops,geometry=self.geometry(p,now))

    def interact(self,operation,token,round_id,command_id):
        view=self.state();r=self.r
        if view is None or token!=self.token or round_id!=self.round or command_id in self.commands:raise ValueError('韩莹莹指令已过期')
        if not any(o['id']==operation and o['enabled']for o in view['operations']):raise ValueError('韩莹莹变身、距离或冷却不符')
        action,_,value=operation.partition(':');now=r.clock();packets=[]
        if action=='charge':
            self._request('charge',node=self.units[int(value)],command_id=command_id)
            if self.pending is None:raise ValueError('冲锋暂不可用，请稍后再试')
            return r._notice('冲锋准备中，请保持当前位置。')
        if action=='shoot':
            n=self.units[int(value)];hp=max(0,n['hp'][0]-(n['hp'][1]+1)//2);draft=copy.deepcopy(r.store.state);draft.travel['instance']['hp'][str(n['actor'])]=[hp,n['hp'][1]]
            if hp==0:
                from native_dungeon_units import prepare_death
                prepare_death(r,draft,n,r.rng)
            flow=(r.flow+1)&65535
            visual=build_cast_visual_probe(self.spec['skills']['shot'],r.mall.actor,flow,routine=0x101,caster_direction=math.atan2(n['physical'][1]-r._sample()[0][1],n['physical'][0]-r._sample()[0][0]))
            packets=[append_damage_feedback(visual,[(n['actor'],n['hp'][0]-hp,hp,0)]),build_unit_powers(n['actor'],hp=(hp,n['hp'][1]))]
            if hp==0:packets.append(build_unit_dead(n['actor'],timestamp=int(time.time())))
            self._event(operation,draft);r.flow=flow;n['hp']=(hp,n['hp'][1]);self.ability_ready=r.clock()+2
            show_native_damage_if_missing(r.terrain,(r.mall.actor,r.context['map_id'],r.scene,r.instance),packets[0])
        else:
            if action=='pickup':
                n=self.drops[int(value)];packets=[build_npc_leave(n['actor']),*r._notice('本场已解锁'+NAMES[n['kind']]+'变身，可在冷却后再次激活。')]
            elif action=='form':packets=r._notice(NAMES[value]+'变身已激活，持续30秒，35秒后可再激活。')
            else:packets=r._notice('已举盾，3秒内挡箭。')
            self._event(operation);now=r.clock()
            if action=='pickup':self.unlocked.add(n['kind']);n['visible']=False
            elif action=='form':packets.extend(self._close_charge(0x200));self.form=value;self.form_until=now+30;self.form_ready[value]=now+35;self.ability_ready=now;self.shield_until=0;self.charge=None
            else:self.shield_until=now+3;self.ability_ready=now+5
        self.commands=(self.commands+[command_id])[-256:];return self.native_input.close_roll(0x200)+packets+self.native_input.sync()

    def _air(self):
        r=self.r;s=r.entry_sample(r.scene,r.mall.actor,r.context['map_id'])
        if s is None:return None
        from native_air_fact import project
        return project(dict(scope=(r.mall.actor,r.context['map_id'],r.scene,r.instance)),s).get('original_native_is_air')

    def accepted(self,key,cast):
        r=self.r;e=getattr(r.c.active[0],'entry_skills',None)
        if not self.active()or e is None or r.casts.get(key)is not cast or not cast['charged']or not cast['accepted']:return []
        if cast['instance']!=r.instance or cast['scene']!=r.scene:return []
        packets=self.native_input.sync()+self.native_input.accepted(key,cast)
        if cast.get('entry_controller')!=id(e)or cast.get('entry_generation')!=e.generation or self.seen.get(key)==id(cast):return packets
        if key[0]not in(1101391,1103200):return packets
        field='native45_committed_at'if key[0]==1101391 else'motion_committed_at'
        phases=[(raw,p)for raw,p in e.issued.items()if p['root']==key[0]and p['flow']==key[1]and p['kind']=='default'and p.get('done')and e.authorize(raw)is p and field in p]
        if not phases:return packets
        raw,p=phases[0]
        if f'entry:{cast["entry_prefix"]}:{p["ordinal"]}:{p["skill"]}'not in r.context['casts']:raise ValueError('韩莹莹跳跃缺实际提交凭据')
        if key[0]==1101391:self.third_at=p[field];self.third_owner=e;self.third_generation=e.generation;self.third_phase=p;self.third_packet=raw
        elif e is self.third_owner and e.generation==self.third_generation+1 and self.third_phase.get('cancel_reason')=='new_entry'and 0<=p[field]-self.third_at<=2:self.rush=dict(at=p[field],origin=p['motion_origin'],scope=p['motion_scope'],direction=p['motion_direction'],third=self.third_at,owner=e,generation=e.generation,phase=p,packet=raw)
        self.seen[key]=id(cast)
        while len(self.seen)>256:del self.seen[next(iter(self.seen))]
        return packets

    def _third_air(self):
        e=getattr(self.r.c.active[0],'entry_skills',None)
        return e is not None and e is self.third_owner and e.generation==self.third_generation and e.authorize(self.third_packet)is self.third_phase and 0<=self.r.clock()-self.third_at<=3 and self._air()is True

    def _rush_air(self,p):
        q=self.rush;r=self.r;e=getattr(r.c.active[0],'entry_skills',None)
        if q is None or e is not q['owner']or e.generation!=q['generation']or e.authorize(q['packet'])is not q['phase']or q['scope']!=(r.mall.actor,r.context['map_id'],r.scene,r.instance)or not 0<=r.clock()-q['at']<=1.5 or not 0<=r.clock()-q['third']<=3 or self._air()is not True:return False
        a=q['origin'];dx=p[0]-a[0];dy=p[1]-a[1];direction=q['direction']
        return p[3]==a[3]and dx*math.cos(direction)+dy*math.sin(direction)>=400 and abs(-dx*math.sin(direction)+dy*math.cos(direction))<=200

    def _move_path(self,origin,target,length):
        direction=math.atan2(target[1]-origin[1],target[0]-origin[0])
        return direction,[dict(x=round(origin[0]+math.cos(direction)*length*i/4),
                               y=round(origin[1]+math.sin(direction)*length*i/4),layer=origin[3]) for i in range(1,5)]

    def _request(self,kind,*,node=None,command_id=''):
        from native_dungeon_units import position
        r=self.r
        if self.pending is not None or r.clock()<self.retry:return
        sample=r._sample()
        if sample is None:return
        origin=None;layout=[];direction=0.;driver=None
        if kind=='wave':
            kinds=(('shield','shield'),('bow','bow'),('horse','horse'),('small','small','bow','horse')if self.challenge else('shield','bow','horse'))[self.wave]
            layout=[dict(self.spec['wave_points'][i],kind=k)for i,k in enumerate(kinds)]
        elif kind=='dragon':layout=[dict(self.spec['dragon_point'],kind='dragon')]
        elif kind=='ring':layout=[dict(p,kind='ring')for p in self.spec['ring_points']]
        elif kind=='reinforcement':layout=[dict(p,kind='reinforcement')for p in self.spec['reinforcement_points']]
        else:
            origin=tuple(sample[0])if kind=='charge'else node['physical'];driver=tuple(sample[0]);target=position(node,r.clock())[0]if kind=='charge'else node['target']
            direction,layout=self._move_path(origin,target,600 if kind=='charge' else self.rules['tianlong']['dash_length_cm'])
        points=[dict(key=f'hanyingying:{self.token}:{self.query_serial}:{i}',x=p['x'],y=p['y'],layer=p['layer'])for i,p in enumerate(layout)]
        ticket=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],points,self.boss['wire'][2])
        if ticket:
            self.pending=dict(kind=kind,node=node,command_id=command_id,points=points,layout=layout,ticket=ticket,answer=None,deadline=r.clock()+2,origin=origin,driver=driver,direction=direction)
            if kind=='charge':
                entry=r.c.active[0].entry_skills
                self.pending['interruption']=entry.interruption_serial if entry is not None else None
            self.query_serial+=1
        else:self.retry=r.clock()+1

    def _node(self,kind,key,physical,wire):
        a=self.spec['npcs'][str(self.spec['kinds'][kind])]['attributes'];hp=int(a['nMAX_HP']);dp=100 if kind=='small'else int(a['nMAX_DINGLI'])
        actor=(2<<48)|int.from_bytes(hashlib.sha256(f'{self.token}:{key}'.encode()).digest()[:6],'big')
        row=dict(boss_id=1,template_id=int(a['dwNpcID']),name=NAMES[kind]+'·'+a['szName'],level=int(a['nLevel']),max_hp=hp,skills=[],original_definition=dict(attributes=a),position=dict(x=wire[0],y=wire[1],z=wire[2],layer=wire[3]))
        return dict(actor=actor,row=row,hp=(hp,hp),dingli=(dp,dp),kind=kind,physical=physical,wire=wire,spawn_physical=physical,spawn_wire=wire,step=None,aggro=True,phase=0,next_attack=0,skill_ready={},skill_index=0,last_move=0,target_is_boss=False,enemy=True,visible=True,service=False,owned_facing_radians=0.,owned_facing_verified=True,owned_facing_origin='韩莹莹离线兵阵',processed=False,shield_left=100 if kind=='small'else 0,attack=None)

    def _spawn_packet(self,n):
        a=n['row']['original_definition']['attributes'];w=n['wire']
        return build_npc_spawn(NpcSpawn(n['actor'],n['row']['template_id'],*w[:3],layer=w[3],name=n['row']['name'],level=n['row']['level'],hp=n['hp'],camp=int(a['dwGang']),nature=int(a['dwAttitude'])))

    def _ground_poll(self):
        r=self.r;q=self.pending;now=r.clock()
        if q['kind']=='charge':
            entry=r.c.active[0].entry_skills
            if (entry.interruption_serial if entry is not None else None)!=q['interruption']:
                r.terrain.cancel_height(q['ticket']);self.pending=None;self.retry=now+1;return []
        if q['answer']is None:q['answer']=r.terrain.take(q['ticket'])
        answer=q['answer']
        if answer is None and now<q['deadline']:return []
        rows={v['key']:v for v in(answer or{}).get('points',())if v.get('ok')};valid=answer is not None and now<=q['deadline']and answer.get('scene')==r.scene
        height=q['origin'][2]if q['origin']is not None else None
        for p in q['points']:
            v=rows.get(p['key'])
            if v is None or(v['x'],v['y'],v.get('layer',p['layer']))!=(p['x'],p['y'],p['layer'])or not all(type(v.get(k))in(int,float)and math.isfinite(v[k])for k in('wire_z','physical_z')):valid=False;break
            if height is not None and abs(v['physical_z']-height)>80:valid=False;break
            if q['origin']is not None:height=v['physical_z']
        sample=r._sample();n=q['node'];kind=q['kind']
        if kind=='charge':valid=valid and sample is not None and self._distance(sample[0],q['driver'])<=60 and self._form('horse')and not self._controlled(r.mall.actor)and n['hp'][0]>0
        if kind=='dragon_move':valid=valid and n['hp'][0]>0 and n['mode']=='charge'and n['physical']==q['origin']and not self._interrupted(n,n['cast_at'])
        if not valid:
            r.terrain.cancel_height(q['ticket']);self.pending=None;self.retry=now+1;return []
        physical=[(p['x'],p['y'],rows[p['key']]['physical_z'],p['layer'])for p in q['points']];wires=[(p['x'],p['y'],round(rows[p['key']]['wire_z']),p['layer'])for p in q['points']]
        if kind in('charge','dragon_move'):
            if kind=='charge':
                from skill_movement_protocol import MovePoint,build_move_event
                from common_motion_protocol import append_events
                flow=(r.flow+1)&65535
                visual=build_cast_visual_probe(self.spec['skills']['charge'],r.mall.actor,flow,routine=0x21,caster_direction=q['direction'])
                packet=append_events(visual,[build_move_event([MovePoint(*sample[1]),*(MovePoint(*w)for w in wires)],q['direction'])])
            else:packet=_npc_ground_path(n['actor'],[n['wire'],*wires],q['direction'],speed=1800)
            self._event(kind);now=r.clock()
            if kind=='charge':
                r.flow=flow
                self.charge=dict(skill=self.spec['skills']['charge'],flow=flow,origin=q['origin'],path=[q['origin'],*physical],direction=q['direction'],begin=now,due=now+.75,last=sample[0],last_at=now,hit=set(),interruption=q['interruption']);self.ability_ready=now+3;self.commands=(self.commands+[q['command_id']])[-256:]
            else:
                lengths=[math.dist(a[:2],b[:2])for a,b in zip([q['origin'],*physical],physical)]
                n.update(mode='rush',cast_at=now,due=now+sum(lengths)/1800,hit=False,checked=q['origin'],checked_at=now,step=dict(path=[q['origin'],*physical],wires=[n['wire'],*wires],lengths=lengths,start=q['origin'],end=physical[-1],wire_start=n['wire'],wire_end=wires[-1],begin=now,end_at=now+sum(lengths)/1800))
            self.pending=None;return [packet]
        nodes=[self._node(layout['kind'],f'{kind}:{self.query_serial}:{i}',p,w)for i,(layout,p,w)in enumerate(zip(q['layout'],physical,wires))]
        packets=[];draft=copy.deepcopy(r.store.state)
        for n in nodes:packets.extend((self._spawn_packet(n),build_unit_powers(n['actor'],hp=n['hp'],dingli=n['dingli'])));draft.travel['instance']['hp'][str(n['actor'])]=list(n['hp'])
        packets.extend(r._notice({'wave':'天降小兵：击杀拾取变身，盾挡箭、弓射骑、骑撞小盾。','dragon':'天龙已锁位，5秒后直线扑击；横移躲开，再于5秒窗口击杀。','ring':'六只断龙枪入场，三轮小圈后第四轮大圈；击杀减少圈源。','reinforcement':'增援入场，清兵避免累积；蓄力时三段跳接穿云离开圈。'}[kind]))
        self._event('spawn:'+kind,draft);now=r.clock()
        for n in nodes:n['next_attack']=now+8;self.units[n['actor']]=n;r.dungeon_units[n['actor']]=n
        if self.started is None:self.started=now
        if kind=='wave':self.wave_actors=[n['actor']for n in nodes];self.wave+=1;self.next_rain=now+5
        elif kind=='dragon':self.dragon=nodes[0];self.dragon.update(mode='charge',cast_at=now,due=now+5,target=tuple(sample[0]),hit=False)
        elif kind=='ring':self.ring_spawned=True;self.next_ring=now+4;self.phase=1 if self.challenge else 2
        else:self.reinforcement_wave+=1;self.next_reinforcement=self.p2_at+(self.reinforcement_wave+1)*22.5
        self.pending=None;return packets

    def _deaths(self):
        new=[n for n in self.units.values()if n['hp'][0]<=0 and not n['processed']]
        if not new:return []
        drops=[];packets=[]
        for n in new:
            if n['kind']not in('shield','bow','horse'):continue
            a=self.spec['npcs'][str(self.spec['drops'][n['kind']])]['attributes'];actor=(2<<48)|int.from_bytes(hashlib.sha256(f'{self.token}:drop:{n["actor"]}'.encode()).digest()[:6],'big');w=n['wire']
            d=dict(actor=actor,kind=n['kind'],physical=n['physical'],wire=w,visible=True)
            packets.append(build_npc_spawn(NpcSpawn(actor,int(a['dwNpcID']),*w[:3],layer=w[3],name=NAMES[n['kind']]+'变身掉落',level=int(a['nLevel']),hp=(1,1),camp=1,nature=0)));drops.append(d)
        packets.extend(self.r._notice('击杀已结算；掉落需近身拾取。'if drops else'军阵单位已被击杀。'));self._event('deaths')
        for n in new:
            n['processed']=True
            if n['kind']=='dragon':self.dragon_done=True
        self.drops.update({d['actor']:d for d in drops});return packets

    def _close_charge(self,routine):
        if self.pending is not None and self.pending['kind']=='charge':
            self.r.terrain.cancel_height(self.pending['ticket']);self.pending=None
        q=self.charge
        if q is None:return []
        packet=build_cast_visual_probe(q['skill'],self.r.mall.actor,q['flow'],routine=routine,caster_direction=q['direction'])
        self.charge=None
        return [packet]

    def _charge_poll(self,p):
        q=self.charge;now=self.r.clock()
        if q is None:return []
        entry=self.r.c.active[0].entry_skills
        if (not self._form('horse')or self._controlled(self.r.mall.actor)
                or (entry.interruption_serial if entry is not None else None)!=q['interruption']):
            self._event('charge-cancel');return self._close_charge(0x200)
        if now>q['due']:
            self._event('charge-finish');return self._close_charge(0x400)
        last=q['last'];dt=now-q['last_at'];advance=(p[0]-last[0])*math.cos(q['direction'])+(p[1]-last[1])*math.sin(q['direction'])
        valid=p[3]==q['origin'][3]and abs(p[2]-q['origin'][2])<=100 and segment_distance(p,q['origin'],q['path'][-1])<=80 and self._distance(p,last)<=1800*max(0,dt)+60 and advance>=0
        if not valid:
            self._event('charge-cancel');return self._close_charge(0x200)
        progress=(p[0]-q['origin'][0])*math.cos(q['direction'])+(p[1]-q['origin'][1])*math.sin(q['direction'])
        hits=[n for n in self.units.values()if n['kind']=='small'and n['hp'][0]>0 and n['actor']not in q['hit']and n['shield_left']>0 and p[3]==n['physical'][3]and abs(p[2]-n['physical'][2])<=100 and progress>=40 and segment_distance(n['physical'],last,p)<=180]
        if not hits:q['last']=p;q['last_at']=now;return []
        packets=[build_unit_powers(n['actor'],dingli=(max(0,n['shield_left']-50),100))for n in hits];self._event('charge-hit')
        for n in hits:n['shield_left']=max(0,n['shield_left']-50);n['dingli']=(n['shield_left'],100);q['hit'].add(n['actor'])
        q['last']=p;q['last_at']=now;return [*packets,*self.r._notice('冲撞实际经过小盾，每个命中目标扣50定力；零定力后用普通攻击击杀。')]

    def _dragon_position(self):
        n=self.dragon;s=n['step']
        if s is None:return n['physical'],n['wire']
        left=max(0,min(sum(s['lengths']),(self.r.clock()-s['begin'])*1800))
        for i,length in enumerate(s['lengths']):
            if left<=length or i==len(s['lengths'])-1:
                f=min(1,left/length)if length else 1;a=s['path'][i];b=s['path'][i+1];wa=s['wires'][i];wb=s['wires'][i+1]
                return tuple(a[j]+(b[j]-a[j])*f for j in range(3))+(a[3],),tuple(round(wa[j]+(wb[j]-wa[j])*f)for j in range(3))+(wa[3],)
            left-=length

    def _dragon_poll(self,p):
        n=self.dragon;now=self.r.clock()
        if n is None or n['hp'][0]<=0:return []
        until=max(n.get('career_control_until',0),npc_shangshan_cast_until(n))
        if until>n['cast_at'] and n['mode'] in ('charge','rush'):
            rushing=n['mode']=='rush';point,wire=self._dragon_position()
            self._event('dragon-cancel')
            if self.pending is not None and self.pending['kind']=='dragon_move':
                self.r.terrain.cancel_height(self.pending['ticket']);self.pending=None
            n.update(physical=point,wire=wire,step=None,mode='charge',cast_at=max(self.r.clock(),until),
                due=max(self.r.clock(),until)+5,target=tuple(p))
            return [build_npc_stop(n['actor'],wire,0.)]if rushing else []
        if n['mode']=='charge':
            if now>=n['due']and not self._cast_locked(n):self._request('dragon_move',node=n)
            return []
        if n['mode']=='rush':
            if self.contacts('dragon',p):return self._hit('dragon',p)
            point,wire=self._dragon_position()
            if now<n['due']:n['checked']=point;n['checked_at']=now;return []
            packets=[build_npc_stop(n['actor'],wire,0.),*self.r._notice('天龙扑空：现在有完整5秒击杀窗口。'if not n['hit']else'天龙扑中，重新锁位蓄力。')]
            self._event('dragon-end');n.update(physical=point,wire=wire,step=None,mode='charge'if n['hit']else'window',cast_at=self.r.clock(),due=self.r.clock()+5,target=tuple(p));return packets
        if now>=n['due']:
            packets=self.r._notice('击杀窗口结束，天龙重新锁位蓄力5秒。');self._event('dragon-retry');n.update(mode='charge',cast_at=self.r.clock(),due=self.r.clock()+5,target=tuple(p),hit=False);return packets
        return []

    def _red(self,p):
        if not self.challenge:return False
        b=self.boss['spawn_physical'];a=self.previous_player or p
        if p[3]!=b[3]:return False
        if a[3]!=p[3]:a=p
        xmin,ymin,xmax,ymax=self.carpet
        low=0.;high=1.
        for i,lo,hi in((0,xmin,xmax),(1,ymin,ymax),(2,b[2]-300,b[2]+300)):
            speed=p[i]-a[i]
            if speed:
                ends=sorted(((lo-a[i])/speed,(hi-a[i])/speed));low=max(low,ends[0]);high=min(high,ends[1])
            elif not lo<=p[i]<=hi:return False
        return low<=high

    def contacts(self,kind,p,due_reinforcements=()):
        now=self.r.clock();boss=(self.boss['actor'],)
        if kind=='red':return boss if now>=self.red_ready and self._red(p)else ()
        if kind=='entry_aoe':return boss if self.challenge and self.phase==0 and self.wave_done==4 and self.boss['hp'][0]<=self.boss['hp'][1]//2 and self._air()is not True else ()
        if kind=='aoe':return boss if self.p2_at is not None and now>=self.p2_at+self.aoe_index*45 and self._air()is not True else ()
        if kind=='dragon':
            n=self.dragon
            if n is None or n['hp'][0]<=0 or n['mode']!='rush'or n['hit']or self._interrupted(n,n['cast_at']):return ()
            point,_=self._dragon_position()
            s=n['step'];points=[n['checked']];at=s['begin']
            for length,end in zip(s['lengths'],s['path'][1:]):
                at+=length/1800
                if n['checked_at']<at<now:points.append(end)
            points.append(point)
            for a,b in zip(points,points[1:]):
                if p[3]!=a[3]or p[3]!=b[3]:continue
                low=0.;high=1.;height=b[2]-a[2]
                if height:
                    lo,hi=sorted(((p[2]-300-a[2])/height,(p[2]+300-a[2])/height))
                    low=max(low,lo);high=min(high,hi)
                elif abs(p[2]-a[2])>300:continue
                if low>high:continue
                start=tuple(a[i]+(b[i]-a[i])*low for i in(0,1))
                end=tuple(a[i]+(b[i]-a[i])*high for i in(0,1))
                if segment_distance(p,start,end)<=self.rules['tianlong']['dash_width_cm']/2:return(n['actor'],)
            return ()
        if kind=='ring':
            c=self.ring_cast
            if c is None or now<c['due']or c['big']and self._third_air():return ()
            radius=self.rules['circles']['big_radius_cm' if c['big'] else 'small_radius_cm']
            return tuple(actor for actor in c['actors']if self.units[actor]['hp'][0]>0 and not self._interrupted(self.units[actor],c['due']-2)and self._distance(p,self.units[actor]['physical'])<=radius)
        if kind=='rain':
            if self.rain is None or now<self.rain['due']or self._form('shield')and now<self.shield_until:return ()
            return tuple(a for a in self.rain['actors']if self.units[a]['hp'][0]>0 and not self._interrupted(self.units[a],self.rain['due']-2)and p[3]==self.units[a]['physical'][3])
        if kind=='reinforcement':
            nodes=(self.units[a]for a in due_reinforcements) if due_reinforcements else self.units.values()
            return tuple(n['actor'] for n in nodes if n['kind']=='reinforcement' and n['hp'][0]>0 and n['attack']is not None
                         and now>=n['attack']['due'] and not self._interrupted(n,n['attack']['due']-2)
                         and self._distance(p,n['attack']['origin'])<=self.rules['reinforcements']['attack_radius_cm'] and not self._rush_air(p))
        return tuple(n['actor']for n in self.units.values()if n['kind']in('shield','horse','small')and n['hp'][0]>0 and now>=n['next_attack']and not self._cast_locked(n)and self._distance(p,n['physical'])<=500)

    def _ring_finish(self):
        c=self.ring_cast
        return [build_cast_visual_probe(c['skill'],a,c['flow'],routine=0x400)for a in c['actors']]

    def _rain_packets(self,cast,routine):
        if cast is None:return []
        return [build_cast_visual_probe(cast['skill'],a,cast['flow'],routine=routine,
            caster_direction=cast['directions'][a],target=self.r.mall.actor)for a in cast['actors']]

    def _rain_transition(self,draft,feedback_damage):
        cast=self.rain_visual
        if cast is None:return []
        packets=self._rain_packets(cast,0x400)
        impact=dict(cast,skill=self.spec['native_input']['rain_visual']['impact'])
        opened=self._rain_packets(impact,0x21)
        if feedback_damage>0:opened[0]=append_damage_feedback(opened[0],[(self.r.mall.actor,feedback_damage,draft.powers[0][0],0)])
        return packets+opened

    def _rain_tail_poll(self):
        cast=self.rain_tail
        if cast is None:return []
        r=self.r;now=r.clock()
        cancel=tuple(a for a in cast['actors']if self.units[a]['hp'][0]<=0 or self._interrupted(self.units[a],cast['began']))
        if not self.active():cancel=cast['actors']
        finish=tuple(a for a in cast['actors']if a not in cancel and now>=cast['due'])
        if not cancel and not finish:return []
        packets=self._rain_packets(dict(cast,actors=cancel),0x200)+self._rain_packets(dict(cast,actors=finish),0x400)
        self._event('rain-render-close')
        remaining=tuple(a for a in cast['actors']if a not in cancel and a not in finish)
        self.rain_tail=dict(cast,actors=remaining)if remaining else None
        return packets

    def _resolved(self,kind,actors):
        now=self.r.clock()
        if kind=='red':self.red_ready=now+1;self.previous_player=self.r._sample()[0]
        elif kind=='entry_aoe':self.p2_at=now;self.phase=1;self.aoe_index=1;self.next_reinforcement=now+22.5
        elif kind=='aoe':self.aoe_index=max(self.aoe_index+1,int((now-self.p2_at)//45)+1)
        elif kind=='dragon':self.dragon['hit']=True;self.dragon['checked']=self._dragon_position()[0];self.dragon['checked_at']=now
        elif kind=='ring':self.ring_count+=1;self.ring_cast=None;self.next_ring=now+4;self.third_at=-math.inf
        elif kind=='rain':
            if self.rain_visual is not None:
                self.rain_tail=dict(self.rain_visual,skill=self.spec['native_input']['rain_visual']['impact'],
                    due=now+self.spec['native_input']['rain_visual']['impact_ms']/1000)
                self.rain_visual=None
            self.rain=None;self.next_rain=now+8
        else:
            for actor in actors:self.units[actor]['next_attack']=now+8;self.units[actor]['attack']=None

    def _hit(self,kind,p,*,due_reinforcements=()):
        actors=self.contacts(kind,p,due_reinforcements)
        if due_reinforcements and not actors:return self._avoid(kind,due_reinforcements)
        percent=120 if kind in('red','dragon')else 60 if kind in('aoe','entry_aoe')else(120 if self.ring_cast['big']or len(actors)>1 else 35)if kind=='ring'else 40*len(actors)if kind=='reinforcement'else 35 if kind=='rain'else 15*len(actors)
        sid=self.spec['skills']['aoe'if kind=='entry_aoe'else kind]if kind in('dragon','ring','rain','aoe','entry_aoe','reinforcement')else self.spec['skills']['basic'][0]
        return self.r._attack(p,environment=HanyingyingHit(self,self.serial,actors,tuple(p),min(2**31-1,self.r.store.state.powers[0][1]*percent//100),skill_id=sid,kind=kind,due_reinforcements=due_reinforcements))

    def _avoid(self,kind,actors=()):
        finished=self._ring_finish() if kind=='ring' else []
        if kind=='rain':finished=self._rain_transition(self.r.store.state,0)
        packets=self.r._notice({'entry_aoe':'50%进入第二阶段，腾空避开即时全屏。','aoe':'腾空避开本次全屏。','ring':'本轮断龙圈已结束。','rain':'本轮箭雨被盾挡下或弓兵已击杀。','reinforcement':'已避开增援攻击。'}[kind]);self._event('avoid:'+kind);self.serial+=1;self._resolved(kind,actors);return packets+finished

    def _cancel_unit_casts(self,now):
        r=self.r
        ring=self.ring_cast['actors']if self.ring_cast else ()
        rain=self.rain['actors']if self.rain else ()
        reinforcements=tuple(n['actor']for n in self.units.values()if n['kind']=='reinforcement'and n['attack']is not None)
        starts={a:self.ring_cast['due']-2 for a in ring}
        starts.update({a:self.rain['due']-2 for a in rain})
        starts.update({a:self.units[a]['attack']['due']-2 for a in reinforcements})
        locked={a for a,since in starts.items()if self.units[a]['hp'][0]<=0 or self._interrupted(self.units[a],since)}
        if not locked:return []
        packets=[build_cast_visual_probe(self.ring_cast['skill'],a,self.ring_cast['flow'],routine=0x200)for a in ring if a in locked]
        if self.rain_visual is not None:
            packets.extend(self._rain_packets(dict(self.rain_visual,actors=tuple(a for a in rain if a in locked)),0x200))
        self._event('unit-casts-cancel')
        if self.ring_cast:
            self.ring_cast['actors']=tuple(a for a in ring if a not in locked)
            if not self.ring_cast['actors']:self.ring_cast=None;self.next_ring=r.clock()+4
        if self.rain:
            self.rain['actors']=tuple(a for a in rain if a not in locked)
            if self.rain_visual is not None:
                self.rain_visual=dict(self.rain_visual,actors=self.rain['actors'])if self.rain['actors']else None
            if not self.rain['actors']:self.rain=None;self.next_rain=r.clock()+8
        for a in reinforcements:
            if a in locked:self.units[a].update(attack=None,next_attack=r.clock()+8)
        return packets

    def poll(self):
        if self.native_input.pending is not None:return self.native_input.retry()
        water=self.native_input.poll_water()
        if water:return water
        roll=self.native_input.poll_roll()
        if roll:return roll
        self.rain_feedback.extend(self._rain_tail_poll())
        packets=self.native_input.poll_bow()
        if not packets:packets=self._poll_state()
        packets=self.rain_feedback+packets+self.native_input.sync()
        self.rain_feedback=[]
        return packets

    def _poll_state(self):
        if not self.active():return []
        r=self.r;now=r.clock();sample=r._sample()
        packets=self._cancel_unit_casts(now)
        if packets:return packets
        if sample is None:return []
        p=sample[0]
        if self._air()is False:self.third_at=-math.inf;self.rush=None
        if self.contacts('red',p):return self._hit('red',p)
        self.previous_player=p
        packets=self._deaths()
        if packets:return packets
        packets=self._charge_poll(p)
        if packets:return packets
        first=self.boss['hp'][1]*(50 if self.challenge else 70)//100
        if self.wave_done==4 and self.phase==0 and self.boss['hp'][0]<=first:
            if self.challenge:
                return self._hit('entry_aoe',p)if self.contacts('entry_aoe',p)else self._avoid('entry_aoe')
            packets=r._notice('70%进入天龙阶段。');self._event('phase');self.phase=1;return packets
        if self.p2_at is not None:
            due=self.p2_at+self.aoe_index*45
            if now>=due:return self._hit('aoe',p)if self.contacts('aoe',p)else self._avoid('aoe')
            if now>=due-3 and self.aoe_warned<self.aoe_index:
                self._event('aoe-warning',advance=False)
                self.aoe_warned=self.aoe_index
                return r._notice(f'距全屏还有{max(0,due-r.clock()):.2f}秒，请起跳躲避。')
        if self.pending is not None:
            packets=self._ground_poll()
            if packets:return packets
        if self.wave and self.wave_done<self.wave and all(self.units[a]['hp'][0]<=0 for a in self.wave_actors):
            packets=r._notice(f'第{self.wave}批小兵已清，准备下一批或压血进入后续阶段。');self._event('wave-clear');self.wave_done=self.wave;self.next_wave=r.clock()+3;return packets
        if self.wave<4 and self.wave_done==self.wave and now>=self.next_wave:self._request('wave')
        if self.phase and self.dragon is None and self.boss['hp'][0]<=(4200000 if self.challenge else first):self._request('dragon')
        if self.dragon_done and not self.ring_spawned and self.boss['hp'][0]<=(2400000 if self.challenge else self.boss['hp'][1]*40//100):self._request('ring')
        if self.p2_at is not None and now>=self.next_reinforcement:self._request('reinforcement')
        packets=self._dragon_poll(p)
        if packets:return packets
        if self.ring_cast is not None and now>=self.ring_cast['due']:return self._hit('ring',p)if self.contacts('ring',p)else self._avoid('ring')
        if self.ring_spawned and self.ring_cast is None and now>=self.next_ring:
            actors=tuple(n['actor']for n in self.units.values()if n['kind']=='ring'and n['hp'][0]>0 and not self._cast_locked(n))
            if actors:
                big=self.ring_count%4==3;skill=self.spec['skills']['ring'];flow=(r.flow+1)&65535
                packets=[build_cast_visual_probe(skill,a,flow,routine=0x21)for a in actors];packets.extend(r._notice('大圈：三段跳并保持腾空！'if big else'断龙枪小圈：离开各存活枪兵8米，重叠会致命。'))
                self._event('ring-open');r.flow=flow;self.ring_cast=dict(actors=actors,big=big,due=r.clock()+2,skill=skill,flow=flow);return packets
        if self.rain is not None and now>=self.rain['due']:return self._hit('rain',p)if self.contacts('rain',p)else self._avoid('rain')
        bows=tuple(n['actor']for n in self.units.values()if n['kind']=='bow'and n['hp'][0]>0 and not self._cast_locked(n))
        if self.rain is None and bows and now>=self.next_rain:
            flow=(r.flow+1)&65535
            cast=dict(actors=bows,flow=flow,skill=self.spec['native_input']['rain_visual']['warning'],
                directions={a:math.atan2(p[1]-self.units[a]['physical'][1],p[0]-self.units[a]['physical'][0])for a in bows})
            packets=r._notice('弓兵剑雨：2秒后落箭，激活盾并举盾。')+self._rain_packets(cast,0x21)
            self._event('rain-open');cast['began']=r.clock();r.flow=flow;self.rain_visual=cast;self.rain=dict(actors=bows,due=r.clock()+2);return packets
        # 同帧到期的圈一起收招，只有命中的增援计伤。写盘时才到期的圈留到下次判定。
        due=tuple(n['actor'] for n in self.units.values() if n['kind']=='reinforcement' and n['hp'][0]>0
                  and n['attack']is not None and now>=n['attack']['due'])
        if due:return self._hit('reinforcement',p,due_reinforcements=due)
        reinforcements=[n for n in self.units.values()if n['kind']=='reinforcement'and n['hp'][0]>0 and n['attack']is None and now>=n['next_attack']and not self._cast_locked(n)]
        if reinforcements:
            packets=r._notice('增援锁定脚下12米圈，2秒后攻击：三段跳接穿云横移，或提前离开圈。');self._event('reinforcement-open')
            for n in reinforcements:n['attack']=dict(origin=tuple(p),due=r.clock()+2)
            return packets
        if self.contacts('melee',p):return self._hit('melee',p)
        return []

    def cleanup(self):
        packets=self.rain_feedback+self.native_input.clear()+self._close_charge(0x200)
        self.rain_feedback=[]
        packets.extend(self._rain_packets(self.rain_visual,0x200));packets.extend(self._rain_packets(self.rain_tail,0x200))
        self.rain_visual=None;self.rain_tail=None;self.rain=None
        if self.ring_cast is not None:
            c=self.ring_cast;packets.extend(build_cast_visual_probe(c['skill'],a,c['flow'],routine=0x200)for a in c['actors']);self.ring_cast=None
        packets.extend(build_npc_leave(n['actor'])for n in self.drops.values()if n['visible'])
        if self.pending is not None:self.r.terrain.cancel_height(self.pending['ticket'])
        self.drops={};self.pending=None;self.charge=None;self.rush=None;return packets


def attack_options(mid,bid,options):
    if mid not in(11561,11562)or bid!=1:return options
    return [o for o in options if o['skill_id']in resources()['encounters'][str(mid)]['skills']['basic']]
