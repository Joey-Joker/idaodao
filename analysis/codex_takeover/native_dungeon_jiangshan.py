"""江山文档酿酒/冻伤/三眼/力技；单人运送和留印明确为离线替代。"""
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

MAPS=frozenset((10530,10531))


@lru_cache(maxsize=1)
def resources():
    data=json.loads((Path(__file__).resolve().parent/'static/dungeons/reference_mechanics/jiangshan.json').read_text(encoding='utf8'))
    if data['schema']!='offline-document-jiangshan-v1':raise ValueError('江山机制数据版本不符')
    return data


@dataclass(frozen=True)
class JiangshanHit(HazardHit):
    kind:str='frost'
    before_frost:int=0
    after_frost:int=0

    @property
    def receipt(self):return f'jiangshan:{self.controller.token}:{self.kind}:{self.serial}'

    def speed_override(self):
        if self.kind!='frost':return None
        from native_dungeon_speed import prepare_override
        return prepare_override(self.controller.r,self.after_frost,self.receipt)

    def validate(self):
        m=self.controller
        if m.r.document_mechanics is not m or not m.active()or m.serial!=self.serial:raise ValueError('江山机制来源已变化')
        if self.kind=='frost':
            if m.frost!=self.before_frost or self.after_frost!=min(20,m.frost+1)or m.r.clock()<m.next_frost:raise ValueError('冻伤层数或时刻已变化')
        elif (self.kind!=m.mode or m.r.clock()<m.due or not m.inside_event(self.position)
              or m.r.clock()<npc_shangshan_cast_until(m.boss)):raise ValueError('江山招式受限或时机范围已变化')

    def quote(self,defender,*,incoming,incoming_modifiers=None):
        self.validate();r=self.controller.r
        if self.ordinary_skill:
            plan=quote_npc_attack(self.skill_id,r._npc(),defender,policy=POLICY,rng=r.rng,catalog_data=r._npc_data(),
                aggregate_combo=False,incoming=incoming,incoming_modifiers=incoming_modifiers)
            plan.update(environmental=False,document_receipt=self.receipt,hazard_actors=self.actors)
            return plan
        plan=super().quote(defender,incoming=incoming,incoming_modifiers=None)
        plan['notes']=['江山冻伤/站阵失败的离线环境伤害；保留原职业防御和复活。']
        return plan

    def committed(self):
        m=self.controller;r=m.r
        if self.receipt not in r.context['casts']:raise ValueError('江山事件尚未提交')
        m.serial+=1
        if self.kind=='frost':m.frost=self.after_frost;m.next_frost=r.clock()+1
        else:m.hit_done=True


