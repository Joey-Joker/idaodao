"""《雾里看花》的登楼、杨绵绵对话与离场。"""
from native_system_chat import build_system_chat
from npc_protocol import build_npc_function_response, build_npc_leave_talk
from story_dialogue import WaveDialogue
from story_tianlei_dream import change_view, within


APPROACH, MEET, QUESTION, REPLY, DONE = range(5)
CONTINUE = 1012809403
MEETING = (
    (0,798238,0),(2,798244,0),(.5,798261,5),(4,798264,5),(0,798272,0),
    (5,794470,5),(2,794475,0),(4,794479,5),(5,794484,0),(0,798288,0),
)
ANSWER = (
    (0,798013,0),(0,798279,0),(1,794655,6),(7,794660,0),(2,794664,6),
    (8,794669,0),(6,794676,6),(.5,798130,6),(0,798229,0),(9,794699,0),
    (2,794744,6),(7,794749,0),(0,798232,0),(0,798111,0),(5,794703,6),(0,798313,0),
)


def checkpoint(stage,step):
    return stage['meeting'] if step==MEET else stage['areas']['300007']


class HangzhouMist(WaveDialogue):
    def __init__(self,dungeon,spec):
        super().__init__(dungeon,spec,())
        for slot,steps in {'4':(APPROACH,), '5':(MEET,), '6':(QUESTION,REPLY)}.items():
            dungeon.c.npcs.points[slot]['story_steps'] = steps

    def hint(self):
        if self.step==APPROACH:
            p = self.stage['areas']['300004']
            text = f"前往清波门（{round(p['x']/100)}，{round(p['y']/100)}）。"
        elif self.step==QUESTION:
            text = '到楼上走廊尽头与杨绵绵交谈。'
        else:
            return []
        return [build_system_chat('【雾里看花】'+text,server_time=int(self.d.store.wall_clock()))]

    def start(self):
        return [*self._panel_packets(None,None,[0]*32),self.cue(793985),self.cue(794026),
                self.cue(794157),*self.hint()]

    def choose(self,req):
        d = self.d
        world = d.c.npcs
        actor = req['npc']
        point = world.interaction_point(actor)
        if (self.step!=QUESTION or d.store.state.travel['pending'] or d.store.state.powers[0][0]<=0
                or req['params'] or world.talking!=actor or not point
                or (point['instance_id'],point['template_id'])!=(6,10128094)):
            return [build_npc_function_response(actor,CONTINUE,error=-1)]
        self.advance()
        return [build_npc_function_response(actor,CONTINUE,error=0),build_npc_leave_talk(actor)]

    def poll(self):
        d,step = self.d,self.step
        if d.store.state.travel['pending']:
            return []
        if step==DONE:
            return d.c.instances._leave(f'hangzhou-mist:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0 or step==QUESTION:
            return []
        if self.next_line:
            deadline = self.next_line
            due = self.play_due()
            if due is not None:
                return due
            self.next_line = deadline
            self.advance()
            self.next_line = 0
            return self.hint()
        if step==APPROACH:
            sample = d._sample()
            if sample is None or not within(self.stage['areas']['300004'],sample[0]):
                return []
            self.advance()
            step = MEET
        if step==MEET:
            p = checkpoint(self.stage,step)
            if any(d.context['location'][k]!=p[k] for k in ('x','y','layer')):
                return change_view(d,p,self.cue(798288),(self.cue(699289),))
            return self.begin_lines(MEETING,{798264:{5:90004},794484:{5:90005}})
        return self.begin_lines(ANSWER,{794703:{6:90006},798313:{6:90007}})

    def leave(self):
        return [self.cue(798111),self.cue(699289)]
