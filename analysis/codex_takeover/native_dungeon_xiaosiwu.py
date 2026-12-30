"""萧四无：同外观分身限时、分区接毒和消耗真实内息的离线压毒。"""
from dataclasses import dataclass,replace
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math,uuid
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from native_dungeon_packets import build_unit_powers,build_npc_stop
from native_dungeon_hazard import HazardHit
from skill_protocol import build_cast_visual_probe


@lru_cache(maxsize=1)
def resources():
    data=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/xiaosiwu.json').read_text(encoding='utf8'))
    if data['schema']!='offline-document-xiaosiwu-v1':raise ValueError('萧四无机制版本不符')
    return data


@dataclass(frozen=True)
class XiaoHit(HazardHit):
    before_layers:int=0
    after_layers:int=0
    mode:str='poison'
    due:float=0.

    @property
    def receipt(self):return f'xiaosiwu:{self.controller.token}:{self.mode}:{self.serial}'

    def validate(self):
        m=self.controller
        if m.r.document_mechanics is not m or not m.active()or m.serial!=self.serial or not m.trial_done:
            raise ValueError('萧四无毒事件来源已变化')
        if m.layers!=self.before_layers or m.next_tick!=self.due or m.r.clock()<self.due:
            raise ValueError('本轮毒层或结算时刻已变化')
        if m.phase not in(1,2):raise ValueError('当前没有毒事件')
        expected=min(30,m.layers+(3 if m.phase==2 else 1))
        if self.after_layers!=expected or(self.mode=='explosion')!=(expected>=30):raise ValueError('三十层爆炸提案不符')

    def quote(self,defender,*,incoming,incoming_modifiers=None):
        plan=super().quote(defender,incoming=incoming,incoming_modifiers=None)
        plan['notes']=['萧四无黑魂环境伤害：基础900/秒、每层额外150为离线补值，30层改同事件爆炸；无普通格挡事实。']
        return plan

    def committed(self):
        m=self.controller;r=m.r
        if self.receipt not in r.context['casts']:raise ValueError('黑魂事件尚未提交')
        m.layers=10 if self.mode=='explosion'else self.after_layers;m.next_tick=r.clock()+1;m.serial+=1;m.round+=1
        if m.phase==1:m.phase2_ticks+=1
        else:m.phase3_ticks+=1
        r.emit('dungeon_xiaosiwu_poison',instance=r.instance,phase=m.phase+1,before=self.before_layers,
            impact_layers=self.after_layers,after=m.layers,explosion=self.mode=='explosion',receipt=self.receipt)


