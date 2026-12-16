"""天泪《血案已成》，原事件18574。"""
from identity_fishing_regions import contains_row
from story_dialogue import WaveDialogue


OPEN, APPROACH, REPORT, DONE = range(4)
OPENING = ((2,673705,0),(3,673747,0),(4,673745,0),(1,673750,0))
REPORTING = ((2,674145,2),(2,673926,2),(4,673931,0),(2,673946,3),(2,673953,6),(2,673957,3),
             (4,673963,5),(2,673967,6),(2,673971,4),(7,673975,2),(3,673979,0),(7,673982,2),
             (4,673986,6),(9,673990,2),(4,673994,0),(2,651918,0),(1,652021,0),
             (6,674003,8),(2,674007,0),(7,674120,8),(2,674014,0),(2,674067,4),
             (1,674071,2),(1,674074,3),(1,674082,5),(1,674085,6),
             (15,674089,0),(4,674092,5),(9,674097,0),(1,674100,0),(6,674104,0),(5,674107,0))
MOVES = {673926:{3:90002,4:90005,5:90003,6:90004},673957:{3:90007},673975:{2:90008},
         673990:{2:90009},651918:{8:90006},674067:{6:90010}}


class TianleiBlood(WaveDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,())

    def panel_packets(self):
        counts = [0]*32
        counts[2] = int(self.step>=REPORT)
        counts[3] = int(self.step==DONE)
        return self.sync_wave_panel(2 if self.step>=REPORT else 1,counts)

    def start(self):
        return [*self.panel_packets(),self.cue(651430),self.cue(671224)]

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return d.c.instances._leave(f'tianlei-blood:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0:
            return []
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return due
            self.advance()
            return self.panel_packets()
        if self.step==APPROACH:
            area = self.stage['discovery']
            sample = d._sample()
            if not sample or sample[0][3]!=area['layer'] or not contains_row(area,sample[0][:3]):
                return []
            self.advance()
            return self.panel_packets()
        if self.step==OPEN:
            return self.begin_lines(OPENING,{})
        return self.begin_lines(REPORTING,MOVES)

    def leave(self):
        return [self.cue(673750),self.cue(652021),self.cue(673204)]
