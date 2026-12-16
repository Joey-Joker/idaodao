"""少林《风平浪静》，原事件18540。"""
from identity_fishing_regions import contains_row
from story_dialogue import WaveDialogue


MEET, REBUKE, VISITOR, DISCUSS, COMFORT, DECISION, DONE = range(7)
AREAS = {MEET:'300002',VISITOR:'300003',COMFORT:'300004'}
LINES = (
    ((7,659039,0),(8,659042,4),(7,659045,4)),
    ((8,659048,0),(15,659051,2),(12,659054,2),(2,659057,4),(8,659060,0)),
    ((7,659067,0),(5,658962,2)),
    ((10,658965,5),(3,658968,2),(4,658971,5),(2,658974,2),(6,658982,10),
     (8,658985,2),(11,658988,2),(3,658992,4)),
    ((7,659004,4),(7,659007,0),(8,659010,4),(8,659013,4)),
    ((11,659016,0),(7,659019,4),(7,659022,4),(8,659025,0),(5,659028,0)),
)
MOVES = {
    MEET:{659039:{2:90004,3:90003}}, VISITOR:{659067:{5:90002}},
    DISCUSS:{658974:{10:90010},658985:{2:90011},658992:{2:90007,3:90006,5:90008,10:90009,4:90005}},
}


class ShaolinCourtyard(WaveDialogue):
    panel_slots = (2,3,4,5,6,7)

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,())
        self.panel_step = None
        points = dungeon.c.npcs.points
        for slot in ('2','3','5','10'):
            points[slot]['story_before_progress'] = COMFORT
        points['5']['story_min_progress'] = VISITOR
        points['10']['story_steps'] = (DISCUSS,)
        for slot,path,completed in (('2','90004',REBUKE),('3','90003',REBUKE),('5','90002',DISCUSS),('4','90005',COMFORT)):
            if self.step>=completed:
                x,y,z,layer,*_ = self.stage['tracks'][path][-1]
                points[slot].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))

    def start(self):
        return [*self._sync_panel(),self.cue(659093),self.cue(649175),self.cue(649180)]

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return d.c.instances._leave(f'shaolin-courtyard:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0:
            return []
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return due
            self.advance()
            return self._sync_panel()
        if self.step in AREAS:
            sample = d._sample()
            area = self.stage['areas'][AREAS[self.step]]
            if not sample or sample[0][3]!=area['layer'] or not contains_row(area,sample[0][:3]):
                return []
        return self.begin_lines(LINES[self.step],MOVES.get(self.step,{}))

    def leave(self):
        return [self.cue(648909)]
