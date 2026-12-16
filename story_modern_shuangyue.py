"""双月逢燕原同行演出。未恢复服务端完成条件，末段保持任务锁。"""
from copy import deepcopy
import json
from math import dist
from pathlib import Path

from native_system_chat import build_system_chat
from npc_protocol import build_npc_leave
from story_dialogue import SceneTracks, WaveDialogue
from identity_fishing_regions import contains_row

MAP, PLANE, QUEST, EVENT = 12314, 515314, 27203, 12011
INTRO, MEET, APPROACH, GREETING, ESCORT, FAREWELL, DEPART, COUNTDOWN, AWAIT_SOURCE = range(9)
DONE = 9  # 保留完成值；原成功条件未恢复，组件没有写入此值的路径。
SLOT = 2515
FUNCTIONS = ()
DATA = json.loads((Path(__file__).parent/"static/modern_shuangyue/scene.json").read_text("utf8"))
SOURCE = json.loads((Path(__file__).parent/"static/modern_shuangyue/source.json").read_text("utf8"))
STAGE = DATA["stage"]


def yell(chat):
    return float(SOURCE["chats"][str(chat)]["attributes"]["PopTime"])


GREETING_LINES = ((0,81449,0), (2.1,13134,0), (yell(18238),13140,SLOT),
                  (5.6,13143,0), (0,187154,0))
ESCORT_LINES = ((yell(18239),187069,SLOT), (9.4,187072,0), (yell(18240),187075,SLOT),
    (7,187078,0), (yell(18241),187081,SLOT), (7,187084,0), (yell(18242),187087,SLOT),
    (3.6,187090,0), (11.4,187093,0), (yell(18243),187096,SLOT), (4.6,187099,0),
    (yell(18244),187102,SLOT), (2.5,187105,0), (yell(18245),187108,SLOT), (4.9,187111,0))
FAREWELL_LINES = ((0,187113,0), (yell(18246),187116,SLOT), (2,187122,0))


def reentry(step):
    """物理坐标；初入场缺失的Z由调用方实时采样，不能使用零高度兜底。"""
    if step <= MEET:
        return dict(x=257819, y=236633, layer=0)
    if step <= GREETING:
        point = STAGE["tracks"]["90002"][0 if step == APPROACH else -1]
    elif step == ESCORT:
        point = STAGE["tracks"]["90003"][0]
    else:
        point = STAGE["tracks"]["90003"][-1]
    return dict(zip(("x", "y", "z", "layer"), point[:4]))


