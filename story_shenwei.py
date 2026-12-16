"""神威天刀营，大门奇袭、营中护卫与李元。"""
from story_dialogue import SchoolBattle,ScenePath


def _dead_count(d,start,stop):
    return d.school_event.defeated_count(start,stop)


class TiandaoCamp(SchoolBattle):
    combat_steps=(*range(1,7),*range(9,16),*range(17,21),22)
    batch_spans=((1,0,6),(9,6,13),(17,13,17))
    speeches={0:((7.7,325378),(0,61834)),7:((5,325796),),
              16:((9.68,326017),(0,326025)),21:((8.31,326050),)}

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        self.counts=None

    def start(self):
        if 1<=self.step<=6:return [self.cue(61834)]
        if self.step==8:return [self.cue(61843),self.cue(325888)]
        if 9<=self.step<=15:return [self.cue(61852)]
        if 17<=self.step<=20:return [self.cue(61861)]
        if self.step==22:return [self.cue(61870)]
        return []

    def poll(self,combat):
        from static.dungeons.designer_event_protocol import full_data
        d=self.d
        if d.store.state.travel['pending']:return []
        counts=(_dead_count(d,0,2),_dead_count(d,2,6),int(self.step>=9),
                _dead_count(d,6,13),_dead_count(d,13,17),_dead_count(d,17,18))
        packets=[]
        if counts!=self.counts:
            self.counts=counts
            slots=[0]*32
            for slot,count in zip((20,18,21,22,23,24),counts):slots[slot-1]=count
            packets.append(full_data(self.spec.event,d.context['created'],event_ints=slots))
        return [*packets,*super().poll(combat)]

    def scene(self,step):
        d=self.d
        world=d.c.npcs
        if step==8:
            sample=d._sample()
            if not sample:return []
            x,y,_,layer=sample[0]
            if layer or abs(x-196491)>5000 or abs(y-285792)>5000:return []
            if any(world.points[k]['actor'] not in world.visible for k in ('21','319')):return []
            return self.dialogue([(2,[self.cue(325859),self.cue(328121)]),(4,[self.cue(325869)]),
                (8,[self.cue(330582),self.cue(330610)]),(2,[self.cue(330620)])])
        if step!=23:raise ValueError(f'未知的天刀营桥段 {step}')
        han=world.points['21']['actor']
        envoy=world.points['20']['actor']
        if han not in world.visible or envoy not in world.visible:return []
        return self.dialogue([(2.69,[self.cue(326069)]),(4.7,[self.cue(326075,envoy)]),
            (2.96,[self.cue(326083,han)]),(3,[self.cue(326091)])])

    def leave(self):
        return [self.cue(319982)]


class FlyingBlade(SchoolBattle):
    combat_steps=tuple(range(1,16))
    batch_spans=((1,0,8),(9,8,13),(14,13,15))
    speeches={0:((5.46,321302),(0,364760))}

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        self.routes=self.stage['actor_paths']
        self.ambush=tuple(k for k in self.routes if k not in ('561','136'))
        self.walks={}
        self.counts=None
        for slot in self.ambush:
            if self.step>18:self.place(slot,-1)
        if self.step>=21:self.place('136',-1 if self.step>=23 else 3)

    def place(self,slot,index):
        x,y,_,layer,*_=self.routes[slot][index]
        self.d.c.npcs.points[slot].update(x=x,y=y,layer=layer)

    def start(self):
        if self.step<=15:return [self.cue(319101),self.cue(364760)]
        if self.step<=17:return [self.cue(323502)]
        return []

    def poll(self,combat):
        from static.dungeons.designer_event_protocol import full_data
        if self.d.store.state.travel['pending']:return []
        step=self.step
        counts=_dead_count(self.d,0,15),int(step>=18)
        packets=[]
        if counts!=self.counts:
            self.counts=counts
            slots=[0]*32
            slots[9],slots[1]=counts
            packets.append(full_data(self.spec.event,self.d.context['created'],event_ints=slots))
        return [*packets,*super().poll(combat)]

    def scene(self,step):
        d=self.d
        world=d.c.npcs
        if step==17:
            import math
            sample=d._sample()
            if not sample or sample[0][3] or math.dist(sample[0][:2],(175115,203616))>270.414001:return []
            return self.dialogue([(0,[self.cue(321997)])])
        if step in (16,18,20,22):
            slots=self.ambush if step==18 else ('561',) if step==16 else ('136',)
            packets=[]
            if not self.walks:
                self.walks={k:ScenePath(self,k) for k in slots}
                if step==16:packets.extend([self.cue(322715),self.cue(323502)])
                if step==20:packets.append(self.cue(316084))
            for k,walk in self.walks.items():
                if walk.finished:continue
                route=self.routes[k]
                if step==20:route=route[:4]
                if step==22:route=route[3:]
                # 伏兵到位后原地待命，叶开在第四点使用飞刀，均可立即接续演出。
                packets+=walk.poll(route,advance=False,wait_at_end=step not in (18,20))
            if all(w.finished for w in self.walks.values()):
                self.advance()
                self.walks.clear()
            return packets
        leader=world.points['144']['actor']
        ye=world.points['136']['actor']
        if step==19:
            if leader not in world.visible:return []
            return self.dialogue([(1,[self.cue(316076)]),(9.4,[self.cue(318,leader)]),
                (7.9,[self.cue(364093,leader)]),(6.8,[self.cue(320139,leader)]),
                (11.26,[self.cue(318300),self.cue(2576)])])
        if step==21:
            from native_dungeon_packets import build_unit_dead
            from skill_protocol import build_cast_visual_probe
            enemies=[world.points[k]['actor'] for k in self.ambush]
            if not {ye,*enemies}<=world.visible:return []
            d.flow=(d.flow+1)&65535
            return self.dialogue([(1,[self.cue(320577,ye),
                build_cast_visual_probe(60320,ye,d.flow,routine=0x101,targets=enemies)]),
                (3.5,[self.cue(316976),self.cue(2222),
                *(build_unit_dead(a,timestamp=int(d.store.wall_clock())) for a in enemies)])])
        if step==23:
            if ye not in world.visible:return []
            return self.dialogue([(6,[self.cue(316335),self.cue(4939,ye)])])
        raise ValueError(f'未知的怪石林桥段 {step}')

    def leave(self):
        return [self.cue(316335),self.cue(321997)]


