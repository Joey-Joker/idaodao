"""少林《山门重开》，原塔林事件18541。"""
from identity_fishing_regions import contains_row
from story_dialogue import WaveDialogue


MEET, WORSHIP, APPROACH, TALK, DONE = range(5)
AREAS = {MEET:'300002', APPROACH:'300003'}
LINES = {
    MEET: ((5,651918,0),),
    APPROACH: ((0,0,0),),
    TALK: ((8,657505,2),(13,657509,3),(12,657512,0),(9,657515,2),
           (8,657518,3),(5,657521,0),(8,657524,2),(11,657527,3),
           (9,657530,2),(5,657778,0)),
}
MOVES = {
    WORSHIP: {652021:{2:90003,3:90002}},
    APPROACH: {0:{2:90004,3:90005}},
}


class ShaolinMemorial(WaveDialogue):
    panel_slots = (2,3,4,5)

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,())
        self.panel_step = None
        if self.step>=APPROACH:
            paths = MOVES[APPROACH][0] if self.step>=TALK else MOVES[WORSHIP][652021]
            for slot,track in paths.items():
                x,y,z,layer,*_ = self.stage['tracks'][str(track)][-1]
                dungeon.c.npcs.points[str(slot)].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))

    def start(self):
        return [*self._sync_panel(),self.cue(657801),self.cue(649128),self.cue(649137)]

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return d.c.instances._leave(f'shaolin-memorial:{d.instance}'.encode())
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
        if self.step==WORSHIP:
            lines = ((7,657479,0),(8,657482,0)) if d.c.role['career']==6 else ((4,657502,0),)
            return self.begin_lines((*lines,(0,652021,0)),MOVES[WORSHIP])
        return self.begin_lines(LINES[self.step],MOVES.get(self.step,{}))

    def leave(self):
        return [self.cue(648909)]
