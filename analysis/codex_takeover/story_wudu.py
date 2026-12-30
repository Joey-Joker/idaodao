import math

from identity_fishing_regions import contains_row
from native_dungeon_packets import build_npc_move, build_npc_stop, build_npc_walk_speed
from native_system_chat import build_system_chat
from story_dialogue import SceneDialogue
from story_places import SIYI, WUDU


# 罗藏山门 300003、四遗堂外 300002 和堂内 300005，均在第0层。
GATE_AREA = dict(shape='AREA_SHAPE_CIRCLE', x=259625, y=58813, radius=300)
SIYI_AREAS = (
    dict(shape='AREA_SHAPE_CIRCLE', x=350586, y=140764, radius=300),
    dict(shape='AREA_SHAPE_CIRCLE', x=351589, y=143914, radius=300),
)


class LuozangGate(SceneDialogue):
    panel_slots = (1,)

    def __init__(self,dungeon):
        super().__init__(dungeon,WUDU)
        self.speaking = False
        self.panel_step = None

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        due = self.play_due()
        if due is not None:
            return due
        panels = []
        if self.speaking:
            self.advance()
            self.speaking = False
            if self.step == WUDU.done:
                panels = self._sync_panel(step=1)
        if self.step == WUDU.done:
            return [*panels, *d.c.instances._leave(b'luozang-gate:'+str(d.instance).encode())]
        world = d.c.npcs
        sister,sweet = (world.points[str(i)]['actor'] for i in (2,3))
        if not {sister,sweet} <= world.visible or d.store.state.powers[0][0] <= 0:
            return []
        if self.step == 0:
            sample = world._refresh_native_position()
            if (not sample or sample['position'][3] != 0
                    or not contains_row(GATE_AREA, sample['physical_position'])):
                return []
            lines = ((2,[(14125,0)]),(2,[(14137,sister)]),(6,[(14141,sweet)]),(2,[(14147,sister)]),
                     (3,[(14154,sister)]),(3,[(14158,0)]),(3,[(14161,sister)]),(3,[(14165,0)]),
                     (2,[(14168,sister)]),(4,[(14350,0),(14177,0),(14187,0),(14184,0)]))
        else:
            lines = ((7,[(14342,0)]),(4,[(14320,0)]),(3,[(14316,0)]),(3,[(14225,0)]),
                     (3,[(14232,0),(14236,sweet)]),(6,[(14242,0),(14248,sister)]),(2,[(14253,sweet)]),
                     (2,[(14257,0)]),(8,[(14260,sweet),(14325,sweet)]),(7,[(14265,0)]),
                     (3,[(14268,sister)]),(2,[(14272,0)]),(2,[(14275,sister)]),(6,[(14279,sweet)]),
                     (2,[(14284,0)]),(5,[(14286,0)]))
        self.speaking = True
        return self.dialogue([(duration,[self.cue(cue,actor) for cue,actor in group]) for duration,group in lines])

    def start(self):
        hint = build_system_chat('【初回罗藏】在五毒山门听两位师姐交谈。',
                                 server_time=int(self.d.store.wall_clock()))
        return [*self._sync_panel(step=0), self.cue(14114), hint]

    def leave(self):
        return [self.cue(14289),self.cue(2099)]


