"""东越《再探倪府》，原乌金汊事件16005。"""
from math import radians

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_leave
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


INTRO, APPROACH, WARNING, GUARDS = range(4)
COURTYARD = GUARDS + (1 << 15) - 1
DEMAND, EXPERTS_ARRIVE, EXPERTS = range(COURTYARD+1,COURTYARD+4)
CALL_DEADSWORN = EXPERTS + (1 << 9) - 1
DEADSWORN_ARRIVE, DEADSWORN = range(CALL_DEADSWORN+1,CALL_DEADSWORN+3)
CHALLENGE = DEADSWORN + (1 << 6) - 1
KUN, AFTERMATH, DEPARTURE, PARTING, DONE = range(CHALLENGE+1,CHALLENGE+6)

WAVE_STARTS = (GUARDS,EXPERTS,DEADSWORN,KUN)
OUTER_GATE = ('300095','300096','300097','300098','300099')
LINES = {
    INTRO: ((0,250560,0),(3.476,277231,2368),(3.1,277526,0),(2.157,277528,2368),
            (3.5,277534,0),(2.857,277537,2368),(.5,275763,0)),
    WARNING: ((6.9,277540,0),),
    DEMAND: ((3.476,276305,1360),(6.6,277253,0),(4.662,277261,1360)),
    CALL_DEADSWORN: ((6.364,275853,1360),),
    CHALLENGE: ((4.132,275849,1360),),
    AFTERMATH: ((0,277389,0),(2.781,277509,2370),(2.804,277548,2369),(3,277476,0),
                (2.844,277413,2369),(4.192,277008,2369),(2.469,276972,2370),(2.558,276978,2369),
                (0,277497,0)),
    PARTING: ((3.7,277024,0),(7.726,277030,2369),(3.1,277238,0),(3,277245,2369),(0,277044,0)),
}


class NiManor(SceneDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SHARED_STAGES

        stage = SHARED_STAGES[str(spec.quest)]
        self.areas = stage['areas']
        self.waves = dict(zip(WAVE_STARTS,map(battle_rows,stage['combat_waves']),strict=True))
        self.marks = {}
        for start,rows in self.waves.items():
            for index,row in enumerate(rows):
                slot = row['boss_id']
                row['heading'] = radians(stage['enemy_directions'][str(slot)])
                self.marks[slot] = start,1<<index
        self.wave = SceneWave(dungeon,0)
        experts,dead = stage['wave_routes']
        self.tracks = {
            EXPERTS_ARRIVE: SceneTracks(dungeon,experts),
            DEADSWORN_ARRIVE: SceneTracks(dungeon,dead),
            DEPARTURE: SceneTracks(dungeon,{'2370':stage['departure']}),
        }
        self.panel = self.started = None

        points = dungeon.c.npcs.points
        points['2368']['story_steps'] = (INTRO,)
        points['1360']['story_steps'] = range(DEMAND,KUN)
        points['2370']['story_steps'] = (AFTERMATH,DEPARTURE)
        points['2369']['story_steps'] = (AFTERMATH,DEPARTURE,PARTING)
        for step,routes in ((EXPERTS_ARRIVE,experts),(DEADSWORN_ARRIVE,dead)):
            for slot in routes:
                points[slot]['story_steps'] = (step,)

    def start(self):
        return self.sync_panel()

    def active_wave(self,step):
        return next((start for start,rows in self.waves.items() if start<=step<start+(1<<len(rows))-1),None)

    def sync_panel(self):
        step = self.step
        section = 1+sum(step>=p for p in (COURTYARD,EXPERTS_ARRIVE,CALL_DEADSWORN,CHALLENGE,AFTERMATH))
        kills = [max(0,min(step-start,(1<<len(rows))-1)).bit_count() for start,rows in self.waves.items()]
        counts = [0]*32
        counts[1],counts[4],counts[5],counts[6] = kills
        counts[9] = int(step>=DEMAND)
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

    def defeated(self,row,slot):
        start,mark = self.marks[slot]
        step = row['bits']
        if row['quest']!=self.spec.quest or self.active_wave(step)!=start or (step-start)&mark:
            raise ValueError('倪府击败与当前战斗目标不符')
        row['bits'] += mark

    def inside(self,*areas):
        sample = self.d._sample()
        if sample:
            physical = sample[0]
            return any(physical[3]==a['layer'] and contains_row(a,physical[:3])
                       for a in (self.areas[key] for key in areas))
        return False

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        step = self.step
        if step==DONE:
            return d.c.instances._leave(f'ni-manor:{d.instance}'.encode())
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
                if born and step==KUN:
                    next(iter(d.dungeon_units.values()))['target_is_boss'] = True
                packets.extend(born)
            return packets

        if step in (APPROACH,COURTYARD):
            if (self.inside(*OUTER_GATE) if step==APPROACH else self.inside('300049')):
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
        if step==INTRO and not self.inside('300053','300054',*OUTER_GATE):
            return packets
        lines = LINES[step]
        actors = {slot:world.points[str(slot)]['actor'] for _,_,slot in lines if slot}
        if not set(actors.values())<=world.visible:
            return packets
        return [*packets,*self.dialogue([(seconds,[self.cue(cue,actors.get(slot,0))])
                                        for seconds,cue,slot in lines])]

    def leave(self):
        packets = [self.cue(263893)]
        if self.active_wave(self.step) is not None:
            packets.append(self.d._camp(()))
        return packets
