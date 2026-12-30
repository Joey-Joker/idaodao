"""秦川《相敬如宾》，原事件18033。"""
from story_dialogue import WaveDialogue


DONE = 1
LINES = ((1,106,0),(2,471,0),(9,475,1184),(1,315,1184),(4,177,1183),
         (14,187,1184),(14,229,1183),(5,235,1184),(1,351,1184),(5,241,1183),
         (1,359,1183),(1,247,1184),(3,253,0),(1,260,1183),(1,264,1184),(1,165,0))


class QinCare(WaveDialogue):
    panel_slots = (1,)

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,())
        self.panel_step = None

    def start(self):
        return self._sync_panel()

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return d.c.instances._leave(f'qinchuan-care:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0:
            return []
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return due
            self.advance()
            return self._sync_panel()
        return self.begin_lines(LINES,{475:{1184:90148}})

    def leave(self):
        return [self.cue(165)]
