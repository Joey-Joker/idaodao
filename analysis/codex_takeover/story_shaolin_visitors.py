"""少林《少林奇客》，原事件18525。"""
from copy import deepcopy

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_function_response, build_npc_leave_talk
from story_dialogue import WaveDialogue


(APPROACH, OBSERVE, ASK_TEA, TEA_WAIT, TAKE_TEA, SERVE, GUARD, WATCH, ABBOT, CHALLENGE,
 DUEL, FAREWELL, INFORM, QIN, ASK_ABBOT, ADVICE, REQUEST, EXIT, DONE) = range(19)
STARTS = (APPROACH,OBSERVE,ASK_TEA,TEA_WAIT,SERVE,GUARD,WATCH,ABBOT,CHALLENGE,DUEL,FAREWELL,INFORM,QIN,ASK_ABBOT,ADVICE,REQUEST)
COUNTS = (OBSERVE,ASK_TEA,TEA_WAIT,SERVE,GUARD,WATCH,ABBOT,CHALLENGE,DUEL,FAREWELL,INFORM,QIN,ASK_ABBOT,ADVICE,REQUEST,DONE)
AREAS = {APPROACH:'300003',SERVE:'300004',GUARD:'300005',ABBOT:'300006',INFORM:'300008',ASK_ABBOT:'300007'}
INTERACTIONS = {
    2013045701:(ASK_TEA,TEA_WAIT,55,20130457,2013045700),
    2013045800:(TAKE_TEA,SERVE,56,20130458,2013045800),
    2013044602:(REQUEST,EXIT,47,20130446,2013044600),
}
NPC_MENUS = {slot:(step,root) for step,_,slot,_,root in INTERACTIONS.values()}

LINES = {
    APPROACH:((1,659343,0),(5,658811,3),(12,658814,2),(2,658819,3),(1,659345,0)),
    OBSERVE:((6,658833,28),(3,658841,2),(12,658845,28),(12,658849,2),(5,658853,3),(10,658857,28)),
    TEA_WAIT:((.5,659257,0),(1,659403,0),(1,659268,0)),
    SERVE:((1,659277,0),(8,658902,38)),
    GUARD:((11,658945,0),(14,658948,0),(9,658951,0)),
    WATCH:((4,658954,39),(7,658958,0),(5,658961,38),(1,658965,0)),
    ABBOT:((1,659390,0),(2,659449,0),(2,659396,0),(11,658977,0),(5,658981,0),(3,659010,37)),
    FAREWELL:((1,659073,0),(1,659409,0),(9,659095,42),(2,659099,47),(5,659103,42)),
    INFORM:((1,659108,0),(4,659556,57)),
    QIN:((7,659561,0),(8,659563,57),(8,659566,0),(11,659569,57),
         (8,659572,0),(5,659574,57),(6,659577,0)),
    ASK_ABBOT:((4,659579,45),(11,659584,47),(2,659587,45)),
    EXIT:((5,659361,0),),
}
MOVES = {
    APPROACH:{659343:{2:90002,3:90003,30:90005,10:90004,36:90006,35:90007,33:90008,34:90009}},
    OBSERVE:{658833:{28:90020,29:90021},658841:{2:90010,3:90011}},
    TEA_WAIT:{659403:{56:90022}}, SERVE:{658902:{38:90014,39:90015,40:90016,41:90017}},
    WATCH:{658961:{38:90026}}, ABBOT:{658977:{37:90013}},
    FAREWELL:{659103:{42:90025}}, INFORM:{659108:{57:90023}}, ASK_ABBOT:{659579:{45:90024}},
}


