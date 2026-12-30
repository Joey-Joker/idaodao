"""白鹭洲三色花、交替琴剑、伞舞吸附与传花破三师妹。"""
from dataclasses import dataclass,replace
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math,uuid
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from native_dungeon_packets import build_unit_powers,build_npc_stop
from native_dungeon_hazard import HazardHit
from native_dungeon_damage import quote_npc_attack,POLICY
from native_zhenwu_visual_resources import npc_shangshan_cast_until
from skill_protocol import build_cast_visual_probe

COLORS=('white','blue','purple');NAMES={'white':'白','blue':'蓝','purple':'紫'}
MAPS=frozenset((10530,10531))


@lru_cache(maxsize=1)
def resources():
    data=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/bailuzhou.json').read_text(encoding='utf8'))
    if data['schema']!='offline-document-bailuzhou-v1':raise ValueError('白鹭洲机制数据版本不符')
    return data


@dataclass(frozen=True)
class BaiHit(HazardHit):
    kind:str='flowers'

    @property
    def receipt(self):return f'bailuzhou:{self.controller.token}:{self.kind}:{self.serial}'

    def validate(self):
        m=self.controller
        if m.r.document_mechanics is not m or not m.active()or m.serial!=self.serial:raise ValueError('白鹭洲事件来源已变化')
        if not m.hit_inside(self.kind,self.position,self.source_actor):raise ValueError('白鹭洲范围或时机已变化')
        if self.kind!='flowers'and m.r.clock()<npc_shangshan_cast_until(self.source):raise ValueError('白鹭洲来袭来源处于出招限制')

    def quote(self,defender,*,incoming,incoming_modifiers=None):
        self.validate();r=self.controller.r
        if self.kind in('inner','outer','sister'):
            q=quote_npc_attack(self.skill_id,r._npc(self.source),defender,policy=POLICY,rng=r.rng,catalog_data=r._npc_data(),
                aggregate_combo=False,incoming=incoming,incoming_modifiers=incoming_modifiers)
            q.update(environmental=False,document_receipt=self.receipt,hazard_actors=self.actors);return q
        damage=self.damage;block=0.
        if self.ordinary_skill:
            if incoming_modifiers is not None:
                from native_career_damage_modifiers import validate_incoming_quote
                validate_incoming_quote(incoming_modifiers,self.skill_id,r._npc(),defender)
                block=incoming_modifiers.block_chance_override
            if block>=1:damage=int(damage*(1-min(.95,defender.stats.block_absorb)))
        q=HazardHit.quote(replace(self,ordinary_skill=0,damage=damage),defender,incoming=incoming,incoming_modifiers=None)
        q['notes']=['白鹭洲文档三花4000/秒；伞舞、芳华未公开伤害为离线补充。']
        if self.ordinary_skill:q['environmental']=False;q['hits'][0].update(block_chance=block,blocked=block>=1)
        return q

    def committed(self):
        m=self.controller;r=m.r
        if self.receipt not in r.context['casts']:raise ValueError('白鹭洲事件尚未提交')
        m.serial+=1
        if self.kind=='flowers':m.next_flower_tick=r.clock()+1
        elif self.kind=='fragrance':m.fragrance_stacks+=1;m.next_fragrance=r.clock()+30
        elif self.kind=='sister':m.sisters[self.source_actor]['next_attack']=r.clock()+2
        else:m.hit_done=True


