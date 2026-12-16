"""秦川《尘埃落定》，原事件18036。"""
from story_dialogue import WaveDialogue


DONE = 1
LINES = ((3,260,0),(8,66,1185),(2,78,1186),(9,193,1186),(5,217,0),(11,201,1185),(2,209,1186),
         (1,270,0),(2,280,0),(1,292,0),(9,302,1187),(3,310,1185),(9,322,1187),(2,330,1186),
         (2,336,1185),(11,350,1187),(5,372,1188),(3,366,1186),(5,380,1186),(5,388,1188),
         (6,396,1186),(3,404,1188),(2,412,1185),(4,420,1186),(1,428,1189),(4,436,1186),
         (5,452,1186),(1,444,1188),(2,466,1185),(2,472,1187),(3,480,0),(1,166,0),(1,186975,0))
MOVES = {270:{1187:90149,1188:90150}}


class QinCouncil(WaveDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,())

    def start(self):
        return [*self.sync_wave_panel(1,[0]*32),self.cue(48)]

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return d.c.instances._leave(f'qinchuan-council:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0:
            return []
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return due
            self.advance()
            return []
        return self.begin_lines(LINES,MOVES)

    def leave(self):
        return [self.cue(166)]
