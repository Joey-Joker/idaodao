"""东越《山间小庙》，原事件16004。"""
from math import radians

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_leave
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


INTRO, APPROACH, AMBUSH, FIRST = range(4)
SECOND = FIRST + (1 << 9) - 1
THIRD = SECOND + (1 << 8) - 1
LEADER_INTRO = THIRD + (1 << 6) - 1
LEADER, POISON, SEARCH, RECOVER, DONE = range(LEADER_INTRO+1,LEADER_INTRO+6)
WAVE_STARTS = (FIRST,SECOND,THIRD,LEADER)
ENTRY = dict(shape='AREA_SHAPE_CIRCLE',x=117333,y=288980,radius=1000)
TEMPLE = dict(shape='AREA_SHAPE_CIRCLE',x=119486,y=287839,radius=600)

LINES = {
    INTRO: ((2,277668,1830),(3,277666,0)),
    AMBUSH: ((5,277635,1359),(2,19470,0),(5,19473,1361),(8,2022,0),(5,2052,0)),
    LEADER_INTRO: ((2,19054,0),(2,19042,1374),(.5,19062,0)),
    POISON: ((4.484,19445,1374),(3.5,19268,0),(2.255,19493,1830),(5.3,19500,0)),
    SEARCH: ((3,277652,1830),(1,19508,1830),(1.899,19512,1830),(9,19515,0),
             (5.375,19519,1830),(2,19522,0),(2,19528,0)),
    RECOVER: ((0,277551,0),(2.366,277555,1830),(4,277559,0),(3.802,277562,1830),
              (5.261,277566,1830),(6.5,277570,0),(4.196,277573,1830),(1.5,277577,0),
              (6.502,277580,1830),(2.5,277583,0),(6.604,277586,1830),(3.6,277592,0),
              (6.959,277595,1830),(2.214,277598,1830),(3,277601,0),(4,277604,1830),(.5,277640,0)),
}


class OldTemple(SceneDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SHARED_STAGES

        stage = SHARED_STAGES[str(spec.quest)]
        self.waves = dict(zip(WAVE_STARTS,map(battle_rows,stage['combat_waves']),strict=True))
        self.wave = SceneWave(dungeon,radians(227))
        self.tracks = {
            APPROACH: SceneTracks(dungeon,{'1830':stage['mu_path']}),
            LEADER_INTRO: SceneTracks(dungeon,{'1374':stage['leader']}),
            SEARCH: SceneTracks(dungeon,{'1830':stage['search']+stage['returning']}),
        }
        self.panel = self.started = None
        points = dungeon.c.npcs.points
        for slot in ('1359','1361'):
            points[slot]['story_steps'] = (AMBUSH,)
        points['1374']['story_steps'] = (LEADER_INTRO,POISON)
        points['1832']['story_steps'] = (POISON,SEARCH)
        if self.step >= AMBUSH:
            x,y,_,layer,*_ = stage['returning'][-1] if self.step>=RECOVER else stage['mu_path'][-1]
            points['1830'].update(x=x,y=y,layer=layer)
        if self.step == POISON:
            x,y,_,layer,*_ = stage['leader'][-1]
            points['1374'].update(x=x,y=y,layer=layer)

    def start(self):
        return self.sync_panel()

    def active_wave(self,step):
        return next((start for start,rows in self.waves.items() if start<=step<start+(1<<len(rows))-1),None)

    def sync_panel(self):
        step = self.step
        section = 1+sum(step>=phase for phase in (FIRST,SECOND,THIRD,LEADER_INTRO,POISON))
        counts = [int(step>=AMBUSH)]+[
            max(0,min(step-start,(1<<len(rows))-1)).bit_count() for start,rows in self.waves.items()
        ]+[0]*27
        wave = self.active_wave(step)
        current = section,counts,wave
        if self.panel == current:
            return []
        packets = self._panel_packets(section,self.panel[0] if self.panel else None,counts)
        if wave != (self.panel[2] if self.panel else None):
            packets.append(self.d._camp(self.waves[wave] if wave is not None else ()))
        self.panel = current
        return packets

    def defeated(self,row,slot):
        step = row['bits']
        start = self.active_wave(step)
        if row['quest']!=self.spec.quest or start is None:
            raise ValueError('山间小庙击败与当前场次不符')
        index = next(i for i,node in enumerate(self.waves[start]) if node['boss_id']==slot)
        mark = 1<<index
        if (step-start)&mark:
            raise ValueError('山间小庙战斗目标已击败')
        row['bits'] += mark

    def inside(self,area):
        sample = self.d._sample()
        return sample and sample[0][3]==0 and contains_row(area,sample[0][:3])

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        step = self.step
        if step==DONE:
            return d.c.instances._leave(f'old-temple:{d.instance}'.encode())
        packets = [*self.sync_panel(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets

        active = self.active_wave(step)
        for actor,node in tuple(d.dungeon_units.items()):
            if node['hp'][0]<=0:
                if node['visible']:
                    packets.append(build_npc_leave(actor))
                del d.dungeon_units[actor]
        if active is not None:
            if not d.dungeon_units and (sample:=d._sample()):
                rows = [row for i,row in enumerate(self.waves[active]) if not (step-active)&(1<<i)]
                born = self.wave.spawn(rows,sample[1][2])
                if born and active==LEADER:
                    next(iter(d.dungeon_units.values()))['target_is_boss'] = True
                packets.extend(born)
            return packets

        if step in self.tracks and self.started is not None:
            track = self.tracks[step]
            elapsed = d.clock()-self.started
            packets.extend(track.poll(elapsed))
        if step==APPROACH:
            if self.started is None:
                if d.c.npcs.points['1830']['actor'] in d.c.npcs.visible:
                    self.started = d.clock()
            elif elapsed>=self.tracks[step].times['1830'][-1] and self.inside(TEMPLE):
                self.advance()
                self.started = None
                packets.extend(self.sync_panel())
            return packets
        if self.lines or self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            self.next_line = 0
            self.started = None
            return [*packets,*self.sync_panel()]
        if step==INTRO and not (self.inside(ENTRY) or self.inside(TEMPLE)):
            return packets
        world = d.c.npcs
        lines = LINES[step]
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in lines if slot}
        if not set(actors.values())<=world.visible:
            return packets
        self.started = d.clock()
        return [*packets,*self.dialogue([(duration,[self.cue(cue,actors.get(slot,0))])
                                        for duration,cue,slot in lines])]

    def leave(self):
        packets = [self.cue(19028)]
        if self.step in (SEARCH,RECOVER):
            packets.append(self.cue(277551))
        if self.active_wave(self.step) is not None:
            packets.append(self.d._camp(()))
        return packets
