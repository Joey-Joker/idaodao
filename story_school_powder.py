"""从龙见闻 18597，长相思·幽夜照影来。"""
from random import choice

import entity_protocol as wire
from npc_protocol import build_npc_function_response, build_npc_leave_talk
from story_collection import StoryObject
from story_school_scenes import SchoolScene


# planes_517298/EntityPointConfig 与 EntityTable_20。原面板指定玄青盒为 40005。
BOXES = (
    StoryObject(40003, 2420060, '玉粉', (76905, 262001, 54319), 182, 900202, 3000, 20),
    StoryObject(40004, 2420061, '玉粉', (76905, 261872, 54319), 182, 900202, 3000, 20),
    StoryObject(40005, 2420062, '玉粉', (76906, 262144, 54319), 182, 900202, 3000, 20),
    StoryObject(40006, 2420064, '玉粉', (76907, 262412, 54319), 182, 900202, 3000, 20),
    StoryObject(40007, 2420065, '玉粉', (76907, 262278, 54319), 182, 900202, 3000, 20),
)
WRONG = {
    40003: (686942, 686945, 686948, 686951),
    40004: (686956, 686959, 686962, 686965),
    40006: (686970, 686973, 686976, 686979),
    40007: (686984, 686987, 686990, 686993),
}
# 原菜单叶节点对应的面板进度、场内实例和模板。
ANSWERS = {240096802: (1, 5, 2400968), 240097201: (3, 7, 2400972), 240096900: (6, 2, 2400969)}

# Common_138038287 与 AIChatTable 2408323、2408242–2408263。
RETURN = ((4, 692027, 0), (3, 692029, 7), (4, 692031, 0))
LISTEN = ((4, 686906, 0), (2, 686909, 3), (8, 686912, 2), (7, 686915, 0),
          (4, 686918, 2), (8, 686921, 3), (7, 687167, 0), (7, 686924, 2))
STORY = ((6, 687001, 0), (12, 687004, 3), (12, 687007, 2), (4, 687011, 0),
         (8, 687014, 2), (2, 687017, 3), (6, 687020, 0), (2, 687023, 3),
         (3, 687026, 0), (2, 687029, 3), (0, 687040, 0), (3, 687045, 4),
         (0, 687048, 0), (4, 687052, 3), (6, 687055, 4), (2, 687058, 3),
         (18, 687061, 4), (5, 687064, 2), (7, 687067, 4), (16, 687070, 4),
         (2, 687073, 2), (5, 687076, 4), (10, 687079, 4), (7, 687082, 4))


def handle(instances, req):
    scene, world = instances.school_scene, instances.npcs
    actor, fn = req['npc'], req['function_id']
    reject = [build_npc_function_response(actor, fn, error=-1)]
    if (not isinstance(scene, Powder) or scene.spec.event != 18597 or not scene.active()
            or req['params'] or world.talking != actor or scene.answered or scene.speaking):
        return reject
    point = world.interaction_point(actor)
    if (not point or ANSWERS.get(fn) != (scene.step, point['instance_id'], point['template_id'])
            or scene.step == 3 and not scene.reached_qin):
        return reject
    scene.answered = True
    world.talking = None
    return [build_npc_function_response(actor, fn, error=0), build_npc_leave_talk(actor)]


class Powder(SchoolScene):
    panel_slots = (2, 3, 4, 5, 6, 7, 8, 9)

    def start(self):
        self.boxes = {}
        self.answered = self.reached_qin = False
        return [*super().start(), self.cue(690761), self.cue(687110)]

    def active(self):
        d = self.d
        return (d.c.instances.school_scene is self and d.active() and d.c.npcs.map_id == 13898
                and (d.context['map_id'], d.context['plane_id'], d.context['phase']) == (13898, 517298, 'active')
                and not d.store.state.travel['pending'] and d.store.state.powers[0][0] > 0)

    @property
    def collection_object(self):
        return self.boxes[self.entity.actor][0]

    def activate(self, selected):
        rid = next((r for r in selected if r in self.boxes), None)
        if rid is None:
            return None
        if (self.step != 2 or not self.active() or selected != (rid,)
                or self.finish_at is not None and self.entity.actor != rid):
            return [wire.build_activate_notify(rid, self.d.mall.actor, -1)]
        self.entity = self.boxes[rid][1]
        return super().activate(selected)

    def remove_boxes(self):
        packets = [wire.build_leave(rid) for rid in self.boxes]
        self.boxes.clear()
        self.entity = None
        return packets

    def collect(self):
        if not self.boxes:
            for obj in BOXES:
                entity = self.create_entity(obj)
                self.boxes[entity.actor] = obj, entity
            return [wire.build_enter(entity) for _, entity in self.boxes.values()]
        if self.finish_at is None:
            return []
        d = self.d
        if d.c.movement.moving or not self.near():
            return self.cancel()
        if d.clock() < self.finish_at:
            return []
        rid, obj = self.entity.actor, self.collection_object
        self.finish_at = self.entity = None
        packets = [wire.build_collect_phase(obj.skill, d.mall.actor, rid, 0x400),
                   wire.build_activate_notify(rid, d.mall.actor, 0)]
        if obj.instance != 40005:
            return [*packets, self.cue(choice(WRONG[obj.instance]))]
        self.advance()
        return [*packets, *self.remove_boxes(), self.cue(686864)]

    def tick(self, world):
        if not self.active():
            return self.cancel()
        if self.step == 0 and self.at(world, 5, 74817, 283455, 300):  # 300002
            self.advance()
            return [self.cue(687155)]
        if self.step == 1 and (self.answered or self.speaking):
            self.answered = False
            return self.speak(world, ((4, 687164, 0),))
        if self.step == 2:
            return self.collect()
        if self.step == 3:
            # 300004 与秦拭雪相距 440，先记录抵达，再走到实例 7 对话。
            if not self.reached_qin and self.at(world, 7, 81385, 285248, 150):
                self.reached_qin = True
                return [self.hint('上前与秦拭雪交谈。')]
            if (self.answered or self.speaking) and self.at(world, 7, 81372, 285688, 600):
                self.answered = False
                packets = self.speak(world, RETURN)
                if self.step == 4:
                    packets.append(self.cue(687149))
                return packets
        if self.step == 4 and self.at(world, 2, 70784, 284927, 150):  # 300003
            self.advance()
            return [self.cue(687152)]
        if self.step == 6 and self.answered:
            self.answered = False
            self.advance()
        if self.step in (5, 7) and self.at(world, 2, 70537, 285085, 600):
            if world.points['3']['actor'] in world.visible and (self.step == 5 or world.points['4']['actor'] in world.visible):
                return self.speak(world, LISTEN if self.step == 5 else STORY)
        return []

    def leave(self):
        return [*self.cancel(), *self.remove_boxes(), *super().leave()]
