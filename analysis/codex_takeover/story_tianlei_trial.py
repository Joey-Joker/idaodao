"""天泪《真心之试》，原事件18578。"""
import entity_protocol as wire
from identity_fishing_regions import contains_row
from story_collection import CollectingDialogue, StoryObject
from story_dialogue import WaveDialogue


ARRIVE, DISCUSS, PLACE, PROPOSE, DONE = range(5)
LINES = {
    ARRIVE:((4,673752,0),),
    DISCUSS:((2,673755,2),(6,673759,3),(2,673763,5),(3,673960,6),(2,673775,4),
             (13,673781,5),(5,673785,4),(1,673789,2),(6,673806,4),(5,673810,6),
             (2,673793,0),(2,673798,2),(12,673802,4),(6,673814,2),(6,673818,5),
             (2,673822,2),(9,673826,6),(2,673830,0),(4,673833,0),(5,673836,6),
             (5,673842,0),(7,673855,0)),
    PROPOSE:((3,673870,4),(3,673874,4),(7,673878,0),(3,673881,0),(3,673884,7),
             (7,673888,3),(7,673896,3),(2,673900,0),(4,673903,2),(4,673907,6),
             (2,673938,5),(5,673919,7),(10,673923,5),(6,673927,4),(5,673932,0)),
}
MOVES = {DISCUSS:{673960:{4:90011},673802:{4:90002},673814:{2:90010}},
         PROPOSE:{673903:{2:90003},673907:{6:90005},673923:{5:90006},673927:{4:90008}}}


class TianleiTrial(WaveDialogue,CollectingDialogue):
    panel_slots = (2,3,4,5)

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,())
        self.panel_step = None
        self.objects = {PLACE:StoryObject(**self.stage['box'])}
        self.display = None
        if self.step>=PLACE:
            for slot,path in (('4','90002'),('2','90010')):
                x,y,z,layer,*_ = self.stage['tracks'][path][-1]
                dungeon.c.npcs.points[slot].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))

    def show_box(self):
        self.display = self.create_entity(StoryObject(**self.stage['display']))
        return wire.build_enter(self.display)

    def collection_finished(self,step):
        return [self.show_box(),*self._sync_panel()]

    def start(self):
        packets = [*self._sync_panel(),self.cue(651430),self.cue(671224)]
        if self.step==PROPOSE:
            packets.append(self.show_box())
        return packets

    def poll(self):
        d = self.d
        step = self.step
        if d.store.state.travel['pending']:
            return []
        if step==DONE:
            return d.c.instances._leave(f'tianlei-trial:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0:
            return self.cancel()
        if step==PLACE:
            return self.collect()
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return due
            self.advance()
            return self._sync_panel()
        if step==ARRIVE:
            area = self.stage['meeting']
            sample = d._sample()
            if not sample or sample[0][3]!=area['layer'] or not contains_row(area,sample[0][:3]):
                return []
        return self.begin_lines(LINES[step],MOVES.get(step,{}))

    def leave(self):
        packets = super().leave()
        if self.display is not None:
            packets.append(wire.build_leave(self.display.actor))
        return [*packets,self.cue(466562)]
