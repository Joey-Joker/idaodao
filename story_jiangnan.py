"""枫桥镇与斜云小径的原场景、接头人物和战斗。"""
from native_system_chat import build_system_chat
from story_dialogue import ScenePath
from story_hangzhou import HangzhouEncounter
from story_places import FENGQIAO_TOWN,JIANGNAN_COUPLE,LION_SLOPE


class JiangnanBattle(HangzhouEncounter):
    sections=()

    def __init__(self,dungeon):
        super().__init__(dungeon)
        self.panel_step=None
        self.panel_state=None

    def poll(self,combat):
        packets=self.scene_poll(combat)
        step=self.step
        if step==self.panel_step or self.d.store.state.travel['pending']:return packets
        self.panel_step=step
        counts=[0]*32
        for slot,finished in self.objective_steps.items():
            counts[slot-1]=int(step>=finished)
        for combat_step,row in zip(self.combat_steps,self.d.rows,strict=True):
            if combat_step>=step:break
            counts[self.kill_slots[row['template_id']]-1]+=1
        section=next((number for end,number in self.sections if step<=end),None)
        if self.panel_state==(counts,section):return packets
        self.panel_state=(counts,section)
        from static.dungeons.designer_event_protocol import full_data,notify_section
        opened=self.d.context['created']
        progress=[full_data(self.spec.event,opened,event_ints=counts)]
        if section:progress.append(notify_section(section,opened))
        return [*progress,*packets]


