"""驯鹰场的恩仇、两轮伏兵与叶开归来。"""
from math import radians

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_leave
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


ENTRY, WATCH, FIELD, AMBUSH, FIRST = range(5)
RETURN = FIRST+(1<<10)-1
AFTERMATH, SECOND_ARRIVAL, SECOND = range(RETURN+1,RETURN+4)
DEPARTURE = SECOND+(1<<7)-1
YE_ARRIVAL, FAREWELL, DONE = range(DEPARTURE+1,DEPARTURE+4)
AREAS = {
    ENTRY:dict(shape='AREA_SHAPE_CIRCLE',x=83843,y=25189,radius=300),
    FIELD:dict(shape='AREA_SHAPE_CIRCLE',x=81507,y=23008,radius=1000),
}
LINES = {
    WATCH:((3,25014,2),(12,38091,3),(7,38095,3),(2,38099,2),(13,38103,3),(3,38107,2),
           (7,38111,3),(10,38115,2),(2,38119,3),(9,38123,2),(6,38127,2),(6,38131,3),
           (7,38135,2),(9,38139,3),(7,38143,3),(10,38147,3),(7,38151,2),
           (6,38161,4),(4,38165,3),(0,38182,0)),
    AFTERMATH:((0,38223,0),(0,38565,0),(6,38540,17),(2,38230,18),(2,38234,17),
                (5,38238,18),(0,38257,0),(5,38259,17),(0,38583,0),(2,38265,19),
                (0,38586,0),(12,38588,2),(0,14259,0)),
    DEPARTURE:((8,38275,19),(0,38474,19),(4,38279,18),(2,38283,19),(6,38287,18),
               (0,38478,19),(5,38291,19),(7,38295,18),(10,38299,18),(5,38303,19),(7,38307,18)),
    FAREWELL:((2,38313,19),(9,38317,6),(4,38321,18),(5,38325,18),(2,38329,19),(5,38442,0)),
}


class EagleTrainingGround(SceneDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SCHOOLS

        stage = SCHOOLS[8]['stages'][str(spec.quest)]
        self.routes = stage['tracks']
        self.waves = {}
        for start,end,points in zip((FIRST,SECOND),(RETURN,DEPARTURE),stage['combat_waves']):
            rows = battle_rows(p[:5] for p in points)
            for row,p in zip(rows,points):
                row['heading'] = radians(p[5])
            self.waves[start] = end,rows
        self.cast_slots = {AMBUSH:tuple(map(str,range(7,17))),RETURN:('17','18'),
                           SECOND_ARRIVAL:tuple(map(str,range(20,27))),YE_ARRIVAL:('6',)}
        self.wave = SceneWave(dungeon,radians(270))
        self.tracks = None
        self.panel = None
        self.active_wave = None
        points = dungeon.c.npcs.points
        points['3']['story_steps'] = range(ENTRY,FIELD)
        points['4']['story_steps'] = range(ENTRY,FIELD)
        points['5']['story_steps'] = range(ENTRY,RETURN)
        points['19']['story_steps'] = range(RETURN,DONE)
        for step,slots in self.cast_slots.items():
            for slot in slots:
                points[slot]['story_steps'] = range(step,DONE) if step in (RETURN,YE_ARRIVAL) else (step,)
                if step in (RETURN,YE_ARRIVAL) and self.step>step:
                    x,y,_,layer,*_ = self.routes[slot][-1]
                    points[slot].update(x=x,y=y,layer=layer)
        points['17']['story_steps'] = (RETURN,AFTERMATH)

    def start(self):
        return self.sync_panel()

    def wave_for(self,step):
        return next((first for first,(end,_) in self.waves.items() if first<=step<end),None)

    def sync_panel(self):
        step = self.step
        section = 1+sum(step>=p for p in (WATCH,FIELD,RETURN,SECOND_ARRIVAL))
        counts = [0]*32
        for first,slots in ((FIRST,{20123024:4,20123025:3}),(SECOND,{20123024:10,20123025:11})):
            end,rows = self.waves[first]
            mask = max(0,min(step,end)-first)
            for i,row in enumerate(rows):
                counts[slots[row['template_id']]-1] += (mask>>i)&1
        for slot,when in ((2,WATCH),(8,FIELD),(9,SECOND_ARRIVAL)):
            counts[slot-1] = int(step>=when)
        if (section,counts)==self.panel:
            return []
        previous = self.panel[0] if self.panel else None
        packets = self._panel_packets(section,previous,counts)
        first = self.wave_for(step)
        if first!=self.active_wave:
            packets.append(self.d._camp(self.waves[first][1] if first is not None else []))
            self.active_wave = first
        self.panel = section,counts
        return packets

    def defeated(self,row,slot):
        first = self.wave_for(row['bits'])
        if row['quest']!=self.spec.quest or first is None:
            raise ValueError('驯鹰场击败不在当前战斗阶段')
        mark = next(1<<i for i,target in enumerate(self.waves[first][1]) if target['boss_id']==slot)
        mask = row['bits']-first
        if mask&mark:
            raise ValueError('驯鹰场目标已经击败')
        row['bits'] = first+(mask|mark)

    def move_cast(self,step,world):
        d = self.d
        slots = self.cast_slots[step]
        packets = []
        if self.tracks is None:
            if any(world.points[slot]['actor'] not in world.visible for slot in slots):
                return []
            self.tracks = SceneTracks(d,{slot:self.routes[slot] for slot in slots})
            self.started = d.clock()
            if step==AMBUSH:
                packets.extend((self.cue(37676),self.cue(37684),self.cue(38495,world.points['5']['actor'])))
            elif step==SECOND_ARRIVAL:
                packets.append(self.cue(37684))
        elapsed = d.clock()-self.started
        packets.extend(self.tracks.poll(elapsed))
        if all(elapsed>=times[-1] for times in self.tracks.times.values()):
            self.advance()
            self.tracks = None
            packets.extend(self.sync_panel())
        return packets

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return d.c.instances._leave(f'shendao-xunying:{d.instance}'.encode())
        packets = [*self.sync_panel(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets
        step = self.step
        for actor,node in d.dungeon_units.items():
            if node['visible'] and node['hp'][0]<=0:
                packets.append(build_npc_leave(actor))
                node['visible'] = False
        first = self.wave_for(step)
        if first is not None:
            if not d.dungeon_units and (sample:=d._sample()):
                rows = [r for i,r in enumerate(self.waves[first][1]) if not (step-first)&(1<<i)]
                packets.extend(self.wave.spawn(rows,sample[1][2]))
            return packets
        d.dungeon_units.clear()
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            self.next_line = 0
            return [*packets,*self.sync_panel()]
        if step in AREAS:
            sample = d._sample()
            if sample and sample[0][3]==0 and contains_row(AREAS[step],sample[0][:3]):
                self.advance()
                packets.extend(self.sync_panel())
            return packets
        world = d.c.npcs
        if step in self.cast_slots:
            return [*packets,*self.move_cast(step,world)]
        lines = LINES[step]
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in lines if slot}
        if not set(actors.values())<=world.visible:
            return packets
        return [*packets,*self.dialogue([(seconds,[self.cue(cue,actors.get(slot,0))])
                                        for seconds,cue,slot in lines])]

    def leave(self):
        packets = [self.cue(58)]
        if self.wave_for(self.step) is not None:
            packets.append(self.d._camp())
        return packets
