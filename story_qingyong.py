"""东越《清永德化》16001 的德化楼演出与四段守村战斗。"""
from math import radians

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_leave
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


ENTER, FIRST, RUSH = range(3)
REINFORCEMENT = RUSH + (1 << 14) - 1
NINJAS = REINFORCEMENT + 1
LEADER_INTRO = NINJAS + (1 << 12) - 1
LEADER = LEADER_INTRO + 1
VICTORY = LEADER + (1 << 3) - 1
DONE = VICTORY + 1

# 11100 的 AreaCfg 300161 和 300051 分别位于德化楼和首领跳下的屋前。
DEHUA = dict(shape='AREA_SHAPE_CIRCLE', x=75249, y=333126, radius=500)
ROOFTOP = dict(shape='AREA_SHAPE_CIRCLE', x=75298, y=335321, radius=1000)

# Common_46186742 的原客户端回调。首领出场采用同一套镜头及独白。
LINES = {
    ENTER: ((1.8,81449,880),(1,81817,0),(5,81821,879),(5,81830,1817),
            (3,82669,0),(.5,82673,0)),
    REINFORCEMENT: ((5.72,49665,1065),(5,82114,1065),(4.3,82124,879)),
    LEADER_INTRO: ((5,72567,901),(5,81905,902),(5,81954,902),(1.8,82297,895),
                   (2,82303,0),(5,82319,895),(5,82327,902),(1,81934,0),(.5,81940,0)),
    VICTORY: ((3,82910,0),(5,83072,902),(3,83080,0),(5,83086,0)),
}


