"""陈烽/张琨：原实体及招式载体，文档减伤与离线喂酒/跳舞交互。"""
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math,uuid
from npc_protocol import NpcSpawn,build_npc_spawn
from native_dungeon_packets import build_unit_powers,build_npc_move,build_npc_walk_speed,build_npc_stop
from skill_protocol import build_cast_visual_probe
from native_dungeon_hazard import HazardHit

MAPS=frozenset((10352,10353))


class ChenfengStomp(HazardHit):
    @property
    def receipt(self):return f'chenfeng:{self.controller.token}:stomp:{self.controller.stomp_round}'

    def validate(self):
        c=self.controller;r=c.r
        if r.document_mechanics is not c or not c.active()or c.serial!=self.serial:
            raise ValueError('陈烽捶地来源已变化')
        if not c.stomp_due or r.clock()<c.stomp_due or c._distance(self.position,c.boss)>c.spec['stomp_radius']:
            raise ValueError('陈烽捶地时机或范围已变化')

    def quote(self,defender,*,incoming,incoming_modifiers=None):
        plan=super().quote(defender,incoming=incoming,incoming_modifiers=incoming_modifiers)
        plan['document_attack_fallback']='陈烽普通招式原动作/伤害作为离线圆形捶地载体；非原捶地身份确证'
        return plan

    def committed(self):
        c=self.controller
        if self.receipt not in c.r.context['casts']:raise ValueError('陈烽捶地尚未提交')
        c.serial+=1;c._finish_stomp()


@lru_cache(maxsize=1)
def resources():
    data=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/chenfeng.json').read_text(encoding='utf8'))
    if data['schema']!='offline-document-chenfeng-v1':raise ValueError('陈烽机制数据版本不符')
    return data


