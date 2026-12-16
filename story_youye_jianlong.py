"""幽夜城《剪龙神兵》，原事件 18591。"""
from copy import deepcopy

import entity_protocol as wire
from story_collection import CollectingDialogue, StoryObject
from story_dialogue import WaveDialogue
from story_tianlei_dream import change_view
from story_yanyun_town import reached


ARRIVAL, LEFT, RIGHT, SIDE, GALLERY, PASSAGE, MARKET, FOLLOW, OBSERVE, INSPECT = range(10)
WATER = INSPECT + (1 << 3) - 1
BLACK, RED, ASK_QI, FINALE, DONE = range(WATER+1,WATER+6)
WEAPONS = {LEFT:40002,RIGHT:40003,SIDE:40004}
INSPECTION = (40008,40009,40010)
PICKABLE = (40011,40012,40013)
ANSWERS = {WATER:40011,BLACK:40012,RED:40013}
WEAPON_LINES = {LEFT:658991,RIGHT:658996,SIDE:659008}
CLUE_LINES = (690569,690567,690571)
RIGHT_LINES = {WATER:(5.4,659416),BLACK:(5.5,659408),RED:(2,659418)}
WRONG_LINES = {WATER:659410,BLACK:659412,RED:659420}
SECTIONS = (1,1,2,3,4,12,5,6,7)+(8,)*(WATER-INSPECT)+(9,)*(ASK_QI-WATER)+(10,11,11)
GATES = {ARRIVAL:'300002',PASSAGE:'300003',MARKET:'300004',FOLLOW:'300005'}
LINES = {
    ARRIVAL:((1.8,658356,0),(1,658951,0),(6.6,658957,2),(.5,658961,0)),
    GALLERY:((6.8,659029,3),(11.6,659050,4),(8.1,659052,5),(9.4,659078,4),
             (4.4,659056,6),(9.3,659080,4),(7.1,659060,7),(4.8,659062,3),
             (7.9,659076,8),(3.1,659067,3),(11,659082,3),(7.4,659085,4)),
    MARKET:((2.9,690577,9),),
    OBSERVE:((4.8,659168,11),(4.9,659164,12),(8.3,659198,13),(6.3,690282,12),
             (4.9,659200,12),(6.9,659206,12),(9.9,659212,12)),
    FINALE:((5,659463,10),(6.9,659467,24),(10.5,659469,10),(2,659476,24),
            (4.6,659494,14),(1.8,659507,0),(8.7,659518,10),(7.3,659553,14),
            (4.2,659522,10),(1.7,659551,14),(9,659527,10),(2.6,659529,18),
            (9.3,659531,14),(7.6,659541,10),(4.4,690322,10),(10,659545,20),
            (7.6,659547,18),(5.5,690358,21),(2.7,690362,10),(3.1,690365,21),
            (12.9,690368,21),(4.8,690587,21),(5.7,690590,10),(8,690584,19),
            (1,690378,10),(1,690381,21)),
}
MOVES = {
    GALLERY:{659029:{3:90002,4:90003,6:90004},659085:{3:90005}},
    MARKET:{690577:{9:90006}},
    FINALE:{659463:{10:90007,24:90014},659494:{14:90008},690322:{20:90011},659547:{21:90012}},
}


def checkpoint(stage,step):
    slot = '300002' if step<MARKET else '300004' if step==MARKET else '300005'
    return stage['areas'][slot]


