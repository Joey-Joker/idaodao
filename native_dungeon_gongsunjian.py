"""公孙剑文档剑意、三剑、风雷与五层连追；实际职业/地形/Store统一结算。"""
from dataclasses import dataclass,replace
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,math,uuid
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from native_buff_protocol import build_buff_add
from native_dungeon_packets import build_unit_powers,build_npc_move,build_npc_stop,build_npc_walk_speed
from native_dungeon_hazard import HazardHit
from native_dungeon_damage import quote_npc_attack,POLICY
from native_dungeon_control import ESCAPES
from native_zhenwu_visual_resources import npc_shangshan_cast_until, npc_shangshan_move_until, npc_shangshan_skill_out
from skill_protocol import build_cast_visual_probe

MAPS=frozenset((10530,10531));NAMES={'cloud':'云台','fan':'雁回（原落雁）','clone':'朝阳'}


@lru_cache(maxsize=1)
def resources():
    data=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/gongsunjian.json').read_text(encoding='utf8'))
    if data['schema']!='offline-document-gongsunjian-v1':raise ValueError('公孙剑机制数据版本不符')
    return data


@dataclass(frozen=True)
class GongsunHit(HazardHit):
    kind:str='rain'

    @property
    def receipt(self):return f'gongsunjian:{self.controller.token}:{self.kind}:{self.serial}'

    def validate(self):
        m=self.controller
        if m.r.document_mechanics is not m or not m.active()or m.serial!=self.serial:raise ValueError('公孙剑伤害来源已变化')
        if self.kind!='unit'and m._boss_controlled():raise ValueError('公孙剑已受控，本次攻击中断')
        if not m.hit_inside(self.kind,self.position,self.source_actor):raise ValueError('公孙剑命中范围或时间已变化')
        if m._skill_out(self.skill_id,self.source) is not None:raise ValueError('公孙剑来袭仅允许表现或已取消')

    def quote(self,defender,*,incoming,incoming_modifiers=None):
        self.validate();r=self.controller.r
        if self.kind not in('charge','finish'):
            data=r._npc_data()
            if self.kind in('cloud','blade'):
                node=copy.deepcopy(data['nodes'][str(self.skill_id)]);shape=node['selection']
                from native_all_dungeon_attacks import _geometry
                geometry=_geometry(self.skill_id)
                reach=5500 if self.kind=='blade'else math.sqrt((geometry['range']+abs(geometry['distanceOffset']))**2+(geometry['width']/2)**2+geometry['height']**2)
                shape['distanceMax']=max(shape.get('distanceMax',0),reach)
                data=dict(data,nodes=dict(data['nodes'],**{str(self.skill_id):node}))
            q=quote_npc_attack(self.skill_id,r._npc(self.source),defender,policy=POLICY,rng=r.rng,catalog_data=data,aggregate_combo=False,incoming=incoming,incoming_modifiers=incoming_modifiers)
            q.update(environmental=False,document_receipt=self.receipt,hazard_actors=self.actors);return q
        block=0.;damage=self.damage
        if incoming_modifiers is not None:
            from native_career_damage_modifiers import validate_incoming_quote
            validate_incoming_quote(incoming_modifiers,self.skill_id,r._npc(self.source),defender)
            block=incoming_modifiers.block_chance_override
            if block>=1:damage=int(damage*(1-min(.95,defender.stats.block_absorb)))
        q=HazardHit.quote(replace(self,ordinary_skill=0,damage=damage),defender,incoming=incoming,incoming_modifiers=None)
        q.update(environmental=False);q['hits'][0].update(block_chance=block,blocked=block>=1)
        q['notes']=['公孙剑风雷冰冻/追斩与云台控制为文档离线对应，保留真实普通来袭保护。']
        return q

    def committed(self,plan):
        m=self.controller
        if self.receipt not in m.r.context['casts']:raise ValueError('公孙剑伤害尚未提交')
        m.serial+=1
        if self.kind=='unit':m.units[self.source_actor]['next_attack']=m.r.clock()+2;return
        m.hit_done=True;m.connected=any(h['hit']for h in plan['hits'])
        m.blocked=any(h.get('blocked')for h in plan['hits'])
        if self.kind=='blade'and m.connected:m.stacks+=1