class ModernShuangyue(WaveDialogue):
    def __init__(self, dungeon, spec):
        super().__init__(dungeon, spec, (), stage=STAGE)
        self.segment = 0
        self.track = self.track_started = None
        self.route_done = self.escort_spoken = False
        self.escort_started = False
        world = dungeon.c.npcs
        point = world.points[str(SLOT)]
        if self.step >= COUNTDOWN:
            self._hide()
        elif self.step >= APPROACH:
            position = reentry(self.step)
            point.update(x=position["x"], y=position["y"], layer=position["layer"])
            point["position"] = {k:position[k] for k in ("x", "y", "z")}

    @property
    def step(self):
        return self.d.store.state.story_opening["modern"]["bits"]

    def advance(self):
        if self.step >= AWAIT_SOURCE:
            raise ValueError("事件12011原完成条件未恢复，禁止写入完成进度")
        state = deepcopy(self.d.store.state)
        state.story_opening["modern"]["bits"] += 1
        self.d.store._commit(state)
        self.next_line = 0
        self.d.c.npcs.talking = None
        self.segment = 0
        self.track = self.track_started = None
        self.route_done = False

    def panel_packets(self):
        section = 1 if self.step < ESCORT else 2
        counts = [int(self.step >= ESCORT), int(self.step >= AWAIT_SOURCE)]+[0]*30
        previous, self.panel = self.panel, section
        return self._panel_packets(section, previous, counts)

    def hint(self):
        message = ("前往双月桥上层，与燕南飞会面。" if self.step < ESCORT else
                   "与燕南飞同行；每段到达后，请跟上他再继续过桥。" if self.step == ESCORT else
                   "暂别燕南飞。" if self.step < AWAIT_SOURCE else
                   "同行演出已结束；原事件成功条件尚未恢复，任务保持锁定。")
        return [build_system_chat("【双月逢燕】"+message, server_time=int(self.d.store.wall_clock()))]

    def start(self):
        return [*self.panel_packets(), *self.hint()]

    def _near(self, point, radius=1000):
        sample = self.d._sample()
        return (sample is not None and sample[0][3] == point[3]
                and dist(sample[0][:2], point[:2]) <= radius)

    def _move(self, path, *, follow=False):
        route = STAGE["tracks"][str(path)]
        if self.route_done:
            return []
        if self.track is None:
            if follow and not self._near(route[self.segment]):
                return []
            self.track = SceneTracks(self.d, {str(SLOT):route[self.segment:self.segment+2]})
            self.track_started = self.d.clock()
        elapsed = self.d.clock()-self.track_started
        packets = self.track.poll(elapsed)
        if elapsed >= self.track.times[str(SLOT)][-1]:
            self.segment += 1
            self.track = self.track_started = None
            self.route_done = self.segment == len(route)-1
        return packets

    def _hide(self):
        world = self.d.c.npcs
        point = world.points.pop(str(SLOT))
        actor = point["actor"]
        world.by_actor.pop(actor)
        if actor in world.visible:
            world.visible.remove(actor)
            return [build_npc_leave(actor)]
        return []

    def poll(self):
        d, step = self.d, self.step
        if (not d.active() or d.store.state.travel["pending"] or
                d.store.state.story_opening["modern"]["quest"] != QUEST or
                d.context["map_id"] != MAP or d.context["plane_id"] != PLANE or
                d.c.npcs.map_id != MAP or d.store.state.powers[0][0] <= 0):
            return []
        if step == AWAIT_SOURCE:
            return []
        if step == ESCORT:
            route = STAGE["tracks"]["90003"]
            if not self.escort_started:
                if not self._near(route[0]):
                    return []
                packets = self.begin_lines(ESCORT_LINES, {})
                if not self.next_line:
                    return packets
                self.escort_started = True
            else:
                packets = []
            packets += self._move(90003, follow=True)
            point = d.c.npcs.points[str(SLOT)]
            if not self.escort_spoken and self._near((point["x"],point["y"],0,point["layer"])):
                due = self.play_due()
                if due is None:
                    self.escort_spoken = True
                else:
                    packets += due
            if self.route_done and self.escort_spoken and self._near(route[-1]):
                self.advance()
                packets += self.panel_packets()
            return packets
        if self.next_line:
            deadline = self.next_line
            packets = self.play_due()
            if packets is not None:
                return packets
            # 父类会清零计时点；提交成功前保留它，写盘失败时直接重试。
            self.next_line = deadline
            self.advance()
            self.next_line = 0
            return [*self.panel_packets(), *self.hint()]
        if step == INTRO:
            return self.begin_lines(((5,13114,0),), {})
        if step == MEET:
            sample = d._sample()
            area = STAGE["areas"]["300004"]
            if sample and sample[0][3] == area["layer"] and contains_row(area, sample[0][:3]):
                self.advance()
                return self.panel_packets()
        if step == APPROACH:
            packets = self._move(90002)
            if self.route_done:
                self.advance()
            return packets
        if step == GREETING:
            return self.begin_lines(GREETING_LINES, {})
        if step == FAREWELL:
            return self.begin_lines(FAREWELL_LINES, {})
        if step == DEPART:
            packets = self._move(90004)
            if self.route_done:
                self.advance()
                packets += self._hide()
            return packets
        if step == COUNTDOWN:
            return self.begin_lines(((4,187163,0),), {})
        return []

    def leave(self):
        # 离场提交成功后场景统一重置；提案失败时继续保留当前演出。
        return [self.cue(13123)]
