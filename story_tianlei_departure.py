"""天泪《远赴孤岛》，原登船事件18552。"""
from identity_fishing_regions import contains_row
from story_dialogue import WaveDialogue


ARRIVE, PLAN, BOARD, DONE = range(4)
LINES = (
    ((4,671655,2),(3,671350,0)),
    ((5,671657,2),(6,671659,0),(6,671868,0),(3,671663,2),(4,671871,0)),
    ((1,671687,0),(2,671163,0),(2,671689,3),(1,671109,0),(3,671695,0),(13,671698,4),
     (6,671703,6),(4,671706,0),(6,671709,7),(7,671712,5),(6,671715,0),(5,671718,5),
     (4,671721,3),(4,671724,0),(1,671877,0),(7,671880,0),(1,671894,0)),
)
MOVES = {
    ARRIVE:{671655:{2:90009}},
    BOARD:{671687:{3:90003,4:90002,5:90005,6:90004,7:90006},671721:{3:90010}},
}


class TianleiDeparture(WaveDialogue):
    panel_slots = (2,3,4)

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,())
        self.panel_step = None
        points = dungeon.c.npcs.points
        for slot in ('3','4','5','6','7'):
            points[slot]['story_min_progress'] = BOARD
        if self.step>=PLAN:
            x,y,z,layer,*_ = self.stage['tracks']['90009'][-1]
            points['2'].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))

    def start(self):
        return [*self._sync_panel(),self.cue(651430),self.cue(651435)]

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return d.c.instances._leave(f'tianlei-departure:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0:
            return []
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return due
            self.advance()
            return self._sync_panel()
        if self.step==ARRIVE:
            area = self.stage['meeting']
            sample = d._sample()
            if not sample or sample[0][3]!=area['layer'] or not contains_row(area,sample[0][:3]):
                return []
        return self.begin_lines(LINES[self.step],MOVES.get(self.step,{}))

    def leave(self):
        return [self.cue(671894),self.cue(648909)]
