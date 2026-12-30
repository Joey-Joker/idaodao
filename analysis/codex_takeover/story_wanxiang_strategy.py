"""第63回月下定策：原摩崖居会面、双盟意见与孔清瑟抉择。"""
from copy import deepcopy
import json
from pathlib import Path

from native_system_chat import build_system_chat
from npc_protocol import build_npc_function_response, build_npc_leave_talk
from story_dialogue import WaveDialogue
from story_tianlei_dream import within

MAP, QUEST, EVENT = 521742, 17256, 18771
ARRIVE, GREETING, ASSEMBLE, BACKGROUND, VIDEO, DISCUSSION_INTRO = range(6)
DISCUSS, BOTH, DEBATE, DECISION, FINALE, DONE = 6, 9, 10, 11, 12, 13
CONTINUE, TANG, SHEN = 1014063608, 1014063704, 1014063801
GIVE_COURT, KEEP_MAP = 1014064001, 1014064003
FUNCTIONS = (CONTINUE, TANG, SHEN, GIVE_COURT, KEEP_MAP)
DATA = json.loads((Path(__file__).parent/'static/wanxiang_63/strategy_scene.json').read_text('utf8'))
STAGE = DATA['stage']
GREETING_LINES = ((0,847085,0),(0,788745,0),(5,799657,0),(7,799659,0),
                  (0,847139,5),(4,799661,0),(0,799664,0),(0,847095,0))
BACKGROUND_LINES = ((0,799503,0),(0,799516,0),(0,799523,0),(7,799691,0),
                    (11,799526,0),(0,847107,0),(6,799533,0),(0,847110,0),
                    (0,847143,4),(6,799678,0),(0,847113,0),(0,799696,0))
DEBATE_LINES = ((8,847014,0),(7,847017,0))
FINALE_LINES = ((0,847027,0),(0,847036,0),(0,847039,0),(8,847041,0),
                (12,847044,0),(0,847127,0),(10,847047,0),(0,847117,0),
                (0,847145,9),(6,847050,0),(0,847120,0),(0,847141,10),
                (7,847071,0),(0,847123,0),(0,847053,0))


