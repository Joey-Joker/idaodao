"""清波门和城西塔《云飞腾空》，原事件 18951。"""
from copy import deepcopy

import entity_protocol as wire
from native_system_chat import build_system_chat
from npc_protocol import build_npc_function_response, build_npc_leave_talk
from story_collection import CollectingDialogue, StoryObject
from story_dialogue import WaveDialogue
from story_tianlei_dream import change_view, within


MEET, ROOF, CHASE, REUNITE, SONG, TOWER, OUTRO, ASSIST, DONE = range(9)
MENUS = {1012808502:(REUNITE,14,10128085),1012808600:(TOWER,15,10128086)}
LINES = {
    MEET:((2,798328,0),(.5,789155,0),(0,770886,0),(0,798332,0),(2,694727,5),
          (7,694723,0),(8,784896,5),(0,798171,5),(10,784901,0),
          (6,784905,5),(0,798177,5),(5,784910,0),(6,784914,5),
          (0,798352,5),(1,784932,0),(0,798416,0),(0,794741,0),
          (3,798345,0),(.5,794675,0),(0,798308,0),(1,794000,0),
          (5,794604,0),(.5,794030,0)),
    CHASE:((5,794723,0),(3,769919,0)),
    SONG:((5,798440,0),(0,798450,0),(5,798455,20),(5,798458,21),
          (.5,798462,0),(3,798468,0)),
    ASSIST:((0,794727,0),(1,798349,0),(1,794640,0),(2,794648,17),(.5,794731,0)),
    OUTRO:((0,798317,0),(5,794140,0),(3,794534,0),(0,798320,0)),
}
MOVES = {
    MEET:{784932:{5:90010,6:90005,7:90006,8:90007,9:90008,10:90009},794675:{5:90011}},
    CHASE:{794723:{11:90012}},
    ASSIST:{794727:{17:90013}},
}


def checkpoint(stage,step):
    if step <= CHASE:
        return stage['areas']['300006']
    if step in (REUNITE,SONG):
        return stage['areas']['300004']
    return stage['areas']['300005']


class HangzhouCloud(WaveDialogue,CollectingDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,())
        self.objects = dict(zip((ROOF,TOWER),(StoryObject(**obj) for obj in self.stage['objects']),strict=True))
        points = dungeon.c.npcs.points
        for slot in range(5,11):
            points[str(slot)]['story_steps'] = (MEET,)
        for slot,steps in {11:(ROOF,CHASE),12:(MEET,),13:(ROOF,),14:(REUNITE,),
                           15:(TOWER,),16:(TOWER,),17:(ASSIST,OUTRO),
                           20:(REUNITE,SONG),21:(REUNITE,SONG),22:(REUNITE,SONG)}.items():
            points[str(slot)]['story_steps'] = steps

    def set_step(self,step):
        state = deepcopy(self.d.store.state)
        state.story_opening['bits'] = step
        if step==DONE:
            state.travel['instance']['phase'] = 'complete'
        self.d.store._commit(state)
        self.d.c.npcs.talking = None

    def hint(self):
        step = self.step
        label = {MEET:'到城门前查看两块铁积木',ROOF:'上清波门城楼拾取铁积木',
                 REUNITE:'与黑楼会合',TOWER:'到塔顶拾取铁积木，或请黑楼帮忙'}.get(step)
        if label is None:
            return []
        p = checkpoint(self.stage,step)
        if step==ROOF:
            x,y,_ = self.objects[ROOF].position
            p = dict(x=x,y=y)
        text = f"【云飞腾空】{label}（{round(p['x']/100)}，{round(p['y']/100)}）。"
        return [build_system_chat(text,server_time=int(self.d.store.wall_clock()))]

    def start(self):
        weather = 794745 if self.step>=REUNITE else 794026
        return [*self._panel_packets(None,None,[0]*32),self.cue(793985),self.cue(weather),*self.hint()]

    def choose(self,req):
        d = self.d
        world = d.c.npcs
        fn,actor = req['function_id'],req['npc']
        step,slot,template = MENUS[fn]
        point = world.interaction_point(actor)
        if (self.step!=step or d.store.state.travel['pending'] or d.store.state.powers[0][0]<=0
                or self.finish_at is not None or req['params'] or world.talking!=actor
                or not point or (point['instance_id'],point['template_id'])!=(slot,template)):
            return [build_npc_function_response(actor,fn,error=-1)]
        self.set_step(SONG if step==REUNITE else ASSIST)
        packets = [build_npc_function_response(actor,fn,error=0),build_npc_leave_talk(actor)]
        if self.entity is not None:
            packets.append(wire.build_leave(self.entity.actor))
            self.entity = None
        return packets

    def collection_finished(self,step):
        return []

    def poll(self):
        d,step = self.d,self.step
        if d.store.state.travel['pending']:
            return []
        if step==DONE:
            return d.c.instances._leave(f'hangzhou-cloud:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0:
            return self.cancel()
        if self.next_line:
            deadline = self.next_line
            due = self.play_due()
            if due is not None:
                return due
            self.next_line = deadline
            self.set_step(OUTRO if step==ASSIST else DONE if step==OUTRO else step+1)
            self.next_line = 0
            return self.hint()
        if step in self.objects:
            return self.collect()
        if step==REUNITE:
            p = checkpoint(self.stage,step)
            if any(d.context['location'][k]!=p[k] for k in ('x','y','layer')):
                return change_view(d,p,self.cue(798323),(self.cue(699289),))
            return []
        if step==MEET:
            sample = d._sample()
            if sample is None or not within(checkpoint(self.stage,step),sample[0]):
                return []
        return self.begin_lines(LINES[step],MOVES.get(step,{}))

    def leave(self):
        return [*CollectingDialogue.leave(self),self.cue(699289)]
