"""天泪《天泪迷局》，原事件18575。"""
from copy import deepcopy

from identity_fishing_regions import contains_row
from npc_protocol import build_npc_function_response, build_npc_leave_talk
from story_collection import CollectingDialogue, StoryObject
from story_dialogue import WaveDialogue


(APPROACH, OPENING, GUAN, TANG, LIU, AN, HU, CLASH, DECIDE, EXPOSED, PLAN,
 DRAW, PARTNERS, DONE) = range(14)

# 末项为原NPC功能树的服务端事件，前面的对话页由客户端显示。
MENUS = {
    5:(GUAN,20220057,(2022005700,)),
    4:(TANG,20220056,(2022005600,)),
    3:(LIU,20220055,(2022005500,)),
    2:(AN,20220054,(2022005400,)),
    6:(HU,20220058,(2022005800,)),
    27:(DECIDE,20220111,(2022011100,2022011101)),
}
CHOICES = {
    2022005702:(5,TANG),2022005601:(4,LIU),2022005502:(3,AN),
    2022005401:(2,HU),2022005801:(6,CLASH),2022011100:(27,PLAN),2022011101:(27,EXPOSED),
}
LINES = {
    OPENING:((4,672067,5),(7,672064,0),(9,672070,6),(2,672073,5),(2,672076,3),
             (5,672080,0),(3,672083,6),(4,672087,5),(5,672091,2),(3,672095,4),
             (2,651918,0),(14,672099,7),(1,652021,0),(2,672108,0),(2,672111,6),
             (3,672115,0),(4,672118,6),(10,672122,7),(2,672127,6),(11,672134,7),
             (5,672131,0),(10,672146,7),(6,672142,3),(4,672150,7),(4,672161,3),
             (1,672670,0),(2,672673,2),(6,672158,8),(2,672169,4),(4,672631,6),
             (5,672165,8),(11,672175,5),(2,672179,2),(2,672183,4),(8,672187,6),
             (5,672191,0),(3,672194,7),(6,672198,4),(11,672202,0)),
    CLASH:((2,672263,2),(6,672279,5),(6,672283,6),(8,672287,0),(5,672290,5),
           (9,672294,6),(9,672298,5),(4,672302,6),(5,672306,3),(3,672310,2),(8,672314,4),
           (3,672318,2),(12,672322,4),(7,672326,2),(11,672330,6),(4,672338,4),
           (15,672342,5),(11,672579,6),(5,672582,3),(5,672585,0)),
    EXPOSED:((1,672361,0),(10,672375,27),(9,672588,27),(5,672439,0),(3,672379,0)),
    PLAN:((4,672443,6),(7,672447,0),(5,672450,4),(3,672454,3),(11,672458,0),
          (3,672461,4),(8,672465,0),(3,672468,2),(9,672472,7)),
    PARTNERS:((2,672648,0),(2,672523,0),(4,672520,0),(5,672526,23),
              (2,672534,21),(2,672538,22),(3,672547,24),(3,672551,0),(5,672554,25),(5,672558,0)),
}
MOVES = {OPENING:{672070:{6:90002},651918:{7:90003,8:90004}},
         PLAN:{672472:{7:90008}},PARTNERS:{672534:{21:90006},672547:{24:90007}}}


def answer(inst, request):
    npc, fn = request['npc'], request['function_id']
    slot, following = CHOICES[fn]
    step, template, _ = MENUS[slot]
    store = inst.mall.store
    state = store.state
    context = inst.context
    reject = [build_npc_function_response(npc,fn,error=-1)]
    if (not inst.gameplay or not context or
            (context['map_id'],context['plane_id'],context['phase'])!=(13875,517275,'active')
            or (state.story_opening['quest'],state.story_opening['bits'])!=(25562,step)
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


class TianleiInquiry(WaveDialogue,CollectingDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,())
        self.objects = {DRAW:StoryObject(**self.stage['lot'])}
        points = dungeon.c.npcs.points
        for slot in range(2,9):
            points[str(slot)]['story_before_progress'] = PARTNERS
        points['5']['story_before_progress'] = DECIDE
        points['27']['story_steps'] = (DECIDE,EXPOSED,PLAN,DRAW)
        for slot in range(21,27):
            points[str(slot)]['story_min_progress'] = PARTNERS
        if OPENING<self.step<PARTNERS:
            for slot,path in ((6,90002),(7,90008 if self.step==DRAW else 90003),(8,90004)):
                x,y,z,layer,*_ = self.stage['tracks'][str(path)][-1]
                points[str(slot)].update(x=x,y=y,layer=layer,position=dict(x=x,y=y,z=z))

    def panel_packets(self):
        step = self.step
        counts = [0]*32
        for slot, following in ((3,OPENING),(4,GUAN),(6,TANG),(8,LIU),(10,AN),(12,HU),
                                (13,CLASH),(14,DECIDE),(15,EXPOSED),(16,DRAW),(17,PARTNERS),(18,DONE)):
            counts[slot-1] = int(step>=following)
        return self.sync_wave_panel(min(step+1,13),counts)

    def start(self):
        return [*self.panel_packets(),self.cue(671797),self.cue(671803)]

    def collection_finished(self,step):
        return [self.cue(672494),self.cue(672517),*self.panel_packets()]

    def poll(self):
        d = self.d
        step = self.step
        if d.store.state.travel['pending']:
            return []
        if step==DONE:
            return d.c.instances._leave(f'tianlei-inquiry:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0:
            return self.cancel()
        packets = self.panel_packets()
        if step==DRAW:
            return [*packets,*self.collect()]
        if GUAN<=step<=HU or step==DECIDE:
            return packets
        if self.next_line:
            due = self.play_due()
            if due is not None:
                return [*packets,*due]
            if step==EXPOSED:
                update = deepcopy(d.store.state)
                update.story_opening['bits'] = DECIDE
                d.store._commit(update)
                self.next_line = 0
            else:
                self.advance()
            return [*packets,*self.panel_packets()]
        if step==APPROACH:
            area = self.stage['meeting']
            sample = d._sample()
            if sample and sample[0][3]==area['layer'] and contains_row(area,sample[0][:3]):
                self.advance()
                packets.extend(self.panel_packets())
            return packets
        return [*packets,*self.begin_lines(LINES[step],MOVES.get(step,{}))]

    def leave(self):
        return [*super().leave(),self.cue(652021),self.cue(672517),self.cue(466562)]
