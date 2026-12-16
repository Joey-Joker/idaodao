"""天泪《古怪玉牌》，原事件18551。"""
from identity_fishing_regions import contains_row
from story_dialogue import WaveDialogue


DONE = 1
LINES = ((2,671662,0),(9,671665,0),(6,671668,0),(6,671671,0),(1,671675,0),
         (15,671678,5),(3,671682,4),(8,671694,5),(2,671823,4),(8,671825,5),
         (5,671704,0),(4,671707,4),(6,671827,0),(2,671712,5),(2,671715,4),
         (13,671830,0),(4,671832,4),(5,671834,0),(12,671836,4),(6,671838,0),
         (5,671840,5),(5,671855,0))
MOVES = {671671:{4:90002,5:90003},671836:{5:90006},671840:{5:90007},
         671855:{4:90005,5:90004}}


class TianleiJade(WaveDialogue):
    panel_slots = (2,)

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,())
        self.panel_step = None

    def start(self):
        return [*self._sync_panel(),self.cue(651430),self.cue(651435)]

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return d.c.instances._leave(f'tianlei-jade:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0:
            return []
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return due
            self.advance()
            return self._sync_panel()
        sample = d._sample()
        area = self.stage['meeting']
        if not sample or sample[0][3]!=area['layer'] or not contains_row(area,sample[0][:3]):
            return []
        return self.begin_lines(LINES,MOVES)

    def leave(self):
        return [self.cue(671675),self.cue(648909)]
