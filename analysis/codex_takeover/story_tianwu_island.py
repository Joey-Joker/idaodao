"""侠客岛《侠岛浴火》，原事件 18601 的回岛流程。"""
from story_dialogue import WaveDialogue
from story_tianlei_dream import change_view, within


FIRST = 0
SECOND = FIRST + (1 << 5) - 1
THIRD = SECOND + (1 << 5) - 1
CLASH = THIRD + (1 << 5) - 1
MOVIE, WAKE, DONE = range(CLASH+1,CLASH+4)
WAVES = (FIRST,SECOND,THIRD)
CUTSCENES = (
    (700704,700597,700721),
    (700708,700596,700732),
    (700712,700595,700735),
)
CONFRONTATION = (
    (.5,700070,0),(7.026,700518,299),(2.088,700521,299),(6.744,700083,297),
    (6.889,700089,298),(7.266,700522,299),(10.61,700523,299),(.5,700102,0),
    (2,700107,0),(8.874,700524,299),(12,700114,0),(7.04,700525,299),
    (8,700121,0),(1.5,700124,298),(5,700128,0),(1.5,700131,297),(5,700135,0),
)
RECOVERY = (
    (2,700391,0),(.5,650707,0),(2,700394,306),(5,700398,0),
    (5.53,700401,306),(2.633,700405,307),(6,700409,0),(6.834,700412,306),
    (3,700416,0),(5.8,700419,307),(7,700423,0),(3.308,700426,307),
    (3,700430,0),(2.432,700433,306),(4.23,700437,307),(7,700441,0),
    (8,700444,0),(3.552,700447,306),(4,700451,0),(7.449,700454,307),(.5,700551,0),
)


def checkpoint(stage,step):
    if step>=WAKE:
        return stage['wake']
    if step>=CLASH:
        return stage['meeting']
    if step:
        index = int(step>=SECOND)+int(step>=THIRD)
        return stage['wave_checkpoints'][index]
    return stage['landing']


class TianwuIsland(WaveDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,WAVES)
        body = int(dungeon.c.role['model'][:8],16)
        self.movie = CUTSCENES[body]
        self.movie_active = False
        points = dungeon.c.npcs.points
        for slot in range(297,306):
            points[str(slot)]['story_steps'] = (CLASH,MOVIE)
        for slot in ('306','307'):
            points[slot]['story_steps'] = (WAKE,)

    def panel_packets(self):
        counts = [0]*32
        for index,start in enumerate(WAVES,7):
            counts[index] = self.defeat_mask(start).bit_count()
        counts[10] = int(self.step>=MOVIE)
        section = 14 if self.step>=CLASH else 11+int(self.step>=SECOND)+int(self.step>=THIRD)
        return self.sync_wave_panel(section,counts)

    def start(self):
        return [*self.panel_packets(),self.cue(700776),self.cue(700765)]

    def at_wake(self):
        p = self.d.context['location']
        wake = self.stage['wake']
        return (p['x'],p['y'],p['layer']) == (wake['x'],wake['y'],wake['layer'])

    def change_room(self):
        fade = self.cue(700139)
        finish = self.movie[-1]
        if self.movie_active and finish!=700721:
            return change_view(self.d,self.stage['wake'],self.cue(finish),(fade,))
        return change_view(self.d,self.stage['wake'],fade,())

    def poll(self,combat):
        d,step = self.d,self.step
        if d.store.state.travel['pending']:
            return []
        if step==DONE:
            return d.c.instances._leave(f'tianwu-island:{d.instance}'.encode())
        if step==WAKE and not self.at_wake():
            return self.change_room()
        packets = [*self.panel_packets(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets
        phase = self.active_wave(step)
        packets.extend(self.combat_packets(phase))
        if phase is not None:
            return packets
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            if step==MOVIE:
                return [*packets,*self.change_room()]
            return [*packets,*self.panel_packets()]
        if step==CLASH:
            sample = d._sample()
            if sample is None or not within(self.stage['meeting'],sample[0]):
                return packets
            lines = CONFRONTATION
        elif step==MOVIE:
            prepare,play,_ = self.movie
            self.movie_active = True
            lines = ((0,700592,0),(1,prepare,0),(self.stage['movie_seconds'],play,0))
        else:
            lines = RECOVERY
        return [*packets,*self.begin_lines(lines,{})]

    def leave(self):
        packets = [self.cue(self.movie[-1])] if self.movie_active else []
        return [*packets,self.cue(700551),self.cue(700742),self.d._camp(())]
