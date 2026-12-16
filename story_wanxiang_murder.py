"""第61回《铁剑之死》：调查三处疑点后与曲无忆核对。"""
from copy import deepcopy

import entity_protocol as wire
from native_system_chat import build_system_chat
from npc_protocol import build_npc_function_response, build_npc_leave_talk
from story_collection import CollectingDialogue, StoryObject
from story_dialogue import WaveDialogue


MAP = 521724
CLUES, QUESTION, DONE = 7, 8, 9
CONTINUE = 1014040403


class WanxiangMurder(WaveDialogue, CollectingDialogue):
    def __init__(self, dungeon, spec):
        from story_wanxiang_main import TASKS

        super().__init__(dungeon, spec, (), stage=TASKS[spec.quest])
        self.clues = {}
        for row in self.stage['clues']:
            obj = StoryObject(**row['object'])
            entity = self.create_entity(obj)
            self.clues[entity.actor] = row, obj, entity
        self.visible = set()
        self.observing = None
        points = dungeon.c.npcs.points
        points['7']['wanxiang_steps'] = (CLUES, QUESTION)
        points['8']['wanxiang_steps'] = range(CLUES)

    @property
    def step(self):
        return self.d.store.state.story_opening['wanxiang']['bits']

    @property
    def collection_object(self):
        return self.clues[self.entity.actor][1]

    def set_step(self, step):
        state = deepcopy(self.d.store.state)
        state.story_opening['wanxiang']['bits'] = step
        if step == DONE:
            state.travel['instance']['phase'] = 'complete'
        self.d.store._commit(state)
        self.next_line = 0
        if step != QUESTION:
            self.d.c.npcs.talking = None

    def panel_packets(self):
        counts = [0] * 32
        counts[0] = min(self.step, CLUES).bit_count()
        counts[1] = int(self.step == DONE)
        section = 1 if self.step < CLUES else 2
        previous, self.panel = self.panel, section
        return self._panel_packets(section, previous, counts)

    def hint(self):
        text = ('调查尸体、痕迹与武器。' if self.step < CLUES
                else '与曲无忆交谈，核对柳如松之死的线索。')
        return [build_system_chat('【铁剑之死】' + text,
                                  server_time=int(self.d.store.wall_clock()))]

    def start(self):
        if self.step == DONE:
            return []
        return [*self.panel_packets(), self.cue(797905), self.cue(797688),
                self.cue(797697), *self.hint()]

    def activate(self, selected):
        rid = next((rid for rid in selected if rid in self.clues), None)
        if rid is None:
            return None
        if (self.step >= CLUES or self.next_line or rid not in self.visible
                or self.step & self.clues[rid][0]['mark']
                or self.finish_at is not None and self.entity.actor != rid):
            return [wire.build_activate_notify(rid, self.d.mall.actor, -1)]
        self.entity = self.clues[rid][2]
        return super().activate(selected)

    def collect(self):
        d = self.d
        if self.finish_at is None:
            remaining = {rid for rid, (row, _, _) in self.clues.items()
                         if not self.step & row['mark']}
            added = remaining - self.visible
            self.visible.update(added)
            return [wire.build_enter(self.clues[rid][2]) for rid in sorted(added)]
        if not self.near() or d.store.state.powers[0][0] <= 0 or d.c.movement.moving:
            return self.cancel()
        if d.clock() < self.finish_at:
            return []
        rid = self.entity.actor
        row, obj, _ = self.clues[rid]
        self.observing = row['mark']
        self.finish_at = self.entity = None
        return [wire.build_collect_phase(obj.skill, d.mall.actor, rid, 0x400),
                wire.build_activate_notify(rid, d.mall.actor, 0),
                *self.begin_lines(((0, 798095, 0), (row['duration'], row['cue'], 0),
                                   (0, 796331, 0)), {})]

    def choose(self, req):
        d = self.d
        actor, function = req['npc'], req['function_id']
        world = d.c.npcs
        point = world.interaction_point(actor)
        if (function != CONTINUE or self.step != QUESTION or self.next_line
                or not d.active() or req['params'] or d.store.state.travel['pending']
                or d.store.state.powers[0][0] <= 0 or world.talking != actor
                or not point or (point['instance_id'], point['template_id']) != (7, 10140404)):
            return [build_npc_function_response(actor, function, error=-1)]
        self.set_step(DONE)
        return [build_npc_function_response(actor, function, error=0),
                build_npc_leave_talk(actor), *self.panel_packets()]

    def poll(self):
        d, step = self.d, self.step
        if d.store.state.travel['pending']:
            return []
        if step == DONE:
            return d.c.instances._leave(f'wanxiang-murder:{d.instance}'.encode())
        if d.store.state.powers[0][0] <= 0:
            return self.cancel()
        if self.next_line:
            packets = self.play_due()
            if packets is not None:
                return packets
            packets = []
            if self.observing is not None:
                self.set_step(step | self.observing)
                rid = next(rid for rid, (row, _, _) in self.clues.items()
                           if row['mark'] == self.observing)
                self.visible.remove(rid)
                packets.append(wire.build_leave(rid))
                self.observing = None
            else:
                self.set_step(QUESTION)
            return [*packets, *self.panel_packets(), *self.hint()]
        if step < CLUES:
            return self.collect()
        if step == CLUES:
            world = d.c.npcs
            if world.interaction_point(world.points['7']['actor']):
                return self.begin_lines(((5, 799250, 0),), {})
        return []

    def leave(self):
        return [*self.cancel(), *(wire.build_leave(rid) for rid in sorted(self.visible)),
                self.cue(796331), self.cue(652744)]
