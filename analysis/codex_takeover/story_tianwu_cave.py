"""天雾岛《荒岛寻踪》，原事件 18603。"""
from story_dialogue import WaveDialogue
from story_tianlei_dream import within


MOUTH, INSIDE, EXIT, DONE = range(4)
AREAS = ('300002','300003','300004')
LINES = (
    ((5.5,699389,0),(1,699396,2),(2,699463,0),(.5,699408,0)),
    ((10.6,699418,0),(2,699424,0),(3.9,699427,0),(.5,699430,0)),
    ((10.8,699435,0),),
)


def checkpoint(stage,step):
    return stage['areas'][AREAS[min(step,EXIT)]]


class TianwuCave(WaveDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,())
        dungeon.c.npcs.points['2']['story_steps'] = (MOUTH,)

    def panel_packets(self):
        counts = [0]*32
        counts[0] = int(self.step>=INSIDE)
        counts[3] = int(self.step>=EXIT)
        counts[4] = int(self.step==DONE)
        return self.sync_wave_panel(min(self.step+1,3),counts)

    def start(self):
        return [*self.panel_packets(),self.cue(699458)]

    def poll(self):
        d,step = self.d,self.step
        if d.store.state.travel['pending']:
            return []
        if step==DONE:
            return d.c.instances._leave(f'tianwu-cave:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0:
            return []
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return due
            self.advance()
            return self.panel_packets()
        sample = d._sample()
        if sample is None or not within(checkpoint(self.stage,step),sample[0]):
            return []
        return self.begin_lines(LINES[step],{})

    def leave(self):
        return [self.cue(699289)]
