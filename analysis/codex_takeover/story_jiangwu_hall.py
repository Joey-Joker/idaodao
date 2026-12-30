"""杭州《讲武学堂》，原事件18011。"""
from math import radians

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_leave
from story_dialogue import SceneDialogue, SceneTracks, SceneWave


REPORT, REPORT_TALK, FRONT_ARRIVAL, FRONT = range(4)
MAIN_CALL = FRONT + (1 << 18) - 1
MAIN_ROUTE, MAIN = range(MAIN_CALL + 1, MAIN_CALL + 3)
LEADER_ENTER = MAIN + (1 << 30) - 1
LEADER_TALK, THIRTEEN_ENTER, THIRTEEN_TALK, THIRTEEN, SIDE_CALL, SIDE_ROUTE, SIDE = range(
    LEADER_ENTER + 1, LEADER_ENTER + 8)
SPLIT_TALK = SIDE + (1 << 10) - 1
SPLIT_ROUTE, TRAIL, EARLY_ARRIVAL, EARLY = range(SPLIT_TALK + 1, SPLIT_TALK + 5)
LATE_ARRIVAL = EARLY + (1 << 7) - 1
LATE = LATE_ARRIVAL + 1
ESCAPE_TALK = LATE + (1 << 9) - 1
PAVILION, SURROUNDED = range(ESCAPE_TALK + 1, ESCAPE_TALK + 3)
ORDERS = SURROUNDED + (1 << 10) - 1
ALLIES_ENTER, ALLIES_TALK, BETRAYAL, LI_LEAVES, FINAL_TALK, DONE = range(ORDERS + 1, ORDERS + 7)

BATTLES = (FRONT, MAIN, THIRTEEN, SIDE, EARLY, LATE, SURROUNDED)
SECTION_STARTS = (MAIN_CALL, LEADER_ENTER, SIDE_CALL, SPLIT_TALK, EARLY_ARRIVAL, LATE_ARRIVAL,
                  ESCAPE_TALK, SURROUNDED, ORDERS, ALLIES_ENTER, BETRAYAL)
TRACKS = {
    REPORT: {10217:90207}, MAIN_ROUTE: {10189:90226},
    LEADER_ENTER: {10248:90228,10189:90227}, THIRTEEN_ENTER: {11693:90363},
    SIDE_ROUTE: {10189:90229}, SPLIT_ROUTE: {10189:90230},
    ALLIES_ENTER: {10261:90242,11694:90365}, LI_LEAVES: {10260:90243},
}
LINES = {
    REPORT_TALK: ((8,124,0),(3,136,10217),(3.03,142,10189),(2.446,148,10217),(2,154,10189)),
    MAIN_CALL: ((9,252,10189),),
    LEADER_TALK: ((0,2185,0),(2,2189,0),(10,328,0),(3.819,1830,10189),
                  (5.786,1838,10248),(0,2954,10248),(9.313,1846,10248),(0,5244,10248),
                  (2.843,1854,10189),(5.861,3279,10248),(1.8,3684,0)),
    THIRTEEN_TALK: ((0,6475,0),(2,3298,11693),(2,3314,10189),(4.136,3324,10189),
                   (2,3334,11693),(0,2198,0)),
    SIDE_CALL: ((10,388,10189),),
    SPLIT_TALK: ((28,412,10189),),
    ESCAPE_TALK: ((6,1713,0),),
    ALLIES_TALK: ((1.8,2208,0),(2,575,10261),(2.899,582,10261),(1.8,4792,0),
                  (0,4061,10260),(2,588,10260)),
    BETRAYAL: ((5.33,3373,10261),(2,3393,10260),(2,3403,10261),(5.649,3413,10260),
               (2,3423,10261),(8.342,3433,10260),(4,612,10261),(2.674,3460,10261),
               (0,6055,0),(2,4388,11694),(2,4397,10261),(0,5674,0),(2.374,4404,11694),
               (2,4411,10261),(9,4418,0),(2,4425,10260)),
    FINAL_TALK: ((2,4434,11694),(3.088,4443,10261),(2.63,7928,11694),(2,4685,0),
                 (6.56,4691,10261),(3.251,4699,11694),(5.745,4707,10261),(2,4715,11694),
                 (4,4727,0),(2,4739,10261),(5.234,4747,10261),(3,4755,0),(2.516,4761,10261),
                 (5,4769,0)),
}
GATES = {REPORT:('300121','300782'), TRAIL:('300122',), PAVILION:('300124',)}
ARRIVAL_CUES = {EARLY_ARRIVAL:(453,10254), LATE_ARRIVAL:(537,10256)}


