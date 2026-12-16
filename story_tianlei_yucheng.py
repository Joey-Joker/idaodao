"""天泪《欲承其重》，原事件 18582。"""
import entity_protocol as wire
from story_collection import CollectingDialogue, StoryObject
from story_dialogue import WaveDialogue
from story_tianlei_dream import at_dream_landing, change_view, within


TALK, INCENSE, WAIT, SEEK, QUESTION, JADE, WAKE, DONE = range(8)
AREAS = {INCENSE:'room', SEEK:'question'}
LINES = {
    TALK:((5,672349,0),(2,672355,2),(10,672359,0),(3,672362,2),(5,672366,0),(11,672369,2)),
    INCENSE:((0,0,0),),
    WAIT:((4,673294,0),),
    SEEK:((3,672708,0),(1,672714,0),(2,672920,3),(3,672927,0),(2,672930,3),(8,672935,0)),
    QUESTION:((5,672938,0),(12,672941,3),(8,672945,0),(2,672948,3),(2,672952,0),(2,672955,3),
              (7,672959,0),(13,672962,3),(5,672967,0),(14,672970,3),(3,672974,0),(12,672977,3),
              (4,672981,0),(2,672984,3),(5,672988,0),(3,672991,3)),
    JADE:((3,672995,0),(2,673001,3),(9,673005,0),(2,673008,3),(3,673012,0),(2,673015,3),
          (7,673019,0),(7,673274,0),(2,673022,3),(3,673027,0),(16,673254,3),(2,673251,0),
          (4,673247,3),(3,673244,0),(3,673187,3),(2,673191,0),(16,673194,3),(4,673198,0)),
    WAKE:((4,673224,0),(5,673227,2),(5,673231,0)),
}
MOVES = {SEEK:{672920:{3:90002}},QUESTION:{672977:{3:90003}},JADE:{673022:{3:90004}}}


def checkpoint(stage,step):
    return stage['dream_landing'] if SEEK <= step < WAKE else stage['room']


class TianleiYucheng(WaveDialogue,CollectingDialogue):
    panel_slots = (2,3,4,5,6,7,8)

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,())
        self.panel_step = None
        self.incense = self.create_entity(StoryObject(**self.stage['incense']))
        points = dungeon.c.npcs.points
        points['2']['story_steps'] = TALK,INCENSE,WAIT,WAKE
        points['3']['story_steps'] = SEEK,QUESTION,JADE
        if self.step in (QUESTION,JADE):
            path = '90002' if self.step == QUESTION else '90003'
            x,y,z,layer,*_ = self.stage['tracks'][path][-1]
            points['3'].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))

    def start(self):
        step = self.step
        packets = [*self._sync_panel(),self.cue(651430)]
        if SEEK <= step < WAKE:
            return [*packets,self.cue(672693),self.cue(672705),self.cue(673270)]
        packets.append(wire.build_enter(self.incense))
        if step >= WAKE:
            return [*packets,self.cue(673208),self.cue(673221)]
        return [*packets,self.cue(673264)]

    def poll(self):
        d,step = self.d,self.step
        if d.store.state.travel['pending']:
            return []
        if step == DONE:
            return d.c.instances._leave(f'tianlei-yucheng:{d.instance}'.encode())
        if d.store.state.powers[0][0] <= 0:
            return []
        if step in (SEEK,WAKE) and at_dream_landing(d,self.stage) != (step == SEEK):
            fade = self.cue(672690 if step == SEEK else 673205)
            depart = [wire.build_leave(self.incense.actor)] if step == SEEK else []
            return change_view(d,checkpoint(self.stage,step),fade,depart)
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return due
            self.advance()
            return [] if self.step in (SEEK,WAKE) else self._sync_panel()
        if step in AREAS:
            sample = d._sample()
            if sample is None or not within(self.stage[AREAS[step]],sample[0]):
                return []
        return self.begin_lines(LINES[step],MOVES.get(step,{}))

    def leave(self):
        packets = [self.cue(672714),self.cue(648909)]
        if not at_dream_landing(self.d,self.stage):
            packets.append(wire.build_leave(self.incense.actor))
        return packets