class SiyiHall(SceneDialogue):
    panel_slots = (2, 3)

    def __init__(self,dungeon):
        super().__init__(dungeon,SIYI)
        self.sequence = None
        self.panel_step = None

    def hint(self):
        text = ('跟上前方的中原来客。','到四遗堂前面见教主，旁听两人交谈。')[self.step]
        return build_system_chat('【四遗风骨】'+text,server_time=int(self.d.store.wall_clock()))

    def start(self):
        return [*self._sync_panel(step=0), self.cue(5054), self.hint()]

    def leave(self):
        return [self.cue(2099)]

    def walk(self,slot,destinations):
        # SeqPathPoint 提供物理高度，地面移动包使用本场已采样的坐标倍率。
        world = self.d.c.npcs
        point = world.points[slot]
        ground = world.height_details[slot]
        actor = point['actor']
        speed = 150  # 方玉蜂及叶知秋的原 nPatrolSpeed
        for x,y,z in destinations:
            old = (point['x'],point['y'],world.heights[slot],point['layer'])
            end = (x,y,round(z/ground['z_factor']),point['layer'])
            dx,dy = x-old[0],y-old[1]
            heading = math.atan2(dy,dx)
            yield math.hypot(dx,dy)/speed, [build_npc_walk_speed(actor,speed),
                                           build_npc_move(actor,old,end,heading,speed=speed)]
            point.update(x=x,y=y,heading=heading)
            world.heights[slot] = end[2]
            ground.update(x=x,y=y,physical_z=z,wire_z=end[2])
        yield 0,[build_npc_stop(actor,end,heading)]

    def entrance(self):
        yield 3,[self.cue(5077),self.cue(5061)]
        yield from self.walk('12',[(351317,143358,22290)])
        yield 0,[self.cue(4963),self.cue(5097),self.cue(5066)]

    def audience(self):
        world = self.d.c.npcs
        leader,visitor = (world.points[slot]['actor'] for slot in ('2','13'))
        yield 2,[self.cue(4976),self.cue(4982)]
        yield from self.walk('13',[(351628,144854,22296)])
        yield from self.walk('2',[(351758,144996,22326)])
        # Common_146488505.lua 的说话人及 Chat 表气泡时间。2476 是递瓶的场景提示。
        lines = (
            (10,[(2635,leader)]),(4,[(5066,0),(5001,visitor),(4800,visitor)]),
            (5,[(4811,leader)]),(3,[(4815,0)]),(7,[(4819,leader)]),
            (3,[(4823,visitor)]),(3,[(4827,visitor)]),(6,[(4831,leader)]),
            (12,[(4835,visitor)]),(5,[(5008,leader),(4839,leader)]),(2,[(4843,visitor)]),
            (6,[(4847,leader)]),(10,[(5017,leader),(4851,leader)]),(2,[(4855,visitor)]),
            (8,[(4859,leader)]),(7,[(4863,leader)]),(3,[(4867,visitor)]),
            (9,[(4871,leader)]),(5,[(4875,visitor)]),(2,[(5023,visitor),(4879,leader)]))
        for duration,group in lines:
            yield duration,[self.cue(number,actor) for number,actor in group]
        yield from self.walk('13',[(351068,143844,22290),(350466,141097,22286)])
        yield 5,[self.cue(5036)]
        yield 5,[self.cue(4773),self.cue(4919)]

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step == SIYI.done:
            return d.c.instances._leave(b'siyi-hall:'+str(d.instance).encode())
        panels = []
        if self.sequence is None:
            world = d.c.npcs
            slots = ('12',) if self.step == 0 else ('2', '13')
            sample = world._refresh_native_position()
            if (not sample or sample['position'][3] != 0 or d.store.state.powers[0][0] <= 0
                    or not contains_row(SIYI_AREAS[self.step], sample['physical_position'])
                    or any(world.points[k]['actor'] not in world.visible for k in slots)):
                return []
            if self.step == 0:
                self.sequence = self.entrance()
            else:
                self.sequence = self.audience()
                panels = self._sync_panel(step=1)
        if d.clock() < self.next_line:
            return panels
        action = next(self.sequence,None)
        if action is not None:
            duration,packets = action
            self.next_line = d.clock()+duration
            return [*panels, *packets]
        self.advance()
        self.sequence = None
        if self.step < SIYI.done:
            return [self.hint()]
        return [
            *self._sync_panel(step=2),
            *d.c.instances._leave(b'siyi-hall:'+str(d.instance).encode()),
        ]
