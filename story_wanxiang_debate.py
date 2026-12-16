"""第63回《天下论道》：原沈孤鸿菜单、二楼会客与皇帝论道。"""
from copy import deepcopy
import json
from math import radians
from pathlib import Path
from uuid import uuid4

from native_system_chat import build_system_chat
from npc_protocol import build_npc_function_response, build_npc_leave_talk
from story_dialogue import WaveDialogue
from story_tianlei_dream import within

MAP, QUEST, EVENT = 521743, 17258, 18772
ENTRY_FUNCTION = 1014064300
FUNCTIONS = (ENTRY_FUNCTION,)
ARRIVE, STAIRS, GUEST, GREETING, SEAT, DEBATE, DONE = range(7)
DATA = json.loads((Path(__file__).parent / 'static/wanxiang_63/debate_scene.json').read_text('utf8'))
STAGE = DATA['stage']
STAIRS_LINES = ((4, 799657, 0), (3, 799659, 0))
GREETING_LINES = ((0, 799503, 0), (0, 799516, 0), (0, 799523, 0),
                  (5, 799526, 0), (0, 847068, 0), (5, 799533, 5),
                  (0, 847071, 0), (4, 799678, 0), (0, 847078, 0),
                  (5, 799712, 5), (0, 847004, 0), (0, 847012, 0), (0, 847007, 0))
DEBATE_LINES = ((0, 799762, 0), (0, 847001, 0), (0, 847100, 0), (9, 847023, 26),
                (0, 847104, 0), (5, 847026, 0), (0, 847029, 0), (3, 847061, 0),
                (0, 847032, 0), (0, 847107, 0), (11, 847035, 26), (0, 847126, 0),
                (11, 847038, 26), (0, 847130, 0), (4, 847041, 0), (0, 847113, 0),
                (11, 847044, 26), (0, 847116, 0), (11, 847047, 26),
                (0, 847119, 0), (5, 847050, 0), (0, 847122, 0), (0, 847054, 0))


def enter(instances, req):
    state = instances.mall.store.state
    row = state.story_opening.get('wanxiang')
    actor, function = req['npc'], req['function_id']
    world = instances.npcs
    point = world.interaction_point(actor)
    if (function != ENTRY_FUNCTION or not instances.gameplay or not row or row['quest'] != QUEST
            or row['bits'] == DONE or req['params'] or world.map_id != STAGE['map_id']
            or instances.context or state.travel['pending'] or state.powers[0][0] <= 0
            or world.talking != actor or not point
            or (point['instance_id'], point['template_id']) != (5762, 10140643)):
        return [build_npc_function_response(actor, function, error=-1)]
    guide = STAGE['guide']
    # 原入口组515是进入位面，未引用冲突的TransferId521743。
    target = dict(map_id=MAP, **{k: guide[k] for k in ('x', 'y', 'z', 'layer')},
                  direction=radians(guide['direction']))
    if row['bits']:
        area = STAGE['areas']['300004' if row['bits'] <= GUEST else
                              '300005' if row['bits'] == GREETING else '300006']
        target.update({k: area[k] for k in ('x', 'y', 'z', 'layer')})
    instances.travel.location.update(zip(('x', 'y', 'z', 'layer'), world.position))
    token, context = instances._reservation(MAP, target, uuid4().bytes)
    packets = [build_npc_function_response(actor, function, error=0), build_npc_leave_talk(actor)]
    return instances.travel.change_instance(target, context, token, packets)


class WanxiangDebate(WaveDialogue):
    def __init__(self, dungeon, spec):
        super().__init__(dungeon, spec, (), stage=STAGE)
        dungeon.c.npcs.points['5']['wanxiang_steps'] = (ARRIVE, STAIRS, GUEST, GREETING)
        dungeon.c.npcs.points['26']['wanxiang_steps'] = (SEAT, DEBATE)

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
        section = 1 if self.step <= STAIRS else 2 if self.step <= GREETING else 3
        counts = [int(self.step >= boundary) for boundary in (GUEST, SEAT, DONE)] + [0] * 29
        previous, self.panel = self.panel, section
        return self._panel_packets(section, previous, counts)

    def hint(self):
        text = ('前往二楼雅座，会见贵客。' if self.step <= STAIRS else
                '前往二楼内室，会见贵客。' if self.step <= GREETING else
                '前往二楼座位，与大宋皇帝坐而论道。')
        return [build_system_chat('【天下论道】' + text, server_time=int(self.d.store.wall_clock()))]

    def start(self):
        if self.step == DONE:
            return []
        return [*self.leave(), *self.panel_packets(), self.cue(789235), self.cue(789240),
                self.cue(797697), *self.hint()]

    def poll(self):
        d, step = self.d, self.step
        if (not d.active() or d.store.state.travel['pending']
                or d.store.state.story_opening['wanxiang']['quest'] != QUEST):
            return []
        if step == DONE:
            return d.c.instances._leave(f'wanxiang-debate:{d.instance}'.encode())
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
            return [*self.panel_packets(), *(self.hint() if self.step != DONE else [])]
        if step in (ARRIVE, GUEST, SEAT):
            area = STAGE['areas'][{ARRIVE: '300004', GUEST: '300005', SEAT: '300006'}[step]]
            if sample and within(area, sample[0]):
                self.advance()
                return self.panel_packets()
        if step == STAIRS:
            return self.begin_lines(STAIRS_LINES, {})
        if step == GREETING:
            return self.begin_lines(GREETING_LINES, {799712: {5: 90004}})
        if step == DEBATE:
            return self.begin_lines(DEBATE_LINES, {})
        return []

    def leave(self):
        self.lines.clear()
        self.next_line = 0
        self.walks.clear()
        return [self.cue(code) for code in (847012, 847001, 847032, 847054, 789308)]
