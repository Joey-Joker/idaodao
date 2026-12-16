"""天泪《无名之客》，原事件18550。"""
from identity_fishing_regions import contains_row
from story_dialogue import WaveDialogue


ENTER, SONG, ASK, WAY, GLIMPSE, CHASE, CALL, DUEL, DISCUSS, DONE = range(10)
AREAS = {ENTER:'300002',ASK:'300003',WAY:'300009',CHASE:'300004'}
LINES = {
    ENTER:((1,671347,0),(5,671350,0)),
    SONG:((1,671353,0),(6,671356,2),(1,671359,0),(5,671362,0)),
    ASK:((4,671389,0),(3,671399,3),(4,671402,0),(8,671379,4),(4,671404,0)),
    WAY:((6,671687,0),),
    GLIMPSE:((2,671413,0),(2,651918,0),(2,671423,9),(1,652021,0)),
    CHASE:((1,671475,0),(5,671470,0)),
    CALL:((2,671478,0),(1,671448,0),(1,671780,0)),
    DISCUSS:((1,671782,0),(1,671693,0),(3,671701,12),(6,671704,0),(4,671707,12),
             (3,671710,0),(8,671714,12),(5,671717,12),(5,671720,0),(7,671723,12),
             (5,671726,0),(3,671729,12),(2,671732,0),(10,671735,12),(4,671738,0),
             (3,671741,12),(6,671744,0),(11,671747,12),(6,671750,0),(5,671753,12),(5,671759,0)),
}
MOVES = {ASK:{671389:{2:90013,3:90011,4:90012},671404:{3:90014,4:90015}},
         GLIMPSE:{652021:{9:90003}},CALL:{671478:{11:90004}},
         DISCUSS:{671759:{12:90016}}}


def checkpoint(stage, step):
    area = ('300010' if step==ENTER else '300002' if step<=ASK else
            '300003' if step==WAY else '300009' if step<=CHASE else '300004')
    return stage['areas'][area]


class TianleiStranger(WaveDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,(DUEL,))
        points = dungeon.c.npcs.points
        for slot in (2,3,4,6,8):
            points[str(slot)]['story_before_progress'] = GLIMPSE
        for slot,step in ((9,GLIMPSE),(11,CALL),(12,DISCUSS)):
            points[str(slot)]['story_steps'] = (step,)

    def panel_packets(self):
        counts = [0]*32
        for slot,step in zip((2,3,5,6,7,8,9,10,11),range(DISCUSS+1),strict=True):
            counts[slot-1] = int(self.step>step)
        return self.sync_wave_panel(min(self.step+1,9),counts)

    def start(self):
        return [*self.panel_packets(),self.cue(651430),self.cue(651435)]

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return d.c.instances._leave(f'tianlei-stranger:{d.instance}'.encode())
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
        return [self.cue(671448),self.cue(648909),self.d._camp(())]
