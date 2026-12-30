"""孤刃台与归刀殿。Common_142347661、Common_2862853 和 Chat 2602–2625。"""
from story_dialogue import SceneDialogue,SceneWalk


class ShendaoMeeting(SceneDialogue):
    def poll(self):
        d=self.d
        if d.store.state.travel['pending'] or d.store.state.powers[0][0]<=0:return []
        if self.step==self.spec.done:
            return d.c.instances._leave(b'shendao:'+str(d.instance).encode())
        if self.next_line:
            packets=self.play_due()
            if packets is not None:return packets
            self.advance()
            return []
        world=d.c.npcs
        actors=tuple(world.points[slot]['actor'] for slot in ('2','3','4'))
        if not set(actors)<=world.visible:return []
        if self.spec.event==18200:
            nuan,lu,leng=actors
            lines=((4,14137,nuan),(4,14337,leng),(10,14341,lu),(0,14399,leng),
                   (6,14345,leng),(6,14349,nuan),(9,14353,lu),(1,14357,nuan),
                   (2,14361,lu),(0,14368,lu),(2,14376,nuan),(4,14257,0),
                   (2,14384,leng),(5,38442,0))
        else:
            sample=world._refresh_native_position()
            if not sample:return []
            x,y=sample['physical_position'][:2]
            if (x-34417)**2+(y-74265)**2>=1000**2:return []
            lu,hua,nuan=actors
            lines=((5,14299,0),(9,14302,lu),(0,14306,lu),(3,14309,0),(1,14312,lu),
                   (3,14317,0),(3,14320,lu),(2,14324,0),(3,14327,hua),(7,14331,lu),
                   (12,14336,hua),(2,14348,nuan),(5,5159,nuan),(0,5167,hua),(1,5163,hua),
                   (4,5172,lu),(2,5176,hua),(8,5182,lu),(0,5212,lu),(3,5189,0),
                   (5,5194,nuan),(8,5198,nuan),(5,38442,0))
        return self.dialogue([(duration,[self.cue(cue,actor)]) for duration,cue,actor in lines])

    def leave(self):
        return [self.cue(58)]


class SihaiHall(SceneDialogue):
    # SeqPathPoint 90008，冷君怡从窃听点跑向四海殿。
    route=((57922,96803,15244),(60313,99256,14050),(62328,100214,13435),
           (66407,101048,12839),(71580,100980,12819))
    speeches={
        0:((2,38084,0),(2,25014,2),(0,856,0),(7,38110,3),(1,38114,4),(9,38118,3),
           (1,38122,14),(0,38636,0),(0,38146,0),(3,38152,0),(8,38156,2),
           (3,38160,2),(3,38164,0),(4,38168,2),(2,38172,0),(0,38260,0)),
        28:((0,38231,0),(4,38239,0),(0,38244,0),(10,38251,3),(0,38270,0),
            (0,38292,0),(5,38301,30),(5,38305,3),(0,38309,0),(3,38315,30),(0,38558,0)),
        30:((1,38665,0),(0,38572,0),(3,13880,0),(0,38600,0),(3,38550,33),(0,38605,0),
            (0,38392,0),(2,38394,0),(3,38401,30),(0,38655,0),(3,38408,2),(2,38412,30),
            (3,38416,32),(2,38420,30),(7,38424,32),(1,38428,2),(5,38432,32),(5,38442,0))
    }

    def __init__(self,dungeon,scene):
        super().__init__(dungeon,scene)
        from story_opening import SCHOOLS
        from story_dungeon import battle_rows
        dungeon.rows=battle_rows(SCHOOLS[8]['stages']['39612']['combat_points'])
        from story_school_step_wave import SchoolStepWave
        self.wave=SchoolStepWave(dungeon, ((2,0,11),(13,11,26),(29,26,27)), {11:38542})
        self.walk=SceneWalk(dungeon,2,self.route,1200)
        if self.step>=2:
            guide=dungeon.c.npcs.points['2']
            guide['x'],guide['y']=self.route[-1][:2]

    def start(self):
        self.announced=None
        return ([self.cue(5054)] if self.step==0 else [])+self.directions()

    def directions(self):
        from native_system_chat import build_system_chat
        cues=((0,'前往（576，966），探查前方的人影。'),
              (1,'跟随冷君怡，前往四海殿（724，1010）。'),
              (2,'清除殿内十一名天魔细作（753，1008）。'),
              (13,'驱逐来援的三名渎月刺客、六名探子和六名杀手（760，1008）。'),
              (28,'到阿暖身旁（751，1010），听她与纳摩罗交谈。'),
              (29,'击败纳摩罗（757，1009）。'),
              (30,'返回阿暖身边（751，1010），观察事态。'))
        stage,hint=next(item for item in reversed(cues) if self.step>=item[0])
        if stage==self.announced or self.step==self.spec.done:return []
        self.announced=stage
        return [build_system_chat('【危机乍现】'+hint,server_time=int(self.d.store.wall_clock()))]

    def poll(self,combat):
        return self.wave.cleanup()+self._poll(combat)

    def _poll(self,combat):
        d=self.d
        if d.store.state.travel['pending']:return []
        step=self.step
        if step==self.spec.done:return d.c.instances._leave(b'sihai:'+str(d.instance).encode())
        if 2<=step<28 or step==29:return [*self.directions(),*combat()]
        if d.store.state.powers[0][0]<=0:return []
        hint=self.directions()
        if self.next_line:
            packets=self.play_due()
            if packets is not None:return packets
            self.advance()
            self.next_line=0
            return self.directions()
        world=d.c.npcs
        if step in (0,1):
            if step==1:
                moving=self.walk.poll()
                if moving or not self.walk.arrived:return moving
            sample=world._refresh_native_position()
            if not sample:return []
            x,y=sample['physical_position'][:2]
            cx,cy,r=(57621,96632,300) if step==0 else (72352,101032,1200)
            if (x-cx)**2+(y-cy)**2>=r*r:return []
            if step==1:
                self.advance()
                return [self.cue(38262)]
        lines=self.speeches[step]
        actors={k:world.points[str(k)]['actor'] for _,_,k in lines if k}
        if not set(actors.values())<=world.visible:return hint
        return [*hint,*self.dialogue([(duration,[self.cue(cue,actors.get(slot,0))]) for duration,cue,slot in lines])]

    def leave(self):
        return [self.cue(58)]
