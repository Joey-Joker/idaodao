"""天雾岛《天雾迷局》，原事件 18602。"""
from story_dialogue import WaveDialogue
from story_tianlei_dream import within


ARRIVE, FIGHT, DEFEATED, DONE = range(4)
INTRO = ((1,673091,0),(3,658347,2),(8,696748,0),(3.6,673049,2),
         (2,658351,0),(3,658380,2),(2,696723,0),(0,696880,0),
         (4.8,696897,2),(.5,696902,0))


class TianwuMystery(WaveDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,(FIGHT,))
        dungeon.c.npcs.points['2']['story_steps'] = (ARRIVE,)

    def panel_packets(self):
        counts = [int(self.step>=FIGHT),0,int(self.step>=DEFEATED)]
        return self.sync_wave_panel(1 if self.step==ARRIVE else 2,counts+[0]*29)

    def start(self):
        return [*self.panel_packets(),self.cue(673180)]

    def poll(self,combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return d.c.instances._leave(f'tianwu-mystery:{d.instance}'.encode())
        packets = [*self.panel_packets(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets
        phase = self.active_wave(self.step)
        packets.extend(self.combat_packets(phase))
        if phase is not None:
            return [*packets,*self.counterattack(233001)]
        if self.next_line:
            deadline = self.next_line
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.next_line = deadline
            self.advance()
            self.next_line = 0
            return [*packets,*self.panel_packets()]
        if self.step==ARRIVE:
            sample = d._sample()
            if sample is None or not within(self.stage['meeting'],sample[0]):
                return packets
            return [*packets,*self.begin_lines(INTRO,{})]
        return [*packets,*self.begin_lines(((.5,696922,0),),{})]

    def leave(self):
        return [self.cue(696885),self.d._camp(())]
