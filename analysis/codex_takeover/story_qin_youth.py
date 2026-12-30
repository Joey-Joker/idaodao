"""从龙《秦氏少年》，原事件 18587。"""
from copy import deepcopy

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_function_response, build_npc_leave_talk
from story_dialogue import WaveDialogue


MEET, DUEL = range(2)
DECIDE = DUEL + (1 << 2) - 1
VERIFY, TRUST, DONE = range(DECIDE + 1, DECIDE + 4)
CHOICES = {2024008203:VERIFY,2024008204:TRUST}
INTRO = ((7.2,673091,0),(4,658347,2),(6,658351,0),(1,673049,0),(1.5,658380,3),
         (1.8,658387,2),(5.5,658388,0),(4.5,658390,0),(10.2,658403,2),(4,658406,0),
         (13,658412,3),(9.8,658419,2),(5.4,658422,3),(8.8,658425,2),(12,658429,3),
         (6.6,658433,2),(1,673158,0),(4.2,658468,3),(4.3,658475,2),(3.446,658478,0))
ENDINGS = {
    VERIFY:((1,673177,0),(5.9,672662,4),(1,672753,0),(6.2,672757,4),(3.5,672761,4),
            (7,672765,5),(3,672769,0),(1,672773,4),(1,673171,0)),
    TRUST:((1,672639,0),(5.381,673034,0),(2.6,673031,5),(2.7,672661,5),(1,672723,0),
           (6.2,672724,4),(3.5,672725,4),(7,672727,5),(3,672728,0),(1,672729,4),(1,673171,0)),
}
MOVES = {MEET:{673049:{3:90002}},VERIFY:{672773:{4:90006,5:90007}},TRUST:{672729:{4:90006,5:90007}}}


def choose(inst,request):
    npc,fn = request['npc'],request['function_id']
    store,context = inst.mall.store,inst.context
    state = store.state
    rejected = [build_npc_function_response(npc,fn,error=-1)]
    if (not inst.gameplay or not context or
            (context['map_id'],context['plane_id'],context['phase']) != (13887,430001,'active') or
            (state.story_opening['quest'],state.story_opening['bits']) != (2603,DECIDE) or
            state.travel['pending'] or state.powers[0][0] <= 0 or inst.npcs.talking != npc or request['params']):
        return rejected
    point = inst.npcs.interaction_point(npc)
    if not point or (point['instance_id'],point['template_id']) != (4,20240082):
        return rejected
    update = deepcopy(state)
    update.story_opening['bits'] = CHOICES[fn]
    store._commit(update)
    inst.npcs.talking = None
    return [build_npc_function_response(npc,fn,error=0),build_npc_leave_talk(npc)]


class QinYouth(WaveDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,(DUEL,))
        points = dungeon.c.npcs.points
        for slot in ('2','3'):
            points[slot]['story_steps'] = (MEET,)
        for slot in ('4','5'):
            points[slot]['story_steps'] = (DECIDE,VERIFY,TRUST,DONE)

    def panel_packets(self):
        step = self.step
        section = 1 + int(step >= DUEL) + int(step >= DECIDE)
        counts = [int(step >= DUEL),0,int(step >= DECIDE),0,int(step == DONE)]
        return self.sync_wave_panel(section,counts+[0]*27)

    def start(self):
        return [*self.panel_packets(),self.cue(673180)]

    def poll(self,combat):
        d,step = self.d,self.step
        if d.store.state.travel['pending']:
            return []
        if step == DONE:
            return d.c.instances._leave(f'qin-youth:{d.instance}'.encode())
        packets = [*self.panel_packets(),*combat()]
        if d.store.state.powers[0][0] <= 0:
            return packets
        phase = self.active_wave(step)
        packets.extend(self.combat_packets(phase))
        if phase is not None or step == DECIDE:
            return packets
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            if step == MEET:
                self.advance()
            else:
                update = deepcopy(d.store.state)
                update.story_opening['bits'] = DONE
                update.travel['instance']['phase'] = 'complete'
                d.store._commit(update)
                self.next_line = 0
            return [*packets,*self.panel_packets()]
        if step == MEET:
            sample = d._sample()
            area = self.stage['meeting']
            if sample is None or sample[0][3] != area['layer'] or not contains_row(area,sample[0][:3]):
                return packets
        lines = INTRO if step == MEET else ENDINGS[step]
        return [*packets,*self.begin_lines(lines,MOVES[step])]

    def leave(self):
        return [self.cue(672958),self.d._camp(())]
