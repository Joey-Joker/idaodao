"""《雾起云深》私有迷雾林的画像、血鹦鹉与离场交接。"""
from native_system_chat import build_system_chat
from story_dialogue import WaveDialogue
from story_tianlei_dream import change_view, within


INTRO, CLEARING, AFTER, DONE = range(4)
DIALOGUE = (
    (0,770886,0),(5,696814,0),(0,792630,0),(2,696799,5),(3,696791,0),
    (.5,790893,0),(9,792643,5),(2,696817,0),(0,784880,0),
    (6,696820,5),(8,696804,5),(6,696825,5),(3,696833,0),
    (13,696809,5),(10,696786,5),(4,696830,0),(0,784885,0),
    (1,696837,7),(8,696842,7),(9,792656,0),(.5,792707,0),
)
OUTRO = ((0,793145,0),(4,793079,0),(0,793083,0),(2,793087,0),
         (3,793093,0),(.5,793095,0),(0,793101,0))
MOVES = {696799:{5:90004},792643:{5:90005}}


def checkpoint(stage,step):
    return stage['areas']['300004' if step<=CLEARING else '300005']


class ChangshengFog(WaveDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,())
        points = dungeon.c.npcs.points
        for slot,steps in {5:(CLEARING,),6:(CLEARING,),7:(CLEARING,),9:(CLEARING,),
                           10:(AFTER,)}.items():
            points[str(slot)]['story_steps'] = steps

    def start(self):
        return [*self._panel_packets(None,None,[0]*32),self.cue(792679),self.cue(792685)]

    def poll(self):
        d,step = self.d,self.step
        if d.store.state.travel['pending']:
            return []
        if step==DONE:
            return d.c.instances._leave(f'changsheng-fog:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0:
            return []
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return due
            self.advance()
            if self.step==AFTER:
                spot = checkpoint(self.stage,AFTER)
                return [build_system_chat(
                    f"【雾起云深】到前方察看（{round(spot['x']/100)}，{round(spot['y']/100)}）。",
                    server_time=int(d.store.wall_clock()))]
            return []
        if step==INTRO:
            return self.begin_lines(((5,792690,0),),{})
        spot = checkpoint(self.stage,step)
        pos = d.context['location']
        if step==CLEARING and any(pos[k]!=spot[k] for k in ('x','y','layer')):
            return change_view(d,spot,self.cue(793145),(self.cue(652744),))
        sample = d._sample()
        if sample is None or not within(spot,sample[0]):
            return []
        if step==CLEARING:
            return self.begin_lines(DIALOGUE,MOVES)
        return self.begin_lines(OUTRO,{})

    def leave(self):
        return [self.cue(793119),self.cue(652744)]