class QingyongDehua(SceneDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SHARED_STAGES

        stage = SHARED_STAGES[str(spec.quest)]
        self.waves = dict(zip((FIRST,RUSH,NINJAS,LEADER),map(battle_rows,stage['combat_waves'])))
        self.leader_path = stage['leader_path']
        self.wave = SceneWave(dungeon,radians(268))
        self.ready_wave = None
        self.panel = None
        self.tracks = None

    def start(self):
        return self.sync_panel()

    def active_wave(self,step):
        return next((start for start,rows in self.waves.items() if start<=step<start+(1<<len(rows))-1),None)

    def sync_panel(self):
        counts = [0]*32
        section = 1
        slots = ((1,),(2,)*14,(3,)*8+(4,)*4,(5,5,6))
        for number,((start,rows),wave_slots) in enumerate(zip(self.waves.items(),slots),1):
            mask = max(0,min(self.step-start,(1<<len(rows))-1))
            if self.step>=start:
                section = number
            for index,slot in enumerate(wave_slots):
                if mask & (1<<index):
                    counts[slot-1] += 1
        if (section,counts)==self.panel:
            return []
        packets = self._panel_packets(section,self.panel[0] if self.panel else None,counts)
        self.panel = section,counts
        return packets

    def defeated(self,row,slot):
        step = row['bits']
        start = self.active_wave(step)
        if row['quest']!=self.spec.quest or start is None:
            raise ValueError('清永德化战斗与当前任务阶段不符')
        mark = next(1<<i for i,r in enumerate(self.waves[start]) if r['boss_id']==slot)
        mask = step-start
        if mask & mark:
            raise ValueError('清永德化战斗目标已击败')
        row['bits'] = start+(mask|mark)

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return d.c.instances._leave(f'qingyong-dehua:{d.instance}'.encode())
        packets = [*self.sync_panel(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets

        step = self.step
        active = self.active_wave(step)
        if self.ready_wave is not None:
            for actor,node in d.dungeon_units.items():
                if node['visible'] and (active!=self.ready_wave or node['hp'][0]<=0):
                    packets.append(build_npc_leave(actor))
                    node['visible'] = False
            if active!=self.ready_wave:
                d.dungeon_units.clear()
                self.ready_wave = None
        if active is not None:
            if self.ready_wave is None and (sample := d._sample()):
                rows = [row for i,row in enumerate(self.waves[active]) if not (step-active)&(1<<i)]
                born = self.wave.spawn(rows,sample[1][2])
                if born:
                    self.ready_wave = active
                    for node in d.dungeon_units.values():
                        node['target_is_boss'] = node['row']['boss_id']==895
                    packets.extend(born)
            return packets

        if self.next_line:
            if self.tracks and d.clock()>=self.track_started:
                packets.extend(self.tracks.poll(d.clock()-self.track_started))
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            self.next_line = 0
            self.tracks = None
            return [*packets,*self.sync_panel()]

        if step in (ENTER,LEADER_INTRO):
            sample = d._sample()
            area = DEHUA if step==ENTER else ROOFTOP
            if not sample or sample[0][3]!=0 or not contains_row(area,sample[0][:3]):
                return packets
        world = d.c.npcs
        cues = LINES[step]
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in cues if slot}
        if not set(actors.values())<=world.visible:
            return packets
        if step==LEADER_INTRO:
            self.tracks = SceneTracks(d,{'895':self.leader_path})
            # 屋顶停留从镜头切到首领时起算。
            self.track_started = d.clock()+sum(duration for duration,_,_ in cues[:3])
        return [*packets,*self.dialogue([(duration,[self.cue(cue,actors.get(slot,0))])
                                         for duration,cue,slot in cues])]

    def leave(self):
        return [self.cue(77807)]


TAINING_ENTER, TAINING_PIRATES = range(2)
TAINING_CHALLENGE = TAINING_PIRATES + (1 << 8) - 1
TAINING_LEADER, TAINING_RELIEF, TAINING_MEET, TAINING_DONE = range(TAINING_CHALLENGE+1,TAINING_CHALLENGE+5)
TAINING_GATE = dict(shape='AREA_SHAPE_CIRCLE', x=87605, y=323970, radius=300)
TAINING_LINES = {
    TAINING_ENTER: ((5,22321,897),(5,22181,1817),(3,22194,0),(3,22478,1817),(1,22485,0)),
    TAINING_CHALLENGE: ((5,22490,0),(3,22205,1757),(3,22212,0),(4,3400,1064),(2,22495,0)),
    TAINING_RELIEF: ((5,4177,897),),
    TAINING_MEET: ((1.8,21912,645),(2,22162,645),(2,22232,0),(3.584,22236,645),
                   (4.6,22244,0),(10.967,22248,645),(4,22256,0),(5.532,22260,645),
                   (8.5,22268,0),(3.878,22272,645),(5,22280,0),(6.801,22284,645),
                   (4,22292,0),(5.77,22818,645),(4,22812,0),(.5,22300,0)),
}


class QingyongTaining(SceneDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SHARED_STAGES

        stage = SHARED_STAGES[str(spec.quest)]
        pirates,leader = stage['combat_waves']
        self.pirates = battle_rows(pirates)
        self.leader, = battle_rows(leader)
        self.marks = {row['boss_id']:1<<i for i,row in enumerate(self.pirates)}
        self.route = stage['mu_path']
        self.walk = None
        self.arrived = self.step >= TAINING_MEET
        if self.arrived:
            x,y,_,layer,*_ = self.route[-1]
            dungeon.c.npcs.points['645'].update(x=x,y=y,layer=layer)
        self.wave = SceneWave(dungeon,radians(268))
        self.ready_wave = None
        self.panel = None

    def start(self):
        return self.sync_panel()

    def sync_panel(self):
        pirates = max(0,min(self.step,TAINING_CHALLENGE)-TAINING_PIRATES).bit_count()
        leader = int(self.step>=TAINING_RELIEF)
        # 4055 对应原混合怪群的 1 号计数，4065 对应头目的 17 号计数。
        page = 4055 if self.step<TAINING_LEADER else 4065
        if (page,pirates,leader)==self.panel:
            return []
        counts = [0]*32
        counts[0],counts[16] = pirates,leader
        packets = self._panel_packets(1,1 if self.panel else None,counts)
        if not self.panel or self.panel[0]!=page:
            packets.append(self.cue(page))
        self.panel = page,pirates,leader
        return packets

    def defeated(self,row,slot):
        if row['quest']!=self.spec.quest:
            raise ValueError('清永泰宁战斗与当前任务不符')
        step = row['bits']
        if step==TAINING_LEADER and slot==self.leader['boss_id']:
            row['bits'] = TAINING_RELIEF
            return
        if not TAINING_PIRATES<=step<TAINING_CHALLENGE:
            raise ValueError('清永泰宁战斗与当前阶段不符')
        mask = step-TAINING_PIRATES
        mark = self.marks[slot]
        if mask & mark:
            raise ValueError('泰宁楼劫匪已击败')
        row['bits'] = TAINING_PIRATES+(mask|mark)

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==TAINING_DONE:
            return d.c.instances._leave(f'qingyong-taining:{d.instance}'.encode())
        packets = [*self.sync_panel(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets

        step = self.step
        active = TAINING_PIRATES if TAINING_PIRATES<=step<TAINING_CHALLENGE else TAINING_LEADER if step==TAINING_LEADER else None
        if self.ready_wave is not None:
            for actor,node in d.dungeon_units.items():
                if node['visible'] and (active!=self.ready_wave or node['hp'][0]<=0):
                    packets.append(build_npc_leave(actor))
                    node['visible'] = False
            if active!=self.ready_wave:
                d.dungeon_units.clear()
                self.ready_wave = None
        if active is not None:
            if self.ready_wave is None and (sample := d._sample()):
                mask = step-TAINING_PIRATES
                rows = [self.leader] if active==TAINING_LEADER else [
                    row for row in self.pirates if not mask & self.marks[row['boss_id']]]
                born = self.wave.spawn(rows,sample[1][2])
                if born:
                    self.ready_wave = active
                    if active==TAINING_LEADER:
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

        world = d.c.npcs
        if step==TAINING_ENTER:
            sample = d._sample()
            if not sample or sample[0][3]!=0 or not contains_row(TAINING_GATE,sample[0][:3]):
                return packets
        if step==TAINING_MEET:
            mu = world.points['645']['actor']
            if not self.arrived:
                if self.walk is None:
                    self.walk = SceneTracks(d,{'645':self.route})
                    self.walk_started = d.clock()
                elapsed = d.clock()-self.walk_started
                packets.extend(self.walk.poll(elapsed))
                self.arrived = elapsed>=self.walk.times['645'][-1]
                return packets
            if world.talking!=mu or not world.interaction_point(mu):
                return packets

        cues = TAINING_LINES[step]
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in cues if slot}
        if not set(actors.values())<=world.visible:
            return packets
        return [*packets,*self.dialogue([(duration,[self.cue(cue,actors.get(slot,0))])
                                         for duration,cue,slot in cues])]

    def leave(self):
        return [self.cue(21990)]

