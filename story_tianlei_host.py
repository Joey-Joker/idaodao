"""天泪《西域岛主》，原事件18570。"""
from identity_fishing_regions import contains_row
from story_dialogue import WaveDialogue


WELCOME, NEAR, OBSERVE, APPROACH, REQUEST, DUEL, DINNER, DONE = range(8)
AREAS = {NEAR:'300003',APPROACH:'300002'}
LINES = {
    WELCOME:((2,671658,0),(7,671690,18),(2,671693,0),(4,671696,0),(2,671699,0),
             (2,671704,13),(8,671708,0),(4,671711,15),(12,671715,18),
             (7,671719,15),(14,671723,18),(2,671731,17),(6,671735,19),(5,671739,15),
             (4,671743,18),(1,671756,0)),
    NEAR:((1,672024,0),),
    OBSERVE:((1,672012,0),(2,651918,0),(6,671774,0),(6,671779,0),(1,652021,0)),
    APPROACH:((0,0,0),),
    REQUEST:((6,671811,0),(11,671827,21),(5,671831,0),(10,671834,21),(7,671838,0),
             (2,671841,21),(1,671877,0),(2,672393,0),(2,672384,21),(1,672400,0),(1,671879,0)),
    DINNER:((1,672260,0),(5,672269,0),(6,672272,24),(2,672283,0),(5,672288,22),
            (1,672292,0),(3,672297,24),(6,672301,0),(4,672304,22),(8,672308,0),
            (7,672311,22),(10,672315,0),(3,672318,22),(2,672322,0),(2,672327,0),
            (3,672333,25),(1,672338,0),(2,672344,0),(5,672347,0)),
}
MOVES = {
    WELCOME:{671658:{18:90002,19:90003,20:90004},
             671704:{13:90007,14:90008,15:90010,16:90009,17:90005},
             671743:{13:90013,14:90014,16:90016,17:90015,20:90019},
             671756:{15:90020}},
    REQUEST:{672393:{21:90011}}, DINNER:{672283:{22:90012}},
}


class TianleiHost(WaveDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,(DUEL,))
        points = dungeon.c.npcs.points
        for slot in range(13,21):
            points[str(slot)]['story_steps'] = (WELCOME,)
        points['21']['story_steps'] = (OBSERVE,APPROACH,REQUEST)
        for slot in (22,24,25):
            points[str(slot)]['story_steps'] = (DINNER,)

    def panel_packets(self):
        counts = [0]+[int(self.step>step) for step in range(DINNER+1)]+[0]*24
        return self.sync_wave_panel(min(self.step+1,7),counts)

    def start(self):
        return [*self.panel_packets(),self.cue(651430),self.cue(651435)]

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return d.c.instances._leave(f'tianlei-host:{d.instance}'.encode())
        packets = [*self.panel_packets(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets
        phase = self.active_wave(self.step)
        packets.extend(self.combat_packets(phase))
        if phase is not None:
            return packets
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            return [*packets,*self.panel_packets()]
        if self.step in AREAS:
            area = self.stage['areas'][AREAS[self.step]]
            sample = d._sample()
            if not sample or sample[0][3]!=area['layer'] or not contains_row(area,sample[0][:3]):
                return packets
        return [*packets,*self.begin_lines(LINES[self.step],MOVES.get(self.step,{}))]

    def leave(self):
        return [self.cue(671756),self.cue(648909),self.d._camp(())]
