"""天雾岛《流萤细柳》，原事件 18605。"""
from story_dialogue import WaveDialogue
from story_tianlei_dream import within


MEET, LOOK, RESCUE, NINJAS = range(4)
REVEAL = NINJAS + (1 << 3) - 1
MADAM, AFTERMATH, FAREWELL, DONE = range(REVEAL+1,REVEAL+5)
GATES = {MEET:'300002',LOOK:'300009',RESCUE:'300010'}
INTRO = ((0,673091,0),(12.4,696731,2),(2,696727,0),(10.3,696721,2),
         (9.4,696745,0),(13.2,696737,2),(12.7,658380,2),(6.4,696776,0),
         (6.8,696769,2),(8,696777,0),(8.4,696770,2),(7.6,696771,2),
         (9.5,696778,0),(12.8,696772,2),(3.9,696802,0),(10.6,696773,2),
         (1.9,696806,0),(9.9,696774,2),(4.5,696810,0),(7,697521,0),
         (10,696775,2),(3.5,696814,0))
LINES = {
    MEET:INTRO,
    LOOK:((2,697591,0),(.5,696833,0)),
    RESCUE:((2.8,696908,0),(1.9,696911,9),(0,697540,0),(0,697634,0),(0,699423,0)),
    AFTERMATH:((0,699290,0),(8,699374,0),(9.227,699370,5),(0,699488,0),(3,697249,0),
               (9.858,697253,5),(3,697257,7),(2,697265,0),(0,699029,0)),
    FAREWELL:((9.8,697272,6),(2.4,697276,0),(9.4,697280,6),(5.8,697284,0),(10.8,697288,0),
              (1.5,697292,6),(7.9,697296,6),(0,699495,0),(15.2,697300,6),(5,697304,0),
              (11.1,697308,6),(1.5,697312,0),(9.3,697316,6),(2,697320,0),
              (10.9,697324,6),(3,697328,0),(.5,699501,0)),
}
MOVES = {AFTERMATH:{699029:{5:90003,7:90011}},FAREWELL:{697328:{6:90010}}}


def checkpoint(stage,step):
    return stage['areas'][GATES[step]] if step in GATES else stage['battle_checkpoint']


class TianwuFireflies(WaveDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,(NINJAS,MADAM))
        points = dungeon.c.npcs.points
        points['2']['story_steps'] = (MEET,)
        points['4']['story_steps'] = (LOOK,RESCUE,REVEAL)
        points['5']['story_steps'] = range(REVEAL,FAREWELL)
        points['6']['story_steps'] = range(REVEAL,DONE)
        points['7']['story_steps'] = (AFTERMATH,)
        for slot in ('8','9','10'):
            points[slot]['story_steps'] = (RESCUE,)

    def panel_packets(self):
        counts = [int(self.step>=LOOK),0,int(self.step>=NINJAS),
                  self.defeat_mask(NINJAS).bit_count(),int(self.step>=MADAM),
                  0,int(self.step>=AFTERMATH)]
        section = 4 if self.step<REVEAL else 5 if self.step<MADAM else 6
        return self.sync_wave_panel(self.step+1 if self.step<NINJAS else section,counts+[0]*25)

    def start(self):
        return [*self.panel_packets(),self.cue(699421),self.cue(699471)]

    def reveal_lines(self):
        body = int(self.d.c.role['model'][:8],16)
        address = (699082,699087,699092)[body]
        return ((1.5,699411,0),(6,699059,0),(1.1,699066,4),(8.5,699070,0),(6,699074,4),
                (10.3,address,4),(8.5,699097,0),(6.7,699101,4),(10,699105,0),
                (4.5,699109,4),(3,699113,0),(1,699524,0),(0,699434,0),(4.53,699216,5),
                (4.531,699223,5),(12,699227,5),(5.5,699231,4),(2.799,699235,5),
                (2,699239,0),(1.7,699246,4))

    def poll(self,combat):
        d,step = self.d,self.step
        if d.store.state.travel['pending']:
            return []
        if step==DONE:
            return d.c.instances._leave(f'tianwu-fireflies:{d.instance}'.encode())
        packets = [*self.panel_packets(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets
        phase = self.active_wave(step)
        packets.extend(self.combat_packets(phase))
        if phase is not None:
            if phase==MADAM:
                packets.extend(self.counterattack(1120001))
            return packets
        if self.next_line:
            deadline = self.next_line
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.next_line = deadline
            self.advance()
            self.next_line = 0
            return [*packets,*self.panel_packets()]
        if step in GATES:
            sample = d._sample()
            if sample is None or not within(self.stage['areas'][GATES[step]],sample[0]):
                return packets
        lines = self.reveal_lines() if step==REVEAL else LINES[step]
        return [*packets,*self.begin_lines(lines,MOVES.get(step,{}))]

    def leave(self):
        return [self.cue(699264),self.cue(699471),self.d._camp(())]
