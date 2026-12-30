"""天泪《扶风自净》，原事件18579。"""
import entity_protocol as wire
from identity_fishing_regions import contains_row
from story_collection import CollectingDialogue, StoryObject
from story_dialogue import WaveDialogue
from story_tianlei_dream import at_dream_landing, change_view


TALK, INCENSE, WAIT, SEEK, DREAM, WAKE, DONE = range(7)
LINES = {
    TALK:((6,673705,0),(4,672911,2),(4,673709,2),(8,673713,0),(4,673716,2),
          (4,673724,0),(1,673730,0)),
    INCENSE:((0,0,0),),
    WAIT:((4,673981,0),),
    SEEK:((4,673746,3),),
    DREAM:((1,673508,0),(2,673756,0),(1,673764,0),(1,673490,0),(3,673771,0),
           (3,673774,3),(1,673768,0),(5,673778,0),(5,673781,3),(1,673785,0),
           (12,673793,0),(7,673796,3),(8,673802,0),(7,673805,3),(5,673810,0),
           (7,673813,3),(5,673817,0),(2,673820,0),(2,673954,0),(2,673958,0),(1,673826,0)),
    WAKE:((7,673920,0),(5,673923,12),(2,673927,0),(5,673930,12),(5,673934,0)),
}
MOVES = {TALK:{673724:{2:90005}},SEEK:{673746:{3:90002}},DREAM:{673820:{3:90003}}}
AREAS = {INCENSE:'room',SEEK:'question'}


def checkpoint(stage,step):
    return stage['dream_landing'] if step in (SEEK,DREAM) else stage['room']


class TianleiFufeng(WaveDialogue,CollectingDialogue):
    panel_slots = (2,3,4,5,6,7)

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,())
        self.panel_step = None
        if self.step==DREAM:
            x,y,z,layer,*_ = self.stage['tracks']['90002'][-1]
            dungeon.c.npcs.points['3'].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))
        for slot,steps in {'2':(TALK,), '3':(SEEK,DREAM), '4':(DREAM,), '5':(DREAM,),
                           '12':(INCENSE,WAIT,WAKE)}.items():
            dungeon.c.npcs.points[slot]['story_steps'] = steps
        self.incense = self.create_entity(StoryObject(**self.stage['incense']))

    def start(self):
        packets = [*self._sync_panel(),self.cue(651430)]
        if self.step in (SEEK,DREAM):
            return [*packets,self.cue(673479),self.cue(673490),self.cue(673492)]
        packets.extend((wire.build_enter(self.incense),self.cue(671224)))
        if self.step==WAKE:
            packets.extend((self.cue(673730),self.cue(673914)))
        elif self.step!=TALK:
            packets.append(self.cue(673730))
        return packets

    def poll(self):
        d = self.d
        step = self.step
        if d.store.state.travel['pending']:
            return []
        if step==DONE:
            return d.c.instances._leave(f'tianlei-fufeng:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0:
            return []
        if step in (SEEK,WAKE):
            if at_dream_landing(d,self.stage)!=(step==SEEK):
                fade = 673477 if step==SEEK else 673826
                depart = [wire.build_leave(self.incense.actor)] if step==SEEK else []
                return change_view(d,checkpoint(self.stage,step),self.cue(fade),depart)
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return due
            self.advance()
            # 新位面的天气及镜头在加载完成后初始化。
            return [] if self.step in (SEEK,WAKE) else self._sync_panel()
        if step in AREAS:
            area = self.stage[AREAS[step]]
            sample = d._sample()
            if not sample or sample[0][3]!=area['layer'] or not contains_row(area,sample[0][:3]):
                return []
        return self.begin_lines(LINES[step],MOVES.get(step,{}))

    def leave(self):
        packets = [self.cue(673785),self.cue(673204)]
        if self.step not in (SEEK,DREAM):
            packets.append(wire.build_leave(self.incense.actor))
        return packets
