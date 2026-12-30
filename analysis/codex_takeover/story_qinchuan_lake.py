"""秦川《惊世双骄》，原事件18035。"""
from copy import deepcopy

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_function_response, build_npc_leave_talk
from story_dialogue import WaveDialogue


MEET, FOLLOW, HIDE, ISLAND, DUEL, RETREAT, DONE = range(7)
AREAS = {HIDE:'300857', ISLAND:'300858'}
LINES = {
    FOLLOW:((3,1531,1130),),
    HIDE:((2,1172,1217),(2,1563,1129),(2,1208,0),(2,1594,0),(2,1236,0),(3,1600,1213),
          (2,1248,1216),(1,1258,1213),(2,1266,1216),(3,1276,1216),(2,1284,1213),
          (1,1728,1216),(6,1314,1216),(1,1322,0),(1,1328,0)),
    ISLAND:((8,1102,1225),(10,1110,1216),(2,1118,1226),(2,1126,1216)),
    RETREAT:((4,1355,0),(4,1363,0),(1,1759,0),(1,1417,0),(5,1437,1212),
             (4,1445,1220),(5,1461,1212),(1,1477,0),(6,1483,1221),(4,1493,1220),
             (1,1749,0),(3,1513,0)),
}
MOVES = {FOLLOW:{1531:{1130:90148}}, HIDE:{1600:{1213:90149},1328:{1129:90151,1217:90152}},
         ISLAND:{1126:{1216:90153}}, RETREAT:{1461:{1212:90150},1493:{1220:90154}}}


def checkpoint(stage, step):
    if step>=ISLAND:
        return stage['areas']['300858']
    if step==HIDE:
        return stage['areas']['300857']
    return stage['meeting']


def acknowledge(inst, request):
    npc, fn = request['npc'], request['function_id']
    store = inst.mall.store
    state = store.state
    context = inst.context
    reject = [build_npc_function_response(npc,fn,error=-1)]
    if (not inst.gameplay or not context or
            (context['map_id'],context['plane_id'],context['phase'])!=(10513,502313,'active')
            or (state.story_opening['quest'],state.story_opening['bits'])!=(18026,MEET)
            or state.travel['pending'] or state.powers[0][0]<=0 or inst.npcs.talking!=npc or request['params']):
        return reject
    point = inst.npcs.interaction_point(npc)
    if not point or (point['instance_id'],point['template_id'])!=(1130,10108886):
        return reject
    update = deepcopy(state)
    update.story_opening['bits'] = FOLLOW
    store._commit(update)
    inst.npcs.talking = None
    return [build_npc_function_response(npc,fn,error=0),build_npc_leave_talk(npc)]


class QinLake(WaveDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,(DUEL,))
        points = dungeon.c.npcs.points
        for slot, steps in {1130:(MEET,FOLLOW),1129:(HIDE,),1217:(HIDE,),1213:(HIDE,),
                            1216:(HIDE,ISLAND),1225:(ISLAND,DUEL),1226:(ISLAND,DUEL),
                            1212:(RETREAT,),1220:(RETREAT,),1221:(RETREAT,)}.items():
            points[str(slot)]['story_steps'] = steps

    def panel_packets(self):
        step = self.step
        section = 1 if step<=FOLLOW else 2 if step==HIDE else 3 if step==ISLAND else 4
        counts = [int(step>=HIDE),int(step>=ISLAND),self.defeat_mask(DUEL),int(step>=DUEL)]+[0]*28
        return self.sync_wave_panel(section,counts)

    def start(self):
        return [*self.panel_packets(),self.cue(1166)]

    def poll(self,combat):
        d = self.d
        step = self.step
        if d.store.state.travel['pending']:
            return []
        if step==DONE:
            return d.c.instances._leave(f'qinchuan-lake:{d.instance}'.encode())
        packets = [*self.panel_packets(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets
        phase = self.active_wave(step)
        packets.extend(self.combat_packets(phase))
        if phase is not None or step==MEET:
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
        return [*packets,*self.begin_lines(LINES[step],MOVES[step])]

    def leave(self):
        return [self.cue(1328),self.cue(33),self.d._camp(())]