class Gongsunjian:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.spec=resources()['encounters'][str(runtime.context['map_id'])]
        self.token=uuid.uuid4().hex;self.serial=1;self.round=0;self.started=None;self.stacks=0
        self.mode='idle';self.due=0;self.opened=0;self.hit_done=False;self.connected=False;self.blocked=False;self.direction=0.;self.warning=None
        self.origin=None;self.target=None;self.dash_kind=None;self.pending=None;self.retry=0;self.objects={};self.units={};self.spawn_serial=0
        self.drawn=[];self.next_draw=0;self.basic_index=0;self.effect_index=0;self.next_skill=0;self.next_effect=0;self.next_charge=0;self.next_feiyan=0
        self.done=set();self.charge_done=False;self.effect_done=False;self.double_done=False;self.feiyan_index=0;self.five_index=0;self.feiyan_count=0
        self.final_effects=set();self.rain_index=0;self.cloud_index=0;self.fall_point=None
        self.third_at=-math.inf;self.seen={key:id(cast)for key,cast in runtime.casts.items()if cast['charged']and cast['accepted']}
        self.boss.setdefault('attack_facts',{}).update({str(self.spec['skills'][k]):dict(attack_has_control=True,counterable=True)for k in('charge','cloud','five')})
        self.boss['attack_facts'].update({str(sid):dict(attack_has_control=True,counterable=True)for sid in(*self.spec['five'],*self.spec['cloud'])})

    def active(self):
        r=self.r
        return r.active()and r.boss is self.boss and self.boss['hp'][0]>0 and r.store.state.powers[0][0]>0

    def cleanup(self):
        packets=self._cancel_warning()+[build_npc_leave(n['actor'])for n in self.objects.values()if n['visible']]
        self.objects={};self.units={};self.pending=None;self.mode='idle';self.third_at=-math.inf
        return packets

    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):return None
    def block(self,job,position,plan):return None

    def _distance(self,p,q):return math.dist(p[:3],q[:3])if p[3]==q[3]else math.inf

    def _boss_controlled(self):
        entry=getattr(self.r.c.active[0],'entry_skills',None)
        return bool(entry and entry.controlled(self.boss['actor'],include_npc_suppression=False))

    def _skill_out(self,skill,source):
        now=self.r.clock()
        if now>=npc_shangshan_cast_until(source):return None
        return npc_shangshan_skill_out(source,self.r._npc_data()['nodes'].get(str(skill)),now)[0]

    def _effect_only(self,skill,source,direction):
        r=self.r
        self._event(f'visual-only:{self.serial}:{skill}');self.serial+=1
        r.flow=(r.flow+1)&65535
        return build_cast_visual_probe(skill,source['actor'],r.flow,routine=0x101,caster_direction=direction)

    def _finish_rain_visual(self,skill,direction):
        visual=self._effect_only(skill,self.boss,direction)
        self.warning=None;self.direction=direction;self.mode='idle';self.next_skill=self.r.clock()+3;self.round+=1
        return [visual]

    def _cancel_warning(self):
        if self.warning is None:return []
        sid,flow,direction=self.warning
        packet=build_cast_visual_probe(sid,self.boss['actor'],flow,routine=0x200,caster_direction=direction)
        self.warning=None
        return [packet]

    def _cancel_script_cast(self,skill,now):
        self._event(f'controlled:{self.round}')
        packets=self._hold()
        self.mode='idle';self.round+=1;self.next_skill=now+3
        self.next_charge=max(self.next_charge,now+5);self.next_effect=max(self.next_effect,now+5);self.next_feiyan=max(self.next_feiyan,now+5)
        if self.pending and self.pending['kind']=='dash':self.pending=None
        return [*packets,*self._cancel_warning()]

    def project(self,combatant):
        if not self.active()or combatant.actor_id!=self.boss['actor']or 'gongsunjian-document'in combatant.adapter_notes:return combatant
        factor=1+.1*self.stacks;s=combatant.stats
        floor=combatant.max_hp*60//100 if len(self.done)<4 or not self.drawn else combatant.max_hp*30//100 if not(self.charge_done and self.effect_done)else 1 if len(self.drawn)<2 or not self.double_done else 0
        return replace(combatant,stats=replace(s,external_attack=tuple(min(2**31-1,v*factor)for v in s.external_attack),internal_attack=tuple(min(2**31-1,v*factor)for v in s.internal_attack)),hp_floor=min(combatant.hp,floor),adapter_notes=(*combatant.adapter_notes,'gongsunjian-document'))

    def _event(self,tag):
        r=self.r;receipt=f'gongsunjian:{self.token}:{tag}'
        if receipt in r.context['casts']:raise ValueError('公孙剑事件已结算')
        draft=copy.deepcopy(r.store.state);draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:];r._commit(draft)

    def state(self):
        if not self.active()or self.started is None:return None
        now=self.r.clock();label={'idle':'交战','rain':'雨落云飞，可近身无痕','blade':'剑芒：三段跳或离开55米','five':'天峰五云剑：留解控','fall':'落剑','fall_spawn':'意剑落地','cloud':'云台冰冻','fan':'雁回扇形：绕背','clone':'朝阳分身','charge':'风雷蓄力：侧移或无痕','charge_move':'风雷冲锋','finish':'风雷追斩：解控离开落点','feiyan':'飞燕点名：连续走位','feiyan_move':'飞燕突进','draw':'拔剑'}[self.mode]
        return dict(token=self.token,round=self.round,title='公孙剑 · 剑意与三剑',text=f'剑意{self.stacks}层，内外攻+{self.stacks*10}%；持剑：'+('、'.join(NAMES[k]for k in self.drawn)or'无')+f'。{label}'+(f'（{max(0,self.due-now):.1f}秒）'if self.mode!='idle'else'')+f'；意剑{sum(n["hp"][0]>0 and n["gs_kind"]=="unit" for n in self.units.values())}，影分身{sum(n["hp"][0]>0 and n["gs_kind"]=="clone" for n in self.units.values())}；意剑存活45秒后回授一层。',operations=[])

    def interact(self,operation,token,round_id,command_id):raise ValueError('公孙剑机制请通过走位、原技能与攻击意剑处理')

    def accepted(self,key,cast):
        r=self.r
        if not self.active()or r.casts.get(key)is not cast or not cast['charged']or not cast['accepted']or self.seen.get(key)==id(cast):return []
        if cast['instance']!=r.instance or cast['scene']!=r.scene:return []
        e=getattr(r.c.active[0],'entry_skills',None);now=r.clock();packets=[]
        if key[0]==1101391:
            if e is None or cast.get('entry_controller')!=id(e)or cast.get('entry_generation')!=e.generation:return []
            phases=[p for raw,p in e.issued.items()if p['root']==1101391 and p['skill']==1101391 and p['flow']==key[1]and p['kind']=='default'and p.get('done')and e.authorize(raw)is p and 'native45_committed_at'in p]
            if not phases:return []
            p=phases[0];receipt=f'entry:{cast["entry_prefix"]}:{p["ordinal"]}:1101391'
            if receipt not in r.context['casts']:raise ValueError('第三段跳跃缺实际提交凭据')
            self.third_at=p['native45_committed_at']
        elif self.mode in('rain','charge')and now<self.due and cast['created']>=self.opened and key[0]in(16102001,16130002)and e is not None:
            from native_career_counter_owner import guard
            from native_entry_runtime import _snapshot
            context=_snapshot(r,dict(spell=key[0],flow=key[1],target=0,observe_only=True));g=guard(r,e,context)
            sample=r._sample()
            if g is not None and g.cast is cast and sample and self._distance(sample[0],self.boss['physical'])<=500:
                kind=self.mode;self._event(f'parry:{key}:{cast["created"]}');self.done.add(kind)if kind=='rain'else None
                if kind=='charge':self.charge_done=True
                self.mode='idle';self.next_skill=now+3;self.next_charge=now+25;self.round+=1;packets=[*self._cancel_warning(),*r._notice('无痕反制成功，本招未叠剑意。')]
        elif self.mode=='five'and key[0]in ESCAPES and cast['created']>=self.opened:
            self._event(f'escape-five:{key}:{cast["created"]}');self.done.add('five');self.mode='idle';self.next_skill=now+3;self.round+=1;packets=[*self._cancel_warning(),*r._notice('已解控脱离五云剑后续追击。')]
        self.seen[key]=id(cast)
        while len(self.seen)>256:del self.seen[next(iter(self.seen))]
        return packets

    def _air(self):
        r=self.r;sample=r.entry_sample(r.scene,r.mall.actor,r.context['map_id'])
        if sample is None:return None
        from native_air_fact import project
        return project(dict(scope=(r.mall.actor,r.context['map_id'],r.scene,r.instance)),sample).get('original_native_is_air')

    def _third_air(self):return 0<=self.r.clock()-self.third_at<=2 and self._air()is True

    def _hold(self):
        r=self.r;b=self.boss;packets=r._interrupt_boss_stage(b,r.clock());r._cancel_walk_query();self._advance_boss()
        b['step']=None
        return [*packets,build_npc_stop(b['actor'],tuple(round(v)for v in b['wire']),b['owned_facing_radians'])]

    def _advance_boss(self):
        b=self.boss;s=b['step']
        if not s:return
        f=max(0,min(1,(self.r.clock()-s['begin'])/(s['end_at']-s['begin'])))
        b['physical']=tuple(s['start'][i]+f*(s['end'][i]-s['start'][i])for i in range(3))+(s['start'][3],)
        wire=s.get('wire_start',b['wire']);b['wire']=tuple(round(wire[i]+f*(s['wire_end'][i]-wire[i]))for i in range(3))+(wire[3],)
        if f==1:b['step']=None

    def _open(self,kind,delay=None):
        r=self.r;now=r.clock();sid=self.spec['skills'][kind];skill_out=self._skill_out(sid,self.boss)
        if skill_out=='All':return []
        p=r._sample()[0];self._advance_boss();origin=self.boss['physical']
        direction=math.atan2(p[1]-origin[1],p[0]-origin[0])
        if skill_out=='OnlyEffect':return self._finish_rain_visual(sid,direction)
        flow=(r.flow+1)&65535
        packet=build_cast_visual_probe(sid,self.boss['actor'],flow,routine=0x21,caster_direction=direction)
        self._event(f'open:{kind}:{self.round}');self.mode=kind;self.opened=now;self.due=now+({'blade':2,'rain':2,'five':1,'fall':1.5,'cloud':1,'fan':1.5,'clone':1,'charge':2,'feiyan':.8}.get(kind,1)if delay is None else delay)
        r.flow=flow;self.warning=(sid,flow,direction)
        self.origin=tuple(origin);self.target=tuple(p);self.direction=direction;self.hit_done=False;self.connected=False;self.blocked=False;self.round+=1
        if kind=='five':self.five_index=0
        if kind=='rain':self.rain_index=0
        if kind=='cloud':self.cloud_index=0
        return [*self._hold(),packet,*r._notice({'rain':'雨落云飞：近身无痕可反制，或走出前方。','blade':'剑芒：2秒后爆发，使用原三段跳并保持空中，或离开55米！','five':'天峰五云剑锁定：命中后解控脱离追击！','fall':'落剑将至！','cloud':'云台冰冻：准备解控。','fan':'雁回剑扇形：绕到背后！','clone':'朝阳分身入场，优先清意剑。','charge':'风雷一剑：沿前方冲锋，侧移绕背或近身无痕！','feiyan':f'飞燕逐月第{self.feiyan_index+1}/5次，继续走位！','draw':'公孙剑正在拔剑。'}[kind])]

    def hit_inside(self,kind,p,actor=0):
        now=self.r.clock()
        if kind=='unit':
            n=self.units.get(actor);return n is not None and n['hp'][0]>0 and now>=n['next_attack']and self._distance(p,n['physical'])<=320
        expected={'charge':'charge_move','feiyan':'feiyan_move'}.get(kind,kind)
        if self.mode!=expected or now<self.due or self.hit_done:return False
        if p[3]!=self.origin[3]:return False
        if kind=='blade':return self._distance(p,self.origin)<=5500 and not self._third_air()
        if kind=='charge':
            dx=p[0]-self.origin[0];dy=p[1]-self.origin[1];length=math.dist(self.origin[:2],self.target[:2]);along=dx*math.cos(self.direction)+dy*math.sin(self.direction);side=dy*math.cos(self.direction)-dx*math.sin(self.direction)
            return 0<=along<=length+300 and abs(side)<=250 and abs(p[2]-self.origin[2])<=300
        if kind in('finish','feiyan'):return self._distance(p,self.target)<=400
        if kind=='five':return self._distance(p,self.target)<=500 and self._distance(p,self.boss['physical'])<=500
        if kind=='fall':return False
        from native_all_dungeon_attacks import inside_windup
        sid=self.spec['rain'][self.rain_index]if kind=='rain'else self.spec['cloud'][self.cloud_index]if kind=='cloud'else self.spec['skills'][kind]
        return inside_windup(sid,self.origin,p,self.direction)

    def _hit(self,kind,p,actor=0):
        r=self.r;sid=62105 if kind=='unit'else self.spec['skills'][kind]
        if kind=='five':sid=self.spec['five'][min(self.five_index,len(self.spec['five'])-1)]
        if kind=='rain':sid=self.spec['rain'][self.rain_index]
        if kind=='cloud':sid=self.spec['cloud'][self.cloud_index]
        if kind=='feiyan':sid=self.spec['feiyan'][1 if self.stacks>=10 else 0]
        amount=min(2**31-1,int(r.store.state.powers[0][1]*1.2*(1+.1*self.stacks)))if kind=='finish'else 0
        return r._attack(p,environment=GongsunHit(self,self.serial,(actor or self.boss['actor'],),tuple(p),amount,skill_id=sid,source_actor=actor or self.boss['actor'],ordinary_skill=sid,kind=kind))

    def _impact(self,kind,p):
        r=self.r;packets=[]
        if not self.hit_done:
            if self.hit_inside(kind,p):
                packets.extend(self._hit(kind,p))
                if not self.hit_done:return packets
            else:self._event(f'miss:{self.serial}');self.serial+=1;self.hit_done=True;self.connected=False;self.blocked=False
        if not self.active():return packets
        now=r.clock()
        if kind=='five'and self.five_index<len(self.spec['five'])-1:
            self.five_index+=1;self.hit_done=False;self.due=now+1;self.round+=1;return packets
        if kind=='rain'and self.rain_index<len(self.spec['rain'])-1:
            self.rain_index+=1;self.hit_done=False;self.due=now+.8;self.round+=1;return packets
        if kind=='cloud'and self.cloud_index<len(self.spec['cloud'])-1:
            self.cloud_index+=1;self.hit_done=False;self.due=now+.8;self.round+=1;return packets
        if kind=='charge':
            self.charge_done=True;self.next_charge=now+25
            if self.connected and not self.blocked:
                self.mode='finish';self.due=now+1;self.hit_done=False;self.round+=1
                return [*packets,*r._notice('风雷冰冻命中！1秒后追斩，立即解控离开落点。')]
        if kind=='feiyan':
            self.warning=None
            self.feiyan_index+=1
            if self.feiyan_index<5:return [*packets,*self._open('feiyan')]
            self.stacks=max(0,self.stacks-5);self.next_feiyan=now+25;self.feiyan_count+=1
        if kind in('rain','blade','five','fall'):
            self.stacks+=1;self.next_skill=now+3
            if kind=='blade':self.third_at=-math.inf
            if kind=='fall':
                self.warning=None;self.mode='fall_spawn';self.fall_point=tuple(p);self.round+=1
                self._ground('units',[(self.spec['unit'],p[0]+450,p[1]+450)]);return packets
            self.done.add(kind)
        if kind in('cloud','fan'):
            self.effect_done=True;self.next_effect=now+18
            if len(self.drawn)==2:self.final_effects.add(kind);self.double_done=set(self.drawn)<=self.final_effects
        self.warning=None;self.mode='idle';self.round+=1
        return packets

    def _ground(self,kind,items):
        if self.pending:return
        r=self.r;points=[dict(key=f'gs:{self.token}:{self.spawn_serial}:{kind}:{i}',x=round(x),y=round(y),layer=self.boss['wire'][3])for i,(_,x,y)in enumerate(items)]
        ticket=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],points,self.boss['wire'][2])
        if ticket:self.pending=dict(kind=kind,items=items,points=points,ticket=ticket,answer=None,deadline=r.clock()+2,origin=self.units[items[0][0]]['physical']if kind=='unit_move'else self.boss['physical'],summon_for=self.mode if kind=='units'and self.mode in('clone','fall_spawn')else None)
        else:self.retry=r.clock()+1

    def _dash(self,kind):
        if self.boss['physical']!=self.origin:
            self._event(f'dash-origin-changed:{self.serial}');self.serial+=1;self.mode='idle';self.next_charge=self.r.clock()+5;self.next_feiyan=self.r.clock()+5;return self._cancel_warning()
        p=self.origin;q=self.target;length=math.dist(p[:2],q[:2]);scale=min(1,3000/max(1,length));end=(p[0]+(q[0]-p[0])*scale,p[1]+(q[1]-p[1])*scale,p[2],p[3])
        self.target=end;self.dash_kind=kind;self._ground('dash',[(None,p[0]+(end[0]-p[0])*i/4,p[1]+(end[1]-p[1])*i/4)for i in range(1,5)])
        return []

    def _ground_poll(self):
        r=self.r;q=self.pending
        if q is None:return []
        if q['answer']is None:q['answer']=r.terrain.take(q['ticket'])
        answer=q['answer'];now=r.clock()
        if answer is None and now<q['deadline']:return []
        rows={p['key']:p for p in(answer or{}).get('points',())if p.get('ok')};valid=answer is not None and answer.get('scene',r.scene)==r.scene;last_z=q['origin'][2]
        if q['kind']=='dash':
            entry=getattr(r.c.active[0],'entry_skills',None)
            if self.boss['physical']!=q['origin']or entry and entry.controlled(self.boss['actor'],include_npc_suppression=False):valid=False
        for p in q['points']:
            v=rows.get(p['key'])
            if v is None or(v['x'],v['y'],v.get('layer',p['layer']))!=(p['x'],p['y'],p['layer'])or not all(type(v.get(k))in(int,float)and math.isfinite(v[k])for k in('wire_z','physical_z')):
                valid=False;break
            if q['kind']in('dash','unit_move')and abs(v['physical_z']-last_z)>80:valid=False;break
            last_z=v['physical_z']
        if not valid:
            packets=[]
            if q['kind']=='dash':
                self._event(f'dash-rejected:{self.serial}');self.serial+=1;self.mode='idle';self.next_charge=now+5;self.next_feiyan=now+5
                packets=self._cancel_warning()
            self.pending=None;self.retry=now+1;return packets
        if q['kind']=='unit_move':
            n=self.units[q['items'][0][0]];entry=getattr(r.c.active[0],'entry_skills',None)
            if n['hp'][0]<=0 or n['physical']!=q['origin']or n['step']is not None or now<npc_shangshan_move_until(n)or entry and entry.controlled(n['actor']):self.pending=None;return []
            v=rows[q['points'][-1]['key']];wire=(v['x'],v['y'],round(v['wire_z']),q['points'][-1]['layer']);end=(v['x'],v['y'],v['physical_z'],wire[3]);length=math.dist(n['physical'][:2],end[:2])
            if length<1:self.pending=None;return []
            speed=int(n['row']['original_definition']['attributes']['nBattleSpeed']);angle=math.atan2(end[1]-n['physical'][1],end[0]-n['physical'][0]);packets=[build_npc_walk_speed(n['actor'],speed),build_npc_move(n['actor'],n['wire'],wire,angle,speed=speed)]
            self._event(f'unit-move:{self.serial}');self.serial+=1;n['step']=dict(start=n['physical'],end=end,wire_end=wire,begin=now,end_at=now+length/speed);self.pending=None;return packets
        if q['kind']=='dash':
            b=self.boss;v=rows[q['points'][-1]['key']];wire=(v['x'],v['y'],round(v['wire_z']),q['points'][-1]['layer']);end=(v['x'],v['y'],v['physical_z'],wire[3]);length=math.dist(b['physical'][:2],end[:2]);duration=max(.1,length/1800)
            packets=[build_npc_move(b['actor'],tuple(round(v)for v in b['wire']),wire,self.direction,speed=1800)]if length>=1 else[]
            self._event(f'dash:{self.serial}');self.serial+=1;self.target=end;self.mode=self.dash_kind+'_move';self.due=now+duration
            if length>=1:b['step']=dict(start=b['physical'],end=end,wire_start=b['wire'],wire_end=wire,begin=now,end_at=self.due)
            self.pending=None;return packets
        nodes=[];packets=[]
        for i,((spec,_,_),p)in enumerate(zip(q['items'],q['points'])):
            v=rows[p['key']];a=spec['attributes'];actor=(2<<48)|int.from_bytes(hashlib.sha256(f'{self.token}:{self.spawn_serial}:{i}'.encode()).digest()[:6],'big');hp=int(a['nMAX_HP']);dp=int(a['nMAX_DINGLI'])
            wire=(p['x'],p['y'],round(v['wire_z']),p['layer']);physical=(p['x'],p['y'],v['physical_z'],p['layer']);name=spec['name']
            row=dict(boss_id=5,template_id=int(a['dwNpcID']),name=name,level=int(a['nLevel']),max_hp=hp,skills=[],original_definition=dict(attributes=a),position=dict(x=wire[0],y=wire[1],z=wire[2],layer=wire[3]))
            start_hp=int(a['nINIT_HP'])if q['kind']=='units'and spec['kind']=='clone'else hp
            n=dict(row=row,actor=actor,hp=(start_hp,hp),dingli=(min(dp,int(a.get('nINIT_DINGLI',dp))),dp),physical=physical,wire=wire,spawn_physical=physical,spawn_wire=wire,
                step=None,aggro=True,phase=0,next_attack=now+2,skill_ready={},skill_index=0,last_move=now,target_is_boss=False,enemy=True,visible=True,service=False,
                owned_facing_radians=0.,owned_facing_verified=True,owned_facing_origin='server-authored sword spawn',gs_kind=spec['kind'],feedback_at=now+45,feedback_done=False)
            packets.append(build_npc_spawn(NpcSpawn(actor,row['template_id'],*wire[:3],layer=wire[3],name=name,level=row['level'],hp=n['hp']if q['kind']=='units'else None,camp=int(a['dwGang']),nature=int(a['dwAttitude']))))
            packets.extend(build_buff_add(actor,b['id'],actor,j+1,b['ms'],run_forever=b['ms']==0)for j,b in enumerate(spec['buffs']))
            if q['kind']=='units':packets.append(build_unit_powers(actor,hp=n['hp'],dingli=n['dingli']))
            nodes.append(n)
        draft=copy.deepcopy(r.store.state);receipt=f'gongsunjian:{self.token}:spawn:{self.spawn_serial}'
        if q['kind']=='units':
            for n in nodes:draft.travel['instance']['hp'][str(n['actor'])]=list(n['hp'])
        draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:];r._commit(draft)
        if q['kind']=='objects':self.objects={n['gs_kind']:n for n in nodes}
        else:
            self.units.update({n['actor']:n for n in nodes});r.dungeon_units.update(self.units)
            if q['summon_for']=='clone':
                self.warning=None;self.effect_done=True;self.next_effect=now+18;self.mode='idle'
                if len(self.drawn)==2:self.final_effects.add('clone');self.double_done=set(self.drawn)<=self.final_effects
            elif q['summon_for']=='fall_spawn':self.done.add('fall');self.mode='idle';self.fall_point=None
        self.spawn_serial+=1;self.round+=1;self.pending=None;return packets

    def _draw(self):
        remaining=[k for k in NAMES if k not in self.drawn];kind=remaining[int(self.token[8:16],16)%len(remaining)];n=self.objects[kind]
        packet=build_cast_visual_probe(self.spec['draw'][kind],self.boss['actor'],(self.r.flow+1)&65535,routine=0x101)
        self._event(f'draw:{len(self.drawn)}');self.drawn.append(kind);n['visible']=False;self.next_effect=self.r.clock();self.next_charge=self.r.clock()+5;self.round+=1
        return [packet,build_npc_leave(n['actor']),*self.r._notice('已拔'+NAMES[kind]+'剑；当前持有'+str(len(self.drawn))+'种剑效。')]

    def poll(self):
        if not self.active()or not self.boss['aggro']:return []
        if self._boss_controlled():
            if self.mode!='idle':
                r=self.r;packet=build_npc_stop(self.boss['actor'],tuple(round(v)for v in self.boss['wire']),self.boss['owned_facing_radians'])
                self._event(f'controlled:{self.round}');self.mode='idle';self.boss['step']=None;self.round+=1;self.next_skill=r.clock()+3
                self.next_charge=max(self.next_charge,r.clock()+5);self.next_effect=max(self.next_effect,r.clock()+5);self.next_feiyan=max(self.next_feiyan,r.clock()+5)
                if self.pending and(self.pending['kind']=='dash'or self.pending.get('summon_for')in('clone','fall_spawn')):self.pending=None
                return [packet,*self._cancel_warning()]
            return []
        r=self.r;now=r.clock();sample=r._sample()
        if sample is None:return []
        if self.third_at!=-math.inf and self._air()is False:self.third_at=-math.inf
        p=sample[0];packets=[]
        kind=self.mode.removesuffix('_move')
        current_skill=self.spec['skills'].get(kind)
        if current_skill is not None:
            skill_out=self._skill_out(current_skill,self.boss)
            if skill_out=='All':return self._cancel_script_cast(current_skill,now)
            if skill_out=='OnlyEffect':return self._finish_rain_visual(current_skill,self.direction)
        self._advance_boss()
        if self.started is None:self.started=now;self.next_skill=now+3
        if self.pending:
            packets.extend(self._ground_poll())
            if packets:return packets
        if not self.objects:
            if not self.pending and now>=self.retry:self._ground('objects',[(s,s['x'],s['y'])for s in self.spec['objects']])
            return packets
        entry=getattr(r.c.active[0],'entry_skills',None)
        for n in self.units.values():
            if n['hp'][0]<=0:continue
            if n['step']and not(entry and entry.controlled(n['actor'],include_npc_suppression=False)):
                s=n['step'];f=max(0,min(1,(now-s['begin'])/(s['end_at']-s['begin'])))
                n['physical']=tuple(s['start'][i]+f*(s['end'][i]-s['start'][i])for i in range(3))+(s['start'][3],)
                if now<npc_shangshan_move_until(n):
                    n['wire']=tuple(round(n['wire'][i]+f*(s['wire_end'][i]-n['wire'][i]))for i in range(3))+(n['wire'][3],)
                    n['step']=None;return [build_npc_stop(n['actor'],n['wire'],n['owned_facing_radians'])]
                elif f==1:n['wire']=s['wire_end'];n['step']=None
            if n['gs_kind']=='unit'and not n['feedback_done']and now>=n['feedback_at']:
                self._event(f'sword-feedback:{n["actor"]}');n['feedback_done']=True;self.stacks+=1
            if not self.active():return packets
            if n['gs_kind']=='clone'and self.hit_inside('unit',p,n['actor'])and not(entry and entry.controlled(n['actor'],include_npc_suppression=False)):
                skill_out=self._skill_out(62105,n)
                if skill_out=='OnlyEffect':
                    origin=n['physical'];direction=math.atan2(p[1]-origin[1],p[0]-origin[0])
                    packets.append(self._effect_only(62105,n,direction));n['next_attack']=now+2
                elif skill_out is None:packets.extend(self._hit('unit',p,n['actor']))
                if packets:return packets
        if not self.active():return packets
        if self.mode in('charge','feiyan'):
            if now>=self.due and not self.pending and now>=self.retry:packets.extend(self._dash(self.mode))
            return packets
        if self.mode in('charge_move','feiyan_move'):return [*packets,*self._impact(self.mode[:-5],p)]if now>=self.due else packets
        if self.mode in('clone','fall_spawn'):
            if now>=self.due and not self.pending and now>=self.retry:
                if self.mode=='clone':self._ground('units',[(self.spec['clone'],self.boss['physical'][0]+400+i*400,self.boss['physical'][1]+400)for i in range(2)])
                else:self._ground('units',[(self.spec['unit'],self.fall_point[0]+450,self.fall_point[1]+450)])
            return packets
        if self.mode!='idle':return [*packets,*self._impact(self.mode,p)]if now>=self.due else packets
        phase=r._npc_phase()
        if phase>=1 and not self.drawn or phase==2 and len(self.drawn)==1 and self.charge_done and self.effect_done:return [*packets,*self._draw()]
        if phase==2 and self.stacks>=5 and now>=self.next_feiyan:
            self.feiyan_index=0;return [*packets,*self._open('feiyan')]
        if self.drawn and now>=self.next_effect:
            kind=self.drawn[self.effect_index%len(self.drawn)];out=self._open(kind)
            if out:self.effect_index+=1
            return packets+out
        if phase>=1 and now>=self.next_charge:return [*packets,*self._open('charge')]
        if now>=self.next_skill:
            kind=('rain','blade','five','fall')[self.basic_index%4];out=self._open(kind)
            if out:self.basic_index+=1
            return packets+out
        if not self.pending and now>=self.retry:
            for n in self.units.values():
                if n['hp'][0]<=0 or n['step']or int(n['row']['original_definition']['attributes']['nBattleSpeed'])<=0 or now<npc_shangshan_move_until(n)or entry and entry.controlled(n['actor']):continue
                start=n['physical'];distance=self._distance(p,start)
                if not math.isfinite(distance)or distance<=250:continue
                length=min(300,distance-250);self._ground('unit_move',[(n['actor'],start[0]+(p[0]-start[0])*length/distance*i/4,start[1]+(p[1]-start[1])*length/distance*i/4)for i in range(1,5)]);break
        return packets


def attack_options(mid,bid,options):
    if mid not in MAPS or bid!=5:return options
    return [o for o in options if o['skill_id']in(89663,90663)]
