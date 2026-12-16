"""少林《重返山门》，原事件18524。"""
from copy import deepcopy

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_function_response, build_npc_leave_talk
from story_dialogue import WaveDialogue


ARRIVAL, WARN, FIRST = range(3)
REVEAL = FIRST + (1 << 8) - 1
UNMASKED, SECOND = range(REVEAL+1,REVEAL+3)
PERSUADE = SECOND + (1 << 8) - 1
DUEL, RETREAT, ROAD_ONE, THIRD = range(PERSUADE+1,PERSUADE+5)
ROAD_TWO = THIRD + (1 << 10) - 1
FOURTH = ROAD_TWO+1
ROAD_END = FOURTH + (1 << 10) - 1
REPORT, FAREWELL, DONE = range(ROAD_END+1,ROAD_END+4)
REPORT_FN = 2013045902
WAVES = (FIRST,SECOND,DUEL,THIRD,FOURTH)
SECTIONS = (ARRIVAL,WARN,FIRST,SECOND,PERSUADE,DUEL,RETREAT,ROAD_ONE,THIRD,ROAD_TWO,FOURTH,ROAD_END,REPORT)
AREAS = {ARRIVAL:'300002',ROAD_ONE:'300003',ROAD_TWO:'300004',ROAD_END:'300005'}

LINES = {
    WARN: ((9,657847,0),(2,658789,0),(8,658390,4),(.5,658794,0)),
    REVEAL: ((11,658409,0),(3,658401,3),(11,658406,2),(9,658417,0),(9,658420,4),(1,658435,0)),
    UNMASKED: ((2,658441,0),(2,658444,0),(1,658447,0),(3,658450,3),(8,658455,6),
               (4,658458,3),(13,658461,6),(8,658464,3),(11,658467,6),(5,658470,0),
               (9,658473,6),(2,658863,6),(11,658569,2),(10,658476,6),(5,658578,0),
               (6,658571,6),(15,658572,6),(1,658898,0)),
    PERSUADE: ((4,658586,2),(5,658589,0),(8,658592,2),(10,658595,0),(2,658598,2)),
    RETREAT: ((1,658871,0),(11,658881,43),(8,658889,0),(1,658772,0)),
    ROAD_END: ((1,658905,0),(6,658760,0),(3,657683,0),(.5,657688,0)),
    FAREWELL: ((5,658245,0),),
}
MOVES = {WARN:{658789:{4:90002,10:90003,11:90004}}, UNMASKED:{658441:{6:90005},658450:{2:90006,3:90007}},
         PERSUADE:{658598:{2:90045,3:90046,6:90042}}, RETREAT:{658881:{43:90047}}}


def report(inst, request):
    npc = request['npc']
    state = inst.mall.store.state
    ctx = inst.context
    if (not inst.gameplay or not ctx or (ctx['map_id'],ctx['plane_id'],ctx['phase'])!=(13824,517224,'active')
            or (state.story_opening['quest'],state.story_opening['bits'])!=(25410,REPORT)
            or state.travel['pending'] or state.powers[0][0]<=0 or inst.npcs.talking!=npc or request['params']):
        return [build_npc_function_response(npc,REPORT_FN,error=-1)]
    point = inst.npcs.interaction_point(npc)
    if not point or (point['instance_id'],point['template_id'])!=(42,20130459):
        return [build_npc_function_response(npc,REPORT_FN,error=-1)]
    updated = deepcopy(state)
    updated.story_opening['bits'] = FAREWELL
    inst.mall.store._commit(updated)
    inst.npcs.talking = None
    return [build_npc_function_response(npc,REPORT_FN,error=0),build_npc_leave_talk(npc)]


def reentry(stage, bits):
    if bits >= REPORT:
        return stage['report']
    return stage['areas']['300004' if bits>=FOURTH else '300003' if bits>=THIRD else '300002']


class MountainReturn(WaveDialogue):
    def __init__(self, dungeon, spec):
        super().__init__(dungeon,spec,WAVES)
        points = dungeon.c.npcs.points
        for slot in ('2','3'):
            points[slot]['story_before_progress'] = DUEL
        points['4']['story_steps'] = (WARN,REVEAL)
        for slot in ('10','11'):
            points[slot]['story_steps'] = (WARN,)
        points['6']['story_min_progress'] = UNMASKED
        points['6']['story_before_progress'] = DUEL
        points['42']['story_min_progress'] = ROAD_END
        points['43']['story_steps'] = (RETREAT,)
        for slot,path,step in (('4','90002',FIRST),('6','90005',SECOND),('2','90006',SECOND),('3','90007',SECOND)):
            if self.step>=step:
                x,y,z,layer,*_ = self.stage['tracks'][path][-1]
                points[slot].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))

    def panel_packets(self):
        counts = [0] * 32
        for slot,step in ((2,WARN),(3,FIRST),(9,DUEL),(11,ROAD_ONE),(12,THIRD),(16,FOURTH),(20,REPORT),(23,DONE)):
            counts[slot-1] = int(self.step>=step)
        for slot,step in zip((4,7,10,14,18),WAVES,strict=True):
            counts[slot-1] = self.defeat_mask(step).bit_count()
        return self.sync_wave_panel(sum(self.step>=step for step in SECTIONS),counts)

    def start(self):
        return [*self.panel_packets(),self.cue(658894),self.cue(657826),self.cue(657831),self.cue(658772)]

    def poll(self, combat):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step == DONE:
            return d.c.instances._leave(f'shaolin-mountain:{d.instance}'.encode())
        packets = [*self.panel_packets(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets
        phase = self.active_wave(self.step)
        packets.extend(self.combat_packets(phase))
        if phase is not None or self.step == REPORT:
            return packets
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            return [*packets,*self.panel_packets()]
        if self.step in AREAS:
            area = self.stage['areas'][AREAS[self.step]]
            sample = d._sample()
            if not sample or sample[0][3]!=area['layer'] or not contains_row(area,sample[0][:3]):
                return packets
            if self.step!=ROAD_END:
                self.advance()
                return [*packets,*self.panel_packets()]
        return [*packets,*self.begin_lines(LINES[self.step],MOVES.get(self.step,{}))]

    def leave(self):
        return [self.cue(466562),self.d._camp(())]