class JiangwuHall(SceneDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec)
        from story_dungeon import battle_rows
        from story_opening import SHARED_STAGES

        stage = SHARED_STAGES[str(spec.quest)]
        self.areas = stage['areas']
        self.paths = stage['tracks']
        self.waves = dict(zip(BATTLES,map(battle_rows,stage['combat_waves']),strict=True))
        self.marks = {}
        for start,rows in self.waves.items():
            for index,row in enumerate(rows):
                slot = row['boss_id']
                row['heading'] = radians(stage['enemy_directions'][str(slot)])
                self.marks[slot] = start,1 << index
        self.wave = SceneWave(dungeon,0)
        routes = dict(TRACKS)
        for step,entries in zip((FRONT_ARRIVAL,EARLY_ARRIVAL,LATE_ARRIVAL),stage['wave_routes'],strict=True):
            routes[step] = entries
        self.tracks = {step:SceneTracks(dungeon,{str(slot):self.paths[str(path)] for slot,path in entries.items()})
                       for step,entries in routes.items()}
        self.panel = self.started = None

        points = dungeon.c.npcs.points
        for slot in range(10190,10213):
            points[str(slot)]['story_steps'] = range(MAIN_CALL)
        for slot in range(10213,10217):
            points[str(slot)]['story_steps'] = range(MAIN)
        for slot in range(11588,11597):
            points[str(slot)]['story_steps'] = range(MAIN_CALL,SPLIT_TALK)
        for step in (FRONT_ARRIVAL,EARLY_ARRIVAL,LATE_ARRIVAL):
            for slot in self.tracks[step].routes:
                points[slot]['story_steps'] = (step,)
        points['10189']['story_steps'] = range(TRAIL)
        points['10217']['story_steps'] = (REPORT,REPORT_TALK)
        points['10248']['story_steps'] = range(LEADER_ENTER,THIRTEEN)
        points['11693']['story_steps'] = (THIRTEEN_ENTER,THIRTEEN_TALK)
        points['10260']['story_steps'] = range(PAVILION,FINAL_TALK)
        for slot in ('10261','11694'):
            points[slot]['story_steps'] = range(ALLIES_ENTER,DONE)
        step = self.step
        if step == REPORT_TALK:
            self.place_end('10217','90207')
        if MAIN <= step < LEADER_ENTER:
            self.place_end('10189','90226')
        elif LEADER_TALK <= step < SIDE_ROUTE:
            self.place_end('10189','90227')
        elif SIDE <= step <= SPLIT_TALK:
            self.place_end('10189','90229')
        if LEADER_TALK <= step < THIRTEEN:
            self.place_end('10248','90228')
        if step == THIRTEEN_TALK:
            self.place_end('11693','90363')
        if ALLIES_TALK <= step < DONE:
            self.place_end('10261','90242')
            self.place_end('11694','90365')

    def place_end(self,slot,path):
        x,y,z,layer,*_ = self.paths[path][-1]
        self.d.c.npcs.points[slot].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))

    def start(self):
        return self.sync_panel()

    def active_wave(self,step):
        return next((start for start,rows in self.waves.items() if start <= step < start+(1 << len(rows))-1),None)

    def sync_panel(self):
        step = self.step
        section = 1 + sum(step >= start for start in SECTION_STARTS)
        counts = [0]*32
        counts[0],counts[6],counts[10] = int(step > ORDERS),int(step > TRAIL),int(step > PAVILION)
        for start,rows in self.waves.items():
            mask = max(0,min(step-start,(1 << len(rows))-1))
            if start == FRONT:
                for index,row in enumerate(rows):
                    if mask & (1 << index):
                        counts[1 if row['template_id']==20107009 else 2] += 1
            else:
                slot = {MAIN:4,THIRTEEN:5,SIDE:6,EARLY:8,LATE:9,SURROUNDED:12}[start]
                counts[slot-1] = mask.bit_count()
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
        if row['quest'] != self.spec.quest or self.active_wave(step) != start or (step-start) & mark:
            raise ValueError('讲武学堂击败与当前战斗目标不符')
        row['bits'] += mark

    def inside(self,keys):
        sample = self.d._sample()
        return bool(sample and any(sample[0][3] == self.areas[k]['layer'] and
                                   contains_row(self.areas[k],sample[0][:3]) for k in keys))

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        step = self.step
        if step == DONE:
            return d.c.instances._leave(f'jiangwu-hall:{d.instance}'.encode())
        packets = [*self.sync_panel(),*combat()]
        if d.store.state.powers[0][0] <= 0:
            return packets
        for actor,node in tuple(d.dungeon_units.items()):
            if node['hp'][0] <= 0:
                if node['visible']:
                    packets.append(build_npc_leave(actor))
                del d.dungeon_units[actor]
        active = self.active_wave(step)
        if active is not None:
            if not d.dungeon_units and (sample := d._sample()):
                remaining = [r for r in self.waves[active] if not (step-active) & self.marks[r['boss_id']][1]]
                packets.extend(self.wave.spawn(remaining,sample[1][2]))
                if active == THIRTEEN:
                    for node in d.dungeon_units.values():
                        node['target_is_boss'] = True
            return packets

        world = d.c.npcs
        if step in self.tracks:
            track = self.tracks[step]
            if self.started is None:
                if step in GATES and not self.inside(GATES[step]):
                    return packets
                self.started = d.clock()
                if step in ARRIVAL_CUES:
                    cue,slot = ARRIVAL_CUES[step]
                    packets.append(self.cue(cue,world.points[str(slot)]['actor']))
            elapsed = d.clock()-self.started
            packets.extend(track.poll(elapsed))
            if elapsed >= max(t[-1] for t in track.times.values()):
                self.advance()
                self.started = None
            return packets
        if step in GATES:
            if self.inside(GATES[step]):
                self.advance()
            return packets
        if step == ORDERS:
            talking = world.talking
            if talking == world.points['10260']['actor'] and world.interaction_point(talking):
                self.advance()
            return packets
        if self.lines or self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            self.next_line = 0
            return packets
        lines = [(seconds,[self.cue(cue,world.points[str(slot)]['actor'] if slot else 0)])
                 for seconds,cue,slot in LINES[step]]
        return [*packets,*self.dialogue(lines)]

    def leave(self):
        return [self.cue(2905),self.d._camp(())]


def reentry(step,stage):
    if step < MAIN_CALL:
        area = stage['areas']['300121']
        return area['x'],area['y'],area['layer']
    if step >= ESCAPE_TALK:
        area = stage['areas']['300124']
        return area['x'],area['y'],area['layer']
    for start,wave in reversed(tuple(zip(BATTLES,stage['combat_waves'],strict=True))):
        if step >= start:
            mask = step-start
            row = next((r for i,r in enumerate(wave) if not mask & (1 << i)),None)
            if mask < (1 << len(wave))-1 and row:
                return tuple(row[2:])
            return tuple(wave[-1][2:])
    xyz = stage['tracks']['90226'][-1]
    return xyz[0],xyz[1],xyz[3]
