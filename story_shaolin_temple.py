"""少林大雄宝殿。Common_41156904、两处任务区域和原迎客路线。"""
import math

from identity_fishing_regions import contains_row
from native_dungeon_packets import build_npc_move, build_npc_walk_speed
from native_system_chat import build_system_chat
from story_dialogue import SceneDialogue


# 大殿 AreaCfg 300002（礼佛）和 300003（回禀），两处均在第0层。
TEMPLE_AREAS = {
    1: dict(shape='AREA_SHAPE_CIRCLE', x=105401, y=152112, radius=300),
    2: dict(shape='AREA_SHAPE_CIRCLE', x=105710, y=151358, radius=300),
}


class TempleVisit(SceneDialogue):
    panel_slots = (2, 4, 5, 6)

    def __init__(self,dungeon,scene):
        super().__init__(dungeon,scene)
        self.guest_arrival = None
        self.panel_step = None

    def start(self):
        return [*self._sync_panel(), self.cue(649128), self.cue(649137), self.hint()]

    def hint(self):
        text = ('前往殿内，与释沉舟交谈。','到佛像前（1054，1521）礼佛。',
                '回到释沉舟身边（1057，1514），迎接来客。')[self.step]
        return build_system_chat('【宝相庄严】'+text,server_time=int(self.d.store.wall_clock()))

    def guest_move(self,slot,start,end):
        world = self.d.c.npcs
        actor = world.points[slot]
        ground = world.height_details[slot]
        origin = (*start[:2],round(start[2]/ground['z_factor']),actor['layer'])
        destination = (*end[:2],round(end[2]/ground['z_factor']),actor['layer'])
        actor['x'],actor['y'] = end[:2]
        world.heights[slot] = destination[2]
        ground.update(physical_z=end[2],wire_z=destination[2])
        return [build_npc_walk_speed(actor['actor'],100),build_npc_move(actor['actor'],origin,destination,
                math.atan2(end[1]-start[1],end[0]-start[0]),speed=100)]

    def poll(self):
        d = self.d
        if d.store.state.travel['pending']:
            return []
        if self.step == self.spec.done:
            return d.c.instances._leave(b'temple-visit:'+str(d.instance).encode())
        if d.store.state.powers[0][0] <= 0:
            return []
        if self.next_line:
            movement = []
            if self.guest_arrival is not None and d.clock()>=self.guest_arrival:
                movement = self.guest_move('8',(105719,150653,54355),(105689,150716,54355))
                self.guest_arrival = None
            due = self.play_due()
            if due is not None:
                return movement+due
            self.advance()
            self.next_line = 0
            if self.step == self.spec.done:
                return self._sync_panel(step=4)
            return [*self._sync_panel(), self.hint()]
        world = d.c.npcs
        monk = world.points['7']['actor']
        if self.step == 0:
            if world.talking!=monk or not world.interaction_point(monk):
                return []
            lines=((3,651815,0),(4.36,651868,monk),(6,651535,0),(10.592,651871,monk),
                   (6,651540,0),(5.952,651874,monk),(5.024,651877,monk),(6.626,651880,monk))
            return self.dialogue([(seconds,[self.cue(cue,actor)]) for seconds,cue,actor in lines])
        sample = world._refresh_native_position()
        if (not sample or sample['position'][3] != 0
                or not contains_row(TEMPLE_AREAS[self.step], sample['physical_position'])):
            return []
        if self.step == 1:
            return self.dialogue(((3,[self.cue(651826)]),(0,[self.cue(651829)])))
        nuan = world.points['8']['actor']
        if not {monk,nuan,world.points['9']['actor']}<=world.visible:
            return []
        approach = [*self.guest_move('8',(105472,149484,54351),(105719,150653,54355)),
                    *self.guest_move('9',(105321,149483,54351),(105527,150696,54355))]
        self.guest_arrival = d.clock()+math.dist((105472,149484),(105719,150653))/100
        # 迎客开始时已到达回禀区域，整段对白结束才保存通关。
        panels = self._sync_panel(step=3)
        return [*panels, *self.dialogue(((3,[self.cue(652011),*approach]),
            (2,[self.cue(652008),self.cue(651918),self.cue(651803)]),(6,[self.cue(651709)]),
            (3.684,[self.cue(651758),self.cue(651670,nuan)]),(3.701,[self.cue(652021),self.cue(651673,monk)]),
            (5.994,[self.cue(651676,monk)]),(5,[self.cue(651679)]),
            (6.09,[self.cue(651957,monk),self.cue(651889,monk)]),(5,[self.cue(651806)]),
            (0.285,[self.cue(651891,monk)]),(4,[self.cue(651688)]),
            (3,[self.cue(651972,nuan),self.cue(651691,nuan)]),(5,[self.cue(651898)])))]

    def leave(self):
        return [self.cue(651829),self.cue(652021),self.cue(648909)]
