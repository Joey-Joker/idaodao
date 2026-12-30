"""第63回《金光云海》：原疗伤、观云和取图的最小离线调度。"""
from copy import deepcopy
import json
from math import radians
from pathlib import Path
from uuid import uuid4

import entity_protocol as wire
from native_system_chat import build_system_chat
from npc_protocol import build_npc_function_response, build_npc_leave_talk
from story_collection import CollectingDialogue, StoryObject
from story_dialogue import WaveDialogue
from story_tianlei_dream import within

MAP, QUEST, EVENT = 260810, 64016, 27005
ARRIVE, GREETING, HEAL, RECOVER, TEMPLE, PROMISE, PLATFORM, CLOUDS, CERTIFY, TAKE, VISION, FAREWELL, DONE = range(13)
CONTINUE = 1015013102
FUNCTIONS = (CONTINUE,)
DATA = json.loads((Path(__file__).parent/'static/wanxiang_63/cloudsea_scene.json').read_text('utf8'))
STAGE = DATA['stage']
GREETING_LINES = ((0,848129,0),(0,848746,0),(2,846678,5),(2,848132,0),(5,846680,5),
    (0,848749,0),(11,846682,5),(0,848757,0),(3,846684,7),(4,848148,5),
    (2,848150,7),(2,848154,0),(2,848156,5),(0,848752,0),(0,847157,0))
RECOVER_LINES = ((0,847017,0),(0,848774,0),(3,848165,8),(0,848783,0),(5,848168,8),
    (0,848384,0),(0,848786,0))
PROMISE_LINES = ((0,848399,0),(0,848797,0),(9,846697,12),(5,848634,12),
    (0,848800,0),(4,846702,0),(2,848638,12),(0,848808,0),(2,846705,13),
    (0,848829,12),(10,846708,12),(1,848416,13),(0,848803,0))
CLOUDS_LINES = ((0,848765,0),(3,848449,0),(0,848768,0),(0,848847,0))
VISION_LINES = ((0,848861,0),(0,849454,0),(0,849451,0))
FAREWELL_LINES = ((0,849444,0),(2,849460,0),(2,848495,14),(3,848498,0),
    (5,848500,0),(0,849436,0),(0,848502,0))
LINES = {GREETING:GREETING_LINES, RECOVER:RECOVER_LINES, PROMISE:PROMISE_LINES,
         CLOUDS:CLOUDS_LINES, VISION:VISION_LINES, FAREWELL:FAREWELL_LINES}


def entry_location(step):
    a = DATA['resources']['transfer']['attributes']
    target = dict(map_id=MAP, x=int(a['PosX']), y=int(a['PosY']), z=int(a['PosZ']),
                  layer=0, direction=radians(int(a['Direction'])))
    if step >= TEMPLE:
        p = STAGE['areas']['300006' if step >= PLATFORM else '300005']
        target.update({k:p[k] for k in ('x','y','z','layer')})
    return target


