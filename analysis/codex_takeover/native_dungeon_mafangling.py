"""马芳玲：八秒吸力接刀阵、噬魂、反弹窗口和原护卫实体。"""
from dataclasses import dataclass,replace
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math,uuid
from npc_protocol import NpcSpawn,build_npc_spawn
from native_dungeon_packets import build_unit_powers,build_npc_move,build_npc_walk_speed,build_npc_stop
from native_dungeon_hazard import HazardHit
from native_zhenwu_visual_resources import npc_shangshan_cast_until, npc_shangshan_move_until, npc_shangshan_skill_out
from skill_protocol import build_cast_visual_probe

MAPS=frozenset((10352,10353))


@lru_cache(maxsize=1)
def resources():
    data=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/mafangling.json').read_text(encoding='utf8'))
    if data['schema']!='offline-document-mafangling-v1':raise ValueError('马芳玲机制数据版本不符')
    return data


@dataclass(frozen=True)
class MaHit(HazardHit):
    kind:str='pull'

    @property
    def receipt(self):return f'mafangling:{self.controller.token}:{self.kind}:{self.serial}'

    def validate(self):
        m=self.controller
        if m.r.document_mechanics is not m or not m.active()or self.serial!=m.serial:raise ValueError('马芳玲事件来源已变化')
        if not m.hit_inside(self.kind,self.position,self.source_actor):raise ValueError('马芳玲事件时机/范围已变化')
        if (self.kind in ('pull','cross','star')and m._cast_blocked(self.kind)
                or self.kind in ('guard','tiger')and m.r.clock()<npc_shangshan_cast_until(self.source)):
            raise ValueError('马芳玲来袭来源处于出招限制')

    def quote(self,defender,*,incoming,incoming_modifiers=None):
        m=self.controller;r=m.r
        if self.kind=='guard':return super().quote(defender,incoming=incoming,incoming_modifiers=incoming_modifiers)
        block=0.;damage=self.damage
        if self.ordinary_skill:
            if incoming_modifiers is not None:
                from native_career_damage_modifiers import validate_incoming_quote
                validate_incoming_quote(incoming_modifiers,self.skill_id,r._npc(self.source),defender)
            block=incoming_modifiers.block_chance_override if incoming_modifiers is not None else 0.
            if block>=1:damage=int(damage*(1-min(.95,defender.stats.block_absorb)))
        plan=HazardHit.quote(replace(self,ordinary_skill=0,damage=damage),defender,incoming=incoming,incoming_modifiers=None)
        plan['notes']=['马芳玲文档机制，原招式载体，未公开伤害/间隔按离线规则补充。']
        if self.ordinary_skill:
            plan['environmental']=False
            plan['hits'][0].update(block_chance=block,blocked=block>=1)
        return plan

    def committed(self):
        m=self.controller
        if self.receipt not in m.r.context['casts']:raise ValueError('马芳玲事件尚未提交')
        m.serial+=1;now=m.r.clock()
        if self.kind=='soul':m.soul_tick=now+1
        elif self.kind=='vortex':m.vortex_tick=now+1
        elif self.kind in('guard','tiger','flute'):m.units[self.source_actor]['next_attack']=now+(3 if self.kind=='flute'else 2)
        else:m.hit_done=True


