"""普通门派见闻的私有场景。场内目标独立推进，只有成功才写入公共剧情。"""
from copy import deepcopy
import math
from types import SimpleNamespace

from native_school_events import ENTRIES, advance as settle_plot
from native_purchase_store import PurchaseError, transaction_lock
from native_system_chat import build_system_chat
from story_collection import CollectingDialogue, StoryObject
from story_dialogue import SceneTracks

# MonsterPointConfig 的实例、模板、人物、外观、三维位置和朝向。
POINTS = {
    18530: ((5, 20130251, '灵境', 20000536, 181887, 232622, 65538, 180),),
    18531: ((2, 20130255, '鉴性', 20000524, 119005, 178256, 56718, 180),
            (13, 20130257, '鉴心', 20000523, 118877, 177449, 56718, 90),
            (14, 20130243, '小猫', 80000157, 119012, 177906, 56718, 180)),
    18532: ((2, 20130258, '灵苦', 20000803, 154371, 161413, 61084, 170),
            (3, 20130258, '灵苦', 20000803, 100762, 169308, 53996, 270)),
    18596: ((2, 2400964, '夏独艳', 161000074, 136449, 354419, 65235, 193),
            (3, 2400965, '从龙·天', 161000066, 137396, 355275, 64960, 213)),
    18597: ((2, 2400969, '夏独艳', 161000074, 70537, 285085, 57222, 357),
            (3, 2400967, '秦拭雪', 160012146, 70781, 285221, 57222, 234),
            (4, 2400970, '从龙·玄', 161000061, 71317, 285071, 57222, 177),
            (5, 2400968, '李青琅', 161000051, 76002, 264472, 53999, 89),
            (6, 2400967, '秦拭雪', 160012146, 74837, 281600, 57216, 90),
            (7, 2400972, '秦拭雪', 160012146, 81372, 285688, 57260, 270)),
    18598: ((2, 2400971, '从龙·玄', 161000062, 21557, 341849, 85972, 302),
            (3, 2400971, '从龙·玄', 161000062, 63232, 267434, 53999, 76)),
}


def add_scene_points(catalog, event, map_id):
    manifest, _ = catalog.setdefault(map_id, (dict(map_id=map_id, npcs=[], definitions={}), dict(npcs={})))
    for slot, template, name, avatar, x, y, z, heading in POINTS[event]:
        level = 70 if template == 20130243 else 20 if template >= 20130000 else 120
        manifest['definitions'][str(template)] = dict(id=template, name=name, type=1, level=level,
                                                       avatar_id=avatar, selectable=1)
        manifest['npcs'].append(dict(instance_id=slot, template_id=template, layer=0,
            position=dict(x=x, y=y, z=z), heading=math.radians(heading), fixed_height=True))


def start(dungeon, event):
    if event == 18597:
        from story_school_powder import Powder as controller
    else:
        controller = {18530: Walk, 18531: Cooking, 18532: Flight, 18596: Wine, 18598: Flight}[event]
    scene = controller(dungeon, SimpleNamespace(event=event))
    dungeon.school_event = dungeon.c.instances.school_scene = scene
    return scene.start()


