"""天泪《洞若观火》的离岛演出，原事件 18584。"""
from story_dialogue import WaveDialogue
from story_tianlei_dream import within


ARRIVE, FAREWELL, CREDITS, DONE = range(4)
LINES = {
    ARRIVE:((0,672044,0),),
    FAREWELL:((5,671982,6),(6,672001,5),(3,672006,0),(6,672009,8),(8,672015,0),
              (8,672051,0),(5,672012,7),(5,672018,5),(2,672021,4),(2,672024,8),
              (4,672030,6),(5,672027,0),(7,672033,7)),
    CREDITS:((1,672054,0),(6,672036,0),(2,672058,0),(1,672043,0)),
}
MOVES = {671982:{4:90002,5:90003,7:90004,8:90005,6:90006},672021:{4:90007}}


class TianleiDepartureEnd(WaveDialogue):
    panel_slots = (2,3)

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,())
        self.panel_step = None
        if self.step >= CREDITS:
            for slot,path in {4:90007,5:90003,7:90004,8:90005,6:90006}.items():
                x,y,z,layer,*_ = self.stage['tracks'][str(path)][-1]
                dungeon.c.npcs.points[str(slot)].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))

    def start(self):
        return [*self._sync_panel(step=min(self.step,2)),self.cue(651430),self.cue(651435)]

    def poll(self):
        d,step = self.d,self.step
        if d.store.state.travel['pending']:
            return []
        if step == DONE:
            return d.c.instances._leave(f'tianlei-departure-end:{d.instance}'.encode())
        if d.store.state.powers[0][0] <= 0:
            return []
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return due
            self.advance()
            return self._sync_panel(step=min(self.step,2))
        if step == ARRIVE:
            sample = d._sample()
            if sample is None or not within(self.stage['shore'],sample[0]):
                return []
        return self.begin_lines(LINES[step],MOVES if step == FAREWELL else {})

    def leave(self):
        return [self.cue(672043),self.cue(648909)]
