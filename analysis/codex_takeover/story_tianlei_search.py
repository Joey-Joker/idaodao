"""天泪《搜寻查证》，原事件18577。"""
from copy import deepcopy

import entity_protocol as wire
from identity_fishing_regions import contains_row
from npc_protocol import build_npc_function_response, build_npc_leave_talk
from story_collection import CollectingDialogue, StoryObject
from story_dialogue import WaveDialogue


ARRIVE, TALK, PLACE, SEARCH = range(4)
APPROACH = SEARCH + (1 << 4) - 1
DISCUSS, DECIDE, SAFE, RISK, WALK, EXPOSED, DONE = range(APPROACH+1,APPROACH+8)
AREAS = {ARRIVE:'300007',APPROACH:'300004',WALK:'300006'}
CHOICES = {2022011200:RISK,2022011201:SAFE}
EVIDENCE = {40008:672845,40011:672853,40014:672791,40015:672803}
MARKS = {slot:1 << i for i,slot in enumerate(EVIDENCE)}
LINES = {
    ARRIVE:((0,0,0),),
    TALK:((7,672525,2),(8,672733,0)),
    APPROACH:((2,0,0),),
    DISCUSS:((5,672806,2),(7,672592,0),(6,672585,2),(3,672600,0),(5,672603,2),
             (6,672606,0),(6,672609,2),(2,672612,0),(6,672615,2),(3,672618,0)),
    SAFE:((4,672658,0),(5,672379,0)),
    RISK:((6,672662,0),(2,672868,0),(4,672668,2)),
    WALK:((0,0,0),),
    EXPOSED:((2,672818,0),(2,672683,0),(5,672695,3),(5,672698,0),(5,672701,3),
             (2,651918,0),(6,672709,4),(1,652021,0),(3,672712,0)),
}
MOVES = {TALK:{672525:{2:90002}},DISCUSS:{672618:{2:90010}},EXPOSED:{672695:{3:90005},651918:{4:90006}}}


def checkpoint(stage, step):
    if step>=WALK:
        return stage['areas']['300006']
    if step>=DECIDE:
        return stage['door']
    if step>=PLACE:
        return stage['areas']['300004']
    return stage['areas']['300007']


def choose(inst, request):
    npc, fn = request['npc'], request['function_id']
    store = inst.mall.store
    state = store.state
    context = inst.context
    reject = [build_npc_function_response(npc,fn,error=-1)]
    if (not inst.gameplay or not context or
            (context['map_id'],context['plane_id'],context['phase'])!=(13877,517277,'active')
            or (state.story_opening['quest'],state.story_opening['bits'])!=(25563,DECIDE)
            or state.travel['pending'] or state.powers[0][0]<=0 or inst.npcs.talking!=npc or request['params']):
        return reject
    point = inst.npcs.interaction_point(npc)
    if not point or (point['instance_id'],point['template_id'])!=(5,20220112):
        return reject
    update = deepcopy(state)
    update.story_opening['bits'] = CHOICES[fn]
    store._commit(update)
    inst.npcs.talking = None
    return [build_npc_function_response(npc,fn,error=0),build_npc_leave_talk(npc)]