class JiangnanEncounter(JiangnanBattle):
    camera_actors={}

    def __init__(self,dungeon):
        super().__init__(dungeon)
        self.walks={step:ScenePath(self,str(slot)) for step,slot in self.walkers.items()}
        for step,slot in self.walkers.items():
            if self.step>step:
                x,y,_,layer,*_=self.stage['actor_paths'][str(slot)][-1]
                dungeon.c.npcs.points[str(slot)].update(x=x,y=y,layer=layer)

    def start(self):
        return [self.cue(c) for c in self.intro]

    def scene_poll(self,combat):
        d=self.d
        step=self.step
        if d.store.state.travel['pending']:return []
        if step==self.spec.done:return d.c.instances._leave(f'jiangnan:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0:return combat()
        if step in self.combat_steps:return self.fight(combat)
        if step in self.walks:
            return self.walks[step].poll(self.stage['actor_paths'][str(self.walkers[step])])
        if self.next_line:
            packets=self.play_due()
            if packets is not None:return packets
            self.advance()
            self.next_line=0
            return []
        if step in self.hints and self.shown!=step:
            self.shown=step
            panel,hint=self.hints[step]
            packets=[self.cue(panel)] if panel else []
            packets.append(build_system_chat(f"【{self.stage['name']}】{hint}",server_time=int(d.store.wall_clock())))
            return packets
        world=d.c.npcs
        if any(world.points[str(slot)]['actor'] not in world.visible for slot in self.camera_actors.get(step,())):return []
        if step in self.talks:
            actor=world.points[str(self.talks[step])]['actor']
            if world.talking!=actor or not world.interaction_point(actor):return []
        if step in self.areas:
            sample=d._sample()
            if not sample:return []
            x,y,_,layer=sample[0]
            cx,cy,width,height=self.areas[step]
            if layer:return []
            if height:
                if abs(x-cx)>width or abs(y-cy)>height:return []
            elif (x-cx)**2+(y-cy)**2>width**2:return []
        lines=[]
        for delay,number,slot in self.speeches[step]:
            actor=world.points[str(slot)]['actor'] if slot else 0
            if actor and actor not in world.visible:return []
            lines.append((delay,[self.cue(number,actor)]))
        return self.dialogue(lines)


class FengqiaoTown(JiangnanEncounter):
    spec=FENGQIAO_TOWN
    intro=(265813,265803)
    stop=147963
    combat_steps=(7,*range(9,39),40,*range(42,66),70)
    objective_steps={7:1,1:3,19:4,2:5}
    kill_slots={20105012:4,20105065:8,20105063:9,20105067:10,20105013:11,
                20105068:12,20105070:13,20105069:14,20105011:16}
    panels=((7,145142),(38,145143),(40,145144),(65,145145),(70,145146))
    walkers={1:970,3:700,5:796,67:702,68:703}
    talks={0:701,4:796}
    areas={2:(81670,264991,3592.669922,2516.780029),6:(84588,258093,1811.958740,1693.371948),
           66:(90919,259185,1552.078491,2285.008057)}
    hints={0:(145134,'与码头的唐二交谈。'),2:(145137,'穿过码头，到枫桥镇寻找接引人。'),
           4:(145141,'向屋后的暗哨打听消息。'),6:(145142,'前往南厢（842，2574）寻找沈月魂。'),
           66:(145146,'赶往公孙独处（907，2588），支援齐家父女。')}
    speeches={
        0:((0,178313,701),(5,179956,0),(0,153989,701)),
        2:((5,139148,700),),4:((0,178681,0),(3,220760,796),(5,222937,796),(0,262275,0)),
        6:((5,175379,0),(0,187010,0),(6,177442,0),(5,195772,475),(0,178729,0)),
        8:((4,181246,0),(0,7335,0),(3,177449,0)),
        39:((4,40333,0),(2,95781,0),(5,192411,477)),
        41:((0,31372,0),(3,201214,0)),66:((0,28377,0),),
        69:((0,181357,0),(4,232771,702),(4,181371,479),(4,181381,703),
            (0,248395,702),(0,216409,703),(2,265822,0),(0,181219,0)),
        71:((4,265825,0),(4,176308,703),(5,182433,702)),
    }


class JiangnanCouple(JiangnanEncounter):
    spec=JIANGNAN_COUPLE
    intro=()
    stop=66967
    combat_steps=(*range(3,9),10,11,*range(13,20))
    objective_steps={1:1,7:21}
    kill_slots={20104501:2,10104543:3,10104544:4,20104503:5,10104542:6}
    sections=((2,1),(8,2),(11,3),(19,4),(22,5))
    panels=()
    walkers={1:733,2:734}
    areas={0:(110590,276595,1200,0)}
    talks={20:734}
    camera_actors={0:(733,734,737,742),12:(734,738)}
    hints={0:(0,'到山间小屋（1106，2766）查看被追赶的两人。'),
           20:(0,'与获救的钟怡（1093，2781）交谈。')}
    speeches={0:((0,68968,0),(3,67189,0),(3,67080,0),(6,68980,0),(6,67102,0),(0,67112,0)),
              9:((6,12898,0),),12:((19,69319,0),),20:((18,67923,0),),21:((3,68637,0),)}


class LionSlope(JiangnanEncounter):
    spec=LION_SLOPE
    stop=1919
    intro=(1344,)
    combat_steps=()
    kill_slots={}
    objective_steps={2:1}
    walkers={}
    talks={}
    hints={}
    areas={0:(291493,252926,1000,0)}
    camera_actors={0:(1265,1273),1:(1263,1264),5:(1264,1281),6:(1281,)}
    speeches={
        0:((0,1950,0),(3,1956,0),(5,1959,0),(6,1962,1273),(3,1966,0),
           (4,1970,0),(2,1973,1265),(4,1977,0),(5,1980,0)),
        1:((3,1984,0),(2,1989,0),(3,2002,0),(7,2007,0),(3,2017,0),(1,2020,0)),
        4:((2,2039,0),(4,2042,0),(4,2045,0),(4,2048,0)),
        5:((0,2085,0),(1,2090,0),(2,2095,0),(3,2098,0),(2.5,2102,0),(0,4857,0)),
        6:((0,4752,0),(2,4850,0),(4,4815,0),(2,4821,0),(3,4823,0),(5,4825,0),
           (3,4827,0),(9,4829,0),(2,4831,0),(6.5,4838,0),(3,4840,0),
           (2.5,4842,1281),(0,2067,0),(4,4845,0)),
    }

    def __init__(self,dungeon):
        super().__init__(dungeon)
        self.attackers={slot:ScenePath(self,slot) for slot in self.stage['actor_paths']}
        self.struck_at=None
        if self.step>2:
            for slot,route in self.stage['actor_paths'].items():
                x,y,_,layer,*_=route[-1]
                dungeon.c.npcs.points[slot].update(x=x,y=y,layer=layer)

    def scene_poll(self,combat):
        from native_dungeon_packets import build_unit_dead
        d=self.d
        if d.store.state.travel['pending'] or d.store.state.powers[0][0]<=0:return super().scene_poll(combat)
        if self.step==2:
            packets=[]
            for slot,path in self.attackers.items():
                if not path.finished:packets+=path.poll(self.stage['actor_paths'][slot],advance=False)
            if all(path.finished for path in self.attackers.values()):self.advance()
            return packets
        if self.step==3:
            victims=[d.c.npcs.points[str(slot)]['actor'] for slot in (1265,1273,1274,1275)]
            if not set(victims)<=d.c.npcs.visible:return []
            self.advance()
            self.struck_at=d.clock()
            return [self.cue(2036),*(build_unit_dead(v,timestamp=int(d.store.wall_clock())) for v in victims)]
        if self.step==4 and self.struck_at is not None and d.clock()<self.struck_at+1:return []
        return super().scene_poll(combat)
