"""天泪《达摩手卷》，原宴席事件18571。"""
import entity_protocol as entity_wire
from identity_fishing_regions import contains_row
from story_collection import CollectingDialogue, StoryObject
from story_dialogue import WaveDialogue


FEAST, FETCH, WAIT, RETURN, REPORT, PLACE, REACTION, DONE = range(8)
AREAS = {FETCH:'300006',WAIT:'300009',RETURN:'300008'}
LINES = {
    FEAST:((2,671658,0),(6,671998,0),(3,672000,0),(2,671776,23),(2,672011,0),
           (4,671780,28),(5,672003,28),(3,672007,28),(2,671784,24),(9,671788,26),
           (7,671792,28),(5,671796,27),(8,671800,28),(8,671804,26),(12,671808,25),
           (2,671812,23),(4,671816,24),(10,671820,28),(2,671824,23),(6,671828,0),
           (4,671831,28),(3,671835,0),(1,671993,0)),
    FETCH:((3,671851,0),(7,671854,0)),
    WAIT:((8,671866,0),(7,671869,0)),
    RETURN:((0,0,0),),
    REPORT:((7,671881,0),(3,671887,28),(1,672363,0)),
    REACTION:((1,672370,0),(2,671923,42),(2,671927,46),(4,671931,43),(6,671935,47),
              (5,671939,46),(2,671943,42),(6,671947,45),(7,671951,47),(5,671955,44),
              (4,671959,45),(4,671963,43),(6,671967,47),(12,671971,0),(11,671974,47),
              (6,671978,44),(15,671982,47),(9,671986,0),(3,671989,47),(5,672347,0)),
}
MOVES = {FEAST:{671998:{41:90004},671993:{40:90014}},FETCH:{671851:{30:90005}},
         RETURN:{0:{30:90006}},REACTION:{671955:{44:90012},671982:{47:90013}}}


class TianleiScroll(WaveDialogue,CollectingDialogue):
    panel_slots = (2,3,4,5,6,7,8)

    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,())
        self.panel_step = None
        self.objects = {PLACE:StoryObject(**self.stage['scroll_place'])}
        self.display = None
        points = dungeon.c.npcs.points
        for slot in range(23,42):
            if str(slot) in points:
                points[str(slot)]['story_before_progress'] = REACTION
        for slot in range(42,48):
            points[str(slot)]['story_min_progress'] = REACTION
        if WAIT<=self.step<=RETURN:
            x,y,z,layer,*_ = self.stage['tracks']['90005'][-1]
            points['30'].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))

    def show_scroll(self):
        self.display = self.create_entity(StoryObject(**self.stage['scroll_display']))
        return entity_wire.build_enter(self.display)

    def collection_finished(self,step):
        return [self.show_scroll(),*self._sync_panel()]

    def start(self):
        packets = [*self._sync_panel(),self.cue(651430),self.cue(651435)]
        if self.step==REACTION:
            packets.append(self.show_scroll())
        return packets

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step==DONE:
            return d.c.instances._leave(f'tianlei-scroll:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0:
            return self.cancel()
        if self.step==PLACE:
            return self.collect()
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
        return self.begin_lines(LINES[self.step],MOVES.get(self.step,{}))

    def leave(self):
        packets = [*super().leave(),self.cue(671993),self.cue(648909)]
        if self.display:
            packets.append(entity_wire.build_leave(self.display.actor))
        return packets