class YouyeJianlong(WaveDialogue,CollectingDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,())
        self.objects = {row['instance']:StoryObject(**row) for row in self.stage['objects']}
        self.entities = {slot:self.create_entity(obj) for slot,obj in self.objects.items()}
        self.actor_slots = {entity.actor:slot for slot,entity in self.entities.items()}
        self.published = set()
        self.advance_after_lines = False
        points = dungeon.c.npcs.points
        appearances = {2:(ARRIVAL,),3:(GALLERY,PASSAGE),4:(GALLERY,PASSAGE),
                       5:(GALLERY,),6:(GALLERY,),7:(GALLERY,),8:(GALLERY,),
                       9:(MARKET,FOLLOW),10:range(OBSERVE,DONE),11:(OBSERVE,),12:(OBSERVE,),
                       13:(OBSERVE,),14:range(OBSERVE,DONE),22:range(WATER,FINALE)}
        for slot in (18,19,20,21,24):
            appearances[slot] = (FINALE,)
        for slot,steps in appearances.items():
            points[str(slot)]['story_steps'] = steps
        if self.step in (PASSAGE,FOLLOW):
            slot,path = ('3','90005') if self.step==PASSAGE else ('9','90006')
            x,y,z,layer,*_ = self.stage['tracks'][path][-1]
            points[slot].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))

    @property
    def inspected(self):
        return min(max(0,self.step-INSPECT),7)

    @property
    def collection_object(self):
        return self.objects[self.entity.instance]

    def active_objects(self):
        step = self.step
        if step in WEAPONS:
            return (WEAPONS[step],)
        if INSPECT <= step < WATER:
            return tuple(slot for i,slot in enumerate(INSPECTION) if not self.inspected & (1 << i))
        if step in ANSWERS:
            return PICKABLE
        return ()

    def object_packets(self):
        active = set(self.active_objects())
        packets = [wire.build_leave(self.entities[slot].actor) for slot in sorted(self.published-active)]
        packets.extend(wire.build_enter(self.entities[slot]) for slot in sorted(active-self.published))
        self.published = active
        return packets

    def panel_packets(self):
        step = self.step
        section = SECTIONS[step]
        counts = [0]*32
        for counter,when in ((21,RIGHT),(22,SIDE),(23,GALLERY),(8,BLACK),(7,RED),(9,ASK_QI),(20,DONE)):
            counts[counter-1] = int(step>=when)
        for i in range(3):
            counts[i+3] = int(bool(self.inspected & (1 << i)))
        return self.sync_wave_panel(section,counts)

    def start(self):
        packets = [*self.panel_packets(),self.cue(675187),*self.object_packets()]
        if self.step == ARRIVAL:
            packets.append(self.cue(658943))
        if self.step == MARKET:
            packets.extend((self.cue(659141),self.cue(690597)))
        if self.step in ANSWERS:
            prompt = {WATER:659277,BLACK:659416,RED:659408}[self.step]
            packets.append(self.cue(prompt))
        return packets

    def handle(self,mid,inner):
        if mid != wire.ACTIVATE_REQ:
            return super().handle(mid,inner)
        actor = self.d.mall.actor
        selected = wire.decode_activate(inner,actor)
        rid = next((rid for rid in selected if rid in self.actor_slots),None)
        if rid is None:
            return None
        slot = self.actor_slots[rid]
        if (slot not in self.published or self.next_line or
                self.finish_at is not None and self.entity.actor != rid):
            return [wire.build_activate_notify(rid,actor,-1)]
        self.entity = self.entities[slot]
        return super().handle(mid,inner)

    def advance(self):
        step = self.step
        if self.finish_at is not None:
            self.last_object = slot = self.entity.instance
            if INSPECT <= step < WATER:
                state = deepcopy(self.d.store.state)
                state.story_opening['bits'] = step+(1 << INSPECTION.index(slot))
                self.d.store._commit(state)
                self.next_line = 0
                return
            if step in ANSWERS and slot != ANSWERS[step]:
                return
        super().advance()

    def collection_finished(self,step):
        slot = self.last_object
        self.published.discard(slot)
        if step in WEAPONS:
            lines = ((3,WEAPON_LINES[step],0),)
        elif step<WATER:
            lines = ((3,CLUE_LINES[INSPECTION.index(slot)],0),)
            if self.step==WATER:
                lines += ((2,659277,0),)
        elif self.step==step:
            lines = ((2,WRONG_LINES[step],0),)
        else:
            duration,cue = RIGHT_LINES[step]
            lines = ((duration,cue,0),)
        self.advance_after_lines = False
        return [*self.panel_packets(),*self.begin_lines(lines,{}),*self.object_packets()]

    def poll(self):
        d,step = self.d,self.step
        if d.store.state.travel['pending']:
            return []
        if step == DONE:
            return d.c.instances._leave(f'youye-jianlong:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0:
            return self.cancel()
        if self.next_line:
            packets = self.play_due()
            if packets is not None:
                return packets
            if self.advance_after_lines:
                self.advance()
                return [*self.panel_packets(),*self.object_packets()]
            self.next_line = 0
        if self.active_objects():
            return self.collect() if self.finish_at is not None else self.object_packets()
        if step == MARKET:
            gallery = self.stage['areas']['300002']
            market = checkpoint(self.stage,MARKET)
            if d.context['location']['y'] > (gallery['y']+market['y'])/2:
                return change_view(d,market,self.cue(659139),())
        if step in GATES and not reached(d,self.stage['areas'][GATES[step]]):
            return []
        if step == PASSAGE:
            self.advance()
            return change_view(d,checkpoint(self.stage,MARKET),self.cue(659139),())
        if step == FOLLOW:
            self.advance()
            return self.panel_packets()
        if step == ASK_QI:
            world = d.c.npcs
            actor = world.points['22']['actor']
            if world.talking!=actor or not world.interaction_point(actor):
                return []
            self.advance()
            return self.panel_packets()
        self.advance_after_lines = True
        return self.begin_lines(LINES[step],MOVES.get(step,{}))

    def leave(self):
        return [*self.cancel(),*(wire.build_leave(self.entities[slot].actor) for slot in sorted(self.published)),
                self.cue(672958)]