class Chenfeng:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.unit=None;self.pending=None;self.retry=0
        self.token=uuid.uuid4().hex;self.round=0;self.actor=(2<<48)|int.from_bytes(hashlib.sha256(('zhangkun:'+self.token).encode()).digest()[:6],'big')
        self.spec=resources()['encounters'][str(runtime.context['map_id'])]
        self.stacks=3;self.started=None;self.next_ask=0;self.ask_until=0;self.wine_count=0;self.alcohol=0
        self.drunk_until=0;self.stomp_due=0;self.stomp_round=0;self.dance=None;self.next_alcohol=0;self.taunt_until=0
        self.serial=1;self.next_damage=0;self.action_ready={};self.last_unit_hp=None
        self.seen={key:id(cast)for key,cast in runtime.casts.items()if cast['charged']and cast['accepted']}

    def active(self):
        r=self.r
        return r.active()and r.boss is self.boss and self.boss['hp'][0]>0 and r.store.state.powers[0][0]>0

    def cleanup(self):
        self.pending=None;self.dance=None;self.stacks=0;self.alcohol=0;self.ask_until=0;self.stomp_due=0
        return []

    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):return None
    def block(self,job,position,plan):return None

    def _distance(self,point,node):
        return math.dist(point[:3],node['physical'][:3])if point[3]==node['physical'][3]else math.inf

    def project(self,combatant):
        if not self.active()or any(s.startswith('chenfeng-document:')for s in combatant.adapter_notes):return combatant
        n=self.unit;stats=combatant.stats;reduction=1.
        if n is not None and n['hp'][0]>0 and self.stacks:
            if combatant.actor_id==n['actor']or combatant.actor_id==self.boss['actor']and self._distance(self.boss['physical'],n)<=500:
                reduction=(10-3*self.stacks)/10
        if combatant.actor_id==self.boss['actor']and self.r.context['map_id']==10353:
            factor=1+self.alcohol*.1
            stats=replace(stats,external_attack=tuple(min(2**31-1,v*factor)for v in stats.external_attack),
                internal_attack=tuple(min(2**31-1,v*factor)for v in stats.internal_attack))
        if stats==combatant.stats and reduction==1:return combatant
        return replace(combatant,stats=stats,hp_damage_multiplier=combatant.hp_damage_multiplier*reduction,
            adapter_notes=(*combatant.adapter_notes,f'chenfeng-document:armor={self.stacks};alcohol={self.alcohol};30% additive per armor layer'))

    def state(self):
        if not self.active()or self.started is None:return None
        now=self.r.clock();sample=self.r._sample();point=sample[0]if sample else None;n=self.unit
        near=point is not None and self._distance(point,self.boss)<=600
        ready=lambda name:now>=self.action_ready.get(name,0)
        ops=[dict(id='wine',label='递酒（离线酒壶）',enabled=near and now<self.ask_until and ready('wine')),
             dict(id='taunt',label='引开张琨',enabled=bool(n and n['hp'][0]>0 and point and self._distance(point,n)<=600 and ready('taunt')))]
        if self.r.context['map_id']==10353:
            ops.append(dict(id='dance',label='在陈烽面前跳舞4秒',enabled=near and self.dance is None and self.alcohol>0 and ready('dance')))
        return dict(token=self.token,round=self.round,title='陈烽 · 讨酒与破防',
            text=f'张琨减伤 {self.stacks*30}% · 已递酒 {self.wine_count}/3 · 醉意 {self.alcohol}层'+
                (f' · 讨酒剩余 {max(0,math.ceil(self.ask_until-now))}秒'if now<self.ask_until else '')+
                (' · 正在跳舞，请保持站位'if self.dance else ''),operations=ops)

    def _receipt(self,tag):
        r=self.r;draft=copy.deepcopy(r.store.state);receipt=f'chenfeng:{self.token}:{tag}'
        if receipt in r.context['casts']:raise ValueError('本轮交互已经结算')
        draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:]
        r._commit(draft)

    def _front(self,point):
        b=self.boss;angle=b['owned_facing_radians']
        return(self._distance(point,b)<=600 and
            (point[0]-b['physical'][0])*math.cos(angle)+(point[1]-b['physical'][1])*math.sin(angle)>=0)

    def interact(self,operation,token,round_id,command_id):
        r=self.r;now=r.clock()
        if not self.active()or token!=self.token or type(round_id)is not int or round_id!=self.round:raise ValueError('当前首领或机制轮次已变化')
        view=self.state();op=next((o for o in view['operations']if o['id']==operation),None)if view else None
        if op is None or not op['enabled']:raise ValueError('请靠近对应首领，并在提示窗口内操作')
        point=r._sample()[0]
        if operation=='dance'and not self._front(point):raise ValueError('需要站在陈烽面前跳舞')
        self._receipt('interaction:'+command_id)
        self.round+=1
        if operation=='wine':return self._wine(now)
        if operation=='taunt':
            self.taunt_until=now+12;self.action_ready['taunt']=now+3
            return r._notice('张琨正被你引开，12秒内跟随你的站位；捶地前将他引回陈烽身边。')
        self.dance=dict(start=now,end=now+4,point=point,hp=r.store.state.powers[0][0],id=command_id)
        self.action_ready['dance']=now+4
        return r._notice('开始分摊醉意：在陈烽面前保持4秒，移动、受伤或施法会中断。')

    def _wine(self,now):
        r=self.r;self.wine_count+=1;self.alcohol=min(30,self.alcohol+1);self.ask_until=0;self.next_ask=now+12;self.action_ready['wine']=now+1
        out=r._notice(f'陈烽饮酒，当前已应答{self.wine_count}/3次。')
        if self.wine_count>=3:
            self.wine_count=0;self.drunk_until=now+10;self.stomp_due=now+2;self.stomp_round+=1;self.next_ask=now+15
            b=self.boss;step=b['step']
            if step is not None:
                ratio=max(0,min(1,(now-step['begin'])/(step['end_at']-step['begin'])))
                b['physical']=tuple(step['start'][i]+ratio*(step['end'][i]-step['start'][i])for i in range(3))+(step['start'][3],)
                b['wire']=tuple(round(b['wire'][i]+ratio*(step['wire_end'][i]-b['wire'][i]))for i in range(3))+(b['wire'][3],)
            b['step']=None;r._cancel_walk_query();out.extend(r._interrupt_boss_stage(b,now))
            out.append(build_npc_stop(r.boss['actor'],tuple(round(v)for v in r.boss['wire']),r.boss['owned_facing_radians']))
            out.append(build_cast_visual_probe(self.spec['stomp_skill'],r.boss['actor'],(r.flow+1)&65535,routine=0x21))
            out.extend(r._notice('陈烽烂醉，2秒后捶地！将张琨引到陈烽身边。'))
        return out

    def accepted(self,key,cast):
        if not self.active()or not cast['charged']or not cast['accepted']or self.seen.get(key)==id(cast):return []
        packets=[]
        if self.r.c.profile['id']==3 and key[0]==13110001 and self.r.clock()<self.ask_until:
            sample=self.r._sample()
            if sample and self._distance(sample[0],self.boss)<=600:
                self._receipt(f'paid-wine:{key[0]}:{key[1]}:{cast.get("created",0)}');self.round+=1;packets.extend(self._wine(self.r.clock()))
                from native_skill_cooldowns import binding
                self.next_ask=max(self.next_ask,self.r.cooldowns.get(binding(13110001)['cd_id'],0))
        self.seen[key]=id(cast)
        while len(self.seen)>256:del self.seen[next(iter(self.seen))]
        if self.dance is not None:self.dance=None;self.round+=1;packets.extend(self.r._notice('施法中断了跳舞。'))
        return packets

    def contacts(self,point):
        n=self.unit
        return(n['actor'],)if n is not None and n['hp'][0]>0 and self._distance(point,n)<=320 else()

    def _spawn(self,p):
        r=self.r;attrs=self.spec['attributes'];template=int(attrs['dwNpcID']);hp=int(attrs['nMAX_HP']);dp=int(attrs['nMAX_DINGLI'])
        wire=(round(p['x']),round(p['y']),round(p['wire_z']),self.boss['wire'][3]);physical=(p['x'],p['y'],p['physical_z'],wire[3])
        row=dict(boss_id=1,template_id=template,name='张琨',level=int(attrs['nLevel']),max_hp=hp,skills=[],
            original_definition=dict(attributes=attrs),position=dict(x=wire[0],y=wire[1],z=wire[2],layer=wire[3]))
        n=dict(row=row,actor=self.actor,hp=(hp,hp),dingli=(min(dp,int(attrs.get('nINIT_DINGLI',dp))),dp),
            physical=physical,wire=wire,spawn_physical=physical,spawn_wire=wire,step=None,aggro=True,phase=0,next_attack=0,
            skill_ready={},skill_index=0,last_move=r.clock(),target_is_boss=False,enemy=True,visible=True,service=False,
            owned_facing_radians=0.,owned_facing_verified=True,owned_facing_origin='server-authored auxiliary spawn')
        packet=build_npc_spawn(NpcSpawn(self.actor,template,*wire[:3],layer=wire[3],name='张琨',level=row['level'],
            hp=n['hp'],camp=int(attrs['dwGang']),nature=int(attrs['dwAttitude'])))
        draft=copy.deepcopy(r.store.state);draft.travel['instance']['hp'][str(self.actor)]=list(n['hp']);r._commit(draft)
        self.unit=n;r.dungeon_units[self.actor]=n;self.last_unit_hp=hp
        return [packet,build_unit_powers(self.actor,hp=n['hp'],dingli=n['dingli']),
            *r._notice('张琨携三层不动如山参战：靠近陈烽时共享90%减伤。离线导航现可递酒、引怪及跳舞。')]

    def _finish_stomp(self):
        r=self.r;n=self.unit;now=r.clock()
        self.stomp_due=0;self.round+=1
        broken=n is not None and n['hp'][0]>0 and self._distance(self.boss['physical'],n)<=self.spec['stomp_radius']
        if broken:self.stacks=0
        r.emit('dungeon_chenfeng_stomp',instance=r.instance,round=self.stomp_round,armor_broken=broken)
        r.boss['next_attack']=now+1.5

    def _stomp(self,point):
        r=self.r;skill=self.spec['stomp_skill']
        if self._distance(point,self.boss)<=self.spec['stomp_radius']:
            hit=ChenfengStomp(self,self.serial,(self.boss['actor'],),tuple(point),0,skill_id=skill,source_actor=self.boss['actor'],ordinary_skill=skill)
            packets=r._attack(point,environment=hit)
            if self.stomp_due:return packets
        else:
            packet=build_cast_visual_probe(skill,self.boss['actor'],(r.flow+1)&65535,routine=0x101)
            self._receipt('stomp:'+str(self.stomp_round));self._finish_stomp();packets=[packet]
        return [*packets,*r._notice('捶地命中张琨，不动如山全部破除！'if self.stacks==0 else'捶地未碰到张琨；须重新喂酒并将他引回范围内。')]

    def poll(self):
        if not self.active()or not self.boss['aggro']:return []
        r=self.r;now=r.clock();sample=r._sample()
        if sample is None:return []
        point=sample[0];packets=[]
        if self.started is None:
            self.started=now;self.next_ask=now+5;self.next_alcohol=now+10
        n=self.unit;entry=getattr(r.c.active[0],'entry_skills',None)
        from native_zhenwu_visual_resources import npc_shangshan_move_until
        controlled=n is not None and entry is not None and entry.controlled(n['actor'],include_npc_suppression=False)
        movement_locked=n is not None and (controlled or now<npc_shangshan_move_until(n))
        if n is not None and n['step']is not None and not movement_locked:
            s=n['step'];ratio=max(0,min(1,(now-s['begin'])/(s['end_at']-s['begin'])))
            n['physical']=tuple(s['start'][i]+ratio*(s['end'][i]-s['start'][i])for i in range(3))+(n['physical'][3],)
            if ratio==1:n['wire']=s['wire_end'];n['step']=None
        if self.pending:
            q=self.pending;answer=r.terrain.take(q['id'])
            if answer is not None or now>=q['deadline']:
                self.pending=None;self.retry=now+.25
                p=next((p for p in(answer or{}).get('points',())if p.get('ok')and p['key']==q['key']),None)
                if p is not None and answer.get('scene',r.scene)==r.scene and(p['x'],p['y'])==q['xy']:
                    if q['kind']=='spawn':packets.extend(self._spawn(p));n=self.unit
                    elif n['hp'][0]>0 and n['step']is None and not movement_locked:
                        end=(p['x'],p['y'],p['physical_z'],n['wire'][3]);wire=(round(p['x']),round(p['y']),round(p['wire_z']),n['wire'][3])
                        distance=math.dist(n['physical'][:2],end[:2]);speed=int(n['row']['original_definition']['attributes']['nBattleSpeed'])
                        if distance>1 and wire!=n['wire']:
                            angle=math.atan2(end[1]-n['physical'][1],end[0]-n['physical'][0])
                            packets.extend((build_npc_walk_speed(n['actor'],speed),build_npc_move(n['actor'],n['wire'],wire,angle,speed=speed)))
                            n['step']=dict(start=n['physical'],end=end,wire_end=wire,begin=now,end_at=now+distance/speed)
        if packets:return packets
        if n is None:
            if not self.pending and now>=self.retry:self._ground('spawn',self.boss['physical'][0]+300,self.boss['physical'][1],self.boss['wire'])
            return packets
        if n['hp'][0]<self.last_unit_hp:self.taunt_until=now+12
        self.last_unit_hp=n['hp'][0]
        if self.ask_until and now>=self.ask_until:
            self.ask_until=0;self.wine_count=0;self.next_ask=now+12;self.round+=1
            packets.extend(r._notice('讨酒无人回应，连续饮酒次数重置。'))
        if now>=self.next_ask and not self.ask_until and not self.stomp_due:
            self.ask_until=now+8;self.round+=1;packets.extend(r._notice('陈烽讨酒！8秒内靠近递酒，丐帮也可使用醉饮江河回应。'))
        if packets:return packets
        if self.stomp_due and now>=self.stomp_due:packets.extend(self._stomp(point))
        if packets or not self.active():return packets
        if self.r.context['map_id']==10353 and now>=self.next_alcohol:
            count=int((now-self.next_alcohol)//10)+1;self.next_alcohol+=10*count;self.alcohol=min(30,self.alcohol+count)
        elif self.r.context['map_id']==10352 and now>=self.next_alcohol:
            self.next_alcohol=now+10;self.alcohol=max(0,self.alcohol-1)
        if self.dance is not None:
            dance=self.dance
            if not self._front(point)or math.dist(point[:3],dance['point'][:3])>100 or r.store.state.powers[0][0]<dance['hp']:
                self.dance=None;self.round+=1;packets.extend(r._notice('离开正面站位、移动或受伤，中断了跳舞。'))
            elif now>=dance['end']:
                self._receipt('dance:'+dance['id']);self.alcohol=max(0,self.alcohol-2);self.dance=None;self.round+=1
                packets.extend(r._notice('跳舞完成，分担2层醉意。'))
        if packets or n['hp'][0]<=0:return packets
        if controlled:return packets
        if self.contacts(point)and now>=self.next_damage:
            hit=HazardHit(self,self.serial,(n['actor'],),tuple(point),0,skill_id=62105,source_actor=n['actor'],ordinary_skill=62105,interval=2)
            packets.extend(r._attack(point,environment=hit))
        follow=point if now<self.taunt_until else self.boss['physical']
        if now>=npc_shangshan_move_until(n) and n['step']is None and not self.pending and now>=self.retry and follow[3]==n['physical'][3]:
            dx,dy=follow[0]-n['physical'][0],follow[1]-n['physical'][1];distance=math.hypot(dx,dy);length=min(300,max(0,distance-250))
            if length>1:self._ground('move',n['physical'][0]+dx*length/distance,n['physical'][1]+dy*length/distance,n['wire'])
        return packets

    def _ground(self,kind,x,y,wire):
        r=self.r;key=f'chenfeng:{self.actor}:{kind}';x,y=round(x),round(y)
        ticket=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],[dict(key=key,x=x,y=y,layer=wire[3])],wire[2])
        if ticket:self.pending=dict(id=ticket,key=key,kind=kind,xy=(x,y),deadline=r.clock()+3)
        else:self.retry=r.clock()+1
