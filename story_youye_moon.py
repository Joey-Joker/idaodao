"""幽夜城《我心如月》，原事件 18593。"""
from story_dialogue import WaveDialogue
from story_tianlei_dream import change_view, within


ARRIVAL, DRINK, HISTORY, DONE = range(4)
WELCOME = ((3.7,674576,2),(3,674580,0),(7,674583,2),(6.4,674595,3),
           (.5,674599,2),(6,674603,0),(8.8,674606,2))
CONGLONG_DRINK = ((3.3,674746,0),(8.7,674751,5),(3.4,674756,0),
                  (12,674759,5),(9.8,674763,0),(11.5,674766,5),
                  (10.6,674771,0),(3.4,674774,5),(1.6,674780,0))
VISITOR_DRINK = ((3.3,674837,0),(8.7,674841,5),(3.4,674846,0),
                 (12,674849,5),(9.8,674853,0),(11.5,674856,5),
                 (3.6,674860,0),(8.2,674863,5),(3,674868,0))
CONGLONG_HISTORY = ((7.5,674783,0),(3.1,674786,4),(4.7,674790,0),(1,674793,4),
                    (5,674797,0),(11.8,674800,4),(2.2,674804,5),(1,674809,0),(6.7,674812,5))
VISITOR_HISTORY = ((7.5,674872,0),(3.1,674875,4),(4.7,674879,0),(1,674882,4),
                   (5,674886,0),(11.8,674889,4),(2.2,674893,5),(2,674897,0),(6.7,674900,5))


class YouyeMoon(WaveDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,())
        self.welcome = self.stage['areas']['300002']
        self.table = self.stage['areas']['300003']
        points = dungeon.c.npcs.points
        points['2']['story_steps'] = points['3']['story_steps'] = (ARRIVAL,)
        points['4']['story_steps'] = points['5']['story_steps'] = (DRINK,HISTORY)
        self.conglong = dungeon.c.role['career'] == 10

    def panel_packets(self):
        counts = [0]*32
        counts[0] = int(self.step >= DRINK)
        counts[4] = int(self.step == DONE)
        return self.sync_wave_panel(min(self.step+1,3),counts)

    def start(self):
        return self.panel_packets()

    def change_seats(self):
        return change_view(self.d,self.table,self.cue(674921),(self.cue(674944),))

    def poll(self):
        d,step = self.d,self.step
        if d.store.state.travel['pending']:
            return []
        if step == DONE:
            return d.c.instances._leave(f'youye-moon:{d.instance}'.encode())
        if d.store.state.powers[0][0] <= 0:
            return []
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return due
            self.advance()
            if step == ARRIVAL:
                return self.change_seats()
            return self.panel_packets()
        if step == ARRIVAL:
            sample = d._sample()
            if sample is None or not within(self.welcome,sample[0]):
                return []
            return self.begin_lines(WELCOME,{})
        if d.context['location']['y'] != self.table['y']:
            return self.change_seats()
        if step == DRINK:
            sequence = CONGLONG_DRINK if self.conglong else VISITOR_DRINK
        else:
            sequence = CONGLONG_HISTORY if self.conglong else VISITOR_HISTORY
        return self.begin_lines(sequence,{})

    def leave(self):
        return [self.cue(673093)]
