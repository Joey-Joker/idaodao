"""杜云松冰火：原三圈/接招/冰冻来源，文档火种与单人离线调度。"""
from dataclasses import dataclass,replace
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math,uuid
from native_dungeon_hazard import HazardHit
from native_dungeon_damage import quote_npc_attack,POLICY
from native_dungeon_packets import build_npc_stop
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from native_buff_protocol import build_buff_add
from native_zhenwu_visual_resources import npc_shangshan_cast_until
from skill_protocol import build_cast_visual_probe

MAPS=frozenset((10352,10353))


@lru_cache(maxsize=1)
def resources():
    data=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/duyunsong.json').read_text(encoding='utf8'))
    if data['schema']!='offline-document-duyunsong-v1':raise ValueError('杜云松机制数据版本不符')
    return data


@dataclass(frozen=True)
class DuyunsongHit(HazardHit):
    kind:str='wave'

    @property
    def receipt(self):return f'duyunsong:{self.controller.token}:{self.kind}:{self.serial}'

    def validate(self):
        m=self.controller;r=m.r
        if r.document_mechanics is not m or not m.active()or m.serial!=self.serial:raise ValueError('杜云松事件来源已变化')
        if self.kind=='fire':
            if m.contacts(self.position)!=self.actors:raise ValueError('火圈接触位置已变化')
        elif (self.kind!=m.mode or r.clock()<m.due or not m.inside_event(self.position)
              or r.clock()<npc_shangshan_cast_until(m.boss)):raise ValueError('杜云松事件受限或时机范围已变化')

    def quote(self,defender,*,incoming,incoming_modifiers=None):
        self.validate();m=self.controller;r=m.r
        if self.kind in('fire','pull','freeze'):
            plan=HazardHit.quote(replace(self,ordinary_skill=0),defender,incoming=incoming,incoming_modifiers=None)
            plan['notes']=['文档火种持续伤害/控制事件的离线数值；保留本次真实NPC和技能身份。']
            if self.kind in('pull','freeze'):
                plan['environmental']=False
                if incoming_modifiers is not None:
                    from native_career_damage_modifiers import validate_incoming_quote
                    validate_incoming_quote(incoming_modifiers,self.skill_id,r._npc(),defender)
                block=incoming_modifiers.block_chance_override if incoming_modifiers is not None else 0.
                plan['hits'][0].update(block_chance=block,blocked=block>=1)
            return plan
        plan=quote_npc_attack(self.skill_id,r._npc(),defender,policy=POLICY,rng=r.rng,
            catalog_data=r._npc_data(),aggregate_combo=False,incoming=incoming,incoming_modifiers=incoming_modifiers)
        plan.update(environmental=False,document_receipt=self.receipt,hazard_actors=self.actors)
        return plan

    def committed(self):
        m=self.controller
        if self.receipt not in m.r.context['casts']:raise ValueError('杜云松事件尚未提交')
        m.serial+=1
        if self.kind=='fire':m.next_damage=m.r.clock()+1
        else:m.event_done=True