class Bailuzhou:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.spec=resources()['encounters'][str(runtime.context['map_id'])]
        self.token=uuid.uuid4().hex;self.serial=1;self.round=0;self.started=None;self.colors=set();self.sources={};self.sisters={}
        self.pending=None;self.retry=0;self.next_flower_tick=0;self.focus_ready=0;self.mode='idle';self.due=0;self.hit_done=False
        self.next_ring=0;self.ring_index=0;self.ring_done=False;self.next_umbrella=0;self.umbrella_done=False
        self.next_fragrance=0;self.fragrance_stacks=0;self.next_sister_buff=0;self.warning=None
        self.boss.setdefault('attack_facts',{})[str(self.spec['pull'])]=dict(attack_has_control=True)

    def active(self):
        r=self.r
        return r.active()and r.boss is self.boss and self.boss['hp'][0]>0 and r.store.state.powers[0][0]>0

    def _cancel_warning(self):
        warning,self.warning=self.warning,None
        if warning is None:return []
        skill,flow=warning
        return [build_cast_visual_probe(skill,self.boss['actor'],flow,routine=0x200)]

    def cleanup(self):
        packets=self._cancel_warning()+[build_npc_leave(n['actor'])for n in self.sources.values()];self.sources={};self.sisters={};self.colors=set();self.pending=None;self.mode='idle'
        return packets

    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):return None
    def block(self,job,position,plan):return None

    def _distance(self,p,q):return math.dist(p[:3],q[:3])if p[3]==q[3]else math.inf

    def project(self,combatant):
        if not self.active()or any(s.startswith('bailuzhou-document:')for s in combatant.adapter_notes):return combatant
        stats=combatant.stats;changes={};r=self.r
        if combatant.actor_id==r.mall.actor:
            if 'blue'in self.colors:stats=replace(stats,external_defense=stats.external_defense*.7,internal_defense=stats.internal_defense*.7)
            if 'purple'in self.colors:stats=replace(stats,external_attack=tuple(v*.7 for v in stats.external_attack),internal_attack=tuple(v*.7 for v in stats.internal_attack))
        elif combatant.actor_id==self.boss['actor']:
            floor=combatant.max_hp*80//100 if not self.sources else combatant.max_hp*30//100 if not(self.ring_done and self.umbrella_done)else 1 if not self.sisters or any(n['hp'][0]>0 for n in self.sisters.values())else 0
            changes['hp_floor']=min(combatant.hp,floor)
        elif combatant.actor_id in self.sisters:
            n=self.sisters[combatant.actor_id];factor=1+n['flower_stacks']*.05
            if not n['flower_open']:changes['hp_damage_multiplier']=0.
            stats=replace(stats,external_attack=tuple(min(2**31-1,v*factor)for v in stats.external_attack),internal_attack=tuple(min(2**31-1,v*factor)for v in stats.internal_attack))
        else:return combatant
        return replace(combatant,stats=stats,adapter_notes=(*combatant.adapter_notes,'bailuzhou-document:白治疗/蓝防御/紫攻击各减30%，白疗愈在实际恢复producer缩放；三师妹传同色解免疫'),**changes)

    def _controlled(self):
        e=getattr(self.r.c.active[0],'entry_skills',None)
        return bool(e and e.controlled(self.r.mall.actor))or self.r.clock()<self.r.document_control.stagger_until

    def state(self):
        if not self.active()or not self.sources:return None
        now=self.r.clock();sample=self.r._sample();point=sample[0]if sample else None;blocked=self._controlled()
        near=lambda n:point is not None and not blocked and self._distance(point,n['physical'])<=400
        ops=[]
        for color,n in self.sources.items():
            ops.append(dict(id='take:'+color,label='沾取'+NAMES[color]+'花（单人）',enabled=bool(near(n)and color not in self.colors)))
            ops.append(dict(id='focus:'+color,label='归入'+NAMES[color]+'花区（单人清色）',enabled=bool(near(n)and now>=self.focus_ready)))
        for actor,n in self.sisters.items():
            color=n['flower_color'];ops.append(dict(id='give:'+str(actor),label='传'+NAMES[color]+'花给'+n['row']['name'],
                enabled=bool(n['hp'][0]>0 and not n['flower_open']and color in self.colors and near(n))))
        text='当前花色：'+('、'.join(NAMES[c]for c in COLORS if c in self.colors)or'无')+' · 白降治疗、蓝降防、紫降攻30%'
        if len(self.colors)==3:text+=' · 三色同身每秒4000伤害'
        if self.mode!='idle':text+=' · '+{'inner':'内圈危险，向外走','outer':'外圈危险，进内圈','pull':'伞舞吸附，准备解控离开','burst':'伞舞近身爆发，立即离开'}[self.mode]+f'（{max(0,self.due-now):.1f}秒）'
        if self.sisters:text+=f' · 芳华{self.fragrance_stacks}层 · 师妹存活{sum(n["hp"][0]>0 for n in self.sisters.values())}/3'
        return dict(token=self.token,round=self.round,title='白鹭洲 · 三色花与师妹',text=text,operations=ops)

    def _commit_event(self,tag):
        r=self.r;receipt=f'bailuzhou:{self.token}:{tag}'
        if receipt in r.context['casts']:raise ValueError('白鹭洲本轮事件已结算')
        draft=copy.deepcopy(r.store.state);draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:];r._commit(draft)

    def interact(self,operation,token,round_id,command_id):
        view=self.state();now=self.r.clock()
        if view is None or token!=self.token or type(round_id)is not int or round_id!=self.round:raise ValueError('白鹭洲机制轮次已变化')
        if not any(o['id']==operation and o['enabled']for o in view['operations']):raise ValueError('请靠近对应花源或师妹，并携带正确花色')
        self._commit_event('interaction:'+command_id);self.round+=1
        action,value=operation.split(':')
        if action=='take':self.colors.add(value);return self.r._notice('沾取'+NAMES[value]+'花；不要将三种颜色同时留在身上。')
        if action=='focus':self.colors={value};self.focus_ready=now+5;return self.r._notice('已归入'+NAMES[value]+'花区，清除其他花色（单人替代）。')
        n=self.sisters[int(value)];color=n['flower_color'];n['flower_open']=True;self.colors.remove(color)
        return self.r._notice(NAMES[color]+'花传给'+n['row']['name']+'，其无敌已解除，可以攻击。')

    def _ground(self,kind):
        r=self.r;points=[dict(key=f'bai:{self.token}:{kind}:{i}',x=s['x'],y=s['y'],layer=self.boss['wire'][3])for i,s in enumerate(self.spec[kind])]
        ticket=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],points,self.boss['wire'][2])
        if ticket:self.pending=dict(kind=kind,points=points,ticket=ticket,deadline=r.clock()+3,answer=None)
        else:self.retry=r.clock()+1

    def _ground_poll(self):
        r=self.r;q=self.pending
        if q is None:return []
        if q['answer']is None:q['answer']=r.terrain.take(q['ticket'])
        answer=q['answer']
        if answer is None and r.clock()<q['deadline']:return []
        rows={p['key']:p for p in(answer or{}).get('points',())if p.get('ok')}
        if answer is None or answer.get('scene',r.scene)!=r.scene or any(p['key']not in rows or
            (rows[p['key']]['x'],rows[p['key']]['y'],rows[p['key']].get('layer',p['layer']))!=(p['x'],p['y'],p['layer'])or
            not all(type(rows[p['key']].get(k))in(int,float)and math.isfinite(rows[p['key']][k])for k in('wire_z','physical_z'))for p in q['points']):
            self.pending=None;self.retry=r.clock()+1;return []
        nodes=[];packets=[]
        for i,(point,spec)in enumerate(zip(q['points'],self.spec[q['kind']])):
            p=rows[point['key']];attrs=spec['attributes'];wire=(p['x'],p['y'],round(p['wire_z']),point['layer']);physical=(p['x'],p['y'],p['physical_z'],point['layer'])
            actor=(2<<48)|int.from_bytes(hashlib.sha256(f'{self.token}:{q["kind"]}:{i}'.encode()).digest()[:6],'big');color=COLORS[i]
            name=NAMES[color]+'花源'if q['kind']=='sources'else attrs['szName'];hp=int(attrs['nMAX_HP']);dp=int(attrs['nMAX_DINGLI'])
            row=dict(boss_id=2,template_id=int(attrs['dwNpcID']),name=name,level=int(attrs['nLevel']),max_hp=hp,skills=[],original_definition=dict(attributes=attrs),position=dict(x=wire[0],y=wire[1],z=wire[2],layer=wire[3]))
            n=dict(row=row,actor=actor,hp=(hp,hp),dingli=(min(dp,int(attrs.get('nINIT_DINGLI',dp))),dp),physical=physical,wire=wire,spawn_physical=physical,spawn_wire=wire,
                step=None,aggro=False,phase=0,next_attack=r.clock()+2,skill_ready={},skill_index=0,last_move=r.clock(),target_is_boss=False,enemy=True,visible=True,service=False,
                owned_facing_radians=0.,owned_facing_verified=True,owned_facing_origin='server-authored flower/sister spawn',flower_color=color,flower_open=False,flower_stacks=0)
            packets.append(build_npc_spawn(NpcSpawn(actor,row['template_id'],*wire[:3],layer=wire[3],name=name,level=row['level'],hp=n['hp']if q['kind']=='sisters'else None,camp=int(attrs['dwGang']),nature=int(attrs['dwAttitude']))))
            if q['kind']=='sisters':packets.append(build_unit_powers(actor,hp=n['hp'],dingli=n['dingli']))
            nodes.append(n)
        draft=copy.deepcopy(r.store.state)
        if q['kind']=='sisters':
            for n in nodes:draft.travel['instance']['hp'][str(n['actor'])]=list(n['hp'])
        receipt=f'bailuzhou:{self.token}:spawn:{q["kind"]}';draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:];r._commit(draft)
        if q['kind']=='sources':
            self.sources={n['flower_color']:n for n in nodes};self.colors={COLORS[int(self.token[:8],16)%3]}
            packets.extend(r._notice('已染上'+NAMES[next(iter(self.colors))]+'花；三花每秒4000，白减治疗、蓝减防、紫减攻各30%。'))
        else:
            self.sisters={n['actor']:n for n in nodes};r.dungeon_units.update(self.sisters);self.next_fragrance=r.clock()+30;self.next_sister_buff=r.clock()+10
            packets.extend(r._notice('三位天香师妹入场；到对应花源取色，再把同色花传给师妹破无敌。'))
        self.pending=None;self.round+=1
        return packets

    def _open(self,mode,delay):
        r=self.r;b=self.boss
        if r.clock()<npc_shangshan_cast_until(b):return []
        packets=r._interrupt_boss_stage(b,r.clock());r._cancel_walk_query();s=b['step']
        if s:
            f=max(0,min(1,(r.clock()-s['begin'])/(s['end_at']-s['begin'])))
            b['physical']=tuple(s['start'][i]+f*(s['end'][i]-s['start'][i])for i in range(3))+(s['start'][3],)
            b['wire']=tuple(round(b['wire'][i]+f*(s['wire_end'][i]-b['wire'][i]))for i in range(3))+(b['wire'][3],)
        b['step']=None;self.mode=mode;self.due=r.clock()+delay;self.hit_done=False;self.round+=1
        sid=self.spec[mode];self.warning=(sid,(r.flow+1)&65535)
        return [*packets,build_npc_stop(b['actor'],tuple(round(v)for v in b['wire']),b['owned_facing_radians']),
            build_cast_visual_probe(sid,b['actor'],self.warning[1],routine=0x21),*r._notice({'inner':'琴剑绝鸣：内圈危险，出10米！','outer':'琴剑绝鸣：外圈危险，回10米内！',
            'pull':'伞舞旋吸附将至，准备解控离开中心！','burst':'伞舞旋爆发，立即离开10米范围！'}[mode])]

    def hit_inside(self,kind,point,actor=0):
        r=self.r;now=r.clock()
        if kind=='flowers':return len(self.colors)==3 and now>=self.next_flower_tick
        if kind=='fragrance':return bool(self.sisters)and now>=self.next_fragrance
        if kind=='sister':
            n=self.sisters.get(actor);return n is not None and n['hp'][0]>0 and now>=n['next_attack']and self._distance(point,n['physical'])<=320
        if kind!=self.mode or now<self.due:return False
        p=self.boss['physical']
        if point[3]!=p[3]or abs(point[2]-p[2])>2200:return False
        d=math.dist(point[:2],p[:2])
        if kind=='inner':return d<=1000
        if kind=='outer':return 1000<d<=3000
        return d<=3000 if kind=='pull'else d<=1000

    def _hit(self,kind,point,actor=0):
        r=self.r;sid=62105 if kind=='sister'else self.spec[kind]
        damage=4000 if kind=='flowers'else r.store.state.powers[0][1]if kind=='burst'else min(2**31-1,r.store.state.powers[0][1]*(10+2*(self.fragrance_stacks+1))//100)if kind=='fragrance'else 0
        hit=BaiHit(self,self.serial,(actor or self.boss['actor'],),tuple(point),damage,skill_id=sid,source_actor=actor or self.boss['actor'],
            ordinary_skill=sid if kind in('inner','outer','pull','burst','sister')else 0,kind=kind)
        return r._attack(point,environment=hit)

    def _impact(self,point):
        r=self.r;packets=[]
        if r.clock()<npc_shangshan_cast_until(self.boss):
            mode=self.mode;skill=self.spec[mode]
            self._commit_event('cast-cancel:'+str(self.round))
            self.mode='idle';self.round+=1
            if mode in ('inner','outer'):self.next_ring=r.clock()+20
            else:self.next_umbrella=r.clock()+25
            ground=r.document_control.ground
            if mode=='pull'and ground and ground['key']==(r.instance,id(self.boss),skill,r.flow):
                r.document_control.ground=None
            return self._cancel_warning()
        if not self.hit_done:
            if self.hit_inside(self.mode,point):
                packets.extend(self._hit(self.mode,point))
                if not self.hit_done:return packets
            else:
                self._commit_event('miss:'+str(self.serial));self.serial+=1;self.hit_done=True
                packets.append(build_cast_visual_probe(self.spec[self.mode],self.boss['actor'],(r.flow+1)&65535,routine=0x101))
        if not self.active():return packets
        if self.mode in('inner','outer'):
            self.ring_index+=1
            if self.ring_index<4 and r.clock()>=npc_shangshan_cast_until(self.boss):
                return [*packets,*self._open('outer'if self.mode=='inner'else'inner',1.5)]
            if self.ring_index==4:self.ring_done=True
            self.next_ring=r.clock()+20
        elif self.mode=='pull':
            if r.clock()>=npc_shangshan_cast_until(self.boss):return [*packets,*self._open('burst',1.5)]
            self.next_umbrella=r.clock()+25
        else:self.umbrella_done=True;self.next_umbrella=r.clock()+25
        self.mode='idle';self.round+=1;self.warning=None
        return packets

    def poll(self):
        if not self.active()or not self.boss['aggro']:return []
        r=self.r;now=r.clock();sample=r._sample()
        if sample is None:return []
        point=sample[0];packets=[]
        if self.started is None:self.started=now;self.next_ring=now+3;self.next_umbrella=now+10;self.next_flower_tick=now+1
        if self.mode!='idle'and (now<npc_shangshan_cast_until(self.boss)or self.mode=='pull'and r.document_control.ground):
            return self._impact(point)
        if self.pending:
            packets.extend(self._ground_poll())
            if packets:return packets
        if not self.sources:
            if not self.pending and now>=self.retry:self._ground('sources')
            return packets
        if self.hit_inside('flowers',point):packets.extend(self._hit('flowers',point))
        if packets or not self.active():return packets
        phase=r._npc_phase()
        if phase==2 and not self.sisters and not self.pending and now>=self.retry:self._ground('sisters')
        if self.sisters:
            if now>=self.next_sister_buff:
                self._commit_event('sister-buff:'+str(self.serial));self.serial+=1;self.next_sister_buff=now+10
                for n in self.sisters.values():
                    if n['hp'][0]>0:n['flower_stacks']+=1
            if now>=npc_shangshan_cast_until(self.boss)and self.hit_inside('fragrance',point):
                before=self.serial;hit_packets=self._hit('fragrance',point)
                if self.serial!=before:packets.append(build_cast_visual_probe(self.spec['fragrance'],self.boss['actor'],r.flow,routine=0x101))
                packets.extend(hit_packets)
            if packets or not self.active():return packets
            entry=getattr(r.c.active[0],'entry_skills',None)
            for actor,n in self.sisters.items():
                if not self.active():return packets
                if not self.hit_inside('sister',point,actor)or entry and entry.controlled(actor,include_npc_suppression=False):continue
                if r.clock()<npc_shangshan_cast_until(n):
                    origin=n['physical'];direction=math.atan2(point[1]-origin[1],point[0]-origin[0])
                    r.flow=(r.flow+1)&65535
                    packets.append(build_cast_visual_probe(62105,actor,r.flow,routine=0x101,caster_direction=direction))
                    n['next_attack']=r.clock()+2
                else:packets.extend(self._hit('sister',point,actor))
                if packets:return packets
        if not self.active():return packets
        if self.mode!='idle':return [*packets,*self._impact(point)]if now>=self.due else packets
        if phase>=1 and now>=npc_shangshan_cast_until(self.boss):
            if now>=self.next_umbrella:return [*packets,*self._open('pull',1)]
            if now>=self.next_ring:self.ring_index=0;return [*packets,*self._open('inner',1.5)]
        return packets


def attack_options(mid,bid,options):
    if mid not in MAPS or bid!=2:return options
    return [o for o in options if o['skill_id']in(89200,90451)]