class Jiangshan:
    def __init__(self,runtime):
        self.r=runtime;self.boss=runtime.boss;self.spec=resources()['encounters'][str(runtime.context['map_id'])]
        self.token=uuid.uuid4().hex;self.round=0;self.serial=1;self.started=None;self.pending=None;self.retry=0;self.objects={};self.eyes=[]
        self.temperature=0;self.concentration=0;self.wine_added=False;self.carry=None;self.grace_until=0;self.grace_ready=0
        self.frost=0;self.next_frost=0;self.sangluo_until=0;self.jiutan_until=0;self.sangluo_ever=False
        self.mode='idle';self.due=0;self.direction=0.;self.eye_marks=set();self.array_count=0;self.next_array=0;self.weak_until=0
        self.next_drink=0;self.drink_kind='force';self.force=0;self.technique=0;self.breaks=0;self.skill_index=0;self.hit_done=False
        self.seen={k:id(v)for k,v in runtime.casts.items()if v['charged']and v['accepted']}
        self.cast=None
        self.boss.setdefault('attack_facts',{}).update({str(s):dict(attack_has_control=True)for kind in('force','technique')for s in self.spec[kind]})

    def active(self):
        r=self.r
        return r.active()and r.boss is self.boss and self.boss['hp'][0]>0 and r.store.state.powers[0][0]>0

    def speed_frame(self,frost=None):
        value=self.frost if frost is None else frost;r=self.r
        return dict(token=self.token,scope=(r.mall.actor,r.context['map_id'],r.scene,r.instance),boss=id(self.boss),
            frost=value,multiplier=max(.5,1-.04*value))

    def cleanup(self):
        self.frost=0;self.carry=None;self.mode='idle';self.pending=None
        packets=[build_npc_leave(o['actor'])for o in self.objects.values()]
        packets.extend(self._end_cast(0x200))
        packets.extend(build_npc_leave(e['actor'])for e in self.eyes if e['visible'])
        self.objects={};self.eyes=[]
        from native_dungeon_speed import reconcile
        packets.extend(reconcile(self.r))
        return packets

    def _end_cast(self,routine):
        if self.cast is None:return []
        sid,flow,direction=self.cast;self.cast=None
        return [build_cast_visual_probe(sid,self.boss['actor'],flow,routine=routine,caster_direction=direction)]

    def open_stage(self,job,position):return None,[]
    def inside(self,job,position):return None
    def block(self,job,position,plan):return None

    def project(self,combatant):
        if not self.active()or combatant.actor_id!=self.boss['actor']or any(n.startswith('jiangshan-document:')for n in combatant.adapter_notes):return combatant
        stats=combatant.stats
        if self.r.clock()<self.weak_until:stats=replace(stats,external_defense=stats.external_defense*.2,internal_defense=stats.internal_defense*.2)
        floor=combatant.max_hp*80//100 if not self.sangluo_ever else combatant.max_hp*60//100 if not self.array_count else 0
        return replace(combatant,stats=stats,hp_floor=min(combatant.hp,floor),
            adapter_notes=(*combatant.adapter_notes,'jiangshan-document:桑落/首次站阵前血线门禁；虚弱4.5秒防御剩20%'))

    def _distance(self,p,q):return math.dist(p[:3],q[:3])if p[3]==q[3]else math.inf

    def _controlled(self):
        e=getattr(self.r.c.active[0],'entry_skills',None)
        return bool(e and e.controlled(self.r.mall.actor))or self.r.clock()<self.r.document_control.stagger_until

    def _recipe(self):
        if not self.wine_added or not 24<=self.temperature<=32:return None
        return 'sangluo'if self.concentration<30 else'jiutan'

    def state(self):
        if not self.active()or not self.objects:return None
        now=self.r.clock();sample=self.r._sample();p=sample[0]if sample else None;blocked=self._controlled()
        near=lambda o:p is not None and self._distance(p,o['physical'])<=400 and not blocked
        ops=[dict(id='take:'+k,label='搬'+label,enabled=bool(self.carry is None and near(self.objects[k])))for k,label in(('wood','柴'),('water','水'),('wine','酒'))]
        pot=near(self.objects['pot']);recipe=self._recipe()
        ops.extend((dict(id='deposit',label='将材料加入酒鼎',enabled=bool(pot and self.carry)),
            dict(id='cool',label='调温 −8（离线补充）',enabled=bool(pot and not self.carry and self.temperature>=8)),
            dict(id='drink',label='饮用'+('桑落酒'if recipe=='sangluo'else'九坛春'if recipe=='jiutan'else'当前酒品'),enabled=bool(pot and recipe and not self.carry))))
        if self.mode=='array':
            ops.extend(dict(id=f'eye:{i}',label=f'在第{i+1}阵眼留印（单人）',enabled=bool(i not in self.eye_marks and now<self.due and now<self.jiutan_until and near(o)))for i,o in enumerate(self.eyes))
        text=f'温度{self.temperature}（桑落24–32） · 浓度{self.concentration}（桑落<30） · 冻伤{self.frost}层 · 力{self.force}/10 技{self.technique}/10'
        if self.carry:text+=' · 正搬'+self.carry['kind']+'，技能/翻滚/实际受伤会丢失'
        if self.mode=='array':text+=f' · 站阵剩{max(0,self.due-now):.1f}秒，已留印{len(self.eye_marks)}/3'
        elif self.mode=='drink':text+=f' · 江山饮“{"力"if self.drink_kind=="force"else"技"}”，{max(0,self.due-now):.1f}秒内破定'
        if now<self.weak_until:text+=f' · 虚弱{self.weak_until-now:.1f}秒'
        return dict(token=self.token,round=self.round,title='江山 · 搬料调酒与站阵',text=text,operations=ops)

    def _commit_event(self,tag,*,frost_after=None):
        r=self.r;receipt=f'jiangshan:{self.token}:{tag}'
        if receipt in r.context['casts']:raise ValueError('江山本轮操作已结算')
        draft=copy.deepcopy(r.store.state);draft.travel['instance']['casts']=(draft.travel['instance']['casts']+[receipt])[-256:]
        e=getattr(r.c.active[0],'entry_skills',None);speed=None
        if frost_after is not None and e is not None:
            from native_dungeon_speed import prepare_override
            from native_career_speed_runtime import prepare
            scope=(r.mall.actor,r.context['map_id'],r.scene,r.instance)
            ctx=dict(scope=scope,position=r._sample()[0],now=r.clock())
            proposed_state=e.fresh_state(scope)
            speed=prepare(r,e,proposed_state,ctx,draft,document_override=prepare_override(r,frost_after,receipt))
        def after():
            if frost_after is not None:self.frost=frost_after
            from native_career_speed_owner import Speed
            if isinstance(speed,Speed)and e.state is None:e.state=proposed_state;e.scope=scope
        r._commit(draft,after_store=after)
        if e is not None and speed is not None:
            from native_career_speed_runtime import installed
            return installed(r,e,speed,())[0]
        return []

    def interact(self,operation,token,round_id,command_id):
        r=self.r;now=r.clock();view=self.state()
        if view is None or token!=self.token or type(round_id)is not int or round_id!=self.round:raise ValueError('江山机关轮次已变化')
        if not any(o['id']==operation and o['enabled']for o in view['operations']):raise ValueError('请到对应材料、酒鼎或阵眼范围内，在当前条件下操作')
        recipe=self._recipe();packets=self._commit_event('interaction:'+command_id,frost_after=0 if operation=='drink'and recipe=='sangluo'else None)
        self.round+=1
        if operation.startswith('take:'):
            self.carry=dict(kind=operation.split(':')[1],id=command_id)
            if now>=self.grace_ready:self.grace_until=now+10;self.grace_ready=now+20
            return [*packets,*r._notice('材料已拾取，请走回酒鼎投料；'+('本次补10秒冻伤保护，'if now<self.grace_until else'冻伤保护尚在冷却，')+'其他受伤/技能/翻滚仍会丢失。')]
        if operation=='deposit':
            material=self.carry['kind'];self.carry=None;self.grace_until=0;self.grace_ready=now
            if material=='wood':self.temperature+=8
            elif material=='water':self.concentration=max(0,self.concentration-6)
            else:self.concentration+=6;self.wine_added=True
            return [*packets,*r._notice(f'投料完成：温度{self.temperature}，浓度{self.concentration}。')]
        if operation=='cool':self.temperature-=8;return [*packets,*r._notice(f'酒鼎降温8，当前{self.temperature}。')]
        if operation=='drink':
            if recipe=='sangluo':
                self.sangluo_until=now+60;self.sangluo_ever=True;self.next_frost=now+1
                if r.document_control.label=='极寒冻伤':r.document_control.stagger_until=0
                return [*packets,*r._notice('饮下桑落，冻伤和本场冻结清除，60秒内不再叠冻伤。')]
            self.jiutan_until=now+60;return [*packets,*r._notice('饮下九坛春，60秒内可以进入阵眼留印。')]
        index=int(operation.split(':')[1]);self.eye_marks.add(index)
        if len(self.eye_marks)==3:
            self.array_count+=1;self.weak_until=now+4.5;self.mode='idle';self.next_array=now+35;self.next_drink=max(self.next_drink,now+5)
            packets.extend(r._interrupt_boss_stage(self.boss,now));self.boss['next_attack']=self.weak_until
            packets.extend(self._close_eyes());packets.extend(r._notice('三眼完成，江山被打断，虚弱4.5秒；立即输出！'))
        else:packets.extend(r._notice(f'本轮阵眼已留印{len(self.eye_marks)}/3；剩余印记只保持到本轮结束。'))
        return packets

    def accepted(self,key,cast):
        if not self.active()or not cast['charged']or not cast['accepted']or self.seen.get(key)==id(cast):return []
        self.seen[key]=id(cast)
        while len(self.seen)>256:del self.seen[next(iter(self.seen))]
        return self.drop_carry('使用技能或翻滚')

    def drop_carry(self,reason):
        if self.carry is None:return []
        self.carry=None;self.grace_until=0;self.round+=1
        return self.r._notice(reason+'，搬运中的材料已消失。')

    def _spawn_packet(self,o):
        a=o['attributes'];w=o['wire']
        return build_npc_spawn(NpcSpawn(o['actor'],int(a['dwNpcID']),*w[:3],layer=w[3],name=o['name'],level=int(a['nLevel']),camp=int(a['dwGang']),nature=int(a['dwAttitude'])))

    def _ground_poll(self):
        r=self.r;now=r.clock()
        if self.pending is None:
            if now<self.retry:return []
            b=self.boss['spawn_physical'];points=[dict(key=o['kind'],x=o['x'],y=o['y'],layer=b[3])for o in self.spec['objects']]
            points.extend(dict(key=f'eye:{i}',x=round(b[0]+500*math.cos(i*2*math.pi/3)),y=round(b[1]+500*math.sin(i*2*math.pi/3)),layer=b[3])for i in range(3))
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
        objects={};eyes=[]
        for p in q['points']:
            point=rows[p['key']];kind=p['key'];is_eye=kind.startswith('eye:')
            attrs=self.spec['array_attributes']if is_eye else next(o['attributes']for o in self.spec['objects']if o['kind']==kind)
            actor=(2<<48)|int.from_bytes(hashlib.sha256(f'{self.token}:{kind}'.encode()).digest()[:6],'big')
            o=dict(actor=actor,name='阵眼'if is_eye else attrs['szName'],attributes=attrs,physical=(p['x'],p['y'],point['physical_z'],p['layer']),
                wire=(p['x'],p['y'],round(point['wire_z']),p['layer']),visible=not is_eye)
            if is_eye:eyes.append(o)
            else:objects[kind]=o
        packets=[self._spawn_packet(o)for o in objects.values()]
        self._commit_event('objects-spawn');self.objects=objects;self.eyes=eyes;self.pending=None
        return [*packets,*r._notice('酒鼎与酒、柴、水已就位：柴加8温度，水减6浓度，酒加6浓度；桑落需24–32度且浓度低于30。')]

    def _close_eyes(self):
        packets=[build_npc_leave(e['actor'])for e in self.eyes if e['visible']]
        for e in self.eyes:e['visible']=False
        return packets

    def _hold(self):
        r=self.r;b=self.boss;packets=r._interrupt_boss_stage(b,r.clock());r._cancel_walk_query();s=b['step']
        if s:
            f=max(0,min(1,(r.clock()-s['begin'])/(s['end_at']-s['begin'])))
            b['physical']=tuple(s['start'][i]+f*(s['end'][i]-s['start'][i])for i in range(3))+(s['start'][3],)
            b['wire']=tuple(round(b['wire'][i]+f*(s['wire_end'][i]-b['wire'][i]))for i in range(3))+(b['wire'][3],)
        b['step']=None
        return [*packets,build_npc_stop(b['actor'],tuple(round(v)for v in b['wire']),b['owned_facing_radians'])]

    def _end_attack(self):
        self.mode='idle';self.next_drink=self.r.clock()+8;self.round+=1

    def _begin_attack(self,kind):
        if self.r.clock()<npc_shangshan_cast_until(self.boss):
            self._end_attack()
            return []
        self.mode=kind;self.skill_index=0;return self._windup()

    def _windup(self):
        r=self.r;sid=self.spec[self.mode][self.skill_index];sample=r._sample()[0];p=self.boss['physical']
        self.direction=math.atan2(sample[1]-p[1],sample[0]-p[0]);self.due=r.clock()+1;self.hit_done=False;self.round+=1
        packets=self._hold();r.flow=(r.flow+1)&65535;self.cast=(sid,r.flow,self.direction)
        return [*packets,build_cast_visual_probe(sid,self.boss['actor'],r.flow,routine=0x21,caster_direction=self.direction)]

    def inside_event(self,point):
        if self.mode=='array_failure':return self._distance(point,self.boss['physical'])<=10000
        if self.mode=='follow':
            p=self.boss['physical'];dx,dy=point[0]-p[0],point[1]-p[1]
            return self._distance(point,p)<=(1000 if self.r.context['map_id']==10530 else 1500)and dx*math.cos(self.direction)+dy*math.sin(self.direction)>=0
        from native_all_dungeon_attacks import inside_windup
        return inside_windup(self.spec[self.mode][self.skill_index],self.boss['physical'],point,self.direction)

    def _impact(self,point):
        r=self.r;packets=[]
        if r.clock()<npc_shangshan_cast_until(self.boss):
            kind=self.mode
            self._commit_event('cast-cancel:'+str(self.round));self._end_attack()
            if kind=='array_failure':return []
            return self._end_cast(0x200)
        if not self.hit_done:
            if self.inside_event(point):
                sid=self.spec['array_failure']if self.mode=='array_failure'else self.spec[self.mode][self.skill_index]
                hit=JiangshanHit(self,self.serial,(self.boss['actor'],),tuple(point),r.store.state.powers[0][1]*8//10 if self.mode=='array_failure'else 0,
                    skill_id=sid,ordinary_skill=0 if self.mode=='array_failure'else sid,kind=self.mode)
                packets.extend(r._attack(point,environment=hit))
                if not self.hit_done:return packets
            else:self._commit_event('miss:'+str(self.serial));self.serial+=1;self.hit_done=True
        packets.extend(self._end_cast(0x400))
        if not self.active():return packets
        if self.mode!='array_failure'and self.skill_index+1<len(self.spec[self.mode]):
            if r.clock()<npc_shangshan_cast_until(self.boss):
                self._end_attack()
                return packets
            self.skill_index+=1;return [*packets,*self._windup()]
        if self.mode=='force':self.force=0
        if self.mode=='technique':self.technique=0
        self._end_attack()
        return packets

    def poll(self):
        if not self.active()or not self.boss['aggro']:return []
        r=self.r;now=r.clock();sample=r._sample()
        if sample is None:return []
        point=sample[0];packets=[]
        if self.started is None:self.started=now;self.next_frost=now+5;self.next_drink=now+10
        if not self.objects:return self._ground_poll()
        if now>=self.next_frost:
            if now<max(self.sangluo_until,self.grace_until):self.next_frost=now+1
            else:
                after=min(20,self.frost+1);damage=max(1,r.store.state.powers[0][1]*after//1000)
                hit=JiangshanHit(self,self.serial,(self.boss['actor'],),tuple(point),damage,skill_id=self.spec['frost'],before_frost=self.frost,after_frost=after)
                packets.extend(r._attack(point,environment=hit))
        if packets or not self.active():return packets
        hp,maxhp=self.boss['hp']
        if self.mode=='array':
            if now<self.due:return packets
            if now<npc_shangshan_cast_until(self.boss):
                self._commit_event('array-cast-blocked:'+str(self.round))
                self._end_attack();self.next_array=now+25
                return [*packets,*self._close_eyes()]
            self.mode='array_failure';self.hit_done=False;packets.extend(self._close_eyes());self.next_array=now+25
            return [*packets,*self._impact(point)]
        if self.mode=='drink':
            if self.boss['dingli'][0]==0:
                self._commit_event('break:'+str(self.serial));self.serial+=1;self.breaks+=1
                self.drink_kind='technique'if self.drink_kind=='force'else'force'
                self.boss['dingli']=(self.boss['dingli'][1],self.boss['dingli'][1]);packets.append(build_unit_powers(self.boss['actor'],dingli=self.boss['dingli']))
                out=self._begin_attack('follow')
                notice='破定成功，江山接倒提壶；避开正面！'if out else'破定成功。'
                return [*packets,*r._notice(notice),*out]
            if now<self.due:return packets
            self._commit_event('drink-failed:'+str(self.serial));self.serial+=1
            if self.drink_kind=='force':self.force+=1;full=self.force>=10
            else:self.technique+=1;full=self.technique>=10
            kind=self.drink_kind;self.drink_kind='technique'if kind=='force'else'force'
            if full:
                out=self._begin_attack(kind)
                if out:packets.extend(r._notice(('力'if kind=='force'else'技')+'已满10层！范围控制招式即将落下。'))
                return packets+out
            self.mode='idle';self.next_drink=now+8;self.round+=1
            return packets
        if self.mode in('force','technique','follow','array_failure'):
            return [*packets,*self._impact(point)]if now>=self.due or now<npc_shangshan_cast_until(self.boss)else packets
        if now<self.weak_until:return packets
        if hp*100<=maxhp*60 and now>=self.next_array:
            self._commit_event('array-open:'+str(self.serial));self.serial+=1;self.mode='array';self.due=now+10;self.eye_marks=set();self.round+=1
            packets.extend(self._hold())
            for e in self.eyes:e['visible']=True;packets.append(self._spawn_packet(e))
            return [*packets,*r._notice('江山讨九坛春！10秒内喝过九坛春后依次到三个阵眼留印。')]
        if hp*100<=maxhp*80 and now>=self.next_drink:
            self._commit_event('drink-open:'+str(self.serial));self.serial+=1;self.mode='drink';self.due=now+6;self.round+=1
            self.boss['dingli']=(self.boss['dingli'][1],self.boss['dingli'][1]);packets.extend(self._hold())
            packets.append(build_unit_powers(self.boss['actor'],dingli=self.boss['dingli']))
            return [*packets,*r._notice('江山头顶出现“'+('力'if self.drink_kind=='force'else'技')+'”：6秒内击破定力！')]
        return packets


def attack_options(mid,bid,options):
    if mid not in MAPS or bid!=1:return options
    return [o for o in options if o['skill_id']in(89000,90200)]
