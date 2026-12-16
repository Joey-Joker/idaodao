"""药师三毒药人、传毒、吸血和紊乱区；单人替代与原资源分别留证。"""
from dataclasses import dataclass,replace
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math,uuid
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from native_buff_protocol import build_buff_add
from native_dungeon_packets import build_unit_powers,build_npc_move,build_npc_stop,build_npc_walk_speed
from native_dungeon_hazard import HazardHit
from native_dungeon_units import position as unit_position
from native_zhenwu_visual_resources import npc_shangshan_cast_until, npc_shangshan_move_until
from skill_protocol import build_cast_visual_probe

MAPS=frozenset((16001,16002));COLORS=('red','green','purple');NAMES={'red':'红','green':'绿','purple':'紫'}


@lru_cache(maxsize=1)
def resources():
    data=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/yaoshi.json').read_text(encoding='utf8'))
    if data['schema']!='offline-document-yaoshi-v1':raise ValueError('药师机制数据版本不符')
    return data


@dataclass(frozen=True)
class YaoshiHit(HazardHit):
    kind:str='fog'

    @property
    def receipt(self):return f'yaoshi:{self.controller.token}:{self.kind}:{self.serial}'

    def validate(self):
        m=self.controller
        if m.r.document_mechanics is not m or not m.active()or m.serial!=self.serial:raise ValueError('药师伤害来源已变化')
        if self.kind in('pull','drain','aoe')and m._cast_locked(self.kind):raise ValueError('药师已受控，本招尚未完成')
        if not m.hit_inside(self.kind,self.position,self.actors):raise ValueError('药师事件时间或接触范围已变化')

    def quote(self,defender,*,incoming,incoming_modifiers=None):
        if self.kind!='pull':
            q=super().quote(defender,incoming=incoming,incoming_modifiers=incoming_modifiers)
            q['notes']=['药师文档毒雾/吸血/紊乱的离线数值；实际职业保护和复活沿原来袭事务。'];return q
        q=HazardHit.quote(replace(self,ordinary_skill=0),defender,incoming=incoming,incoming_modifiers=None)
        if incoming_modifiers is not None:
            from native_career_damage_modifiers import validate_incoming_quote
            validate_incoming_quote(incoming_modifiers,self.skill_id,self.controller.r._npc(),defender)
        block=incoming_modifiers.block_chance_override if incoming_modifiers is not None else 0.
        q['environmental']=False;q['hits'][0].update(block_chance=block,blocked=block>=1);return q

    def committed(self):
        m=self.controller;r=m.r;now=r.clock()
        if self.receipt not in r.context['casts']:raise ValueError('药师事件尚未提交')
        m.serial+=1
        if self.kind=='fog':
            for actor in self.actors:
                n=m.clouds[actor];n['next_tick']=now+1;m.colors.add(n['color']);m.colors_ever.add(n['color'])
        elif self.kind=='chaos':m.chaos_stacks+=len(self.actors);m.next_poison=now+1
        elif self.kind=='poison':m.next_poison=now+1
        elif self.kind=='pull':m.warning=None;m.mode='transfer';m.due=now+6;m.round+=1
        elif self.kind=='transfer_failure':m.colors.discard(m.staff_color);m.mode='idle';m.next_transfer=now+25;m.round+=1
        elif self.kind=='drain':
            if len(m.colors)!=3:m.drain_protected=False
            m.drain_index+=1;m.due=now+1
            if m.drain_index==4:
                m.warning=None;m.mode='idle';m.next_drain=now+25;m.round+=1
                if m.drain_protected:m.weak_until=now+5;m.drain_done=True
        else:
            m.warning=None;m.chaos_drop=tuple(self.position);m.aoe_count+=1;m.mode='idle';m.next_aoe=now+12;m.round+=1


