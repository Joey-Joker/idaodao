"""慕容英六剑、合璧、四轮剑雨和剑位判定；单人交互另列离线规则。"""
from dataclasses import dataclass,replace
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math,uuid
from native_dungeon_hazard import HazardHit
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from native_dungeon_packets import build_unit_powers,build_npc_stop
from native_zhenwu_visual_resources import npc_shangshan_cast_until
from skill_protocol import build_cast_visual_probe

MAPS=frozenset((10352,10353))


@lru_cache(maxsize=1)
def resources():
    data=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/murongying.json').read_text(encoding='utf8'))
    if data['schema']!='offline-document-murongying-v1':raise ValueError('慕容英机制版本不符')
    return data


@dataclass(frozen=True)
class MurongHit(HazardHit):
    kind:str='rain'

    @property
    def receipt(self):return f'murongying:{self.controller.token}:{self.kind}:{self.serial}'

    def validate(self):
        m=self.controller
        if m.r.document_mechanics is not m or not m.active()or m.serial!=self.serial:raise ValueError('慕容英事件来源已变化')
        if m.r.clock()<npc_shangshan_cast_until(m.boss):raise ValueError('慕容英来袭处于出招限制')
        if self.kind=='rain'and(m.mode!='rain'or m.r.clock()<m.due or not m.rain_inside(self.position)):raise ValueError('剑雨落点或时机已变化')
        if self.kind=='confusion'and not m.wrong_pull:raise ValueError('紊乱来源已失效')

    def quote(self,defender,*,incoming,incoming_modifiers=None):
        damage=self.damage;block=0.
        if incoming_modifiers is not None:
            from native_career_damage_modifiers import validate_incoming_quote
            validate_incoming_quote(incoming_modifiers,self.skill_id,self.controller.r._npc(),defender)
            block=incoming_modifiers.block_chance_override
            if block>=1:damage=int(damage*(1-min(.95,defender.stats.block_absorb)))
        plan=HazardHit.quote(replace(self,ordinary_skill=0,damage=damage),defender,incoming=incoming,incoming_modifiers=None)
        plan['environmental']=False;plan['hits'][0].update(block_chance=block,blocked=block>=1)
        plan['notes']=['慕容英文档剑雨/拔剑控制，原动作承载，未公开伤害及控制时长按离线规则补齐。']
        return plan

    def committed(self):
        m=self.controller
        if self.receipt not in m.r.context['casts']:raise ValueError('慕容英事件尚未提交')
        m.serial+=1
        if self.kind=='rain':m.hit_done=True
        else:m.wrong_pull=False


