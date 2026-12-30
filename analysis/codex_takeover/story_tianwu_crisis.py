"""侠客岛《危机突现》，原事件 18601 的首次进岛流程。"""
import entity_protocol as wire
from story_collection import CollectingDialogue, StoryObject
from story_dialogue import WaveDialogue
from story_tianlei_dream import within


ARRIVE, CAMOUFLAGE, DOOR, REINFORCE, RETURN, DISCUSSION, COTTAGE, WARNING, NINJAS = range(9)
LETTER = NINJAS + (1 << 10) - 1
READ, TIANWU, DONE = range(LETTER+1,LETTER+4)
GATES = {ARRIVE:'300030',RETURN:'300030',COTTAGE:'300031'}
OBJECTS = {CAMOUFLAGE:40086,DOOR:40087,LETTER:40088}
SECTIONS = (1,3,4,4,5,6,7,8,8)
LINES = {
    ARRIVE:((1,696745,0),(5,696752,0),(1,696756,0),(.5,696763,0),(4,696764,0)),
    REINFORCE:((5,696784,0),),
    DISCUSSION:((4,696807,0),(3.48,697302,278),(5,696831,0),(3.25,696834,278),
                (6,696842,0),(.5,700538,0),(2.85,696844,279),(9.73,696847,279),
                (4.03,696850,278),(10.67,696859,278),(9,696862,0),(7,696864,0),
                (2.5,696866,279),(2,696869,278),(3,696875,0),(4,696889,0),
                (1,700482,0)),
    WARNING:((5,700608,0),(5,700610,0)),
    READ:((1,696908,0),(1,696916,0),(.5,696928,0),(6,696943,0)),
    TIANWU:((2,696956,280),(5,696989,0),(6.2,696980,281),(6.1,696983,281),
            (8,696991,0),(1.26,696986,280),(1.5,696968,281)),
}
MOVES = {DISCUSSION:{697302:{278:90051,279:90052}},
         TIANWU:{696956:{280:90049,281:90050}}}


def checkpoint(stage,step):
    if step <= RETURN:
        instance = OBJECTS.get(step)
        if instance is not None:
            obj = next(row for row in stage['objects'] if row['instance']==instance)
            return dict(x=obj['position'][0],y=obj['position'][1],layer=obj['layer'])
        return stage['areas']['300030']
    if step >= LETTER:
        obj = next(row for row in stage['objects'] if row['instance']==40088)
        return dict(x=obj['position'][0],y=obj['position'][1],layer=obj['layer'])
    return stage['areas']['300031'] if step>=COTTAGE else stage['areas']['300030']


class TianwuCrisis(WaveDialogue,CollectingDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,(NINJAS,))
        objects = {row['instance']:StoryObject(**row) for row in self.stage['objects']}
        self.objects = {step:objects[slot] for step,slot in OBJECTS.items()}
        self.decorations = {slot:self.create_entity(objects[slot]) for slot in (40084,40085,40089,40091)}
        self.published = set()
        points = dungeon.c.npcs.points
        points['278']['story_steps'] = points['279']['story_steps'] = (DISCUSSION,)
        points['280']['story_steps'] = points['281']['story_steps'] = (READ,TIANWU)

    def panel_packets(self):
        step = self.step
        counts = [int(step>=mark) for mark in (CAMOUFLAGE,DOOR,REINFORCE,DISCUSSION,COTTAGE)]
        counts.extend((self.defeat_mask(NINJAS).bit_count(),int(step>=READ)))
        section = 9 if step>=LETTER else 8 if step>=NINJAS else SECTIONS[step]
        return self.sync_wave_panel(section,counts+[0]*25)

    def decorations_packets(self):
        step = self.step
        current = set()
        if CAMOUFLAGE <= step <= DISCUSSION:
            current = {40085,40084 if step==CAMOUFLAGE else 40089}
            if step>=REINFORCE:
                current.add(40091)
        packets = [wire.build_leave(self.decorations[s].actor) for s in sorted(self.published-current)]
        packets.extend(wire.build_enter(self.decorations[s]) for s in sorted(current-self.published))
        self.published = current
        return packets

    def start(self):
        return [*self.panel_packets(),self.cue(700776),*self.decorations_packets()]

    def collection_finished(self,step):
        return [*self.panel_packets(),*self.decorations_packets()]

    def poll(self,combat):
        d,step = self.d,self.step
        if d.store.state.travel['pending']:
            return []
        if step==DONE:
            return d.c.instances._leave(f'tianwu-crisis:{d.instance}'.encode())
        packets = [*self.panel_packets(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return [*packets,*self.cancel()]
        phase = self.active_wave(step)
        packets.extend(self.combat_packets(phase))
        if phase is not None:
            return packets
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            return [*packets,*self.panel_packets(),*self.decorations_packets()]
        if step in GATES:
            sample = d._sample()
            if sample is None or not within(self.stage['areas'][GATES[step]],sample[0]):
                return packets
            if step!=ARRIVE:
                self.advance()
                return [*packets,*self.panel_packets()]
        if step in OBJECTS:
            return [*packets,*self.collect()]
        return [*packets,*self.begin_lines(LINES[step],MOVES.get(step,{}))]

    def leave(self):
        return [*CollectingDialogue.leave(self),
                *(wire.build_leave(self.decorations[s].actor) for s in sorted(self.published)),
                self.cue(700742),self.d._camp(())]