class SchoolScene(CollectingDialogue):
    countdown = None

    def __init__(self, dungeon, spec):
        super().__init__(dungeon, spec)
        self.panel_step = None
        self.progress = 0
        self.return_at = None
        self.speaking = False
        self.retry_at = 0
        self.save_notice = None

    @property
    def step(self):
        return self.progress

    def advance(self):
        self.progress += 1
        self.d.c.npcs.talking = None

    def hint(self, message):
        return build_system_chat(message, server_time=int(self.d.store.wall_clock()))

    def start(self):
        return self._sync_panel()

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.return_at is not None:
            if d.clock() < self.return_at:
                return []
            return d.c.instances._leave(b'school-event')
        if d.store.state.powers[0][0] <= 0:
            return self.cancel()
        if d.clock() < self.retry_at:
            return []
        packets = []
        try:
            if self.step < len(self.panel_slots):
                packets = self.tick(d.c.npcs)
            if self.step == len(self.panel_slots):
                entry = next(e for e in ENTRIES.values() if e['plane'] == d.context['plane_id'])
                with transaction_lock(d.store):
                    packets.extend(settle_plot(d.c.instances, entry))
        except (OSError, PurchaseError) as error:
            self.retry_at = d.clock() + 5
            notice = str(error) if isinstance(error, PurchaseError) else '门派见闻保存失败，五秒后自动重试。'
            if notice != self.save_notice:
                self.save_notice = notice
                d.c.instances.emit('school_event_save_failed', event_id=self.spec.event, reason=str(error))
                packets.append(self.hint(notice))
            return packets
        self.save_notice = None
        if self.step == len(self.panel_slots):
            self.return_at = d.clock()
            if self.countdown:
                self.return_at += 5
                packets.append(self.cue(self.countdown))
        return [*packets, *self._sync_panel()]

    def at(self, world, slot, x, y, radius):
        sample = world._refresh_native_position()
        if not sample or sample['position'][3] or world.points[str(slot)]['actor'] not in world.visible:
            return False
        px, py, _ = sample['physical_position']
        return (px-x)**2 + (py-y)**2 <= radius**2

    def speak(self, world, script):
        # 回调按原 Lua 顺序，时长来自玩家自述和 AIChatTable 的 PopTime。
        if not self.speaking:
            self.speaking = True
            return self.dialogue([(delay, [self.cue(number, world.points[str(slot)]['actor'] if slot else 0)])
                                  for delay, number, slot in script])
        due = self.play_due()
        if due is not None:
            return due
        self.advance()
        self.speaking = False
        return []

    def leave(self):
        cleanup = {18530: 648909, 18531: 648909, 18532: 648909, 18596: 672411, 18597: 692011, 18598: 692013}
        return [*super().leave(), self.cue(cleanup[self.spec.event])]


class Walk(SchoolScene):
    panel_slots = (3, 2)
    countdown = 649303
    script = ((10.5, 649242, 5), (14, 649310, 5), (3, 649245, 0), (16, 649279, 5),
              (3, 649285, 0), (19, 649283, 5), (2, 649288, 0), (10.5, 649291, 5),
              (13, 649294, 0), (17, 649297, 5), (13, 649300, 0))

    def start(self):
        route = ((181888, 232623, 65538), (183111, 232632, 65538), (183112, 232638, 65538),
                 (184274, 232634, 65538), (184280, 232624, 65538), (185597, 232617, 65547))
        self.tracks = SceneTracks(self.d, {'5': [(*xyz, 0, 35, 2 if i == 0 else 0, False)
                                                for i, xyz in enumerate(route)]})
        self.elapsed = 0
        return [*super().start(), self.cue(649128), self.cue(649137)]

    def tick(self, world):
        now = self.d.clock()
        if self.step == 0:
            if not self.at(world, 5, 181675, 232617, 300):
                return []
            self.advance()
            self.last = now
            return self.dialogue([(delay, [self.cue(number, world.points['5']['actor'] if slot else 0)])
                                  for delay, number, slot in self.script])
        delta, self.last = now - self.last, now
        point = world.points['5']
        if not self.at(world, 5, point['x'], point['y'], 600):
            return []
        self.elapsed += delta
        packets = self.tracks.poll(self.elapsed)
        due = self.play_due()
        if due is not None:
            return [*packets, *due]
        if self.elapsed >= self.tracks.times['5'][-1] and world.interaction_point(point['actor']):
            self.advance()
        return packets


class Cooking(SchoolScene):
    panel_slots = (2,)
    countdown = 649305
    script = ((5, 649241, 2), (16.5, 649245, 13), (11, 649249, 13), (6, 649257, 2),
              (13, 649261, 13), (5, 649309, 2), (7, 649265, 13), (4, 649273, 0),
              (2, 649276, 2), (2.5, 649280, 13), (4, 649284, 0))

    def start(self):
        return [*super().start(), self.cue(649128), self.cue(649137),
                self.hint('前往斋堂，听鉴性和鉴心讨论罗汉斋的做法。')]

    def tick(self, world):
        if not self.at(world, 2, 119012, 177906, 600) or world.points['13']['actor'] not in world.visible:
            return []
        return self.speak(world, self.script)


