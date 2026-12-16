"""第63回《万象归一》：云中君引路、无象授图与赵恒留任。"""
from copy import deepcopy
import json
from pathlib import Path

from native_system_chat import build_system_chat
from npc_protocol import build_npc_function_response, build_npc_leave_talk
from story_dialogue import SceneTracks, WaveDialogue
from story_tianlei_dream import within

MAP, QUEST, EVENT = 521744, 17259, 18773
GUIDE, FOLLOW, CINEMATIC, AFTERMATH, QUESTION, DONE = range(6)
CONTINUE, THANK = 1014064100, 1014064802
FUNCTIONS = (CONTINUE, THANK)
DATA = json.loads((Path(__file__).parent/'static/wanxiang_63/union_scene.json').read_text('utf8'))
STAGE = DATA['stage']
AFTERMATH_LINES = ((0,799762,0),(5,847306,0),(0,847001,0),(0,847214,0),
                   (0,847295,54),(8,847212,0),(5,847224,0),(0,847269,0),
                   (0,847298,54),(12,847227,0),(0,847274,0),(0,847278,0),
                   (3,847230,0),(0,847281,0),(12,847233,0),(0,847302,53),
                   (0,847288,0),(9,847236,0),(0,847291,0),(0,847304,54),(0,847250,0))


class WanxiangUnion(WaveDialogue):
    def __init__(self, dungeon, spec):
        super().__init__(dungeon, spec, (), stage=STAGE)
        self.follow = None
        self.follow_started = None
        dungeon.c.npcs.points['4']['wanxiang_steps'] = (GUIDE,FOLLOW)

    @property
    def step(self):
        return self.d.store.state.story_opening['wanxiang']['bits']

    def advance(self):
        state = deepcopy(self.d.store.state)
        state.story_opening['wanxiang']['bits'] += 1
        if state.story_opening['wanxiang']['bits'] == DONE:
            state.travel['instance']['phase'] = 'complete'
        self.d.store._commit(state)
        self.next_line = 0
        self.d.c.npcs.talking = None

    def panel_packets(self):
        section = 1 if self.step == GUIDE else 2 if self.step <= CINEMATIC else 3
        counts = [int(self.step>=step) for step in (FOLLOW,AFTERMATH,DONE)]+[0]*29
        previous,self.panel = self.panel,section
        return self._panel_packets(section,previous,counts)

    def hint(self):
        text = ('与云中君交谈，等待授图仪式开始。' if self.step == GUIDE else
                '跟随云中君，前往授图仪式。' if self.step == FOLLOW else
                '见证无象图的授图仪式。' if self.step == CINEMATIC else
                '听完朝堂议论，与赵恒交谈。')
        return [build_system_chat('【万象归一】'+text,server_time=int(self.d.store.wall_clock()))]

    def start(self):
        if self.step == DONE:
            return []
        cleanup = self.leave() if self.step == CINEMATIC else []
        return [*cleanup,*self.panel_packets(),*(self.cue(c) for c in (789235,789240,797697)),*self.hint()]

    def cinematic_callbacks(self):
        return DATA['cinematic']['body_callbacks'][str(self.d.c.profile['_role_gender'])]

    def choose(self, req):
        d,world = self.d,self.d.c.npcs
        actor,function = req['npc'],req['function_id']
        expected = {CONTINUE:(GUIDE,4,10140641),THANK:(QUESTION,53,10140648)}.get(function)
        point = world.interaction_point(actor)
        if (expected is None or self.step != expected[0] or self.next_line or not d.active()
                or d.store.state.story_opening['wanxiang']['quest'] != QUEST or req['params']
                or d.store.state.travel['pending'] or d.store.state.powers[0][0] <= 0
                or world.talking != actor or not point
                or (point['instance_id'],point['template_id']) != expected[1:]):
            return [build_npc_function_response(actor,function,error=-1)]
        self.advance()
        return [build_npc_function_response(actor,function,error=0),build_npc_leave_talk(actor),
                *self.panel_packets(),*(self.hint() if self.step != DONE else [])]

    def poll(self):
        d,step = self.d,self.step
        if not d.active() or d.store.state.travel['pending'] or d.store.state.story_opening['wanxiang']['quest'] != QUEST:
            return []
        if step == DONE:
            return d.c.instances._leave(f'wanxiang-union:{d.instance}'.encode())
        sample = d._sample()
        if sample and d.checkpoint is None:
            d.checkpoint = tuple(round(v) for v in sample[0])
        if d.store.state.powers[0][0] <= 0:
            from native_dungeon_runtime import DungeonRuntime
            cleanup = self.leave() if d.dead_at is None else []
            return [*cleanup,*DungeonRuntime.poll_replies(d)]
        if self.next_line:
            packets = self.play_due()
            if packets is not None:
                return packets
            self.advance()
            return [*self.panel_packets(),*self.hint()]
        if step == FOLLOW:
            if self.follow is None:
                self.follow = SceneTracks(d,{'4':STAGE['tracks']['90004']})
                self.follow_started = d.clock()
            elapsed = d.clock()-self.follow_started
            packets = self.follow.poll(elapsed)
            if elapsed >= self.follow.times['4'][-1] and sample and within(STAGE['areas']['300004'],sample[0]):
                self.advance()
                packets += [*self.panel_packets(),*self.hint()]
            return packets
        if step == CINEMATIC:
            prepare,play,finish = self.cinematic_callbacks()
            # 电影长度未还原；离线等待策略及未知项在 scene 的 cinematic 中明示。
            return self.begin_lines(((0,847119,0),(0,prepare,0),(0,847140,0),
                (DATA['cinematic']['duration'],play,0),(0,finish,0),(0,847170,0),
                (0,847177,0),(0,847186,0)),{})
        if step == AFTERMATH:
            return self.begin_lines(AFTERMATH_LINES,{847295:{54:90005},847302:{53:90006}})
        return []

    def leave(self):
        finish = [self.cue(self.cinematic_callbacks()[2])] if self.step == CINEMATIC else []
        self.lines.clear()
        self.next_line = 0
        self.walks.clear()
        self.follow = self.follow_started = None
        return [*finish,*(self.cue(c) for c in (847140,847177,847186,847250,789308))]