class Xiaosiwu:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.spec=resources();self.token=uuid.uuid4().hex;self.round=0;self.serial=1
        self.started=None;self.pending=None;self.retry=0;self.clones={};self.true_actor=0;self.revealed=False
        self.trial_done=False;self.deadline=0;self.failed=False;self.phase=0;self.phase2_ticks=0;self.phase3_ticks=0
        self.layers=0;self.next_tick=0;self.last_zone=None;self.next_transfer=0;self.next_suppress=0

    def active(self):
        r=self.r
        return r.active()and r.boss is self.boss and self.boss['hp'][0]>0 and r.store.state.powers[0][0]>0

    def cleanup(self):
        self.pending=None;self.clones={};self.layers=0;self.phase=0
        return []

    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):return None
    def block(self,job,position,plan):return None

    def project(self,combatant):
        if not self.active()or any(s.startswith('xiaosiwu-document:')for s in combatant.adapter_notes):return combatant
        if combatant.actor_id==self.boss['actor']:
            floor=(combatant.max_hp*60//100 if not self.trial_done else combatant.max_hp*30//100 if not self.phase2_ticks else 1 if not self.phase3_ticks else 0)
            return replace(combatant,hp_damage_multiplier=0. if self.clones and not self.trial_done else combatant.hp_damage_multiplier,
                hp_floor=min(combatant.hp,floor),adapter_notes=(*combatant.adapter_notes,'xiaosiwu-document:分身及两个毒阶段各自结算后开放下一血线'))
        if combatant.actor_id in self.clones:
            real=combatant.actor_id==self.true_actor and self.r.clock()<self.deadline
            return replace(combatant,hp_damage_multiplier=combatant.hp_damage_multiplier if real else 0.,
                adapter_notes=(*combatant.adapter_notes,'xiaosiwu-document:分身识真同外观；错目标不计机制进度'))
        return combatant

    def _distance(self,point,target):
        return math.dist(point[:3],target[:3])if point[3]==target[3]else math.inf

    def _zone(self,index):
        p=self.boss['spawn_physical'];return(p[0]+(-1200 if index==0 else 1200),p[1],p[2],p[3])

    def _controlled(self):
        entry=getattr(self.r.c.active[0],'entry_skills',None)
        return (entry is not None and entry.controlled(self.r.mall.actor))or self.r.clock()<self.r.document_control.stagger_until

    def state(self):
        if not self.active()or self.started is None:return None
        now=self.r.clock();sample=self.r._sample();point=sample[0]if sample else None;controlled=self._controlled()
        if not self.trial_done:
            detail='等待分身地形'if not self.clones else f'分身剩余{max(0,math.ceil(self.deadline-now))}秒，先识真后集火'
            if self.revealed:
                p=self.clones[self.true_actor]['physical'];detail+=f'；真身约({round(p[0]/100)},{round(p[1]/100)})'
            return dict(token=self.token,round=self.round,title='萧四无 · 大悲赋一式',text=detail,
                operations=[dict(id='reveal',label='鹰眼识真（离线辅助）',enabled=bool(self.clones and now<self.deadline and not controlled))])
        ops=[]
        if self.phase in(1,2):
            for index,label in((0,'西区'),(1,'东区')):
                ops.append(dict(id='transfer:'+str(index),label=label+'接毒（单人替代）',enabled=bool(point and now>=self.next_transfer and self.last_zone!=index and not controlled and self._distance(point,self._zone(index))<=400)))
            if self.phase==2:ops.append(dict(id='suppress',label='运功压毒：70内息降8层',enabled=bool(not controlled and now>=self.next_suppress and self.layers>1 and self.r.store.state.powers[1][0]>=70)))
        zone_text='；'.join(f'{label}({round(self._zone(i)[0]/100)},{round(self._zone(i)[1]/100)})'for i,label in((0,'西区'),(1,'东区')))
        return dict(token=self.token,round=self.round,title='萧四无 · 大悲赋'+('二式'if self.phase<2 else'三式'),
            text=f'黑魂{self.layers}/30层 · 内息{self.r.store.state.powers[1][0]} · 请交替到两区接毒；'+zone_text,operations=ops)

    def _commit_event(self,tag,*,cost=0):
        r=self.r;receipt=f'xiaosiwu:{self.token}:{tag}'
        if receipt in r.context['casts']:raise ValueError('萧四无本轮操作已结算')
        draft=copy.deepcopy(r.store.state)
        if cost:
            cur,maximum=draft.powers[1]
            if cur<cost:raise ValueError('内息不足')
            draft.powers[1]=(cur-cost,maximum)
        draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:];r._commit(draft)
        if cost:r.effect.powers[1]=draft.powers[1]

    def interact(self,operation,token,round_id,command_id):
        view=self.state();r=self.r;now=r.clock()
        if view is None or token!=self.token or type(round_id)is not int or round_id!=self.round:raise ValueError('大悲赋机制轮次已变化')
        if not any(o['id']==operation and o['enabled']for o in view['operations']):raise ValueError('请在正确区域、可操作状态和当前窗口内操作')
        self._commit_event('interaction:'+command_id,cost=70 if operation=='suppress'else 0)
        self.round+=1
        if operation=='reveal':
            self.revealed=True;p=self.clones[self.true_actor]['physical']
            return r._notice(f'鹰眼识真：真身位于约({round(p[0]/100)},{round(p[1]/100)})，限时内集中攻击该萧四无。')
        if operation.startswith('transfer:'):
            self.last_zone=int(operation.split(':')[1]);self.layers=1;self.next_transfer=now+5
            return r._notice('离线接毒完成，黑魂降至1层；下一次须换到另一接毒区。')
        self.layers=max(1,self.layers-8);self.next_suppress=now+3
        return [build_unit_powers(r.mall.actor,powers={1:r.store.state.powers[1]}),*r._notice(f'消耗70内息压毒，现为{self.layers}层。')]

    def _spawn_poll(self):
        r=self.r;now=r.clock()
        if self.pending is None:
            if now<self.retry:return []
            points=[dict(key=f'xiao:{self.token}:{i}',x=p['x'],y=p['y'],layer=self.boss['wire'][3])for i,p in enumerate(self.spec['clone_points'])]
            ticket=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],points,self.boss['wire'][2])
            if ticket:self.pending=dict(ticket=ticket,points=points,deadline=now+3,answer=None)
            else:self.retry=now+1
            return []
        q=self.pending
        if q['answer']is None:q['answer']=r.terrain.take(q['ticket'])
        answer=q['answer']
        if answer is None and now<q['deadline']:return []
        rows={p['key']:p for p in(answer or{}).get('points',())if p.get('ok')}
        if answer is None or answer.get('scene',r.scene)!=r.scene or any(p['key']not in rows or
            (rows[p['key']]['x'],rows[p['key']]['y'],rows[p['key']].get('layer',p['layer']))!=(p['x'],p['y'],p['layer'])or
            not all(type(rows[p['key']].get(k))in(int,float)and math.isfinite(rows[p['key']][k])for k in('wire_z','physical_z'))for p in q['points']):
            self.pending=None;self.retry=now+1;return []
        attrs=self.spec['clone_attributes'];hp=int(attrs['nMAX_HP']);dp=int(attrs['nMAX_DINGLI']);nodes=[];packets=[]
        for i,point in enumerate(q['points']):
            p=rows[point['key']];wire=(p['x'],p['y'],round(p['wire_z']),point['layer']);physical=(p['x'],p['y'],p['physical_z'],point['layer'])
            actor=(2<<48)|int.from_bytes(hashlib.sha256(f'{self.token}:clone:{i}'.encode()).digest()[:6],'big')
            row=dict(boss_id=5,template_id=int(attrs['dwNpcID']),name='萧四无',level=int(attrs['nLevel']),max_hp=hp,skills=[],
                original_definition=dict(attributes=attrs),position=dict(x=wire[0],y=wire[1],z=wire[2],layer=wire[3]))
            n=dict(row=row,actor=actor,hp=(hp,hp),dingli=(min(dp,int(attrs.get('nINIT_DINGLI',dp))),dp),physical=physical,wire=wire,spawn_physical=physical,spawn_wire=wire,
                step=None,aggro=False,phase=0,next_attack=0,skill_ready={},skill_index=0,last_move=now,target_is_boss=False,enemy=True,visible=True,service=False,
                owned_facing_radians=0.,owned_facing_verified=True,owned_facing_origin='server-authored same-model clone')
            packets.extend((build_npc_spawn(NpcSpawn(actor,row['template_id'],*wire[:3],layer=wire[3],name='萧四无',level=row['level'],hp=n['hp'],camp=int(attrs['dwGang']),nature=int(attrs['dwAttitude']))),
                build_unit_powers(actor,hp=n['hp'],dingli=n['dingli'])))
            nodes.append(n)
        draft=copy.deepcopy(r.store.state)
        for n in nodes:draft.travel['instance']['hp'][str(n['actor'])]=list(n['hp'])
        r._commit(draft)
        self.clones={n['actor']:n for n in nodes};r.dungeon_units.update(self.clones)
        self.true_actor=nodes[int(self.token[:8],16)%len(nodes)]['actor'];self.deadline=now+180;self.pending=None;self.round+=1
        self.boss['visible']=False;self.boss['step']=None;r._cancel_walk_query()
        packets.extend(r._interrupt_boss_stage(self.boss,now));packets.append(build_npc_leave(self.boss['actor']))
        return [*packets,*r._notice('大悲赋一式：十个同貌分身出现！180秒内识破并击败真身，超时本轮失败；可用导航鹰眼识真。')]

    def _finish_trial(self):
        r=self.r;b=self.boss;attrs=b['row']['original_definition']['attributes'];wire=b['wire']
        packets=[build_npc_leave(a)for a in self.clones]
        packets.extend((build_npc_spawn(NpcSpawn(b['actor'],b['row']['template_id'],*wire[:3],layer=wire[3],name=b['row']['name'],level=b['row']['level'],instance_id=b['row']['boss_id'],hp=b['hp'],camp=int(attrs['dwGang']),nature=int(attrs['dwAttitude']))),
            build_unit_powers(b['actor'],hp=b['hp'],dingli=b['dingli'])))
        draft=copy.deepcopy(r.store.state)
        for actor in self.clones:draft.travel['instance']['hp'].pop(str(actor),None)
        draft.travel['instance']['dead']=[a for a in draft.travel['instance']['dead']if a not in self.clones]
        receipt=f'xiaosiwu:{self.token}:trial-done';draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:]
        r._commit(draft)
        for actor in self.clones:r.dungeon_units.pop(actor)
        self.clones={};self.trial_done=True;b['visible']=True;b['next_attack']=r.clock()+2;self.round+=1
        r.emit('dungeon_xiaosiwu_trial_done',instance=r.instance,receipt=receipt)
        return [*packets,*r._notice('真身已被击破，分身消散；继续压至60%进入传毒。')]

    def poll(self):
        if not self.active()or not self.boss['aggro']:return []
        r=self.r;now=r.clock();sample=r._sample()
        if sample is None:return []
        if self.started is None:self.started=now
        if not self.trial_done:
            if not self.clones:return self._spawn_poll()
            if self.clones[self.true_actor]['hp'][0]<=0:return self._finish_trial()
            if now>=self.deadline:
                from native_dungeon_failure import fail
                return fail(self,'大悲赋分身限时失败')
            return []
        packets=[];hp,maximum=self.boss['hp']
        if self.phase==0 and hp*100<=maximum*60:
            self._commit_event('phase2');self.phase=1;self.layers=0;self.next_tick=now+1;self.round+=1
            packets.extend(r._notice('大悲赋二式：黑魂开始累积，基础每秒900伤害；交替去东西两区接毒。'))
        if self.phase==1 and self.phase2_ticks and hp*100<=maximum*30:
            self._commit_event('phase3');self.phase=2;self.next_tick=now+1;self.round+=1
            packets.extend(r._notice('大悲赋三式：每秒增加3层，30层爆炸！交替接毒或消耗70内息压下8层，保持20层以下。'))
        if self.phase in(1,2)and now>=self.next_tick:
            layers=min(30,self.layers+(3 if self.phase==2 else 1));explosion=layers>=30
            damage=min(2**31-1,r.store.state.powers[0][1]*6//5)if explosion else 900+150*(layers-1)
            hit=XiaoHit(self,self.serial,(self.boss['actor'],),tuple(sample[0]),damage,skill_id=self.spec['explosion'if explosion else'poison'],
                before_layers=self.layers,after_layers=layers,mode='explosion'if explosion else'poison',due=self.next_tick)
            result=r._attack(sample[0],environment=hit)
            if explosion and hit.receipt in r.context['casts']:
                packets.append(build_cast_visual_probe(self.spec['explosion'],self.boss['actor'],r.flow,routine=0x101))
                packets.extend(r._notice('黑魂达到30层，爆炸已结算；存活时余毒回落至10层。'))
            packets.extend(result)
        return packets


def attack_options(mid,bid,options):
    if mid!=10353 or bid!=5:return options
    return [o for o in options if o['skill_id']in(77200,77213,77218,77220,77224,77230)]
