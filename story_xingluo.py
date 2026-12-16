"""天香《星罗棋布》18022 的棋局、四轮实战和返程。"""
from math import radians

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_leave
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


MEET, NOTICE, INTERRUPT, SCOUTS = range(4)
RALLY = SCOUTS + (1 << 8) - 1
NINJAS = RALLY + 1
SAMURAI_ORDER = NINJAS + (1 << 7) - 1
SAMURAI = SAMURAI_ORDER + 1
CHALLENGE = SAMURAI + (1 << 4) - 1
DUEL = CHALLENGE + 1
RETREAT, RESULT, FAREWELL, DONE = range(DUEL+1,DUEL+5)
WAVES = ((SCOUTS,RALLY),(NINJAS,SAMURAI_ORDER),(SAMURAI,CHALLENGE),(DUEL,RETREAT))
CHESS_AREA = dict(shape='AREA_SHAPE_CIRCLE',x=149320,y=64274,radius=2500.389893)

# Common_15728595、ChatTable 2233至2256。
LINES = {
    NOTICE:((3,72,0),(0,294,0),(0,3293,2436),(0,3306,2437),
            (0,823,0),(6.362,109,2436),(0,854,0),(7.358,116,2437),(0,3250,0),(0,3267,0)),
    INTERRUPT:((7,924,2440),(3.553,145,2440),(11.408,158,2437),(3,197,2440),
               (5.564,166,2436),(2,174,2437),(6.553,182,2436),(2,190,2437),
               (2,305,0),(2.066,309,2440),(2,345,2441)),
    RALLY:((3,381,2440),),
    SAMURAI_ORDER:((3,414,2440),),
    CHALLENGE:((3,469,0),),
    RETREAT:((3.492,481,2440),),
    RESULT:((0,1190,0),(2,1200,2437),(2,1209,2436),(10.242,1227,2437),
            (0,3258,0),(0,3276,0),(7.446,1233,2436),(10,1239,2437),
            (11,1245,2437),(0,3309,0),(3.759,1251,2436)),
}


class XingluoStory(SceneDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SCHOOLS

        stage = SCHOOLS[7]['stages'][str(spec.quest)]
        self.waves = {start:battle_rows(rows) for (start,_),rows in zip(WAVES,stage['combat_waves'])}
        self.paths = stage['paths']
        self.wave = SceneWave(dungeon,radians(269))
        self.ready_wave = None
        self.panel = None
        self.track_step = None
        points = dungeon.c.npcs.points
        points['2440']['story_steps'] = (INTERRUPT,RALLY,SAMURAI_ORDER,CHALLENGE,RETREAT,RESULT)
        points['2441']['story_steps'] = (INTERRUPT,)
        if self.step>INTERRUPT:
            x,y,*_ = self.paths['90420'][-1]
            points['2440'].update(x=x,y=y)

    def start(self):
        return [*self.sync_panel(),self.cue(268),self.cue(3247)]

    def sync_panel(self):
        step = self.step
        counts = [0]*32
        counts[1] = int(step>=NOTICE)
        section = 1 if step<SCOUTS else 6
        for i,(start,end) in enumerate(WAVES,2):
            counts[i] = max(0,min(step,end)-start).bit_count()
            if start<=step<end:
                section = i
        # 保留当前战斗页直至下一批进入。
        if step in (RALLY,SAMURAI_ORDER,CHALLENGE):
            section = {RALLY:2,SAMURAI_ORDER:3,CHALLENGE:4}[step]
        if self.panel==(section,counts):
            return []
        packets = self._panel_packets(section,self.panel[0] if self.panel else None,counts)
        self.panel = section,counts
        return packets

    def defeated(self,row,slot):
        step = row['bits']
        if row['quest']!=self.spec.quest:
            raise ValueError('星罗棋布战斗与当前任务不符')
        start = next((start for start,end in WAVES if start<=step<end),None)
        if start is None:
            raise ValueError('星罗棋布战斗与当前阶段不符')
        mark = next(1<<i for i,r in enumerate(self.waves[start]) if r['boss_id']==slot)
        if (step-start)&mark:
            raise ValueError('星罗棋布目标已击败')
        row['bits'] = start+((step-start)|mark)

    def walk(self,step,slot,route):
        now = self.d.clock()
        if self.track_step!=step:
            self.tracks = SceneTracks(self.d,{str(slot):self.paths[str(route)]})
            self.track_step,self.track_started = step,now
        elapsed = now-self.track_started
        return self.tracks.poll(elapsed),elapsed>=self.tracks.times[str(slot)][-1]

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return d.c.instances._leave(f'tianxiang-xingluo:{d.instance}'.encode())
        packets = [*self.sync_panel(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets
        step = self.step
        active = next((start for start,end in WAVES if start<=step<end),None)
        if self.ready_wave is not None:
            for actor,node in d.dungeon_units.items():
                if node['visible'] and (active!=self.ready_wave or node['hp'][0]<=0):
                    packets.append(build_npc_leave(actor))
                    node['visible'] = False
            if active!=self.ready_wave:
                d.dungeon_units.clear()
                self.ready_wave = None
        if active is not None:
            if self.ready_wave is None:
                sample = d._sample()
                if sample:
                    rows = [r for i,r in enumerate(self.waves[active]) if not (step-active)&(1<<i)]
                    born = self.wave.spawn(rows,sample[1][2])
                    if born:
                        self.ready_wave = active
                        if active==DUEL:
                            next(iter(d.dungeon_units.values()))['target_is_boss'] = True
                        packets.extend(born)
            return packets
        if step==MEET:
            sample = d._sample()
            if sample and sample[0][3]==0 and contains_row(CHESS_AREA,sample[0][:3]):
                self.advance()
                packets.extend(self.sync_panel())
            return packets
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            self.next_line = 0
            return [*packets,*self.sync_panel()]

        if step in (INTERRUPT,RESULT,FAREWELL):
            slot,route = {INTERRUPT:(2440,90420),RESULT:(2440,90443),FAREWELL:(2437,90444)}[step]
            moving,arrived = self.walk(step,slot,route)
            packets.extend(moving)
            if not arrived:
                return packets
        cues = ((5,1256,0),(0,1507,0)) if step==FAREWELL else LINES[step]
        world = d.c.npcs
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in cues if slot}
        if not set(actors.values())<=world.visible:
            return packets
        return [*packets,*self.dialogue([(duration,[self.cue(cue,actors.get(slot,0))])
                                         for duration,cue,slot in cues])]

    def leave(self):
        return [self.cue(276)]