class Duyunsong:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.spec=resources()['encounters'][str(runtime.context['map_id'])]
        self.token=uuid.uuid4().hex;self.round=0;self.serial=1;self.started=None;self.mode='wait';self.due=0
        self.wave=0;self.fan_index=0;self.parries=0;self.element='fire';self.fires={};self.next_damage=0;self.event_done=False
        self.drop=None;self.pending=None;self.retry=0;self.failed=False;self.next_guard=0
        self.seen={key:id(cast)for key,cast in runtime.casts.items()if cast['charged']and cast['accepted']}
        self.last_burn_second=5
        self.direction=0.;self.next_freeze=0;self.next_visual=0;self.visual_flow=0
        self.windup=0;self.resume_cast=None;self.warning=None
        self.boss.setdefault('attack_facts',{}).update({str(self.spec[k]):dict(attack_has_control=True)for k in('pull','freeze')})

    def active(self):
        r=self.r
        return r.active()and r.boss is self.boss and self.boss['hp'][0]>0 and r.store.state.powers[0][0]>0

    def _cancel_warning(self):
        warning,self.warning=self.warning,None
        if warning is None:return []
        skill,flow,direction=warning
        return [build_cast_visual_probe(skill,self.boss['actor'],flow,routine=0x200,caster_direction=direction)]

    def cleanup(self):
        packets=self._cancel_warning()+[build_npc_leave(a)for a in self.fires];self.fires={};self.pending=None;self.drop=None
        self.mode='wait';self.due=0;self.resume_cast=None
        return packets

    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):return None
    def block(self,job,position,plan):return None

    def _distance(self,point):
        b=self.boss['physical']
        return math.dist(point[:3],b[:3])if point[3]==b[3]else math.inf

    def _receipt(self,label):
        r=self.r;receipt=f'duyunsong:{self.token}:{label}'
        if receipt in r.context['casts']:raise ValueError('杜云松本轮事件已结算')
        draft=copy.deepcopy(r.store.state);draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:]
        r._commit(draft)

    def state(self):
        if not self.active()or self.started is None:return None
        sample=self.r._sample();point=sample[0]if sample else None;now=self.r.clock()
        return dict(token=self.token,round=self.round,title='杜云松 · 冰火与接招',
            text=f'{"火"if self.element=="fire"else"冰"}阶段 · 已接招{self.parries}/2 · 场上永久火圈{len(self.fires)}处 · '+
                {'wave':'燃尘为火','parry':'无痕接招','burn':'火种落地','pull':'吸力','blast':'近身爆炸','freeze':'凝血成冰','fan':'冰后扇形','wait':'下一轮'}[self.mode]+
                f'：{max(0,math.ceil(self.due-now))}秒',
            operations=[dict(id='parry',label='借剑接招（离线单人）',enabled=bool(point and self.mode=='parry'and now<self.due and now>=npc_shangshan_cast_until(self.boss)and self._distance(point)<=500))])

    def interact(self,operation,token,round_id,command_id):
        view=self.state()
        if view is None or token!=self.token or type(round_id)is not int or round_id!=self.round:raise ValueError('杜云松机制轮次已变化')
        if operation!='parry'or not view['operations'][0]['enabled']:raise ValueError('接招窗口内须在杜云松5米内')
        self._receipt('borrowed-parry:'+command_id)
        return self._parried()

    def accepted(self,key,cast):
        if not self.active()or not cast['charged']or not cast['accepted']or self.seen.get(key)==id(cast):return []
        packets=[];sample=self.r._sample()
        if(self.r.c.profile['id']==1 and key[0]==16102001 and self.mode=='parry'and self.r.clock()<self.due
                and self.r.clock()>=npc_shangshan_cast_until(self.boss)and sample and self._distance(sample[0])<=500):
            self._receipt(f'paid-parry:{key}:{cast.get("created",0)}')
            from native_skill_cooldowns import binding
            self.next_guard=self.r.cooldowns.get(binding(16102001)['cd_id'],0)
            packets.extend(self._parried())
        self.seen[key]=id(cast)
        while len(self.seen)>256:del self.seen[next(iter(self.seen))]
        return packets

    def _parried(self):
        self.parries+=1;self.next_guard=max(self.next_guard,self.r.clock()+40)
        return [*self._cancel_warning(),*self.r._notice('无痕接招成功；火种点名，5秒后在你当时的位置留下永久火圈，请去场地边缘。'),*self._open('burn',5)]

    def _skill(self):
        if self.mode=='wave':return self.spec['waves'][self.wave]['skill']
        if self.mode=='fan':return self.spec['fan_children'][self.fan_index]
        return self.spec[self.mode]

    def _open(self,mode,delay):
        r=self.r;b=self.boss;now=r.clock();self.warning=None
        if mode not in ('wait','burn')and now<npc_shangshan_cast_until(b):
            self.mode='wait';self.due=now;self.resume_cast=(mode,delay);self.round+=1
            return []
        self.resume_cast=None;self.windup=delay
        self.mode=mode;self.due=now+delay;self.round+=1;self.event_done=False
        if mode=='burn':self.last_burn_second=5
        if mode in('wait','burn'):return []
        packets=r._interrupt_boss_stage(b,r.clock());r._cancel_walk_query()
        step=b['step']
        if step is not None:
            ratio=max(0,min(1,(r.clock()-step['begin'])/(step['end_at']-step['begin'])))
            b['physical']=tuple(step['start'][i]+ratio*(step['end'][i]-step['start'][i])for i in range(3))+(step['start'][3],)
            b['wire']=tuple(round(b['wire'][i]+ratio*(step['wire_end'][i]-b['wire'][i]))for i in range(3))+(b['wire'][3],)
        b['step']=None
        sample=r._sample()
        if sample:self.direction=math.atan2(sample[0][1]-b['physical'][1],sample[0][0]-b['physical'][0])
        packets.append(build_npc_stop(b['actor'],tuple(round(v)for v in b['wire']),b['owned_facing_radians']))
        self.warning=(self._skill(),(r.flow+1)&65535,self.direction)
        packets.append(build_cast_visual_probe(self.warning[0],b['actor'],self.warning[1],routine=0x21,caster_direction=self.direction))
        labels={'wave':f'燃尘为火，第{self.wave+1}圈！跳跃或离开当前环带。','parry':'太白，敢不敢接老夫此招！4秒内在5米内开无痕，单人也可用导航借剑。',
            'pull':'吸力将至！可用解控脱离；随后离开杜云松身边。','blast':'吸力结束，近身爆炸！','freeze':'聚霜为雪，凝血成冰！留解控应对。','fan':'冰后扇形即将落下，解控并走出正面。'}
        return [*packets,*r._notice(labels[mode])]

    def contacts(self,point):
        return tuple(sorted(a for a,p in self.fires.items()if p['physical'][3]==point[3]
            and abs(p['physical'][2]-point[2])<=300 and math.dist(p['physical'][:2],point[:2])<=700))

    def inside_event(self,point):
        if self.mode in('pull','freeze'):return self._distance(point)<=10000
        if self.mode=='wave':
            w=self.spec['waves'][self.wave];b=self.boss['physical'];d=math.dist(point[:2],b[:2])
            if point[3]!=b[3]or abs(point[2]-b[2])>100 or not w['inner']<=d<=w['radius']:return False
            from native_air_fact import project
            sample=self.r.entry_sample(self.r.scene,self.r.mall.actor,self.r.context['map_id'])
            if sample and project(dict(scope=(self.r.mall.actor,self.r.context['map_id'],self.r.scene,self.r.instance)),sample).get('original_native_is_air')is True:return False
            return True
        if self.mode=='blast':return self._distance(point)<=1000
        if self.mode=='fan':
            from native_all_dungeon_attacks import inside_windup
            return inside_windup(self._skill(),self.boss['physical'],point,self.direction)
        return False

    def _advance(self):
        if self.mode=='wave':
            if self.wave<2:self.wave+=1;return self._open('wave',2)
            return self._open('parry',4)
        if self.mode=='pull':return self._open('blast',2)
        if self.mode=='blast':
            if self.parries>=2:
                self.element='ice';self.next_freeze=self.r.clock()+3
                return self._open('freeze',3)
            self.wave=0;return self._open('wait',max(8,self.next_guard-self.r.clock()-5))
        if self.mode=='freeze':
            self.next_freeze=self.r.clock()+30;self.fan_index=0
            return self._open('fan',2)
        if self.mode=='fan'and self.fan_index<len(self.spec['fan_children'])-1:
            from native_all_dungeon_attacks import windup
            self.fan_index+=1
            return self._open('fan',max(.35,windup(self._skill())/1000))
        return self._open('wait',max(0,self.next_freeze-self.r.clock()-1))

    def _impact(self,point):
        r=self.r;packets=[]
        if not self.event_done:
            skill=self._skill()
            if self.inside_event(point):
                hit=DuyunsongHit(self,self.serial,(self.boss['actor'],),tuple(point),0,
                    skill_id=skill,source_actor=self.boss['actor'],ordinary_skill=skill,kind=self.mode)
                packets.extend(r._attack(point,environment=hit))
                if not self.event_done:return packets
            else:
                packet=build_cast_visual_probe(skill,self.boss['actor'],(r.flow+1)&65535,routine=0x101,caster_direction=self.direction)
                self._receipt('miss:'+str(self.serial));self.serial+=1;self.event_done=True;packets.append(packet)
        if self.active():packets.extend(self._advance())
        return packets

    def _drop_fire(self,point,wire):
        r=self.r;now=r.clock()
        if self.drop is None:self.drop=dict(point=tuple(point),wire=tuple(wire),actor=(2<<48)|int.from_bytes(hashlib.sha256(f'{self.token}:{self.serial}'.encode()).digest()[:6],'big'))
        drop=self.drop
        if self.pending is None:
            if now<self.retry:return []
            key=f'duyunsong-fire:{drop["actor"]}';p=drop['point']
            ticket=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],[dict(key=key,x=round(p[0]),y=round(p[1]),layer=p[3])],drop['wire'][2])
            if ticket:self.pending=dict(ticket=ticket,key=key,deadline=now+3,answer=None)
            else:self.retry=now+1
            return []
        q=self.pending
        if q['answer']is None:q['answer']=r.terrain.take(q['ticket'])
        answer=q['answer']
        if answer is None and now<q['deadline']:return []
        p=next((p for p in(answer or{}).get('points',())if p.get('ok')and p['key']==q['key']),None)
        if p is None or answer.get('scene',r.scene)!=r.scene or(p['x'],p['y'])!=(round(drop['point'][0]),round(drop['point'][1])):
            self.pending=None;self.retry=now+1;return []
        attrs=self.spec['fire_attributes'];actor=drop['actor'];wire=(round(p['x']),round(p['y']),round(p['wire_z']),drop['point'][3])
        packets=[build_npc_spawn(NpcSpawn(actor,int(attrs['dwNpcID']),*wire[:3],layer=wire[3],name='烈焰火圈（离线持续）',
            camp=int(attrs['dwGang']),nature=int(attrs['dwAttitude']),level=int(attrs['nLevel'])))]
        packets.append(build_buff_add(actor,120223,actor,1,0,run_forever=True))
        packets.append(build_cast_visual_probe(self.spec['waves'][0]['skill'],actor,0,routine=0x101))
        self._receipt('fire-spawn:'+str(actor))
        self.fires[actor]=dict(physical=(p['x'],p['y'],p['physical_z'],wire[3]),wire=wire)
        self.pending=None;self.drop=None;self.serial+=1
        return [*packets,*self._open('pull',1)]

    def poll(self):
        if not self.active()or not self.boss['aggro']:return []
        r=self.r;now=r.clock();sample=r._sample()
        if sample is None:return []
        point,wire=sample;packets=[]
        if self.started is None:self.started=now;packets.extend(self._open('wave',3))
        if self.mode not in ('wait','burn')and now<npc_shangshan_cast_until(self.boss):
            skill=self._skill();ground=r.document_control.ground
            self._receipt(f'cast-cancel:{self.round}')
            if self.mode=='pull'and ground and ground['key']==(r.instance,id(self.boss),skill,r.flow):
                r.document_control.ground=None
            self.resume_cast=(self.mode,self.windup)
            self.mode='wait';self.due=now;self.round+=1
            return self._cancel_warning()
        if self.mode=='parry'and now>=self.due:
            from native_dungeon_failure import fail
            return [*packets,*fail(self,'无痕接招失败')]
        if self.mode=='burn'and now<self.due:
            remaining=math.ceil(self.due-now)
            if remaining<self.last_burn_second:
                self.last_burn_second=remaining;packets.extend(r._notice(f'烈焰火种：{remaining}秒后落在你当时的脚下。'))
        if self.fires and now>=self.next_visual:
            self.visual_flow=(self.visual_flow+1)&65535
            packets.extend(build_cast_visual_probe(self.spec['waves'][0]['skill'],actor,self.visual_flow,routine=0x101)for actor in self.fires)
            self.next_visual=now+2
        contacts=self.contacts(point)
        if contacts and now>=self.next_damage and not(self.mode=='pull'and r.document_control.ground):
            damage=min(2**31-1,max(1,r.store.state.powers[0][1]//10)*len(contacts))
            hit=DuyunsongHit(self,self.serial,contacts,tuple(point),damage,skill_id=self.spec['burn'],kind='fire')
            packets.extend(r._attack(point,environment=hit))
        if packets or not self.active()or now<self.due:return packets
        if self.mode=='burn':return [*packets,*self._drop_fire(point,wire)]
        if self.mode=='wait':
            if now<npc_shangshan_cast_until(self.boss):return packets
            mode,delay=self.resume_cast or ('wave'if self.element=='fire'else'freeze',1)
            return [*packets,*self._open(mode,delay)]
        return [*packets,*self._impact(point)]


def attack_options(mid,bid,options):
    if mid not in MAPS or bid!=2:return options
    basic={78010,78011,78151,78152}if mid==10352 else{83001,83002,83101,83102,83221,83222}
    return [o for o in options if o['skill_id']in basic]
