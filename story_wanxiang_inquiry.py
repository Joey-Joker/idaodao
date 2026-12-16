"""第61回《疑云蔽月》的审问、报信与委托。"""
from copy import deepcopy

from native_system_chat import build_system_chat
from npc_protocol import build_npc_function_response, build_npc_leave_talk
from story_dialogue import WaveDialogue


MAP = 521723
QUESTION, NEWS, REQUEST, DONE = range(4)
ANSWERS = {1014040005: (QUESTION, 7, 10140400), 1014040204: (REQUEST, 6, 10140402)}
NEWS_LINES = (
    (0,799206,0),(3,799210,5),(3,798123,4),(5,798126,5),
    (3,798132,4),(3,798135,5),(5,798139,4),(0,798141,0),
)


class WanxiangInquiry(WaveDialogue):
    def __init__(self,dungeon,spec):
        from story_wanxiang_main import TASKS

        super().__init__(dungeon,spec,(),stage=TASKS[spec.quest])
        self.question_heard = False
        for slot,steps in {4:(NEWS,),5:(NEWS,),6:(REQUEST,),7:(QUESTION,)}.items():
            dungeon.c.npcs.points[str(slot)]['wanxiang_steps'] = steps

    @property
    def step(self):
        return self.d.store.state.story_opening['wanxiang']['bits']

    def advance(self):
        state = deepcopy(self.d.store.state)
        state.story_opening['wanxiang']['bits'] += 1
        if state.story_opening['wanxiang']['bits']==DONE:
            state.travel['instance']['phase'] = 'complete'
        self.d.store._commit(state)
        self.next_line = 0
        self.d.c.npcs.talking = None

    def panel_packets(self):
        counts = [0]*32
        counts[0] = int(self.step>=NEWS)
        counts[1] = int(self.step==DONE)
        section = 1 if self.step==QUESTION else 2
        previous,self.panel = self.panel,section
        return self._panel_packets(section,previous,counts)

    def start(self):
        if self.step==DONE:
            return []
        return [*self.panel_packets(),self.cue(797905),self.cue(797688),*self.hint()]

    def hint(self):
        text = ('与孔清瑟交谈，回忆昨日游历的先后。' if self.step==QUESTION
                else '听万象弟子向孔清瑟报信。' if self.step==NEWS
                else '与孔清瑟交谈，接受调查委托。')
        return [build_system_chat('【疑云蔽月】'+text,server_time=int(self.d.store.wall_clock()))]

    def choose(self,req):
        d = self.d
        actor,function = req['npc'],req['function_id']
        step,slot,template = ANSWERS[function]
        world = d.c.npcs
        point = world.interaction_point(actor)
        if (self.step!=step or self.next_line or step==QUESTION and not self.question_heard
                or req['params'] or d.store.state.travel['pending'] or d.store.state.powers[0][0]<=0
                or world.talking!=actor or not point
                or (point['instance_id'],point['template_id'])!=(slot,template)):
            return [build_npc_function_response(actor,function,error=-1)]
        self.advance()
        return [build_npc_function_response(actor,function,error=0),build_npc_leave_talk(actor),
                *self.panel_packets(),*(self.hint() if self.step!=DONE else [])]

    def poll(self):
        d,step = self.d,self.step
        if d.store.state.travel['pending']:
            return []
        if step==DONE:
            return d.c.instances._leave(f'wanxiang-inquiry:{d.instance}'.encode())
        if d.store.state.powers[0][0]<=0:
            return []
        if self.next_line:
            packets = self.play_due()
            if packets is not None:
                return packets
            if step==QUESTION:
                self.question_heard = True
                self.next_line = 0
                return []
            self.advance()
            return [*self.panel_packets(),*self.hint()]
        if step==QUESTION:
            world = d.c.npcs
            point = world.points['7']
            if self.question_heard or not world.interaction_point(point['actor']):
                return []
            return self.begin_lines(((0,797995,0),(5,798108,7),(0,797765,0)),{})
        if step==NEWS:
            return self.begin_lines(NEWS_LINES,{799206:{4:90004,5:90005}})
        return []

    def leave(self):
        return [self.cue(652744)]
