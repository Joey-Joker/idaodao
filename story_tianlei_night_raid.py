"""天泪《扑朔迷离》，原事件18573。"""
from copy import deepcopy

from identity_fishing_regions import contains_row
from intro_protocol import build_generic_event
from npc_protocol import build_npc_function_response, build_npc_leave_talk
from story_dialogue import WaveDialogue


OPEN, STREET, STREET_WAVE = range(3)
COURT = STREET_WAVE + (1 << 9) - 1
COURT_WAVE = COURT + 1
FEAST = COURT_WAVE + (1 << 9) - 1
FEAST_WAVE = FEAST + 1
WATCH = FEAST_WAVE + (1 << 13) - 1
APPROACH, QUESTION, EXCUSE, REFLECT, DONE = range(WATCH+1,WATCH+6)
WAVES = (STREET_WAVE,COURT_WAVE,FEAST_WAVE)
AREAS = {STREET:'300002',COURT:'300003',FEAST:'300004',APPROACH:'300006'}
SECTIONS = (OPEN,STREET,STREET_WAVE,COURT,COURT_WAVE,FEAST,FEAST_WAVE,WATCH,APPROACH,QUESTION,EXCUSE,REFLECT)
ROOT = 2022004600
ANSWERS = {2022004602:(672351,672355),2022004604:(),2022004605:(672333,672337)}
LINES = {
    OPEN:((2,671807,0),(2,671811,0),(8,671814,0),(2,672400,0),(2,671817,0),
          (2,671820,0),(3,672397,0),(1,671823,0),(2,671826,0),(6,671829,0),(3,671832,0)),
    STREET:((1,672431,0),),
    COURT:((1,0,0),),
    FEAST:((1,672433,0),),
    WATCH:((2,672042,0),(1,672305,0),(2,672050,0),(4,672054,33),(1,672057,0),
           (5,672280,0),(3,672282,0),(9,672284,0)),
    APPROACH:((6,672064,0),(4,672067,33),(8,672070,0),(4,672074,33)),
    EXCUSE:((8,672369,0),(2,672426,0),(6,672375,0),(8,672378,0),(4,672381,34)),
    REFLECT:((5,672384,0),),
}


def checkpoint(stage, step):
    for threshold, area in ((WATCH,'300006'),(FEAST,'300004'),(COURT,'300003'),(STREET,'300002')):
        if step>=threshold:
            return stage['areas'][area]
    return stage['entrance_area']


def answer(inst, request):
    npc, fn = request['npc'], request['function_id']
    store = inst.mall.store
    state = store.state
    context = inst.context
    reject = [build_npc_function_response(npc,fn,error=-1)]
    if (not inst.gameplay or not context or
            (context['map_id'],context['plane_id'],context['phase'])!=(13873,517273,'active')
            or (state.story_opening['quest'],state.story_opening['bits'])!=(25560,QUESTION)
            or state.travel['pending'] or state.powers[0][0]<=0 or inst.npcs.talking!=npc or request['params']):
        return reject
    point = inst.npcs.interaction_point(npc)
    if not point or (point['instance_id'],point['template_id'])!=(34,20220046):
        return reject
    cues = ANSWERS[fn]
    if not cues:
        update = deepcopy(state)
        update.story_opening['bits'] = EXCUSE
        store._commit(update)
    inst.npcs.talking = None
    return [build_npc_function_response(npc,fn,error=0),build_npc_leave_talk(npc),
            *(build_generic_event(0,18573,code,(npc,0,0,0)) for code in cues)]


class TianleiNightRaid(WaveDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,WAVES)
        points = dungeon.c.npcs.points
        points['33']['story_steps'] = (WATCH,APPROACH)
        points['34']['story_steps'] = (QUESTION,EXCUSE,REFLECT)
        points['35']['story_steps'] = (WATCH,)

    def panel_packets(self):
        step = self.step
        counts = [0]*32
        for slot, following in ((2,STREET),(4,STREET_WAVE),(7,COURT_WAVE),
                                (11,FEAST_WAVE),(17,QUESTION),(19,EXCUSE),(20,REFLECT),(15,DONE)):
            counts[slot-1] = int(step>=following)
        for slot, wave in zip((5,9,13),WAVES,strict=True):
            counts[slot-1] = self.defeat_mask(wave).bit_count()
        return self.sync_wave_panel(sum(step>=threshold for threshold in SECTIONS),counts)

    def start(self):
        packets = [*self.panel_packets(),self.cue(671797),self.cue(671803)]
        if self.step!=OPEN:
            packets.append(self.cue(672422))
        return packets

    def poll(self,combat):
        d = self.d
        step = self.step
        if d.store.state.travel['pending']:
            return []
        if step==DONE:
            return d.c.instances._leave(f'tianlei-night-raid:{d.instance}'.encode())
        packets = [*self.panel_packets(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets
        phase = self.active_wave(step)
        packets.extend(self.combat_packets(phase))
        if phase is not None or step==QUESTION:
            return packets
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
        return [self.cue(671823),self.cue(672422),self.cue(466562),self.d._camp(())]