class WanxiangCloudsea(WaveDialogue, CollectingDialogue):
    def __init__(self, dungeon, spec):
        super().__init__(dungeon, spec, (), stage=STAGE)
        self.objects = dict(zip((HEAL,TAKE),(StoryObject(**o) for o in STAGE['objects']),strict=True))
        self.video_opened = False
        visible = {5:(ARRIVE,GREETING,HEAL),7:(ARRIVE,GREETING,HEAL),
                   8:(RECOVER,),17:(RECOVER,),12:(TEMPLE,PROMISE),13:(TEMPLE,PROMISE),
                   14:(PLATFORM,CLOUDS,CERTIFY,TAKE,VISION,FAREWELL)}
        for slot,steps in visible.items():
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
        boundaries = (HEAL,TEMPLE,PLATFORM,CERTIFY,TAKE,DONE)
        section = next((i for i,b in enumerate(boundaries,1) if self.step < b),6)
        counts = [int(self.step >= b) for b in boundaries]+[0]*26
        previous,self.panel = self.panel,section
        return self._panel_packets(section,previous,counts)

    def hint(self):
        text = ('上前与凌无端交谈。' if self.step <= GREETING else
                '为凌无端运功疗伤。' if self.step == HEAL else
                '与凌无端返回山海楼。' if self.step == RECOVER else
                '与凌无端交谈，听取山海之约。' if self.step <= PROMISE else
                '前往观云石台等候，静观金光云海。' if self.step <= CLOUDS else
                '与凌无端交谈，接下云图之托。' if self.step == CERTIFY else
                '接过凌无端所授云图。' if self.step == TAKE else
                '阅览云图后，关闭画面，与凌无端交谈继续。' if self.step == VISION else
                '向凌无端告别。')
        return [build_system_chat('【金光云海】'+text,server_time=int(self.d.store.wall_clock()))]

    def start(self):
        if self.step == DONE:
            return []
        # 原相机与天气释放回调先清理中断残留，再恢复当前检查点天气。
        return [self.cue(848502),*self.panel_packets(),self.cue(848574),
                self.cue(848402 if self.step >= TEMPLE else 848121),*self.hint()]

    def activate(self, selected):
        d = self.d
        if self.entity is not None and self.entity.actor in selected and (
                self.step not in self.objects or self.next_line
                or d.store.state.story_opening['wanxiang']['quest'] != QUEST
                or not d.context or (d.context['map_id'],d.context['plane_id']) != (MAP,MAP)
                or d.c.npcs.map_id != MAP):
            return [wire.build_activate_notify(self.entity.actor,d.mall.actor,-1)]
        return super().activate(selected)

    def collect(self):
        if self.d.c.movement.moving:
            return self.cancel()
        return super().collect()

    def collection_finished(self, step):
        return [*self.panel_packets(),*self.hint()]

    def choose(self, req):
        d,world = self.d,self.d.c.npcs
        actor,function = req['npc'],req['function_id']
        point = world.interaction_point(actor)
        if (function != CONTINUE or self.step not in (CERTIFY,VISION) or self.next_line
                or self.step == VISION and not self.video_opened or not d.active()
                or d.store.state.story_opening['wanxiang']['quest'] != QUEST or req['params']
                or (d.context['map_id'],d.context['plane_id']) != (MAP,MAP) or world.map_id != MAP
                or d.store.state.travel['pending'] or d.store.state.powers[0][0] <= 0
                or world.talking != actor or not point
                or (point['instance_id'],point['template_id']) != (14,10150131)):
            return [build_npc_function_response(actor,function,error=-1)]
        self.advance()
        return [build_npc_function_response(actor,function,error=0),build_npc_leave_talk(actor),
                *self.panel_packets(),*self.hint()]

    def to_temple(self):
        d = self.d
        target = entry_location(TEMPLE)
        context = deepcopy(d.context)
        context['location'] = dict(target)

        def prepare(state):
            state.story_opening['wanxiang']['bits'] = TEMPLE

        # 原对白“回山海楼”及300005提供落点；转移时机为明确的离线重建。
        packets = d.c.travel.change_instance(target,context,uuid4().hex+uuid4().hex,
            replace_instance=True,prepare_entry=prepare)
        return [*self.leave(),*packets]

    def poll(self):
        d,step = self.d,self.step
        if (not d.active() or d.store.state.travel['pending']
                or d.store.state.story_opening['wanxiang']['quest'] != QUEST
                or (d.context['map_id'],d.context['plane_id']) != (MAP,MAP) or d.c.npcs.map_id != MAP):
            return []
        if step == DONE:
            return d.c.instances._leave(f'wanxiang-cloudsea:{d.instance}'.encode())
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
            if step == RECOVER:
                return self.to_temple()
            if step == VISION:
                self.video_opened = True
                self.next_line = 0
                return self.hint()
            self.advance()
            return [*self.panel_packets(),*(self.hint() if self.step != DONE else [])]
        if step in self.objects:
            return self.collect()
        if step in (ARRIVE,TEMPLE,PLATFORM):
            area = STAGE['areas'][{ARRIVE:'300004',TEMPLE:'300005',PLATFORM:'300006'}[step]]
            if sample and within(area,sample[0]):
                self.advance()
                return self.panel_packets()
        if step in LINES and not (step == VISION and self.video_opened):
            moves = {846684:{7:90004}} if step == GREETING else {}
            return self.begin_lines(LINES[step],moves)
        return []

    def leave(self):
        packets = CollectingDialogue.leave(self)
        self.entity = None
        self.lines.clear()
        self.next_line = 0
        self.walks.clear()
        self.video_opened = False
        return [*packets,self.cue(849436),self.cue(848502)]