class Murongying:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.spec=resources()['encounters'][str(runtime.context['map_id'])]
        self.token=uuid.uuid4().hex;self.serial=1;self.round=0;self.started=None;self.mode='idle';self.due=0
        self.swords=[];self.pending=None;self.retry=0;self.next_spawn=0;self.recalled=0;self.channel=None;self.wrong_pull=False
        self.pair_stacks=0;self.pair_next=0;self.pair_until=0;self.failed=False;self.preserve_after_holder_death=False
        self.rain_round=0;self.rain_done=False;self.hit_done=False;self.rain_aim=None;self.next_array=0;self.array_eligible=False
        self.markers=[];self.array_completed=False
        self.rain_flow=None
        self.seen={key:id(cast)for key,cast in runtime.casts.items()if cast['charged']and cast['accepted']}
        self.boss.setdefault('attack_facts',{}).update({str(self.spec[k]):dict(attack_has_control=True)for k in('rain','confusion')})

    def active(self):
        r=self.r
        return r.active()and r.boss is self.boss and self.boss['hp'][0]>0 and r.store.state.powers[0][0]>0

    def cleanup(self):
        packets=[build_npc_leave(a)for a in self.markers];self.markers=[]
        packets.extend(self._rain_end(0x200))
        self.channel=None;self.pending=None;self.swords=[];self.mode='idle';self.pair_until=0
        return packets

    def _rain_end(self,routine):
        if self.rain_flow is None:return []
        flow=self.rain_flow;self.rain_flow=None
        return [build_cast_visual_probe(self.spec['rain'],self.boss['actor'],flow,routine=routine)]

    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):return None
    def block(self,job,position,plan):return None

    def _distance(self,point,other):
        return math.dist(point[:3],other[:3])if point[3]==other[3]else math.inf

    def project(self,combatant):
        if not self.active()or any(n.startswith('murong-document:')for n in combatant.adapter_notes):return combatant
        if any(s['node']['actor']==combatant.actor_id for s in self.swords):
            return replace(combatant,hp_damage_multiplier=0.,adapter_notes=(*combatant.adapter_notes,'murong-document:剑只受定力伤害，拔剑后从战斗目标隐藏'))
        if combatant.actor_id!=self.boss['actor']:return combatant
        factor=1+self.recalled*.1;stats=combatant.stats
        return replace(combatant,stats=replace(stats,external_attack=tuple(min(2**31-1,v*factor)for v in stats.external_attack),
            internal_attack=tuple(min(2**31-1,v*factor)for v in stats.internal_attack)),
            hp_floor=min(combatant.hp,combatant.max_hp*30//100 if not self.rain_done else 1 if not self.array_completed else 0),
            adapter_notes=(*combatant.adapter_notes,f'murong-document:收回剑永久增攻{self.recalled}层，每层10%离线补值'))

    def _packet(self,s):
        n=s['node'];attrs=n['row']['original_definition']['attributes'];wire=n['wire']
        return build_npc_spawn(NpcSpawn(n['actor'],n['row']['template_id'],*wire[:3],layer=wire[3],name=s['name'],
            level=n['row']['level'],hp=n['hp'],camp=int(attrs['dwGang']),nature=int(attrs['dwAttitude'])))

    def _commit_event(self,label):
        r=self.r;receipt=f'murongying:{self.token}:{label}'
        if receipt in r.context['casts']:raise ValueError('六剑本轮事件已结算')
        draft=copy.deepcopy(r.store.state);draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:]
        r._commit(draft)

    def _pair_point(self):
        a,b=(s['node']['physical']for s in self.swords[4:6])
        return tuple((a[i]+b[i])/2 for i in range(3))+(a[3],)

    def state(self):
        if not self.active()or self.started is None:return None
        now=self.r.clock();sample=self.r._sample();point=sample[0]if sample else None;ops=[]
        for i,s in enumerate(self.swords):
            n=s['node'];near=point is not None and self._distance(point,n['physical'])<=400
            available=s['state']=='ground'and now<s['expires']and near and now>=self.r.document_control.stagger_until
            ops.extend((dict(id=f'channel:{i}',label=s['name']+' · 运功蓄力5秒（单人替代）',enabled=bool(available and self.channel is None)),
                dict(id=f'pull:{i}',label=s['name']+' · 拔剑',enabled=bool(available))))
        twins=len(self.swords)==6 and all(s['state']=='held'for s in self.swords[4:6])
        if twins:ops.append(dict(id='merge',label='雌雄合璧（单人替代重合）',enabled=bool(point and self._distance(point,self._pair_point())<=400)))
        states='；'.join(f'{s["name"]}({round(s["node"]["physical"][0]/100)},{round(s["node"]["physical"][1]/100)})：'+('已持有'if s['state']=='held'else'已被收回'if s['state']=='recalled'else f'定力{s["node"]["dingli"][0]}，合力{s["energy"] if now<s["energy_until"]else 0}/5')for s in self.swords)
        note=f'剑雨{self.rain_round}/4 · 收剑增益{self.recalled}层'
        if self.channel:note+=f' · 运功剩余{max(0,self.channel["end"]-now):.1f}秒'
        if now<self.pair_until:note+=f' · 雌雄{self.pair_stacks}/10重，合璧点({round(self._pair_point()[0]/100)},{round(self._pair_point()[1]/100)})'
        if self.mode=='array':note+=f' · 剑阵{max(0,self.due-now):.1f}秒后结算，请进入本人持剑对应剑位'
        return dict(token=self.token,round=self.round,title='慕容英 · 六剑与合璧',text=note+'\n'+states,operations=ops)

    def interact(self,operation,token,round_id,command_id):
        r=self.r;view=self.state();now=r.clock()
        if view is None or token!=self.token or type(round_id)is not int or round_id!=self.round:raise ValueError('六剑首领或操作轮次已变化')
        if not any(op['id']==operation and op['enabled']for op in view['operations']):raise ValueError('请靠近对应剑或合璧点，在当前窗口操作')
        point=r._sample()[0]
        if operation=='merge':
            self._commit_event('merge:'+command_id);self.pair_stacks=0;self.pair_next=now+30;self.round+=1
            return r._notice('雌雄剑已合璧，累层清零，9分钟持续时间不重置。')
        action,index=operation.split(':');index=int(index);s=self.swords[index]
        if action=='channel':
            self._commit_event('channel:'+command_id)
            self.channel=dict(index=index,start=now,end=now+5,point=point,hp=r.store.state.powers[0][0],id=command_id)
            self.round+=1
            return [*self._hold_boss(),*r._notice('运功开始：保持5秒，移动、受伤或施法中断；单人蓄满5层合力后可拔剑。')]
        if s['node']['dingli'][0]>0:
            if now<npc_shangshan_cast_until(self.boss):return r._notice('剑的定力未破，先攻击剑削空定力。')
            self.wrong_pull=True
            hit=MurongHit(self,self.serial,(self.boss['actor'],),tuple(point),0,skill_id=self.spec['confusion'],ordinary_skill=self.spec['confusion'],kind='confusion')
            try:
                packets=r._attack(point,environment=hit)
                if self.wrong_pull:raise ValueError('当前控制结算尚未接受，请稍后再试')
            finally:self.wrong_pull=False
            return [*packets,*r._notice('剑的定力未破，强拔触发紊乱！先攻击剑削空定力。')]
        if now>=s['energy_until']or s['energy']<5:return self._resolve(index,'recalled','合力不足，剑被收回并给慕容英永久增益。')
        return self._resolve(index,'held',s['name']+'已拔起。')

    def accepted(self,key,cast):
        if not self.active()or not cast['charged']or not cast['accepted']or self.seen.get(key)==id(cast):return []
        self.seen[key]=id(cast)
        while len(self.seen)>256:del self.seen[next(iter(self.seen))]
        if self.channel is not None:self.channel=None;self.round+=1;return self.r._notice('施法中断了运功。')
        return []

    def _resolve(self,index,status,message):
        s=self.swords[index];self._commit_event(f'{status}:{index}:{self.serial}')
        s['state']=status;s['node']['visible']=False;self.round+=1;self.serial+=1
        if self.channel is not None and self.channel['index']==index:self.channel=None
        if status=='recalled':self.recalled+=1
        if status=='held'and index in(4,5)and not self.pair_until:
            self.pair_until=self.r.clock()+540;self.pair_next=self.r.clock()+30;self.pair_stacks=0
        return [build_npc_leave(s['node']['actor']),*self.r._notice(message)]

    def _spawn_poll(self):
        r=self.r;now=r.clock();i=len(self.swords)
        if i==6:return []
        if self.pending is None:
            if now<self.next_spawn or now<self.retry:return []
            point=dict(key=f'murong:{self.token}:{i}',**self.spec['swords'][i]['position'])
            circle=dict(key=f'murong-array:{self.token}:{i}',**self.spec['swords'][i]['array_position'])
            ticket=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],[point,circle],self.boss['wire'][2])
            if ticket:self.pending=dict(ticket=ticket,point=point,circle=circle,deadline=now+3,answer=None)
            else:self.retry=now+1
            return []
        q=self.pending
        if q['answer']is None:q['answer']=r.terrain.take(q['ticket'])
        answer=q['answer']
        if answer is None and now<q['deadline']:return []
        rows={p['key']:p for p in(answer or{}).get('points',())if p.get('ok')}
        if answer is None or answer.get('scene',r.scene)!=r.scene or any(point['key']not in rows or
                (rows[point['key']]['x'],rows[point['key']]['y'],rows[point['key']].get('layer',point['layer']))!=(point['x'],point['y'],point['layer'])or
                not all(type(rows[point['key']].get(k))in(int,float)and math.isfinite(rows[point['key']][k])for k in('wire_z','physical_z'))for point in(q['point'],q['circle'])):
            self.pending=None;self.retry=now+1;return []
        p=rows[q['point']['key']];circle=rows[q['circle']['key']]
        spec=self.spec['swords'][i];attrs=spec['attributes'];hp=int(attrs['nMAX_HP']);dp=int(attrs['nMAX_DINGLI'])
        actor=(2<<48)|int.from_bytes(hashlib.sha256(f'{self.token}:sword:{i}'.encode()).digest()[:6],'big')
        wire=(round(p['x']),round(p['y']),round(p['wire_z']),q['point']['layer']);physical=(p['x'],p['y'],p['physical_z'],wire[3])
        row=dict(boss_id=4,template_id=int(attrs['dwNpcID']),name=spec['name'],level=int(attrs['nLevel']),max_hp=hp,skills=[],original_definition=dict(attributes=attrs),position=dict(x=wire[0],y=wire[1],z=wire[2],layer=wire[3]))
        n=dict(row=row,actor=actor,hp=(hp,hp),dingli=(min(dp,int(attrs.get('nINIT_DINGLI',dp))),dp),wire=wire,physical=physical,spawn_wire=wire,spawn_physical=physical,
            step=None,aggro=False,phase=0,next_attack=0,skill_ready={},skill_index=0,last_move=now,target_is_boss=False,enemy=True,visible=True,service=False,
            owned_facing_radians=0.,owned_facing_verified=True,owned_facing_origin='server-authored original sword spawn')
        s=dict(name=spec['name'],node=n,state='ground',energy=0,energy_until=0,expires=now+90,
            array_physical=(circle['x'],circle['y'],circle['physical_z'],wire[3]),array_wire=(round(circle['x']),round(circle['y']),round(circle['wire_z']),wire[3]))
        packets=[self._packet(s),build_unit_powers(actor,hp=n['hp'],dingli=n['dingli'])]
        draft=copy.deepcopy(r.store.state);draft.travel['instance']['hp'][str(actor)]=list(n['hp']);r._commit(draft)
        self.swords.append(s);r.dungeon_units[actor]=n;self.pending=None;self.next_spawn=now+8;self.round+=1
        return [*packets,*r._notice(f'{spec["name"]}出现：先破定，再运功蓄满5层合力并拔剑，90秒内未取回将被收回。')]

    def prepare_drops(self,draft):
        drops=[(s,copy.deepcopy(s['node']))for s in self.swords[4:6]if s['state']=='held'];packets=[]
        for s,n in drops:
            n['visible']=True;n['step']=None;n['physical']=n['spawn_physical'];n['wire']=n['spawn_wire']
            draft.travel['instance']['hp'][str(n['actor'])]=list(n['hp'])
            packets.extend((self._packet(dict(s,node=n)),build_unit_powers(n['actor'],hp=n['hp'],dingli=n['dingli'])))
        packets.extend(build_npc_leave(a)for a in self.markers)
        if self.rain_flow is not None:
            packets.append(build_cast_visual_probe(self.spec['rain'],self.boss['actor'],self.rain_flow,routine=0x200))
        return drops,packets

    def install_drops(self,drops):
        self.rain_flow=None
        for s,n in drops:
            s.update(node=n,state='ground',energy=0,energy_until=0,expires=self.r.clock()+90)
            self.r.dungeon_units[n['actor']]=n
        self.pair_stacks=0;self.pair_until=0;self.channel=None;self.mode='idle';self.markers=[];self.round+=1;self.preserve_after_holder_death=True

    def _hold_boss(self):
        r=self.r;b=self.boss;packets=r._interrupt_boss_stage(b,r.clock());r._cancel_walk_query();s=b['step']
        if s is not None:
            f=max(0,min(1,(r.clock()-s['begin'])/(s['end_at']-s['begin'])))
            b['physical']=tuple(s['start'][i]+f*(s['end'][i]-s['start'][i])for i in range(3))+(s['start'][3],)
            b['wire']=tuple(round(b['wire'][i]+f*(s['wire_end'][i]-b['wire'][i]))for i in range(3))+(b['wire'][3],)
        b['step']=None
        return [*packets,build_npc_stop(b['actor'],tuple(round(v)for v in b['wire']),b['owned_facing_radians'])]

    def _rain_open(self):
        r=self.r
        if r.clock()<npc_shangshan_cast_until(self.boss):
            self.mode='idle'
            return []
        self.mode='rain';self.due=r.clock()+2;self.hit_done=False;self.rain_aim=tuple(r._sample()[0]);self.round+=1
        packets=self._hold_boss()
        r.flow=(r.flow+1)&65535;self.rain_flow=r.flow
        packets.append(build_cast_visual_probe(self.spec['rain'],self.boss['actor'],self.rain_flow,routine=0x21))
        return [*packets,*r._notice(f'第{self.rain_round+1}/4轮剑雨：头顶落点已锁定，2秒内横向移动至少3米，跳跃无效。')]

    def overhead(self,point):
        return point[3]==self.rain_aim[3]and math.dist(point[:2],self.rain_aim[:2])<300

    def rain_inside(self,point):
        return point[3]==self.boss['physical'][3]and math.dist(point[:2],self.boss['physical'][:2])<=6000 and self.overhead(point)

    def array_safe(self,point):
        if not self.swords:return False
        slots=[s for s in self.swords if self._distance(point,s['array_physical'])<=400]
        held=[s for s in self.swords if s['state']=='held']
        return any(s['state']=='held'for s in slots)if held else not slots

    def _array_markers(self):
        packets=[]
        for i,s in enumerate(self.swords):
            attrs=self.spec['swords'][i]['array_attributes'];wire=s['array_wire']
            actor=(2<<48)|int.from_bytes(hashlib.sha256(f'{self.token}:array:{self.round}:{i}'.encode()).digest()[:6],'big')
            packets.append(build_npc_spawn(NpcSpawn(actor,int(attrs['dwNpcID']),*wire[:3],layer=wire[3],name=s['name']+'剑位',
                level=int(attrs['nLevel']),camp=int(attrs['dwGang']),nature=int(attrs['dwAttitude']))))
            self.markers.append(actor)
        return packets

    def poll(self):
        if not self.active()or not self.boss['aggro']:return []
        r=self.r;now=r.clock();sample=r._sample()
        if sample is None:return []
        point=sample[0];packets=[]
        if self.preserve_after_holder_death:self.preserve_after_holder_death=False
        if self.started is None:self.started=now;self.next_spawn=now+3
        packets.extend(self._spawn_poll())
        if packets:return packets
        if self.channel:
            ch=self.channel;s=self.swords[ch['index']]
            if self._distance(point,ch['point'])>100 or r.store.state.powers[0][0]<ch['hp']or s['state']!='ground':
                self.channel=None;self.round+=1;packets.extend(r._notice('移动、受伤或剑状态改变，运功中断。'))
            elif now>=ch['end']:
                self._commit_event('charge:'+ch['id']);s['energy']=5;s['energy_until']=now+30;self.channel=None;self.round+=1
                packets.extend(r._notice(s['name']+'合力已满5层，30秒内可拔剑；仍须先打空定力。'))
        if packets:return packets
        for i,s in enumerate(self.swords):
            if s['state']=='ground'and now>=s['expires']:return self._resolve(i,'recalled',s['name']+'超时被收回，慕容英获得本战永久增攻。')
        if self.pair_until and self.pair_next<self.pair_until and now>=self.pair_next:
            through=min(now,math.nextafter(self.pair_until,-math.inf));count=int((through-self.pair_next)//30)+1
            if self.pair_stacks+count>=10:
                from native_dungeon_failure import fail
                return [*packets,*fail(self,'雌雄剑十重反噬',holder_drop=True)]
            self._commit_event('pair-stack:'+str(self.serial));self.serial+=1;self.pair_stacks+=count;self.pair_next+=30*count
            packets.extend(r._notice(f'雌雄剑已{self.pair_stacks}/10重，十重会直接倒地并掉剑；及时到合璧点操作。'))
        if packets:return packets
        if self.pair_until and now>=self.pair_until:self.pair_until=0;self.pair_stacks=0;self.round+=1
        if self.boss['hp'][0]<=self.spec['array_hp']:self.array_eligible=True
        resolved=len(self.swords)==6 and all(s['state']!='ground'for s in self.swords)
        if self.mode=='idle':
            if resolved and not self.rain_done and self.boss['hp'][0]*100<=self.boss['hp'][1]*30:return [*packets,*self._rain_open()]
            if self.rain_done and self.array_eligible and now>=self.next_array:
                self.mode='array';self.due=now+3.5;self.round+=1
                packets.extend(self._array_markers())
                packets.extend(r._notice('剑阵红圈出现！3.5秒后结算，持剑者站到对应剑位，无剑者远离所有剑位。'))
            return packets
        if self.mode=='rain'and now<npc_shangshan_cast_until(self.boss):
            self._commit_event('rain-cancel:'+str(self.round))
            self.mode='idle';self.round+=1
            return [*packets,*self._rain_end(0x200)]
        if now<self.due:return packets
        if self.mode=='rain':
            if not self.hit_done:
                if self.rain_inside(point):
                    skill=self.spec['rain'];damage=max(1,r.store.state.powers[0][1]*35//100)
                    hit=MurongHit(self,self.serial,(self.boss['actor'],),tuple(point),damage,skill_id=skill,ordinary_skill=skill)
                    packets.extend(r._attack(point,environment=hit))
                    if not self.hit_done:return packets
                else:self._commit_event('rain-miss:'+str(self.serial));self.serial+=1;self.hit_done=True
            packets.extend(self._rain_end(0x400));self.rain_round+=1
            if not self.active():return packets
            if self.rain_round<4:return [*packets,*self._rain_open()]
            self.rain_done=True;self.mode='idle';self.next_array=now+8;self.round+=1
            return [*packets,*r._notice('四轮剑雨结束，进入输出窗口。')]
        if not self.array_safe(point):
            from native_dungeon_failure import fail
            return [*packets,*fail(self,'剑阵站位错误')]
        self._commit_event('array-safe:'+str(self.serial));self.serial+=1;self.mode='idle';self.next_array=now+30;self.round+=1;self.array_completed=True
        packets.extend(build_npc_leave(a)for a in self.markers);self.markers=[]
        return [*packets,*r._notice('剑阵站位正确，本轮安全。')]


def attack_options(mid,bid,options):
    if mid not in MAPS or bid!=4:return options
    return [o for o in options if o['skill_id']in(77307,77369,77305)]
