"""东越《风波再起》的山隘伏击，原事件16007。"""
from math import radians

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_leave
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


INTRO, FIRST_ARRIVAL, FIRST = range(3)
ELITE_INTRO = FIRST + (1<<12) - 1
ELITE_ARRIVAL, ELITES = range(ELITE_INTRO+1,ELITE_INTRO+3)
GUIDE = ELITES + (1<<8) - 1
TRAIL, CHALLENGE, LEADER_ARRIVAL, LEADER = range(GUIDE+1,GUIDE+5)
AFTER = LEADER + (1<<3) - 1
EXIT, DONE = range(AFTER+1,AFTER+3)

WAVE_SLOTS = {20106249:2,20106250:3,20106260:4,20106261:5}
LINES = {
    INTRO: ((2,1461,1950),),
    ELITE_INTRO: ((4,1467,1956),(3,1472,0),(1.5,1235,0),(3,1511,0)),
    GUIDE: ((0,166,0),),
    CHALLENGE: ((4,1063,1941),(3.6,1522,0),(4,1527,1941)),
    AFTER: ((0,1483,0),(6,1559,0)),
}


class MountainAmbush(SceneDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SHARED_STAGES

        stage = SHARED_STAGES[str(spec.quest)]
        self.areas = stage['areas']
        self.waves = dict(zip((FIRST,ELITES,LEADER),map(battle_rows,stage['combat_waves']),strict=True))
        self.marks = {}
        for start,rows in self.waves.items():
            for index,row in enumerate(rows):
                slot = row['boss_id']
                row['heading'] = radians(stage['enemy_directions'][str(slot)])
                self.marks[slot] = start,1<<index
        self.wave = SceneWave(dungeon,0)
        self.tracks = {step:SceneTracks(dungeon,paths) for step,paths in
                       zip((FIRST_ARRIVAL,ELITE_ARRIVAL,LEADER_ARRIVAL),stage['wave_routes'],strict=True)}
        self.panel = self.started = None

        points = dungeon.c.npcs.points
        for arrival,start in ((FIRST_ARRIVAL,FIRST),(ELITE_ARRIVAL,ELITES),(LEADER_ARRIVAL,LEADER)):
            for row in self.waves[start]:
                points[str(row['boss_id'])]['story_steps'] = (arrival,)
        points['1950']['story_steps'] = (INTRO,FIRST_ARRIVAL)
        points['1956']['story_steps'] = (ELITE_INTRO,ELITE_ARRIVAL)
        points['1941']['story_steps'] = (CHALLENGE,LEADER_ARRIVAL)

    def start(self):
        return self.sync_panel()

    def active_wave(self,step):
        return next((start for start,rows in self.waves.items() if start<=step<start+(1<<len(rows))-1),None)

    def sync_panel(self):
        step = self.step
        section = 1+sum(step>=p for p in (ELITE_INTRO,GUIDE,AFTER))
        counts = [0]*32
        for start,rows in self.waves.items():
            progress = max(0,min(step-start,(1<<len(rows))-1))
            for index,row in enumerate(rows):
                if progress&(1<<index):
                    slot = WAVE_SLOTS[row['template_id']] if start!=LEADER else 6
                    counts[slot-1] += 1
        counts[6] = int(step==DONE)
        active = self.active_wave(step)
        current = section,counts,active
        if self.panel == current:
            return []
        previous = self.panel
        self.panel = current
        packets = self._panel_packets(section,previous[0] if previous else None,counts)
        if active != (previous[2] if previous else None):
            packets.append(self.d._camp(self.waves[active] if active is not None else ()))
        return packets

    def inside(self,*areas):
        sample = self.d._sample()
        if sample:
            position = sample[0]
            return any(a['layer']==position[3] and contains_row(a,position[:3])
                       for a in (self.areas[key] for key in areas))
        return False

    def defeated(self,row,slot):
        start,mark = self.marks[slot]
        step = row['bits']
        if row['quest']!=self.spec.quest or self.active_wave(step)!=start or (step-start)&mark:
            raise ValueError('山隘击败与当前伏击目标不符')
        row['bits'] += mark

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        step = self.step
        if step==DONE:
            return d.c.instances._leave(f'mountain-ambush:{d.instance}'.encode())
        packets = [*self.sync_panel(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets

        for actor,node in tuple(d.dungeon_units.items()):
            if node['hp'][0]<=0:
                if node['visible']:
                    packets.append(build_npc_leave(actor))
                del d.dungeon_units[actor]
        active = self.active_wave(step)
        if active is not None:
            if not d.dungeon_units and (sample:=d._sample()):
                rows = [row for row in self.waves[active] if not (step-active)&self.marks[row['boss_id']][1]]
                born = self.wave.spawn(rows,sample[1][2])
                if active==LEADER:
                    for node in d.dungeon_units.values():
                        node['target_is_boss'] = node['row']['boss_id']==1941
                packets.extend(born)
            return packets

        if step in (TRAIL,EXIT):
            if self.inside('300633'):
                self.advance()
                packets.extend(self.sync_panel())
            return packets

        world = d.c.npcs
        if step in self.tracks:
            track = self.tracks[step]
            if self.started is None:
                if not all(world.points[slot]['actor'] in world.visible for slot in track.routes):
                    return packets
                self.started = d.clock()
            elapsed = d.clock()-self.started
            packets.extend(track.poll(elapsed))
            if elapsed>=max(t[-1] for t in track.times.values()):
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
            return [*packets,*self.sync_panel()]
        if step==INTRO and not self.inside('300190','300191'):
            return packets
        lines = LINES[step]
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in lines if slot}
        if not set(actors.values())<=world.visible:
            return packets
        return [*packets,*self.dialogue([(seconds,[self.cue(cue,d.mall.actor if cue in (166,1483) else actors.get(slot,0))])
                                        for seconds,cue,slot in lines])]

    def leave(self):
        return [self.d._camp(())] if self.active_wave(self.step) is not None else []