class Wine(SchoolScene):
    panel_slots = (1, 3, 4)
    objects = {1: StoryObject(40002, 2420059, '秦酒', (135989, 354571, 65366), 208, 900202, 3000, 20)}
    opening = ((10, 686428, 2), (3, 672397, 0))
    closing = ((18, 686488, 3), (4, 686645, 0), (5, 686532, 2), (5, 686648, 3), (13, 686651, 0),
               (15, 686654, 3), (7, 686657, 0), (13, 686660, 3), (2, 686663, 0), (14, 686666, 3),
               (12, 686700, 3), (5, 686669, 0), (7, 686672, 3), (3, 686675, 0), (16, 686678, 3),
               (13, 686683, 3))

    def start(self):
        return [*super().start(), self.hint('前往墓前，听夏独艳讲述两位师兄的往事。')]

    def collection_finished(self, step):
        return [self.hint('听从龙·天讲述当年之事。')]

    def tick(self, world):
        if self.step == 1:
            return self.collect()
        if self.step == 0:
            return self.speak(world, self.opening) if self.at(world, 2, 136449, 354419, 600) else []
        if self.at(world, 3, 136449, 354419, 1200) and world.points['2']['actor'] in world.visible:
            return self.speak(world, self.closing)
        return []


class Flight(SchoolScene):
    def advance(self):
        if self.step == (1 if self.shaolin else 0):
            draft = deepcopy(self.d.store.state)
            draft.travel['instance']['school_flight'] = 1
            self.d.store._commit(draft)
        super().advance()

    def start(self):
        self.shaolin = self.spec.event == 18532
        if self.shaolin:
            self.panel_slots = (3, 4, 5, 6, 7)
            self.countdown = 651653
            self.lesson = ((3, 651701, 0), (3.5, 651704, 2), (3, 651707, 0), (3, 651710, 2),
                           (5, 651713, 0), (9, 651716, 2), (2, 651719, 0), (14, 651722, 2),
                           (2, 651725, 0), (2, 651728, 2), (3, 651733, 2))
            self.report = ((3, 651634, 0), (5, 651637, 3), (2, 651642, 0),
                           (7, 651645, 3), (2, 651648, 0))
            self.destination = (100764, 169140)
            return [*super().start(), self.cue(651430), self.cue(651435)]
        self.panel_slots = (4, 5, 6)
        self.lesson = ((6, 686428, 2), (5, 692025, 0), (5, 686726, 2), (18, 686729, 2), (3, 686732, 0),
                       (12, 686735, 2), (5, 686738, 0), (9, 686741, 2), (4, 686744, 0), (4, 686747, 2),
                       (3, 686753, 0), (0, 318916, 0), (6, 686757, 2))
        self.report = ((5, 651634, 0), (8, 651637, 3))
        self.destination = (63502, 267912)
        return [*super().start(), self.hint('到擒龙岩听玄师姐讲解轻功口诀。')]

    def tick(self, world):
        d = self.d
        training = 2 if self.shaolin else 1
        if self.shaolin and self.step == 0:
            if self.at(world, 2, 154637, 161417, 600):
                self.advance()
            return []
        if self.step < training:
            if not self.at(world, 2, *((154637, 161417) if self.shaolin else (21557, 341849)), 600):
                return []
            packets = self.speak(world, self.lesson)
            if self.step == training:
                profile, _ = d.c.prepare_identity_profile(d.store.state)
                packets.extend(d.c.sync_shenbing_profile(profile))
                packets.append(self.hint('临时领悟我意凌云。先御风起跳，再依次施展四段大轻功。'))
            return packets
        if self.step == training:
            if d.context['school_flight'] == 2:
                self.advance()
            return []
        if not self.at(world, 3, *self.destination, 300):
            return []
        if self.shaolin and self.step == 3:
            self.advance()
            return []
        return self.speak(world, self.report)
