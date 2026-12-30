"""挑战天峰多人机制判定核心。

成员、距离、接触、技能命中须由共享场景权威提供；本模块不接受网络包，
不伪造成员或写角色存档。输出事件尚待多人场景层执行，不能视作实机接线。
用户未提供的数值集中于LocalPolicy，并明确作为本地规则执行。
"""
from dataclasses import dataclass, field
import copy,json,math
from native_tianfeng_rules import phase
from tianfeng_policy import LocalPolicy,POLICY

@dataclass
class Member:
    alive: bool = True
    connected: bool = True
    career: int | None = None
    position: tuple | None = None
    sampled_at: float = 0
    grounded: bool | None = None
    symbol: str | None = None
    symbol_until: float = 0
    controlled_until: float = 0
    carrying: str | None = None
    frost: int = 0
    fatigue: int = 0
    fatigue_until: float = 0
    sangluo_until: float = 0
    jiutan_until: float = 0
    array_cd_until: float = 0
    flowers: set = field(default_factory=set)
    nails: int = 0
    silk_until: float = 0
    external_down_until: float = 0
    external_down: int = 0

class Encounter:
    def __init__(self, boss_id, members, now=0,*,policy=None,center=None,encounter_id='test-encounter'):
        if boss_id not in range(1,6) or len(set(members)) != len(members):
            raise ValueError('首领或成员列表无效')
        self.boss_id=boss_id
        self.members={actor:Member() for actor in members}
        self.now=now;self.phase=0;self.events=[];self.timers={}
        self.temperature=0;self.concentration=0;self.drink_ready=0
        self.array=None;self.array_serial=0;self.occupancy={}
        self.force=0;self.technique=0;self.drinking=None;self.enraged=False
        self.poison=None;self.sisters={i:True for i in range(3)};self.channel_stacks=0
        self.sister_alive={i:True for i in range(3)}
        self.silk=set();self.bahu=None;self.puppets={};self.puppet_serial=0
        self.shadows=0;self.liyuan_expansions=0;self.sword_intent=0
        self.swords=set();self.permanent_ice=[]
        self.policy=policy or LocalPolicy();self.center=self._position(center)if center is not None else None
        self.encounter_id=encounter_id;self.serial=0;self.active=True
        self.objects={};self.object_serial=0;self.array_points={};self.silk_span=0
        self.death_puppet=None;self._puppet_cycle=0;self._poison_serial=0;self._bahu_serial=0
        self._contacts=set();self._seen_hits=set();self._last_spatial=now
        self._enter(0)
        self.timers['spatial']=now+self.policy.spatial_tick

    def emit(self, kind, **values):
        self.serial+=1
        self.events.append(dict(kind=kind,time=self.now,id=f'{self.encounter_id}:{self.serial}',boss=self.boss_id,policy=POLICY,**values))

    def drain(self):
        events=self.events;self.events=[];return events

    def member(self, actor):
        member=self.members[actor]
        if not self.active or not member.alive or not member.connected:raise ValueError('成员死亡、掉线或战斗已结束')
        return member

    def die(self, actor, reason):
        member=self.members[actor]
        if not member.alive:return
        member.alive=False;member.carrying=None
        for occupants in self.occupancy.values():occupants.discard(actor)
        if actor in self.silk:self.break_silk()
        self.emit('death',effect='kill',actor=actor,actors=[actor],reason=reason)

    def all_damage(self, amount, reason):
        self.damage(self.living(),amount,reason,mode='flat',kind='raid_damage')

    def wipe(self, reason):
        for actor in list(self.members):
            if self.members[actor].alive:self.die(actor,reason)
        self.finish(False,reason)

    def advance(self, now):
        if type(now)not in(int,float)or not math.isfinite(now)or now<self.now:raise ValueError('场景时钟倒退或无效')
        while self.active and self.timers and min(self.timers.values())<=now:
            name=min(self.timers,key=lambda n:(self.timers[n],n));self.now=self.timers.pop(name)
            self._timer(name)
        self.now=now
        for member in self.members.values():
            if member.fatigue_until<=now:member.fatigue=0
            if member.external_down_until<=now:member.external_down=0
            if member.symbol_until<=now:member.symbol=None
        self._update_occupancy()

    def set_hp(self, hp, maximum, now):
        self.advance(now)
        if not self.active:return
        if maximum<=0 or not 0<=hp<=maximum:raise ValueError('首领血量无效')
        if hp==0:self.finish(True);return
        target=phase(self.boss_id,hp,maximum)
        if target<self.phase:raise ValueError('首领重置必须创建新一轮机制')
        for value in range(self.phase+1,target+1):self._enter(value)

    def _enter(self, value):
        if self.array and value!=self.phase:self._close_array('首领转阶段')
        self.phase=value;self.emit('phase',phase=value+1)
        if self.boss_id==1:
            if value==0:self.timers.update(frost=self.now+30,decay=self.now+45)
            if value==1:self.timers['array_open']=self.now+5.5
            if value==2:
                for name in ('array_open','array_end'):self.timers.pop(name,None)
                self.array=None;self.drinking=None
                self.emit('xianrenzui');self.timers['second_xianrenzui']=self.now+120
        elif self.boss_id==2:
            if value==1:self.timers['poison']=self.now+20
            if value==2:self.emit('spawn_patrol_umbrellas')
            if value==3:self.emit('spawn_sisters',ids=list(self.sisters))
        elif self.boss_id==3:
            if value==1:self.emit('spawn_lethal_disc')
            if value==2:self.timers['bahu']=self.now+30;self.emit('liyuansafe',duration=28)
            if value==3:
                self.timers.pop('bahu',None);self.bahu=None
                self.timers['puppet']=self.now+30
        elif self.boss_id==4:
            if value==1:self.emit('four_symbols_enabled')
            if value==2:self.timers['bagua']=self.now+15
            if value==3:
                self.timers.pop('bagua',None);self.array=None
                self.timers['liyuan']=self.now+20
        elif self.boss_id==5:
            if value==0:self.timers['sword_flash_warn']=self.now+15;self.timers['sword_flash']=self.now+20
            if value==1:self.emit('draw_swords_enabled')
            if value==2:
                self.emit('extreme_cold',actors=list(self.members),duration=180)
                self.timers['extreme_cold_end']=self.now+180
                self.emit('all_remaining_swords_enhanced')
        self._phase_extensions(value)

    def _legacy_timer(self, name):
        if name=='frost':
            for actor,member in self.members.items():
                if member.alive and member.connected and member.sangluo_until<=self.now:
                    member.frost+=1;self.emit('frost',effect='modifier',actor=actor,stacks=member.frost,slowed=member.frost>=5,speed_multiplier=self.policy.frost_speed if member.frost>=5 else 1)
            self.timers[name]=self.now+30
        elif name=='decay':
            self.temperature=max(0,self.temperature-1);self.concentration=max(0,self.concentration-1)
            self.timers[name]=self.now+45
        elif name=='array_open':self.open_drunken_array()
        elif name=='array_end':
            if self.array:self.all_damage(20000,'醉酒阵未站满');self.array=None
        elif name=='second_xianrenzui':
            self.enraged=True;self.force=self.technique=10
            self.emit('enrage',effect='boss_modifier',force=10,technique=10)
            self.emit('charged_raid_attack');self.emit('longyin_sanpo',damage=10000,forced_pull=True,unbreakable=True)
            self.timers['enrage_sweep']=self.now+30
        elif name in ('enrage_sweep','enrage_pull'):
            self.emit('nusao_qiankun' if name=='enrage_sweep' else 'longyin_sanpo',enhanced=True)
            self.timers['enrage_pull' if name=='enrage_sweep' else 'enrage_sweep']=self.now+30
        elif name=='poison':
            living=self.living()
            if living:
                self.mark_poison(actor=living[self._poison_serial%len(living)])
            self.timers[name]=self.now+20
        elif name=='poison_throw':
            if self.poison:
                data=self.poison;self.poison=None
                self.emit('lin_wanyang_throw',target=data['actor'],swapped=data['swapped'],color=data['color'])
                if data['actor']in self.living():self.flower(data['actor'],data['color'])
        elif name=='bahu':
            self.start_bahu()
            self.timers[name]=self.now+30
            self.emit('liyuansafe',duration=28)
        elif name=='puppet':
            self.spawn_puppet();self.timers[name]=self.now+30
        elif name=='bagua':
            if self.array:self._array_failed()
            self.open_bagua(self.policy.bagua_eyes);self.timers[name]=self.now+15
        elif name=='liyuan':
            self.liyuan_expansions+=1;radius=self.policy.liyuan_radius+self.policy.liyuan_step*self.liyuan_expansions
            self.emit('expand_liyuan',count=self.liyuan_expansions,radius=radius,arena_covered=self.liyuan_expansions>=3)
            for row in self.objects.values():
                if row['kind']=='expanding_liyuan':row['radius']=radius;self.emit('object_update',effect='object',operation='update',object=row['id'],radius=radius)
            self.timers[name]=self.now+20
        elif name=='sword_flash_warn':
            self.emit('sword_flash_warning',seconds=5);self.timers[name]=self.now+50
        elif name=='sword_flash':
            self.emit('sword_flash',requires_airborne=True)
            self.damage([a for a in self.living()if self.located(a)and self.members[a].grounded is True],self.policy.flash_fraction,'剑芒未跃起');self.timers[name]=self.now+50
        elif name=='extreme_cold_end':self.emit('extreme_cold_expired',soft_enrage=True)

    def pickup(self, actor, material):
        if self.boss_id!=1 or self.phase>1 or material not in ('wood','wine','water'):raise ValueError('材料或阶段无效')
        member=self.member(actor)
        obj=next((r for r in self.objects.values()if r['kind']=='material'and r['material']==material),None)
        if self.center is not None and(obj is None or not self.located(actor)or math.dist(member.position,obj['position'])>self.policy.contact_radius):raise ValueError('不在真实材料拾取范围')
        if member.carrying:raise ValueError('已在搬运材料')
        member.carrying=material
        member.fatigue+=1;member.fatigue_until=self.now+90
        self.emit('carry',actor=actor,material=material)
        self.emit('fatigue',effect='modifier',actor=actor,stacks=member.fatigue,duration=90,speed_multiplier=max(.5,1-member.fatigue*self.policy.fatigue_speed_per_stack))

    def cast(self, actor,action='skill'):
        member=self.member(actor)
        if action in('skill','roll'):self.interrupt_carry(actor,action)
        if member.silk_until>self.now:raise ValueError('儡丝期间不能翻滚、跳跃或施法')

    def received_damage(self, actor, amount):
        if amount>0:self.member(actor);self.interrupt_carry(actor,'实际受到伤害')

    def deposit(self, actor):
        member=self.member(actor);material=member.carrying
        if self.center is not None and(not self.located(actor)or math.dist(member.position,self.center)>self.policy.contact_radius):raise ValueError('不在真实酒锅范围')
        if material is None:raise ValueError('没有搬运材料')
        if material=='wood':self.temperature+=8
        elif material=='wine':self.concentration+=3
        else:self.concentration=max(0,self.concentration-6)
        member.carrying=None

    def hot_tick(self):
        # 由权威高温周期事件调用；用户未给出具体间隔。
        if self.temperature>41:self.concentration+=3

    def drink(self, actor, public_cd=None):
        member=self.member(actor)
        if self.center is not None and(not self.located(actor)or math.dist(member.position,self.center)>self.policy.contact_radius):raise ValueError('不在真实酒锅范围')
        if 24<=self.temperature<=40 and 20<=self.concentration<30:
            member.frost=0;member.sangluo_until=self.now+60;self.emit('sangluo',effect='modifier',actor=actor,duration=60,practical_temperature_union=True);return 'sangluo'
        if 30<=self.temperature<=40 and self.concentration>=30:
            if self.now<self.drink_ready:raise ValueError('九坛春公共冷却')
            public_cd=self.policy.public_drink_cd if public_cd is None else public_cd
            if public_cd<=0:raise ValueError('公共冷却必须为正数')
            member.jiutan_until=self.now+30;self.drink_ready=self.now+public_cd;self.emit('jiutan',effect='modifier',actor=actor,duration=30);return 'jiutan'
        raise ValueError('酒品温度或浓度不符')

    def open_drunken_array(self):
        if self.boss_id!=1 or self.phase!=1:raise ValueError('不在醉酒阵阶段')
        if self.array:self._array_failed()
        self.array_serial+=1;self.array=dict(id=self.array_serial,kind='drunken',eyes=3,required=1)
        self.occupancy={i:set() for i in range(3)};self.timers['array_end']=self.now+4
        self.emit('drunken_array',array=self.array_serial,duration=4)
        self._array_objects()

    def open_bagua(self, eyes):
        if self.boss_id!=4 or self.phase!=2 or eyes not in (1,2):raise ValueError('八卦阵阶段或阵眼数无效')
        if self.array:self._array_failed()
        self.array_serial+=1;self.array=dict(id=self.array_serial,kind='bagua',eyes=eyes,required=3)
        self.occupancy={i:set() for i in range(eyes)}
        self.emit('bagua',array=self.array_serial,eyes=eyes,required_per_eye=3)
        self._array_objects();self.timers['array_end']=self.now+15

    def occupy(self, actor, eye, array_id):
        member=self.member(actor);array=self.array
        if array is None or array['id']!=array_id or eye not in self.occupancy:raise ValueError('阵眼已变化')
        if eye in self.array_points and(not self.located(actor)or math.dist(member.position,self.array_points[eye])>self.policy.eye_radius):raise ValueError('成员不在实际阵眼范围')
        if array['kind']=='drunken' and (member.jiutan_until<=self.now or member.array_cd_until>self.now):
            raise ValueError('九坛春状态或踩阵冷却不满足')
        for occupied in self.occupancy.values():occupied.discard(actor)
        self.occupancy[eye].add(actor)
        if all(len(s)>=array['required'] for s in self.occupancy.values()):
            actors=set().union(*self.occupancy.values())
            if array['kind']=='drunken':
                for a in actors:self.members[a].array_cd_until=self.now+120
                self.emit('boss_dingli',effect='boss_dingli',mode='fraction_loss',value=1,reason='三名真实成员站满醉酒三眼')
                if self.drinking:self.finish_drinking(True)
            self.emit('array_completed',array=array_id,actors=sorted(actors),kind_name=array['kind'])
            self._close_array('阵眼完成')

    def leave_eye(self, actor):
        for occupants in self.occupancy.values():occupants.discard(actor)

    def start_drinking(self, kind):
        if self.boss_id!=1 or self.phase!=1 or kind not in ('force','technique'):raise ValueError('力技饮酒阶段不符')
        self.drinking=kind;self.emit('boss_drinking',kind_name=kind)

    def finish_drinking(self, interrupted):
        if self.drinking is None:raise ValueError('首领未在饮酒')
        kind=self.drinking;self.drinking=None
        self.timers.pop('drink_end',None)
        if interrupted:self.emit('drink_interrupted');return
        setattr(self,kind,min(10,getattr(self,kind)+1))
        if getattr(self,kind)>=10:
            self.emit('longyin_sanpo' if kind=='force' else 'nusao_qiankun',enhanced=True)
            if kind=='force':self.all_damage(10000,'十层力龙吟三破');self.control(self.living(),'forced_pull_unbreakable',1)
            else:self.damage(self.living(),self.policy.raid_attack_fraction,'十层技怒扫乾坤')

    def flower(self, actor, color):
        if self.boss_id!=2 or color not in ('red','blue','yellow'):raise ValueError('花色无效')
        member=self.member(actor);member.flowers.add(color)
        if len(member.flowers)>=3:self.die(actor,'第三种花色')
        else:self.emit('flower_debuffs',effect='modifier',actor=actor,attack=.65 if 'red' in member.flowers else 1,
                       defense=.65 if 'blue' in member.flowers else 1,healing=.65 if 'yellow' in member.flowers else 1)

    def swap_flowers(self, actor, other):
        if self.boss_id!=2 or actor==other:raise ValueError('换毒对象无效')
        first=self.member(actor);second=self.member(other)
        if self.center is not None and(not self.located(actor)or not self.located(other)or math.dist(first.position,second.position)>self.policy.contact_radius):raise ValueError('换毒对象不在真实交互范围')
        first.flowers,second.flowers=second.flowers,first.flowers
        if self.poison and self.poison['actor']in(actor,other)and self.now<self.poison['deadline']:self.poison['swapped']=True
        self.emit('flowers_swapped',actors=[actor,other])

    def infect_sister(self, actor, sister):
        if self.phase!=3 or self.boss_id!=2 or sister not in self.sisters:raise ValueError('师妹或阶段无效')
        if len(self.member(actor).flowers)!=2:raise ValueError('需要双色状态')
        obj=next((r for r in self.objects.values()if r['kind']=='sister'and r['sister']==sister),None)
        if self.center is not None and(obj is None or not self.located(actor)or math.dist(self.members[actor].position,obj['position'])>self.policy.contact_radius):raise ValueError('未实际接触师妹')
        self.sisters[sister]=False;self.emit('sister_defense_broken',effect='object',operation='set_vulnerable',sister=sister)

    def silk_pair(self, first, second):
        if self.boss_id!=3 or self.phase!=0 or first==second:raise ValueError('儡丝目标无效')
        self.break_silk()
        for actor in (first,second):self.member(actor).silk_until=self.now+30
        self.silk={first,second};self.emit('silk',actors=[first,second],duration=30)
        self.silk_span=math.dist(self.members[first].position,self.members[second].position)if self.located(first)and self.located(second)else 0
        self.control([first,second],'silk_no_roll_jump_skill',30);self.timers['silk_end']=self.now+30
        self.timers['puppet_cycle']=self.now+30+self.policy.puppet_cycle

    def break_silk(self):
        if self.silk:self.control(list(self.silk),'silk_clear',0);self.emit('silk_broken',actors=sorted(self.silk))
        for actor in self.silk:self.members[actor].silk_until=self.now
        self.silk.clear();self.timers.pop('silk_end',None)

    def pin_farthest(self, distances=None):
        if self.boss_id!=3 or self.phase!=1:raise ValueError('不在接钉阶段')
        if distances is None:
            if self.center is None:raise ValueError('接钉需要首领真实坐标')
            distances={a:math.dist(self.members[a].position,self.center)for a in self.living()if self.located(a)}
        actors=sorted((a for a in distances if a in self.living()),key=lambda a:(-distances[a],a))[:2]
        for actor in actors:self.members[actor].nails+=1
        self.emit('pinned',actors=actors);return actors

    def throw_nails(self, volley, cast_id):
        if self.bahu is None or self.bahu['id']!=cast_id:raise ValueError('八荒读条已变化')
        if sum(volley.values())!=4 or any(type(n)is not int or n<=0 or self.member(a).nails<n for a,n in volley.items()):
            raise ValueError('必须同一轮同时命中四颗已有钉子')
        for actor,count in volley.items():self.members[actor].nails-=count
        for _ in range(4):self.emit('boss_dingli',effect='boss_dingli',mode='fraction_loss',value=.25,reason='同轮穿心钉')
        self.timers.pop('bahu_end',None)
        self.bahu=None;self.emit('bahu_interrupted',dingli_fraction=1)

    def puppet_hit(self, actor):
        member=self.member(actor)
        member.external_down+=1;member.external_down_until=self.now+5
        self.emit('external_attack_down',effect='modifier',actor=actor,fraction=min(1,.05*member.external_down),duration=5)

    def puppet_break(self, puppet):
        if puppet not in self.puppets:raise ValueError('傀儡已不存在')
        row=self.puppets.pop(puppet);self.timers.pop(f'puppet_deadline:{puppet}',None);self.remove(row['object'],'傀儡破定');self.emit('puppet_broken',puppet=puppet)

    def shadow_contact(self):
        if self.boss_id!=4 or self.phase!=2:raise ValueError('不在充盈阶段')
        self.shadows+=1
        self.emit('fullness',effect='boss_modifier',stacks=self.shadows)
        if self.shadows>=3:self.wipe('三层充盈')

    def sword_hit(self, victims,attack_id=None):
        if self.boss_id!=5:raise ValueError('非公孙剑战斗')
        if attack_id is not None:
            if attack_id in self._seen_hits:return
            self._seen_hits.add(attack_id)
        if any(a in self.living()for a in victims):
            old=self.sword_intent
            self.sword_intent+=1
            self.emit('sword_intent',effect='boss_modifier',stacks=self.sword_intent,attack_multiplier=1+.1*self.sword_intent)
            if old<5<=self.sword_intent:self._feiyan();self.timers['feiyan']=self.now+self.policy.feiyan_period

    def break_dingli(self):
        if self.boss_id==1 and self.drinking:self.finish_drinking(True);return
        if self.boss_id!=5:raise ValueError('非公孙剑战斗')
        self.sword_intent=max(0,self.sword_intent-5)
        self.emit('sword_intent',effect='boss_modifier',stacks=self.sword_intent,attack_multiplier=1+.1*self.sword_intent)
        if self.sword_intent<5:self.timers.pop('feiyan',None)

    def draw_sword(self, actor, sword):
        if actor is not None:self.member(actor)
        if self.boss_id!=5 or self.phase<1 or sword in self.swords or sword not in ('yunv','chaoyang','other'):
            raise ValueError('剑或拔剑阶段无效')
        handle=next((r for r in self.objects.values()if r['kind']=='sword_handle'and r['sword']==sword),None)
        if actor is not None and self.center is not None and(handle is None or not self.located(actor)or math.dist(self.members[actor].position,handle['position'])>self.policy.contact_radius):raise ValueError('不在真实拔剑范围')
        if handle:self.remove(handle['id'],'已拔剑')
        self.swords.add(sword);self.emit('sword_drawn',sword=sword,enhanced=self.phase==2,unnamed=sword=='other')
        if sword=='chaoyang':self.emit('spawn_sword_clone',inherits_intent=True);self.spawn('sword_clone',point=self.center,inherits_intent=True);self.timers['clone']=self.now+self.policy.clone_period
        elif sword=='yunv':self.timers['ice']=self.now+self.policy.ice_period

    def ice_circle(self, position):
        if 'yunv' not in self.swords:raise ValueError('玉女剑尚未拔出')
        self.permanent_ice.append(tuple(position));self.emit('permanent_ice',position=tuple(position))
        self.spawn('permanent_ice',point=self._position(position),radius=self.policy.ice_radius)

    @staticmethod
    def _position(value):
        if len(value)not in(2,3)or any(type(x)not in(int,float)or not math.isfinite(x)for x in value):raise ValueError('需要真实有限场景坐标')
        return tuple(value)if len(value)==3 else(*value,0)

    def living(self):return[a for a,m in self.members.items()if m.alive and m.connected]

    def located(self,actor):
        m=self.members[actor]
        return m.alive and m.connected and m.position is not None and self.now-m.sampled_at<=self.policy.position_max_age

    def nearby(self,point,radius):
        return[a for a in self.living()if self.located(a)and math.dist(self.members[a].position,point)<=radius]

    def damage(self,actors,value,reason,*,mode='max_hp_fraction',kind='damage'):
        actors=[a for a in dict.fromkeys(actors)if self.members[a].alive and self.members[a].connected]
        if actors:self.emit(kind,effect='damage',actors=actors,mode=mode,value=value,amount=value,reason=reason)

    def control(self,actors,kind,duration):
        actors=[a for a in actors if self.members[a].alive and self.members[a].connected]
        if actors:self.emit('control',effect='control',actors=actors,control=kind,duration=duration)

    def spawn(self,kind,*,point=None,**values):
        self.object_serial+=1;key=self.object_serial
        self.objects[key]=dict(id=key,kind=kind,position=point,**values)
        self.emit('object_spawn',effect='object',operation='spawn',object=key,object_kind=kind,position=point,properties=values)
        return key

    def remove(self,key,reason):
        row=self.objects.pop(key,None)
        if row is not None:self.emit('object_remove',effect='object',operation='remove',object=key,object_kind=row['kind'],reason=reason)

    def around(self,count,spread):
        if self.center is None:return{}
        return{i:(self.center[0]+math.cos(i*math.tau/count)*spread,self.center[1]+math.sin(i*math.tau/count)*spread,self.center[2])for i in range(count)}

    def join(self,actor,*,point=None,career=None,alive=True,grounded=None,now=None):
        if now is not None:self.advance(now)
        if actor not in self.members:self.members[actor]=Member()
        m=self.members[actor];m.connected=True;m.alive=alive
        if point is not None:m.position=self._position(point);m.sampled_at=self.now
        if career is not None:m.career=career
        if grounded is not None:m.grounded=grounded
        self.emit('member_joined',actor=actor);self._update_occupancy()

    def leave(self,actor):
        m=self.members[actor];m.connected=False;m.position=None
        self.interrupt_carry(actor,'成员离开');self.leave_eye(actor)
        if actor in self.silk:self.break_silk()
        if self.poison and self.poison['actor']==actor:self.poison=None;self.timers.pop('poison_throw',None)
        if self.death_puppet and self.death_puppet['actor']==actor:self._clear_death_puppet('成员离开')
        for key,row in list(self.objects.items()):
            if row['kind']in('soul','shadow')and row['target']==actor:self.remove(key,'点名成员离开')
        self.emit('member_left',actor=actor)

    disconnect=leave

    def update_member(self,actor,*,point=None,connected=None,alive=None,grounded=None,career=None,now=None):
        if now is not None:self.advance(now)
        m=self.members[actor]
        if connected is False:self.leave(actor);return
        if connected is True:m.connected=True
        if alive is False and m.alive:self.die(actor,'共享场景确认死亡')
        elif alive is True:m.alive=True
        if point is not None:m.position=self._position(point);m.sampled_at=self.now
        if grounded is not None:m.grounded=grounded
        if career is not None:m.career=career
        self._update_occupancy();self._check_silk_span()

    def finish(self,success=True,reason='首领战结束'):
        if not self.active:return
        self.active=False;self.timers.clear();self._close_array(reason);self.break_silk()
        for m in self.members.values():m.carrying=None
        for key in list(self.objects):self.remove(key,reason)
        self.emit('encounter_finished',success=success,reason=reason)

    def clone(self):return copy.deepcopy(self)

    def dump_state(self):
        # 显式带类型标签保留整数actor键、set和tuple，供RoomWAL原子提案保存。
        def encode(v):
            if isinstance(v,Member):return{'@member':encode(vars(v))}
            if isinstance(v,LocalPolicy):return{'@policy':encode(vars(v))}
            if type(v)is dict:return{'@dict':[[encode(k),encode(x)]for k,x in v.items()]}
            if type(v)is set:return{'@set':[encode(x)for x in sorted(v,key=repr)]}
            if type(v)is tuple:return{'@tuple':[encode(x)for x in v]}
            if type(v)is list:return[encode(x)for x in v]
            return v
        return dict(schema='offline-tianfeng86-state-v1',state=encode(vars(self)))

    @classmethod
    def from_state(cls,data):
        if data['schema']!='offline-tianfeng86-state-v1':raise ValueError('天峰状态版本无效')
        def decode(v):
            if type(v)is list:return[decode(x)for x in v]
            if type(v)is not dict:return v
            if '@dict'in v:return{decode(k):decode(x)for k,x in v['@dict']}
            if '@set'in v:return set(decode(x)for x in v['@set'])
            if '@tuple'in v:return tuple(decode(x)for x in v['@tuple'])
            if '@member'in v:return Member(**decode(v['@member']))
            if '@policy'in v:return LocalPolicy(**decode(v['@policy']))
            raise ValueError('天峰状态类型无效')
        e=cls.__new__(cls);e.__dict__.update(decode(data['state']));return e

    def _phase_extensions(self,value):
        p=self.policy
        if self.boss_id==1:
            if value==0:
                self.timers.update(hot=self.now+p.hot_period,frost_damage=self.now+p.frost_tick)
                for i,material in enumerate(('wood','wine','water')):self.spawn('material',point=self.around(3,800).get(i),material=material)
                self.spawn('cauldron',point=self.center)
            if value==1:self.timers['boss_drink']=self.now+p.drink_period
            if value==2:
                for name in('hot','frost','decay','frost_damage','boss_drink','drink_end'):self.timers.pop(name,None)
                self._close_array('仙人醉阶段')
        elif self.boss_id==2:
            if value==0:
                for i,color in enumerate(('red','blue','yellow')):self.spawn('flower_source',point=self.around(3,450).get(i),color=color)
            if value==2:self._umbrellas();self.timers.update(umbrella=self.now+p.umbrella_period,perfume=self.now+p.perfume_period)
            if value==3:
                for i in range(3):self.spawn('sister',point=self.around(3,350).get(i),sister=i,shielded=True)
                self.timers['sister_channel']=self.now+p.sister_period
        elif self.boss_id==3:
            if value==0:self.timers['puppet_cycle']=self.now+p.puppet_cycle
            if value==1:
                self.timers.pop('puppet_cycle',None);self.break_silk();self._clear_death_puppet('转阶段')
                self.spawn('lethal_disc',point=self.center,radius=p.disc_radius);self.timers['nail']=self.now+p.nail_period
            if value==2:self.timers.pop('nail',None);self.timers['safe_end']=self.now+28
            if value==3:
                for name in('bahu_end','safe_end'):self.timers.pop(name,None)
        elif self.boss_id==4:
            if value==1:self.timers.update(symbols=self.now+p.symbols_period,souls=self.now+p.souls_period)
            if value==2:self.timers.pop('symbols',None);self.timers.pop('souls',None)
            if value==3:self._close_array('离渊阶段');self.spawn('expanding_liyuan',point=self.center,radius=p.liyuan_radius)
        elif self.boss_id==5:
            if value==1:
                for i,sword in enumerate(('yunv','chaoyang')):self.spawn('sword_handle',point=self.around(2,350).get(i),sword=sword)
            if value==2:
                for sword in('yunv','chaoyang'):
                    if sword not in self.swords:self.draw_sword(None,sword)

    def _timer(self,name):
        p=self.policy
        if name=='spatial':self._spatial();self.timers[name]=self.now+p.spatial_tick
        elif name=='hot':self.hot_tick();self.timers[name]=self.now+p.hot_period
        elif name=='frost_damage':
            for a in self.living():
                m=self.members[a]
                if m.frost and m.sangluo_until<=self.now:self.damage([a],p.frost_fraction_per_stack*m.frost,'冻伤')
            self.timers[name]=self.now+p.frost_tick
        elif name=='boss_drink':
            if not self.drinking:self.start_drinking('force'if self.force<=self.technique else'technique');self.timers['drink_end']=self.now+p.drink_cast
            self.timers[name]=self.now+p.drink_period
        elif name=='drink_end':
            if self.drinking:self.finish_drinking(False)
        elif name=='array_end':self._array_failed()
        elif name=='bahu_end':
            if self.bahu:self.emit('bahu_failed',cast=self.bahu['id']);self.bahu=None;self.damage(self.living(),p.bahu_failure_fraction,'八荒读条失败')
        elif name=='safe_end':self.emit('liyuansafe_ended')
        elif name=='puppet_cycle':
            alive=self.living()
            if alive:
                if self._puppet_cycle%2==0 and len(alive)>=2:self.silk_pair(*alive[:2])
                else:self.mark_death_puppet(next((a for a in alive if self.members[a].career==4),alive[0]))
                self._puppet_cycle+=1
            self.timers[name]=self.now+p.puppet_cycle
        elif name=='silk_end':self.break_silk()
        elif name=='death_puppet_end':self._explode_death_puppet()
        elif name=='nail':
            if self.center is not None:self.pin_farthest()
            self.timers[name]=self.now+p.nail_period
        elif name.startswith('puppet_deadline:'):
            ident=int(name.split(':')[1])
            if ident in self.puppets:self.emit('puppet_break_failed',puppet=ident);self.start_bahu('傀儡未破定')
        elif name=='umbrella':self._umbrellas();self.timers[name]=self.now+p.umbrella_period
        elif name=='perfume':self.perfume();self.timers[name]=self.now+p.perfume_period
        elif name=='sister_channel':
            self.channel_stacks+=sum(self.sister_alive.values());self.emit('sister_channel',effect='boss_modifier',stacks=self.channel_stacks,attack_multiplier=1+p.sister_stack_bonus*self.channel_stacks);self.timers[name]=self.now+p.sister_period
        elif name=='symbols':self.assign_symbols();self.timers[name]=self.now+p.symbols_period
        elif name=='souls':
            if self.living():self.spawn_souls(self.living()[0])
            self.timers[name]=self.now+p.souls_period
        elif name=='ice':
            actors=[a for a in self.living()if self.located(a)]
            if actors:self.ice_circle(self.members[actors[0]].position)
            self.timers[name]=self.now+p.ice_period
        elif name=='clone':
            if any(r['kind']=='sword_clone'for r in self.objects.values()):self.damage(self.living(),p.clone_fraction*(1+.1*self.sword_intent),'朝阳分身继承剑意')
            self.timers[name]=self.now+p.clone_period
        elif name=='feiyan':
            if self.sword_intent>=5:self._feiyan();self.timers[name]=self.now+p.feiyan_period
        elif name=='extreme_storm':self.damage(self.living(),p.cold_enrage_fraction,'180秒极寒软狂暴');self.timers[name]=self.now+p.spatial_tick
        elif name.startswith('object_end:'):self.remove(int(name.split(':')[1]),'持续时间结束')
        else:
            self._legacy_timer(name)
            if name=='array_open':self.timers[name]=self.now+p.array_period
            elif name=='bahu':self.timers['safe_end']=self.now+28
            elif name=='second_xianrenzui':self.damage(self.living(),p.raid_attack_fraction,'仙人醉满力技蓄力');self.all_damage(10000,'龙吟三破');self.control(self.living(),'forced_pull_unbreakable',1)
            elif name=='enrage_sweep':self.damage(self.living(),p.raid_attack_fraction,'满技怒扫乾坤')
            elif name=='enrage_pull':self.all_damage(10000,'龙吟三破');self.control(self.living(),'forced_pull_unbreakable',1)
            elif name=='extreme_cold_end':self.timers['extreme_storm']=self.now+p.spatial_tick

    def interrupt_carry(self,actor,reason):
        m=self.members[actor]
        if m.carrying:self.emit('carry_interrupted',actor=actor,material=m.carrying,reason=reason);m.carrying=None

    def _close_array(self,reason):
        if self.array:
            for key in self.array.get('objects',[]):self.remove(key,reason)
        self.array=None;self.occupancy={};self.array_points={};self.timers.pop('array_end',None)

    def _array_objects(self):
        self.array_points=self.around(self.array['eyes'],self.policy.eye_spread)
        self.array['objects']=[self.spawn('array_eye',point=self.array_points.get(i),eye=i,array=self.array['id'],required=self.array['required'],radius=self.policy.eye_radius)for i in self.occupancy]

    def _array_failed(self):
        if not self.array:return
        kind=self.array['kind'];ident=self.array['id'];self._close_array('阵眼超时');self.emit('array_failed',array=ident,kind_name=kind)
        if kind=='drunken':self.all_damage(20000,'醉酒阵未站满')
        else:self.emit('bagua_unresolved',reason='15秒未满足每眼三人')

    def _update_occupancy(self):
        if not self.array:return
        for eye,rows in self.occupancy.items():
            for a in list(rows):
                m=self.members[a]
                eligible=m.alive and m.connected and(self.array['kind']!='drunken'or m.jiutan_until>self.now and m.array_cd_until<=self.now)
                if not eligible or eye in self.array_points and(not self.located(a)or math.dist(m.position,self.array_points[eye])>self.policy.eye_radius):rows.remove(a)
        if self.array_points:
            for actor in self.living():
                m=self.members[actor]
                if not self.located(actor):continue
                if self.array['kind']=='drunken'and(m.jiutan_until<=self.now or m.array_cd_until>self.now):continue
                choices=[(math.dist(m.position,point),eye)for eye,point in self.array_points.items()if math.dist(m.position,point)<=self.policy.eye_radius]
                self.leave_eye(actor)
                if choices:self.occupancy[min(choices)[1]].add(actor)
        if self.array and all(len(rows)>=self.array['required']for rows in self.occupancy.values()):
            # occupy最后一人沿同一完成路径，且配置几何后再次核坐标。
            eye=next(iter(self.occupancy));actor=next(iter(self.occupancy[eye]));self.occupy(actor,eye,self.array['id'])

    def mark_poison(self,color=None,actor=None):
        if self.boss_id!=2 or self.phase<1:raise ValueError('不在传毒阶段')
        living=self.living()
        if not living:return
        actor=living[self._poison_serial%len(living)]if actor is None else actor;self.member(actor)
        color=color or('red'if self._poison_serial%2==0 else'blue')
        if color not in('red','blue','yellow'):raise ValueError('花色无效')
        self._poison_serial+=1;self.poison=dict(actor=actor,color=color,swapped=False,deadline=self.now+5)
        self.emit('poison_mark',actor=actor,color=color,marker='pink_triangle',window=5);self.timers['poison_throw']=self.now+5

    def _umbrellas(self):
        for i,point in self.around(3,450).items():self.spawn('patrol_umbrella',point=point,color=('red','blue','yellow')[i],radius=self.policy.contact_radius)

    def perfume(self):
        p=self.policy;self.emit('perfume_warning',length=p.perfume_length,half_width=p.perfume_half_width,red_frame_not_hit_boundary=True)
        if self.center is None:return
        victims=[a for a in self.living()if self.located(a)and 0<=self.members[a].position[0]-self.center[0]<=p.perfume_length and abs(self.members[a].position[1]-self.center[1])<=p.perfume_half_width]
        self.damage(victims,p.perfume_fraction,'香意痕实际矩形')

    def _check_silk_span(self):
        if len(self.silk)==2:
            a,b=sorted(self.silk)
            if self.located(a)and self.located(b)and math.dist(self.members[a].position,self.members[b].position)>=self.silk_span+self.policy.silk_break_extra:self.break_silk()

    def mark_death_puppet(self,actor):
        if self.boss_id!=3 or self.phase!=0:raise ValueError('不在生死傀儡阶段')
        self.member(actor);self._clear_death_puppet('新生死傀儡')
        key=self.spawn('death_puppet',point=self.members[actor].position,target=actor)
        self.death_puppet=dict(actor=actor,object=key,substituted=False,decoy=None)
        self.emit('death_puppet_mark',actor=actor,duration=self.policy.death_puppet_seconds);self.timers['death_puppet_end']=self.now+self.policy.death_puppet_seconds

    def substitute(self,actor,decoy_position=None):
        m=self.member(actor)
        if m.career!=4 or not self.death_puppet or self.death_puppet['actor']!=actor:raise ValueError('需要被标记唐门真实使用自替身')
        self.death_puppet['substituted']=True;self.death_puppet['decoy']=self._position(decoy_position)if decoy_position is not None else m.position
        self.emit('death_puppet_substituted',actor=actor,position=self.death_puppet['decoy'])

    def _clear_death_puppet(self,reason):
        if self.death_puppet:self.remove(self.death_puppet['object'],reason)
        self.death_puppet=None;self.timers.pop('death_puppet_end',None)

    def _explode_death_puppet(self):
        data=self.death_puppet
        if not data:return
        point=data['decoy']if data['substituted']else self.members[data['actor']].position
        victims=self.nearby(point,self.policy.death_puppet_radius)if point is not None else[]
        if data['substituted']:victims=[a for a in victims if a!=data['actor']]
        self.emit('death_puppet_explosion',position=point,substituted=data['substituted'])
        self.damage(victims,self.policy.death_puppet_fraction,'死傀儡爆炸');self._clear_death_puppet('爆炸结束')

    def validate_dart_lurer(self,actor,catchers):
        self.member(actor)
        if not catchers or self.center is None or not self.located(actor)or any(not self.located(a)for a in catchers):raise ValueError('拉镖与接钉者需要新鲜位置')
        if math.dist(self.members[actor].position,self.center)>=min(math.dist(self.members[a].position,self.center)for a in catchers):raise ValueError('拉镖者必须比接钉者更近')
        return True

    def disc_contact(self,actor):self.member(actor);self.die(actor,'天雷旋刃接触')

    def start_bahu(self,reason='30秒八荒轮次'):
        if self.boss_id!=3 or self.phase not in(2,3):raise ValueError('八荒阶段不符')
        if self.bahu:return self.bahu['id']
        self._bahu_serial+=1;self.bahu=dict(id=self._bahu_serial,nails=0,reason=reason)
        self.emit('bahuang_jumie',cast=self.bahu['id'],required_nails=4,duration=self.policy.bahu_cast,reason=reason)
        self.timers['bahu_end']=self.now+self.policy.bahu_cast;return self.bahu['id']

    def spawn_puppet(self):
        self.puppet_serial+=1;ident=self.puppet_serial
        key=self.spawn('combat_puppet',point=self.center,puppet=ident,requires_dingli_break=True)
        self.puppets[ident]=dict(object=key,spawned=self.now,dragged=False)
        self.emit('spawn_puppet',puppet=ident);self.timers[f'puppet_deadline:{ident}']=self.now+self.policy.puppet_deadline;return ident

    def drag_puppet(self,actor,puppet,point):
        m=self.member(actor)
        if m.career!=4 or puppet not in self.puppets or self.center is None:raise ValueError('需要唐门拉出当前傀儡')
        point=self._position(point)
        if math.dist(point,self.center)<self.policy.puppet_drag_distance:raise ValueError('傀儡未离开首领范围')
        row=self.puppets[puppet];row['dragged']=True;self.objects[row['object']]['position']=point
        self.emit('object_update',effect='object',operation='move',object=row['object'],position=point)
        self.timers[f'puppet_deadline:{puppet}']=self.now+10

    def assign_symbols(self,mapping=None):
        if self.boss_id!=4 or self.phase!=1:raise ValueError('不在四象阶段')
        if mapping is None:
            count=min(4,max(2,len(self.living())//3));mapping={a:f'gua{i%count}'for i,a in enumerate(self.living())}
        else:
            count=len(set(mapping.values()))
            if not 2<=count<=4:raise ValueError('四象每轮需要2至4种阵')
        if not mapping:return
        for a,symbol in mapping.items():m=self.member(a);m.symbol=symbol;m.symbol_until=self.now+self.policy.symbols_duration
        self.emit('four_symbols',mapping=dict(mapping),array_count=count,duration=self.policy.symbols_duration)

    def sister_defeated(self,sister):
        if self.sisters[sister]:raise ValueError('师妹尚未双色破防')
        self.sister_alive[sister]=False
        for key,row in list(self.objects.items()):
            if row['kind']=='sister'and row['sister']==sister:self.remove(key,'实际击杀师妹')
        self.emit('sister_defeated',sister=sister)

    def interact(self,actor,key):
        self.member(actor);obj=self.objects[key]
        if obj['position']is not None and(not self.located(actor)or math.dist(self.members[actor].position,obj['position'])>self.policy.contact_radius):raise ValueError('物件不在实际交互范围')
        kind=obj['kind']
        if kind=='material':return self.pickup(actor,obj['material'])
        if kind=='cauldron':return self.deposit(actor)if self.members[actor].carrying else self.drink(actor)
        if kind=='flower_source':return self.flower(actor,obj['color'])
        if kind=='sword_handle':return self.draw_sword(actor,obj['sword'])
        if kind=='sister':return self.infect_sister(actor,obj['sister'])
        if kind=='array_eye':return self.occupy(actor,obj['eye'],obj['array'])
        raise ValueError('此物件不接受F交互；需真实命中或技能事件')

    def spawn_souls(self,actor):
        self.member(actor)
        for point in self.around(3,500).values():self.spawn('soul',point=point,target=actor,radius=self.policy.soul_radius)
        self.emit('three_souls',actor=actor,count=3)

    def shadow_touch_boss(self,object_id):
        if self.objects[object_id]['kind']not in('shadow','soul'):raise ValueError('不是当前影子')
        self.remove(object_id,'接触首领');self.shadow_contact()

    def spawn_shadow(self,actor,point):self.member(actor);return self.spawn('shadow',point=self._position(point),target=actor,radius=self.policy.soul_radius)

    def guixuan(self,actor):
        self.member(actor)
        if not self.located(actor):raise ValueError('归玄需要真实目标位置')
        key=self.spawn('guixuan',point=self.members[actor].position,radius=self.policy.guixuan_radius)
        self.timers[f'object_end:{key}']=self.now+self.policy.guixuan_seconds

    def share_hit(self,actor):
        self.member(actor)
        if not self.located(actor):raise ValueError('分摊需要真实目标位置')
        actors=self.nearby(self.members[actor].position,self.policy.share_radius)
        self.damage(actors,self.policy.share_damage/len(actors),'和光同尘分摊',mode='flat')

    def weiming(self,actor,segment):
        m=self.member(actor)
        if segment not in(1,2,3,4):raise ValueError('微明生灭段数无效')
        if segment<4:m.controlled_until=self.now+self.policy.weiming_control;self.control([actor],'stun',self.policy.weiming_control)
        elif m.controlled_until>self.now:self.damage([actor],self.policy.weiming_fraction,'微明生灭第四段未解控')

    def release_control(self,actor):self.member(actor).controlled_until=self.now;self.control([actor],'clear',0)

    def _feiyan(self):self.emit('feiyan_zhuyue',high_damage=True);self.damage(self.living(),self.policy.feiyan_fraction*(1+.1*self.sword_intent),'五层剑意飞燕逐月')

    def flying_sword(self,actor):
        self.member(actor)
        if not self.located(actor):raise ValueError('意剑需要真实落点')
        return self.spawn('flying_sword',point=self.members[actor].position,target=actor,destructible=True)

    def destroy_object(self,actor,key):
        self.member(actor);row=self.objects[key]
        if row['kind']=='flying_sword':self.emit('boss_dingli',effect='boss_dingli',mode='fraction_loss',value=self.policy.flying_sword_dingli,reason='击毁意剑')
        elif row['kind']!='sword_clone':raise ValueError('物件不能由此击毁')
        self.remove(key,'真实攻击击毁')

    def reflect_rain(self,actor,accepted_wuhen):
        self.member(actor)
        if not accepted_wuhen:raise ValueError('需要真实无痕反弹判定')
        self.emit('rain_reflected',actor=actor)

    def _spatial(self):
        self._check_silk_span();self._update_occupancy();p=self.policy;contacts=set()
        if len(self.silk)==2:
            a,b=sorted(self.silk)
            if self.located(a)and self.located(b):
                start=self.members[a].position;end=self.members[b].position;v=tuple(end[i]-start[i]for i in range(3));den=sum(x*x for x in v)
                for actor in self.living():
                    if actor in self.silk or not self.located(actor):continue
                    point=self.members[actor].position;t=max(0,min(1,sum((point[i]-start[i])*v[i]for i in range(3))/den))if den else 0
                    if math.dist(point,tuple(start[i]+t*v[i]for i in range(3)))<=p.silk_touch_radius:self.damage([actor],p.silk_fraction,'他人接触儡丝')
        symbols=[a for a in self.living()if self.located(a)and self.members[a].symbol and self.members[a].symbol_until>self.now]
        for i,a in enumerate(symbols):
            for b in symbols[i+1:]:
                if self.members[a].symbol==self.members[b].symbol and math.dist(self.members[a].position,self.members[b].position)<=p.symbols_radius:
                    pair=('symbol',a,b);contacts.add(pair)
                    if pair not in self._contacts:self.damage([a,b],p.symbols_fraction,'同卦重叠')
        dt=self.now-self._last_spatial;self._last_spatial=self.now
        for key,row in list(self.objects.items()):
            point=row['position'];kind=row['kind']
            if point is None:continue
            if kind in('soul','shadow'):
                actor=row['target']
                if not self.located(actor):continue
                destination=self.members[actor].position;distance=math.dist(point,destination);ratio=min(1,p.soul_speed*dt/distance)if distance else 1
                point=row['position']=tuple(point[i]+(destination[i]-point[i])*ratio for i in range(3))
                self.emit('object_update',effect='object',operation='move',object=key,position=point)
                if self.phase==2 and self.center is not None and math.dist(point,self.center)<=p.soul_radius:
                    self.shadow_touch_boss(key)
                    if not self.active:return
                    continue
                victims=self.nearby(point,p.soul_radius)
                if victims:self.damage(victims,p.soul_fraction,'三魂聚魄接触');self.remove(key,'魂球命中')
            elif kind=='lethal_disc':
                for actor in self.nearby(point,row['radius']):self.disc_contact(actor)
            elif kind=='patrol_umbrella':
                for a in self.nearby(point,row['radius']):
                    contact=(key,a);contacts.add(contact)
                    if contact not in self._contacts:self.control([a],'knockup',p.knockup_seconds)
            elif kind=='permanent_ice':
                actors=self.nearby(point,row['radius']);self.damage(actors,p.ice_fraction,'永久冰圈');self.control(actors,'freeze',p.ice_freeze)
            elif kind=='expanding_liyuan':self.damage(self.living()if self.liyuan_expansions>=3 else self.nearby(point,row['radius']),p.liyuan_fraction,'离渊覆盖')
            elif kind=='guixuan':self.damage(self.nearby(point,row['radius']),p.liyuan_fraction,'归玄范围')
            elif kind=='combat_puppet':
                actors=self.nearby(point,p.contact_radius)
                for actor in actors:self.puppet_hit(actor)
                self.damage(actors,p.puppet_fraction,'傀儡攻击')
        self._contacts=contacts
