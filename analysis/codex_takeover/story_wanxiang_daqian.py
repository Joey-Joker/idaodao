"""第62回《大千画境》：东君台抉择、开宗入世与曲无忆告别。"""
from copy import deepcopy
import json
from pathlib import Path

from native_system_chat import build_system_chat
from npc_protocol import build_npc_function_response, build_npc_leave_talk
from story_dialogue import WaveDialogue
from story_tianlei_dream import within

MAP, QUEST, EVENT = 521730, 17208, 18758
ARRIVE, BRIEFING, CHOICE, CINEMATIC, AFTERMATH, ADDRESS, QUESTION, FAREWELL, DONE = range(9)
ENTER_WORLD, CONTINUE = 1014045601, 1014045901
FUNCTIONS = (ENTER_WORLD, CONTINUE)
DATA = json.loads((Path(__file__).parent/'static/wanxiang_62/daqian_scene.json').read_text('utf8'))
STAGE = DATA['stage']
BRIEFING_LINES = ((0,788745,0),(5,693763,4),(4,693767,0),(3.5,693931,4),
                  (0,799457,0),(7.5,799464,0),(7.5,799467,4),(3,799471,0),
                  (5.5,799475,5),(12,799479,4),(9,799483,4),(5,799487,5),(0,789349,0))
ADDRESS_LINES = ((0,799503,0),(0,799508,0),(0,799516,0),(6,799520,6),
                 (0,799523,0),(3,799526,0),(0,799666,0),(12,799533,6),
                 (0,799670,0),(14,799538,6),(0,799673,0),(3,799542,0),
                 (4,799545,6),(0,799549,0))


class WanxiangDaqian(WaveDialogue):
    def __init__(self, dungeon, spec):
        super().__init__(dungeon, spec, (), stage=STAGE)
        visible = {4:(ARRIVE,BRIEFING),5:(ARRIVE,BRIEFING,CHOICE),8:(CHOICE,),
                   6:(AFTERMATH,ADDRESS),7:(AFTERMATH,ADDRESS,QUESTION,FAREWELL)}
        for slot, steps in visible.items():
            dungeon.c.npcs.points[str(slot)]['wanxiang_steps'] = steps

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
        section = 1 if self.step <= BRIEFING else 2 if self.step <= CINEMATIC else 3 if self.step <= ADDRESS else 4
        counts = [int(self.step >= x) for x in (CHOICE,AFTERMATH,QUESTION,DONE)]+[0]*28
        previous, self.panel = self.panel, section
        return self._panel_packets(section, previous, counts)

    def hint(self):
        text = ('前往东君台，与裴瑜交谈。' if self.step <= BRIEFING else
                '与裴瑜交谈，决定万象的命运。' if self.step == CHOICE else
                '与曲无忆施展《武库遗录》与《万象丹青》。' if self.step == CINEMATIC else
                '辽军已退，前往裴瑜处。' if self.step <= ADDRESS else
                '与曲无忆交谈，询问她的看法。')
        return [build_system_chat('【大千画境】'+text,server_time=int(self.d.store.wall_clock()))]

    def start(self):
        if self.step == DONE:
            return []
        weather = (799508,799516) if self.step >= AFTERMATH else (789240,797697)
        cleanup = self.leave() if self.step == CINEMATIC else []
        return [*cleanup,*self.panel_packets(),self.cue(789235),*(self.cue(c) for c in weather),*self.hint()]

    def cinematic_callbacks(self):
        return DATA['cinematic']['body_callbacks'][str(self.d.c.profile['_role_gender'])]

    def choose(self, req):
        d, world = self.d, self.d.c.npcs
        actor, function = req['npc'], req['function_id']
        expected = {ENTER_WORLD:(CHOICE,8,10140456),CONTINUE:(QUESTION,7,10140459)}.get(function)
        point = world.interaction_point(actor)
        if (expected is None or self.step != expected[0] or self.next_line or not d.active()
                or d.store.state.story_opening['wanxiang']['quest'] != QUEST or req['params']
                or d.store.state.travel['pending'] or d.store.state.powers[0][0] <= 0
                or world.talking != actor or not point
                or (point['instance_id'],point['template_id']) != expected[1:]):
            return [build_npc_function_response(actor,function,error=-1)]
        self.advance()
        return [build_npc_function_response(actor,function,error=0),build_npc_leave_talk(actor),
                *self.panel_packets(),*self.hint()]

    def poll(self):
        d, step = self.d, self.step
        if not d.active() or d.store.state.travel['pending'] or d.store.state.story_opening['wanxiang']['quest'] != QUEST:
            return []
        if step == DONE:
            return d.c.instances._leave(f'wanxiang-daqian:{d.instance}'.encode())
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
        if step in (ARRIVE,AFTERMATH):
            area = STAGE['areas']['300004' if step == ARRIVE else '300005']
            if sample and within(area,sample[0]):
                self.advance()
                return self.panel_packets()
        if step == BRIEFING:
            return self.begin_lines(BRIEFING_LINES,{789349:{4:90005}})
        if step == CINEMATIC:
            prepare,play,finish = self.cinematic_callbacks()
            # 原底层时间轴尚未还原；离线调度依据和动作时长保存在 scene 的 cinematic 中。
            return self.begin_lines(((0,762687,0),(0,prepare,0),(0,762609,0),
                                     (DATA['cinematic']['duration'],play,0),(0,finish,0),
                                     (0,762640,0),(0,762655,0),(0,763091,0)),{})
        if step == ADDRESS:
            return self.begin_lines(ADDRESS_LINES,{799549:{6:90004}})
        if step == FAREWELL:
            return self.begin_lines(((5,799638,0),),{})
        return []

    def leave(self):
        finish = [self.cue(self.cinematic_callbacks()[2])] if self.step == CINEMATIC else []
        self.lines.clear()
        self.next_line = 0
        self.walks.clear()
        return [*finish,*(self.cue(c) for c in (762640,762655,763091,789308))]