class Mafangling:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.spec=resources()['encounters'][str(runtime.context['map_id'])]
        self.token=uuid.uuid4().hex;self.serial=1;self.round=0;self.started=None;self.mode='idle';self.due=0;self.hit_done=False
        self.next_combo=0;self.combo_at=0;self.vortex_tick=0;self.direction=0
        self.next_soul=0;self.soul_until=0;self.soul_tick=0;self.next_dart=0;self.broken_until=0;self.shield=False
        self.units={};self.guard_index=0;self.pending=None;self.retry=0;self.warnings=()
        self.boss.setdefault('attack_facts',{})[str(self.spec['pull'])]=dict(attack_has_control=True)

    def active(self):
        r=self.r
        return r.active()and r.boss is self.boss and self.boss['hp'][0]>0 and r.store.state.powers[0][0]>0

    def _cancel_warnings(self):
        warnings,self.warnings=self.warnings,()
        return [build_cast_visual_probe(skill,self.boss['actor'],flow,routine=0x200,caster_direction=angle)
                for skill,flow,angle in warnings]

    def cleanup(self):
        packets=self._cancel_warnings()
        self.units={};self.pending=None;self.mode='idle';self.soul_until=0;self.shield=False
        return packets

    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):return None
    def block(self,job,position,plan):return None

    def _distance(self,point,node=None):
        p=(node or self.boss)['physical']
        return math.dist(point[:3],p[:3])if point[3]==p[3]else math.inf

    def project(self,combatant):
        if not self.active()or combatant.actor_id!=self.boss['actor']or not self.shield or self.r.clock()<self.broken_until:return combatant
        if any(n.startswith('mafangling-document:')for n in combatant.adapter_notes):return combatant
        return replace(combatant,hp_damage_multiplier=combatant.hp_damage_multiplier*.2,
            adapter_notes=(*combatant.adapter_notes,'mafangling-document:离线反弹阶段80%减伤，成功反弹移除15秒'))

    def state(self):
        if not self.active()or self.started is None:return None
        now=self.r.clock();sample=self.r._sample();near=sample and self._distance(sample[0])<=8500
        labels={'idle':'正在交战','pull':'乾坤倒转','vortex':'吸力持续伤害','cross':'十字刀光','star':'米字刀光','mark':'手里剑点名，尚未出手','reflect':'手里剑已出手，立即反弹'}
        return dict(token=self.token,round=self.round,title='马芳玲 · 刀阵与反弹',
            text=labels[self.mode]+(f' · 剩余{max(0,self.due-now):.1f}秒'if self.mode!='idle'else'')+
                (f' · 青龙噬魂{math.ceil(self.soul_until-now)}秒，请远离队友'if now<self.soul_until else'')+
                (' · 减伤80%'if self.shield and now>=self.broken_until else'')+
                f' · 护卫已入场{self.guard_index}/3',
            operations=[dict(id='reflect',label='反弹手里剑（离线交互）',enabled=bool(near and self.mode=='reflect'and now<self.due))])

    def _receipt(self,label):
        r=self.r;receipt=f'mafangling:{self.token}:{label}'
        if receipt in r.context['casts']:raise ValueError('本轮马芳玲事件已经结算')
        draft=copy.deepcopy(r.store.state);draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:]
        r._commit(draft)

    def interact(self,operation,token,round_id,command_id):
        view=self.state()
        if view is None or token!=self.token or type(round_id)is not int or round_id!=self.round:raise ValueError('马芳玲机制轮次已变化')
        if operation!='reflect'or not view['operations'][0]['enabled']:raise ValueError('必须等手里剑出手，在本轮窗口内反弹')
        self._receipt('reflect:'+command_id);self.broken_until=self.r.clock()+15
        self.r.emit('dungeon_mafangling_reflected',instance=self.r.instance,round=self.round,shield_removed_seconds=15)
        return [*self._open('idle',0),*self.r._notice('手里剑反弹成功，马芳玲减伤已破除，15秒输出窗口！')]

    def _skill(self,kind):
        return self.spec['dart']if kind in('mark','reflect')else self.spec['blade']if kind in('cross','star')else self.spec['pull']if kind=='vortex'else self.spec[kind]

    def _cast_blocked(self,kind):
        r=self.r;now=r.clock()
        return now<npc_shangshan_cast_until(self.boss) and npc_shangshan_skill_out(
            self.boss,r._npc_data()['nodes'][str(self._skill(kind))],now)[0]=='All'

    def _open(self,mode,delay):
        if mode not in ('idle','vortex')and self._cast_blocked(mode):
            if self.mode=='idle':return []
            mode,delay='idle',0
        self.mode=mode;self.due=self.r.clock()+delay;self.hit_done=False;self.round+=1;self.warnings=()
        if mode in('idle','vortex'):return []
        r=self.r;b=self.boss;packets=r._interrupt_boss_stage(b,r.clock());r._cancel_walk_query()
        s=b['step']
        if s is not None:
            f=max(0,min(1,(r.clock()-s['begin'])/(s['end_at']-s['begin'])))
            b['physical']=tuple(s['start'][i]+f*(s['end'][i]-s['start'][i])for i in range(3))+(s['start'][3],)
            b['wire']=tuple(round(b['wire'][i]+f*(s['wire_end'][i]-b['wire'][i]))for i in range(3))+(b['wire'][3],)
        b['step']=None
        if mode=='pull':
            self.combo_at=r.clock();self.next_combo=r.clock()+40
            sample=r._sample();self.direction=math.atan2(sample[0][1]-b['physical'][1],sample[0][0]-b['physical'][0])
        packets.append(build_npc_stop(b['actor'],tuple(round(v)for v in b['wire']),b['owned_facing_radians']))
        angles=[self.direction]
        if mode in('cross','star'):angles=[self.direction+i*math.pi/(2 if mode=='cross'else 4)for i in range(4 if mode=='cross'else 8)]
        if mode!='reflect':
            self.warnings=tuple((self._skill(mode),(r.flow+i+1)&65535,angle)for i,angle in enumerate(angles))
        packets.extend(build_cast_visual_probe(self._skill(mode),b['actor'],(r.flow+i+1)&65535,
            routine=0x101 if mode=='reflect'else 0x21,caster_direction=angle)for i,angle in enumerate(angles))
        labels={'pull':'乾坤倒转！用解控脱离并远离中心，8秒后刀阵落下。','cross':'无边杀戮：十字刀光即将落下，走进空档！',
            'star':'无边杀戮：米字刀光，退到边缘或走进空档！','mark':'你被手里剑标记；等飞镖出手，提前反弹无效。',
            'reflect':'手里剑出手！1.2秒内在离线导航反弹。'}
        return [*packets,*r._notice(labels[mode])]

    def hit_inside(self,kind,point,actor=0):
        now=self.r.clock()
        if kind=='soul':return now<self.soul_until and now>=self.soul_tick
        if kind in('guard','tiger','flute'):
            n=self.units.get(actor)
            return n is not None and n['hp'][0]>0 and now>=n['next_attack']and self._distance(point,n)<=(2000 if kind=='flute'else 320)
        if kind=='vortex':return self.mode=='vortex'and now>=self.vortex_tick and self._distance(point)<=2000
        if kind!=self.mode or now<self.due:return False
        if kind in('pull','reflect'):return self._distance(point)<=8500
        if kind in('cross','star'):
            b=self.boss['physical']
            if point[3]!=b[3]or abs(point[2]-b[2])>500:return False
            dx,dy=point[0]-b[0],point[1]-b[1]
            for i in range(4 if kind=='cross'else 8):
                a=self.direction+i*math.pi/(2 if kind=='cross'else 4)
                along=dx*math.cos(a)+dy*math.sin(a);side=dy*math.cos(a)-dx*math.sin(a)
                if 0<=along<=4500 and abs(side)<=250:return True
        return False

    def _hit(self,kind,point,actor=0):
        r=self.r;maximum=r.store.state.powers[0][1]
        damage=0 if kind=='pull'else 2500 if kind=='tiger'else 1500 if kind=='flute'else max(1,maximum//25)if kind=='soul'else max(1,maximum//20)if kind=='vortex'else maximum if kind in('cross','star')else maximum*3//4
        skill=62105 if kind in('guard','tiger','flute')else self._skill(kind)
        hit=MaHit(self,self.serial,(actor or self.boss['actor'],),tuple(point),damage,skill_id=skill,source_actor=actor or self.boss['actor'],
            ordinary_skill=skill if kind in('pull','guard','tiger','reflect')else 0,kind=kind)
        return r._attack(point,environment=hit)

    def _impact(self,point):
        packets=[]
        if not self.hit_done:
            if self.hit_inside(self.mode,point):
                packets.extend(self._hit(self.mode,point))
                if not self.hit_done:return packets
            else:self._receipt(f'miss:{self.mode}:{self.serial}');self.serial+=1;self.hit_done=True
        if self.mode in('cross','star'):
            angles=[self.direction+i*math.pi/(2 if self.mode=='cross'else 4)for i in range(4 if self.mode=='cross'else 8)]
            packets.extend(build_cast_visual_probe(self.spec['blade'],self.boss['actor'],(self.r.flow+i+1)&65535,routine=0x101,caster_direction=a)for i,a in enumerate(angles))
        if not self.active():return packets
        if self.mode=='pull':
            self.vortex_tick=self.r.clock()+1
            return [*packets,*self._open('vortex',max(0,self.combo_at+7-self.r.clock()))]
        if self.mode=='cross':return [*packets,*self._open('star',1)]
        if self.mode=='reflect':packets.extend(self.r._notice('手里剑未反弹，减伤仍在；等待下一次出手。'))
        return [*packets,*self._open('idle',0)]

    def _ground(self,kind,items):
        r=self.r;points=[dict(key=f'ma:{self.token}:{kind}:{i}',x=round(x),y=round(y),layer=self.boss['wire'][3])for i,(_,x,y)in enumerate(items)]
        ticket=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],points,self.boss['wire'][2])
        if ticket:self.pending=dict(kind=kind,items=items,points=points,ticket=ticket,deadline=r.clock()+3,answer=None,
            origin={actor:(id(self.units[actor]),self.units[actor]['physical'])for actor,_,_ in items}if kind=='move'else {})
        else:self.retry=r.clock()+1

    def _ground_poll(self):
        r=self.r;q=self.pending
        if q is None:return []
        if q['answer']is None:q['answer']=r.terrain.take(q['ticket'])
        answer=q['answer']
        if answer is None and r.clock()<q['deadline']:return []
        rows={p['key']:p for p in(answer or{}).get('points',())if p.get('ok')}
        if answer is None or answer.get('scene',r.scene)!=r.scene or any(p['key']not in rows or(rows[p['key']]['x'],rows[p['key']]['y'],rows[p['key']].get('layer',p['layer']))!=(p['x'],p['y'],p['layer'])
                or not all(type(rows[p['key']].get(k))in(int,float)and math.isfinite(rows[p['key']][k])for k in('wire_z','physical_z'))for p in q['points']):
            self.pending=None;self.retry=r.clock()+1;return []
        packets=[];created=[]
        for (spec,_,_),query in zip(q['items'],q['points']):
            p=rows[query['key']];wire=(round(p['x']),round(p['y']),round(p['wire_z']),query['layer']);physical=(p['x'],p['y'],p['physical_z'],query['layer'])
            if q['kind']=='move':
                n=self.units[spec];entry=getattr(r.c.active[0],'entry_skills',None)
                if n['hp'][0]<=0 or n['step']is not None or r.clock()<npc_shangshan_move_until(n)or(entry is not None and entry.controlled(n['actor'])):continue
                if q['origin'][spec]!=(id(n),n['physical'])or physical[3]!=n['physical'][3]or abs(physical[2]-n['physical'][2])>80:continue
                speed=int(n['row']['original_definition']['attributes']['nBattleSpeed']);distance=math.dist(n['physical'][:2],physical[:2])
                if distance<=1:continue
                angle=math.atan2(physical[1]-n['physical'][1],physical[0]-n['physical'][0])
                packets.extend((build_npc_walk_speed(n['actor'],speed),build_npc_move(n['actor'],n['wire'],wire,angle,speed=speed)))
                n['step']=dict(start=n['physical'],end=physical,wire_end=wire,begin=r.clock(),end_at=r.clock()+distance/speed)
                continue
            attrs=spec['attributes'];template=int(attrs['dwNpcID']);hp=int(attrs['nMAX_HP']);dp=int(attrs['nMAX_DINGLI'])
            actor=(2<<48)|int.from_bytes(hashlib.sha256(f'{self.token}:{template}:{self.guard_index}'.encode()).digest()[:6],'big')
            row=dict(boss_id=3,template_id=template,name=spec['name'],level=int(attrs['nLevel']),max_hp=hp,skills=[],original_definition=dict(attributes=attrs),
                position=dict(x=wire[0],y=wire[1],z=wire[2],layer=wire[3]))
            n=dict(row=row,actor=actor,hp=(hp,hp),dingli=(min(dp,int(attrs.get('nINIT_DINGLI',dp))),dp),physical=physical,wire=wire,
                spawn_physical=physical,spawn_wire=wire,step=None,aggro=True,phase=0,next_attack=r.clock()+1,skill_ready={},skill_index=0,last_move=r.clock(),
                target_is_boss=False,enemy=True,visible=True,service=False,owned_facing_radians=0.,owned_facing_verified=True,owned_facing_origin='server-authored guard spawn',ma_kind=spec['kind'])
            packets.extend((build_npc_spawn(NpcSpawn(actor,template,*wire[:3],layer=wire[3],name=spec['name'],level=row['level'],hp=n['hp'],camp=int(attrs['dwGang']),nature=int(attrs['dwAttitude']))),
                build_unit_powers(actor,hp=n['hp'],dingli=n['dingli'])))
            created.append(n)
        if q['kind']=='spawn':
            draft=copy.deepcopy(r.store.state)
            for n in created:draft.travel['instance']['hp'][str(n['actor'])]=list(n['hp'])
            r._commit(draft)
            for n in created:self.units[n['actor']]=n;r.dungeon_units[n['actor']]=n
            self.guard_index+=1
            packets.extend(r._notice('、'.join(n['row']['name']for n in created)+'参战；优先击败当前兄弟，老虎可通过走位拉开。'))
            if any(n['ma_kind']=='flute'for n in created):packets.extend(r._notice('马天笛乐曲压制：20米内每3秒1500基础伤害，控制或击杀他可停止。'))
        self.pending=None;self.retry=r.clock()+.25
        return packets

    def _units_poll(self,point):
        r=self.r;now=r.clock();entry=getattr(r.c.active[0],'entry_skills',None)
        packets=[]
        for n in self.units.values():
            if n['step']is not None and not(entry is not None and entry.controlled(n['actor'],include_npc_suppression=False)):
                s=n['step'];f=max(0,min(1,(now-s['begin'])/(s['end_at']-s['begin'])))
                n['physical']=tuple(s['start'][i]+f*(s['end'][i]-s['start'][i])for i in range(3))+(s['start'][3],)
                if now<npc_shangshan_move_until(n):
                    n['wire']=tuple(round(n['wire'][i]+f*(s['wire_end'][i]-n['wire'][i]))for i in range(3))+(n['wire'][3],)
                    n['step']=None;packets.append(build_npc_stop(n['actor'],n['wire'],n['owned_facing_radians']))
                elif f==1:n['wire']=s['wire_end'];n['step']=None
        if packets:return packets
        packets.extend(self._ground_poll())
        if packets:return packets
        if not self.pending and now>=self.retry and self.guard_index<3 and not any(n['hp'][0]>0 and n['ma_kind']!='tiger'for n in self.units.values()):
            threshold=(60,45,30)[self.guard_index]
            if self.boss['hp'][0]*100<=self.boss['hp'][1]*threshold:
                specs=[self.spec['guards'][self.guard_index]]
                if self.guard_index==2:specs.append(self.spec['tiger'])
                p=self.boss['physical'];self._ground('spawn',[(s,p[0]+400+i*200,p[1]+400)for i,s in enumerate(specs)])
        for n in self.units.values():
            if not self.active():return packets
            if n['hp'][0]<=0 or(entry is not None and entry.controlled(n['actor'],include_npc_suppression=False)):continue
            kind=n['ma_kind']
            if self.hit_inside(kind,point,n['actor']):
                if kind=='flute'or now>=npc_shangshan_cast_until(n):packets.extend(self._hit(kind,point,n['actor']))
                else:
                    origin=n['physical'];direction=math.atan2(point[1]-origin[1],point[0]-origin[0])
                    r.flow=(r.flow+1)&65535
                    packets.append(build_cast_visual_probe(62105,n['actor'],r.flow,routine=0x101,caster_direction=direction))
                    n['next_attack']=r.clock()+2
            if packets:return packets
            if kind!='flute'and now>=npc_shangshan_move_until(n)and n['step']is None and not self.pending and now>=self.retry and point[3]==n['physical'][3]:
                dx,dy=point[0]-n['physical'][0],point[1]-n['physical'][1];distance=math.hypot(dx,dy);length=min(300,max(0,distance-250))
                if length>1:self._ground('move',[(n['actor'],n['physical'][0]+dx*length/distance,n['physical'][1]+dy*length/distance)])
        return packets

    def poll(self):
        if not self.active()or not self.boss['aggro']:return []
        r=self.r;now=r.clock();sample=r._sample()
        if sample is None:return []
        point=sample[0];packets=[]
        if self.started is None:self.started=now;self.next_combo=now+5;self.next_soul=now+10;self.next_dart=now+5
        if self.mode in ('pull','cross','star','mark')and self._cast_blocked(self.mode):
            skill=self._skill(self.mode);ground=r.document_control.ground
            self._receipt(f'cast-cancel:{self.round}')
            if self.mode=='pull'and ground and ground['key']==(r.instance,id(self.boss),skill,r.flow):
                r.document_control.ground=None
            packets=self._cancel_warnings()
            self._open('idle',0)
            return packets
        if self.mode=='pull'and r.document_control.ground:return self._impact(point)
        packets.extend(self._units_poll(point))
        if packets or not self.active():return packets
        phase=r._npc_phase()
        if phase==0 and now>=self.next_soul and now>=self.soul_until and not self._cast_blocked('soul'):
            self._receipt('soul-mark:'+str(self.serial));self.serial+=1;self.soul_until=now+12;self.soul_tick=now+1;self.next_soul=now+25
            packets.extend(r._notice('青龙噬魂点名：12秒持续失血，请远离队友。'))
        if packets:return packets
        if self.hit_inside('soul',point):packets.extend(self._hit('soul',point))
        if packets or not self.active():return packets
        if self.mode=='vortex'and now<self.due and self.hit_inside('vortex',point):packets.extend(self._hit('vortex',point))
        if packets or not self.active():return packets
        if self.mode=='idle':
            if phase>=1 and now>=self.next_dart and not self._cast_blocked('mark'):
                self.shield=now>=self.broken_until;self.next_dart=now+20;return [*packets,*self._open('mark',3)]
            if now>=self.next_combo:return [*packets,*self._open('pull',.5)]
            return packets
        if now<self.due:return packets
        if self.mode=='vortex':return [*packets,*self._open('cross',max(0,self.combo_at+8-now))]
        if self.mode=='mark':return [*packets,*self._open('reflect',1.2)]
        return [*packets,*self._impact(point)]


def attack_options(mid,bid,options):
    if mid not in MAPS or bid!=3:return options
    return [o for o in options if o['skill_id']in(79265,79270,82000,82005)]
