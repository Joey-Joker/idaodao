"""天泪《真假岛主》，原事件18572。"""
from copy import deepcopy

from identity_fishing_regions import contains_row
from intro_protocol import build_generic_event
from npc_protocol import build_npc_function_response, build_npc_leave_talk
from story_collection import CollectingDialogue, StoryObject
from story_dialogue import WaveDialogue


(SIGNAL, COSTUME, DRESSED, SEARCH, APPROACH, CHAT, GAOCHANG, REVIEW, SHAOLIN,
 PREPARE, DUEL, SPAR_END, SPAR_FIND, SPAR_REPORT, DECLINE, FIND, REPORT, DONE) = range(18)
MENUS = {3:(GAOCHANG,20220104,(2022010400,2022010404)),
         4:(SHAOLIN,20220105,(2022010500,2022010503))}
ANSWERS = {2022010401:(3,GAOCHANG,(672711,672693,672337)),
           2022010404:(3,GAOCHANG,(672713,672695,672355)),
           2022010403:(3,REVIEW,()),
           2022010503:(4,SHAOLIN,(672720,672699,672640)),
           2022010501:(4,PREPARE,()),
           2022010502:(4,DECLINE,())}

SEARCH_LINES = ((1,658789,0),(3,671956,0),(1,658794,0))
FIND_LINES = ((3,672552,0),(3,672555,5))
REPORT_LINES = ((6,672560,0),(3,672564,6),(3,672568,0),(5,672571,0))
AREAS = {SEARCH:'300004',APPROACH:'300002',SPAR_FIND:'300003',FIND:'300003'}
LINES = {
    SIGNAL:((1,671803,0),(2,671807,0),(3,671811,0),(1,671823,0),(10,671917,0),
            (3,671920,0),(3,671986,0),(2,671923,0)),
    DRESSED:((4,671943,0),), SEARCH:SEARCH_LINES, APPROACH:((0,0,0),),
    CHAT:((7,671978,0),(4,671980,3),(5,671970,0),(4,671991,3),(2,671994,0),
          (4,671997,3),(3,672000,0)),
    REVIEW:((2,672427,0),(4,672435,3),(3,672405,0),(4,672437,3)),
    PREPARE:((2,672439,0),(1,672505,0),(2,672687,0)),
    SPAR_END:((1,672518,0),(7,672676,0)),
    DECLINE:((2,672485,0),(4,672489,4),(6,672492,0),(4,672495,4),(7,672676,0)),
    SPAR_FIND:FIND_LINES,FIND:FIND_LINES,SPAR_REPORT:REPORT_LINES,REPORT:REPORT_LINES,
}
SECTIONS = (1,2,3,3,4,5,6,7,8,9,10,10,12,13,11,12,13,13)


def checkpoint(stage, step):
    if step in (SPAR_FIND,SPAR_REPORT,FIND,REPORT,DONE):
        return stage['areas']['300003']
    if step >= APPROACH:
        return stage['areas']['300002']
    if step >= SEARCH:
        return stage['areas']['300004']
    return stage['landing']


def interact(inst, request):
    npc, fn = request['npc'], request['function_id']
    slot, following, cues = ANSWERS[fn]
    step, template, _ = MENUS[slot]
    store = inst.mall.store
    state = store.state
    context = inst.context
    reject = [build_npc_function_response(npc,fn,error=-1)]
    if (not inst.gameplay or not context or
            (context['map_id'],context['plane_id'],context['phase'])!=(13872,517272,'active')
            or (state.story_opening['quest'],state.story_opening['bits'])!=(25559,step)
            or state.travel['pending'] or state.powers[0][0]<=0 or inst.npcs.talking!=npc or request['params']):
        return reject
    point = inst.npcs.interaction_point(npc)
    if not point or (point['instance_id'],point['template_id'])!=(slot,template):
        return reject
    if following != step:
        update = deepcopy(state)
        update.story_opening['bits'] = following
        store._commit(update)
    inst.npcs.talking = None
    return [build_npc_function_response(npc,fn,error=0),build_npc_leave_talk(npc),
            *(build_generic_event(0,18572,code,(npc,0,0,0)) for code in cues)]


class TianleiDouble(WaveDialogue,CollectingDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,(DUEL,))
        self.objects = {COSTUME:StoryObject(**self.stage['costume'])}
        points = dungeon.c.npcs.points
        points['3']['story_steps'] = (SEARCH,APPROACH,CHAT,GAOCHANG,REVIEW)
        points['4']['story_steps'] = (SHAOLIN,PREPARE,DECLINE)
        for slot in ('5','6'):
            points[slot]['story_steps'] = (SPAR_FIND,SPAR_REPORT,FIND,REPORT)

    def panel_packets(self):
        step = self.step
        counts = [0]*32
        for slot, following in zip((2,3,5,7,8,9,10,11), (COSTUME,DRESSED,APPROACH,CHAT,GAOCHANG,REVIEW,SHAOLIN,PREPARE)):
            counts[slot-1] = int(step>=following)
        counts[29] = int(DUEL<=step<=SPAR_REPORT)
        counts[28] = int(SPAR_END<=step<=SPAR_REPORT)
        counts[11] = int(step in (FIND,REPORT))
        counts[12] = int(step in (SPAR_REPORT,REPORT,DONE))
        counts[13] = int(step==DONE)
        return self.sync_wave_panel(SECTIONS[step],counts)

    def start(self):
        packets = [*self.panel_packets(),self.cue(671797)]
        if self.step != SIGNAL:
            packets.extend((self.cue(671803),self.cue(672518)))
        return packets

    def collection_finished(self,step):
        return self.panel_packets()

    def advance(self):
        if self.step != SPAR_REPORT:
            super().advance()
            return
        state = deepcopy(self.d.store.state)
        state.story_opening['bits'] = DONE
        state.travel['instance']['phase'] = 'complete'
        self.d.store._commit(state)
        self.next_line = 0
        self.d.c.npcs.talking = None

    def poll(self,combat):
        d = self.d
        step = self.step
        if d.store.state.travel['pending']:
            return []
        if step == DONE:
            return d.c.instances._leave(f'tianlei-double:{d.instance}'.encode())
        packets = [*self.panel_packets(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return [*packets,*self.cancel()]
        phase = self.active_wave(step)
        packets.extend(self.combat_packets(phase))
        if phase is not None or step in (GAOCHANG,SHAOLIN):
            return packets
        if step == COSTUME:
            return [*packets,*self.collect()]
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            self.advance()
            return [*packets,*self.panel_packets()]
        if step in AREAS:
            area = self.stage['areas'][AREAS[step]]
            sample = d._sample()
            if not sample or sample[0][3]!=area['layer'] or not contains_row(area,sample[0][:3]):
                return packets
        return [*packets,*self.begin_lines(LINES[step],{})]

    def leave(self):
        return [*super().leave(),self.cue(671823),self.cue(672518),self.cue(466562),self.d._camp(())]