class Yaoshi:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.spec=resources()['encounters'][str(runtime.context['map_id'])]
        self.token=uuid.uuid4().hex;self.serial=1;self.round=0;self.started=None;self.phase=0;self.mode='idle';self.due=0
        self.units={};self.clouds={};self.pending=None;self.retry=0;self.wave=0;self.respawn_at=None
        self.colors=set();self.colors_ever=set();self.staff_color='red';self.transfer_count=0;self.next_transfer=0
        self.drain_index=0;self.drain_protected=False;self.drain_done=False;self.next_drain=0;self.weak_until=0
        self.chaos_stacks=0;self.next_poison=0;self.next_aoe=0;self.aoe_count=0;self.chaos_drop=None;self.antidote_used=False;self.warning=None
        self.boss.setdefault('attack_facts',{})[str(self.spec['skills']['pull'])]=dict(attack_has_control=True,counterable=True)

    def active(self):
        r=self.r
        return r.active()and r.boss is self.boss and self.boss['hp'][0]>0 and r.store.state.powers[0][0]>0

    def _cancel_warning(self):
        warning,self.warning=self.warning,None
        if warning is None:return []
        skill,flow=warning
        return [build_cast_visual_probe(skill,self.boss['actor'],flow,routine=0x200)]

    def cleanup(self):
        packets=self._cancel_warning()+[build_npc_leave(n['actor'])for n in self.clouds.values()]
        self.units={};self.clouds={};self.pending=None;self.colors=set();self.mode='idle';self.chaos_drop=None
        return packets

    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):return None
    def block(self,job,position,plan):return None
    def _distance(self,p,q):return math.dist(p[:3],q[:3])if p[3]==q[3]else math.inf

    def _event(self,tag):
        r=self.r;receipt=f'yaoshi:{self.token}:{tag}'
        if receipt in r.context['casts']:raise ValueError('药师机关事件已结算')
        draft=copy.deepcopy(r.store.state);draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:];r._commit(draft)

    def project(self,combatant):
        if not self.active()or 'yaoshi-document'in combatant.adapter_notes:return combatant
        if combatant.actor_id in self.units:
            return replace(combatant,visible=self.units[combatant.actor_id]['visible'],adapter_notes=(*combatant.adapter_notes,'yaoshi-document'))
        if combatant.actor_id!=self.boss['actor']:return combatant
        floor=combatant.max_hp*70//100 if len(self.colors_ever)<3 or not self.transfer_count else combatant.max_hp*40//100 if not self.drain_done else 1 if not self.aoe_count else 0
        stats=combatant.stats
        if self.r.clock()<self.weak_until:stats=replace(stats,external_defense=stats.external_defense*.2,internal_defense=stats.internal_defense*.2)
        return replace(combatant,stats=stats,hp_floor=min(combatant.hp,floor),adapter_notes=(*combatant.adapter_notes,'yaoshi-document'))

    def _controlled(self):
        e=getattr(self.r.c.active[0],'entry_skills',None)
        return bool(e and e.controlled(self.r.mall.actor))or self.r.clock()<self.r.document_control.stagger_until

    def _boss_controlled(self):
        e=getattr(self.r.c.active[0],'entry_skills',None)
        return bool(e and e.controlled(self.boss['actor'],include_npc_suppression=False))

    def _cast_locked(self,kind):
        return self._boss_controlled()or kind=='drain'and self.r.clock()<npc_shangshan_cast_until(self.boss)

    def state(self):
        if not self.active()or self.started is None:return None
        r=self.r;sample=r._sample();p=sample[0]if sample else None;now=r.clock();free=p is not None and not self._controlled()
        text='当前携毒：'+('、'.join(NAMES[c]for c in COLORS if c in self.colors)or'无')+f'；紊乱{self.chaos_stacks}层；吸血须本人同时三毒。'
        if self.mode in('pull','transfer'):text+=f' 手杖要求{NAMES[self.staff_color]}毒，传入近身承毒机关（单人）；剩{max(0,self.due-now):.1f}秒。'
        if self.mode=='drain':text+=f' 吸血第{self.drain_index+1}/4次，保持三毒免疫！'
        if self.mode=='aoe':text+=f' 全屏毒爆剩{max(0,self.due-now):.1f}秒，落点将留紊乱区。'
        if now<self.weak_until:text+=f' 药师虚弱剩{self.weak_until-now:.1f}秒。'
        if self.respawn_at is not None:text+=f' 下一批药人{max(0,self.respawn_at-now):.1f}秒。'
        ops=[dict(id='give:'+c,label='传'+NAMES[c]+'毒',enabled=bool(free and self.mode=='transfer'and now<self.due and c in self.colors and self._distance(p,self.boss['physical'])<=600))for c in COLORS]
        ops.append(dict(id='antidote',label='使用本场解毒剂（单人补充）',enabled=bool(free and self.phase==2 and self.chaos_stacks>0 and not self.antidote_used)))
        return dict(token=self.token,round=self.round,title='药师 · 三毒与吸血',text=text,operations=ops)

    def interact(self,operation,token,round_id,command_id):
        view=self.state();r=self.r
        if view is None or token!=self.token or type(round_id)is not int or round_id!=self.round:raise ValueError('药师机关轮次已变化')
        if not any(o['id']==operation and o['enabled']for o in view['operations']):raise ValueError('携毒、距离、控制或倒计时条件不符')
        if operation=='antidote':
            self._event('antidote:'+command_id);self.chaos_stacks=0;self.antidote_used=True;self.round+=1
            return r._notice('本场单人解毒剂已清紊乱层数；三色毒苗保留，本场仅一次。')
        color=operation.split(':')[1]
        if color!=self.staff_color:return self._hit('transfer_failure',r._sample()[0],wrong_color=color)
        self._event('transfer:'+command_id);self.colors.remove(color);self.transfer_count+=1;self.mode='idle';self.next_transfer=r.clock()+25;self.round+=1
        return r._notice(NAMES[color]+'毒已交给单人承毒机关；进吸血前回同色雾补回。')

    def _hold(self):
        r=self.r;b=self.boss;packets=r._interrupt_boss_stage(b,r.clock());r._cancel_walk_query();s=b['step']
        if s:
            f=max(0,min(1,(r.clock()-s['begin'])/(s['end_at']-s['begin'])))
            b['physical']=tuple(s['start'][i]+f*(s['end'][i]-s['start'][i])for i in range(3))+(s['start'][3],)
            b['wire']=tuple(round(b['wire'][i]+f*(s['wire_end'][i]-b['wire'][i]))for i in range(3))+(b['wire'][3],)
        b['step']=None
        return [*packets,build_npc_stop(b['actor'],tuple(round(v)for v in b['wire']),b['owned_facing_radians'])]

    def _open(self,kind):
        if self._cast_locked(kind):return []
        now=self.r.clock();sid=self.spec['skills'][kind];visual=build_cast_visual_probe(sid,self.boss['actor'],(self.r.flow+1)&65535,routine=0x21)
        self._event(f'open:{kind}:{self.round}');self.warning=(sid,(self.r.flow+1)&65535);self.mode=kind;self.due=now+(1 if kind in('pull','drain')else 2);self.round+=1
        if kind=='pull':
            available=[c for c in COLORS if c in self.colors]or list(COLORS);self.staff_color=available[self.transfer_count%len(available)]
        if kind=='drain':self.drain_index=0;self.drain_protected=True
        return [*self._hold(),visual,*self.r._notice({'pull':'药师拉人举杖：准备按颜色传毒，原拉人可解控。','drain':'吸血开始：本人三色毒齐全才免疫，四次吸取后虚弱5秒！','aoe':'紊乱毒爆：全屏伤害后脚下留下危险区！'}[kind])]

    def _request(self,kind,node=None):
        if self.pending or self.r.clock()<self.retry:return
        r=self.r;b=self.boss;specs=[];origin=None
        if kind=='wave':
            center=b['spawn_physical'];rotation=(self.wave%3)*math.pi/3
            for i,spec in enumerate(self.spec['humans']):
                angle=rotation+i*2*math.pi/3;specs.append(dict(spec=spec,x=round(center[0]+1000*math.cos(angle)),y=round(center[1]+1000*math.sin(angle))))
        elif kind=='move':
            sample=r._sample()
            if sample is None:return
            target=sample[0];p=node['physical'];distance=self._distance(p,target)
            if distance<=180 or not math.isfinite(distance):return
            length=min(300,distance-180);origin=p
            specs=[dict(x=round(p[0]+(target[0]-p[0])*length/distance*i/4),y=round(p[1]+(target[1]-p[1])*length/distance*i/4))for i in range(1,5)]
        else:
            p=self.chaos_drop;specs=[dict(x=round(p[0]),y=round(p[1]))]
        points=[dict(key=f'yao:{self.token}:{self.wave}:{kind}:{i}',x=s['x'],y=s['y'],layer=b['wire'][3])for i,s in enumerate(specs)]
        ticket=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],points,b['wire'][2])
        if ticket:self.pending=dict(kind=kind,points=points,specs=specs,ticket=ticket,answer=None,deadline=r.clock()+2,node=node,origin=origin)
        else:self.retry=r.clock()+1

    def _fog_node(self,color,point,wire,key,*,chaos=False):
        actor=(2<<48)|int.from_bytes(hashlib.sha256(f'{self.token}:fog:{key}'.encode()).digest()[:6],'big')
        return dict(actor=actor,color=color,physical=point,wire=wire,expires=self.r.clock()+60,next_tick=self.r.clock(),chaos=chaos,radius=600 if chaos else 400)

    def _fog_packets(self,n):
        spec=self.spec['humans'][COLORS.index(n['color'])];a=spec['attributes'];w=n['wire'];label='紊乱毒素'if n['chaos']else NAMES[n['color']]+'毒雾'
        # 原独立毒雾实体未取回，以原药人模型/区分Buff承载，导航明确离线范围。
        return [build_npc_spawn(NpcSpawn(n['actor'],int(a['dwNpcID']),*w[:3],layer=w[3],name=label,level=int(a['nLevel']),camp=int(a['dwGang']),nature=int(a['dwAttitude']))),
            build_buff_add(n['actor'],spec['color_buff'],n['actor'],1,60000)]

    def _ground_poll(self):
        r=self.r;q=self.pending
        if q is None:return []
        if q['answer']is None:q['answer']=r.terrain.take(q['ticket'])
        answer=q['answer'];now=r.clock()
        if answer is None and now<q['deadline']:return []
        rows={p['key']:p for p in(answer or{}).get('points',())if p.get('ok')};valid=answer is not None and answer.get('scene',r.scene)==r.scene
        height=q['origin'][2]if q['kind']=='move'else None
        for p in q['points']:
            v=rows.get(p['key'])
            if v is None or(v['x'],v['y'],v.get('layer',p['layer']))!=(p['x'],p['y'],p['layer'])or not all(type(v.get(k))in(int,float)and math.isfinite(v[k])for k in('wire_z','physical_z')):
                valid=False;break
            if height is not None and abs(v['physical_z']-height)>80:valid=False;break
            height=v['physical_z']if q['kind']=='move'else None
        if not valid:self.pending=None;self.retry=now+1;return []
        if q['kind']=='move':
            n=q['node'];entry=getattr(r.c.active[0],'entry_skills',None)
            if n['hp'][0]<=0 or n['retired']or now>=n['explode_at']or n['physical']!=q['origin']or now<npc_shangshan_move_until(n)or entry and entry.controlled(n['actor']):self.pending=None;return []
            v=rows[q['points'][-1]['key']];wire=(v['x'],v['y'],round(v['wire_z']),n['wire'][3]);end=(v['x'],v['y'],v['physical_z'],wire[3]);distance=math.dist(n['physical'][:2],end[:2])
            if distance<1:self.pending=None;return []
            speed=int(n['row']['original_definition']['attributes']['nBattleSpeed']);angle=math.atan2(end[1]-n['physical'][1],end[0]-n['physical'][0]);packet=build_npc_move(n['actor'],n['wire'],wire,angle,speed=speed)
            self._event(f'move:{self.serial}');self.serial+=1;n['step']=dict(start=n['physical'],end=end,wire_start=n['wire'],wire_end=wire,begin=now,end_at=now+distance/speed)
            self.pending=None;return [packet]
        if q['kind']=='chaos':
            p=q['points'][0];v=rows[p['key']];wire=(p['x'],p['y'],round(v['wire_z']),p['layer']);physical=(p['x'],p['y'],v['physical_z'],p['layer']);n=self._fog_node('purple',physical,wire,f'chaos:{self.aoe_count}',chaos=True)
            packets=self._fog_packets(n);self._event(f'chaos-spawn:{self.aoe_count}');self.clouds[n['actor']]=n;self.chaos_drop=None;self.pending=None;return packets
        nodes=[];packets=[]
        for i,(p,s)in enumerate(zip(q['points'],q['specs'])):
            spec=s['spec'];a=spec['attributes'];v=rows[p['key']];wire=(p['x'],p['y'],round(v['wire_z']),p['layer']);physical=(p['x'],p['y'],v['physical_z'],p['layer'])
            actor=(2<<48)|int.from_bytes(hashlib.sha256(f'{self.token}:human:{self.wave}:{i}'.encode()).digest()[:6],'big');hp=int(a['nMAX_HP']);dp=int(a['nMAX_DINGLI'])
            row=dict(boss_id=1,template_id=int(a['dwNpcID']),name=NAMES[spec['color']]+'·'+a['szName'],level=int(a['nLevel']),max_hp=hp,skills=[],original_definition=dict(attributes=a),position=dict(x=wire[0],y=wire[1],z=wire[2],layer=wire[3]))
            n=dict(row=row,actor=actor,hp=(hp,hp),dingli=(min(dp,int(a.get('nINIT_DINGLI',dp))),dp),physical=physical,wire=wire,spawn_physical=physical,spawn_wire=wire,step=None,
                aggro=True,phase=0,next_attack=now+2,skill_ready={},skill_index=0,last_move=now,target_is_boss=False,enemy=True,visible=False,service=False,
                owned_facing_radians=0.,owned_facing_verified=True,owned_facing_origin='server-authored poison-human spawn',color=spec['color'],retired=False,explode_at=now+20,near_since=None,move_ready=now+10)
            packets.extend((build_npc_spawn(NpcSpawn(actor,row['template_id'],*wire[:3],layer=wire[3],name=row['name'],level=row['level'],hp=n['hp'],camp=int(a['dwGang']),nature=int(a['dwAttitude']))),build_unit_powers(actor,hp=n['hp'],dingli=n['dingli']),build_npc_walk_speed(actor,int(a['nBattleSpeed']))))
            packets.extend(build_buff_add(actor,b['id'],actor,j+1,b['ms'],run_forever=b['ms']==0)for j,b in enumerate(spec['buffs']));nodes.append(n)
        draft=copy.deepcopy(r.store.state)
        for n in nodes:draft.travel['instance']['hp'][str(n['actor'])]=list(n['hp'])
        receipt=f'yaoshi:{self.token}:wave:{self.wave}';draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:];r._commit(draft)
        self.units.update({n['actor']:n for n in nodes});r.dungeon_units.update(self.units);self.wave+=1;self.respawn_at=None;self.pending=None;self.round+=1
        return [*packets,*r._notice('三色药人入场，10秒后开始追近；引至边缘击杀或等待自爆，入同色雾取得毒苗。')]

    def _advance(self):
        now=self.r.clock();entry=getattr(self.r.c.active[0],'entry_skills',None);packets=[]
        for n in self.units.values():
            s=n['step']
            if not s or n['hp'][0]<=0 or n['retired']or entry and entry.controlled(n['actor'],include_npc_suppression=False):continue
            n['physical'],n['wire']=unit_position(n,now)
            if now<npc_shangshan_move_until(n):
                n['step']=None;packets.append(build_npc_stop(n['actor'],n['wire'],n['owned_facing_radians']))
            elif now>=s['end_at']:n['step']=None
        return packets

    def _retire(self,n):
        r=self.r;physical=n['physical'];wire=n['wire'];step=n['step']
        if step:
            f=max(0,min(1,(min(r.clock(),n['explode_at'])-step['begin'])/(step['end_at']-step['begin'])))
            physical=tuple(step['start'][i]+f*(step['end'][i]-step['start'][i])for i in range(3))+(step['start'][3],)
            wire=tuple(round(step['wire_start'][i]+f*(step['wire_end'][i]-step['wire_start'][i]))for i in range(3))+(step['wire_start'][3],)
        fog=self._fog_node(n['color'],physical,wire,n['actor']);packets=[build_npc_leave(n['actor']),*self._fog_packets(fog)]
        draft=copy.deepcopy(r.store.state)
        if n['hp'][0]>0:
            draft.travel['instance']['hp'][str(n['actor'])]=[0,n['hp'][1]]
            if n['actor']not in draft.travel['instance']['dead']:draft.travel['instance']['dead'].append(n['actor'])
        receipt=f'yaoshi:{self.token}:explode:{n["actor"]}';draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:];r._commit(draft)
        n['hp']=(0,n['hp'][1]);n['retired']=True;n['visible']=False;n['physical']=physical;n['wire']=wire;n['step']=None;self.clouds[fog['actor']]=fog;self.round+=1
        if all(v['retired']for v in self.units.values()):self.respawn_at=r.clock()+5
        return packets

    def contacts(self,kind,p):
        now=self.r.clock()
        return tuple(sorted(a for a,n in self.clouds.items()if n['chaos']==(kind=='chaos')and now<n['expires']and(kind=='chaos'or now>=n['next_tick'])and self._distance(p,n['physical'])<=n['radius']))

    def hit_inside(self,kind,p,actors=()):
        now=self.r.clock()
        if kind=='fog':return bool(actors)and self.contacts(kind,p)==actors
        if kind=='chaos':return now>=self.next_poison and bool(actors)and self.contacts(kind,p)==actors
        if kind=='poison':return self.chaos_stacks>0 and now>=self.next_poison and not self.contacts('chaos',p)
        if kind=='pull':return self.mode=='pull'and now>=self.due and self._distance(p,self.boss['physical'])<=9000
        if kind=='transfer_failure':return self.mode=='transfer'and now>=self.due
        return self.mode==kind and now>=self.due

    def _hit(self,kind,p,*,wrong_color=None):
        r=self.r;actors=self.contacts(kind,p)if kind in('fog','chaos')else(self.boss['actor'],)
        percent=4*len(actors)if kind=='fog'else min(100,2+self.chaos_stacks+len(actors))if kind=='chaos'else min(100,2+self.chaos_stacks)if kind=='poison'else 0 if kind=='pull'or kind=='drain'and len(self.colors)==3 else 35 if kind=='drain'else 80 if kind=='transfer_failure'else 25
        cls=WrongTransferHit if wrong_color is not None else YaoshiHit;kw=dict(wrong_color=wrong_color)if wrong_color is not None else{}
        sid=self.spec['skills'][kind]if kind in self.spec['skills']else self.spec['skills']['poison']
        return r._attack(p,environment=cls(self,self.serial,actors,tuple(p),min(2**31-1,r.store.state.powers[0][1]*percent//100),skill_id=sid,ordinary_skill=sid if kind=='pull'else 0,kind=kind,**kw))

    def poll(self):
        if not self.active()or not self.boss['aggro']:return []
        r=self.r;now=r.clock();sample=r._sample()
        if sample is None:return []
        p=sample[0];packets=[]
        if self.started is None:self.started=now;self.next_transfer=now+12
        if self.mode=='drain'and now<npc_shangshan_cast_until(self.boss):
            self._event(f'drain-cancel:{self.round}')
            self.mode='idle';self.next_drain=now+5;self.round+=1
            return self._cancel_warning()
        packets.extend(self._advance())
        if packets:return packets
        if self.pending:
            packets.extend(self._ground_poll())
            if packets:return packets
        reveal=[n for n in self.units.values()if not n['retired']and n['hp'][0]>0 and not n['visible']and now>=n['move_ready']]
        if reveal:
            self._event(f'reveal:{self.serial}');self.serial+=1
            for n in reveal:n['visible']=True
        for n in list(self.units.values()):
            if n['retired']:continue
            if now>=n['move_ready']and self._distance(p,n['physical'])<=250:
                if n['near_since']is None:n['near_since']=now
            else:n['near_since']=None
            if n['hp'][0]<=0 or now>=n['explode_at']or n['near_since']is not None and now-n['near_since']>=1:return self._retire(n)
        expired=[a for a,n in self.clouds.items()if now>=n['expires']]
        if expired:
            drops=[build_npc_leave(a)for a in expired];self._event(f'expire:{self.serial}');self.serial+=1
            for a in expired:self.clouds.pop(a)
            return drops
        if self.contacts('fog',p):
            packets.extend(self._hit('fog',p))
            if packets:return packets
        if not self.active():return packets
        if self.hit_inside('chaos',p,self.contacts('chaos',p)):packets.extend(self._hit('chaos',p))
        elif self.hit_inside('poison',p):packets.extend(self._hit('poison',p))
        if packets or not self.active():return packets
        if not self.pending and now>=self.retry:
            if self.chaos_drop is not None:self._request('chaos')
            elif not self.units or self.respawn_at is not None and now>=self.respawn_at:self._request('wave')
        if self.phase<1 and self.boss['hp'][0]*100<=self.boss['hp'][1]*70 and len(self.colors_ever)==3 and self.transfer_count:self._event('phase:1');self.phase=1;self.round+=1
        if self.phase<2 and self.boss['hp'][0]*100<=self.boss['hp'][1]*40 and self.drain_done:self._event('phase:2');self.phase=2;self.round+=1
        if self._boss_controlled()and self.mode in('idle','pull','drain','aoe'):
            if self.mode!='idle':
                self._event(f'controlled:{self.round}');self.mode='idle';self.round+=1;self.next_transfer=now+5;self.next_drain=now+5;self.next_aoe=now+5;r.document_control.ground=None
                packets.extend(self._cancel_warning())
            return packets
        if self.mode!='idle':
            if now>=self.due:
                if self.mode=='transfer':return [*packets,*self._hit('transfer_failure',p)]
                if self.mode=='pull'and self._distance(p,self.boss['physical'])>9000:
                    self._event(f'pull-miss:{self.round}');self.warning=None;self.mode='transfer';self.due=now+6;self.round+=1;return packets
                return [*packets,*self._hit(self.mode,p)]
            return packets
        if now<self.weak_until:return packets
        if self.phase==0 and now>=self.next_transfer and self.colors:return [*packets,*self._open('pull')]
        if self.phase==1 and now>=self.next_drain:return [*packets,*self._open('drain')]
        if self.phase==2 and now>=self.next_aoe and self.chaos_drop is None:return [*packets,*self._open('aoe')]
        if not self.pending and now>=self.retry:
            if self.chaos_drop is not None:self._request('chaos')
            elif not self.units or self.respawn_at is not None and now>=self.respawn_at:self._request('wave')
            else:
                entry=getattr(r.c.active[0],'entry_skills',None)
                for n in self.units.values():
                    if not n['retired']and n['hp'][0]>0 and now>=n['move_ready']and n['step']is None and now>=npc_shangshan_move_until(n)and not(entry and entry.controlled(n['actor'])):
                        self._request('move',n)
                        if self.pending:break
        return packets


@dataclass(frozen=True)
class WrongTransferHit(YaoshiHit):
    wrong_color:str=''

    def validate(self):
        m=self.controller;r=m.r
        if r.document_mechanics is not m or not m.active()or m.serial!=self.serial or m.mode!='transfer'or r.clock()>=m.due:raise ValueError('错色传毒事件已过期')
        if self.wrong_color==m.staff_color or self.wrong_color not in m.colors or self._distance_invalid():raise ValueError('错色传毒来源已变化')

    def _distance_invalid(self):return self.controller._distance(self.position,self.controller.boss['physical'])>600 or self.controller._controlled()


def attack_options(mid,bid,options):
    if mid not in MAPS or bid!=1:return options
    return [o for o in options if o['skill_id']in(84000,93000,84010,93010,84035,93035)]
