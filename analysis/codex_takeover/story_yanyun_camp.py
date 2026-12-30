"""燕云《血战疑云》，原千里营事件12004。"""
from identity_fishing_regions import contains_row
from story_dialogue import WaveDialogue


DONE = 1
LINES = ((2,12880,0),(2,12903,0),(7,12904,9),(2,12901,0),(2,12972,0),
         (7,12921,10),(13,12924,9),(2,12927,0),(17,12930,8),(10,12933,8),
         (9,12975,8),(3,12936,0),(11,12942,8),(9,12978,8),(4,12945,0),
         (5,12948,9),(7,12981,9),(10,12951,10),(2,12954,9))


class YanyunCamp(WaveDialogue):
    panel_slots = (1,)

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,())
        self.panel_step = None

    def start(self):
        return [*self._sync_panel(),self.cue(12886)]

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return d.c.instances._leave(f'yanyun-camp:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0:
            return []
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return due
            self.advance()
            return self._sync_panel()
        area = self.stage['tent']
        sample = d._sample()
        if not sample or sample[0][3]!=area['layer'] or not contains_row(area,sample[0][:3]):
            return []
        return self.begin_lines(LINES,{})

    def leave(self):
        return [self.cue(12869)]
