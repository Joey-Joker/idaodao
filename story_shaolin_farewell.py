"""少林《何处尘埃》，原事件18526。"""
from identity_fishing_regions import contains_row
from story_dialogue import WaveDialogue


MEET, TALK, ABBOT, LISTEN, REQUEST, PROMISE, DONE = range(7)
AREAS = {MEET:'300002',ABBOT:'300003',REQUEST:'300004'}
LINES = {
    ABBOT:((3,652169,2),(7,652172,3)),
    LISTEN:((3,652175,2),(12,652178,3),(2,652181,2),(15,652184,3),(2,652187,2),
            (5,652190,0),(18,652193,3),(3,652196,2),(10,652199,0),(12,652202,3)),
    REQUEST:((6,652205,0),(11,652215,2)),
    PROMISE:((5,652236,0),(8,652242,2),(6,652245,0),(5,652255,0)),
}
MOVES = {ABBOT:{652169:{3:90004,6:90005,7:90006}}}


class ShaolinFarewell(WaveDialogue):
    panel_slots = (3,4,5,6,7,8)

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,())
        self.panel_step = None
        points = dungeon.c.npcs.points
        for slot in ('3','6','7'):
            points[slot]['story_min_progress'] = ABBOT
        for step,moves in ((TALK,{2:90007}),(LISTEN,{3:90004,6:90005,7:90006})):
            if self.step>=step:
                for slot,path in moves.items():
                    x,y,z,layer,*_ = self.stage['tracks'][str(path)][-1]
                    points[str(slot)].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))

    def start(self):
        return [*self._sync_panel(),self.cue(657490),self.cue(649128),self.cue(649137)]

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return d.c.instances._leave(f'shaolin-farewell:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0:
            return []
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return due
            self.advance()
            return self._sync_panel()
        if self.step in AREAS:
            area = self.stage['areas'][AREAS[self.step]]
            sample = d._sample()
            if not sample or sample[0][3]!=area['layer'] or not contains_row(area,sample[0][:3]):
                return []
        school = d.c.role['career']==6
        if self.step==MEET:
            line = (5,652084,2) if school else (13,657463,0)
            return self.begin_lines((line,),{line[1]:{2:90007}})
        if self.step==TALK:
            lines = ((6,657458,0),(7,652125,2),(7,657456,0),(2,652134,2)) if school else ((14,657468,0),(4,652144,2),(2,652134,2))
            return self.begin_lines(lines,{})
        return self.begin_lines(LINES[self.step],MOVES.get(self.step,{}))

    def leave(self):
        return [self.cue(648909)]