def interact(inst, request):
    npc, fn = request['npc'], request['function_id']
    start,following,slot,template,_ = INTERACTIONS[fn]
    store = inst.mall.store
    state = store.state
    context = inst.context
    reject = [build_npc_function_response(npc,fn,error=-1)]
    if (not inst.gameplay or not context or (context['map_id'],context['plane_id'],context['phase'])!=(13825,517225,'active')
            or (state.story_opening['quest'],state.story_opening['bits'])!=(25412,start)
            or state.travel['pending'] or state.powers[0][0]<=0 or inst.npcs.talking!=npc or request['params']):
        return reject
    point = inst.npcs.interaction_point(npc)
    if not point or (point['instance_id'],point['template_id'])!=(slot,template):
        return reject
    update = deepcopy(state)
    update.story_opening['bits'] = following
    store._commit(update)
    inst.npcs.talking = None
    return [build_npc_function_response(npc,fn,error=0),build_npc_leave_talk(npc)]


class ShaolinVisitors(WaveDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,(DUEL,))
        points = dungeon.c.npcs.points
        for slot in (2,3,10,28,29,30,33,34,35,36):
            points[str(slot)]['story_before_progress'] = TEA_WAIT
        for slot in (38,39,40,41):
            points[str(slot)].update(story_min_progress=TEA_WAIT,story_before_progress=DUEL)
        for slot in (42,43,44,45,46,49,50,51):
            points[str(slot)]['story_min_progress'] = DUEL
        for slot in (42,43,44):
            points[str(slot)]['story_before_progress'] = INFORM
        points['37']['story_steps'] = (ABBOT,CHALLENGE)
        points['47']['story_min_progress'] = DUEL
        points['48']['story_steps'] = ()
        points['55']['story_steps'] = (ASK_TEA,)
        points['56']['story_steps'] = (TEA_WAIT,TAKE_TEA)
        points['57']['story_steps'] = (INFORM,QIN)
        points['58']['story_steps'] = ()
        for completed in (APPROACH,OBSERVE,TEA_WAIT,SERVE,WATCH,ABBOT,FAREWELL,INFORM,ASK_ABBOT):
            if self.step>completed:
                for moves in MOVES[completed].values():
                    for slot,path in moves.items():
                        x,y,z,layer,*_ = self.stage['tracks'][str(path)][-1]
                        points[str(slot)].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))

    def panel_packets(self):
        counts = [0] * 32
        for slot,step in zip((3,4,5,7,8,10,11,12,13,14,15,16,17,18,19,20),COUNTS,strict=True):
            counts[slot-1] = int(self.step>=step)
        return self.sync_wave_panel(sum(self.step>=step for step in STARTS),counts)

    def start(self):
        return [*self.panel_packets(),self.cue(659399),self.cue(649175),self.cue(649180)]

    def lines_for(self):
        d = self.d
        if self.step==CHALLENGE:
            opponent = 659443 if d.c.profile['_role_gender'] else 659437
            return ((3,659014,38),(5,659018,39),(6,659022,38),(4,659026,39),(3,659030,38),
                    (7,659034,37),(10,659038,39),(10,659042,0),(4,659045,39),(8,659049,0),
                    (12,opponent,38),(2,659056,40),(4,659061,38),(11,659065,37),(2,659069,38))
        if self.step==ADVICE:
            if d.c.role['career']==6:
                return ((3,659529,47),(6,659532,0),(22,659195,47),(7,659203,0),(25,659199,47),(7,659205,0))
            return ((3,659170,47),(6,659590,0),(12,659220,47),(7,659223,0),(34,659225,47),(13,659228,0))
        return LINES[self.step]

    def poll(self,combat):
        d = self.d
        step = self.step
        if d.store.state.travel['pending']:
            return []
        if step==DONE:
            return d.c.instances._leave(f'shaolin-visitors:{d.instance}'.encode())
        packets = [*self.panel_packets(),*combat()]
        if d.store.state.powers[0][0]<=0:
            return packets
        phase = self.active_wave(step)
        packets.extend(self.combat_packets(phase))
        if phase is not None or step in (ASK_TEA,TAKE_TEA,REQUEST):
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
        return [*packets,*self.begin_lines(self.lines_for(),MOVES.get(step,{}))]

    def leave(self):
        return [self.cue(648909),self.d._camp(())]