class YangjiaAssault(SchoolBattle):
    combat_steps=(*range(1,8),9,11,*range(13,19),*range(20,25))
    batch_spans=((1,0,7),(13,9,15),(20,15,19))
    speeches={8:((4.32,483),),
              12:((2.2,13409),(12.9,13407)),19:((7.6,755),)}

    def __init__(self,dungeon,spec):
        from story_dialogue import SceneTracks
        super().__init__(dungeon,spec)
        self.panel=None
        self.marches={}
        self.started={}
        for k,route in self.stage['ally_paths'].items():
            stage=12 if int(k)>=661 else 8 if int(k)>=651 else 0
            self.marches.setdefault(stage,{})[k]=route
        self.marches[10]={'389':self.stage['duel_path']}
        self.marches={stage:SceneTracks(dungeon,routes) for stage,routes in self.marches.items()}
        for stage,track in self.marches.items():
            if self.step>stage:
                self.started[stage]=dungeon.clock()-max(times[-1] for times in track.times.values())

    def start(self):
        return [self.cue(11963)] if self.step<25 else []

    def poll(self,combat):
        from static.dungeons.designer_event_protocol import full_data,notify_section
        d=self.d
        if d.store.state.travel['pending']:return []
        step=self.step
        packets=[]
        for stage,track in self.marches.items():
            if step>=stage:
                start=self.started.setdefault(stage,d.clock())
                packets+=track.poll(d.clock()-start)
        section=1 if step<8 else 2 if step<12 else 3 if step<19 else 4
        counts=[0]*32
        counts[8]=_dead_count(d,0,7)
        counts[2],counts[3]=_dead_count(d,7,8),_dead_count(d,8,9)
        counts[9]=_dead_count(d,9,15)
        counts[5],counts[7]=_dead_count(d,15,19),_dead_count(d,19,20)
        if self.panel!=(section,counts):
            opened=d.context['created']
            packets.append(full_data(self.spec.event,opened,event_ints=counts))
            if self.panel is None or section!=self.panel[0]:packets.append(notify_section(section,opened))
            self.panel=(section,counts)
        return [*packets,*super().poll(combat)]

    def scene(self,step):
        if step==0:
            sc=self.d.c.npcs.points['422']['actor']
            return self.dialogue([(10.56,[self.cue(12295,sc),self.cue(285)])])
        if step==10:
            from native_system_chat import build_system_chat
            landing=self.marches[10].times['389'][1]
            shout=build_system_chat('【张文拓】兄弟我来了！！！',server_time=int(self.d.store.wall_clock()))
            return self.dialogue([(landing,[self.cue(13356)]),(4.35-landing,[shout]),(3.2,[self.cue(13364)])])
        if step==25:
            commander=self.d.c.npcs.points['661']['actor']
            return self.dialogue([(6,[self.cue(12114,commander),self.cue(1034)]),(10,[self.cue(10136)])])
        raise ValueError(f'未知的杨家谷总攻桥段 {step}')

    def leave(self):
        return [self.cue(11966)]