class TianleiSearch(WaveDialogue,CollectingDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,())
        self.objects = {PLACE:StoryObject(**self.stage['hairpin'])}
        self.evidence = {}
        self.display = None
        points = dungeon.c.npcs.points
        points['2']['story_steps'] = (ARRIVE,TALK,APPROACH,DISCUSS,DECIDE,RISK)
        for slot in ('3','4'):
            points[slot]['story_steps'] = (EXPOSED,)
        points['5']['story_steps'] = (DECIDE,)
        if self.step>=APPROACH:
            self.move_companion('90010' if self.step>=DECIDE else '90007')

    def move_companion(self,path):
        x,y,z,layer,*_ = self.stage['tracks'][path][-1]
        self.d.c.npcs.points['2'].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))

    def start(self):
        packets = [*self.panel_packets(),self.cue(672502),self.cue(672512)]
        if SEARCH<=self.step<=DISCUSS:
            packets.append(self.display_hairpin())
        return packets

    def display_hairpin(self):
        self.display = self.create_entity(StoryObject(**self.stage['display']))
        return wire.build_enter(self.display)

    def panel_packets(self):
        step = self.step
        counts = [0]*32
        for slot,following in ((3,TALK),(4,PLACE),(5,SEARCH),(10,DISCUSS),(11,DECIDE),(12,SAFE),(13,DONE)):
            counts[slot-1] = int(step>=following)
        counts[6] = min(max(0,step-SEARCH),15).bit_count()
        counts[13] = int(WALK<=step<=EXPOSED)
        counts[14] = int(step==EXPOSED)
        sections = (ARRIVE,TALK,PLACE,SEARCH,APPROACH,DISCUSS,DECIDE,SAFE,RISK,WALK,EXPOSED)
        return self.sync_wave_panel(8 if step==DONE else sum(step>=entry for entry in sections),counts)

    def handle(self,mid,inner):
        if SEARCH<=self.step<APPROACH and mid==wire.ACTIVATE_REQ:
            selected = wire.decode_activate(inner,self.d.mall.actor)
            target = next((actor for actor in selected if actor in self.evidence),None)
            if target is not None:
                if len(selected)!=1 or self.finish_at is not None and target!=self.entity.actor:
                    return [wire.build_activate_notify(target,self.d.mall.actor,-1)]
                self.objects[self.step],self.entity = self.evidence[target]
        return super().handle(mid,inner)

    def advance(self):
        step = self.step
        if SEARCH<=step<APPROACH or step in (SAFE,EXPOSED):
            update = deepcopy(self.d.store.state)
            if SEARCH<=step<APPROACH:
                update.story_opening['bits'] += MARKS[self.entity.instance]
            elif step==SAFE:
                update.story_opening['bits'] = DONE
                update.travel['instance']['phase'] = 'complete'
            else:
                update.story_opening['bits'] = DECIDE
            self.d.store._commit(update)
            self.next_line = 0
            self.d.c.npcs.talking = None
            return
        super().advance()

    def collection_finished(self,step):
        if step==PLACE:
            return [self.display_hairpin(),*self.panel_packets()]
        chosen = self.objects.pop(step)
        rid = next(actor for actor,(obj,_) in self.evidence.items() if obj==chosen)
        del self.evidence[rid]
        if self.step==APPROACH:
            self.move_companion('90007')
        return [self.cue(EVIDENCE[chosen.instance]),*self.panel_packets()]

    def investigate(self,step):
        if self.finish_at is not None:
            return self.collect()
        if self.evidence:
            return []
        packets = []
        for row in self.stage['evidence']:
            obj = StoryObject(**row)
            if (step-SEARCH)&MARKS[obj.instance]:
                continue
            entity = self.create_entity(obj)
            self.evidence[entity.actor] = obj,entity
            packets.append(wire.build_enter(entity))
        return packets

    def poll(self):
        d = self.d
        step = self.step
        if d.store.state.travel['pending']:
            return []
        if step==DONE:
            return d.c.instances._leave(f'tianlei-search:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0:
            return self.cancel()
        packets = self.panel_packets()
        if step==PLACE:
            return [*packets,*self.collect()]
        if SEARCH<=step<APPROACH:
            return [*packets,*self.investigate(step)]
        if step==DECIDE:
            return packets
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            if step==DISCUSS and self.display is not None:
                packets.append(wire.build_leave(self.display.actor))
                self.display = None
            return [*packets,*self.panel_packets()]
        if step in AREAS:
            area = self.stage['areas'][AREAS[step]]
            sample = d._sample()
            if not sample or sample[0][3]!=area['layer'] or not contains_row(area,sample[0][:3]):
                return packets
        return [*packets,*self.begin_lines(LINES[step],MOVES.get(step,{}))]

    def leave(self):
        packets = super().leave()
        packets.extend(wire.build_leave(rid) for rid in self.evidence if self.entity is None or rid!=self.entity.actor)
        if self.display is not None:
            packets.append(wire.build_leave(self.display.actor))
        return [*packets,self.cue(652021),self.cue(466562)]