class WanxiangStrategy(WaveDialogue):
    def __init__(self, dungeon, spec):
        super().__init__(dungeon, spec, (), stage=STAGE)
        self.video_opened = False
        visible = {4:tuple(range(DISCUSSION_INTRO+1)), 5:tuple(range(VIDEO+1)),
                   6:tuple(range(VIDEO+1)), 7:(ARRIVE,GREETING),
                   8:tuple(range(ASSEMBLE,FINALE+1)),
                   9:tuple(range(DISCUSSION_INTRO,FINALE+1)),
                   10:tuple(range(DISCUSSION_INTRO,FINALE+1)), 11:(DECISION,FINALE)}
        for slot, steps in visible.items():
            dungeon.c.npcs.points[str(slot)]['wanxiang_steps'] = steps

    @property
    def step(self):
        return self.d.store.state.story_opening['wanxiang']['bits']

    def advance(self, step=None):
        state = deepcopy(self.d.store.state)
        state.story_opening['wanxiang']['bits'] = self.step+1 if step is None else step
        if state.story_opening['wanxiang']['bits'] == DONE:
            state.travel['instance']['phase'] = 'complete'
        self.d.store._commit(state)
        self.next_line = 0
        self.d.c.npcs.talking = None

    def panel_packets(self):
        step = self.step
        section = (1 if step <= GREETING else 2 if step <= BACKGROUND else
                   (4 if self.video_opened else 3) if step == VIDEO else 5 if step <= DEBATE else 6)
        discussed = (step-DISCUSS).bit_count() if DISCUSS <= step <= BOTH else 2 if step >= DEBATE else 0
        counts = [int(step >= ASSEMBLE),int(step >= VIDEO),int(self.video_opened or step > VIDEO),
                  int(step > VIDEO),discussed,int(step == DONE)]+[0]*26
        previous,self.panel = self.panel,section
        return self._panel_packets(section, previous, counts)

    def hint(self):
        step = self.step
        text = ('进入摩崖居上层（2218，2389），拜会众人。' if step <= GREETING else
                '前往（2218，2402）与众人会面。' if step <= BACKGROUND else
                '观看无象图背景视频；结束后与孔清瑟交谈，选择“愿闻高见”继续。' if step == VIDEO else
                '与唐青枫、沈孤鸿分别交谈，听取双盟的意见。' if step <= DEBATE else
                '询问孔清瑟的意见，选择无象图的去向。')
        return [build_system_chat('【月下定策】'+text,server_time=int(self.d.store.wall_clock()))]

    def start(self):
        if self.step == DONE:
            return []
        return [*self.panel_packets(),*(self.cue(c) for c in (789235,847082,789240,797697)),*self.hint()]

    def choose(self, req):
        d,world = self.d,self.d.c.npcs
        actor,function = req['npc'],req['function_id']
        step = self.step
        expected = ((4,10140636) if function == CONTINUE and step == VIDEO and self.video_opened else
                    (9,10140637) if function == TANG and DISCUSS <= step < BOTH and not (step-DISCUSS)&1 else
                    (10,10140638) if function == SHEN and DISCUSS <= step < BOTH and not (step-DISCUSS)&2 else
                    (11,10140640) if function in (GIVE_COURT,KEEP_MAP) and step == DECISION else None)
        point = world.interaction_point(actor)
        if (expected is None or self.next_line or not d.active() or world.map_id != MAP
                or d.context['plane_id'] != MAP or d.store.state.story_opening['wanxiang']['quest'] != QUEST
                or req['params'] or d.store.state.travel['pending'] or d.store.state.powers[0][0] <= 0
                or world.talking != actor or not point
                or (point['instance_id'],point['template_id']) != expected):
            return [build_npc_function_response(actor,function,error=-1)]
        following = step+(1 if function == TANG else 2) if function in (TANG,SHEN) else step+1
        self.advance(following)
        return [build_npc_function_response(actor,function,error=0),build_npc_leave_talk(actor),
                *self.panel_packets(),*self.hint()]

    def poll(self):
        d,step = self.d,self.step
        if (not d.active() or d.store.state.travel['pending']
                or d.store.state.story_opening['wanxiang']['quest'] != QUEST):
            return []
        if step == DONE:
            return d.c.instances._leave(f'wanxiang-strategy:{d.instance}'.encode())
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
            return [*self.panel_packets(),*(self.hint() if self.step != DONE else [])]
        if step in (ARRIVE,ASSEMBLE):
            target = STAGE['areas']['300004' if step == ARRIVE else '300005']
            if sample and within(target,sample[0]):
                self.advance()
                return self.panel_packets()
        if step == GREETING:
            return self.begin_lines(GREETING_LINES,{})
        if step == BACKGROUND:
            return self.begin_lines(BACKGROUND_LINES,{})
        if step == VIDEO and not self.video_opened:
            self.video_opened = True
            # 原网页视频没有已验证的结束请求；原孔清瑟末级菜单作为离线继续确认。
            return [self.cue(799702),self.cue(793005),*self.panel_packets(),*self.hint()]
        if step == DISCUSSION_INTRO:
            # 90004从原孔清瑟4号坐标出发；此绑定为离线调度，原点与速度保留。
            return self.begin_lines(((0,799762,0),(0,847001,0)),{799762:{4:90004}})
        if step == BOTH:
            self.advance(DEBATE)
            return self.panel_packets()
        if step == DEBATE:
            return self.begin_lines(DEBATE_LINES,{})
        if step == FINALE:
            return self.begin_lines(FINALE_LINES,{})
        return []

    def leave(self):
        self.lines.clear()
        self.next_line = 0
        self.walks.clear()
        self.video_opened = False
        return [self.cue(847053),self.cue(789308)]
