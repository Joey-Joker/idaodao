"""五毒《六圣奇居》18104 的屋顶观察、追击和战后讨论。"""
from math import radians

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_leave
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


LOOKOUT, CONFRONT, FIRST = range(3)
SEARCH = FIRST + (1 << 12) - 1
AMBUSH, SECOND = range(SEARCH+1,SEARCH+3)
CHALLENGE = SECOND + (1 << 8) - 1
DUEL, DISCUSS, DONE = range(CHALLENGE+1,CHALLENGE+4)
WAVES = ((FIRST,SEARCH),(SECOND,CHALLENGE),(DUEL,DISCUSS))
PANEL_SLOTS = ((6,6,7,7)+(8,)*8,(11,11)+(12,)*6,(14,))

# 私图的屋顶300004、对峙区300005、碧蟾王寻踪区300006。
AREAS = {
    LOOKOUT:(0,dict(shape='AREA_SHAPE_CIRCLE',x=313517,y=48001,radius=300)),
    CONFRONT:(1,dict(shape='AREA_SHAPE_CIRCLE',x=314488,y=41534,radius=800)),
    SEARCH:(1,dict(shape='AREA_SHAPE_CIRCLE',x=315392,y=39165,radius=600.010010)),
}
MARKERS = {LOOKOUT:7518,CONFRONT:13091,SEARCH:13988}
LINES = {
    LOOKOUT:((3,7567,0),(1.8,9511,7),(3,14043,7),(3,13089,0),(.5,13075,0)),
    AMBUSH:((0,13491,0),(0,14024,7),(5,14060,0),(.5,13844,0)),
    CHALLENGE:((5,13851,7),(2,13855,26)),
}


class LiushengResidence(SceneDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SCHOOLS

        stage = SCHOOLS[5]['stages'][str(spec.quest)]
        self.waves = {start:battle_rows(rows) for (start,_),rows in zip(WAVES,stage['combat_waves'],strict=True)}
        self.route = stage['boss_path']
        self.wave = SceneWave(dungeon,radians(337))
        self.ready_wave = None
        self.panel = None
        self.marker = None
        self.track = None
        self.arrived = self.step>AMBUSH
        world = dungeon.c.npcs
        world.points['7']['story_steps'] = (LOOKOUT,CONFRONT,AMBUSH,CHALLENGE)
        world.points['26']['story_steps'] = (CHALLENGE,DISCUSS)
        for slot in (27,30,31):
            world.points[str(slot)]['story_steps'] = (DISCUSS,)
        if self.arrived:
            x,y,_,layer,*_ = self.route[-1]
            world.points['7'].update(x=x,y=y,layer=layer)

    def start(self):
        return self.sync_panel()

    def sync_panel(self):
        step = self.step
        counts = [0]*32
        for slot,threshold in ((3,CONFRONT),(5,FIRST),(10,AMBUSH)):
            counts[slot-1] = int(step>=threshold)
        for (start,end),slots in zip(WAVES,PANEL_SLOTS,strict=True):
            mask = max(0,min(step,end)-start)
            for i,slot in enumerate(slots):
                counts[slot-1] += bool(mask & (1<<i))
        section = 1+sum(step>=boundary for boundary in (CONFRONT,FIRST,SEARCH,AMBUSH,CHALLENGE,DISCUSS))
        packets = []
        if (section,counts)!=self.panel:
            packets.extend(self._panel_packets(section,self.panel[0] if self.panel else None,counts))
            self.panel = section,counts
        if step in MARKERS and self.marker!=step:
            packets.append(self.cue(MARKERS[step]))
            self.marker = step
        return packets

    def wave_at(self,step):
        return next((start for start,end in WAVES if start<=step<end),None)

    def defeated(self,row,slot):
        step = row['bits']
        start = self.wave_at(step)
        if row['quest']!=self.spec.quest or start is None:
            raise ValueError('六圣奇居战斗与当前阶段不符')
        mark = next(1<<i for i,r in enumerate(self.waves[start]) if r['boss_id']==slot)
        mask = step-start
        if mask & mark:
            raise ValueError('六圣奇居目标已击败')
        row['bits'] = start+(mask|mark)

    def lines_for(self,step):
        gender = self.d.c.profile['_role_gender']
        if step==CONFRONT:
            threat = (13979,13981,186971)[gender]
            return ((0,13038,0),(6,threat,7),(4,13984,0))
        if step==DISCUSS:
            concern = (24949,24952,186968)[gender]
            return ((0,14005,0),(1.8,14008,27),(0,14020,0),(3,13895,27),(3,13898,0),
                    (10,13903,27),(0,14057,27),(2,13907,0),(16,13911,27),(4,13915,27),(2,13919,0),
                    (1.8,14082,30),(4,14115,30),(.5,24957,0),(4,14119,27),(3,14125,30),
                    (7,14131,26),(0,14151,26),(5,14135,26),(5,14139,30),(2,14143,26),
                    (3,14147,27),(2,concern,27),(2,14166,0),(5,14183,0))
        return LINES[step]

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return d.c.instances._leave(f'wudu-liusheng:{d.instance}'.encode())
        packets = [*self.sync_panel(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets

        step = self.step
        active = self.wave_at(step)
        if self.ready_wave is not None:
            changed = active!=self.ready_wave
            for actor,node in d.dungeon_units.items():
                if node['visible'] and (changed or node['hp'][0]<=0):
                    packets.append(build_npc_leave(actor))
                    node['visible'] = False
            if changed:
                d.dungeon_units.clear()
                self.ready_wave = None
        if active is not None:
            if self.ready_wave is None and (sample := d._sample()):
                rows = [r for i,r in enumerate(self.waves[active]) if not (step-active)&(1<<i)]
                born = self.wave.spawn(rows,sample[1][2])
                if born:
                    self.ready_wave = active
                    if active==DUEL:
                        next(iter(d.dungeon_units.values()))['target_is_boss'] = True
                    packets.extend(born)
            return packets

        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            self.next_line = 0
            return [*packets,*self.sync_panel()]
        if step in AREAS:
            sample = d._sample()
            layer,area = AREAS[step]
            if not sample or sample[0][3]!=layer or not contains_row(area,sample[0][:3]):
                return packets
            if step==SEARCH:
                self.advance()
                return [*packets,*self.sync_panel()]
        if step==AMBUSH and not self.arrived:
            if self.track is None:
                self.track = SceneTracks(d,{'7':self.route})
                self.track_started = d.clock()
            elapsed = d.clock()-self.track_started
            packets.extend(self.track.poll(elapsed))
            self.arrived = elapsed>=self.track.times['7'][-1]
            return packets

        world = d.c.npcs
        if step==DISCUSS:
            senior = world.points['27']['actor']
            if world.talking!=senior or not world.interaction_point(senior):
                return packets
        cues = self.lines_for(step)
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in cues if slot}
        if not set(actors.values())<=world.visible:
            return packets
        return [*packets,*self.dialogue([(duration,[self.cue(cue,actors.get(slot,0))])
                                         for duration,cue,slot in cues])]

    def leave(self):
        return [self.cue(2099)]
